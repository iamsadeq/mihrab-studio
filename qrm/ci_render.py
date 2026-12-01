"""GitHub Actions render job (render.yml): one recording → one preview in Telegram.

    python qrm/ci_render.py --job-id ID --action new|other|newbg|range [--format parts|vertical_full|long]
                            [--reel-id ID] [--from N --to M]

Actions:
- new: download, identify + align (or reuse a stored result), render.
- other: the next 30–60 s window of the same recording.
- newbg: the same reel again with another background.
- range: specific ayahs, asked for by chat ("make 55:20–25").
- newsound: the same reel again with another sound (studio / studio2 / original).
- soundpreview: find the ayahs (stored for the render) and send a ~45 s audio preview of the chosen sound.

Formats:
- parts: the best 30–60 s windows, vertical (Reels / Shorts).
- vertical_full: the whole recording as one vertical video (up to 3 min).
- long: the whole recording as a horizontal 1920x1080 YouTube video, with ayah chapters.
- footage: the recording's own video as the picture (up to 3 min, else its best part), text in a frosted pill.

Sound (--sound, default from /settings): studio = matched to the Alaa Al-Mizjaji reel, studio2 = clean + hall,
original = untouched.
"""
from __future__ import annotations
import argparse, json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qrm"))
import ci  # noqa: E402
from identify import identify  # noqa: E402
from windows import pick as pick_windows, cut_result, ayah_spans, LEAD_S, TAIL_S  # noqa: E402
from build_props import make_job, probe_duration, CHAPTERS  # noqa: E402
import caption  # noqa: E402
from studio import process as process_sound, SOUNDS  # noqa: E402

WORK = ROOT / "work"
BOT_UPLOAD_MB = 20           # above this the preview goes up through Telethon (up to 2 GB)
MAX_VERTICAL_S = 180         # Reels and Shorts both allow up to 3 minutes
RECITER_AR, RECITER_EN, HANDLE = "القارئ خالد البلوشي", "Khalid Al-Baloushi", "@khalid_albaloushi_"
VIDEO_KINDS = {"video", "video_note", "document"}
NPX = "npx.cmd" if sys.platform == "win32" else "npx"


def new_id() -> str:
    import random, string
    return hex(int(time.time() * 1000))[2:] + "".join(random.choices(string.ascii_lowercase + string.digits, k=4))


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def prepare_background(chosen: dict, out: Path, layout: str, seconds: float) -> Path:
    raw = ci.download(chosen["chat_id"], chosen["msg_id"], WORK / "bg_raw" / chosen["id"])
    if layout == "horizontal":
        vf = "crop='min(iw,ih*16/9)':'min(ih,iw*9/16)',scale=1920:1080:flags=lanczos,fps=30,format=yuv420p"
    else:
        vf = "crop='min(iw,ih*9/16)':'min(ih,iw*16/9)',scale=1080:1920:flags=lanczos,fps=30,format=yuv420p"
    # long videos loop the clip in Remotion, so only the first 75 s are needed
    ffmpeg("-i", str(raw), "-an", "-t", str(min(75, seconds + 1)), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", str(out))
    return out


def choose_background(avoid: str | None, duration: float, wanted: str = "auto") -> dict | None:
    if wanted == "none":
        return None
    bgs = ci.worker("GET", "bgs") or []
    if wanted not in ("auto", ""):
        chosen = [b for b in bgs if b["id"] == wanted]
        if chosen:
            return chosen[0]
    pool = [b for b in bgs if b["id"] != avoid] or bgs
    if not pool:
        return None
    pool.sort(key=lambda b: (b.get("last_used") or "", 0 if (b.get("duration") or 0) >= duration else 1, b.get("uses", 0)))
    return pool[0]


def render(props: Path, out: Path, composition: str) -> None:
    subprocess.run([NPX, "remotion", "render", composition, str(out), f"--props={props}", "--crf=23", "--log=error"],
                   cwd=ROOT / "template", check=True)


def review_buttons(reel_id: str, fmt: str, sound: str = "studio") -> list[list[dict]]:
    rows = [[{"text": "✅ Approve", "callback_data": f"ok:{reel_id}"}, {"text": "❌ Reject", "callback_data": f"no:{reel_id}"}],
            []]
    if fmt != "footage":
        rows[1].append({"text": "🔁 New background", "callback_data": f"bg:{reel_id}"})
    if fmt == "parts":
        rows[1].append({"text": "✂️ Other part", "callback_data": f"nx:{reel_id}"})
    labels = {"studio": "🎙 Studio 1", "studio2": "🎙 Studio 2", "original": "🔈 Original"}
    rows.append([{"text": labels[o], "callback_data": f"snd:{reel_id}:{o}"} for o in labels if o != sound])
    return [r for r in rows if r]


def whole_window(result: dict[int, list], audio_s: float) -> dict:
    spans = ayah_spans(result)
    confs = [x for *_, c in spans for x in c]
    start, end = max(0.0, spans[0][1] - LEAD_S), min(audio_s, spans[-1][2] + TAIL_S)
    return {"from": spans[0][0], "to": spans[-1][0], "start": round(start, 2), "end": round(end, 2),
            "duration": round(end - start, 2), "mean_conf": round(sum(confs) / len(confs), 3),
            "low_share": round(sum(1 for x in confs if x < 0.5) / len(confs), 3)}


def range_window(result: dict[int, list], audio_s: float, first: int, last: int) -> dict | None:
    sub = {a: w for a, w in result.items() if first <= a <= last}
    return whole_window(sub, audio_s) if sub else None


SOUND_NAMES = {"studio": "🎙 Studio 1", "studio2": "🎙 Studio 2", "original": "🔈 Original"}


def sound_preview(job: dict, src: Path, result: dict, audio_s: float, sound: str, work: Path) -> None:
    """~45 s of the chosen sound, starting at the first ayah, with buttons to keep it or try another."""
    audio = work / f"sound_{sound}.wav"
    if not audio.exists():
        process_sound(src, audio, sound)
    spans = ayah_spans(result)
    start = max(0.0, spans[0][1] - 0.4)
    clip = work / f"preview_{sound}.m4a"
    dur = min(45.0, audio_s - start)
    ffmpeg("-ss", f"{start:.2f}", "-t", f"{dur:.2f}", "-i", str(audio), "-af", f"afade=t=out:st={max(0, dur - 1.5):.2f}:d=1.5",
           "-c:a", "aac", "-b:a", "192k", str(clip))
    ch = CHAPTERS[str(job["surah"])]
    a0, a1 = spans[0][0], spans[-1][0]
    rng = f"{a0}–{a1}" if a0 != a1 else f"{a0}"
    buttons = [[{"text": "✅ Use this sound", "callback_data": f"pvok:{job['id']}"}],
               [{"text": SOUND_NAMES[o], "callback_data": f"s1:{job['id']}:{o}"} for o in SOUND_NAMES if o != sound]]
    ci.send_audio(clip, f"🎧 <b>{SOUND_NAMES[sound]}</b> preview\nFound: Surah {ch['en']} ({ch['ar']}) {job['surah']}:{rng}",
                  buttons, reply_to=job["msg_id"], title=f"{SOUND_NAMES[sound]} preview", chat_id=job["chat_id"])
    ci.worker("PATCH", f"job/{job['id']}", {"status": "sound_preview_ready", "sound": sound})
    print(f"sound preview sent: {sound}, surah {job['surah']} {rng}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--action", default="new", choices=["new", "other", "newbg", "range", "newsound", "soundpreview"])
    ap.add_argument("--bg", default="auto", help="auto (library), none (plain dark) or a background id")
    ap.add_argument("--format", default="parts", choices=["parts", "vertical_full", "long", "footage", ""])
    ap.add_argument("--sound", default="", choices=["", *SOUNDS])
    ap.add_argument("--reel-id", default="")
    ap.add_argument("--from", dest="first", type=int, default=0)
    ap.add_argument("--to", dest="last", type=int, default=0)
    args = ap.parse_args()
    fmt = args.format or "parts"
    t0 = time.time()

    settings = ci.worker("GET", "settings") or {}
    style = settings.get("style", "A")
    sound = args.sound or settings.get("sound", "studio")
    job = ci.worker("GET", f"job/{args.job_id}")
    if not job:
        sys.exit("job not found")
    work = WORK / args.job_id
    work.mkdir(parents=True, exist_ok=True)
    src = ci.download(job["chat_id"], job["msg_id"], work / "source")
    audio_s = probe_duration(src)

    stored = ci.worker("GET", f"result/{args.job_id}") if job.get("windows") is not None else None
    if stored:
        result = {int(k): v for k, v in stored.items()}
    else:
        wav = work / "audio16k.wav"
        ffmpeg("-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(wav))
        found = identify(wav)
        if not found["best"]:
            ci.worker("PATCH", f"job/{args.job_id}", {"status": "no_recitation", "reason": found["reason"]})
            buttons = ([[{"text": "🎞 Use it as a background", "callback_data": f"addbg:{args.job_id}"}]]
                       if job["kind"] in VIDEO_KINDS else [])
            ci.say(f"🔍 No Quran recitation found in this file ({found['reason']}).",
                   reply_to_message_id=job["msg_id"], chat_id=job["chat_id"], reply_markup={"inline_keyboard": buttons})
            return
        best, result = found["best"], found["result"]
        windows = pick_windows(best["surah"], result, audio_s)
        ci.worker("PUT", f"result/{args.job_id}", {str(k): v for k, v in result.items()})
        job = ci.worker("PATCH", f"job/{args.job_id}", {
            "status": "analysed", "surah": best["surah"], "score": best["score"], "ayahs": best["ayahs_found"],
            "windows": windows, "next_window": 0, "duration": audio_s})

    surah, score, windows = job["surah"], job["score"], job["windows"]
    if args.action == "soundpreview":
        return sound_preview(job, src, result, audio_s, sound, work)
    avoid_bg, w_index = None, None
    old = ci.worker("GET", f"reel/{args.reel_id}") if args.reel_id else None

    if args.action in {"newbg", "newsound"}:
        fmt, w, w_index = old.get("format", "parts"), old["window"], old.get("window_index")
        avoid_bg = old.get("bg_id") if args.action == "newbg" else None
        if args.action == "newbg":
            sound = old.get("sound", sound)
    elif args.action == "range":
        w = range_window(result, audio_s, args.first, args.last)
        if not w:
            ci.say(f"Ayahs {args.first}–{args.last} are not in this recording.", reply_to_message_id=job["msg_id"], chat_id=job["chat_id"])
            return
        if w["duration"] > MAX_VERTICAL_S and fmt != "long":
            ci.say(f"Ayahs {args.first}–{args.last} run {w['duration']:.0f} s, more than the 3-minute limit for Reels "
                   "and Shorts. Ask for a shorter range or the horizontal video.", reply_to_message_id=job["msg_id"], chat_id=job["chat_id"])
            return
    elif fmt in {"vertical_full", "long", "footage"}:
        w = whole_window(result, audio_s)
        if fmt == "footage" and job["kind"] not in VIDEO_KINDS:
            ci.say("🎥 This recording has no video, so I'm using a background clip instead.",
                   reply_to_message_id=job["msg_id"], chat_id=job["chat_id"])
            fmt = "vertical_full"
        if fmt == "footage" and w["duration"] > MAX_VERTICAL_S:
            w_index = job.get("next_window", 0) if job.get("next_window", 0) < len(windows) else 0
            w = windows[w_index]
        if fmt == "vertical_full" and w["duration"] > MAX_VERTICAL_S:
            ci.say(f"This recording runs {w['duration']:.0f} s, longer than 3 minutes, so it can't be one Reel/Short. "
                   "Making the best 30–60 s part instead.", reply_to_message_id=job["msg_id"], chat_id=job["chat_id"])
            fmt = "parts"
    if fmt == "parts" and args.action in {"new", "other"}:
        w_index = job.get("next_window", 0)
        if w_index >= len(windows):
            ci.say("✂️ No more parts left in this recording. Send another one.", reply_to_message_id=job["msg_id"], chat_id=job["chat_id"])
            return
        w = windows[w_index]

    layout = "horizontal" if fmt == "long" else "vertical"
    composition = "QuranLong" if fmt == "long" else "QuranReel"
    footage = fmt == "footage"
    bg_meta = None if footage else choose_background(avoid_bg, w["duration"], args.bg if args.action == "new" else "auto")
    bg_path = prepare_background(bg_meta, work / f"bg_{bg_meta['id']}_{layout}.mp4", layout, w["duration"]) if bg_meta else None
    if bg_meta:
        ci.worker("PATCH", "bgs", {"id": bg_meta["id"], "uses": bg_meta.get("uses", 0) + 1,
                                   "last_used": time.strftime("%Y-%m-%dT%H:%M:%S")})

    # sound: processed once per recording and sound, then cut to the window like the original audio
    audio = work / f"sound_{sound}.wav"
    if not audio.exists():
        process_sound(src, audio, sound)

    reel_id = new_id()
    cut = cut_result(result, w)
    props = make_job(f"{args.job_id}_{reel_id}", audio, w["start"], w["end"], bg_path, surah, cut, score, style,
                     RECITER_AR, HANDLE, layout, footage=src if footage else None,
                     text_style="pill" if footage else "center")
    out = work / f"{reel_id}.mp4"
    render(props, out, composition)

    starts = [(a, min(x[1] for x in ws) / 1000) for a, ws in sorted(cut.items())]
    caps = caption.build(surah, w["from"], w["to"], RECITER_AR, RECITER_EN, HANDLE,
                         "long" if fmt == "long" else ("vertical_full" if fmt == "vertical_full" else "short"), starts)
    p = json.loads(props.read_text(encoding="utf-8"))
    low = sorted({s["ayah"] for s in p["segments"] if s["minConf"] < 0.5})
    ch = CHAPTERS[str(surah)]
    kind = {"parts": "Reel / Short", "vertical_full": "Reel / Short (full)", "long": "YouTube video (horizontal)",
            "footage": "Reel / Short (original footage)"}[fmt]
    sound_label = SOUND_NAMES[sound]
    mins = f"{int(w['duration'] // 60)}:{int(w['duration'] % 60):02d}"
    rng = f"{w['from']}–{w['to']}" if w["from"] != w["to"] else f"{w['from']}"
    review = (f"<b>Surah {ch['en']} ({ch['ar']})</b> {surah}:{rng} · {mins} · {kind}"
              + (f"\nPart {w_index + 1} of {len(windows)}" if fmt == "parts" and w_index is not None else "")
              + f" · confidence {score:.2f} · {sound_label}"
              + (f"\n⚠️ Check ayah {', '.join(map(str, low))}: some words were hard to hear." if low else "")
              + ("\nℹ️ No background clips yet: send videos with the caption bg." if not bg_meta and not footage else ""))
    size_mb = out.stat().st_size / 1e6
    buttons = review_buttons(reel_id, fmt, sound)
    if size_mb > BOT_UPLOAD_MB:
        sent = ci.send_video_big(out, review, buttons, reply_to=job["msg_id"], duration=w["duration"], chat_id=job["chat_id"],
                                 width=1920 if layout == "horizontal" else 1080, height=1080 if layout == "horizontal" else 1920)
    else:
        sent = ci.send_video(out, review, buttons, reply_to=job["msg_id"], duration=w["duration"], chat_id=job["chat_id"],
                             width=1920 if layout == "horizontal" else 1080, height=1080 if layout == "horizontal" else 1920)
    cap_text = ((f"📝 <b>Instagram caption</b>\n{caps['ig_caption']}\n\n" if caps["ig_caption"] else "")
                + f"▶️ <b>YouTube title</b>\n{caps['yt_title']}\n\n<i>Reply in chat to change a caption, e.g. "
                  "“make the Instagram caption shorter”.</i>")
    cap_msg = ci.say(cap_text[:4000], chat_id=job["chat_id"], reply_to_message_id=sent["message_id"])

    ci.worker("PUT", f"reel/{reel_id}", {
        "id": reel_id, "job": args.job_id, "format": fmt, "layout": layout, "window_index": w_index, "window": w,
        "surah": surah, "surah_en": ch["en"], "from": w["from"], "to": w["to"], "duration": w["duration"],
        "bg_id": bg_meta["id"] if bg_meta else None, "chat_id": sent["chat"]["id"], "preview_msg_id": sent["message_id"],
        "caption_msg_id": cap_msg["message_id"], "status": "preview", "size_mb": round(size_mb, 1), "sound": sound,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"), **caps})
    patch = {"reels": job.get("reels", []) + [reel_id], "last_reel": reel_id}
    if fmt in {"parts", "footage"} and args.action in {"new", "other"} and w_index is not None:
        patch["next_window"] = w_index + 1
    ci.worker("PATCH", f"job/{args.job_id}", patch)
    print(f"preview sent: {fmt} surah {surah} {w['from']}-{w['to']}, {size_mb:.1f} MB, {time.time() - t0:.0f}s")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # tell the admin, then fail the job
        try:
            ci.say_all(f"⚠️ The render failed: {type(e).__name__}. See the GitHub Actions log.")
        finally:
            raise
