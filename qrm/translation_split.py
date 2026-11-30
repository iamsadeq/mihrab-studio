"""Split one ayah's English translation into parts that match its Arabic display lines.

The translation text is never changed: the parts, joined with single spaces, must equal the original
(whitespace-normalised). Two ways to choose the cut points:

1. Heuristic (always available). Each cut goes near the place proportional to the Arabic letters shown so far,
   snapped to the nearest natural break: punctuation first, then a conjunction or relative word
   (and, but, who, that, which, when, so, then, nor, or, lest, until), then any space.
2. LLM (when OPENROUTER_API_KEY is set). The model is shown the Arabic lines and the English and returns parts.
   They are accepted only if they join back to exactly the original, else the heuristic is used.
"""
from __future__ import annotations
import json, os, re

BREAK_WORDS = {"and", "but", "who", "that", "which", "when", "so", "then", "nor", "or", "lest", "until", "while",
               "except", "if", "whom", "whose", "nay", "yet"}


DANGLING = {"the", "a", "an", "of", "to", "in", "on", "by", "with", "unto", "from", "his", "her", "their", "its",
            "our", "your", "thy", "my", "those", "these", "this", "is", "are", "was", "were", "be", "and", "when",
            "who", "that", "which", "for", "at", "as", "not", "no", "ye", "we", "he", "they", "thou"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def heuristic(en: str, shares: list[float]) -> list[str]:
    """shares: the fraction of the ayah's Arabic letters on each line (sums to 1)."""
    text = norm(en)
    n = len(shares)
    if n <= 1 or len(text.split()) < n:
        return [text] + [""] * (n - 1) if n > 1 else [text]
    spaces = [m.start() for m in re.finditer(" ", text)]
    cuts: list[int] = []
    acc = 0.0
    for k in range(n - 1):
        acc += shares[k]
        target = acc * len(text)

        def cost(pos: int) -> float:
            before, after = text[:pos].rstrip(), text[pos + 1:]
            nxt = after.split(" ", 1)[0].lower().strip("([\"'“")
            # natural breaks are preferred, but only as far as about half a part away from the proportional spot
            avg = len(text) / n
            bonus = 0.0
            if before and before[-1] in ",;:.!?)”\"":
                bonus = 0.8 * avg
            elif nxt in BREAK_WORDS:
                bonus = 0.4 * avg
            prev_word = before.rsplit(" ", 1)[-1].lower().strip("([\"'“")
            if prev_word in DANGLING:                 # never end a part on "the", "of", "his", "those"…
                bonus -= 0.9 * avg
            return abs(pos - target) - bonus

        lo = cuts[-1] if cuts else 0
        pool = [p for p in spaces if p > lo + 3 and len(text) - p > 3]
        remaining = n - 1 - k
        pool = [p for p in pool if sum(1 for q in spaces if q > p) >= remaining - 1]
        if not pool:
            break
        cuts.append(min(pool, key=cost))
    parts, start = [], 0
    for c in cuts:
        parts.append(text[start:c].strip())
        start = c + 1
    parts.append(text[start:].strip())
    while len(parts) < n:
        parts.append("")
    return parts


def llm(en: str, arabic_lines: list[str]) -> list[str] | None:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key or len(arabic_lines) <= 1:
        return None
    import requests
    prompt = ("Split this English translation of one Quran verse into exactly "
              f"{len(arabic_lines)} consecutive parts, one for each Arabic line shown below, so each part translates "
              "its line as closely as possible. Do NOT change, add or remove any word or punctuation: the parts joined "
              "with spaces must equal the original exactly.\n\nArabic lines:\n"
              + "\n".join(f"{i + 1}. {a}" for i, a in enumerate(arabic_lines))
              + f"\n\nEnglish: {en}\n\nReturn JSON only: {{\"parts\": [\"...\", ...]}}")
    try:
        r = requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=40,
                          headers={"Authorization": f"Bearer {key}"},
                          json={"model": os.environ.get("OPENROUTER_MODEL") or "google/gemini-2.5-flash",
                                "messages": [{"role": "user", "content": prompt}], "temperature": 0,
                                "max_tokens": 600})
        text = r.json()["choices"][0]["message"]["content"]
        parts = json.loads(text[text.index("{"): text.rindex("}") + 1])["parts"]
    except Exception:
        return None
    if len(parts) != len(arabic_lines) or norm(" ".join(parts)) != norm(en) or any(not p.strip() for p in parts):
        return None
    return [norm(p) for p in parts]


def split(en: str, arabic_lines: list[str], letter_counts: list[int]) -> list[str]:
    if len(arabic_lines) <= 1:
        return [norm(en)]
    total = sum(letter_counts) or 1
    return llm(en, arabic_lines) or heuristic(en, [c / total for c in letter_counts])


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from build_props import DB, display_words, split_lines, letters
    for key in sys.argv[1:] or ["20:6", "20:2", "20:4", "2:255", "55:58", "12:11"]:
        words, _ = display_words(key)
        lines = split_lines(words, 22)
        ar = [" ".join(words[i:j]) for i, j in lines]
        counts = [sum(letters(w) for w in words[i:j]) for i, j in lines]
        parts = heuristic(DB[key]["en"], [c / sum(counts) for c in counts])
        print(f"\n{key}")
        for a, p in zip(ar, parts):
            print(f"  {p}")
