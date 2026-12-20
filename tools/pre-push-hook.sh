#!/bin/sh
# deepfind-site pre-push hook (L-day19-7, 20 Dec 2026): a push to main is a production build, so nothing goes up that has
# not passed, on this exact tree: the full test suite (tools/fulltest.sh writes .tested/<tree>/<file>), check_site on the built
# site, and tools/prepush.py (the connector, records and pages, served locally as Vercel serves them).
# Install: H=$(git rev-parse --git-path hooks); cp tools/pre-push-hook.sh "$H/pre-push"; chmod +x "$H/pre-push"
while read -r local_ref local_sha remote_ref remote_sha; do
  [ "$remote_ref" = "refs/heads/main" ] || continue
  cd "$(git rev-parse --show-toplevel)" || exit 1
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then echo "pre-push: uncommitted changes; commit or stash first"; exit 1; fi
  tree=$(git rev-parse "$local_sha^{tree}")
  for t in tests/test_*.py; do
    [ -f ".tested/$tree/$(basename "$t")" ] || { echo "pre-push: $t has not passed on this tree ($tree); run tools/fulltest.sh"; exit 1; }
  done
  python3 check_site.py --records _records --out public | tail -1 | grep -q "0 problem(s)" || { echo "pre-push: check_site has problems"; exit 1; }
  python3 -I tools/prepush.py || { echo "pre-push: tools/prepush.py blocks the push"; exit 1; }
done
exit 0
