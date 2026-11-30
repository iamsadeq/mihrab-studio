# Quran recitation reel maker — plan v3 (2026-11-29)

**Goal:** one finished recitation reel a day, posted to Instagram Reels and YouTube Shorts. A human approves every reel before it goes live.

## How it works for the user
You only talk to a **private Telegram bot**. No website, no folders.

```
 YOU (Telegram)                       WORKER (always on)                         PLATFORMS
 ─────────────                        ──────────────────                         ─────────
 send a voice note / audio / video ─► 1 download + clean audio (ffmpeg)
 (one or many, any time)              2 find surah + ayahs  (quran-word-align + qrm/identify.py)
                                      3 time every ayah and word
                                      4 pick the best 30–60 s on ayah boundaries
                                      5 get the text from the local Quran database
                                      6 pick a background clip from the library
                                      7 write the caption and title (LLM via OpenRouter)
                                      8 render the 9:16 reel (Remotion)
 ◄── preview video + "95:1–8, 63 s, confidence 0.91"
     [✅ Approve] [🔁 New background] [✂️ Other part] [❌ Reject]
 tap ✅ ───────────────────────────► added to the publish queue
                                      9 every day at the set time: post the next one ─► Instagram Reel
                                                                                        YouTube Short
 ◄── "Posted ✅" + links. If the queue is nearly empty: "Only 2 reels left, send more recordings."
```

- **One long recording can feed many days.** A 10-minute prayer recording gives several 30–60 s reels, all queued.
- **Low confidence = you check.** If the system is unsure about the surah or a word, the preview message says so. It never posts on its own.

## Hosting: free, same pattern as ai-news-bot (no paid server)
ai-news-bot already runs on **GitHub Actions** (the heavy work, on a timer) plus a **Cloudflare Worker** (the Telegram bot, with KV storage). This project uses the same two pieces:

| Piece | Job | Free limits |
|---|---|---|
| **Cloudflare Worker** (`workers/bot`) | Receives your Telegram messages (webhook) and answers at once ("Got it, making your reel…"). Stores the job in KV, starts the GitHub Action (`repository_dispatch`), and handles the ✅/🔁/❌ buttons and the posting queue. | 100k requests/day |
| **GitHub Actions** (`render.yml`) | The heavy part: downloads the audio, then identify → align → render with Remotion → sends the preview to Telegram with buttons. | Public repo: unlimited minutes, 4 vCPU/16 GB runner. Private repo: 2,000 min/month, **shared with ai-news-bot** |
| **GitHub Actions** (`publish.yml`, daily cron) | Posts the next approved reel to Instagram + YouTube. | same |
| **Cloudflare R2** | Stores the finished mp4s. Instagram's API needs a public video link. | 10 GB, no download fees |

Why the Worker alone isn't enough: Cloudflare Workers can't run ffmpeg, the speech model or Chrome, so the rendering has to happen in GitHub Actions.

Points to know:
- **Wait time:** the preview arrives about 3–6 minutes after you send the audio, because the Action has to start up and render. That's fine for one reel a day.
- **Make the repo public** so the minutes are unlimited. ai-news-bot's hourly runs already use a big part of the private-repo budget. The code has no secrets (tokens stay in GitHub Secrets), and the videos go to R2, never into the repo.
- **Big files:** the normal Telegram bot API only downloads files up to 20 MB. The Action uses Telethon (MTProto with the same bot token), which downloads up to 2 GB, so long prayer videos work.
- **Build and test happen on your PC first.** Same code, run by hand.
- **Free alternatives** (checked 2026-11-30). One reel needs about 2 vCPU for about 5 min (about 600 vCPU-seconds), with 2–4 GB RAM for Chrome.

  | Option | Card needed | Verdict |
  |---|---|---|
  | **GitHub Actions + Cloudflare Worker** | no | **Chosen.** Already proven by ai-news-bot. Public repo = unlimited minutes. |
  | Your own PC (bot by polling) | no | Good for testing. Posts only while the PC is on. |
  | Google Cloud Run (scales to zero) | yes | Best backup. The free tier is 180k–240k vCPU-s/month, about 30× what we need. More setup: a Docker image with Chrome. |
  | Oracle Cloud Always Free (ARM VM) | yes | Always on, but reportedly cut to 2 OCPU / 12 GB in June 2026. That is still enough, but sign-up and capacity are hit-or-miss. |
  | Hugging Face Spaces (free CPU) | no | Not reliable: sleeps after 48 h, and free CPU was reportedly restricted in mid-2026. |
  | Render / Koyeb free | no | No: 512 MB RAM is too small for the Chrome render. |

## Tools
| Job | Tool | Cost |
|---|---|---|
| Input and approval | Telegram bot (Cloudflare Worker webhook) | free |
| Audio | ffmpeg | free |
| Find surah + time ayahs | quran-word-align (MIT) + our `qrm/identify.py` re-check. **Proven on At-Tin.** Fallback if real mosque audio fails: FastConformer Quran model + our search | free |
| Quran text | QUL `text_qpc_hafs`, stored locally and checked letter by letter against Tanzil | free |
| English | Pickthall (public domain) | free |
| Arabic tafsir | al-Muyassar (QuranEnc) | free |
| Fonts | UthmanicHafs v18, QUL surah-name font, a display font for the reciter name | free |
| Backgrounds | Telethon pulls clips from your Telegram channels; Pexels as a backup; tagged library | free |
| Render | Remotion in GitHub Actions | free for individuals |
| LLM | **OpenRouter**, a cheap model. Used only for captions, YouTube title, hashtags, and matching a background mood to the ayah's theme (rain, sea, mountains…). **Never used for Quran text or translation.** | cents a month |
| Post to Instagram | Instagram Graph API (needs the page's Business/Creator account linked to a Facebook page) | free |
| Post to YouTube | YouTube Data API v3 (OAuth on the channel) | free |
| Daily schedule | GitHub Actions cron | free |

Total running cost: €0 (GitHub Actions + Cloudflare free tiers), plus a few cents of OpenRouter.

## What I need from you
1. A Telegram bot token (create one in @BotFather; it takes 1 minute).
2. Instagram and YouTube access for the page that will post (later, for phase 2).
3. An OpenRouter API key (later, for captions).
4. Daily posting time and timezone.
5. Subtitle style: **A** English only / **B** Arabic tafsir only / **C** both (recommended to test).

## Reference reel layout (the template copies this)
`reference/…DMX8Pp3ILZ0.mp4`: 63 s, At-Tin 1–8, Khalid Al-Baloushi. 294 views, 11.9% engagement.
| Layer | Content |
|---|---|
| Background | Nature b-roll, no people |
| Top | Social icons + handle |
| Centre | The ayah in Uthmani script with the ayah-number ornament; switches on each ayah |
| Under ayah | Translation / tafsir line |
| Bottom | Reciter name in calligraphy |

**Decision:** we render the text ourselves. The Telegram channels supply backgrounds only. Their ayah PNGs carry no ayah ID, and their chroma videos are timed to other reciters.

## Build order
1. ✅ **Proof test**, passed 2026-11-29 (`reports/At-Tin proof test.md`): blind ID correct, ayah starts within 0.36 s, echo, takbeer and repeat handled.
2. **Real-audio test:** ready recordings from the reciter's page and the Telegram recitation channel, then your own example recordings.
3. ✅ **Remotion template** (2026-11-30): `template/src/QuranReel.tsx`. Word-by-word highlight, ayah-number ornament, lines fitted to width, style A/B/C, Instagram safe zones. First render: `template/out/test_taha.mp4` (50 s, renders in 2.5 min on CPU).
4. ✅ **Local Quran database** (2026-11-30): `data/quran.json`, built by `qrm/build_quran_db.py`. 6,236 ayahs with QPC Hafs text, Pickthall and Muyassar. Two-source check: 0 unexplained differences, 5 known spelling variants listed.

**Make reels locally (one command):**
```
.venv/Scripts/python qrm/make_reel.py RECORDING [--count 1 | --all] [--style C]
```
This identifies and aligns the recording, picks the best 30–60 s windows on whole al-Muyassar ayah groups (`qrm/windows.py`), takes a background from the library, renders, and writes `out/<job>/reel.mp4` plus `manifest.json`.

Tested 2026-11-30 on full surahs from the reciter's YouTube channel:
- Al-Qiyamah (4 min): 75:1–40, 6 reels.
- Ar-Rahman (12 min): 55:1–78, all 31 repeats of فَبِأَيِّ placed, 17 reels.
- Analysis takes 22–83 s and a render about 2.5–4.5 min on CPU.

**Background library:** `.venv/Scripts/python qrm/backgrounds.py ingest FILES --source pexels --tags mosque [--people]`. Clips are cropped and scaled to 1080×1920 with no audio, duplicates are skipped, and the least recently used clip is picked. **It needs more clips:** with only one 15 s clip, every reel loops the same video.
5. **Background library:** Telethon downloader + tags.
6. ✅ **Telegram bot, code done** (2026-11-30). Name: **Mihrab** (worker `mihrab-bot`).
   - `workers/bot`: Cloudflare Worker with webhook, buttons, KV queue, daily cron and the internal API.
   - `.github/workflows/render.yml` runs `qrm/ci_render.py`.
   - `bot.yml` deploys the Worker.
   - Media stays in Telegram (Telethon downloads), so no R2 or card is needed.
   - Tested locally: `qrm/dry_run.py` runs the real job with fakes, and `wrangler dev` was hit with fake updates.
   - **Not yet tested with real keys.** Setup steps: `SETUP.md`.
7. ✅ **Publishing, code done:** `publish.yml` runs `qrm/ci_publish.py`.
   - Instagram: resumable upload, so no public URL is needed.
   - YouTube: Data API resumable upload.
   - Each platform is posted only once.
   - **Untested until the IG/YT keys are set.**

Research behind the tool choices: `reports/Quran recitation alignment tools.md`.
