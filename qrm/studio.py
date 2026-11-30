"""Studio sound for phone / mosque recordings, aimed at how the reference reels sound
(reports/Reference reels study.md): −14 LUFS, compressed (LRA 2–4), warm, with a large-hall reverb.

    python qrm/studio.py IN OUT.wav [--sound studio|studio2|original|clean|hall]

Chain (ffmpeg only, runs on any CPU):
1. clean: high-pass 80 Hz (road/AC rumble), RNNoise speech denoiser (assets/audio/std.rnnn), spectral denoise
2. shape: cut mud (~350 Hz), warmth (~180 Hz), presence (~3.2 kHz), air (shelf 9 kHz), de-esser
3. even: compressor 3:1, then
4. space: convolution reverb with a synthetic hall impulse response (decorrelated stereo, RT60 ~2.6 s);
   "auto" adds less reverb when the recording already rings (a mosque) and more when it is dry (car, room)
5. finish: two-pass loudness normalisation to −14 LUFS, true peak −1 dBTP

The voice itself (pitch, timing, tajweed) is never changed: no pitch shift, no time stretch, no voice models.
"""
from __future__ import annotations
import argparse, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "assets" / "audio" / "std.rnnn"
MODEL_URL = "https://raw.githubusercontent.com/richardpl/arnndn-models/master/std.rnnn"


def ensure_model() -> Path:
    """RNNoise speech model for ffmpeg's arnndn, fetched once (not stored in git)."""
    if not MODEL.exists() or MODEL.stat().st_size < 1000:
        import urllib.request
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "mihrab/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            MODEL.write_bytes(r.read())
    return MODEL
IR = ROOT / "assets" / "audio" / "hall_ir.wav"
SR = 48000


def run(*args: str) -> str:
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args], capture_output=True, text=True).stderr


def measure(path: Path) -> dict:
    """Loudness (LUFS), loudness range (LU), pause level (dB, 10th percentile of 100 ms RMS), brightness (Hz)."""
    e = run("-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-")
    summary = e[e.rfind("Summary"):]
    lufs = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    lra = float(re.search(r"LRA:\s+([\d.]+) LU", summary).group(1))
    a = run("-i", str(path), "-vn", "-af", "asetnsamples=4800,astats=metadata=1:reset=1,"
            "ametadata=print:key=lavfi.astats.Overall.RMS_level", "-f", "null", "-")
    # digital silence prints as -inf: count it as -120 dB, or cleaner files would look noisier
    rms = sorted(-120.0 if x == "-inf" else float(x) for x in re.findall(r"RMS_level=(-inf|-?[\d.]+)", a))
    r = run("-i", str(path), "-vn", "-af", "aspectralstats=measure=rolloff,"
            "ametadata=print:key=lavfi.aspectralstats.1.rolloff", "-f", "null", "-")
    roll = sorted(float(x) for x in re.findall(r"rolloff=([\d.]+)", r))
    return {"lufs": lufs, "lra": lra, "pause_db": round(rms[int(len(rms) * 0.1)], 1) if rms else None,
            "rolloff_hz": int(roll[len(roll) // 2]) if roll else None}


def make_ir(rt60: float = 2.6, seconds: float = 3.2) -> Path:
    """A synthetic hall: a few early reflections, then a decorrelated stereo tail that gets darker as it decays."""
    import numpy as np
    if IR.exists():
        return IR
    rng = np.random.default_rng(7)
    n = int(SR * seconds)
    t = np.arange(n) / SR
    decay = np.exp(-6.91 * t / rt60)                      # −60 dB at rt60
    out = np.zeros((n, 2))
    for ch in range(2):
        noise = rng.standard_normal(n) * decay
        # darken over time: one-pole low-pass whose cutoff falls from ~9 kHz to ~2.5 kHz
        y, prev = np.empty(n), 0.0
        for i in range(n):
            fc = 9000 - 6500 * min(1.0, t[i] / rt60)
            a = np.exp(-2 * np.pi * fc / SR)
            prev = (1 - a) * noise[i] + a * prev
            y[i] = prev
        pre = int(SR * 0.018)                             # 18 ms pre-delay before the tail
        y = np.concatenate([np.zeros(pre), y[:-pre]])
        for ms, g in [(11, 0.5), (23, 0.35), (37, 0.28), (53, 0.2)]:   # early reflections
            y[int(SR * ms / 1000) + ch * 7] += g
        out[:, ch] = y
    out /= np.max(np.abs(out)) * 1.05
    IR.parent.mkdir(parents=True, exist_ok=True)
    import wave
    with wave.open(str(IR), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    return IR


PRESETS = {
    # name: (reverb send, description)
    "clean": (0.0, "noise removed, EQ, gate, gentle compression; no added space"),
    "studio2": (0.45, "clean + a clearly audible hall"),
    "hall": (0.75, "clean + a big, long mosque hall"),
}
# The bot's choices. "studio" is matched to a reference reel by measurement (qrm/match.py + qrm/presets/).
SOUNDS = {
    "studio": "Studio: matched to the Alaa Al-Mizjaji reel (long hall, warm, mono)",
    "studio2": "Studio 2: clean + hall",
    "original": "Original sound",
}


def process(src: Path, out: Path, sound: str = "studio") -> dict:
    """The bot's entry point. 'original' only converts the audio to WAV."""
    ensure_model()
    if sound == "original":
        run("-y", "-i", str(src), "-vn", "-ar", str(SR), "-c:a", "pcm_s16le", str(out))
        return {"sound": "original"}
    if sound == "studio":
        from match import match, PRESETS_DIR
        res = match(PRESETS_DIR / "mizjaji.json", src, out, log=lambda *_: None)
        return {"sound": "studio", **res["result"]}
    return {"sound": sound, **enhance(src, out, sound)}


def chain(model: str, before: dict) -> str:
    """Denoise → EQ → gate → compressor, adapted to the recording:
    - noisy (pauses louder than −35 dB, e.g. a car): full AI denoise + spectral denoise
    - clean (a microphone in a quiet room): a light touch, so the voice keeps its texture
    - dark (median brightness < 2 kHz): presence + air boost; bright (> 3.5 kHz): softened highs, a bit of warmth
    The gate keeps leftover noise down so compression and gain can't lift it back up."""
    noisy = (before.get("pause_db") or -60) > -35
    roll = before.get("rolloff_hz") or 2500
    if roll < 2000:
        presence, air, warmth, mud = 4.5, 3.5, 1.0, -3.5
    elif roll > 3500:
        presence, air, warmth, mud = -1.0, -1.5, 2.0, -2.0
    else:
        presence, air, warmth, mud = 2.0, 1.0, 1.5, -2.5
    pause = before.get("pause_db") or -60
    if noisy:                                   # car, street, fan: full strength
        denoise = f"arnndn=m='{model}':mix=1.0,afftdn=nr=16:nf=-55:tn=1,"
    elif pause > -47:                           # a quiet room with some hiss/hum
        denoise = f"arnndn=m='{model}':mix=0.85,afftdn=nr=12:nf=-58:tn=1,"
    else:                                       # a clean microphone: light touch
        denoise = f"arnndn=m='{model}':mix=0.5,afftdn=nr=6:nf=-60:tn=1,"
    return (
        "highpass=f=95:poles=2,"
        + denoise
        + f"equalizer=f=300:t=q:w=1.1:g={mud},"
        f"equalizer=f=220:t=q:w=0.8:g={warmth},"
        f"equalizer=f=3000:t=q:w=0.9:g={presence},"
        f"highshelf=f=9500:g={air},"
        "deesser=i=0.5,"
        "agate=threshold=0.032:ratio=3:range=0.2:attack=3:release=300:knee=4,"
        "acompressor=threshold=-18dB:ratio=2.5:attack=15:release=250:makeup=1"
    )


def enhance(src: Path, out: Path, preset: str = "studio2") -> dict:
    before = measure(src)
    wet = PRESETS[preset][0]
    tmp = out.with_suffix(".pre.wav")
    model = MODEL.as_posix().replace(":", r"\:")   # ffmpeg filter syntax: escape the drive colon
    clean = chain(model, before)
    if wet > 0:
        ir = make_ir()
        graph = (f"[0:a]aresample={SR},aformat=channel_layouts=mono,{clean},asplit=2[dry][send];"
                 f"[send]highpass=f=200,lowpass=f=7000[sendf];"          # a darker, cleaner reverb send
                 f"[sendf][1:a]afir=irnorm=-1:irgain=0.05[verb];"
                 f"[dry]aformat=channel_layouts=stereo[drys];"
                 f"[drys][verb]amix=inputs=2:weights='1 {wet:.2f}':normalize=0,alimiter=limit=0.89[out]")
        args = ["-y", "-i", str(src), "-i", str(ir), "-filter_complex", graph, "-map", "[out]"]
    else:
        args = ["-y", "-i", str(src), "-af", f"aresample={SR},aformat=channel_layouts=mono,{clean},alimiter=limit=0.89"]
    err = run(*args, "-ar", str(SR), "-c:a", "pcm_s16le", str(tmp))
    if not tmp.exists():
        raise RuntimeError("studio chain failed: " + err[-800:])
    # loudness: one fixed gain + a peak limiter. (loudnorm fell back to its "dynamic" mode, an automatic
    # volume control that lifted the pauses, and the noise in them, back up.)
    gain = -14.0 - measure(tmp)["lufs"]
    run("-y", "-i", str(tmp), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89:attack=5:release=60:level=disabled",
        "-ar", str(SR), "-c:a", "pcm_s16le", str(out))
    tmp.unlink(missing_ok=True)
    return {"preset": preset, "before": before, "after": measure(out)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--sound", default="studio", choices=list(SOUNDS) + ["clean", "hall"])
    a = ap.parse_args()
    out = process(a.src, a.out, a.sound) if a.sound in SOUNDS else enhance(a.src, a.out, a.sound)
    print(json.dumps(out, indent=1))
