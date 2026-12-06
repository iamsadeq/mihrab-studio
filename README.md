# Mihrab Studio

**Send a Quran recitation to a Telegram bot. Get back a finished video with the ayahs in sync, then post it to Instagram Reels and YouTube.**

![A vertical reel and a horizontal YouTube frame made by Mihrab](docs/preview.jpg)

Mihrab listens to any recording: a voice note, a mosque recording, or a full surah. It works out **which surah and ayahs** are being recited, times **every word**, and renders a video. On screen, the ayahs appear in the **exact letter shapes of the printed Madina mushaf** and light up word by word, with the English translation underneath. You approve each video in Telegram, and one is posted every day.

It runs for **€0 a month**: a Cloudflare Worker for the bot, GitHub Actions for the heavy work, and Telegram to hold the files. There is no server to rent.

---

## How it works

```
 You (Telegram)                    Cloudflare Worker                 GitHub Actions
 ──────────────                    ─────────────────                 ──────────────
 send a recording ───────────────► store the job (KV) ─────────────► render.yml
                                   ask: shape → how much → sound      1. download the file (Telethon)
                                        → preview? → background
                                                                      2. find the surah + ayahs, time every word
                                                                      3. pick the best 30–60 s, or the whole recording
                                                                      4. render with Remotion (headless Chrome)
 ◄──────────── preview + captions + buttons ◄─────────────────────────5. send the preview back
 ✅ approve ─────────────────────► next free daily slot
 "post it tomorrow at 21:00" ────► LLM picks one action, asks ✅ first
                                   every 15 min: due reels ─────────► publish.yml → Instagram Reels + YouTube
 ◄──────────────────────────────── links ◄────────────────────────────
```

### Finding and timing the ayahs
1. **Listen.** [quran-word-align](https://github.com/voltarostudio/quran-word-align) (MIT) runs a 19 MB Quran-trained speech model ([quran-asr-tiny](https://huggingface.co/Abdou/quran-asr-tiny), MIT) on the CPU.
2. **Identify blind.** The best candidate start positions in the Quran are aligned against the audio. The one whose words are heard best, and which explains the most of the recording, wins (`qrm/identify.py`). Silence, noise and normal speech are rejected.
3. **Time every word.** Repeated ayahs are followed and listed in the order heard.
4. **Pick the reel.** Windows of 30–60 s start and end on complete ayah groups, using al-Muyassar's grouping as a guide to where the meaning is complete (`qrm/windows.py`).

### What the bot can make
| Format | Size | Goes to | When |
|---|---|---|---|
| 📱 Several reels | 1080×1920, 30–60 s each | Instagram Reels + YouTube Shorts | Recordings over 3 min: you choose how many; one recording fills several days |
| 🎬 One vertical video | 1080×1920, up to 3 min | Instagram Reels + YouTube Shorts | The whole recording, or the ayahs you pick |
| 🎥 Original footage | 1080×1920, up to 3 min | Instagram Reels + YouTube Shorts | Videos: the recording's own picture with the text in a frosted panel |
| 🖥 Horizontal video | 1920×1080, any length | YouTube | Whole surahs; the description gets automatic **ayah chapters** |

The vertical layout stays inside the Reels **safe zone**: nothing in the top 220 px or the bottom 450 px, and no text under the like/comment buttons.

Every video opens with the **surah name in mushaf calligraphy inside a gold cartouche** (the frame draws itself out from its two knots, then the name is written in right to left) and a **reciter badge** with his photo (the photo pops in, a gold ring draws around it, the name panel unrolls). At the end the calligraphy wipes away and the frame undraws, while the badge rolls up into the photo and flips away like a coin (`template/src/Branding.tsx`).

---

## Using the bot

| You do | The bot does |
|---|---|
| Send a voice note, audio or video | Asks step by step, then makes a preview in about 3–6 minutes:<br>1. **shape**: 📱 vertical · 🖥 horizontal · 🎥 original footage (videos) · 📱+🖥 both (over 1:30)<br>2. **how much**: 🎬 the whole recording (vertical: up to 3 min) · ✂️ a part (ayah buttons, or type `20-25`) · 🔢 several reels (over 3 min: how many?). Every part starts at the beginning of an ayah.<br>3. **sound**: 🔈 Original · 🎙 Studio 1 · 🎙 Studio 2 → listen to a preview first? → **background** |
| ✅ Approve | Queues it for the next free daily slot (default 18:00 Dubai) |
| 🔁 New background · ✂️ Other part · ❌ Reject | Re-renders with another clip · makes the next part of the same recording · drops it |
| Send a video with the caption `bg` | Adds it to the background library. A video with no recitation offers a button for this too. |
| `/queue` · `/bgs` · `/settings` · `/language` · `/profile` · `/reset` | Your reciter's queue · background count · settings · the bot's language · which reciter you are · start over |

**Languages:** the first time someone writes, the bot asks for its language: **English, فارسی or العربية**. Every message, button and chat answer then comes in that language, per user (texts: `workers/bot/src/i18n.json`, shared with the GitHub jobs).

**Reciter profiles:** after the language, each user picks which reciter they are (`workers/bot/src/profiles.json`: now Khalid Al-Baloushi and Hassan Zoraghi). The profile sets the badge name and photo (a gold initial when there is no photo), the captions, and a separate daily queue. A reciter with `publish: false` keeps approved videos in his queue until his Zernio key (`zernio_env`, a GitHub secret) is added. `/profile` switches, `/reset` asks language and reciter again.

**Talk to it normally** (needs `OPENROUTER_API_KEY`). It answers in the language you picked:
- "make the Instagram caption shorter"
- "post this one tomorrow at 21:00"
- "make ayahs 20–25 from the last recording"
- "change the daily time to 19:00"
- "what's in the queue?"

Anything that **posts, removes or reschedules** shows a ✅ / ✖️ confirmation first. The model never writes Quran text.

---

## Principles
- **Quran text is never typed or generated.** It comes from the King Fahd Complex text (QPC Hafs, via the Quran.com API) and is checked letter by letter against a second copy of the same text (`qrm/build_quran_db.py`). Result: 6,236 ayahs with 0 unexplained differences, plus 5 known spelling variants that are listed.
- **A human approves every video** before it can be posted.
- **LLM output is limited to captions**, and a line is dropped if it looks like a quoted ayah.

## How accurate it is
Every test ran blind, with no surah given. Full details: [`reports/Test log.md`](reports/Test%20log.md).

| Recording | Found | Timing |
|---|---|---|
| At-Tin 1–8 (63 s reel) | 95:1–8 ✅ | every ayah start within 0.36 s of the published reel |
| The same clip + echo, takbeer, a repeated ayah | 95:1–8 ✅ | takbeer skipped, repeat detected |
| Taha 1–6 (50 s reel) | 20:1–6 ✅ | within 0.41 s |
| Al-Qiyamah, full surah (4 min) | 75:1–40 ✅ | 6 reels picked automatically |
| Ar-Rahman, full surah (12 min) | 55:1–78 ✅ | all 31 repeats of فَبِأَيِّ placed |
| Silence, noise, normal Arabic/English speech | rejected ✅ | — |

**Not tested yet:** raw mosque prayer audio, which has the hardest echo and crowd noise.

---

## Setup (about 20 minutes, free)
Step by step, in Turkish: **[SETUP.md](SETUP.md)**.

In short:
1. Telegram: create a bot with @BotFather, find your chat id, and create an API id/hash at my.telegram.org.
2. GitHub: fork or clone this repo (public, so Actions minutes are unlimited) and add these **Actions secrets**:

   | Secret | Required |
   |---|---|
   | `BOT_TOKEN`, `ADMIN_CHAT_ID`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` | ✅ |
   | `CF_API_TOKEN`, `CF_ACCOUNT_ID` (Cloudflare, Workers + KV edit) | ✅ |
   | `GH_DISPATCH_TOKEN` (fine-grained, this repo, Contents: read and write) | ✅ |
   | `OPENROUTER_API_KEY` (chat + caption line) | optional |
   | `IG_USER_ID`, `IG_ACCESS_TOKEN` | to post to Instagram |
   | `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | to post to YouTube |

   Optional repo **variables**: `OPENROUTER_MODEL`, `YT_PRIVACY` (`public` or `private`), and `IG_API_HOST` (`graph.facebook.com` for Facebook-login tokens).
3. Actions → **bot** → *Run workflow*. This deploys the Worker, creates its storage and connects the webhook.

**Publishing notes:**
- **Instagram:** the account must be **Business or Creator**, and the account owner must authorise your Meta app. The token is refreshed automatically.
- **YouTube:** uploads from an **unverified** Google API project are forced to **private** until the project passes YouTube's free API audit. Set `YT_PRIVACY=private` until then and publish from YouTube Studio.

## Run it on your own computer
```
python -m venv .venv && .venv/Scripts/pip install -e vendor/quran-word-align requests telethon
cd template && npm install && cd ..
.venv/Scripts/python qrm/make_reel.py RECORDING.mp4 --count 1        # real render → out/
.venv/Scripts/python qrm/dry_run.py RECORDING.mp4 --format long       # the whole bot job, no keys needed
```
`vendor/quran-word-align` is a clone of the aligner. CI installs a pinned commit from `requirements-ci.txt` instead.

## Repository
| Path | What |
|---|---|
| `workers/bot/` | Cloudflare Worker: Telegram webhook, buttons, queue, 15-minute scheduler, LLM chat, internal API |
| `.github/workflows/` | `render.yml` (make a video) · `publish.yml` (post it) · `bot.yml` (deploy the Worker) |
| `qrm/identify.py` | Blind surah + ayah identification and word timing |
| `qrm/windows.py` | Best 30–60 s windows on complete ayah groups |
| `qrm/build_props.py` | Timings + verified text → render data (line splitting, repeats) |
| `qrm/caption.py` | Instagram / YouTube captions, YouTube chapters |
| `qrm/ci_render.py`, `qrm/ci_publish.py` | The two GitHub Actions jobs |
| `template/` | Remotion project: `QuranReel` (9:16) and `QuranLong` (16:9) |
| `data/quran.json` | 6,236 ayahs: QPC Hafs text, mushaf glyph codes + pages, Pickthall English, al-Muyassar |
| `docs/fonts/` | The font comparison sheets the current fonts were chosen from |
| `reports/` | Research, tests, results |

## Credits and licences
- **Aligner:** [quran-word-align](https://github.com/voltarostudio/quran-word-align) (MIT) and [quran-asr-tiny](https://huggingface.co/Abdou/quran-asr-tiny) (MIT).
- **Quran text:** King Fahd Glorious Quran Printing Complex (QPC Hafs), via the [Quran.com API](https://api-docs.quran.foundation).
- **English:** Marmaduke Pickthall (1930, public domain).
- **Tafsir:** al-Muyassar (optional style).
- **Fonts:**
  - Ayah text: KFGQPC **QPC V2** mushaf page fonts (one per page), with UthmanicHafs as the fallback for the 7 ayahs whose word split differs. Both are downloaded at render time from [quran.com](https://github.com/quran/quran.com-frontend-next), only for the pages a video needs, and are not redistributed here.
  - Surah title: Quran.com's surah-name calligraphy font (`sura_names.ttf`, downloaded at render time).
  - Translation: Crimson Pro. Labels: Inter. Reciter name: El Messiri. All Google Fonts (OFL).
- **Rendering:** [Remotion](https://www.remotion.dev). Its licence is free for individuals and small teams.

Recordings belong to their reciters. Get the reciter's permission before you post their voice.
