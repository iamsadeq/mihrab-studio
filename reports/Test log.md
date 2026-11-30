# Test log

Each test runs blind: no surah is given. **Answer key** = the times the published reel's on-screen ayah text changes. The key is read at 0.5 s steps, so it has about ±0.25 s error of its own.

| # | Date | Clip | Expected | Found | Ayah starts vs key | Words < 0.5 conf | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | 2026-11-29 | DMX8Pp3ILZ0 (At-Tin, 63 s) | 95:1–8 | 95:1–8 (score 0.896, next 0.193) | all within 0.36 s | 0 / 34 | ✅ Pass |
| 1b | 2026-11-29 | Same clip + echo, takbeer, repeated ayah 4 | 95:1–8 | 95:1–8 (0.77, next 0.22) | within 0.36 s (one at 0.52 s) | ≤ 1 | ✅ Pass |
| 2 | 2026-11-29 | [DF79BAooAw0](https://www.instagram.com/reel/DF79BAooAw0/) (Taha, 50 s) | 20:1–6 | 20:1–6 (0.854, next 0.813) | all within 0.41 s | 1 / 32 | ✅ Pass |

| 3 | 2026-11-30 | `13264201-hd_1080_1920_30fps.mp4` (stock mosque b-roll, 15 s) | no recitation (audio track is silent, −91 dB) | "the audio is silent" | — | — | ✅ Pass, after a fix |
| 3b | 2026-11-30 | Pink noise, a 220 Hz tone, normal Arabic speech (TTS), normal English speech (TTS) | no recitation | all rejected; top scores 0.0 / – / 0.118 / 0.011 | — | — | ✅ Pass |

**Test 3 fix:** silent audio crashed `identify.py` (IndexError). It now returns `best: None` with a reason:
- the audio is silent;
- or less than 2 s of voice;
- or the best score is under 0.35.

Real recitations score 0.77–0.90 and non-Quran audio scores 0.12 or less, so the 0.35 cut-off has a wide margin on both sides. The bot will answer "No recitation found in this file" instead of failing.

## Test 2 detail: Taha 20:1–6
| Ayah | System (s) | Key (text appears) | Difference vs key midpoint |
|---|---|---|---|
| 1 | 0.20 | 0.0 | +0.20 (clip start) |
| 2 | 2.60 | 2.0–2.5 | +0.35 |
| 3 | 13.16 | 12.5–13.0 | +0.41 |
| 4 | 21.00 | 21.0–21.5 | −0.25 |
| 5 | 33.04 | 32.5–33.0 | +0.29 |
| 6 | 38.68 | 38.5–39.0 | −0.07 |

The editor split long ayahs into parts, and the system's word times also match those split points:
- 2b `ٱلۡقُرۡءَانَ`: 8.84 vs 8.5–9.0
- 4b `وَٱلسَّمَٰوَٰتِ`: 28.44 vs 28.5–29.0
- 6b `وَمَا فِي ٱلۡأَرۡضِ`: 42.04 vs 41.5–42.0
- 6c `وَمَا تَحۡتَ`: 46.44 vs 46.0–46.5

So the template can split long ayahs on word times too.

**Bug found and fixed:** the candidates "start at 20:1" and "start at 20:4" got the same score, and only the list order picked the right one. `qrm/identify.py` now multiplies the score by **coverage**, the share of the voiced audio that the candidate explains. 20:1 now wins on merit. Tests 1 and 1b still pass after the change.

## Still untested
- Raw mosque prayer audio, where the reel audio has not been edited.
- Al-Fatiha before the surah.
- Long recordings (10 min+).
- Clips that start mid-surah. Test 2's runner-up (20:2, 0.813) shows that neighbouring start ayahs score close, so the preview must show the ayah range for a human check.
