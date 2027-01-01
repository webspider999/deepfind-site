#!/usr/bin/env python3
"""Takes a run of the whole suite on GitHub as this tree's pass: python3 tools/fulltest_github.py <run id>

1 Jan 2027: with 1,147 records the suite takes over four hours in the workspace and twenty minutes in ten parts on GitHub. A
version that holds records not issued yet is sent there encrypted (deepfind-pipeline, .github/workflows/site-release.yml).
Every part there checks that what it opened is the tree named in the run's title before it tests it, so the title is proof of
what was tested. This writes the same marks as tools/fulltest.sh, each naming the run, only when that run is of that
workflow, on its main branch, finished with success in every part, and names this commit's tree."""
import json
import subprocess
import sys
from pathlib import Path

REPO, FLOW, PARTS = "webspider999/deepfind-pipeline", ".github/workflows/site-release.yml", 10


def refusal(run: dict, jobs: list, tree: str) -> str | None:
    if run.get("path", "").split("@")[0] != FLOW or run.get("head_branch") != "main":
        return "not a run of the release tests on the pipeline's main branch"
    if run.get("display_title") != f"site tests on tree {tree}":
        return f"that run tested another tree: {run.get('display_title')}"
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        return f"that run is {run.get('status')}, {run.get('conclusion')}"
    passed = {j["name"] for j in jobs if j.get("conclusion") == "success"}
    missing = [k for k in range(PARTS) if f"part ({k})" not in passed]
    return f"parts without a pass: {missing}" if missing or len(jobs) != PARTS else None


def main() -> int:
    def out(*a):
        return subprocess.run(a, capture_output=True, text=True, check=True).stdout.strip()
    root = Path(out("git", "rev-parse", "--show-toplevel"))
    if out("git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"):
        print("fulltest_github: commit first, so the pass names a tree")
        return 1
    tree, rid = out("git", "-C", str(root), "rev-parse", "HEAD^{tree}"), str(int(sys.argv[1]))
    run = json.loads(out("gh", "api", f"repos/{REPO}/actions/runs/{rid}"))
    jobs = json.loads(out("gh", "api", f"repos/{REPO}/actions/runs/{rid}/jobs?per_page=100"))["jobs"]
    why = refusal(run, jobs, tree)
    if why:
        print(f"fulltest_github: refused: {why}")
        return 1
    where = root / ".tested" / tree
    where.mkdir(parents=True, exist_ok=True)
    for t in sorted((root / "tests").glob("test_*.py")):
        (where / t.name).write_text(f"{run['updated_at']} GitHub run {rid}\n")
    print(f"fulltest_github: every test passed on tree {tree} in run {rid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
