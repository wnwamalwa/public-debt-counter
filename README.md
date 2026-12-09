# Kenya National Debt Counter — Data Pipeline

R scripts and GitHub Actions workflows that keep the Kenya Debt Counter's
Supabase tables (and, through them, `kenyadebtcounter.vercel.app` and its
API at `https://kenyadebtcounter.vercel.app/api/...`) up to date. The old
`kenyadebtcounter.or.ke` domains and the DigitalOcean R API are retired.

## Pipelines

| Script | Source data | Supabase tables | Workflow |
|---|---|---|---|
| `df_debt.R` | CBK public debt CSV | `df_debt_historical`, `df_debt_current`, `df_debt_growth_per_sec` | `.github/workflows/cbk-debt-watch.yml` |
| `df_gdp.R` | Google Sheet `gdp` tab | `df_gdp`, `df_gdp_metrics` | `.github/workflows/gdp-population-sheet-sync.yml` |
| `df_pop.R` | Google Sheet `population` tab | `df_pop`, `df_pop_metrics` | `.github/workflows/gdp-population-sheet-sync.yml` |
| `df_forex.R` | CBK monthly exchange rate (end period) CSV | `df_forex` | `.github/workflows/cbk-indicators.yml` |
| `df_wacd.R` | CBK revenue & expenditure CSV (interest columns) | `df_wacd`, `df_wacd_metrics` | `.github/workflows/cbk-indicators.yml` |
| `df_finance.R` | CBK revenue & expenditure CSV | `df_finance`, `df_finance_metrics` | `.github/workflows/cbk-indicators.yml` |
| `gdp_g.R` | various | corresponding tables | not scheduled |
| `web-analytics/collect.mjs` | Vercel Web Analytics (kenyadebtcounter.vercel.app) | `web_daily`, `web_daily_breakdown` | `.github/workflows/web-analytics.yml` (daily) |
| `web-analytics/collect-reach.mjs` | Google Analytics 4 (ieakenya.or.ke), sheet tab `x_metrics` (X views) | `reach_totals` | same workflow |
| `web-analytics/build-report.mjs` | `web_daily`, `web_daily_breakdown`, `reach_totals` | PDF in Storage `reports/readers/` | same workflow, 2nd of each month |

`df_forex.R`, `df_wacd.R` and `df_finance.R` share `pipeline_helpers.R`: they
find the current CBK file link on the page each run (CBK renames files on every
upload), back a table up before replacing it and restore it if the upload
fails, and post their key results as annotations on the GitHub Actions run.
Run any of them with `DRY_RUN=true` to calculate without writing; manual runs
of the workflow are dry runs unless you untick the box.

**Workflows started from Supabase.** GitHub drops most frequent scheduled
runs, so Supabase (`pg_cron` + `pg_net`, see `sql/github_cron.sql`) also starts
the X posts workflow at :07 and :37 and the debt counter at 08:53, 13:53 and
18:53 Nairobi time, through GitHub's API, with `source=cron` so they behave like
scheduled runs. The GitHub schedules remain as a backup. The GitHub token
(Actions read/write on this repository only) is kept in Supabase Vault; renew it
before it expires.

**Weekly bulletin, entered automatically.** Every Saturday (CBK publishes on
Fridays) `.github/workflows/debt-bulletin.yml` looks for a new CBK Weekly
Bulletin. `watch/read_bulletin.py` reads its Government Domestic Debt and Public
Debt tables and adds the rows to the sheet's `debt_bulletin` and
`debt_bulletin_monthly` tabs, then the counter updates in the same run. Nothing
is written unless every check passes (tables found, totals add up, figures
within 5% domestic / 10% external of the previous bulletin); otherwise an issue
asks for the figures to be entered by hand.

**Debt growth per second.** Every time a new confirmed actual figure comes
in, for domestic or external debt (a new row in the sheet's `debt_bulletin` or
`debt_bulletin_monthly` tab, or a new CBK monthly file), `df_debt_bulletin.R`
re-estimates growth per second from the data. The counter must never
overstate the debt, so each part (domestic, external) grows at the lower of
that re-estimate and the current Budget's planned net borrowing (the cap,
on by default; update the Budget figures in `df_debt_bulletin.R` each June). External debt
starts from the lower of its latest official figure and that figure's value at
today's exchange rate (`EXTERNAL_HOLD`, on by default), then grows at its capped
re-estimate.

`df_gdp.R`/`df_pop.R` read the same IEA Kenya Google Sheet
(`quarterly_macro_debt_report_ieakenya`) that the `quarterly-macro-debt-report`
repo's Quarto report reads. That sheet's own `gdp`/`population` tabs are rebuilt
at the start of every run of the GDP & population workflow by
`watch/rebuild_gdp_pop.py`, from the KNBS figures in
`watch/knbs_anchors.json` (monthly compound interpolation between them, the
last rate carried forward to today). Add a new KNBS figure to that file when
it is published. These two scripts then mirror that series into Supabase so
the live site's counters and charts stay in sync with it.

Every June the "New data to enter in the sheet" issue (`watch/check_reports.py`)
reminds you to add the new KNBS figures to `watch/knbs_anchors.json`.

## Readership (Vercel Web Analytics)

`web-analytics/collect.mjs` copies the site's Vercel Web Analytics into
Supabase every day (the last 3 days, re-fetched so late data settles), so the
history is kept whatever Vercel's reporting window is (one month on Hobby).
`visitor_metrics_summary_vercel` adds it up, and `visitor_metrics_summary` now
reads from it (the old session-tracker version is kept as
`visitor_metrics_summary_legacy`). On the 2nd of each month the same workflow
builds the PDF readership report (`build-report.mjs`) and uploads it to the
public Storage bucket `reports` as `readers/<YYYY-MM>.pdf` and
`readers/latest.pdf`; the site's `/readers` page links to it.

One-off setup: run `sql/web_analytics.sql` in the Supabase SQL editor, add the
`VERCEL_TOKEN` secret, then run the workflow by hand with **days = 31** to fill
the past month. `npm run sample` in `web-analytics/` builds a sample report with
made-up figures, to check the layout.

## Required repository secrets

Settings → Secrets and variables → Actions:

- `SUPABASE_URL` — `https://peoibpmmyflplirzjefk.supabase.co`
- `SUPABASE_SERVICE_ROLE` — service_role key for that project (write access,
  bypasses RLS). Verify any candidate key first with
  `scripts/check-supabase-key.sh` before pasting it here (script lives
  alongside this project, not in this repo).
- `VERCEL_TOKEN` — a Vercel access token that can read the `iea-kenya` team
  (Vercel → Account Settings → Tokens; scope it to that team). Used only by the
  readership workflow.
- `GSHEET_SERVICE_ACCOUNT` — base64-encoded service-account JSON
  (`iea-kenya-ci-reports@iea-pipeline.iam.gserviceaccount.com`), already
  shared as Viewer on the sheet. Same value used by the
  `quarterly-macro-debt-report` repo's `render-pdf.yml`.

Never commit `.Renviron`, `gsheets.json`, or anything under `secrets/` /
`.secrets/` — all already covered by `.gitignore`.

## First real run

Both `df_gdp.R` and `df_pop.R` currently default to `DRY_RUN <- TRUE` (prints
a summary, uploads nothing) since they're new. Once a dry run's output looks
right, flip that line to `FALSE` and commit — the scheduled workflow will
then actually upsert into Supabase on its next run (or trigger it manually
from the Actions tab to confirm immediately).
