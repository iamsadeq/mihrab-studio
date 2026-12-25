"""Turn an aligned recitation into the props JSON the Remotion template renders.

    python qrm/build_props.py AUDIO BACKGROUND JOB_ID [--style C] [--surah N]

1. identify + align the audio (qrm/identify.py), unless --surah is given (then align that surah)
2. take each ayah's display text from data/quran.json (KFGQPC text_qpc_hafs, never typed)
3. split long ayahs into lines on word boundaries, timed by the word timings
4. walk the words in the order heard (repeats included) and emit one segment per line shown
5. copy audio + background into template/public/jobs/JOB_ID/ and write props.json there
"""
from __future__ import annotations
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qrm"))
from identify import identify  # noqa: E402
from build_quran_db import canon  # noqa: E402
from quran_word_align.align import mushaf_words  # noqa: E402

DB = json.loads((ROOT / "data" / "quran.json").read_text(encoding="utf-8"))
CHAPTERS = json.loads((ROOT / "data" / "chapters.json").read_text(encoding="utf-8"))
MAX_LINE_LETTERS = {"vertical": 22, "horizontal": 36}   # base letters per line (diacritics not counted)
LEAD_S = 0.15              # show a line this much before its first word is heard
AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"


def letters(word: str) -> int:
    return sum(1 for c in word if "ء" <= c <= "ي" or c in "ٱی")


def display_words(key: str) -> tuple[list[str], str]:
    """The ayah's words (the ۞ sign kept on the word after it) and its number in Arabic digits."""
    parts = DB[key]["qpc"].replace(" ", " ").split()
    number = parts.pop() if re.fullmatch(f"[{AR_DIGITS}]+", parts[-1]) else ""
    words: list[str] = []
    for p in parts:
        if words and words[-1] == "۞":
            words[-1] = "۞ " + p
        else:
            words.append(p)
    return words, number


WAQF = set("\u06D6\u06D7\u06D8\u06D9\u06DA\u06DB\u06DC")      # small high pause marks (ۖ ۗ ۘ ۙ ۚ ۛ ۜ)
# words a line should not end on: prepositions, relative pronouns, particles that need what follows
PARTICLES = {"على", "علي", "في", "من", "الى", "عن", "ان", "لم", "لن", "ما", "لا", "قد", "ثم", "يا", "يايها",
             "الذي", "التي", "الذين", "اللذين", "اللاتي", "هل", "بل", "حتي", "حتى", "اذ", "اذا", "او", "ام",
             "لكن", "كي", "عند", "مع", "بين", "به", "بها", "له", "لها", "لهم", "فيه", "فيها", "منه", "منها",
             "عليه", "عليها", "عليهم", "وما", "ولا", "ومن", "فان", "وان", "انما", "كل", "بعض",
             "فقد", "وقد", "لقد", "ولقد", "لما", "فلما", "ولما", "فمن", "فما", "فلا", "الا", "والذين", "فالذين",
             "واذ", "واذا", "فاذا", "ولكن", "اولئك", "هم", "هو"}


def plain(word: str) -> str:
    """Base letters only: no diacritics/marks/tatweel; alif forms → ا, alif maqsura → ى kept."""
    out = []
    for c in word:
        if "\u064B" <= c <= "\u065F" or "\u06D6" <= c <= "\u06ED" or c in "\u0670\u0640\u08F0\u08F1\u08F2":
            continue
        out.append({"ٱ": "ا", "أ": "ا", "إ": "ا", "آ": "ا"}.get(c, c))
    return "".join(out)


def split_lines(words: list[str], max_letters: int = 22) -> list[tuple[int, int]]:
    """Word ranges [i, j) of display lines. Lines stay near equal length, but breaks are chosen by meaning:
    after a waqf mark (strongly preferred), and never right after a particle such as عَلَى / فِي / ٱلَّذِينَ /
    فَقَدۡ (which made line 2 start with ٱلنَّبِيِّ in 33:56). A وَ is not treated as a break point: it often joins
    two nouns ("ٱللَّهَ وَرَسُولَهُۥ")."""
    n = len(words)
    lens = [letters(w) for w in words]
    total = sum(lens)
    if total <= max_letters * 1.15 or n == 1:
        return [(0, n)]

    def break_cost(i: int) -> float:              # cost of ending a line after word i (0-based)
        w, nxt = words[i], words[i + 1]
        cost = 0.0
        if any(c in WAQF for c in w):
            cost -= 6
        if plain(w) in PARTICLES:
            cost += 9
        return cost

    best = None
    k0 = max(2, -(-total // max_letters))
    for k in (k0, k0 + 1):
        if k > n:
            break
        target = total / k
        # dp[j][m] = best cost for the first j words in m lines
        INF = float("inf")
        dp = [[INF] * (k + 1) for _ in range(n + 1)]
        back = [[0] * (k + 1) for _ in range(n + 1)]
        dp[0][0] = 0.0
        pref = [0]
        for x in lens:
            pref.append(pref[-1] + x)
        for j in range(1, n + 1):
            for m in range(1, k + 1):
                for i in range(m - 1, j):
                    if dp[i][m - 1] == INF:
                        continue
                    ln = pref[j] - pref[i]
                    c = ((ln - target) / target) ** 2 * 10 + (25 if ln > max_letters * 1.3 else 0)
                    if j < n:
                        c += break_cost(j - 1)
                    if dp[i][m - 1] + c < dp[j][m]:
                        dp[j][m] = dp[i][m - 1] + c
                        back[j][m] = i
        cost = dp[n][k] + (k - k0) * 3           # one more line only if it reads clearly better
        if best is None or cost < best[0]:
            cuts, j = [], n
            for m in range(k, 0, -1):
                i = back[j][m]
                cuts.append((i, j))
                j = i
            best = (cost, cuts[::-1])
    return best[1]


def build_segments(surah: int, result: dict[int, list], duration_s: float, max_letters: int = 22) -> list[dict]:
    """One segment per line shown, in the order heard. A repeated passage shows its line again."""
    occ = []  # (ayah, word_index0, start_s, end_s, conf)
    for ayah in sorted(result):
        for w, st, en, cf in result[ayah]:
            occ.append((ayah, w - 1, st / 1000, en / 1000, cf))
    occ.sort(key=lambda o: o[2])

    layout: dict[int, dict] = {}
    for ayah in sorted(result):
        key = f"{surah}:{ayah}"
        words, number = display_words(key)
        n_aligned = len(mushaf_words()[(surah, ayah)])      # not the last word heard: a clip may stop inside the ayah
        if n_aligned != len(words):
            # 27:20 / 36:22: QPC writes مالي as one word, the aligner as two. Map aligned index onto display index.
            scale = len(words) / n_aligned
        else:
            scale = 1.0
        v2 = DB[key].get("v2") or []
        glyphs = v2 if len(v2) == len(words) else None      # 7 ayahs split words differently: keep Unicode text
        lines = split_lines(words, max_letters)
        from translation_split import split as split_translation
        wbw = DB[key].get("wbw") or []
        glosses = [" ".join(wbw[i:j]) for i, j in lines] if len(wbw) == len(words) else None
        en_parts = split_translation(DB[key]["en"], [" ".join(words[i:j]) for i, j in lines],
                                     [sum(letters(w) for w in words[i:j]) for i, j in lines], glosses)
        layout[ayah] = {"words": words, "number": number, "lines": lines, "scale": scale, "en_parts": en_parts,
                        "glyphs": glyphs, "end": DB[key].get("v2_end") if glyphs else None,
                        "en": DB[key]["en"], "tafsir": DB[key]["tafsir"], "tafsir_of": DB[key].get("tafsir_of")}

    def line_of(ayah: int, wi: int) -> int:
        lay = layout[ayah]
        wi = min(len(lay["words"]) - 1, int(wi * lay["scale"]))
        return next(k for k, (i, j) in enumerate(lay["lines"]) if i <= wi < j)

    segs: list[dict] = []
    for ayah, wi, st, en, cf in occ:
        li = line_of(ayah, wi)
        lay = layout[ayah]
        i, j = lay["lines"][li]
        dwi = min(len(lay["words"]) - 1, int(wi * lay["scale"]))
        if not segs or (segs[-1]["ayah"], segs[-1]["line"]) != (ayah, li) or dwi < segs[-1]["_last"]:
            segs.append({"ayah": ayah, "line": li, "lineCount": len(lay["lines"]),
                         "words": [{"t": t, "start": None, "end": None,
                                    **({"g": lay["glyphs"][i + n][0], "p": lay["glyphs"][i + n][1]} if lay["glyphs"] else {})}
                                   for n, t in enumerate(lay["words"][i:j])],
                         "number": lay["number"] if j == len(lay["words"]) else "",
                         **({"endGlyph": {"g": lay["end"][0], "p": lay["end"][1]}}
                            if lay["end"] and j == len(lay["words"]) else {}),
                         "en": lay["en"], "enPart": lay["en_parts"][li], "tafsir": lay["tafsir"],
                         "start": st, "_first": dwi, "_last": dwi,
                         "minConf": cf})
        seg = segs[-1]
        k = dwi - i
        if seg["words"][k]["start"] is None:
            seg["words"][k]["start"] = round(st, 3)
        seg["words"][k]["end"] = round(en, 3)
        seg["_last"] = dwi
        seg["minConf"] = min(seg["minConf"], cf)

    for n, seg in enumerate(segs):
        seg["start"] = round(max(0.0, seg["start"] - LEAD_S), 3)
        seg["end"] = round(segs[n + 1]["start"] - LEAD_S if n + 1 < len(segs) else duration_s, 3)
        prev = seg["start"]
        for w in seg["words"]:                      # words never heard (skipped): light up with the previous
            if w["start"] is None:
                w["start"] = w["end"] = prev
            prev = w["end"]
        seg["minConf"] = round(seg["minConf"], 3)
        del seg["_first"], seg["_last"]
    return segs


QPC_V2_URL = ("https://raw.githubusercontent.com/quran/quran.com-frontend-next/production/public/fonts/quran/hafs/"
              "v2/woff2/p{page}.woff2")


def ensure_page_fonts(pages: set[int]) -> None:
    """QPC V2 mushaf fonts: one file per page, fetched only for the pages a video uses (not stored in git)."""
    import urllib.request
    folder = ROOT / "template" / "public" / "fonts" / "v2"
    folder.mkdir(parents=True, exist_ok=True)
    for page in sorted(pages):
        out = folder / f"p{page}.woff2"
        if out.exists() and out.stat().st_size > 1000:
            continue
        req = urllib.request.Request(QPC_V2_URL.format(page=page), headers={"User-Agent": "mihrab/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out.write_bytes(r.read())


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def make_job(job: str, source: Path, start_s: float, end_s: float, background: Path | None, surah: int,
             result: dict[int, list], confidence: float, style: str = "C",
             reciter: str = "القارئ خالد البلوشي", handle: str = "@khalid_albaloushi_",
             layout: str = "vertical", footage: Path | None = None, text_style: str = "center", *,
             reciter_en: str = "Khalid Albaloushi", reciter_photo: str | None = "reciter.jpg") -> Path:
    """Cut the audio, copy the background, write props.json. `result` times are relative to start_s (ms)."""
    job_dir = ROOT / "template" / "public" / "jobs" / job
    job_dir.mkdir(parents=True, exist_ok=True)
    audio_out = job_dir / "audio.m4a"
    dur = end_s - start_s
    fade_out = min(1.0, dur / 4)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start_s:.3f}", "-t", f"{dur:.3f}", "-i", str(source), "-vn",
                    "-af", f"afade=t=in:d=0.15,afade=t=out:st={dur - fade_out:.3f}:d={fade_out:.3f}",
                    "-c:a", "aac", "-b:a", "192k", str(audio_out)], check=True)
    bg_out = None
    if footage:
        # the recording's own video: cut to the window, cover-crop to 9:16 (or 16:9), lift dark night footage a little
        w, h = (1920, 1080) if layout == "horizontal" else (1080, 1920)
        bg_out = job_dir / "bg.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start_s:.3f}", "-t", f"{dur:.3f}", "-i", str(footage), "-an",
                        "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                               "eq=brightness=0.03:contrast=1.06:saturation=1.08,fps=30,format=yuv420p",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(bg_out)], check=True)
    elif background:
        bg_out = job_dir / ("bg" + background.suffix.lower())
        shutil.copyfile(background, bg_out)
    duration = probe_duration(audio_out)
    segments = build_segments(surah, result, duration, MAX_LINE_LETTERS[layout])
    pages = {w["p"] for sg in segments for w in sg["words"] if w.get("p")} |             {sg["endGlyph"]["p"] for sg in segments if sg.get("endGlyph")}
    ensure_page_fonts(pages)
    ayahs = sorted(result)
    props = {
        "job": job,
        "audio": f"jobs/{job}/audio.m4a",
        "background": f"jobs/{job}/{bg_out.name}" if bg_out else None,
        "backgroundDuration": probe_duration(bg_out) if bg_out else 0,
        "durationSec": round(duration, 3),
        "style": style,
        "layout": layout,
        "footage": bool(footage),
        "backgroundStart": 0,
        "textStyle": text_style,
        "qpcPages": sorted(pages),
        "surah": {"number": surah, "ar": CHAPTERS[str(surah)]["ar"], "en": CHAPTERS[str(surah)]["en"]},
        "range": [ayahs[0], ayahs[-1]],
        "reciter": reciter,
        "reciterEn": reciter_en,
        "reciterPhoto": reciter_photo,
        "handle": handle,
        "confidence": confidence,
        "segments": segments,
        "credits": "Text: King Fahd Complex (QPC Hafs) via Quran.com · English: Pickthall · Tafsir: al-Muyassar",
    }
    (job_dir / "props.json").write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
    return job_dir / "props.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", type=Path)
    ap.add_argument("background", type=Path)
    ap.add_argument("job")
    ap.add_argument("--style", default="C", choices=["A", "B", "C"])
    args = ap.parse_args()
    found = identify(args.audio)
    if not found["best"]:
        sys.exit(f"no recitation: {found['reason']}")
    best = found["best"]
    path = make_job(args.job, args.audio, 0.0, probe_duration(args.audio), args.background, best["surah"],
                    found["result"], best["score"], args.style)
    print(f"{args.job}: {best['surah']}:{best['ayahs_found']} -> {path}")


if __name__ == "__main__":
    main()
