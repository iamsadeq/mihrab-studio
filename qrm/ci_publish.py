"""GitHub Actions publish job (publish.yml): post one approved reel to Instagram and YouTube.

    python qrm/ci_publish.py --reel-id ID

The video comes back from the Telegram preview message (Telethon), so no file hosting is needed:
- Instagram: resumable upload (rupload.facebook.com), no public video URL.
- YouTube: Data API v3 resumable upload.

A platform without its secrets is skipped. A platform already posted is never posted again.
The reel leaves the queue only when every configured platform has it.
"""
from __future__ import annotations
import argparse, os, sys, time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qrm"))
import ci  # noqa: E402

IG_HOST = os.environ.get("IG_API_HOST") or "graph.instagram.com"   # graph.facebook.com for Facebook-login tokens
IG_VER = os.environ.get("IG_GRAPH_VERSION") or "v23.0"


def post_instagram(video: Path, caption: str) -> str:
    uid, token = ci.env("IG_USER_ID"), ci.env("IG_ACCESS_TOKEN")
    base = f"https://{IG_HOST}/{IG_VER}"
    r = requests.post(f"{base}/{uid}/media", timeout=60, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption, "share_to_feed": "true",
        "access_token": token})
    r.raise_for_status()
    container = r.json()["id"]
    size = video.stat().st_size
    with open(video, "rb") as f:
        up = requests.post(f"https://rupload.facebook.com/ig-api-upload/{IG_VER}/{container}", timeout=600, data=f,
                           headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})
    up.raise_for_status()
    for _ in range(60):                                   # up to ~10 minutes of processing
        st = requests.get(f"{base}/{container}", params={"fields": "status_code,status", "access_token": token},
                          timeout=30).json()
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"instagram processing: {st.get('status')}")
        time.sleep(10)
    else:
        raise RuntimeError("instagram processing timed out")
    pub = requests.post(f"{base}/{uid}/media_publish", data={"creation_id": container, "access_token": token}, timeout=60)
    pub.raise_for_status()
    media_id = pub.json()["id"]
    link = requests.get(f"{base}/{media_id}", params={"fields": "permalink", "access_token": token}, timeout=30).json()
    return link.get("permalink") or media_id


def post_youtube(video: Path, title: str, description: str) -> str:
    tok = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": ci.env("YT_CLIENT_ID"), "client_secret": ci.env("YT_CLIENT_SECRET"),
        "refresh_token": ci.env("YT_REFRESH_TOKEN"), "grant_type": "refresh_token"}).json()["access_token"]
    meta = {"snippet": {"title": title, "description": description, "categoryId": "22",
                        "tags": ["quran", "quran recitation", "قرآن", "تلاوة"]},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    init = requests.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                         json=meta, timeout=60, headers={"Authorization": f"Bearer {tok}",
                                                         "X-Upload-Content-Type": "video/mp4",
                                                         "X-Upload-Content-Length": str(video.stat().st_size)})
    init.raise_for_status()
    with open(video, "rb") as f:
        up = requests.put(init.headers["Location"], data=f, timeout=900,
                          headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"})
    up.raise_for_status()
    return f"https://youtube.com/shorts/{up.json()['id']}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reel-id", required=True)
    args = ap.parse_args()
    reel = ci.worker("GET", f"reel/{args.reel_id}")
    if not reel or reel.get("status") not in {"approved", "partly_posted"}:
        ci.say("⚠️ Today's reel is not approved any more; skipped.")
        ci.worker("DELETE", f"queue/{args.reel_id}")
        return
    platforms = {"instagram": bool(os.environ.get("IG_USER_ID") and os.environ.get("IG_ACCESS_TOKEN")),
                 "youtube": bool(os.environ.get("YT_REFRESH_TOKEN"))}
    if not any(platforms.values()):
        ci.say("⚠️ No Instagram or YouTube keys are set, so nothing was posted. The reel stays in the queue.")
        return
    video = ci.download(reel["chat_id"], reel["preview_msg_id"], ROOT / "work" / "publish" / f"{args.reel_id}.mp4")
    posted = reel.get("posted", {})
    errors = []
    for name, enabled in platforms.items():
        if not enabled or posted.get(name):
            continue
        try:
            posted[name] = (post_instagram(video, reel["ig_caption"]) if name == "instagram"
                            else post_youtube(video, reel["yt_title"], reel["yt_description"]))
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__} {str(e)[:120]}")
    done = all(posted.get(n) for n, en in platforms.items() if en)
    ci.worker("PATCH", f"reel/{args.reel_id}", {"posted": posted, "status": "posted" if done else "partly_posted",
                                                "posted_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    if done:
        ci.worker("DELETE", f"queue/{args.reel_id}")
    links = "\n".join(f"• {k}: {v}" for k, v in posted.items())
    title = f"Surah {reel['surah_en']} {reel['surah']}:{reel['from']}–{reel['to']}"
    if errors:
        ci.say(f"⚠️ {title}: partly posted.\n{links}\nFailed: " + "; ".join(errors) + "\nIt will retry with the next run.")
    else:
        ci.say(f"✅ Posted {title}\n{links}")


if __name__ == "__main__":
    main()
