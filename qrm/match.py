"""Make a recording sound like a reference reel, by measurement.

    python qrm/match.py preset REFERENCE NAME --note "where it came from"   # store its measured numbers
    python qrm/match.py apply qrm/presets/NAME.json SOURCE OUT.wav           # make SOURCE sound like it

What is matched:
1. Tone: the long-term average spectrum of the voiced parts, in 1/6-octave bands from 60 Hz to 14 kHz.
   The difference becomes an EQ curve (firequalizer), smoothed and limited to ±9 dB.
2. Reverb length: RT60, estimated from how fast the sound dies after phrase endings (T20 × 3). A matching
   synthetic hall impulse response is built (mono if the reference is mono).
3. Reverb amount: the gap between loudness and the pause level (how much the pauses ring). The reverb send is
   searched until our gap matches the reference's.
4. Dynamics: loudness range (LRA). The compressor ratio is nudged towards the reference.
5. Loudness: −14 LUFS, true peak −1 dBTP. Mono if the reference is mono.

The tone is matched after the reverb is in, and then once more, because reverb also changes the spectrum.
The voice itself (pitch, timing, tajweed) is never changed.
"""
from __future__ import annotations
import argparse, json, subprocess, sys, wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qrm"))
from studio import measure, run, MODEL  # noqa: E402

SR = 48000


def load(path: Path, seconds: float | None = None) -> np.ndarray:
    args = ["ffmpeg", "-v", "error", "-i", str(path)] + (["-t", str(seconds)] if seconds else []) + \
           ["-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    raw = subprocess.run(args, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def is_mono(path: Path) -> bool:
    e = run("-i", str(path), "-af", "pan=mono|c0=0.5*c0-0.5*c1,astats=measure_perchannel=none:measure_overall=RMS_level",
            "-f", "null", "-")
    return "RMS level dB: -inf" in e or "-inf" in e.split("RMS level dB:")[-1][:12]


# Octave bands: broad enough to describe the tone (warm / bright / boxy) without landing on single harmonics,
# which differ between reciters with different voices. Below 90 Hz is left alone (hum, handling noise).
BANDS = np.array([125, 250, 500, 1000, 2000, 4000, 8000, 12500])
EDGES = [(90, 177), (177, 354), (354, 707), (707, 1414), (1414, 2828), (2828, 5657), (5657, 11314), (11314, 16000)]
LIMITS = [4, 8, 8, 8, 10, 15, 13, 6]           # how far the EQ may go per band (dB); 12.5 kHz stays mild: the
                                               # reference's top is partly a low-bitrate codec cut-off, not tone


def ltas(x: np.ndarray) -> np.ndarray:
    """Tone: average power of the voiced frames (louder than the median frame) per octave band, dB,
    relative to the 1 kHz band."""
    n, hop = 4096, 1024
    win = np.hanning(n).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * win
    spec = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    energy = spec.sum(axis=1)
    p = spec[energy > np.median(energy)].mean(axis=0)
    freqs = np.fft.rfftfreq(n, 1 / SR)
    out = np.array([10 * np.log10(p[(freqs >= lo) & (freqs < hi)].sum() + 1e-12) for lo, hi in EDGES])
    return out - out[3]


def _decays(env: np.ndarray, drop: float, lo: float, hi: float) -> list[float]:
    loud = np.percentile(env, 70)
    rts, i = [], 0
    while i < len(env) - 75:
        if env[i] >= loud and env[i] >= env[max(0, i - 4):i + 5].max():
            seg = env[i:i + 75] - env[i]
            end = np.where(seg <= -drop)[0]
            if len(end):
                k = end[0]
                part = seg[:k + 1]
                sel = (part <= -lo) & (part >= -hi)
                if sel.sum() >= 3:
                    slope = np.polyfit(np.arange(k + 1)[sel] / 50, part[sel], 1)[0]   # dB per second
                    if slope < -8:
                        rts.append(min(6.0, -60 / slope))
                i += k
                continue
        i += 1
    return rts


def rt60(x: np.ndarray) -> tuple[float, int]:
    """Reverb time from phrase endings, on a 20 ms envelope. A loud peak followed by a clear fall is an ending;
    a straight line fitted to the fall gives the decay rate, and RT60 = 60 dB ÷ rate.
    First try 20 dB falls (fit −5…−20 dB); heavily compressed reels with long reverb rarely fall that far,
    so fall back to 12 dB falls (fit −3…−12 dB). Returns (median RT60, endings used)."""
    hop = SR // 50
    env = 10 * np.log10(np.convolve(x ** 2, np.ones(hop) / hop, mode="valid")[::hop] + 1e-10)
    rts = _decays(env, 20, 5, 20)
    if len(rts) < 3:
        rts = _decays(env, 12, 3, 12)
    return (float(np.median(rts)) if len(rts) >= 3 else 2.5), len(rts)


def profile(path: Path) -> dict:
    x = load(path)
    m = measure(path)
    rt, n_endings = rt60(x)
    return {"ltas": ltas(x).round(2).tolist(), "rt60": round(rt, 2), "endings": n_endings, "lufs": m["lufs"], "lra": m["lra"],
            "pause_db": m["pause_db"], "gap": round(m["lufs"] - m["pause_db"], 1), "mono": is_mono(path)}


def make_ir(path: Path, rt: float, mono: bool) -> Path:
    rng = np.random.default_rng(11)
    secs = min(5.0, rt * 1.25 + 0.3)
    n = int(SR * secs)
    t = np.arange(n) / SR
    decay = np.exp(-6.91 * t / rt)
    chans = 1 if mono else 2
    out = np.zeros((n, chans))
    for ch in range(chans):
        noise = rng.standard_normal(n) * decay
        spec = np.fft.rfft(noise)
        f = np.fft.rfftfreq(n, 1 / SR)
        spec *= 1 / np.sqrt(1 + (f / 5000) ** 2)            # a darker tail
        y = np.fft.irfft(spec, n)
        pre = int(SR * 0.02)
        y = np.concatenate([np.zeros(pre), y[:-pre]])
        for ms, g in [(9, 0.45), (21, 0.33), (34, 0.25), (52, 0.18), (71, 0.12)]:
            y[int(SR * ms / 1000) + ch * 5] += g * np.max(np.abs(y))
        out[:, ch] = y
    out /= np.max(np.abs(out)) * 1.05
    with wave.open(str(path), "wb") as w:
        w.setnchannels(chans), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    return path


def eq_entries(target: list[float], ours: list[float], previous: list[float] | None = None) -> list[float]:
    diff = (np.array(target) - np.array(ours)) * 0.8                # damped, so it settles instead of swinging
    gains = (np.array(previous) if previous else 0) + diff
    return np.clip(gains, -np.array(LIMITS), np.array(LIMITS)).round(2).tolist()


def denoise_for(src_prof: dict) -> str:
    model = MODEL.as_posix().replace(":", r"\:")
    pause = src_prof["pause_db"]
    if pause > -35:
        return f"arnndn=m='{model}':mix=1.0,afftdn=nr=16:nf=-55:tn=1,"
    if pause > -47:
        return f"arnndn=m='{model}':mix=0.85,afftdn=nr=12:nf=-58:tn=1,"
    return f"arnndn=m='{model}':mix=0.5,afftdn=nr=6:nf=-60:tn=1,"


def render(src: Path, out: Path, ir: Path, gains: list[float], wet: float, ratio: float, denoise: str,
           mono: bool) -> None:
    entries = ";".join(["entry(0,0)", "entry(80,0)"] + [f"entry({f:.0f},{g})" for f, g in zip(BANDS, gains)]
                       + [f"entry(20000,{gains[-1]})"])
    pre = (f"aresample={SR},aformat=channel_layouts=mono,highpass=f=70:poles=2,{denoise}"
           f"agate=threshold=0.03:ratio=3:range=0.2:attack=3:release=300:knee=4,"
           f"acompressor=threshold=-18dB:ratio={ratio:.2f}:attack=15:release=250:makeup=1")
    layout = "mono" if mono else "stereo"
    graph = (f"[0:a]{pre},asplit=2[dry][send];"
             f"[send][1:a]afir=irnorm=-1:irgain=0.05[verb];"
             f"[dry]aformat=channel_layouts={layout}[d];[verb]aformat=channel_layouts={layout}[v];"
             f"[d][v]amix=inputs=2:weights='1 {wet:.3f}':normalize=0,"
             f"firequalizer=gain_entry='{entries}':gain='gain_interpolate(f)',alimiter=limit=0.89[out]")
    tmp = out.with_suffix(".pre.wav")
    err = run("-y", "-i", str(src), "-i", str(ir), "-filter_complex", graph, "-map", "[out]", "-ar", str(SR),
              "-c:a", "pcm_s16le", str(tmp))
    if not tmp.exists():
        raise RuntimeError(err[-800:])
    gain = -14.0 - measure(tmp)["lufs"]
    run("-y", "-i", str(tmp), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89:attack=5:release=60:level=disabled",
        "-ar", str(SR), "-c:a", "pcm_s16le", str(out))
    tmp.unlink(missing_ok=True)


PRESETS_DIR = ROOT / "qrm" / "presets"


def save_preset(ref: Path, name: str, source_note: str) -> Path:
    """Store only the reference's measured numbers (tone curve, RT60, pause gap, LRA, mono), not its audio."""
    target = profile(ref)
    target["source"] = source_note
    PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    out = PRESETS_DIR / f"{name}.json"
    out.write_text(json.dumps(target, indent=1), encoding="utf-8")
    return out


def excerpt(src: Path, out: Path, seconds: float = 90.0) -> Path:
    """The middle `seconds` of a recording (the whole file if shorter): enough to tune on, fast to re-render."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                               capture_output=True, text=True).stdout.strip() or 0)
    start = max(0.0, (dur - seconds) / 2) if dur > seconds else 0.0
    run("-y", "-ss", f"{start:.2f}", "-t", f"{seconds:.2f}", "-i", str(src), "-ac", "1", "-ar", str(SR),
        "-c:a", "pcm_s16le", str(out))
    return out


def match(target, src: Path, out: Path, log=print) -> dict:
    """Tune on a 90 s excerpt until it measures like the target, then process the whole recording once.
    target: a preset .json path, a reference audio/video path, or a profile dict."""
    if isinstance(target, Path):
        target = json.loads(target.read_text(encoding="utf-8")) if target.suffix == ".json" else profile(target)
    log(f"target: RT60 {target['rt60']} s, LRA {target['lra']}, pause gap {target['gap']} dB, mono {target['mono']}")
    work = out.with_name(out.stem + "_tune.wav")
    excerpt(src, work)
    denoise = denoise_for(profile(work))
    ir = make_ir(out.with_name(out.stem + "_ir.wav"), target["rt60"], target["mono"])
    gains = [0.0] * len(BANDS)
    wet, ratio = 0.5, 2.5
    trial = out.with_name(out.stem + "_trial.wav")
    for step in range(8):
        render(work, trial, ir, gains, wet, ratio, denoise, target["mono"])
        p = profile(trial)
        tone_err = float(np.abs(np.array(target["ltas"]) - np.array(p["ltas"])).mean())
        log(f"  step {step + 1}: wet {wet:.2f} ratio {ratio:.1f} -> gap {p['gap']} (target {target['gap']}), "
            f"LRA {p['lra']} (target {target['lra']}), tone error {tone_err:.2f} dB")
        gap_err = p["gap"] - target["gap"]                       # more reverb -> smaller gap
        wet = float(np.clip(wet * (10 ** (gap_err / 20)), 0.05, 2.5))
        ratio = float(np.clip(ratio + (p["lra"] - target["lra"]) * 0.4, 1.5, 5.0))
        gains = eq_entries(target["ltas"], p["ltas"], gains)
        if abs(gap_err) < 1.0 and tone_err < 1.0 and abs(p["lra"] - target["lra"]) < 0.8:
            break
    render(src, out, ir, gains, wet, ratio, denoise, target["mono"])
    final = profile(out)
    for f in (trial, work, ir):
        f.unlink(missing_ok=True)
    return {"target": {k: v for k, v in target.items() if k != "ltas"},
            "result": {k: v for k, v in final.items() if k != "ltas"},
            "settings": {"wet": round(wet, 3), "ratio": round(ratio, 2),
                         "eq_db": dict(zip([int(b) for b in BANDS], gains))},
            "tone_error_db": round(float(np.abs(np.array(target["ltas"]) - np.array(final["ltas"])).mean()), 2)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("preset", help="store a reference's measured numbers as a preset")
    a1.add_argument("reference", type=Path)
    a1.add_argument("name")
    a1.add_argument("--note", default="")
    a2 = sub.add_parser("apply", help="make SOURCE measure like TARGET (a preset .json or a reference file)")
    a2.add_argument("target", type=Path)
    a2.add_argument("source", type=Path)
    a2.add_argument("out", type=Path)
    a = ap.parse_args()
    if a.cmd == "preset":
        print(save_preset(a.reference, a.name, a.note))
    else:
        res = match(a.target, a.source, a.out)
        print(json.dumps({k: v for k, v in res.items() if k != "settings"}, indent=1))
