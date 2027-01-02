#!/usr/bin/env python3
"""Builds deepfind.com's pages from the record store (Day 9, 3 Dec 2026).

  python3 build.py --records <checkout of deepfind-records> --out public
  python3 build.py --function --records <store>   rewrite the block in api/lookup.py: the pages' look and the store's
                                                  issued running numbers (run it whenever site.lock moves)

Writes, for every issued record in the store, the three files its permanent address serves (render.py: the page, the data
byte for byte as stored, the plain text), and the pages around them:
  /             what DeepFind is, the ID lookup, the way into the library
  /r            the library: every issued record, newest number last
  /bulk         Download everything: every issued record in one file (JSON Lines), its SHA-256, and how to check, read
                and credit it (request 56, in the design track's layout since 6 Dec 2026)
  /where-to-publish  where to publish a failed attempt: journals and other places by field, each checked (request 47;
                publish.py)
  /404.html     the page for any address that holds nothing
  /robots.txt   every crawler welcome and where the sitemap is, or, while launch.json keeps crawlers closed, every
                crawler asked to stay out
  /sitemap.xml  the pages offered to search engines (Day 10; earlier versions and listed records left out)
  /llms.txt     how a language model reads DeepFind, in short (Day 10, the llmstxt.org layout)
  /api          every address a program uses, and every answer the ID lookup gives (Day 10)
/lookup, and any /r/<address> that holds no record, are answered by api/lookup.py (vercel.json).
Every page has the bar (the logo, the way back, the Menu) and the footer's list of pages: sitenav.py (6 Dec 2026).
Drafts never reach here: the store holds issued records only, and render.py refuses a draft ID.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402
import sitenav  # noqa: E402
import publish  # noqa: E402
import corrections  # noqa: E402
import film  # noqa: E402
import privacy  # noqa: E402
import guide  # noqa: E402
import aipage  # noqa: E402
import apilayout  # noqa: E402
import frontdoor  # noqa: E402
import importlib.util  # noqa: E402


def _load_search():
    """api/search.py as a module: the pages print its rules and run its code for their examples (Day 11, 7 Dec 2026)"""
    spec = importlib.util.spec_from_file_location("deepfind_search", HERE / "api" / "search.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SEARCH = _load_search()

TIER = {c: (name, i) for i, (c, name, _) in enumerate(render.TIERS, start=1)}


def crawlers_open() -> bool:
    """launch.json: deepfind.com is served before it is open to crawlers (Web, 5 Dec 2026, 15:56). While "crawlers" is
    "closed", robots.txt asks every crawler to stay out and vercel.json sends noindex, nofollow on every response."""
    state = json.loads((HERE / "launch.json").read_text(encoding="utf-8"))["crawlers"]
    if state not in ("open", "closed"):
        raise SystemExit(f"launch.json: crawlers is {state!r}, not open or closed")
    return state == "open"


ROBOTS_NOTE = ("# Every page may be read; a page DeepFind doubts says noindex itself. Not to be crawled, each by its own "
               "line: every earlier version's data and text, the data, text and version list of each record listed in "
               "/known-problems.json until it is clean, and, while any record is listed, the bulk file and its SHA-256.")


def robots_txt(site: str, listed=(), earlier=()) -> str:
    """open: every page may be read, and the pages DeepFind doubts (earlier versions, records listed with a known
    problem) say noindex themselves, which a crawler can see only if it may fetch them (A-96); the files with no such mark
    may not be fetched: each earlier version's data and text, each listed record's data, text and version list, and the
    bulk file while any record is listed (Web, 6 Dec 2026: keep all listed records out of search indexes until each is
    clean). Only Disallow lines, each a plain path, no Allow and no wildcard, so every reading of robots.txt agrees: the
    longest match of RFC 9309 and Google, the matched length of Python's parser, and the first match of the 1994 draft
    (A-97: Allow: /r/*/versions.json won over a listed record's own line in Python's reading). earlier: (ID, N) for each
    earlier version. Closed: every crawler asked to stay out."""
    if crawlers_open():
        rules = ["User-agent: *", ROBOTS_NOTE]
        for i, n in sorted(earlier):
            rules += [f"Disallow: /r/{i}/v{n}.json", f"Disallow: /r/{i}/v{n}.txt"]
        for i in sorted(listed):
            rules += [f"Disallow: /r/{i}.json", f"Disallow: /r/{i}.txt", f"Disallow: /r/{i}/versions.json"]
        if listed:      # the bulk file holds the listed records too, with no mark (a program reading /bulk is told)
            rules.append("Disallow: /bulk/deepfind-records.jsonl")
        if len(rules) == 2:
            rules.append("Disallow:")      # nothing kept out: an empty rule, as RFC 9309 writes "allow everything"
        return "\n".join(rules) + f"\n\nSitemap: {site}/sitemap.xml\n"
    return "User-agent: *\nDisallow: /\n"
EXTRA_CSS = """
.big{font-size:2rem;line-height:1.2;margin:2.4rem 0 .6rem;letter-spacing:-.01em}
.lede{color:var(--muted);font-size:1.02rem;margin:0 0 .2rem}
.ask{display:flex;gap:.5rem;margin:1.2rem 0 0}
.ask input{flex:1;min-width:0;font:inherit;font-size:1.04rem;color:var(--fg);background:var(--bg);border:1px solid #c9ccd3;border-radius:999px;padding:.68rem 1.15rem}
.ask input:focus{outline:2px solid #3558d6;outline-offset:1px;border-color:#3558d6}
.ask button{font:inherit;font-weight:600;font-size:.98rem;color:#fff;background:#3558d6;border:0;border-radius:999px;padding:.6rem 1.3rem;cursor:pointer;white-space:nowrap}
.ask button:hover{background:#2a47b3}
.asklabel{display:block;margin:1.8rem 0 0;font-weight:650;font-size:1.1rem}
.asklabel+.ask{margin-top:.55rem}
.hint{margin:.6rem 0 0;font-size:.92rem;color:var(--muted)}
.answer{margin:1.6rem 0 0;padding:1rem 1.1rem;border:1px solid var(--line);border-radius:14px;background:var(--soft)}
.answer b{display:block;font-size:1.05rem}
.doors{list-style:none;padding:0;margin:2.2rem 0 0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.doors a{display:block;height:100%;background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:.8rem .95rem .9rem;text-decoration:none;color:var(--fg)}
.doors a:hover{border-color:#3558d6}
.doors b{display:block;font-weight:650;color:var(--accent)}
.doors span{display:block;color:var(--muted);font-size:.88rem;line-height:1.45;margin-top:.15rem}
.hits{list-style:none;margin:1rem 0 0;padding:0;border-top:1px solid var(--line)}
.hits li{padding:.8rem 0 .85rem;border-bottom:1px solid var(--line)}
.hits a.s{color:var(--fg);text-decoration:none;font-weight:500;line-height:1.5}
.hits a.s:hover{text-decoration:underline;text-decoration-color:#3558d6;text-underline-offset:.18em}
.meta{margin:.35rem 0 0;font-size:.84rem;color:var(--muted);display:flex;flex-wrap:wrap;gap:.1rem .7rem;align-items:center}
.meta .k{color:var(--fg);font-weight:600}
.go{margin:1.4rem 0 .4rem;display:flex;flex-wrap:wrap;align-items:center;gap:.45rem 1rem}
.facts{margin:2rem 0 0}.facts h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .5rem}
.facts h3{font-size:1rem;font-weight:650;margin:1.5rem 0 .35rem}.facts p{margin:.5rem 0 0}
details.facts{margin:1rem 0 1.4rem;border:1px solid var(--line);border-radius:12px;padding:.7rem 1rem}
details.facts summary{cursor:pointer;font-weight:600;color:var(--accent)}details.facts[open] summary{margin-bottom:.3rem}
ol.steps{list-style:none;margin:.6rem 0 .4rem;padding:0;border-left:2px solid var(--line)}
ol.steps li{display:grid;grid-template-columns:5rem minmax(0,1fr);gap:.9rem;align-items:baseline;padding:.4rem 0 .4rem .9rem}
ol.steps b{font-variant-numeric:tabular-nums;text-align:right;font-weight:650;font-size:1.05rem}
.go a.btn{display:inline-block;background:#3558d6;color:#fff;text-decoration:none;font-weight:600;border-radius:999px;padding:.6rem 1.3rem;white-space:nowrap}
.go a.btn:hover{background:#2a47b3}
.go span{color:var(--muted);font-size:.93rem}
.hash{font-size:.82rem;word-break:break-all}
main pre{margin:.6rem 0 0;padding:.7rem .85rem;background:var(--soft);border:1px solid var(--line);border-radius:10px;font-size:.86rem;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere}
main pre code{font-size:1em}
ul.plain{margin:.55rem 0 0;padding-left:1.15rem}
ul.plain li{margin:.35rem 0}
.meta .t{display:inline-flex;align-items:center;gap:.3rem}
.meta code{font-size:.8rem}
.stars{display:inline-flex;gap:1px}
.stars i{width:.66rem;height:.66rem;background:var(--star);clip-path:polygon(50% 2%,61.8% 36.5%,98% 36.5%,68.7% 58%,79.4% 93%,50% 71.5%,20.6% 93%,31.3% 58%,2% 36.5%,38.2% 36.5%)}
.stars i.on{background:var(--fg)}
main{overflow-wrap:anywhere}
@media (max-width:560px){.big{font-size:1.65rem;margin-top:1.8rem}.doors{grid-template-columns:minmax(0,1fr)}.ask input{font-size:1rem;padding:.62rem .95rem}.ask button{padding-left:1rem;padding-right:1rem}}
@media (prefers-color-scheme:dark){.ask input{border-color:#4a4d55}.ask button,.go a.btn{background:#4a6ee0}.ask button:hover,.go a.btn:hover{background:#5b7ce6}}
""".strip()
HOME_LEDE = ("DeepFind is a library of attempts that failed: what was tried, what happened, and where the source records it. "
             "Each is a record with a permanent ID, a page a person can read, and the same record as data a model can read.")
FOOTER = (f"<p>{render.SITE_LINE}</p>\n"
          '<p>Records are <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>: reuse them freely, including for '
          "training AI models, and credit each by its ID and link. Content taken from a source stays under that source's terms.</p>\n"
          "<p>For programs: every record as data at <code>/r/&lt;ID&gt;.json</code> and as plain text at <code>/r/&lt;ID&gt;.txt</code>; "
          'every record at once at <a href="/bulk">/bulk</a>; every address a program uses at <a href="/api">/api</a> and, '
          'for language models, at <a href="/llms.txt">/llms.txt</a>. Written on the '
          f'<a href="{render.FORMAT_URL}">Negative Result Record</a> format 0.1 (CC0).</p>')


def esc(v) -> str:
    return html.escape(str(v), quote=True)


def stars(n: int) -> str:
    return '<span class="stars" aria-hidden="true">' + "".join('<i class="on"></i>' if i <= n else "<i></i>" for i in range(1, 6)) + "</span>"


def shell(title: str, desc: str, body: str, current: str | None = None, robots: str = "index, follow", canonical: str = "",
          back: tuple[str, str] | None = sitenav.HOME_BACK, css: str = "") -> str:
    """A page around `body`: the bar (the logo, the way back `back`, the Menu, with `current` marked in it), the footer's
    list of pages and lines, and the Menu's panel (sitenav.py, 6 Dec 2026). `css`: the page's own styles."""
    if not crawlers_open():                            # every page says what the headers say while closed (A-92)
        robots = "noindex, nofollow"
    canon = f'\n<link rel="canonical" href="{esc(canonical)}">' if canonical else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{render.ICONS}
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">{canon}
<style>
{render.CSS}
{EXTRA_CSS}{chr(10) + css.strip() if css else ""}
</style>
</head>
<body>
{sitenav.bar(render.LOGO, back, box=sitenav.has_box(current or ''))}
<main>
{body}
</main>
<footer>
{sitenav.footer_nav()}
{FOOTER}
</footer>
{sitenav.menu(current)}
</body>
</html>
"""


EXAMPLE = {"id": "DF000000000389"}   # set from the store by build() and function_block(): its first issued ID


def set_ledger(store: Path) -> None:
    lines = [json.loads(x) for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    # the runs that issued IDs (version 1), and the corrections since, by run (round 5, 6 Dec 2026: the first version 2s)
    LEDGER["runs"] = {e.get("run") for e in lines if e.get("version", 1) == 1}
    # each issue, in the order its first ID was issued, with how many it issued and the day (Day 19, L-day19-1: the
    # text on how records were chosen was written for one issue, and dropped out at the second)
    first = [e for e in lines if e.get("version", 1) == 1]
    LEDGER["issues"] = sorted(LEDGER["runs"], key=lambda r: min(e["number"] for e in first if e.get("run") == r))
    LEDGER["issued_in"] = collections.Counter(e.get("run") for e in first)
    LEDGER["issued_on"] = {r: min(e["date"] for e in first if e.get("run") == r) for r in LEDGER["runs"]}
    LEDGER["corrected"] = collections.Counter(e.get("run") for e in lines if e.get("event") == "corrected")
    # the first versions 3 (11 Dec 2026): how many records were corrected in all, and in each run how many a second time
    fixes = [e for e in lines if e.get("event") == "corrected"]
    LEDGER["corrected_records"] = len({e["id"] for e in fixes})
    LEDGER["corrected_ids"] = {e["id"] for e in fixes}
    LEDGER["issue_of"] = {e["id"]: e.get("run") for e in lines if e.get("version", 1) == 1}
    # step 3 (20 Dec 2026): how many issued records come from each source the known-problem classes do not check
    LEDGER["not_trials"] = dict(collections.Counter(e["source"]["name"] for e in first
                                                    if e["source"]["name"] != "ClinicalTrials.gov"))
    LEDGER["again"] = collections.Counter(e.get("run") for e in fixes if e.get("version", 2) > 2)
    p = store / "ledger" / "runs.json"
    LEDGER["about"] = {r["run"]: r for r in json.loads(p.read_text(encoding="utf-8"))["runs"]} if p.is_file() else {}
    k = store / "known-problems.json"            # the issued records with a known problem (the store, 5 Dec 2026)
    kp = json.loads(k.read_text(encoding="utf-8")) if k.is_file() else {"records_with_a_known_problem": 0, "classes": {}}
    LEDGER["known"] = kp["records_with_a_known_problem"]
    LEDGER["unclear"] = len({i for c in kp["classes"].values() if c.get("answer_if_confirmed") == "unclear" for i in c["ids"]})
    # of those, the ones whose page says the answer "is" unclear, by the record page's own rule (A114-2)
    by_record = known_by_record(store)
    LEDGER["settled"] = len({i for c in kp["classes"].values() if c.get("answer_if_confirmed") == "unclear" for i in c["ids"]
                             if render.answer_verb(by_record[i]) == "is"})


def load_history(store: Path) -> None:
    """round 5 (6 Dec 2026): each record's ledger lines, version 1 first, and every earlier version as published, kept by
    the store at versions/<number // 1000>/<ID>/v<N>.json (design requests 40 and 41)"""
    render.HISTORY.clear()
    render.KEPT.clear()
    for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines():
        if x.strip():
            e = json.loads(x)
            render.HISTORY.setdefault(e["id"], []).append(e)
    for p in sorted((store / "versions").rglob("v*.json")) if (store / "versions").is_dir() else []:
        r = json.loads(p.read_text(encoding="utf-8"))
        render.KEPT.setdefault(r["id"], {})[r["version"]] = r


def versions_doc(current: dict) -> dict:
    """/r/<ID>/versions.json: each version's address, data, content hash, who made it, why and what changed"""
    out = []
    for e in render.history(current):
        n = e["version"]
        at = render.SITE + f"/r/{current['id']}" + ("" if n == current["version"] else f"/v{n}")
        # A125-3: every version's own address, the current one's too, as the page's full reference cites it
        out.append({"version": n, "address": at, "this_version": render.SITE + f"/r/{current['id']}/v{n}",
                    "data": at + ".json", "content_hash": e["content_hash"], "date": e["date"],
                    "made_by": {"kind": "import", "name": e.get("mapper")}, "why": e.get("why"),
                    "changed": e.get("changed"), "material": e.get("material"),
                    "current": n == current["version"]})
    return {"id": current["id"], "current_version": current["version"], "status": current["status"],
            "about": "Every version of this DeepFind record, newest last. An earlier version keeps its own address, "
                     "/r/<ID>/v<N>, with its data exactly as issued; the plain address is always the current version. "
                     "this_version is each version's own address, the current one's included: cite it for that version. "
                     "made_by names the step that made each version; why says why it differs from the one before; changed "
                     "lists the record's fields that differ, but for version, content_hash and dates, which change with "
                     "every version; material is true when any of them is a field a reader concludes "
                     "from (the claim, an answer, what happened, the method, what it was tested on, the confidence or the "
                     "advice).",
            "versions": out}


def first_issued(store: Path) -> str:
    lines = [json.loads(x) for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    return min(lines, key=lambda x: x["number"])["id"]


SEARCH_FORM = ('<form class="ask" action="/search" method="get" role="search"><input name="q" type="search" '
               'aria-label="Search DeepFind" placeholder="Has this been tried?" autocomplete="off">'
               '<button type="submit">Search</button></form>')


def lookup_form(value: str = "") -> str:
    return ('<label class="asklabel" for="id">Look up a DeepFind ID</label>'
            '<form class="ask" action="/lookup" method="get" role="search">'
            f'<input id="id" name="id" type="text" inputmode="text" autocomplete="off" spellcheck="false" placeholder="{EXAMPLE["id"]}" value="{esc(value)}">'
            '<button type="submit">Look up</button></form>'
            '<p class="hint">An ID is DF and 12 digits. The last two are check digits: they catch every single wrong digit and '
            "every swap of two neighbouring digits.</p>")


def row(r: dict) -> str:
    tier, n = TIER[r["confidence_tier"]]
    meta = (f'<span class="k">{esc(render.FAILURE_TYPE[r["failure_type"]])}</span>'
            f'<span class="t">Tier {n} of 5: {esc(tier.lower())} {stars(n)}</span>'
            + (f'<span>{esc(r["field"])}</span>' if r.get("field") else "")
            + f'<span>{esc(r["source"]["name"])} · <code>{esc(r["id"])}</code></span>'
            # a record with a known problem says so in the list too (A-92: none of the 157 was marked in /r)
            + ('<span class="kp">Known problem</span>' if render.KNOWN.get(r["id"]) else ""))
    return f'<li><a class="s" href="/r/{esc(r["id"])}">{esc(r["summary"])}</a><p class="meta">{meta}</p></li>'


# What the library holds, said from the records themselves and nothing else (audit of 3 Dec: the home page listed kinds of
# record the store did not hold). The unit is what a source's records are; the kind is the record's failure_type.
PAPERS = "PubMed Central"            # 1 Jan 2027: records written from open-licence papers, the third source
UNIT = {"ClinicalTrials.gov": ("clinical trial", "clinical trials"), PAPERS: ("published study", "published studies")}
KIND = {"published": "that did not bear out what they tested, or could not settle it", "stopped_early": "stopped early", "null_result": "that did not find the effect they tested for", "opposite_result": "that had the opposite effect or did harm",
        "failed_replication": "that did not replicate", "failed_reproduction": "that did not reproduce",
        "method_dead_end": "that hit a dead end", "abandoned": "dropped before a real test"}


THE = {"Null Registry": "the "}


def holdings(records: list) -> str:
    """'240 clinical trials stopped early, all from ClinicalTrials.gov' or, for a mixed library, one group per source and kind."""
    # 21 Dec 2026 (fourth issue): a withdrawn record is not held; it was counted as "25 attempts … from the Null Registry"
    gone = sum(1 for r in records if r.get("status", "active") == "withdrawn")
    records = [r for r in records if r.get("status", "active") != "withdrawn"]
    after = f"; {gone:,} more {'was' if gone == 1 else 'were'} withdrawn" if gone else ""
    groups = {}
    for r in records:
        # published studies in one group: with four kinds of failure each, the sentence named one source four times
        k = (r["source"]["name"], "published" if r["source"]["name"] == PAPERS else r["failure_type"])
        groups[k] = groups.get(k, 0) + 1
    parts = []
    for (src, kind), c in sorted(groups.items(), key=lambda x: -x[1]):
        one, many = UNIT.get(src, ("attempt", "attempts"))
        # step 3: "from Null Registry" (a name that takes "the", as the store's README writes it)
        parts.append(f"{c:,} {one if c == 1 else many} {KIND[kind]}, from {THE.get(src, '')}{src}")
    if len(parts) == 1:
        return (parts[0].replace(", from ", ", all from ", 1) if len(records) > 1 else parts[0]) + after
    # 20 Dec 2026 (L-site-null-3): "…; 9 attempts that hit a dead end, from the Null Registry." read as a clause with no verb
    return ("; ".join(parts[:-1]) + "; and " + parts[-1] if len(parts) > 2 else ", and ".join(parts)) + after


# Who read each stop reason, by the kind stop_reasons_by names (format SPEC); the stop reasons by name, as people read them.
LEDGER = {"runs": set(), "about": {}, "known": 0, "unclear": 0, "corrected": collections.Counter(),
          "corrected_records": 0, "again": collections.Counter()}   # the runs the issued records came from: set from the store's ledger by build() and check_site.py
STOP_READER = {"model": "a model", "rules": "DeepFind's rules", "curated": "a person at DeepFind", "source": "the registry itself"}
STOP_NAME = {"Negative": "lack of efficacy or futility", "Safety and Side Effects": "safety or side effects",
             "No Context": "a reason that does not say enough to judge", "Interim Analysis": "the result of an interim look",
             "Another Study": "evidence from another trial",
             "Business or Administrative": "a business or administrative reason"}


def holdings_blocks(records: list) -> list:
    """what the library holds, laid out for people (L-10dec-4: the same facts as verdicts(), from the same data, which
    grew into one 250-word sentence on every page): blocks ("p", text), ("h", title) and ("steps", [(number, text)]).
    verdicts() stays the one long sentence for programs (/api, llms.txt), which read every qualification at once."""
    held, n = holdings(records), len(records)
    c = collections.Counter(r["counts_against_claim"] for r in records)
    out = [("p", f"So far it holds {held}." + (" Each was issued counting against the claim it tested."
                                                if set(c) == {"yes"} else " " + answers(records)))]
    runs = LEDGER["runs"]
    issues = LEDGER.get("issues") or []

    def chosen_steps(about: dict) -> list:
        src = about.get("source") or records[0]["source"]["name"]
        unit = RUN_UNIT.get(src, "entries")
        mapper, writer = about["mapper"].rsplit(" ", 1)[-1], written_run(about)
        if writer:
            steps = [(about["trials_read"], f"Papers on {src} whose full text an AI model ({writer}) read")] if src == PAPERS else [
                (about["trials_read"], f"{unit.capitalize()} whose whole entry on {src} an AI model ({writer}) read, posted results included")]
            return steps + [(s["records"], re.sub(r"^then ", "", s["step"])[0].upper() + re.sub(r"^then ", "", s["step"])[1:])
                            for s in about["selection"] if s["step"] != "issued"]
        steps = [(about["trials_read"], f"{unit.capitalize()} read by one run of DeepFind's {src} mapper ({mapper})"),
                 (about["records"], "Records it made from them")]
        for s in about["selection"]:
            text = re.sub(r"^then ", "", s["step"])
            if text == "issued":
                continue
            text = text[0].upper() + text[1:]
            steps.append((s["records"], text))
        return steps
    about = LEDGER["about"].get(next(iter(runs))) if len(runs) == 1 else None
    if about and about.get("selection") and set(c) == {"yes"}:
        out += [("h", f"How the {n:,} were chosen"), ("steps", chosen_steps(about)),
                ("p", f"Those {n:,} were issued, each with a permanent ID.")]
    elif len(issues) > 1 and all((LEDGER["about"].get(r) or {}).get("selection") for r in issues):
        # one part per issue, in order (Day 19, L-day19-1)
        for k, run in enumerate(issues):
            m = LEDGER["issued_in"][run]
            be = "was" if m == 1 else "were"
            out += [("h", f"How the {ORDINAL[k]} {m:,} {be} chosen ({day(LEDGER['issued_on'][run])})"),
                    ("steps", chosen_steps(LEDGER["about"][run])),
                    ("p", f"Those {m:,} were issued, each with a permanent ID." if m > 1 else "It was issued, with a permanent ID.")]
    since = []
    runs = [(run, k, LEDGER["about"].get(run) or {}) for run, k in sorted(LEDGER["corrected"].items())]
    runs = [x for x in runs if x[2]]
    if runs:
        src = runs[0][2].get("source") or records[0]["source"]["name"]
        if len(runs) == 1:
            since.append(f"{runs[0][1]:,} have been corrected. Each correction is a new version, made by DeepFind's {src} "
                         f"mapper {runs[0][2]['mapper'].rsplit(' ', 1)[-1]} in a later run, which passed the same checks; "
                         "each earlier version stays at its own address.")
        else:
            # one record corrected twice is counted once (11 Dec 2026: 7 of the 18 corrected that day were among the 66)
            parts = [(f"{k:,} written by an AI model ({written_run(fix)})" if written_run(fix) else
                      f"{k:,} by mapper {fix['mapper'].rsplit(' ', 1)[-1]}")
                     + (f" ({LEDGER['again'][run]:,} of them a second time)" if LEDGER["again"][run] else "")
                     for run, k, fix in runs]
            since.append(f"{LEDGER['corrected_records']:,} have been corrected. Each correction is a new version, made by "
                         f"DeepFind's {src} mapper" + (" or an AI model" if any(written_run(f) for _, _, f in runs) else "") + " in a later run, which passed the same checks: " + ", then ".join(parts)
                         + "; each earlier version stays at its own address.")
    if LEDGER["known"]:
        s = (f"Reviews since have found a problem in {LEDGER['known']:,} of the {n:,}. Each one's page says so, and every "
             "one is listed, with what a reader may get wrong, in known-problems.json.")
        if LEDGER["unclear"]:
            u, st = LEDGER["unclear"], LEDGER.get("settled", 0)
            s += (f" For {u:,} of them the answer to \u201cDoes it count against the claim?\u201d "
                  + ("is" if st == u else "may be" if not st else "is or may be") + " unclear, not yes"
                  + (f": it is for {st:,} and may be for {u - st:,}." if 0 < st < u else "."))
        since.append(s)
    if since:
        out += [("h", "Since they were issued")] + [("p", x) for x in since]
    stops = collections.Counter(tuple(r["stop_reasons"]) for r in records if r.get("stop_reasons"))
    if stops and sum(stops.values()) == n:
        readers = {r["stop_reasons_by"].split(":")[0] for r in records}
        who = STOP_READER[next(iter(readers))] if len(readers) == 1 else "whoever each record names"
        parts = [f"{k:,} {'were ' if i == 0 else ''}stopped for {' and '.join(STOP_NAME.get(x, x) for x in key)}"
                 for i, (key, k) in enumerate(sorted(stops.items(), key=lambda x: (-x[1], x[0])))]
        out += [("h", "Why they were stopped"),
                ("p", (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0])
                 + f", as {who} read each registry's stop reason. These counts are not a rate for stopped trials in "
                   "general: they are the records that passed every check.")]
    out.append(("p", COVERAGE))
    return out


def blocks_html(blocks: list, h: str = "h2") -> str:
    out = []
    for kind, x in blocks:
        if kind == "p":
            out.append(f"<p>{esc(x)}</p>")
        elif kind == "h":
            out.append(f"<{h}>{esc(x)}</{h}>")
        elif kind == "steps":
            out.append('<ol class="steps">' + "".join(f"<li><b>{k:,}</b><span>{esc(s)}</span></li>" for k, s in x)
                       + "</ol>")
    return "".join(out)


def written_run(about: dict) -> str | None:
    """the model that wrote a run's records one by one (24 Dec 2026, the fifth issue), or None for a mapper's run"""
    m = re.match(r"written by (.+?) for DeepFind", about.get("mapper") or "")
    if not m:
        return None
    names = [render.model_name(x) for x in re.split(r" and |, ", m.group(1))]
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def answers(records: list) -> str:
    """how the issued records answer "does it count against the claim?", counted from them (24 Dec 2026: the first that
    say unclear)"""
    c = collections.Counter(r["counts_against_claim"] for r in records)
    said = [f"{c['yes']:,} count against the claim they tested"]
    if c["unclear"]:
        said.append(f"{c['unclear']:,} say unclear: the attempt does not settle it, so " +
                    ("none of them is" if c["unclear"] > 1 else "it is not") + " evidence that what was tried does not work")
    if c["no"]:
        said.append(f"{c['no']:,} do not count against it")
    return f"Of the {len(records):,}, " + ("; ".join(said[:-1]) + "; and " if len(said) > 2 else said[0] + ", and "
                                          if len(said) == 2 else "") + said[-1] + "."


RUN_UNIT = {"ClinicalTrials.gov": "trials", "PubMed Central": "papers"}  # what a run of each source reads; any other source reads "entries"


def since_issued(sources: set, unit: str, which: str, n_records: int) -> str:
    """verdicts()' part on the corrections and known problems since the records were issued"""
    out = ""
    fixes = [(run, n, LEDGER["about"].get(run) or {}) for run, n in sorted(LEDGER["corrected"].items())]
    fixes = [x for x in fixes if x[2]]

    def made(run, n, fix):
        u = RUN_UNIT.get(fix.get("source"), "entries") if len(sources) > 1 else unit   # the fix's own source (step 3)
        # 21 Dec 2026: with fixes from two sources, each says whose mapper made it
        who = f"the {fix.get('source')} " if len({f.get("source") for _, _, f in fixes}) > 1 and fix.get("source") else ""
        if written_run(fix):
            return (f"an AI model ({written_run(fix)}) that read each {u[:-1]} whole ({fix['records']:,} records, "
                    f"{fix['counts_against_claim']['yes']:,} of them counting against their claim)")
        return (f"{who}mapper {fix['mapper'].rsplit(' ', 1)[-1]} in a later run (which read {fix['trials_read']:,} {u} "
                f"and made {fix['records']:,} records, {fix['counts_against_claim']['yes']:,} of them counting "
                "against their claim)")
    issues = LEDGER.get("issues") or []
    fixed_ids = {e for e in LEDGER.get("corrected_ids", ())}
    def lead(k: int) -> str:
        if len(issues) > 1 and fixed_ids and all(LEDGER["issue_of"].get(i) == issues[0] for i in fixed_ids):
            return f". Of the first issue's records, {k:,} have since been corrected"   # the first issue's alone (Day 19)
        return f". Since then {k:,} have been corrected"
    if len(fixes) == 1:
        run, n, fix = fixes[0]
        out += (f"{lead(n)}, each to a new version made by DeepFind's "
                f"{fix.get('source') or next(iter(sources))} {made(run, n, fix)} and passed the same checks; each earlier version "
                "stays at its own address")
    elif fixes:
        # one record corrected twice is counted once (11 Dec 2026: the first versions 3)
        out += (f"{lead(LEDGER['corrected_records'])}, each to a new version made by "
                f"DeepFind's {' and '.join(sorted({f.get('source') or next(iter(sources)) for _, _, f in fixes}))} "
                + ("mappers" if len({f.get("source") for _, _, f in fixes}) > 1 else "mapper")
                + (" or by an AI model" if any(written_run(f) for _, _, f in fixes) else "") + ", and passed the same checks: "
                + "; then ".join(f"{n:,} by {made(run, n, fix)}"
                                 + (f", {LEDGER['again'][run]:,} of them a second time" if LEDGER["again"][run] else "")
                                 for run, n, fix in fixes)
                + "; each earlier version stays at its own address")
    if LEDGER["known"]:
        others = LEDGER.get("not_trials") or {}
        base = n_records - sum(others.values())          # the classes check trial records only (L-site-null-3)
        out += (f". Reviews since {which} found a problem in {LEDGER['known']:,} of the {base:,}"
                + (" from ClinicalTrials.gov" if others else "") + ", each listed "
                "by class, with what a reader may get wrong, in `known-problems.json` "
                "(https://deepfind.com/known-problems.json, and in the record store); each one's page, text and "
                "description say so, and its JSON does not, so a program reading records should read that file "
                "too, or read each record at /r/<ID>/with-notes.json, which carries them")

        if LEDGER["unclear"]:
            # each class gives its own reason (A-96 on the record pages; A114-2: the outside-evidence reason was
            # given here for every class), and "is" where the class settles it, as the record's page says
            u, s = LEDGER["unclear"], LEDGER.get("settled", 0)
            verb = ("is" if s == u else "may be" if not s else "is or may be")
            out += (f"; for {u:,} of them the answer {verb} `unclear`, not the `yes` they carry, for the reason "
                    "their class gives" + (f": it is for {s:,} and may be for {u - s:,}" if 0 < s < u else ""))
        if others:
            # step 3 (20 Dec 2026, L-site-null-1, -3): every class is a check on a trial record; said after the unclear
            # ones, so "of them" there still means the listed trials
            out += ("; the classes are checks on ClinicalTrials.gov records, so the "
                    + " and the ".join(f"{n:,} records from {THE.get(src, '')}{src}" for src, n in sorted(others.items()))
                    + " are checked by none of them, and their not being listed says nothing about them")
    return out


ORDINAL = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth",
           "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth", "eighteenth", "nineteenth", "twentieth")


def day(iso: str) -> str:
    """"19 December 2026" from "2026-12-19" """
    y, m, d = iso[:10].split("-")
    return f"{int(d)} {('January February March April May June July August September October November December').split()[int(m) - 1]} {y}"


def verdicts(records: list) -> str:
    """What the issued records say about their claims, from the records alone (second blind read, 5 Dec 2026: nothing said
    all 240 count against their claim, so a model could take the file for a cross-section of stopped trials)."""
    c = collections.Counter(r["counts_against_claim"] for r in records)
    if set(c) == {"yes"}:
        # "was issued": reviews since have found that for some the answer is or may be unclear (A114-2), said below
        out = "Every record so far was issued counting against its claim; none that does not, or cannot say, has been issued yet."
    else:
        out = answers(records) + " The field is `counts_against_claim`."
    # how they were chosen (third blind read, 5 Dec 2026: the split read as a rate for stopped trials)
    runs = LEDGER["runs"]
    mappers = {m.group(1) for r in records
               for m in [re.search(r"DeepFind .+? mapper ([0-9][0-9.]*[0-9])", r["source"].get("changes") or "")] if m}
    sources = {r["source"]["name"] for r in records}
    issues = LEDGER.get("issues") or []
    multi = (len(issues) > 1
             and all((LEDGER["about"].get(r) or {}).get("selection") for r in issues))
    if multi:
        about = LEDGER["about"][issues[0]]
        unit = RUN_UNIT.get(next(iter(sources)), "entries") if len(sources) == 1 else "entries"
        parts = []
        for k, run in enumerate(issues):
            a = LEDGER["about"][run]
            writer = written_run(a)
            if writer:
                parts.append(f"the {ORDINAL[k]} issued {LEDGER['issued_in'][run]:,} on {day(LEDGER['issued_on'][run])}, "
                             f"written one by one by an AI model ({writer}) from {a['trials_read']:,} "
                             f"{RUN_UNIT.get(a['source'], 'entries')} on {a['source']}, read whole; how they were chosen, with "
                             "the number left after each step: "
                             + "; ".join(f"{x['step']}, {x['records']:,}" for x in a["selection"]))
                continue
            shown = a["selection"][1:]
            steps = "; ".join(f"{re.sub(r'^then ', '', x['step']) if i == 0 else x['step']}, {x['records']:,}"
                              for i, x in enumerate(shown))
            which = (f"mapper {a['mapper'].rsplit(' ', 1)[-1]}" if len(sources) == 1 else
                     f"the {a['source']} mapper {a['mapper'].rsplit(' ', 1)[-1]}")    # step 3: each run's own source
            parts.append(f"the {ORDINAL[k]} issued {LEDGER['issued_in'][run]:,} on {day(LEDGER['issued_on'][run])}, "
                         f"from a run of {which}, which read {a['trials_read']:,} {RUN_UNIT.get(a['source'], 'entries')} and "
                         f"made {a['records']:,} records, {a['counts_against_claim']['yes']:,} of them counting against "
                         f"their claim; how these were chosen from those, with the number left after each step: {steps}")
        out += (f" They come from {len(issues)} issues, each from one run of "
                + ("DeepFind's " if not any(written_run(LEDGER["about"][r]) for r in issues) else "one of DeepFind's ")
                + (f"{next(iter(sources))} mapper" if len(sources) == 1 else "mappers")
                + (" or written by an AI model: " if any(written_run(LEDGER["about"][r]) for r in issues) else ": ")
                + ". Then ".join(parts))
        out += since_issued(sources, unit, "each issue", len(records))
        chosen = True
    elif len(runs) == 1 and len(sources) == 1 and (len(mappers) == 1 or (LEDGER["about"].get(next(iter(runs))) or {}).get("mapper")):
        about = LEDGER["about"].get(next(iter(runs)))
        if about and about.get("mapper"):            # the issuing run's mapper; corrections name theirs below (round 5)
            mappers = {about["mapper"].rsplit(" ", 1)[-1]}
        unit = "trials" if next(iter(sources)) == "ClinicalTrials.gov" else "entries"
        if about and set(c) == {"yes"} and about.get("selection"):
            # the run's own figures and how these were chosen from them, step by step (the store's ledger/runs.json; A-86,
            # and A-87: "these are the ones of those that have passed every check" read as the rest failing, and the
            # pages and the store pointed at each other for how they were chosen, L-page-36)
            shown = about["selection"][1:]          # the first step is the count said just before
            steps = "; ".join(f"{re.sub(r'^then ', '', s['step']) if i == 0 else s['step']}, {s['records']:,}"
                              for i, s in enumerate(shown))
            out += (f" They come from one run of DeepFind's {next(iter(sources))} mapper ({next(iter(mappers))}), which read "
                    f"{about['trials_read']:,} {unit} and made {about['records']:,} records, "
                    f"{about['counts_against_claim']['yes']:,} of them counting against their claim. How these were chosen "
                    f"from those, with the number left after each step: {steps}")
            out += since_issued(sources, unit, "the issue", len(records))
        elif about and set(c) == {"yes"}:             # the run's own figures (the store's ledger/runs.json; A-86)
            out += (f" They come from one run of DeepFind's {next(iter(sources))} mapper ({next(iter(mappers))}), which read "
                    f"{about['trials_read']:,} {unit} and made {about['records']:,} records, "
                    f"{about['counts_against_claim']['yes']:,} of them counting against their claim; these are the ones of "
                    "those that have passed every check so far")
        else:
            out += (f" They come from one run of DeepFind's {next(iter(sources))} mapper ({next(iter(mappers))}) and are the "
                    "ones that passed every check before an ID was issued")
        chosen = True
    else:
        chosen = False
    stops = collections.Counter(tuple(r["stop_reasons"]) for r in records if r.get("stop_reasons"))
    stopped = [r for r in records if r.get("stop_reasons")]
    if stops and sum(stops.values()) == len([r for r in records if r["failure_type"] == "stopped_early"]):
        readers = {r["stop_reasons_by"].split(":")[0] for r in stopped}
        who = STOP_READER[next(iter(readers))] if len(readers) == 1 else "whoever each record's `stop_reasons_by` names"
        parts = [f"{n:,} {'were ' if i == 0 else ''}stopped for {' and '.join(STOP_NAME.get(s, s) for s in k)}"
                 for i, (k, n) in enumerate(sorted(stops.items(), key=lambda x: (-x[1], x[0])))]
        lead = ". Of the issued ones, " if chosen and about and about.get("selection") else ": " if chosen else " "
        if len(stopped) < len(records):             # step 3: the trials among records of several sources
            ran = any(r["source"]["name"] == "ClinicalTrials.gov" and not r.get("stop_reasons") for r in records)
            # 24 Dec 2026: beside trials that ran to a result, the stopped ones are named as stopped
            lead = (f". Of the {len(stopped):,} "
                    + ("trials from ClinicalTrials.gov that were stopped early, " if ran else "issued from ClinicalTrials.gov, "))
        out += lead + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]) + \
            (f", as {who} read each registry's stop reason" if all("whyStopped" in r["source"].get("original_labels", {})
                                                                  for r in stopped) else
             f", as {who} read each trial's stop reason, from its registry entry or its published paper") + \
            ". These counts are not a rate for stopped trials in general."
    elif chosen:
        out += "."
    return out


def number_range(records: list) -> str:
    """'running numbers 3 to 242 (DF000000000389 to DF000000024251)': the IDs between are not all records (A-84)."""
    nums = sorted(int(r["id"][2:12]) for r in records)
    span = f"{records[0]['id']} to {records[-1]['id']}"
    if nums == list(range(nums[0], nums[-1] + 1)):
        return f"running numbers {nums[0]:,} to {nums[-1]:,} ({span})"
    return f"{len(nums):,} running numbers between {nums[0]:,} and {nums[-1]:,} ({span}; not every number between is issued)"


def load_records(store: Path) -> list:
    out = []
    for p in sorted((store / "records").rglob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        out.append((p, r))
    out.sort(key=lambda x: x[1]["id"])
    return out


def known_by_record(store: Path) -> dict:
    """{ID: [{says, answer_if_confirmed}]} from the store's known-problems.json, in its class order."""
    p = store / "known-problems.json"
    out: dict = {}
    if p.is_file():
        for c in json.loads(p.read_text(encoding="utf-8"))["classes"].values():
            for i in c["ids"]:
                out.setdefault(i, []).append({"says": c["says"], "answer_if_confirmed": c.get("answer_if_confirmed"),
                                              "found_by": c.get("found_by")})
    return out


def build(store: Path, out: Path) -> dict:
    if out.exists():
        shutil.rmtree(out)
    (out / "r").mkdir(parents=True)
    EXAMPLE["id"] = first_issued(store)
    set_ledger(store)
    load_history(store)
    render.KNOWN = known_by_record(store)
    render.CRAWLERS_OPEN = crawlers_open()
    pairs = load_records(store)
    records = [r for _, r in pairs]
    beside = other_names(store)
    for p, r in pairs:
        files = render.render(r, out)                       # validates; refuses a draft
        stored = p.read_bytes()
        if files["json"].read_bytes() != stored:            # the data at the address is the store's record, byte for byte
            raise SystemExit(f"{r['id']}: the data written differs from the store's file")
        # every earlier version at its own address, its data the store's kept file byte for byte (design request 40)
        for n, old in sorted((render.KEPT.get(r["id"]) or {}).items()):
            kept = store / "versions" / f"{int(r['id'][2:12]) // 1000:07d}" / r["id"] / f"v{n}.json"
            render.render_version(old, r, out, kept.read_bytes())
        (out / "r" / r["id"]).mkdir(exist_ok=True)
        vd = versions_doc(r)
        (out / "r" / r["id"] / "versions.json").write_text(json.dumps(vd, ensure_ascii=False, indent=1) + "\n",
                                                          encoding="utf-8")
        (out / "r" / r["id"] / "with-notes.json").write_text(
            json.dumps(with_notes_doc(r, render.KNOWN.get(r["id"]) or [], vd, beside.get(r["id"])), ensure_ascii=False,
                       indent=1) + "\n",
            encoding="utf-8")
    n = len(records)
    held = holdings(records)
    # the search's names: /names, its data, and the index the docs' examples run on (api/search.py, Day 11)
    names, attempts = search_index(records)
    SEARCH.load(names, attempts)
    names_files(out, names)
    # the store's known-problems.json, byte for byte, where a program reading records finds it (A-91: only on GitHub)
    if (store / "known-problems.json").is_file():
        (out / "known-problems.json").write_bytes((store / "known-problems.json").read_bytes())

    # /r: the library of issued records. 21 Dec 2026 (fourth issue): a withdrawn record was listed as an ordinary row,
    # unmarked, while /withdrawn says a withdrawn record is listed nowhere in the library but there
    standing = [r for r in records if r.get("status", "active") != "withdrawn"]
    gone = len(records) - len(standing)
    body = ('<h1 class="big">The library</h1>'
            f'<p class="lede">Every record DeepFind has issued: {esc(held)}. {esc(LIBRARY_LINE)}</p>'
            f'<p class="hint">{esc(LIBRARY_STARS)}</p>'
            '<details class="facts"><summary>How these were chosen, and what has changed since</summary>'
            f'{blocks_html(holdings_blocks(records)[1:], "h3")}</details>'
            f'<ol class="hits">{"".join(row(r) for r in standing)}</ol>'
            + (f'<p class="hint">{esc(LIBRARY_GONE)} '
               '<a href="/withdrawn">Withdrawn records</a></p>' if gone else ""))
    (out / "r" / "index.html").write_text(shell(f"The library: {len(standing):,} records | DeepFind, the library of failed attempts",
                                                f"Every record DeepFind has issued that stands: {len(standing):,} so far.",
                                                body, "/r", canonical=render.SITE + "/r"), encoding="utf-8")

    # /: what DeepFind is, the lookup, the way in
    body = ('<h1 class="big">The library of failed attempts</h1>'
            f'<p class="lede">{esc(HOME_LEDE)}</p>'
            + SEARCH_FORM
            + '<p class="hint"><a href="/search">How the search reads</a> · <a href="/names">Every name it reads</a></p>'
            + f'<section class="facts"><h2>What it holds</h2>{blocks_html(holdings_blocks(records), "h3")}</section>'
            + '<ul class="doors">'
            f'<li><a href="/r"><b>The library</b><span>Every issued record that stands, {len(standing):,} so far, each line its first sentence.</span></a></li>'
            f'<li><a href="/names"><b>Every name the search reads</b><span>What attempts tested, the other treatments their claims name beside it, and the conditions they studied, as the records write them.</span></a></li>'
            f'<li><a href="/bulk"><b>Download everything</b><span>Every issued record in one file, for a study, a program or an AI model.</span></a></li>'
            f'<li><a href="/api"><b>For programs and AI models</b><span>Every address a program uses, and every answer the ID lookup gives.</span></a></li>'
            "</ul>")
    plain_home = shell("DeepFind, the library of failed attempts",
                       f"DeepFind is a library of failed attempts, each a record with a permanent ID. So far it holds {held}.",
                       body, "/", canonical=render.SITE + "/", back=None)

    # /guide: how DeepFind works, every sentence one the site already says (guide.py, D3); the same parts are Kelp's
    # answers and the guide on his sheet
    gparts = guide.parts(guide_sources(records, held))
    (out / "guide.html").write_text(shell("How DeepFind works | DeepFind, the library of failed attempts",
                                          "What DeepFind holds, how its search reads a question, and how to read, cite and reuse a record.",
                                          guide.page_body(gparts) + film.box(), "/guide", canonical=render.SITE + "/guide", css=guide.CSS),
                                    encoding="utf-8")

    # /: the front door (Kelp, the ocean, the sheet) drawn over the plain home page, whose words stay in its HTML (D4)
    (out / "index.html").write_text(frontdoor.page(plain_home, guide.sheet(gparts),
                                                   guide.kelp_items(gparts, [k for k, _ in SEARCH.rules()]),
                                                   [q for q in SEARCH_EXAMPLES if SEARCH.answer_data(q)["listed"]],
                                                   guide.sheet_ids(gparts), front_facts(records)), encoding="utf-8")
    if os.environ.get("DEEPFIND_LIGHT") != "1":               # Kelp's frames and their timings (the prototype's files),
        for d in ("s", "clips"):                              # 15 MB: the tests build hundreds of sites without them
            shutil.copytree(HERE / "static" / "frontdoor" / "assets" / d, out / d)
    for f in (HERE / "static" / "root").iterdir():            # the icons, the share card and the manifest
        shutil.copyfile(f, out / f.name)

    # /404.html
    (out / "404.html").write_text(shell("Nothing at this address | DeepFind", "Nothing at this address.",
                                        '<h1 class="big">Nothing at this address</h1><p class="lede">DeepFind has no page here. '
                                        "A record's address is <code>/r/</code> and its ID.</p>" + lookup_form(),
                                        robots="noindex"), encoding="utf-8")

    # /bulk/: every issued record in one file
    (out / "bulk").mkdir()
    lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records).encode("utf-8")
    (out / "bulk" / "deepfind-records.jsonl").write_bytes(lines)
    digest = hashlib.sha256(lines).hexdigest()
    (out / "bulk" / "deepfind-records.jsonl.sha256").write_text(f"{digest}  deepfind-records.jsonl\n", encoding="utf-8")
    (out / "bulk" / "index.html").write_text(shell("Download everything | DeepFind",
                                                   f"Every issued DeepFind record in one JSON Lines file with its SHA-256: {n:,} records, "
                                                   "free and with no account.",
                                                   download_page(records, held, len(lines), digest), "/bulk",
                                                   canonical=render.SITE + "/bulk", css=BULK_CSS), encoding="utf-8")

    # /fields/<name>.txt: every record of one field, a line each (24 Dec 2026)
    (out / "fields").mkdir()
    for f, name in FIELDS.items():
        (out / "fields" / f"{f}.txt").write_text({"software-and-methods": methods_list, "alzheimers-papers": papers_list}.get(f, field_list)(records, name), encoding="utf-8")

    # /corrections and /withdrawn: how a record is corrected, and the withdrawn records (the design's, 10 Dec 2026)
    corrected = sorted(i for i, h in render.HISTORY.items() if len(h) > 1)
    gone = [(r["id"], r["summary"]) for r in records if r.get("status", "active") == "withdrawn"]
    (out / "corrections.html").write_text(shell(corrections.TITLE, corrections.DESC, corrections.body(corrected, len(corrected), gone),
                                                "/corrections", canonical=render.SITE + "/corrections", css=corrections.CSS),
                                          encoding="utf-8")
    (out / "withdrawn.html").write_text(shell(corrections.WD_TITLE, corrections.WD_DESC, corrections.withdrawn_body(gone),
                                              "/withdrawn", canonical=render.SITE + "/withdrawn", css=corrections.CSS),
                                        encoding="utf-8")
    # /privacy (release gate E2, 20 Dec 2026; privacy.py)
    (out / "privacy.html").write_text(shell(privacy.TITLE, privacy.DESC, privacy.body(), "/privacy",
                                            canonical=render.SITE + "/privacy", css=privacy.CSS), encoding="utf-8")
    # /film: the short film, with what happens in it in words (Web, 25 Dec 2026; film.py)
    (out / "film.html").write_text(shell(f"{film.NAME} | DeepFind, the library of failed attempts", film.DESC, film.body(), "/film",
                                         canonical=render.SITE + "/film", css=film.PAGE_CSS)
                                   .replace("</head>", film.og(render.SITE + "/film") + "\n</head>", 1), encoding="utf-8")
    if os.environ.get("DEEPFIND_LIGHT") != "1":
        shutil.copytree(HERE / "static" / "media", out / "media")
    else:                                                     # 31 MB: the tests build hundreds of sites with empty files
        (out / "media").mkdir()                               # in its place, so the addresses its pages give are served
        for rel in film.FILES:
            (out / rel).touch()
    # /where-to-publish: journals and other places that publish failed attempts, by field (request 47; publish.py)
    (out / "where-to-publish.html").write_text(shell(publish.TITLE, publish.DESC, publish.body(), "/where-to-publish",
                                                     canonical=render.SITE + "/where-to-publish", css=publish.CSS),
                                               encoding="utf-8")

    # the font and its licence; the format's JSON Schema at its own $id; the machine files (Day 10)
    shutil.copytree(HERE / "static" / "fonts", out / "fonts")
    schema = render.nrr.SCHEMA_PATH
    sid = json.loads(schema.read_text(encoding="utf-8"))["$id"]
    if not sid.startswith(render.SITE + "/schema/"):
        raise SystemExit(f"the format's schema $id {sid} is not under {render.SITE}/schema/")
    (out / sid[len(render.SITE) + 1:]).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(schema, out / sid[len(render.SITE) + 1:])
    machine_files(out, records, held, n, len(lines), digest)
    return {"records": n, "bulk_sha256": digest}


def guide_search_lead() -> str:
    return (f"Type what was tried, a condition, or both: for example \u201c{SEARCH_EXAMPLES[0]}\u201d or "
            f"\u201c{SEARCH_EXAMPLES[1]}\u201d. The search lists every attempt whose record names it, as the rules below "
            "say, and never answers yes or no. If a word is misspelled or cut short, it offers what you may have meant.")


def kinds_held(records: list) -> str:
    """which of the format's kinds the issued records are, for the guide's Kinds of failure (the design's part lists all
    seven; this says which the library holds so far, so that the list is not read as what it holds)"""
    have = collections.Counter(r["failure_type"] for r in records if r.get("status", "active") == "active")
    names = [render.FAILURE_TYPE[k].lower() for k in render.FAILURE_TYPE if have[k]]
    if len(names) == 1:
        return f"So far every record DeepFind has issued is of one kind: {names[0]}."
    return f"So far DeepFind has issued records of {len(names)} of the seven kinds: " + ", ".join(
        f"{render.FAILURE_TYPE[k].lower()} ({have[k]:,})" for k in render.FAILURE_TYPE if have[k]) + "."


def guide_sources(records: list, held: str) -> dict:
    """the site's own sentences, from where build.py writes them, for guide.parts() (check_site holds each to a page)"""
    site_line = re.split(r"(?<=\.)\s+(?=[A-Z])", render.SITE_LINE, maxsplit=1)[1]
    return {
        "home_lede": HOME_LEDE, "holds": f"So far it holds {held}.", "site_line": site_line, "coverage": COVERAGE,
        "holdings": holdings_blocks(records),
        "search_lead": guide_search_lead(),
        "verdicts": verdicts(records).replace("`", ""),
        "rules": dict(SEARCH.rules()), "id_line": id_line(EXAMPLE["id"]),
        "read_whole": "Read the whole record, not only its first line.",
        "library": f"Every record DeepFind has issued: {held}.", "library_line": LIBRARY_LINE, "stars": LIBRARY_STARS,
        "counts_line": COUNTS_LINE, "kinds_held": kinds_held(records),
        "known": next((x for k, x in holdings_blocks(records) if k == "p" and x.startswith("Reviews since")),
                      guide.sentence_with(verdicts(records), "known-problems.json").replace("`", "")),
        "licence": FOOTER_LICENCE, "cite_exactly": CITE_EXACTLY, "api_lede": API_LEDE, "programs": FOOTER_PROGRAMS,
    }


# What DeepFind's records are and are not (A-83: a model read the library as every attempt there is).
COVERAGE = ("These are the records DeepFind has issued so far, each after passing every check DeepFind had when it was "
            "issued, not every failed attempt there is: no record of something does not mean it was never tried.")
# Sentences the guide takes (guide.py): each is said on another page too, where check_site.py finds it word for word.
LIBRARY_GONE = "A record withdrawn since its issue is not listed here; each is listed, with its reason, under"
LIBRARY_LINE = "Each line is the record's first sentence; open it for the whole record, its source and how to cite it."
LIBRARY_STARS = ("The stars are the record's confidence tier, from 1 (one depositor, a person or an AI agent, reports it; "
                 "nobody else has checked) to 5 (an independent team found the same failure again): how far the record is "
                 "backed, not how well anything tested worked.")
COUNTS_LINE = ("Whether a record counts against its claim is about that one attempt alone, not a verdict on the claim; one "
               "failed attempt does not settle a question.")
FOOTER_LICENCE = ("Records are CC BY 4.0: reuse them freely, including for training AI models, and credit each by its ID and "
                  "link. Content taken from a source stays under that source's terms.")
CITE_EXACTLY = "Cite an ID exactly as it is; never shorten, renumber or invent one. IDs starting DF9 are drafts and are never issued."
API_LEDE = "Every DeepFind record has a permanent address, where it is a page for people, data for programs and plain text."
FOOTER_PROGRAMS = ("For programs: every record as data at /r/<ID>.json and as plain text at /r/<ID>.txt; every record at once "
                   "at /bulk; every address a program uses at /api and, for language models, at /llms.txt.")
FAILURE_ORDER = ("source", "curated", "model", "rules")
JUDGE_NAME = {"source": "the source itself", "curated": "a person at DeepFind",
              "model": "a model, named with its version, which can misread a stop reason",
              "rules": "DeepFind's rules, named with their version"}


def judge_line(records: list) -> str:
    """Who answers "does it count against the claim?", said from the records alone (A-83, L-page-25: the field after
    counts_against_claim is transferability; its judge is named by stop_reasons_by, the field before it). Markdown: the
    pages turn the backticks into <code>. check_site.py holds every word of it to the store."""
    stopped = [r for r in records if r.get("stop_reasons_by")]
    trials = [r for r in records if r["failure_type"] == "stopped_early"]
    # step 3 (20 Dec 2026): with records of another source the trial part is said of the trials, and the rest in a line
    rest = [r for r in records if r["failure_type"] != "stopped_early"]
    mixed = bool(trials) and len(stopped) == len(trials) and all(
        r["source"]["name"] == "Null Registry" or r["source"]["name"] in ("ClinicalTrials.gov", PAPERS) and r.get("extraction")
        for r in rest)
    if records and ((len(stopped) == len(records) and {r["failure_type"] for r in records} == {"stopped_early"}) or mixed):
        kinds = {r["stop_reasons_by"].split(":")[0] for r in stopped}
        who = (JUDGE_NAME[next(iter(kinds))] if len(kinds) == 1 else
               ", ".join(JUDGE_NAME[k] for k in FAILURE_ORDER if k in kinds))
        lead = ("In every record so far, each a trial stopped early, the answer" if not mixed else
                f"In every trial stopped early so far (the {len(trials):,} from ClinicalTrials.gov), the answer")
        so_far = "in every record so far" if not mixed else "in every such record so far"
        # 24 Dec 2026: trials that ran to a result have no stop reason; the model that wrote the record judged the answer
        ran = [r for r in rest if r["source"]["name"] == "ClinicalTrials.gov"]
        judges = " and ".join(sorted({render.model_name(r["extraction"]["model"]) for r in ran}))
        tail = ("" if not ran else
                f" The other {len(ran):,} trials ran to a result and have no `stop_reasons`: the AI model that wrote the "
                f"record ({judges}, named in `extraction`) judged the answer from that result, `yes` when the trial did not "
                "bear out its claim and `unclear` when the trial does not settle it (a pilot, or too small, say), and each "
                "passed the same check and blind read.")
        papers = [r for r in rest if r["source"]["name"] == PAPERS]
        tail += ("" if not papers else
                 f" The {len(papers):,} records of published studies have no `stop_reasons` either: the AI model that wrote each from "
                 "its paper's full text (named in `extraction`) judged the answer, `yes` when the study tested its claim and it did "
                 "not hold, and `unclear` when the paper calls its own result inconclusive, a null result rests on fewer than ten in "
                 "a group, or the results go both ways; each passed another model's check against the paper, and a sample of them a blind read.")
        tail += ("" if not any(r["source"]["name"] == "Null Registry" for r in rest) else
                " A Null Registry record counts against its claim because its signed entry records the approach as "
                "failed; it has no `stop_reasons`.")
        wrote = [r for r in stopped if r.get("extraction")]
        by_rule = len([r for r in stopped if r["counts_against_claim"] == "yes"]) - \
            len([r for r in wrote if r["counts_against_claim"] == "yes"])
        if wrote:                                       # 24 Dec 2026: the fifth issue, written by a model
            models = " and ".join(sorted({render.model_name(r["extraction"]["model"]) for r in wrote}))
            # 24 Dec 2026: NCT01739348 (EPOCH) is Terminated with no reason in its entry; its paper gives the reason
            none = len([r for r in wrote if "whyStopped" not in r["source"].get("original_labels", {})])
            silent = ("" if not none else f", but for {none:,} whose registry entry leaves that place empty: "
                      + ("its" if none == 1 else "their") + " `outcome` says where the reason comes from")
            return (f"{lead} is worked out from the record's `stop_reasons`. Who assigned those from the registry's stop "
                    f"reason is named in `stop_reasons_by`, the field just before `counts_against_claim`: {so_far}, {who}. "
                    f"In {len(wrote):,} of them that is the AI model that wrote the record ({models}, named in `extraction`); "
                    f"in the others it is a classifier, and for a `yes` ({by_rule:,}) DeepFind's fixed rules on the "
                    "registry's own words also had to agree with it. Before its ID was issued each such record passed "
                    "another model's check against the registry and a blind read. The trial registry's own words are kept in "
                    f"`source.original_labels.whyStopped`{silent}. The names in `stop_reasons` are the Open Targets classifier's "
                    "categories: `Negative` means the trial was stopped for lack of efficacy or futility, nothing more; `No "
                    "Context`, `Interim Analysis` and `Another Study` leave the answer unclear." + tail)
        return (f"{lead} is worked out from the record's "
                "`stop_reasons`. Who assigned those from the registry's stop reason is named in `stop_reasons_by`, the field "
                f"just before `counts_against_claim`: {so_far}, {who}. For {"a" if not mixed else "such a"} `yes`, DeepFind's fixed rules "
                "on the registry's own words also had to agree with that reading, and before its ID was issued each "
                + ("" if not mixed else "such ") + "record "
                "passed a model's check against the registry and a blind read; the record itself names only the "
                "classifier. " + ("The registry's" if not mixed else "The trial registry's") + " own words are kept in "
                "`source.original_labels.whyStopped`. The categories "
                "in `stop_reasons` are the classifier's: `Negative` means the trial was stopped for lack of efficacy or "
                "futility, nothing more." + tail)
    return ("For a study stopped early the answer is worked out from its `stop_reasons`. Who assigned those is named in "
            "`stop_reasons_by`, the field just before `counts_against_claim`; the format's spec says how every other kind of "
            "record is judged.")


def code(md: str) -> str:
    """A line of the machine files' Markdown as HTML: escaped, its `backticks` as <code>."""
    parts = esc(md).split("`")
    return "".join(f"<code>{x}</code>" if i % 2 else x for i, x in enumerate(parts))


def id_line(ex: str) -> str:
    """What an ID is, said on the example: its running number and its check digits (A-83: "running number" was never
    defined). The example is the store's first issued record."""
    n, cd = int(ex[2:12]), ex[12:]
    return (f"A DeepFind ID is DF and 12 digits: a running number of ten digits, then two check digits worked out from it "
            f"(ISO 7064 MOD 97-10). {ex}, the example used here, is an issued record: running number {n:,}, check digits "
            f"{cd}. The check digits catch every single wrong digit and every swap of two neighbouring digits. An ID that "
            "passes the check is only well formed: only the lookup says whether a record has it.")


# The store's snapshots, newest first, each as its release gives it (github.com/webspider999/deepfind-records/releases): the
# last day it holds and its records. check_site.py counts the records the ledger had issued by that day.
# 2 Jan 2027 (UTC): the page promised the first for 1 January and refused to build once the day had passed; no row promises a
# date any more, as the sentence above the list says when they are made. A DOI is added to a row once Zenodo's record is read.
SNAPSHOTS = [{"day": "31 December 2026", "as_of": "2026-12-31", "records": 569, "doi": None}]
STORE_RELEASES = "https://github.com/webspider999/deepfind-records/releases"


def snapshot_row(s: dict) -> str:
    files, tag = f"{STORE_RELEASES}/download/snapshot-{s['as_of']}", f"{STORE_RELEASES}/tag/snapshot-{s['as_of']}"
    name = f"deepfind-records-{s['as_of']}.jsonl"
    doi = f'<a href="https://doi.org/{s["doi"]}">DOI {s["doi"]}</a>' if s["doi"] else "<span>DOI not listed here yet</span>"
    return (f'<li><div class="sn"><b>{s["day"]}</b> <span>{s["records"]:,} records</span></div> '
            f'<div class="sl"><a href="{files}/{name}">Download</a> <a href="{files}/{name}.sha256">SHA-256</a> '
            f'<a href="{files}/manifest.json">What it holds</a> <a href="{tag}">Its own page</a> {doi}</div></li>')


def download_page(records: list, held: str, size: int, digest: str) -> str:
    """/bulk, "Download everything", in the design track's layout (request 56; claude/plain-pages/download_page.py, ported
    6 Dec 2026): the file and its facts in one card, the snapshot list as rows, each part a section. Every word is the
    approved page's. It says only
    what the build serves and the store has made: no DOI, no link and no list of changes until each exists."""
    n, ex, site = len(records), EXAMPLE["id"], render.SITE
    lic = collections.Counter(r["source"]["licence"] for r in records)
    lic_text = "; ".join(f"{k}, for {'all ' if len(lic) == 1 else ''}{v:,}" for k, v in lic.most_common())
    versions = {r["version"] for r in records}
    statuses = {r.get("status", "active") for r in records}
    now = ("Each record as it is now. Every record is still at its first version"
           + (", and none has been withdrawn." if statuses == {"active"} else
              "; a withdrawn record stays in, marked withdrawn in its <code>status</code> with the reason, so a copy made "
              "before it was withdrawn can be put right. Leave withdrawn records out before you count.")
           if versions == {1} else
           "Each record as it is now; an earlier version keeps its own address, <code>/r/&lt;ID&gt;/v&lt;N&gt;</code>.")
    snapshots = f'<ul class="snaps">{"".join(snapshot_row(x) for x in SNAPSHOTS)}</ul>'
    return (
        '<div class="dl">\n'
        '<h1 class="big">Download everything</h1>\n'
        '<p class="lede">Every issued DeepFind record in one file: free, with no account, for a study, a program or an AI model.</p>\n'
        '<div class="dlcard">\n'
        f'<p class="go"><a class="btn" href="/bulk/deepfind-records.jsonl" download>Download the file</a>'
        f'<span><code>deepfind-records.jsonl</code>, {size / 1e6:.1f} MB, {n:,} records</span></p>\n'
        '<dl class="facts">'
        f'<div><dt>What it holds</dt><dd>{esc(held)}: every record issued so far, {esc(number_range(records))}. '
        f'{code(verdicts(records))}</dd></div>'
        "<div><dt>Up to date</dt><dd>Built with the site from the record store, so it holds every record exactly as the site "
        "serves it now.</dd></div>"
        "<div><dt>Format</dt><dd>One record per line (JSON Lines), the same data as each record's own address, "
        f'<code>/r/&lt;ID&gt;.json</code>, on the <a href="{render.FORMAT_URL}">Negative Result Record</a> format 0.1, whose '
        "spec names every field.</dd></div>"
        f'<div><dt>SHA-256</dt><dd><code class="hash">{digest}</code><small><a href="/bulk/deepfind-records.jsonl.sha256">'
        "The same, as a file</a></small></dd></div></dl>\n"
        "</div>\n"
        f'<p class="aside">{esc(COVERAGE)}</p>\n\n'
        '<section id="snapshots"><h2>A snapshot to cite, every month</h2>\n'
        "<p>On the first of each month (UTC), if anything in the record store changed since the last snapshot, it makes a "
        "snapshot named by the last day of the month before: the file of every record issued by that day, each as it stood "
        "when the snapshot was cut, its SHA-256, and a list of what it holds "
        "(counts by source, kind of failure, confidence tier, whether each counts against its claim, status and version; the "
        "records with a known problem, by class; the run they came from and how its records were chosen; and its first and "
        "last ID). From the first snapshot on, Zenodo will keep "
        "the record store as it stood at each snapshot for good, with a DOI of its own, and <code>tools/snapshot.py</code> "
        "rebuilds the file from that archive byte for byte, so a paper, a dataset or a model's notes can say exactly which "
        "records were used.</p>\n"
        f"{snapshots}"
        "<p>Cite the snapshot you used by its own DOI, which always leads to exactly those records; until its DOI is listed here, "
        "by the address of its own page. Zenodo also gives all the "
        "snapshots one DOI that always leads to the newest: use that one only to point to DeepFind's records in general, never "
        "for what you used.</p></section>\n\n"
        '<section id="check"><h2>Check your copy</h2>\n'
        "<p>If your file's SHA-256 matches the one above, your copy is exactly DeepFind's. With the <code>.sha256</code> file "
        'in the same folder:</p><ul class="plain">'
        "<li>On a Mac: <code>shasum -a 256 -c deepfind-records.jsonl.sha256</code></li>"
        "<li>On Linux: <code>sha256sum -c deepfind-records.jsonl.sha256</code></li>"
        "<li>On Windows, in PowerShell: <code>Get-FileHash deepfind-records.jsonl</code>, then compare the hash it shows with "
        "the one above (capitals do not matter).</li></ul>"
        "<p>The first two print <code>OK</code> when they match.</p></section>\n\n"
        '<section id="read"><h2>Read it</h2>\n'
        "<p>Each line is one record. In Python:</p>"
        '<pre><code>import json\nwith open("deepfind-records.jsonl", encoding="utf-8") as f:\n'
        "    records = [json.loads(line) for line in f]</code></pre>"
        "<p>With pandas, <code>pd.read_json(\"deepfind-records.jsonl\", lines=True)</code>; with Hugging Face's datasets, "
        '<code>load_dataset("json", data_files="deepfind-records.jsonl")</code>.</p>'
        "<p>Read the whole record, not only its first line. <code>counts_against_claim</code> says whether the record counts "
        "against its claim (<code>yes</code>), does not (<code>no</code>) or cannot say (<code>unclear</code>). "
        f"{code(judge_line(records))} Whether a record counts against its claim is about that one attempt alone, not a verdict "
        "on the claim; one failed attempt does not settle a question.</p></section>\n\n"
        '<section id="credit"><h2>Use it, and credit it</h2>\n'
        '<p>Records are <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>: reuse them, including for '
        f"training AI models, and credit each by its ID and address, for example <code>DeepFind record {ex}, {site}/r/{ex}</code>. "
        "When you use many records, cite the snapshot you used as well.</p>"
        "<p>What a record takes from its source stays under the source's own terms, given in the record's "
        f"<code>source.licence</code>: in today's file, {esc(lic_text)}.</p></section>\n\n"
        '<section id="what"><h2>What is in it, and what is not</h2>\n'
        '<ul class="plain"><li>Issued records only. Drafts never enter the file.</li>'
        f"<li>{now}</li>"
        "<li>There is no single list of changes yet. Every record lists its own versions at <code>/r/&lt;ID&gt;/versions.json</code>, "
        "and the record store's ledger (<code>ledger/issued.jsonl</code> on GitHub) has a line for every record issued and "
        "every correction, with its date. To bring a copy up to date, download the file again and compare its SHA-256.</li></ul>"
        '<p>Every record is also its own file in the <a href="https://github.com/webspider999/deepfind-records">record store</a> '
        "on GitHub, with the ledger of every ID issued and the checks each record passed. Its AGENTS.md gives the terms in "
        "plain words.</p></section>\n"
        "</div>")


# /bulk's own styles: the design track's (claude/plain-pages/download_page.py), as written
BULK_CSS = """
.dl section{margin-top:2.2rem}
.dl h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .45rem}
.dl p{margin:.45rem 0 0}
.dl .lede{margin-bottom:0}
.dlcard{margin:1.4rem 0 0;padding:1rem 1.1rem 1.05rem;border:1px solid var(--line);border-left:4px solid var(--brand);border-radius:0 14px 14px 0;background:var(--soft)}
.dlcard .go{margin:0;display:flex;flex-wrap:wrap;align-items:center;gap:.45rem 1rem}
.dlcard .go a.btn{display:inline-block;background:var(--brand);color:#fff;text-decoration:none;font-weight:600;border-radius:999px;padding:.55rem 1.2rem;white-space:nowrap}
.dlcard .go a.btn:hover{background:#2a47b3}
.dlcard .go span{color:var(--muted);font-size:.93rem}
.facts{margin:.85rem 0 0;padding:0}
.facts div{display:grid;grid-template-columns:8.2rem minmax(0,1fr);gap:.1rem 1rem;padding:.5rem 0;border-top:1px solid var(--line)}
.facts dt{color:var(--muted);font-size:.9rem}
.facts dd{margin:0;font-size:.95rem}
.hash{display:block;font-size:.82rem;line-height:1.45;word-break:break-all}
.dl p.aside{margin-top:.8rem;font-size:.92rem;color:var(--muted)}
.snaps{list-style:none;margin:.8rem 0 0;padding:0;border-top:1px solid var(--line)}
.snaps li{padding:.7rem 0 .75rem;border-bottom:1px solid var(--line)}
.snaps .sn{display:flex;flex-wrap:wrap;align-items:baseline;gap:.2rem .8rem}
.snaps .sn b{font-weight:650}
.snaps .sn span{font-size:.92rem;color:var(--muted)}
.snaps .sl{margin:.3rem 0 0;display:flex;flex-wrap:wrap;gap:.2rem 1.1rem;font-size:.92rem}
.snaps li.due{border-bottom-style:dashed}
.snaps li.due .sl span{color:var(--muted)}
.snaps small{display:inline-block;font-size:.76rem;border:1px dashed var(--line);border-radius:999px;padding:0 .5rem;color:var(--muted)}
.dl pre{margin:.6rem 0 0;padding:.7rem .85rem;background:var(--soft);border:1px solid var(--line);border-radius:10px;font-size:.86rem;line-height:1.5;white-space:pre-wrap}
.dl pre code{white-space:pre-wrap;overflow-wrap:anywhere;font-size:1em}
.dl ul.plain{margin:.55rem 0 0;padding-left:1.15rem}
.dl ul.plain li{margin:.35rem 0}
@media (max-width:520px){.facts div{grid-template-columns:minmax(0,1fr)}}
@media (prefers-color-scheme:dark){.dlcard .go a.btn{background:#4a6ee0}}
"""


SITE_PAGES = ("/", "/r", "/names", "/guide", "/bulk", "/api", "/ai", "/lookup", "/where-to-publish", "/corrections", "/withdrawn", "/privacy", "/film")   # the site's own pages, first in the sitemap (check_site.py)


# Every answer the lookup gives, as its JSON calls it (api/lookup.py): what a program reads in "reason", with the HTTP status
# it comes with at /lookup and under /r/ (None: it cannot come there). check_site.py asks the function itself for every
# reason in every place and form and holds this list to what it answers, so the page cannot fall behind it.
REASONS = [
    ("not_an_id", 200, 404, "Not shaped like an ID at all: an ID is DF and 12 digits. Its id is null."),
    ("fails_check_digits", 200, 404, "The check digits fail: the ID was mistyped or made up."),
    ("draft_id", 200, 404, "An ID starting DF9 that passes the check digits: a draft's ID is never issued or cited; when the "
     "record drafted under it was reviewed and issued under an ID of its own, the message and issued_as name that ID."),
    ("never_issued", 200, 404, "Running number 0, which is never issued."),
    ("reserved_not_issued", 200, 404, "The ID of one of the format's two worked examples, which is never issued."),
    ("not_issued", 200, 404, "Well formed, but no record has this ID yet."),
    ("no_such_version", 404, 404, "The ID is issued (found is true), but the record has no such version."),
    ("not_served", None, 503, "The ID is issued (found is true), but its record did not load: DeepFind's fault, not the ID's."),
    ("two_ids", 400, 400, "The address carries two different IDs: ask for one at a time. Its id is null."),
    ("two_versions", 400, 400, "The address asks for two different versions: ask for one at a time. Its id is the ID "
     "asked about, and its found says whether that ID is issued."),
    ("unknown_form", 400, 400, "An ending DeepFind does not serve (.xml, .csv and the like): a record is a page, .json or .txt. "
     "Its found says whether the ID is issued."),
]


def statuses_md() -> str:
    """Every reason's HTTP status, said from REASONS (A-84: a sentence written by hand said every miss at /lookup is 200)."""
    same = [k for k, a, b, _ in REASONS if (a, b) == (200, 404)]
    rest = [(k, a, b) for k, a, b, _ in REASONS if (a, b) != (200, 404)]
    return ("At `/lookup` an answer about the ID itself (" + ", ".join(f"`{k}`" for k in same) + ") comes with HTTP 200, "
            "so read `reason`, not the status; at an address under `/r/` that holds no record the same answers come with "
            "HTTP 404. The others: " + "; ".join(f"`{k}`, {status_text(a, b)}" for k, a, b in rest) + ".")


ID_FIELD = ("`id` is the ID as read from what was asked, not proof a record has it (null for `not_an_id` and "
            "`two_ids`); `issued` is true whenever that ID is issued, whatever else was wrong with the request (an "
            "issued ID asked for plainly is sent to its record); `found` says the same, kept for programs that read it; "
            "for a draft that was reviewed and issued, `issued_as` gives the ID it was issued as. Only what is attached to "
            "the ID is read as part of the request: an ending or a version right after it on the same line (`/v2`, `@v2`, "
            "`.2`, ` version 2`, ` version two`, ` second version`, ` rev 2`, ` edition 2`, ` - v2`, ` [v2]`, "
            "` latest version`, ` previous version`, ` original version`), or a version parameter in the ID's own address: "
            "`v`, `version`, `versions`, `ver`, `rev` or `revision`, its value a number, `v2`, a word (`two`, `second`), "
            "`latest` or `previous`, in any case at `/lookup`; on a "
            "record's own file (`/r/<ID>.json?v=2`) only all lower case, all capitals or a capital first are read. A "
            "ClinicalTrials.gov number of an issued record is read as that record's ID; letters run on to an ID's twelve "
            "digits answer `unknown_form`")


def status_text(at_lookup: int | None, under_r: int | None) -> str:
    if at_lookup == under_r:
        return f"HTTP {at_lookup}"
    return ", ".join(f"HTTP {s} {w}" for s, w in ((at_lookup, "at /lookup"), (under_r, "under /r/")) if s)


# A-122 (Day 13: three AI models read the site cold): what programs read first defines the fields they misread
WITH_NOTES = ("The record with its notes: exactly the file the record store holds, with any known problem found since it "
              "was issued and what its answer may then be, what its claim and tier mean, its versions and how to cite it. While a record is listed with "
              "a known problem, robots.txt keeps crawlers, and the AI assistants that follow it, from its plain data and "
              "text, but not from this.")
CLAIM_LINE = ("A record's `claim` is the statement its attempt tested, not something DeepFind asserts: `yes` in "
              "`counts_against_claim` means the attempt counts against that statement.")
TIER_MEANS = ("`confidence_tier` says who stands behind a record and how far others have checked it, not how strong its "
              "evidence is or whether it is true.")
NOTE_FIRST = ("When answer_note is set, reviews since the record was issued say its answer is or may be other than the "
              "one it carries: read answer_note before counts_against_claim.")
VERSION_LINE = ("The full reference on each record's page names its version and gives that version's own address, "
                "`/r/<ID>/v<N>`, which keeps that version once a later one replaces it; the plain address, `/r/<ID>`, "
                "cites whatever version is current.")


def tier_line(records: list) -> str:
    """confidence_tier's scale, from render.TIERS (A122-4: the data says registry, the pages Tier 3 of 5)"""
    scale = ", ".join(f"`{c}` ({i} of 5: {m})" for i, (c, _, m) in enumerate(render.TIERS, start=1))
    # 21 Dec 2026: a withdrawn record is not counted as standing at a tier (DF000000043263 was counted as deposited)
    gone = sum(1 for r in records if r.get("status", "active") == "withdrawn")
    records = [r for r in records if r.get("status", "active") != "withdrawn"]
    held = sorted({r["confidence_tier"] for r in records}, key=[c for c, _, _ in render.TIERS].index)
    n = collections.Counter(r["confidence_tier"] for r in records)
    # step 3 (20 Dec 2026): "So far the records are `deposited`, `registry`." read as each record being both
    # 20 Dec 2026 (L-site-null-3): the Null Registry is a registry, yet its records are `deposited`: say why
    why = {"deposited": " (each one an entry by its own author, checked by nobody else)"} if any(
        r["source"]["name"] == "Null Registry" for r in records) else {}
    now = ("So far every record is `" + held[0] + "`." if len(held) == 1 else
           "So far " + " and ".join(f"{n[h]:,} are `{h}`{why.get(h, '')}" for h in held) + ".")
    if gone:
        now += (f" {gone:,} more {'was' if gone == 1 else 'were'} withdrawn, "
                f"{'with its reason' if gone == 1 else 'each with its reason'}, at /withdrawn.")
    return ("`confidence_tier` says who stands behind a record and how far others have checked it, not how strong its "
            f"evidence is or whether it is true: {scale}. {now}")


# A124-3: what each found_by in known-problems.json means, in plain words
FOUND_BY = {"scan, to be read": "found by a scan run over every record; no one has yet read this record to confirm it",
            "scan, exact": "found by a scan that matches the problem exactly",
            "read by the model check": "found by the model that checks each record against its registry entry",
            "read by a person or a blind read": "found by a person, or by a separate AI reviewer reading the record"}


REGISTRY_ARMS = ("The trial's arms as its registry entry lists them (label, type, what each arm got), from the store's "
                 "registry/clinicaltrials-gov.json: the registry's words, not part of the record, and not checked by "
                 "DeepFind beyond being read from the entry.")


def with_notes_doc(r: dict, known: list, versions: dict, beside: dict | None = None) -> dict:
    """/r/<ID>/with-notes.json (A122-2): the record as the store holds it, with what a reader needs beside it"""
    site = render.SITE
    unclear = [k for k in known if k.get("answer_if_confirmed")]
    verb = render.answer_verb(known) if unclear else None
    return {"id": r["id"], "about": WITH_NOTES.replace("The record with its notes: exactly", "This record: exactly"),
            # A125-1: what the record's fields mean, where a program reads the record
            "how_to_read": CLAIM_LINE + " " + TIER_MEANS + " " + NOTE_FIRST,
            "record": r,
            "known_problems": [{"says": k["says"], "answer_if_confirmed": k.get("answer_if_confirmed"),
                                "found_by": k.get("found_by"), "found_by_means": FOUND_BY.get(k.get("found_by"))}
                               for k in known],
            # A123-5: "is" or "may be" as the record's page says it, by the class's own words
            "answer_note": (f"Reviews since this record was issued say that its answer {verb} "
                            f"`{unclear[0]['answer_if_confirmed']}`, not the `{r['counts_against_claim']}` it carries; "
                            "known_problems gives each reason and who found it." if unclear else None),
            # A126-4: an empty list says what it does and does not mean
            "known_problems_note": (None if known else "No known problem is listed for this record; that is not proof it "
                                    "has none."),
            "current_version": r["version"], "versions": versions["versions"],
            "addresses": {"page": f"{site}/r/{r['id']}", "data": f"{site}/r/{r['id']}.json",
                          "text": f"{site}/r/{r['id']}.txt", "versions": f"{site}/r/{r['id']}/versions.json"},
            "credit": f"DeepFind record {r['id']}, {site}/r/{r['id']}",
            # A123-4: the version's own address, as the page's full reference gives it
            "cite_this_version": f"DeepFind record {r['id']}, version {r['version']}, {site}/r/{r['id']}/v{r['version']}",
            "known_problems_file": f"{site}/known-problems.json",
            # 20 Dec 2026 (release gate A2): blind-graded answers named arms the record does not list
            **({"registry_arms": beside["arms"], "registry_arms_about": REGISTRY_ARMS}
               if beside and beside.get("arms") else {})}


def machine_files(out: Path, records: list, held: str, n: int, size: int, digest: str) -> None:
    """robots.txt, sitemap.xml, llms.txt and the page for programs (/api): what crawlers, models and programs read first.
    Each says only what the build itself serves; check_site.py holds them to the built files and to the store."""
    ex = EXAMPLE["id"]
    site = render.SITE
    listed = sorted(i for i, k in render.KNOWN.items() if k)
    earlier = [(r["id"], n) for r in records for n in range(1, r["version"])]
    (out / "robots.txt").write_text(robots_txt(site, listed, earlier), encoding="utf-8")

    # sitemap: the site's pages, then every issued record's page that search engines may index, newest number last (a
    # record listed in known-problems.json stays out until it is clean); lastmod only where a record says it
    urls = [f"<url><loc>{site}{p}</loc></url>" for p in SITE_PAGES]
    for r in records:
        if r["id"] in listed:
            continue
        when = r["dates"].get("updated") or r["dates"]["added"]
        urls.append(f"<url><loc>{site}/r/{r['id']}</loc><lastmod>{when}</lastmod></url>")
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "\n".join(urls) + "\n</urlset>\n", encoding="utf-8")

    # llms.txt: the llmstxt.org layout (an H1, a blockquote, then sections of links), every link absolute
    llms = f"""# DeepFind

> DeepFind is the library of failed attempts. Each record reports one attempt: what was tried, what happened, and where the source records it, with a permanent ID, a page for people and the same record as data. So far it holds {held}.

Read the whole record, not only its first line. `counts_against_claim` says whether the record counts against its claim (`yes`), does not (`no`) or cannot say (`unclear`). {judge_line(records)} Whether a record counts against its claim is about that one attempt alone, not a verdict on the claim; one failed attempt does not settle a question. {CLAIM_LINE} {tier_line(records)}{' No person has checked the records written by an AI model against their sources; each names what did.' if any(r.get('extraction') for r in records) else ''}

{COVERAGE} {verdicts(records)}

{id_line(ex)} Cite an ID exactly as it is; never shorten, renumber or invent one. IDs starting DF9 are drafts and are never issued. {VERSION_LINE}

Records are CC BY 4.0: reuse them, including for training AI models, and credit each by its ID and address, for example "DeepFind record {ex}, {site}/r/{ex}". What a record takes from its source stays under the source's own terms, given in the record's `source.licence`.

{search_section_md(site)}{mcp_section_md()}
## A record

- [A record with its notes]({site}/r/{ex}/with-notes.json): `/r/<ID>/with-notes.json`. {WITH_NOTES}
- [A record as data]({site}/r/{ex}.json): `/r/<ID>.json`, the record on the Negative Result Record format 0.1, exactly as the record store holds it
- [A record as plain text]({site}/r/{ex}.txt): `/r/<ID>.txt`
- [Every version of a record]({site}/r/{ex}/versions.json): `/r/<ID>/versions.json`, each version's address and its own `/r/<ID>/v<N>` address to cite it by (`this_version`), content hash, date, who made it, and for a correction why and what changed; an earlier version keeps its own address, `/r/<ID>/v<N>` (`.json` for its data as issued, `.txt` for its text)
- [A record's page]({site}/r/{ex}): `/r/<ID>`, for people
- [The library]({site}/r): every issued record, its first line and its ID

## Checking an ID

- [Look up an ID]({site}/lookup?id={ex}.json): `/lookup?id=<ID>` sends an issued ID to its record (302); add `.json` or `.txt` to the ID to be sent to the record's data or text. An ID is found anywhere in what is asked, however it is written (in a sentence, a citation, Markdown or a pasted address, any case, spaces or dashes). Any other ID gets an answer saying what is wrong: a page; when it ends in `.json`, data with `id`, `issued`, `found`, `reason` and `message`, and `issued_as` for a reviewed draft; when it ends in `.txt`, the message as plain text followed by the lines `reason:`, `id:` and `issued:`, and `issued_as:` for a reviewed draft. {ID_FIELD}. {statuses_md()}
- [Every answer the lookup gives]({site}/api): the page for programs, with every `reason` and its HTTP status

## Download everything

- [Download everything]({site}/bulk): the page for the file: how to check your copy, read it and credit it
- [Every record, one per line]({site}/bulk/deepfind-records.jsonl): JSON Lines, the same data as each record's own address
- [Its SHA-256]({site}/bulk/deepfind-records.jsonl.sha256)
- [Every record naming Alzheimer's disease]({site}/fields/alzheimers-disease.txt): {FIELD_WHAT}
- [Every record on software, data analysis and machine learning]({site}/fields/software-and-methods.txt): {METHODS_WHAT}{papers_line(records, site)}
- [The sitemap]({site}/sitemap.xml): the pages DeepFind offers to search engines (robots.txt says whether crawlers may come in at all): the site's pages and each record's current page, except records listed in known-problems.json until they are clean; earlier versions are left out

## For people and for AI assistants

- [How DeepFind works]({site}/guide): the guide, for people: what DeepFind holds, how its search reads a question, and how to read, cite and reuse a record
- [Sabbatical, a short film]({site}/film): {film.DESC} The research in it is invented
- [Add DeepFind to your AI]({site}/ai): what an AI assistant or agent can read on DeepFind, and how to use what it finds

## The format and the record store

- [The Negative Result Record format]({render.FORMAT_URL}): the spec, the JSON Schema and the validator (CC0)
- [The JSON Schema]({site}/schema/negative-result-record/0.1.json): the schema every record validates against, at its own `$id`
- [The record store](https://github.com/webspider999/deepfind-records): every issued record, and the ledger of the checks each passed; its AGENTS.md gives the terms in plain words
"""
    (out / "llms.txt").write_text(llms, encoding="utf-8")

    # /api: the same, for a person writing a program, with every answer the lookup gives
    reasons = "".join(f"<div><dt><code>{esc(k)}</code></dt><dd>{esc(t)} <small>{esc(status_text(a, b))}</small></dd></div>"
                      for k, a, b, t in REASONS)
    body = ('<h1 class="big">For programs and AI models</h1>'
            '<p class="lede">Every DeepFind record has a permanent address, where it is a page for people, data for programs '
            "and plain text. No key or account is needed, and any web page may fetch them "
            "(<code>Access-Control-Allow-Origin: *</code>) at <code>https://deepfind.com</code> addresses, as every "
            "address here is written; <code>www.deepfind.com</code> only redirects there, and a browser does not follow "
            "that redirect for another site's page.</p>"
            "<h2>A record</h2><dl class=\"rows\">"
            f'<div><dt><code>/r/&lt;ID&gt;</code></dt><dd>The record\'s page, for people. <a href="/r/{ex}">Example</a></dd></div>'
            f'<div><dt><code>/r/&lt;ID&gt;/with-notes.json</code></dt><dd>{esc(WITH_NOTES)} '
            f'<a href="/r/{ex}/with-notes.json">Example</a></dd></div>'
            f'<div><dt><code>/r/&lt;ID&gt;.json</code></dt><dd>The record as data (<code>application/json</code>), on the '
            f'<a href="{render.FORMAT_URL}">Negative Result Record</a> format 0.1: exactly the file the record store holds. '
            f'<a href="/r/{ex}.json">Example</a></dd></div>'
            f'<div><dt><code>/r/&lt;ID&gt;.txt</code></dt><dd>The record as plain text. <a href="/r/{ex}.txt">Example</a></dd></div>'
            + ("<div><dt><code>/r/&lt;ID&gt;/v1</code></dt><dd>The record\'s first version, sent to the record itself: every "
               "record is still at its first version.</dd></div>" if {r["version"] for r in records} == {1} else
               "<div><dt><code>/r/&lt;ID&gt;/v&lt;N&gt;</code></dt><dd>An earlier version as it was issued: its page, its data "
               "(<code>.json</code>, byte for byte the file the record store keeps) and its text (<code>.txt</code>). "
               "The current version\'s number sends to the record itself.</dd></div>")
            + f'<div><dt><code>/r/&lt;ID&gt;/versions.json</code></dt><dd>Every version of the record, as data: each one\'s '
            f'address, its own address to cite it by (<code>this_version</code>), content hash, date, who made it, and for a correction why and what changed. '
            f'<a href="/r/{ex}/versions.json">Example</a></dd></div>'
            '<div><dt><code>/r</code></dt><dd>The library: every issued record, its first line and its ID.</dd></div></dl>'
            "<h2>Check an ID</h2>"
            f"<p>{esc(id_line(ex))}</p>"
            '<dl class="rows">'
            f'<div><dt><code>/lookup?id=&lt;ID&gt;</code></dt><dd>An issued ID is sent to its record (302). Add <code>.json</code> '
            f'or <code>.txt</code> to the ID to be sent to the record\'s data or text. <a href="/lookup?id={ex}.json">Example</a></dd></div>'
            "<div><dt>Any other ID</dt><dd>An answer saying what is wrong: a page, or, when the ID ends in <code>.json</code> or "
            "<code>.txt</code>, data or text. An ID is found anywhere in what is asked, however it is written (in a sentence, a "
            "citation, Markdown or a pasted address, any case, spaces or dashes); two different endings in two values give the "
            "page. The text answer ends with the lines <code>reason:</code>, <code>id:</code> and <code>issued:</code>, and "
            "<code>issued_as:</code> for a reviewed draft; the page carries the same as <code>data-</code> attributes. The "
            "lookup takes the parameter <code>id</code>; <code>as=json</code> or <code>as=txt</code>, to be sent to the "
            "record's data or text when the ID carries no ending; and, to ask for a version, any of the version parameters below; "
            "<code>missing=1</code> is the site's own, set when an address under <code>/r/</code> holds no record. The data "
            "holds <code>id</code>, <code>issued</code>, <code>found</code>, <code>reason</code> and <code>message</code>, and "
            f"<code>issued_as</code> for a reviewed draft. {code(ID_FIELD)}. {code(statuses_md())}</dd></div></dl>"
            f'<p class="hint">Every <code>reason</code>:</p><dl class="rows">{reasons}</dl>'
            "<h2>Download everything</h2><dl class=\"rows\">"
            '<div><dt><a href="/bulk"><code>/bulk</code></a></dt><dd>The page for the file: how to check your copy, read it and '
            "credit it.</dd></div>"
            '<div><dt><code>/bulk/deepfind-records.jsonl</code></dt><dd>Every issued record, one per line (JSON Lines, '
            f"<code>application/jsonl</code>), the same data as each record's own address: {n:,} records, {size / 1e6:.1f} MB.</dd></div>"
            f'<div><dt><a href="/fields/alzheimers-disease.txt"><code>/fields/alzheimers-disease.txt</code></a></dt><dd>{esc(FIELD_WHAT)}</dd></div>'
            f'<div><dt><a href="/fields/software-and-methods.txt"><code>/fields/software-and-methods.txt</code></a></dt><dd>{esc(METHODS_WHAT)}</dd></div>'
            f'<div><dt><code>/bulk/deepfind-records.jsonl.sha256</code></dt><dd>Its SHA-256: <code>{digest[:16]}…</code></dd></div>'
            '<div><dt><code>/sitemap.xml</code></dt><dd>The pages DeepFind offers to search engines (<code>/robots.txt</code> says whether crawlers may come in at all): the site\'s pages and each record\'s current page, except records listed in <code>/known-problems.json</code> until they are clean; earlier versions are left out.</dd></div>'
            '<div><dt><code>/llms.txt</code></dt><dd>This page in short, for language models.</dd></div>'
            '<div><dt><a href="/ai"><code>/ai</code></a></dt><dd>What an AI assistant or agent can read on DeepFind, and how '
            'to use what it finds.</dd></div>'
            '<div><dt><a href="/guide"><code>/guide</code></a></dt><dd>How DeepFind works, for people: what it holds, how its '
            'search reads a question, and how to read, cite and reuse a record.</dd></div>'
            '<div><dt><a href="/schema/negative-result-record/0.1.json"><code>/schema/negative-result-record/0.1.json</code></a></dt>'
            "<dd>The format's JSON Schema, served at its own <code>$id</code>.</dd></div></dl>"
            + search_section_html() + mcp_section_html() +
            "<h2>Using the records</h2>"
            f"<p>{esc(COVERAGE)} {code(verdicts(records))}</p>"
            "<p>Read the whole record, not only its first line. <code>counts_against_claim</code> says whether the record counts "
            "against its claim (<code>yes</code>), does not (<code>no</code>) or cannot say (<code>unclear</code>). "
            f"{code(judge_line(records))} Whether a record counts against its claim is about that one attempt alone, "
            f"not a verdict on the claim; one failed attempt does not settle a question. {code(CLAIM_LINE)} "
            f"{code(tier_line(records))}</p>"
            f"<p>Records are CC BY 4.0: reuse them, including for training AI models, and credit each by its ID and address, for "
            f"example <code>DeepFind record {ex}, {site}/r/{ex}</code> (each record's page also gives the full reference, "
            "under Cite this record). What a record takes from its source stays under the source's own "
            "terms, given in the record's <code>source.licence</code>. Cite an ID exactly as it is; never shorten, renumber or "
            f"invent one. IDs starting DF9 are drafts and are never issued. {code(VERSION_LINE)}</p>"
            '<p>Every issued record, and the ledger of the checks each passed, is in the '
            '<a href="https://github.com/webspider999/deepfind-records">record store</a>; its AGENTS.md gives the terms in plain '
            "words.</p>")
    (out / "api.html").write_text(shell("For programs and AI models | DeepFind",
                                        "Every address a program uses to read DeepFind's records, and every answer its ID lookup gives.",
                                        apilayout.layout(body), "/api", canonical=site + "/api", css=apilayout.CSS),
                                  encoding="utf-8")

    # /ai: what an AI assistant or agent can read today, and how to use it (D6): no server, no blanks
    llms_cc = next(s for s in re.split(r"(?<=\.)\s+(?=[A-Z])", llms) if s.startswith("Records are CC BY 4.0: reuse them,"))
    (out / "ai.html").write_text(shell("Add DeepFind to your AI | DeepFind",
                                       "What an AI assistant or agent that can open web addresses can read on DeepFind, and how to use what it finds.",
                                       aipage.body(ex, n, size / 1e6, llms_cc,
                                                   guide.sentence_with(verdicts(records), "known-problems.json").replace("`", ""),
                                                   COVERAGE, dict(SEARCH.rules())["ids"],
                                                   {"with_notes": WITH_NOTES, "field": FIELD_WHAT, "methods": METHODS_WHAT, "claim": CLAIM_LINE.replace("`", ""),
                                                    "tiers": tier_line(records).replace("`", ""),
                                                    "version": VERSION_LINE.replace("`", "")}),
                                       "/ai", canonical=site + "/ai", css=aipage.CSS), encoding="utf-8")


# What the search reads of a record (api/search.py, rules() "names"): the claim's tested part, as the mapper writes it, cut
# at DeepFind's three connectors; the registry's own intervention names that part holds; the registry's listed conditions.
# DeepFind's own notes are never read as the source's words (L-search-37, L-search-62).
CLAIM_PARTS = re.compile(r'^In the trial "((?:[^"]|"(?!, ))*)", (.*?),? (?:meets this trial\'s primary outcome|can be used '
                         r'safely as tested|shows a benefit)\b')
OUR_NOTES = re.compile(r"\s*\((?:and \d+ more (?:interventions?|treatments?)|each in arms of its own)\)")
CONNECTED = re.compile(r",? (" + "|".join(SEARCH.CONNECTORS) + r") ")
ENROL_NOTE = re.compile(r"\s*\(planned enrolment [^)]*\)")
LISTED = "Conditions listed in the registry: "


WRITTEN_VERB = (r"(?:improves?|slows?|delays?|reduces?|lowers?|raises?|lessens?|eases?|treats?|prevents?|keeps?|shortens?|lengthens?|"
                r"increases?|decreases?|preserves?|protects?|lowering|works?|leads?|gives?|is|are|does|relieves?|helps?|changes?|"
                r"maintains?|clears?|removes?|stabilis\w+|enhances?|cuts?)")
WRITTEN_ADDED = re.compile(r"^Adding .+? to (.+?) " + WRITTEN_VERB + r" |\b(?:added to|on top of) (.+?),? " + WRITTEN_VERB + r"\b")


WRITTEN_CONDITION = re.compile(r"(?i)alzheimer|dementia|cogniti|memory|agitat|psychosis|psychotic|depress|apath|sleep|delirium|"
                               r"disease|disorder|syndrome|impairment|schizo|carcinoma|cancer")


def written_parts(r: dict) -> dict:
    """the same of a record an AI model wrote (24 Dec 2026), whose claim is a plain sentence: what was tested is what the
    record lists as its drug or device; its conditions are its tags up to the first that names what was tested, the
    registry's own list; and what a treatment was added to is the claim's own words"""
    tested = [e["name"] for e in r.get("entities") or [] if e.get("type") in ("drug", "other", "method") and e.get("name")]
    named = " ".join(tested).casefold()
    conditions = []
    for t in r.get("tags") or []:
        if t.casefold() in named:
            break
        conditions.append(t)
    # a drug's code or the kind of approach before the tested name is no condition ("AZD0530", NCT02167256; "carer education")
    conditions = [t for t in conditions if len(conditions) < 2 or WRITTEN_CONDITION.search(t) and not t.endswith("clinic")] or conditions
    if not conditions or len(conditions) == len(r["tags"]):      # its tags name what was tested in other words (NCT01481558)
        conditions = [e["name"] for e in r.get("entities") or [] if e.get("type") == "condition" and e.get("name")]
        if tested and conditions:
            return _written(r, tested, conditions)
    if not tested or not conditions or len(conditions) == len(r["tags"]):
        raise SystemExit(f"{r['id']}: a written record whose tags do not give its conditions, then what was tested")
    return _written(r, tested, conditions)


def _names_in(name: str, text: str) -> bool:
    words = [w for w in re.findall(r"[a-z0-9-]{4,}", name.casefold()) if w not in ("training", "programme", "acid", "acids", "stimulation", "group", "sessions", "care")] \
        or re.findall(r"[a-z0-9-]+", name.casefold())
    return any(w in text for w in words)


def _written(r: dict, tested: list, conditions: list) -> dict:
    """what was tested, never the drug it was added to or a drug it was only compared with, though the record lists both
    (24 Dec 2026: "DHP1401 and donepezil added to donepezil", NCT03055741; the check drug donepezil in NCT00428090)"""
    claim = re.sub(r"\s*\([^()]*\)", "", r["claim"])
    m = WRITTEN_ADDED.search(claim)
    base = (m.group(1) or m.group(2)) if m else None
    whole = re.split(r"\b(?:more|better|faster|longer|further|less) than\b|\bcompared with\b|\bthan\b", r["claim"])[0].casefold()
    if base:
        whole = whole.replace(base.casefold(), " ")
    own = [n for n in tested if _names_in(n, whole)]
    tested = own or [n for n in tested if not base or not _names_in(n, base.casefold())] or tested
    along = [("added to", re.sub(r"^(?:an?|the) ", "", base))] if base else []
    either = len(tested) > 1 and (" or " in whole or " each " in whole) and not re.search(r"together|combin|given with", whole)
    phrase = (" or " if either else " and ").join(tested) + (f" added to {base}" if base else "")
    return {"phrase": phrase, "tested": tested, "along": along, "conditions": conditions,
            "read": SEARCH.conditions_read(conditions)}


def search_parts(r: dict) -> dict:
    """what the search reads of one record: tested names, (connector, name) pairs, conditions, and the claim's phrase"""
    if r.get("extraction") and r["origin"] == "import":
        return written_parts(r)
    m = CLAIM_PARTS.match(r["claim"])
    if not m:
        raise SystemExit(f"{r['id']}: a claim in a form the search does not know: {r['claim'][:90]!r}")
    shown = m.group(2).strip(" ,")                 # as the claim says it, DeepFind's notes kept (A-109-4)
    phrase = OUR_NOTES.sub("", shown).strip(" ,")
    bits = CONNECTED.split(phrase)
    tested_part = bits[0].strip(" ,")
    along = [(bits[i], bits[i + 1].strip(" ,")) for i in range(1, len(bits) - 1, 2)]
    ents = [e["name"] for e in r.get("entities") or [] if e.get("type") != "condition" and e.get("name")]
    tested = [e.strip(" ,;") for e in dict.fromkeys(ents) if e.casefold() in tested_part.casefold()] or [tested_part]
    on = r["tested_on"]["description"]
    if not on.startswith(LISTED):
        raise SystemExit(f"{r['id']}: tested_on does not list the registry's conditions: {on[:80]!r}")
    conditions = [c.strip() for c in ENROL_NOTE.sub("", on[len(LISTED):]).split("; ") if c.strip()]
    return {"phrase": shown, "tested": tested, "along": along, "conditions": conditions,
            "read": SEARCH.conditions_read(conditions)}


def front_facts(records: list) -> dict:
    """What the front door's lists sort and narrow by, as the prototype's sheet does (Show, Sorted by, the library's
    tiles; Web, 10 Dec 2026: "the prototype is the spec"): each issued record's kind of failure, tier, field, source and
    side, with the format's labels. The side is the record's own answer to "Does it count against the claim?", except
    where a known problem says a reading may change it (answer_if_confirmed): such a record is listed with the unclear
    ones and says why, as its page and the guide do ("is or may be unclear, not yes")."""
    recs = {}
    for r in records:
        if r.get("status", "active") != "active":
            continue
        side = r["counts_against_claim"] if r["counts_against_claim"] in ("yes", "no") else "unclear"
        flag = ""
        if any(k.get("answer_if_confirmed") for k in render.KNOWN.get(r["id"]) or []):
            side, flag = "unclear", "review"
        recs[r["id"]] = [r["failure_type"], r["confidence_tier"], r.get("field") or "", r["source"]["name"], side, flag]
    return {"kinds": dict(render.FAILURE_TYPE), "tiers": {c: [name, i] for c, (name, i) in TIER.items()},
            "withdrawn": sum(1 for r in records if r.get("status", "active") == "withdrawn"), "recs": recs}


FIELD_WHAT = ("Every record naming Alzheimer's disease, one line each, as plain text: its ID, what was tested, whether it "
              "counts against its claim and its first line. One read for an AI starting work in that field.")
# 27 Dec 2026: asked whether "keep trying models until one wins" is a documented problem, a chat never found DF000000043457:
# the words people use for a method are not its tags. The records that are not trials are few, so they are one list too
METHODS_WHAT = ("Every record on software, data analysis and machine learning, one line each, as plain text: its ID, its tags, "
                "whether it counts against its claim and its first line. One read for an AI asked about a method.")
PAPERS_WHAT = ("Every record written from a published study, one line each, as plain text: its ID, whether it counts against its "
               "claim and what happened. The search finds these by name, apart from the attempts it lists.")


def papers_line(records: list, site: str) -> str:
    return (f"\n- [Every record of a published study on Alzheimer's disease]({site}/fields/alzheimers-papers.txt): {PAPERS_WHAT}"
            if any(r["source"]["name"] == PAPERS for r in records) else "")


FIELDS = {"alzheimers-disease": "Alzheimer's disease",       # api/mcp.py's FIELDS names the same (tests/test_mcp.py)
          "software-and-methods": "software, data analysis and machine learning",
          "alzheimers-papers": "published studies on Alzheimer's disease"}
# what a tracer's name opens with when it is given to take a picture, not to treat
IMAGING = re.compile(r"^\[?(?:123|124)-?I\b|^\[?(?:18F|11C|99mTc|68Ga|89Zr|64Cu)\b")


def trial_title(r: dict) -> str:
    """a written trial record's title, as its source labels give it (one of 26 Dec 2026 gives none)"""
    x = r["source"]["original_labels"]
    return x.get("briefTitle") or x.get("officialTitle") or ""


def field_records(records: list) -> list:
    """the active trial records that name Alzheimer in a condition or in the trial's title: what the search gives for it"""
    out = []
    for r in records:
        if r.get("status", "active") != "active" or r["source"]["name"] != "ClinicalTrials.gov":
            continue
        p = search_parts(r)
        title = trial_title(r) if r.get("extraction") else CLAIM_PARTS.match(r["claim"]).group(1)
        if any(SEARCH.ALZ in SEARCH._norm(x) for x in [title, *p["conditions"]]):
            out.append((p["phrase"], r))
    return sorted(out, key=lambda x: (x[0].casefold(), x[1]["id"]))


def field_list(records: list, name: str) -> str:
    """/fields/<name>.txt: one read at the start of a research loop in place of many searches (24 Dec 2026, L-ar-2: an agent
    asks by drug type, which no registry files a trial under; it knows the drugs of a type when it sees their names)"""
    rows, sides = field_records(records), front_facts(records)["recs"]
    side = {i: sides[i][4] for _, r in rows for i in [r["id"]]}
    n = collections.Counter(side.values())
    parts = [f"{n[k]:,} {w}" for k, w in (("yes", "count against the claim they tested"), ("no", "do not count against it"),
                                          ("unclear", "are unclear")) if n[k]]
    said = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    head = [f"# DeepFind: every record naming {name}",
            f"{len(rows):,} records of trials from ClinicalTrials.gov that name it among their conditions or in their title: {said}. "
            "It is what DeepFind has issued so far, not every attempt ever made: a drug missing here may have been tried.",
            "Each line: ID | what was tested [the kind of drug, where the record says it, or that it is an imaging test] | does it count against the claim it "
            "tested | what happened. The claim may be about safety, not effect: a yes for a trial stopped for side effects is not a "
            "finding that the drug has no effect. A record is one attempt, as tested, not a verdict on a drug. Some trials enrolled people without the disease: each record says who. Open a record "
            "before relying on it: https://deepfind.com/r/<ID>, or deepfind_get_record. Records are CC BY 4.0: credit each by "
            "its ID and link.", ""]
    for phrase, r in rows:
        known = " (has a known problem: read the record)" if render.KNOWN.get(r["id"]) else ""
        kinds = (["imaging test, not a treatment"] if IMAGING.match(phrase) else []) + type_tags(r)
        head.append(f"{r['id']} | {phrase}{' [' + ', '.join(kinds) + ']' if kinds else ''} | {side[r['id']]}{known} | {r['summary']}")
    return "\n".join(head) + "\n"


def methods_list(records: list, name: str) -> str:
    """/fields/software-and-methods.txt: the active records that are not trials, by their tags"""
    rows = [r for r in records if r.get("status", "active") == "active" and r["source"]["name"] == "Null Registry"]
    sides = front_facts(records)["recs"]
    head = [f"# DeepFind: every record on {name}",
            f"{len(rows):,} records from the Null Registry, a public log of failed approaches: each is its author's own entry, checked by "
            "nobody else. It is what DeepFind has issued so far: a method or a trap missing here may be well known all the same.",
            "Each line: ID | tags | does it count against the claim it tested | what happened. The words you use for a method may "
            "not be its tags, so read every line. A record holds for the setup its author describes. Open a record before relying "
            "on it: https://deepfind.com/r/<ID>, or deepfind_get_record. Records are CC BY 4.0: credit each by its ID and link.", ""]
    for r in rows:
        known = " (has a known problem: read the record)" if render.KNOWN.get(r["id"]) else ""
        head.append(f"{r['id']} | {', '.join(t.replace('-', ' ') for t in r['tags'])} | {sides[r['id']][4]}{known} | {r['summary']}")
    return "\n".join(head) + "\n"


def papers_list(records: list, name: str) -> str:
    """/fields/alzheimers-papers.txt: the published studies, apart from the trials, whose list an agent reads whole"""
    rows = [r for r in records if r.get("status", "active") == "active" and r["source"]["name"] == PAPERS]
    sides = front_facts(records)["recs"]
    head = [f"# DeepFind: {name}",
            f"{len(rows):,} records of studies published in open-access papers, each written by an AI model from the paper's full text. "
            "It is what DeepFind has issued so far, not every such study.",
            "Each line: ID | does it count against the claim it tested | what happened. A record is one study, as done: many are in "
            "mice or cells and say nothing of people. yes: the study tested its claim and it did not hold, or what was tested did harm; the "
            "claim itself is in the record. unclear: the study does not settle it, so it is no evidence that what was tried does not "
            "work. No person has checked these records against their papers. Open a record before relying on it: https://deepfind.com/r/<ID>, or "
            "deepfind_get_record. Records are CC BY 4.0: credit each by its ID and link.", ""]
    for r in sorted(rows, key=lambda r: ((r.get("tags") or [""])[0].casefold(), r["id"])):
        known = " (has a known problem: read the record)" if render.KNOWN.get(r["id"]) else ""
        head.append(f"{r['id']} | {sides[r['id']][4]}{known} | {r['summary']}")
    return "\n".join(head) + "\n"


def search_index(records: list) -> tuple[list, dict]:
    """NAMES and ATTEMPTS for api/search.py: every name the search reads, merged where only capitals or signs the search
    ignores differ, shown as most records write it; and every attempt's row as the library shows it, with what it tested
    and studied as written"""
    groups = collections.defaultdict(lambda: collections.defaultdict(set))
    attempts = {}
    for r in records:
        if r.get("status", "active") != "active":
            continue
        if r["source"]["name"] != "ClinicalTrials.gov":
            # 20 Dec 2026 (L-site-null-1): the search reads trial claims and registry conditions only; a record of another
            # source (the Null Registry's "It is possible to …") is listed in the library by field and source and has its
            # page, and is read by name in the search rebuild (step 5)
            continue
        p = search_parts(r)
        for kind, nm in ([("tested", t) for t in p["tested"]] + p["along"] + [("condition", c) for c in p["read"]]):
            groups[(kind, SEARCH.key(nm))][nm].add(r["id"])
        meta = (f'<p class="meta"><span>Tested: {esc(p["phrase"])}</span>'
                f'<span>Conditions in its registry entry: {esc("; ".join(p["conditions"]))}</span></p>')
        attempts[r["id"]] = {"summary": r["summary"], "tested": p["phrase"], "conditions": p["conditions"],
                             "known": bool(render.KNOWN.get(r["id"])),
                             "row": row(r).replace("</li>", meta + "</li>")}
    names = []
    for (kind, k), written in sorted(groups.items(), key=lambda x: (x[0][0], x[0][1])):
        show = sorted(written, key=lambda w: (-len(written[w]), w))[0]
        forms = list(dict.fromkeys(f for w in sorted(written) for f in SEARCH.forms(w)))
        ids = sorted({i for v in written.values() for i in v})
        names.append({"name": show, "kind": kind, "written": sorted(written), "forms": [list(f) for f in forms], "ids": ids})
    names.sort(key=lambda n: (n["name"].casefold(), n["kind"]))
    return names, attempts


def type_tags(r: dict) -> list:
    """a written record's own tags that say what kind of drug it tested ("anti-tau monoclonal antibody"); they passed the
    gate with the record. A registry's keywords are not read as a kind"""
    if not r.get("extraction") or r["source"]["name"] != "ClinicalTrials.gov":
        return []
    p = search_parts(r)
    have = {x.casefold() for x in [*p["conditions"], *p["tested"], *(a for _, a in p["along"])]}
    return [t for t in r.get("tags") or [] if t.casefold() not in have and SEARCH.is_type(t)
            and not t.casefold().startswith("add-on")]        # "add-on to cholinesterase inhibitor" says how it was given


def reader_index(records: list, other: dict) -> list:
    """READER for api/search.py (release gate of 21 Dec 2026, B1 to B4): every issued record, of every source, with
    the names the connector's reader matches a question against, each by what it is:
      treat   what a trial tested or was given with (as the search reads it), the registry's other names for those
              interventions and its MeSH headings for them (registry/clinicaltrials-gov.json in the store: Nexavar)
      cond    the conditions its registry entry lists, and the trial's title, read only for condition names
      tags    a record of another source (the Null Registry): its tags, the record's own words for its approach
    L-search-41: an attempt counts only by what it tested or studied, never by its prose; a title is read for a
    condition, never for a treatment."""
    rows, sides = [], front_facts(records)["recs"]
    for r in records:
        if r.get("status", "active") != "active":
            continue
        src = r["source"]["name"]
        if src == "ClinicalTrials.gov":
            p = search_parts(r)
            o = other.get(r["id"]) or {}
            # each name with what it is: the treatment tested, one given beside it (and how), or a name the registry
            # gives one of the trial's interventions that is neither (a comparator or background drug): 20 Dec 2026,
            # "metformin" must not list TAK-559 with metformin as a metformin attempt (the LANCET lesson, L-ctgov)
            treat = [[t, "tested"] for t in p["tested"]] + [[nm, kind] for kind, nm in p["along"]]
            def kind_of(name):
                n = name.casefold()
                for t, k in treat:
                    if n in t.casefold() or t.casefold() in n:
                        return k
                return "registry"
            treat += [[alias, kind_of(iv["intervention"])] for iv in o.get("interventions", []) for alias in iv["other_names"]]
            treat += [[m["term"], kind_of(m["term"])] for m in o.get("intervention_mesh", [])]
            title = (trial_title(r) if r.get("extraction") else
                     CLAIM_PARTS.match(r["claim"]).group(1))
            rows.append({"id": r["id"], "source": src, "treat": [list(x) for x in dict.fromkeys(map(tuple, treat))],
                         "cond": p["conditions"], "title": title, "tags": [],
                         "tested": p["phrase"], "conditions": p["conditions"], "summary": r["summary"],
                         "side": sides[r["id"]][4], "types": type_tags(r)})
        else:
            tags = [t.replace("-", " ") for t in r.get("tags") or []]
            if src == PAPERS:            # what the record names as tested or studied, each once; never a word of its prose
                have = {SEARCH.key(t) for t in tags}
                tags += [e["name"] for e in r.get("entities") or [] if SEARCH.key(e["name"]) not in have and not have.add(SEARCH.key(e["name"]))]
                # a longer name that holds the disease ("prodromal Alzheimer's disease") was read in place of it, and took nine
                # of eleven trials from an answer: the disease is read by its own name, and the word before it as one of its own
                full = [t for t in tags if SEARCH.ALZ in SEARCH._norm(t)]
                stage = [m[1] for t in full for m in [re.match(r"(?i)([a-z][a-z-]{3,}(?: onset)?) alzheimer", t)] if m and SEARCH._norm(m[1])[-1] not in ("dementia", "disease")]
                tags = list(dict.fromkeys([t for t in tags if t not in full] + ["Alzheimer's disease"] + stage))
            known = {SEARCH.key(x) for d in drug_names() for x in [d["name"], *d["same"], *d["brands"]]} if src == PAPERS else set()
            typed = {SEARCH.key(e["name"]) for e in r.get("entities") or [] if e["type"] == "drug"}
            drugs = [[t, "named"] for t in tags if SEARCH.key(t) in known | typed] if src == PAPERS else []
            rows.append({"id": r["id"], "source": src, "treat": drugs, "cond": [], "title": "", "tags": tags,
                         "tested": "a published study" if src == PAPERS else "an approach its author logged as failed", "conditions": tags, "summary": r["summary"],
                         "row": row(r), "side": sides[r["id"]][4], "types": []})
    return rows


def other_names(store: Path) -> dict:
    """registry/clinicaltrials-gov.json in the store (deepfind-pipeline ctgov/names.py), or nothing"""
    f = store / "registry" / "clinicaltrials-gov.json"
    return json.loads(f.read_text(encoding="utf-8"))["records"] if f.exists() else {}


def drug_names() -> list:
    """static/drug-names.json: the names of one drug, for api/search.py (28 Dec 2026, L-search-82)"""
    return [{k: d[k] for k in ("name", "same", "brands", "kinds")}
            for d in json.loads((HERE / "static" / "drug-names.json").read_text(encoding="utf-8"))["drugs"]]


SEARCH_START = "# --- look and index: written by build.py --function from render.py, build.py and the store; check_site.py checks it ---"
SEARCH_END = "# --- end of look and index ---"


def _cuts(w: str, n: int) -> set:
    """a word and what is left of it with up to n letters taken out: two words n slips apart share one"""
    out = last = {w}
    for _ in range(n):
        last = {x[:i] + x[i + 1:] for x in last for i in range(len(x))}
        out = out | last
    return out


_OTHER = {}


def other_words(names: list) -> list:
    """the real words of medicine (static/other-words.txt, tools/other_words.py) that are no word of DeepFind's names and
    are spelled within two letters of one: never read as a misspelling of it (23 Dec 2026: hypotension, hypertension)"""
    have = frozenset(t for n in names for w in n["written"] for t, _ in SEARCH.tokens(w))
    if have in _OTHER:
        return _OTHER[have]
    by_cut, starts = collections.defaultdict(set), collections.defaultdict(set)
    for v in have:
        for c in _cuts(v, 2):
            by_cut[c].add(v)
        for i in range(1, 6):
            starts[v[:i]].add(v)
    out = []
    for w in (HERE / "static" / "other-words.txt").read_text(encoding="utf-8").split():
        if w in have or w in SEARCH.QUESTION_WORDS:
            continue
        limit = 1 if len(w) < 7 else 2
        near = {v for c in _cuts(w, limit) for v in by_cut.get(c, ()) if SEARCH._osa(w, v, limit) <= limit}
        if len(w) < 6:
            near |= starts.get(w, set())                    # "SLE" is not the start of "sleep"
        # a plural is the same word (alzheimers, nerves)
        if near and not any(SEARCH._one(w) == SEARCH._one(v) for v in near):
            out.append(w)
    _OTHER[have] = out
    return out


def search_block(store: Path) -> str:
    render.KNOWN = known_by_record(store)
    recs = [r for _, r in load_records(store)]
    names, attempts = search_index(recs)
    reader = reader_index(recs, other_names(store))
    return "\n".join([SEARCH_START,
                      f"CSS = {json.dumps(render.CSS + chr(10) + EXTRA_CSS)}",
                      f"ICONS = {json.dumps(render.ICONS)}",
                      f"BAR = {json.dumps(sitenav.bar(render.LOGO, sitenav.HOME_BACK, box=False))}",
                      f"BAR_ANSWER = {json.dumps(sitenav.bar(render.LOGO, sitenav.SEARCH_BACK, box=False))}",
                      f"MENU = {json.dumps(sitenav.menu('/search'))}",
                      f"FNAV = {json.dumps(sitenav.footer_nav())}",
                      f"FOOTER = {json.dumps(FOOTER)}",
                      f"CRAWLERS_OPEN = {crawlers_open()!r}",
                      f"ATTEMPTS = {dict(sorted(attempts.items()))!r}",
                      f"NAMES = {json.dumps(names, ensure_ascii=False)}",
                      f"READER = {json.dumps(reader, ensure_ascii=False)}",
                      f"OTHER_WORDS = {json.dumps(other_words(names))}",
                      f"DRUGS = {json.dumps(drug_names(), ensure_ascii=False)}",
                      SEARCH_END])


KIND_HEAD = {"tested": "What an attempt tested", "compared with": "What the tested treatment was compared with",
             "added to": "What the tested treatment was added to", "given with": "What the tested treatment was given with",
             "with or without": "What the tested treatment was given with or without", "condition": "Conditions studied"}


def names_files(out: Path, names: list) -> None:
    """/names, /names.json and /names.txt: every name the search reads, by kind, each a link to its answer (rules(), "index")"""
    data = [{"name": n["name"], "kind": SEARCH.KIND_WORDS[n["kind"]], "written": n["written"], "attempts": n["ids"],
             "search": f"{render.SITE}/search?q={quote(n['name'])}",
             "data": f"{render.SITE}/search.json?q={quote(n['name'])}"} for n in names]
    (out / "names.json").write_text(json.dumps({"names": data, "rules": [x for _, x in SEARCH.rules()],
                                                "other_words": other_words(names)},
                                               ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = [f"{SEARCH.KIND_WORDS[n['kind']]}\t{n['name']}\t{' '.join(n['ids'])}" for n in names]
    (out / "names.txt").write_text("kind\tname\tattempts\n" + "\n".join(lines) + "\n", encoding="utf-8")
    secs = []
    for kind, head in KIND_HEAD.items():
        items = [n for n in names if n["kind"] == kind]
        if not items:
            continue
        secs.append(f"<h2>{esc(head)} ({len(items):,})</h2><ul class=\"plain\">" + "".join(
            f'<li><a href="/search?q={esc(quote(n["name"]))}">{esc(n["name"])}</a> '
            f'<span class="meta">{len(n["ids"]):,} attempt{"" if len(n["ids"]) == 1 else "s"}</span></li>' for n in items)
                    + "</ul>")
    body = ('<h1 class="big">Every name the search reads</h1>'
            f'<p class="lede">{len(names):,} names, as DeepFind\'s records write them. Each opens its attempts. '
            'As data: <a href="/names.json">/names.json</a> and <a href="/names.txt">/names.txt</a>.</p>' + "".join(secs))
    (out / "names.html").write_text(shell("Every name the search reads | DeepFind",
                                          f"Every name DeepFind's search reads: {len(names):,} names of what attempts tested, "
                                          "of the other treatments their claims name beside it, and of the conditions they studied.",
                                          body, "/names",
                                          canonical=render.SITE + "/names"), encoding="utf-8")


# every example's attempts carry no known problem: an example is a claim about the records it lands on (A-118: the pair
# "sorafenib in patients with hepatocellular carcinoma" listed DF000000010671, a known fixed-dose backbone; L-release-29)
SEARCH_EXAMPLES = ("has ancrod been tried", "ancrod in patients with stroke", "knee osteoarthritis", "HCC after sorafenib")


def search_examples() -> list[tuple[str, str]]:
    """(question, the search's own answer to it): run, never written by hand (Web, 7 Dec 2026, 21:18)"""
    out = []
    for q in SEARCH_EXAMPLES:
        d = SEARCH.answer_data(q)
        out.append((q, " ".join(d["headlines"]) if d["listed"] else "No attempt is listed. " + d["why_none"]))
    return out


def search_section_md(site: str) -> str:
    """llms.txt's part on the search: the rules and examples before the sections (under a section only links)"""
    rules = "\n".join(f"- {x}" for _, x in SEARCH.rules())
    ex = "\n".join(f"- `{q}`: {a}" for q, a in search_examples())
    return (f"How DeepFind's search reads a question:\n\n{rules}\n\nWhat it answers, run on this build:\n\n{ex}\n\n"
            f"## Search\n\n- [Search as data]({site}/search.json?q=Sorafenib): `/search.json?q=<question>`, the same answer "
            "as the page `/search?q=<question>`\n"
            f"- [Every name the search reads]({site}/names.json): `/names.json` (and `/names.txt`, the same list in short); "
            "send a name exactly as written there. To find the names that hold a word, ask `/search.json?q=<word>`: its "
            "`names_with_these_words` lists them, and `under_other_names` counts their attempts\n")


def mcp_section_md() -> str:
    """llms.txt's part on the connector (api/mcp.py, Day 19): aipage.MCP's sentences as they are"""
    return "\n## Connector (MCP)\n\n- [MCP server](https://deepfind.com/mcp): " + " ".join(aipage.MCP) + "\n"


def mcp_section_html() -> str:
    return ('<h2>Connector (MCP)</h2><dl class="rows"><div><dt><code>/mcp</code></dt><dd>'
            + " ".join(esc(x) for x in aipage.MCP) + "</dd></div></dl>")


def search_section_html() -> str:
    return ("<h2>Search</h2><dl class=\"rows\">"
            '<div><dt><code>/search.json?q=&lt;question&gt;</code></dt><dd>The search\'s answer as data: the names it read, '
            'the words it did not read, the attempts listed with what each tested, the conditions in its registry entry and '
            'whether it has a known problem, the attempts under other names that hold every word typed, the pairs of '
            'names it offers when it lists nothing, the other names that hold the words typed, and the rules. '
            '<code>/search?q=&lt;question&gt;</code> is the same as a page. <a href="/search.json?q=Sorafenib">Example</a></dd></div>'
            '<div><dt><code>/names.json</code></dt><dd>Every name the search reads, with its kind and the IDs of its attempts '
            '(also <code>/names.txt</code>, the same list in short, and <a href="/names">/names</a> for people). Send a name '
            'exactly as written there. To find the names that hold a word, ask <code>/search.json?q=&lt;word&gt;</code>: its '
            '<code>names_with_these_words</code> lists them, and <code>under_other_names</code> counts their attempts.'
            "</dd></div></dl><p>How DeepFind's search reads a question:</p><ul class=\"plain\">"
            + "".join(f"<li>{esc(x)}</li>" for _, x in SEARCH.rules()) + "</ul><p>What it answers, run on this build:</p>"
            '<ul class="plain">' + "".join(f"<li><code>{esc(q)}</code>: {esc(a)}</li>" for q, a in search_examples()) + "</ul>")


FUNCTION_START = "# --- look: written by build.py --function from render.py, build.py and the store; check_site.py checks it ---"
FUNCTION_END = "# --- end of look ---"


def issued_ranges(store: Path) -> list[tuple[int, int]]:
    """The store's issued running numbers (its ledger) as closed ranges: [(3, 242)] for the first issue."""
    nums = sorted({json.loads(x)["number"] for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines()
                   if x.strip()})
    out = []
    for k in nums:
        if out and k == out[-1][1] + 1:
            out[-1] = (out[-1][0], k)
        else:
            out.append((k, k))
    return out


def function_block(store: Path) -> str:
    EXAMPLE["id"] = first_issued(store)
    return "\n".join([FUNCTION_START,
                      f"CSS = {json.dumps(render.CSS + chr(10) + EXTRA_CSS)}",
                      f"LOGO = {json.dumps(render.LOGO)}",
                      f"ICONS = {json.dumps(render.ICONS)}",
                      f"BAR = {json.dumps(sitenav.bar(render.LOGO))}",
                      f"MENU = {json.dumps(sitenav.menu('/lookup'))}",
                      f"FNAV = {json.dumps(sitenav.footer_nav())}",
                      f"FOOTER = {json.dumps(FOOTER)}",
                      f"FORM = {json.dumps(lookup_form())}",
                      f"ISSUED = {issued_ranges(store)!r}",
                      f"EXAMPLE_ID = {EXAMPLE['id']!r}",
                      f"DRAFTS = {drafts_issued(store)!r}",
                      f"SOURCE_IDS = {source_ids(store)!r}",
                      f"VERSIONS = {current_versions(store)!r}",
                      f"CRAWLERS_OPEN = {crawlers_open()!r}",
                      FUNCTION_END])


def source_ids(store: Path) -> dict:
    """the source's own ID (a ClinicalTrials.gov number) -> the issued record of it (A-91: an NCT number got not_an_id though
    the site holds the mapping); one attempt, one record"""
    out = {}
    for f in sorted((store / "records").rglob("DF*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        if re.fullmatch(r"NCT[0-9]{8}", r["source"]["record_id"]):
            out[r["source"]["record_id"]] = r["id"]
    return dict(sorted(out.items()))


def current_versions(store: Path) -> dict:
    """ID -> its current version, for records past version 1 (round 5): the lookup sends an earlier version to its address"""
    out = {}
    for f in sorted((store / "records").rglob("DF*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        if r["version"] > 1:
            out[r["id"]] = r["version"]
    return out


def drafts_issued(store: Path) -> dict:
    """draft ID -> the ID it was issued as, from the ledger (A-86: the draft answer pointed to the ledger without naming it)."""
    out = {}
    for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines():
        if x.strip():
            e = json.loads(x)
            out.setdefault(e["draft_id"], e["id"])
    return dict(sorted(out.items()))


def write_function(store: Path) -> None:
    """The lookup function carries the pages' look and the issued numbers in itself (no imports: Vercel loads it alone)."""
    p = HERE / "api" / "lookup.py"
    s = p.read_text(encoding="utf-8")
    a, b = s.index(FUNCTION_START.split(":")[0]), s.index(FUNCTION_END) + len(FUNCTION_END)
    p.write_text(s[:a] + function_block(store) + s[b:], encoding="utf-8")
    p = HERE / "api" / "search.py"
    s = p.read_text(encoding="utf-8")
    a, b = s.index(SEARCH_START.split(":")[0]), s.index(SEARCH_END) + len(SEARCH_END)
    p.write_text(s[:a] + search_block(store) + s[b:], encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records")
    ap.add_argument("--out", default="public")
    ap.add_argument("--function", action="store_true")
    a = ap.parse_args()
    if a.function:
        write_function(Path(a.records))
        return 0
    info = build(Path(a.records), Path(a.out))
    print(f"{info['records']} records built; bulk sha256 {info['bulk_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
