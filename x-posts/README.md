# X posts from the IEA Kenya account

`.github/workflows/x-posts.yml` runs every hour (at :07 Nairobi time). It posts
the rows of the **`x_posts`** tab in the IEA Google Sheet whose status is
`ready` and whose time has come, from the **IEA Kenya** X account. The tab is
created with its headers on the first run.

Nothing goes out unless someone sets a row to `ready`, so whoever edits the
tab (e.g. Communications) approves every post.

## Writing a post (one row each)

| Column | What to put |
|---|---|
| `post_at` | When to post, Nairobi time: `2026-11-10 09:00` (it goes out within the hour) |
| `text` | The post, with `{placeholders}` for live figures (below). Max 280 characters once filled in. For a different wording each week, separate wordings with a line holding only `\|\|`, or write `@name` to use the wordings under that name in `templates.json` (`@counter`, `@projection`, `@per_person`, `@since`, `@terms_real`, `@service`, `@maturity`, `@lenders`, `@milestone`, `@interest`, `@cbk_week`). |
| `visual` | `counter` (video of the ticking total), `per_person`, `chart` (the animated debt-trend chart as the post's video), `terms` / `terms_real` (debt by president, plain or adjusted with the GDP deflator), `service` (debt service in the latest fiscal year), `maturity` (when the debt falls due, end June), `lenders` (who Kenya owes: debt by lender at home and abroad, from the Annual Public Debt Report; update the figures in `render_fri.py` each year), `counter+chart` (adds a reply with the animated debt-trend chart), `per_person+chart`, `milestone` (video: the countdown to the next trillion), `milestone_crossed` (video: the trillion just passed), `interest` (video: the interest paid every second and where the money comes from, borrowed or from taxes; Budget figures in `budget.py`; update them each year), `cbk_week` (picture: the latest CBK Weekly Bulletin against the weeks before), `map` (video: the IMF world map of debt as % of GDP, zooming to Africa and the EAC, with Kenya's rank at each level, then the EAC as bars), `gauge` (video: a needle sweeping to the present value of debt against the 55% limit), `sectors` (video: interest against what the government spent on education, security, health and other sectors; figures in `budget.py`, update each year), `decade` (picture: the debt ten years ago against today), or `none` |
| `status` | `draft` while writing; **`ready`** to post. The job then sets `posting`, `posted`, `failed` or `missed`. |
| `posted_at`, `post_url`, `note` | Filled in by the job. |
| `reply` | Optional. Text posted as a reply under the post, making a thread (same placeholders, wordings and `@name`; e.g. `@interest_reply`). |
| `poll` | Optional. 2 to 4 answers separated by `\|` (each at most 25 characters): the post becomes a poll, open for 24 hours (`X_POSTS_POLL_HOURS`). X allows no picture with a poll, so the row's `visual` is used for the answer instead: when the poll closes, the job posts `reply` under it, with that visual. Example: `text` `@poll_per_person`, `poll` `KSh 25,000 \| KSh 100,000 \| KSh 250,000 \| KSh 1 million`, `reply` `@poll_per_person_answer`, `visual` `per_person`. |
| `reply_to` | Set by the job for poll answers: the post the row replies to. |
| `repeat` | Optional. `weekly` or `fortnightly`: after the row goes out, the job adds the same post 7 (or 14) days later as a new `ready` row, so it repeats every week. To stop, set the next row's status to `stop`. |

Wednesdays alternate between the debt service and maturity pictures: two rows a week apart, each `fortnightly`. Other weekly posts: Monday 09:00, the counter video
(`visual` `counter`); Tuesday 09:00, the debt-trend chart (`visual` `chart`,
text about the rise since August 2022). Both have `repeat` `weekly`.

### Kiswahili

Kiswahili wordings are in `templates.json` with `_sw` names: `@counter_sw`,
`@per_person_sw`, `@projection_sw`, `@milestone_sw`, `@interest_sw`. Their
figures are written the Kiswahili way (`{debt_total_sw}` = KSh trilioni 13.78,
`{milestone_date_sw}` = 11 Februari 2027). The videos stay in English.

### Results

Every Monday the **X posts results** workflow reads the views, likes, reposts,
replies, quotes and bookmarks of the posts made in the last 14 days and writes
them to the `x_metrics` tab (older posts stay there as last read), with a table by kind of post in
the run's summary, so you can see which kinds work. Run it any time from the
Actions tab. The `link_clicks` column counts clicks on the site link (X gives it
only for the account's own posts of the last 30 days; blank if X refuses).

### The Fiscal Assistant advert (`visual` = `assistant`)

A 35–40 second video advertising the site's AI Fiscal Assistant: a question is
typed into the chat, the assistant answers word by word, and an end card invites
people to ask their own (`render_assistant.py`). Use `text` `@assistant` (three
wordings in templates.json, with `{assistant_question}`) and `repeat`
`fortnightly`. The link in the reply goes to `/assistant`, not the counter.

The questions and answers are in `assistant_ads.json`, taken in turn (the first
advert uses the first question). Answers are the live assistant's own words,
recorded with `python record_assistant.py` (it drops the "Next questions" line
and the sources), with the date recorded. Review them before committing: they
go out as recorded. Re-record when new figures change the numbers. A question
with no recorded answer is not posted (the row's note says so).

### The site link and the video end card

X shows posts that contain a link to fewer people, so the line holding `{link}`
(for example `👉 Watch it live: {link}`) is taken out of the post and posted as
the first reply under it; a bare `👉 {link}` becomes `👉 Live figure and charts:
{link}`. Rows that are themselves replies keep the link inline. Set
`X_POSTS_LINK_IN_REPLY=false` to keep links in the post.

Every video ends with a 2.5-second card: "Live figure: kenyadebtcounter.vercel.app".
Set `X_POSTS_END_CARD=false` to leave it off.

### Posts the job adds by itself

Each is added once, as a `ready` row with `auto: ...` in its note, so you can
edit its time or text, or set its status to `stop` to skip it.
`X_POSTS_AUTO=off` (a repository variable) turns them off.

- **Milestones**: when the next round trillion is 30, 7 and 1 day(s) away at
  today's pace, a countdown video (`milestone`) at 15:30 (the 1-day one within
  the hour); when the counter passes it, a `milestone_crossed` video within the hour.
- **CBK Weekly Bulletin**: when a new bulletin is in the `debt_bulletin` tab
  (entered by `watch/read_bulletin.py` or by hand), a `cbk_week` picture at the
  next 10:00.

A row more than 12 hours late is marked `missed` rather than posted (set a new
time and `ready` again to post it).

Placeholders: `{debt_total}` (KSh 13.71 trillion), `{debt_total_full}`,
`{debt_per_person}`, `{growth_per_second}`, `{growth_per_day}`, `{domestic}`,
`{external}`, `{domestic_share}`, `{external_share}`, `{population}`,
`{debt_to_gdp}`, `{date}`, `{time}`, `{since_increase}`, `{since_from}`,
`{since_to}`, `{since_per_year}`, `{since_times}` (change since the start of 2003), and `{link}`
(the dashboard, tagged so visits from X can be counted).
Milestones: `{milestone_target}`, `{milestone_to_go}`, `{milestone_days}`,
`{milestone_date}`, `{milestone_passed}`, `{milestone_passed_date}`, `{milestone_next_days}`.
Interest: `{interest_fy}`, `{interest_year}`, `{interest_per_second}`,
`{interest_per_day}`, `{interest_gap}`, `{interest_borrowed_share}`, `{interest_from_taxes}`, `{primary_balance}`, `{primary_surplus}`, `{primary_word}`
(surplus/deficit), `{deficit_year}`. CBK bulletin: `{cbk_date}`, `{cbk_dom}`,
`{cbk_dom_as_at}`, `{cbk_dom_change}`, `{cbk_ext_usd}`, `{cbk_ext_month}`,
`{cbk_total}`, `{cbk_total_month}`, `{cbk_dom_fy_change}`.
Map (IMF): `{imf_year}`, `{imf_kenya}`, `{world_rank}`, `{world_n}`, `{africa_rank}`,
`{africa_n}`, `{eac_rank}`, `{eac_n}`, `{world_avg}`, `{africa_avg}`, `{africa_top}`.
Gauge: `{pv_value}`, `{pv_period}`, `{pv_limit}`, `{pv_gap}`, `{pv_word}` (above/below).
Sectors: `{sectors_fy}`, `{sectors_interest}`, `{top_sector}`, `{top_sector_value}`,
`{others_combined}`, `{others_n}`. Ten years ago: `{decade_label}`, `{decade_then}`,
`{decade_now}`, `{decade_times}`, `{decade_gdp_then}`, `{decade_gdp_now}`.
Kiswahili: `{debt_total_sw}`, `{projection_year_end_sw}`, `{year_end_sw}`, `{date_sw}`,
`{milestone_target_sw}`, `{milestone_to_go_sw}`, `{milestone_days_sw}`, `{milestone_date_sw}`.

Example:

```
At {time} today, Kenya's public debt stood at {debt_total} ({debt_to_gdp} of GDP), rising by about {growth_per_second} every second.

👉 See the live figure, ticking right now: {link}
```

## Cost

Paid from the prepaid credit on IEA Kenya's X developer account (console.x.com
→ Credits). Roughly US$0.015 for a text post, more with a link or a video;
check Usage there. When the credit runs out, posts fail with a note and
nothing else is affected.

## Trying it

Actions → "X posts (IEA Kenya account)" → Run workflow, with **dry run** ticked:
it renders the due rows and shows them in the run summary without posting.
`only_row` posts one row now, whatever its time.

## Keys

Repository secrets `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`,
`X_ACCESS_TOKEN_SECRET`, from the "Kenya Debt Counter" app on IEA Kenya's X
developer account (permissions: Read and write). If a key leaks, regenerate it
there and update the secret. `x-posts-test/` on the Mac is the old test copy
for a personal account.


## TikTok (Monday counter video)

Rows with `tiktok` = `yes` also send a vertical (9:16) version of the counter
video to the IEA Kenya TikTok account, after the X post. A TikTok problem never
stops the X post; the result is written in the row's note. Only `counter`
rows have a TikTok version. Weekly repeats keep the `tiktok` setting.

**Mode** (repository variable `TIKTOK_MODE`):
- `inbox` (default): the video arrives in the TikTok app as a draft
  notification; open it, paste the caption from the row's note, and tap Post.
  Needs only the `video.upload` scope and no TikTok audit.
- `direct`: posts straight to the profile (`video.publish` scope). Until
  TikTok has audited the app, such posts are private (only visible to the
  account), and TikTok's sharing guidelines expect a person to confirm each
  post, so audit approval for a scheduled poster is not guaranteed.

**One-time setup**
1. developers.tiktok.com: sign in with the IEA Kenya TikTok account, create an
   app (Web), add **Login Kit** and **Content Posting API**, request the
   scopes `user.info.basic` and `video.upload`, and add the redirect URI
   `https://kenyadebtcounter.vercel.app/`. Submit the app for review.
2. Supabase SQL editor (keeps TikTok's refresh token fresh):
   `create table if not exists app_tokens (name text primary key, value text not null, updated_at timestamptz default now());`
   `alter table app_tokens enable row level security;`
3. On your computer: `python3 x-posts/tiktok_auth.py`, then save the printed
   token as the secret `TIKTOK_REFRESH_TOKEN`, and the app's Client key and
   secret as `TIKTOK_CLIENT_KEY` and `TIKTOK_CLIENT_SECRET`.
4. Test: Actions -> X posts -> Run workflow with Dry run ticked; the run's
   files include `rowN_tiktok.mp4`.
