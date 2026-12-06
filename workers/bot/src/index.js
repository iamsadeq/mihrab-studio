// Mihrab bot: the Telegram side of the Quran recitation reel maker.
//
// - First contact: the user picks the bot's language (English / فارسی / العربية), kept per user, /language changes it.
// - Send a recording → job in KV, then a step-by-step setup before anything renders:
//   1. shape: 📱 vertical · 🖥 horizontal · 🎥 original footage (videos) · 📱+🖥 both (over 1:30)
//   2. how much: 🎬 whole recording (vertical only up to 3 min) · ✂️ a part (ayah buttons or typed "20-25")
//      · 🔢 several reels (over 3 min; how many?). Every part starts at the beginning of an ayah.
//   3. sound: 🔈 Original · 🎙 Studio 1 (matched to the Alaa Al-Mizjaji reel) · 🎙 Studio 2
//   4. for Studio 1/2: listen to a sound preview first? (render.yml action "soundpreview", which also finds the ayahs)
//   5. background: 🎞 library (auto) · 📤 send one now · 🌑 plain dark (skipped for original footage)
//   6. render.yml makes the video(s).
// - The preview comes back with buttons: ✅ approve · ❌ reject · 🔁 new background · ✂️ other part.
// - ✅ gives the reel the next free daily slot. Every 15 min the cron hands due reels to publish.yml.
// - Free text goes to an LLM (OpenRouter) that turns it into ONE action. Anything that posts, removes or
//   reschedules asks for a ✅ first. The LLM never writes Quran text.
// - A video with the caption "bg" (or one with no recitation, via its button) joins the background library.
//
// Only the chats listed in ADMIN_CHAT_ID (comma-separated) can use it; each user's questions and previews go to
// their own chat, in their language; the posting queue is shared. GitHub Actions talks back through /internal/*
// with INTERNAL_SECRET. All texts live in i18n.json (shared with the Python jobs).

import STR from "./i18n.json";
import PROFILES_FILE from "./profiles.json";

const MEDIA_KINDS = ["audio", "voice", "video", "video_note", "document"];
const ASK_BOTH_OVER_S = 90;
const MAX_VERTICAL_S = 180;
const DEFAULT_SETTINGS = { style: "A", sound: "studio", post_hour: 18, post_minute: 0, tz_offset_min: 240, tz_label: "Dubai" };
const VIDEO_KINDS = ["video", "video_note", "document"];
const SOUNDS = ["original", "studio", "studio2"];
const LANGS = ["en", "fa", "ar"];
// reciter profiles (profiles.json, shared with the GitHub jobs): each user picks one after the language
const PROFILES = Object.fromEntries(Object.entries(PROFILES_FILE).filter(([k]) => !k.startsWith("_")));
const DEFAULT_PROFILE = "khalid";
const profileOf = (r) => (r && PROFILES[r.profile] ? r.profile : DEFAULT_PROFILE);

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    try {
      if (url.pathname === "/webhook" && request.method === "POST") {
        if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
          return new Response("forbidden", { status: 403 });
        }
        await handleUpdate(await request.json(), env);
        return new Response("ok");
      }
      if (url.pathname.startsWith("/internal/")) {
        if (request.headers.get("X-Internal-Secret") !== env.INTERNAL_SECRET) {
          return new Response("forbidden", { status: 403 });
        }
        return await handleInternal(request, url, env);
      }
      return new Response("Mihrab bot");
    } catch (err) {
      console.error(err && err.stack ? err.stack : err);
      return new Response("error", { status: 500 });
    }
  },

  async scheduled(event, env, ctx) {
    ctx.waitUntil(tick(env));
  },
};

// ───────────────────────────── language ─────────────────────────────

const tr = (lang, key, vars = {}) => {
  const e = STR[key];
  const s = (e && (e[lang] || e.en)) || key;
  return s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] !== undefined ? String(vars[k]) : m));
};
const T = (env, key, vars) => tr(env.LANG || "en", key, vars);
const getLang = async (env, chat) => (chat ? await env.STATE.get(`lang:${chat}`) : null);
const getProfile = async (env, chat) => {
  const p = chat ? await env.STATE.get(`profile:${chat}`) : null;
  return p && PROFILES[p] ? p : null;
};
const reciterName = (env, p) => (PROFILES[p] || PROFILES[DEFAULT_PROFILE]).name[env.LANG || "en"] || PROFILES[p].name.en;
const soundLabel = (env, s) => T(env, `sound_${s}`);
const toAscii = (s) => String(s).replace(/[٠-٩]/g, (d) => "٠١٢٣٤٥٦٧٨٩".indexOf(d)).replace(/[۰-۹]/g, (d) => "۰۱۲۳۴۵۶۷۸۹".indexOf(d));
const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;

function askProfile(env) {
  return say(env, T(env, "profile_ask"), {
    reply_markup: { inline_keyboard: Object.keys(PROFILES).map((p) => [{ text: `🎙 ${reciterName(env, p)}`, callback_data: `prf:${p}` }]) },
  });
}

function askLanguage(env) {
  return say(env, tr("en", "lang_ask"), {
    reply_markup: { inline_keyboard: [LANGS.map((l) => ({ text: tr(l, "lang_name"), callback_data: `lng:${l}` }))] },
  });
}

// ───────────────────────────── Telegram ─────────────────────────────

async function tg(env, method, body) {
  const res = await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!data.ok) console.error(method, data.description);
  return data;
}

const admins = (env) => String(env.ADMIN_CHAT_ID || "").split(/[\s,]+/).filter(Boolean);
const isAdmin = (env, chatId) => admins(env).includes(String(chatId));
// env.CHAT / env.LANG are set per request to the user who wrote or tapped; without them (cron) the first admin is used
const say = (env, text, extra = {}) =>
  tg(env, "sendMessage", { chat_id: env.CHAT || admins(env)[0], text, parse_mode: "HTML", disable_web_page_preview: true, ...extra });
/** The same message to every admin, each in their own language. */
const broadcastT = async (env, key, vars = {}) => {
  for (const id of admins(env)) await say({ ...env, CHAT: id }, tr((await getLang(env, id)) || "en", key, vars));
};

async function handleUpdate(update, env) {
  if (update.callback_query) {
    const cqChat = String(update.callback_query.message?.chat?.id || "");
    return handleButton(update.callback_query, { ...env, CHAT: cqChat, LANG: (await getLang(env, cqChat)) || "en",
      PROFILE: (await getProfile(env, cqChat)) || DEFAULT_PROFILE });
  }
  const msg = update.message;
  if (!msg) return;
  const chatId = String(msg.chat.id);
  env = { ...env, CHAT: chatId, LANG: (await getLang(env, chatId)) || "en", PROFILE: (await getProfile(env, chatId)) || DEFAULT_PROFILE };
  if (!isAdmin(env, msg.chat.id)) {
    await tg(env, "sendMessage", { chat_id: msg.chat.id, text: tr("en", "private") });
    return;
  }
  const text = (msg.text || "").trim();
  if (text.startsWith("/language")) return askLanguage(env);
  if (text.startsWith("/profile")) return askProfile(env);
  if (text.startsWith("/reset")) {                       // pick language and reciter again
    for (const k of ["lang", "profile", "pending_update", "awaiting_range", "awaiting_bg_job"]) await env.STATE.delete(`${k}:${chatId}`);
    await say(env, T(env, "reset_done"));
    return askLanguage({ ...env, LANG: "en" });
  }
  if (!(await getLang(env, chatId))) {                   // first contact: language first, then carry on with the message
    if (!text.startsWith("/")) await putJSON(env, `pending_update:${chatId}`, update);
    return askLanguage(env);
  }
  if (!(await getProfile(env, chatId))) {                // then the reciter profile, then carry on
    if (!text.startsWith("/")) await putJSON(env, `pending_update:${chatId}`, update);
    return askProfile(env);
  }
  if (text.startsWith("/start") || text.startsWith("/help")) return say(env, T(env, "help"));
  if (text.startsWith("/queue")) return showQueue(env);
  if (text.startsWith("/bgs")) return showBackgrounds(env);
  if (text.startsWith("/settings")) return showSettings(env);

  const kind = MEDIA_KINDS.find((k) => msg[k]);
  if (!kind) {
    if (!text) return null;
    const rangeJob = await getJSON(env, `awaiting_range:${chatId}`);
    if (rangeJob && /[0-9٠-٩۰-۹]/.test(text)) return typedRange(env, rangeJob, text);
    if (rangeJob) await env.STATE.delete(`awaiting_range:${chatId}`);
    return chat(env, text);
  }
  const media = msg[kind];
  if (kind === "document" && !/^(audio|video)\//.test(media.mime_type || "")) return say(env, T(env, "not_media"));
  const caption = (msg.caption || "").trim().toLowerCase();
  if (caption === "bg" || caption === "#bg") {
    if (!["video", "document"].includes(kind)) return say(env, T(env, "bg_videos_only"));
    const n = await addBackground(env, { chat_id: msg.chat.id, msg_id: msg.message_id, media, name: media.file_name });
    return say(env, T(env, "bg_added", { n }), { reply_to_message_id: msg.message_id });
  }

  const waiting = await getJSON(env, `awaiting_bg_job:${chatId}`);
  if (waiting && ["video", "document"].includes(kind) && !/^audio\//.test(media.mime_type || "")) {
    const wjob = await getJSON(env, `job:${waiting}`);
    await env.STATE.delete(`awaiting_bg_job:${chatId}`);
    if (wjob && wjob.status === "awaiting_bg_upload") {
      await addBackground(env, { chat_id: msg.chat.id, msg_id: msg.message_id, media, name: media.file_name });
      const bg = ((await getJSON(env, "bgs")) || []).find((b) => b.msg_id === msg.message_id && b.chat_id === msg.chat.id);
      await say(env, T(env, "bg_got"), { reply_to_message_id: msg.message_id });
      return startRender(env, wjob, bg ? bg.id : "auto");
    }
  }

  const id = newId();
  const job = {
    id, chat_id: msg.chat.id, msg_id: msg.message_id, kind, lang: env.LANG, profile: env.PROFILE,
    file_name: media.file_name || `${kind}.${kind === "voice" ? "ogg" : "mp4"}`,
    file_id: media.file_id || null, size: media.file_size || 0, duration: media.duration || null, status: "awaiting_format",
    created: new Date().toISOString(), windows: null, next_window: 0, reels: [],
    is_video: VIDEO_KINDS.includes(kind) && !(kind === "document" && /^audio\//.test(media.mime_type || "")),
  };
  await putJSON(env, `job:${id}`, job);
  await putJSON(env, `last_job:${chatId}`, id);
  await putJSON(env, "last_job", id);
  return askFormat(env, job);
}

// ───────────────────────────── setup steps ─────────────────────────────
// shape → how much (→ ayahs / count) → sound → preview? → background → render

const longerThan = (job, s) => (job.duration ? job.duration > s : job.size > s * 60000);  // ~60 kB/s when unknown

async function askFormat(env, job) {
  const rows = [[{ text: T(env, "fmt_vertical"), callback_data: `fmt:${job.id}:vertical` }],
    [{ text: T(env, "fmt_horizontal"), callback_data: `fmt:${job.id}:horizontal` }]];
  if (job.is_video) rows.unshift([{ text: T(env, "fmt_footage"), callback_data: `fmt:${job.id}:footage` }]);
  if (longerThan(job, ASK_BOTH_OVER_S)) rows.push([{ text: T(env, "fmt_both"), callback_data: `fmt:${job.id}:both` }]);
  const mins = job.duration ? ` (${mmss(job.duration)})` : "";
  return say(env, T(env, job.is_video ? "fmt_q_video" : "fmt_q", { mins }), {
    reply_to_message_id: job.msg_id, reply_markup: { inline_keyboard: rows },
  });
}

async function askScope(env, job) {
  job.status = "awaiting_scope";
  await putJSON(env, `job:${job.id}`, job);
  const over3 = longerThan(job, MAX_VERTICAL_S + 5);
  const vertical = job.format !== "horizontal";
  const rows = [];
  if (!vertical || !over3) rows.push([{ text: T(env, "scope_full"), callback_data: `sc:${job.id}:full` }]);
  rows.push([{ text: T(env, "scope_part"), callback_data: `sc:${job.id}:part` }]);
  if (over3) rows.push([{ text: T(env, "scope_many"), callback_data: `sc:${job.id}:many` }]);
  const mins = job.duration ? ` (${mmss(job.duration)})` : "";
  const text = (job.format === "both" ? T(env, "scope_both_note") + "\n" : "")
    + T(env, over3 ? "scope_q_long" : "scope_q", { mins })
    + (vertical && over3 ? "\n" + T(env, "scope_vertical_limit") : "");
  return say(env, text, { reply_to_message_id: job.msg_id, reply_markup: { inline_keyboard: rows } });
}

async function askCount(env, job) {
  job.status = "awaiting_count";
  await putJSON(env, `job:${job.id}`, job);
  const n = job.windows?.length || 0;
  const opts = (n ? [2, 3, 5, 7, 10].filter((k) => k < n) : [2, 3, 4, 5]);
  const row = opts.map((k) => ({ text: T(env, "count_n", { n: k }), callback_data: `cn:${job.id}:${k}` }));
  const rows = [];
  for (let i = 0; i < row.length; i += 3) rows.push(row.slice(i, i + 3));
  rows.push([{ text: `${T(env, "count_all")}${n ? ` (${n})` : ""}`, callback_data: `cn:${job.id}:0` }]);
  return say(env, n ? T(env, "count_q_known", { n }) : T(env, "count_q"), {
    reply_to_message_id: job.msg_id, reply_markup: { inline_keyboard: rows },
  });
}

/** The ayah picker: the recording's natural parts (each starts at an ayah), plus "type the ayahs". */
async function sendPicker(env, job) {
  const ws = job.windows || [];
  const first = Math.min(...ws.map((w) => w.from)), last = Math.max(...ws.map((w) => w.to));
  // listed in ayah order (the windows themselves are stored best first)
  const rows = ws.map((w, i) => ({ w, i })).sort((x, y) => x.w.from - y.w.from).slice(0, 12).map(({ w, i }) => [{
    text: `${T(env, "pick_ayah_word")} ${w.from}–${w.to} · ${mmss(w.duration)}`, callback_data: `pk:${job.id}:${i}`,
  }]);
  rows.push([{ text: T(env, "pick_type"), callback_data: `pt:${job.id}` }]);
  job.status = "awaiting_range";
  await putJSON(env, `job:${job.id}`, job);
  const surah = job.lang === "en" || !job.surah_ar ? `${job.surah_en || ""} (${job.surah_ar || ""})` : job.surah_ar;
  return say(env, T(env, "pick_q", { surah, s: job.surah, a: first, b: last }), {
    reply_to_message_id: job.msg_id, reply_markup: { inline_keyboard: rows },
  });
}

async function typedRange(env, jobId, text) {
  const job = await getJSON(env, `job:${jobId}`);
  if (!job || !job.windows) {
    await env.STATE.delete(`awaiting_range:${env.CHAT}`);
    return say(env, T(env, "x_send_first"));
  }
  const nums = (toAscii(text).match(/\d+/g) || []).map(Number);
  if (!nums.length) return say(env, T(env, "range_bad"));
  const [a, b] = nums.length > 1 ? [Math.min(nums[0], nums[1]), Math.max(nums[0], nums[1])] : [nums[0], nums[0]];
  const first = Math.min(...job.windows.map((w) => w.from)), last = Math.max(...job.windows.map((w) => w.to));
  if (a < first || b > last) return say(env, T(env, "range_out", { a: first, b: last }));
  await env.STATE.delete(`awaiting_range:${env.CHAT}`);
  job.range = [a, b];
  await putJSON(env, `job:${job.id}`, job);
  await say(env, T(env, "range_ok", { a, b }));
  return askSound(env, job);
}

async function askSound(env, job) {
  job.status = "awaiting_sound";
  await putJSON(env, `job:${job.id}`, job);
  return say(env, T(env, "sound_q"), {
    reply_to_message_id: job.msg_id,
    reply_markup: { inline_keyboard: SOUNDS.map((s) => [{ text: T(env, `sound_${s}_long`), callback_data: `s1:${job.id}:${s}` }]) },
  });
}

async function askPreview(env, job) {
  job.status = "awaiting_preview_choice";
  await putJSON(env, `job:${job.id}`, job);
  return say(env, T(env, "preview_q", { sound: soundLabel(env, job.sound) }), {
    reply_to_message_id: job.msg_id,
    reply_markup: { inline_keyboard: [[
      { text: T(env, "pv_yes"), callback_data: `pv:${job.id}:yes` },
      { text: T(env, "pv_no"), callback_data: `pv:${job.id}:no` },
    ]] },
  });
}

async function askBackground(env, job) {
  if (job.format === "footage") return startRender(env, job, "none");
  job.status = "awaiting_bg_choice";
  await putJSON(env, `job:${job.id}`, job);
  const n = ((await getJSON(env, "bgs")) || []).length;
  return say(env, T(env, "bg_q"), {
    reply_to_message_id: job.msg_id,
    reply_markup: { inline_keyboard: [
      [{ text: T(env, "bg_auto", { n }), callback_data: `bgc:${job.id}:auto` }],
      [{ text: T(env, "bg_upload"), callback_data: `bgc:${job.id}:upload` }],
      [{ text: T(env, "bg_none"), callback_data: `bgc:${job.id}:none` }],
    ] },
  });
}

/** What to ask render.yml for. The horizontal half of "both" is always the whole recording. */
function renderPlan(job) {
  const plan = [];
  const fmt = { vertical: "vertical_full", footage: "footage", horizontal: "long", both: "vertical_full" }[job.format] || "vertical_full";
  if (job.format === "both") plan.push({ action: "new", format: "long" });
  if (job.scope === "part" && job.range) plan.push({ action: "range", format: fmt, from: job.range[0], to: job.range[1] });
  else if (job.scope === "many") {
    plan.push({ action: "batch", format: job.format === "horizontal" ? "long" : job.format === "footage" ? "footage" : "parts", count: job.count || 0 });
  } else plan.push({ action: "new", format: fmt });
  return plan;
}

async function startRender(env, job, bg) {
  const plan = renderPlan(job);
  let ok = true;
  for (const p of plan) ok = (await dispatch(env, "render", { job_id: job.id, sound: job.sound || "studio", bg, ...p })) && ok;
  job.status = "queued";
  job.bg = bg;
  await putJSON(env, `job:${job.id}`, job);
  let eta = T(env, "eta_short");
  if (job.scope === "many") {
    const n = job.count || job.windows?.length || 0;
    eta = n ? T(env, "eta_many", { n, m: n * 5 }) : T(env, "eta_many", { n: "…", m: "…" });
  }
  if (plan.some((p) => p.format === "long")) eta += " " + T(env, "eta_long");
  return say(env, ok ? T(env, "making", { eta }) : T(env, "gh_fail"), { reply_to_message_id: job.msg_id });
}

async function handleButton(cq, env) {
  if (!isAdmin(env, cq.message?.chat?.id)) return;
  const [action, id, extra] = (cq.data || "").split(":");
  const answer = (text) => tg(env, "answerCallbackQuery", { callback_query_id: cq.id, text });
  const setButtons = (rows) => tg(env, "editMessageReplyMarkup", {
    chat_id: cq.message.chat.id, message_id: cq.message.message_id, reply_markup: { inline_keyboard: rows },
  });
  const mark = (label) => setButtons([[{ text: `✓ ${label}`, callback_data: "noop:0" }]]);
  if (action === "noop") return answer("");

  if (action === "lng") {
    if (!LANGS.includes(id)) return answer("");
    await env.STATE.put(`lang:${env.CHAT}`, id);
    env = { ...env, LANG: id };
    await mark(tr(id, "lang_name"));
    await answer("");
    await say(env, T(env, "lang_set"));
    if (!(await getProfile(env, env.CHAT))) return askProfile(env);
    const pending = await getJSON(env, `pending_update:${env.CHAT}`);
    if (pending) {
      await env.STATE.delete(`pending_update:${env.CHAT}`);
      return handleUpdate(pending, env);
    }
    return say(env, T(env, "help"));
  }

  if (action === "prf") {
    if (!PROFILES[id]) return answer("");
    await env.STATE.put(`profile:${env.CHAT}`, id);
    env = { ...env, PROFILE: id };
    await mark(reciterName(env, id));
    await answer("");
    await say(env, T(env, "profile_set", { name: reciterName(env, id) }) + (PROFILES[id].publish ? "" : "\n" + T(env, "q_not_connected")));
    const pending = await getJSON(env, `pending_update:${env.CHAT}`);
    if (pending) {
      await env.STATE.delete(`pending_update:${env.CHAT}`);
      return handleUpdate(pending, env);
    }
    return say(env, T(env, "help"));
  }

  const setupActions = ["fmt", "sc", "cn", "pk", "pt", "s1", "pv", "pvok", "bgc"];
  if (setupActions.includes(action)) {
    const job = await getJSON(env, `job:${id}`);
    if (!job) return answer(T(env, "not_found"));
    if (action === "fmt") {                                 // 1. shape
      job.format = extra;
      await mark(T(env, `fmt_${extra}`));
      await answer("");
      return askScope(env, job);
    }
    if (action === "sc") {                                  // 2. how much
      job.scope = extra;
      await mark(T(env, `scope_${extra}`));
      await answer("");
      if (extra === "full") return askSound(env, job);
      if (extra === "many") return askCount(env, job);
      if (job.windows) return sendPicker(env, job);         // already analysed (e.g. sent again)
      job.status = "analysing";
      await putJSON(env, `job:${id}`, job);
      const ok = await dispatch(env, "render", { job_id: id, action: "analyse", format: "" });
      return say(env, ok ? T(env, "analysing") : T(env, "gh_fail_short"), { reply_to_message_id: job.msg_id });
    }
    if (action === "cn") {                                  // how many reels (0 = all)
      job.count = Number(extra) || 0;
      await mark(job.count ? T(env, "count_n", { n: job.count }) : T(env, "count_all"));
      await answer("");
      return askSound(env, job);
    }
    if (action === "pk") {                                  // a part from the picker
      const w = (job.windows || [])[Number(extra)];
      if (!w) return answer(T(env, "not_found"));
      job.range = [w.from, w.to];
      await mark(T(env, "range_ok", { a: w.from, b: w.to }));
      await answer("");
      return askSound(env, job);
    }
    if (action === "pt") {                                  // "I'll type the ayahs"
      const first = Math.min(...(job.windows || []).map((w) => w.from)), last = Math.max(...(job.windows || []).map((w) => w.to));
      await putJSON(env, `awaiting_range:${env.CHAT}`, id);
      await mark(T(env, "pick_type"));
      await answer("");
      return say(env, T(env, "range_ask", { a: first, b: last }), { reply_to_message_id: job.msg_id });
    }
    if (action === "s1") {                                  // 3. sound (from the question or the preview)
      job.sound = extra;
      await putJSON(env, `job:${id}`, job);
      await mark(soundLabel(env, extra));
      await answer("");
      if (extra === "original") return askBackground(env, job);
      if (["sound_preview", "sound_preview_ready"].includes(job.status)) {   // switched from an audio preview
        const ok = await dispatch(env, "render", { job_id: id, action: "soundpreview", sound: extra, format: "" });
        job.status = "sound_preview";
        await putJSON(env, `job:${id}`, job);
        return say(env, ok ? T(env, "pv_switch", { sound: soundLabel(env, extra) }) : T(env, "gh_fail_short"), { reply_to_message_id: job.msg_id });
      }
      return askPreview(env, job);
    }
    if (action === "pv") {                                  // 4. listen first?
      if (extra === "no") {
        await setButtons([[{ text: T(env, "pv_none"), callback_data: "noop:0" }]]);
        await answer("");
        return askBackground(env, job);
      }
      const ok = await dispatch(env, "render", { job_id: id, action: "soundpreview", sound: job.sound, format: "" });
      job.status = "sound_preview";
      await putJSON(env, `job:${id}`, job);
      await setButtons([[{ text: T(env, "pv_preparing_btn"), callback_data: "noop:0" }]]);
      await say(env, ok ? T(env, "pv_preparing") : T(env, "gh_fail_short"), { reply_to_message_id: job.msg_id });
      return answer("");
    }
    if (action === "pvok") {                                // "use this sound" under the audio preview
      await mark(soundLabel(env, job.sound));
      await answer("");
      return askBackground(env, job);
    }
    if (action === "bgc") {                                 // 5. background
      await mark(T(env, extra === "auto" ? "bg_lbl_auto" : extra === "upload" ? "bg_lbl_upload" : "bg_none"));
      await answer("");
      if (extra === "upload") {
        job.status = "awaiting_bg_upload";
        await putJSON(env, `job:${id}`, job);
        await putJSON(env, `awaiting_bg_job:${env.CHAT}`, id);
        return say(env, T(env, "bg_send_now"), { reply_to_message_id: job.msg_id });
      }
      return startRender(env, job, extra);
    }
  }
  if (action === "addbg") {
    const job = await getJSON(env, `job:${id}`);
    if (!job) return answer(T(env, "not_found"));
    const n = await addBackground(env, { chat_id: job.chat_id, msg_id: job.msg_id, media: { file_name: job.file_name, file_id: job.file_id, file_size: job.size, duration: job.duration } });
    await setButtons([[{ text: T(env, "added_bg_btn", { n }), callback_data: "noop:0" }]]);
    return answer(T(env, "added_bg"));
  }
  if (action === "cf" || action === "cx") {
    const pending = await getJSON(env, `pending:${id}`);
    await env.STATE.delete(`pending:${id}`);
    if (!pending) {
      await setButtons([]);
      return answer(T(env, "expired"));
    }
    if (action === "cx") {
      await setButtons([[{ text: T(env, "cancelled_btn"), callback_data: "noop:0" }]]);
      return answer(T(env, "cancelled"));
    }
    const result = await execute(env, pending.action, pending.args, true);
    await setButtons([[{ text: T(env, "done_btn"), callback_data: "noop:0" }]]);
    await say(env, result);
    return answer(T(env, "done"));
  }

  const reel = await getJSON(env, `reel:${id}`);
  if (!reel) return answer(T(env, "reel_gone"));
  if (action === "ok") {
    if (reel.status === "approved") return answer(T(env, "already_queued"));
    const when = fmtLocal(await approve(env, reel), await settings(env));
    await setButtons([[{ text: T(env, "queued_btn", { when }), callback_data: "noop:0" }, { text: T(env, "undo"), callback_data: `undo:${id}` }]]);
    return answer(T(env, "queued", { when }));
  }
  if (action === "undo") {
    await unqueue(env, reel);
    await setButtons(reviewButtons(env, id, reel.format, reel.sound));
    return answer(T(env, "removed_q"));
  }
  if (action === "no") {
    reel.status = "rejected";
    await putJSON(env, `reel:${id}`, reel);
    await setButtons([[{ text: T(env, "rejected_btn"), callback_data: "noop:0" }]]);
    return answer(T(env, "rejected"));
  }
  if (action === "snd") {
    const ok = await dispatch(env, "render", { job_id: reel.job, action: "newsound", reel_id: id, sound: extra, format: reel.format || "parts" });
    await setButtons([...reviewButtons(env, id, reel.format, reel.sound).slice(0, 1),
      [{ text: T(env, "snd_on_way", { sound: soundLabel(env, extra) }), callback_data: "noop:0" }]]);
    return answer(ok ? T(env, "started_snd") : T(env, "render_fail"));
  }
  if (action === "bg" || action === "nx") {
    const ok = await dispatch(env, "render", { job_id: reel.job, action: action === "bg" ? "newbg" : "other", reel_id: id, format: reel.format || "parts" });
    if (action === "bg") {
      reel.status = "replaced";
      await putJSON(env, `reel:${id}`, reel);
    }
    await setButtons([[{ text: T(env, action === "bg" ? "rerender_bg" : "making_next"), callback_data: "noop:0" }]]);
    return answer(ok ? T(env, "started") : T(env, "render_fail"));
  }
  return answer("");
}

const reviewButtons = (env, id, format, sound = "studio") => {
  const rows = [[{ text: T(env, "approve"), callback_data: `ok:${id}` }, { text: T(env, "reject"), callback_data: `no:${id}` }], []];
  if (format !== "footage") rows[1].push({ text: T(env, "new_bg"), callback_data: `bg:${id}` });
  if ((format || "parts") === "parts") rows[1].push({ text: T(env, "other_part"), callback_data: `nx:${id}` });
  rows.push(["studio", "studio2", "original"].filter((k) => k !== sound).map((k) => ({ text: soundLabel(env, k), callback_data: `snd:${id}:${k}` })));
  return rows.filter((r) => r.length);
};

// ───────────────────────────── queue + schedule ─────────────────────────────

async function settings(env) {
  return { ...DEFAULT_SETTINGS, ...((await getJSON(env, "settings")) || {}) };
}

/** Local wall time ↔ UTC, with a fixed offset (Dubai has no daylight saving). */
const toLocal = (date, s) => new Date(date.getTime() + s.tz_offset_min * 60000);
const fromLocalParts = (y, m, d, hh, mm, s) => new Date(Date.UTC(y, m, d, hh, mm) - s.tz_offset_min * 60000);
const localDay = (date, s) => toLocal(date, s).toISOString().slice(0, 10);
const hhmm = (h, m) => `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;

function fmtLocal(iso, s) {
  const d = toLocal(new Date(iso), s);
  const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  return `${days[d.getUTCDay()]} ${String(d.getUTCDate()).padStart(2, "0")}/${String(d.getUTCMonth() + 1).padStart(2, "0")} ${hhmm(d.getUTCHours(), d.getUTCMinutes())}`;
}

async function queueReels(env) {
  const ids = (await getJSON(env, "queue")) || [];
  const reels = [];
  for (const id of ids) {
    const r = await getJSON(env, `reel:${id}`);
    if (r) reels.push(r);
  }
  return reels.sort((a, b) => (a.scheduled_at || "").localeCompare(b.scheduled_at || ""));
}

async function nextFreeSlot(env, excludeId = null, profile = DEFAULT_PROFILE) {
  const s = await settings(env);
  const taken = new Set((await queueReels(env)).filter((r) => r.id !== excludeId && r.scheduled_at && profileOf(r) === profile)
    .map((r) => localDay(new Date(r.scheduled_at), s)));
  const now = new Date();
  const local = toLocal(now, s);
  for (let i = 0; i < 400; i++) {
    const slot = fromLocalParts(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate() + i, s.post_hour, s.post_minute, s);
    if (slot.getTime() < now.getTime() + 10 * 60000) continue;
    if (!taken.has(localDay(slot, s))) return slot.toISOString();
  }
  return new Date(now.getTime() + 86400000).toISOString();
}

async function approve(env, reel, when = null) {
  const queue = (await getJSON(env, "queue")) || [];
  if (!queue.includes(reel.id)) queue.push(reel.id);
  await putJSON(env, "queue", queue);
  reel.status = "approved";
  reel.approved = reel.approved || new Date().toISOString();
  reel.scheduled_at = when || (await nextFreeSlot(env, reel.id, profileOf(reel)));
  reel.custom_time = !!when;          // chosen by chat: keeps its time when the daily slot moves
  reel.attempts = 0;
  await putJSON(env, `reel:${reel.id}`, reel);
  return reel.scheduled_at;
}

async function unqueue(env, reel) {
  const queue = ((await getJSON(env, "queue")) || []).filter((r) => r !== reel.id);
  await putJSON(env, "queue", queue);
  reel.status = "preview";
  delete reel.scheduled_at;
  await putJSON(env, `reel:${reel.id}`, reel);
}

/** Every 15 minutes: hand due reels to publish.yml; once a day, remind when the queue runs low. */
async function tick(env) {
  const s = await settings(env);
  const now = new Date();
  for (const r of await queueReels(env)) {
    if (r.status === "publishing" && now - new Date(r.publishing_since) > 2 * 3600000) r.status = "approved"; // job died
    const due = ["approved", "partly_posted"].includes(r.status) && r.scheduled_at && new Date(r.scheduled_at) <= now;
    if (!due || !PROFILES[profileOf(r)].publish) continue;      // a reciter with no posting set up keeps his queue
    if ((r.attempts || 0) >= 3) {
      r.status = "failed";
      await putJSON(env, `reel:${r.id}`, r);
      await unqueue(env, { ...r, status: "failed" });
      await notifyProfile(env, profileOf(r), "q_failed3", { title: `${r.surah_en} ${r.surah}:${r.from}–${r.to}` });
      continue;
    }
    r.status = "publishing";
    r.publishing_since = now.toISOString();
    r.attempts = (r.attempts || 0) + 1;
    await putJSON(env, `reel:${r.id}`, r);
    if (!(await dispatch(env, "publish", { reel_id: r.id }))) {
      r.status = "approved";
      await putJSON(env, `reel:${r.id}`, r);
    }
  }
  const local = toLocal(now, s);
  const minutesFromPost = (local.getUTCHours() * 60 + local.getUTCMinutes()) - (s.post_hour * 60 + s.post_minute);
  if (minutesFromPost >= 0 && minutesFromPost < 15) {
    for (const p of Object.keys(PROFILES)) {
      if (!PROFILES[p].publish) continue;
      const left = (await queueReels(env)).filter((r) => r.status === "approved" && profileOf(r) === p).length;
      if (left === 0) await notifyProfile(env, p, "q_empty");
      else if (left <= 3) await notifyProfile(env, p, "q_low", { n: left });
    }
  }
}

/** A message to the users whose profile is this reciter, each in their own language. */
async function notifyProfile(env, profile, key, vars = {}) {
  for (const id of admins(env)) {
    if (((await getProfile(env, id)) || DEFAULT_PROFILE) !== profile) continue;
    await say({ ...env, CHAT: id }, tr((await getLang(env, id)) || "en", key, vars));
  }
}

async function showQueue(env) {
  const s = await settings(env);
  const reels = (await queueReels(env)).filter((r) => profileOf(r) === env.PROFILE);
  const note = PROFILES[env.PROFILE].publish ? "" : "\n" + T(env, "q_not_connected");
  if (!reels.length) return say(env, T(env, "q_empty") + note);
  const lines = reels.map((r, i) => `${i + 1}. ${r.scheduled_at ? fmtLocal(r.scheduled_at, s) : "?"} · ${r.format === "long" ? "🖥" : "📱"} Surah ${r.surah_en} ${r.surah}:${r.from}–${r.to}${r.status !== "approved" ? ` (${r.status})` : ""}`);
  return say(env, `${T(env, "q_title", { tz: s.tz_label })} · ${reciterName(env, env.PROFILE)}\n${lines.join("\n")}${note}`);
}

async function showBackgrounds(env) {
  const bgs = (await getJSON(env, "bgs")) || [];
  return say(env, T(env, "bgs_info", { n: bgs.length }));
}

async function showSettings(env) {
  const s = await settings(env);
  return say(env, T(env, "settings", {
    time: hhmm(s.post_hour, s.post_minute), tz: s.tz_label, style: T(env, `style_${s.style}`),
    sound: soundLabel(env, s.sound), lang: T(env, "lang_name"), reciter: reciterName(env, env.PROFILE),
    chat: env.OPENROUTER_API_KEY ? T(env, "on") : T(env, "off_no_key"),
  }));
}

async function addBackground(env, { chat_id, msg_id, media, name }) {
  const bgs = (await getJSON(env, "bgs")) || [];
  if (!bgs.some((b) => b.chat_id === chat_id && b.msg_id === msg_id)) {
    bgs.push({ id: newId(), chat_id, msg_id, name: name || media.file_name || "clip", file_id: media.file_id || null, size: media.file_size || 0, duration: media.duration || null, uses: 0, last_used: null, added: new Date().toISOString() });
    await putJSON(env, "bgs", bgs);
  }
  return bgs.length;
}

// ───────────────────────────── LLM chat ─────────────────────────────

const TOOLS = [
  fn("edit_caption", "Replace a caption of a reel. Write the full new text. Never write Quran verses or their translation; keep the surah/ayah line and credits from the old caption unless asked.", {
    reel_id: { type: "string" }, field: { type: "string", enum: ["ig_caption", "yt_title", "yt_description"] }, text: { type: "string" },
  }, ["reel_id", "field", "text"]),
  fn("schedule_reel", "Post an approved (or preview) reel at a specific local date and time.", {
    reel_id: { type: "string" }, local_datetime: { type: "string", description: "YYYY-MM-DD HH:MM in the user's local time" },
  }, ["reel_id", "local_datetime"]),
  fn("post_now", "Post a reel right away.", { reel_id: { type: "string" } }, ["reel_id"]),
  fn("unqueue", "Remove a reel from the posting queue.", { reel_id: { type: "string" } }, ["reel_id"]),
  fn("set_post_time", "Change the daily posting time (local).", { hour: { type: "integer" }, minute: { type: "integer" } }, ["hour", "minute"]),
  fn("render_range", "Make a new video from specific ayahs of an analysed recording.", {
    job_id: { type: "string" }, from: { type: "integer" }, to: { type: "integer" },
    format: { type: "string", enum: ["parts", "vertical_full", "long"], description: "vertical_full = one vertical reel; long = horizontal YouTube video" },
  }, ["from", "to"]),
  fn("render_next_part", "Make the next 30–60 s part of a recording.", { job_id: { type: "string" } }, []),
  fn("set_style", "Subtitles: A = English only, C = English + Arabic tafsir.", { style: { type: "string", enum: ["A", "C"] } }, ["style"]),
  fn("set_sound", "Default sound for new videos: studio = matched to the Alaa Al-Mizjaji reel (long hall, warm), studio2 = clean + hall, original = untouched.", { sound: { type: "string", enum: ["studio", "studio2", "original"] } }, ["sound"]),
  fn("reply", "Answer a question or explain something. Use for anything that is not one of the actions.", { text: { type: "string" } }, ["text"]),
];
const CONFIRM = new Set(["schedule_reel", "post_now", "unqueue", "set_post_time"]);
// free models only (user's call, 4 Dec 2026), last = OpenRouter's free router; OpenRouter falls through "models" when one is retired or down (gemini-2.5-flash, 3 Dec 2026)
const LLM_MODELS = ["google/gemma-4-31b-it:free", "nvidia/nemotron-3-ultra-550b-a55b:free", "openrouter/free"];
const llmModels = (env) => {
  const first = env.OPENROUTER_MODEL || LLM_MODELS[0];
  return { model: first, models: [first, ...LLM_MODELS.filter((m) => m !== first)].slice(0, 3) };
};

function fn(name, description, properties, required) {
  return { type: "function", function: { name, description, parameters: { type: "object", properties, required } } };
}

async function chat(env, text) {
  if (!env.OPENROUTER_API_KEY) return say(env, T(env, "chat_off"));
  const s = await settings(env);
  const history = (await getJSON(env, `chat_v2:${env.CHAT}`)) || [];
  const context = await chatContext(env, s);
  const language = { en: "English", fa: "Persian (Farsi)", ar: "Arabic" }[env.LANG] || "English";
  const messages = [
    { role: "system", content: SYSTEM_PROMPT + `\n- Always write your replies in ${language}, whatever language the admin writes in.`
      + "\n\nCURRENT STATE (JSON):\n" + JSON.stringify(context) },
    ...history.slice(-6),
    { role: "user", content: text },
  ];
  let call;
  try {
    const res = await fetch("https://openrouter.ai/api/v1/chat/completions", {
      method: "POST",
      headers: { authorization: `Bearer ${env.OPENROUTER_API_KEY}`, "content-type": "application/json" },
      body: JSON.stringify({ ...llmModels(env), messages, tools: TOOLS, tool_choice: "auto", temperature: 0.2, max_tokens: 800 }),
    });
    const raw = await res.text();
    let data;
    try { data = JSON.parse(raw); } catch { data = { error: { message: raw.slice(0, 300) } }; }
    if (!res.ok || data.error) {
      const why = data.error?.metadata?.raw || data.error?.message || `HTTP ${res.status}`;
      console.error("llm error", res.status, raw.slice(0, 1000));
      return say(env, T(env, "llm_error", { status: res.status, why: escapeHtml(String(why).slice(0, 400)) }));
    }
    const m = data.choices?.[0]?.message;
    const tc = m?.tool_calls?.[0];
    if (!tc && !m?.content) {
      console.error("llm empty", raw.slice(0, 1000));
      return say(env, T(env, "llm_empty"));
    }
    const args = tc ? (typeof tc.function.arguments === "string" ? JSON.parse(tc.function.arguments || "{}") : tc.function.arguments || {}) : null;
    if (tc) call = { name: tc.function.name, args };
    else {
      const wrapped = /^\s*\[(\w+)\]\s*(\{[\s\S]*\})\s*$/.exec(m.content);
      let parsed = null;
      if (wrapped) { try { parsed = { name: wrapped[1], args: JSON.parse(wrapped[2]) }; } catch { parsed = null; } }
      call = parsed && TOOLS.some((t) => t.function.name === parsed.name) ? parsed : { name: "reply", args: { text: m.content } };
    }
  } catch (e) {
    console.error("llm", e);
    return say(env, T(env, "llm_down"));
  }
  const memo = call.name === "reply" ? String(call.args.text || "").slice(0, 400)
    : `(I used the ${call.name.replace(/_/g, " ")} action${call.args.reel_id ? ` on reel ${call.args.reel_id}` : ""}.)`;
  await putJSON(env, `chat_v2:${env.CHAT}`, [...history, { role: "user", content: text }, { role: "assistant", content: memo }].slice(-10));

  if (CONFIRM.has(call.name)) {
    const pid = newId();
    await putJSON(env, `pending:${pid}`, { action: call.name, args: call.args, created: new Date().toISOString() });
    return say(env, `${await describe(env, call.name, call.args, s)}\n${T(env, "confirm")}`, {
      reply_markup: { inline_keyboard: [[{ text: T(env, "yes"), callback_data: `cf:${pid}` }, { text: T(env, "no"), callback_data: `cx:${pid}` }]] },
    });
  }
  return say(env, await execute(env, call.name, call.args, false));
}

async function chatContext(env, s) {
  const now = new Date();
  const queue = (await queueReels(env)).filter((r) => profileOf(r) === env.PROFILE).map((r) => ({ id: r.id, surah: `${r.surah_en} ${r.surah}:${r.from}-${r.to}`, format: r.format, status: r.status, posts_at_local: r.scheduled_at ? fmtLocal(r.scheduled_at, s) : null }));
  const recentIds = (await getJSON(env, "recent_reels")) || [];
  const recent = [];
  for (const id of recentIds.slice(-5)) {
    const r = await getJSON(env, `reel:${id}`);
    if (r) recent.push({ id: r.id, surah: `${r.surah_en} ${r.surah}:${r.from}-${r.to}`, format: r.format, status: r.status, ig_caption: (r.ig_caption || "").slice(0, 600), yt_title: r.yt_title });
  }
  const lastJobId = (await getJSON(env, `last_job:${env.CHAT}`)) || (await getJSON(env, "last_job"));
  const job = lastJobId ? await getJSON(env, `job:${lastJobId}`) : null;
  return {
    reciter: PROFILES[env.PROFILE].reciter_en, posting_connected: PROFILES[env.PROFILE].publish,
    now_local: fmtLocal(now.toISOString(), s), today_local: localDay(now, s), timezone: s.tz_label,
    daily_post_time: hhmm(s.post_hour, s.post_minute), subtitle_style: s.style,
    queue, recent_reels: recent,
    last_recording: job ? { job_id: job.id, surah: job.surah, ayahs: job.ayahs, parts: job.windows?.length || 0, next_part: job.next_window, status: job.status } : null,
  };
}

async function describe(env, name, a, s) {
  const r = a.reel_id ? await getJSON(env, `reel:${a.reel_id}`) : null;
  const label = r ? `Surah ${r.surah_en} ${r.surah}:${r.from}–${r.to}` : a.reel_id;
  if (name === "schedule_reel") return T(env, "d_schedule", { label, when: a.local_datetime, tz: s.tz_label });
  if (name === "post_now") return T(env, "d_post_now", { label });
  if (name === "unqueue") return T(env, "d_unqueue", { label });
  if (name === "set_post_time") return T(env, "d_post_time", { time: hhmm(a.hour, a.minute), tz: s.tz_label });
  return name;
}

/** Run one action. Actions in CONFIRM only run with confirmed=true (from the ✅ button). */
async function execute(env, name, a, confirmed) {
  const s = await settings(env);
  if (CONFIRM.has(name) && !confirmed) return T(env, "x_needs_confirm");
  const reel = a.reel_id ? await getJSON(env, `reel:${a.reel_id}`) : null;
  const needReel = ["edit_caption", "schedule_reel", "post_now", "unqueue"].includes(name);
  if (needReel && !reel) return T(env, "x_no_reel");
  const label = reel ? `Surah ${reel.surah_en} ${reel.surah}:${reel.from}–${reel.to}` : "";

  switch (name) {
    case "edit_caption": {
      if (/[﴿﴾]/.test(a.text) || (a.text.match(/[ً-ْٰۖ-ࣰۭ-ࣲ]/g) || []).length > 12) return T(env, "x_quran_caption");
      const limit = { ig_caption: 2200, yt_title: 100, yt_description: 5000 }[a.field];
      reel[a.field] = a.text.slice(0, limit);
      await putJSON(env, `reel:${reel.id}`, reel);
      return T(env, "x_caption_done", { field: a.field.replace("_", " "), label, text: escapeHtml(reel[a.field]) });
    }
    case "schedule_reel": {
      const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2}):(\d{2})/.exec(toAscii(a.local_datetime || ""));
      if (!m) return T(env, "x_bad_date");
      const when = fromLocalParts(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], s);
      if (when.getTime() < Date.now() - 60000) return T(env, "x_past");
      await approve(env, reel, when.toISOString());
      return T(env, "x_scheduled", { label, when: fmtLocal(when.toISOString(), s), tz: s.tz_label });
    }
    case "post_now": {
      if (!PROFILES[profileOf(reel)].publish) return T(env, "q_not_connected");
      await approve(env, reel, new Date().toISOString());
      reel.status = "publishing";
      reel.publishing_since = new Date().toISOString();
      reel.attempts = 1;
      await putJSON(env, `reel:${reel.id}`, reel);
      const ok = await dispatch(env, "publish", { reel_id: reel.id });
      return ok ? T(env, "x_posting", { label }) : T(env, "x_post_fail");
    }
    case "unqueue":
      await unqueue(env, reel);
      return T(env, "x_unqueued", { label });
    case "set_post_time": {
      const hour = Math.max(0, Math.min(23, a.hour | 0)), minute = Math.max(0, Math.min(59, a.minute | 0));
      await putJSON(env, "settings", { ...s, post_hour: hour, post_minute: minute });
      for (const r of await queueReels(env)) {           // move future daily slots to the new time
        if (r.status !== "approved" || r.custom_time) continue;
        r.scheduled_at = null;
        await putJSON(env, `reel:${r.id}`, r);
      }
      for (const r of await queueReels(env)) {
        if (r.status === "approved" && !r.scheduled_at) await approve(env, r);
      }
      return T(env, "x_post_time", { time: hhmm(hour, minute), tz: s.tz_label });
    }
    case "render_range": {
      const jobId = a.job_id || ((await getJSON(env, `last_job:${env.CHAT}`)) || (await getJSON(env, "last_job")));
      const job = jobId ? await getJSON(env, `job:${jobId}`) : null;
      if (!job || !job.windows) return T(env, "x_send_first");
      const ok = await dispatch(env, "render", { job_id: job.id, action: "range", from: a.from, to: a.to, format: a.format || "vertical_full" });
      return ok ? T(env, "x_making_range", { a: a.from, b: a.to }) : T(env, "render_fail");
    }
    case "render_next_part": {
      const jobId = a.job_id || ((await getJSON(env, `last_job:${env.CHAT}`)) || (await getJSON(env, "last_job")));
      const job = jobId ? await getJSON(env, `job:${jobId}`) : null;
      if (!job || !job.windows) return T(env, "x_send_first");
      const ok = await dispatch(env, "render", { job_id: job.id, action: "other", format: "parts" });
      return ok ? T(env, "x_making_next") : T(env, "render_fail");
    }
    case "set_sound":
      await putJSON(env, "settings", { ...s, sound: a.sound });
      return T(env, "x_sound", { sound: soundLabel(env, a.sound) });
    case "set_style":
      await putJSON(env, "settings", { ...s, style: a.style });
      return T(env, "x_style", { style: T(env, `style_${a.style}`) });
    case "reply":
      return escapeHtml(a.text || "");
  }
  return T(env, "x_cant");
}

const SYSTEM_PROMPT = `You are the assistant inside "Mihrab", a private Telegram bot that turns Quran recitations into
Reels/Shorts and YouTube videos for its admins. Pick exactly ONE tool for the admin's message.
- Use reel ids and job ids from CURRENT STATE only. "this one"/"the last one" = the newest item in recent_reels.
- Dates: convert words like "tomorrow 21:00" into YYYY-MM-DD HH:MM using today_local.
- Captions: never write Quran verses, their translation, or hadith yourself. Keep the verified lines and credits.
- If something is unclear, use reply to ask one short question.`;

// ───────────────────────────── internal API (GitHub Actions) ─────────────────────────────

async function handleInternal(request, url, env) {
  const [, , kind, id] = url.pathname.split("/"); // /internal/<kind>/<id>
  const method = request.method;
  const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });

  if (kind === "job" || kind === "reel" || kind === "result") {
    const key = `${kind}:${id}`;
    if (method === "GET") {
      const v = await getJSON(env, key);
      return v ? json(v) : json({ error: "not found" }, 404);
    }
    if (method === "PUT" || method === "PATCH") {
      const body = await request.json();
      const next = method === "PUT" ? body : { ...((await getJSON(env, key)) || {}), ...body };
      await putJSON(env, key, next);
      if (kind === "reel" && method === "PUT") {
        const recent = ((await getJSON(env, "recent_reels")) || []).filter((r) => r !== id);
        await putJSON(env, "recent_reels", [...recent, id].slice(-20));
      }
      return json(next);
    }
  }
  if (kind === "lang" && method === "GET") return json({ lang: (await getLang(env, id)) || "en" });
  if (kind === "picker" && method === "POST") {      // analysed for "a part": show the ayah picker in the user's chat
    const job = await getJSON(env, `job:${id}`);
    if (!job || !job.windows) return json({ error: "not analysed" }, 409);
    const chatEnv = { ...env, CHAT: String(job.chat_id), LANG: job.lang || (await getLang(env, job.chat_id)) || "en" };
    await sendPicker(chatEnv, job);
    return json({ ok: true });
  }
  if (kind === "settings") {
    if (method === "GET") return json(await settings(env));
    if (method === "PATCH") {
      const next = { ...(await settings(env)), ...(await request.json()) };
      await putJSON(env, "settings", next);
      return json(next);
    }
  }
  if (kind === "last_job" && method === "GET") return json({ id: await getJSON(env, "last_job") });
  if (kind === "bgs" && method === "GET") return json((await getJSON(env, "bgs")) || []);
  if (kind === "bgs" && method === "PATCH") {
    const body = await request.json();
    let bgs = (await getJSON(env, "bgs")) || [];
    bgs = body.remove ? bgs.filter((b) => b.id !== body.id) : bgs.map((b) => (b.id === body.id ? { ...b, ...body } : b));
    await putJSON(env, "bgs", bgs);
    return json({ ok: true, count: bgs.length });
  }
  if (kind === "queue" && method === "GET") return json((await getJSON(env, "queue")) || []);
  if (kind === "queue" && method === "DELETE") {
    const queue = ((await getJSON(env, "queue")) || []).filter((r) => r !== id);
    await putJSON(env, "queue", queue);
    return json({ ok: true, queue });
  }
  if (kind === "ig_token") {                          // the refreshed Instagram token lives here, not in GitHub
    if (method === "GET") return json((await getJSON(env, "ig_token")) || {});
    if (method === "PUT") {
      await putJSON(env, "ig_token", await request.json());
      return json({ ok: true });
    }
  }
  if (kind === "act" && method === "POST") {          // run one chat action directly (tests / admin tools)
    const body = await request.json();
    return json({ result: await execute(env, body.action, body.args || {}, !!body.confirmed) });
  }
  if (kind === "tick" && method === "POST") {
    await tick(env);
    return json({ ok: true });
  }
  return json({ error: "unknown" }, 404);
}

// ───────────────────────────── helpers ─────────────────────────────

async function dispatch(env, eventType, payload) {
  const res = await fetch(`https://api.github.com/repos/${env.GH_REPO}/dispatches`, {
    method: "POST",
    headers: { authorization: `Bearer ${env.GH_TOKEN}`, accept: "application/vnd.github+json", "user-agent": "mihrab-bot", "content-type": "application/json" },
    body: JSON.stringify({ event_type: eventType, client_payload: payload }),
  });
  if (res.status !== 204) console.error("dispatch", res.status, await res.text());
  return res.status === 204;
}

const getJSON = async (env, key) => {
  const v = await env.STATE.get(key);
  return v ? JSON.parse(v) : null;
};
const putJSON = (env, key, value) => env.STATE.put(key, JSON.stringify(value));
const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
const escapeHtml = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
