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


STOP = {"the", "a", "an", "of", "to", "in", "on", "and", "is", "are", "was", "were", "be", "that", "which", "who",
        "he", "it", "his", "him", "they", "them", "their", "we", "us", "our", "ye", "you", "your", "thou", "thee",
        "thy", "i", "me", "my", "for", "with", "by", "from", "as", "at", "not", "no", "lo", "so", "then", "this",
        "those", "these", "there", "what", "will", "shall", "hath", "have", "has", "had", "do", "did", "unto", "o"}


def _stems(text: str) -> list[str]:
    return [w[:5] for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 2]


def by_glosses(en: str, glosses: list[str], shares: list[float]) -> list[str]:
    """Cut the sentence so each part shares the most meaning words with its Arabic line's word-by-word glosses.
    Ties are broken by punctuation and by the proportional position."""
    text = norm(en)
    words = text.split(" ")
    n = len(glosses)
    if n <= 1 or len(words) < n:
        return heuristic(en, shares)
    gl = [set(_stems(g)) for g in glosses]
    wstem = [(_stems(w) or [""])[0] for w in words]
    total_len = len(text)

    def part_score(a: int, b: int, line: int) -> float:
        own = sum(1 for x in wstem[a:b] if x and x in gl[line])
        other = sum(1 for x in wstem[a:b] if x and any(x in gl[o] for o in range(n) if o != line) and x not in gl[line])
        return own - 1.2 * other

    # dp over cut points between words
    INF = float("-inf")
    W = len(words)
    best = [[INF] * (n + 1) for _ in range(W + 1)]
    back = [[0] * (n + 1) for _ in range(W + 1)]
    best[0][0] = 0.0
    pos = [0]
    for w in words:
        pos.append(pos[-1] + len(w) + 1)
    acc = [0.0]
    for sh in shares:
        acc.append(acc[-1] + sh)
    for j in range(1, W + 1):
        for m in range(1, n + 1):
            for i in range(m - 1, j):
                if best[i][m - 1] == INF:
                    continue
                sc = part_score(i, j, m - 1)
                if j < W:
                    end_word = words[j - 1]
                    if end_word[-1] in ",;:.!?)”\"":
                        sc += 0.8
                    if end_word.lower().strip("(\"'“") in DANGLING:
                        sc -= 1.5
                    sc -= abs(pos[j] / total_len - acc[m]) * 2       # stay near the proportional spot
                if best[i][m - 1] + sc > best[j][m]:
                    best[j][m] = best[i][m - 1] + sc
                    back[j][m] = i
    cuts, j = [], W
    for m in range(n, 0, -1):
        i = back[j][m]
        cuts.append((i, j))
        j = i
    return [" ".join(words[a:b]) for a, b in cuts[::-1]]


def llm(en: str, arabic_lines: list[str], glosses: list[str] | None = None) -> list[str] | None:
    """The model only decides how many words go in each part; the parts are rebuilt from the original words,
    so the translation can never be changed even if the model alters punctuation or spelling."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key or len(arabic_lines) <= 1:
        return None
    import requests
    words = norm(en).split(" ")
    lines = "\n".join(f"{i + 1}. {a}" + (f"   (word by word: {glosses[i]})" if glosses else "")
                      for i, a in enumerate(arabic_lines))
    prompt = (f"An English translation of one Quran verse must be split into exactly {len(arabic_lines)} consecutive "
              "parts, one under each Arabic line below, so each part translates its own line as closely as possible.\n\n"
              f"Arabic lines:\n{lines}\n\nEnglish ({len(words)} words): {en}\n\n"
              "Return JSON only: {\"parts\": [\"...\", ...]} using the English words unchanged and in order.")
    try:
        r = requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=40,
                          headers={"Authorization": f"Bearer {key}"},
                          json={"model": os.environ.get("OPENROUTER_MODEL") or "google/gemini-2.5-flash",
                                "messages": [{"role": "user", "content": prompt}], "temperature": 0,
                                "max_tokens": 600})
        text = r.json()["choices"][0]["message"]["content"]
        parts = json.loads(text[text.index("{"): text.rindex("}") + 1])["parts"]
    except Exception as e:
        print(f"translation split: LLM unavailable ({type(e).__name__}), using glosses")
        return None
    counts = [len(norm(p).split(" ")) for p in parts if norm(p)]
    if len(counts) != len(arabic_lines) or sum(counts) != len(words):
        print("translation split: LLM parts did not add up, using glosses")
        return None
    out, i = [], 0
    for c in counts:
        out.append(" ".join(words[i:i + c]))
        i += c
    return out


def split(en: str, arabic_lines: list[str], letter_counts: list[int], glosses: list[str] | None = None) -> list[str]:
    if len(arabic_lines) <= 1:
        return [norm(en)]
    total = sum(letter_counts) or 1
    shares = [c / total for c in letter_counts]
    return llm(en, arabic_lines, glosses) or (by_glosses(en, glosses, shares) if glosses else heuristic(en, shares))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from build_props import DB, display_words, split_lines, letters
    for key in sys.argv[1:] or ["33:56", "33:57", "33:58", "20:2", "20:6", "9:40", "2:255"]:
        words, _ = display_words(key)
        lines = split_lines(words, 22)
        counts = [sum(letters(w) for w in words[i:j]) for i, j in lines]
        wbw = DB[key].get("wbw") or []
        gl = [" ".join(wbw[i:j]) for i, j in lines] if len(wbw) == len(words) else None
        shares = [c / sum(counts) for c in counts]
        parts = by_glosses(DB[key]["en"], gl, shares) if gl else heuristic(DB[key]["en"], shares)
        print(f"\n{key}")
        for (i, j), p in zip(lines, parts):
            print(f"  {' '.join(words[i:j])}\n      {p}")
