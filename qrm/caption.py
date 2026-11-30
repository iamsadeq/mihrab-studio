"""Captions for a reel: Instagram caption, YouTube title + description.

Built from a fixed template and verified data:
- the surah name and ayah numbers;
- the Pickthall translation of the first ayah.

If OPENROUTER_API_KEY is set, an LLM may add ONE short reflective line in Arabic and English. That line
is checked:
- no Quran brackets (﴿﴾);
- no dense diacritics, which would look like quoted ayah text;
- short.
If it fails the check, it is dropped. The LLM never writes Quran text or translation.
"""
from __future__ import annotations
import json, os, re
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DB = json.loads((ROOT / "data" / "quran.json").read_text(encoding="utf-8"))
CHAPTERS = json.loads((ROOT / "data" / "chapters.json").read_text(encoding="utf-8"))
HARAKAT = re.compile(r"[ً-ْٰۖ-ࣰۭ-ࣲ]")


def llm_hook(surah_en: str, first_ayah_en: str) -> tuple[str, str] | None:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return None
    model = os.environ.get("OPENROUTER_MODEL") or "google/gemini-2.5-flash"
    prompt = (
        "Write ONE short, gentle reflection line for an Instagram caption of a Quran recitation reel, "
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
    for line in (ar, en):
        if "﴿" in line or "﴾" in line or len(line) > 140:
            return None
    if len(HARAKAT.findall(ar)) > 6:          # reads like quoted ayah text: drop it
        return None
    return ar, en


def build(surah: int, first: int, last: int, reciter_ar: str, reciter_en: str, handle: str) -> dict:
    ch = CHAPTERS[str(surah)]
    first_en = DB[f"{surah}:{first}"]["en"]
    rng = f"{first}–{last}" if first != last else f"{first}"
    hook = llm_hook(ch["en"], first_en)
    tag_surah = "سورة_" + ch["ar"].replace(" ", "_")
    lines = []
    if hook:
        lines += [hook[0], hook[1], ""]
    lines += [
        f"تلاوة من سورة {ch['ar']} ({rng}) | {reciter_ar}",
        f"Surah {ch['en']} {surah}:{rng} · recited by {reciter_en}",
        "",
        f"“{first_en}” ({surah}:{first})",
        "",
        f"#قرآن #تلاوة #{tag_surah} #{reciter_ar.replace('القارئ ', '').replace(' ', '_')} #quran #quranrecitation",
        "",
        "Text: King Fahd Complex · English: Pickthall · Tafsir: al-Muyassar",
    ]
    ig = "\n".join(lines)
    title = f"سورة {ch['ar']} ({rng}) | {reciter_ar} | Surah {ch['en']} #shorts"
    if len(title) > 100:
        title = f"سورة {ch['ar']} ({rng}) | Surah {ch['en']} #shorts"
    desc = ig + f"\n\n{handle}"
    return {"ig_caption": ig[:2200], "yt_title": title[:100], "yt_description": desc[:5000], "llm_hook": bool(hook)}


if __name__ == "__main__":
    import sys
    print(json.dumps(build(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]),
                           "القارئ خالد البلوشي", "Khalid Al-Baloushi", "@khalid_albaloushi_"), ensure_ascii=False, indent=1))
