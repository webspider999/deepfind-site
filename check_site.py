#!/usr/bin/env python3
"""Checks a built site against the record store before it can go live (build.sh runs it after build.py; any error fails the
build, so Vercel keeps serving the last good version).

  python3 check_site.py --records <checkout of deepfind-records> --out public

Checks, for every issued record: its page, data and text exist; the data is the store's file byte for byte; the page's
canonical address, title and first line are the record's own. For the site: no draft ID (DF9...) anywhere; the library lists
every record exactly once and nothing else; the bulk file holds every record and matches its SHA-256; every link inside the
site leads to a page that exists (or to /lookup, answered by api/lookup.py); every count on a page is the store's count; no
page names a kind of record the store does not hold; the lookup function's issued numbers are exactly the store's.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import ast
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

SITE = "https://deepfind.com"
DRAFT = re.compile(r"\bDF9\d{11}\b")
# Words a page would use for each kind of record (audit of 3 Dec: the home page promised kinds the store did not hold).
KIND_WORDS = {
    "null_result": r"no effect|null result|found nothing",
    "opposite_result": r"opposite effect|did harm",
    "failed_replication": r"replicat|nobody could repeat|could not be repeated",
    "failed_reproduction": r"reproduc",
    "method_dead_end": r"dead end",
    "abandoned": r"dropped before",
    "stopped_early": r"stopped early|were stopped",
}
ANY_ID = re.compile(r"\bDF\d{12}\b")


def check(store: Path, out: Path) -> list[str]:
    errs: list[str] = []
    stored = {}
    for p in (store / "records").rglob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        stored[r["id"]] = (p, r)
    ledger = [json.loads(x) for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    issued = {x["id"] for x in ledger}
    if set(stored) != issued:
        errs.append(f"store: {len(stored)} record files but {len(issued)} IDs in the ledger")
    n = len(stored)
    if n == 0:
        errs.append("store: no records")
    # Earlier versions (plan, Day 8) are to be served at /r/<ID>/v<N>; the site does not build them yet, so a store that has
    # one stops the build rather than leave a cited version unreachable.
    if (store / "versions").exists() or any(r.get("version", 1) != 1 for _, r in stored.values()):
        errs.append("store: holds a record's earlier version or a version above 1; serving /r/<ID>/v<N> is not built yet")

    # every record's three files
    for rid, (p, r) in sorted(stored.items()):
        page, data, text = out / "r" / f"{rid}.html", out / "r" / f"{rid}.json", out / "r" / f"{rid}.txt"
        for f in (page, data, text):
            if not f.is_file():
                errs.append(f"{rid}: {f.name} missing")
        if not all(f.is_file() for f in (page, data, text)):
            continue
        if data.read_bytes() != p.read_bytes():
            errs.append(f"{rid}: the data at its address is not the store's file byte for byte")
        h = page.read_text(encoding="utf-8")
        if f'<link rel="canonical" href="{SITE}/r/{rid}">' not in h:
            errs.append(f"{rid}: canonical address is not {SITE}/r/{rid}")
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        if not t or not html.unescape(t.group(1)).endswith(f"| DeepFind {rid}"):
            errs.append(f"{rid}: page title does not end with its ID")
        h1 = re.search(r"<h1>(.*?)</h1>", h, re.S)
        if not h1 or html.unescape(h1.group(1)) != r["summary"]:
            errs.append(f"{rid}: the page's first line is not the record's summary")
        if text.read_text(encoding="utf-8").splitlines()[0] != r["summary"]:
            errs.append(f"{rid}: the text's first line is not the record's summary")
        if 'name="robots" content="index' not in h:
            errs.append(f"{rid}: an issued record's page is kept out of search indexes")

    # nothing else under /r/ but the library
    expected = {f"{rid}.{e}" for rid in stored for e in ("html", "json", "txt")} | {"index.html"}
    found = {f.name for f in (out / "r").iterdir()}
    for extra in sorted(found - expected):
        errs.append(f"/r/{extra}: a file under /r/ that is not an issued record")

    # no draft ID anywhere; every ID shown on a site page is issued (or one of the two reserved examples, in the lookup only)
    for f in out.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".json", ".txt", ".jsonl"):
            s = f.read_text(encoding="utf-8")
            if DRAFT.search(s):
                errs.append(f"{f.relative_to(out)}: holds a draft ID ({DRAFT.search(s).group(0)})")
            if f.parent == out or f.parent.name == "bulk":
                for x in set(ANY_ID.findall(s)) - issued:
                    errs.append(f"{f.relative_to(out)}: shows {x}, which is not issued")

    # the library lists every record exactly once, in order, and nothing else
    lib = (out / "r" / "index.html").read_text(encoding="utf-8")
    listed = re.findall(r'<a class="s" href="/r/(DF\d{12})">', lib)
    if listed != sorted(stored):
        errs.append(f"library: lists {len(listed)} records ({len(set(listed))} distinct); the store has {n}")
    for page in ("index.html", "r/index.html", "bulk/index.html"):
        s = html.unescape((out / page).read_text(encoding="utf-8"))
        for m in re.finditer(r"([\d,]+) (?:so far|issued records|records)\b", s):
            if int(m.group(1).replace(",", "")) != n:
                errs.append(f"/{page}: says {m.group(0)!r}; the store has {n}")

    # no page names a kind of record the store does not hold (the footers' general line about the library excepted)
    kinds = {r["failure_type"] for _, r in stored.values()}
    for page in ("index.html", "r/index.html", "bulk/index.html"):
        main = re.search(r"<main>(.*?)</main>", (out / page).read_text(encoding="utf-8"), re.S).group(1)
        for kind, words in KIND_WORDS.items():
            m = re.search(words, re.sub(r"<[^>]+>", " ", main), re.I)
            if m and kind not in kinds:
                errs.append(f"/{page}: names {m.group(0)!r} ({kind}), and the store holds no such record")

    # the lookup function decides "issued" from its own list: it must be exactly the store's numbers
    numbers = {x["number"] for x in ledger}
    src = (HERE / "api" / "lookup.py").read_text(encoding="utf-8")
    m = re.search(r"^ISSUED = (.*)$", src, re.M)
    ranges = ast.literal_eval(m.group(1)) if m else []
    listed = {k for a, b in ranges for k in range(a, b + 1)}
    if listed != numbers:
        errs.append(f"api/lookup.py: ISSUED holds {len(listed)} numbers, the store {len(numbers)}; run build.py --function")

    # bulk: every record, the same data, the digest right
    raw = (out / "bulk" / "deepfind-records.jsonl").read_bytes()
    lines = []
    for i, x in enumerate(raw.decode("utf-8").split("\n")[:-1], start=1):   # every line ends with a newline, the file too
        try:
            lines.append(json.loads(x))
        except ValueError:
            errs.append(f"bulk: line {i} is not a record")
    if not raw.endswith(b"\n"):
        errs.append("bulk: the file does not end with a newline")
    if {r["id"] for r in lines} != set(stored) or len(lines) != n:
        errs.append(f"bulk: {len(lines)} lines; the store has {n} records")
    for r in lines:
        if r["id"] in stored and r != stored[r["id"]][1]:
            errs.append(f"bulk: {r['id']} differs from the store's record")
    want = (out / "bulk" / "deepfind-records.jsonl.sha256").read_text(encoding="utf-8").split()[0]
    if hashlib.sha256(raw).hexdigest() != want:
        errs.append("bulk: SHA-256 does not match the file")

    # every link inside the site leads somewhere
    def exists(path: str) -> bool:
        path = path.split("#")[0].split("?")[0]
        if path in ("/lookup",):
            return True
        if path == "/":
            return (out / "index.html").is_file()
        p = out / path.lstrip("/")
        return p.is_file() or (p.with_suffix(".html").is_file() if not p.suffix else False) or (p / "index.html").is_file()

    for f in out.rglob("*.html"):
        s = f.read_text(encoding="utf-8")
        for href in set(re.findall(r'(?:href|src|action)="([^"]+)"', s)) | set(re.findall(r'url\("(/[^"]+)"\)', s)):
            href = html.unescape(href)
            local = href[len(SITE):] or "/" if href.startswith(SITE) else href
            if local.startswith("/") and not local.startswith("//") and not exists(local):
                errs.append(f"{f.relative_to(out)}: links to {href}, which is not on the site")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--out", default="public")
    a = ap.parse_args()
    errs = check(Path(a.records), Path(a.out))
    for e in errs:
        print(e, file=sys.stderr)
    print(f"check_site: {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
