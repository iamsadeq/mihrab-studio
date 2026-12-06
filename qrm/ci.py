"""Helpers for the GitHub Actions jobs: the Worker's internal API, the Telegram Bot API, and Telethon
downloads (Telethon logs in with the bot token, so files up to 2 GB can be fetched; the Bot API stops at 20 MB).

Environment: BOT_TOKEN, ADMIN_CHAT_ID (one id, or several comma-separated), TELEGRAM_API_ID, TELEGRAM_API_HASH,
and either WORKER_URL or
CF_ACCOUNT_ID + CF_API_TOKEN (the URL is then looked up). INTERNAL_SECRET defaults to a value derived from
BOT_TOKEN, the same way the deploy workflow derives it, so it never has to be stored.
Nothing here prints tokens, chat ids or file names to the (public) Actions log.
"""
from __future__ import annotations
import json, os, re, urllib.request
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


# ── Reciter profiles (workers/bot/src/profiles.json, shared with the bot) ──

PROFILES_FILE = Path(__file__).resolve().parent.parent / "workers" / "bot" / "src" / "profiles.json"
DEFAULT_PROFILE = "khalid"


def profile(record: dict | None) -> dict:
    """The reciter profile of a job or reel ({"key": ..., "reciter_ar": ..., ...}); Khalid for old records."""
    all_ = {k: v for k, v in json.loads(PROFILES_FILE.read_text(encoding="utf-8")).items() if not k.startswith("_")}
    key = (record or {}).get("profile")
    key = key if key in all_ else DEFAULT_PROFILE
    return {"key": key, **all_[key]}


# ── LLM (OpenRouter) ─────────────────────────────────────────────────
# Free models only (user's call, 4 Dec 2026), the last one OpenRouter's own free router. OpenRouter falls through the "models" list when a model is retired or down
# (google/gemini-2.5-flash was retired on 3 Dec 2026 and broke the chat). OPENROUTER_MODEL (repo variable) wins.
LLM_MODELS = ["google/gemma-4-31b-it:free", "nvidia/nemotron-3-ultra-550b-a55b:free", "openrouter/free"]


def llm_models() -> dict:
    """{"model": ..., "models": [...]} for an OpenRouter chat request."""
    first = os.environ.get("OPENROUTER_MODEL") or LLM_MODELS[0]
    return {"model": first, "models": [first] + [m for m in LLM_MODELS if m != first][:2]}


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


def admins() -> list[str]:
    return [x for x in re.split(r"[\s,]+", env("ADMIN_CHAT_ID")) if x]


def say(text: str, chat_id: int | str | None = None, **extra):
    """To one chat (the user who sent the recording); default: the first admin."""
    return bot("sendMessage", chat_id=chat_id or admins()[0], text=text, parse_mode="HTML", **extra)


def say_all(text: str, **extra):
    """To every admin (posting reports, failures nobody else would see)."""
    out = None
    for a in admins():
        out = say(text, chat_id=a, **extra)
    return out


# ── Language (the same texts as the bot: workers/bot/src/i18n.json) ──

I18N_FILE = Path(__file__).resolve().parent.parent / "workers" / "bot" / "src" / "i18n.json"
_strings: dict = {}
_langs: dict[str, str] = {}


def t(key: str, lang: str = "en", **vars) -> str:
    """One message in the user's language (en / fa / ar); {name} placeholders filled from vars."""
    if not _strings:
        _strings.update(json.loads(I18N_FILE.read_text(encoding="utf-8")))
    entry = _strings.get(key) or {}
    text = entry.get(lang) or entry.get("en") or key
    return re.sub(r"\{(\w+)\}", lambda m: str(vars[m.group(1)]) if m.group(1) in vars else m.group(0), text)


def lang_of(chat_id) -> str:
    """The language a user picked in the bot (cached per run); English if unknown."""
    key = str(chat_id)
    if key not in _langs:
        try:
            _langs[key] = (worker("GET", f"lang/{key}") or {}).get("lang") or "en"
        except Exception:
            _langs[key] = "en"
    return _langs[key]


def say_all_t(key: str, **vars):
    """say_all, but each admin gets the message in their own language."""
    out = None
    for a in admins():
        out = say(t(key, lang_of(a), **vars), chat_id=a)
    return out


BOT_API_MAX_MB = 20     # the Bot API timed out uploading ~30-45 MB previews from GitHub; bigger files go via Telethon


def send_video(path: Path, caption: str, buttons: list[list[dict]], reply_to: int | None = None, duration: float = 0,
               width: int = 1080, height: int = 1920, chat_id: int | str | None = None):
    """Small files: Bot API. Big files, or a Bot API upload that fails: Telethon (MTProto, up to 2 GB)."""
    if path.stat().st_size / 1e6 > BOT_API_MAX_MB:
        return send_video_big(path, caption, buttons, reply_to, duration, width, height, chat_id)
    try:
        with open(path, "rb") as f:
            params = dict(chat_id=chat_id or admins()[0], caption=caption, parse_mode="HTML", supports_streaming="true",
                          width=width, height=height, duration=int(duration), reply_markup={"inline_keyboard": buttons})
            if reply_to:
                params["reply_to_message_id"] = reply_to
            return bot("sendVideo", files={"video": (path.name, f, "video/mp4")}, **params)
    except (requests.RequestException, RuntimeError) as e:
        print(f"Bot API upload failed ({type(e).__name__}); retrying with Telethon")
        return send_video_big(path, caption, buttons, reply_to, duration, width, height, chat_id)


def send_audio(path: Path, caption: str, buttons: list[list[dict]], reply_to: int | None = None, title: str = "",
               chat_id: int | str | None = None):
    """Bot API audio upload (up to 50 MB) with inline buttons."""
    with open(path, "rb") as f:
        params = dict(chat_id=chat_id or admins()[0], caption=caption, parse_mode="HTML", title=title,
                      reply_markup={"inline_keyboard": buttons})
        if reply_to:
            params["reply_to_message_id"] = reply_to
        return bot("sendAudio", files={"audio": (path.name, f, "audio/mp4")}, **params)


# ── Telethon (MTProto): files over the Bot API's 20 MB, up to 2 GB ──
# Telegram rate-limits bot logins (ImportBotAuthorization): a couple of dozen quick logins and it asks to wait ~45 min.
# So each run logs in at most once and keeps that client, and small files go through the Bot API with no login.

MAX_FLOOD_WAIT_S = 3600            # a longer wait fails the job; a shorter one is slept through (job timeout 150 min)
flood_notice = None                 # set by the job: called with the wait in seconds, to tell the user
_tele: dict = {}


def _run(loop, call):
    """Run a Telethon call on the run's loop. Inside a running loop every Telethon method returns a coroutine,
    including start(), which outside one runs itself and returns the client (that broke the 3 Dec version)."""
    import inspect

    async def go():
        result = call()
        return await result if inspect.isawaitable(result) else result

    return loop.run_until_complete(go())


def _telethon():
    """The run's one logged-in Telethon client and its event loop."""
    if "client" in _tele:
        return _tele["loop"], _tele["client"]
    import asyncio, atexit, time
    from telethon import TelegramClient, errors
    from telethon.sessions import StringSession
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    client = TelegramClient(StringSession(), int(env("TELEGRAM_API_ID")), env("TELEGRAM_API_HASH"))
    for attempt in range(2):
        try:
            _run(loop, lambda: client.start(bot_token=env("BOT_TOKEN")))
            break
        except errors.FloodWaitError as e:
            if attempt or e.seconds > MAX_FLOOD_WAIT_S:
                raise
            print(f"Telegram login flood wait: {e.seconds}s, sleeping")
            if flood_notice:
                try:
                    flood_notice(e.seconds)
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(e.seconds + 5)
    _tele.update(loop=loop, client=client)
    atexit.register(lambda: _run(loop, client.disconnect))
    return loop, client


def send_video_big(path: Path, caption: str, buttons: list[list[dict]], reply_to: int | None = None,
                   duration: float = 0, width: int = 1920, height: int = 1080, chat_id: int | str | None = None):
    """Telethon upload (up to 2 GB) with the same inline buttons. Returns a Bot-API-shaped dict."""
    from telethon import Button
    from telethon.tl.types import DocumentAttributeVideo
    loop, client = _telethon()
    rows = [[Button.inline(b["text"], b["callback_data"].encode()) for b in row] for row in buttons]
    target = int(chat_id or admins()[0])
    msg = _run(loop, lambda: client.send_file(
        target, str(path), caption=caption, parse_mode="html", buttons=rows, reply_to=reply_to,
        supports_streaming=True, attributes=[DocumentAttributeVideo(int(duration), width, height, supports_streaming=True)]))
    return {"message_id": msg.id, "chat": {"id": target}}


def download(chat_id: int, msg_id: int, out: Path, file_id: str | None = None, size: float = 0) -> Path:
    """The media of a message in the bot's chat. Up to 20 MB with a known file_id: Bot API (no login);
    otherwise Telethon by message id."""
    out.parent.mkdir(parents=True, exist_ok=True)
    if file_id and 0 < size <= BOT_API_MAX_MB * 1e6:
        try:
            info = bot("getFile", file_id=file_id)
            dst = out.with_suffix(Path(info["file_path"]).suffix or ".bin")
            with requests.get(f"https://api.telegram.org/file/bot{env('BOT_TOKEN')}/{info['file_path']}",
                              stream=True, timeout=300) as r:
                r.raise_for_status()
                with open(dst, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            return dst
        except Exception as e:  # noqa: BLE001
            print(f"Bot API download failed ({type(e).__name__}); using Telethon")
    loop, client = _telethon()
    msg = _run(loop, lambda: client.get_messages(int(chat_id), ids=int(msg_id)))
    if not msg or not msg.media:
        raise SystemExit("the message or its media is gone")
    return Path(_run(loop, lambda: client.download_media(msg, file=str(out))))
