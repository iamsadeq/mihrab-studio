"""Zernio (zernio.com, formerly Late): one API that posts to Instagram and YouTube for the accounts connected in
the Zernio dashboard, so we need no Meta app review and no YouTube API audit of our own.

    python qrm/zernio.py check          # list the connected accounts (posts nothing)

Used by qrm/ci_publish.py. Environment: ZERNIO_API_KEY (GitHub secret). Docs: https://docs.zernio.com
- Instagram: a single vertical video with no contentType becomes a Reel (shareToFeed: true).
- YouTube: a vertical video of 3 min or less becomes a Short automatically; title in platformSpecificData.title,
  description = the platform's content, tags at the top level.
- Idempotency-Key = the reel id, so a retried job can never post the same reel twice.
"""
from __future__ import annotations
import os, sys, time
from pathlib import Path

import requests

API = "https://zernio.com/api/v1"


def _headers(extra: dict | None = None) -> dict:
    key = os.environ.get("ZERNIO_API_KEY", "")
    if not key:
        raise SystemExit("missing secret: ZERNIO_API_KEY")
    return {"Authorization": f"Bearer {key}", **(extra or {})}


def _call(method: str, path: str, **kw) -> requests.Response:
    """With retries on 429 (honours Retry-After), 5xx and dropped connections."""
    for attempt in range(5):
        try:
            r = requests.request(method, API + path, headers=_headers(kw.pop("headers", None)), timeout=120, **kw)
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(3 * 2 ** attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            if attempt == 4:
                return r
            time.sleep(float(r.headers.get("Retry-After") or 3 * 2 ** attempt))
            continue
        return r
    return r


def accounts() -> dict[str, dict]:
    """Connected accounts by platform: {"instagram": {...}, "youtube": {...}} (the first connected one of each)."""
    r = _call("GET", "/accounts", params={"status": "connected"})
    r.raise_for_status()
    out: dict[str, dict] = {}
    for a in r.json().get("accounts", []):
        platform = a.get("platform")
        acc_id = a.get("accountId") or a.get("_id") or a.get("id")
        if platform and acc_id and platform not in out:
            out[platform] = {"id": acc_id, "username": a.get("username") or a.get("displayName") or a.get("name") or ""}
    return out


def upload(video: Path) -> str:
    """Presign, PUT the file to storage (no auth header there), return the public URL for the post."""
    r = _call("POST", "/media/presign", json={"filename": video.name, "contentType": "video/mp4",
                                             "size": video.stat().st_size})
    r.raise_for_status()
    p = r.json()
    with open(video, "rb") as f:
        put = requests.put(p["uploadUrl"], data=f, headers={"Content-Type": "video/mp4"}, timeout=1800)
    put.raise_for_status()
    return p["publicUrl"]


def post(video_url: str, targets: dict[str, dict], reel: dict, privacy: str = "public") -> dict:
    """Publish now to the given targets ({"instagram": acc, "youtube": acc}). Returns per-platform results:
    {"instagram": {"status": ..., "url": ..., "error": ...}, ...}."""
    platforms = []
    if "instagram" in targets:
        platforms.append({"platform": "instagram", "accountId": targets["instagram"]["id"],
                          "customContent": reel.get("ig_caption") or "",
                          "platformSpecificData": {"shareToFeed": True}})
    if "youtube" in targets:
        platforms.append({"platform": "youtube", "accountId": targets["youtube"]["id"],
                          "customContent": reel.get("yt_description") or "",
                          "platformSpecificData": {"title": (reel.get("yt_title") or "")[:100], "visibility": privacy,
                                                   "madeForKids": False, "categoryId": "22"}})
    body = {"content": reel.get("ig_caption") or reel.get("yt_description") or "",
            "mediaItems": [{"url": video_url, "type": "video"}],
            "platforms": platforms, "publishNow": True,
            "tags": (reel.get("yt_tags") or [])[:15], "externalId": reel["id"]}
    r = _call("POST", "/posts", json=body, headers={"Idempotency-Key": f"mihrab-{reel['id']}-{'-'.join(sorted(targets))}"})
    if r.status_code == 409:                                # already posted (duplicate content / same key)
        existing = (r.json().get("details") or {}).get("existingPostId")
        return status(existing) if existing else {p: {"status": "duplicate", "url": None, "error": None} for p in targets}
    if r.status_code not in (200, 201, 207):
        err = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"error": r.text[:200]}
        raise RuntimeError(f"zernio {r.status_code}: {err.get('code') or ''} {err.get('error') or ''}".strip())
    post_obj = r.json().get("post", {})
    results = _results(post_obj)
    # wait while a platform is still processing (Instagram/YouTube can take a few minutes)
    for _ in range(60):
        if all(v["status"] in {"published", "failed", "cancelled"} for v in results.values()):
            break
        time.sleep(10)
        results = status(post_obj.get("_id"))
    return results


def status(post_id: str) -> dict:
    r = _call("GET", f"/posts/{post_id}")
    r.raise_for_status()
    return _results(r.json().get("post", {}))


def _results(post_obj: dict) -> dict:
    return {p.get("platform"): {"status": p.get("status"), "url": p.get("platformPostUrl"),
                                "error": p.get("errorMessage"), "category": p.get("errorCategory")}
            for p in post_obj.get("platforms", [])}


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        acc = accounts()
        if not acc:
            print("Zernio key works, but no connected accounts were found.")
        for platform, a in acc.items():
            print(f"{platform}: connected as @{a['username']}" if a["username"] else f"{platform}: connected")
        missing = [p for p in ("instagram", "youtube") if p not in acc]
        if missing:
            print("not connected yet: " + ", ".join(missing))
