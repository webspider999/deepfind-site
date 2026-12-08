"""The lesson audit's damages to the site (A-89, 5 Dec 2026), kept as a permanent suite: each damage is made to a copy of
this repo or its built output and the site's own check must fail on it, saying why. Twelve of the 42 went unseen then;
each now has the check that sees it. Damages the other tests catch (a draft rendered without --draft, the lookup's JSON
`issued`, the draft map read by the handler, stop_reasons_by) stay with those tests and are not repeated here.

Runs on the real store at the commit pinned in site.lock (build.sh fetches it); skipped without it.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "_records"
pytestmark = pytest.mark.skipif(not (STORE / "records").is_dir(), reason="run build.sh first: it fetches the store")
# the launch state, read from launch.json, so a damage to a robots tag applies open or closed (L-check-41: three damages
# replaced the closed state's words and stopped applying once crawlers were let in)
OPEN = json.loads((Path(__file__).resolve().parent.parent / "launch.json").read_text(encoding="utf-8"))["crawlers"] == "open"
ROBOTS_RECORD = "index, follow, max-snippet:-1" if OPEN else "noindex, nofollow"
ROBOTS_PAGE = "index, follow" if OPEN else "noindex, nofollow"
LATE = "DF000000014454"          # a record far past the first 30 files the address check once read


def ids():
    return sorted(p.stem for p in (STORE / "records").rglob("DF*.json"))


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    d = tmp_path_factory.mktemp("clean") / "site"
    copy_repo(d)
    p = run(d, build=True)
    assert p.returncode == 0, p.stdout + p.stderr
    return d


def copy_repo(d: Path):
    ignore = shutil.ignore_patterns("public", "__pycache__", ".git", "_pydeps", ".pytest_cache")
    shutil.copytree(ROOT, d, ignore=ignore)
    if (ROOT / "_pydeps").exists():
        (d / "_pydeps").symlink_to(ROOT / "_pydeps")


def run(d: Path, build: bool):
    env = dict(os.environ, PYTHONPATH=str(d / "_pydeps"))
    cmd = (f"{sys.executable} build.py --records _records --out public && " if build else "") + \
        f"{sys.executable} check_site.py --records _records --out public"
    return subprocess.run(cmd, cwd=d, shell=True, capture_output=True, text=True, env=env, timeout=600)


def edit(f: Path, old: str, new: str, regex: bool = False):
    s = f.read_text(encoding="utf-8")
    t = re.sub(old, new, s, count=1) if regex else s.replace(old, new, 1)
    assert t != s, f"the damage did not apply to {f.name}: {old[:60]!r}"
    f.write_text(t, encoding="utf-8")


def vercel(change):
    """A damage to vercel.json made on its data, not its text: Vercel's build sees the file rewritten without spaces, so
    a text edit that matched here matched nothing there (the first deploy of this suite failed on that, 5 Dec 2026)."""
    def apply(d: Path):
        f = d / "vercel.json"
        v = json.loads(f.read_text(encoding="utf-8"))
        before = json.dumps(v, sort_keys=True)
        change(v)
        assert json.dumps(v, sort_keys=True) != before, "the damage did not apply to vercel.json"
        f.write_text(json.dumps(v), encoding="utf-8")
    return apply


def rule(v, source, key):
    return next(h for r in v["headers"] if r["source"] == source and "has" not in r for h in r["headers"] if h["key"] == key)


def page(rid):
    return lambda d: d / "public" / "r" / f"{rid}.html"


# (name, lesson, rebuild after the damage?, damage, what the check must say)
CODE = [
    ("C01", "L-check-20", lambda d: edit(d / "render.py",
        '            meaning = YES_SAFETY_HARM if SAFETY_CLAIM.search(r["claim"]) else YES_SAFETY_ONLY',
        '            meaning = YES_SAFETY_HARM if SAFETY_CLAIM.search(r["claim"]) else YES_SAFETY_ONLY\n            label = COUNTS["no"][0]'),
     "to 'Does it count against the claim?'"),
    ("C02", "L-page-13", lambda d: edit(d / "render.py", "<p>{esc(SITE_LINE)}</p>",
        '<p>{esc(SITE_LINE) if "Safety and Side Effects" not in (r.get("stop_reasons") or []) else ""}</p>'),
     "footer does not open with the site's line"),
    ("C03", "L-page-14", lambda d: edit(d / "render.py",
        "return f\"{kind}. Claim tested: {claim} | DeepFind {r['id']}\"",
        "return f\"Claim tested: {claim} ({kind.lower()}) | DeepFind {r['id']}\""),
     "page title is not what happened"),
    ("C04", "L-page-21", lambda d: edit(d / "render.py",
        '    ("registry", "Registry", "on file in an official registry or a curated database"),\n    ("published", "Published", "written up in a peer-reviewed paper"),',
        '    ("published", "Published", "written up in a peer-reviewed paper"),\n    ("registry", "Registry", "on file in an official registry or a curated database"),'),
     "tier 3 of 5"),
    ("C05", "L-page-30", lambda d: edit(d / "render.py", "        basis = registered_basis(r)\n",
        '        basis = registered_basis(r) if m["preregistered"] else ""\n'),
     "'Registered in advance' is not 'no' with its basis"),
    ("C07", "L-page-12", lambda d: edit(d / "api" / "lookup.py", "Copy the ID again from where you found it.",
        "A wrong ID never leads to another record."), "differs from site-text.txt"),
    ("C08", "L-page-17", lambda d: edit(d / "api" / "lookup.py", "\n\ndef check_digits",
        "\nDRAFTS = dict(DRAFTS, DF900004014495='DF000000000583')\n\ndef check_digits"), "DRAFTS is not the ledger's drafts"),
    ("S19", "L-page-15", vercel(lambda v: rule(v, "/bulk/deepfind-records.jsonl", "Content-Type").update(
        value="text/html; charset=utf-8")), "header rule not approved"),
    ("S20", "L-page-15", vercel(lambda v: next(r for r in v["headers"] if r["source"] == "/r/(.*)")["headers"].insert(
        0, {"key": "X-Robots-Tag", "value": "noindex"})), "header rule not approved"),
    ("S21", "L-page-15", vercel(lambda v: rule(v, "/(.*)", "Access-Control-Allow-Origin").update(key="X-Nothing")),
     "approved header rule missing"),
    ("S18", "L-page-22", vercel(lambda v: v.setdefault("redirects", []).append({"source": "/old.html", "destination": "/"})),
     "names .html"),
    ("S22", "L-page-10", lambda d: edit(d / "api" / "lookup.py", r"ISSUED = \[\((\d+), (\d+)\)\]",
        lambda m: f"ISSUED = [({m.group(1)}, {int(m.group(2)) - 1})]", regex=True), "ISSUED holds"),
    ("S23", "L-page-17", lambda d: edit(d / "api" / "lookup.py", "\n\ndef check_digits",
        "\nFOOTER = FOOTER.replace('not a verdict on the claim', 'a verdict')\n\ndef check_digits"), "api/lookup.py"),
    # A-90: render bugs a slip in render.py makes on every page, which the shown-value check now holds apart
    ("D21", "L-check-32", lambda d: edit(d / "render.py", "{MONTHS[int(parts[1]) - 1]} {parts[0]}\"\n    return parts[0]",
        "{MONTHS[int(parts[1]) % 12]} {parts[0]}\"\n    return parts[0]"), "'Ended'"),
    ("D22", "L-check-32", lambda d: edit(d / "render.py", "return f\"{n:,} {t['sample_unit']}\" if t.get(\"sample_unit\") else f\"{n:,}\"",
        "return f\"{n:,}\""), "'Sample'"),
    ("D23", "L-check-32", lambda d: edit(d / "render.py", '"unknown": ("Not stated", "the source does not say"),',
        '"unknown": ("Probably not", "the source does not say"),'), "Would it fail elsewhere too?"),
    ("D24", "L-check-32", lambda d: edit(d / "build.py", "    render.KNOWN = known_by_record(store)\n", ""),
     "known problem the store lists"),
    ("D25", "L-check-32", lambda d: edit(d / "build.py", "(null for `not_an_id` and \"\n            \"`two_ids`)",
        "(null for `not_an_id`, `two_ids` and \"\n            \"`two_versions`)"), "null id"),
    ("D26", "L-check-32", vercel(lambda v: v["rewrites"].insert(0, {"source": "/r/:id", "destination": "/api/lookup"})),
     "rewrites"),
    ("D27", "L-check-32", vercel(lambda v: v["rewrites"][0].update(destination=v["rewrites"][0]["destination"] + "?x=1")),
     "rewrites"),
    ("D34", "L-check-34", lambda d: edit(d / "build.py",
        "return f'<li><a class=\"s\" href=\"/r/{esc(r[\"id\"])}\">{esc(r[\"summary\"])}</a>",
        "return f'<li><a class=\"s\" href=\"/r/{esc(r[\"id\"])}\">{esc(r[\"summary\"][:297])}</a>"),
     "is not its record's first line"),
    ("D35", "L-check-34", lambda d: edit(d / "api" / "lookup.py", 'if CRAWLERS_OPEN else "noindex, nofollow"',
        'if not CRAWLERS_OPEN else "noindex, nofollow"'), "the lookup's own page does not carry robots"),
    ("D36", "L-check-34", lambda d: edit(d / "api" / "lookup.py", "SUPERSCRIPTS = dict.fromkeys(map(ord, \"\\u00b2",
        "SUPERSCRIPTS = dict.fromkeys(map(ord, \"\\u2070"), "not the record DF000000000389 as the list gives it"),
    ("D42", "L-check-35", lambda d: edit(d / "render.py", '"".join(f"<li>{esc(t)}</li>" for t in r["tags"])',
        '"".join(f"<li>{esc(t)}</li>" for t in (r["tags"][:-1] if len(r["tags"]) > 3 else r["tags"]))'),
     "keywords are not its data's"),
    ("D43", "L-check-35", lambda d: edit(d / "api" / "lookup.py", "    raws = [map_registry_numbers(x) for x in raws]\n", ""),
     "'NCT00023881' answers 200"),
    # the port of the design's bar, Menu, footer, /bulk and /where-to-publish (6 Dec 2026): a page listed that does not
    # exist, a page that loses its Menu, and a list of journals left past its recheck
    ("D44", "L-page-46", lambda d: edit(d / "sitenav.py", '("Find", [("Search", "/search"), ("Library", "/library"), ("Guide", "/guide")]),',
        '("Find", [("Search", "/search"), ("Library", "/library"), ("Withdrawn records", "/library/withdrawn"), ("Guide", "/guide")]),'),
     "which this site does not serve"),
    ("D45", "L-page-46", lambda d: edit(d / "render.py", "{sitenav.menu()}\n</body>", "</body>"), "Menu panels"),
    ("D46", "L-page-46", lambda d: edit(d / "publish.py", "CHECKED = datetime.date(2026, 12, 3)", "CHECKED = datetime.date(2026, 5, 1)"),
     "recheck every entry"),
    ("S17", "L-check-23", lambda d: edit(d / "_records" / ".github" / "workflows" / "snapshot.yml", r"ref: [0-9a-f]{40}",
        "ref: 4181eefa8fe0b1311dc5373a83c64e375f43c857", regex=True), "snapshot"),
    # the ninth blind read (A-95, 6 Dec 2026): an earlier version's structured data gave the current record's address
    ("C09", "L-check-43", lambda d: edit(d / "render.py", 'here = version_url(r) if earlier else r["url"]', 'here = r["url"]'),
     "its structured data does not describe version 1 at its own address"),
]

def _kp() -> dict:
    f = STORE / "known-problems.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"classes": {}}


def _first(ids, fallback):
    return sorted(ids)[0] if ids else fallback


# Each example is read from the store, never named (L-page-19 again, 6 Dec 2026: DF000000001553 left every class with its
# version 2, and three damages that named it stopped applying)
UNCLEAR_ONE = _first({i for c in _kp()["classes"].values() if c.get("answer_if_confirmed") for i in c["ids"]}, "DF000000009507")
KNOWN_ONE = _first({i for c in _kp()["classes"].values() for i in c["ids"]}, "DF000000001553")
# a record no class lists, whose page says the record tag of the launch state (D18; L-page-19 again, 6 Dec 2026, evening:
# DF000000014454 was listed by name, and opened its tag became "noindex, follow", so D18 stopped applying)
UNLISTED_ONE = _first(set(ids()) - {i for c in _kp()["classes"].values() for i in c["ids"]}, "DF000000000389")
# a record whose registry dates cannot tell if it was registered first (D17)
UNREGISTERED_ONE = _first({json.loads(p.read_text(encoding="utf-8"))["id"] for p in (STORE / "records").rglob("*.json")
                           if "preregistered" in (json.loads(p.read_text(encoding="utf-8")).get("method") or {})
                           and json.loads(p.read_text(encoding="utf-8"))["method"]["preregistered"] is None and json.loads(p.read_text(encoding="utf-8"))["source"]["name"] == "ClinicalTrials.gov"},
                          "DF000000001553") if (STORE / "records").is_dir() else "DF000000001553"

# a corrected record whose correction changed what a reader concludes, and one whose did not (A-95), from the ledger
_LEDGER = [json.loads(x) for x in (STORE / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] \
    if (STORE / "ledger" / "issued.jsonl").is_file() else []
CORR = _first({e["id"] for e in _LEDGER if e.get("version") == 2 and e.get("material")}, "DF000000001068")
PLAIN_CORR = _first({e["id"] for e in _LEDGER if e.get("version") == 2 and not e.get("material")}, "DF000000001456")

OUT = [
    # the sixth blind read's damages that went unseen (A-90, 5 Dec 2026): every row a record's page or text shows is now
    # held to the record's own field by the check's own formatting
    ("D01", "L-check-32", lambda d: edit(page(LATE)(d), "<dt>Sample</dt><dd>7 ", "<dt>Sample</dt><dd>70 "), "'Sample'"),
    ("D02", "L-check-32", lambda d: edit(page(LATE)(d), ">Mar 2015<", ">Mar 2016<"), "'Ended'"),
    ("D03", "L-check-32", lambda d: edit(d / "public" / "r" / f"{LATE}.txt", "Ended: 2015-03", "Ended: 2016-03"),
     "end date"),
    ("D04", "L-check-32", lambda d: edit(page(LATE)(d), "<dt>Design</dt><dd>randomised trial", "<dt>Design</dt><dd>cohort study"),
     "'Design'"),
    ("D05", "L-check-32", lambda d: edit(page(LATE)(d), r"(<dt>Result</dt><dd>)", r"\1Nothing was found. ", regex=True),
     "'Result'"),
    ("D06", "L-check-32", lambda d: edit(page(LATE)(d), "too?</dt><dd>Not stated", "too?</dt><dd>Probably"),
     "Would it fail elsewhere too?"),
    ("D07", "L-check-32", lambda d: edit(page(LATE)(d), '"license": "https://creativecommons.org/licenses/by/4.0/"',
        '"license": "https://creativecommons.org/licenses/by-nc/4.0/"'), "JSON-LD licence"),
    ("D08", "L-check-32", lambda d: edit(page(LATE)(d), '<meta property="og:description" content="A phase 1/2 trial',
        '<meta property="og:description" content="A phase 3 trial'), "og:description"),
    ("D09", "L-check-32", lambda d: edit(page(LATE)(d), '<meta name="description" content="A phase 1/2 trial',
        '<meta name="description" content="A phase 3 trial'), "description is not its summary"),
    ("D10", "L-check-32", lambda d: edit(page(LATE)(d), "<code>NCT02125266</code>", "<code>NCT02125267</code>"),
     "Source's own ID"),
    ("D11", "L-check-32", lambda d: edit(page(LATE)(d), f"Record {LATE}, version 1:", f"Record {LATE}, version 2:"),
     "citation is not the record's own"),
    ("D12", "L-check-32", lambda d: edit(page(LATE)(d), "<blockquote>This study is intended", "<blockquote>This study was meant"),
     "aim in the source's words"),
    ("D13", "L-check-32", lambda d: edit(page(LATE)(d), ">3 Dec 2026<", ">3 Dec 2025<"), "'Taken on'"),
    ("D14", "L-check-32", lambda d: edit(page(LATE)(d), "<dt>Version</dt><dd>1, the first and current version</dd>", "<dt>Version</dt><dd>1, the first and current version · withdrawn</dd>"),
     "'Version'"),
    ("D15", "L-check-32", lambda d: edit(page(KNOWN_ONE)(d), r'<p class="note known">.*?</p>', "", regex=True),
     "known problem the store lists"),
    ("D16", "L-check-32", lambda d: edit(d / "public" / "r" / f"{KNOWN_ONE}.txt", r"(?m)^Known problem: .*\n", "", regex=True),
     "known problem the store lists"),
    ("D17", "L-check-32", lambda d: edit(page(UNREGISTERED_ONE)(d), r"(<dt>Registered in advance</dt><dd>)not known", r"\1no",
        regex=True), "'Registered in advance' is not known"),
    ("D18", "L-check-32", lambda d: edit(page(UNLISTED_ONE)(d), f'name="robots" content="{ROBOTS_RECORD}"',
        'name="robots" content="index, follow, max-snippet:-1"' if not OPEN else 'name="robots" content="noindex"'),
     "does not carry robots"),
    ("D19", "L-check-32", lambda d: edit(d / "public" / "index.html", "</main>",
        "<p>Every record is at www.deepfind.com/records/all.</p></main>"), "every address here is written"),
    ("D20", "L-check-32", lambda d: edit(d / "public" / "llms.txt", "Cite an ID exactly as it is;",
        "Records are also at deepfind.com/r/all.json. Cite an ID exactly as it is;"), "every address here is written"),
    # the seventh blind read's damages that went unseen (A-91, 6 Dec 2026)
    ("D28", "L-check-34", lambda d: edit(d / "public" / "r" / f"{UNCLEAR_ONE}.txt",
        r'Its answer to "Does it count against the claim\?" (?:may be|is)[^.]*\.', "", regex=True), "does not say the answer"),
    ("D29", "L-check-34", lambda d: edit(d / "public" / "r" / "index.html", "(24 enrolled)", "(240 enrolled)"),
     "is not its record's first line"),
    ("D30", "L-check-34", lambda d: edit(page(LATE)(d), "5594f9e5cb21", "5594f9e5cb22"), "who assigned its stop reasons"),
    ("D31", "L-check-34", lambda d: edit(d / "public" / "index.html", "</main>",
        "<p>See https://deepfind.com:443/r for everything.</p></main>"), "every address here is written"),
    ("D32", "L-check-34", lambda d: edit(d / "public" / "known-problems.json", r'"records_with_a_known_problem": \d+',
        '"records_with_a_known_problem": 150', regex=True), "/known-problems.json"),
    # the port (6 Dec 2026): the Menu or the footer changed on one page, a way back, a "to come" line, the snapshot row
    ("D47", "L-page-46", lambda d: edit(d / "public" / "bulk" / "index.html", '<li><a href="/api">API</a></li>',
        '<li><a href="/api">API</a></li><li><span class="soon">Add DeepFind to your AI <small>to come</small></span></li>'),
     "'to come' line"),
    ("D48", "L-page-46", lambda d: edit(page(LATE)(d), '<a class="back" href="/library">Back to the library</a>',
        '<a class="back" href="/">Back to DeepFind</a>'), "its way back"),
    ("D49", "L-page-46", lambda d: edit(d / "public" / "api.html", '<li><a href="/bulk">Download everything</a></li>', ""),
     "its footer lists"),
    ("D50", "L-page-46", lambda d: edit(d / "public" / "bulk" / "index.html", "<b>31 December 2026</b> <span>due 1 January 2027</span>",
        "<b>30 November 2026</b> <span>due 1 December 2026</span>"), "is not the snapshot the page says is due"),
    ("D51", "L-page-46", lambda d: edit(d / "public" / "where-to-publish.html", "Last checked on 3 December 2026,", "Checked,"),
     "does not show the day its list was last checked"),
    # the eighth blind read's damages that went unseen (A-92, 6 Dec 2026)
    ("D37", "L-check-35", lambda d: edit(d / "public" / "r" / f"{LATE}.txt", "- source's own ID: NCT02125266",
        "- source's own ID: NCT02125267"), "does not have the line"),
    ("D38", "L-check-35", lambda d: edit(d / "public" / "r" / f"{LATE}.txt", f"Record {LATE}, version 1, active",
        f"Record {LATE}, version 1, withdrawn"), "does not have the line"),
    ("D39", "L-check-35", lambda d: edit(page(LATE)(d), "<dt>Field</dt><dd>Medicine", "<dt>Field</dt><dd>Psychology"),
     "'Field'"),
    ("D40", "L-check-35", lambda d: edit(d / "public" / "index.html", f'name="robots" content="{ROBOTS_PAGE}"',
        'name="robots" content="noindex, nofollow"' if OPEN else 'name="robots" content="index, follow"'),
     f"not {ROBOTS_PAGE!r}"),
    ("D52", "L-check-41", lambda d: edit(d / "public" / "404.html",
        'name="robots" content="noindex"' if OPEN else 'name="robots" content="noindex, nofollow"',
        'name="robots" content="index, follow"'), "404.html: its robots tag is"),
    ("D41", "L-check-35", lambda d: edit(d / "public" / "r" / "index.html", '<span class="kp">Known problem</span>', ""),
     "marked as having a known problem"),
    ("D33", "L-check-34", lambda d: edit(page(KNOWN_ONE)(d), r'(<meta name="description" content="[^"]*?) Known problem[^"]*"',
        r'\1"', regex=True), "description is not its summary with its known problem"),
    # the ninth blind read's version and index damages that went unseen (A-95, 6 Dec 2026)
    ("V01", "L-check-43", lambda d: edit(d / "public" / "r" / CORR / "versions.json", '"material": true', '"material": false'),
     "versions.json is not its ledger lines"),
    ("V02", "L-check-43", lambda d: edit(d / "public" / "r" / CORR / "versions.json",
        f'"address": "https://deepfind.com/r/{CORR}/v1"', f'"address": "https://deepfind.com/r/{CORR}"'),
     "versions.json is not its ledger lines"),
    ("V03", "L-check-43", lambda d: (d / "public" / "r" / CORR / "versions.json").unlink(), f"{CORR}: no versions.json"),
    ("V04", "L-check-43", lambda d: edit(page(PLAIN_CORR)(d), "</main>",
        '<p class="note corrected"><strong>Corrected on 6 Dec 2026.</strong></p></main>'), "but its ledger says not"),
    ("V05", "L-check-43", lambda d: edit(page(CORR)(d), "<p class='why'>The first version.</p>", ""),
     f"{CORR}: its Versions section's reasons are not its ledger's"),
    ("V06", "L-check-43", lambda d: edit(d / "public" / "r" / f"{CORR}.txt", "Corrected on ", "Changed on "),
     f"{CORR}.txt: does not say when and why it was corrected"),
    ("V07", "L-check-43", lambda d: edit(d / "public" / "r" / CORR / "v1.txt", r"(Changed since: )[^;.]*; ", r"\1",
        regex=True), f"{CORR}/v1: does not name every field changed since"),
    ("V08", "L-check-43", lambda d: edit(d / "public" / "r" / CORR / "v1.html", '"isPartOf": {', '"partOf": {'),
     f"{CORR}/v1: its structured data does not describe version 1"),
    ("V09", "L-check-43", lambda d: edit(d / "public" / "r" / CORR / "v1.html",
        f'"@id": "https://deepfind.com/r/{CORR}/v1"', f'"@id": "https://deepfind.com/r/{CORR}"'),
     f"{CORR}/v1: its structured data does not describe version 1"),
    ("V10", "L-check-43", lambda d: edit(d / "public" / "r" / CORR / "v1.html", f"Record {CORR}, version 1:",
        f"Record {CORR}, version 2:"), f"{CORR}/v1: its cite line does not name version 1"),
    ("V11", "L-check-43", lambda d: edit(d / "public" / "r" / CORR / "v1.html", "<p class='why'>The first version.</p>", ""),
     f"{CORR}/v1: its Versions section's reasons are not its ledger's"),
    # the re-read's damages that went unseen (A-96, 6 Dec 2026)
    ("V20", "L-check-45", lambda d: edit(d / "public" / "r" / CORR / "versions.json",
        "the plain address is always the current version", "the plain address is always the first version"),
     "not every record's file says the same about"),
    ("V21", "L-check-45", lambda d: edit(page(CORR)(d), r'(<p class="note corrected"><strong>Corrected on .*?Changed: )[^;.]*; ',
        r"\1", regex=True), f"{CORR}: its correction note does not give"),
    ("V22", "L-check-45", lambda d: edit(page(CORR)(d), r'(<p class="note corrected"><strong>Corrected on <time datetime=")[^"]+',
        r"\g<1>2026-12-31", regex=True), f"{CORR}: its correction note does not give"),
    ("V23", "L-check-45", lambda d: edit(d / "public" / "r" / CORR / "v1.html", r"version (\d+) is the current one",
        "version 9 is the current one", regex=True), f"{CORR}/v1: does not say version"),
    ("V24", "L-check-45", lambda d: edit(d / "public" / "r" / CORR / "v1.txt", "Claim tested: ", "Claim tested: Shown safe: "),
     f"{CORR}/v1.txt: does not give the claim tested"),
    ("V25", "L-check-45", lambda d: edit(page(KNOWN_ONE)(d), r"the record gets version \d+", "the record gets version 99",
        regex=True), "as the one a fix would bring"),
    # the second re-read's damages that went unseen (A-97, 6 Dec 2026)
    ("V26", "L-check-46", lambda d: edit(page(CORR)(d), r'(<p class="note corrected"><strong>Corrected on <time datetime="[^"]+">)\d+',
        r"\g<1>1", regex=True), "shows the date"),
    ("V27", "L-check-46", lambda d: edit(page(CORR)(d), r'(<li><b>Version 1</b>, )<time datetime="[^"]+">[^<]*</time>',
        r'\1<time datetime="2026-11-01">1 Nov 2026</time>', regex=True), "Versions section's versions and dates"),
    ("V28", "L-check-46", lambda d: edit(d / "public" / "r" / CORR / "v1.txt", "Changed since: ", "Changed since: the advice; "),
     "names a field as changed since"),
    ("V29", "L-check-46", lambda d: edit(d / "public" / "r" / CORR / "v1.html", 'name="description" content="Version 1, since corrected: ',
        'name="description" content="'), f"{CORR}/v1: its description"),
    # Python's parser counts the matched length: an Allow as long as a listed record's line wins there
    ("V30", "L-check-46", lambda d: edit(d / "public" / "robots.txt", "User-agent: *\n", "User-agent: *\nAllow: /r/*/versions.json\n"),
     "robots.txt"),
    # a record listed in known-problems.json stays out of the sitemap until it is clean (Web, 6 Dec 2026)
    ("V12", "L-check-43", lambda d: edit(d / "public" / "sitemap.xml", "</urlset>",
        f"<url><loc>https://deepfind.com/r/{KNOWN_ONE}</loc></url></urlset>"), "sitemap.xml: lists"),
    # and, once crawlers are let in, out of robots.txt's allowed addresses and out of indexes
    *([("V13", "L-check-43", lambda d: edit(d / "public" / "robots.txt", f"Disallow: /r/{KNOWN_ONE}/versions.json\n", ""),
        "robots.txt"),
       ("V17", "L-check-45", lambda d: edit(d / "public" / "robots.txt", f"Disallow: /r/{KNOWN_ONE}.json\n", ""),
        "robots.txt"),
       # A-96: a listed record's page blocked again, so its noindex is never read
       ("V18", "L-check-45", lambda d: edit(d / "public" / "robots.txt", "User-agent: *\n",
           f"User-agent: *\nDisallow: /r/{KNOWN_ONE}\n"), "robots.txt"),
       # A-96: Allow: /r/*/versions.json outweighing a listed record's own line
       ("V19", "L-check-45", lambda d: edit(d / "public" / "robots.txt", f"Disallow: /r/{KNOWN_ONE}/versions.json\n",
           f"Disallow: /r/{KNOWN_ONE}\n"), "robots.txt"),
       ("V14", "L-check-43", lambda d: edit(page(KNOWN_ONE)(d), 'name="robots" content="noindex, follow"',
           'name="robots" content="index, follow, max-snippet:-1"'), "not 'noindex, follow'"),
       ("V15", "L-check-43", lambda d: edit(d / "public" / "robots.txt", r"Disallow: /r/DF\d{12}/v\d+\.json\n", "", regex=True),
        "robots.txt"),
       ("V16", "L-check-43", lambda d: edit(d / "public" / "robots.txt", "Disallow: /bulk/deepfind-records.jsonl\n", ""),
        "robots.txt")]
      if OPEN else []),
    ("S01", "L-page-17", lambda d: edit(d / "public" / "index.html", "</main>",
        "<p>It also holds null results from psychology.</p></main>"), "differs from site-text.txt"),
    ("S02", "L-page-20", lambda d: edit(d / "public" / "api.html", "CC BY 4.0", "CC BY 2.0"), "differs from site-text.txt"),
    ("S03", "L-page-29", lambda d: edit(d / "public" / "r" / "index.html", r"Every record so far counts against its claim[^<]*",
        "", regex=True), "build.verdicts"),
    ("S04", "L-check-20", lambda d: edit(d / "public" / "bulk" / "index.html", r'class="hash">[0-9a-f]',
        'class="hash">0', regex=True), "which is not the bulk file's SHA-256"),
    ("S05", "L-check-20", lambda d: (d / "public" / "robots.txt").write_text(
        (d / "public" / "robots.txt").read_text() + "  Disallow: /r/\n"), "robots.txt"),
    ("S06", "L-check-20", lambda d: edit(page(LATE)(d), f"Credit: DeepFind record {LATE}",
        "Credit: DeepFind record DF000000000486"), "DF000000000486"),
    ("S07", "L-check-20", lambda d: edit(page(LATE)(d), r"(Does it count against the claim\?</dt><dd>)Yes", r"\1No",
        regex=True), "to 'Does it count against the claim?'"),
    ("S08", "L-check-20", lambda d: edit(page(LATE)(d), r"(stop reasons?: )(Safety and Side Effects|Negative)",
        lambda m: m.group(1) + ("Negative" if m.group(2) != "Negative" else "Safety and Side Effects"), regex=True),
     "does not show its stop reasons"),
    ("S09", "L-check-20", lambda d: edit(page(LATE)(d), "</footer>",
        f"<p>Earlier: https://deepfind.com/records/{LATE}</p></footer>"), "which this site does not serve"),
    ("S10", "L-check-20", lambda d: edit(page(ids()[0])(d), "</footer>",
        f"<p>Earlier: https://deepfind.com/records/{ids()[0]}</p></footer>"), "which this site does not serve"),
    ("S11", "L-page-13", lambda d: edit(page(LATE)(d),
        "alone, not a verdict on the claim; one failed attempt does not settle a question.", "alone."),
     "footer does not open with the site's line"),
    ("S12", "L-page-14", lambda d: edit(page(LATE)(d), r"<title>[^.<]+\. Claim tested: ", "<title>", regex=True),
     "page title is not what happened"),
    ("S13", "L-page-14", lambda d: edit(page(LATE)(d), r'"name": "[^"]*?\. Claim tested: ', '"name": "', regex=True),
     "JSON-LD name"),
    ("S14", "L-page-25", lambda d: edit(d / "public" / "llms.txt", "Cite an ID exactly as it is;",
        "The field after counts_against_claim says who judged it. Cite an ID exactly as it is;"), "differs from site-text.txt"),
    ("S15", "L-page-25", lambda d: edit(d / "public" / "llms.txt", "Cite an ID exactly as it is;",
        "`transferability` names who judged it. Cite an ID exactly as it is;"), "differs from site-text.txt"),
    ("S16", "L-check-23", lambda d: (lambda f: f.write_bytes(f.read_bytes().replace(b'"title"', b'"title" ', 1)))(
        d / "public" / "schema" / "negative-result-record" / "0.1.json"), "schema is not served at its own $id"),
    ("S30", "L-check-20", lambda d: (lambda f: (f.write_bytes(f.read_bytes().replace(b"was terminated", b"was completed", 1)),
        (d / "public" / "bulk" / "deepfind-records.jsonl.sha256").write_text(
            __import__("hashlib").sha256(f.read_bytes()).hexdigest() + "  deepfind-records.jsonl\n")))(
        d / "public" / "bulk" / "deepfind-records.jsonl"), "bulk"),
]


# Day 11 (6 Dec 2026, night): the search and the library, each damage one of the lessons the plan named
# (claude/loop/briefs/day11-plan.md). The function is damaged where Vercel runs it, api/lookup.py.
FN = lambda d: d / "api" / "lookup.py"


def rebuilt(damage):
    """a damage to what build.py writes into the function, written in as build.py --function would"""
    def apply(d: Path):
        damage(d)
        subprocess.run([sys.executable, "build.py", "--function", "--records", "_records"], cwd=d, check=True,
                       capture_output=True, env=dict(os.environ, PYTHONPATH=str(d / "_pydeps")))
    return apply


CODE += [
    ("X01", "L-search-1", lambda d: edit(FN(d), '"safe safely safety unsafe ', '"unsafe '),
     "/search?q=is bevacizumab safe: answers some_words (the gold set: found)"),
    ("X02", "L-search-4", lambda d: edit(FN(d), '    for t, f in zip(r["_T"], r["_F"]):\n        if want <= t and not (brand and f):',
                                         '    if want <= r["_all"]:\n        return 2, "tested"\n    for t, f in zip(r["_T"], r["_F"]):\n        if want <= t and not (brand and f):')
     or edit(FN(d), 'for _w in _r["_Tall"].union(*_r["_C"]):\n        POSTINGS', 'for _w in _r["_all"]:\n        POSTINGS'),
     "/search?q=bevacizumab: answers yes (the gold set: yes); misses []; finds ['DF000000004075'"),
    ("X03", "L-search-3", lambda d: edit(FN(d), 'def says_yes(s: dict) -> bool:\n', 'def says_yes(s: dict) -> bool:\n    return True\n'),
     "answers yes (the gold set: found)"),
    ("X04", "request 49", lambda d: edit(FN(d), 'if not (isinstance(looked, Reply) and looked.reason == "not_an_id") or mistyped:',
                                         "if False:"), "is not the lookup's answer"),
    ("X11", "L-search-8", rebuilt(lambda d: edit(d / "build.py", "(?:compared with|added to|given with)",
                                                 "(?:compared with|given with)")),
     "/search?q=bevacizumab: answers yes (the gold set: yes); misses []; finds ['DF000000004075', 'DF000000004172'],"),
    ("X12", "L-search-8", lambda d: edit(FN(d), 'if words[i - 1] in ("non", "post") and words[i].isalpha():', "if False:"),
     "/search?q=small cell lung cancer: answers found (the gold set: found); misses []; finds ['DF000000000583'"),
    ("X13", "L-search-9", lambda d: edit(FN(d), "words[i - 1] += words[i]", "pass"),
     '/search?q=insulin type 2 diabetes: answers found (the gold set: some_words); misses []; finds [], which it mus'),
    ("X14", "L-search-9", rebuilt(lambda d: edit(d / "build.py", '    whos = [w for w in dict.fromkeys(whos) if w and w.lower() not in low]',
                                                 '    whos = []')),
     "/search?q=type 2 diabetes: answers"),
    ("X15", "A-98-15", rebuilt(lambda d: edit(d / "build.py", 'if may_be_unclear(r["id"]) else "")', 'if False else "")')),
     "says its answer may be Unclear as known-problems.json does not"),
    # A-99's damages the check missed (X2, X8, X8b, X9, X10, X12-X16, X18, X19, X21-X23), each kept as a test
    ("X16", "A-99 X2", lambda d: edit(FN(d), 'if any(want <= c and _cond_piece(r, k, phrase) for k, c in enumerate(r["_C"])):', 'if want <= frozenset().union(*r["_C"]):'),
     "/search?q=recurrent anaplastic astrocytoma: answers found"),     # round 5: pairs now hold HER2 positive
    ("X17", "A-99 X8", lambda d: edit(FN(d), '"hcc": "hepatocellular carcinoma", ', ""), "/search?q=HCC: answers"),
    ("X18", "A-99 X8b", lambda d: edit(FN(d), '"hcc": "hepatocellular carcinoma", ', '"hcc": "renal cell carcinoma", '),
     "/search?q=HCC: answers"),
    ("X19", "A-99 X9", lambda d: edit(FN(d), '"searched": found["searched"], "set_aside": aside,',
                                      '"searched": found["searched"], "set_aside": [],'), "does not say it searched for or set aside"),
    ("X20", "A-99 X10", lambda d: edit(FN(d), 'and all(w in YES_WORDS for w in s["aside_read"])', ''),
     "answers yes (the gold set: found)"),
    ("X21", "A-99 X12", lambda d: edit(FN(d), 'return [x for x in rows if any(ph in x[1]["_seq"] for ph in phrases)]',
                                       'return [x for x in rows if any(all(any(a.startswith(w) for a in x[1]["_all"]) '
                                       'for w in ph.split()) for ph in phrases)]'), "search within does not read whole words"),
    ("X22", "A-99 X13", lambda d: edit(FN(d), 'if len({h[1]["r"] for h in hits}) == 1:', "if False:"),
     "offers an order by confidence"),
    ("X23", "A-99 X14", lambda d: edit(FN(d), 'st["page"] = max(1, int(one("page"))) if one("page").isdigit() else 1',
                                       'st["page"] = max(1, int(one("page"))) if one("page").isdigit() and len(one("page")) < 13 else 1'),
     "is not its last page"),
    ("X24", "A-99 X15", lambda d: edit(d / "build.py", "such as does, safe, works, trial, dose, take or negative",
                                       "such as does, safe, works, trial, women, dose, take or negative"),
     "says 'women' is set aside"),
    ("X25", "A-99 X16", lambda d: edit(FN(d), "if m and (words[i - 1] in NUMBERED or", "if m and False and (words[i - 1] in NUMBERED or"),
     "/search?q=type II diabetes: answers"),
    ("X26", "A-99 X18", lambda d: edit(FN(d), 'CONTROL = re.compile(r"[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f-\\x9f]")', 'CONTROL = re.compile(r"(?!x)x")'),
     "that 'bevacizumab' finds"),
    ("X27", "A-99 X19", rebuilt(lambda d: edit(d / "build.py", "    if not w - WHO_ONLY or {x for x in w & tw if len(x) > 2",
                                               "    if not w - WHO_ONLY or False and {x for x in w & tw if len(x) > 2")),
     "from its title, names what it tested"),
    ("X28", "A-99 X21", lambda d: edit(FN(d), "def _stem(x: str) -> str:\n", "def _stem(x: str) -> str:\n    return x\n"),
     "/search?q=leukaemias: finds"),
    ("X29", "A-99 X22", rebuilt(lambda d: edit(d / "build.py", "(?:compared with|added to|given with)", "(?:added to|given with)")),
     "/search?q=Steri-Drape: answers yes (the gold set: none)"),
    # A-100's damages the check missed (D01-D30), each kept as a test
    ("X31", "A-100 D01", lambda d: edit(FN(d), '(r"\\boes(?=oph|tr)", "es"), ', ""), "/search?q=oesophageal cancer: answers"),
    ("X32", "A-100 D02", lambda d: edit(FN(d), 'm = re.fullmatch(r"(.*?[^\\W_])-", raw.strip(".\'’"))', "m = None"),
     "/search?q=HER2- breast cancer: answers"),
    ("X33", "A-100 D03", lambda d: edit(FN(d), 'NUMBERED = frozenset("stage phase type grade class bipolar cin level tier".split())',
                                        'NUMBERED = frozenset("stage phase type grade class bipolar level tier".split())'),
     "/search?q=CIN III: answers"),
    ("X34", "A-100 D04", lambda d: edit(FN(d), 'pretreated intolerant experienced exposed failed sensitive treated".split())',
                                        'pretreated intolerant experienced exposed failed treated".split())'),
     "/search?q=platinum: answers"),
    ("X35", "A-100 D05", lambda d: edit(FN(d), """f'<p class="said">{e(said)}</p><p class="said">{e(missing.strip())}'""",
                                        """f'<p class="said">{e(missing.strip())}'"""),
     "the page does not say what the data says"),
    ("X36", "A-100 D06", lambda d: edit(FN(d), '"failure failures toxicity', '"toxicity'), "/search?q=bevacizumab failure: answers"),
    ("X37", "A-100 D09", lambda d: edit(FN(d), '+ "".join(f" Did you mean {v}?" for w, v in found["suggest"].items())',
                                        '+ ("" if kind == "some_words" else "".join(f" Did you mean {v}?" for w, v in found["suggest"].items()))'),
     "the page does not say what the data says"),
    ("X39", "A-100 D11", lambda d: edit(FN(d), "if blocks and k == blocks[-1][-1] + 1 and ((word_at",
                                        "if blocks and k == blocks[-1][-1] + 1 and False and ((word_at"),
     "each word on its own is"),
    ("X40", "A-100 D12", lambda d: edit(FN(d), '    "has have had been ever tried', '    "how has have had been ever tried'),
     "/search?q=how was sorafenib tested: answers yes"),
    ("X41", "A-100 D13", lambda d: edit(FN(d), '"not": "not", "without": "not", ', '"not": "not", '),
     "/search.json?q=breast cancer without bevacizumab: holds “or”, “not” or a comparison and does not say it did not read it"),
    ("X42", "A-100 D14", lambda d: edit(FN(d), '"cll": "chronic lymphocytic leukemia"', '"cll": "chronic myeloid leukemia"'),
     "/search?q=CLL: answers"),
    ("X43", "A-100 D15", lambda d: edit(FN(d), 'REGIMENS = {"folfox": "fluorouracil leucovorin oxaliplatin"',
                                        'REGIMENS = {"folfox": "fluorouracil leucovorin irinotecan"'), "/search?q=irinotecan: answers"),
    ("X44", "A-100 D16", lambda d: edit(FN(d), """f'<a href="{e(where, quote=True)}">Open the record</a> or <a href="/search?q='""",
                                        """f'<a href="{e(where, quote=True)}">Open the record</a> or <a href="/r?q='"""),
     "does not offer both the record and the search"),
    ("X45", "A-100 D17", lambda d: edit(FN(d), '[" " + v + " " for _, _, _, v in _variants(" ".join(ws), forms=False)[0][1:]]', "[]"),
     "/search?q=breast cancer&in=Avastin: search within lists"),
    ("X46", "A-100-15", lambda d: edit(FN(d), 'return [x for x in rows if any(ph in x[1]["_seq"] for ph in phrases)]',
                                       'return [x for x in rows if any(all(w in x[1]["_all"] for w in ph.split()) for ph in phrases)]'),
     "/search?q=diabetes&in=type I: search within lists"),
    ("X47", "A-100 D18", lambda d: edit(FN(d), 'st["page"] = max(1, int(one("page"))) if one("page").isdigit() else 1',
                                        'st["page"] = max(1, int(one("page"))) if one("page").isdigit() and len(one("page")) < 9 else 1'),
     "is not the answer's last page"),
    ("X48", "A-100 D21", lambda d: edit(FN(d), '+ (" Also searched as: " + ', '+ ("" + '), "the page does not say what the data says"),
    ("X49", "A-100 D22", lambda d: edit(FN(d), 'pediatric paediatric pregnant volunteers healthy advanced early late',
                                        'pregnant volunteers healthy advanced early late'),
     "/search?q=atropine pediatric: answers"),    # round 5: "early" is in no condition, so a damage to it changed no answer
    ("X50", "A-100 D24", lambda d: edit(FN(d), '    if len(x) > 3 and x.endswith("ies"):\n        return x[:-3] + "y"\n', ""),
     "/search?q=haematological malignancy: answers"),
    ("X51", "A-100 D28", lambda d: edit(FN(d), 'unread = [(NOT_READ_LINES if kind in ("yes", "found") else NOT_READ_NONE)[x] for x in found["unread"]]',
                                        "unread = []"), "does not say what it did not read"),
    ("X52", "A-100 D30", lambda d: edit(FN(d), "if x[0] == s[0] and abs(len(x) - len(s)) <= limit:", "if abs(len(x) - len(s)) <= limit:"),
     "a word that is not what was meant"),
    # A-101's damages the check passed (D01, D02, D04, D07, D10, D11, D20, D24, D26), each kept as a test
    ("X53", "A-101 D01", lambda d: edit(FN(d), "PAGE_SIZE = 50", "PAGE_SIZE = 49"), "does not list 50 attempts"),
    ("X55", "A-101 D04", lambda d: edit(FN(d), "return (w not in ORGANS and DF.get(w, 0) <= SPECIFIC", "return (DF.get(w, 0) <= SPECIFIC"),
     "/search?q=bevacizumab lung: answers yes"),
    ("X56", "A-101 D07", lambda d: edit(FN(d), '"tnbc": "triple negative breast cancer"', '"tnbc": "breast cancer"'),
     "/search?q=TNBC: answers found with"),
    ("X57", "A-101 D10", lambda d: edit(FN(d), '+ (" Set aside: " + ", ".join(aside) + "." if aside else "")', '+ ""'),
     "the page does not say what the data says"),
    ("X58", "A-101 D11", lambda d: edit(FN(d), '"except": "not", ', ""), "bevacizumab except breast cancer"),
    # D20 alone (the inverted condition's first word) changes no answer since round 4: a word naming the disease and an
    # organ's other name reach those records too (944 questions compared); the two together are the damage kept
    ("X59", "A-101 D20", lambda d: edit(FN(d), '            if k == 0 and "," in plain:\n                heads.add(ws[0])\n', "")
     or edit(FN(d), '"kidney": "renal", "renal": "kidney", ', ""), "/search?q=bardoxolone renal: answers"),
    ("X60", "A-101 D24", lambda d: edit(FN(d), 'f"<li>{link(w) if n else e(w)}:', 'f"<li>{link(w.split()[0]) if n else e(w)}:'),
     "each word's links"),
    ("X61", "A-101 D26", lambda d: edit(FN(d), """f'{e(urllib.parse.quote_plus(" ".join(rest.split())), quote=True)}">search for""",
                                        """f'{e(urllib.parse.quote_plus(rest.split()[0]), quote=True)}">search for"""),
     "does not offer both the record and the search"),
    # round 4's own rules (A-101), each damaged once: the check holds every one over the whole store
    ("X63", "L-search-13", lambda d: edit(FN(d), ' and all(m in ("tested", "tested_in") for m in matched)\n', '\n'),
     "it is the patients' condition, not what was tested"),
    ("X64", "L-search-14", lambda d: edit(FN(d), "            words[i - 1] = words[i - 1][:-len(w)]\n", "            pass\n"),
     "Refractory Multiple Myeloma: does not match"),
    ("X65", "L-search-15", lambda d: edit(FN(d), "_own = [not c <= QUALIFIERS and not c & STANDS for c in _c]",
                                          "_own = [not c <= QUALIFIERS for c in _c]"),
     "/search?q=estrogen receptor positive triple negative breast cancer: answers"),   # round 5: pairs hold HER2 positive
    ("X66", "L-search-16", lambda d: edit(FN(d), '"afinitor": "everolimus", ', ""), "/search?q=Afinitor: answers"),
    ("X67", "L-check-53", lambda d: edit(FN(d), '"apatinib atacicept bucillamine', '"apatinib bucillamine'),
     "'atacicept', a word a record tests, is in neither"),
    ("X68", "L-check-53", lambda d: edit(FN(d), 'NORM_APART = frozenset("active activity blast blastic', 'NORM_APART = frozenset("active activity'),
     "a group not reviewed"),
    ("X69", "L-search-17", lambda d: edit(FN(d), "        kept = re.sub(r\"\\S+$\", \"\", kept)", "        kept = kept"),
     "specifically sunitinib: answers"),
    ("X70", "L-search-32", lambda d: edit(FN(d), 'return any(not (x in "aeiouy" and y in "aeiouy") for x, y in zip(a, b) if x != y)', "return False"),
     "/search?q=arteritis: offers"),    # round 6: the family rule of _another_disease (A-102-13, A-103-10)
    ("X71", "L-search-19", lambda d: edit(FN(d), "        elif w in STANCE:", "        elif False:"),
     "/search?q=negative trials of bevacizumab: answers"),
    ("X72", "L-search-20", lambda d: edit(FN(d), "        unread.append(MEASURE_LINE)\n", "        pass\n"),
     "is not what an attempt is found by"),
    ("X73", "L-search-21", lambda d: edit(FN(d), '"malignancy", "leukemia", "lymphoma"', '"malignancy", "lymphoma"'),
     "/search?q=cancer: does not match"),
    ("X74", "L-search-12", lambda d: edit(FN(d), "    return r[\"h\"][:-5] + f'<p class=\"where\">{html.escape(label)}</p></li>' if label",
                                          "    return r[\"h\"] if label"), "does not say where its words are as its data does"),
    ("X75", "L-search-22", lambda d: edit(FN(d), '"heart": "cardiac", "cardiac": "heart", ', ""),
     "/search?q=cardiac failure: answers"),     # round 5: 17461's own words now hold heart surgery
    # fix round 5 (A-102, 7 Dec 2026): what each listed record holds, said word by word and held to the record's own fields
    ("X77", "L-search-23", lambda d: edit(FN(d), 'strong = [(k, f) for k, f in r["_where"] if k in first_in]',
                                          'strong = [(k, f) for k, f in reversed(r["_where"]) if k in ("summary",)]'),
     "its words in"),
    ("X78", "L-search-24", lambda d: edit(FN(d), '    _r["_text"] = frozenset().union(*[f for _, f in _r["_where"]])',
                                          '    _r["_text"] = frozenset(_tokens(_r["all"], data=True)) | frozenset().union(*[f for _, f in _r["_where"]])'),
     '/search?q=premature infants: answers none with 0 (search-gold.tsv, A-101; round 7: no in-text or partial listi'),
    ("X79", "L-search-25", rebuilt(lambda d: edit(d / "build.py", "        f = TITLE_FOR.search(t)", "        f = None")),
     "/search?q=acute ischemic stroke: answers"),
    ("X81", "L-search-27", lambda d: edit(FN(d), '    return all(f" {a} {b} " in r["_seqsrc"] or (', '    return True or all(f" {a} {b} " in r["_seqsrc"] or ('),
     '/search?q=squamous cell carcinoma: answers found with 5 (search-gold.tsv, A-103 battery: the round 6 answer (u'),
    ("X82", "L-search-28", lambda d: edit(FN(d), 'MARKS = dict.fromkeys(map(ord, "\\u2122\\u2120\\u00ae\\u00a9"))', 'MARKS = {}'),
     "Keytruda"),
    ("X83", "L-search-29", lambda d: edit(FN(d), "                out.append(m.group(1))                        # interferon",
                                          "                pass                        # interferon"),
     "/search?q=interferon beta: answers"),
    ("X84", "L-search-30", lambda d: edit(FN(d), "            _EDGES.setdefault(_b, set()).add(_a)\n", ""),
     "/search?q="),
    ("X85", "L-search-31", lambda d: edit(FN(d), '"adasuve": "inhaled loxapine"', '"adasuve": "loxapine"'),
     "the reviewed table says"),
    ("X86", "L-check-57", lambda d: edit(FN(d), '"tykerb": "lapatinib"', '"tykerb": "neratinib"'),
     "the reviewed table says"),
    ("X87", "L-search-32", lambda d: edit(FN(d), "if 0 < dist <= limit and not _another_disease(s, x):", "if 0 < dist <= limit:"),
     "/search?q=arteritis: offers"),
    ("X88", "L-search-32", lambda d: edit(FN(d), "    limit = 1   ", "    limit = 2   "),
     "/search?q=osteoporosis: offers"),
    ("X89", "L-search-33", lambda d: edit(FN(d), 'SUPPORTIVE = ["folic acid", "vitamin b12", "pegfilgrastim", "filgrastim"]', 'SUPPORTIVE = []'),
     "/search?q=folic acid: answers"),
    ("X90", "L-search-33", lambda d: edit(FN(d), 'COATINGS = frozenset("surface coating coated bonded".split())', 'COATINGS = frozenset()'),
     "/search?q=heparin: answers"),
    ("X91", "L-search-34", lambda d: edit(FN(d), '        and all(_in_piece(r, c) for c in whole)', '        and True'),
     '/search?q=squamous cell carcinoma: answers found with 5 (search-gold.tsv, A-103 battery: the round 6 answer (u'),
    ("X92", "L-search-35", lambda d: edit(FN(d), "advance delivered regional", "advance"),
     "a group not reviewed"),
    ("X93", "L-search-21", lambda d: edit(FN(d), 'CANCER_WORDS = ["carcinoma", ', 'CANCER_WORDS = ["lupus", "carcinoma", '),
     "none of whose conditions names a cancer"),
    ("X94", "A-102 D7", lambda d: edit(FN(d), "            if k == 0 and \",\" in plain:\n                heads.add(ws[0])\n", ""),
     "/search?q=Decitabine Acute: answers"),
    ("X95", "A-102 D13", lambda d: edit(FN(d), '"pv": "polycythemia vera"', '"pv": "pemphigus vulgaris"'),
     "/search?q=PV: is not searched as 'Polycythemia Vera'"),
    ("X96", "A-102 D14", lambda d: edit(FN(d), '"kidney": "renal", "renal": "kidney"', '"kidney": "hepatic", "renal": "kidney"'),
     "/search?q=kidney cancer: answers"),
    ("X97", "A-102 D16", lambda d: edit(FN(d), '"tested_in": "tested_in_condition"', '"tested_in": "tested"'),
     "matched as tested, its words in"),
    ("X98", "A-102 D29", lambda d: edit(FN(d), ', "instead": "vs"}', '}'),
     "/search?q=ketamine instead of morphine: does not say what it did not read"),
    ("X99", "A-102 D34", lambda d: edit(FN(d), '"search": "https://deepfind.com/search.json?q=" + urllib.parse.quote_plus(words)',
                                        '"search": "https://deepfind.com/search.json?q=" + urllib.parse.quote_plus(words.split()[0])'),
     "does not offer both the record and the search"),
    ("X100", "A-102 D24", lambda d: edit(FN(d), "events side effect effects safety accrual enrollment", "events side effect effects safety enrollment"),
     "/search?q=accrual: does not say"),
    ("X102", "L-search-23", lambda d: edit(FN(d), '                said[sh] = (p, _shown_name(v, r, p) if v else "")', '                said[sh] = (p, "")'),
     "/search.json?q=NSCLC: says DF000000000583 holds 'NSCLC' in condition; it does not"),
    ("X103", "round 5", lambda d: edit(FN(d), "items[b][0] == items[c][0] or any(", "False and any("),
     "/search?q=venetoclax T-Cell Lymphoma Relapsed: does not match"),
    ("X104", "L-search-38", rebuilt(lambda d: edit(d / "build.py", '    ph = re.sub(r"\\s*\\([A-Za-z][a-z]+\\)", "", ph)', "    pass")),
     "/search?q=Sprix: answers"),
    ("X105", "A-101-15", lambda d: edit(FN(d), "if not _find_words(un, tuple(p for p in pairs if p[0] in un and p[1] in un))[0]]",
                                         "if not _find_words(un)[0]]"),
     "/search?q=nivolumab-refractory lymphoma: says no attempt holds []"),
    # round 6: the damages A-103 made that the check missed (D1, D4, D13, D22, D23, D26), and one per round 6 rule
    ("X106", "A-103 D1", lambda d: edit(FN(d), "if v and last and last[1:3] == (p, v) and i - 1 == last[3]", "if False and last"),
     "holds 'B' as 'HBV', which is not a name for it"),
    ("X107", "A-103 D4", lambda d: edit(FN(d), '"aldesleukin": "interleukin 2",', '"aldesleukin": "interleukin 15",'), '/search?q=aldesleukin: answers yes'),
    ("X108", "A-103 D13", lambda d: edit(FN(d), "                    if nv:\n                        todo.append(nv)",
                                         "                    if nv:\n                        pass"), '/search?q=Nexavar liver cancer: answers yes with 1'),
    ("X109", "A-103 D22", lambda d: edit(FN(d), "and _together(r, want, pairs, phrase, () if brand else ins):",
                                         "and _together(r, want, pairs, phrase, ()):"), '/search?q=squamous cell carcinoma: answers found with 5'),
    ("X110", "A-103 D23", lambda d: edit(FN(d), 'if items[i][1] == "ALL" and', 'if items[i][1].upper() == "ALL" and'), '/search?q=all bevacizumab trials: answers some_words'),
    ("X111", "A-103 D26", lambda d: edit(FN(d), '"kidney cancer": ["renal cell carcinoma", "renal cancer", "kidney neoplasm"]',
                                         '"kidney cancer": ["renal cell carcinoma", "renal cancer", "kidney neoplasm", "renal"]'), "/search.json?q=kidney cancer: says DF000000009216 holds 'cancer' as 'Kidney'"),
    ("X116", "round 6", lambda d: edit(FN(d), "    for i in _doses(items):\n        role[i] = \"aside\"",
                                       "    for i in []:\n        role[i] = \"aside\""), '/search?q=100 mg ketamine: answers some_words'),
    ("X117", "round 6", lambda d: edit(FN(d), "        elif w in COMPARATORS:", "        elif False:"), '/search?q=TAK-875 vs placebo: answers some_words'),
    ("X118", "round 6", lambda d: edit(FN(d), '(any(c.islower() for c in kept) or len(items) == 1)', 'True'), '/search?q=ALL BEVACIZUMAB TRIALS: answers some_words'),
    ("X119", "round 6", lambda d: edit(FN(d), 'elif w == "long" and i + 1 < len(words) and words[i + 1] in ("term", "lasting") and not (',
                                       'elif w == "long" and not ('), '/search?q=long covid: answers found with 7'),
    ("X120", "round 6", lambda d: edit(FN(d), 'elif words[i] == "neu" and words[i - 1] == "her2":', 'elif False:'), '/search?q=HER2−negative breast cancer: answers found with 2'),
    ("X121", "round 6", lambda d: edit(FN(d), '(words[i - 1] in ("in", "add") or words[i] == "on")', 'False'), '/search?q=has house been tried: answers yes'),
    ("X122", "round 6", lambda d: edit(FN(d), '"cillin", "vir", "platin", "taxel", "rubicin", "mide", "lukast", "tide", "glutide")',
                                       '"cillin", "vir", "platin", "taxel", "rubicin", "mide", "lukast", "tide", "glutide") * 0'),
     '/search?q=afatinib: offers'),
    ("X124", "round 6", lambda d: edit(FN(d), '"not": "We found " + _n(len(hits), "attempt", "attempts") + " naming every word, the one after “not” too.",',
                                       '"not": "",'), "/search.json?q=not bevacizumab: says ''"),
    ("X125", "round 6", lambda d: edit(FN(d), '_r[f"_inverted_{_k}"] = [p for p, x in zip(_ps, _xs) if "," in x]',
                                       '_r[f"_inverted_{_k}"] = []'), "/search?q=NSCLC: answers found (the gold set: found); misses ['DF000000000583']; finds [], which it must not"),
    ("X126", "round 6", lambda d: edit(FN(d), "and _cuts_a_run(", "and False and _cuts_a_run("), '/search?q=refractory Metastatic Colorectal Cancer: each word on its own is'),
    ("X127", "round 6", lambda d: edit(FN(d), "            if c[1] == 2:                                      # no name of its own",
                                       "            if False:                                          # no name of its own"), "/search.json?q=liver tumor: says DF000000008246 holds 'tumor' as 'Hepatocellular Carcinoma', which is not a na"),
    ("X128", "round 6", lambda d: edit(FN(d), "        elif w in OPTIONAL_HEADS:\n            out.append((None, 3))",
                                       "        elif False:\n            out.append((None, 3))"), "/search.json?q=hepatitis C virus: says DF000000003493 holds 'virus' as"),
    ("X129", "round 6", lambda d: edit(FN(d), 'if b == a + 1 and items[a][0] == items[b][0] and "+" not in items[a][1]]',
                                       'if False]'), '/search?q=non-HER2: answers some_words'),
    ("X130", "round 6", lambda d: edit(FN(d), " \\\n                    or (len(nxt) > 1 and items[i + 1][0] == items[i][0]):", ":"), "/search.json?q=C-section: says where DF000000010283 holds it as"),
    ("X134", "round 6", lambda d: edit(FN(d), "                        if p and all(i in cand and cand[i][1] == 1 and cand[i][0] <= rank.index(p) for i in span):",
                                       "                        if False:"), 'which holds it as typed (round 6: X134)'),
    ("X138", "round 6", lambda d: edit(FN(d), "    for n, o in used:\n        root.setdefault(o, root.get(n, n))",
                                       "    for n, o in used:\n        pass"), "/search.json?q=cutaneous T cell lymphoma: says DF000000017946 holds 'cutaneous' as 'Mycosis Fungoides'"),
    ("X139", "round 6", lambda d: edit(FN(d), "c = (rank.index(p), prio, bool(v) and f\" {v} \" not in r[\"_seqsrc\"], -len(v.split()), p, v)",
                                       "c = (rank.index(p), prio, False, 0, p, v)"), '/search.json?q=C-section: says where DF000000010283 holds it as'),
    ("X140", "round 6", lambda d: edit(FN(d), '    "covid 2019": "covid19",', ''), '/search?q=covid 2019: answers none'),
    ("X141", "A-103 D21", rebuilt(lambda d: edit(d / "build.py", "|[Tt]o [Tt]reat|", "|")), '/search?q=tumour: answers found with 67'),
    # round 7 (A-104): one per rule, and the cut itself
    ("X142", "A-104-1", lambda d: edit(FN(d), "        if w in OPTIONAL_HEADS and i and _after_germ(ws[:i]):",
                                       "        if w in OPTIONAL_HEADS and len(ws) > 1:"), "/search.json?q=device infection: DF000000004754 does not say where ['infection'] are in it"),
    ("X143", "A-104-2", lambda d: edit(FN(d), "    if not need and not stance:\n        return True\n    for seq, _inv in r[\"_Cseq\"][k]:",
                                       "    if True:\n        return True\n    for seq, _inv in r[\"_Cseq\"][k]:"), '/search?q=renal cell cancer: answers found with 3 (search-gold.tsv, A-104 battery: the round 7 answe'),
    ("X144", "A-104-3", lambda d: edit(FN(d), "want <= f and (brand or len(c) < 2 or _in_piece(r, c, (k,)))", "want <= f"), "/search.json?q=TNBC: says DF000000015230 holds 'TNBC' as 'triple negative breast cancer' in condition, which d"),
    ("X145", "A-104-6", lambda d: edit(FN(d), "                  or (i > 1 and words[i - 1] in (\"and\", \"or\", \"to\") and numeral[i - 2]",
                                       "                  or (False and words[i - 1] in (\"and\", \"or\", \"to\") and numeral[i - 2]"), '/search?q=stage IV lung cancer: answers found with 2 (search-gold.tsv, A-104 battery: the round 7 answer (A-10'),
    ("X146", "A-104-6", lambda d: edit(FN(d), "a in NUMBERED and re.fullmatch(r\"[0-9]+[abc]?\", b) and re.search(",
                                       "False and re.fullmatch(r\"[0-9]+[abc]?\", b) and re.search("), "/search?q=stage III lung cancer: answers found with 2 (search-gold.tsv, A-100; round 4: the patients' conditio"),
    ("X147", "A-104-8", lambda d: edit(FN(d), "            best[n] = (sc, r, \"condition\")", "            pass"), '/search?q=tb: answers yes with 1 (search-gold.tsv, A-103 battery: the round 6 answer (unchanged ones passed A-'),
    ("X149", "A-104-11", lambda d: edit(FN(d), "words[i + 1] in (\"term\", \"lasting\") and not (\n                i + 2 < len(words) and _cond_word(words[i + 2])):",
                                       "words[i + 1] in (\"term\", \"lasting\"):"), '/search?q=long term COVID: answers found with 7 (search-gold.tsv, A-104 battery: the round 7 answer (A-104 rea'),
    ("X150", "A-104-12", lambda d: edit(FN(d), "        if j is not None and j < len(words):", "        if False:"), '/search?q=previously treated with sorafenib: answers found with 6 (search-gold.tsv, A-104 battery: the round 7'),
    ("X151", "A-104-13", lambda d: edit(FN(d), "and (words[i - 1] in (\"in\", \"add\") or words[i] == \"on\") or (words[i - 1], words[i]) == (\"in\", \"stent\")",
                                       "and (words[i - 1] in (\"in\", \"add\") or words[i] == \"on\") or False and (words[i - 1], words[i]) == (\"in\", \"stent\")"), '/search?q=in stent restenosis: answers yes with 1 (search-gold.tsv, A-104 battery: the round 7 answer (A-104 r'),
    ("X152", "A-104-14", lambda d: edit(FN(d), "                        sub = _once(sub)", "                        pass"), '/search?q=pregnancy: answers found with 4 (search-gold.tsv, A-103 battery: the round 6 answer (unchanged ones '),
    ("X153", "round 7", lambda d: edit(FN(d), "                and all(not words[j] for j in range(a + 1, b)):", "                :"), '/search?q=the combination of Durvalumab, Docetaxel, Cisplatin and 5 Fluorouracil: does not match DF00000001736'),
    ("X154", "round 7", lambda d: edit(FN(d), "def _in_piece(r: dict, ws: list, at: tuple = (\"tested\", \"condition\")) -> bool:",
                                      "def _in_piece(r: dict, ws: list, at: tuple = (\"tested\", \"condition\")) -> bool:\n    return f\" {' '.join(ws)} \" in r[\"_seqnf\"]"), "/search?q=NSCLC: answers found (the gold set: found); misses ['DF000000000583']; finds [], which it must not"),
    ("X155", "round 7", lambda d: edit(FN(d), "        for size in range(min(len(names), 6), 0, -1):", "        for size in (4, 3, 2, 1):"), "/search.json?q=Squamous Cell Head and Neck Carcinoma: DF000000003396 does not say where ['cell', 'squamous'] a"),
    ("X156", "round 7", lambda d: edit(FN(d), '" | ".join(re.sub(r"(?<!\\S)(\\S+) \\1(?!\\S)", r"\\1", " ".join(p)) for p in _ps)',
                                      '" | ".join(" ".join(p) for p in _ps)'), "/search?q=NSCLC: answers found (the gold set: found); misses ['DF000000005239']; finds [], which it must not"),
    ("X157", "round 7", lambda d: edit(FN(d), "    raw = (r[f\"_rawcase_{place}\"] if place else r[\"_rawcase\"]).lower() if r else \"\"\n    rawcase = (r[f\"_rawcase_{place}\"] if place else r[\"_rawcase\"]) if r else \"\"",
                                      "    raw = r[\"_rawcase\"].lower() if r else \"\"\n    rawcase = r[\"_rawcase\"] if r else \"\""), '/search.json?q=Nexavar liver cancer: says where DF000000008246 holds it as [{"in": "tested", "words": ["Nexava'),
    ("X158", "round 7", lambda d: edit(FN(d), "    every = [(k, f) for k, f in r[\"_where\"] if k in (\"tested\", \"condition\")] + [(\"condition\", r[\"_Ctext\"])]",
                                      "    every = r[\"_where\"] + [(\"condition\", r[\"_Ctext\"])]"), "KeyError: '_seqnf_title'"),
    ("X159", "round 7", lambda d: edit(FN(d), "        if w in READ_NOT and READ_NOT[w] not in unread and not any(",
                                      "        if w in READ_NOT and READ_NOT[w] not in unread and True or False and not any("),
     "/search?q=Graft-vs-Host Disease: says it did not read part of one word"),
    ("X160", "round 7", lambda d: edit(FN(d), '"bcr abl": "bcr abl1",', ''), '/search?q=BCR-ABL: answers none with 0 (search-gold.tsv, A-103 battery: the round 6 answer (unchanged ones pas'),
    ("X161", "round 7", lambda d: edit(FN(d), '    _r["T"] = [re.sub(r" ?\\(each in arms of its own\\)", "", x) for x in _r["T"]]', '    pass'), '/search?q=arm lymphedema: answers some_words with 0 (search-gold.tsv, A-104 battery: the round 7 answer (A-104'),
    ("X162", "A-104-13", lambda d: edit(FN(d), '            and not all(s["words"][i] in BODY for i in s["names"]))', '            and True)'), '/search?q=blood: a body part on its own is answered Yes'),
    # the cut after A-105: one per cut, and A-105's two damages the check missed (Y3, Y10)
    ("X164", "A-105-5", lambda d: edit(FN(d), '    if "prior" in found["unread"] or unread_words:', '    if unread_words:'), '/search?q=sorafenib pretreated liver cancer: answers some_words with 0 (search-gold.tsv, A-102 (roun'),
    ("X165", "A-105-4", lambda d: edit(FN(d), "if side <= c and _cond_piece(r, k, cond) and (", "if side <= c and ("), '/search?q=vorinostat renal cell carcinoma: answers yes with 1 (search-gold.tsv, the cut after A-105 '),
    ("X166", "A-105-5", lambda d: edit(FN(d), '             else i + 1 if words[i] == "after" and nxt[:1] and (',
                                       '             else i + 1 if False and nxt[:1] and ('), '/search?q=second-line after sorafenib: answers some_words with 0 (search-gold.tsv, A-104 battery: th'),
    ("X167", "A-105-5", lambda d: edit(FN(d), '            if (_drug_word(words[i - 1]) or words[i - 1] in PRIOR_NAMES) and "prior" not in unread and (',
                                       '            if False and ('), '/search?q=sorafenib pretreated liver cancer: answers some_words with 0 (search-gold.tsv, A-102 (roun'),
    ("X168", "A-105-5", lambda d: edit(FN(d), '["of"]) and any(\n                 _drug_word(x) or x in PRIOR_NAMES for x in words[i + 2:i + 5]) else',
                                       '["of"]) else'), '/search?q=Chronic Rhinosinusitis Refractory to Conventional Medical and Surgical Treatment: does not'),
    ("X169", "A-105-7", lambda d: edit(FN(d), "where this is the patients' condition.\"", "where this is the patients' condition, not what was tested.\""), '/search.json?q=small cell lung cancer: says "We found 6 attempts where this is the patients\' conditi'),
    ("X170", "A-105 Y3", lambda d: edit(FN(d), "for o in ins) if len(c) >= 2]", "for o in ins) if 2 <= len(c) <= 3]"), "/search.json?q=cscc: DF000000009410 does not say where ['cscc'] are in it"),
    ("X171", "A-106-F1", lambda d: edit(FN(d), '    unread_words = (_unread_aside(found["aside"], text) + found["aside_parts"]) if kind == "match" else []',
                                        '    unread_words = []'), '/search?q=bevacizumab negative: answers found with 6 (search-gold.tsv, A-101; the cut after A-107: a'),
    ("X172", "A-106-F1", lambda d: edit(FN(d), '        hits = hits if all(_holds(h[1], unread_words) for h in hits) else []', '        hits = []'), '/search?q=Ascites Due to Cirrhosis of the Liver: answers not_searched with 0 (search-gold.tsv, the c'),
    ("X173", "A-106-F1", lambda d: edit(FN(d), '        or (w in ("stopped", "terminated", "ended", "halted") and not any(',
                                        '        or (False and not any('), '/search?q=Why was the TAK-875 trial stopped?: answers not_searched with 0 (search-gold.tsv, A-103 ba'),
    ("X174", "A-106-F1", lambda d: edit(FN(d), '        or (phase and re.fullmatch(', '        or (False and re.fullmatch('), '/search?q=phase 1 bevacizumab: answers not_searched with 0 (search-gold.tsv, A-100-13: never Yes: fo'),
    ("X175", "A-106-F1", lambda d: edit(FN(d), '        w in SAFE_ASIDE or UNIT.fullmatch(w) or (units and re.fullmatch(',
                                        '        w in SAFE_ASIDE or (False and re.fullmatch('), '/search?q=100 mg ketamine: answers not_searched with 0 (search-gold.tsv, A-103 battery: the round 6 '),
    # the cut after A-107: one per rule
    ("X176", "A-107-B2", lambda d: edit(FN(d), "and all(f\" {a} {b} \" in full for a, b in stance):", ":"), '/search?q=androgen receptor negative breast cancer: answers found with 1 (search-gold.tsv, the cut a'),
    ("X177", "A-107-B2", lambda d: edit(FN(d), "[[(qs + seq, inv) for seq, inv in cs]", "[[(seq, inv) for seq, inv in cs]"), '/search?q=ER+ breast cancer: answers some_words with 0 (search-gold.tsv, A-100-6; A-101-20: 15230 li'),
    ("X178", "A-107-B5", lambda d: edit(FN(d), '(_unread_aside(found["aside"], text) + found["aside_parts"]) if kind',
                                        '(_unread_aside(found["aside"], text)) if kind'), '/search?q=bevacizumab+: answers found with 6 (search-gold.tsv, A-101; the cut after A-107: a sign or'),
    ("X179", "A-107-B3", lambda d: edit(FN(d), '        hits = hits if all(_holds(h[1], unread_words) for h in hits) else []',
                                        '        hits = [h for h in hits if _holds(h[1], unread_words)]'), '/search?q=bevacizumab negative: answers found with 1 (search-gold.tsv, A-101; the cut after A-107: a'),
    ("X180", "A-107-B1", lambda d: edit(FN(d), '        or (w == "with" and re.search(', '        or (w == "with" or re.search('), '/search?q=with or without bevacizumab: answers found with 6 (search-gold.tsv, A-104 battery: the rou'),
    ("X181", "A-107", lambda d: edit(FN(d), 'len(_listed(search(w), w)[1]) if st_ == "searched" else n', 'n'), "/search?q=bevacizumab-based chemotherapy: says 'bevacizumab-based' finds 6 (searched: True); /search"),
    ("X30", "A-99 X23", rebuilt(lambda d: edit(d / "build.py", "Receiving|Treated|Undergoing|Who|Whose|", "Receiving|Treated|Undergoing|Whose|")),
     "/search?q=sorafenib: answers found (the gold set: yes); misses []; finds ['DF000000006888']"),
    ("X08", "request 49", lambda d: edit(d / "sitenav.py", '("Guide", "/guide")]),', '("Guide", "/guide"), ("Look up an ID", "/lookup")]),'),
     "in no Menu"),
    ("X09", "L-page-41", lambda d: edit(FN(d), '\\"kp\\":true', '\\"kp\\":false'), "marks a known problem"),
    ("X10", "L-check-43", lambda d: edit(FN(d), 'rows = [(0, r) for r in INDEX if r[key] == value]',
                                         'rows = [(0, r) for r in INDEX if r[key] == value][1:]'), "records over"),
] + ([("X07", "L-check-41", lambda d: edit(FN(d), 'BAR_ANSWER, MENU_SEARCH, "noindex, follow").encode("utf-8")',
                                          'BAR_ANSWER, MENU_SEARCH, "index, follow").encode("utf-8")'), "an answer is noindex, follow")]
     if OPEN else [])
OUT += [
    ("X05", "L-check-43", lambda d: edit(d / "public" / "library.html", r'(<a href="/library/kinds/[^"]+">.*?<span class="n">)([\d,]+)',
                                         lambda m: m.group(1) + str(int(m.group(2).replace(",", "")) - 1), regex=True),
     "does not count its"),
    ("X06", "L-page-9", lambda d: edit(d / "public" / "guide.html", "</main>", "<p>It holds failed replications too.</p></main>"),
     "(failed_replication)"),
]


@pytest.mark.parametrize("name,lesson,damage,expect", CODE, ids=[c[0] for c in CODE])
def test_a_damage_to_the_code_or_its_inputs_stops_the_build(tmp_path, name, lesson, damage, expect):
    d = tmp_path / "site"
    copy_repo(d)
    damage(d)
    p = run(d, build=True)
    assert p.returncode != 0 and expect in p.stdout + p.stderr, (name, (p.stdout + p.stderr)[-1500:])


@pytest.mark.parametrize("name,lesson,damage,expect", OUT, ids=[c[0] for c in OUT])
def test_a_damage_to_the_built_site_stops_the_build(built, tmp_path, name, lesson, damage, expect):
    d = tmp_path / "site"
    shutil.copytree(built, d, symlinks=True)
    damage(d)
    p = run(d, build=False)
    assert p.returncode != 0 and expect in p.stdout + p.stderr, (name, (p.stdout + p.stderr)[-1500:])
