# Reference reels study (2026-11-30)

Nine Instagram reels from the user, saved locally as `tests/refs/r1.mp4`–`r9.mp4`. Each was checked on a 6-frame contact sheet, its loudness was measured (EBU R128), and a spectrogram was drawn. Our own reels were measured the same way for comparison.

## What each reel does
| # | Reciter / page | Length | Background | Text on screen |
|---|---|---|---|---|
| r1 | Alaa Al-Mizjaji | 22 s | Sheikh Zayed Mosque architecture (slow, still shots) | Ayah split into **short phrases (2–4 words)**. Each phrase has its own small UPPERCASE English line right under it. Small reciter credit at the bottom. |
| r2 | Alaa Al-Mizjaji | 23 s | **Real footage of the imam** at the microphone in the mosque, worshippers behind him | Same phrases and English as r1, centred over the footage. A name badge (photo + "ALAA ALMIZJAJI") appears bottom-left for a few seconds. |
| r3 | Alaa Al-Mizjaji | 44 s | **AI cinematic b-roll matched to the meaning**: "who begins creation" → a seed sprouting, then dates and palms | Phrase + UPPERCASE English. Surah title "AN-NAML 27:64" styled bottom-left. |
| r4 | Alaa Al-Mizjaji | 61 s | b-roll matched to the meaning: creatures, sky ("six days"), a waterfall, a dark forest ("those who disbelieve"), a mushaf | Phrase + English, TikTok/X handle pill |
| r5 | (AI image) | 24 s | One AI image of an imam on a hill, drifting particles | Bold Arabic without harakat at the **top**, small serif English above it, a 4-point star ornament |
| r6 | Haitham Al-Dukhain, taraweeh | 57 s | **Real close-up footage** of the imam reciting at the mic | Reciter-name calligraphy, then the surah name, then the ayah plus a small tafsir paragraph, lower-centre. The footage is the star. |
| r7 | Saad (logo) | 46 s | One AI waterfall image | No ayahs: surah-name calligraphy + "watch the full recitation on YouTube". The ayah is in the post title. |
| r8 | Saad | 67 s | **Real footage** of the imam (zoomed, soft) | The ayah sits in a **translucent rounded pill** near the bottom, with the surah name + handles under it |
| r9 | Salah Bukhatir | 94 s | Landscape slideshow | No ayahs: a title (night, surah, ayahs) at the top, the reciter's calligraphic logo in the middle |

### Patterns worth copying
1. **Short phrases with their own translation** (r1–r4). We now do this: each Arabic line gets its matching part of the English.
2. **The text stays small and close.** English sits right under the ayah with almost no gap; we tightened ours. Most use a small UPPERCASE sans for the English. We keep Crimson Pro by your choice, but an UPPERCASE variant is a one-line change if you want it later.
3. **Real footage of the imam is its own popular style** (r2, r6, r8). See "Original footage mode" below.
4. **b-roll matched to the meaning** (r3, r4) beats random scenery. Our LLM can tag each passage's theme (creation, rain, sea, night, punishment, paradise), and the background library can then be tagged the same way.
5. **Branding:** a reciter badge or calligraphic logo, a surah title card, and social handles. These are small and never compete with the ayah.

## The voice: how these reels sound
| Reel | Loudness | Dynamic range (LRA) | Level in the pauses | Brightness (median rolloff) |
|---|---|---|---|---|
| r1–r9 | **−14.0 to −14.1 LUFS** (all) | **1.4–3.7 LU** (heavily compressed; r2 6.1) | **−21 to −28 dB** (pauses are never silent) | 1.1–3.4 kHz (warm); r9 6 kHz |
| ours: Taha | −14.1 | 5.9 | −32.5 dB | 5.7 kHz |
| ours: At-Tin | −14.1 | 1.9 | −24.0 dB | 4.1 kHz |

What this means:
- **Same loudness everywhere (−14 LUFS).** That is the Instagram/YouTube target, so we normalise to it too.
- **Strong compression.** Soft and loud parts are pulled together (LRA around 2–3), so every word is clear even on a phone speaker.
- **Long reverb ("mosque/hall" sound).** The spectrograms show the voice ringing on into the pauses. This is the "studio recitation" feel: a big, warm space.
- **A warm tone.** Most energy is under about 3 kHz, without harsh highs.

### The studio-sound chain this points to (for phone recordings)
1. **Clean:** AI noise removal (DeepFilterNet, free, runs on CPU) and light de-reverb of the small-room sound.
2. **Shape:**
   - high-pass at about 80 Hz;
   - a little warmth at about 200–300 Hz;
   - gentle presence at about 3 kHz;
   - a de-esser.
3. **Even out:** a compressor (about 3:1) and a limiter, aiming for LRA 2–4.
4. **Space:** a large-hall reverb, about 2.5–3.5 s decay, mixed at roughly 20–30% wet. This is what fills the pauses the way the references do.
5. **Finish:** loudness at −14 LUFS, true peak at −1 dBTP.

The reciter's voice, pitch and tajweed are never changed. There is no voice cloning and no AI-generated voice. Next step: test this chain on a real phone recording from the reciter.

## Original footage mode (r2 / r6 / r8 style)
When the recording is a **video of the imam reciting**, offer the footage itself as the visual:
- **Input:** any video from the mosque (phone or camera).
- **Picture:**
  - crop to 9:16 around the imam (centre crop, or face-tracked crop later);
  - a slow push-in;
  - light colour grading;
  - a soft dark gradient at the bottom so the text reads.
- **Text, three choices:**
  - **None:** clean footage, title card only.
  - **Lower third:** ayah + English in a translucent pill near the bottom (r8 style).
  - **Centre:** ayah + English over the footage (r2 style).
- **Sound:** the studio chain above, run on the video's own audio.
- **Bot:** when a video arrives with recitation in it, the format question gets one more option: **🎥 Use the original footage**.

## Done in this round
- Translation follows the shown line: `qrm/translation_split.py`.
  - The split is heuristic, snapped to punctuation and conjunctions. When an OpenRouter key is available, the LLM suggests cut points, accepted only if the parts join back to exactly the original text.
  - It never changes a word.
- The gap between the ayah and its translation is tightened, and the ayah number stays attached to the last word.
