#!/usr/bin/env bash
# Makes sure watch/find_cbk_link.js can run: installs Playwright and its
# Chromium into watch/node_modules if they are not already available. On a
# GitHub runner this takes about a minute and happens only when a CBK page
# has no plain link to the file (check_cbk.sh and the R pipelines call it
# then). Prints nothing on success when everything is already there.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PW_VERSION="${PW_VERSION:-1.63.0}"
if (cd "$DIR" && node -e "require('playwright').chromium.executablePath()" >/dev/null 2>&1) \
   && (cd "$DIR" && node -e "const fs=require('fs');process.exit(fs.existsSync(require('playwright').chromium.executablePath())?0:1)" 2>/dev/null); then
  exit 0
fi
echo "Installing a headless browser (Playwright $PW_VERSION, Chromium) for the CBK link finder ..." >&2
npm install --silent --no-save --no-audit --no-fund --prefix "$DIR" "playwright@$PW_VERSION" >&2
(cd "$DIR" && npx --yes playwright install --with-deps chromium) >&2
