// Mihrab bot: the Telegram side of the Quran recitation reel maker.
//
// - You send a recording → a job is stored in KV and GitHub Actions (render.yml) is started.
// - The Action sends the preview back with buttons. Taps arrive here:
//     ✅ approve → queue · 🔁 new background · ✂️ other part · ❌ reject
// - Every day (cron) the next approved reel is handed to publish.yml.
// - A video sent with the caption "bg" (or one with no recitation, via its button) joins the background library.
//
// Only ADMIN_CHAT_ID can use it. GitHub Actions talks back through /internal/* with INTERNAL_SECRET.
// Media stays in Telegram; KV holds only small JSON state.

const MEDIA_KINDS = ["audio", "voice", "video", "video_note", "document"];

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    try {
      if (url.pathname === "/webhook" && request.method === "POST") {
        if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
          return new Response("forbidden", { status: 403 });
        }
        const update = await request.json();
        await handleUpdate(update, env);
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
    ctx.waitUntil(dailyPost(env));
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

const say = (env, text, extra = {}) =>
  tg(env, "sendMessage", { chat_id: env.ADMIN_CHAT_ID, text, parse_mode: "HTML", ...extra });

async function handleUpdate(update, env) {
  if (update.callback_query) return handleButton(update.callback_query, env);
  const msg = update.message;
  if (!msg) return;
  if (String(msg.chat.id) !== String(env.ADMIN_CHAT_ID)) {
    await tg(env, "sendMessage", { chat_id: msg.chat.id, text: "This is a private bot." });
    return;
  }
  const text = (msg.text || "").trim();
  if (text.startsWith("/start") || text.startsWith("/help")) return say(env, HELP);
  if (text.startsWith("/queue")) return showQueue(env);
  if (text.startsWith("/bgs")) return showBackgrounds(env);

  const kind = MEDIA_KINDS.find((k) => msg[k]);
  if (!kind) return say(env, "Send me a recitation (voice note, audio or video). /help");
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

  const id = newId();
  const job = {
    id,
    chat_id: msg.chat.id,
    msg_id: msg.message_id,
    kind,
    file_name: media.file_name || `${kind}.${kind === "voice" ? "ogg" : "mp4"}`,
    size: media.file_size || 0,
    duration: media.duration || null,
    status: "queued",
    created: new Date().toISOString(),
    windows: null,
    next_window: 0,
    reels: [],
  };
  await putJSON(env, `job:${id}`, job);
  const ok = await dispatch(env, "render", { job_id: id, action: "new" });
  await say(
    env,
    ok
      ? "⏳ Got it. Finding the surah and ayahs, then making the reel. The preview arrives in about 3–6 minutes."
      : "⚠️ Could not start the render on GitHub. Check GH_TOKEN and GH_REPO.",
    { reply_to_message_id: msg.message_id },
  );
}

async function handleButton(cq, env) {
  if (String(cq.message?.chat?.id) !== String(env.ADMIN_CHAT_ID)) return;
  const [action, id] = (cq.data || "").split(":");
  const answer = (text) => tg(env, "answerCallbackQuery", { callback_query_id: cq.id, text });
  const setButtons = (rows) =>
    tg(env, "editMessageReplyMarkup", {
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      reply_markup: { inline_keyboard: rows },
    });

  if (action === "addbg") {
    const job = await getJSON(env, `job:${id}`);
    if (!job) return answer("Not found");
    const n = await addBackground(env, { chat_id: job.chat_id, msg_id: job.msg_id, media: { file_name: job.file_name, file_size: job.size, duration: job.duration } });
    await setButtons([[{ text: `🎞 Added (${n} clips)`, callback_data: "noop:0" }]]);
    return answer("Added to backgrounds");
  }
  if (action === "noop") return answer("");

  const reel = await getJSON(env, `reel:${id}`);
  if (!reel) return answer("This reel is no longer stored.");

  if (action === "ok") {
    if (reel.status === "approved") return answer("Already in the queue");
    const queue = (await getJSON(env, "queue")) || [];
    queue.push(id);
    await putJSON(env, "queue", queue);
    reel.status = "approved";
    reel.approved = new Date().toISOString();
    await putJSON(env, `reel:${id}`, reel);
    const day = postDate(queue.length);
    await setButtons([[{ text: `✅ Queued #${queue.length} · posts ${day}`, callback_data: "noop:0" }, { text: "↩️ Undo", callback_data: `undo:${id}` }]]);
    return answer(`Queued #${queue.length}, posts ${day} at ${env.POST_HOUR_LABEL}`);
  }
  if (action === "undo") {
    const queue = ((await getJSON(env, "queue")) || []).filter((r) => r !== id);
    await putJSON(env, "queue", queue);
    reel.status = "preview";
    await putJSON(env, `reel:${id}`, reel);
    await setButtons(reviewButtons(id));
    return answer("Removed from the queue");
  }
  if (action === "no") {
    reel.status = "rejected";
    await putJSON(env, `reel:${id}`, reel);
    await setButtons([[{ text: "❌ Rejected", callback_data: "noop:0" }]]);
    return answer("Rejected");
  }
  if (action === "bg" || action === "nx") {
    const ok = await dispatch(env, "render", { job_id: reel.job, action: action === "bg" ? "newbg" : "other", reel_id: id });
    if (action === "bg") {
      reel.status = "replaced";
      await putJSON(env, `reel:${id}`, reel);
    }
    await setButtons([[{ text: action === "bg" ? "🔁 Re-rendering with another background…" : "✂️ Making the next part…", callback_data: "noop:0" }]]);
    return answer(ok ? "Started, about 3–6 minutes" : "Could not start the render");
  }
  return answer("");
}

const reviewButtons = (id) => [
  [{ text: "✅ Approve", callback_data: `ok:${id}` }, { text: "❌ Reject", callback_data: `no:${id}` }],
  [{ text: "🔁 New background", callback_data: `bg:${id}` }, { text: "✂️ Other part", callback_data: `nx:${id}` }],
];

async function showQueue(env) {
  const queue = (await getJSON(env, "queue")) || [];
  if (!queue.length) return say(env, "The queue is empty. Send a recording to make reels.");
  const lines = [];
  for (let i = 0; i < queue.length; i++) {
    const r = await getJSON(env, `reel:${queue[i]}`);
    lines.push(`${i + 1}. ${postDate(i + 1)} · ${r ? `Surah ${r.surah_en} ${r.surah}:${r.from}–${r.to}` : queue[i]}`);
  }
  return say(env, `<b>Posting queue</b> (daily at ${env.POST_HOUR_LABEL} ${env.TIMEZONE_LABEL})\n${lines.join("\n")}`);
}

async function showBackgrounds(env) {
  const bgs = (await getJSON(env, "bgs")) || [];
  return say(env, `🎞 ${bgs.length} background clips. Add one: send a video with the caption <code>bg</code>.`);
}

async function addBackground(env, { chat_id, msg_id, media, name }) {
  const bgs = (await getJSON(env, "bgs")) || [];
  if (!bgs.some((b) => b.chat_id === chat_id && b.msg_id === msg_id)) {
    bgs.push({ id: newId(), chat_id, msg_id, name: name || media.file_name || "clip", size: media.file_size || 0, duration: media.duration || null, uses: 0, last_used: null, added: new Date().toISOString() });
    await putJSON(env, "bgs", bgs);
  }
  return bgs.length;
}

// ───────────────────────────── daily post ─────────────────────────────

async function dailyPost(env) {
  const queue = (await getJSON(env, "queue")) || [];
  if (!queue.length) {
    await say(env, "📭 Nothing to post today: the queue is empty. Send a recording to make reels.");
    return;
  }
  const id = queue[0];
  const ok = await dispatch(env, "publish", { reel_id: id });
  if (!ok) await say(env, "⚠️ Could not start today's post on GitHub.");
  // publish.yml removes the reel from the queue once it is posted (PATCH /internal/reel + queue pop)
  if (queue.length <= 3) await say(env, `ℹ️ Only ${queue.length} reel(s) left in the queue after today's. Send more recordings.`);
}

function postDate(position) {
  // position 1 = next daily slot. The cron runs at 14:00 UTC.
  const now = new Date();
  const first = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), 14));
  if (now >= first) first.setUTCDate(first.getUTCDate() + 1);
  first.setUTCDate(first.getUTCDate() + position - 1);
  return first.toISOString().slice(5, 10).split("-").reverse().join("/");
}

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
    if (method === "PUT") {
      await putJSON(env, key, await request.json());
      return json({ ok: true });
    }
    if (method === "PATCH") {
      const cur = (await getJSON(env, key)) || {};
      const next = { ...cur, ...(await request.json()) };
      await putJSON(env, key, next);
      return json(next);
    }
  }
  if (kind === "bgs" && method === "GET") return json((await getJSON(env, "bgs")) || []);
  if (kind === "bgs" && method === "PATCH") {
    // body: {id, uses, last_used} or {id, remove: true}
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
  return json({ error: "unknown" }, 404);
}

// ───────────────────────────── helpers ─────────────────────────────

async function dispatch(env, eventType, payload) {
  const res = await fetch(`https://api.github.com/repos/${env.GH_REPO}/dispatches`, {
    method: "POST",
    headers: {
      authorization: `Bearer ${env.GH_TOKEN}`,
      accept: "application/vnd.github+json",
      "user-agent": "mihrab-bot",
      "content-type": "application/json",
    },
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

const HELP = `<b>Mihrab</b>: Quran recitation → reel

1. Send a recitation: voice note, audio or video (any length).
2. I find the surah and ayahs, pick the best 30–60 s, and send a preview in about 3–6 minutes.
3. Tap ✅ to queue it. One reel is posted every day.

🔁 new background · ✂️ another part of the same recording · ❌ reject

Backgrounds: send a video with the caption <code>bg</code>.
/queue: what is scheduled · /bgs: background library`;
