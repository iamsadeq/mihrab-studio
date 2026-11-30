"""Helpers for the GitHub Actions jobs: the Worker's internal API, the Telegram Bot API, and Telethon
downloads (Telethon logs in with the bot token, so files up to 2 GB can be fetched; the Bot API stops at 20 MB).

Environment: BOT_TOKEN, ADMIN_CHAT_ID, TELEGRAM_API_ID, TELEGRAM_API_HASH, and either WORKER_URL or
CF_ACCOUNT_ID + CF_API_TOKEN (the URL is then looked up). INTERNAL_SECRET defaults to a value derived from
BOT_TOKEN, the same way the deploy workflow derives it, so it never has to be stored.
Nothing here prints tokens, chat ids or file names to the (public) Actions log.
"""
from __future__ import annotations
import json, os, urllib.request
from pathlib import Path

import requests


def env(name: str) -> str:
    v = os.environ.get(name, "")
    if not v:
        raise SystemExit(f"missing secret: {name}")
    return v


# ── Worker internal API ──────────────────────────────────────────────

WORKER_NAME = "mihrab-bot"
_url_cache: list[str] = []


def internal_secret() -> str:
    import hashlib
    return os.environ.get("INTERNAL_SECRET") or hashlib.sha256(("internal:" + env("BOT_TOKEN")).encode()).hexdigest()[:48]


def with_retry(call, tries: int = 4):
    """Retry a request on connection errors and 5xx answers (Cloudflare's API once returned a 500 mid-render)."""
    import time
    for attempt in range(tries):
        try:
            r = call()
            if r.status_code < 500 or attempt == tries - 1:
                return r
            print(f"HTTP {r.status_code}, retrying ({attempt + 1}/{tries - 1})")
        except requests.RequestException as e:
            if attempt == tries - 1:
                raise
            print(f"{type(e).__name__}, retrying ({attempt + 1}/{tries - 1})")
        time.sleep(3 * 2 ** attempt)


def worker_url() -> str:
    if os.environ.get("WORKER_URL"):
        return os.environ["WORKER_URL"].rstrip("/")
    if not _url_cache:
        r = with_retry(lambda: requests.get(
            f"https://api.cloudflare.com/client/v4/accounts/{env('CF_ACCOUNT_ID')}/workers/subdomain",
            headers={"Authorization": f"Bearer {env('CF_API_TOKEN')}"}, timeout=30))
        r.raise_for_status()
        _url_cache.append(f"https://{WORKER_NAME}.{r.json()['result']['subdomain']}.workers.dev")
    return _url_cache[0]


def worker(method: str, path: str, body: dict | list | None = None):
    url = worker_url() + "/internal/" + path.lstrip("/")
    r = with_retry(lambda: requests.request(method, url, headers={"X-Internal-Secret": internal_secret()},
                                            json=body, timeout=30))
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


# ── Telegram Bot API ─────────────────────────────────────────────────

def bot(method: str, files: dict | None = None, **params):
    url = f"https://api.telegram.org/bot{env('BOT_TOKEN')}/{method}"
    if files:
        data = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()}
        r = requests.post(url, data=data, files=files, timeout=300)
    else:
        r = with_retry(lambda: requests.post(url, json=params, timeout=60))
    out = r.json()
    if not out.get("ok"):
        raise RuntimeError(f"telegram {method}: {out.get('description')}")
    return out["result"]


def say(text: str, **extra):
    return bot("sendMessage", chat_id=env("ADMIN_CHAT_ID"), text=text, parse_mode="HTML", **extra)


BOT_API_MAX_MB = 20     # the Bot API timed out uploading ~30-45 MB previews from GitHub; bigger files go via Telethon


def send_video(path: Path, caption: str, buttons: list[list[dict]], reply_to: int | None = None, duration: float = 0,
               width: int = 1080, height: int = 1920):
    """Small files: Bot API. Big files, or a Bot API upload that fails: Telethon (MTProto, up to 2 GB)."""
    if path.stat().st_size / 1e6 > BOT_API_MAX_MB:
        return send_video_big(path, caption, buttons, reply_to, duration, width, height)
    try:
        with open(path, "rb") as f:
            params = dict(chat_id=env("ADMIN_CHAT_ID"), caption=caption, parse_mode="HTML", supports_streaming="true",
                          width=width, height=height, duration=int(duration), reply_markup={"inline_keyboard": buttons})
            if reply_to:
                params["reply_to_message_id"] = reply_to
            return bot("sendVideo", files={"video": (path.name, f, "video/mp4")}, **params)
    except (requests.RequestException, RuntimeError) as e:
        print(f"Bot API upload failed ({type(e).__name__}); retrying with Telethon")
        return send_video_big(path, caption, buttons, reply_to, duration, width, height)


def send_audio(path: Path, caption: str, buttons: list[list[dict]], reply_to: int | None = None, title: str = ""):
    """Bot API audio upload (up to 50 MB) with inline buttons."""
    with open(path, "rb") as f:
        params = dict(chat_id=env("ADMIN_CHAT_ID"), caption=caption, parse_mode="HTML", title=title,
                      reply_markup={"inline_keyboard": buttons})
        if reply_to:
            params["reply_to_message_id"] = reply_to
        return bot("sendAudio", files={"audio": (path.name, f, "audio/mp4")}, **params)


def send_video_big(path: Path, caption: str, buttons: list[list[dict]], reply_to: int | None = None,
                   duration: float = 0, width: int = 1920, height: int = 1080):
    """Telethon upload (up to 2 GB) with the same inline buttons. Returns a Bot-API-shaped dict."""
    import asyncio
    from telethon import TelegramClient, Button
    from telethon.sessions import StringSession
    from telethon.tl.types import DocumentAttributeVideo

    async def run():
        client = TelegramClient(StringSession(), int(env("TELEGRAM_API_ID")), env("TELEGRAM_API_HASH"))
        await client.start(bot_token=env("BOT_TOKEN"))
        try:
            rows = [[Button.inline(b["text"], b["callback_data"].encode()) for b in row] for row in buttons]
            msg = await client.send_file(int(env("ADMIN_CHAT_ID")), str(path), caption=caption, parse_mode="html",
                                         buttons=rows, reply_to=reply_to, supports_streaming=True,
                                         attributes=[DocumentAttributeVideo(int(duration), width, height,
                                                                            supports_streaming=True)])
            return {"message_id": msg.id, "chat": {"id": int(env("ADMIN_CHAT_ID"))}}
        finally:
            await client.disconnect()

    return asyncio.run(run())


# ── Telethon download (any size) ─────────────────────────────────────

def download(chat_id: int, msg_id: int, out: Path) -> Path:
    """Download the media of a message in the bot's chat, by message id."""
    import asyncio
    from telethon import TelegramClient
    from telethon.sessions import StringSession

    async def run() -> Path:
        client = TelegramClient(StringSession(), int(env("TELEGRAM_API_ID")), env("TELEGRAM_API_HASH"))
        await client.start(bot_token=env("BOT_TOKEN"))
        try:
            msg = await client.get_messages(int(chat_id), ids=int(msg_id))
            if not msg or not msg.media:
                raise SystemExit("the message or its media is gone")
            out.parent.mkdir(parents=True, exist_ok=True)
            path = await client.download_media(msg, file=str(out))
            return Path(path)
        finally:
            await client.disconnect()

    return asyncio.run(run())
