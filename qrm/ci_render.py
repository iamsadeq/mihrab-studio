"""GitHub Actions render job (render.yml): one recording → one preview reel in Telegram.

    python qrm/ci_render.py --job-id ID --action new|other|newbg [--reel-id ID]

new    download the recording, identify + align it, store the result, render the best window
other  render the next window of the same recording (the alignment is reused)
newbg  render the same window again with a different background
"""
from __future__ import annotations
import argparse, json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qrm"))
import ci  # noqa: E402
from identify import identify  # noqa: E402
from windows import pick as pick_windows, cut_result  # noqa: E402
from build_props import make_job, probe_duration, CHAPTERS  # noqa: E402
import caption  # noqa: E402

WORK = ROOT / "work"
MAX_TG_MB = 49
RECITER_AR, RECITER_EN, HANDLE = "القارئ خالد البلوشي", "Khalid Al-Baloushi", "@khalid_albaloushi_"
VIDEO_KINDS = {"video", "video_note", "document"}


def new_id() -> str:
    import random, string
    return hex(int(time.time() * 1000))[2:] + "".join(random.choices(string.ascii_lowercase + string.digits, k=4))


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def prepare_background(chosen: dict, out: Path) -> Path:
    raw = ci.download(chosen["chat_id"], chosen["msg_id"], WORK / "bg_raw" / chosen["id"])
    vf = "crop='min(iw,ih*9/16)':'min(ih,iw*16/9)',scale=1080:1920:flags=lanczos,fps=30,format=yuv420p"
    ffmpeg("-i", str(raw), "-an", "-t", "75", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out))
    return out


def choose_background(avoid: str | None, duration: float) -> dict | None:
    bgs = ci.worker("GET", "bgs") or []
    pool = [b for b in bgs if b["id"] != avoid] or bgs
    if not pool:
        return None
    pool.sort(key=lambda b: (b.get("last_used") or "", 0 if (b.get("duration") or 0) >= duration else 1, b.get("uses", 0)))
    return pool[0]


def render(props: Path, out: Path) -> None:
    subprocess.run(["npx.cmd" if sys.platform == "win32" else "npx", "remotion", "render", "QuranReel", str(out), f"--props={props}", "--crf=23", "--log=error"],
                   cwd=ROOT / "template", check=True)
    crf = 26
    while out.stat().st_size / 1e6 > MAX_TG_MB and crf <= 32:       # Telegram bots can send up to 50 MB
        smaller = out.with_name("smaller.mp4")
        ffmpeg("-i", str(out), "-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-c:a", "copy",
               "-movflags", "+faststart", str(smaller))
        smaller.replace(out)
        crf += 3


def review_buttons(reel_id: str) -> list[list[dict]]:
    return [[{"text": "✅ Approve", "callback_data": f"ok:{reel_id}"}, {"text": "❌ Reject", "callback_data": f"no:{reel_id}"}],
            [{"text": "🔁 New background", "callback_data": f"bg:{reel_id}"}, {"text": "✂️ Other part", "callback_data": f"nx:{reel_id}"}]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--action", default="new", choices=["new", "other", "newbg"])
    ap.add_argument("--reel-id", default="")
    args = ap.parse_args()
    t0 = time.time()

    job = ci.worker("GET", f"job/{args.job_id}")
    if not job:
        sys.exit("job not found")
    work = WORK / args.job_id
    work.mkdir(parents=True, exist_ok=True)
    src = ci.download(job["chat_id"], job["msg_id"], work / "source")

    if args.action == "new":
        wav = work / "audio16k.wav"
        ffmpeg("-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(wav))
        found = identify(wav)
        if not found["best"]:
            ci.worker("PATCH", f"job/{args.job_id}", {"status": "no_recitation", "reason": found["reason"]})
            buttons = ([[{"text": "🎞 Use it as a background", "callback_data": f"addbg:{args.job_id}"}]]
                       if job["kind"] in VIDEO_KINDS else [])
            ci.say(f"🔍 No Quran recitation found in this file ({found['reason']}).",
                   reply_to_message_id=job["msg_id"], reply_markup={"inline_keyboard": buttons})
            return
        best, result = found["best"], found["result"]
        audio_s = probe_duration(src)
        windows = pick_windows(best["surah"], result, audio_s)
        ci.worker("PUT", f"result/{args.job_id}", {str(k): v for k, v in result.items()})
        job = ci.worker("PATCH", f"job/{args.job_id}", {
            "status": "analysed", "surah": best["surah"], "score": best["score"], "ayahs": best["ayahs_found"],
            "windows": windows, "next_window": 0})
    else:
        stored = ci.worker("GET", f"result/{args.job_id}")
        result = {int(k): v for k, v in stored.items()}

    windows = job["windows"]
    surah, score = job["surah"], job["score"]
    avoid_bg = None
    if args.action == "newbg":
        old = ci.worker("GET", f"reel/{args.reel_id}")
        w_index, avoid_bg = old["window_index"], old.get("bg_id")
    else:
        w_index = job.get("next_window", 0)
        if w_index >= len(windows):
            ci.say("✂️ No more parts left in this recording. Send another one.", reply_to_message_id=job["msg_id"])
            return
    w = windows[w_index]

    bg_meta = choose_background(avoid_bg, w["duration"])
    bg_path = prepare_background(bg_meta, work / f"bg_{bg_meta['id']}.mp4") if bg_meta else None
    if bg_meta:
        ci.worker("PATCH", "bgs", {"id": bg_meta["id"], "uses": bg_meta.get("uses", 0) + 1,
                                   "last_used": time.strftime("%Y-%m-%dT%H:%M:%S")})

    reel_id = new_id()
    job_name = f"{args.job_id}_{reel_id}"
    props = make_job(job_name, src, w["start"], w["end"], bg_path, surah, cut_result(result, w), score, "C",
                     RECITER_AR, HANDLE)
    out = work / f"{reel_id}.mp4"
    render(props, out)

    caps = caption.build(surah, w["from"], w["to"], RECITER_AR, RECITER_EN, HANDLE)
    p = json.loads(props.read_text(encoding="utf-8"))
    low = [f"{s['ayah']}" for s in p["segments"] if s["minConf"] < 0.5]
    ch = CHAPTERS[str(surah)]
    review = (f"<b>Surah {ch['en']} ({ch['ar']})</b> {surah}:{w['from']}–{w['to']} · {w['duration']:.0f} s\n"
              f"Part {w_index + 1} of {len(windows)} · confidence {score:.2f}"
              + (f"\n⚠️ Check ayah {', '.join(sorted(set(low), key=int))}: some words were hard to hear." if low else "")
              + ("\nℹ️ No background clips yet: send videos with the caption bg." if not bg_meta else ""))
    sent = ci.send_video(out, review, review_buttons(reel_id), reply_to=job["msg_id"], duration=w["duration"])

    ci.worker("PUT", f"reel/{reel_id}", {
        "id": reel_id, "job": args.job_id, "window_index": w_index, "surah": surah, "surah_en": ch["en"],
        "from": w["from"], "to": w["to"], "duration": w["duration"], "bg_id": bg_meta["id"] if bg_meta else None,
        "chat_id": sent["chat"]["id"], "preview_msg_id": sent["message_id"], "status": "preview",
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"), **caps})
    patch = {"reels": job.get("reels", []) + [reel_id]}
    if args.action != "newbg":
        patch["next_window"] = w_index + 1
    ci.worker("PATCH", f"job/{args.job_id}", patch)
    print(f"preview sent: surah {surah} {w['from']}-{w['to']}, {out.stat().st_size / 1e6:.1f} MB, {time.time() - t0:.0f}s")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # tell the admin, then fail the job
        try:
            ci.say(f"⚠️ The render failed: {type(e).__name__}. See the GitHub Actions log.")
        finally:
            raise
