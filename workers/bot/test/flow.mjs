// Local flow test for the Mihrab Worker: in-memory KV, fake Telegram + GitHub (no network, no keys).
//   npx -y esbuild@0.24.0 workers/bot/src/index.js --bundle --format=esm --platform=neutral --outfile=OUT.mjs
//   node workers/bot/test/flow.mjs OUT.mjs
import { pathToFileURL } from "url";
const worker = (await import(pathToFileURL(process.argv[2]).href)).default;

const kv = new Map();
const STATE = { get: async (k) => kv.get(k) ?? null, put: async (k, v) => void kv.set(k, v), delete: async (k) => void kv.delete(k) };
const sent = [], dispatched = [];
let msgId = 100;
globalThis.fetch = async (url, init) => {
  const body = init?.body ? JSON.parse(init.body) : {};
  if (String(url).includes("api.telegram.org")) {
    sent.push({ method: String(url).split("/").pop(), ...body });
    return new Response(JSON.stringify({ ok: true, result: { message_id: ++msgId } }));
  }
  if (String(url).includes("api.github.com")) {
    dispatched.push(body);
    return new Response(null, { status: 204 });
  }
  throw new Error("unexpected fetch " + url);
};
const env = { STATE, BOT_TOKEN: "x", WEBHOOK_SECRET: "w", INTERNAL_SECRET: "i", ADMIN_CHAT_ID: "111,222,333", GH_REPO: "a/b", GH_TOKEN: "t" };
const post = (update) => worker.fetch(new Request("https://bot/webhook", { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": "w" }, body: JSON.stringify(update) }), env);
const internal = (method, path, body) => worker.fetch(new Request("https://bot/internal/" + path, { method, headers: { "X-Internal-Secret": "i" }, body: body ? JSON.stringify(body) : undefined }), env);
let uid = 1;
const text = (chat, t) => post({ update_id: uid++, message: { message_id: ++msgId, chat: { id: chat }, text: t } });
const voice = (chat, duration) => post({ update_id: uid++, message: { message_id: ++msgId, chat: { id: chat }, voice: { duration, file_id: "F" + msgId, file_size: duration * 16000 } } });
const tap = (chat, data) => post({ update_id: uid++, callback_query: { id: "cq" + uid, data, message: { message_id: 1, chat: { id: chat } } } });

const lastMsg = (chat) => [...sent].reverse().find((m) => m.method === "sendMessage" && (!chat || String(m.chat_id) === String(chat)));
const buttons = (m) => (m?.reply_markup?.inline_keyboard || []).flat().map((b) => `${b.text} [${b.callback_data}]`);
const show = (label, chat) => {
  const m = lastMsg(chat);
  console.log(`\n▶ ${label}\n  ${String(m?.text).replace(/\n/g, "\n  ")}`);
  for (const b of buttons(m)) console.log("   • " + b);
};
const btn = (chat, match) => {
  const b = (lastMsg(chat)?.reply_markup?.inline_keyboard || []).flat().find((x) => x.callback_data.startsWith(match));
  if (!b) throw new Error("no button " + match + " in: " + JSON.stringify(buttons(lastMsg(chat))));
  return b.callback_data;
};
const jobOf = (chat) => JSON.parse(kv.get(`last_job:${chat}`));
const job = (chat) => JSON.parse(kv.get(`job:${jobOf(chat)}`));
const ok = (c, m) => { if (!c) { console.error("  ✗ FAIL: " + m); process.exitCode = 1; } else console.log("  ✓ " + m); };

// 1. a new user (Hassan, Arabic): recording first → language → reciter → the held recording continues
await voice(333, 70);
show("first message → language", 333);
await tap(333, "lng:ar");
show("after the language → reciter", 333);
ok(buttons(lastMsg(333)).length === 2, "two reciter buttons");
await tap(333, "prf:hassan");
show("reciter chosen → the held recording continues", 333);
ok(kv.get("profile:333") === "hassan" && job(333).profile === "hassan", "profile stored on the user and the job");
await tap(333, btn(333, `fmt:${jobOf(333)}:vertical`));
await tap(333, btn(333, `sc:${jobOf(333)}:full`));
await tap(333, btn(333, `s1:${jobOf(333)}:original`));
await tap(333, btn(333, `bgc:${jobOf(333)}:none`));
ok(dispatched.at(-1).client_payload.action === "new" && dispatched.at(-1).client_payload.job_id === jobOf(333), "render dispatched");

// 2. Khalid's user (English) keeps working
await text(111, "/start");
await tap(111, "lng:en");
await tap(111, "prf:khalid");
show("Khalid user help", 111);
await voice(111, 300);
show("5-min recording → shape", 111);
ok(job(111).profile === "khalid", "Khalid's job has his profile");

// 3. queues: one daily slot per reciter; Hassan's reels are never handed to publish (no posting yet)
const due = new Date(Date.now() - 60000).toISOString();
await internal("PUT", "reel/k1", { id: "k1", profile: "khalid", format: "parts", sound: "studio", surah: 56, surah_en: "Al-Waqiah", from: 1, to: 5, status: "preview" });
await internal("PUT", "reel/h1", { id: "h1", profile: "hassan", format: "parts", sound: "studio", surah: 18, surah_en: "Al-Kahf", from: 1, to: 5, status: "preview" });
await tap(111, "ok:k1");
await tap(333, "ok:h1");
const k1 = JSON.parse(kv.get("reel:k1")), h1 = JSON.parse(kv.get("reel:h1"));
ok(k1.scheduled_at === h1.scheduled_at, "both reciters get the same next daily slot (separate queues)");
for (const id of ["k1", "h1"]) kv.set(`reel:${id}`, JSON.stringify({ ...JSON.parse(kv.get(`reel:${id}`)), scheduled_at: due }));
const before = dispatched.length;
await internal("POST", "tick");
const pubs = dispatched.slice(before).filter((d) => d.event_type === "publish").map((d) => d.client_payload.reel_id);
ok(pubs.length === 1 && pubs[0] === "k1", "tick publishes Khalid's due reel only");
ok(JSON.parse(kv.get("reel:h1")).status === "approved", "Hassan's reel waits in his queue");
await text(333, "/queue");
show("Hassan's /queue", 333);
await text(111, "/queue");
show("Khalid user's /queue", 111);
ok(!lastMsg(111).text.includes("Al-Kahf"), "queues are per reciter");

// 4. /profile switch and /reset
await text(111, "/profile");
await tap(111, "prf:hassan");
await text(111, "/settings");
show("settings after switching to Hassan", 111);
await text(111, "/reset");
show("after /reset", 111);
ok(!kv.has("lang:111") && !kv.has("profile:111"), "reset cleared language and reciter");
console.log(process.exitCode ? "\nSOME CHECKS FAILED" : "\nALL CHECKS PASSED");
