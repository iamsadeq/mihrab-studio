"""One command: a recording in, finished reels out.

    python qrm/make_reel.py RECORDING [--count 1 | --all] [--style C] [--no-render]

1. extract audio, identify the surah and ayahs, align every word (qrm/identify.py)
2. pick the best 30-60 s windows on complete ayah groups (qrm/windows.py)
3. for each window:
   - cut the audio;
   - pick a background (qrm/backgrounds.py);
   - write props;
   - render with Remotion.
4. write out/<job>/manifest.json: what was found, how sure, where the files are

Output: out/<job>/reel.mp4 (+ manifest.json). Nothing is posted.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qrm"))
from identify import identify  # noqa: E402
from windows import pick as pick_windows, cut_result  # noqa: E402
from backgrounds import pick as pick_background  # noqa: E402
from build_props import make_job, probe_duration, CHAPTERS  # noqa: E402

OUT = ROOT / "out"
NPX = "npx.cmd" if sys.platform == "win32" else "npx"


def slug(path: Path) -> str:
    """Readable and unique per file: the name (or its folder's, for generic names) + 6 hex of the path."""
    name = path.stem if path.stem.lower() not in {"audio", "video", "recording", "voice"} else path.parent.name
    base = re.sub(r"[^A-Za-z0-9]+", "_", name)[:20].strip("_") or "rec"
    return f"{base}_{hashlib.sha1(str(path.resolve()).encode()).hexdigest()[:6]}"


def render(job: str, props: Path, out: Path) -> float:
    t0 = time.time()
    subprocess.run([NPX, "remotion", "render", "QuranReel", str(out), f"--props={props}", "--crf=23",
                    "--log=error"], cwd=ROOT / "template", check=True)
    return time.time() - t0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("recording", type=Path)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--style", default="C", choices=["A", "B", "C"])
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args()

    work = ROOT / "work" / slug(args.recording)
    work.mkdir(parents=True, exist_ok=True)
    wav = work / "audio16k.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(args.recording), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                   check=True)
    t0 = time.time()
    found = identify(wav)
    if not found["best"]:
        sys.exit(f"No recitation found: {found['reason']}")
    best, result = found["best"], found["result"]
    surah = best["surah"]
    audio_s = probe_duration(args.recording)
    windows = pick_windows(surah, result, audio_s)
    print(f"{args.recording.name}: Surah {CHAPTERS[str(surah)]['en']} ({surah}) {best['ayahs_found']}, "
          f"confidence {best['score']}, {len(windows)} possible reels, analysed in {time.time() - t0:.0f}s")

    todo = windows if args.all else windows[: args.count]
    for n, w in enumerate(todo, 1):
        job = f"{slug(args.recording)}_{surah}_{w['from']}-{w['to']}"
        bg = pick_background(w["duration"])
        props = make_job(job, args.recording, w["start"], w["end"], bg, surah, cut_result(result, w), best["score"],
                         args.style)
        job_out = OUT / job
        job_out.mkdir(parents=True, exist_ok=True)
        manifest = {
            "job": job, "recording": str(args.recording), "surah": surah, "surah_en": CHAPTERS[str(surah)]["en"],
            "ayahs": [w["from"], w["to"]], "start_s": w["start"], "end_s": w["end"], "duration_s": w["duration"],
            "identify_score": best["score"], "window": w, "background": bg.name, "style": args.style,
            "needs_review": best["score"] < 0.6 or w["low_share"] > 0.08,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        if not args.no_render:
            reel = job_out / "reel.mp4"
            secs = render(job, props, reel)
            manifest["file"] = str(reel)
            manifest["sha256"] = hashlib.sha256(reel.read_bytes()).hexdigest()
            manifest["size_mb"] = round(reel.stat().st_size / 1e6, 1)
            manifest["render_s"] = round(secs)
        (job_out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  [{n}/{len(todo)}] {surah}:{w['from']}-{w['to']} {w['duration']}s, words under 0.5: "
              f"{w['low_share']:.0%}{'  REVIEW' if manifest['needs_review'] else ''}"
              + (f" -> {manifest['file']} ({manifest['size_mb']} MB, {manifest['render_s']}s)" if 'file' in manifest else ""))


if __name__ == "__main__":
    main()
