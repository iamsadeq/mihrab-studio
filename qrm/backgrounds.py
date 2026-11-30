"""Background clip library: assets/backgrounds/*.mp4 + index.json.

    python qrm/backgrounds.py ingest FILE_OR_FOLDER... [--source pexels] [--tags mosque,sunset] [--people]
    python qrm/backgrounds.py list

Ingest makes every clip render-ready:
- 1080x1920, 30 fps, H.264, with no audio;
- landscape clips are centre-cropped to 9:16;
- exact duplicates are skipped (by checksum of the source file).

Each clip's average brightness is stored, so text stays readable on it.
`pick()` returns the least recently used clip, preferring:
- clips long enough not to loop;
- clips that are not too bright;
- clips without people, when asked.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "assets" / "backgrounds"
INDEX = LIB / "index.json"
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def load() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {"clips": {}}


def save(idx: dict) -> None:
    LIB.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    return {"w": d["streams"][0]["width"], "h": d["streams"][0]["height"], "duration": float(d["format"]["duration"])}


def brightness(path: Path) -> float:
    """Mean luma 0-255 over 1 frame per second."""
    err = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-vf", "fps=1,signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    vals = [float(v) for v in re.findall(r"YAVG=([\d.]+)", err)]
    return round(sum(vals) / len(vals), 1) if vals else 128.0


def sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ingest(paths: list[Path], source: str, tags: list[str], people: bool) -> None:
    idx = load()
    known = {c["source_sha1"] for c in idx["clips"].values()}
    files = [f for p in paths for f in ([p] if p.is_file() else sorted(p.rglob("*"))) if f.suffix.lower() in VIDEO_EXT]
    for f in files:
        digest = sha1(f)
        if digest in known:
            print(f"skip (already in library): {f.name}")
            continue
        info = probe(f)
        clip_id = f"bg_{digest[:10]}"
        out = LIB / f"{clip_id}.mp4"
        LIB.mkdir(parents=True, exist_ok=True)
        # cover-crop to 9:16 then scale to 1080x1920
        vf = "crop='min(iw,ih*9/16)':'min(ih,iw*16/9)',scale=1080:1920:flags=lanczos,fps=30,format=yuv420p"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-an", "-vf", vf, "-c:v", "libx264", "-preset", "medium",
                        "-crf", "19", "-movflags", "+faststart", str(out)], check=True)
        meta = probe(out)
        idx["clips"][clip_id] = {
            "file": out.name, "source": source, "source_name": f.name, "source_sha1": digest,
            "source_res": f"{info['w']}x{info['h']}", "upscaled": info["h"] < 1920 and info["w"] < 1080,
            "duration": round(meta["duration"], 2), "brightness": brightness(out), "tags": tags, "people": people,
            "added": time.strftime("%Y-%m-%d"), "uses": 0, "last_used": None,
        }
        known.add(digest)
        save(idx)
        c = idx["clips"][clip_id]
        print(f"added {clip_id}: {c['duration']}s, brightness {c['brightness']}, from {c['source_res']}"
              f"{' (upscaled)' if c['upscaled'] else ''}")


def pick(duration_s: float, avoid_people: bool = False, mark_used: bool = True) -> Path:
    idx = load()
    clips = list(idx["clips"].items())
    if not clips:
        raise SystemExit("background library is empty: python qrm/backgrounds.py ingest FILES")
    if avoid_people and any(not c["people"] for _, c in clips):
        clips = [(k, c) for k, c in clips if not c["people"]]

    def rank(kc):
        _, c = kc
        return (c["last_used"] or "",                      # least recently used first
                0 if c["duration"] >= duration_s else 1,  # long enough not to loop
                c["brightness"] > 150,                    # too bright for white text
                c["uses"])
    clip_id, c = sorted(clips, key=rank)[0]
    if mark_used:
        c["uses"] += 1
        c["last_used"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        save(idx)
    return LIB / c["file"]


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest")
    a.add_argument("paths", nargs="+", type=Path)
    a.add_argument("--source", default="manual")
    a.add_argument("--tags", default="")
    a.add_argument("--people", action="store_true", help="the clip shows people")
    sub.add_parser("list")
    args = ap.parse_args()
    if args.cmd == "ingest":
        ingest(args.paths, args.source, [t for t in args.tags.split(",") if t], args.people)
    else:
        for k, c in load()["clips"].items():
            print(k, c["duration"], "s  bright", c["brightness"], " people" if c["people"] else "", c["tags"], "uses", c["uses"])


if __name__ == "__main__":
    main()
