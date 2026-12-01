// Mihrab bot: the Telegram side of the Quran recitation reel maker.
//
// - Send a recording → job in KV, then a step-by-step setup before anything renders:
//   1. format (only for videos or recordings over 90 s): 🎥 original footage · 📱 parts · 🎬 one vertical · 🖥 horizontal · both
//   2. sound: 🔈 Original · 🎙 Studio 1 (matched to the Alaa Al-Mizjaji reel) · 🎙 Studio 2
//   3. for Studio 1/2: listen to a sound preview first? (render.yml action "soundpreview", which also finds the ayahs)
//   4. background: 🎞 library (auto) · 📤 send one now · 🌑 plain dark (skipped for original footage)
//   5. render.yml makes the video.
// - The preview comes back with buttons: ✅ approve · ❌ reject · 🔁 new background · ✂️ other part.
// - ✅ gives the reel the next free daily slot. Every 15 min the cron hands due reels to publish.yml.
// - Free text goes to an LLM (OpenRouter) that turns it into ONE action. Anything that posts, removes or
//   reschedules asks for a ✅ first. The LLM never writes Quran text.
// - A video with the caption "bg" (or one with no recitation, via its button) joins the background library.
//
// Only the chats listed in ADMIN_CHAT_ID (comma-separated) can use it; each user's questions and previews go to
// their own chat, the posting queue is shared. GitHub Actions talks back through /internal/* with INTERNAL_SECRET.

const MEDIA_KINDS = ["audio", "voice", "video", "video_note", "document"];
const ASK_FORMAT_OVER_S = 90;
const MAX_VERTICAL_S = 180;
const DEFAULT_SETTINGS = { style: "A", sound: "studio", post_hour: 18, post_minute: 0, tz_offset_min: 240, tz_label: "Dubai" };
const VIDEO_KINDS = ["video", "video_note", "document"];
const SOUND_LABELS = { studio: "🎙 Studio 1", studio2: "🎙 Studio 2", original: "🔈 Original" };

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
// env.CHAT is set per request to the user who wrote or tapped; without it (cron) the first admin is used
const say = (env, text, extra = {}) =>
  tg(env, "sendMessage", { chat_id: env.CHAT || admins(env)[0], text, parse_mode: "HTML", disable_web_page_preview: true, ...extra });
const broadcast = async (env, text, extra = {}) => {
  for (const id of admins(env)) await say(env, text, { ...extra, chat_id: id });
};

async function handleUpdate(update, env) {
  if (update.callback_query) return handleButton(update.callback_query, { ...env, CHAT: String(update.callback_query.message?.chat?.id || "") });
  const msg = update.message;
  if (!msg) return;
  env = { ...env, CHAT: String(msg.chat.id) };
  if (!isAdmin(env, msg.chat.id)) {
    await tg(env, "sendMessage", { chat_id: msg.chat.id, text: "This is a private bot." });
    return;
  }
  const text = (msg.text || "").trim();
  if (text.startsWith("/start") || text.startsWith("/help")) return say(env, HELP);
  if (text.startsWith("/queue")) return showQueue(env);
  if (text.startsWith("/bgs")) return showBackgrounds(env);
  if (text.startsWith("/settings")) return showSettings(env);

  const kind = MEDIA_KINDS.find((k) => msg[k]);
  if (!kind) return text ? chat(env, text) : null;
  const media = msg[kind];
  if (kind === "document" && !/^(audio|video)\//.test(media.mime_type || "")) {
    return say(env, "That file is not audio or video.");
  }
  const caption = (msg.caption || "").trim().toLowerCase();
  if (caption === "bg" || caption === "#bg") {
    if (!["video", "document"].includes(kind)) return say(env, "Backgrounds must be videos.");
    const n = await addBackground(env, { chat_id: msg.chat.id, msg_id: msg.message_id, media, name: media.file_name });
    return say(env, `🎞 Added to the background library (${n} clips).`, { reply_to_message_id: msg.message_id });
  }

  const waiting = await getJSON(env, `awaiting_bg_job:${env.CHAT}`);
  if (waiting && ["video", "document"].includes(kind) && !/^audio\//.test(media.mime_type || "")) {
    const wjob = await getJSON(env, `job:${waiting}`);
    await env.STATE.delete(`awaiting_bg_job:${env.CHAT}`);
    if (wjob && wjob.status === "awaiting_bg_upload") {
      await addBackground(env, { chat_id: msg.chat.id, msg_id: msg.message_id, media, name: media.file_name });
      const bg = ((await getJSON(env, "bgs")) || []).find((b) => b.msg_id === msg.message_id && b.chat_id === msg.chat.id);
      await say(env, "🎞 Got it: this clip is the background (and it's saved in the library).", { reply_to_message_id: msg.message_id });
      return startRender(env, wjob, bg ? bg.id : "auto");
    }
  }

  const id = newId();
  const duration = media.duration || null;
  const job = {
    id, chat_id: msg.chat.id, msg_id: msg.message_id, kind,
    file_name: media.file_name || `${kind}.${kind === "voice" ? "ogg" : "mp4"}`,
    size: media.file_size || 0, duration, status: "queued", created: new Date().toISOString(),
    windows: null, next_window: 0, reels: [],
  };
  const long = duration ? duration > ASK_FORMAT_OVER_S : job.size > 6e6;
  const isVideo = VIDEO_KINDS.includes(kind) && !(kind === "document" && /^audio\//.test(media.mime_type || ""));
  if (long || isVideo) {
    job.status = "awaiting_format";
    await putJSON(env, `job:${id}`, job);
    await putJSON(env, `last_job:${env.CHAT}`, id);
    await putJSON(env, "last_job", id);
    const rows = [];
    if (isVideo) rows.push([{ text: "🎥 Original footage + text", callback_data: `fmt:${id}:footage` }]);
    if (long) rows.push([{ text: "📱 Reels / Shorts (best parts)", callback_data: `fmt:${id}:parts` }]);
    if (!duration || duration <= MAX_VERTICAL_S + 5) rows.push([{ text: "🎬 One vertical video (background clip)", callback_data: `fmt:${id}:vertical_full` }]);
    if (long) {
      rows.push([{ text: "🖥 Horizontal video (YouTube)", callback_data: `fmt:${id}:long` }]);
      rows.push([{ text: "📱 + 🖥 Both", callback_data: `fmt:${id}:both` }]);
    }
    const mins = duration ? ` (${Math.floor(duration / 60)}:${String(duration % 60).padStart(2, "0")})` : "";
    const why = long ? `This recording is longer than 1:30${mins}.` : `This is a video${mins}.`;
    return say(env, `${why} What should I make?`, {
      reply_to_message_id: msg.message_id, reply_markup: { inline_keyboard: rows },
    });
  }
  await putJSON(env, `job:${id}`, job);
  await putJSON(env, `last_job:${env.CHAT}`, id);
    await putJSON(env, "last_job", id);
  job.format = "vertical_full";
  await putJSON(env, `job:${id}`, job);
  return askSound(env, job);
}

// ───────────────────────────── setup steps: sound → preview? → background → render ─────────────────────────────

async function askSound(env, job) {
  job.status = "awaiting_sound";
  await putJSON(env, `job:${job.id}`, job);
  return say(env, "🎙 What should I do with the sound?", {
    reply_to_message_id: job.msg_id,
    reply_markup: { inline_keyboard: [
      [{ text: "🔈 Original (untouched)", callback_data: `s1:${job.id}:original` }],
      [{ text: "🎙 Studio 1 (Mizjaji-style hall)", callback_data: `s1:${job.id}:studio` }],
      [{ text: "🎙 Studio 2 (clean + hall)", callback_data: `s1:${job.id}:studio2` }],
    ] },
  });
}

async function askPreview(env, job) {
  job.status = "awaiting_preview_choice";
  await putJSON(env, `job:${job.id}`, job);
  return say(env, `🎧 ${SOUND_LABELS[job.sound]} chosen. Listen to a short sound preview first?`, {
    reply_to_message_id: job.msg_id,
    reply_markup: { inline_keyboard: [[
      { text: "🎧 Yes, let me listen", callback_data: `pv:${job.id}:yes` },
      { text: "⏭ No, continue", callback_data: `pv:${job.id}:no` },
    ]] },
  });
}

async function askBackground(env, job) {
  if (job.format === "footage") return startRender(env, job, "none");
  job.status = "awaiting_bg_choice";
  await putJSON(env, `job:${job.id}`, job);
  const n = ((await getJSON(env, "bgs")) || []).length;
  return say(env, "🎞 Which background?", {
    reply_to_message_id: job.msg_id,
    reply_markup: { inline_keyboard: [
      [{ text: `🎞 From the library, auto (${n} clips)`, callback_data: `bgc:${job.id}:auto` }],
      [{ text: "📤 I'll send a background video now", callback_data: `bgc:${job.id}:upload` }],
      [{ text: "🌑 Plain dark", callback_data: `bgc:${job.id}:none` }],
    ] },
  });
}

async function startRender(env, job, bg) {
  const formats = job.format === "both" ? ["parts", "long"] : [job.format || "vertical_full"];
  let ok = true;
  for (const f of formats) ok = (await dispatch(env, "render", { job_id: job.id, action: "new", format: f, sound: job.sound || "studio", bg })) && ok;
  job.status = "queued";
  job.bg = bg;
  await putJSON(env, `job:${job.id}`, job);
  const eta = formats.includes("long") ? "The horizontal video takes longer: roughly half its length, plus a few minutes." : "About 3–6 minutes.";
  return say(env, ok ? `⏳ Making it now. ${eta}` : "⚠️ Could not start the render on GitHub. Check GH_TOKEN and GH_REPO.",
    { reply_to_message_id: job.msg_id });
}

async function handleButton(cq, env) {
  if (!isAdmin(env, cq.message?.chat?.id)) return;
  const [action, id, extra] = (cq.data || "").split(":");
  const answer = (text) => tg(env, "answerCallbackQuery", { callback_query_id: cq.id, text });
  const setButtons = (rows) => tg(env, "editMessageReplyMarkup", {
    chat_id: cq.message.chat.id, message_id: cq.message.message_id, reply_markup: { inline_keyboard: rows },
  });
  if (action === "noop") return answer("");

  if (action === "fmt") {
    const job = await getJSON(env, `job:${id}`);
    if (!job) return answer("Not found");
    job.format = extra;
    await putJSON(env, `job:${id}`, job);
    const label = { parts: "📱 Reels / Shorts", vertical_full: "🎬 One vertical video", long: "🖥 Horizontal video", both: "📱 + 🖥 Both", footage: "🎥 Original footage" }[extra];
    await setButtons([[{ text: `✓ ${label}`, callback_data: "noop:0" }]]);
    await answer(label);
    return askSound(env, job);
  }
  if (action === "s1" || action === "pv" || action === "pvok" || action === "bgc") {
    const job = await getJSON(env, `job:${id}`);
    if (!job) return answer("Not found");
    if (action === "s1") {                                  // sound chosen (from the question or the preview)
      job.sound = extra;
      await putJSON(env, `job:${id}`, job);
      await setButtons([[{ text: `✓ ${SOUND_LABELS[extra]}`, callback_data: "noop:0" }]]);
      await answer(SOUND_LABELS[extra]);
      if (extra === "original") return askBackground(env, job);
      if (["sound_preview", "sound_preview_ready"].includes(job.status)) {   // switched from an audio preview
        const ok = await dispatch(env, "render", { job_id: id, action: "soundpreview", sound: extra, format: job.format });
        job.status = "sound_preview";
        await putJSON(env, `job:${id}`, job);
        return say(env, ok ? `⏳ Preparing the ${SOUND_LABELS[extra]} preview…` : "⚠️ Could not start it on GitHub.", { reply_to_message_id: job.msg_id });
      }
      return askPreview(env, job);
    }
    if (action === "pv") {
      if (extra === "no") {
        await setButtons([[{ text: "⏭ No preview", callback_data: "noop:0" }]]);
        await answer("");
        return askBackground(env, job);
      }
      const ok = await dispatch(env, "render", { job_id: id, action: "soundpreview", sound: job.sound, format: job.format });
      job.status = "sound_preview";
      await putJSON(env, `job:${id}`, job);
      await setButtons([[{ text: "🎧 Preparing the preview…", callback_data: "noop:0" }]]);
      await say(env, ok ? "⏳ Preparing the sound preview (about 1–3 minutes). I'm also finding the surah and ayahs meanwhile."
        : "⚠️ Could not start it on GitHub.", { reply_to_message_id: job.msg_id });
      return answer("");
    }
    if (action === "pvok") {                                // "use this sound" under the audio preview
      await setButtons([[{ text: `✓ ${SOUND_LABELS[job.sound]}`, callback_data: "noop:0" }]]);
      await answer("");
      return askBackground(env, job);
    }
    if (action === "bgc") {
      const labels = { auto: "🎞 Library", upload: "📤 Sending one", none: "🌑 Plain dark" };
      await setButtons([[{ text: `✓ ${labels[extra]}`, callback_data: "noop:0" }]]);
      await answer("");
      if (extra === "upload") {
        job.status = "awaiting_bg_upload";
        await putJSON(env, `job:${id}`, job);
        await putJSON(env, `awaiting_bg_job:${env.CHAT}`, id);
        return say(env, "📤 Send the background video now (any length; I'll crop it to fit).", { reply_to_message_id: job.msg_id });
      }
      return startRender(env, job, extra);
    }
  }
  if (action === "addbg") {
    const job = await getJSON(env, `job:${id}`);
    if (!job) return answer("Not found");
    const n = await addBackground(env, { chat_id: job.chat_id, msg_id: job.msg_id, media: { file_name: job.file_name, file_size: job.size, duration: job.duration } });
    await setButtons([[{ text: `🎞 Added (${n} clips)`, callback_data: "noop:0" }]]);
    return answer("Added to backgrounds");
  }
  if (action === "cf" || action === "cx") {
    const pending = await getJSON(env, `pending:${id}`);
    await env.STATE.delete(`pending:${id}`);
    if (!pending) {
      await setButtons([]);
      return answer("This request has expired");
    }
    if (action === "cx") {
      await setButtons([[{ text: "✖️ Cancelled", callback_data: "noop:0" }]]);
      return answer("Cancelled");
    }
    const result = await execute(env, pending.action, pending.args, true);
    await setButtons([[{ text: "✅ Done", callback_data: "noop:0" }]]);
    await say(env, result);
    return answer("Done");
  }

  const reel = await getJSON(env, `reel:${id}`);
  if (!reel) return answer("This reel is no longer stored.");
  if (action === "ok") {
    if (reel.status === "approved") return answer("Already in the queue");
    const when = await approve(env, reel);
    await setButtons([[{ text: `✅ Queued · posts ${fmtLocal(when, await settings(env))}`, callback_data: "noop:0" }, { text: "↩️ Undo", callback_data: `undo:${id}` }]]);
    return answer(`Queued. Posts ${fmtLocal(when, await settings(env))}`);
  }
  if (action === "undo") {
    await unqueue(env, reel);
    await setButtons(reviewButtons(id, reel.format, reel.sound));
    return answer("Removed from the queue");
  }
  if (action === "no") {
    reel.status = "rejected";
    await putJSON(env, `reel:${id}`, reel);
    await setButtons([[{ text: "❌ Rejected", callback_data: "noop:0" }]]);
    return answer("Rejected");
  }
  if (action === "snd") {
    const ok = await dispatch(env, "render", { job_id: reel.job, action: "newsound", reel_id: id, sound: extra, format: reel.format || "parts" });
    await setButtons([...reviewButtons(id, reel.format, reel.sound).slice(0, 1),
      [{ text: `${SOUND_LABELS[extra] || extra} version on its way…`, callback_data: "noop:0" }]]);
    return answer(ok ? "Started, about 3–6 minutes. Keep the one you like." : "Could not start the render");
  }
  if (action === "bg" || action === "nx") {
    const ok = await dispatch(env, "render", { job_id: reel.job, action: action === "bg" ? "newbg" : "other", reel_id: id, format: reel.format || "parts" });
    if (action === "bg") {
      reel.status = "replaced";
      await putJSON(env, `reel:${id}`, reel);
    }
    await setButtons([[{ text: action === "bg" ? "🔁 Re-rendering with another background…" : "✂️ Making the next part…", callback_data: "noop:0" }]]);
    return answer(ok ? "Started, about 3–6 minutes" : "Could not start the render");
  }
  return answer("");
}

const reviewButtons = (id, format, sound = "studio") => {
  const rows = [[{ text: "✅ Approve", callback_data: `ok:${id}` }, { text: "❌ Reject", callback_data: `no:${id}` }], []];
  if (format !== "footage") rows[1].push({ text: "🔁 New background", callback_data: `bg:${id}` });
  if ((format || "parts") === "parts") rows[1].push({ text: "✂️ Other part", callback_data: `nx:${id}` });
  rows.push(Object.keys(SOUND_LABELS).filter((k) => k !== sound).map((k) => ({ text: SOUND_LABELS[k], callback_data: `snd:${id}:${k}` })));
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

function fmtLocal(iso, s) {
  const d = toLocal(new Date(iso), s);
  const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  return `${days[d.getUTCDay()]} ${String(d.getUTCDate()).padStart(2, "0")}/${String(d.getUTCMonth() + 1).padStart(2, "0")} ${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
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

async function nextFreeSlot(env, excludeId = null) {
  const s = await settings(env);
  const taken = new Set((await queueReels(env)).filter((r) => r.id !== excludeId && r.scheduled_at).map((r) => localDay(new Date(r.scheduled_at), s)));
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
  reel.scheduled_at = when || (await nextFreeSlot(env, reel.id));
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
    if (!due) continue;
    if ((r.attempts || 0) >= 3) {
      r.status = "failed";
      await putJSON(env, `reel:${r.id}`, r);
      await unqueue(env, { ...r, status: "failed" });
      await broadcast(env, `⚠️ Surah ${r.surah_en} ${r.surah}:${r.from}–${r.to} failed to post 3 times and left the queue. Check the publish log.`);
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
    const left = (await queueReels(env)).filter((r) => r.status === "approved").length;
    if (left === 0) await broadcast(env, "📭 The queue is empty. Send a recording to make reels.");
    else if (left <= 3) await broadcast(env, `ℹ️ Only ${left} reel(s) left in the queue. Send more recordings.`);
  }
}

async function showQueue(env) {
  const s = await settings(env);
  const reels = await queueReels(env);
  if (!reels.length) return say(env, "The queue is empty. Send a recording to make reels.");
  const lines = reels.map((r, i) => `${i + 1}. ${r.scheduled_at ? fmtLocal(r.scheduled_at, s) : "?"} · ${r.format === "long" ? "🖥" : "📱"} Surah ${r.surah_en} ${r.surah}:${r.from}–${r.to}${r.status !== "approved" ? ` (${r.status})` : ""}`);
  return say(env, `<b>Posting queue</b> (${s.tz_label} time)\n${lines.join("\n")}`);
}

async function showBackgrounds(env) {
  const bgs = (await getJSON(env, "bgs")) || [];
  return say(env, `🎞 ${bgs.length} background clips. Add one: send a video with the caption <code>bg</code>.`);
}

async function showSettings(env) {
  const s = await settings(env);
  return say(env, `<b>Settings</b>\nDaily post: ${String(s.post_hour).padStart(2, "0")}:${String(s.post_minute).padStart(2, "0")} ${s.tz_label}\nSubtitles: ${s.style === "A" ? "English" : s.style === "C" ? "English + Arabic tafsir" : "Arabic tafsir"}\nSound: ${SOUND_LABELS[s.sound] || s.sound}\nChat: ${env.OPENROUTER_API_KEY ? "on" : "off (no OPENROUTER_API_KEY)"}`);
}

async function addBackground(env, { chat_id, msg_id, media, name }) {
  const bgs = (await getJSON(env, "bgs")) || [];
  if (!bgs.some((b) => b.chat_id === chat_id && b.msg_id === msg_id)) {
    bgs.push({ id: newId(), chat_id, msg_id, name: name || media.file_name || "clip", size: media.file_size || 0, duration: media.duration || null, uses: 0, last_used: null, added: new Date().toISOString() });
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

function fn(name, description, properties, required) {
  return { type: "function", function: { name, description, parameters: { type: "object", properties, required } } };
}

async function chat(env, text) {
  if (!env.OPENROUTER_API_KEY) {
    return say(env, "Chat commands are off: add the OPENROUTER_API_KEY secret and re-run the bot workflow. Buttons and /queue still work.");
  }
  const s = await settings(env);
  const history = (await getJSON(env, `chat_v2:${env.CHAT}`)) || [];
  const context = await chatContext(env, s);
  const messages = [
    { role: "system", content: SYSTEM_PROMPT + "\n\nCURRENT STATE (JSON):\n" + JSON.stringify(context) },
    ...history.slice(-6),
    { role: "user", content: text },
  ];
  let call;
  try {
    const res = await fetch("https://openrouter.ai/api/v1/chat/completions", {
      method: "POST",
      headers: { authorization: `Bearer ${env.OPENROUTER_API_KEY}`, "content-type": "application/json" },
      body: JSON.stringify({ model: env.OPENROUTER_MODEL || "google/gemini-2.5-flash", messages, tools: TOOLS, tool_choice: "auto", temperature: 0.2, max_tokens: 800 }),
    });
    const raw = await res.text();
    let data;
    try { data = JSON.parse(raw); } catch { data = { error: { message: raw.slice(0, 300) } }; }
    if (!res.ok || data.error) {
      const why = data.error?.metadata?.raw || data.error?.message || `HTTP ${res.status}`;
      console.error("llm error", res.status, raw.slice(0, 1000));
      return say(env, `⚠️ The chat model returned an error (${res.status}):\n<code>${escapeHtml(String(why).slice(0, 400))}</code>`);
    }
    const m = data.choices?.[0]?.message;
    const tc = m?.tool_calls?.[0];
    if (!tc && !m?.content) {
      console.error("llm empty", raw.slice(0, 1000));
      return say(env, `⚠️ The chat model sent an empty answer (finish: ${escapeHtml(String(data.choices?.[0]?.finish_reason || "?"))}). Try again.`);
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
    return say(env, `⚠️ The chat model did not answer (${escapeHtml(String(e).slice(0, 200))}). Try again, or use the buttons.`);
  }
  const memo = call.name === "reply" ? String(call.args.text || "").slice(0, 400)
    : `(I used the ${call.name.replace(/_/g, " ")} action${call.args.reel_id ? ` on reel ${call.args.reel_id}` : ""}.)`;
  await putJSON(env, `chat_v2:${env.CHAT}`, [...history, { role: "user", content: text }, { role: "assistant", content: memo }].slice(-10));

  if (CONFIRM.has(call.name)) {
    const pid = newId();
    await putJSON(env, `pending:${pid}`, { action: call.name, args: call.args, created: new Date().toISOString() });
    return say(env, `${await describe(env, call.name, call.args, s)}\nConfirm?`, {
      reply_markup: { inline_keyboard: [[{ text: "✅ Yes", callback_data: `cf:${pid}` }, { text: "✖️ No", callback_data: `cx:${pid}` }]] },
    });
  }
  return say(env, await execute(env, call.name, call.args, false));
}

async function chatContext(env, s) {
  const now = new Date();
  const queue = (await queueReels(env)).map((r) => ({ id: r.id, surah: `${r.surah_en} ${r.surah}:${r.from}-${r.to}`, format: r.format, status: r.status, posts_at_local: r.scheduled_at ? fmtLocal(r.scheduled_at, s) : null }));
  const recentIds = (await getJSON(env, "recent_reels")) || [];
  const recent = [];
  for (const id of recentIds.slice(-5)) {
    const r = await getJSON(env, `reel:${id}`);
    if (r) recent.push({ id: r.id, surah: `${r.surah_en} ${r.surah}:${r.from}-${r.to}`, format: r.format, status: r.status, ig_caption: (r.ig_caption || "").slice(0, 600), yt_title: r.yt_title });
  }
  const lastJobId = (await getJSON(env, `last_job:${env.CHAT}`)) || (await getJSON(env, "last_job"));
  const job = lastJobId ? await getJSON(env, `job:${lastJobId}`) : null;
  return {
    now_local: fmtLocal(now.toISOString(), s), today_local: localDay(now, s), timezone: s.tz_label,
    daily_post_time: `${String(s.post_hour).padStart(2, "0")}:${String(s.post_minute).padStart(2, "0")}`, subtitle_style: s.style,
    queue, recent_reels: recent,
    last_recording: job ? { job_id: job.id, surah: job.surah, ayahs: job.ayahs, parts: job.windows?.length || 0, next_part: job.next_window, status: job.status } : null,
  };
}

async function describe(env, name, a, s) {
  const r = a.reel_id ? await getJSON(env, `reel:${a.reel_id}`) : null;
  const label = r ? `Surah ${r.surah_en} ${r.surah}:${r.from}–${r.to}` : a.reel_id;
  if (name === "schedule_reel") return `📅 Post <b>${label}</b> at <b>${a.local_datetime}</b> (${s.tz_label}).`;
  if (name === "post_now") return `🚀 Post <b>${label}</b> <b>now</b> to Instagram and YouTube.`;
  if (name === "unqueue") return `🗑 Remove <b>${label}</b> from the queue.`;
  if (name === "set_post_time") return `⏰ Change the daily post time to <b>${String(a.hour).padStart(2, "0")}:${String(a.minute).padStart(2, "0")}</b> (${s.tz_label}).`;
  return name;
}

/** Run one action. Actions in CONFIRM only run with confirmed=true (from the ✅ button). */
async function execute(env, name, a, confirmed) {
  const s = await settings(env);
  if (CONFIRM.has(name) && !confirmed) return "This needs confirmation.";
  const reel = a.reel_id ? await getJSON(env, `reel:${a.reel_id}`) : null;
  const needReel = ["edit_caption", "schedule_reel", "post_now", "unqueue"].includes(name);
  if (needReel && !reel) return "I couldn't find that reel.";
  const label = reel ? `Surah ${reel.surah_en} ${reel.surah}:${reel.from}–${reel.to}` : "";

  switch (name) {
    case "edit_caption": {
      if (/[﴿﴾]/.test(a.text) || (a.text.match(/[ً-ْٰۖ-ࣰۭ-ࣲ]/g) || []).length > 12) {
        return "I won't put Quran-style text into a caption. Captions keep the verified translation only.";
      }
      const limit = { ig_caption: 2200, yt_title: 100, yt_description: 5000 }[a.field];
      reel[a.field] = a.text.slice(0, limit);
      await putJSON(env, `reel:${reel.id}`, reel);
      return `✏️ Updated the ${a.field.replace("_", " ")} of ${label}:\n\n${escapeHtml(reel[a.field])}`;
    }
    case "schedule_reel": {
      const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2}):(\d{2})/.exec(a.local_datetime || "");
      if (!m) return "I couldn't read that date and time.";
      const when = fromLocalParts(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], s);
      if (when.getTime() < Date.now() - 60000) return "That time is in the past.";
      await approve(env, reel, when.toISOString());
      return `📅 ${label} will post ${fmtLocal(when.toISOString(), s)} (${s.tz_label}).`;
    }
    case "post_now": {
      await approve(env, reel, new Date().toISOString());
      reel.status = "publishing";
      reel.publishing_since = new Date().toISOString();
      reel.attempts = 1;
      await putJSON(env, `reel:${reel.id}`, reel);
      const ok = await dispatch(env, "publish", { reel_id: reel.id });
      return ok ? `🚀 Posting ${label} now. I'll send the links when it's done.` : "⚠️ Could not start the post on GitHub.";
    }
    case "unqueue":
      await unqueue(env, reel);
      return `🗑 ${label} left the queue.`;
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
      return `⏰ Daily posts now go out at ${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")} ${s.tz_label}. /queue shows the new times.`;
    }
    case "render_range": {
      const jobId = a.job_id || ((await getJSON(env, `last_job:${env.CHAT}`)) || (await getJSON(env, "last_job")));
      const job = jobId ? await getJSON(env, `job:${jobId}`) : null;
      if (!job || !job.windows) return "Send the recording first, then ask for ayahs from it.";
      const ok = await dispatch(env, "render", { job_id: job.id, action: "range", from: a.from, to: a.to, format: a.format || "vertical_full" });
      return ok ? `⏳ Making ayahs ${a.from}–${a.to}. Preview in a few minutes.` : "⚠️ Could not start the render.";
    }
    case "render_next_part": {
      const jobId = a.job_id || ((await getJSON(env, `last_job:${env.CHAT}`)) || (await getJSON(env, "last_job")));
      const job = jobId ? await getJSON(env, `job:${jobId}`) : null;
      if (!job || !job.windows) return "Send a recording first.";
      const ok = await dispatch(env, "render", { job_id: job.id, action: "other", format: "parts" });
      return ok ? "⏳ Making the next part." : "⚠️ Could not start the render.";
    }
    case "set_sound":
      await putJSON(env, "settings", { ...s, sound: a.sound });
      return `Sound for new videos: ${SOUND_LABELS[a.sound] || a.sound}. Each preview also has buttons to try the others.`;
    case "set_style":
      await putJSON(env, "settings", { ...s, style: a.style });
      return `Subtitles from now on: ${a.style === "A" ? "English only" : "English + Arabic tafsir"}.`;
    case "reply":
      return escapeHtml(a.text || "");
  }
  return "I can't do that yet.";
}

const SYSTEM_PROMPT = `You are the assistant inside "Mihrab", a private Telegram bot that turns Quran recitations into
Reels/Shorts and YouTube videos for one admin. Pick exactly ONE tool for the admin's message.
- Reply in the admin's language (Turkish, Arabic or English).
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

const HELP = `<b>Mihrab</b>: Quran recitation → Reels, Shorts and YouTube videos

1. Send a recitation: voice note, audio or video. I ask step by step:
   format (videos / over 1:30) → sound (🔈 Original · 🎙 Studio 1 · 🎙 Studio 2) → listen first? → background.
2. The video arrives with its captions. ✅ queues it for the next daily slot.
3. Talk to me normally to change things, e.g. "make the caption shorter", "post this tomorrow at 21:00",
   "make ayahs 20–25", "change the daily time to 19:00". Anything that posts or reschedules asks you first.

Backgrounds: send a video with the caption <code>bg</code>.
/queue · /bgs · /settings`;
