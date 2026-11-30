# Quran text, translation, tafsir and font sources for an automated renderer (Remotion / headless Chrome)

Research date: 2026-11-29. All facts below were fetched during this session unless marked as an inference. Licence items are not legal advice.

## 1. Text sources: which give Uthmani Hafs text, word-level data and ayah numbers, and on what terms?

### Takeaway
For a renderer, the best pairing is Quran Foundation (quran.com) data, which gives `text_qpc_hafs` plus word-level data including end-marker words, rendered in the matching UthmanicHafs font. In 2026 the new API host needs OAuth2 client credentials. QUL (qul.tarteel.ai) offers the same family of data as free downloadable files with no API, which suits a batch renderer best. Tanzil gives clean Uthmani text under CC BY 3.0 with no modification allowed, but no word segmentation and no QPC-font compatibility. alquran.cloud and fawazahmed0 are keyless conveniences for translations and tafsir.

### Cited Findings
**Quran Foundation API v4 (successor to api.quran.com)**
- Production auth host is `https://oauth2.quran.foundation` and the API host is `https://apis.quran.foundation`. Pre-production uses `https://prelive-oauth2.quran.foundation` and `https://apis-prelive.quran.foundation`. Content paths look like `/content/api/v4/chapters` — [QF Quickstart](https://api-docs.quran.foundation/docs/quickstart)
- Auth is the OAuth2 Client Credentials flow: POST `/oauth2/token`, `grant_type=client_credentials`, HTTP Basic with the client ID and secret, `scope=content`. Newer backend apps use granular scopes such as `content.quran.read`, and asking those apps for `content` returns `invalid_scope` — [QF Quickstart](https://api-docs.quran.foundation/docs/quickstart)
- Every Content API request must send the headers `x-auth-token` and `x-client-id`. Tokens last 3600 s and there is no refresh token. On a 401, get a new token and retry once. Keep the secret server-side only — [QF Quickstart](https://api-docs.quran.foundation/docs/quickstart)
- The pre-live dataset contains only surahs 1 and 2. New apps start in pre-live and move to production once production permission is approved in the Developer Console (`https://dev-console.quran.foundation/projects`). Contact: developers@quran.com — [QF Quickstart](https://api-docs.quran.foundation/docs/quickstart)
- Rate limits: no numbers are published. On a 429, back off exponentially with jitter — [QF Quickstart](https://api-docs.quran.foundation/docs/quickstart)
- Verse `fields` include `text_uthmani`, `text_uthmani_simple`, `text_uthmani_tajweed`, `text_imlaei`, `text_qpc_hafs`, `text_qpc_nastaleeq_hafs`, `text_indopak_nastaleeq`, `code_v1`, `code_v2`, `page_number`, `v1_page`, `v2_page`. `qpc_uthmani_hafs` is a deprecated alias of `text_qpc_hafs`, and `text_indopak` is deprecated. `word_fields` include `verse_key`, `location`, `line_number`, `line_v1`, `line_v2`, `text_uthmani`, `text_qpc_hafs`, `code_v1`, `code_v2`, `v1_page`, `v2_page` — [QF Field Reference](https://api-docs.quran.foundation/docs/api/field-reference)
- Sajdah: every verse has `sajdah_number`, but 22:77 has the sign and a `null` value, so detect the ۩ character to find all 15 — [QF Field Reference](https://api-docs.quran.foundation/docs/api/field-reference)
- Word data comes back only with `words=true`. Example: `words=true&word_fields=code_v2,text_qpc_hafs,page_number,line_number`. Ayah-end markers are words with `char_type_name: "end"` — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)
- `/verses/by_page/{page}` honours `mushaf`, and `/verses/by_chapter` ignores it. Mushaf IDs: 1 = QCF V2, 2 = QCF V1, 19 = V4 Tajweed, 4 = Uthmani Unicode — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)
- The legacy host `https://api.quran.com/api/v4/resources/translations?language=en` and `/resources/tafsirs` returned data to an anonymous fetch on 2026-11-29 — [api.quran.com translations](https://api.quran.com/api/v4/resources/translations?language=en), [api.quran.com tafsirs](https://api.quran.com/api/v4/resources/tafsirs)

**QUL (Quranic Universal Library, Tarteel)**
- Counts: 30 Quran scripts (Unicode and images; Madani, IndoPak, Uthmani tajweed), 26 fonts, 220 translations (198 full and 22 word-by-word), 115 tafsirs (35 mukhtasar, 80 detailed), 28 mushaf layouts, 131 recitations (58 segmented, i.e. with word timings) and 1,049 ayah themes — [QUL resources](https://qul.tarteel.ai/resources)
- Resources are downloads packaged into your own project, and there is no API. The page states no single licence, warns the data may contain errors, and links to the tarteel.ai Terms of Use — [QUL resources](https://qul.tarteel.ai/resources)

**Tanzil.net**
- Text types: Uthmani ("similar to the Medina Mushaf") and Uthmani Minimal; Simple, Simple Plain (no ikhfa/idgham marks), Simple Minimal and Simple Clean (no diacritics) — [Tanzil text types](https://tanzil.net/docs/quran_text_types)
- Licence: "Tanzil Quran Text, Copyright (C) 2007-2021 Tanzil Project", under Creative Commons Attribution 3.0. Verbatim copies are allowed and "CHANGING IT IS NOT ALLOWED". Websites and apps must credit Tanzil, link to tanzil.net and keep the copyright notice — [Tanzil licence](https://tanzil.net/docs/text_license)
- Encoding: sequential tanween (idgham/ikhfa) is encoded as normal tanween because Unicode has no codepoint for it. An "extended" Uthmani download encodes it differently for the me_quran font only — [Tanzil Uthmani notes](https://tanzil.net/docs/uthmani)
- For lam + hamza + alef, the default text uses lam + tatweel + superscript hamza + alef so that it works in most Arabic fonts — [Tanzil me_quran font doc](https://tanzil.net/docs/me_quran_font) (via search summary)

**alquran.cloud (Islamic Network)**
- The `/v1/edition?format=text&language=en` endpoint answered without a key and lists 18 English editions: `en.sahih`, `en.pickthall`, `en.yusufali`, `en.hilali`, `en.asad`, `en.arberry`, `en.itani`, `en.wahiduddin`, `en.maududi`, `en.shakir`, `en.qarai`, `en.mubarakpuri`, `en.sarwar`, `en.daryabadi`, `en.ahmedali`, `en.ahmedraza`, `en.qaribullah`, `en.transliteration` — [alquran.cloud editions](https://api.alquran.cloud/v1/edition?format=text&language=en)
- The API landing page gives no rate-limit or licence details beyond "© Islamic Network and contributors since 2014" — [alquran.cloud API](https://alquran.cloud/api)

**fawazahmed0/quran-api**
- Served from the jsDelivr CDN: `https://cdn.jsdelivr.net/gh/fawazahmed0/quran-api@1/editions/{edition}/{chapter}/{verse}.json`, with `.min.json` variants. The README advertises no auth and "No Rate limits" and suggests falling back between the two formats. Edition list: `/editions.json`. The README states no licence — [fawazahmed0 README](https://raw.githubusercontent.com/fawazahmed0/quran-api/1/README.md)

### Inferences
- For a render pipeline, the simplest robust setup is to download once from QUL (QPC Hafs word-by-word script, Sahih/Muyassar files) or cache from the QF API, then store per-ayah JSON locally. A headless render should never call a live API per frame.
- Tanzil's "no changing" clause means you should not hand-edit its text (for example to add markers). Use QPC text if you need end markers baked in.
- Tanzil and QPC are different encodings. Do not mix text from one with the font of the other (see section 5).

### Gaps
- The exact QF API rate limits and whether social/video use needs special approval are not published. The quickstart gives neither.
- The QF Content API terms page (as opposed to the font terms) was not fetched.
- I did not confirm the exact `ara-...uthmani` edition id in fawazahmed0, the repo licence, or alquran.cloud's rate limits.
- QUL's per-resource licence notes were not fetched one by one.

## 2. English translations: which can be used in public social media videos?

### Takeaway
Only the old translations are safely public domain: Pickthall (1930) and, in most countries, Yusuf Ali's original 1934 text, though later revised editions are copyrighted. The Clear Quran (Khattab) explicitly forbids reproducing any verse without the publisher's written consent. Saheeh International's licence is undocumented online, and quran.com only says permission "depends on the specific translation". QuranEnc publishes translations with re-publication conditions: no changes, credit and version number, no inappropriate ads.

### Cited Findings
- quran.com English translation IDs: Saheeh International 20 (`en-sahih-international`), Pickthall 19, Yusuf Ali 22, Abdel Haleem 85, Taqi Usmani 84, Hilali & Khan 203, Maududi 95, Bridges (Fadel Soliman) 149. The Clear Quran was not in this anonymous list — [api.quran.com translations](https://api.quran.com/api/v4/resources/translations?language=en)
- Quran.com feedback team, 2 July 2026, on a creator asking about YouTube narration: "Permission to use Qur'an translations depends on the specific translation and its licensing terms." There was no follow-up answer about The Clear Quran — [quran.com feedback](https://feedback.quran.com/translation-and-reciter-requests/p/permission-request-for-educational-use-of-quran-translation)
- The Clear Quran: Al-Furqaan Foundation divisions hold the exclusive licence. No person or entity may reproduce "in whole or in part, any verses or excerpts" without prior written consent. The only carve-out is 501(c)(3) organisations, for education, up to 10% of the work, with citation — [theclearquran.org](https://theclearquran.org/?p=15021) (via search summary; the copyright page itself, theclearquran.org/copyright, was not fetched)
- Saheeh International was published by Dar Abul-Qasim, Saudi Arabia (1997). No online licence or permission process was found — [Wikipedia: Sahih International](https://en.wikipedia.org/wiki/Sahih_International) (via search summary)
- A Quran data index says Pickthall and Yusuf Ali are public domain and that other translations remain under their own copyright — [druvx13 Quran-data sources](https://druvx13.github.io/Quran-data/sources.html) (secondary source)
- QuranEnc's translation API (`GET /api/v1/translation/aya/{key}/{sura}/{aya}`, no auth, open CORS) allows re-publishing if there is: no modification; credit to the publisher and QuranEnc.com; the version number; transcript info kept; updates to the latest version; and no "inappropriate advertisements" — [QuranEnc API](https://quranenc.com/en/home/api/)

### Inferences
- Pickthall (published 1930, translator died 1936) is public domain in life+70 and US-pre-1930-style terms. Yusuf Ali died in 1953, so his original 1934 text has been public domain in life+70 countries since 2024. Revised editions (Amana, the IFTA/King Fahd revision) may still be protected, so use the original 1934 text.
- For a monetised Instagram page, the low-risk English options are Pickthall, original Yusuf Ali, or a QuranEnc translation under its conditions (for example the QuranEnc English "Rowwad" if it is listed). Saheeh International is the most recognised, but you would need publisher permission to be safe. Khattab needs written consent.
- In practice, many Quran-reel accounts use Saheeh or Clear Quran without permission. That is a takedown and copyright risk, not a licence.

### Gaps
- No primary source for Saheeh International licence terms was found. You would need to contact Dar Abul-Qasim.
- The QuranEnc English translation keys and their individual publishers were not listed.
- The text of theclearquran.org/copyright was not fetched directly.

## 3. Arabic Tafsir al-Muyassar: availability and terms

### Takeaway
Al-Muyassar was produced by the King Fahd Complex and is available as quran.com tafsir id 16 (`ar-tafsir-muyassar`), on QuranEnc (with re-publication conditions), on alquran.cloud (`ar.muyassar`, unverified) and as a QUL download. No explicit open licence was found. The QuranEnc conditions are the clearest documented terms.

### Cited Findings
- quran.com tafsir list: id 16 "Tafsir Muyassar", Arabic, slug `ar-tafsir-muyassar`. Other Arabic tafsirs: Ibn Kathir 14, Tabari 15, Qurtubi 90, Sa'di 91, Wasit 93, Baghawi 94 — [api.quran.com tafsirs](https://api.quran.com/api/v4/resources/tafsirs)
- Al-Muyassar is a committee tafsir published by the King Fahd Glorious Quran Printing Complex — [Sifatusafwa listing](https://www.sifatusafwa.com/en/entire-tafsir/tafsir-al-muyassar-king-fahd-qur-an-printing-complex-edition.html)
- QuranEnc hosts the Arabic Muyassar verse by verse (browse key `arabic_moyassar`), credited to the King Fahd Complex — [QuranEnc browse](https://quranenc.com/tl/browse/arabic_moyassar/1)
- QuranEnc's re-publication conditions (above) apply to its content: no edits, credit, version number, no inappropriate ads — [QuranEnc API](https://quranenc.com/en/home/api/)

### Inferences
- The QuranEnc API key is probably `arabic_moyassar`, which matches the browse URL. Confirm it with `/api/v1/translations/list/ar`.
- Muyassar passages are short (usually 1–3 sentences per ayah), so they fit a 9:16 caption. Longer ones need a smaller size or auto-fit.

### Gaps
- No explicit licence statement from the King Fahd Complex for digital reuse of Muyassar was found.
- I did not confirm the alquran.cloud `ar.muyassar` id or the exact QUL resource page.

## 4. Fonts: Uthmani Hafs, QPC V1/V2/V4, Amiri Quran, Scheherazade New, me_quran, surah-name fonts, and how quran.com renders

### Takeaway
For Unicode Uthmani Hafs with full harakat in Chrome, use the KFGQPC/QPC "UthmanicHafs" font (v18) with the matching `text_qpc_hafs` text. For Mushaf-exact glyphs, use the QPC V1/V2 page fonts (604 fonts, one per page) with `code_v1`/`code_v2` codes inserted via `innerHTML`. V4 adds tajweed colours through COLRv1. Amiri Quran and Scheherazade New are the truly open (OFL) options. Surah names come from ligature fonts (`sura_names.woff2`, v1/v2/v4 and header fonts on QUL).

### Cited Findings
**Pairings and URLs (Quran Foundation)**
- `code_v2` + `page_number` goes with QCF V2 (mushaf 1). `code_v1` with V1 (mushaf 2). V4 Tajweed uses the same `code_v2` codes with V4 font files (mushaf 19). `text_qpc_hafs` goes with UthmanicHafs, which is also the fallback while page fonts load. `text_indopak_nastaleeq` needs the IndoPak Nastaleeq v4.2.1 font, because other fonts break the waqf signs and end markers — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)
- Font URLs:
  - `https://verses.quran.foundation/fonts/quran/hafs/v1/woff2/p{PAGE}.woff2`
  - `.../hafs/v2/woff2/p{PAGE}.woff2`
  - `.../hafs/v4/colrv1/woff2/p{PAGE}.woff2`
  - `.../hafs/v4/ot-svg/{light|dark|sepia}/woff2/p{PAGE}.woff2`
  - UthmanicHafs: `.../hafs/uthmanic_hafs/UthmanicHafs1Ver18.woff2`
  - Surah names: `https://verses.quran.foundation/fonts/quran/surah-names/v1/sura_names.woff2`
  - `.woff` and `.ttf` versions also exist.
  — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)
- Rendering QCF:
  - Load one `FontFace` per page, named `p{page}-v2`, and insert the code with `innerHTML` (`textContent` shows wrong characters).
  - Group words by `line_number` for the Mushaf layout.
  - End-marker words (`char_type_name: "end"`) use UthmanicHafs with `text_qpc_hafs`.
  - V4 palettes need `@font-palette-values` with `base-palette` 0, 1 or 2 (light, dark, sepia) in Chrome, Edge and Safari.
  - The bismillah has no hosted font. Draw your own, or render 1:1 without its end marker.
  - Surah names use the `surahnames` font with the zero-padded number, e.g. `004`.
  — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)
- QF font terms: caching or bundling the files requires an active Developer Console account. Credit "Quran fonts provided by Quran Foundation" visibly. Files may be distributed only inside your app, not as standalone downloads or through your own API — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)
- In the quran.com frontend source:
  - Fonts load from `/fonts/quran/hafs/${path}/woff2/p${pageNumber}.woff2` (path `v1`, `v2`, `v4/colrv1`, or `v4/ot-svg/${theme}` for Firefox dark mode).
  - The font-face is named `p${page}-v1` or `p${page}-v2`.
  - Local font names are `QCF_P###` (V1), `QCF2###` (V2) and `QCF4_P###` (V4).
  - Each verse falls back to `FALLBACK_FONT` until the page font loads.
  — [quran.com fontFaceHelper.ts](https://raw.githubusercontent.com/quran/quran.com-frontend-next/production/src/utils/fontFaceHelper.ts), [VerseText.tsx](https://github.com/quran/quran.com-frontend-next/blob/production/src/components/Verse/VerseText.tsx)

**QUL font catalogue (26 items)**
- Glyph-based: QPC V1, QPC V2, QPC V4 Tajweed (page by page).
- Unicode: QPC Hafs (ttf, woff2, font pack), Me Quran, Indopak Nastaleeq (with waqf lazim).
- Variable fonts: Digital Khatt V1/V2 and Digital Khatt Indopak (otf).
- Riwayat: QPC Warsh, Qaloun, Douri, Sousi, Shuba.
- Surah names: Surah name font v1, v2 and v4, the V4 Surah Name Color Font, Surah header font, and a Surah name header font (ligature-based), plus Surah name header SVG images.
- Juz: Juz name and Juz header fonts and SVGs.
- Amiri and dedicated ayah-number fonts are not listed.
— [QUL fonts](https://qul.tarteel.ai/resources/font)

**KFGQPC licence (conflicting)**
- The bundled licence text (ScanCode DB) says: "This Font is the property of King Fahd Glorious Quran Printing Complex, and may not be reproduced, modified without the express written approval of the Complex" — [ScanCode LicenseDB](https://scancode-licensedb.aboutcode.org/kfgqpc-uthmanic-script-hafs.LICENSE)
- A Wikimedia task quotes the Complex's own "Usage Rights" clause: the font is "available for copying, distribution and usage free of charge in the personal, commercial and all individual fields." Wikimedia still declined to bundle it because it is not under an open-source licence (closed 17 May 2023) — [Wikimedia Phabricator T301871](https://phabricator.wikimedia.org/T301871)
- Third-party font sites variously label it "free for personal use" or "non-commercial", but they warn that their auto-generated licence text may be wrong — [cufonfonts](https://www.cufonfonts.com/font/kfgqpc-hafs-uthmanic-script), [onlinewebfonts](https://www.onlinewebfonts.com/download/2c1ce06a505728976c1d2993407312b5)
- The official page is now `qurancomplex.gov.sa/wp02/en/?p=19` (it redirects from fonts.qurancomplex.gov.sa). The Complex says the font "was originally designed on Unicode" — [KFGQPC Font Introduction](https://fonts.qurancomplex.gov.sa/wp02/en/?p=19) (via search summary)

**Open-licence alternatives**
- Amiri (including its companions Amiri Quran and Amiri Quran Colored) is under SIL OFL 1.1. v0.900 dropped U+030A and U+0325, which had been misused for Quranic symbols, and added U+08D1. Earlier releases fixed Quranic small letters to match Unicode recommendations — [Amiri NEWS.md](https://tug.ctan.org/fonts/amiri/NEWS.md), [TUGboat paper](https://TUG.org/TUGboat/tb33-1/tb103hosny.pdf), [Fontsource Amiri Quran](https://fontsource.org/fonts/amiri-quran/about)
- Amiri Quran Colored uses COLR/CPAL (and SVG) tables — [Adobe Fonts: Amiri Quran](https://fonts.adobe.com/fonts/amiri-quran)
- Scheherazade New (SIL) is under OFL, "free to use, modify and redistribute", with nearly complete Unicode Arabic coverage in the BMP. It is a simplified Naskh with few ligatures — [SIL Scheherazade](https://software.sil.org/scheherazade/)

### Inferences
- **Recommended stack for a 9:16 reel:**
  - Ayah text: `text_qpc_hafs` in UthmanicHafs1Ver18, self-hosted. This gives Mushaf-like Uthmani with harakat, waqf marks and ornamented end markers in one Unicode string, and wraps freely in any width.
  - Avoid the QCF V1/V2 page fonts for reels. Their glyphs are tied to the printed 15-line page layout, so re-wrapping the words to a narrow 9:16 column works, but you need up to two fonts per ayah (ayahs that cross a page) and the `innerHTML` glyph codes.
  - Translation: Inter or similar. Tafsir: Amiri, Noto Naskh Arabic or Scheherazade New (OFL).
- **Licence risk ranking:** Amiri Quran and Scheherazade New (OFL) carry zero risk. The KFGQPC Hafs font is free for commercial use according to the Complex's own Usage Rights quote, but redistribution or modification is restricted. Self-hosting it inside your own renderer, without serving it publicly, fits both readings. QF-hosted files need a Developer Console account to cache, plus a credit line.
- **Calligraphic surah names:** use the QUL "Surah name font v2/v4" (type the ligature string from its JSON, e.g. `surah001`) or the Surah name header SVGs. These are easiest to animate as SVG in Remotion.
- **Reciter-name calligraphy:** no dedicated font exists in these sources. Options are an Arabic display font (for example Aref Ruqaa or Reem Kufi on Google Fonts, both OFL) or AI- or hand-made SVG lettering.

### Gaps
- The full official Usage Rights page of the KFGQPC font was not reached directly (redirect).
- The individual licence of each QUL font (surah name fonts, Digital Khatt) was not checked one by one. Digital Khatt is believed to be open, but this is unverified.
- I did not test whether Amiri Quran correctly renders QPC-encoded text. It is designed for Unicode-standard text such as Tanzil.
- No dedicated reciter-name calligraphy resource was found.

## 5. Pitfalls: Unicode mismatch, missing glyphs, waqf marks, line breaking in a fixed 9:16 area

### Takeaway
Text and font must come as a matched pair: QPC text with the QPC Hafs font, Tanzil Uthmani with me_quran or Amiri Quran, IndoPak with IndoPak Nastaleeq 4.2.1, and QCF codes with their page font. Mismatches cause dotted circles, misplaced marks or broken end markers. Line breaking should happen only at word boundaries from the word-level data, with the end marker glued to the last word, and with fonts fully loaded before Remotion takes each frame.

### Cited Findings
- "A font only renders the field it matches." Use `innerHTML` for glyph codes. V1 words can crowd at small scales; add `margin-inline-end` or `word-spacing`. Tajweed text shows black if V2 files load instead of V4 or the palette is missing — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)
- IndoPak text in any other font renders waqf signs and verse-end markers wrongly — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)
- Tanzil sequential tanween renders correctly only with me_quran and the "extended" text. The default text uses a lam + tatweel + superscript hamza workaround — [Tanzil Uthmani notes](https://tanzil.net/docs/uthmani), [Tanzil me_quran doc](https://tanzil.net/docs/me_quran_font)
- U+06DF (small high rounded zero) was reported as not rendering correctly with the KFGQPC font. Some texts use U+06E1 instead of U+0652 (sukun) — [Anki forum](https://forums.ankiweb.net/t/anki-arabic-custom-fonts-rendering-incorrectly/27643), [Unicode L2/05-150](https://www.unicode.org/L2/L2005/05150-arabic.pdf) (via search summary)
- Amiri removed U+030A and U+0325 because they were misused for Quranic marks, so older texts that use them will lose those marks in Amiri — [Amiri NEWS.md](https://tug.ctan.org/fonts/amiri/NEWS.md)
- Derived Quran texts exist that patch Tanzil Uthmani toward the printed Mushaf (quranacademy/quran-text, nuqayah/quran-text). They are a sign the encodings differ in detail — [quranacademy/quran-text](https://github.com/quranacademy/quran-text), [nuqayah/quran-text](https://github.com/nuqayah/quran-text)
- A QCF Mushaf line can mix words from several verses, and empty lines mark surah headings — [QF Font Rendering tutorial](https://api-docs.quran.foundation/docs/tutorials/fonts/font-rendering/)

### Inferences (implementation advice, unverified by tests in this session)
- **Never apply `letter-spacing`** to Arabic, because it breaks cursive joining in Chrome. Avoid `text-transform` and synthetic bold. Set `dir="rtl" lang="ar"`.
- **Build lines from the word array.** Render each word as an inline-block span. Put the end-marker "word" in a `white-space: nowrap` group with the previous word so the ornament never starts a line. Use `text-wrap: balance` (Chrome 114+) for even lines.
- **Auto-fit long ayahs** (for example 2:282) to the 9:16 box. Measure with `@remotion/layout-utils` (`measureText` / `fitText`) or a DOM binary search on font size. Above a threshold, split the ayah into timed "pages" at waqf marks (ۖ ۗ ۚ ۛ ۘ ۙ U+06D6–U+06DB) rather than at arbitrary words, and sync the pages to word timings from QUL segmented recitations.
- **Load fonts before frames.** In Remotion, load fonts via `@remotion/fonts` `loadFont()` or the `FontFace` API inside `delayRender` / `continueRender`, and await `document.fonts.ready`. Otherwise headless Chrome can capture fallback-font frames. Self-host the woff2 in `public/`; do not hot-link verses.quran.foundation at render time.
- **Give the line-height room** (≥ 1.9–2.2 for UthmanicHafs), because stacked harakat and waqf marks rise well above and below the baseline and get clipped with `overflow: hidden`.
- **Normalisation:** do not run NFC/NFKC or "clean" the Arabic string. Reordering combining marks can change rendering, and Tanzil's licence forbids changing the text.
- **Verify every render** against quran.com for a sample ayah set (one with sajdah ۩, one with sequential tanween, 2:282 for length, and one with ayah numbers ≥ 100 to test the end-marker ornament width).

### Gaps
- I did not verify whether UthmanicHafs v18 draws the ayah-number ornament automatically from the end-marker word's Arabic-Indic digits, or whether the text carries U+06DD. Check a live `text_qpc_hafs` string.
- No published side-by-side test exists of Tanzil Uthmani in the QPC Hafs font versus QPC text in Amiri Quran.
