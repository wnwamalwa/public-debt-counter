#!/usr/bin/env node
/**
 * Downloads a CBK file through a headless browser.
 *
 *   node watch/fetch_cbk_file.js <url> <out-file> [page]
 *
 * From GitHub's servers CBK does not serve its CSV files to a plain download
 * (curl or R get a few lines instead of the file), but it does serve them to a
 * browser. This opens a CBK page first ([page], default the home page), so the
 * browser holds whatever cookies the site sets, then fetches <url> in that same
 * browser session and saves it to <out-file>. Exits 1 if what comes back is not
 * a CSV (an HTML page, or fewer than 5 lines).
 */
const { chromium } = require("playwright");
const fs = require("fs");

const [url, out, page = "https://www.centralbank.go.ke/"] = process.argv.slice(2);
if (!url || !out) {
  console.error("usage: fetch_cbk_file.js <url> <out-file> [page]");
  process.exit(2);
}
const UA = "Mozilla/5.0 (compatible; KenyaDebtCounterBot/1.0; +https://kenyadebtcounter.vercel.app)";
const looksCsv = (buf) => {
  const head = buf.subarray(0, 512).toString("utf8").trimStart();
  return !head.startsWith("<") && buf.toString("utf8").split("\n").length >= 5;
};

(async () => {
  const browser = await chromium.launch();
  try {
    const ctx = await browser.newContext({ userAgent: UA, acceptDownloads: true });
    const p = await ctx.newPage();
    await p.goto(page, { waitUntil: "domcontentloaded", timeout: 120000 }).catch(() => {});
    await p.waitForTimeout(3000);
    // 1) A request from the browser session (shares its cookies).
    let body = null;
    try {
      const r = await ctx.request.get(url, { timeout: 120000, headers: { referer: page } });
      body = Buffer.from(await r.body());
    } catch (e) {
      console.error("request failed:", e.message);
    }
    // 2) Otherwise open the file in the page, as a reader clicking the link would.
    if (!body || !looksCsv(body)) {
      try {
        const [dl] = await Promise.all([
          p.waitForEvent("download", { timeout: 60000 }),
          p.evaluate((u) => { const a = document.createElement("a"); a.href = u; a.download = ""; document.body.appendChild(a); a.click(); }, url),
        ]);
        body = fs.readFileSync(await dl.path());
      } catch (e) {
        console.error("download failed:", e.message);
      }
    }
    if (!body || !looksCsv(body)) {
      const head = body ? body.subarray(0, 300).toString("utf8").replace(/\s+/g, " ") : "(nothing)";
      console.error(`Not a CSV from ${url}: ${head}`);
      process.exit(1);
    }
    fs.writeFileSync(out, body);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
