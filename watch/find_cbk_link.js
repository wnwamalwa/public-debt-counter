#!/usr/bin/env node
/**
 * Finds a file link on a CBK statistics page with a real (headless) browser.
 *
 *   node watch/find_cbk_link.js <page> <link-pattern> [search]
 *   e.g. node watch/find_cbk_link.js \
 *          'https://www.centralbank.go.ke/statistics/government-finance-statistics/?show=Public+Debt' \
 *          'Public(%20| )Debt\.csv' 'Public Debt'
 *
 * CBK's statistics pages (2026 redesign) no longer list their files in the
 * HTML: the page's own script fills a table after it loads. This opens the
 * page as a visitor's browser would, waits for the table, and prints the
 * first link whose file name is <digits>_<link-pattern> (the pattern is the
 * same extended regex check_cbk.sh uses). If the link is not on the first page
 * of the table, it types [search] into the table's Title filter, then pages
 * through the table. Prints nothing and exits 1 if no link is found.
 *
 * Called by check_cbk.sh when the plain HTML has no matching link.
 * CBK_TEST_DT_DIR (testing only): serve the DataTables scripts the page loads
 * from cdn.datatables.net from a local copy of the npm packages, for sandboxes
 * whose network blocks that CDN.
 */
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const [page, pattern, search] = process.argv.slice(2);
if (!page || !pattern) {
  console.error("usage: find_cbk_link.js <page> <link-pattern> [search]");
  process.exit(2);
}
const re = new RegExp(`/[0-9]+_${pattern}$`, "i");
const UA = "Mozilla/5.0 (compatible; KenyaDebtCounterBot/1.0; +https://kenyadebtcounter.vercel.app)";

(async () => {
  const browser = await chromium.launch();
  try {
    const ctx = await browser.newContext({ userAgent: UA });
    const p = await ctx.newPage();
    if (process.env.CBK_TEST_DT_DIR) {
      const dir = process.env.CBK_TEST_DT_DIR;
      await p.route("https://cdn.datatables.net/**", (route) => {
        const u = new URL(route.request().url()).pathname; // /1.13.6/js/jquery.dataTables.min.js, /buttons/2.4.1/js/...
        const file = u.startsWith("/buttons/")
          ? path.join(dir, `datatables.net-buttons-${u.split("/")[2]}`, "js", path.basename(u))
          : path.join(dir, `datatables.net-${u.split("/")[1]}`, "js", path.basename(u));
        if (fs.existsSync(file)) return route.fulfill({ body: fs.readFileSync(file), contentType: "application/javascript" });
        return route.fulfill({ body: "", contentType: u.endsWith(".css") ? "text/css" : "application/javascript" });
      });
    }
    await p.goto(page, { waitUntil: "domcontentloaded", timeout: 120000 });

    const links = () =>
      p.evaluate(() => [...document.querySelectorAll("a[href]")].map((a) => a.href));
    const match = async () => (await links()).map((h) => decodeURIComponent(h)).find((h) => re.test(h));

    // The table fills in after the page loads.
    await p.waitForSelector("#statistics-table tbody a[href], a[href$='.csv'], a[href$='.xlsx']", { timeout: 90000 }).catch(() => {});
    let found = await match();

    if (!found && search) {
      const filter = p.locator("#statistics-table .column-filter").first();
      if (await filter.count()) {
        await filter.fill(search);
        await p.waitForTimeout(4000);
        found = await match();
      }
    }
    // Page through the table (at most 40 pages).
    for (let k = 0; !found && k < 40; k++) {
      const next = p.locator(".dataTables_paginate .next:not(.disabled), .paginate_button.next:not(.disabled)").first();
      if (!(await next.count())) break;
      await next.click();
      await p.waitForTimeout(2500);
      found = await match();
    }
    if (!found) process.exit(1);
    process.stdout.write(found.replace(/ /g, "%20") + "\n");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
