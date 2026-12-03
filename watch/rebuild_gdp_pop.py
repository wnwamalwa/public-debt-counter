#!/usr/bin/env python3
"""
Rebuild the "gdp" and "population" tabs of the IEA Kenya Google Sheet from
the KNBS anchor figures in watch/knbs_anchors.json.

Each tab's A:C columns (date, value, source) are spilled by an ARRAYFORMULA
from one hidden cell, E1: every row as "date,value,source", newest first,
joined with "|". This script writes only that cell. The series is:

  actual        each KNBS anchor (GDP: calendar year, dated 1 December;
                population: mid-year, dated 1 July)
  interpolated  the months between two anchors, growing at the constant
                compound monthly rate that joins them
  forecast      the months after the last anchor up to this month, at the
                last segment's rate, plus one row for today (part of a month
                of growth, by seconds elapsed, as df_gdp.R and df_pop.R work
                out the live figure)

df_gdp.R and df_pop.R then read the tabs and upload them to Supabase; they
refuse to run if the last row is more than 10 days old.

Before writing, the anchors already in the sheet are compared with the JSON
file: if the sheet has an actual figure the file does not (for example one
added by hand), nothing is written, so a newer KNBS figure is never lost.

  python3 watch/rebuild_gdp_pop.py            rebuild and write both tabs
  python3 watch/rebuild_gdp_pop.py --dry-run  show what would change only

Credentials: gsheets.json (service account with edit access to the sheet)
next to the repository root, as for df_gdp.R.
"""
import calendar
import datetime as dt
import json
import os
import sys

SHEET_ID = "11Y_EoYqFJOTTubbBCQkh1gV3kbX1cVQHapdzbwWUXK4"
TABS = ["gdp", "population"]
HERE = os.path.dirname(os.path.abspath(__file__))
ANCHORS = os.path.join(HERE, "knbs_anchors.json")
CREDS = os.path.join(os.path.dirname(HERE), "gsheets.json")
EAT = dt.timezone(dt.timedelta(hours=3))


def months_between(a, b):
    return (b.year - a.year) * 12 + b.month - a.month


def add_months(d, k):
    y, m = divmod(d.month - 1 + k, 12)
    return dt.date(d.year + y, m + 1, 1)


def fmt(v):
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def build(anchors, now):
    """[(date, value, source), ...] oldest first, from {date: value} anchors."""
    pts = sorted((dt.date.fromisoformat(d), float(v)) for d, v in anchors.items())
    if len(pts) < 2:
        raise ValueError("need at least two anchors")
    for d, _ in pts:
        if d.day != 1:
            raise ValueError(f"anchor {d} is not the first of a month")
    rows = []
    for (d0, v0), (d1, v1) in zip(pts, pts[1:]):
        n = months_between(d0, d1)
        if n <= 0:
            raise ValueError(f"anchors {d0} and {d1} are out of order")
        r = (v1 / v0) ** (1 / n)
        rows.append((d0, v0, "actual"))
        rows += [(add_months(d0, k), v0 * r ** k, "interpolated") for k in range(1, n)]
    last_d, last_v = pts[-1]
    rows.append((last_d, last_v, "actual"))
    today = now.date()
    this_month = today.replace(day=1)
    if last_d > this_month:
        raise ValueError(f"last anchor {last_d} is after this month")
    for k in range(1, months_between(last_d, this_month) + 1):
        rows.append((add_months(last_d, k), last_v * r ** k, "forecast"))
    if today.day != 1:
        start = dt.datetime.combine(this_month, dt.time(), EAT)
        end = dt.datetime.combine(add_months(this_month, 1), dt.time(), EAT)
        frac = (now - start).total_seconds() / (end - start).total_seconds()
        base = rows[-1][1]  # this month's row
        rows.append((today, base * r ** frac, "forecast"))
    return rows


def blob(rows):
    return "|".join(f"{d.isoformat()},{fmt(v)},{s}" for d, v, s in reversed(rows))


def actuals_in(cell):
    out = {}
    for part in (cell or "").split("|"):
        bits = part.split(",")
        if len(bits) == 3 and bits[2] == "actual":
            out[bits[0]] = float(bits[1])
    return out


def session():
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account
    if not os.path.exists(CREDS):
        sys.exit(f"No Google service-account credentials at {CREDS}.")
    creds = service_account.Credentials.from_service_account_file(
        CREDS, scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return AuthorizedSession(creds)


def main():
    dry = "--dry-run" in sys.argv
    data = json.load(open(ANCHORS))
    now = dt.datetime.now(EAT)
    s = session()
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}/values"
    problems = []
    for tab in TABS:
        anchors = data[tab]["anchors"]
        rows = build(anchors, now)
        r = s.get(f"{base}/{tab}!E1")
        r.raise_for_status()
        current = (r.json().get("values") or [[""]])[0][0]
        have = actuals_in(current)
        missing = {d: v for d, v in have.items()
                   if d not in anchors or abs(float(anchors[d]) / v - 1) > 1e-9}
        if missing:
            problems.append(f"{tab}: the sheet has actual figure(s) that watch/knbs_anchors.json does not: "
                            + ", ".join(f"{d} = {fmt(v)}" for d, v in sorted(missing.items()))
                            + ". Add them to the file (or correct it), then run again.")
            continue
        last = rows[-1]
        print(f"{tab}: {len(rows)} rows, {len(anchors)} KNBS anchors (last {max(anchors)}), "
              f"today {last[0]} = {last[1]:,.0f}; sheet's last row was {current.split(',', 1)[0] or 'empty'}")
        if dry:
            continue
        w = s.put(f"{base}/{tab}!E1", params={"valueInputOption": "RAW"},
                  json={"range": f"{tab}!E1", "values": [[blob(rows)]]})
        w.raise_for_status()
        print(f"{tab}: written.")
    if problems:
        sys.exit("\n".join(problems))


if __name__ == "__main__":
    main()
