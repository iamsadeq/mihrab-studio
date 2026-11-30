# Existing Quran recitation video generators (reels/shorts with synced ayah text + translation)

Research date: 2026-11-29. Star counts, last-push dates and licences come from the GitHub REST API (`gh api repos/<owner>/<repo>`) on that date. Feature claims come from each repo's README unless noted otherwise. README text was read as data and not run. Our target pipeline: imam's custom recording → 9:16 reel with nature background, Uthmani text in sync, English translation and/or Arabic tafsir, reciter name → auto-publish to Instagram and YouTube Shorts.

## GitHub repos: what exists, inputs, timing method, Arabic rendering, stars, activity, licence

### Takeaway
There are dozens of "Quran reels" repos, almost all small (0-50 stars) and nearly all limited to famous reciters fetched from an API (EveryAyah, mp3quran, Quran.com, alquran.cloud). They time the text either from per-ayah MP3 durations or from precomputed word-timing datasets (quran-align, QUL/Tarteel segments, Quran.com word timings). Only a few accept a custom recording. **zonetecde/QuranCaption** (311 stars, AI auto-segmentation of any uploaded recitation, released today) is the clear standout. **trtaher70-oss/sadaqa-jariya** comes closest to our end-to-end architecture: faster-whisper alignment, then Remotion, then Instagram/YouTube auto-publish.

### Cited Findings

**Tier 1: most relevant to "custom recitation in, reel out"**
- **zonetecde/QuranCaption**: ★311, pushed 2026-11-29, latest release QC-3.8.81 on 2026-11-29, licence "Other" (NOASSERTION), TypeScript. It is a desktop app (Windows, macOS, Linux; a mobile version is on the `mobile-qc` branch) built with Svelte, TypeScript, Rust/Tauri and Python sidecars. You "Upload an audio or video file, let the AI generate perfectly-timed subtitles." The AI segments any recitation verse by verse and handles "mid-verse cuts, silence detection, Basmala & Istiʿādha detection," with cloud or local processing. An "AI Translation Trimmer" trims the translation when a verse is split. It ships 100+ translations in 40+ languages. Visual controls include reciter name (calligraphy), surah name, verse numbers and custom video overlays. It exports for YouTube, TikTok and Instagram. — [GitHub](https://github.com/zonetecde/QuranCaption)
  - How it works inside: the Python sidecar (PyTorch + Transformers) runs `local_segmenter.py`, `local_multi_aligner_segmenter.py` and `local_word_timing_segmenter.py`, and has a `quran-multi-aligner` folder. These return JSON timestamps. Rendering uses `modern-screenshot` to capture styled HTML verses as images, with system fonts subset through HarfBuzz, and then Rust drives `ffmpeg` to assemble frames, audio and background. It does not auto-publish. — [DEVELOPMENT.md](https://github.com/zonetecde/QuranCaption/blob/main/DEVELOPMENT.md)
  - The `quran-multi-aligner` name matches the Hugging Face Space **hetchyy/Quran-multi-aligner**. That Space splits a recitation by pauses, recognizes the text, aligns it to the Quran, and returns pause-, verse-, word- and character-level timestamps as JSON. It has a `process_audio_session` API endpoint with daily GPU quotas and slower CPU fallback. — [HF Space client API doc](https://huggingface.co/spaces/hetchyy/Quran-multi-aligner/blob/main/docs/client_api.md)
- **trtaher70-oss/sadaqa-jariya**: ★2, pushed 2026-11-29, no licence, Python. It is a "perpetual, unattended publisher" for the Instagram account @sadaqa.tr. A GitHub Actions workflow runs twice an hour. Audio is whole-surah files from mp3quran.net. Per-word timings were computed once, offline, "with faster-whisper + a word-level DP aligner" (`tools/align_quran.py`, `tools/aligncore.py`). The cloud job cuts audio at energy-detected edges and renders with Remotion 4.0.300 (pinned). It walks the whole Quran in order in 15-50 s passages inside a ruku, rotating reciters. The caption is the passage reference plus al-Tafsir al-Muyassar (King Fahd Complex). It publishes through the Instagram Graph API (`IG_USER_ID`, `IG_TOKEN` system-user token) and optionally YouTube (`YT_REFRESH_TOKEN`). Hijri occasion pools cover Friday, Ramadan and the Eids. — [GitHub](https://github.com/trtaher70-oss/sadaqa-jariya)
- **aksm26/quran-video-creator (QVC)**: ★1, pushed 2026-11-20, GPL-3.0, Python/Qt desktop app. Auto mode uses 20 reciters, Quran.com word timings and word-by-word highlight, with 144 translations in 80 languages and 9:16, 16:9, 1:1 and 4:5 formats. Version 2.0 added a "Manual mode" for "your own recitation": you pick word batches on a mushaf page, then set times while the audio plays with the S, E and W keys. This is manual tapping, not auto-alignment. It has a CLI (`main.py cli manual my-video.qvc --format 9:16`) and splits long verses at the stop signs. Its pipeline modules are `api/client.py`, then `core/timing.py`, `core/layout.py` and `core/render.py`, then `core/export.py`, which streams frames into ffmpeg. The README cites Quran Foundation Developer Terms 2.2 as allowing social sharing, including monetised channels, when Quran Foundation is credited. — [GitHub](https://github.com/aksm26/quran-video-creator)
- **ashaltu/quran-video-maker-ffmpeg (qvm)**: ★12, pushed 2026-01-05, licence NOASSERTION, C++. It is a CLI built on FFmpeg, FreeType2 and HarfBuzz. "Custom recitations can be supplied via `--custom-audio` and `--custom-timing`" (gapless mode), so you supply your own timing file and the tool does not align. Its data comes from QUL (qul.tarteel.ai). Built-in gapless datasets are disabled. — [GitHub](https://github.com/ashaltu/quran-video-maker-ffmpeg)
- **Ghareeb0988/7asanat-tool**: ★4, pushed 2026-07-16, MIT, Python. "Each uploaded audio file generates one video," over one background image. You paste a reciter URL from EveryAyah. It is unclear whether uploaded audio gets auto-synced verse text. — [GitHub](https://github.com/Ghareeb0988/7asanat-tool)

**Tier 2: famous-reciter generators (API audio plus precomputed timing)**
- **Arabianaischool/Quran-Reels-Generator**: ★37, pushed 2026-01-26, Apache-2.0. Uses Python, Flask and MoviePy. Text comes from api.alquran.cloud and audio from everyayah.com. `pydub` trims silence per verse "for perfect synchronization." Text renders through **ImageMagick** (Windows needs "legacy utilities"). Picks a random nature background and outputs 9:16. The README claims it "perfectly handles … Tashkeel," which we have not verified. — [GitHub](https://github.com/Arabianaischool/Quran-Reels-Generator)
- **alhaq-initiative/Quranic-Reels-Generator**: ★3, pushed 2026-06-25, licence Apache-2.0 per the API (the README says MIT, so the two conflict). Uses Flask, MoviePy, FFmpeg, pydub and Pillow, with a Windows desktop build and a Hugging Face demo. It does word-by-word highlight "utilizing Quran.com APIs and smart fallback proportional timing." Offers 15+ reciters (mp3quran.net), 5 translations, Pexels/Pixabay backgrounds with a gradient fallback, audio mastering (denoise, de-ess), and **direct YouTube Shorts upload through Google OAuth**. — [GitHub](https://github.com/alhaq-initiative/Quranic-Reels-Generator)
- **conanology/quran-reels-maker**: ★1, pushed 2026-09-30, no licence, Python. It is a production-grade automated YouTube Shorts and TikTok publisher. "Arabic Shorts use browser-shaped word highlights" (Playwright/Chromium) for mapped reciters. It walks all 114 surahs in order and rotates Minshawi Mujawwad, Al-Banna and Yasser Al-Dossari. Automatic publishing **requires Telegram human approval** (`TELEGRAM_APPROVER_ID`). Each video gets a `.manifest.json` sidecar with checksums and background provenance. It runs on GitHub Actions with state kept in run artifacts. — [GitHub](https://github.com/conanology/quran-reels-maker)
- **Ameriq8/quran-reels**: ★0, pushed 2026-09-22, GPL-3.0, Bun/TypeScript. Uses the Quran.com API v4 for text, audio and translations, renders with native FFmpeg at 1080x1920, and adds a reciter attribution tag and surah banner. Famous reciters only, chosen by `reciter_id`. — [GitHub](https://github.com/Ameriq8/quran-reels)
- **avax43/Quran-Video-Generator**: ★7, pushed 2026-07-05, no licence, Python. Renders Arabic with **`html2image` (headless Chrome)** because it "handles complex ligatures and diacritics much better than … Pillow." Uses native FFmpeg instead of MoviePy, which it says "is slow and sometimes drops audio sync." Word timings come from **cpfair/quran-align** (MIT), with a proportional fallback. Runs on GitHub Actions. — [GitHub](https://github.com/avax43/Quran-Video-Generator)
- **WalidZein/Ai-Quran-Video-Composer**: ★13, pushed 2025-05-24 (dormant about 18 months), no licence, Jupyter. Word-level timing comes from Tarteel/QUL "with segmentation" metadata. Arabic renders through html2image/Chrome. Only Husary and Minshawi are included. — [GitHub](https://github.com/WalidZein/Ai-Quran-Video-Composer)
- **swmohamed/quran-video-studio**: ★2, pushed 2026-09-08, MIT. Uses React, FastAPI and FFmpeg. Verse-level timing comes from ffprobe-measured per-ayah MP3 durations, or a full-surah slice "at verified boundaries." Arabic is shaped "by a real HarfBuzz + FreeType pipeline" into transparent PNG cards, with Quran.com QCF v2 ayah-end glyphs. Pexels/Pixabay backgrounds, platform safe-zone overlays. Text is Tanzil Uthmani via alquran.cloud. — [GitHub](https://github.com/swmohamed/quran-video-studio)
- **ezdadd/quran-shorts**: ★0, pushed 2026-11-28, no licence, Python, Arabic README. Takes Quran.com v4 Uthmani words with word timings and **cross-checks each ayah letter by letter (tashkeel stripped) against alquran.cloud; a clip is rejected if they differ**. Renders through Chromium (HarfBuzz) with a visual test tool. Audio is EveryAyah Husary and Minshawy. It also transcribes lectures with faster-whisper. It auto-publishes to YouTube, TikTok and Instagram (Business/Creator account linked to a Facebook page). It notes reciters that trigger Content ID claims can go in `excluded_reciters`, and that nature background sound does not prevent a claim. — [GitHub](https://github.com/ezdadd/quran-shorts)
- **souheyell/quran-reels**: ★1, pushed 2026-10-13, no licence, TypeScript. It is a canvas studio plus Android APK with 25-50+ Qaris and karaoke glow. It **bulk-publishes to Facebook and Instagram through the Meta Graph API resumable upload**, with `scheduled_publish_time` (10 min to 75 days ahead) and prayer-time-aligned scheduling. — [GitHub](https://github.com/souheyell/quran-reels)
- **SalehGNUTUX/GT-SQR**: ★4, pushed 2026-09-04, AGPL-3.0, JavaScript, Arabic. A browser app using Canvas 2D, Web Audio and **WebCodecs for deterministic export (it replaced MediaRecorder because of stutter)**. Supports custom reciters from EveryAyah folders, with 16 fonts (Scheherazade, Lateef, Harmattan and others). — [GitHub](https://github.com/SalehGNUTUX/GT-SQR)
- **DashingMZA/quran-video-maker**: ★5, pushed 2026-11-02, GPL-3.0, TypeScript web/desktop. Canvas export to MP4 at 30 fps, Uthmani or IndoPak script, Pixabay backgrounds, audio "recording hooks." — [GitHub](https://github.com/DashingMZA/quran-video-maker)
- **quran8vs/Quran-Video-Studio**: ★23, pushed 2026-03-04, no licence. Tauri web/desktop app with waveform and manual sync controls. Web version at quran-video-studio.pages.dev. — [GitHub](https://github.com/quran8vs/Quran-Video-Studio)
- **AbodyPrmaga/Quran-Reels-Generator**: ★0, pushed 2026-10-15, no licence. Random verse plus random reciter (alquran.cloud), Pixabay nature footage, MoviePy, **YouTube Data API v3 auto-upload**. No synced text is described. — [GitHub](https://github.com/AbodyPrmaga/Quran-Reels-Generator)
- **ahmadabdallahh/Quran-Reel-Generator**: ★0, pushed 2026-10-26, Apache-2.0. Form-driven: downloads audio, renders ayah text, merges over background, supports 1:1. — [GitHub](https://github.com/ahmadabdallahh/Quran-Reel-Generator)
- **QuranVideoMaker/QuranVideoMaker**: ★34, pushed 2025-08-26 (dormant about 15 months), C#. "A video editor with the emphasis on creating Quran translation videos." You select your own audio file and time it manually. — [GitHub](https://github.com/QuranVideoMaker/QuranVideoMaker)
- **modhtom/QVM**: ★2, pushed 2026-10-01. Full-stack web app with custom backgrounds, fonts and audio sync. — [GitHub](https://github.com/modhtom/QVM)

**Dead or dormant (flag)**
- **fawazahmed0/quran-videos**: ★46 (highest of the older ones), MIT, last push 2024-06-17. It generated and uploaded subtitle videos to YouTube daily "in every language," using EveryAyah for recitation timings. Dormant for 2.5 years. — [GitHub](https://github.com/fawazahmed0/quran-videos)
- **z7pz/quran-shorts**: ★15, GPL-3.0, **archived**, last push 2023-07-10. Aimed to upload shorts to YouTube, Instagram and TikTok, but only YouTube was done. — [GitHub](https://github.com/z7pz/quran-shorts)
- **malkiii/quran-tiktok-bot**: ★10, MIT, last push 2025-01-23. Uses **Remotion** plus the GitHub Actions scheduler, uploads through the TikTok Content Posting API (lands in Inbox; limit about 5 per 24 h or it hits a `spam_risk` error), with Cloudinary-hosted assets. — [GitHub](https://github.com/malkiii/quran-tiktok-bot)
- dev-shaiban/quran-reels (★5, last push 2024-04-11) and Developer-Incoming/Ayah-Video-Renderer (★0, 2023-10-24) are also stale. — GitHub search results (`gh search repos "quran reels"`, `"ayah video"`)
- No Remotion-specific Quran project of note exists beyond malkiii (dormant), sadaqa-jariya (active) and Sameer2804/quran-remotion (★0, 2025-09). — `gh search repos "quran remotion"`

**Timing data sources these repos reuse**
- cpfair/quran-align (word timings, MIT), used by avax43. — [avax43 README](https://github.com/avax43/Quran-Video-Generator)
- QUL (qul.tarteel.ai) recitation resources "with segmentation" (word timestamps), used by WalidZein and ashaltu. — [WalidZein README](https://github.com/WalidZein/Ai-Quran-Video-Composer); [ashaltu README](https://github.com/ashaltu/quran-video-maker-ffmpeg)
- Quran.com API v4 word timings (Quran Foundation), used by aksm26, alhaq, Ameriq8 and ezdadd. — repos above
- Pause/waqf segmenters for custom audio: obadx recitation-segmenter-v2 (Wav2Vec2-BERT, PyPI `recitations-segmenter`, ONNX quantized copy), and an MFA acoustic model for Hafs (Quran-Lab/mfa-quran-hafs). — [PyPI](https://pypi.org/project/recitations-segmenter); [HF MFA model](https://huggingface.co/Quran-Lab/mfa-quran-hafs)

### Inferences
- Nobody has published a ready, maintained, licensed pipeline that takes **any imam's recording and auto-aligns it** inside a headless reel generator. QuranCaption does the alignment but is a GUI desktop editor. sadaqa-jariya does whisper alignment headlessly, but only for mp3quran reciters, and has no licence, so we can learn from it but not legally reuse its code.
- The most reusable building blocks: (1) the hetchyy Quran-multi-aligner Space API or QuranCaption's Python segmenter (licence must be checked) for custom-audio alignment; (2) Quran.com/Tanzil Uthmani text with a cross-check, as ezdadd does; (3) Remotion or Chromium rendering, which our team already uses in `motion/`; (4) Graph API and YouTube API publishing patterns from sadaqa-jariya, souheyell, alhaq and conanology.
- conanology's Telegram-approval gate before publishing fits our rule "ask before anything goes live."

### Gaps
- QuranCaption's licence shows as "Other"/NOASSERTION in the API. The actual licence text and the cloud segmentation endpoint it uses were not checked.
- Alignment accuracy of QuranCaption or hetchyy on a non-famous imam recorded in a mosque (reverb, takbir, partial verses) is not documented anywhere I found.
- Most repos have 0-5 stars, so their claims are unverified by any community.

## Apps and websites: do any accept a custom recitation and auto-sync it?

### Takeaway
Consumer apps mostly use built-in reciters. Several accept your own audio, but sync it **manually**: you tap the boundaries (Ayah Editor, Quran Studio web, QVC manual mode). AyahReel says it syncs uploaded recitations "to the exact syllable" but does not say how. QuranCaption (free, open source, desktop and mobile) is the only one confirmed to auto-segment arbitrary audio with AI.

### Cited Findings
- **AyahReel** (Android 7+, iOS 15+, free, no ads, no account): "Upload your own recitation and turn it into a reel with the text on screen." You choose the verse range manually ("Tap the first ayah and the last"). It claims "AyahReel does it for you, to the exact syllable" with word highlighting, and says nothing about the method for uploads. Text is Tanzil Uthmani with Saheeh International English. Output is 9:16 HD with one-tap WhatsApp and Instagram Stories share buttons. — [getilham.com](https://getilham.com/); [Google Play](https://play.google.com/store/apps/details?id=com.ayahreel.app)
- **Ayah Editor** (Windows/Mac desktop): imports your own MP3, M4A or WAV and has no bundled recitations. Timing is **manual**: tap T at each verse boundary while following a transliteration, then drag to adjust. It "states that AI is not used to time the sacred text." Bundles Saheeh International and Besim Korkut and no tafsir. Exports 1080x1920 H.264 at 30 fps. Free with a watermark; premium is a one-time payment from 15 €. — [ayaheditor.com](https://ayaheditor.com/)
- **Ayat / "ريلز القرآن - صانع فيديوهات"** (Android): per the search-result snippet, you can import any MP3 from the device, record in a studio that syncs your voice to verses, and use AI sync for built-in reciters. We could not fetch the listing to confirm. — [Google Play](https://play.google.com/store/apps/details?id=com.ayat.reels.quran.video.maker&hl=en_US)
- **Quran Studio (web, quranstudioo.vercel.app)**: per the search snippet, 42 reciters, or upload your own audio and **mark each ayah timing manually**. — [quranstudioo.vercel.app](https://quranstudioo.vercel.app/)
- **Quran Reel Maker** (Google Play): syncs verse by verse with listed Qaris only, up to 10 verses per video (search snippet). — [Google Play](https://play.google.com/store/apps/details?id=quran.reel.maker&hl=en_US)
- **QuranStudio / Ayah Video Maker** (iOS): auto-syncs Arabic with the chosen built-in reciter, not uploads (search snippet). — [App Store](https://apps.apple.com/us/app/quran-video-maker-quranstudio/id6759839086)
- **Quran Reels Maker** (iOS): 9:16 verse videos with reciter audio and backgrounds, made on the device. — [App Store](https://apps.apple.com/us/app/-/id6760150215)
- **Quran.com Media Maker**: announced September 2024 as a way to "create and share custom Quranic videos and images in seconds," at quran.com/media. Its inputs and formats could not be read from the page, which renders client-side. **Quran Audio by Quran.com** (iOS) can export and share verses as video. — [Quran.com product updates](https://quran.com/product-updates); [feedback changelog](https://feedback.quran.com/changelog); [App Store](https://apps.apple.com/us/app/id6759504275)
- **Tarteel**: no verse-video share feature found. It is a memorization and mistake-detection app. — [App Store](https://apps.apple.com/us/app/id1062759901)
- **Product Hunt**: a "Quran Reels | قرآن ريلز" product is listed. Details were not checked. — [Product Hunt](https://www.producthunt.com/products/quran-reels/makers)
- **Telegram bots**: none found that makes ayah videos. The nearest is gadingnst/quran.machine, which auto-shares verses (not video reels) to Instagram and Telegram. Bismillahbot and AudioQuranBot handle text and audio only. — [ecosyste.ms: quran.machine](https://awesome.ecosyste.ms/projects/github.com%2Fgadingnst%2Fquran.machine); [ecosyste.ms: BismillahBot](https://awesome.ecosyste.ms/projects/github.com%2Frahiel%2FBismillahBot)

### Inferences
- The market gap is automatic alignment of an unknown imam's audio, plus Arabic tafsir, plus auto-publishing, all in one flow. Apps cover pieces of it.
- For one-off manual use today, QuranCaption is the free tool to benchmark our output against.

### Gaps
- Canva and CapCut Quran templates: not researched in depth. No source was found that describes them auto-syncing recitation, and they would be manual caption templates at best.
- Google Play listings could not be fetched (truncated), so download counts, ratings and update dates for Ayat, AyahReel and Quran Reel Maker are unverified.
- Whether AyahReel's "exact syllable" sync works on uploaded audio from a non-famous reciter is unverified.

## Automated faceless Quran channels: how they produce at scale

### Takeaway
The only concrete, documented "at scale" workflows are the open-source repos themselves. They run on GitHub Actions cron jobs, walk the Quran in order, rotate famous reciters, render (Remotion, Chromium or FFmpeg), and publish through the official APIs, often with a human approval gate. Generic n8n/Make faceless-video tutorials exist, but none handle Arabic verse timing.

### Cited Findings
- sadaqa-jariya: GitHub Actions twice an hour, a schedule JSON, khatma order, precomputed alignment, Remotion render, Instagram Graph API with a never-expiring system-user token, a GitHub Pages dashboard, and a "guardian" guide in Arabic for a non-technical maintainer. — [GitHub](https://github.com/trtaher70-oss/sadaqa-jariya)
- conanology: sequential surah traversal, 3-reciter rotation, Telegram approver, 59 s Shorts target, YouTube and TikTok, state kept in Actions artifacts with 90-day retention (it warns to back up). — [GitHub](https://github.com/conanology/quran-reels-maker)
- fawazahmed0 (dormant): daily generation and upload of subtitle videos in many languages to one YouTube channel. — [GitHub](https://github.com/fawazahmed0/quran-videos)
- malkiii (dormant): Remotion plus a GitHub Actions schedule to a TikTok Inbox, with backgrounds pulled from YouTube via a script and hosted on Cloudinary. — [GitHub](https://github.com/malkiii/quran-tiktok-bot)
- Generic n8n faceless pipelines: a Sheets trigger, an LLM script, then a Creatomate or Orshot template render. One Udemy course covers Islamic quote shorts with n8n. None cover recitation alignment. — [Creatomate blog](https://creatomate.com/blog/how-to-auto-generate-faceless-shorts-with-chatgpt-and-n8n); [Udemy](https://www.udemy.com/course/how-to-create-automated-faceless-shorts-and-reels-with-n8n/); [Orshot blog](https://orshot.com/blog/how-to-make-faceless-videos-with-n8n)
- Copyright risk at scale: ezdadd keeps an `excluded_reciters` list because some famous reciters trigger Content ID claims, and nature sound does not prevent them. — [GitHub](https://github.com/ezdadd/quran-shorts)

### Inferences
- Using our own imam's recording sidesteps the Content ID claims that famous-reciter channels hit. This is a differentiator.

### Gaps
- No blog or YouTube tutorial from an actual large faceless Quran channel describing its stack was found. YouTube tutorial content was not searched exhaustively.

## Projects that auto-publish to Instagram / YouTube

### Takeaway
Instagram auto-publish has working, recent precedents through the Meta Graph API (sadaqa-jariya, souheyell, ezdadd). YouTube Shorts upload through Data API v3 OAuth is common (alhaq, conanology, AbodyPrmaga, sadaqa-jariya, ezdadd).

### Cited Findings
- Instagram: sadaqa-jariya (`IG_USER_ID` and `IG_TOKEN`, Meta system user) — [GitHub](https://github.com/trtaher70-oss/sadaqa-jariya); souheyell (Graph API 3-step resumable upload, `scheduled_publish_time` 10 min to 75 days, Facebook Pages plus linked Instagram) — [GitHub](https://github.com/souheyell/quran-reels); ezdadd (needs an Instagram Business/Creator account linked to a Facebook page) — [GitHub](https://github.com/ezdadd/quran-shorts)
- YouTube: alhaq (Google OAuth) — [GitHub](https://github.com/alhaq-initiative/Quranic-Reels-Generator); conanology (explicit `setup-youtube`, expected channel ID check, upload processing polling) — [GitHub](https://github.com/conanology/quran-reels-maker); AbodyPrmaga (Data API v3) — [GitHub](https://github.com/AbodyPrmaga/Quran-Reels-Generator)
- TikTok: conanology (opt-in `ENABLE_TIKTOK_AUTOPUBLISH`), malkiii (Content Posting API, Inbox-only, about 5 per 24 h). — repos above

### Inferences
- The OpenOutlier MCP `schedule_post` already covers the Instagram side for @iamsadeq-style accounts. The YouTube Data API OAuth pattern can be lifted from conanology or alhaq. Note that conanology has no licence.

### Gaps
- YouTube Data API quota for uploads (about 1,600 units per insert under the default 10k/day quota) was not re-verified for 2026.

## Lessons: what renders Uthmani text and harakat correctly

### Takeaway
Use a real shaping engine. The projects that care most about correctness render Arabic through **Chromium/HTML (HarfBuzz)** (QuranCaption, avax43, WalidZein, conanology, ezdadd, Remotion-based sadaqa-jariya and malkiii) or **HarfBuzz + FreeType directly** (swmohamed, ashaltu), and then composite PNGs or frames with FFmpeg. FFmpeg `drawtext`, plain `subtitles`/libass with the simple shaper, and MoviePy/ImageMagick/Pillow-without-raqm are the known trouble spots.

### Cited Findings
- avax43 switched to headless Chrome (html2image) because it "handles complex ligatures and diacritics much better than … Pillow," and dropped MoviePy because it "is slow and sometimes drops audio sync." — [GitHub](https://github.com/avax43/Quran-Video-Generator)
- swmohamed: "Arabic text is shaped by a real HarfBuzz + FreeType pipeline (correct joining, ligatures, and diacritic positioning)" and rasterized at output resolution. — [GitHub](https://github.com/swmohamed/quran-video-studio)
- ezdadd renders with Chromium (HarfBuzz), ships a visual test tool, and rejects a clip if Quran.com and alquran.cloud text differ after stripping tashkeel. — [GitHub](https://github.com/ezdadd/quran-shorts)
- FFmpeg drawtext: one report says that with `text_shaping=1` glyphs go missing, and with `0` the letters come out disconnected and reversed. drawtext needs libfribidi and HarfBuzz in the build. — [EngDawood/video-caption PR #13](https://github.com/EngDawood/video-caption/pull/13); [FFmpeg-devel patch (fribidi, ticket #3758)](https://ffmpeg.org/pipermail/ffmpeg-devel/2014-July/159635.html)
- libass: the `subtitles` filter's simple shaper produces boxes for lam-alef with Noto Sans Arabic. The fix is the ASS route with complex shaping. A related report says the ASS style needs `Encoding -1`, otherwise the base direction is LTR and punctuation and mixed English get misplaced. — [EngDawood/video-caption PR #13](https://github.com/EngDawood/video-caption/pull/13); [FAJU85/vid-translate PR #19](https://github.com/FAJU85/vid-translate-/pull/19)
- MoviePy TextClip produces mirrored or disconnected Arabic unless the text goes through `arabic_reshaper` plus `python-bidi`. — [Stack Overflow mirror](https://kiwix.lema.org/stackoverflow.com_en_all_2023-11/questions/63239219/mirrored-arabic-letters-using-textclip-moviepy)
- python-arabic-reshaper warns that harakat can attach to the wrong letter and that the reshaper should be configured for the specific font (ligature options). — [python-arabic-reshaper](https://github.com/mpcabd/python-arabic-reshaper)
- Pillow without raqm needs a manual reshape and reverse. With raqm, doing both double-processes the text. — [HF Space commit](https://huggingface.co/spaces/esmailx50/id/commit/dd497cae5537ecd0e99327b6952fa7fa74426c03)
- Arabianaischool depends on ImageMagick ("legacy utilities") for text, the MoviePy 1.x path, and claims correct tashkeel without evidence. — [GitHub](https://github.com/Arabianaischool/Quran-Reels-Generator)
- Quran-specific glyph detail: swmohamed uses Quran.com QCF v2 page fonts for the ayah-end marker. aksm26 offers several Quran fonts and splits long verses at waqf signs. — [swmohamed](https://github.com/swmohamed/quran-video-studio); [aksm26](https://github.com/aksm26/quran-video-creator)
- GT-SQR replaced browser MediaRecorder with WebCodecs because MediaRecorder export stuttered. — [GitHub](https://github.com/SalehGNUTUX/GT-SQR)

### Inferences
- For us, rendering Uthmani text in Remotion (Chromium) with a proper Uthmani font (KFGQPC Hafs/UthmanicHafs, Amiri Quran, or QCF) is the low-risk path and matches what the most careful projects do. Avoid drawtext and MoviePy for the Arabic layer.
- Uthmani-specific marks (small high letters, waqf signs, U+06DD ayah end) depend on font coverage more than on the renderer, so test the font with a few tricky ayat.

### Gaps
- No direct side-by-side test of harakat stacking across renderers for Uthmani script (as opposed to plain Arabic) was found.
- MoviePy 2.x Arabic behaviour (it dropped ImageMagick for Pillow) was not verified against a primary source.
