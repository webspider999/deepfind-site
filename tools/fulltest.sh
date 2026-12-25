#!/bin/sh
# Runs the site tests, one file at a time (the suite fills /tmp otherwise), and records each file that passes on this
# tree in .tested/<tree>/<file>; the pre-push hook requires every tests/test_*.py there (L-day19-7). With no arguments it
# runs every file (about two hours); with file names, only those, so two halves can run side by side.
cd "$(git rev-parse --show-toplevel)" || exit 1
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "fulltest: commit first, so the pass names a tree"; exit 1; }
tree=$(git rev-parse "HEAD^{tree}")
# the caller's path is kept behind it: CI runs the script in a folder with no _pydeps (24 Dec 2026)
export PYTHONPATH="$PWD/_pydeps${PYTHONPATH:+:$PYTHONPATH}"
[ $# -gt 0 ] || set -- tests/test_*.py
mkdir -p ".tested/$tree"
for t in "$@"; do
  b=/tmp/pt-$(basename "$t" .py); rm -rf "$b"
  # pytest's own exit status, never its summary line: "2 failed, 647 passed" holds " passed" (20 Dec 2026, L-day20-1: two
  # failing tests went to main as passed, and the build failed in CI)
  python3 -m pytest -q -p no:cacheprovider --basetemp="$b" "$t" > "$b.log" 2>&1; rc=$?
  tail -1 "$b.log"
  # the failing log is kept, outside the temp folder (21 Dec 2026: two failures were deleted with it, unread)
  [ "$rc" -eq 0 ] || { grep -E "^(FAILED|ERROR)" "$b.log"; mv "$b.log" "/tmp/fulltest-failed-$(basename "$t" .py).log";
                       echo "fulltest: $t failed (pytest exit $rc); log in /tmp/fulltest-failed-$(basename "$t" .py).log";
                       rm -rf "$b"; exit 1; }
  rm -f "$b.log"
  rm -rf "$b"; date -u +%FT%TZ > ".tested/$tree/$(basename "$t")"; echo "fulltest: $t passed"
done
