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
python3 build.py --records _records --out public
python3 check_site.py --records _records --out public
