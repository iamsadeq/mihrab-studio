# Quran recitation alignment: forced-alignment tools and existing ayah/word timing data

Researched 2026-11-29. Scope: every way to get ayah-level and word-level start/end times for a recitation once the surah and ayah range are known or roughly known. Covers tools that work on unknown reciters, plus existing timing datasets for well-known reciters. Preference is for free tools that run locally on Windows.

## 1. cpfair/quran-align: how it works, accuracy, license, maintenance, use on new reciters

### Takeaway
quran-align was the original word-level Quran aligner. Its released CC BY 4.0 timing data for EveryAyah reciters is still useful. As a tool for new reciters it is effectively a dead end: CMU Sphinx, Unix-only, a training script that was never published, and roughly ten years old. Treat it as a data source, not a pipeline.

### Cited Findings
- **Pipeline:**
  1. Train a speaker-specific CMU Sphinx acoustic model on that reciter's verse-by-verse audio, with a Quran language model.
  2. Recognize each ayah with PocketSphinx, using a dictionary filtered to that ayah's words.
  3. Match the recognized words to the reference text (insertions, deletions, transpositions).
  4. Refine boundaries to syllable edges using MFCC features.

  — [cpfair/quran-align README](https://github.com/cpfair/quran-align)
- **Input and word definition:** It needs EveryAyah-style audio (one file per ayah). A "word" is a space-separated token in Tanzil's `quran-uthmani.txt`. Muqatta'at letters are aligned letter by letter but output as one word. — [README](https://github.com/cpfair/quran-align)
- **Accuracy:**
  - Checked against ElMohafez, which uses an independent method: average deviation under 73 ms per span, average standard deviation 139 ms, across 6 recordings.
  - 98.5–99.9% of words were segmented individually.
  - The biggest errors come where the reciter repeats or skips a phrase, generally under 1% of words.
  - There is no human-reviewed ground truth.

  — [README](https://github.com/cpfair/quran-align)
- **Output:** JSON per ayah, with `segments` as `[word_start_idx, word_end_idx (exclusive), start_ms, end_ms]` plus insertion, deletion and transposition stats. Some words can be missing. — [README](https://github.com/cpfair/quran-align)
- **License:**
  - Code: MIT.
  - Pre-generated timing data ("many" recitations, in GitHub Releases): CC BY 4.0.

  — [README](https://github.com/cpfair/quran-align)
- **Running on new audio:**
  - The script that builds the speech-model training inputs is in what the author calls an "unpublishable state", so you must recreate it.
  - It needs PocketSphinx, SphinxTrain, cmuclmtk and a C++11 compiler on a Unix-like system. Windows works only through Bash/WSL.
  - WAVs must come from ffmpeg, because the code hard-codes the audio data offset.

  — [README](https://github.com/cpfair/quran-align)
- **Repo state:** 27 commits, 8 open issues, 269 stars, 46 forks. — [GitHub](https://github.com/cpfair/quran-align)
- **Age:** A search summary describes the repo as about 10 years old. — [search summary of GitHub results](https://github.com/cpfair/quran-align)

### Inferences
- It is unusable for arbitrary unknown reciters without major reverse-engineering. It also needs about a full Quran of that reciter's audio to train a speaker model, which a reaction-video pipeline will never have.
- Its released JSON is still a good CC BY 4.0 source of word timings for EveryAyah per-ayah files.

### Gaps
- The exact list of reciters in the Releases and the date of the last commit were not visible on the fetched page.

## 2. General forced aligners usable for Classical Arabic (ctc-forced-aligner, torchaudio MMS_FA, aeneas, MFA, WhisperX, stable-ts)

### Takeaway
CTC-based aligners (ctc-forced-aligner, torchaudio MMS_FA, WhisperX's wav2vec2 step) are the practical general option. They chunk long audio and give word or character times. Their stock models were trained on read or MSA speech, not tajweed, and the default MMS model works on romanized text, so diacritics and madd are not modelled explicitly. Quran-specific CTC models (section 3) are the better fit. aeneas is TTS-plus-DTW, weak at word level and stale. MFA has no confirmed official Arabic model, but a community MFA model for Quran (Hafs) exists.

### Cited Findings

**ctc-forced-aligner (MahmoudAshraf97)**
- A Python CTC forced aligner built on Hugging Face Wav2Vec2, HuBERT or MMS models. — [repo](https://github.com/MahmoudAshraf97/ctc-forced-aligner)
- **Models:**
  - Default: `MahmoudAshraf/mms-300m-1130-forced-aligner`. It needs `--romanize` for non-Latin scripts.
  - The README shows an Arabic example with `--language "ara"` and the native-Arabic-vocabulary model `jonatasgrosman/wav2vec2-large-xlsr-53-arabic`.

  — [repo](https://github.com/MahmoudAshraf97/ctc-forced-aligner)
- **Long audio:** chunked with `--window_size` (default 30 s) and `--context_size` (default 2 s overlap). It claims "at least 5X less memory" than the torchaudio API. — [repo](https://github.com/MahmoudAshraf97/ctc-forced-aligner)
- **Output:** JSON at `--split_size` sentence, word (default) or char. — [repo](https://github.com/MahmoudAshraf97/ctc-forced-aligner)
- **License and install:**
  - Code: BSD-2-Clause. The default model is CC-BY-NC 4.0, so swap models for commercial use.
  - Install: `pip install git+https://github.com/MahmoudAshraf97/ctc-forced-aligner.git`. ffmpeg is required.
  - About 581 stars. No tagged releases.

  — [repo](https://github.com/MahmoudAshraf97/ctc-forced-aligner)

**torchaudio MMS_FA**
- `torchaudio.functional.forced_align` was deprecated in 2.8 with removal planned for 2.9. The MMS_FA pipeline calls it internally. — [torchaudio 2.9 forced_align docs](https://docs.pytorch.org/audio/2.9.0/generated/torchaudio.functional.forced_align.html); [2.8 tutorial](https://docs.pytorch.org/audio/2.8/tutorials/ctc_forced_alignment_api_tutorial.html)
- Tutorial pages still exist for 2.11. — [2.11 tutorial](https://docs.pytorch.org/audio/2.11.0/tutorials/forced_alignment_for_multilingual_data_tutorial.html)
- MMS_FA needs transcripts romanized (uroman) and normalized to its Latin character set. — [multilingual tutorial](https://docs.pytorch.org/audio/stable/tutorials/forced_alignment_for_multilingual_data_tutorial.html)
- The MMS_FA weights are CC BY-NC 4.0, as flagged in the ayahreel-words project, which uses MMS_FA for Quran word timing. — [Mulhimfy/ayahreel-words](https://github.com/Mulhimfy/ayahreel-words)

**WhisperX**
- It picks a language-specific wav2vec2 alignment model from torchaudio or Hugging Face. — [WhisperX fork README](https://github.com/jebdu/whisperX/blob/main/README.md)
- `jonatasgrosman/wav2vec2-large-xlsr-53-arabic` is an XLSR-53 CTC model trained on Common Voice and the Arabic Speech Corpus. It takes 16 kHz input. — [model card](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-arabic)

**aeneas**
- Builds a sync map between text fragments and audio using TTS (eSpeak) plus DTW. — [PyPI aeneas](https://pypi.org/project/aeneas/1.6.0.0)
- Its README says it "was not designed with word-level alignment in mind" and may be inferior to ASR-based aligners. — [search result, aeneas README](https://github.com/mgaitan/aeneas)
- The latest PyPI version found was 1.7.3.0. A fork, aeneas-ng, exists. — [aeneas-ng](https://pypi.org/project/aeneas-ng/)

**Montreal Forced Aligner (MFA)**
- The MFA 1.0 docs list Arabic as "Not available yet". — [MFA v1 pretrained models](https://montreal-forced-aligner.readthedocs.io/en/v1.0/pretrained_models.html)
- A 2026 paper says MFA 3.0 dictionaries cover 22 languages, but the snippet did not say whether Arabic is one of them. — [arXiv 2606.18466](https://arxiv.org/pdf/2606.18466)
- A community model, "MFA Acoustic Model for Quranic Recitation (Hafs)", targets MFA 3.4. Its dictionary has 20,967 entries. It is Hafs-only. — [Quran-Lab/mfa-quran-hafs](https://huggingface.co/Quran-Lab/mfa-quran-hafs)

**Other approaches**
- Whisper-based ASR word matching is imprecise: the Sabeel project notes ayah starts can be off by a second or more with a base Whisper model. — [search summary, mohammedhany990/Sabeel](https://github.com/mohammedhany990/Sabeel)

### Inferences
- **Diacritized text:**
  - MMS_FA and the default ctc-forced-aligner model work on romanized text, so harakat are reduced to uroman's Latin approximation.
  - Native-Arabic models like jonatasgrosman's were trained mostly on undiacritized MSA transcripts. Strip tashkeel and Uthmani marks (small alif, waqf signs) before aligning, then map indices back to the Uthmani words.
- **Elongations (madd) and ghunna:** CTC handles stretched vowels naturally, because a token can repeat or blank across many frames. The bigger risk is MSA-trained models drifting on tajweed-heavy mujawwad. Quran-trained models (section 3) are safer.
- **Windows:** ctc-forced-aligner is the easiest general tool, since it is pure pip and works on CPU or GPU. MFA works on Windows through conda. cpfair's tool does not run natively.
- **Unmatched audio:** For audio that is not in the transcript (takbeer, a du'a), CTC aligners typically use a "star"/wildcard token. I believe both torchaudio MMS_FA (`with_star`) and ctc-forced-aligner (a `star_frequency` option) offer one, but I did not verify this in the fetched pages. Check before relying on it.

### Gaps
- stable-ts: found no sources on Arabic or Quran alignment quality.
- WhisperX: the default `ar` alignment model was not confirmed from source code. Check `DEFAULT_ALIGN_MODELS_HF` in `whisperx/alignment.py`.
- Whether torchaudio 2.9+ actually removed `forced_align` was not confirmed.
- No head-to-head benchmark of the general aligners on Quran audio was found.

## 3. Quran-specific alignment and segmentation repos and papers

### Takeaway
By 2026 there are several active Quran-specific pipelines that work on unknown reciters. They pair a Quran-trained CTC acoustic model, which is far better than MSA models for tajweed, with ayah finding, pause segmentation and repeat handling. The strongest documented one is **voltarostudio/quran-word-align** (MIT, measured accuracy, repeat-aware, surah auto-detect). **obadx/recitations-segmenter** is the best pause/waqf splitter. The **Quran Multi-Aligner** Hugging Face Space is the no-install option.

### Cited Findings

**voltarostudio/quran-word-align**
- **Model:** `quran-asr-tiny`, a 16M-parameter Conformer-CTC trained on recitations (MIT). It outputs letter probabilities every 40 ms. — [repo](https://github.com/voltarostudio/quran-word-align)
- **Method:**
  - It follows the surah one minute at a time to find ayahs, then CTC-aligns each ayah's words in its own window.
  - Silence and non-text sounds are excluded.
  - Confidence per word is the mean over its letters of the top probability.

  — [repo](https://github.com/voltarostudio/quran-word-align)
- **Repeats:** The path may jump back to an earlier word at a cost, and repeated words are listed again in the order heard. — [repo](https://github.com/voltarostudio/quran-word-align)
- **Input:**
  - Python 3.10+ and ffmpeg. The model is 19 MB.
  - The surah can be given or auto-detected.
  - Ayah timings are optional: `--timings`, or `--ayah-timings` for mp3quran's. The author warns mp3quran timings are "off by an ayah or more in some surahs".

  — [repo](https://github.com/voltarostudio/quran-word-align)
- **Output:** `aligned/<surah>.json` with words as `[word, start_ms, end_ms, confidence]`, plus CSV, SRT, WebVTT and Quran.com-style segments. — [repo](https://github.com/voltarostudio/quran-word-align)
- **Accuracy (author's checks):**
  - All 10,871 ayahs were found.
  - Ayah starts within 1 s of mp3quran timings: 98.6% Hafs, 100% Warsh, 99.6% Qalun.
  - Words after a pause start within 80 ms of the voice returning: 99.3% Hafs, 97.5% Warsh, 97.9% Qalun.
  - Word starts within 0.25 s of Quran.com's for 90–96% of words: Abdul Basit 92%, Husary 90%, Shatri 96%.
  - Word starts run about 0.1 s later than Quran.com's on average.
  - Confidence is predictive: about 90% of words above 0.85 agree with Quran.com, versus 15% of words below 0.3.

  — [repo](https://github.com/voltarostudio/quran-word-align)
- **License and data:** code and model MIT, timing dataset CC BY 4.0. The dataset covers 111 mp3quran recitations (103 Hafs, 5 Warsh, 3 Qalun). — [repo](https://github.com/voltarostudio/quran-word-align)

**obadx/recitations-segmenter**
- Splits recitations at pauses (waqf) using a fine-tuned `facebook/w2v-bert-2.0` frame classifier, for audio of any length. pip package with a CLI. — [PyPI](https://pypi.org/project/recitations-segmenter); [model obadx/recitation-segmenter-v2](https://hf-mirror.492719920.workers.dev/obadx/recitation-segmenter-v2)
- **Reported accuracy:**
  - Model card: accuracy 0.9958, F1 0.9964.
  - Paper: 0.9935 accuracy and 0.99476 F1 on unseen full recitations.
  - The paper explains that Silero VAD and pyannote performed poorly on Quran audio.

  — [arXiv 2509.00094](https://arxiv.org/abs/2509.00094)
- **Caveat:** it treats sakt (a short breathless pause) as a full waqf. — [quantized mirror card](https://huggingface.co/TheGreatQuran/recitation-segmenter-v2-quantized)
- The same author group's paper is about pronunciation error detection (the "Muaalem" line of work). — [arXiv 2509.00094](https://arxiv.org/abs/2509.00094)

**Quran Multi-Aligner (Hugging Face Space, hetchyy)**
- It "transcribe[s] and split[s] any recitation by pauses within 1-2 minutes" and gives pause-, verse-, word- and character-level timestamps as JSON. — [Space](https://hetchyy-quran-multi-aligner.hf.space)
- **Compute:** ZeroGPU with daily quotas, or unlimited CPU.
- **API:** Gradio client endpoints `/process_audio_session` and `/process_url_session`. The URL endpoint accepts mp3quran URLs.

  — [client_api.md (search snippet)](https://huggingface.co/spaces/hetchyy/Quran-multi-aligner/blob/main/docs/client_api.md)

**Itqan-community/Munajjam**
- Ayah-level timestamps from full-surah audio. It transcribes with faster-whisper using Quran-tuned (Tarteel) Whisper models.
- **Alignment strategies:** auto, hybrid, DP or greedy. It also does drift correction, overlap fixing and snapping boundaries to energy minima.
- Python 3.10+, PyTorch, Docker API server, MIT license. No accuracy figures.

  — [repo](https://github.com/Itqan-community/Munajjam)
- PR #126 adds breath-group splitting plus Wav2Vec2 CTC word and ayah alignment, with Hafs and Warsh references. — [PR #126](https://github.com/Itqan-community/Munajjam/pull/126)

**Other repos**
- **HsnSaboor/quran-forced-align:** whole-surah Zipformer2-CTC with Viterbi alignment against a phoneme sequence, and repeat detection for hifz-style recitation. — [repo (search summary)](https://github.com/HsnSaboor/quran-forced-align)
- **Iam-Muslim/QuranReciteToText:** CPU pipeline claiming segment, word and letter timing via a Zipformer Arabic tajweed-phoneme CTC model. — [repo (search summary)](https://github.com/Iam-Muslim/QuranReciteToText)
- **Mulhimfy/ayahreel-words:** MMS_FA word timing on GitHub Actions, published as static JSON. Non-commercial, because of the MMS license. — [repo](https://github.com/Mulhimfy/ayahreel-words)
- **quraniio/quran-timing-helper:** a CLI that generates word-level timing files. — [gitea](https://gitea.com/quraniio/quran-timing-helper)
- **Quran-Lab MFA Hafs model:** see section 2. — [HF](https://huggingface.co/Quran-Lab/mfa-quran-hafs)

### Inferences
- **Recommended local Windows pipeline for an unknown reciter (e.g. a prayer clip), known surah and ayah range:**
  1. Run recitations-segmenter to cut at waqf pauses and drop silence.
  2. Run quran-word-align on the surah, or on the ayah slice, for word and ayah times with confidence.
  3. Re-check low-confidence words.

  ctc-forced-aligner with a Quran CTC model is the fallback. The Multi-Aligner Space is the zero-setup cross-check.
- All the Quran-specific tools above post-date 2024 and show 2025–2026 activity. cpfair is the only clearly abandoned one.

### Gaps
- No public "Tarteel segmenter" repo was found. Tarteel's contribution seen here is the Quran Whisper models used by Munajjam.
- The Multi-Aligner's models, license and accuracy are undocumented on pages I could fetch (client_api.md returned 401).
- I found no independent benchmark comparing quran-word-align, Munajjam, Multi-Aligner and HsnSaboor.

## 4. Existing timing data (quran.com API v4, QUL, EveryAyah, mp3quran, other datasets)

### Takeaway
For famous reciters the timings already exist:

| Source | What it has | License |
|---|---|---|
| quran.com / Quran Foundation API v4 | Ayah plus word `segments` for chapter (gapless) audio | Bearer token; terms not checked |
| QUL (qul.tarteel.ai) | 133 recitations, 59 "with segments", JSON/SQLite downloads | Not stated on page |
| cpfair, quran-word-align, Tadabur, Quran-MD | Bulk word timings | CC BY 4.0 / CC BY-NC 4.0 / CC0 |

Word timing in quran.com has known errors for some reciters and surahs.

### Cited Findings

**quran.com / Quran Foundation Content API v4**
- **Chapter-reciter audio endpoint:**
  - `segments` (boolean, default false). When true, `audio_file.timestamps[]` gives `verse_key`, `timestamp_from`, `timestamp_to` and `segments` as `[word_index (1-based), start_ms, end_ms]`.
  - All times are in milliseconds.
  - Example audio comes from `download.quranicaudio.com/qdc/abu_bakr_shatri/murattal/1.mp3`.
  - The docs example shows negative `duration` values, which are unexplained.

  — [API doc](https://api-docs.quran.foundation/docs/content_apis_versioned/4.0.0/chapter-reciter-audio-file/)
- **Auth:** errors 401 and 403 imply a bearer token with scopes. — [API doc](https://api-docs.quran.foundation/docs/content_apis_versioned/4.0.0/chapter-reciter-audio-file/)
- **Related endpoints:**
  - "Get timestamp range" uses chapter-reciter IDs from `/resources/chapter_reciters`, not ayah-by-ayah recitation IDs.
  - "Lookup verse by timestamp" returns the closest verse segment for a time.

  — [timestamp range](https://api-docs.quran.com/docs/content_apis_versioned/4.0.0/audio-reciter-timestamp/); [lookup](https://api-docs.quran.com/docs/content_apis_versioned/4.0.0/audio-reciter-lookup/)
- **Word audio is not timing:** the `wbw/001_001_001.mp3` files are single-word clips, not timing data. — [SDK audio docs](https://api-docs.quran.com/docs/sdk/audio)
- **Known errors:**
  - A user reports wrong word timing for Abdul Basit (Murattal) in Al-Baqarah and others, and for Ali Jaber and Sudais in Al Imran. Example: in Abdul Basit's 3:200, the audio was still on an earlier ayah.
  - The Quran.com team acknowledged the report on 12 July 2026, with no fix confirmed.

  — [feedback.quran.com](https://feedback.quran.com/audio-issues/p/incorrect-timing-for-recitations)

**QUL (Quranic Universal Library, Tarteel)**
- 133 recitations, labelled "Ayah by Ayah" or "Surah by Surah". 59 are tagged "With segments".
- Only Mishari al-Afasy (Murattal) is explicitly tagged with "Word segments". Abdul Basit Mujawwad also has letter-segment JSON and SQLite.
- Most entries download as JSON and SQLite.
- Reciters include Sudais, Afasy, Husary, Abdul Basit, Maher al-Muaiqly and Saad al-Ghamdi.
- No license is stated on the page; there is a link to the terms of use.

  — [qul.tarteel.ai/resources/recitation](https://qul.tarteel.ai/resources/recitation)

**EveryAyah**
- Per-ayah MP3 folders, e.g. `everyayah.com/data/Alafasy_128kbps/`.
- About 80 entries, of which about 7 are translations. Bitrates run from 16 to 192 kbps.
- Some sets are incomplete: Ibrahim Akhdar 64 kbps is missing 6,236 files and Mustafa Ismail 48 kbps is missing 4,220.
- The site links a `/data/timings_files/` section whose format is undescribed.
- No terms of use are stated.

  — [everyayah.com recitations](https://everyayah.com/recitations_ayat.html)

**mp3quran.net**
- The v3 API documents `/api/v3/reciters` (with moshaf server URLs) and `/api/v3/suwar`. I found no documented ayah-timing endpoint. — [mp3quran API](https://mp3quran.net/ar/api)
- mp3quran ayah timings do exist (quran-word-align can consume them), but they are "off by an ayah or more in some surahs". — [quran-word-align](https://github.com/voltarostudio/quran-word-align)

**Bulk datasets**
- **cpfair/quran-align releases:** word timings for EveryAyah recitations, CC BY 4.0. — [repo](https://github.com/cpfair/quran-align)
- **quran-word-align dataset:** word timings for 111 mp3quran recitations, CC BY 4.0, release dataset-v3.4. — [repo](https://github.com/voltarostudio/quran-word-align)
- **quranlab/quran-audio (HF):**
  - Parquet, EveryAyah audio URLs, a `has_word_timing` flag, 47 recitation variants.
  - License "mixed-per-row-reference-and-cc-by-timing".
  - A search snippet cites about 1% forced-alignment artifacts.

  — [HF dataset](https://huggingface.co/datasets/quranlab/quran-audio)
- **Tadabur:**
  - 1,400+ hours, 600+ reciters, word-level timestamps from automatic alignment.
  - CC BY-NC 4.0 (research and education only). Also ships Tadabur-Whisper-Small.

  — [Tadabur README](https://raw.githubusercontent.com/fherran/tadabur/main/README.md); [arXiv 2604.18932](https://arxiv.org/pdf/2604.18932)
- **Quran-MD (NeurIPS 2025 / arXiv Jan 2026):**
  - Verse audio from 32 reciters plus word-aligned audio. CC0 badge.
  - Data: `huggingface.co/datasets/Buraaq/quran-audio-text-dataset`.

  — [arXiv 2601.17880](https://arxiv.org/abs/2601.17880)

### Inferences
- **If the clip is a known studio recitation** (e.g. Afasy, Husary, Shatri, Abdul Basit): pull quran.com segments or QUL JSON and skip alignment. Then just find the clip's offset inside the surah file, for example by cross-correlation.
- **Reaction videos of live prayers or unknown reciters:** existing data won't apply, so you must align.

### Gaps
- QUL and quran.com licence and terms for reuse of segment data were not read.
- The format of EveryAyah's `timings_files` was not inspected.
- I found no evidence of "KSU Quran timing files" in any source.
- The exact list of reciters with word segments on quran.com was not retrieved.

## 5. Handling repeated ayahs, restarts mid-ayah, and non-Quran audio (takbeer, Fatiha in prayer)

### Takeaway
Plain forced alignment assumes the transcript matches the audio exactly, so repeats, restarts and takbeer break it. Handle them in two ways:
- Segment first: pause/waqf segmentation, then match each segment to ayah text.
- Use a repeat-aware aligner: quran-word-align's backward jumps, HsnSaboor's repeat detection.

Then mark or skip anything unmatched.

### Cited Findings
- **cpfair:** its largest errors are where the reciter repeats or skips a phrase (generally under 1% of words). — [cpfair README](https://github.com/cpfair/quran-align)
- **quran-word-align:** allows the alignment path to return to an earlier word at a cost and lists repeated words in the order heard. It excludes "silence and non-text sounds". — [repo](https://github.com/voltarostudio/quran-word-align)
- **HsnSaboor/quran-forced-align:** includes repeat detection for hifz-style recitations. — [repo](https://github.com/HsnSaboor/quran-forced-align)
- **Munajjam PR #126:** splits audio into breath groups before word and ayah alignment. — [PR](https://github.com/Itqan-community/Munajjam/pull/126)
- **Quran Multi-Aligner:** detects speech segments, recognizes the text, then aligns with the Quran, so the matching is driven by recognition rather than a fixed transcript. — [client_api.md snippet](https://huggingface.co/spaces/hetchyy/Quran-multi-aligner/blob/main/docs/client_api.md)
- **recitations-segmenter:** splits at waqf. General VADs (Silero, pyannote) perform poorly on recitation. — [arXiv 2509.00094](https://arxiv.org/abs/2509.00094)

### Inferences
Practical recipe for prayer and reaction clips:
1. Segment at pauses.
2. Run Quran ASR (Tadabur-Whisper or Tarteel Whisper) or CTC scoring on each segment against the expected ayah range, including isti'adha, basmala and Fatiha as candidate texts.
3. Label segments that match nothing (takbeer "Allahu akbar", "sami' Allahu liman hamidah", "amin", crowd noise) as non-Quran, and drop them from the alignment.
4. Force-align each matched segment to its ayah text.
5. When a segment matches an ayah already aligned, treat it as a repeat and keep both occurrences with their own times.

This is a design proposal, not a documented feature of any one tool.

### Gaps
- I found no tool that explicitly documents handling takbeer or prayer-movement phrases.
- I found no documentation of restart handling (a reciter stopping mid-word and going back) beyond quran-word-align's backward-jump cost.

## 6. Practical accuracy: typical boundary error, and whether human review is needed

### Takeaway
Expect word-boundary agreement within about 70–250 ms for most words, ayah starts within 1 s about 99% of the time, and roughly 1–10% of words needing a look. For on-screen word highlighting, budget a quick human review pass driven by low-confidence words and repeat or skip regions.

### Cited Findings
- **cpfair:** average deviation under 73 ms per span (SD 139 ms) against ElMohafez. Under 1% of words badly wrong, at repeats and skips. — [cpfair README](https://github.com/cpfair/quran-align)
- **quran-word-align:**
  - Ayah starts within 1 s for 98.6–100%.
  - Post-pause word onsets within 80 ms for 97.5–99.3%.
  - Word starts within 250 ms of Quran.com for 90–96%.
  - A systematic offset of about 0.1 s against Quran.com.

  — [repo](https://github.com/voltarostudio/quran-word-align)
- **Existing data has errors too:** quran.com has wrong word timings for some reciters and surahs. mp3quran ayah timings are sometimes off by a whole ayah. quranlab's data has about 1% artifacts. — [feedback.quran.com](https://feedback.quran.com/audio-issues/p/incorrect-timing-for-recitations); [quran-word-align](https://github.com/voltarostudio/quran-word-align); [quranlab dataset](https://huggingface.co/datasets/quranlab/quran-audio)
- **Whisper-only alignment:** ayah starts can be off by more than 1 s. — [Sabeel (search summary)](https://github.com/mohammedhany990/Sabeel)

### Inferences
- **Ayah-level captions** (one ayah on screen at a time): automatic output is near-production quality. Spot-check the starts.
- **Word-level karaoke highlighting:**
  - Flag words with confidence under about 0.5 and any repeat or skip region for review in a simple timeline UI.
  - A global offset tweak (around ±100 ms) may also be wanted, because highlight timing perception differs. quran-word-align and Quran.com differ by about 0.1 s systematically.

### Gaps
- No ground-truth, human-labelled Quran word-boundary benchmark was found. Every accuracy number above is agreement between two automatic systems, not error against human labels.
