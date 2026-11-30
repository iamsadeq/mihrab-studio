"""Captions per platform, built from verified data, with an optional checked LLM line.

    fmt = "short"          a 30–60 s reel / Short       → Instagram caption + YouTube Shorts title/description
          "vertical_full"  one vertical video ≤ 3 min   → same as short
          "long"           a horizontal YouTube video   → YouTube title + description with ayah chapters

Quran text and translation always come from data/quran.json. If OPENROUTER_API_KEY is set, an LLM may add
ONE short reflective line (Arabic + English). That line is dropped if:
- it contains Quran brackets (﴿﴾);
- it has dense diacritics, which would look like a quoted ayah;
- it is long.
"""
from __future__ import annotations
import json, os, re
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DB = json.loads((ROOT / "data" / "quran.json").read_text(encoding="utf-8"))
CHAPTERS = json.loads((ROOT / "data" / "chapters.json").read_text(encoding="utf-8"))
HARAKAT = re.compile(r"[ً-ْٰۖ-ࣰۭ-ࣲ]")
CREDITS = "Text: King Fahd Complex · English: Pickthall"


def llm_hook(surah_en: str, first_ayah_en: str) -> tuple[str, str] | None:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return None
    model = os.environ.get("OPENROUTER_MODEL") or "google/gemini-2.5-flash"
    prompt = (
        "Write ONE short, gentle reflection line for a social media caption of a Quran recitation video, "
        f"from Surah {surah_en}. The passage begins (translation): \"{first_ayah_en}\".\n"
        "Rules: do NOT quote or paraphrase any Quran verse, do NOT add hadith, no hashtags, no emojis, "
        "max 12 words each. Return JSON only: {\"ar\": \"...\", \"en\": \"...\"}"
    )
    try:
        r = requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=40,
                          headers={"Authorization": f"Bearer {key}"},
                          json={"model": model, "messages": [{"role": "user", "content": prompt}],
                                "temperature": 0.7, "max_tokens": 120})
        text = r.json()["choices"][0]["message"]["content"]
        data = json.loads(text[text.index("{"): text.rindex("}") + 1])
        ar, en = data["ar"].strip(), data["en"].strip()
    except Exception:
        return None
    return (ar, en) if line_ok(ar) and line_ok(en) else None


def line_ok(line: str) -> bool:
    """A caption line written by an LLM (or by the user via chat) must not look like Quran text."""
    return "﴿" not in line and "﴾" not in line and len(line) <= 300 and len(HARAKAT.findall(line)) <= 6


def ts(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def chapters(ayah_starts: list[tuple[int, float]], min_len: float = 10.0) -> list[str]:
    """YouTube chapters: first at 0:00, each at least 10 s (short ayahs are grouped), at least 3 or none."""
    if not ayah_starts:
        return []
    groups: list[list] = []                 # [start, first_ayah, last_ayah]
    for i, (a, st) in enumerate(ayah_starts):
        if groups and st - groups[-1][0] < min_len:
            groups[-1][2] = a
        else:
            groups.append([st, a, a])
    if len(groups) > 1 and (ayah_starts[-1][1] - groups[-1][0]) < min_len:   # last group too short: merge back
        last = groups.pop()
        groups[-1][2] = last[2]
    groups[0][0] = 0.0
    if len(groups) < 3:
        return []
    return [f"{ts(g[0])} Ayah {g[1]}" + (f"–{g[2]}" if g[2] != g[1] else "") for g in groups]


def build(surah: int, first: int, last: int, reciter_ar: str, reciter_en: str, handle: str,
          fmt: str = "short", ayah_starts: list[tuple[int, float]] | None = None) -> dict:
    ch = CHAPTERS[str(surah)]
    first_en = DB[f"{surah}:{first}"]["en"]
    whole = first == 1 and last == ch["ayahs"]
    rng = f"{first}–{last}" if first != last else f"{first}"
    hook = llm_hook(ch["en"], first_en)
    reciter_tag = reciter_ar.replace("القارئ ", "").replace(" ", "_")
    tag_surah = "سورة_" + ch["ar"].replace(" ", "_")
    lines = []
    if hook:
        lines += [hook[0], hook[1], ""]
    ar_line = f"سورة {ch['ar']} كاملة" if whole else f"تلاوة من سورة {ch['ar']} ({rng})"
    en_line = f"Surah {ch['en']} (full)" if whole else f"Surah {ch['en']} {surah}:{rng}"
    lines += [f"{ar_line} | {reciter_ar}", f"{en_line} · recited by {reciter_en}", "",
              f"“{first_en}” ({surah}:{first})"]

    ig = None
    if fmt != "long":
        ig = "\n".join(lines + ["", f"#{tag_surah} #تلاوة #قرآن #{reciter_tag} #quran", "", CREDITS])[:2200]

    yt_lines = list(lines)
    if fmt == "long":
        chap = chapters(ayah_starts or [])
        if chap:
            yt_lines += ["", "Chapters:"] + chap
    yt_lines += ["", f"#{tag_surah.replace('_', '')} #quran #quranrecitation", "", CREDITS, handle]
    yt_desc = "\n".join(yt_lines)[:5000]

    if fmt == "long":
        title = f"{ar_line} | {reciter_ar} | {en_line}"
    else:
        title = f"{ar_line} | {reciter_ar} | Surah {ch['en']} #shorts"
    if len(title) > 100:
        title = f"{ar_line} | {en_line}" + ("" if fmt == "long" else " #shorts")
    tags = ["quran", "quran recitation", "قرآن", "تلاوة", f"surah {ch['en'].lower()}", f"سورة {ch['ar']}",
            reciter_en.lower(), reciter_ar]
    return {"caption_format": fmt, "ig_caption": ig, "yt_title": title[:100], "yt_description": yt_desc,
            "yt_tags": tags, "llm_hook": bool(hook)}


if __name__ == "__main__":
    import sys
    fmt = sys.argv[4] if len(sys.argv) > 4 else "short"
    starts = [(a, a * 9.0) for a in range(int(sys.argv[2]), int(sys.argv[3]) + 1)] if fmt == "long" else None
    print(json.dumps(build(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), "القارئ خالد البلوشي",
                           "Khalid Al-Baloushi", "@khalid_albaloushi_", fmt, starts), ensure_ascii=False, indent=1))
