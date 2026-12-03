#!/usr/bin/env python3
"""
Read CBK Weekly Bulletin PDFs and enter their debt figures in the IEA Kenya
Google Sheet, so the counter updates without anyone copying numbers by hand.

From each bulletin:
  Table "Government Domestic Debt" (Table 7 in recent bulletins): the right-most
    column's date and its gross domestic debt (KSh bn).
  Table "Public Debt" (Table 10): for each month shown, domestic debt (KSh bn),
    external debt (US$ bn and KSh bn) and total public debt (KSh bn); the last
    column is the latest month (marked * when provisional).
Tables are found by their titles, not their numbers (CBK renumbers them).

It then adds, in the sheet:
  debt_bulletin          one row per bulletin not already there:
                         bulletin_date | domestic_bn | domestic_as_at |
                         external_usd_bn | external_month | note
  debt_bulletin_monthly  a row for every Public Debt month that is new or
                         differs from the newest row already there for it:
                         month | domestic_bn | external_usd_bn | external_bn |
                         total_bn | bulletin_date | note

Nothing is written unless every check passes (all or nothing): the tables were
found; Table 10's domestic + external = total and its implied KSh/US$ rate is
plausible; Table 7's gross = securities + overdraft + other; dates make sense;
and the new figures are within 5% (domestic) and 10% (external US$) of the
previous bulletin row, the same limits df_debt_bulletin.R applies. If a check
fails the script exits with status 2 and the workflow opens an issue instead,
so a person enters the figures as before.

  python3 watch/read_bulletin.py URL_OR_PDF [...]            read and write
  python3 watch/read_bulletin.py --dry-run URL_OR_PDF [...]  read and check only

Needs: pdftotext (poppler-utils); for writing, google-auth + requests and
gsheets.json (service account with edit access) at the repository root.
Prints entered=true|false to $GITHUB_OUTPUT when run in Actions.
"""
import datetime as dt
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

SHEET_ID = "11Y_EoYqFJOTTubbBCQkh1gV3kbX1cVQHapdzbwWUXK4"
TAB = "debt_bulletin"
MONTHLY_TAB = "debt_bulletin_monthly"
HERE = os.path.dirname(os.path.abspath(__file__))
CREDS = os.path.join(os.path.dirname(HERE), "gsheets.json")
UA = "Mozilla/5.0 (compatible; KenyaDebtCounterBot/1.0; +https://kenyadebtcounter.vercel.app)"
MAX_DOM_CHANGE = 0.05
MAX_USD_CHANGE = 0.10
MON = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]
NUM_RE = re.compile(r"^-?\d{1,3}(?:,\d{3})*(?:\.\d+)?$|^-?\d+(?:\.\d+)?$")


class BulletinError(Exception):
    pass


def num(tok):
    return float(tok.replace(",", ""))


def pdf_text(src):
    """pdftotext -raw of a local PDF or a URL."""
    path = src
    tmp = None
    if re.match(r"https?://", src):
        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        req = urllib.request.Request(src.replace(" ", "%20"), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=90) as r:
            tmp.write(r.read())
        tmp.close()
        path = tmp.name
    try:
        return subprocess.run(["pdftotext", "-raw", path, "-"], check=True,
                              capture_output=True, text=True).stdout
    finally:
        if tmp:
            os.unlink(tmp.name)


def section(text, title_re):
    """Text from the table title to its 'Source:' line."""
    m = re.search(title_re, text, re.I | re.M)
    if not m:
        raise BulletinError(f"table not found ({title_re})")
    rest = text[m.end():]
    end = re.search(r"^\s*Source\s*:", rest, re.I | re.M)
    return rest[: end.start()] if end else rest[:3000]


def labelled_rows(body, n):
    """[(label, [n numbers]), ...]: label words, then a run of n numbers."""
    rows, label, nums = [], [], []
    for tok in body.split():
        if NUM_RE.match(tok):
            nums.append(num(tok))
            if len(nums) == n:
                rows.append((" ".join(label), nums))
                label, nums = [], []
        else:
            if nums:  # a short run of numbers belonged to the label (e.g. footnote digits)
                label += [str(x) for x in nums]
                nums = []
            label.append(tok)
    return rows


def bulletin_date(text, src):
    found = {}
    for m in re.finditer(r"Weekly\s+Bulletin\s*[-–—|]?\s*(?:Week\s+Ending\s+)?([A-Z][a-z]+)\s+(\d{1,2}),?\s*(\d{4})", text):
        if m.group(1) in MONTH_NAMES:
            d = dt.date(int(m.group(3)), MONTH_NAMES.index(m.group(1)) + 1, int(m.group(2)))
            found[d] = found.get(d, 0) + 1
    if found:
        return max(found, key=found.get)
    m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)"
                  r"(?:%20|\s|,)+(\d{1,2})(?:%20|\s|,)+(\d{4})", src)
    if m:
        return dt.date(int(m.group(3)), MONTH_NAMES.index(m.group(1)) + 1, int(m.group(2)))
    raise BulletinError("bulletin date not found")


def read(src):
    text = pdf_text(src)
    bdate = bulletin_date(text, src)

    # Government Domestic Debt: header dates like 13-Nov-26.
    sec = section(text, r"Table\s+\d+\s*:\s*Government\s+Domestic\s+Debt\s*\(KSh\s+Billion\)")
    dates = re.findall(r"\b(\d{1,2})-([A-Z][a-z]{2})-(\d{2,4})\b", sec)
    if not dates:
        raise BulletinError("Government Domestic Debt: no column dates")
    cols = []
    for d, mo, y in dates:
        y = int(y) + (2000 if len(y) == 2 else 0)
        cols.append(dt.date(y, MON[mo.lower()], int(d)))
    if any(b <= a for a, b in zip(cols, cols[1:])):
        raise BulletinError(f"Government Domestic Debt: column dates not in order: {cols}")
    n = len(cols)
    lines = sec.splitlines()
    head_at = max(i for i, l in enumerate(lines) if re.search(r"\b\d{1,2}-[A-Z][a-z]{2}-\d{2,4}\b", l))
    rows = labelled_rows("\n".join(lines[head_at + 1:]), n)
    def row(pat):
        hits = [v for l, v in rows if re.search(pat, l, re.I) and "%" not in l]  # skip "(As % of ...)" rows
        if not hits:
            raise BulletinError(f"Government Domestic Debt: row '{pat}' not found")
        return hits[0]
    gross = row(r"Gross\s+Domestic\s+Debt")
    secs, od, other = row(r"Total\s+Securities"), row(r"Overdraft"), row(r"Other\s+Domestic\s+debt")
    if abs(secs[-1] + od[-1] + other[-1] - gross[-1]) > 0.5:
        raise BulletinError(f"Government Domestic Debt: {secs[-1]} + {od[-1]} + {other[-1]} != gross {gross[-1]}")
    dom_as_at, dom = cols[-1], gross[-1]
    if not (bdate - dt.timedelta(days=28) <= dom_as_at <= bdate):
        raise BulletinError(f"Government Domestic Debt: latest date {dom_as_at} not within 4 weeks before {bdate}")

    # Public Debt: header months like Jun-26, Sep-2026* or "Aug-\n2026*".
    sec = section(text, r"Table\s+\d+\s*:\s*Public\s+Debt\s*$")
    first_row = re.search(r"Domestic\s+debt", sec, re.I)
    if not first_row:
        raise BulletinError("Public Debt: no 'Domestic debt' row")
    head, body = sec[: first_row.start()], sec[first_row.start():]
    months = []
    for mo, y, star in re.findall(r"\b([A-Z][a-z]{2})-\s*(\d{4}|\d{2})(?!\d)(\*?)", head):
        y = int(y) + (2000 if len(y) == 2 else 0)
        months.append((dt.date(y, MON[mo.lower()], 1), star == "*"))
    if not months:
        raise BulletinError("Public Debt: no column months")
    if any(b[0] <= a[0] for a, b in zip(months, months[1:])):
        raise BulletinError(f"Public Debt: column months not in order: {[m for m, _ in months]}")
    n = len(months)
    rows = labelled_rows(body, n)
    def prow(pat, not_pat=None):
        hits = [v for l, v in rows if re.search(pat, l, re.I) and not (not_pat and re.search(not_pat, l, re.I))]
        if not hits:
            raise BulletinError(f"Public Debt: row '{pat}' not found")
        return hits[0]
    pdom = prow(r"^Domestic\s+debt")
    pusd = prow(r"External\s+debt\s*\(USD")
    pksh = prow(r"External\s+debt\s*\(Ksh")
    ptot = prow(r"^Public\s+Debt\s*\(Ksh", r"External")
    monthly = []
    for i, (m, prov) in enumerate(months):
        if abs(pdom[i] + pksh[i] - ptot[i]) > 0.5:
            raise BulletinError(f"Public Debt {m:%b %Y}: {pdom[i]} + {pksh[i]} != total {ptot[i]}")
        rate = pksh[i] / pusd[i]
        if not 80 < rate < 250:
            raise BulletinError(f"Public Debt {m:%b %Y}: implied rate {rate:.2f} KSh/US$ is implausible")
        monthly.append({"month": m, "dom": pdom[i], "usd": pusd[i], "ksh": pksh[i], "tot": ptot[i], "prov": prov})
    if monthly[-1]["month"] > bdate.replace(day=1):
        raise BulletinError(f"Public Debt: latest month {monthly[-1]['month']} is after the bulletin date")
    return {"src": src, "date": bdate, "dom": dom, "dom_as_at": dom_as_at,
            "ext_usd": monthly[-1]["usd"], "ext_month": monthly[-1]["month"],
            "ext_prov": monthly[-1]["prov"], "monthly": monthly}


# ---------------------------------------------------------------- the sheet
def session():
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account
    if not os.path.exists(CREDS):
        raise BulletinError(f"no Google service-account credentials at {CREDS}")
    creds = service_account.Credentials.from_service_account_file(
        CREDS, scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return AuthorizedSession(creds)


BASE = f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}/values"


def get_rows(s, rng):
    r = s.get(f"{BASE}/{rng}", params={"valueRenderOption": "UNFORMATTED_VALUE",
                                       "dateTimeRenderOption": "FORMATTED_STRING"})
    r.raise_for_status()
    return (r.json().get("values") or [])[1:]  # without the header


def as_date(v):
    """A sheet value (text like 2026-11-27 / 2026-09, or a serial number) -> date."""
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
    v = str(v).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%b-%Y", "%b %Y"):
        try:
            return dt.datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    return None


def as_num(v):
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def plan_writes(bulletins, sheet_rows, sheet_monthly):
    """Rows to append to each tab, after checking each bulletin against the one before."""
    have = {}
    for r in sheet_rows:
        d = as_date(r[0] if r else None)
        if d:
            have[d] = r
    prev = None
    if have:
        last = have[max(have)]
        prev = {"date": max(have), "dom": as_num(last[1]), "usd": as_num(last[3])}
    new_rows, new_monthly, notes = [], [], []
    newest = {}  # month -> (bulletin_date, values) of the newest row per month
    for r in sheet_monthly:
        m, b = as_date(r[0] if r else None), as_date(r[5] if len(r) > 5 else None)
        if m and (m.replace(day=1) not in newest or (b or dt.date.min) >= newest[m.replace(day=1)][0]):
            newest[m.replace(day=1)] = (b or dt.date.min, [as_num(x) for x in r[1:5]])
    for b in sorted(bulletins, key=lambda x: x["date"]):
        if b["date"] in have:
            notes.append(f"{b['date']}: already in '{TAB}', skipped")
            continue
        if prev and prev["date"] < b["date"]:
            if prev["dom"] and abs(b["dom"] / prev["dom"] - 1) > MAX_DOM_CHANGE:
                raise BulletinError(f"{b['date']}: domestic {b['dom']} moved more than 5% from {prev['dom']} ({prev['date']})")
            if prev["usd"] and abs(b["ext_usd"] / prev["usd"] - 1) > MAX_USD_CHANGE:
                raise BulletinError(f"{b['date']}: external US$ {b['ext_usd']} moved more than 10% from {prev['usd']} ({prev['date']})")
        tables = "Tables 7 and 10"
        new_rows.append([b["date"].isoformat(), b["dom"], b["dom_as_at"].isoformat(), b["ext_usd"],
                         b["ext_month"].isoformat(),
                         f"Weekly Bulletin {b['date'].day} {b['date']:%b %Y} ({tables}); "
                         f"{'external provisional' if b['ext_prov'] else 'external final'}; entered automatically"])
        have[b["date"]] = new_rows[-1]
        prev = {"date": b["date"], "dom": b["dom"], "usd": b["ext_usd"]}
        for m in b["monthly"]:
            vals = [m["dom"], m["usd"], m["ksh"], m["tot"]]
            old = newest.get(m["month"])
            if old and old[0] > b["date"]:
                continue  # a newer bulletin already gave this month
            if old and all(o is not None and abs(o - v) < 0.005 for o, v in zip(old[1], vals)):
                continue  # unchanged
            new_monthly.append([m["month"].isoformat(), *vals, b["date"].isoformat(),
                                f"Weekly Bulletin {b['date'].day} {b['date']:%b %Y}, Table 10"
                                f"{'; provisional' if m['prov'] else ''}; entered automatically"
                                f"{'; revised' if old else ''}"])
            newest[m["month"]] = (b["date"], vals)
    return new_rows, new_monthly, notes


def append(s, tab, cols, rows):
    if not rows:
        return
    r = s.post(f"{BASE}/{tab}!A:{cols}:append",
               params={"valueInputOption": "USER_ENTERED", "insertDataOption": "INSERT_ROWS"},
               json={"values": rows})
    r.raise_for_status()


def output(**kv):
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    if not args:
        sys.exit(__doc__)
    try:
        bulletins = []
        for src in args:
            b = read(src)
            bulletins.append(b)
            print(f"{b['date']}: domestic {b['dom']:,.2f} bn as at {b['dom_as_at']}; external US$ {b['ext_usd']} bn "
                  f"({b['ext_month']:%b %Y}{', provisional' if b['ext_prov'] else ''}); Public Debt months: "
                  + ", ".join(f"{m['month']:%b %Y}" for m in b["monthly"]))
        s = None if dry and not os.path.exists(CREDS) else session()
        sheet_rows = get_rows(s, f"{TAB}!A:F") if s else []
        sheet_monthly = get_rows(s, f"{MONTHLY_TAB}!A:G") if s else []
        new_rows, new_monthly, notes = plan_writes(bulletins, sheet_rows, sheet_monthly)
    except BulletinError as e:
        print(f"::error::Could not enter the bulletin automatically: {e}")
        output(entered="false")
        sys.exit(2)
    for n in notes:
        print(n)
    for r in new_rows:
        print(f"+ {TAB}: {r}")
    for r in new_monthly:
        print(f"+ {MONTHLY_TAB}: {r}")
    if dry:
        print("Dry run: nothing written.")
        output(entered="false")
        return
    append(s, TAB, "F", new_rows)
    append(s, MONTHLY_TAB, "G", new_monthly)
    print(f"Written: {len(new_rows)} row(s) to '{TAB}', {len(new_monthly)} to '{MONTHLY_TAB}'.")
    output(entered="true" if (new_rows or new_monthly) else "false")


if __name__ == "__main__":
    main()
