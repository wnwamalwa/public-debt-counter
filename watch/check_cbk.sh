#!/usr/bin/env bash
# Checks a CBK statistics page for a new version of a file.
#
#   watch/check_cbk.sh <name> <link-pattern> [page]
#   e.g. watch/check_cbk.sh public_debt 'Public(%20| |-)Debt\.csv'
#        watch/check_cbk.sh forex_monthly 'Monthly(%20| |-)exchange(%20| |-)rate(%20| |-)(\(|%28)?end(%20| |-)period(\)|%29)?\.csv' \
#          https://www.centralbank.go.ke/statistics/exchange-rate-statistics/
# [page] defaults to the Government Finance Statistics page. Each <name> keeps
# its own watch/<name>.state, so several pipelines can watch the same CBK file
# and each runs once per new version.
#
# The pattern should accept '%20', a literal space and a hyphen: CBK has
# published the same link all three ways (Oct 2026: "1071243323_Public Debt.csv",
# with a space; Nov 2026 redesign: "2042129127_Public-Debt.csv").
#
# If the page's HTML has no matching link (since the redesign the file lists
# are filled in by the page's script), the page is opened in a headless
# browser instead (find_cbk_link.js; setup_browser.sh installs it if needed).
#
# CBK re-uploads files under a new numeric prefix (42346012_Public Debt.csv ->
# 1071243323_Public Debt.csv), so the link is found on the page each time and
# compared, together with a SHA-256 of the file, against watch/<name>.state.
# Prints changed=true|false (and the URL) to $GITHUB_OUTPUT when run in Actions.
set -euo pipefail

NAME="$1"; PATTERN="$2"
PAGE="${3:-${CBK_PAGE:-https://www.centralbank.go.ke/statistics/government-finance-statistics/}}"
UA="Mozilla/5.0 (compatible; KenyaDebtCounterBot/1.0; +https://kenyadebtcounter.vercel.app)"
DIR="$(cd "$(dirname "$0")" && pwd)"
STATE="$DIR/$NAME.state"
OUT="${GITHUB_OUTPUT:-/dev/stdout}"

html="$(curl -fsSL --retry 3 --max-time 60 -A "$UA" "$PAGE")"
path="$(printf '%s' "$html" | grep -oE "href=\"[^\"]*/[0-9]+_${PATTERN}\"" | head -1 | sed -E 's/^href="|"$//g' || true)"
if [ -z "$path" ]; then
  # Since CBK's 2026 redesign the file lists are filled in by the page's own
  # script, so the plain HTML has no links: open the page in a headless browser.
  echo "No plain link on the page; looking with a headless browser ..." >&2
  bash "$DIR/setup_browser.sh"
  path="$(node "$DIR/find_cbk_link.js" "$PAGE" "$PATTERN" || true)"
fi
if [ -z "$path" ]; then
  echo "::error::No link matching '${PATTERN}' found on $PAGE, in the HTML or with a browser (page layout may have changed)"
  exit 1
fi
case "$path" in http*) url="$path" ;; *) url="${CBK_BASE:-https://www.centralbank.go.ke}${path}" ;; esac
url="${url// /%20}"   # curl needs spaces encoded; also keeps the state file stable
# (CBK_BASE overrides the site root, for testing against a local copy of the page.)

tmp="$(mktemp)"
looks_csv() { [ -s "$1" ] && [ "$(wc -l < "$1")" -ge 5 ] && ! head -c 200 "$1" | grep -q '^[[:space:]]*<'; }
curl -fsSL --retry 3 --max-time 120 -A "$UA" -o "$tmp" "$url" || true
if ! looks_csv "$tmp"; then
  # From GitHub's servers CBK does not serve its CSVs to a plain download (a
  # few lines come back instead of the file), but it does to a browser.
  echo "Plain download is not a CSV ($(wc -l < "$tmp" 2>/dev/null || echo 0) lines: $(head -c 120 "$tmp" 2>/dev/null | tr '\n' ' ')); fetching it with a headless browser ..." >&2
  bash "$DIR/setup_browser.sh"
  node "$DIR/fetch_cbk_file.js" "$url" "$tmp" "$PAGE" || true
fi
if ! looks_csv "$tmp"; then
  echo "::error::Could not download a CSV from $url (plain download or browser)"
  rm -f "$tmp"; exit 1
fi
sha="$(sha256sum "$tmp" | cut -d' ' -f1)"
lines="$(wc -l < "$tmp" | tr -d ' ')"
last_row="$(grep -E '^[0-9]{4},' "$tmp" | tail -1 | cut -d, -f1,2 || true)"
rm -f "$tmp"

new_state="url=$url
sha256=$sha"
old_state="$(cat "$STATE" 2>/dev/null || true)"

echo "File      : $url"
echo "Rows      : $lines (latest year,month: $last_row)"
# A new version is new content: CBK also moves unchanged files to new
# addresses (as in its 2026 redesign), which is not a new version.
if [ "sha256=$sha" = "$(grep '^sha256=' "$STATE" 2>/dev/null || true)" ]; then
  [ "$new_state" = "$old_state" ] || echo "Note      : same file at a new address"
  echo "Status    : unchanged since last check"
  { echo "changed=false"; echo "url=$url"; echo "latest=$last_row"; } >> "$OUT"
else
  echo "Status    : NEW VERSION (previous: $(grep '^url=' "$STATE" 2>/dev/null | cut -d= -f2- || echo none))"
  printf '%s\n' "$new_state" > "$STATE.new"
  { echo "changed=true"; echo "url=$url"; echo "latest=$last_row"; } >> "$OUT"
fi
