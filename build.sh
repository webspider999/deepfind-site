#!/bin/sh
# Builds deepfind.com into ./public from the commits pinned in site.lock. Run by Vercel (vercel.json buildCommand) and by CI.
set -eu
. ./site.lock

fetch() {  # fetch <repo> <commit> <dir>: exactly that commit, nothing newer
  rm -rf "$3"
  git init -q "$3"
  git -C "$3" fetch -q --depth 1 "$1" "$2"
  git -C "$3" checkout -q FETCH_HEAD
  test "$(git -C "$3" rev-parse HEAD)" = "$2"
}
fetch "$RECORDS_REPO" "$RECORDS_COMMIT" _records
fetch "$FORMAT_REPO" "$FORMAT_COMMIT" negative-result-record

# The format's own checks need jsonschema and rfc8785; kept out of the system's packages.
python3 -m pip install -q --disable-pip-version-check --target _pydeps -r negative-result-record/requirements.txt
export PYTHONPATH="$PWD/_pydeps"

# The store checks itself first: every record valid, every ledger line matching its file.
python3 _records/tools/check_store.py --format "$PWD/negative-result-record"
# Locally, when site.lock has moved: WRITE_FUNCTION=1 sh build.sh writes the store's issued numbers and the pages' look into
# api/lookup.py first (commit it with site.lock). Vercel never sets it, so a stale function fails check_site below.
if [ "${WRITE_FUNCTION:-0}" = "1" ]; then python3 build.py --function --records _records; fi
python3 build.py --records _records --out public
python3 check_site.py --records _records --out public
# The tests run once per push, in GitHub Actions (.github/workflows/test.yml, job site-tests), not in Vercel's build: they
# were 11 of its 12 minutes, billed as build minutes, on top of three runs in CI (Web, 6 Dec 2026). A change the tests catch
# still never goes live: Vercel's Deployment Check holds each production deployment off deepfind.com until site-tests
# passes on its commit. Vercel's build keeps the store's check and check_site above, on the very files it serves.
# Locally: RUN_TESTS=1 sh build.sh.
if [ "${RUN_TESTS:-0}" = "1" ]; then
  python3 -m pip install -q --disable-pip-version-check --target _pydeps pytest==9.2.0
  python3 -m pytest -q -p no:cacheprovider tests
fi
