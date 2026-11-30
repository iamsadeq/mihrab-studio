"""Pick the best 30-60 s reels out of a long aligned recitation.

A window is a run of whole ayahs. It must start where an al-Muyassar group starts and end where one
ends: al-Muyassar explains ayahs that belong together as one group (15:12-13), so its groups are a
good proxy for "the meaning is complete here". Among the windows that fit, the score prefers:
- a length near TARGET_S,
- well-heard words (high confidence, few low ones),
- the start of the surah (a natural opening).
Several non-overlapping windows are returned, best first, so one long recording fills several days.
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = json.loads((ROOT / "data" / "quran.json").read_text(encoding="utf-8"))

MIN_S, MAX_S, TARGET_S = 25.0, 60.0, 48.0
LEAD_S, TAIL_S = 0.4, 1.2          # audio kept before the first word / after the last


def ayah_spans(result: dict[int, list]) -> list[tuple[int, float, float, list[float]]]:
    """(ayah, start s, end s, word confidences), in recitation order."""
    spans = []
    for a in sorted(result):
        ws = result[a]
        spans.append((a, min(w[1] for w in ws) / 1000, max(w[2] for w in ws) / 1000, [w[3] for w in ws]))
    return spans


def group_head(surah: int, ayah: int) -> bool:
    return "tafsir_of" not in DB.get(f"{surah}:{ayah}", {})


def group_tail(surah: int, ayah: int) -> bool:
    nxt = DB.get(f"{surah}:{ayah + 1}")
    return nxt is None or "tafsir_of" not in nxt


def candidates(surah: int, result: dict[int, list], audio_s: float) -> list[dict]:
    spans = ayah_spans(result)
    out = []
    for i, (a0, s0, _, _) in enumerate(spans):
        if not group_head(surah, a0):
            continue
        confs: list[float] = []
        for j in range(i, len(spans)):
            a1, _, e1, c = spans[j]
            confs += c
            start = max(0.0, s0 - LEAD_S)
            end = min(audio_s, e1 + TAIL_S)
            dur = end - start
            if dur > MAX_S:
                break
            if dur < MIN_S or not group_tail(surah, a1):
                continue
            mean = sum(confs) / len(confs)
            low = sum(1 for x in confs if x < 0.5) / len(confs)
            length_fit = max(0.0, 1 - abs(dur - TARGET_S) / 30)
            score = 0.45 * length_fit + 0.45 * mean - 0.6 * low + (0.1 if a0 == 1 else 0.0)
            out.append({"surah": surah, "from": a0, "to": a1, "start": round(start, 2), "end": round(end, 2),
                        "duration": round(dur, 2), "mean_conf": round(mean, 3), "low_share": round(low, 3),
                        "score": round(score, 3)})
    return sorted(out, key=lambda w: -w["score"])


def pick(surah: int, result: dict[int, list], audio_s: float, limit: int = 20) -> list[dict]:
    """Best non-overlapping windows, best first. If nothing fits (a short clip), the whole clip."""
    chosen: list[dict] = []
    for w in candidates(surah, result, audio_s):
        if all(w["to"] < c["from"] or w["from"] > c["to"] for c in chosen):
            chosen.append(w)
            if len(chosen) >= limit:
                break
    if not chosen:
        spans = ayah_spans(result)
        confs = [x for *_, c in spans for x in c]
        chosen = [{"surah": surah, "from": spans[0][0], "to": spans[-1][0], "start": 0.0, "end": round(audio_s, 2),
                   "duration": round(audio_s, 2), "mean_conf": round(sum(confs) / len(confs), 3),
                   "low_share": round(sum(1 for x in confs if x < 0.5) / len(confs), 3), "score": 0.0,
                   "whole_clip": True}]
    return chosen


def cut_result(result: dict[int, list], window: dict) -> dict[int, list]:
    """The window's ayahs with word times shifted to the cut audio (ms)."""
    off = int(window["start"] * 1000)
    return {a: [[w[0], w[1] - off, w[2] - off, w[3]] for w in ws]
            for a, ws in result.items() if window["from"] <= a <= window["to"]}
