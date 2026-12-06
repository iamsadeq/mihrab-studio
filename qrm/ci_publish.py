"""GitHub Actions publish job (publish.yml): post one approved reel.

    python qrm/ci_publish.py --reel-id ID

Where each format goes:
- parts / vertical_full (9:16, ≤ 3 min): Instagram Reels + YouTube Shorts
- long (16:9): YouTube only. Instagram crops landscape video; its reels come from the same recording.

The video comes back from the Telegram preview message (Telethon), so no file hosting is needed:
- Instagram: resumable upload to rupload.facebook.com, no public URL.
- YouTube: Data API v3 resumable upload.

Other rules:
- Instagram token: the first one comes from the IG_ACCESS_TOKEN secret. It is refreshed when older than 30 days
  (long-lived tokens last 60), and the new one is kept in the Worker's KV, because a workflow can't rewrite a
  GitHub secret.
- YouTube privacy: repo variable YT_PRIVACY (default public). Unverified Google API projects are forced to private
  until the YouTube API audit passes.
- A platform without its secrets is skipped, and a platform already posted is never posted again.
- The reel leaves the queue only when every target platform has it.
"""
from __future__ import annotations
import argparse, os, sys, time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qrm"))
import ci  # noqa: E402

IG_HOST = os.environ.get("IG_API_HOST") or "graph.instagram.com"   # graph.facebook.com for Facebook-login tokens
IG_VER = os.environ.get("IG_GRAPH_VERSION") or "v23.0"
REFRESH_AFTER_DAYS = 30


def ig_token() -> str:
    stored = ci.worker("GET", "ig_token") or {}
    token = stored.get("token") or ci.env("IG_ACCESS_TOKEN")
    since = stored.get("refreshed_at")
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(since)).days if since else REFRESH_AFTER_DAYS
    if age >= REFRESH_AFTER_DAYS and IG_HOST == "graph.instagram.com":
        r = requests.get("https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=30)
        if r.ok and r.json().get("access_token"):
            token = r.json()["access_token"]
            ci.worker("PUT", "ig_token", {"token": token, "refreshed_at": datetime.now(timezone.utc).isoformat()})
        else:
            ci.say_all_t("p_token")
    return token


def post_instagram(video: Path, caption: str) -> str:
    uid, token = ci.env("IG_USER_ID"), ig_token()
    base = f"https://{IG_HOST}/{IG_VER}"
    r = requests.post(f"{base}/{uid}/media", timeout=60, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption, "share_to_feed": "true",
        "access_token": token})
    r.raise_for_status()
    container = r.json()["id"]
    size = video.stat().st_size
    with open(video, "rb") as f:
        up = requests.post(f"https://rupload.facebook.com/ig-api-upload/{IG_VER}/{container}", timeout=900, data=f,
                           headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})
    up.raise_for_status()
    for _ in range(90):                                   # up to ~15 minutes of processing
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


def post_youtube(video: Path, title: str, description: str, tags: list[str], short: bool) -> str:
    tok = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": ci.env("YT_CLIENT_ID"), "client_secret": ci.env("YT_CLIENT_SECRET"),
        "refresh_token": ci.env("YT_REFRESH_TOKEN"), "grant_type": "refresh_token"}).json()["access_token"]
    privacy = os.environ.get("YT_PRIVACY") or "public"
    meta = {"snippet": {"title": title, "description": description, "categoryId": "22", "tags": tags[:15],
                        "defaultAudioLanguage": "ar"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    init = requests.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                         json=meta, timeout=60, headers={"Authorization": f"Bearer {tok}",
                                                         "X-Upload-Content-Type": "video/mp4",
                                                         "X-Upload-Content-Length": str(video.stat().st_size)})
    init.raise_for_status()
    with open(video, "rb") as f:
        up = requests.put(init.headers["Location"], data=f, timeout=3600,
                          headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"})
    up.raise_for_status()
    body = up.json()
    vid = body["id"]
    link = f"https://youtube.com/shorts/{vid}" if short else f"https://youtu.be/{vid}"
    status = body.get("status", {}).get("privacyStatus", privacy)
    return link + (" (private)" if status != "public" else "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reel-id", required=True)
    args = ap.parse_args()
    reel = ci.worker("GET", f"reel/{args.reel_id}")
    if not reel or reel.get("status") not in {"approved", "partly_posted", "publishing"}:
        ci.say_all_t("p_not_approved")
        ci.worker("DELETE", f"queue/{args.reel_id}")
        return
    fmt = reel.get("format", "parts")
    prof = ci.profile(reel)
    key = os.environ.get(prof.get("zernio_env") or "")
    if prof.get("publish") and key:
        os.environ["ZERNIO_API_KEY"] = key           # zernio.py reads this one
        return publish_with_zernio(reel, args.reel_id, fmt)
    if prof["key"] != ci.DEFAULT_PROFILE or not prof.get("publish"):
        # the direct IG/YT secrets belong to the default reciter: never post another reciter's video with them
        ci.worker("PATCH", f"reel/{args.reel_id}", {"status": "approved"})
        return
    targets = {"youtube": bool(os.environ.get("YT_REFRESH_TOKEN"))}
    if fmt != "long":
        targets["instagram"] = bool(os.environ.get("IG_USER_ID") and (os.environ.get("IG_ACCESS_TOKEN")
                                                                     or (ci.worker("GET", "ig_token") or {}).get("token")))
    if not any(targets.values()):
        ci.worker("PATCH", f"reel/{args.reel_id}", {"status": "approved"})
        ci.say_all_t("p_no_keys")
        return
    video = ci.download(reel["chat_id"], reel["preview_msg_id"], ROOT / "work" / "publish" / f"{args.reel_id}.mp4",
                        reel.get("preview_file_id"), (reel.get("size_mb") or 0) * 1e6)
    posted, errors = reel.get("posted", {}), []
    for name, enabled in targets.items():
        if not enabled or posted.get(name):
            continue
        try:
            posted[name] = (post_instagram(video, reel["ig_caption"]) if name == "instagram"
                            else post_youtube(video, reel["yt_title"], reel["yt_description"], reel.get("yt_tags", []),
                                              short=fmt != "long"))
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__} {str(e)[:160]}")
    done = all(posted.get(n) for n, en in targets.items() if en)
    ci.worker("PATCH", f"reel/{args.reel_id}", {"posted": posted, "status": "posted" if done else "partly_posted",
                                                "posted_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    if done:
        ci.worker("DELETE", f"queue/{args.reel_id}")
    links = "\n".join(f"• {k}: {v}" for k, v in posted.items())
    title = f"Surah {reel['surah_en']} {reel['surah']}:{reel['from']}–{reel['to']}"
    skipped = [n for n, en in targets.items() if not en]
    report(title, links, errors, "p_skipped", skipped)


def publish_with_zernio(reel: dict, reel_id: str, fmt: str) -> None:
    """Instagram + YouTube through Zernio (accounts connected in its dashboard). Horizontal videos go to YouTube only."""
    import zernio
    connected = zernio.accounts()
    wanted = ["youtube"] if fmt == "long" else ["instagram", "youtube"]
    posted = reel.get("posted", {})
    targets = {p: connected[p] for p in wanted if p in connected and not posted.get(p)}
    missing = [p for p in wanted if p not in connected]
    title = f"Surah {reel['surah_en']} {reel['surah']}:{reel['from']}–{reel['to']}"
    if not targets:
        if all(posted.get(p) for p in wanted if p in connected) and any(p in connected for p in wanted):
            ci.worker("DELETE", f"queue/{reel_id}")
            return
        ci.worker("PATCH", f"reel/{reel_id}", {"status": "approved"})
        ci.say_all_t("p_zernio_none", title=title)
        return
    video = ci.download(reel["chat_id"], reel["preview_msg_id"], ROOT / "work" / "publish" / f"{reel_id}.mp4",
                        reel.get("preview_file_id"), (reel.get("size_mb") or 0) * 1e6)
    url = zernio.upload(video)
    results = zernio.post(url, targets, reel, privacy=os.environ.get("YT_PRIVACY") or "public")
    errors = []
    for p, res in results.items():
        if res["status"] in {"published", "duplicate"}:
            posted[p] = res.get("url") or "posted"
        else:
            errors.append(f"{p}: {res['status']} {res.get('error') or ''}".strip())
    done = all(posted.get(p) for p in wanted if p in connected)
    ci.worker("PATCH", f"reel/{reel_id}", {"posted": posted, "status": "posted" if done else "partly_posted",
                                           "posted_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "via": "zernio"})
    if done:
        ci.worker("DELETE", f"queue/{reel_id}")
    links = "\n".join(f"• {k}: {v}" for k, v in posted.items())
    report(title, links, errors, "p_zernio_missing", missing)


def report(title: str, links: str, errors: list[str], note_key: str, note_items: list[str]) -> None:
    """The posting result to every admin, each in their own language."""
    for a in ci.admins():
        lang = ci.lang_of(a)
        note = ci.t(note_key, lang, list=", ".join(note_items)) if note_items else ""
        key = "p_partly" if errors else "p_posted"
        ci.say(ci.t(key, lang, title=title, links=links, errors="; ".join(errors), note=note), chat_id=a)



if __name__ == "__main__":
    main()
