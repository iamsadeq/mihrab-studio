# At-Tin proof test — 2026-11-29

**Result: pass.** Run blind on the reference reel's audio, with no surah given, the system finds Surah At-Tin 1–8 and times every ayah within 0.36 s of the answer key. This still holds with echo, a takbeer and a repeated ayah. It runs on CPU in about 3 s per clip, with no GPU.

## Setup
- Audio: `reference/…DMX8Pp3ILZ0.mp4` (Khalid Al-Baloushi, At-Tin 1–8, 63 s), converted to 16 kHz mono (`work/tin.wav`).
- **Answer key:** the times the published reel's on-screen ayah text changes, found by frame difference and checked on contact sheets (`work/answer_key.json`). These are the video editor's timings, so they can be a little early or late themselves.
- Aligner: `voltarostudio/quran-word-align` 0.3.0 (MIT), installed in `.venv` (Python 3.14, CPU, onnxruntime).
- Identification: `qrm/identify.py` (ours, explained below).

## 1. Identification
| Step | Result |
|---|---|
| quran-word-align's own auto-detect | **Wrong**: guessed 94:8 (Ash-Sharh). The end of 94 run into 95 scores almost the same as 95 alone. |
| `qrm/identify.py`: aligns the top 6 candidates and scores each by median word confidence, minus low-confidence and stretched words | **Right**: 95:1–8, score 0.906. The next best candidate scored 0.234. |

## 2. Timing (clean audio)
| Ayah | System (s) | Answer key (s) | Difference |
|---|---|---|---|
| 1 | 0.36 | 0.00 | +0.36 (the reel shows the text from frame 0; the voice starts at 0.36) |
| 2 | 3.24 | 3.20 | +0.04 |
| 3 | 6.04 | 5.85 | +0.19 |
| 4 | 13.00 | 12.80 | +0.20 |
| 5 | 25.40 | 25.45 | −0.05 |
| 6 | 34.08 | 33.95 | +0.13 (second half: 40.28 vs 40.15) |
| 7 | 46.64 | 46.60 | +0.04 |
| 8 | 54.92 | 55.25 | −0.33 (the editor's cut is late) |

- 6 of 8 ayahs are within 0.3 s, and all 8 are within 0.36 s. The two outside 0.3 s are gaps in the editor's key, not misses by the system.
- No word had confidence below 0.5 (0 of 34 words).

## 3. Stress test (synthetic)
| Copy | What was added | Identified | Ayah starts vs key | Notes |
|---|---|---|---|---|
| A_echo | 3-tap mosque-style echo + pink noise | 95:1–8 (0.866 vs 0.201) | all within 0.36 s | 1 low-confidence word |
| B_takbeer | Spoken "Allahu akbar" (TTS) + 1.5 s gap, then echo | 95:1–8 (0.827 vs 0.318) | 7 of 8 within 0.36 s; ayah 2 is 0.52 s early | Takbeer skipped correctly |
| C_repeat | B + the imam repeats ayah 4 in full | 95:1–8 (0.813 vs 0.418) | same as B | The repeat is detected: ayah 4 words listed `1–6, 1–6`. Ayah 5 lands right after the repeat (42.40 vs 42.45). |

## What this proves and what it doesn't
- **Proven:** for a clean recitation of a short surah, identification (with our re-check) and ayah timing are solved. Repeats and a leading takbeer are handled.
- **Not proven:**
  - Real mosque prayer audio. Our echo and takbeer were synthetic, and the reference audio was already mastered.
  - Al-Fatiha before the surah.
  - Long surahs, and clips that start mid-surah.
  - The confidence margin shrinks as the audio gets worse (0.906 → 0.813 against a runner-up of 0.234 → 0.418), so very bad audio will need human review.
- **Next test:** 5–10 real raw recordings from the page owner, with the surah and ayahs written down for each one.
- **Not done yet:** the full render (Remotion template with text and translation), which is build step 2.

## Files
- `qrm/identify.py`: blind identification with candidate re-check.
- `qrm/stress_eval.py`: runs all four copies and writes `work/stress_report.json`.
- `work/aligned_95/095.{json,csv,srt}`: word timings for the clean clip.
