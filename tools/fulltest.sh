#!/bin/sh
# Runs the site tests, one file at a time (the suite fills /tmp otherwise), and records each file that passes on this
# tree in .tested/<tree>/<file>; the pre-push hook requires every tests/test_*.py there (L-day19-7). With no arguments it
# runs every file (about two hours); with file names, only those, so two halves can run side by side.
cd "$(git rev-parse --show-toplevel)" || exit 1
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "fulltest: commit first, so the pass names a tree"; exit 1; }
tree=$(git rev-parse "HEAD^{tree}")
export PYTHONPATH="$PWD/_pydeps"
[ $# -gt 0 ] || set -- tests/test_*.py
mkdir -p ".tested/$tree"
for t in "$@"; do
  b=/tmp/pt-$(basename "$t" .py); rm -rf "$b"
  python3 -m pytest -q -p no:cacheprovider --basetemp="$b" "$t" | tail -1 | grep -q " passed" || { echo "fulltest: $t failed"; rm -rf "$b"; exit 1; }
  rm -rf "$b"; date -u +%FT%TZ > ".tested/$tree/$(basename "$t")"; echo "fulltest: $t passed"
done
