"""Blind identification: which surah:ayah range is recited.

quran-word-align's `locate` ranks start positions by shared letter triples. For a short clip that is a
whole short surah, the end of the previous surah + this surah scores almost the same as this surah
alone, so its top guess can be wrong (At-Tin was taken for 94:8). Here every top candidate is aligned
against the audio and the one whose words are heard best wins.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
from quran_word_align.align import Model, Recording, mushaf_words, follow, align_ayahs, next_words
from quran_word_align.detect import locate, heard_letters, surah_letters, _ayah_offsets

def score_alignment(result: dict[int, list], voiced_s: float) -> dict:
    ws = [w for n in sorted(result) for w in result[n]]
    if not ws:
        return {"words": 0, "score": 0.0}
    confs = sorted(w[3] for w in ws)
    durs = [(w[2] - w[1]) / 1000 for w in ws]
    # a word stretched over many seconds means the text was forced onto audio that is not it
    stretched = sum(1 for d in durs if d > 6.0)
    low = sum(1 for c in confs if c < 0.4)
    median = confs[len(confs) // 2]
    # share of the voiced audio the candidate explains: starting too late leaves recitation unexplained
    covered = sum(min(d, 6.0) for d in durs)
    coverage = min(1.0, covered / voiced_s) if voiced_s > 0 else 1.0
    score = median * (1 - low / len(ws)) * (1 - stretched / len(ws)) * coverage
    return {"words": len(ws), "median_conf": round(median, 3), "low_conf_share": round(low / len(ws), 3),
            "stretched_words": stretched, "coverage": round(coverage, 3), "score": round(score, 3)}


def voiced_seconds(rec: Recording) -> float:
    """Seconds of the recording louder than 30 dB under its loud level (40 ms frames)."""
    import numpy as np
    db = np.asarray(rec.db)
    loud = float(np.percentile(db, 95))
    return float((db > loud - 30).sum()) * 0.04

MIN_VOICED_S = 2.0     # less voiced audio than this: nothing to identify
MIN_SCORE = 0.35       # best candidate below this: not a recognisable recitation
UNFINISHED_SCORE = 0.5 # a recitation that stops inside its ayah must be heard this well (stricter: less text to go by)
UNFINISHED_WORDS = 6   # ... and over at least this many words


def unfinished(rec: Recording, words: dict, surah: int, first: int, result: dict[int, list], voiced: float):
    """The same candidate, taken to stop inside its last ayah (phone clips often do): the words after the last
    clearly heard one are left out and the rest is aligned again. (result, score) or None."""
    if not result:
        return None
    last = max(result)
    heard = [w[0] for w in result[last] if w[3] >= 0.5]
    if not heard:
        return None
    best = None
    for k in range(max(heard), min(max(heard) + 3, len(words[(surah, last)]))):     # the word it stops on may be blurred
        cut = {key: ws for key, ws in words.items() if key[0] == surah and key[1] < last}
        cut[(surah, last)] = [w for w in words[(surah, last)] if w[0] <= k]
        windows = follow(rec, cut, surah, first)
        if surah not in windows:
            continue
        res = align_ayahs(surah, rec, windows[surah], cut, 1.0)
        m = score_alignment(res, voiced)
        if m["words"] >= UNFINISHED_WORDS and (best is None or m["score"] > best[1]["score"]):
            best = (res, m)
    return best


def start_candidates(lp, top: int) -> list[tuple[float, int, int]]:
    """The `top` best starting places by `locate`, plus ayah 1 of the next surah for every one that runs off the end
    of its surah. locate reads across surah ends, so when a recitation opens a surah, the last ayahs of the surah
    before it (each followed by the same opening) can fill the whole list and push the true start out:
    al-Fajr 1-26 was refused on 26 Dec 2026 because all six were al-Ghashiyah 21-26."""
    cands, seen = [], set()
    for sc, s, a in locate(lp):
        if (s, a) not in seen:
            seen.add((s, a))
            cands.append((sc, s, a))
        if len(cands) >= top:
            break
    heard = len(heard_letters(lp, int(60 / 0.04)))          # the stretch locate listens to
    for sc, s, a in list(cands):
        left = len(surah_letters(s, "hafs")) - dict(_ayah_offsets(s))[a]
        if s < 114 and left < heard and (s + 1, 1) not in seen:
            seen.add((s + 1, 1))
            cands.append((sc, s + 1, 1))
    return cands


def no_recitation(reason: str, voiced: float = 0.0) -> dict:
    return {"voiced_s": round(voiced, 1), "best": None, "candidates": [], "result": {}, "reason": reason}


def identify(audio: Path, top: int = 6, riwayah: str = "hafs") -> dict:
    """{"best": {...} or None, "candidates": [...], "result": {ayah: words}, "reason": str when best is None}"""
    rec = Recording.hear(audio, Model())
    words = mushaf_words(riwayah)
    import numpy as np
    if float(np.max(rec.db)) < -60:
        return no_recitation("the audio is silent")
    cands = start_candidates(rec.lp, top)
    voiced = voiced_seconds(rec)
    if voiced < MIN_VOICED_S or not cands:
        return no_recitation("no recitation heard", voiced)
    tried = []
    for sc, s, a in cands:
        windows = follow(rec, words, s, a)
        first_surah = next(iter(windows))
        result = align_ayahs(first_surah, rec, windows[first_surah], words, 1.0, then=next_words(first_surah, words))
        m = score_alignment(result, voiced)
        ayahs = sorted(result)
        tried.append({"surah": s, "from_ayah": a, "locate_score": round(sc, 3),
                      "ayahs_found": [ayahs[0], ayahs[-1]] if ayahs else None, **m, "_result": result})
    tried.sort(key=lambda t: -t["score"])
    if tried and tried[0]["score"] < MIN_SCORE:            # refused as it is: does it stop inside an ayah?
        for t in tried[:3]:
            found = unfinished(rec, words, t["surah"], t["from_ayah"], t["_result"], voiced)
            if found and found[1]["score"] >= UNFINISHED_SCORE:
                t.update(found[1], _result=found[0], unfinished=True)
        tried.sort(key=lambda t: -t["score"])
    if not tried or tried[0]["score"] < MIN_SCORE:
        out = no_recitation("no Quran recitation recognised", voiced)
        out["candidates"] = [{k: v for k, v in t.items() if k != "_result"} for t in tried]
        return out
    best = tried[0]
    return {"voiced_s": round(voiced, 1), "best": {k: v for k, v in best.items() if k != "_result"},
            "candidates": [{k: v for k, v in t.items() if k != "_result"} for t in tried],
            "result": best["_result"]}

if __name__ == "__main__":
    out = identify(Path(sys.argv[1]))
    print(json.dumps({k: out[k] for k in ("best", "candidates")}, ensure_ascii=False, indent=1))
