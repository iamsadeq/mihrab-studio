"""A recitation that opens a surah must have that surah's ayah 1 among the places identify() tries.

    python qrm/test_start_candidates.py [SURAH ...]      # default: the 18 surahs the old list could miss (~15 s)

Text only: the "heard" letters are the basmala + the surah's own text with 10% random mishearings (no audio, no model).
"""
from __future__ import annotations
import random, sys
import numpy as np
from quran_word_align.align import BLANK, basmala_words, letters
from quran_word_align.detect import surah_letters
from identify import start_candidates

AT_RISK = [2, 16, 27, 38, 76, 82, 83, 85, 86, 87, 88, 89, 90, 92, 93, 95, 101, 108]


def heard(surah: int, n: int, rnd: random.Random) -> np.ndarray:
    basmala = [x for _, t in basmala_words() for x in letters(t)] if surah not in (1, 9) else []
    seq = (basmala + list(surah_letters(surah, "hafs")))[:n]
    alphabet = sorted(set(surah_letters(2, "hafs")))
    frames = [f for x in seq for f in ((rnd.choice(alphabet) if rnd.random() < 0.10 else x), BLANK)]
    lp = np.zeros((len(frames), 64))
    lp[np.arange(len(frames)), frames] = 1
    return lp


if __name__ == "__main__":
    rnd = random.Random(1)
    surahs = [int(x) for x in sys.argv[1:]] or AT_RISK
    missed = [s for s in surahs if (s, 1) not in {(a, b) for _, a, b in start_candidates(heard(s, 400, rnd), 6)}]
    print(f"{len(surahs) - len(missed)}/{len(surahs)} surah openings tried" + (f", MISSED {missed}" if missed else ", all OK"))
    sys.exit(bool(missed))
