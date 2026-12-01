"""Build data/quran.json once: every ayah's KFGQPC Uthmani text (text_qpc_hafs), Pickthall English and
Arabic tafsir al-Muyassar, from the quran.com API v4. Ayah text is never typed or generated.

Then cross-check each ayah's words against the King Fahd Complex words bundled with quran-word-align
(a second copy of the same KFGQPC text) and report any difference.

    python qrm/build_quran_db.py            # download (about 2 minutes) + check
    python qrm/build_quran_db.py --check    # check only
"""
from __future__ import annotations
import html, json, re, sys, time, urllib.request
from pathlib import Path

API = "https://api.quran.com/api/v4"
PICKTHALL, MUYASSAR = 19, 16
OUT = Path(__file__).resolve().parent.parent / "data" / "quran.json"
AYAHS = [7, 286, 200, 176, 120, 165, 206, 75, 129, 109, 123, 111, 43, 52, 99, 128, 111, 110, 98, 135, 112, 78, 118,
         64, 77, 227, 93, 88, 69, 60, 34, 30, 73, 54, 45, 83, 182, 88, 75, 85, 54, 53, 89, 59, 37, 35, 38, 29, 18, 45,
         60, 49, 62, 55, 78, 96, 29, 22, 24, 13, 14, 11, 11, 18, 12, 12, 30, 52, 52, 44, 28, 28, 20, 56, 40, 31, 50,
         40, 46, 42, 29, 19, 36, 25, 22, 17, 19, 26, 30, 20, 15, 21, 11, 8, 8, 19, 5, 8, 8, 11, 11, 8, 3, 9, 5, 4, 7,
         3, 6, 3, 5, 4, 5, 6]


def get(url: str) -> dict:
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "quran-reel-maker/0.1"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            time.sleep(2 + attempt * 3)
    raise RuntimeError(f"failed: {url}")


def clean(text: str) -> str:
    text = re.sub(r"<sup[^>]*>.*?</sup>", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def download() -> dict:
    db: dict[str, dict] = {}
    for s in range(1, 115):
        page = 1
        while True:
            d = get(f"{API}/verses/by_chapter/{s}?fields=text_qpc_hafs&translations={PICKTHALL}&per_page=50&page={page}")
            for v in d["verses"]:
                db[v["verse_key"]] = {"qpc": v["text_qpc_hafs"], "en": clean(v["translations"][0]["text"])}
            if not d["pagination"]["next_page"]:
                break
            page += 1
        page = 1
        while True:
            d = get(f"{API}/tafsirs/{MUYASSAR}/by_chapter/{s}?per_page=50&page={page}")
            for t in d["tafsirs"]:
                if t["verse_key"] in db:
                    db[t["verse_key"]]["tafsir"] = clean(t["text"])
            if not d["pagination"]["next_page"]:
                break
            page += 1
        print(f"surah {s}: {AYAHS[s - 1]} ayahs", flush=True)
        time.sleep(0.2)
    return link_groups(db)


def link_groups(db: dict) -> dict:
    """Al-Muyassar explains some ayahs as a group (15:12-13 is one text, stored on 15:12). The later ayahs
    of a group get `tafsir_of` pointing at the group's first ayah, and the same text."""
    for s in range(1, 115):
        for a in range(2, AYAHS[s - 1] + 1):
            v = db[f"{s}:{a}"]
            if not v.get("tafsir"):
                head = a - 1
                while head > 1 and not db[f"{s}:{head}"].get("tafsir"):
                    head -= 1
                v["tafsir_of"] = f"{s}:{head}"
                v["tafsir"] = db[f"{s}:{head}"]["tafsir"]
    return db


def add_v2(db: dict) -> dict:
    """Mushaf glyph codes for the QPC V2 page fonts: db[key]["v2"] = [[code, page], ...] for each word, and
    db[key]["v2_end"] = [code, page] for the ayah-number ornament. One font per mushaf page (1-604)."""
    for s in range(1, 115):
        page = 1
        while True:
            d = get(f"{API}/verses/by_chapter/{s}?words=true&word_fields=code_v2,page_number&per_page=50&page={page}")
            for v in d["verses"]:
                words = [[w["code_v2"], w["page_number"]] for w in v["words"] if w["char_type_name"] == "word"]
                end = [[w["code_v2"], w["page_number"]] for w in v["words"] if w["char_type_name"] == "end"]
                db[v["verse_key"]]["v2"] = words
                db[v["verse_key"]]["v2_end"] = end[0] if end else None
            if not d["pagination"]["next_page"]:
                break
            page += 1
        print(f"v2 surah {s}", flush=True)
        time.sleep(0.15)
    return db



def add_wbw(db: dict) -> dict:
    """Word-by-word English (Quran.com) per ayah: db[key]["wbw"] = [gloss, ...], one per word. Used only to see
    which part of the Pickthall sentence belongs to which Arabic line; never shown on screen."""
    for s in range(1, 115):
        page = 1
        while True:
            d = get(f"{API}/verses/by_chapter/{s}?words=true&per_page=50&page={page}")
            for v in d["verses"]:
                db[v["verse_key"]]["wbw"] = [(w.get("translation") or {}).get("text") or ""
                                             for w in v["words"] if w["char_type_name"] == "word"]
            if not d["pagination"]["next_page"]:
                break
            page += 1
        print(f"wbw surah {s}", flush=True)
        time.sleep(0.15)
    return db

def words_of(qpc: str) -> list[str]:
    """Display words without the ayah-number token at the end."""
    parts = qpc.replace(" ", " ").split()
    return [p for p in parts if not re.fullmatch(r"[٠-٩]+", p)]


# The two copies are two Unicode releases of the same KFGQPC text. QPC writes open tanween with
# U+0657/U+0656/U+065E where v3 has U+08F0/U+08F2/U+08F1, uses tatweel in places, and orders some marks
# differently. These 5 ayahs differ beyond that, each a known spelling convention (checked 2026-11-30):
KNOWN_VARIANTS = {
    "11:41": "imala mark U+06EA vs U+065C in مجريها",
    "27:20": "مَالِيَ one word (QPC) vs ما لي two words (v3)",
    "36:22": "وَمَالِيَ one word (QPC) vs وما لي two words (v3)",
    "35:43": "hamza on ya: U+0626 vs U+064A+U+0654",
    "52:37": "small seen U+06DC above vs U+06E3 below in المصيطرون",
}
_MAP = str.maketrans({0x657: 0x8F0, 0x656: 0x8F2, 0x65E: 0x8F1, 0x640: None})


def canon(word: str) -> str:
    import unicodedata
    word = word.translate(_MAP)
    clusters, cur = [], ""
    for c in word:
        if unicodedata.category(c) == "Mn":
            cur += c
        else:
            if cur:
                clusters.append(cur)
            cur = c
    if cur:
        clusters.append(cur)
    return "".join(x[0] + "".join(sorted(x[1:])) for x in clusters)


def check(db: dict) -> int:
    from quran_word_align.align import mushaf_words
    ref = mushaf_words("hafs")
    total = sum(AYAHS)
    missing = [f"{s}:{a}" for s in range(1, 115) for a in range(1, AYAHS[s - 1] + 1) if f"{s}:{a}" not in db]
    bad = []
    for key, v in db.items():
        s, a = map(int, key.split(":"))
        mine = [canon(w) for w in " ".join(words_of(v["qpc"])).replace("۞ ", "").split()]
        theirs = [canon(w) for w in " ".join(t for _, t in ref.get((s, a), [])).replace("۞ ", "").split()]
        if mine != theirs and key not in KNOWN_VARIANTS:
            bad.append((key, len(mine), len(theirs)))
        if not v.get("en") or not v.get("tafsir"):
            bad.append((key, "missing en/tafsir", ""))
    print(f"ayahs: {len(db)} / {total}, missing {len(missing)}, word mismatches vs KFGQPC copy: {len(bad)}")
    for b in bad[:20]:
        print("  ", b)
    return len(missing) + len(bad)


if __name__ == "__main__":
    if "--wbw" in sys.argv:
        db = add_wbw(json.loads(OUT.read_text(encoding="utf-8")))
        OUT.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
    elif "--v2" in sys.argv:
        db = add_v2(json.loads(OUT.read_text(encoding="utf-8")))
        OUT.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
    elif "--check" not in sys.argv:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        db = download()
        OUT.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
    db = link_groups(json.loads(OUT.read_text(encoding="utf-8")))
    OUT.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
    sys.exit(1 if check(db) else 0)
