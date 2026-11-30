# Quran recitation ASR and surah:ayah identification (models, repos, datasets, APIs, papers), as of 29 Nov 2026

Method note: web search plus page fetches on 29 Nov 2026. Licenses and last-modified dates for HF repos were pulled from the public Hugging Face API (`https://huggingface.co/api/models/<id>` and `/api/datasets/<id>`) on the same day. Accuracy figures are self-reported by authors unless noted. Most figures come from different test sets and cannot be ranked against each other. The exception is the Quran-Lab 600-clip benchmark table, where all models were scored on the same clips.

## Q1. Which Hugging Face models exist for Quran ASR, with WER/CER, size, license and last update?

### Takeaway
On the only shared benchmark that includes real phone recordings, the leader is **Muno459/fastconformer-quran** (114.6M params, ONNX available): 5.41 WER overall and 8.88 WER on phone audio. It is not-for-profit licensed. The old **tarteel-ai/whisper-base-ar-quran** (Apache-2.0, last touched Dec 2022) holds up on clean audio (2.40 WER) but falls apart on phone audio (23.27 WER). For a free, local, Windows-friendly model that is permissive and robust to non-studio audio, the best candidates are the NVIDIA Arabic FastConformer base (CC-BY-4.0, 16.77 WER on phone audio) or its CC-BY-4.0 Quran fine-tune mohammed/fastconformer-quran-ar (no noisy-audio score published).

### Cited Findings
**Shared benchmark (Quran-Lab 600 clips: 200 EveryAyah held-out studio, 200 unseen QUL reciter, 200 Tarteel "tlog" phone-mic recordings; WER %, lower is better)**, as reported on the FastConformer-Quran card after the v1.1 rescore of 2026-08-15 — [Muno459/fastconformer-quran](https://huggingface.co/Muno459/fastconformer-quran)

| Model | EveryAyah | QUL | Phone (tlog) | Overall WER | Overall CER |
|---|---|---|---|---|---|
| Muno459 FastConformer-Quran (offline) | 0.93 | 7.78 | 8.88 | 5.41 | 2.96 |
| nvidia FastConformer hybrid (Arabic base, not Quran-tuned) | 1.50 | 7.61 | 16.77 | 7.44 | 3.08 |
| tarteel-ai/whisper-base-ar-quran | 2.40 | 4.03 | 23.27 | 7.97 | 3.51 |
| Tarteel official (realtime, closed) | 5.97 | 9.05 | 16.17 | 9.56 | 5.82 |
| openai whisper-large-v3 | 5.48 | 4.69 | 26.23 | 10.10 | 4.26 |
| seamless-m4t-v2-large | 18.97 | 30.49 | 29.59 | 25.85 | 15.87 |
| facebook mms-1b-all | 40.94 | 50.86 | 44.25 | 45.49 | 11.45 |

- The streaming variant (Muno459/fastconformer-quran-streaming) scores 10.53 overall WER on the same benchmark. The card says the offline-vs-Tarteel-realtime comparison is not like-for-like. It also retracted an earlier 0.029% WER claim because of EveryAyah train/test overlap — [Muno459/fastconformer-quran](https://huggingface.co/Muno459/fastconformer-quran)
- Benchmark dataset: 600 clips of 16 kHz mono WAV (about 247 MB), gated, license "quran-lab-npl-1.2" (ASR research and evaluation only, no voice cloning). It also evaluated Whisper large-v3, Seamless, omniASR, Cohere transcribe, Gemma-4, Qwen3-ASR, Tarteel, ElevenLabs Scribe v2, Deepgram nova-3, Speechmatics, Google Chirp 3 and others. Full results live on the leaderboard Space and in results.json. The v1.1 correction happened because some QUL clips contain **repeated recitation** that the per-ayah references did not cover — [Quran-Lab/quranic-asr-benchmark](https://huggingface.co/datasets/Quran-Lab/quranic-asr-benchmark); leaderboard: [Quran-Lab/Muno459 quranic-asr-leaderboard Space](https://huggingface.co/spaces/Muno459/quranic-asr-leaderboard) (did not render on fetch)

**Individual models**
- **Muno459/fastconformer-quran**: base nvidia `stt_ar_fastconformer_hybrid_large_pcd_v1.0` (CC-BY-4.0), 114.6M params, CTC head, 1,024-token BPE, Hafs only. Trained on EveryAyah, tlog phone audio and about 12K muaalem clips. Ships ONNX fp32 (437 MB), fp16 (219 MB) and a .nemo file (459 MB); runs with NeMo or plain onnxruntime on CPU or CUDA. Also has a mispronunciation head. License **NPL-1.1 (no profit may be made, no commercial license)**. Weights upgraded June 2026 — [HF card](https://huggingface.co/Muno459/fastconformer-quran)
- **Muno459/fastconformer-quran-streaming**: license "other", last modified 2026-11-13 — [HF](https://huggingface.co/Muno459/fastconformer-quran-streaming)
- **tarteel-ai/whisper-base-ar-quran**: Whisper-base fine-tune with a final eval WER of 5.7544 (from 13.389 at step 250; 5,000 steps). The card's dataset field is "None" and the intended-use sections are placeholders — [HF card](https://huggingface.co/tarteel-ai/whisper-base-ar-quran). API data: apache-2.0, created 2022-12-08, last modified **2022-12-13** (frozen since; abandoned as a model line), about 116k downloads — [HF](https://huggingface.co/tarteel-ai/whisper-base-ar-quran)
- **tarteel-ai/whisper-tiny-ar-quran**: WER 7.0535 on its eval set — [PromptLayer summary](https://www.promptlayer.com/models/whisper-tiny-ar-quran). API data: apache-2.0, last modified 2022-12-14 — [HF](https://huggingface.co/tarteel-ai/whisper-tiny-ar-quran)
- **OdyAsh/faster-whisper-base-ar-quran**: CTranslate2 conversion of the Tarteel whisper-base, for faster-whisper (fast on Windows CPU). apache-2.0, modified 2025-06-24 — [HF](https://huggingface.co/OdyAsh/faster-whisper-base-ar-quran); used by quranic-shazam — [GitHub](https://github.com/taha3313/quranic-shazam)
- **mohammed/fastconformer-quran-ar**: NVIDIA FastConformer Hybrid Large fine-tune that claims 0.14% WER on the tarteel-ai/everyayah validation set (likely inflated by reciter overlap) — [HF](https://huggingface.co/mohammed/fastconformer-quran-ar). API data: cc-by-4.0, modified 2026-06-07 — [HF](https://huggingface.co/mohammed/fastconformer-quran-ar)
- **yousifgamalo/quran-asr-onnx**: FastConformer fine-tuned on more than 121k clips, with an INT8 build for Android; no WER published — [HF](https://huggingface.co/yousifgamalo/quran-asr-onnx). cc-by-nc-4.0, modified 2026-11-27 (very active) — [HF](https://huggingface.co/yousifgamalo/quran-asr-onnx)
- **wasimlhr/whisper-quran-v1**: Whisper large-v3 fine-tune, 5.35% WER on its own held-out set, cc-by-nc-4.0, modified 2026-04-20 — [HF](https://huggingface.co/wasimlhr/whisper-quran-v1)
- **MaddoggProduction/whisper-l-v3-turbo-quran-lora-dataset-mix**: LoRA on Whisper large-v3-turbo that outputs diacritized text, 12.69% WER on its own split — [HF](https://huggingface.co/MaddoggProduction/whisper-l-v3-turbo-quran-lora-dataset-mix)
- **Habib-HF/tarbiyah-ai-v1-1**: Whisper-small fine-tune, MIT — [HF](https://huggingface.co/Habib-HF/tarbiyah-ai-v1-1)
- **TBOGamer22/wav2vec2-quran-phonetics**: outputs phonetic transcription, suited to alignment and tajweed rather than plain text — [HF](https://huggingface.co/TBOGamer22/wav2vec2-quran-phonetics)
- **obadx/muaalem-model-v3_2**: w2v-bert-2.0 multi-level CTC, 0.6B params, MIT. Trained on obadx/muaalem-annotated-v3 (about 287k rows). No metrics on the card. About 73k downloads a month. Linked paper arXiv 2509.00094 (Aug 2025) — [HF](https://huggingface.co/obadx/muaalem-model-v3_2)
- **Saboorhsn/quran-stt-onnx** (license "other", modified 2026-08-25) and **Abdou/quran-asr-tiny** are listed as linked to the benchmark — [Quran-Lab benchmark](https://huggingface.co/datasets/Quran-Lab/quranic-asr-benchmark); [HF API](https://huggingface.co/Saboorhsn/quran-stt-onnx)
- **Tadabur paper ASR table (WER/CER on Tadabur)**: Whisper-Quran 8.7/6.5; Cohere Transcribe 11.2/8.1; Voxtral Mini 15.1/11.2; VibeVoice-ASR 24.3/14.0; Qwen3-ASR-1.7B 25.2/9.9; Whisper Small 29.2/16.1; MMS-1B 51.1/16.6; Wav2Vec2-XLSR-53-Arabic 57.4/21.9 — [arXiv 2604.18932](https://arxiv.org/html/2604.18932)
- **Comparative study (June 2026)**: Wav2Vec2 / HuBERT / XLS-R on more than 870 h. The best model, Wav2Vec2-XLSR-53, reached WER 0.08 on EveryAyah and 0.11 on EveryAyah+Tarteel user data; Citrinet baseline 0.163. Undiacritized labels fine-tune best. Existing models show high WER on user-recited verses. No weights released per the abstract page — [arXiv 2606.19747](https://arxiv.org/abs/2606.19747)

### Inferences
- For mosque or phone audio of unknown imams, the tlog (phone) column is the best proxy available. FastConformer-family models (about 9–17 WER) beat Whisper-family models (23–26 WER) there.
- Whisper models also tend to hallucinate or loop on long or repetitive audio. That is a further reason to prefer CTC models (FastConformer, w2v-bert) for prayer recordings, which run long with repeated content. (General Whisper behaviour; not measured in these sources.)
- License split: free and commercial-OK are tarteel whisper-base/tiny (Apache-2.0), mohammed/fastconformer-quran-ar and the NVIDIA base (CC-BY-4.0), and obadx models (MIT). Non-commercial only are Muno459 (NPL), yousifgamalo, wasimlhr and Tadabur (CC-BY-NC). A monetized Instagram/YouTube channel may count as "profit". Check before using NPL or NC models in a revenue pipeline.

### Gaps
- Could not render the Quran-Lab leaderboard Space, so scores for Qwen3-ASR, Gemini/Gemma, ElevenLabs Scribe v2, Deepgram, Chirp 3, omniASR and Cohere on the 600 clips are missing.
- No model has published WER on mosque/reverberant prayer audio specifically.
- Exact parameter counts and dates for Abdou/quran-asr-tiny were not checked.

## Q2. Which tools or repos go from audio directly to surah:ayah (verse ID, matching a transcript to the Quran text)?

### Takeaway
The standard pipeline is **Quran-tuned ASR → normalized (undiacritized) transcript → fuzzy/span-aware search over the 6,236 ayahs → optional CTC re-scoring of the top-N candidates against acoustic frames**. The most mature open-source implementation is **yazinsai/tilawa** (MIT, formerly offline-tarteel; TypeScript/ONNX streaming tracker). Its research fork shows that a span-aware match on top of NVIDIA FastConformer is the best accuracy/speed trade-off (85% sequence accuracy, 0.33 s).

### Cited Findings
- **yazinsai/tilawa** (MIT; formerly "offline-tarteel"): offline streaming recitation engine for browser, Node and RN. Model distilled from obadx/muaalem-model-v3_2, with icefall (k2) architecture/export; full tier 68 MB int8, lite 25 MB. Emits `position` events (ranked candidate word locations with span and confidence) and tracking states acquiring/locked/ambiguous/lost. You can declare a passage (surah, fromAyah, toAyah) to constrain it. 1.0 preview figures on held-out learner audio: 90.3% precision and 87.5% of mistakes caught. "fast hadr or kids' voices aren't supported". 1,149 commits; release 1.0.0-rc.1. Data: tlog (CC-BY), QUL, QUD alignment benchmark, Tanzil text, quran-transcript phonemes (MIT) — [GitHub](https://github.com/yazinsai/tilawa)
- **Fathi123-max/offline-tarteel** (Python research fork; benchmark of 54 samples, 27 Feb 2026). Sequence accuracy / latency / size:
  - nvidia-fastconformer + span-aware QuranDB match: 85% / 0.33 s / 115 MB
  - fastconformer + CTC re-score: 85% / 0.66 s
  - wav2vec2 CTC forced alignment (Levenshtein top-100 candidates, then CTC forward re-score, including multi-verse spans): 81% / 3.24 s / 1.2 GB
  - Moonshine + CTC two-stage: 72%
  - faster-whisper + pruned CTC: 70%
  - **tarteel-whisper-base + QuranDB: 67% / ~3 s / 290 MB**
  - Whisper-small LoRA: 58%

  Failures: fine-tuning FastConformer made it worse; contrastive audio fingerprinting stayed at about 9% accuracy; **verses of about 3–4 words remain hard for every approach**. No license shown; Unix setup instructions only — [GitHub](https://github.com/Fathi123-max/offline-tarteel)
- **taha3313/quranic-shazam**: FastAPI + React. Uses OdyAsh/faster-whisper-base-ar-quran, normalizes Arabic, matches against the 6,236-verse corpus with ranked results, **partial-verse and ayah-range matches**, and a progressive endpoint that keeps listening up to 60 s if a match is ambiguous and labels uncertain results. Reciter ID uses SpeechBrain ECAPA (97.31% top-1 on 781 clips, Sept 2026). No published verse-ID accuracy; no license shown — [GitHub](https://github.com/taha3313/quranic-shazam)
- **xyzeez/quran-reciter-classifier**: Whisper ASR + fuzzy text matching for ayah ID, plus reciter classification — [GitHub](https://github.com/xyzeez/quran-reciter-classifier)
- **Abdelrahman47-code/Quranic-Verse-Recognition**: tarteel-ai/whisper-tiny-ar-quran + matching against JSON verse files (simple student-level baseline) — [GitHub](https://github.com/Abdelrahman47-code/Quranic-Verse-Recognition)
- **Tadabur alignment pipeline** (verse ID inside long recordings): WhisperX alignment, then matching to Quran text with SILMA Arabic embeddings, refined with a recitation-stop segmenter. Verse alignment coverage: SILMA + Tadabur model 96.63%; Whisper-Quran + SILMA 95.50% vs Whisper-Quran + **fuzzy matching 87.23%**; Whisper-small + SILMA 82.57% vs fuzzy 72.80%. Code at github.com/fherran/tadabur — [arXiv 2604.18932](https://arxiv.org/html/2604.18932)
- **obadx/recitations-segmenter** (PyPI `recitations-segmenter`, model obadx/recitation-segmenter-v2, MIT, w2v-bert-2.0): splits long recitation at waqf (pause) points with up to 20 ms precision, about 3 GB GPU; CLI writes JSON; treats sakt as a full waqf. Trained on obadx/recitation-segmentation (about 850 h, about 300K utterances, MIT) — [PyPI](https://pypi.org/project/recitations-segmenter); [HF mirror](https://hf-mirror.492719920.workers.dev/obadx/recitation-segmenter-v2); [HF API](https://huggingface.co/obadx/recitation-segmenter-v2)
- Consumer comparison: **RecitID** (closed iOS/Android app, free tier of 5 detections a day) identifies surah, verse and reciter from up to 15 s of audio. It explicitly lists mosque speakers as a source and declines when not confident. Server-side; no API mentioned — [recitid.ai](https://recitid.ai/identify)

### Inferences
- A robust local pipeline for an arbitrary imam:
  1. Optional dereverb/denoise.
  2. Segment at pauses with recitations-segmenter or VAD.
  3. Run a FastConformer CTC model per segment.
  4. Normalize (strip tashkeel; unify alef/hamza/ya/ta-marbuta; the benchmark's "alef-insensitive" scoring shows this matters).
  5. Retrieve candidates by n-gram/Levenshtein over a word-indexed Quran.
  6. Re-score the top-N with CTC forced alignment.
  7. Merge segments into a monotonic ayah range, allowing backward jumps for repeats.
- Embedding-based matching (SILMA) beat plain fuzzy matching by about 8 points in Tadabur. That points to semantic/embedding retrieval, or CTC re-scoring, as the fix for noisy transcripts.
- Short ayahs (3–4 words, e.g. in juz Amma) are the main ambiguity source. Using context from neighbouring segments (sequence decoding) is the usual remedy.

### Gaps
- No repo reports verse-ID accuracy on real mosque prayer recordings.
- Licenses for offline-tarteel, quranic-shazam and xyzeez were not shown on their pages.
- Tilawa Windows/Python support was not stated; its SDK is TypeScript, and its lab tooling is Python on Modal.

## Q3. Does Tarteel (tarteel.ai) offer a public API or open-source components? What QUL resources help recognition?

### Takeaway
No. Tarteel has **no public API**, and its official realtime ASR is closed (benchmarked at 9.56 overall WER and 16.17 on phone audio). Its open contributions are the 2022 Whisper checkpoints, the EveryAyah HF dataset, the gated tlog phone dataset, and **QUL**, an open-source CMS with downloadable word-level timing segments that are useful as alignment references. QUL's REST API is not live yet.

### Cited Findings
- Tarteel support: Tarteel does not offer a public API for developers and points developers to QUL downloads instead — [Tarteel support](https://support.tarteel.ai/en/articles/12414464-do-you-have-an-api-i-can-use)
- QUL public REST API is "in active design and not yet available"; planned base URL https://qul.tarteel.ai/api/v1 — [QUL API docs](https://qul.tarteel.ai/docs/api)
- QUL recitation segments: word-level start/end timestamps, in ayah-by-ayah or surah-by-surah format (keyed "surah:ayah" with [segment index, start ms, end ms]). Not every recitation has segments, so check the metadata — [QUL with-segments docs](https://qul.tarteel.ai/docs/with-segments); [QUL](https://qul.tarteel.ai/)
- QUL source is open on GitHub, but you do not need to run the CMS to use the datasets — [TarteelAI/quranic-universal-library](https://github.com/TarteelAI/quranic-universal-library)
- Tarteel's official realtime model scored 5.97 / 9.05 / 16.17 WER (EveryAyah / QUL / phone) on the Quran-Lab benchmark — [Muno459/fastconformer-quran](https://huggingface.co/Muno459/fastconformer-quran)

### Inferences
- QUL word-timed recitations plus the Quran text (QUL/Tanzil) are the free building blocks for the matching index and for testing alignment, but recognition itself must come from a third-party model.

### Gaps
- Did not verify QUL's licence terms per resource, or whether QUL hosts a text/word index purpose-built for search.

## Q4. Datasets: sizes and licenses

### Takeaway
Clean professional data is plentiful (EveryAyah, about 235k clips). Non-professional and real-world data is scarce and mostly gated or non-commercial: tlog (gated), Tadabur (1,400 h, 600+ reciters, CC-BY-NC-4.0) and RetaSy (crowdsourced non-Arab learners). None is recorded in mosques during prayer.

### Cited Findings
- **tarteel-ai/everyayah**: 234,732 rows, 117 GB; splits train 187,785 / test 23,473 / val 23,474. Card: CC BY 4.0, but "Licensing of the individual recordings is not documented" — [HF](https://huggingface.co/datasets/tarteel-ai/everyayah). Last modified 2026-09-17 — [HF API](https://huggingface.co/datasets/tarteel-ai/everyayah)
- **Tarteel tlog**: real phone-mic user recordings, gated; used for training (FastConformer-Quran, Tilawa, listed as CC-BY by Tilawa) and as the held-out "hardest, most realistic" benchmark split — [Quran-Lab benchmark](https://huggingface.co/datasets/Quran-Lab/quranic-asr-benchmark); [Tilawa](https://github.com/yazinsai/tilawa). Comparative study used 62 h of user recordings from Tarteel.io — [arXiv 2606.19747 via search snippet](https://arxiv.org/pdf/2606.19747)
- **Tadabur (FaisaI/tadabur)**: more than 1,400 h, 600+ reciters, about 365k verse segments with word-level timestamps; 113 surahs (excludes Al-Fatiha) — [arXiv 2604.18932](https://arxiv.org/html/2604.18932). HF licence tag cc-by-nc-4.0, modified 2026-07-13 — [HF](https://huggingface.co/datasets/FaisaI/tadabur). Prior datasets compared there: SLR132 Quran Speech-to-Text (226,129 segments, 30 reciters), Buraaq Quran audio-text (about 187,080, 30 reciters), Quran Recitations for Audio Classification (6,689, 12 reciters)
- **RetaSy/quranic_audio_dataset**: crowdsourced, labeled recitations by non-Arabic speakers via the "Quran Voice" platform (arXiv 2405.02675; Procedia CS vol. 246, 2024). No licence tag; last modified 2024-05-14 (static) — [HF](https://huggingface.co/datasets/RetaSy/quranic_audio_dataset)
- **obadx/recitation-segmentation**: about 850 h, about 300K utterances with waqf flags, MIT — [PyPI page](https://pypi.org/project/recitations-segmenter); [HF API](https://huggingface.co/datasets/obadx/recitation-segmentation)
- **obadx/muaalem-annotated-v3**: about 287k rows (updated 2025-09-04) — [HF](https://huggingface.co/obadx/muaalem-model-v3_2)
- **MohamedRashad/Quran-Recitations**: 100K–1M rows, no licence tag, modified 2025-03-30 — [HF](https://huggingface.co/datasets/MohamedRashad/Quran-Recitations)
- **Buraaq/quran-md-ayahs**: no licence tag, modified 2026-01-27 — [HF API](https://huggingface.co/datasets/Buraaq/quran-md-ayahs)
- **QRFAM** benchmark: male/female reciters of varied ages and proficiency, including semi-professional female Arab reciters (from search snippet; not fetched) — [arXiv 2506.07722](https://arxiv.org/pdf/2506.07722)
- **Quran-Lab/quranic-asr-benchmark**: 600 clips, gated, NPL-1.2 research-only — [HF](https://huggingface.co/datasets/Quran-Lab/quranic-asr-benchmark)

### Inferences
- To evaluate a pipeline on local-imam/mosque audio, the user will probably need to build a small labeled test set of their own (e.g. 30–50 prayer clips with known ayah ranges). No public set covers that condition.

### Gaps
- Hours for EveryAyah and RetaSy were not stated on the pages fetched. Licence status of MohamedRashad and Buraaq datasets is unknown.

## Q5. Papers and benchmarks (2020–2026) on Quran ASR / verse ID with noisy or non-professional recitation

### Takeaway
2026 brought a burst of work: the Tadabur dataset (Apr), a comparative transformer study (Jun), the Quran-Lab benchmark with a phone split (v1.1 Aug), and a paper on annotating repetitions and repairs (Sep). All of them confirm a large accuracy gap between studio and user/phone recitation. None evaluates mosque prayer audio.

### Cited Findings
- Tadabur: A Large-Scale Quran Audio Dataset (Alherran, 22 Apr 2026). Argues that the dominance of professional reciters limits generalization to non-professional speakers — [arXiv 2604.18932](https://arxiv.org/html/2604.18932)
- A Comparative Study of Pretrained Transformer Models for Quranic ASR (Hossain, Islam, Obaidellah et al., 18 Jun 2026): WER 0.08 studio vs 0.11 with user data; high WER on user-recited verses noted — [arXiv 2606.19747](https://arxiv.org/abs/2606.19747)
- Automatic Pronunciation Error Detection and Correction of the Holy Quran's Learners Using Deep Learning (27 Aug 2025; the muaalem model and segmenter) — [arXiv 2509.00094](https://arxiv.org/pdf/2509.00094)
- What Counts as a Mistake? Annotating Recitation Events in Quran Memorization Transcripts (Al Mdfaa et al., 10 Sep 2026): 100 production recordings and 162 localized events. Separates **repetitions, repairs, opening formulas** and accepted spelling differences from real mistakes. Most errors were span extent and boundary conventions — [arXiv 2609.12085](https://arxiv.org/abs/2609.12085)
- Towards a Unified Benchmark for Arabic Pronunciation Assessment: Quranic Recitation as Case Study (2025) — [arXiv 2506.07722](https://arxiv.org/pdf/2506.07722)
- Quran Recitation Recognition using End-to-End Deep Learning (2023) — [arXiv 2305.07034](https://arxiv.org/pdf/2305.07034)
- Speaker-Independent Phoneme-Based Automatic Quranic Speech Recognition Using Deep Learning (IEEE, 2025) — [IEEE](https://ieeexplore.ieee.org/document/11080439/)
- Enhanced Neural Speech Recognition of Quranic Recitations via a Large Audio Model (Applied Sciences 2025) — [MDPI DOI](https://doi.org/10.3390/app15179521)
- Muslim: A Deployed Arabic Voice AI Platform for Grounded Islamic Knowledge (2026; surfaced in search, not read) — [arXiv 2609.31511](https://arxiv.org/pdf/2609.31511)

### Inferences
- The phone-audio WER roughly doubles or triples compared with studio audio across all models (Q1 table). Mosque PA plus reverb is likely harder still, so expect to need verse-level matching that tolerates 15–30% word errors.

### Gaps
- No paper found that targets reverberant/mosque or live-prayer recordings, or that reports verse-ID (not WER) accuracy on such audio.

## Q6. Known failure cases: mosque echo, repeated ayahs, waqf/ibtida restarts, takbeer and non-Quran speech

### Takeaway
These failures are confirmed in the sources: phone/non-studio audio sharply raises WER; repeated recitation breaks per-ayah references; very short ayahs are ambiguous; fast hadr and kids' voices are unsupported in Tilawa; sakt gets mistaken for waqf; and opening formulas or repetitions get confused with mistakes. Mosque echo and takbeer were not measured anywhere.

### Cited Findings
- Phone audio: tarteel whisper-base goes from 2.40 to 23.27 WER and whisper-large-v3 from 5.48 to 26.23; FastConformer-Quran gets 8.88 — [Muno459/fastconformer-quran](https://huggingface.co/Muno459/fastconformer-quran)
- Repeated recitation: Quran-Lab had to correct 10 QUL references because the audio contained repetitions the per-ayah text did not cover — [Quran-Lab benchmark](https://huggingface.co/datasets/Quran-Lab/quranic-asr-benchmark)
- Repetitions, repairs and opening formulas (e.g. isti'adha/basmala) must be labelled separately or they get counted as errors; boundary/span conventions cause most disagreements — [arXiv 2609.12085](https://arxiv.org/abs/2609.12085)
- Short verses (about 3–4 words) remain hard for every approach tested — [offline-tarteel](https://github.com/Fathi123-max/offline-tarteel)
- Tilawa: "fast hadr or kids' voices aren't supported" — [Tilawa](https://github.com/yazinsai/tilawa)
- Segmenter treats sakt as a full waqf — [PyPI recitations-segmenter](https://pypi.org/project/recitations-segmenter)
- Tadabur: word timestamps are imprecise because the aligner is not Quran-specific; some ayahs are misaligned through ASR errors; many reciters repeat ayahs (dedup threshold cosine > 0.9) — [arXiv 2604.18932](https://arxiv.org/html/2604.18932)
- Noise lowers accuracy in RecitID, which declines rather than guessing (vendor claim) — [RecitID](https://recitid.ai/identify)
- Studio reciter recordings often add artificial reverb to evoke mosque acoustics (musicological source). Some "clean" training data already carries reverb, which may help echo robustness somewhat — [Frishkopf, Mediated Qur'anic Recitation](https://sites.ualberta.ca/~michaelf/Mediated_Quranic_recitation_offprint.pdf)

### Inferences
- Pipeline guards for a prayer recording:
  - Detect and drop takbeer ("Allahu akbar"), "sami' Allahu liman hamidah", amin, the isti'adha and the basmala. Do this by matching them as known non-ayah phrases (the basmala is ayah 1:1 only in Al-Fatiha) before the verse search.
  - Expect Al-Fatiha to recur in every rak'ah, then a different surah segment.
  - Allow non-monotonic jumps (repeat/restart after waqf) and collapse duplicates into one range.
  - Require a minimum matched-word count before accepting a short ayah.
  - Consider dereverberation (e.g. WPE) before ASR.

  These are design suggestions; none was tested in the sources.

### Gaps
- No quantitative data found on echo/reverb impact, takbeer contamination, or prayer-specific repetition rates for any Quran ASR or verse-ID system.
