"""
Kenya Debt Counter -> X (Twitter): post scheduled tweets with live figures.

How it works
  1. Reads the "x_posts" tab of the X posts Google Sheet (X_POSTS_SHEET_ID).
     Each row is one post you write in advance:
        post_at   when to post, Nairobi time, e.g. 2026-11-02 09:00
        text      the tweet, with {placeholders} for live figures (see below).
                  Several wordings: separate them with a line holding only ||,
                  or write @name to use the wordings under that name in
                  templates.json (counter, projection, per_person, since,
                  terms_real, service, maturity, lenders). The wording changes
                  each week, so a repeating post does not say the same thing.
        visual    counter | per_person | chart | terms | terms_real | service | maturity | lenders |
                  counter+chart | per_person+chart | none
                  (service: debt service in the latest fiscal year; maturity: when
                   the debt falls due, end June; both as on Chart 6 of the dashboard)
                  (terms_real: the same picture adjusted for inflation with the GDP
                   deflator, in today's prices)
                  (service, maturity, lenders, terms_real: the "how to read" notes
                   are under the chart; X_POSTS_NOTES=separate posts them as a
                   second picture in the same post instead)
                  (chart: the animated debt-trend chart as the post's own video;
                   terms: a picture of the debt by president, as on the
                   dashboard, with the total projected to 31 December)
                  (+chart: also reply with the debt-trend chart and the
                   dashboard link; +card is accepted as the same thing)
                  milestone | milestone_crossed | interest | cbk_week (render_extra.py):
                  the countdown to the next trillion, the trillion just passed,
                  where new borrowing goes (interest), and the latest CBK Weekly Bulletin
                  map | gauge | sectors | decade (render_world.py, render_cards.py):
                  the IMF world map zooming to Africa and the EAC, the present-value
                  gauge, interest against sector spending, and ten years ago vs today
        reply     optional: a reply posted under the post (a thread)
        poll      optional: 2-4 answers separated by |; the post is a poll and
                  `reply` (with the row's visual) goes under it when it closes
        reply_to  set by the job: the post a poll answer replies to
  python post.py --metrics  writes the last 14 days' results to the x_metrics tab
  The job also adds some rows itself (auto_rows): the milestone countdown and
  each new CBK Weekly Bulletin. X_POSTS_AUTO=off stops that.
        status    ready -> the job posts it. Anything else (draft, hold) is ignored.
        posted_at, post_url, note   filled in by the job
        repeat    (optional) weekly or fortnightly -> once the row has gone out (or
                  failed, or was missed), the job adds the same post again 7 or
                  14 days later as a new "ready" row. To stop the series, set that next
                  row's status to anything other than ready (e.g. stop).
  2. When a "ready" row is due, it fetches the live figures the website shows
     (kenyadebtcounter.vercel.app/api/debt/summary, falling back to Supabase),
     fills in the placeholders, renders the video if asked, and posts to X.
  3. Writes the result back to the sheet (posted / failed / missed + a note).

Placeholders
  {debt_total}        KSh 13.05 trillion
  {debt_total_full}   KSh 13,051,000,191,850
  {debt_per_person}   KSh 241,200
  {growth_per_second} KSh 38,370
  {growth_per_day}    KSh 3.32 billion
  {domestic}          KSh 7.37 trillion      {domestic_share}  56%
  {external}          KSh 5.68 trillion      {external_share}  44%
  {population}        54.1 million
  {debt_to_gdp}       63.4%   (public debt as a share of GDP, as on the dashboard)
  {date}              29 Oct 2026
  {time}              04:18 EAT  (when the post went out)
  {since_increase}    KSh 13.09 tn  net rise in total debt since the start of 2003 (X_POSTS_BASELINE_MONTH,
                                    end of Dec 2002); {since_times} = today / then, e.g. "22 times"
  {since_from}        KSh 0.63 tn   total debt at the end of 2002
  {since_to}          KSh 13.72 tn  total debt now
  {since_per_year}    KSh 0.55 tn   average rise per year since then
  {projection_year_end}  KSh 13.91 trillion  total by 31 Dec at today's rate (as on the home page)
  {added_by_year_end}    KSh 197 billion    added between now and then
  {year_end}             31 Dec 2026        {days_to_year_end}  56
  {ruto_added}  {ruto_per_year}      KSh 5.01 tn, KSh 1,199 bn: debt added under each
  {uhuru_added} {uhuru_per_year}     president and the average a year, as in "Debt by
  {kibaki_added} {kibaki_per_year}   president" on the dashboard (to today for Ruto)
  {ruto_added_real} {ruto_per_year_real} ... {kibaki_per_year_real}  the same, adjusted for
                      inflation with the GDP deflator (deflator.py); {prices_year} = 2026
  service visual:  {service_fy} {service_total} {service_principal} {service_interest}
                   {service_interest_share} {service_domestic_share} {service_pct_gdp}
                   {service_pct_revenue} {service_per_100}
  lenders visual:  {lenders_as_of} {lenders_fy} {lenders_total} {dom_total} {ext_total} {dom_share}
                   {ext_share} {banks} {banks_share} {pensions} {ida} {isb} {china} {usd_share}
  maturity visual (trend): {mat_fy} {mat_end} {mat_lt1} {mat_lt1_from} {mat_from_fy} {mat_within5}
                   {due1y_gdp} {due1y_gdp_low} {due1y_low_fy} {due1y_dom_gdp} {due1y_dom_from}
                   {atm_total} {atm_domestic} {principal_due} {principal_due_fy}
  {link}              the counter page about the post's subject, e.g.
                      https://kenyadebtcounter.vercel.app/c/debt-service?utm_source=x&utm_medium=social&utm_campaign=service&utm_content=20261029
                      (see PAGE_FOR; clickable; X charges more for posts with a link)

Safeguards
  - Only rows marked "ready" are posted, at most MAX_POSTS_PER_RUN per run.
  - A row more than MISSED_AFTER_HOURS late is marked "missed", not posted.
  - Figures must pass sanity checks (positive, within plausible ranges), or
    nothing is posted and the row is marked "failed" with the reason.
  - The filled-in text must fit X's 280-character limit.
  - The row is set to "posting" before the call, so a re-run never double-posts.
  - DRY_RUN=true renders and prints everything but posts and writes nothing.

Environment
  X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET   (OAuth 1.0a)
  X_POSTS_SHEET_ID, GSHEET_SERVICE_ACCOUNT_FILE (path to the service-account JSON)
  SUPABASE_URL, SUPABASE_SERVICE_ROLE  (fallback only)
  DRY_RUN, ONLY_ROW (post one sheet row now, ignoring its time; with DRY_RUN, 'ready' checks every
  ready row), LOCAL_CSV, SUMMARY_JSON_FILE (testing)
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import warnings
warnings.filterwarnings("ignore", message=".*OpenSSL.*")  # harmless on older macOS Python
import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from render_video import add_end_card, render  # noqa: E402
from render_chart import render_chart_video  # noqa: E402
from render_terms import append_notes, notes_picture, render_terms_chart, rows_with_live, term_stats  # noqa: E402
import cpi as cpi_mod  # noqa: E402
import deflator as defl_mod  # noqa: E402
import render_wed  # noqa: E402
import render_fri  # noqa: E402
import render_assistant  # noqa: E402
import render_extra  # noqa: E402
import render_world  # noqa: E402
import render_cards  # noqa: E402
import budget  # noqa: E402
import notes as notes_mod  # noqa: E402
import tiktok  # noqa: E402
from render_tiktok import render_vertical  # noqa: E402

EAT = timezone(timedelta(hours=3))
SITE = "https://kenyadebtcounter.vercel.app"
LINK_BASE = os.getenv("X_POSTS_LINK", f"{SITE}/?utm_source=x")
SITE_HOST = SITE.split("//", 1)[-1]
# The site link stays in the post's own text, as a live link readers can click
# (on a picture or video it is only printed, not clickable). A post too long
# for 280 characters keeps the link and moves other text to a reply.
# X_POSTS_LINK_IN_REPLY=true moves the link to a reply instead (X shows posts
# with links to fewer people); it is off unless that variable is set.
LINK_IN_REPLY = os.getenv("X_POSTS_LINK_IN_REPLY", "false").lower() in ("true", "1", "yes")
# Every chart comes with "how to read" notes (notes.py): under a picture, or in a
# reply under a video. X_POSTS_HOWTO_REPLY=false skips the reply under videos.
HOW_TO_REPLY = os.getenv("X_POSTS_HOWTO_REPLY", "true").lower() in ("true", "1", "yes")
# Videos end with a short "Live figure: kenyadebtcounter.vercel.app" card.
END_CARD = os.getenv("X_POSTS_END_CARD", "true").lower() in ("true", "1", "yes")
# Debt "since the 2022 election" is measured from this month's figure in the history.
BASELINE_MONTH = os.getenv("X_POSTS_BASELINE_MONTH", "2002-12")  # end Dec 2002 = the start of 2003
# Text of the automatic reply for "+chart" visuals, posted with the
# animated debt-trend chart (render_chart.py) under the video.
CARD_REPLY = os.getenv("X_POSTS_CARD_REPLY",
                       "Since 2003, Kenya's public debt has risen from {since_from} to {since_to}, about "
                       "{since_times} its 2003 level: a net increase of {since_increase}, approximately "
                       "{since_per_year} a year, without accounting for inflation.\n\nFor more insights, visit 👉 {link}")
# Each post links to the page on the counter about what it says, not just the
# home page: a debt-service post to the debt-service chart, a per-person post
# to the per-person page, and so on. Chart links (/c/<chart>) give X a preview
# card of that chart and forward to it on the Explore page. Chosen by the
# row's template (@name), then its visual, then words in the post, else home.
# Kiswahili posts (templates ending _sw) go to the Kiswahili page where there
# is one. X_POSTS_LINK, if set, still sends every post to that one address.
PAGE_FOR = {
    "counter": "/", "projection": "/", "milestone": "/", "milestone_1": "/", "milestone_crossed": "/",
    "map": "/",  # the world map of debt-to-GDP is on the home page
    "per_person": "/kenya-debt-per-person", "poll_per_person": "/kenya-debt-per-person",
    "poll_per_person_answer": "/kenya-debt-per-person",
    "chart": "/c/nominal", "since": "/c/nominal",
    "terms": "/kenya-debt-by-president", "terms_real": "/kenya-debt-by-president",
    "service": "/c/debt-service", "maturity": "/c/debt-service",
    "lenders": "/explore/what-is-it-made-of",
    "interest": "/c/borrowing", "interest_reply": "/c/borrowing",
    "cbk_week": "/how-much-does-kenya-owe",
    "gauge": "/c/thresholds", "sectors": "/c/interest-cost", "decade": "/c/compare",
    "assistant": "/assistant",
}
PAGE_FOR_WORDS = [  # for rows written without a template or a visual
    (r"eurobond", "/kenya-eurobonds"),
    (r"per person|each kenyan|every kenyan|kila mkenya|kwa kila mtu", "/kenya-debt-per-person"),
    (r"president|\bruto\b|uhuru|kibaki|\bmoi\b|\brais\b", "/kenya-debt-by-president"),
    (r"count(?:y|ies)|kaunti", "/explore/debt-and-counties"),
    (r"interest|debt service|repay|\briba\b|ulipaji", "/c/debt-service"),
    (r"deficit|nakisi", "/c/deficit"),
    (r"of gdp|debt-to-gdp|pato la taifa", "/kenya-debt-to-gdp"),
    (r"ask (?:the )?(?:fiscal )?assistant|\bask ai\b|uliza ai", "/assistant"),
]
SW_PAGES = {"/", "/kenya-debt-per-person", "/kenya-debt-by-president", "/how-much-does-kenya-owe",
            "/kenya-debt-to-gdp", "/kenya-eurobonds", "/assistant", "/explore"}


def page_link(text: str, visual: str, now: datetime) -> str:
    """The counter page a post links to, with tracking tags (see PAGE_FOR)."""
    day = now.astimezone(EAT).strftime("%Y%m%d")
    if os.getenv("X_POSTS_LINK"):
        return f"{LINK_BASE}{'&' if '?' in LINK_BASE else '?'}utm_content={day}"
    t = (text or "").strip()
    tmpl = t[1:].strip().lower() if t.startswith("@") and "\n" not in t else ""
    sw = tmpl.endswith("_sw")
    base = tmpl[:-3] if sw else tmpl
    vis = (visual or "").strip().lower().split("+")[0]
    path = PAGE_FOR.get(base) or PAGE_FOR.get(vis)
    if not path:
        low = t.lower()
        path = next((p for pat, p in PAGE_FOR_WORDS if re.search(pat, low)), "/")
    if sw and (path in SW_PAGES or path.startswith("/explore/")):
        path = "/sw" + ("" if path == "/" else path)
    tag = base or vis or "post"
    return f"{SITE}{path}?utm_source=x&utm_medium=social&utm_campaign={tag}&utm_content={day}"


VISUALS = ("counter", "per_person", "chart", "terms", "terms_real", "service", "maturity", "lenders", "counter+chart", "per_person+chart",
           "milestone", "milestone_crossed", "interest", "cbk_week", "map", "gauge", "sectors", "decade",
           "assistant", "counter+card", "per_person+card", "none", "")  # +card = +chart (older name)
API_HISTORY = f"{SITE}/api/debt/historical"  # monthly total / domestic / external, newest first
API_SUMMARY = f"{SITE}/api/debt/summary"
API_SERVICE = f"{SITE}/api/debt/service"  # debt service by fiscal year (APDR)
API_INPUTS = f"{SITE}/api/debt/site-inputs"  # hand-entered report figures (maturity)
API_RATIO = f"{SITE}/api/debt/ratio"  # last row = today's live debt-to-GDP
X_API = os.getenv("X_API_BASE", "https://api.x.com")
SHEET_TAB = "x_posts"
HEADERS = ["post_at", "text", "visual", "status", "posted_at", "post_url", "note"]
# Added to the tab automatically if missing. tiktok = yes also sends the counter
# video to TikTok; reply = text posted as a reply under the post (a thread).
# poll = 2-4 answers separated by |: the post is a poll (no picture; X does not
# allow both) and, when it closes, the job posts `reply` under it, with the
# row's visual as the answer card. reply_to = the post a row replies to (set by
# the job for poll answers).
OPTIONAL = ["repeat", "tiktok", "reply", "poll", "reply_to"]
POLL_HOURS = float(os.getenv("X_POSTS_POLL_HOURS", "24"))
# Posts the job adds to the sheet by itself (see auto_rows): "milestone" (the
# countdown to the next trillion at 30, 7 and 1 days, and the crossing) and
# "cbk" (each new CBK Weekly Bulletin). X_POSTS_AUTO=off turns them all off.
AUTO = {a.strip() for a in os.getenv("X_POSTS_AUTO", "milestone,cbk").lower().split(",") if a.strip()} - {"off", "none"}
# Clear of the planned slots (08:30, 12:30, 18:30-19:30) by three hours or more.
AUTO_TIMES = {"milestone": "15:30", "cbk": "10:00"}  # Nairobi time the automatic posts go out
MILESTONE_STAGES = (30, 7, 1)  # days before the next trillion
MAX_POSTS_PER_RUN = int(os.getenv("MAX_POSTS_PER_RUN", "2"))
MISSED_AFTER_HOURS = float(os.getenv("MISSED_AFTER_HOURS", "12"))
DRY_RUN = os.getenv("DRY_RUN", "false").lower() in ("true", "1", "yes")
ONLY_ROW = os.getenv("ONLY_ROW", "").strip().lower()
# ONLY_ROW=ready with DRY_RUN: check every ready row now, whatever its time
# (renders and fills each one, posts nothing), to test the rows ahead.
CHECK_ALL = ONLY_ROW == "ready" and DRY_RUN
if CHECK_ALL:
    MAX_POSTS_PER_RUN = 1000
OUT_DIR = Path(os.getenv("OUT_DIR", "x-posts-out"))


def log(msg: str) -> None:
    print(msg, flush=True)


def summary_line(msg: str) -> None:
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(msg + "\n")


# ---------------------------------------------------------------- figures
def fetch_figures() -> dict:
    if os.getenv("SUMMARY_JSON_FILE"):
        s = json.loads(Path(os.environ["SUMMARY_JSON_FILE"]).read_text())
        return figures_from_summary(s, source="local file")
    try:
        r = requests.get(API_SUMMARY, timeout=30, headers={"User-Agent": "kdc-x-posts"})
        r.raise_for_status()
        return figures_from_summary(r.json(), source=API_SUMMARY)
    except Exception as e:  # fall back to Supabase, same maths as the website
        log(f"Website summary unavailable ({e}); using Supabase.")
        return figures_from_supabase()


def fetch_gdp() -> float | None:
    """Today's nominal GDP as the dashboard uses it for debt-to-GDP: the last
    (live) row of /api/debt/ratio, falling back to Supabase df_gdp_metrics
    (gdp + gps_gdp x seconds since its date). None if neither is available."""
    if os.getenv("GDP_VALUE"):  # testing
        return float(os.environ["GDP_VALUE"])
    if os.getenv("SUMMARY_JSON_FILE"):
        return None
    try:
        r = requests.get(API_RATIO, timeout=30, headers={"User-Agent": "kdc-x-posts"})
        r.raise_for_status()
        rows = r.json().get("data") or []
        gdp = float(rows[-1]["gdp"]) if rows and rows[-1].get("gdp") else None
        if gdp:
            return gdp
    except Exception as e:
        log(f"Website debt-to-GDP unavailable ({e}); trying Supabase.")
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE") or os.environ.get("SUPABASE_API", "")
    if not url or not key:
        return None
    try:
        h = {"apikey": key, "Authorization": f"Bearer {key}"}
        r = requests.get(f"{url}/rest/v1/df_gdp_metrics?select=*&order=date.desc&limit=1", headers=h, timeout=30)
        r.raise_for_status()
        row = r.json()[0]
        s = max(0.0, (datetime.now(timezone.utc) - parse_eat(row["date"])).total_seconds())
        return float(row["gdp"]) + float(row.get("gps_gdp") or 0) * s
    except Exception as e:
        log(f"GDP unavailable from Supabase too ({e}).")
        return None


def add_gdp(f: dict) -> None:
    """Adds f['debt_to_gdp'] (per cent), or None if GDP is missing or implausible."""
    gdp = fetch_gdp()
    ratio = f["total"] / gdp * 100 if gdp else None
    if ratio is not None and not 20 <= ratio <= 200:
        log(f"Debt-to-GDP {ratio:.1f}% looks wrong; leaving it out.")
        ratio = None
    f["gdp"], f["debt_to_gdp"] = gdp, ratio


def since_baseline(history: list[dict] | None, f: dict, now: datetime) -> dict:
    """Net change in total debt since the BASELINE_MONTH figure (end of December 2002 by
    default, i.e. since the start of 2003), the average per year and the multiple."""
    keys = ("since_increase", "since_from", "since_to", "since_per_year", "since_times")
    row = None
    for r in history or []:
        if str(r.get("date", ""))[:7] == BASELINE_MONTH and r.get("total") is not None:
            row = r
            break
    if not row:
        return dict.fromkeys(keys)
    start = float(row["total"])
    # A monthly figure is the stock at the END of that month (e.g. the August 2022
    # row is "as at end of August 2022", KSh 8,663.20 bn in the Treasury bulletin),
    # so the years are counted from the last day of the month.
    y, m = int(row["date"][:4]), int(row["date"][5:7])
    d0 = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=EAT) - timedelta(days=1)
    years = (now - d0).total_seconds() / (365.25 * 86400)
    inc = f["total"] - start
    return {
        "since_increase": f"KSh {inc / 1e12:.2f} tn",
        "since_from": f"KSh {start / 1e12:.2f} tn",
        "since_to": f"KSh {f['total'] / 1e12:.2f} tn",
        "since_per_year": f"KSh {inc / years / 1e12:.2f} tn" if years > 0.5 else None,
        "since_times": f"{f['total'] / start:.0f} times" if start > 0 else None,
    }


def live_row(f: dict, now: datetime) -> dict | None:
    if not (f.get("domestic") and f.get("external")):
        return None
    return {"date": now.astimezone(EAT).strftime("%Y-%m-%d"), "total": f["total"],
            "domestic": f["domestic"], "external": f["external"]}


def terms_values(history: list[dict] | None, f: dict, now: datetime) -> dict:
    """Debt added under each president and the average a year (as on the dashboard)."""
    keys = [f"{n}_{k}" for n in ("ruto", "uhuru", "kibaki") for k in ("added", "per_year")]
    out = {k: None for k in keys}
    if not history:
        return out
    try:
        for t in term_stats(rows_with_live(history, live_row(f, now))):
            n = t["label"].lower()
            if f"{n}_added" in out:
                out[f"{n}_added"] = f"KSh {t['added'] / 1e12:.2f} tn"
                out[f"{n}_per_year"] = f"KSh {t['per_year'] / 1e9:,.0f} bn"
    except Exception as e:
        log(f"Debt by president unavailable ({e}).")
    return out


REAL_KEYS = [f"{n}_{k}_real" for n in ("ruto", "uhuru", "kibaki") for k in ("added", "per_year")] + ["prices_year", "prices_month", "kibaki_why_real"]


def _bn(x: float) -> str:
    return f"{'−' if x < 0 else ''}KSh {abs(x) / 1e9:,.0f} bn"


def _tn(x: float) -> str:
    return f"{'−' if x < 0 else ''}KSh {abs(x) / 1e12:.2f} tn"


def real_terms(history: list[dict] | None, f: dict, now: datetime) -> dict | None:
    """Debt by president in today's prices, adjusted with the GDP deflator: the
    values for the text, the deflator for the picture and the notes under it.
    The CPI version is worked out too, for comparison in the notes."""
    if not history:
        return None
    today = now.astimezone(EAT).date()
    index, info = defl_mod.monthly_deflator(today)
    deflate = defl_mod.deflator(index)
    rows = rows_with_live(history, live_row(f, now))
    real = [{"date": r["date"], **{k: deflate(r["date"], r[k]) for k in ("total", "domestic", "external")}}
            for r in rows]
    nom = {t["label"]: t for t in term_stats(rows)}
    rl = {t["label"]: t for t in term_stats(real)}
    cpi_rl = {}
    try:
        cpi, latest, _ = cpi_mod.monthly_cpi()
        cd = cpi_mod.deflator(cpi, latest)
        cpi_rl = {t["label"]: t for t in term_stats(
            [{"date": r["date"], "total": cd(r["date"], r["total"])} for r in rows])}
    except Exception as e:
        cpi = None
        log(f"CPI comparison unavailable ({e}).")
    year = today.year
    last, growth = info["last_year"], info["growth"]
    # prices_month: the old placeholder (CPI, "Oct 2026"); now the deflator's year.
    v = {"prices_year": str(year), "prices_month": str(year),
         "kibaki_why_real": "Kibaki's is small because prices roughly tripled in his term, while debt grew in shillings of the day."}
    for n in ("Ruto", "Uhuru", "Kibaki"):
        if n in rl:
            v[f"{n.lower()}_added_real"] = _tn(rl[n]["added"])
            v[f"{n.lower()}_per_year_real"] = _bn(rl[n]["per_year"])
    kib_n, kib_r, ruto_n, ruto_r = nom.get("Kibaki"), rl.get("Kibaki"), nom.get("Ruto"), rl.get("Ruto")
    notes = [
        f"Every month's debt is shown in {year} prices, using Kenya's GDP deflator: the price level of everything "
        "produced in the economy (nominal GDP divided by real GDP). It removes the effect of rising prices, so "
        "debt from different years can be compared.",
        "Why the GDP deflator and not consumer prices (CPI): the government repays its debt from taxes and other "
        "revenue, which grow with prices across the whole economy, i.e. with nominal GDP, not only with what "
        "households pay. The GDP deflator is the standard measure for public debt and is consistent with debt-to-GDP. "
        "CPI covers household spending only and moves more with food and fuel prices."
        + (f" With CPI the yearly figures would be Kibaki {_bn(cpi_rl['Kibaki']['per_year'])}, "
           f"Uhuru {_bn(cpi_rl['Uhuru']['per_year'])} and Ruto {_bn(cpi_rl['Ruto']['per_year'])}."
           if all(k in cpi_rl for k in ("Kibaki", "Uhuru", "Ruto")) else ""),
        "Net increase = debt in today's prices when a president left office (Ruto: today) minus debt in today's "
        "prices when he took office; per year = that divided by the years in office. Moi is not assessed: the "
        "monthly data start in 1999, partway through his term.",
    ]
    if kib_n and kib_r:
        notes.append(
            f"Kibaki: debt rose from {_tn(kib_n['from_total'])} to {_tn(kib_n['to_total'])} in shillings of the day, "
            f"but prices in the economy roughly tripled over his term, so in today's prices it was almost "
            f"unchanged ({_tn(kib_r['added'])}).")
    if ruto_n and ruto_r:
        notes.append(
            f"Ruto: the {_tn(ruto_n['from_total'])} he inherited in September 2022 is about "
            f"{_tn(ruto_r['from_total'])} in today's prices, so the real rise is {_tn(ruto_r['added'])}, not "
            f"{_tn(ruto_n['added'])}.")
    notes.append(
        "Not adjusted for inflation, the net increases are: "
        + ", ".join(f"{n} {_tn(nom[n]['added'])} ({_bn(nom[n]['per_year'])} a year)"
                    for n in ("Kibaki", "Uhuru", "Ruto") if n in nom) + ".")
    notes.append(
        f"Caveats: KNBS publishes the GDP deflator once a year; the latest is for {last}. After mid-{last} it is "
        f"assumed to keep rising at {last}'s rate ({growth * 100:.1f}% a year) until KNBS publishes {last + 1}, so "
        "the latest figures, and Ruto's most of all, are provisional. The figures still include exchange-rate "
        "effects on foreign debt. The projection to 31 December is at today's prices.")
    notes.append("Prices: KNBS GDP deflator via the World Bank (NY.GDP.DEFL.ZS); CPI for the comparison: KNBS via "
                 "the World Bank and CBK monthly inflation.")
    log(f"Inflation adjustment: GDP deflator ({info['source']}), last published {last}, then +{growth * 100:.1f}% a year.")
    return {"values": v, "deflate": deflate, "year": year, "notes": notes, "index": index, "info": info, "cpi": cpi}


SERVICE_KEYS = ["service_fy", "service_total", "service_principal", "service_interest", "service_interest_share",
                "service_domestic_share", "service_pct_gdp", "service_pct_revenue", "service_per_100"]
MATURITY_KEYS = ["mat_fy", "mat_end", "mat_lt1", "mat_lt1_from", "mat_from_fy", "mat_within5", "mat_ge10",
                 "due1y_gdp", "due1y_gdp_low", "due1y_low_fy", "due1y_dom_gdp", "due1y_dom_from", "due_from_fy",
                 "atm_total", "atm_domestic", "principal_due", "principal_due_fy"]


def _get_json(url: str) -> dict:
    r = requests.get(url, timeout=60, headers={"User-Agent": "kdc-x-posts"})
    r.raise_for_status()
    j = r.json()
    if j.get("success") is False:
        raise RuntimeError(j.get("error") or "the site returned no data")
    return j.get("data", j)


def wednesday_data(rows: list[dict]) -> dict:
    """Debt service / maturity figures, fetched only when a due row needs them."""
    out = {"values": {k: None for k in SERVICE_KEYS + MATURITY_KEYS}, "service": None, "inputs": None, "errors": {}}
    need = lambda name, keys: any((r.get("visual") or "").strip().lower() == name
                                  or any("{" + k + "}" in r.get("text", "") for k in keys) for r in rows)
    if need("service", SERVICE_KEYS):
        try:
            years = [y for y in _get_json(API_SERVICE)["years"] if y.get("total")]
            out["service"] = sorted(years, key=lambda y: y["fy_start"])[-1]
            out["values"].update(render_wed.service_values(out["service"]))
        except Exception as e:
            out["errors"]["service"] = f"debt service figures unavailable ({e})"
    if need("maturity", MATURITY_KEYS):
        try:
            out["inputs"] = _get_json(API_INPUTS)["rows"]
            d = render_wed.maturity_data(out["inputs"])
            if not d:
                raise RuntimeError("no maturity figures in the site inputs")
            out["values"].update(render_wed.maturity_values(d))
        except Exception as e:
            out["errors"]["maturity"] = f"maturity figures unavailable ({e})"
    return out


SW_MONTHS = ["Januari", "Februari", "Machi", "Aprili", "Mei", "Juni", "Julai", "Agosti", "Septemba", "Oktoba",
             "Novemba", "Desemba"]


def sw_date(d) -> str:
    return f"{d.day} {SW_MONTHS[d.month - 1]} {d.year}"


def sw_values(f: dict, values: dict, now: datetime) -> dict:
    """Kiswahili versions of the figures written in words ({..._sw})."""
    local = now.astimezone(EAT)
    year_end = datetime(local.year, 12, 31, 23, 59, 59, tzinfo=EAT)
    proj = f["total"] + f["gps"] * max(0.0, (year_end - now).total_seconds())
    m = render_extra.milestone(f["total"], f["gps"], now)
    days = m["days"]
    return {
        "debt_total_sw": f"KSh trilioni {f['total'] / 1e12:.2f}",
        "projection_year_end_sw": f"KSh trilioni {proj / 1e12:.2f}",
        "year_end_sw": f"tarehe 31 Desemba {local.year}",
        "date_sw": sw_date(local),
        "milestone_target_sw": f"KSh trilioni {m['target_tn']}",
        "milestone_to_go_sw": f"KSh bilioni {m['to_go'] / 1e9:,.0f}",
        "milestone_days_sw": "chini ya siku moja" if days < 1 else ("takriban siku 1" if days < 1.5 else f"takriban siku {days:.0f}"),
        "milestone_date_sw": sw_date(m["date"].astimezone(EAT)) if m["date"] else None,
    }


P3_KEYS = {
    "map": ["imf_year", "imf_kenya", "world_rank", "world_n", "africa_rank", "africa_n", "eac_rank", "eac_n",
            "world_avg", "africa_avg", "africa_top"],
    "gauge": ["pv_value", "pv_period", "pv_limit", "pv_gap", "pv_word", "dsa_n", "dsa_above_n", "dsa_above",
              "dsa_below", "dsa_ext_gdp", "dsa_ext_exports", "dsa_service_exports", "dsa_service_revenue", "dsa_period"],
    "sectors": ["sectors_fy", "sectors_interest", "top_sector", "top_sector_value", "others_combined", "others_n"],
    "decade": ["decade_label", "decade_then", "decade_now", "decade_times", "decade_gdp_then", "decade_gdp_now"],
}


def phase3_data(rows: list[dict], f: dict, now: datetime) -> dict:
    """Figures for the map, gauge, sectors and decade posts, fetched only when a due row needs them."""
    out = {"values": {k: None for ks in P3_KEYS.values() for k in ks}, "errors": {}}
    need = lambda name: any((r.get("visual") or "").strip().lower() == name
                            or any("{" + k + "}" in (r.get("text", "") + r.get("reply", "")) for k in P3_KEYS[name])
                            or re.search(r"@" + name + r"\b", r.get("text", "") + r.get("reply", ""))
                            for r in rows)
    pct = lambda v: f"{v:.0f}%" if v is not None else None
    if need("map"):
        try:
            data = render_world.fetch("world/debt-gdp")
            st = render_world.map_stats(data)
            out["map"] = data
            out["values"].update({
                "imf_year": st["year"], "imf_kenya": f"{st['kenya']:.1f}%",
                "world_rank": f"#{st['world_rank']}", "world_n": str(st["world_n"]),
                "africa_rank": f"#{st['africa_rank']}", "africa_n": str(st["africa_n"]),
                "eac_rank": f"#{st['eac_rank']}", "eac_n": str(st["eac_n"]),
                "world_avg": pct(st["world_avg"]), "africa_avg": pct(st["africa_avg"]),
                "africa_top": f"{st['africa_top']['name']} ({st['africa_top']['value']:.0f}%)"})
        except Exception as e:
            out["errors"]["map"] = f"IMF debt figures unavailable ({e})"
    if need("gauge"):
        try:
            g = render_world.gauge_data(render_world.fetch("debt/thresholds"))
            out["gauge"] = g
            gap = g["value"] - g["limit"]
            out["values"].update({"pv_value": f"{g['value']:.1f}%", "pv_period": g["period"],
                                  "pv_limit": f"{g['limit']:g}%", "pv_gap": f"{abs(gap):.1f} points",
                                  "pv_word": "above" if gap >= 0 else "below"})
            # All five IMF-World Bank debt sustainability indicators
            inds = g.get("indicators") or []
            if len(inds) > 1:
                lab = render_world.DSA_LABELS
                def join(xs):
                    # "external debt service 26.6% of exports (limit 15%) and 22.6% of revenue
                    # (limit 18%)": a name is not repeated for the next indicator with the same one.
                    parts, prev = [], None
                    for i in xs:
                        name, of = lab[i["key"]][1], lab[i["key"]][2]
                        parts.append(("" if name == prev else name + " ") + f"{i['value']:.1f}% {of} (limit {i['limit']:g}%)")
                        prev = name
                    return ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1] if parts else ""
                by = {i["key"]: i for i in inds}
                fig = lambda k: (f"{by[k]['value']:.1f}%" if k in by else None)
                out["values"].update({
                    "dsa_n": str(len(inds)),
                    "dsa_above_n": str(sum(1 for i in inds if i["value"] > i["limit"])),
                    "dsa_above": join([i for i in inds if i["value"] > i["limit"]]) or "none",
                    "dsa_below": join([i for i in inds if i["value"] <= i["limit"]]) or "none",
                    "dsa_ext_gdp": fig("external_debt_to_gdp"), "dsa_ext_exports": fig("external_debt_to_exports"),
                    "dsa_service_exports": fig("external_service_to_exports"),
                    "dsa_service_revenue": fig("external_service_to_revenue"),
                    "dsa_period": next((i["period"] for i in inds if not i["pv"]), g["period"]),
                })
        except Exception as e:
            out["errors"]["gauge"] = f"present-value debt figure unavailable ({e})"
    if need("sectors"):
        comp = budget.SPENDING_COMPARISON
        interest, src = comp["interest"], comp["source"].split(" (")[0] + " (Table 3.5)"
        try:  # the Treasury's interest bill for the same year, as the website's ribbon does
            yrs = [y for y in _get_json(API_SERVICE)["years"] if y.get("fy_start") == comp["fy_start"] and y.get("interest")]
            if yrs:
                interest, src = yrs[-1]["interest"], f"National Treasury, Annual Public Debt Report {comp['fy']}"
        except Exception as e:
            log(f"Treasury interest bill unavailable ({e}); using the Controller of Budget's.")
        secs = sorted(comp["sectors"], key=lambda x: -x[1])
        out["sectors"] = (interest, src, comp)
        out["values"].update({"sectors_fy": comp["fy"], "sectors_interest": f"KSh {interest / 1e9:,.0f} billion",
                              "top_sector": secs[0][0].lower(), "top_sector_value": f"KSh {secs[0][1] / 1e9:,.0f} billion",
                              "others_combined": f"KSh {sum(v for _, v in secs[1:]) / 1e9:,.0f} billion",
                              "others_n": str(len(secs) - 1)})
    if need("decade"):
        try:
            ratio = _get_json(API_RATIO)
            local = now.astimezone(EAT)
            y, m = (local.year - 10, local.month - 1) if local.month > 1 else (local.year - 11, 12)
            then = next(r for r in ratio if r["date"].startswith(f"{y}-{m:02d}"))
            cur = dict(ratio[-1])
            then = dict(then, label=datetime(y, m, 1).strftime("%b %Y"))
            cur["label"] = "Today"
            out["decade"] = (then, cur)
            out["values"].update({"decade_label": then["label"], "decade_then": f"KSh {then['total'] / 1e12:.2f} trillion",
                                  "decade_now": f"KSh {cur['total'] / 1e12:.2f} trillion",
                                  "decade_times": f"{cur['total'] / then['total']:.1f} times",
                                  "decade_gdp_then": f"{then['debt_to_gdp']:.1f}%",
                                  "decade_gdp_now": f"{cur['debt_to_gdp']:.1f}%"})
        except Exception as e:
            out["errors"]["decade"] = f"debt ten years ago unavailable ({e})"
    return out


def projection_point(f: dict, now: datetime) -> dict:
    local = now.astimezone(EAT)
    year_end = datetime(local.year, 12, 31, 23, 59, 59, tzinfo=EAT)
    left = max(0.0, (year_end - now).total_seconds())
    return {"date": f"{local.year}-12-31", "total": f["total"] + f["gps"] * left}


def fetch_history() -> list[dict]:
    """Monthly debt history (date, total, domestic, external in KSh) for the chart:
    the site's /api/debt/historical, falling back to Supabase df_debt_historical."""
    if os.getenv("HISTORY_JSON_FILE"):  # testing: a list of rows, or the site's debt-data.json
        d = json.loads(Path(os.environ["HISTORY_JSON_FILE"]).read_text())
        return d["history"] if isinstance(d, dict) and "history" in d else d.get("data", d) if isinstance(d, dict) else d
    try:
        r = requests.get(API_HISTORY, timeout=60, headers={"User-Agent": "kdc-x-posts"})
        r.raise_for_status()
        rows = r.json().get("data") or []
        if rows:
            return rows
    except Exception as e:
        log(f"Website debt history unavailable ({e}); trying Supabase.")
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE") or os.environ.get("SUPABASE_API", "")
    if not url or not key:
        raise RuntimeError("debt history unavailable from the website, and Supabase is not configured")
    h = {"apikey": key, "Authorization": f"Bearer {key}"}
    out: dict[str, dict] = {}
    for offset in range(0, 50_000, 1000):
        r = requests.get(f"{url}/rest/v1/df_debt_historical?select=id,date,debt_dom,debt_ext,debt_ttl"
                         f"&order=date.asc,id.asc&limit=1000&offset={offset}", headers=h, timeout=60)
        r.raise_for_status()
        batch = r.json()
        for b in batch:  # later rows (higher id) win, as on the site
            if None not in (b.get("debt_dom"), b.get("debt_ext"), b.get("debt_ttl")):
                d = str(b["date"])[:10]
                out[d] = {"date": d, "domestic": b["debt_dom"], "external": b["debt_ext"], "total": b["debt_ttl"]}
        if len(batch) < 1000:
            break
    return list(out.values())


def figures_from_summary(s: dict, source: str) -> dict:
    s = s.get("data", s) if isinstance(s.get("data"), dict) else s  # site wraps it as { success, data }
    return {
        "total": float(s["totalDebt"]),
        "gps": float(s["increasePerSecond"]),
        "per_person": float(s["debtPerCapita"]),
        "population": float(s.get("population") or 0),
        "domestic": float(s.get("domesticDebt") or 0),
        "external": float(s.get("externalDebt") or 0),
        "as_of": s.get("asOf"),
        "source": source,
    }


def parse_eat(v: str) -> datetime:
    # Google Sheets turns "2026-11-09 09:00" into a date and shows it as
    # "2026-11-09 9:00" or "2026-11-09 9:00:00": accept those too.
    m = re.fullmatch(r"\s*(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?\s*", v)
    if m:
        y, mo, d, h, mi, sec = (int(x) if x else 0 for x in m.groups())
        return datetime(y, mo, d, h, mi, sec, tzinfo=EAT)
    v = v.strip().replace(" ", "T")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        v += "T00:00:00"
    if not re.search(r"(Z|[+-]\d{2}:?\d{2})$", v):
        v += "+03:00"
    return datetime.fromisoformat(v.replace("Z", "+00:00"))


def figures_from_supabase() -> dict:
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE") or os.environ.get("SUPABASE_API", "")
    if not url or not key:
        raise RuntimeError("Could not read the live figures from the website, and SUPABASE_URL / SUPABASE_SERVICE_ROLE are not set for the fallback.")
    h = {"apikey": key, "Authorization": f"Bearer {key}"}

    def latest(table: str) -> dict:
        r = requests.get(f"{url}/rest/v1/{table}?select=*&order=date.desc&limit=1", headers=h, timeout=30)
        r.raise_for_status()
        rows = r.json()
        if not rows:
            raise RuntimeError(f"{table} is empty")
        return rows[0]

    now = datetime.now(timezone.utc)
    c, g, p = latest("df_debt_current"), latest("df_debt_growth_per_sec"), latest("df_pop_metrics")
    s = max(0.0, (now - parse_eat(c["date"])).total_seconds())
    sp = max(0.0, (now - parse_eat(p["date"])).total_seconds())
    total = float(c["debt_ttl"]) + float(g["gps_ttl"]) * s
    pop = float(p["pop"]) + float(p.get("gps_pop") or 0) * sp
    return {
        "total": total,
        "gps": float(g["gps_ttl"]),
        "per_person": total / pop if pop else 0,
        "population": pop,
        "domestic": float(c["debt_dom"]) + float(g["gps_dom"]) * s,
        "external": float(c["debt_ext"]) + float(g["gps_ext"]) * s,
        "as_of": now.isoformat(),
        "source": "Supabase",
    }


def check_figures(f: dict) -> None:
    problems = []
    if not 5e12 <= f["total"] <= 60e12:
        problems.append(f"total debt {f['total']:,.0f} is outside KSh 5-60 trillion")
    if not 0 < f["gps"] < 1e6:
        problems.append(f"growth per second {f['gps']:,.0f} is not between 0 and KSh 1 million")
    if not 50_000 <= f["per_person"] <= 2_000_000:
        problems.append(f"debt per person {f['per_person']:,.0f} is outside KSh 50,000-2,000,000")
    if problems:
        raise ValueError("; ".join(problems))


def trillion(x: float) -> str:
    return f"KSh {x / 1e12:.2f} trillion"


def extra_values(f: dict, now: datetime) -> dict:
    """{milestone_*}: the next round trillion; {interest_*}: this fiscal year's
    Budget interest bill against the counter's new borrowing."""
    m = render_extra.milestone(f["total"], f["gps"], now)
    days = m["days"]
    v = {
        "milestone_target": f"KSh {m['target_tn']} trillion",
        "milestone_to_go": f"KSh {m['to_go'] / 1e9:,.0f} billion",
        "milestone_days": "less than a day" if days < 1 else ("about 1 day" if days < 1.5 else f"about {days:.0f} days"),
        "milestone_date": m["date"].astimezone(EAT).strftime("%-d %b %Y") if m["date"] else None,
        "milestone_passed": f"KSh {m['passed_tn']} trillion",
        "milestone_passed_date": m["passed_date"].astimezone(EAT).strftime("%-d %b %Y") if m["passed_date"] else None,
        "milestone_next_days": f"about {days:.0f} days",
    }
    b = budget.current(now.astimezone(EAT).date())
    if b:
        fy, d = b
        ips = d["interest"] / render_extra.SECONDS_PER_YEAR
        gap = ips - f["gps"]
        v.update({
            "interest_fy": fy,
            "interest_year": f"KSh {d['interest'] / 1e9:,.0f} billion",
            "interest_per_second": f"KSh {ips:,.0f}",
            "interest_per_day": f"KSh {ips * 86400 / 1e9:.2f} billion",
            "interest_gap": f"KSh {abs(gap):,.0f}",
            # Of each second's interest: borrowed (the counter's rate) and from taxes
            # Only meaningful when interest is bigger than new borrowing (a primary
            # surplus); otherwise left empty, so a post using them stops with a
            # message instead of saying something untrue.
            "interest_borrowed_share": f"{f['gps'] / ips * 100:.0f}%" if gap > 0 else None,
            "interest_from_taxes": f"KSh {gap:,.0f}" if gap > 0 else None,
            "primary_balance": f"KSh {abs(d['primary_balance']) / 1e9:,.0f} billion",
            "primary_word": "surplus" if d["primary_balance"] >= 0 else "deficit",
            "primary_surplus": f"KSh {d['primary_balance'] / 1e9:,.0f} billion" if d["primary_balance"] > 0 else None,
            "deficit_year": f"KSh {d['deficit'] / 1e9:,.0f} billion",
        })
    return v


def placeholders(f: dict, now: datetime) -> dict:
    share = f["domestic"] + f["external"]
    # Year-end projection, as on the home page: today's total plus today's
    # rate per second for every second left to 31 Dec, 23:59:59 EAT.
    local = now.astimezone(EAT)
    year_end = datetime(local.year, 12, 31, 23, 59, 59, tzinfo=EAT)
    left = max(0.0, (year_end - now).total_seconds())
    added = f["gps"] * left
    return {
        "projection_year_end": trillion(f["total"] + added),
        "added_by_year_end": f"KSh {added / 1e9:,.0f} billion",
        "year_end": f"31 Dec {local.year}",
        "days_to_year_end": f"{int(left // 86400)}",
        "debt_total": trillion(f["total"]),
        "debt_total_full": f"KSh {f['total']:,.0f}",
        "debt_per_person": f"KSh {round(f['per_person'], -2):,.0f}",
        "growth_per_second": f"KSh {f['gps']:,.0f}",
        "growth_per_day": f"KSh {f['gps'] * 86400 / 1e9:.2f} billion",
        "domestic": trillion(f["domestic"]),
        "external": trillion(f["external"]),
        "domestic_share": f"{f['domestic'] / share * 100:.0f}%" if share else "",
        "external_share": f"{f['external'] / share * 100:.0f}%" if share else "",
        "population": f"{f['population'] / 1e6:.1f} million" if f["population"] else "",
        "debt_to_gdp": f"{f['debt_to_gdp']:.1f}%" if f.get("debt_to_gdp") else None,
        "date": now.astimezone(EAT).strftime("%-d %b %Y"),
        "time": now.astimezone(EAT).strftime("%H:%M EAT"),
        # A new date in the link each day makes X fetch a fresh preview card
        # (X caches cards per link), so the card always shows the current figure.
        "link": f"{LINK_BASE}{'&' if '?' in LINK_BASE else '?'}utm_content={now.astimezone(EAT):%Y%m%d}",
    }


TEMPLATES_FILE = Path(__file__).with_name("templates.json")


def pick_variant(text: str, when: datetime, step: int = 1) -> str:
    """A row's text can hold several wordings, so a repeating post does not say
    the same thing every week: alternatives separated by a line holding only
    "||", or "@name" for the list under that name in templates.json. The
    wording changes each week (ISO week number), the same for every run that week."""
    text = text.strip()
    if text.startswith("@") and "\n" not in text:
        name = text[1:].strip()
        templates = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
        if name not in templates:
            raise ValueError(f"no template '{name}' in templates.json (have: {', '.join(sorted(templates))})")
        variants = templates[name]
        variants = [variants] if isinstance(variants, str) else variants
    else:
        variants = re.split(r"\n[ \t]*\|\|[ \t]*\n", text)
    variants = [v.strip() for v in variants if v.strip()]
    if not variants:
        return ""
    # step: weeks between posts of the series (2 for fortnightly), so a
    # fortnightly post does not land on the same wording every time.
    return variants[(when.astimezone(EAT).isocalendar()[1] // max(1, step)) % len(variants)]


def fill(text: str, values: dict) -> str:
    unknown = sorted(set(re.findall(r"\{(\w+)\}", text)) - set(values))
    if unknown:
        raise ValueError("unknown placeholder(s): " + ", ".join("{" + u + "}" for u in unknown))
    empty = sorted(k for k in set(re.findall(r"\{(\w+)\}", text)) if values.get(k) is None)
    if empty:
        raise ValueError("no live figure available today for " + ", ".join("{" + k + "}" for k in empty))
    return text.format(**values)


def x_length(text: str) -> int:
    """Length as X counts it: every link is 23 characters; Latin letters, digits,
    common punctuation and spaces count 1; everything else (emoji such as 👉,
    bullets, other scripts) counts 2. Joiners and emoji variation marks count 0."""
    text = re.sub(r"https?://\S+|\b[\w-]+\.(?:app|com|org|ke|net)\S*", "x" * 23, text)
    n = 0
    for ch in text:
        c = ord(ch)
        if c in (0x200D, 0xFE0F) or 0x1F3FB <= c <= 0x1F3FF:
            continue
        light = c <= 0x10FF or 0x2000 <= c <= 0x200D or 0x2010 <= c <= 0x201F or 0x2032 <= c <= 0x2037
        n += 1 if light else 2
    return n


# ---------------------------------------------------------------- sheet
class Sheet:
    """The x_posts tab (or a local CSV for testing)."""

    def __init__(self) -> None:
        self.local = os.getenv("LOCAL_CSV")
        if self.local:
            with open(self.local, newline="", encoding="utf-8") as fh:
                self.rows = list(csv.DictReader(fh))
            return
        import gspread
        gc = gspread.service_account(filename=os.environ["GSHEET_SERVICE_ACCOUNT_FILE"])
        sh = self.sh = gc.open_by_key(os.environ["X_POSTS_SHEET_ID"])
        try:
            self.ws = sh.worksheet(SHEET_TAB)
        except gspread.WorksheetNotFound:
            self.ws = sh.add_worksheet(SHEET_TAB, rows=200, cols=len(HEADERS))
            self.ws.append_row(HEADERS)
            log(f"Created the '{SHEET_TAB}' tab with its headers.")
        values = self.ws.get_all_values()
        header = [h.strip().lower() for h in values[0]] if values else HEADERS
        missing = [h for h in HEADERS if h not in header]
        if missing:
            raise RuntimeError(f"Sheet tab '{SHEET_TAB}' is missing columns: {missing}")
        for h in OPTIONAL:
            if h not in header:
                if self.ws.col_count < len(header) + 1:
                    self.ws.add_cols(len(header) + 1 - self.ws.col_count)
                self.ws.update_cell(1, len(header) + 1, h)
                header.append(h)
                log(f"Added the '{h}' column to the '{SHEET_TAB}' tab.")
        self.header = header
        self.col = {h: header.index(h) + 1 for h in HEADERS + OPTIONAL}
        self.rows = [dict(zip(header, r + [""] * (len(header) - len(r)))) for r in values[1:]]

    def update(self, i: int, **fields) -> None:
        if DRY_RUN:
            return
        self.rows[i].update(fields)
        if self.local:
            self._write_local()
            return
        cells = []
        import gspread
        for k, v in fields.items():
            cells.append(gspread.Cell(i + 2, self.col[k], v))
        self.ws.update_cells(cells, value_input_option="USER_ENTERED")

    def write_tab(self, name: str, header: list[str], rows: list[list]) -> None:
        """Replace a whole tab (created if missing) with header + rows."""
        if DRY_RUN or self.local:
            return
        import gspread
        try:
            ws = self.sh.worksheet(name)
        except gspread.WorksheetNotFound:
            ws = self.sh.add_worksheet(name, rows=len(rows) + 10, cols=len(header))
        ws.clear()
        ws.update([header] + rows, "A1", value_input_option="RAW")

    def _write_local(self) -> None:
        with open(self.local, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=HEADERS + OPTIONAL, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.rows)

    def append(self, row: dict) -> None:
        """Add a new row at the bottom (used for the next post of a weekly series)."""
        if DRY_RUN:
            return
        self.rows.append(row)
        if self.local:
            self._write_local()
            return
        # RAW, so "2026-11-09 09:00" stays text and is read back exactly.
        self.ws.append_row([row.get(h, "") for h in self.header], value_input_option="RAW")


def _day(v) -> "date | None":
    """A sheet value (2026-11-27, 27/11/2026, 2026-09, a serial number...) -> date."""
    from datetime import date as _date
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)) or re.fullmatch(r"\d{5}(\.\d+)?", str(v).strip()):
        return _date(1899, 12, 30) + timedelta(days=int(float(v)))
    v = str(v).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%Y-%m", "%d-%b-%Y", "%b %Y", "%B %Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    return None


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


def bulletin_data(sheet: "Sheet") -> tuple[list[dict], dict | None]:
    """The CBK Weekly Bulletin rows (debt_bulletin tab, oldest first) and the
    newest Public Debt month (debt_bulletin_monthly), as entered by
    watch/read_bulletin.py or by hand. BULLETIN_CSV / BULLETIN_MONTHLY_CSV
    (files with the same columns) stand in for the tabs when testing."""
    def table(tab: str, env: str) -> list[list]:
        if os.getenv(env):
            with open(os.environ[env], newline="", encoding="utf-8") as fh:
                return list(csv.reader(fh))[1:]
        return sheet.sh.worksheet(tab).get_all_values()[1:]
    rows = []
    for r in table("debt_bulletin", "BULLETIN_CSV"):
        r = r + [""] * (6 - len(r))
        d, dom, asat, usd, month = _day(r[0]), _num(r[1]), _day(r[2]), _num(r[3]), _day(r[4])
        if d and dom and asat and usd and month:
            rows.append({"date": d, "dom_bn": dom, "dom_as_at": asat, "ext_usd_bn": usd, "ext_month": month})
    rows.sort(key=lambda r: r["date"])
    newest = {}
    for r in table("debt_bulletin_monthly", "BULLETIN_MONTHLY_CSV"):
        r = r + [""] * (7 - len(r))
        m, b = _day(r[0]), _day(r[5])
        vals = [_num(x) for x in r[1:5]]
        if not (m and all(v is not None for v in vals)):
            continue
        m = m.replace(day=1)
        if m not in newest or (b and b >= newest[m]["bulletin"]):
            newest[m] = {"month": m, "domestic_bn": vals[0], "external_usd_bn": vals[1], "external_bn": vals[2],
                         "total_bn": vals[3], "bulletin": b or _day("1900-01-01"),
                         "provisional": "provisional" in (r[6] or "").lower()}
    return rows, (newest[max(newest)] if newest else None)


def _auto_when(now: datetime, hhmm: str) -> str:
    """The next HH:MM Nairobi time at least 30 minutes away, as post_at text."""
    local = now.astimezone(EAT)
    h, m = (int(x) for x in hhmm.split(":"))
    when = local.replace(hour=h, minute=m, second=0, microsecond=0)
    if when < local + timedelta(minutes=30):
        when += timedelta(days=1)
    return when.strftime("%Y-%m-%d %H:%M")


def auto_rows(sheet: "Sheet", figures: dict | None, now: datetime) -> list[str]:
    """Add the posts the job writes by itself, each once (its key is kept in the
    row's note, "auto: ..."), as ready rows you can still edit or stop:
      milestone  the countdown to the next trillion, when it is 30, 7 and 1
                 day(s) away at today's pace, and the crossing (within 3 days)
      cbk        each new CBK Weekly Bulletin (within 6 days of its date)
    Returns what was added."""
    if not AUTO:
        return []
    have = {m.group(1) for r in sheet.rows for m in [re.search(r"auto: (\S+)", r.get("note") or "")] if m}
    added = []

    def add(key: str, kind: str, visual: str, text: str, reply: str = "", soon: bool = False) -> None:
        if key in have:
            return
        # soon: in the next run or two (the last day before a trillion, and the crossing)
        when = ((now + timedelta(minutes=35)).astimezone(EAT).strftime("%Y-%m-%d %H:%M") if soon
                else _auto_when(now, AUTO_TIMES[kind]))
        sheet.append({"post_at": when, "text": text, "visual": visual, "status": "ready", "reply": reply,
                      "note": f"auto: {key} (added by the job; set status to stop to skip it)"})
        have.add(key)
        added.append(f"{key} at {when}")
        log(f"Added an automatic post: {key}, {when}.")

    if "milestone" in AUTO and figures and figures.get("gps"):
        m = render_extra.milestone(figures["total"], figures["gps"], now)
        if m["passed_days_ago"] <= 3:
            add(f"milestone:{m['passed_tn']}tn:passed", "milestone", "milestone_crossed", "@milestone_crossed",
                soon=True)
        else:
            stage = next((s for s in sorted(MILESTONE_STAGES) if m["days"] <= s), None)
            if stage is not None:
                add(f"milestone:{m['target_tn']}tn:{stage}d", "milestone", "milestone",
                    "@milestone_1" if stage == 1 else "@milestone", soon=stage == 1)
    if "cbk" in AUTO:
        try:
            rows, _ = bulletin_data(sheet)
        except Exception as e:
            rows = []
            log(f"Automatic CBK post: bulletin figures unavailable ({e}).")
        if len(rows) >= 2 and (now.astimezone(EAT).date() - rows[-1]["date"]).days <= 6:
            add(f"cbk:{rows[-1]['date']:%Y-%m-%d}", "cbk", "cbk_week", "@cbk_week")
    return added


def schedule_next(sheet: "Sheet", i: int, now: datetime) -> str:
    """For a row with repeat = weekly, add the same post 7 days after its
    post_at (skipping weeks already past) as a new ready row. Returns a note."""
    row = sheet.rows[i]
    rep = (row.get("repeat") or "").strip().lower()
    step = {"weekly": 7, "fortnightly": 14}.get(rep)
    if not step:
        return ""
    try:
        nxt = parse_eat(row["post_at"]) + timedelta(days=step)
    except Exception:
        return "Not repeated: could not read post_at."
    while nxt <= now:
        nxt += timedelta(days=step)
    when = nxt.astimezone(EAT).strftime("%Y-%m-%d %H:%M")
    sheet.append({"post_at": when, "text": row.get("text", ""), "visual": row.get("visual", ""),
                  "status": "ready", "repeat": rep, "tiktok": row.get("tiktok", ""), "reply": row.get("reply", ""),
                  "poll": row.get("poll", ""),
                  "note": f"{rep.capitalize()} repeat. Set status to stop to end the series."})
    log(f"Row {i + 2}: next {rep} post added for {when}.")
    return f"Next {rep} post: {when}"


# ---------------------------------------------------------------- X API
def x_auth():
    from requests_oauthlib import OAuth1
    return OAuth1(os.environ["X_API_KEY"], os.environ["X_API_SECRET"],
                  os.environ["X_ACCESS_TOKEN"], os.environ["X_ACCESS_TOKEN_SECRET"])


def x_check(r: requests.Response, what: str) -> dict:
    if r.status_code >= 300:
        raise RuntimeError(f"X {what} failed: HTTP {r.status_code} {r.text[:300]}")
    return r.json() if r.content else {}


X_RETRY_WAITS = [int(x) for x in os.getenv("X_RETRY_WAITS", "15,45,90").split(",") if x.strip()]


def x_call(method: str, url: str, what: str, safe_statuses=(500, 502, 503, 504), **kw) -> dict:
    """An X API request, retried after a wait when X has a temporary problem (a 5xx
    in safe_statuses, or no connection), so one outage on X's side does not fail
    the post. Other errors (4xx: auth, rate limit, bad request) fail at once."""
    for attempt in range(len(X_RETRY_WAITS) + 1):
        try:
            r = requests.request(method, url, **kw)
        except (requests.ConnectionError, requests.Timeout) as e:
            # A timeout may mean X got the request; only retry it where repeating is harmless.
            if isinstance(e, requests.Timeout) and 500 not in safe_statuses or attempt == len(X_RETRY_WAITS):
                raise RuntimeError(f"X {what} failed: {type(e).__name__}: {e}") from e
            reason = type(e).__name__
        else:
            if r.status_code not in safe_statuses or attempt == len(X_RETRY_WAITS):
                if attempt and r.status_code == 403 and "duplicate" in r.text.lower():
                    raise RuntimeError(f"X {what}: rejected as a duplicate after a retry, so it may already "
                                       f"be posted; check the account. HTTP 403 {r.text[:200]}")
                return x_check(r, what)
            reason = f"HTTP {r.status_code}"
        wait = X_RETRY_WAITS[attempt]
        log(f"X {what}: temporary error ({reason}); retrying in {wait}s ({attempt + 1}/{len(X_RETRY_WAITS)})")
        time.sleep(wait)


def upload_media(path: Path, mime: str, category: str) -> str:
    auth = x_auth()
    data = path.read_bytes()
    init = x_call("POST", f"{X_API}/2/media/upload/initialize", "media initialize", auth=auth, json={
        "media_type": mime, "total_bytes": len(data), "media_category": category}, timeout=60)
    media_id = init["data"]["id"]
    chunk = 4 * 1024 * 1024
    for idx, start in enumerate(range(0, len(data), chunk)):
        x_call("POST", f"{X_API}/2/media/upload/{media_id}/append", f"media append {idx}", auth=auth,
               data={"segment_index": str(idx)},
               files={"media": (path.name, data[start:start + chunk], "application/octet-stream")},
               timeout=120)
    fin = x_call("POST", f"{X_API}/2/media/upload/{media_id}/finalize", "media finalize", auth=auth, timeout=60)
    info = (fin.get("data") or {}).get("processing_info")
    waited = 0
    while info and info.get("state") in ("pending", "in_progress") and waited < 300:
        wait = int(info.get("check_after_secs", 5))
        time.sleep(wait)
        waited += wait
        st = x_call("GET", f"{X_API}/2/media/upload", "media status", auth=auth,
                    params={"command": "STATUS", "media_id": media_id}, timeout=60)
        info = (st.get("data") or {}).get("processing_info")
    if info and info.get("state") != "succeeded":
        raise RuntimeError(f"X media processing did not succeed: {info}")
    return media_id


def set_alt_text(media_id: str, text: str) -> None:
    """Description read out by screen readers (X allows up to 1,000 characters)."""
    x_call("POST", f"{X_API}/2/media/metadata", "alt text", auth=x_auth(), timeout=60, json={
        "id": media_id, "metadata": {"alt_text": {"text": text[:1000]}}})


def alt_text(style: str, f: dict, values: dict, as_of: str) -> str:
    gdp = f" That is equal to {values['debt_to_gdp']} of Kenya's GDP." if values.get("debt_to_gdp") else ""
    if style == "per_person":
        main = (f"Animated figure: Kenya's public debt per person counts up to {values['debt_per_person']}, "
                f"owed for every man, woman and child in Kenya. Total public debt: {values['debt_total']}.")
    else:
        main = (f"Animated counter: Kenya's public debt ticking up from {values['debt_total_full']}, "
                f"rising by {values['growth_per_second']} every second. "
                f"About {values['debt_per_person']} for every Kenyan.")
    return (f"{main}{gdp} {as_of}. Kenya Debt Counter by the Institute of Economic Affairs (IEA Kenya), "
            "kenyadebtcounter.vercel.app")


def terms_alt_text(v: dict, real: bool = False) -> str:
    sfx = "_real" if real else ""
    parts = [f"{n}: net increase {v.get(f'{n.lower()}_added{sfx}')}, about {v.get(f'{n.lower()}_per_year{sfx}')} a year"
             for n in ("Kibaki", "Uhuru", "Ruto") if v.get(f"{n.lower()}_added{sfx}")]
    units = (f"adjusted for inflation with the GDP deflator, in {v.get('prices_year')} prices" if real
             else "not adjusted for inflation")
    return (f"Chart of Kenya's public debt since 2000 by president (KSh trillion, {units}), "
            "with total, domestic and external debt. " + "; ".join(parts) + ". Total today "
            f"{v['debt_total']}; at today's pace about {v['projection_year_end']} by {v['year_end']} (dashed line). "
            "Source: Kenya Debt Counter, IEA Kenya.")[:1000]


def chart_alt_text(f: dict, values: dict) -> str:
    def part(name: str, key: str, shown: str) -> str:
        share = f" ({f[key] / f['gdp'] * 100:.1f}% of GDP)" if f.get("gdp") and f.get("debt_to_gdp") else ""
        return f"{name} {shown}{share}"
    return ("Animated line chart of Kenya's public debt since 2003, in KSh trillion: total, domestic and "
            f"external debt drawing year by year, rising steeply over the last decade. As at {values['date']}: "
            f"{part('total', 'total', values['debt_total'])}, {part('domestic', 'domestic', values['domestic'])}, "
            f"{part('external', 'external', values['external'])}. "
            "Source: Kenya Debt Counter (kenyadebtcounter.vercel.app), Institute of Economic Affairs Kenya.")


def with_end_card(label: str, name: str, clip):
    """The clip with the closing "Live figure: ..." card, or as it was if it is
    not a video or the card cannot be added (the post still goes out)."""
    if not clip or not str(clip).endswith(".mp4"):
        return clip
    try:
        return add_end_card(Path(clip), site=SITE_HOST)
    except Exception as e:
        log(f"{label}: end card not added to the {name} ({str(e)[:150]})")
        return clip


def ensure_link(text: str, link: str) -> str:
    """Every post carries a live link to the site. A post without one gets
    "👉 <link>" on its own line, above a closing hashtag line if there is one,
    when it still fits X's 280 characters; otherwise it is left as it is."""
    if not link or link in text or SITE_HOST in text:
        return text
    lines = text.rstrip().split("\n")
    tail = []
    if lines and re.fullmatch(r"(?:#\w+\s*)+", lines[-1].strip()):
        tail = [lines.pop()]
    out = "\n".join(lines + [f"👉 {link}"] + tail)
    if x_length(out) > 280 and tail:  # no room: the link matters more than the hashtags
        out = "\n".join(lines + [f"👉 {link}"])
    return out if x_length(out) <= 280 else text


def split_link(text: str, link: str) -> tuple[str, str]:
    """Take the line holding the site link out of a post, for the reply under
    it: X shows posts with a link to fewer people, and a link in the first
    reply still gets the clicks. Returns (text without that line, reply text).
    A post that is only the link, or has no link, is left as it is."""
    if not link or link not in text:
        return text, ""
    lines = text.split("\n")
    keep = [ln for ln in lines if link not in ln]
    body = "\n".join(keep).strip()
    if not body:
        return text, ""
    line = next(ln for ln in lines if link in ln).strip()
    if re.fullmatch(r"(?:👉\s*)?" + re.escape(link), line):
        line = f"👉 Live figure and charts: {link}"
    return body, line


def make_room_for_link(text: str, link: str) -> tuple[str, str]:
    """Shorten a post that is over 280 characters while keeping its link line:
    move whole paragraphs from just above the link (never the first one) to a
    reply. Returns (post, reply text), or (text, "") if that cannot make it fit."""
    paras = text.split("\n\n")
    at = next((i for i, p in enumerate(paras) if link in p), -1)
    if at <= 0:
        return text, ""
    moved: list[str] = []
    while x_length("\n\n".join(paras)) > 280 and at > 1:
        moved.insert(0, paras.pop(at - 1))
        at -= 1
    if not moved or x_length("\n\n".join(paras)) > 280:
        return text, ""
    return "\n\n".join(paras), "\n\n".join(moved)


ASSISTANT_ADS_FILE = Path(__file__).with_name("assistant_ads.json")


def assistant_ad(posted: int) -> dict:
    """The question and recorded answer for the next assistant advert
    (assistant_ads.json, recorded from the live assistant by
    record_assistant.py), taken in turn: `posted` is how many assistant
    adverts the sheet already shows as posted, so the series starts with the
    first question and goes round."""
    ads = json.loads(ASSISTANT_ADS_FILE.read_text(encoding="utf-8"))
    if not ads:
        raise RuntimeError("assistant_ads.json holds no questions")
    ad = ads[posted % len(ads)]
    if not (ad.get("answer") or "").strip():
        raise RuntimeError(f"no recorded answer for \"{ad.get('question')}\": run record_assistant.py")
    return ad


def assistant_posted(sheet) -> int:
    """How many assistant adverts the sheet shows as posted."""
    return sum(1 for r in sheet.rows if (r.get("visual") or "").strip().lower() == "assistant"
               and (r.get("status") or "").strip().lower() == "posted")


def assistant_values(now: datetime, posted: int) -> dict:
    """{assistant_question} and {assistant_link} for the advert's text."""
    try:
        q = assistant_ad(posted)["question"]
    except Exception:
        q = None
    return {"assistant_question": q,
            "assistant_link": f"{SITE}/assistant?utm_source=x&utm_content={now.astimezone(EAT):%Y%m%d}"}


def create_post(text: str, media_id: str | list[str] | None = None, reply_to: str | None = None,
                poll: list[str] | None = None) -> str:
    body = {"text": text}
    if poll:
        body["poll"] = {"options": poll, "duration_minutes": int(POLL_HOURS * 60)}
    ids = [m for m in ([media_id] if isinstance(media_id, str) else (media_id or [])) if m]
    if ids:
        body["media"] = {"media_ids": ids[:4]}  # X allows up to four pictures
    if reply_to:
        body["reply"] = {"in_reply_to_tweet_id": reply_to}
    # Only retry when X certainly did not create the post: a 503 ("upstream connect
    # error") or no connection. A 500/504 or a timeout may already have posted it.
    res = x_call("POST", f"{X_API}/2/tweets", "create post", safe_statuses=(503,),
                 auth=x_auth(), json=body, timeout=60)
    return res["data"]["id"]


# ---------------------------------------------------------------- main
TIKTOK_CAPTION = ("Kenya's public debt is growing by about KSh {growth_per_second} every second: {debt_total} "
                  "({debt_to_gdp} of GDP). Watch it live: link in bio. #KenyaDebtCounter #KenyaDebt #Kenya #IEAKenya")


def tiktok_step(label: str, figures: dict, values: dict, now: datetime, i: int) -> str:
    """Send the vertical counter video to TikTok. Never raises: returns a note."""
    try:
        as_of = "Live estimate, " + now.astimezone(EAT).strftime("%-d %b %Y, %H:%M EAT")
        mp4 = render_vertical(figures["total"], figures["gps"], figures["per_person"],
                              OUT_DIR / f"row{i + 2}_tiktok.mp4", as_of=as_of, debt_to_gdp=figures.get("debt_to_gdp"))
        caption = fill(TIKTOK_CAPTION, values)
        summary_line(f"TikTok caption: {caption}")
        if DRY_RUN:
            return "TikTok: dry run, video rendered (in the run's files), not sent."
        if not tiktok.configured():
            return "TikTok: not set up yet (TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET / TIKTOK_REFRESH_TOKEN), not sent."
        res = tiktok.send_video(mp4, caption)
        if res["mode"] == "inbox":
            return (f"TikTok: sent to the IEA Kenya TikTok inbox ({res['status']}). Open TikTok, tap the notification, "
                    f"paste the caption and Post. Caption: {caption}")
        return f"TikTok: posted ({res['status']}) {res['url'] or ''}".strip()
    except Exception as e:  # TikTok never stops the X post or the series
        log(f"{label}: TikTok failed - {e}")
        return f"TikTok failed: {str(e)[:250]}"


# Posts younger than this are read again each week (their numbers still grow);
# older rows stay in the tab as last read. Each post read counts against the X
# plan's monthly read allowance, so keep the window short.
METRICS_DAYS = int(os.getenv("X_POSTS_METRICS_DAYS", "14"))
METRICS_TAB = "x_metrics"


def metrics() -> int:
    """Read the public numbers (views, likes, reposts, replies, quotes,
    bookmarks) of the posts made in the last METRICS_DAYS days and write them
    to the x_metrics tab, with a summary by visual, so you can see which kinds of
    post work. Rows of older posts already in the tab are kept, so the tab
    builds up a history. One X API request per 100 posts."""
    now = datetime.now(timezone.utc)
    sheet = Sheet()
    posted = []
    for r in sheet.rows:
        m = re.search(r"/status/(\d+)", r.get("post_url") or "")
        if not m:
            continue
        try:
            when = parse_eat(r.get("posted_at") or r.get("post_at"))
        except Exception:
            continue
        if now - when <= timedelta(days=METRICS_DAYS):
            posted.append((m.group(1), when, r))
    if not posted:
        log(f"No posts in the last {METRICS_DAYS} days.")
        summary_line(f"No posts in the last {METRICS_DAYS} days.")
        return 0
    got = {}
    # Link clicks (url_link_clicks) are in non_public_metrics, which X gives
    # only to the account's own posts of the last 30 days; if it refuses, the
    # public numbers are read on their own and link clicks stay blank.
    private = True
    for k in range(0, len(posted), 100):
        ids = ",".join(p[0] for p in posted[k:k + 100])
        res = None
        if private:
            try:
                res = x_call("GET", f"{X_API}/2/tweets", "read post metrics", auth=x_auth(),
                             params={"ids": ids, "tweet.fields": "public_metrics,non_public_metrics"}, timeout=60)
            except Exception as e:
                private = False
                log(f"Link clicks unavailable ({str(e)[:150]}); reading public numbers only.")
        if res is None:
            res = x_call("GET", f"{X_API}/2/tweets", "read post metrics", auth=x_auth(),
                         params={"ids": ids, "tweet.fields": "public_metrics"}, timeout=60)
        for t in res.get("data", []):
            pm = dict(t.get("public_metrics", {}))
            npm = t.get("non_public_metrics")
            pm["url_link_clicks"] = npm.get("url_link_clicks", 0) if isinstance(npm, dict) else None
            got[t["id"]] = pm
        for e in res.get("errors", []):
            log(f"Post {e.get('value') or e.get('resource_id')}: {e.get('detail') or e.get('title')}")
    fields = [("impression_count", "views"), ("like_count", "likes"), ("retweet_count", "reposts"),
              ("reply_count", "replies"), ("quote_count", "quotes"), ("bookmark_count", "bookmarks")]
    header = ["posted_at", "visual", "text", "post_url"] + [f[1] for f in fields] + ["engagements", "pulled_at", "link_clicks"]
    out, by_visual = [], {}
    pulled = now.astimezone(EAT).strftime("%Y-%m-%d %H:%M")
    for pid, when, r in sorted(posted, key=lambda p: p[1], reverse=True):
        pm = got.get(pid)
        if pm is None:
            continue
        nums = [int(pm.get(f[0], 0) or 0) for f in fields]
        eng = sum(nums[1:])
        vis = (r.get("visual") or "none").strip().lower() or "none"
        if (r.get("poll") or "").strip():
            vis = "poll"
        out.append([when.astimezone(EAT).strftime("%Y-%m-%d %H:%M"), vis, (r.get("text") or "")[:80].replace("\n", " "),
                    r.get("post_url")] + nums + [eng, pulled,
                    "" if pm.get("url_link_clicks") is None else int(pm["url_link_clicks"])])
        b = by_visual.setdefault(vis, [0, 0, 0])
        b[0] += 1
        b[1] += nums[0]
        b[2] += eng
    # Keep what the tab already has for posts not read this time.
    fresh = {r[3] for r in out}
    try:
        old = sheet.sh.worksheet(METRICS_TAB).get_all_values()[1:] if not sheet.local else []
    except Exception:
        old = []
    keep = [r + [""] * (len(header) - len(r)) for r in old if len(r) > 3 and r[3] and r[3] not in fresh]
    sheet.write_tab(METRICS_TAB, header, out + keep)
    log(f"Wrote {len(out)} posts to the '{METRICS_TAB}' tab (and kept {len(keep)} older ones).")
    summary_line(f"**Results of the last {METRICS_DAYS} days** ({len(out)} posts; written to the `{METRICS_TAB}` tab)")
    summary_line("| visual | posts | views per post | engagements per post |")
    summary_line("|---|---|---|---|")
    for vis, (n, views, eng) in sorted(by_visual.items(), key=lambda kv: -kv[1][1] / kv[1][0]):
        summary_line(f"| {vis} | {n} | {views / n:,.0f} | {eng / n:,.1f} |")
    clicks = [r[-1] for r in out if r[-1] != ""]
    if clicks:
        summary_line(f"Link clicks to the site: {sum(clicks):,} from {len(clicks)} posts.")
    top = sorted(out, key=lambda r: -r[4])[:3]
    for r in top:
        summary_line(f"- {r[4]:,} views: {r[3]} ({r[1]})")
    return 0


def main() -> int:
    now = datetime.now(timezone.utc)
    if not os.getenv("LOCAL_CSV") and not os.getenv("X_POSTS_SHEET_ID"):
        # Not set up yet (no sheet / X keys in the repository secrets): do nothing, quietly.
        log("X posts are not set up yet (X_POSTS_SHEET_ID is not set); nothing to do.")
        summary_line("X posts are not set up yet: add the secrets listed in x-posts/README.md.")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sheet = Sheet()
    due = []
    for i, row in enumerate(sheet.rows):
        if (row.get("status") or "").strip().lower() != "ready":
            continue
        if CHECK_ALL:
            due.append(i)
            continue
        if ONLY_ROW:
            if str(i + 2) == ONLY_ROW:
                due.append(i)
            continue
        try:
            when = parse_eat(row["post_at"])
        except Exception:
            sheet.update(i, status="failed", note=f"Could not read post_at '{row.get('post_at')}'. Use e.g. 2026-11-02 09:00")
            continue
        if when > now:
            continue
        if now - when > timedelta(hours=MISSED_AFTER_HOURS):
            nxt = schedule_next(sheet, i, now)
            sheet.update(i, status="missed", note=f"Not posted: more than {MISSED_AFTER_HOURS:g} hours late. Set a new time and status 'ready' to post it." + (f" {nxt}" if nxt else ""))
            log(f"Row {i + 2}: missed.")
            continue
        due.append(i)

    figures = None
    if AUTO and not ONLY_ROW:
        try:
            figures = fetch_figures()
            check_figures(figures)
            add_gdp(figures)
        except Exception as e:  # the milestone posts wait for the next run
            log(f"Automatic milestone posts not checked: figures unavailable ({e}).")
            figures = None
        for a in auto_rows(sheet, figures, now):
            summary_line(f"Automatic post added: {a}")

    if not due:
        log("Nothing due.")
        summary_line("Nothing due.")
        return 0

    if figures is None:
        figures = fetch_figures()
        check_figures(figures)
        add_gdp(figures)
    values = placeholders(figures, now)
    values.update(extra_values(figures, now))
    cbk_rows, cbk_month, cbk_error = [], None, None
    if any((sheet.rows[i].get("visual") or "").strip().lower() == "cbk_week"
           or re.search(r"\{cbk_|@cbk", (sheet.rows[i].get("text") or "") + (sheet.rows[i].get("reply") or ""))
           for i in due[:MAX_POSTS_PER_RUN]):
        try:
            cbk_rows, cbk_month = bulletin_data(sheet)
            if len(cbk_rows) < 2:
                raise RuntimeError("fewer than two bulletins in the debt_bulletin tab")
        except Exception as e:
            cbk_error = f"CBK bulletin figures unavailable ({e})"
            cbk_rows = []
    values.update(render_extra.cbk_values(cbk_rows, cbk_month) if cbk_rows
                  else {k: None for k in render_extra.CBK_KEYS})
    values.update(sw_values(figures, values, now))
    p3 = phase3_data([sheet.rows[i] for i in due[:MAX_POSTS_PER_RUN]], figures, now)
    values.update(p3["values"])
    values.update(assistant_values(now, assistant_posted(sheet)))
    history, history_error = None, None
    if any((sheet.rows[i].get("visual") or "").strip().lower().endswith(("chart", "+card", "terms"))
           or re.search(r"\{(since|ruto|uhuru|kibaki)_", sheet.rows[i].get("text", "")) for i in due[:MAX_POSTS_PER_RUN]):
        try:
            history = fetch_history()
        except Exception as e:
            history_error = f"debt history unavailable ({e})"
    values.update(since_baseline(history, figures, now))
    values.update(terms_values(history, figures, now))
    wed = wednesday_data([sheet.rows[i] for i in due[:MAX_POSTS_PER_RUN]])
    values.update(wed["values"])
    values.update(render_fri.lenders_values())  # APDR year-end figures, kept in render_fri.py
    real = None
    if any((sheet.rows[i].get("visual") or "").strip().lower() == "terms_real"
           or re.search(r"_real\}|\{prices_month\}", sheet.rows[i].get("text", "")) for i in due[:MAX_POSTS_PER_RUN]):
        real = real_terms(history, figures, now)
        if real:  # keep the prices used in the sheet, for checking
            try:
                sheet.write_tab("gdp_deflator", defl_mod.SHEET_HEADER, defl_mod.sheet_rows(real["index"], real["info"]))
                if real.get("cpi"):
                    sheet.write_tab("cpi", cpi_mod.SHEET_HEADER, cpi_mod.sheet_rows(real["cpi"]))
                log("Updated the 'gdp_deflator' and 'cpi' tabs.")
            except Exception as e:
                log(f"Could not update the price tabs ({e}); posting anyway.")
    values.update(real["values"] if real else {k: None for k in REAL_KEYS})
    log(f"Figures ({figures['source']}): total {values['debt_total_full']}, "
        f"+{values['growth_per_second']}/s, per person {values['debt_per_person']}, "
        f"debt-to-GDP {values['debt_to_gdp'] or 'n/a'}, since {BASELINE_MONTH}: {values['since_increase'] or 'n/a'}")

    failures = 0
    for i in due[:MAX_POSTS_PER_RUN]:
        row = sheet.rows[i]
        label = f"Row {i + 2}"
        try:
            step = 2 if (row.get("repeat") or "").strip().lower() == "fortnightly" else 1
            # The post links to the page about its subject (page_link).
            rv = {**values, "link": page_link(row["text"], row.get("visual") or "", now)}
            text = fill(pick_variant(row["text"], now, step), rv)
            if not text:
                raise ValueError("text is empty")
            # Every post, replies included, carries a live link to the site.
            with_link = ensure_link(text, rv.get("link", ""))
            if with_link != text:
                log(f"{label}: site link added to the post.")
            elif rv.get("link") and rv["link"] not in text and SITE_HOST not in text:
                log(f"{label}: no room for the site link (280 characters); posted without it.")
            text = with_link
            # With X_POSTS_LINK_IN_REPLY=true the link goes in a reply under the
            # post instead (a row that is itself a reply keeps it inline).
            link_reply = ""
            if LINK_IN_REPLY and not (row.get("reply_to") or "").strip():
                text, link_reply = split_link(text, rv.get("link", ""))
                if link_reply:
                    log(f"{label}: link moved to a reply: {link_reply!r}")
            # A post that is too long with the link inside it keeps the link in a
            # reply under it instead, rather than not going out at all.
            if x_length(text) > 280 and rv.get("link") and rv["link"] in text:
                # First make room by dropping a closing hashtag line, so the link stays clickable in the post.
                lines = text.rstrip().split("\n")
                if len(lines) > 1 and re.fullmatch(r"(?:#\w+\s*)+", lines[-1].strip()):
                    text = "\n".join(lines[:-1]).rstrip()
                    log(f"{label}: hashtag line dropped so the link fits in the post.")
            # Still too long: the link stays in the post, where it can be
            # clicked, and the paragraphs just above it move to a reply instead
            # (never the first paragraph, which carries the figure).
            if (not link_reply and not (row.get("reply_to") or "").strip() and x_length(text) > 280
                    and rv.get("link") and rv["link"] in text):
                short, overflow = make_room_for_link(text, rv["link"])
                if overflow and x_length(short) <= 280 and x_length(overflow) <= 280:
                    text, link_reply = short, overflow
                    log(f"{label}: too long; kept the link in the post and moved {x_length(overflow)} characters to a reply.")
            # Checked as it will be posted (after the link line has moved to the reply).
            if x_length(text) > 280:
                raise ValueError(f"text is {x_length(text)} characters after filling in figures; X allows 280")
            if link_reply and x_length(link_reply) > 280:
                raise ValueError(f"the link reply is {x_length(link_reply)} characters; X allows 280")
            thread = (row.get("reply") or "").strip()
            if thread:
                thread = ensure_link(fill(pick_variant(thread, now, step), rv), rv.get("link", ""))
                if x_length(thread) > 280:
                    raise ValueError(f"the reply is {x_length(thread)} characters after filling in figures; X allows 280")
            visual = (row.get("visual") or "none").strip().lower()
            if visual not in VISUALS:
                raise ValueError("visual must be counter, per_person, chart, terms, terms_real, service, maturity, lenders, "
                                 "counter+chart, per_person+chart, milestone, milestone_crossed, interest, cbk_week, "
                                 f"map, gauge, sectors, decade or none (got '{visual}')")
            # A poll goes out as text with its answers only (X allows no picture
            # with a poll); the row's visual is the answer card, posted with
            # `reply` under the poll when it closes.
            poll = [fill(o.strip(), values) for o in (row.get("poll") or "").split("|") if o.strip()]
            answer_visual = visual
            if poll:
                if not 2 <= len(poll) <= 4:
                    raise ValueError(f"a poll needs 2 to 4 answers separated by | (got {len(poll)})")
                long_ = [o for o in poll if len(o) > 25]
                if long_:
                    raise ValueError(f"poll answers can be at most 25 characters: {long_}")
                visual = "none"
            reply_to = (row.get("reply_to") or "").strip()
            reply_to = re.sub(r"\D", "", reply_to.rsplit("/", 1)[-1]) if reply_to else ""
            with_chart = visual.endswith(("+chart", "+card"))
            style = visual.split("+")[0]
            video = alt = reply = reply_skipped = chart = chart_alt = None
            if with_chart:
                try:
                    if history is None:
                        raise RuntimeError(history_error or "debt history unavailable")
                    # The debt-trend chart reply links to that chart.
                    reply = fill(CARD_REPLY, {**values, "link": page_link("", "chart", now)})
                    if x_length(reply) > 280:
                        raise ValueError(f"the reply text is {x_length(reply)} characters; X allows 280")
                    today = now.astimezone(EAT).strftime("%Y-%m-%d")
                    live = {"date": today, "total": figures["total"],
                            "domestic": figures["domestic"], "external": figures["external"]}
                    chart, _ = render_chart_video(history,
                                                  live if live["domestic"] and live["external"] else None,
                                                  OUT_DIR / f"row{i + 2}_chart.mp4", gdp=figures.get("gdp"))
                    chart_alt = chart_alt_text(figures, values)
                except Exception as e:  # never reply with an old link card instead of the chart
                    log(f"{label}: chart reply unavailable ({e}); posting without the reply.")
                    reply = None
                    reply_skipped = f"Reply skipped: {str(e)[:150]}"
            image = None
            for stale in OUT_DIR.glob(f"row{i + 2}_*_notes.*"):
                stale.unlink(missing_ok=True)
            if visual == "service":
                if not wed["service"]:
                    raise RuntimeError(wed["errors"].get("service", "debt service figures unavailable"))
                image = render_wed.render_service(wed["service"], OUT_DIR / f"row{i + 2}_service.png")
                v = values
                alt = (f"Chart of Kenya's public debt service in {v['service_fy']}, split into external and domestic, "
                       f"principal and interest, as % of the total: {v['service_total']} in all ({v['service_principal']} "
                       f"principal, {v['service_interest']} interest), {v['service_pct_gdp']} of GDP and "
                       f"{v['service_pct_revenue']} of ordinary revenue. Source: National Treasury, Annual Public Debt Report.")
            elif visual == "lenders":
                image = render_fri.render_lenders(OUT_DIR / f"row{i + 2}_lenders.png")
                v = values
                alt = (f"Bar chart of who Kenya owes, end {v['lenders_as_of']}: public debt of {v['lenders_total']} by "
                       f"lender, {v['dom_share']} owed at home ({v['dom_total']}) and {v['ext_share']} abroad "
                       f"({v['ext_total']}). Largest lenders: commercial banks {v['banks']}, World Bank IDA {v['ida']}, "
                       f"Eurobond holders {v['isb']}, pension funds {v['pensions']}, China {v['china']}. "
                       "Source: National Treasury, Annual Public Debt Report.")
            elif visual == "maturity":
                if not wed["inputs"]:
                    raise RuntimeError(wed["errors"].get("maturity", "maturity figures unavailable"))
                image = render_wed.render_maturity(wed["inputs"], OUT_DIR / f"row{i + 2}_maturity.png")
                v = values
                alt = (f"Two charts of Kenya's repayment pressure, {v['due_from_fy']} to {v['mat_fy']}. Left: domestic "
                       f"Treasury bills and bonds by time left to run; the share due within a year went from "
                       f"{v['mat_lt1_from']} to {v['mat_lt1']}. Right: debt due within a year as % of GDP, rising to "
                       f"{v['due1y_gdp']} (domestic {v['due1y_dom_gdp']}) from {v['due1y_gdp_low']} in {v['due1y_low_fy']}. "
                       "Source: National Treasury, Annual Public Debt Report.")
            elif style in ("milestone", "milestone_crossed"):
                as_of = "As at " + now.astimezone(EAT).strftime("%-d %b %Y, %H:%M EAT")
                video = render_extra.render_milestone(figures["total"], figures["gps"], OUT_DIR / f"row{i + 2}_{style}.mp4",
                                                      now=now.astimezone(EAT), as_of=as_of,
                                                      crossed=style == "milestone_crossed")
                v = values
                alt = (f"Video: Kenya's public debt counter ticking up from {v['debt_total_full']}, with a bar filling towards "
                       + (f"{v['milestone_target']}. {v['milestone_passed']} was passed on about {v['milestone_passed_date']}, "
                          f"by the counter's estimate; the next trillion is {v['milestone_next_days']} away at today's pace."
                          if style == "milestone_crossed" else
                          f"{v['milestone_target']}: {v['milestone_to_go']} to go, {v['milestone_days']} at today's pace of "
                          f"{v['growth_per_second']} a second (around {v['milestone_date']}). A projection, not a forecast."))
            elif style == "interest":
                b = budget.current(now.astimezone(EAT).date())
                if not b:
                    raise RuntimeError("no Budget figures in budget.py")
                fy, d = b
                video = render_extra.render_interest(d["interest"], d["primary_balance"], figures["gps"], fy,
                                                     OUT_DIR / f"row{i + 2}_interest.mp4")
                v = values
                alt = (f"Video: every second, the government pays {v['interest_per_second']} in interest on its debt "
                       f"({v['interest_year']} in the {fy} Budget). A bar shows where that money comes from: "
                       + (f"{v['growth_per_second']} borrowed ({v['interest_borrowed_share']}) and {v['interest_from_taxes']} "
                          "from taxes. In effect, Kenya borrows to pay interest on the debt it already has."
                          if v["primary_word"] == "surplus" else
                          f"new borrowing of {v['growth_per_second']} a second covers all of it, and more goes to other spending.")
                       + " Source: Annual Borrowing Plan; Kenya Debt Counter.")
            elif style == "assistant":
                ad = assistant_ad(assistant_posted(sheet))
                video = render_assistant.render_assistant(ad["question"], ad["answer"], OUT_DIR / f"row{i + 2}_assistant.mp4")
                alt = (f"Video: a question is typed into the Kenya Debt Counter's Fiscal Assistant, an AI chat: \"{ad['question']}\" "
                       f"Its answer appears word by word (recorded {ad['recorded']}). Ends with: ask your own question at "
                       f"{SITE_HOST}/assistant, in English or Kiswahili, free.")[:1000]
            elif style == "map":
                if "map" not in p3:
                    raise RuntimeError(p3["errors"].get("map", "IMF debt figures unavailable"))
                video = render_world.render_map(p3["map"], OUT_DIR / f"row{i + 2}_map.mp4")
                v = values
                alt = (f"Video: a world map of public debt as % of GDP ({v['imf_year']}, IMF), zooming in to Africa and then "
                       f"the East African Community. Kenya, {v['imf_kenya']} of GDP, ranks {v['world_rank']} of {v['world_n']} "
                       f"countries (highest first), {v['africa_rank']} of {v['africa_n']} in Africa and {v['eac_rank']} of "
                       f"{v['eac_n']} in the EAC. World average {v['world_avg']}, Africa {v['africa_avg']}.")
            elif style == "gauge":
                if "gauge" not in p3:
                    raise RuntimeError(p3["errors"].get("gauge", "present-value debt figure unavailable"))
                video = render_world.render_gauge(p3["gauge"], figures.get("debt_to_gdp"), OUT_DIR / f"row{i + 2}_gauge.mp4")
                v = values
                alt = (f"Video: a gauge whose needle sweeps to {v['pv_value']} of GDP, the present value of Kenya's public "
                       f"debt in {v['pv_period']}, {v['pv_gap']} {v['pv_word']} the {v['pv_limit']} limit (IMF-World Bank "
                       "benchmark and Kenya's legal debt anchor)."
                       + (f" Then four small gauges for the other IMF-World Bank debt sustainability indicators. "
                          f"{v['dsa_above_n']} of {v['dsa_n']} are above their limits: {v['dsa_above']}. Below: {v['dsa_below']}."
                          if v.get("dsa_n") else ""))
            elif style == "sectors":
                interest, src, comp = p3["sectors"]
                video = render_cards.render_sectors(interest, src, comp, OUT_DIR / f"row{i + 2}_sectors.mp4")
                v = values
                alt = (f"Video: bars of what the government spent in {v['sectors_fy']} by sector, then interest on the "
                       f"public debt, {v['sectors_interest']}: more than {v['top_sector']} ({v['top_sector_value']}) and "
                       f"more than the other {v['others_n']} sectors combined ({v['others_combined']}). "
                       f"Sources: Controller of Budget; {src}.")
            elif style == "decade":
                if "decade" not in p3:
                    raise RuntimeError(p3["errors"].get("decade", "debt ten years ago unavailable"))
                image = render_cards.render_decade(*p3["decade"], OUT_DIR / f"row{i + 2}_decade.png")
                v = values
                alt = (f"Bar chart: Kenya's public debt in {v['decade_label']}, {v['decade_then']}, against today, "
                       f"{v['decade_now']}: {v['decade_times']} as much. As a share of GDP: {v['decade_gdp_then']} then, "
                       f"{v['decade_gdp_now']} now. Total, domestic and external debt shown. Not adjusted for inflation.")
            elif style == "cbk_week":
                if not cbk_rows:
                    raise RuntimeError(cbk_error or "CBK bulletin figures unavailable")
                image = render_extra.render_cbk_week(cbk_rows, cbk_month, OUT_DIR / f"row{i + 2}_cbk_week.png")
                v = values
                alt = (f"Bar chart of Kenya's domestic debt in the last {min(12, len(cbk_rows))} CBK Weekly Bulletins, "
                       f"latest {v['cbk_dom']} on {v['cbk_dom_as_at']}, {v['cbk_dom_change']} on the week before. External "
                       f"debt {v['cbk_ext_usd']} ({v['cbk_ext_month']})"
                       + (f"; total public debt {v['cbk_total']} ({v['cbk_total_month']})." if v.get("cbk_total") else ".")
                       + " Source: Central Bank of Kenya, Weekly Bulletin.")
            elif visual == "terms_real":
                if history is None:
                    raise RuntimeError(history_error or "debt history unavailable")
                if not real:
                    raise RuntimeError("prices for the inflation adjustment unavailable")
                image = render_terms_chart(
                    history, live_row(figures, now), projection_point(figures, now),
                    OUT_DIR / f"row{i + 2}_terms_real.png", deflate=real["deflate"],
                    title=f"Kenya's public debt by president, adjusted with the GDP deflator (KSh trillion, {real['year']} prices)",
                    units_note="Source: Kenya Debt Counter (kenyadebtcounter.vercel.app), IEA Kenya, from CBK debt data "
                               "and the KNBS GDP deflator. See the notes below.")
                append_notes(image, "How to read this chart", real["notes"])
                alt = terms_alt_text(values, real=True)
            elif visual == "terms":
                if history is None:
                    raise RuntimeError(history_error or "debt history unavailable")
                image = render_terms_chart(history, live_row(figures, now), projection_point(figures, now),
                                           OUT_DIR / f"row{i + 2}_terms.png")
                alt = terms_alt_text(values)
            elif visual == "chart":
                # The debt-trend chart is the post's own video (no reply).
                if history is None:
                    raise RuntimeError(history_error or "debt history unavailable")
                today = now.astimezone(EAT).strftime("%Y-%m-%d")
                live = {"date": today, "total": figures["total"],
                        "domestic": figures["domestic"], "external": figures["external"]}
                video, _ = render_chart_video(history,
                                              live if live["domestic"] and live["external"] else None,
                                              OUT_DIR / f"row{i + 2}_chart.mp4", gdp=figures.get("gdp"))
                alt = chart_alt_text(figures, values)
            elif style in ("counter", "per_person"):
                as_of = "As at " + now.astimezone(EAT).strftime("%-d %b %Y, %H:%M EAT")
                video, gif = render(style, figures["total"], figures["gps"], figures["per_person"],
                                    OUT_DIR / f"row{i + 2}.mp4", as_of=as_of,
                                    debt_to_gdp=figures.get("debt_to_gdp"))
                alt = alt_text(style, figures, values, as_of)
            # "How to read" notes for every chart: under a picture (as on the
            # lenders chart), or as a picture in a reply under a video.
            how_to = None
            kind = visual if visual in ("terms", "chart") else style
            nt = notes_mod.notes_for(kind, values) if kind not in ("service", "lenders", "maturity", "terms_real") else None
            if nt and image:
                append_notes(image, nt[0], nt[1])
            elif nt and video and HOW_TO_REPLY:
                stub = OUT_DIR / f"row{i + 2}_{kind}_howto.png"
                append_notes(stub, nt[0], nt[1], mode="separate")
                how_to = notes_picture(stub)
                if how_to:
                    log(f"{label}: notes picture for a reply under the video: {how_to[0]}")
            log(f"{label}: {text!r} visual={visual or 'none'}")
            summary_line(f"**{label}** ({visual or 'none'}): {text}")
            if poll:
                log(f"{label}: poll ({POLL_HOURS:g} h): {poll}; answer after it closes: {thread!r} with visual {answer_visual}")
                summary_line(f"Poll: {' / '.join(poll)}")
            elif thread:
                log(f"{label}: reply (thread): {thread!r}")
                summary_line(f"Reply: {thread}")
            if reply_to:
                log(f"{label}: posted as a reply to {reply_to}")
            if reply:
                log(f"{label}: reply with chart {chart}: {reply!r}")
                summary_line(f"Reply (with the debt-trend chart): {reply}")
            if alt:
                log(f"{label}: alt text: {alt!r}")
            if image and notes_picture(image):
                log(f"{label}: second picture with the notes: {notes_picture(image)[0]}")
            want_tiktok = (row.get("tiktok") or "").strip().lower() in ("yes", "y", "true", "1")
            if want_tiktok and style != "counter":
                want_tiktok = False
                log(f"{label}: tiktok=yes ignored; only the counter video has a TikTok version.")
            # Every video ends with "Live figure: kenyadebtcounter.vercel.app",
            # so people who watch to the end know where to find the counter.
            if END_CARD and style != "assistant":  # the advert has its own end card
                video = with_end_card(label, "video", video)
                chart = with_end_card(label, "chart", chart)
            if DRY_RUN:
                if want_tiktok:
                    log(f"{label}: {tiktok_step(label, figures, values, now, i)}")
                log(f"{label}: dry run, not posted.")
                continue
            sheet.update(i, status="posting", note="Posting...")
            media_id = (upload_media(video, "video/mp4", "tweet_video") if video
                        else upload_media(image, "image/png", "tweet_image") if image else None)
            notes = [reply_skipped] if reply_skipped else []
            if media_id and alt:
                try:
                    set_alt_text(media_id, alt)
                except Exception as e:  # nice to have; post the video anyway
                    notes.append(f"Alt text not added: {str(e)[:200]}")
                    log(f"{label}: {notes[-1]}")
            media_ids = [media_id]
            extra = notes_picture(image) if media_id and image and not video else None
            if extra:  # the "how to read this chart" notes, as the post's second picture
                try:
                    notes_id = upload_media(extra[0], "image/png", "tweet_image")
                    try:
                        set_alt_text(notes_id, extra[1])
                    except Exception:
                        pass
                    media_ids.append(notes_id)
                except Exception as e:  # the chart still goes out without its notes
                    notes.append(f"Notes picture not added: {str(e)[:200]}")
                    log(f"{label}: {notes[-1]}")
            post_id = create_post(text, [m for m in media_ids if m], reply_to=reply_to or None,
                                  poll=poll or None)
            url = f"https://x.com/i/web/status/{post_id}"
            if reply:
                try:
                    chart_id = upload_media(chart, "video/mp4", "tweet_video")
                    try:
                        set_alt_text(chart_id, chart_alt)
                    except Exception:
                        pass
                    reply_id = create_post(reply, chart_id, reply_to=post_id)
                    notes.append(f"Chart reply: https://x.com/i/web/status/{reply_id}")
                except Exception as e:  # the main post is out; never repost it
                    notes.append(f"Posted, but the chart reply failed: {str(e)[:300]}")
                    log(f"{label}: {notes[-1]}")
            # The site link, in a reply under the post (unless the chart reply
            # above already carries it).
            if link_reply and not (reply and SITE_HOST in reply):
                try:
                    link_id = create_post(link_reply, reply_to=post_id)
                    notes.append(f"Link reply: https://x.com/i/web/status/{link_id}")
                except Exception as e:  # the main post is out; never repost it
                    notes.append(f"Posted, but the link reply failed: {str(e)[:300]}")
                    log(f"{label}: {notes[-1]}")
            if how_to:  # the video's "how to read" notes, as a picture in a reply
                try:
                    howto_id = upload_media(how_to[0], "image/png", "tweet_image")
                    try:
                        set_alt_text(howto_id, how_to[1])
                    except Exception:
                        pass
                    hid = create_post(f"How to read this video 👇\n👉 {rv.get('link') or SITE}", [howto_id], reply_to=post_id)
                    notes.append(f"How-to-read reply: https://x.com/i/web/status/{hid}")
                except Exception as e:  # the main post is out; never repost it
                    notes.append(f"Posted, but the how-to-read reply failed: {str(e)[:300]}")
                    log(f"{label}: {notes[-1]}")
            if poll and (row.get("reply") or "").strip():
                when = (now + timedelta(hours=POLL_HOURS, minutes=10)).astimezone(EAT).strftime("%Y-%m-%d %H:%M")
                sheet.append({"post_at": when, "text": row.get("reply", ""), "visual": answer_visual, "status": "ready",
                              "reply_to": post_id, "note": "The answer to the poll above, posted under it when it closes."})
                notes.append(f"Answer goes under the poll at {when}")
            elif thread:
                try:
                    thread_id = create_post(thread, reply_to=post_id)
                    notes.append(f"Reply: https://x.com/i/web/status/{thread_id}")
                except Exception as e:  # the main post is out; never repost it
                    notes.append(f"Posted, but the reply failed: {str(e)[:300]}")
                    log(f"{label}: {notes[-1]}")
            if want_tiktok:
                notes.append(tiktok_step(label, figures, values, now, i))
                summary_line(notes[-1])
            nxt = schedule_next(sheet, i, now)
            if nxt:
                notes.append(nxt)
            note = " | ".join(notes)
            sheet.update(i, status="posted", posted_at=now.astimezone(EAT).strftime("%Y-%m-%d %H:%M"),
                         post_url=url, note=note)
            log(f"{label}: posted {url}")
            summary_line(f"Posted: {url}")
        except Exception as e:
            failures += 1
            log(f"{label}: FAILED - {e}")
            summary_line(f"**{label} failed:** {e}")
            nxt = schedule_next(sheet, i, now)  # a failed week never ends the series
            sheet.update(i, status="failed", note=(str(e)[:400] + (f" | {nxt}" if nxt else "")))
    if len(due) > MAX_POSTS_PER_RUN:
        log(f"{len(due) - MAX_POSTS_PER_RUN} more due; they will go in the next run.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(metrics() if "--metrics" in sys.argv else main())
