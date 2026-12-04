#!/usr/bin/env bash
# Checks CBK's site for new Weekly Bulletin PDFs (since December 2026 listed via
# admin-ajax.php under /wp-content/uploads/documents/; before, /uploads/weekly_bulletin/).
#
#   watch/check_bulletin.sh
#
# Every bulletin link already seen is kept in watch/weekly_bulletin.seen; any
# link not in it is new. The first run only records what is there (no alert).
# Pages checked: $BULLETIN_PAGES (space-separated), by default CBK's Weekly
# Bulletin listings and home page. Prints changed=true|false and the new links
# to $GITHUB_OUTPUT when run in Actions; writes watch/weekly_bulletin.seen.new
# for the workflow to commit once the alert has been sent.
set -euo pipefail

PAGES="${BULLETIN_PAGES:-https://www.centralbank.go.ke/releases/weekly-bulletin/ https://www.centralbank.go.ke/reports/weekly-bulletin/ https://www.centralbank.go.ke/}"
UA="Mozilla/5.0 (compatible; KenyaDebtCounterBot/1.0; +https://kenyadebtcounter.vercel.app)"
BASE="${CBK_BASE:-https://www.centralbank.go.ke}"
DIR="$(cd "$(dirname "$0")" && pwd)"
SEEN="$DIR/weekly_bulletin.seen"
OUT="${GITHUB_OUTPUT:-/dev/stdout}"

links=""
# CBK's site since December 2026: the Weekly Bulletin page fills its table in
# the browser from admin-ajax.php (action get_filtered_documents, parent 9329),
# with PDFs under /wp-content/uploads/documents/. Ask for that list directly.
api="$(curl -fsSL --retry 3 --max-time 60 -A "$UA" -X POST "${CBK_AJAX:-$BASE/wp-admin/admin-ajax.php}" \
        --data-urlencode action=get_filtered_documents --data-urlencode "parent_id=${BULLETIN_PARENT_ID:-9329}" \
        --data-urlencode category_id=0 --data-urlencode with_category_id=0 --data-urlencode without_years=0 \
        --data-urlencode search= --data-urlencode page=1 --data-urlencode per_page=25 || true)"
found="$(printf '%s' "$api" | sed 's#\\/#/#g' | grep -oiE "https?://[^\"' ]*/wp-content/uploads/documents/[^\"' ]*bulletin[^\"' ]*\.pdf" || true)"
[ -n "$found" ] && links="$links"$'\n'"$found"
# The old pages (the site before December 2026), as a fallback.
for page in $PAGES; do
  html="$(curl -fsSL --retry 3 --max-time 60 -A "$UA" "$page" || true)"
  found="$(printf '%s' "$html" | grep -oiE "href=[\"'][^\"']*/uploads/(weekly_bulletin|documents)/[^\"']*\.pdf[\"']" \
           | sed -E "s/^href=[\"']|[\"']$//g" | grep -iE "bulletin" || true)"
  [ -n "$found" ] && links="$links"$'\n'"$found"
done
links="$(printf '%s\n' "$links" | sed '/^$/d' | sed -E "s#^/#$BASE/#; s/ /%20/g" | sort -u)"

if [ -z "$links" ]; then
  echo "::error::No weekly bulletin links found on: $PAGES (page layout may have changed)"
  exit 1
fi
count="$(printf '%s\n' "$links" | wc -l | tr -d ' ')"
echo "Bulletin links found: $count"

if [ ! -f "$SEEN" ]; then
  printf '%s\n' "$links" > "$SEEN.new"
  echo "First run: recorded $count bulletins; no alert."
  { echo "changed=false"; echo "first_run=true"; } >> "$OUT"
  exit 0
fi

# The same bulletin can appear under more than one address and file name (the
# site moved and renamed its files in December 2026), so links are compared by
# a key: the bulletin's date read from the file name ("November 27 2026",
# "23 October, 2026", "Week Ending November 13, 2026" -> 2026-11-27), or, when
# no date can be read, the file name in lower case with only letters and digits.
key() {
  python3 -c '
import re, sys, urllib.parse
M = {m: i for i, m in enumerate(["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"], 1)}
for line in sys.stdin:
    name = urllib.parse.unquote(line.strip().rsplit("/", 1)[-1])
    name = re.sub(r"^[0-9]+_", "", name)
    t = re.sub(r"[^a-z0-9]+", " ", name.lower())
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (\d{1,2}) (20\d\d)\b", t) \
        or re.search(r"\b(\d{1,2}) (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (20\d\d)\b", t)
    if m:
        g = m.groups()
        mon, day = (g[0], g[1]) if not g[0].isdigit() else (g[1], g[0])
        print(f"{g[2]}-{M[mon[:3]]:02d}-{int(day):02d}")
    else:
        print(re.sub(r"[^a-z0-9]", "", name.lower().replace(".pdf", "")))
'
}
seen_keys="$(key < "$SEEN" | sort -u)"
new="$(while IFS= read -r l; do k="$(printf '%s\n' "$l" | key)"; grep -qxF "$k" <<<"$seen_keys" || printf '%s\n' "$l"; done <<<"$links" | awk '!seen[$0]++' || true)"
# One link per new bulletin (CBK lists each PDF twice: View and Download).
new="$(printf '%s\n' "$new" | sed '/^$/d' | while IFS= read -r l; do printf '%s\t%s\n' "$(printf '%s\n' "$l" | key)" "$l"; done | sort -u -t$'\t' -k1,1 | cut -f2)"
if [ -z "$new" ]; then
  echo "No new bulletin."
  echo "changed=false" >> "$OUT"
else
  echo "NEW bulletin(s):"; printf '%s\n' "$new"
  sort -u "$SEEN" <(printf '%s\n' "$links") > "$SEEN.new"
  { echo "changed=true"; echo "links<<EOF_LINKS"; printf '%s\n' "$new"; echo "EOF_LINKS"; } >> "$OUT"
fi
