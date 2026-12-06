"""Run the real CI render job locally with Telegram and the Worker replaced by in-memory fakes.

    python qrm/dry_run.py RECORDING [--bg CLIP] [--actions new,other,newbg] [--lang en|fa|ar]

Actions are "name[:sound[:extra]]": e.g. analyse, range:studio:9-11 (ayahs), batch:original:3 (three reels).

Checks the whole job flow (download → identify → windows → background → props → render → preview → state)
without any keys. Previews are copied to out/dry_run/.
"""
from __future__ import annotations
import argparse, json, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qrm"))
import ci  # noqa: E402

STATE: dict = {"bgs": []}
FILES: dict[tuple[int, int], Path] = {}
OUT = ROOT / "out" / "dry_run"
SENT: list[dict] = []


def fake_worker(method: str, path: str, body=None):
    parts = path.strip("/").split("/")
    kind, key = parts[0], (parts[1] if len(parts) > 1 else None)
    if kind == "bgs":
        if method == "GET":
            return STATE["bgs"]
        STATE["bgs"] = [{**b, **body} if b["id"] == body["id"] else b for b in STATE["bgs"]]
        return {"ok": True}
    if kind == "queue":
        return STATE.setdefault("queue", [])
    if kind == "settings":
        return STATE.get("settings", {"style": "A"})
    if kind == "lang":
        return {"lang": STATE.get("lang", "en")}
    if kind == "picker":
        job = STATE[f"job:{key}"]
        print(f"  [worker shows the ayah picker → {job.get('lang')}] surah {job.get('surah')} ({job.get('surah_en')}):",
              ", ".join(f"{w['from']}–{w['to']} ({w['duration']:.0f}s)" for w in job["windows"]))
        return {"ok": True}
    k = f"{kind}:{key}"
    if method == "GET":
        return STATE.get(k)
    if method == "PUT":
        STATE[k] = body
        return {"ok": True}
    if method == "PATCH":
        STATE[k] = {**STATE.get(k, {}), **body}
        return STATE[k]


def fake_download(chat_id, msg_id, out: Path, file_id=None, size=0) -> Path:
    src = FILES[(int(chat_id), int(msg_id))]
    dst = out.with_suffix(src.suffix)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    return dst


def fake_send_audio(path, caption, buttons, reply_to=None, title="", chat_id=None):
    OUT.mkdir(parents=True, exist_ok=True)
    dst = OUT / Path(path).name
    shutil.copyfile(path, dst)
    print(f"  [bot sends audio → chat {chat_id}] {dst.name} ({dst.stat().st_size / 1e6:.1f} MB) buttons={[b['text'] for r in buttons for b in r]} | {caption.replace(chr(10), ' | ')}")
    return {"message_id": 900, "chat": {"id": 1}}


def fake_say(text, chat_id=None, **extra):
    print(f"  [bot says → chat {chat_id}]", text.replace("\n", " | "), "| buttons:", extra.get("reply_markup", {}).get("inline_keyboard"))
    return {"message_id": 0, "chat": {"id": 1}}


def fake_send_video(path: Path, caption: str, buttons, reply_to=None, duration=0, width=1080, height=1920, chat_id=None):
    OUT.mkdir(parents=True, exist_ok=True)
    n = len(SENT) + 1
    dst = OUT / f"preview_{n}.mp4"
    shutil.copyfile(path, dst)
    SENT.append({"file": str(dst), "caption": caption, "buttons": buttons})
    print(f"  [bot sends video {width}x{height} → chat {chat_id}] {dst.name} buttons={[b['text'] for r in buttons for b in r]} ({dst.stat().st_size / 1e6:.1f} MB) | {caption.replace(chr(10), ' | ')}")
    return {"message_id": 1000 + n, "chat": {"id": 1}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("recording", type=Path)
    ap.add_argument("--bg", type=Path, action="append", default=[])
    ap.add_argument("--actions", default="new")
    ap.add_argument("--format", default="parts")
    ap.add_argument("--bg-choice", default="auto", help="auto | none | a background id")
    ap.add_argument("--chat", type=int, default=1, help="pretend the recording came from this chat")
    ap.add_argument("--lang", default="en", choices=["en", "fa", "ar"])
    ap.add_argument("--profile", default="khalid", help="reciter profile key (workers/bot/src/profiles.json)")
    args = ap.parse_args()
    ci.worker, ci.download, ci.say, ci.send_video = fake_worker, fake_download, fake_say, fake_send_video
    ci.send_video_big = fake_send_video
    ci.send_audio = fake_send_audio
    ci.say_all = lambda text, **extra: fake_say(text, chat_id="ALL", **extra)
    ci.say_all_t = lambda key, **v: fake_say(ci.t(key, args.lang, **v), chat_id="ALL")
    STATE["lang"] = args.lang
    import ci_render
    ci_render.ci = ci

    FILES[(args.chat, 1)] = args.recording.resolve()
    kind = "video" if args.recording.suffix.lower() in {".mp4", ".mov"} else "audio"
    STATE["job:dry"] = {"id": "dry", "chat_id": args.chat, "msg_id": 1, "kind": kind, "file_name": args.recording.name,
                        "status": "queued", "windows": None, "next_window": 0, "reels": [], "lang": args.lang, "profile": args.profile}
    for i, bg in enumerate(args.bg, start=2):
        FILES[(1, i)] = bg.resolve()
        STATE["bgs"].append({"id": f"bg{i}", "chat_id": 1, "msg_id": i, "name": bg.name, "duration": 15, "uses": 0,
                             "last_used": None})

    for action in args.actions.split(","):
        action, _, rest = action.partition(":")               # e.g. newsound:studio2, range:studio:9-11, batch::3
        sound, _, extra = rest.partition(":")
        reel_id = STATE["job:dry"]["reels"][-1] if action in {"newbg", "newsound"} and STATE["job:dry"]["reels"] else ""
        print(f"\n== action: {action} {sound}")
        sys.argv = ["ci_render", "--job-id", "dry", "--action", action, "--reel-id", reel_id, "--format", args.format,
                    "--sound", sound, "--bg", args.bg_choice]
        if action == "range" and extra:
            a, _, b = extra.partition("-")
            sys.argv += ["--from", a, "--to", b or a]
        if action == "batch" and extra:
            sys.argv += ["--count", extra]
        ci_render.main()
    job = STATE["job:dry"]
    print("\njob:", json.dumps({k: job[k] for k in ("status", "surah", "score", "next_window", "reels") if k in job}))
    for k, v in STATE.items():
        if k.startswith("reel:"):
            print(k, {x: v.get(x) for x in ("format", "surah", "from", "to", "window_index", "bg_id", "status")}, "| yt:", v["yt_title"])
    print("bgs:", [(b["id"], b["uses"]) for b in STATE["bgs"]])


if __name__ == "__main__":
    main()
