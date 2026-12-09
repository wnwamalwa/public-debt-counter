// Reach of the Kenya Debt Counter beyond its own site, into Supabase `reach_totals`:
//
//   ieakenya.or.ke  visitors to IEA Kenya's website, which shows the live counter
//                   (Google Analytics 4, property GA4_PROPERTY_ID, read with the
//                   Google service account in GSHEET_SERVICE_ACCOUNT, which must
//                   be given Viewer access to the GA4 property). GA4_PAGE_PATH
//                   limits it to one page (e.g. "/" for the home page, where the
//                   counter box is); blank = every visitor to the site.
//   x               views (impressions) of IEA Kenya's counter posts on X, from
//                   the "x_metrics" tab of the X posts Google Sheet, which the
//                   X posts job fills from the X API (no extra X API reads here).
//
// One row per source and period: period = "all" (since REACH_START) and
// "YYYY-MM" for each month. Each run replaces the rows it computes. A source
// that is not set up yet, or fails, is skipped with a message; the run carries on.
//
//   node collect-reach.mjs            (DRY_RUN=1 prints, writes nothing)
import crypto from "node:crypto";

const START = process.env.REACH_START || "2026-10-16";
const DRY = /^(1|true|yes)$/i.test(process.env.DRY_RUN || "");
const SHEET_ID = process.env.X_POSTS_SHEET_ID || "11Y_EoYqFJOTTubbBCQkh1gV3kbX1cVQHapdzbwWUXK4";
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Nairobi" }).format(new Date());
const log = (...a) => console.log(...a);

// ---------------------------------------------------------------- Google auth
function serviceAccount() {
  const raw = process.env.GSHEET_SERVICE_ACCOUNT || "";
  if (!raw) return null;
  const txt = raw.trim().startsWith("{") ? raw : Buffer.from(raw, "base64").toString("utf8");
  return JSON.parse(txt);
}
async function googleToken(scope) {
  const sa = serviceAccount();
  if (!sa) throw new Error("GSHEET_SERVICE_ACCOUNT is not set");
  const b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
  const now = Math.floor(Date.now() / 1000);
  const unsigned = `${b64({ alg: "RS256", typ: "JWT" })}.${b64({ iss: sa.client_email, scope, aud: "https://oauth2.googleapis.com/token", iat: now, exp: now + 3600 })}`;
  const sig = crypto.createSign("RSA-SHA256").update(unsigned).sign(sa.private_key, "base64url");
  const res = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion: `${unsigned}.${sig}` }),
  });
  const j = await res.json();
  if (!j.access_token) throw new Error(`Google sign-in failed: ${j.error_description || j.error || res.status}`);
  return j.access_token;
}

// ---------------------------------------------------------------- GA4
const months = (from, to) => {
  const out = []; let [y, m] = from.slice(0, 7).split("-").map(Number);
  const [ty, tm] = to.slice(0, 7).split("-").map(Number);
  while (y < ty || (y === ty && m <= tm)) { out.push(`${y}-${String(m).padStart(2, "0")}`); m++; if (m > 12) { m = 1; y++; } }
  return out;
};
const monthBounds = (ym) => {
  const [y, m] = ym.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10);
  const first = `${ym}-01`;
  return [first < START ? START : first, last > today ? today : last];
};

async function ga4() {
  const prop = (process.env.GA4_PROPERTY_ID || "").replace(/\D/g, "");
  if (!prop) { log("ieakenya.or.ke: GA4_PROPERTY_ID not set; skipped."); return []; }
  const token = await googleToken("https://www.googleapis.com/auth/analytics.readonly");
  const page = (process.env.GA4_PAGE_PATH || "").trim();
  const run = async (from, to) => {
    const body = {
      dateRanges: [{ startDate: from, endDate: to }],
      metrics: [{ name: "totalUsers" }, { name: "screenPageViews" }],
      ...(page ? { dimensionFilter: { filter: { fieldName: "pagePath", stringFilter: { matchType: "EXACT", value: page } } } } : {}),
    };
    const res = await fetch(`https://analyticsdata.googleapis.com/v1beta/properties/${prop}:runReport`, {
      method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const j = await res.json();
    if (!res.ok) throw new Error(`GA4: ${j.error?.message || res.status}`);
    const v = j.rows?.[0]?.metricValues?.map((x) => Number(x.value)) || [0, 0];
    return { users: v[0], views: v[1] };
  };
  const rows = [];
  const all = await run(START, today);
  rows.push({ source: "ieakenya.or.ke", period: "all", people: all.users, views: all.views, note: page ? `page ${page}` : "all pages" });
  for (const ym of months(START, today)) {
    const [a, b] = monthBounds(ym);
    const r = await run(a, b);
    rows.push({ source: "ieakenya.or.ke", period: ym, people: r.users, views: r.views, note: page ? `page ${page}` : "all pages" });
  }
  log(`ieakenya.or.ke: ${all.users} visitors, ${all.views} page views since ${START}.`);
  return rows;
}

// ---------------------------------------------------------------- X
// Views come from the "x_metrics" tab, which the X posts job (x-posts/post.py,
// metrics) fills from the X API: one row per post with its latest view count.
// Reading the tab instead of the X API keeps within X's small monthly read
// allowance, which that job already uses.
async function x() {
  const token = await googleToken("https://www.googleapis.com/auth/spreadsheets.readonly");
  const res = await fetch(`https://sheets.googleapis.com/v4/spreadsheets/${SHEET_ID}/values/x_metrics!A:Z`, { headers: { Authorization: `Bearer ${token}` } });
  const j = await res.json();
  if (!res.ok) throw new Error(`Reading x_metrics: ${j.error?.message || res.status}`);
  const [head, ...rows] = j.values || [];
  const h = (head || []).map((v) => String(v).trim().toLowerCase());
  if (h.indexOf("post_url") < 0 || h.indexOf("views") < 0) throw new Error("x_metrics has no post_url or views column");
  const cell = (r, name) => (h.indexOf(name) >= 0 ? r[h.indexOf(name)] : undefined);
  const num = (v) => (v === undefined || String(v).trim() === "" ? null : Number(String(v).replace(/,/g, "")) || 0);
  const per = new Map(); // one row per post; a later row for the same post replaces an earlier one
  for (const r of rows) {
    const url = String(cell(r, "post_url") || "");
    const id = url.match(/status\/(\d+)/)?.[1];
    if (!id) continue;
    per.set(id, {
      post_id: id, post_url: url,
      posted_at: String(cell(r, "posted_at") || "").trim() || null,
      visual: String(cell(r, "visual") || "").trim() || null,
      text: String(cell(r, "text") || "").slice(0, 280) || null,
      views: num(cell(r, "views")) ?? 0, likes: num(cell(r, "likes")) ?? 0, reposts: num(cell(r, "reposts")) ?? 0,
      replies: num(cell(r, "replies")) ?? 0, quotes: num(cell(r, "quotes")) ?? 0, bookmarks: num(cell(r, "bookmarks")) ?? 0,
      link_clicks: num(cell(r, "link_clicks")),
      pulled_at: String(cell(r, "pulled_at") || "").trim() || null,
    });
  }
  if (!per.size) { log("X: no posts in x_metrics yet."); return []; }
  await savePosts([...per.values()]);
  const posts = [...per.values()].filter((p) => !p.posted_at || p.posted_at.slice(0, 10) >= START);
  const sum = (list) => list.reduce((a, r) => ({ views: a.views + r.views, reposts: a.reposts + r.reposts,
    eng: a.eng + r.likes + r.reposts + r.replies + r.quotes, n: a.n + 1 }), { views: 0, reposts: 0, eng: 0, n: 0 });
  const note = (s) => `${s.n} posts; ${s.eng} likes, reposts and replies; ${s.reposts} reposts`;
  const out = [];
  const all = sum(posts);
  out.push({ source: "x", period: "all", people: null, views: all.views, note: note(all) });
  for (const ym of months(START, today)) {
    const s = sum(posts.filter((r) => (r.posted_at || "").startsWith(ym)));
    out.push({ source: "x", period: ym, people: null, views: s.views, note: note(s) });
  }
  log(`X: ${all.views} views and ${all.reposts} reposts of ${all.n} posts (from x_metrics).`);
  return out;
}

// One row per X post, for the readers page and report (table x_post_metrics).
async function savePosts(rows) {
  const stamped = rows.map((r) => ({ ...r, updated_at: new Date().toISOString() }));
  if (DRY) { console.table(stamped.map(({ text, ...r }) => r)); return; }
  const res = await fetch(`${process.env.SUPABASE_URL}/rest/v1/x_post_metrics?on_conflict=post_id`, {
    method: "POST",
    headers: { apikey: process.env.SUPABASE_SERVICE_ROLE, Authorization: `Bearer ${process.env.SUPABASE_SERVICE_ROLE}`,
      "Content-Type": "application/json", Prefer: "resolution=merge-duplicates,return=minimal" },
    body: JSON.stringify(stamped),
  });
  if (!res.ok) throw new Error(`Writing x_post_metrics: HTTP ${res.status} ${await res.text()}`);
  log(`x_post_metrics: ${rows.length} posts saved.`);
}

// ---------------------------------------------------------------- write
async function save(rows) {
  if (!rows.length) return;
  const stamped = rows.map((r) => ({ ...r, updated_at: new Date().toISOString() }));
  if (DRY) { console.table(stamped); return; }
  const res = await fetch(`${process.env.SUPABASE_URL}/rest/v1/reach_totals?on_conflict=source,period`, {
    method: "POST",
    headers: { apikey: process.env.SUPABASE_SERVICE_ROLE, Authorization: `Bearer ${process.env.SUPABASE_SERVICE_ROLE}`,
      "Content-Type": "application/json", Prefer: "resolution=merge-duplicates,return=minimal" },
    body: JSON.stringify(stamped),
  });
  if (!res.ok) throw new Error(`Writing reach_totals: HTTP ${res.status} ${await res.text()}`);
  log(`reach_totals: ${rows.length} rows saved.`);
}

let failed = 0;
for (const [name, fn] of [["ieakenya.or.ke", ga4], ["X", x]]) {
  try { await save(await fn()); } catch (e) { failed++; console.error(`${name}: ${e.message}`); }
}
if (failed) console.log(`${failed} source(s) not updated this run; the previous figures stay on the site.`);
