#!/usr/bin/env python3
"""Checks a built site against the record store before it can go live (build.sh runs it after build.py; any error fails the
build, so Vercel keeps serving the last good version).

  python3 check_site.py --records <checkout of deepfind-records> --out public

Checks, for every issued record: its page, data and text exist; the data is the store's file byte for byte; the page's
canonical address, title and first line are the record's own. For the site: no draft ID (DF9...) anywhere; the library lists
every record exactly once and nothing else; the bulk file holds every record and matches its SHA-256; every link inside the
site leads to a page that exists (or to /lookup, answered by api/lookup.py); every count on a page is the store's count; no
page names a kind of record the store does not hold; the lookup function's issued numbers are exactly the store's; every
page and vercel.json leave the old portal's addresses unnamed, and no redirect takes an address this site keeps. The machine
files (Day 10): the sitemap lists exactly the site's pages and every issued record's page; robots.txt names the sitemap;
llms.txt keeps the llmstxt.org layout and every link in it leads somewhere; the page for programs lists every answer the
lookup gives; and what these files say about the library holds of the store, as for every page.
"""
from __future__ import annotations

import argparse
from urllib.parse import quote
import collections
import functools
import hashlib
import html
import json
import os
import ast
import importlib.util
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

SITE = "https://deepfind.com"
# The old research portal (Research Radar, tools, guides) left deepfind.com on 3 Dec 2026. On 4 Dec it was taken off
# deepfind.com in every form (Web: "keep the old deepfind on github but fully remove it from deepfind.com"): it lives on
# GitHub only, at webworksa1.github.io/deepfind-com, reached only by its address. This site never names, links or redirects
# to it, at that address or at radar.deepfind.com, where it stood for a day.
PORTAL_HOSTS = ("radar.deepfind.com", "webworksa1.github.io/deepfind-com")
DRAFT = re.compile(r"\bDF9\d{11}\b")
# The format's tiers, 1 to 5 (SPEC.md, "Confidence tier"); kept here, apart from render.py, so a changed mapping is caught
TIER_NUMBER = {"deposited": 1, "co_signed": 2, "registry": 3, "published": 4, "reproduced": 5}
# What each record page shows, from its data, kept here apart from render.py for the same reason (lesson audit, 5 Dec 2026,
# A-89: a page could show "No" for a record that counts against its claim, drop the basis of "Registered in advance", drop
# "not a verdict on the claim" from its footer or the kind of failure from its title, and no check saw it)
SHOWN_KIND = {"null_result": "No effect found", "opposite_result": "Had the opposite effect or did harm",
              "failed_replication": "Did not replicate", "failed_reproduction": "Did not reproduce",
              "stopped_early": "Stopped early", "method_dead_end": "Method dead end", "abandoned": "Dropped before a real test"}
SHOWN_COUNTS = {"yes": "Yes", "no": "No", "unclear": "Unclear"}
SHOWN_TITLE_REASON = (("Safety and Side Effects", "safety or side effects"), ("Negative", "lack of efficacy or futility"))
SHOWN_GLOSS = {"Negative": "Negative (lack of efficacy or futility)",
               "No Context": "No Context (the reason does not say enough to judge)",
               "Interim Analysis": "Interim Analysis (stopped after an interim look)",
               "Another Study": "Another Study (rests on evidence from another trial)",
               "Business or Administrative": "Business or Administrative (a business or administrative reason)"}
SHOWN_TITLE_WORDS = {"Safety and Side Effects": "safety or side effects", "Negative": "lack of efficacy or futility"}
SHOWN_SCOPE = {"broad": "Expected to", "setup_bound": "Not necessarily: tied to this setup",
               "sample_bound": "Not necessarily: tied to this sample", "unknown": "Not stated"}
SHOWN_LICENCE = {"CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/"}
SHOWN_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
SHOWN_PERFORMED_BY = {"humans": "People", "ai_agent": "An AI agent", "mixed": "People and AI agents", "unknown": "Not stated"}
SHOWN_REGISTERED_UNKNOWN = "the registry's dates cannot tell whether it was submitted before the study started"
SHOWN_REGISTERED_UNSAID = "this record does not say; the registry entry gives both dates"


def shown_date(d: str) -> str:
    p = d.split("-")
    return (f"{int(p[2])} {SHOWN_MONTHS[int(p[1]) - 1]} {p[0]}" if len(p) == 3 else
            f"{SHOWN_MONTHS[int(p[1]) - 1]} {p[0]}" if len(p) == 2 else p[0])


def text_of(h: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<wbr>", "", re.sub(r"<(?!wbr)[^>]+>", " ", h)))).strip()
SHOWN_SITE_LINE = ("DeepFind\u2122 is the library of failed attempts. Each record reports one attempt: what was tried and what "
                   "happened. Whether it counts against the claim is about that attempt alone, not a verdict on the claim; "
                   "one failed attempt does not settle a question.")
SHOWN_SAFETY_CLAIM = re.compile(r"\b(safe|safely|safety|tolerab\w*|harm\w*|adverse|side[- ]effects?|toxicit\w*)\b", re.I)
# What a site page may say about the library must hold of the store (audit of 3 Dec: the home page promised kinds of record
# the store did not hold; the re-check: synonyms, sources, origins and counts too). Checked on every page that is not a
# record's own page, title and description included, and on the lookup function's own words.
KIND_WORDS = {
    "null_result": r"no effect|zero effect|null[ -](?:results?|findings?)|found nothing|no (?:significant )?difference|"
                   r"no significant (?:effect|result)|non-?significant|negative results?(?! Record)|no benefit|did not hold up",
    "opposite_result": r"opposite effect|did harm|caused harm|harmful effect|harmed",
    "failed_replication": r"replicat|could not (?:be )?repeat|nobody could repeat",
    "failed_reproduction": r"reproduc",
    "method_dead_end": r"dead[ -]?ends?|methods? that (?:failed|hit)|went nowhere|agent runs?|runs? that failed",
    "abandoned": r"dropped before|abandon",
    "stopped_early": r"stopped early|were stopped|terminated",
}
SOURCE_WORDS = {"ClinicalTrials.gov": r"ClinicalTrials\.gov", "FReD": r"\bFReD\b", "FLoRA": r"\bFLoRA\b", "FORRT": r"\bFORRT\b",
                "Null Registry": r"Null Registry", "PubMed": r"PubMed(?! Central)", "PubMed Central": r"PubMed Central", "OSF": r"\bOSF\b", "arXiv": r"arXiv", "bioRxiv": r"bioRxiv",
                "medRxiv": r"medRxiv", "Zenodo": r"Zenodo", "EU CTR": r"EU (?:CTR|Clinical Trials Register)|EudraCT",
                "ISRCTN": r"ISRCTN", "Cochrane": r"Cochrane", "WHO ICTRP": r"ICTRP", "PMC": r"\b(?:Europe )?PMC\b",
                "OpenAlex": r"OpenAlex", "Semantic Scholar": r"Semantic Scholar", "Retraction Watch": r"Retraction Watch",
                "FDA": r"\bFDA\b", "EMA": r"\bEMA\b", "NIH": r"\bNIH\b"}
# A name that is also a source, used in a role that is not one: Zenodo as the archive of the store's snapshots (request 56).
# Only these exact phrases are set aside; any other mention still needs a record from it.
NOT_AS_SOURCE = {"Zenodo": r"linked to Zenodo|Zenodo will keep the record store as it stood|Zenodo also gives all the snapshots",
                 # the guide's citation of Hanchun Wang's study (guide.WHY), a paper read, not a source of records
                 "arXiv": r"arXiv:2606\.21024|arxiv\.org/abs/2606\.21024"}
ORIGIN_WORDS = {"deposit": r"deposited by|depositors? |researchers deposit|(?:sent|submitted|contributed) (?:in )?by",
                "agent_log": r"logged by (?:an )?AI agents?", "mined": r"pulled out of (?:a )?papers?|mined from"}
COUNT_WORDS = (r"(\d[\d,]*) (?:so far|issued (?:DeepFind )?records|DeepFind records|records|clinical trials|stopped trials|trials|attempts|replications|"
               r"registries|sources|databases|fields)\b")
VAGUE_COUNTS = r"[\d,]+\+|\b(?:hundreds?|thousands?|millions?|dozens?) of\b|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|" \
               r"eleven|twelve|twenty|thirty|forty|fifty|hundred|thousand|million)[ -]?(?:hundred|thousand|million)? " \
               r"(?:records|trials|attempts|replications)\b"
BLOCK = r"</?(?:p|div|li|ul|ol|h\d|br|section|header|footer|main|nav|td|tr|table|dd|dt|dl|blockquote|title|form|label)\b[^>]*>"


def visible(page: str) -> str:
    """A page's words as a reader or a model gets them: title and description kept, styles and drawings dropped, tags as
    nothing, so a phrase split by markup still reads whole."""
    page = re.sub(r"<(style|svg)\b.*?</\1>", " ", page, flags=re.S)
    page = re.sub(r'<meta [^>]*content=(["\'])(.*?)\1[^>]*>', r" \2 ", page)         # every meta: description, og, twitter
    page = re.sub(r'\s(?:alt|aria-label|title|placeholder)=(["\'])(.*?)\1', r"> \2 <x", page)
    page = re.sub(BLOCK, " ", page)
    page = re.sub(r"<[^>]+>", "", page)
    return re.sub(r"\s+", " ", html.unescape(page).replace("\u00ad", ""))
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
    # Earlier versions (round 5, 6 Dec 2026; design requests 40 and 41): each kept version at /r/<ID>/v<N>, its data the
    # store's kept file byte for byte; every record's versions.json is its ledger lines
    errs += check_versions(stored, out, store, ledger)
    errs += check_dates(out)
    errs += check_docs(stored)
    HISTORY_LINES.clear()
    for e in ledger:
        HISTORY_LINES.setdefault(e["id"], []).append(e)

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
        # the page's robots tag says what the header says for the launch state (A-90: "index" in the page while every
        # response said noindex, nofollow; A-92: the pages around the records too, checked in check_robots)
        want_robots = robots_wanted(f"r/{rid}.html", listed_ids(out))
        if f'<meta name="robots" content="{want_robots}">' not in h:
            errs.append(f"{rid}: an issued record's page does not carry robots {want_robots!r}, as launch.json and the "
                        "headers say" + (" (kept out of search indexes)" if launch_open() else ""))

    # every record shows its own tier, as the format numbers them, in words and in stars (ninth check, 3 Dec: a changed
    # mapping adds no new words, so the approved text cannot see it)
    lib = (out / "r" / "index.html").read_text(encoding="utf-8")
    for rid, (_, r) in sorted(stored.items()):
        tn = TIER_NUMBER[r["confidence_tier"]]
        m = re.search(rf'<li><a class="s" href="/r/{rid}">.*?<span class="t">Tier (\d) of 5: (\w+) <span class="stars"[^>]*>(.*?)</span>',
                      lib, re.S)
        if r.get("status", "active") == "withdrawn":   # not in the library (21 Dec 2026); its page and text still are
            if m:
                errs.append(f"{rid}: the library lists a withdrawn record")
        elif not m or int(m.group(1)) != tn or m.group(2) != r["confidence_tier"].replace("_", " ") \
                or m.group(3).count('class="on"') != tn or m.group(3).count("<i") != 5:
            errs.append(f"{rid}: the library does not show tier {tn} of 5 ({r['confidence_tier']}) with {tn} stars")
        txt = (out / "r" / f"{rid}.txt").read_text(encoding="utf-8") if (out / "r" / f"{rid}.txt").is_file() else ""
        if f"Confidence tier: {r['confidence_tier']} (tier {tn} of 5:" not in txt:
            errs.append(f"{rid}: its text does not give tier {tn} of 5")
        page = (out / "r" / f"{rid}.html").read_text(encoding="utf-8") if (out / "r" / f"{rid}.html").is_file() else ""
        if f"tier {tn} of 5" not in page or len(set(re.findall(r"tier (\d) of 5", page))) != 1:
            errs.append(f"{rid}: its page does not give tier {tn} of 5 alone")

    # nothing else under /r/ but the library, each record's three files and its folder of versions
    expected = {f"{rid}.{e}" for rid in stored for e in ("html", "json", "txt")} | {"index.html"} | set(stored)
    found = {f.name for f in (out / "r").iterdir()}
    for extra in sorted(found - expected):
        errs.append(f"/r/{extra}: a file under /r/ that is not an issued record")
    for rid, (_, r) in stored.items():
        d_ = out / "r" / rid
        want = {"versions.json", "with-notes.json"} | {f"v{k}.{e}" for k in range(1, r["version"]) for e in ("html", "json", "txt")}
        have = {f.name for f in d_.iterdir()} if d_.is_dir() else set()
        for extra in sorted(have - want):
            errs.append(f"/r/{rid}/{extra}: a file under the record's folder that is not one of its versions")
        for miss in sorted(want - have):
            errs.append(f"/r/{rid}/{miss}: missing")

    # no draft ID anywhere; every ID shown on a site page is issued (or one of the two reserved examples, in the lookup only)
    for f in out.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".json", ".txt", ".jsonl", ".xml"):
            s = f.read_text(encoding="utf-8")
            if DRAFT.search(s):
                errs.append(f"{f.relative_to(out)}: holds a draft ID ({DRAFT.search(s).group(0)})")
            if f.parent == out or f.parent.name == "bulk":
                for x in set(ANY_ID.findall(s)) - issued:
                    errs.append(f"{f.relative_to(out)}: shows {x}, which is not issued")

    # the library lists every record exactly once, in order, and nothing else
    lib = (out / "r" / "index.html").read_text(encoding="utf-8")
    listed = re.findall(r'<a class="s" href="/r/(DF\d{12})">', lib)
    stands = sorted(i for i, (_, r) in stored.items() if r.get("status", "active") != "withdrawn")
    if listed != stands:   # 21 Dec 2026: the records that stand; a withdrawn one only on /withdrawn
        errs.append(f"library: lists {len(listed)} records ({len(set(listed))} distinct); the store has {len(stands)} that stand")

    # what site pages, and the lookup function's own words, say about the library holds of the store
    recs = [r for _, r in stored.values()]
    kinds = {r["failure_type"] for r in recs}
    sources = {r["source"]["name"] for r in recs}
    origins = {r["origin"] for r in recs}
    fields = {r.get("field") for r in recs}
    allowed = {n, len(sources), len(fields - {None})}
    # the counts over every issued record, and over those that stand (21 Dec 2026: a withdrawn record is not "held")
    standing = [r for r in recs if r.get("status", "active") != "withdrawn"]
    allowed |= {len(standing), len(recs) - len(standing)} - {0}
    for key in (lambda r: r["failure_type"], lambda r: r["source"]["name"], lambda r: (r["source"]["name"], r["failure_type"])):
        for group in (recs, standing):
            groups = {}
            for r in group:
                groups[key(r)] = groups.get(key(r), 0) + 1
            allowed |= set(groups.values())
    # trials that ran to a result, whichever way (build.judge_line, 24 Dec 2026)
    allowed.add(len([r for r in recs if r["source"]["name"] == "ClinicalTrials.gov" and r["failure_type"] != "stopped_early"]))
    # a run that issued records may be described by its own figures, as the store's ledger/runs.json gives them (A-86);
    # only for runs that issued records here, and the sentence that states them must give them exactly
    runs_file = store / "ledger" / "runs.json"
    issued_runs = {json.loads(x).get("run") for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}
    runs = [r for r in (json.loads(runs_file.read_text(encoding="utf-8"))["runs"] if runs_file.is_file() else [])
            if r["run"] in issued_runs]
    for r in runs:
        allowed |= {r["trials_read"], r["records"]}
    # the library's list is the records' own first lines (the record checks govern those), so it is left out here
    # and the guide's account of Hanchun Wang's study (guide.WHY), which speaks of the study's bank, not of DeepFind's records
    texts = {f"/{f.relative_to(out)}": visible(re.sub(r'<ol class="hits">.*?</ol>|<section id="(?:why|kinds|record|tiers)">.*?</section>', " ",
                                                      f.read_text(encoding="utf-8"), flags=re.S))
             for f in out.rglob("*.html") if not re.fullmatch(r"r/DF\d{12}(?:/v\d+)?\.html", str(f.relative_to(out)))}
    # /where-to-publish is about other places: the kinds of result and the sources it names are what journals and preprint
    # servers take, not what DeepFind holds. Its sentences that speak of DeepFind are held like any page's (6 Dec 2026).
    if (out / "where-to-publish.html").is_file():
        page = re.sub(BLOCK, "\n", re.sub(r"<(style|svg)\b.*?</\1>", " ", (out / "where-to-publish.html").read_text(encoding="utf-8"),
                                          flags=re.S))
        page = re.sub(r'<meta [^>]*content=(["\'])(.*?)\1[^>]*>', "\n\\2\n", page)
        said = re.split(r"(?<=[.!?:])\s+|\n+", html.unescape(re.sub(r"<[^>]+>", "", page)).replace("| DeepFind", " "))
        texts["/where-to-publish.html"] = " ".join(s.strip() for s in said if "DeepFind" in s)
    # a record's own page and text: only DeepFind's template words (the footer, the text's last line) are held to this;
    # the rest is the record, which the record checks govern
    for f in sorted((out / "r").glob("DF*.html")) + sorted((out / "r").glob("DF*/v*.html")):   # and earlier versions (round 5)
        foot = re.search(r"<footer>.*?</footer>", f.read_text(encoding="utf-8"), re.S)
        texts[f"/{f.relative_to(out)} footer"] = visible(foot.group(0) if foot else "")
    for f in sorted((out / "r").glob("DF*.txt")):
        texts[f"/r/{f.name} last line"] = f.read_text(encoding="utf-8").rstrip().splitlines()[-1]
    # the machine files a model or crawler reads first are held to the same (Day 10; L-page-17: a check as wide as its lesson)
    for f in sorted(out.glob("*")):
        if f.is_file() and f.suffix in (".txt", ".xml", ".md"):
            texts[f"/{f.name}"] = f.read_text(encoding="utf-8")
    fn = HERE / "api" / "lookup.py"
    tree = ast.parse(fn.read_text(encoding="utf-8"))
    # the reserved examples are described as reserved, not as held: their descriptions are left out
    examples = {id(x) for node in ast.walk(tree) if isinstance(node, ast.Assign)
                and any(getattr(t, "id", "") == "EXAMPLES" for t in node.targets) for x in ast.walk(node.value)}
    texts["api/lookup.py"] = " ".join(x.value for x in ast.walk(tree) if isinstance(x, ast.Constant)
                                      and isinstance(x.value, str) and id(x) not in examples)
    # the search's own answers in the docs are run, not written, and check_search holds each to the code; /names lists the
    # store's names with their counts, held the same way (Day 11)
    sys.path.insert(0, str(HERE))
    try:
        import build as _b
        answers = [a for _, a in _b.search_examples()]
    finally:
        sys.path.remove(str(HERE))
    texts.pop("/names.html", None)
    for k in list(texts):
        for a in answers:
            texts[k] = texts[k].replace(a, " ").replace(html.escape(a), " ")
    # the front door's facts carry the format's whole list of kinds, as the design's Show and library tiles list every kind
    # the format has, each with its count and "None yet" where the store holds none (Web, 10 Dec 2026: port the design)
    if "/index.html" in texts:
        texts["/index.html"] = re.sub(r'"(kinds|tiers)":\s*\{[^{}]*\}', " ", texts["/index.html"])      # and its tiers' names
        import guide as _g                            # and the guide's parts about the format, as Kelp's sheet carries them
        for t in _g.own_text():
            texts["/index.html"] = texts["/index.html"].replace(t, " ").replace(json.dumps(t)[1:-1], " ")
        # and its table of tiers, a row a tier (25 Dec 2026: these rows were always there; a "<" earlier in the script had
        # hidden them from this check, until the film's button closed it)
        for _, tn, td in _g.render_tiers():
            texts["/index.html"] = texts["/index.html"].replace(json.dumps([tn, f"{td[0].upper()}{td[1:]}."], ensure_ascii=False), " ")
    # the tier scale programs read (A122-4) names every tier the format has, as the record pages' stars do
    sys.path.insert(0, str(HERE))
    try:
        import build as _b2
        tl = _b2.tier_line([r for _, r in stored.values()])
        for k in list(texts):
            texts[k] = texts[k].replace(tl, " ").replace(_b2.code(tl), " ").replace(html.escape(tl.replace("`", "")), " ")
    finally:
        sys.path.remove(str(HERE))
    # a snapshot's count is the ledger's for its own day, held to it row by row in check_docs (2 Jan 2027)
    for k in [k for k in texts if k.endswith("bulk/index.html")]:
        texts[k] = re.sub(r"(\d{1,2} [A-Z][a-z]+ 20\d\d(?:</b> <span>|\s+))[\d,]+ records", r"\1", texts[k])
    for where, text in texts.items():
        for kind, words in KIND_WORDS.items():
            m = re.search(words, text, re.I)
            if m and kind not in kinds:
                errs.append(f"{where}: names {m.group(0)!r} ({kind}), and the store holds no such record")
        for src, words in SOURCE_WORDS.items():
            if re.search(words, re.sub(NOT_AS_SOURCE.get(src, r"(?!)"), "", text)) and src not in sources:
                errs.append(f"{where}: names {src} as a source, and the store holds no record from it")
        for origin, words in ORIGIN_WORDS.items():
            m = re.search(words, text, re.I)
            if m and origin not in origins:
                errs.append(f"{where}: says {m.group(0)!r}, and no record in the store came that way")
        if where != "api/lookup.py":
            m = re.search(VAGUE_COUNTS, text, re.I)
            if m:
                errs.append(f"{where}: says {m.group(0)!r}; a count on the site is the store's exact number")
            for m in re.finditer(COUNT_WORDS, text):
                if int(m.group(1).replace(",", "")) not in allowed:
                    errs.append(f"{where}: says {m.group(0)!r}; the store's counts are {sorted(allowed)}")

    # the lookup function carries the block build.py writes from this store, and Python sees the store's numbers in it
    import importlib.util
    sys.path.insert(0, str(HERE))
    try:
        import build
        if build.function_block(store) not in fn.read_text(encoding="utf-8"):
            errs.append("api/lookup.py: its look and issued numbers are not the ones this store and these pages give; "
                        "run build.py --function")
    finally:
        sys.path.remove(str(HERE))
    spec = importlib.util.spec_from_file_location("deepfind_lookup_checked", fn)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    numbers = {x["number"] for x in ledger}
    listed = {k for a, b in mod.ISSUED for k in range(a, b + 1)}
    if listed != numbers:
        errs.append(f"api/lookup.py: ISSUED holds {len(listed)} numbers, the store {len(numbers)}; run build.py --function")
    reserved = {x["id"] for x in json.loads((store / "ledger" / "reserved.json").read_text(encoding="utf-8"))["reserved"]}
    if set(mod.EXAMPLES) != reserved:
        errs.append("api/lookup.py: EXAMPLES are not the store's reserved IDs")
    # every draft ID the lookup answers for, and the ID it says that draft was issued as, as the ledger gives them; read
    # from the module as Python serves it, so a later assignment that overrides one draft is seen (A-89)
    drafts = {x["draft_id"]: x["id"] for x in ledger if x.get("draft_id")}
    if getattr(mod, "DRAFTS", None) != drafts:
        have = getattr(mod, "DRAFTS", {}) or {}
        wrong = sorted(k for k in set(have) | set(drafts) if have.get(k) != drafts.get(k))
        errs.append(f"api/lookup.py: DRAFTS is not the ledger's drafts and the IDs they were issued as ({len(wrong)} differ, "
                    f"e.g. {wrong[0] if wrong else '?'})")
    # the source IDs the lookup sends to their records are the store's records' own (A-91: an NCT number was not_an_id)
    src = {}
    for _, r in stored.values():
        if re.fullmatch(r"NCT[0-9]{8}", r["source"]["record_id"]):
            src[r["source"]["record_id"]] = r["id"]
    if getattr(mod, "SOURCE_IDS", None) != src:
        errs.append("api/lookup.py: SOURCE_IDS is not the issued records' ClinicalTrials.gov numbers; run build.py --function")
    for nct, rid in list(src.items())[:3]:
        st, hd, _ = mod.answer(f"/lookup?id={nct}.json")
        if st != 302 or hd.get("Location") != f"/r/{rid}.json":
            errs.append(f"api/lookup.py: {nct}.json answers {st} {hd.get('Location', '')}, not its record {rid}'s data")
    # the lookup's own page says what the headers say for the launch state (A-91: "index, follow" while closed)
    if getattr(mod, "CRAWLERS_OPEN", None) is not launch_open():
        errs.append("api/lookup.py: CRAWLERS_OPEN is not launch.json's state; run build.py --function")
    form_page = mod.answer("/lookup")[2].decode("utf-8")
    want_r = "index, follow" if launch_open() else "noindex, nofollow"
    if f'<meta name="robots" content="{want_r}">' not in form_page:
        errs.append(f"api/lookup.py: the lookup's own page does not carry robots {want_r!r}, as launch.json and the headers say")
    # the values Python serves (a later assignment would win over the block), and what the function does with them
    sys.path.insert(0, str(HERE))
    try:
        import build
        build.EXAMPLE["id"] = build.first_issued(store)
        for name, want in (("CSS", build.render.CSS + "\n" + build.EXTRA_CSS), ("LOGO", build.render.LOGO),
                           ("EXAMPLE_ID", build.EXAMPLE["id"]),
                           ("BAR", build.sitenav.bar(build.render.LOGO)), ("MENU", build.sitenav.menu("/lookup")),
                           ("FNAV", build.sitenav.footer_nav()), ("FOOTER", build.FOOTER), ("FORM", build.lookup_form())):
            if getattr(mod, name, None) != want:
                errs.append(f"api/lookup.py: {name} as served is not the pages' own; run build.py --function")
        nrr = build.render.nrr
    finally:
        sys.path.remove(str(HERE))
    issued_ids = sorted(stored)
    import random
    rng = random.Random(97)
    probes = issued_ids + sorted(reserved) + ["DF" + f"{k:010d}" + f"{98 - k * 100 % 97:02d}" for k in
                                              [0, max(numbers) + 1, max(numbers) + 2] + [rng.randrange(10**10) for _ in range(300)]]
    probes += [x[:-1] + str((int(x[-1]) + 1) % 10) for x in probes[:50]]
    for x in probes:
        if mod.valid(x) != nrr.id_valid(x):
            errs.append(f"api/lookup.py: valid({x}) disagrees with the format's id_valid")
            break
    for x in probes:
        want = nrr.id_valid(x) and int(x[2:12]) in numbers
        if mod.issued(x) != want if nrr.id_valid(x) else False:
            errs.append(f"api/lookup.py: issued({x}) says {mod.issued(x)}; the store says {want}")
            break
    for x in issued_ids:
        st, hd, _ = mod.answer(f"/lookup?id={x.lower()}")
        if st != 302 or hd.get("Location") != f"/r/{x}":
            errs.append(f"api/lookup.py: /lookup?id={x.lower()} does not go to /r/{x}")
            break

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

    errs += check_machine_files(out, stored)
    errs += check_answers(out, stored, ledger, mod, nrr, store)
    STORE_KP[:] = [store / "known-problems.json"]
    errs += check_shown(stored, out)
    errs += check_library(stored, out)
    errs += check_robots(out)
    errs += check_search(store, out)
    errs += check_bar(out, mod, load_search())
    errs += check_pasted(out)
    errs += check_taken(out, load_search())
    errs += check_frontdoor(out)
    errs += check_film(out)
    kp_src, kp_out = store / "known-problems.json", out / "known-problems.json"
    if kp_src.is_file() and (not kp_out.is_file() or kp_out.read_bytes() != kp_src.read_bytes()):
        errs.append("/known-problems.json: not the store's file byte for byte (A-91: programs could not find it on the site)")

    # every link inside the site leads somewhere
    def exists(path: str) -> bool:
        path = path.split("#")[0].split("?")[0]
        if path in ("/lookup", "/search", "/search.json", "/mcp"):      # answered by the functions (vercel.json)
            return True
        if path == "/":
            return (out / "index.html").is_file()
        p = out / path.lstrip("/")
        return (p.is_file() or (p.with_suffix(".html").is_file() if not p.suffix else False) or (p / "index.html").is_file()
                or current_version_address(out, path))

    for f in out.rglob("*.html"):
        s = f.read_text(encoding="utf-8")
        for href in set(re.findall(r'(?:href|src|action)="([^"]+)"', s)) | set(re.findall(r'url\("(/[^"]+)"\)', s)):
            href = html.unescape(href)
            local = href[len(SITE):] or "/" if href.startswith(SITE) else href
            if local.startswith("/") and not local.startswith("//") and not exists(local):
                errs.append(f"{f.relative_to(out)}: links to {href}, which is not on the site")
    return errs


# ------------------------------------------------------------------------------------------------ the machine files (Day 10)
SITE_PAGES = ("/", "/r", "/names", "/guide", "/bulk", "/api", "/ai", "/lookup", "/where-to-publish", "/corrections", "/withdrawn", "/privacy", "/film")   # as build.SITE_PAGES (A-84: the lookup's page was left out)


def shown_meaning(r: dict, render) -> str:
    """The meaning under the answer, chosen here by the check's own rule from render's approved words."""
    v, reasons = r["counts_against_claim"], r.get("stop_reasons") or []
    if v == "unclear" and reasons:         # 24 Dec 2026: the first records that say so
        return ("the stop rests on evidence from another trial, so this one does not settle it" if "Another Study" in reasons
                else "the source does not say enough, or does not agree with itself, so this one does not settle it")
    if v == "unclear" and r.get("extraction"):
        return f"the {'study' if r['source']['name'] == 'PubMed Central' else 'trial'} ran to a result, but does not settle it: its limits say why"
    if v != "yes":
        return render.COUNTS[v][1]
    # the check's own words, not render's (A-92: a change to render's wording could only be seen by the text approval)
    neg, safe = "Negative" in reasons, "Safety and Side Effects" in reasons
    if neg and safe:
        return "stopped for lack of efficacy or futility, and stopped for safety or side effects"
    if neg:
        return "stopped for lack of efficacy or futility"
    if safe:
        harm = "stopped for what a model read as safety or side effects; the registry's own words say what was seen"
        return harm if SHOWN_SAFETY_CLAIM.search(r["claim"]) else harm + "; the outcome the claim is about may never have been measured"
    return render.COUNTS["yes"][1] if r["failure_type"] == "opposite_result" else "the claim was tested and did not hold"


NULL_ID = ("not_an_id", "two_ids")      # the answers whose id is null
STORE_KP: list = []
FORMAT_DIR = Path(__file__).resolve().parent / "negative-result-record"   # build.sh fetches the format here


def robots_rules(text: str) -> tuple[list, list]:
    """(rules of the group for every crawler as (allow, pattern), the user-agents named), as RFC 9309 reads robots.txt"""
    rules, agents, group = [], [], None
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, val = (x.strip() for x in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            agents.append(val)
            group = val
        elif key in ("allow", "disallow") and group == "*" and val:
            rules.append((key == "allow", val))
    return rules, agents


@functools.lru_cache(maxsize=None)
def robots_pattern(pat: str):
    """a robots.txt path as a regular expression: `*` any run, `$` at the end the end (compiled once: CI, 6 Dec 2026, took
    47 minutes compiling every rule for every address in every damage test)"""
    return re.compile("".join(".*" if c == "*" else "$" if c == "$" and i == len(pat) - 1 else re.escape(c)
                              for i, c in enumerate(pat)))


def robots_allows(rules: list, path: str) -> bool:
    """RFC 9309 and Google: the longest matching pattern decides; on a tie, allow; with none, allow"""
    best = None
    for allow, pat in rules:
        if robots_pattern(pat).match(path) and (best is None or len(pat) > best[0] or (len(pat) == best[0] and allow)):
            best = (len(pat), allow)
    return True if best is None else best[1]


def robots_matched_length(rules: list, path: str) -> bool:
    """Python 3.13's parser (A-97): the rule that matches the most of the address decides; on a tie, allow. Written here,
    not taken from urllib, whose reading differs between Python versions (3.12 on CI took `*` as a letter)"""
    best = None
    for allow, pat in rules:
        m = robots_pattern(pat).match(path)
        if m and (best is None or m.end() > best[0] or (m.end() == best[0] and allow)):
            best = (m.end(), allow)
    return True if best is None else best[1]


def robots_first_match(rules: list, path: str) -> bool:
    """the 1994 draft's reading: the first rule whose path is a prefix decides (no wildcards)"""
    for allow, pat in rules:
        if path.startswith(pat):
            return allow
    return True


def served_paths(out: Path) -> list[str]:
    """every address a built file is served at (clean URLs: a page without .html, index.html as its folder), and each
    record's current-version alias /r/<ID>/v<N>, the address its "This version" and cite lines give"""
    paths = []
    for f in sorted(out.rglob("*")):
        if not f.is_file():
            continue
        rel = "/" + str(f.relative_to(out))
        if rel.endswith("/index.html"):
            rel = rel[: -len("index.html")].rstrip("/") or "/"
        elif rel.endswith(".html"):
            rel = rel[:-5]
        paths.append(rel)
    for v in sorted(out.glob("r/DF*/versions.json")):
        doc = json.loads(v.read_text(encoding="utf-8"))
        paths.append(f"/r/{doc['id']}/v{doc['current_version']}")
    return paths


def listed_ids(out: Path) -> set:
    """the records listed in the built known-problems.json (held byte for byte to the store's in check())"""
    f = out / "known-problems.json"
    if not f.is_file():
        return set()
    return {i for c in json.loads(f.read_text(encoding="utf-8")).get("classes", {}).values() for i in c.get("ids", [])}


def robots_wanted(rel: str, listed: set = frozenset()) -> str | None:
    """the robots tag a built page must carry in the launch state launch.json gives, or None for an earlier version's
    page, which check_versions holds ("noindex, follow" open, "noindex, nofollow" closed)"""
    if not launch_open():
        return "noindex, nofollow"
    if re.fullmatch(r"r/DF\d{12}/v\d+\.html", rel):
        return None
    if re.fullmatch(r"r/DF\d{12}\.html", rel):
        # a record with a known problem stays out of indexes until it is clean (Web, 6 Dec 2026)
        return "noindex, follow" if rel[2:16] in listed else "index, follow, max-snippet:-1"
    if rel == "404.html":
        return "noindex"
    return "index, follow"


def check_robots(out: Path) -> list[str]:
    """Every built page's robots tag is what launch.json and the headers say, in either state (A-92: the home page, /api,
    /bulk and /r said index, follow while closed; L-check-41: open, nothing held the pages around the records)."""
    errs = []
    listed = listed_ids(out)
    for f in sorted(out.rglob("*.html")):
        rel = f.relative_to(out).as_posix()
        want = robots_wanted(rel, listed)
        m = re.search(r'<meta name="robots" content="([^"]*)">', f.read_text(encoding="utf-8"))
        if want is not None and (not m or m.group(1) != want):
            errs.append(f"{rel}: its robots tag is {m.group(1) if m else None!r}, not {want!r}, as launch.json "
                        f"({'open' if launch_open() else 'closed'}) and the headers say")
    return errs


# What only the design's prototypes have, and the live site must not (the hand-off, claude/handoff/README.md, 6 Dec 2026):
# the dark "Prototype" strip, the "All screens" index, links to claude.ai, "to come", and links or buttons to pages that do
# not exist yet: the search box until /search, "Add a failed attempt" until /add, claim and co-sign until /claim.
PROTOTYPE_ONLY = [(r'class="proto"', "the prototype's strip"), (r">\s*Prototype\b", "the word Prototype"),
                  (r"All screens", "the prototype's index of screens"), (r"claude\.ai", "a link to claude.ai"),
                  (r"\bto come\b", "a 'to come' line"), (r"search\.html", "a link to the prototype's search page"),
                  (r"Add a failed attempt|\bhref=\"/add\b", "'Add a failed attempt'"),
                  (r"Claim a record|Co-sign a record|\bhref=\"/claim\b", "claim or co-sign")]


def _main_text(f: Path, drop_sections: tuple = ()) -> list[str]:
    """the paragraphs and list items of a page's <main>, as text, leaving out the sections named"""
    s = f.read_text(encoding="utf-8")
    m = re.search(r"<main>(.*?)</main>", s, re.S)
    body = m.group(1) if m else ""
    for sid in drop_sections:
        body = re.sub(rf'<section id="{sid}">.*?</section>', " ", body, flags=re.S)
    leaves = re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S) + [x for x in re.findall(r"<li\b[^>]*>(.*?)</li>", body, re.S)
                                                            if "<p" not in x]
    return [_tight(text_of(x)) for x in leaves if text_of(x)]


def _tight(t: str) -> str:
    """text_of() leaves a space where an inline tag ended before a mark ("CC BY 4.0 : reuse"): close it up"""
    return re.sub(r"([(\[“‘])\s+", r"\1", re.sub(r"\s+([,.;:!?)\]”’])", r"\1", t))


def src_lead(smod) -> str:
    import build as _b
    return _b.guide_search_lead()


def check_taken(out: Path, smod) -> list[str]:
    """/guide and /ai take their sentences from the site (release of 8 Dec, D3 and D6): every paragraph and list item under
    their headings is said word for word on another page the build writes, in llms.txt or in the search's rules(), but for
    the guide's Kelp part (guide.KELP, approved as new text) and /ai's own line (aipage.OWN). A sentence that drifts from
    its page, or one written for the guide alone, fails here."""
    import guide as _guide
    import aipage as _ai
    errs = []
    corpus = " ".join(text_of(re.sub(r"<(script|style)\b.*?</\1>", " ", f.read_text(encoding="utf-8"), flags=re.S))
                      for f in out.rglob("*.html") if f.name not in ("guide.html", "ai.html"))
    corpus += " " + (out / "llms.txt").read_text(encoding="utf-8").replace("`", "") + " " + " ".join(s for _, s in smod.rules())
    corpus = _tight(re.sub(r"\s+", " ", corpus))
    nav = {"Every name the search reads · Search"}
    # the guide's own words (L-10dec-4): what DeepFind is and the search's lead, approved as new text; why failures matter
    # is the prototype's account of Hanchun Wang's study, said of no record
    own_guide = nav | set(_guide.WHAT) | {src_lead(smod)} | set(_guide.own_text())      # and the design's parts (A-120)
    kinds_line = re.compile(r"So far (every record DeepFind has issued is of one kind: [a-z ,]+|DeepFind has issued records of "
                            r"\d of the seven kinds: [a-z ,()0-9]+)\.")      # build.kinds_held: the kinds it names are held
    for name, drop, own in (("guide.html", ("kelp", "why"), own_guide), ("ai.html", (), set(_ai.OWN))):
        f = out / name
        if not f.is_file():
            errs.append(f"{name}: missing")
            continue
        for x in _main_text(f, drop)[1:]:                # the first is the page's own lede
            x = re.sub(r"\s+", " ", x)
            if x not in own and x not in corpus and not kinds_line.fullmatch(x):
                errs.append(f"{name}: says {x[:90]!r}, which no other page of the site says")
    kelp = re.search(r'<section id="kelp">(.*?)</section>', (out / "guide.html").read_text(encoding="utf-8"), re.S)
    if not kelp or text_of(kelp.group(1)) != "Kelp " + " ".join(_guide.KELP):
        errs.append("guide.html: its Kelp part is not guide.KELP")
    return errs


def check_frontdoor(out: Path) -> list[str]:
    """/ is the plain home page with the front door over it (D4, design rule 4): its words are in its HTML outside any
    script; Kelp's answers are the guide's sentences; nothing of the prototype's records, apps or notes is left; Kelp's
    frames, the icons and the share card are the files the manifest names, byte for byte."""
    errs = []
    f = out / "index.html"
    s = f.read_text(encoding="utf-8")
    bare = re.sub(r"<(script|style)\b.*?</\1>", " ", s, flags=re.S)
    if "<noscript" in s or not re.search(r'<div class="plainhome">\s*<header class="site">', s):
        errs.append("index.html: the plain home page is not whole in its HTML (design rule 4)")
    home = text_of(re.search(r"<main>(.*?)</main>", bare, re.S).group(1)) if "<main>" in bare else ""
    import build as _b
    if _b.HOME_LEDE not in home or "So far it holds" not in home:
        errs.append("index.html: its <main> does not say what the home page says")
    if "document.documentElement.classList.add('js')" not in s.split("</head>")[0]:
        errs.append("index.html: nothing marks the page html.js, so the front door's layers never show")
    # a term and its meaning read as "term: meaning", as Kelp says them (the design's dl parts, A-120)
    guide_text = text_of(re.sub(r"</dt>\s*<dd>", ": ", (out / "guide.html").read_text(encoding="utf-8")))
    m = re.search(r'const E = (\[.*?\]);\n', s, re.S)
    if not m:
        errs.append("index.html: Kelp's answers are not where the front door's script reads them")
    else:
        items = json.loads(m.group(1).replace("<\\/", "</"))
        for it in items:
            for a in it["a"]:
                if len(a) < 20 or not a.rstrip().endswith((".", ":", "?", "\u201d")):   # a whole sentence, not a piece of one
                    errs.append(f"index.html: Kelp answers {it['q']!r} with {a[:60]!r}, not a whole sentence of the guide")
                if a not in guide_text:
                    errs.append(f"index.html: Kelp answers {it['q']!r} with {a[:60]!r}, which the guide does not say")
            if not it["from"].startswith("From DeepFind's guide: "):
                errs.append(f"index.html: Kelp's answer to {it['q']!r} does not say it is from the guide")
    for rx, what in ((r"records\.json", "the prototype's records file"), (r"(?i)\bprototype\b(?!\.)", "the word prototype"),
                     (r"\bDF9\d", "a draft ID"), (r"Yes\. We found", "the old Yes answer"), (r"claude\.ai", "a claude.ai link"),
                     (r"\bp/r/", "the prototype's static pages"), (r"#add\b|#claim\b|#cosign\b", "a Stage 1 screen")):
        if re.search(rx, s):
            errs.append(f"index.html: carries {what}")
    for line in (FRONTDOOR / "assets.sha256").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        h, rel, _ = line.split("  ")
        if FRAME.match(rel) and os.environ.get("DEEPFIND_LIGHT") == "1":
            continue                                   # a test build without the frames (build.py; tests/conftest.py)
        p = out / rel
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
            errs.append(f"{rel}: not the front door's file its manifest names")
    return errs


def check_film(out: Path) -> list[str]:
    """The short film (film.py, 25 Dec 2026): its files are the approved ones; wherever it is offered (/film, /guide, the front
    door) its note stands with it, saying the research is invented and that signing in and submitting are not open yet;
    /film says in words what happens in it, and the records it names are issued ones."""
    import film
    errs = []
    if os.environ.get("DEEPFIND_LIGHT") != "1":
        for rel, h in film.FILES.items():
            p = out / rel
            if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
                errs.append(f"{rel}: not the film's approved file")
    for name in ("film.html", "guide.html", "index.html"):
        f = out / name
        s = f.read_text(encoding="utf-8") if f.is_file() else ""
        if "/media/sabbatical.mp4" not in s:
            errs.append(f"{name}: does not offer the film")
        if film.LINE not in html.unescape(s):
            errs.append(f"{name}: offers the film without its line")
        if film.note() not in re.sub(r"\s+", " ", html.unescape(s)):
            errs.append(f"{name}: offers the film without its note")
        if name != "film.html" and s.count('id="filmbox"') != 1:
            errs.append(f"{name}: has not one box for the film")
    page = text_of((out / "film.html").read_text(encoding="utf-8")) if (out / "film.html").is_file() else ""
    errs += [f"film.html: does not say {x[:60]!r}" for x in film.SCENES if x not in page]
    light = os.environ.get("DEEPFIND_LIGHT") == "1"      # a test build, of a few records
    for i in sorted(set(re.findall(r"DF\d{12}", " ".join(film.SCENES)))):
        if not light and not (out / "r" / f"{i}.html").is_file():
            errs.append(f"film.html: names {i}, which is not an issued record")
    return errs


def check_bar(out: Path, mod=None, smod=None) -> list[str]:
    """Every page has the bar (the logo to /, the search box but on the pages with their own, its way back, the Menu), the
    Menu's panel and the footer's list, and the Menu and the footer list exactly sitenav.GROUPS, every one an address this
    site serves (the port of 6 Dec 2026: Web, "The Menu and the footer list only pages that exist"). No page carries what
    only the prototypes have. Since Day 11 the search box takes IDs, so /lookup is in no Menu (request 49)."""
    sys.path.insert(0, str(HERE))
    try:
        import sitenav
    finally:
        sys.path.remove(str(HERE))
    errs = []
    want = [(t, h) for _, items in sitenav.GROUPS for t, h in items]
    for t, h in want:
        if not served(out, h):
            errs.append(f"sitenav.py: lists {t!r} at {h}, which this site does not serve")
        if h.split("?")[0] == "/lookup":
            errs.append(f"sitenav.py: lists {t!r}; the search box takes IDs, so /lookup is in no Menu (request 49)")
    pages = {str(f.relative_to(out)): f.read_text(encoding="utf-8") for f in sorted(out.rglob("*.html"))}
    if mod is not None:                                # the lookup's own pages: its form, and an answer
        pages["/lookup"] = mod.answer("/lookup")[2].decode("utf-8")
        pages["/lookup?id=DF000000000000"] = mod.answer("/lookup?id=DF000000000000")[2].decode("utf-8")
    if smod is not None:                               # the search's pages: empty, an answer that lists, one that does not
        for q in ("/search", "/search?q=sorafenib", "/search?q=HCC%20after%20sorafenib"):
            pages[q] = smod.respond(q)[2].decode("utf-8")
    for name, s in pages.items():
        path = name if name.startswith("/") else "/" + re.sub(r"(?:^|/)index\.html$", "", name).removesuffix(".html")
        path = "/" if name == "index.html" else path
        bars = re.findall(r'<header class="site">(.*?)</header>', s, re.S)
        if len(bars) != 1:
            errs.append(f"{name}: has {len(bars)} bars, not one")
            continue
        b = bars[0]
        if not b.startswith('<a class="home" href="/" aria-label="DeepFind, home">'):
            errs.append(f"{name}: its bar does not open with the logo, to /")
        backs = re.findall(r'<a class="back" href="([^"]*)">([^<]*)</a>', b)
        back = sitenav.back_for(path) if name != "404.html" else sitenav.HOME_BACK
        should = [back] if back else []
        if backs != should:
            errs.append(f"{name}: its way back is {backs}, not {should}")
        if sitenav.has_box(path) and name != "404.html":
            if b.count(sitenav.BOX) != 1:
                errs.append(f"{name}: its bar has not the site's search box")
            b = b.replace(sitenav.BOX, "", 1)
        if b.count('popovertarget="dmenu"') != 1 or "<nav" in b or "<form" in b:
            errs.append(f"{name}: its bar is not the logo, the search box, the way back and the Menu alone")
        panel = re.findall(r'<div id="dmenu" class="dmenu" popover>(.*?)</nav></div>', s, re.S)
        foot = re.findall(r'<footer>\s*<nav class="fnav"[^>]*>(.*?)</nav>', s, re.S)
        if len(panel) != 1 or len(foot) != 1:
            errs.append(f"{name}: has {len(panel)} Menu panels and {len(foot)} footer lists, not one of each")
            continue
        for where, part in (("Menu", panel[0]), ("footer", foot[0])):
            links = [(html.unescape(t), h) for h, t in re.findall(r'<a href="([^"]*)"(?: aria-current="page")?(?: data-open="[a-z:/-]+")?>([^<]*)</a>', part)]
            if links != want:
                errs.append(f"{name}: its {where} lists {links}, not sitenav.GROUPS {want}")
            heads = [html.unescape(x) for x in re.findall(r"<(?:p|h2)>([^<]*)</(?:p|h2)>", part)]
            if heads != [g for g, _ in sitenav.GROUPS]:
                errs.append(f"{name}: its {where}'s groups are {heads}, not sitenav.GROUPS'")
        cur = re.findall(r'<a href="([^"]*)" aria-current="page">', panel[0])
        if len(cur) > 1:
            errs.append(f"{name}: its Menu marks {len(cur)} pages as this one")
        for h in set(re.findall(r'\shref="(/[^"]*)"', s)):
            if not h.startswith("//") and not served(out, h):
                errs.append(f"{name}: links to {h}, which this site does not serve")
        for rx, what in PROTOTYPE_ONLY:
            # a record may say of its people that they were "able to come to the clinic" (1 Jan 2027): only the page's own words count
            if re.search(rx, re.sub(r"\b(?:able|unable|had|asked|invited|willing) to come\b", " ", re.sub(r"<(style|svg)\b.*?</\1>", " ", s, flags=re.S))):
                errs.append(f"{name}: carries {what}, which only the prototypes have")
    return errs


# --------------------------------------------------------------------------------------------- the search (Day 11, 7 Dec)
# The exact-name search (api/search.py; plan claude/loop/briefs/day11-redesign-plan.md). Its rules are written once, as
# rules() from its constants; every page prints them, and each rule has a test below over every name (Web, 7 Dec 2026,
# 21:18: "docs ... should be equal" to the code). A rule with no test, or a test with no rule, fails the build.
BATTERY = HERE / "search-battery.txt"
# words that name a harm in a condition; each such condition in the store is reviewed (A-109-3, L-search-74)
HARM_WORDS = r"(?i)toxic|adverse|safety|side effect|reaction|induced|poisoning|overdose"
HARM_READ = {"Acute Myeloid Leukemia Post Cytotoxic Therapy"}    # who took part: AML after cytotoxic therapy


def _lookup_module():
    """api/lookup.py as a module, for the search check's hand-off test (A116-1)"""
    spec = importlib.util.spec_from_file_location("deepfind_lookup_for_search", HERE / "api" / "lookup.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_search(path: Path | None = None):
    import importlib.util
    spec = importlib.util.spec_from_file_location("deepfind_search_checked", path or HERE / "api" / "search.py")
    smod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smod)
    return smod


def check_reader(store: Path) -> list[str]:
    """release gate B1 (20 Dec 2026): no Null Registry record could be found by any search. The connector's reader holds
    every active issued record, of every source, and lists each one for at least one of its own names (a trial by a
    name it tested, another source's record by one of its tags)."""
    errs, smod = [], load_search()
    active = {}
    for p in (store / "records").rglob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("status", "active") == "active":
            active[r["id"]] = r
    held = {row["id"]: row for row in smod.READER}
    if set(held) != set(active):
        errs.append(f"search.py READER: {len(set(active) - set(held))} active records missing, "
                    f"{len(set(held) - set(active))} not active or not issued")
    for rid, row in sorted(held.items()):
        names = [t for t, k in row["treat"] if k == "tested"] if row["source"] == "ClinicalTrials.gov" else row["tags"]
        if not any(rid in {a["id"] for a in smod.reader_answer(n)["attempts"]} for n in names):
            errs.append(f"{rid}: the connector's reader lists it for none of its own names ({names[:3]})")
    return errs


def _ids(smod, q: str) -> dict:
    """{(kind, name) or (tested, condition): ids} as the search groups a question"""
    r = smod.read(q, with_near=False)
    return {tuple((smod.NAMES[n]["kind"], smod.NAMES[n]["name"]) for n in g): frozenset(v) for g, v in r["groups"].items()}


def _parts_of(smod, rid: str) -> set:
    """every (kind, written name) an attempt's index entry names, from the NAMES the search holds"""
    return {(n["kind"], w) for n in smod.NAMES if rid in n["ids"] for w in n["written"]}


def rule_tests(smod, records: list) -> dict:
    """rule id -> a test returning a list of problems; one per rules() sentence"""
    names = smod.NAMES
    drug_table = json.loads((Path(__file__).resolve().parent / "static" / "drug-names.json").read_text(encoding="utf-8"))["drugs"]

    def _plain(x):
        return re.sub(r"[^a-z0-9]", "", x.casefold())
    probe = ["after", "with", "not", "positive", "versus"]

    def t_names():
        errs = []
        for n in names:
            got = _ids(smod, n["name"]).get(((n["kind"], n["name"]),))
            if got != frozenset(n["ids"]):
                errs.append(f"search: {n['name']!r} ({n['kind']}) lists {sorted(got or [])[:3]}, not its attempts {n['ids'][:3]}")
        return errs

    def t_lists():
        errs = []
        for rid in smod.ATTEMPTS:
            ts = [n for n in names if rid in n["ids"] and n["kind"] == "tested"]
            cs = [n for n in names if rid in n["ids"] and n["kind"] == "condition"]
            for t in ts[:2]:
                for c in cs[:2]:
                    for q in (f"{t['name']} {c['name']}", f"{c['name']} {t['name']}"):
                        got = _ids(smod, q).get((("tested", t["name"]), ("condition", c["name"])), frozenset())
                        if rid not in got:
                            errs.append(f"search: {q!r} does not list {rid}, which tested and studied both")
                        both = set(t["ids"]) & set(c["ids"])
                        if not got <= both:
                            errs.append(f"search: {q!r} lists {sorted(got - both)[:3]}, which do not hold both")
        return errs

    def t_words():
        errs = []
        for n in names[::7]:
            want = frozenset(n["ids"])
            for w in smod.QUESTION_WORDS:
                if _ids(smod, f"{w} {n['name']} {w}").get(((n["kind"], n["name"]),)) != want:
                    errs.append(f"search: {w!r} around {n['name']!r} changes its attempts")
                    break
        for rid in list(smod.ATTEMPTS)[::5]:
            t = next((n for n in names if rid in n["ids"] and n["kind"] == "tested"), None)
            c = next((n for n in names if rid in n["ids"] and n["kind"] == "condition"), None)
            if t and c:
                for p in smod.POPULATION_WORDS:
                    if rid not in _ids(smod, f"{t['name']} in {p} with {c['name']}").get(
                            (("tested", t["name"]), ("condition", c["name"])), ()):
                        errs.append(f"search: '{t['name']} in {p} with {c['name']}' does not list {rid}")
        return errs

    def t_other():
        errs = []
        for q in ("what was tried", "has anything been tried?", "the", "which trials"):
            d = smod.answer_data(q)
            if d["why_none"] and "in a name" in d["why_none"]:
                errs.append(f"search: {q!r} says its words are in a name, though they are question words (A-110-5)")
        for p in smod.POPULATION_WORDS:
            d = smod.answer_data(f"zzunread in {p} with zzother")
            if p in [x.casefold() for x in d["not_read"]]:
                errs.append(f"search: says it did not read {p!r} before 'with', which the word list reads")
        for n in names[::3]:
            for w in probe:
                for q in (f"{n['name']} {w}", f"{w} {n['name']}"):
                    if w not in n["name"].casefold().split() and _ids(smod, q):
                        errs.append(f"search: {q!r} lists attempts though {w!r} is not read")
                    d = smod.answer_data(q)
                    if not d["listed"] and w not in [x.casefold() for x in d["not_read"]] and \
                            w not in smod.WORD_NAMES:
                        errs.append(f"search: {q!r} does not say it did not read {w!r}")
        return errs

    def t_signs():                                     # each clause of the sentence, on the names it speaks of
        errs = []
        for n in names[::3]:
            want = _ids(smod, n["name"])
            for q in (n["name"].upper(), n["name"].lower(), f"({n['name']})", n["name"] + "\u2122", n["name"] + "?",
                      n["name"] + "\u200d", "\u00ad" + n["name"], n["name"].replace(" ", " , ")):
                if _ids(smod, q) != want:
                    errs.append(f"search: {q!r} lists other attempts than {n['name']!r}")
            for q in (n["name"] + " +", n["name"] + " -", "+" + n["name"]):
                if _ids(smod, q):
                    errs.append(f"search: {q!r} lists attempts though the sign is in no name")
        for n in names:                                # a joiner between two letters or digits ends a word
            for w in n["written"]:
                for m in re.finditer(r"(?<=[^\W_])[-/\u2010-\u2014](?=[^\W_])", w):
                    q = w[:m.start()] + " " + w[m.end():]
                    if not set(n["ids"]) <= {i for v in _ids(smod, q).values() for i in v}:
                        errs.append(f"search: {q!r} does not list {w!r}, as the joiner rule says it reads it")
                    joined = w[:m.start()] + w[m.end():]
                    if set(n["ids"]) & {i for v in _ids(smod, joined).values() for i in v} and \
                            smod.key(joined) not in [tuple(f) for f in n["forms"]] and len(smod.key(w)) > 1:
                        errs.append(f"search: {joined!r} lists {w!r}, though the rule says the joiner ends a word")
        return errs

    def t_forms():
        errs = []
        for n in names:
            for w in n["written"]:
                m = list(smod.BRACKET.finditer(w))
                tries = []
                if len(m) == 1:
                    inner = smod.key(m[0].group(1))
                    if len(inner) == 1 and sum(c.isalpha() for c in inner[0]) >= 2 and inner[0] not in smod.QUESTION_WORDS:
                        tries += [m[0].group(1), smod.BRACKET.sub(" ", w, count=1)]
                parts = [p.strip() for p in w.split(",")]
                if len(parts) > 1 and all(parts):
                    tries.append(" ".join(reversed(parts)))
                for q in tries:
                    if not set(n["ids"]) <= {i for v in _ids(smod, q).values() for i in v}:
                        errs.append(f"search: {q!r}, a form of {w!r}, does not list its attempts")
        return errs

    def t_plural():
        """every condition and tested name, each long word with its last s taken off or put on and each possessive written
        three ways, is the same name (24 Dec 2026, L-ar-1); a last s after s, u or i is left"""
        errs = []
        for n in names:
            w, want = n["name"], frozenset(n["ids"])
            tries = [w.replace("'s", x) for x in ("s", "", "\u2019s", "\u00b4s")] if re.search(r"(?<=[^\W\d_])'s\b", w) else []
            m = re.search(r"[^\W\d_]{5,}$", w)
            if m and m.group().casefold() not in smod.QUESTION_WORDS + smod.POPULATION_WORDS:
                last = m.group().casefold()
                tries += [w[:-1]] if last.endswith("s") and not last.endswith(("ss", "us", "is")) and len(last) > 5 else \
                    [w + "s"] if last[-1] not in "sui" else []
            for q in tries:
                if not want <= {i for v in _ids(smod, q).values() for i in v}:
                    errs.append(f"search: {q!r} does not list every attempt of {w!r}")
        for q in ("sepsi", "protein deficiency"):
            if _ids(smod, q):
                errs.append(f"search: {q!r} lists attempts")
        return errs

    def t_types():
        """every kind of drug any record is tagged with, or static/drug-names.json gives a drug a record tested: asked for, it
        gives exactly the records whose own tag, or whose tested drug's kind, holds every word of it, each saying which, and
        lists none of them as an attempt (24 Dec 2026, L-ar-2; 28 Dec, L-search-82); words that are in no such tag or kind
        give none, though records' text holds them (L-search-54)"""
        errs, by = [], {r["id"]: r for r in records}
        def of_drug(r):
            """[(kind, name as written)] from the table itself, by plain text: what the record tested names the drug"""
            out = []
            for g in drug_table:
                held = [t for t, k in r["treat"] if k == "tested" and any(_plain(x) in _plain(t) for x in [g["name"], *g["same"], *g["brands"]])]
                out += [(k, t) for k in g["kinds"] for t in held]
            return out
        given = {r["id"]: of_drug(r) for r in smod.READER}
        kinds = sorted({t for r in smod.READER for t in r["types"]} | {k for v in given.values() for k, _ in v})
        if not kinds and any("inhibitor" in " ".join(r.get("tags") or []) for r in records if r.get("extraction")):
            errs.append("search: no record's kind of drug is read, though records are tagged with one")
        for k in kinds:
            want = {r["id"] for r in smod.READER if any(all(any(w == x or x[:-1] == w and x[-1].isdigit() for x in smod.type_words(t))
                                                           for w in smod.type_words(k)) for t in [*r["types"], *(x for x, _ in given[r["id"]])])}
            got = smod.of_type(k)
            if {x["id"] for x in got} != want:
                errs.append(f"search: the kind {k!r} gives {len(got)} records, not the {len(want)} of that kind: {sorted({x['id'] for x in got} ^ want)[:4]}")
            for x in got:
                said = re.findall("\u201c([^\u201d]*)\u201d", x["matched"])
                tag = said[0]
                if x["matched"].startswith("DeepFind's list of drug names, not a tag of the record, says "):
                    if (said[1], said[0]) not in given[x["id"]]:
                        errs.append(f"search: {k!r} gives {x['id']} as {said}, which static/drug-names.json does not say")
                elif tag not in (by[x["id"]].get("tags") or []):
                    errs.append(f"search: {k!r} gives {x['id']} for the tag {tag!r}, which it does not carry")
            d = smod.full_answer(k)
            if d["also"] and d["also"].get("by_type") and d["also"]["sentence"] != smod.TYPE_NOTE:
                errs.append(f"search: {k!r} gives records by their tag without saying so")
        for q in ("oral cancer", "stem cell", "Ewing sarcoma", "tau PET", "liver safety", "amyloid PET", "inhibitor", "zzqx inhibitor"):
            if smod.of_type(q):
                errs.append(f"search: {q!r} gives records by a tag, though no kind of drug is named so")
        return errs

    def t_drug_names():
        """static/drug-names.json (28 Dec 2026, L-search-82): the search holds it as written; each drug is one a record names; no
        name stands for two drugs; and every name of a drug finds the same records, all that any of its names is written in"""
        errs, seen = [], {}
        if smod.DRUGS != [{k: g[k] for k in ("name", "same", "brands", "kinds")} for g in drug_table]:
            errs.append("search: DRUGS is not static/drug-names.json")
        for g in drug_table:
            every = [g["name"], *g["same"], *g["brands"]]
            want = {r["id"] for r in smod.READER for t, _ in r["treat"]
                    if any(re.search(r"(?<![a-z0-9])" + re.escape(x.casefold()) + r"s?(?![a-z0-9])", t.casefold()) or _plain(x) == _plain(t) for x in every)}
            if not want:
                errs.append(f"search: no record names {g['name']!r}, a drug of static/drug-names.json")
            for x in every:
                if seen.setdefault(_plain(x), g["name"]) != g["name"]:
                    errs.append(f"search: {x!r} stands for two drugs, {g['name']} and {seen[_plain(x)]}")
                r = smod.reader_answer(x)
                if {a["id"] for a in r["attempts"]} != want:
                    errs.append(f"search: {x!r} finds {len(r['attempts'])} records, not the {len(want)} of {g['name']}")
                if _plain(x) != _plain(g["name"]) and not r["names"]:
                    errs.append(f"search: {x!r} does not say it is a name of {g['name']}")
        return errs

    def t_never():
        errs = []
        for q in [n["name"] for n in names[::11]] + ["has it been tried", "is it safe", "x"]:
            d = smod.answer_data(q)
            for h in d["headlines"] + [d["why_none"] or ""]:
                if re.match(r"(?i)\s*(yes|no)\b", h):
                    errs.append(f"search: {q!r} answers {h[:40]!r}")
            if d["why_none"] and "says nothing about whether it was tried" not in d["why_none"]:
                errs.append(f"search: {q!r} lists nothing without saying it says nothing about whether it was tried")
        return errs

    def t_near():
        errs = []
        for q in ["HCC after sorafenib", "breast cancer HER2", "lung", "small cell lung cancer", "AML", "sorafenib",
                  "nucleos(t)ide analogue", "NSCLC"]:
            r = smod.read(q)
            rest = [w for w in r["words"] if w not in smod.QUESTION_WORDS and len(w) > 1]
            for n in r["near"]:
                fs = [tuple(f) for f in smod.NAMES[n]["forms"]]
                if not any(w in f for f in fs for w in rest):
                    errs.append(f"search: {q!r} shows {smod.NAMES[n]['name']!r}, which holds none of its words")
        for q in ("%", "-", "+", "x", "5", "5% minoxidil", "HER2-"):      # any single character on its own is no run
            r = smod.read(q)
            one = [w for w in r["words"] if len(w) == 1]
            for n in r["near"]:
                if any(w in f and not any(x in f for x in r["words"] if len(x) > 1) for f in smod.NAMES[n]["forms"]
                       for w in one):
                    errs.append(f"search: {q!r} shows {smod.NAMES[n]['name']!r} through a single character on its own")
        for q, want in (("has sorafenib been tried", "sorafenib tosylate"), ("sorafenib tosylate", "Sorafenib")):
            if want.casefold() not in [smod.NAMES[n]["name"].casefold() for n in smod.read(q)["near"]]:
                errs.append(f"search: {q!r} does not show {want!r}, which holds the words of the name it read")
                if any(n in g for g in r["groups"]):
                    errs.append(f"search: {q!r} shows {smod.NAMES[n]['name']!r} as another name, though it matched")
        return errs

    def t_ids():
        errs = []
        for q in ("DF000000000389", "df-000000000389 please", "NCT00040144", "what is DF000000000000"):
            st, hd, _ = smod.respond("/search?q=" + quote(q))
            if st != 302 or not hd.get("Location", "").startswith("/lookup?id="):
                errs.append(f"search: {q!r} answers {st}, not a redirect to the lookup")
        # what is sent, the lookup reads as the record (A116-1, -3: the hand-off held to the receiver's reading)
        lmod = _lookup_module()
        for q in ("DF 0000 0000 0389", "DF\u00a0000000000389", "DF\u2013000000000389", "has df-000000000389 been tried"):
            st, hd, _ = smod.respond("/search?q=" + quote(q))
            loc = hd.get("Location", "")
            if st != 302 or not loc.startswith("/lookup?id="):
                errs.append(f"search: {q!r} answers {st}, not a redirect to the lookup")
            elif lmod.answer(loc)[1].get("Location") != "/r/DF000000000389":
                errs.append(f"search: {q!r} is sent to the lookup, which does not read it as DF000000000389")
        for q in ("sorafenib", "DFS", "dfs 2", "NCT", "ivacaftor in dF508 cystic fibrosis", "NCT 01348503",
                  "has DF  000000000389 been tried", "DF000000\u2063000389", "DF \u2013 000000000389",
                  "\uff24\uff26\uff10\uff10\uff10\uff10\uff10\uff10\uff10\uff10\uff10\uff13\uff18\uff19",
                  "DF\u0660\u0660\u0660\u0660\u0660\u0660\u0660\u0660\u0660\u0663\u0668\u0669"):
            if smod.respond("/search?q=" + quote(q))[0] != 200:
                errs.append(f"search: {q!r} is sent to the lookup, though the rule's ID shape is not in it")
        for path in ("/search", "/search.json"):         # as typed, from the page and from the data alike (A-110-4)
            q = "is DF000000010671 a failure?"
            st, hd, _ = smod.respond(f"{path}?q=" + quote(q))
            want = "/lookup?id=" + quote(q) + ("&as=json" if path.endswith(".json") else "")     # A118-2: data asks for data
            if hd.get("Location") != want:
                errs.append(f"search: {path} with an ID is not sent to the lookup as it was typed")
            elif path.endswith(".json") and lmod.answer(want)[1].get("Location") != "/r/DF000000010671.json":
                errs.append("search: /search.json with an ID does not end on the record's data")
        return errs

    def t_cut():                                       # the number the sentence states, not the code's constant
        said = int(re.search(r"first (\d+) characters", dict(smod.rules())["cut"]).group(1))
        q = names[0]["name"] + " " + "x" * said
        d = smod.answer_data(q)
        return [] if d["question"] == q[:said] and d["read_first_characters"] == said else \
            [f"search: a question of {len(q)} characters is not read to {said} exactly, as the rule says"]

    def t_index():
        return []                                      # held by check_search's names files check below

    def t_partial():
        errs = []
        for n in names[::9]:
            d = smod.answer_data(n["name"])
            shown = html.escape(smod.PARTIAL).replace("at /names.", 'at <a href="/names">/names</a>.')     # A117-6
            if d["partial"] != smod.PARTIAL or shown not in smod.page(d):
                errs.append(f"search: {n['name']!r} lists attempts without saying the listing may be a part")
        return errs

    def t_conditions():
        errs = []
        read = {(rid, w) for n in names if n["kind"] == "condition" for rid in n["ids"] for w in n["written"]}
        for r in records:
            conds = r["tested_on"]["description"]
            for c in smod.HARM_CONDITIONS:
                if (r["id"], c) in read:
                    errs.append(f"search: {r['id']} is read as studying {c!r}, a harm of what it tested")
            for (rid, w) in read:
                if rid == r["id"] and re.search(r"(?i)\b(positive|negative)\b", w):
                    opp = re.sub(r"(?i)\b(positive|negative)\b", lambda m: "Negative" if m.group(1).lower() == "positive"
                                 else "Positive", w)
                    listed = [re.sub(r"\s*\(planned enrolment [^)]*\)", "", c).strip().casefold()
                              for c in conds.split(": ", 1)[-1].split("; ")]
                    if opp.casefold() in listed:
                        errs.append(f"search: {rid} is read as studying {w!r}, though its registry also lists {opp!r}")
        return errs

    def t_also():
        """every seventh word of the names, and the same word misspelled: the records given apart are none of the attempts, each
        says why it is here and holds the word in its own text, and are for one spelling only, said to be not for what
        was typed (Web, 23 Dec 2026)"""
        errs = []
        text = {r["id"]: json.dumps(r, ensure_ascii=False) for r in records}
        rows = {r["id"]: r for r in smod.READER}
        words = sorted({w for n in names for f in n["forms"] for w in f if w.isalpha() and len(w) > 4})[::7]
        for w in words:
            for q in (w, w[:2] + w[3] + w[2] + w[4:]):
                d = smod.full_answer(q)
                a = d["also"]
                if not a:
                    continue
                if {x["id"] for x in a["attempts"]} & {x["id"] for x in d["attempts"]}:
                    errs.append(f"search: {q!r} gives a listed attempt again")
                if a["spelled"] and (d["listed"] or "not for what was typed" not in a["sentence"]
                                     or len({" ".join(re.sub(r"(?<=\w{4})s$", "", x) for x in s["spelling"].split())
                                             for s in d["did_you_mean"]}) != 1):   # one word and its plural are one spelling
                    errs.append(f"search: {q!r} gives another spelling's records without saying so")
                for x in a["attempts"]:
                    held = smod._norm(text[x["id"]] + " " + json.dumps(rows[x["id"]], ensure_ascii=False))
                    # a drug's other names stand for it (SB-742457 is intepirdine: 1 Jan 2027, the first word sampled from one)
                    held += [t for g in smod.DRUGS for n in [[g["name"], *g["same"], *g["brands"]]]
                             if any(smod._has(held, smod._norm(y)) for y in n) for y in n for t in smod._norm(y)]
                    if not x["matched"] or not all(t in held for t in smod._norm(a["question"]) if t not in smod.READER_STOP):
                        errs.append(f"search: {q!r} gives {x['id']}, which does not hold {a['question']!r}")
        return errs

    def t_spelling():
        """every tested name of one word of seven letters or more, misspelled by one letter changed or two neighbours
        swapped, lists nothing as typed and offers the name among at most five questions, each listing what it says;
        the start of a name offers it too (L-10dec-6)"""
        errs = []
        for n in names:
            w = n["name"].casefold()
            if n["kind"] != "tested" or not w.isalpha() or len(w) < 7:
                continue
            for typo in (w[:3] + ("x" if w[3] != "x" else "y") + w[4:], w[:2] + w[3] + w[2] + w[4:], w[:4]):
                if smod.key(typo) in smod.INDEX:
                    continue
                d = smod.answer_data(typo)
                if d["listed"]:
                    errs.append(f"search: {typo!r} lists attempts as typed")
                    continue
                dym = d["did_you_mean"]
                if len(dym) > smod.MAX_SUGGESTIONS:
                    errs.append(f"search: {typo!r} offers {len(dym)} questions")
                for s in dym:
                    got = smod.answer_data(s["question"])
                    if not got["listed"] or got["headlines"] != s["headlines"]:
                        errs.append(f"search: {typo!r} offers {s['question']!r}, which does not list what it says")
                if len(typo) == 4:
                    continue                                   # a start is offered when it is among the nearest four
                if not any(smod.key(s["question"]) == smod.key(n["name"]) for s in dym):
                    errs.append(f"search: {typo!r} does not offer {n['name']!r}")
        return errs

    def t_others():
        """every one-word name of five letters or more: the attempts beside the count are exactly those under the names
        near that hold every word typed and are not listed, each name with its own count (A122-1)"""
        errs = []
        for n in names:
            w = n["name"]
            if " " in w.strip() or len(w) < 5:
                continue
            r = smod.read(w)
            d = smod.answer_data(w, r)
            listed = {a["id"] for a in d["attempts"]}
            rest = smod.content_words(r["words"])
            want = [(m, sorted(set(names[m]["ids"]) - listed)) for m in r["near"] if smod._holds(m, rest)]
            want = [(m, x) for m, x in want if x]
            u = d["under_other_names"]
            if not want:
                if u:
                    errs.append(f"search: {w!r} counts attempts under other names that it should not")
                continue
            if not u or not u.get("sentence") or u["attempts"] != len({i for _, x in want for i in x}) \
                    or [(x["name"], x["attempts_not_listed"]) for x in u["names"]] != [(names[m]["name"], len(x)) for m, x in want]:
                errs.append(f"search: {w!r} does not count the attempts under the other names that hold it")
            elif html.escape(u["sentence"]) not in smod.page(d):
                errs.append(f"search: {w!r}'s page does not say the count beside its answer")
        return errs

    def t_pairs():
        """a tested name with a condition of the same attempt, the condition's first word dropped: when that lists nothing,
        every pair offered lists what it says, holds every word typed and is at most the limit (A122-6)"""
        errs, tried = [], 0
        cond_of = {}
        for m, c in enumerate(names):
            if c["kind"] == "condition" and len(c["name"].split()) >= 3:
                for i in c["ids"]:
                    cond_of.setdefault(i, []).append(m)
        for t in names:
            if t["kind"] != "tested" or tried >= 300:
                continue
            for i in t["ids"]:
                for m in cond_of.get(i, []):
                    q = t["name"] + " " + " ".join(names[m]["name"].split()[1:])
                    d = smod.answer_data(q)
                    tried += 1
                    if d["listed"]:
                        continue
                    if len(d["pairs"]) > smod.MAX_SUGGESTIONS:
                        errs.append(f"search: {q!r} offers {len(d['pairs'])} pairs")
                    rest = smod.content_words(smod.read(q)["words"])
                    for p in d["pairs"]:
                        got = smod.answer_data(p["question"])
                        have = set(smod.content_words(smod.read(p["question"])["words"]))
                        if not got["listed"] or got["headlines"] != p["headlines"] or not set(rest) <= have:
                            errs.append(f"search: {q!r} offers {p['question']!r}, which does not list what it says or "
                                        "hold every word typed")
        return errs

    def t_sources():
        # 20 Dec 2026 (L-site-null-1, -3): the search reads trial records only, as its rule says
        trials = {r["id"] for r in records if r["source"]["name"] == "ClinicalTrials.gov" and r.get("status", "active") == "active"}
        errs = [f"search: lists {i}, which is not a ClinicalTrials.gov record" for i in smod.ATTEMPTS if i not in trials][:5]
        errs += [f"search: does not read {i}, an active ClinicalTrials.gov record" for i in sorted(trials - set(smod.ATTEMPTS))][:5]
        return errs

    return {"sources": t_sources, "names": t_names, "lists": t_lists, "words": t_words, "other": t_other, "signs": t_signs, "forms": t_forms, "plural": t_plural, "types": t_types, "drug_names": t_drug_names,
            "never": t_never, "near": t_near, "ids": t_ids, "cut": t_cut, "index": t_index, "partial": t_partial,
            "conditions": t_conditions, "spelling": t_spelling, "others": t_others, "pairs": t_pairs, "also": t_also}


def check_search(store: Path, out: Path, smod=None) -> list[str]:
    """api/search.py: its index is this store's; every rule has its test and passes it; every battery question answers
    without a claim the search cannot make; the docs print the rules and the examples as the code gives them"""
    errs = []
    sys.path.insert(0, str(HERE))
    try:
        import build
        if smod is None:
            if build.search_block(store) not in (HERE / "api" / "search.py").read_text(encoding="utf-8"):
                errs.append("api/search.py: its look and index are not the ones this store gives; run build.py --function")
            smod = load_search()
        records = [r for _, r in build.load_records(store)]
        want_names, want_attempts = build.search_index(records)
    finally:
        sys.path.remove(str(HERE))
    if smod.NAMES != want_names or set(smod.ATTEMPTS) != set(want_attempts):
        errs.append("api/search.py: NAMES or ATTEMPTS differ from the store's records; run build.py --function")
    # every written name is the record's own words: in its claim's tested part, its connectors or its listed conditions
    by_id = {r["id"]: r for r in records}
    for n in smod.NAMES:
        for rid in n["ids"]:
            r = by_id.get(rid)
            hay = (r["claim"] + " " + r["tested_on"]["description"]) if r else ""
            if r and r.get("extraction"):        # a written record lists what was tested and the conditions as its own fields
                hay += " " + " ; ".join([e["name"] for e in r.get("entities") or []] + (r.get("tags") or []))
            if not any(w in hay for w in n["written"]):
                errs.append(f"api/search.py: {n['name']!r} is listed for {rid}, whose claim and conditions do not write it")
    # every condition with a word of harm is classified: not read (HARM_CONDITIONS) or read (HARM_READ), reviewed
    for r in records:
        if r["source"]["name"] != "ClinicalTrials.gov":
            continue
        for c in r["tested_on"]["description"].split(": ", 1)[-1].split("; "):
            c = re.sub(r"\s*\(planned enrolment [^)]*\)", "", c).strip()
            if re.search(HARM_WORDS, c) and c not in smod.HARM_CONDITIONS and c not in HARM_READ:
                errs.append(f"search: {r['id']}'s condition {c!r} names a harm and is not reviewed (HARM_CONDITIONS or "
                            "check_site.HARM_READ)")
    # rules and their tests, one for one
    tests = rule_tests(smod, records)
    ids = [i for i, _ in smod.rules()]
    if sorted(ids) != sorted(tests):
        errs.append(f"check_site: the search's rules {sorted(ids)} and their tests {sorted(tests)} are not one for one")
    for i in ids:
        if i in tests:
            errs += tests[i]()
    # the battery: every question answers; nothing listed unless every word is read; counts equal rows
    qs = [x for x in BATTERY.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("# ")]
    for q in qs:
        r = smod.read(q)
        d = smod.answer_data(q, r)
        if d["listed"]:
            rest = [w for k, w in enumerate(r["words"]) if w not in smod.QUESTION_WORDS]
            for g in r["groups"]:
                fs = [set(w for f in smod.NAMES[n]["forms"] for w in f) for n in g]
                left = [w for w in rest if not any(w in f for f in fs) and w not in smod.POPULATION_WORDS and w != "with"]
                if left:
                    errs.append(f"search: {q!r} lists attempts though {left} is in none of the names it read")
            for a in d["attempts"]:
                if not a["matched"]:
                    errs.append(f"search: {q!r} lists {a['id']} under no headline")
                if a["known_problem"] != ("Known problem" in smod.ATTEMPTS[a["id"]]["row"]):
                    errs.append(f"search: {q!r}: {a['id']}'s known problem differs between the page and the data")
        elif q.strip() and d["why_none"] != smod.not_listed(d):
            errs.append(f"search: {q!r}: the reason nothing is listed is not the rule's")
        for h in d["headlines"]:
            m = re.match(r"([\d,]+) attempts? ", h)
            if not m:
                errs.append(f"search: {q!r} answers {h[:50]!r}, not a count of attempts")
            elif int(m.group(1).replace(",", "")) != sum(1 for a in d["attempts"] if h in a["matched"]):
                errs.append(f"search: {q!r} says {h[:50]!r} over {sum(1 for a in d['attempts'] if h in a['matched'])} rows")
    # the names files and /names: every name the search reads (rules() "index")
    try:
        data = json.loads((out / "names.json").read_text(encoding="utf-8"))
        if [(x["name"], x["attempts"]) for x in data["names"]] != [(n["name"], n["ids"]) for n in smod.NAMES]:
            errs.append("/names.json: not every name the search reads, with its attempts")
        if data["rules"] != [x for _, x in smod.rules()]:
            errs.append("/names.json: its rules are not the search's")
        page = (out / "names.html").read_text(encoding="utf-8")
        for n in smod.NAMES:
            if f'href="/search?q={html.escape(quote(n["name"]), quote=True)}"' not in page:
                errs.append(f"/names: does not link {n['name']!r}")
        if len((out / "names.txt").read_text(encoding="utf-8").splitlines()) != len(smod.NAMES) + 1:
            errs.append("/names.txt: not one line for every name")
    except (OSError, KeyError, ValueError) as e:
        errs.append(f"/names: {e}")
    # the docs print the rules as the code writes them, and the examples as the code answers them
    for f, esc_ in (("api.html", True), ("llms.txt", False)):
        if not (out / f).is_file():
            errs.append(f"/{f}: missing, so it cannot print the search's rules")
            continue
        t = (out / f).read_text(encoding="utf-8")
        for _, x in smod.rules():
            if (html.escape(x) if esc_ else x) not in t:
                errs.append(f"/{f}: does not print the search's rule {x[:50]!r}")
        for q, a in build.search_examples():
            d = smod.answer_data(q)
            want = " ".join(d["headlines"]) if d["listed"] else "No attempt is listed. " + d["why_none"]
            if a != want or (html.escape(a) if esc_ else a) not in t:
                errs.append(f"/{f}: its example {q!r} is not what the search answers")
    # an example is a claim about the records it lands on: none lists a record DeepFind itself doubts (A-118: the pair
    # "sorafenib in patients with hepatocellular carcinoma" listed DF000000010671 on llms.txt and /api; L-release-29)
    listed = listed_ids(out)
    for q, _ in build.search_examples():
        doubted = [a["id"] for a in smod.answer_data(q)["attempts"] if a["id"] in listed]
        if doubted:
            errs.append(f"search: the example {q!r} lists {', '.join(doubted)}, listed in known-problems.json")
    page = smod.respond("/search?q=sorafenib")[2].decode("utf-8")
    for _, x in smod.rules():
        if html.escape(x) not in page:
            errs.append(f"/search: does not print the rule {x[:50]!r}")
    return errs


def check_library(stored: dict, out: Path) -> list[str]:
    """Each row of the library is its record's own first line, linked to it (seventh blind read, A-91: "(24 enrolled)"
    made "(240 enrolled)", and rows cut at 297 characters, passed every check once the text was approved)."""
    f = out / "r" / "index.html"
    if not f.is_file():
        return ["/r: the library is missing"]
    rows = re.findall(r'<li><a class="s" href="/r/(DF\d{12})">(.*?)</a>', f.read_text(encoding="utf-8"), re.S)
    errs = [f"/r: the row for {rid} is not its record's first line" for rid, text in rows
            if rid in stored and html.unescape(text) != stored[rid][1]["summary"]]
    if sorted(rid for rid, _ in rows) != sorted(i for i, (_, r) in stored.items() if r.get("status", "active") != "withdrawn"):
        errs.append("/r: its rows are not exactly the issued records that stand")
    marked = set(re.findall(r'href="/r/(DF\d{12})">[^<]*</a><p class="meta">(?:(?!</p>).)*<span class="kp">Known problem</span>',
                            f.read_text(encoding="utf-8")))
    listed = {i for c in (json.loads(STORE_KP[0].read_text(encoding="utf-8"))["classes"].values()
                          if STORE_KP and STORE_KP[0].is_file() else []) for i in c["ids"]}
    if marked != listed:
        errs.append(f"/r: the rows marked as having a known problem ({len(marked)}) are not the store's list ({len(listed)})")
    return errs


def check_pasted(out: Path) -> list[str]:
    """The lookup reads every pasted form on the format's list as the format's id_read does (A-91: the two read apart)."""
    sys.path.insert(0, str(HERE / "api"))
    try:
        import lookup as mod
    finally:
        sys.path.remove(str(HERE / "api"))
    f = FORMAT_DIR / "tests" / "pasted-ids.json"
    if not f.is_file():
        return [f"{f}: the format's list of pasted forms is missing"]
    errs = []
    for form in json.loads(f.read_text(encoding="utf-8"))["forms"]:
        st, hd, _ = mod.answer("/lookup?id=" + quote(form["pasted"], safe=""))
        to = hd.get("Location", "") if st == 302 else ""
        want = form["id"] or form.get("lookup_id")      # a registry number: no ID for the format, its record for the lookup
        if want and not re.fullmatch(rf"/r/{want}(\.json|\.txt)?", to):
            errs.append(f"api/lookup.py: {form['pasted']!r} answers {st} {to}, not the record {want} as the list gives it")
        if not want and to.startswith("/r/DF"):
            errs.append(f"api/lookup.py: {form['pasted']!r} goes to {to}; the format reads no ID in it")
    return errs      # the store's known-problems.json, set by check() before check_shown reads it


def check_shown(stored: dict, out: Path) -> list[str]:
    """Every value a record's page and text show beside the record's own fields: the answer and its meaning, the stop
    reasons, "Registered in advance" and its basis, the title, og:title and JSON-LD, and the footer's line."""
    sys.path.insert(0, str(HERE))
    try:
        import render
    finally:
        sys.path.remove(str(HERE))
    errs: list[str] = []
    known = {}
    for c in (json.loads((STORE_KP[0]).read_text(encoding="utf-8"))["classes"].values() if STORE_KP and STORE_KP[0].is_file() else []):
        for i in c["ids"]:
            known.setdefault(i, []).append(c)
    for rid, (_, r) in sorted(stored.items()):
        pf, tf = out / "r" / f"{rid}.html", out / "r" / f"{rid}.txt"
        if not (pf.is_file() and tf.is_file()):
            continue                                       # reported as missing by check()
        h, t = pf.read_text(encoding="utf-8"), tf.read_text(encoding="utf-8")
        hv = html.unescape(h)
        dd = lambda q: (re.search(rf"<dt>{re.escape(q)}</dt><dd>(.*?)</dd>", hv, re.S) or [None, None])[1]
        ans = dd("Does it count against the claim?")
        label = re.sub(r"<small>.*", "", ans or "", flags=re.S)
        smalls = re.findall(r"<small>(.*?)</small>", ans or "", re.S)
        if r.get("status") == "withdrawn":
            # 21 Dec 2026 (page read): a withdrawn record answers "Withdrawn" and says not to rely on what it said
            if label != "Withdrawn" or not smalls or not smalls[0].startswith("Do not rely on it. As issued, it said: "
                                                                               + SHOWN_COUNTS[r["counts_against_claim"]]):
                errs.append(f"{rid}: its page does not answer 'Withdrawn' to 'Does it count against the claim?', with "
                            "what it said as issued")
        else:
            if label != SHOWN_COUNTS[r["counts_against_claim"]]:
                errs.append(f"{rid}: its page answers {label!r} to 'Does it count against the claim?'; its data says "
                            f"{r['counts_against_claim']}")
            if not smalls or smalls[0] != shown_meaning(r, render):
                errs.append(f"{rid}: its page's meaning under the answer is not the one its data calls for")
        kind = dd("Kind of failure") or ""
        if not kind.startswith(SHOWN_KIND[r["failure_type"]]):
            errs.append(f"{rid}: its page's kind of failure is not {SHOWN_KIND[r['failure_type']]!r}")
        reasons = r.get("stop_reasons") or []
        if reasons:
            word = "stop reason" if len(reasons) == 1 else "stop reasons"
            if f"<small>{word}: {'; '.join(SHOWN_GLOSS.get(s, s) for s in reasons)}</small>" not in kind:
                errs.append(f"{rid}: its page does not show its stop reasons as its data gives them ({'; '.join(reasons)})")
            if f"(stop reasons: {'; '.join(SHOWN_GLOSS.get(s, s) for s in reasons)}; assigned by {r['stop_reasons_by']})" not in t:
                errs.append(f"{rid}: its text does not give its stop reasons as its data does")
            # who assigned them, by name and version, on the page (A-91: the classifier's version could change unseen)
            by = r.get("stop_reasons_by") or ""
            if ":" in by:
                name, _, ver = by.split(":", 1)[1].partition("@")
                shown_by = re.search(r"<small>assigned by: (.*?)</small>", kind, re.S)
                shown_by = text_of(shown_by.group(1)) if shown_by else ""
                if name not in shown_by or (ver and ver not in shown_by):
                    errs.append(f"{rid}: its page does not name who assigned its stop reasons ({by}) as its data does")
        elif "stop reason" in kind:
            errs.append(f"{rid}: its page shows a stop reason its data does not have")
        pre = (r.get("method") or {}).get("preregistered")
        reg = dd("Registered in advance")
        if pre is None and r["source"]["name"] == "ClinicalTrials.gov":
            unknown = SHOWN_REGISTERED_UNKNOWN if "preregistered" in (r.get("method") or {}) else SHOWN_REGISTERED_UNSAID
            if html.unescape(reg or "") != f"not known<small>{unknown}</small>" or \
                    f"Registered in advance: not known ({unknown})" not in t.splitlines():
                errs.append(f"{rid}: its page or text does not say 'Registered in advance' is not known (A-90)")
        elif pre is None:
            if reg is not None:
                errs.append(f"{rid}: its page says 'Registered in advance' though its data does not say")
        else:
            yn = "yes" if pre else "no"
            basis = ""
            if r["source"]["name"] == "ClinicalTrials.gov":
                basis = ("first submitted to the registry " + ("on or before the day" if pre else "after") +
                         " the study started, by the registry's dates")
            if reg != yn + (f"<small>{basis}</small>" if basis else ""):
                errs.append(f"{rid}: its page's 'Registered in advance' is not {yn!r}" + (" with its basis" if basis else ""))
            if f"Registered in advance: {yn}" + (f" ({basis})" if basis else "") not in t.splitlines():
                errs.append(f"{rid}: its text's 'Registered in advance' is not {yn!r}" + (" with its basis" if basis else ""))
        why = [w for s, w in SHOWN_TITLE_REASON if s in (r.get("stop_reasons") or [])]
        kind = SHOWN_KIND[r["failure_type"]] + (" (read as " + ", and as ".join(why) + ")"
                                                if r["failure_type"] == "stopped_early" and why else "")
        name = f"{kind}. Claim tested: {r['claim'].rstrip('.')}"
        title = re.search(r"<title>(.*?)</title>", hv, re.S)
        if not title or title.group(1) != f"{name} | DeepFind {rid}":
            errs.append(f"{rid}: its page title is not what happened, then the claim as tested, then its ID")
        og = re.search(r'<meta property="og:title" content="(.*?)">', hv, re.S)
        if not og or og.group(1) != name:
            errs.append(f"{rid}: its og:title is not what happened, then the claim as tested")
        ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', h, re.S)
        ld = json.loads(ld.group(1).replace("<\\/", "</")) if ld else {}
        want = {"name": name, "identifier": rid, "url": r["url"], "@id": r["url"]}    # description: check_rows
        for k, v in want.items():
            if ld.get(k) != v:
                errs.append(f"{rid}: its JSON-LD {k} is not {v[:40]!r}")
        # the footer's list of pages comes first (sitenav.py, 6 Dec 2026), then the site's line
        foot = re.search(r'<footer>\s*(?:<nav class="fnav"[^>]*>.*?</nav>\s*)?<p>(.*?)</p>', hv, re.S)
        if not foot or foot.group(1) != SHOWN_SITE_LINE:
            errs.append(f"{rid}: its page footer does not open with the site's line (not a verdict on the claim)")
        if f"Claim tested: {r['claim']}" not in t.splitlines():
            errs.append(f"{rid}: its text does not give the claim tested as its data does")
        errs += check_rows(r, h, t, known.get(rid, []))
    return errs


HISTORY_LINES: dict = {}   # each record's ledger lines, version 1 first; filled by check() from the store's ledger


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def plain_change(words: str) -> str:
    """a changed field's words without the from and to an answer's change gives (the first corrections that change an answer,
    1 Jan 2027: every one failed here)"""
    return re.sub(r" \(from [^()]+ to [^()]+\)$", "", words)


def check_dates(out: Path) -> list[str]:
    """every date a page shows is the date its datetime gives (A-97: '6 Dec 2026' shown as '5 Dec 2026' passed, since
    only the datetime was held to the ledger)"""
    errs = []
    for f in sorted(out.rglob("*.html")):
        for dt, shown in re.findall(r'<time datetime="([^"]+)">([^<]*)</time>', f.read_text(encoding="utf-8")):
            if re.fullmatch(r"\d{4}", dt):            # a paper that gives its year alone (1 Jan 2027)
                if shown != dt:
                    errs.append(f"{f.relative_to(out)}: shows the date {shown!r} for {dt}")
                continue
            m = re.fullmatch(r"(\d{4})-(\d{2})(?:-(\d{2}))?", dt)
            want = (m and (f"{int(m.group(3))} " if m.group(3) else "") + f"{MONTHS[int(m.group(2)) - 1]} {m.group(1)}")
            if shown != want:
                errs.append(f"{f.relative_to(out)}: shows the date {shown!r} for {dt}")
                break
    return errs


def check_rows(r: dict, h: str, t: str, known: list, earlier: bool = False) -> list[str]:
    """Every other row the page and text show, held to the record's own field by the check's own formatting (sixth blind
    read, A-90: sample size, the end date, the design, descriptions, the licence, the citation and more could change in
    the built page, or by a conditional slip in render.py, and nothing saw it)."""
    rid, errs = r["id"], []
    rows = {text_of(k): v for k, v in re.findall(r"<div><dt>(.*?)</dt><dd>(.*?)</dd></div>", h, re.S)}
    lines = t.splitlines()

    def want(label, value, where="page"):
        have = text_of(rows[label]) if label in rows else None
        if have != value:
            errs.append(f"{rid}: its {where} shows {label!r} as {str(have)[:40]!r}, not {str(value)[:40]!r} as its data gives it")
    tested, m, o, src = r["tested_on"], r.get("method") or {}, r["outcome"], r["source"]
    want("What", tested["description"])
    if tested.get("sample_size") is not None:
        n = f"{tested['sample_size']:,}" + (f" {tested['sample_unit']}" if tested.get("sample_unit") else "")
        want("Sample", n)
        if f"Sample: {tested['sample_size']}" + (f" {tested['sample_unit']}" if tested.get("sample_unit") else "") not in lines:
            errs.append(f"{rid}: its text does not give the sample as its data does")
    for label, field, line in (("How", "description", "Method"), ("Design", "design", "Design")):
        if m.get(field):
            want(label, m[field])
            if f"{line}: {m[field]}" not in lines:
                errs.append(f"{rid}: its text does not give the {label.lower()} as its data does")
    want("Result", o["description"])
    if f"What happened: {o['description']}" not in lines:
        errs.append(f"{rid}: its text does not give what happened as its data does")
    if r["dates"].get("result") and src["name"] == "ClinicalTrials.gov":
        want("Ended", shown_date(r["dates"]["result"]) + " the registry's completion date")
        if f"Ended: {r['dates']['result']} (the registry's completion date)" not in lines:
            errs.append(f"{rid}: its text does not give the end date as its data does")
    want("Source's own ID", src["record_id"])
    want("Source's terms", src["licence"])
    want("Taken on", shown_date(src["retrieved"]))
    scope = text_of(rows.get("Would it fail elsewhere too?", "")).split("the source")[0].split("as the")[0].strip()
    if not text_of(rows.get("Would it fail elsewhere too?", "")).startswith(SHOWN_SCOPE[r["transferability"]["scope"]]):
        errs.append(f"{rid}: its page's 'Would it fail elsewhere too?' is not {SHOWN_SCOPE[r['transferability']['scope']]!r}")
    if not any(x.startswith(f"Would it fail elsewhere too: {r['transferability']['scope']} (") for x in lines):
        errs.append(f"{rid}: its text's 'Would it fail elsewhere too' is not its data's {r['transferability']['scope']}")
    aim = (src.get("original_labels") or {}).get("briefSummary")
    if aim:
        q = re.search(r"<dt>What it set out to do, in the source&#x27;s words</dt><dd><blockquote>(.*?)</blockquote>", h, re.S)
        if not q or html.unescape(q.group(1)) != re.sub(r"\\([\[\]*_<>~^])", r"\1", aim):
            errs.append(f"{rid}: its page does not give the source's aim in the source's words")
    want("Version", version_row(r, HISTORY_LINES.get(rid, [])))
    if r["content_hash"] not in rows.get("Content hash", ""):
        errs.append(f"{rid}: its page does not give its content hash")
    cite = re.search(r'<p class="cite">(.*?)</p>', h, re.S)
    own = (f"DeepFind ({max(r['dates']['added'], r['dates'].get('updated') or '')[:4]}). Record {rid}, version {r['version']}"
           + (" (withdrawn)" if r.get("status") == "withdrawn" else "") + f": {r['summary']} {r['url']}/v{r['version']}")
    if not cite or text_of(cite.group(1)) != re.sub(r"\s+", " ", own):
        errs.append(f"{rid}: its page's citation is not the record's own (ID, version, summary, address)")
    # the rest of the text, line by line, and the rest of the page's rows (eighth blind read, A-92: twenty text lines and
    # six page rows, and render.py dropping a record's last keyword, passed every check)
    def label(v):
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    want_lines = [f"Record {rid}, version {r['version']}, {r['status']}", f"Tested on: {tested['description']}",
                  f"- source's own ID: {src['record_id']}", f"- source's terms: {src['licence']}",
                  f"- taken on: {src['retrieved']}", f"Added: {r['dates']['added']}", f"Content hash: {r['content_hash']}",
                  f"Work done by: {r['performed_by']}"]
    if src.get("url"):
        want_lines.append(f"- link: {src['url']}")
    if r.get("field"):
        want_lines.append(f"Field: {r['field']}")
    if r.get("tags"):
        want_lines.append(f"Keywords: {'; '.join(r['tags'])}")
    for e in r.get("entities", []):
        want_lines.append(f"Entity: {e['name']} ({e['type']}" + (f", {e['id']})" if e.get("id") else ")"))
    for k, u in (r.get("links") or {}).items():
        # a trial's paper: the page and the text both say what the link is, not the field's name (24 Dec 2026)
        want_lines.append(f"- {'Where this result is written up' if k == 'report' else k.replace('_', ' ').capitalize()}: {u}")
    for x in want_lines:
        if x not in lines:
            errs.append(f"{rid}: its text does not have the line {x[:70]!r} its data gives")
    for k, v in ((src.get("original_labels") or {}).items()):
        if f"- source label {k}: {label(v)}" not in t:
            errs.append(f"{rid}: its text does not give the source's label {k} as its data does")
    if not any(x.startswith(f"Licence: {r['record_licence']} (") for x in lines):
        errs.append(f"{rid}: its text does not give its licence as its data does")
    if not any(x.startswith("Deposited by: ") and r["depositor"]["name"] in x for x in lines):
        errs.append(f"{rid}: its text does not name its depositor as its data does")
    want("Field", r.get("field")) if r.get("field") else None
    want("Work done by", SHOWN_PERFORMED_BY[r["performed_by"]])
    kw = re.search(r"<dt>Keywords</dt><dd><ul class=\"tags\">(.*?)</ul>", h, re.S)
    if r.get("tags") and (not kw or [html.unescape(x) for x in re.findall(r"<li>(.*?)</li>", kw.group(1))] != r["tags"]):
        errs.append(f"{rid}: its page's keywords are not its data's")
    shown_ents = [(text_of(n), text_of(i)) for n, i in re.findall(r"<div><dt>(?:Condition|Drug|Device|Method|Biological|"
                  r"Gene|Organism|Other|Behaviour|Procedure|Protein|Model|Dataset|Material|Software)</dt><dd>(.*?)(?:<small>(.*?)</small>)?</dd></div>",
                  (re.search(r"<h2>Subject</h2>.*?(?=<h2>)", h, re.S) or [""])[0], re.S)]      # "Model" also heads the writer's row
    if shown_ents != [(e["name"], e.get("id") or "") for e in r.get("entities", [])]:
        errs.append(f"{rid}: its page's entities are not its data's")
    if src.get("url") and f'<dt>Link</dt><dd><a href="{html.escape(src["url"])}">' not in h:
        errs.append(f"{rid}: its page's Link row is not its source's address")
    codes = re.search(r"<dt>The source&#x27;s own codes</dt><dd><ul>(.*?)</ul>", h, re.S)
    shown_codes = dict((html.unescape(k), html.unescape(v)) for k, v in
                       re.findall(r"<li><code>(.*?)</code>: <code>(.*?)</code></li>", codes.group(1) if codes else "", re.S))
    for k, v in (src.get("original_labels") or {}).items():
        if k in shown_codes and shown_codes[k] != label(v):
            errs.append(f"{rid}: its page shows the source's code {k} as {shown_codes[k][:30]!r}, not its data's")
    # the summary, and for a listed record the note of its known problem (A-91: no machine channel said it)
    verb = known_verb(known)
    want_d = (f"Version {r['version']}, since corrected: " if earlier else "") + r["summary"] + (f" Known problem, listed at {SITE}/known-problems.json." +
                             (f" Its answer {verb} unclear, not yes." if any(k.get("answer_if_confirmed") for k in known)
                              else "") if known else "")
    for meta in ('name="description"', 'property="og:description"'):
        mm = re.search(rf'<meta {meta} content="(.*?)">', h, re.S)
        if not mm or html.unescape(mm.group(1)) != want_d:
            errs.append(f"{rid}: its {meta.split(chr(34))[1]} is not its summary with its known problem, if any")
    ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', h, re.S)
    ld = json.loads(ld.group(1)) if ld else {}
    if ld.get("license") != SHOWN_LICENCE.get(r["record_licence"]) or ld.get("dateCreated") != r["dates"]["added"] or \
            ld.get("version") != r["version"] or ld.get("description") != want_d:
        errs.append(f"{rid}: its JSON-LD licence, date, version or description is not its data's")
    # the known problems the store lists for it, on its page and in its text, with the answer the format gives
    note = re.search(r'<p class="note known"><strong>Known problem\.</strong> (.*?)</p>', h, re.S)
    if known:
        body = html.unescape(note.group(1)) if note else ""
        txt = next((x for x in lines if x.startswith("Known problem: ")), "")
        for k in known:
            if k["says"] not in body or k["says"] not in txt:
                errs.append(f"{rid}: its page or text does not give the known problem the store lists for it")
                break
        a = {k.get("answer_if_confirmed") for k in known} - {None}
        if a:
            want_a = f'Its answer to "Does it count against the claim?" {verb} "{sorted(a)[0].capitalize()}"'
            # on the page and in the text (A-91: the text's sentence could be dropped unseen); "is" where a class says
            # the answer is, "may be" where it says only if (A-96)
            if want_a not in body or want_a not in txt:
                errs.append(f"{rid}: its page or text does not say the answer {verb} {sorted(a)[0]}, as the store lists it")
        # the version a fix would bring is the next one (A-96: "a version 2" on two records already at version 2)
        nxt = f"the record gets version {r['version'] + 1}, with this version kept"
        if nxt not in body or nxt not in txt:
            errs.append(f"{rid}: its page or text does not name version {r['version'] + 1} as the one a fix would bring")
    elif note or any(x.startswith("Known problem: ") for x in lines):
        errs.append(f"{rid}: its page or text gives a known problem the store does not list")
    return errs


def known_verb(known: list) -> str:
    """how a listed record's answer is said, read from the store's own classes: "is" when a class says the answer is
    unclear outright, "may be" when it says so only if something holds (the check's own reading, not the builder's)"""
    for k in known:
        if not k.get("answer_if_confirmed"):
            continue
        clause = [x for x in re.split(r"[.:;]\s", k["says"]) if "answer is" in x]
        if clause and " if " not in f" {clause[-1]} ":
            return "is"
    return "may be"


def lookup_reasons() -> set:
    """Every reason api/lookup.py can give: the fifth argument of each reply() and the values of its verdict table."""
    tree = ast.parse((HERE / "api" / "lookup.py").read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "reply" and len(node.args) >= 5 \
                and isinstance(node.args[4], ast.Constant):
            out.add(node.args[4].value)
        if isinstance(node, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "check" for k in node.keys):
            out |= {v.value for v in node.values if isinstance(v, ast.Constant)}
    return out


def check_machine_files(out: Path, stored: dict) -> list[str]:
    errs = []

    def exists(path: str) -> bool:
        path = path.split("#")[0].split("?")[0]
        if path in ("/lookup", "/search", "/search.json", "/mcp"):      # the functions answer these (vercel.json)
            return True
        if path == "/":
            return (out / "index.html").is_file()
        p = out / path.lstrip("/")
        return p.is_file() or (p.with_suffix(".html").is_file() if not p.suffix else False) or (p / "index.html").is_file()

    # robots.txt, read as a crawler reads it (RFC 9309, Google's longest match), for every file the site serves (A-96: a
    # check that compared the file to a copy of the builder's text let Allow: /r/*/versions.json outweigh a listed
    # record's own line). Closed (Web, 5 Dec 2026, 15:56): every crawler asked to stay out of everything. Open (Web, 6 Dec
    # 2026, 16:36 and 17:45): every page may be read, the pages DeepFind doubts saying noindex themselves; the files that
    # carry no such mark may not be: every earlier version's data and text, a listed record's data, text and version list,
    # and the bulk file while any record is listed. The words are approved in site-text.txt.
    robots = (out / "robots.txt").read_text(encoding="utf-8") if (out / "robots.txt").is_file() else ""
    rules, agents = robots_rules(robots)
    if agents != ["*"]:
        errs.append(f"robots.txt: names the crawlers {agents}, not one group for every crawler")
    if not launch_open():
        if robots != "User-agent: *\nDisallow: /\n":
            errs.append("robots.txt: crawlers are closed (launch.json) but it is not exactly every crawler asked to stay out")
    else:
        if not robots.endswith(f"\nSitemap: {SITE}/sitemap.xml\n"):
            errs.append("robots.txt: does not end by naming the sitemap")
        held = listed_ids(out)
        wrong = []
        for path in served_paths(out):
            m = re.fullmatch(r"/r/(DF\d{12})(/v\d+\.(?:json|txt)|\.(?:json|txt)|/versions\.json)?", path)
            if m and m.group(2) and m.group(2).startswith("/v") and m.group(2) != "/versions.json":
                want = False                                  # an earlier version's data or text
            elif m and m.group(1) in held and m.group(2):
                want = False                                  # a listed record's data, text or version list
            elif path.startswith("/bulk/deepfind-records.jsonl"):
                want = not held
            else:
                want = True
            # every reading agrees (A-97): RFC 9309's longest match (Google, crawler-commons), Python's own parser, and
            # the first match of the 1994 draft
            readings = {robots_allows(rules, path), robots_matched_length(rules, path), robots_first_match(rules, path)}
            if readings != {want}:
                wrong.append(f"{path} {'allowed' if not want else 'disallowed'} by a reading")
        if wrong:
            errs.append(f"robots.txt: {len(wrong)} addresses read wrong by a crawler, e.g. {wrong[:3]}")

    # the sitemap: exactly the site's pages and every issued record's page, each an address the site serves
    sm = out / "sitemap.xml"
    if not sm.is_file():
        errs.append("sitemap.xml: missing")
    else:
        import xml.etree.ElementTree as ET
        try:
            root = ET.fromstring(sm.read_bytes())
        except ET.ParseError as e:
            return errs + [f"sitemap.xml: not well-formed XML ({e})"]
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        if root.tag != ns + "urlset":
            errs.append("sitemap.xml: its root is not a sitemaps.org urlset")
        locs = [u.findtext(ns + "loc") or "" for u in root.findall(ns + "url")]
        listed = listed_ids(out)        # a listed record stays out of the sitemap until it is clean (Web, 6 Dec 2026)
        want = [SITE + p for p in SITE_PAGES] + [f"{SITE}/r/{rid}" for rid in sorted(stored) if rid not in listed]
        if locs != want:
            extra, gone = sorted(set(locs) - set(want)), sorted(set(want) - set(locs))
            errs.append(f"sitemap.xml: lists {len(locs)} addresses; want {len(want)} (extra {extra[:3]}, missing {gone[:3]})")
        for u in root.findall(ns + "url"):
            loc, mod = u.findtext(ns + "loc") or "", u.findtext(ns + "lastmod")
            if not loc.startswith(SITE + "/") or not exists(loc[len(SITE):] or "/"):
                errs.append(f"sitemap.xml: {loc} is not an address this site serves")
            m = re.fullmatch(re.escape(SITE) + r"/r/(DF\d{12})", loc)
            if m and m.group(1) in stored:
                d = stored[m.group(1)][1]["dates"]
                if mod != (d.get("updated") or d["added"]):
                    errs.append(f"sitemap.xml: {m.group(1)}'s lastmod is not the record's own date")
            elif mod is not None:
                errs.append(f"sitemap.xml: {loc} gives a lastmod no record decides")

    # llms.txt: the llmstxt.org layout, and every link either this site's (and served) or one of the two public repos
    lt = out / "llms.txt"
    if not lt.is_file():
        errs.append("llms.txt: missing")
    else:
        s = lt.read_text(encoding="utf-8")
        lines = s.splitlines()
        if not lines or lines[0] != "# DeepFind" or sum(1 for x in lines if re.match(r"# ", x)) != 1:
            errs.append("llms.txt: its first line is not its one H1, '# DeepFind'")
        first = next((x for x in lines[1:] if x.strip()), "")
        if not first.startswith("> "):
            errs.append("llms.txt: the H1 is not followed by its blockquote summary")
        allowed_off_site = {render_format_url(), "https://github.com/webspider999/deepfind-records"}
        for name, url in re.findall(r"\[([^\]]+)\]\(([^)\s]+)\)", s):
            if url.startswith(SITE):
                if not exists(url[len(SITE):] or "/"):
                    errs.append(f"llms.txt: links to {url}, which is not on the site")
            elif url not in allowed_off_site:
                errs.append(f"llms.txt: links to {url}, off this site and not one of DeepFind's public repos")
        sections = re.findall(r"(?m)^## (.+)$", s)
        if not sections:
            errs.append("llms.txt: no sections of links")
        # its Markdown as a parser reads it (A-83): the blockquote ends at a blank line; a link line is a list item at the
        # margin (indented, it becomes code or a nested list); under a section, nothing but its list
        quote = next((i for i, x in enumerate(lines) if x.startswith("> ")), None)
        if quote is not None and quote + 1 < len(lines) and lines[quote + 1].strip():
            errs.append("llms.txt: no blank line after the blockquote, so the next paragraph joins it")
        for i, x in enumerate(lines, start=1):
            if re.match(r"\s+[-*]?\s*\[", x):
                errs.append(f"llms.txt: line {i} is an indented link")
        part = s.split("\n## ", 1)[1] if "\n## " in s else ""
        for x in part.splitlines()[1:]:
            if x.strip() and not x.startswith("## ") and not x.startswith("- ["):
                errs.append(f"llms.txt: under a section, a line that is not a link in its list: {x[:60]!r}")
                break

    # the page for programs lists every answer the lookup gives, and nothing it does not
    api = out / "api.html"
    if not api.is_file():
        errs.append("api.html: missing (the page for programs, /api)")
    else:
        # every reason is a row of the table (the design's layout, D7)
        shown = set(re.findall(r'<th scope="row"><code>([a-z_]+)</code></th>', api.read_text(encoding="utf-8")))
        real = lookup_reasons()
        if shown != real:
            errs.append(f"api.html: lists the lookup's reasons {sorted(shown)}; the function gives {sorted(real)}")
    return errs


def served(out: Path, url: str) -> bool:
    """Whether this site serves an address (absolute on deepfind.com, or a path): a file, a page, the lookup, or an /r/
    address the lookup answers."""
    path = url[len(SITE):] if url.startswith(SITE) else url
    path = (path or "/").split("#")[0].split("?")[0]
    if path in ("/lookup", "/search", "/search.json", "/mcp", "/"):   # the lookup, the search and the connector (vercel.json)
        return path != "/" or (out / "index.html").is_file()
    p = out / path.lstrip("/")
    return (p.is_file() or (not p.suffix and p.with_suffix(".html").is_file()) or (p / "index.html").is_file()
            or current_version_address(out, path))


def current_version_address(out: Path, path: str) -> bool:
    """/r/<ID>/v<N> of a record's current version: the lookup sends it to /r/<ID> (round 5; check_answers holds that)"""
    m = re.fullmatch(r"/r/(DF\d{12})/v(\d+)(\.json|\.txt)?", path)
    f = out / "r" / f"{m.group(1)}.json" if m else None
    return bool(f and f.is_file() and json.loads(f.read_text(encoding="utf-8"))["version"] == int(m.group(2)))


def version_row(r: dict, ledger_lines: list) -> str:
    """what the page's Version row says (design request 41), by the check's own wording"""
    if r["version"] > 1:
        # an earlier version 2 or later (the first versions 3, 11 Dec 2026) is checked before the ledger lines are read;
        # its Version row is held in check_versions, so no line here is a mismatch, never a crash
        e = next((x for x in ledger_lines if x["version"] == r["version"]), None)
        if e is None:
            return f"{r['version']}, with no ledger line"
        w = f"{r['version']}, the current version, corrected on {shown_date(e['date'])}"
    else:
        w = "1, the first and current version"
    return w + ("" if r["status"] == "active" else f" · {r['status']}")


# Sentences in this repository's own docs that stop being true once any record has a version 2. L-docs-11 (6 Dec 2026):
# version serving shipped, and the README still said every record was at version 1; the pages are held by site-text.txt,
# the docs were held by nothing.
STALE_ONCE_CORRECTED = ("every record is at version 1", "no record has a second version", "no record has a version 2",
                        "serving earlier versions is not built", "earlier versions are not served")


def check_docs(stored: dict, here: Path = HERE) -> list[str]:
    """the repository's own docs say nothing a version 2 in the store has made false"""
    if not any(r.get("version", 1) > 1 for _, r in stored.values()):
        return []
    errs = []
    for name in ("README.md",):
        text = " ".join((here / name).read_text(encoding="utf-8").split()).lower()
        errs += [f"{name}: says {s!r}, but the store holds a record at version 2 (L-docs-11)"
                 for s in STALE_ONCE_CORRECTED if s in text]
    return errs


FIELD_WORDS_CHECK = {"summary": "the first line", "claim": "the claim tested", "counts_against_claim": "whether it counts "
                     "against the claim", "stop_reasons": "the stop reasons", "stop_reasons_by": "who read the stop reasons",
                     "failure_type": "the kind of failure", "failure_degree": "how bad the failure was", "failure_degree_by":
                     "who judged how bad", "transferability": "whether it would fail elsewhere", "tested_on": "what it was "
                     "tested on", "method": "the method", "outcome": "what happened", "confidence_tier": "the confidence",
                     "advice": "the advice", "tags": "the tags", "entities": "the entities named", "source": "where this "
                     "record came from", "links": "the links", "related": "the related records", "field": "the field",
                     "subject": "the subject"}


def check_versions(stored: dict, out: Path, store: Path, ledger: list) -> list[str]:
    """every earlier version served as kept, said to be earlier, kept out of search indexes and pointing to the current one;
    every record's versions.json its ledger lines; the current page linked to the version before it"""
    kpf = store / "known-problems.json"
    known_classes = list(json.loads(kpf.read_text(encoding="utf-8"))["classes"].values()) if kpf.is_file() else []
    errs = []
    by_id: dict = {}
    for e in ledger:
        by_id.setdefault(e["id"], []).append(e)
    # every versions.json says the same about; the first record's is approved in site-text.txt (A-96: an edited about,
    # "the plain address is always the first version", passed)
    abouts = {json.loads(f.read_text(encoding="utf-8")).get("about") for f in (out / "r").glob("DF*/versions.json")}
    if len(abouts) > 1:
        errs.append("versions.json: not every record's file says the same about")
    for rid, (p, r) in sorted(stored.items()):
        lines = by_id.get(rid, [])
        if [e["version"] for e in lines] != list(range(1, r["version"] + 1)):
            errs.append(f"{rid}: its ledger lines are not versions 1 to {r['version']}")
            continue
        vf = out / "r" / rid / "versions.json"
        if vf.is_file():
            doc = json.loads(vf.read_text(encoding="utf-8"))
            # every field of every version, from the ledger (A-95: material, addresses, dates, made_by, current and the
            # data link could each change unseen)
            want_v = []
            for e in lines:
                n = e["version"]
                at = f"{SITE}/r/{rid}" + ("" if n == r["version"] else f"/v{n}")
                want_v.append({"version": n, "address": at, "this_version": f"{SITE}/r/{rid}/v{n}", "data": at + ".json",
                               "content_hash": e["content_hash"],
                               "date": e["date"], "made_by": {"kind": "import", "name": e.get("mapper")},
                               "why": e.get("why"), "changed": e.get("changed"), "material": e.get("material"),
                               "current": n == r["version"]})
            if doc.get("id") != rid or doc.get("current_version") != r["version"] or doc.get("status") != r["status"] \
                    or doc.get("versions") != want_v:
                errs.append(f"{rid}: versions.json is not its ledger lines")
        else:
            errs.append(f"{rid}: no versions.json")
        # with-notes.json (A122-2): the store's record as it is, every known problem of the store's file, the answer note
        # exactly when a class says the answer may change, and the versions as versions.json gives them
        wf = out / "r" / rid / "with-notes.json"
        if not wf.is_file():
            errs.append(f"{rid}: no with-notes.json")
        else:
            w = json.loads(wf.read_text(encoding="utf-8"))
            kp = [c for c in known_classes if rid in c["ids"]]
            want_k = [{"says": c["says"], "answer_if_confirmed": c.get("answer_if_confirmed"), "found_by": c.get("found_by")}
                      for c in kp]
            unclear = [c for c in kp if c.get("answer_if_confirmed")]
            if w.get("record") != json.loads(p.read_text(encoding="utf-8")):
                errs.append(f"{rid}: with-notes.json does not hold the store's record as it is")
            got_k = [{k: x.get(k) for k in ("says", "answer_if_confirmed", "found_by")} for x in w.get("known_problems") or []]
            if got_k != want_k or not all(x.get("found_by_means") for x in w.get("known_problems") or []):
                errs.append(f"{rid}: with-notes.json does not give its known problems as the store lists them")
            if bool(w.get("answer_note")) != bool(unclear) or (unclear and f"`{unclear[0]['answer_if_confirmed']}`" not in w["answer_note"]):
                errs.append(f"{rid}: with-notes.json's answer note does not match its known problems")
            if vf.is_file() and w.get("versions") != json.loads(vf.read_text(encoding="utf-8"))["versions"]:
                errs.append(f"{rid}: with-notes.json's versions differ from versions.json")
            if w.get("credit") != f"DeepFind record {rid}, {SITE}/r/{rid}" or w.get("current_version") != r["version"] \
                    or w.get("cite_this_version") != f"DeepFind record {rid}, version {r['version']}, {SITE}/r/{rid}/v{r['version']}":
                errs.append(f"{rid}: with-notes.json's credit or version is wrong")
            # A125-1: the meaning of claim and tier travels with the record a program reads
            if "`claim` is the statement its attempt tested" not in (w.get("how_to_read") or "") \
                    or "not how strong its evidence is" not in (w.get("how_to_read") or ""):
                errs.append(f"{rid}: with-notes.json does not say what claim and confidence_tier mean")
        page = (out / "r" / f"{rid}.html").read_text(encoding="utf-8") if (out / "r" / f"{rid}.html").is_file() else ""
        # A125-2: the page robots.txt leaves open links the record with its known problems, in its head and its rows
        if f'<link rel="alternate" type="application/json" href="{SITE}/r/{rid}/with-notes.json"' not in page \
                or f'href="{SITE}/r/{rid}/with-notes.json">Data with notes</a>' not in page:
            errs.append(f"{rid}: its page does not link with-notes.json")
        if f'<link rel="version-history" href="{SITE}/r/{rid}/versions.json">' not in page:
            errs.append(f"{rid}: its page does not link its version history")
        if r["version"] > 1:
            if f'<link rel="predecessor-version" href="{SITE}/r/{rid}/v{r["version"] - 1}">' not in page:
                errs.append(f"{rid}: its page does not link the version before it")
            if 'id="versions"' not in page:
                errs.append(f"{rid}: its page has no Versions section")
            e = lines[-1]
            if e.get("material") and f"<strong>Corrected on " not in page:
                errs.append(f"{rid}: a correction of what a reader concludes is not said under its first line")
            if not e.get("material") and "<strong>Corrected on " in page:
                errs.append(f"{rid}: says it was corrected in what a reader concludes, but its ledger says not")
            # the note under the first line says the ledger's date, this version and every field changed, no more
            # (A-96: a field dropped from it, or another date and "version 3", passed; only the text was held)
            if e.get("material"):
                words = {FIELD_WORDS_CHECK.get(f, f.replace("_", " ")) for f in e.get("changed") or []}
                nm = re.search(r'<p class="note corrected"><strong>Corrected on <time datetime="([^"]+)">[^<]*</time>\.'
                               r'</strong> This is version (\d+)\. Changed: (.*?)\. <a ', page, re.S)
                if not nm or nm.group(1) != e["date"] or int(nm.group(2)) != r["version"] \
                        or {plain_change(x) for x in html.unescape(nm.group(3)).split("; ")} != words:
                    errs.append(f"{rid}: its correction note does not give the ledger's date, its version and every field "
                                "changed")
            # the Versions section's versions and dates are the ledger's, newest first (A-97: a date changed passed)
            if re.findall(r'<li><b>Version (\d+)</b>[^<]*(?:<[^>]*>[^<]*)*?<time datetime="([^"]+)">', page) != \
                    [(str(x["version"]), x["date"]) for x in reversed(lines)]:
                errs.append(f"{rid}: its Versions section's versions and dates are not its ledger's")
            # the Versions section's reasons are the ledger's, newest first (A-95: a reason swapped or removed passed)
            got = [html.unescape(x) for x in re.findall(r"<p class='why'>(.*?)</p>", page, re.S)]
            want_w = [x.get("why") or "" for x in reversed(lines[1:])] + ["The first version."]
            if got != want_w:
                errs.append(f"{rid}: its Versions section's reasons are not its ledger's")
            # the text file says what the page says (A-95: the "Corrected on" line dropped from the text passed)
            txt = (out / "r" / f"{rid}.txt").read_text(encoding="utf-8") if (out / "r" / f"{rid}.txt").is_file() else ""
            words = [FIELD_WORDS_CHECK.get(f, f.replace("_", " ")) for f in e.get("changed") or []]
            def changed_in(x):
                m = re.match(r"Corrected on [^:]+: this is version \d+\. Changed: (.*?)\. Why: ", x)
                return {plain_change(y) for y in m.group(1).split("; ")} if m else set()
            if e.get("material") and not any(
                    x.startswith(f"Corrected on {e['date']}: this is version {r['version']}. Changed: ")
                    and x.endswith(f"Why: {e.get('why') or ''}") and changed_in(x) == set(words) for x in txt.splitlines()):
                errs.append(f"{rid}.txt: does not say when and why it was corrected, and what changed, as its ledger does")
        for k in range(1, r["version"]):
            kept = store / "versions" / f"{int(rid[2:12]) // 1000:07d}" / rid / f"v{k}.json"
            vj, vh, vt = (out / "r" / rid / f"v{k}.{x}" for x in ("json", "html", "txt"))
            if not kept.is_file() or not vj.is_file() or vj.read_bytes() != kept.read_bytes():
                errs.append(f"{rid}/v{k}.json: not the store's kept version byte for byte")
                continue
            old = json.loads(kept.read_text(encoding="utf-8"))
            h = vh.read_text(encoding="utf-8") if vh.is_file() else ""
            t = re.search(r"<title>(.*?)</title>", h, re.S)
            if not t or not html.unescape(t.group(1)).startswith(f"Version {k}, since corrected: "):
                errs.append(f"{rid}/v{k}: its title does not start 'Version {k}, since corrected:'")
            follow = "follow" if launch_open() else "nofollow"
            if f'<meta name="robots" content="noindex, {follow}">' not in h or 'rel="canonical"' in h:
                errs.append(f"{rid}/v{k}: an earlier version is not noindex, {follow} with no canonical link")
            if "<strong>An earlier version.</strong>" not in h or f'<link rel="latest-version" href="{SITE}/r/{rid}">' not in h:
                errs.append(f"{rid}/v{k}: does not say it is an earlier version and where the current one is")
            h1 = re.search(r"<h1>(.*?)</h1>", h, re.S)
            if not h1 or html.unescape(h1.group(1)) != old["summary"]:
                errs.append(f"{rid}/v{k}: its first line is not that version's summary")
            tl = vt.read_text(encoding="utf-8").splitlines() if vt.is_file() else [""]
            if tl[0] != old["summary"] or not any(x.startswith(f"An earlier version: this is version {k} of {rid}.") for x in tl):
                errs.append(f"{rid}/v{k}.txt: does not open with that version's summary and say it is an earlier version")
            # what changed since, in the page's words, from the ledger (A-95: "Changed since" edited passed)
            since = [FIELD_WORDS_CHECK.get(f, f.replace("_", " ")) for x in lines if x["version"] > k for f in x.get("changed") or []]
            note = next((x for x in tl if x.startswith(f"An earlier version: this is version {k} of {rid}.")), "")
            if not all(w in note for w in since) or not all(w in h for w in (html.escape(w, quote=True) for w in since)):
                errs.append(f"{rid}/v{k}: does not name every field changed since, as its ledger does")
            # and no other (A-97: "the claim tested" added where it had not changed passed)
            shown_t = re.search(r"Changed since: (.*?)\.$", note)
            shown_h = re.search(r"Changed since: (.*?)\.</p>", h, re.S)
            if not shown_t or {plain_change(x) for x in shown_t.group(1).split("; ")} != set(since) or not shown_h \
                    or {plain_change(x) for x in html.unescape(shown_h.group(1)).split("; ")} != set(since):
                errs.append(f"{rid}/v{k}: names a field as changed since that its ledger does not")
            # which version is current, on the page and in the text (A-96: "version 2 is the current one" edited passed)
            cur_h = (f'It has been corrected: version {r["version"]} is the current one, at <a href="{SITE}/r/{rid}">'
                     f'{SITE}/r/{rid}</a>.')
            cur_t = f"It has been corrected: version {r['version']} is the current one, at {SITE}/r/{rid}."
            if cur_h not in h or cur_t not in note:
                errs.append(f"{rid}/v{k}: does not say version {r['version']} is the current one, at the record's address")
            # every row of the earlier version's page and text, held to that version's own fields as a record's are
            # (A-96: its text's claim row made "was shown safe" passed); its Version row is held here
            errs += [x.replace(f"{rid}:", f"{rid}/v{k}:", 1) for x in check_rows(old, h, "\n".join(tl), [], earlier=True)
                     if "'Version'" not in x]
            if f"Claim tested: {old['claim']}" not in tl:
                errs.append(f"{rid}/v{k}.txt: does not give the claim tested as that version's data does")
            vrow = re.search(r"<div><dt>Version</dt><dd>(.*?)</dd></div>", h, re.S)
            if not vrow or text_of(vrow.group(1)) != f"{k}, an earlier version, since corrected":
                errs.append(f"{rid}/v{k}: its Version row does not say it is version {k}, an earlier version")
            # its structured data describes this version at its own address, part of the record (A-95: all 66 gave the
            # current record's @id, url and files with version 1's words)
            vurl = f"{SITE}/r/{rid}/v{k}"
            ld = re.search(r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>', h, re.S)
            try:
                d = json.loads(ld.group(1)) if ld else {}
            except ValueError:
                d = {}
            if d.get("@id") != vurl or d.get("url") != vurl or d.get("version") != k \
                    or [x.get("contentUrl") for x in d.get("distribution", [])] != [vurl + ".json", vurl + ".txt"] \
                    or (d.get("isPartOf") or {}).get("@id") != f"{SITE}/r/{rid}" \
                    or d.get("description") != f"Version {k}, since corrected: {old['summary']}" \
                    or not str(d.get("name", "")).startswith(f"Version {k}, since corrected: "):
                errs.append(f"{rid}/v{k}: its structured data does not describe version {k} at its own address")
            # its cite line names this version and its own address (A-95: a v1 cite made /v2 passed)
            cite = re.search(r'<p class="cite">(.*?)</p>', h, re.S)
            if not cite or f"Record {rid}, version {k}:" not in html.unescape(cite.group(1)) \
                    or not html.unescape(cite.group(1)).rstrip().endswith(vurl):
                errs.append(f"{rid}/v{k}: its cite line does not name version {k} and its own address")
            # its Versions section carries the same reasons
            if re.findall(r'<li><b>Version (\d+)</b>[^<]*(?:<[^>]*>[^<]*)*?<time datetime="([^"]+)">', h) != \
                    [(str(x["version"]), x["date"]) for x in reversed(lines)]:
                errs.append(f"{rid}/v{k}: its Versions section's versions and dates are not its ledger's")
            gotv = [html.unescape(x) for x in re.findall(r"<p class='why'>(.*?)</p>", h, re.S)]
            if gotv != [x.get("why") or "" for x in reversed(lines[1:])] + ["The first version."]:
                errs.append(f"{rid}/v{k}: its Versions section's reasons are not its ledger's")
    return errs


def check_answers(out: Path, stored: dict, ledger: list, mod, nrr, store: Path) -> list[str]:
    """What the machine files and the pages for programs promise, held to what the site and the lookup do (A-83, 5 Dec
    2026: the blind read found an ID check that let seven second spellings of issued IDs through, statuses the pages
    misstated, a judge named by the wrong field, and figures and links no check read)."""
    errs: list[str] = []
    sys.path.insert(0, str(HERE))
    try:
        import build
    finally:
        sys.path.remove(str(HERE))
    recs = [r for _, r in sorted(stored.values(), key=lambda x: x[1]["id"])]
    numbers = sorted(x["number"] for x in ledger)
    canonical = {x["number"]: x["id"] for x in ledger}

    # 1. every check pair of every issued number: only the issued ID itself is valid and issued, and the format agrees
    for k in numbers:
        for cd in range(100):
            x = f"DF{k:010d}{cd:02d}"
            want = x == canonical[k]
            if mod.valid(x) != want or mod.issued(x) != want or nrr.id_valid(x) != want:
                errs.append(f"{x}: valid {mod.valid(x)}, issued {mod.issued(x)}, format {nrr.id_valid(x)}; only "
                            f"{canonical[k]} is running number {k}")
                break
        else:
            continue
        break

    # 2. every reason the pages list, in every place and form, as the function answers it
    # the probes ask for version 2 as a version that does not exist: a record still at version 1 (round 5, 6 Dec 2026)
    first = next((r["id"] for r in recs if r["version"] == 1), recs[0]["id"])
    wrong = next(first[:-1] + str(d) for d in range(10) if not nrr.id_valid(first[:-1] + str(d)))
    draft = nrr.id_make(9_000_000_001)
    unissued = nrr.id_make(max(numbers) + 1)
    reserved = sorted(mod.EXAMPLES)[0]
    asks = {"not_an_id": "hello", "fails_check_digits": wrong, "draft_id": draft, "never_issued": "DF000000000098",
            "reserved_not_issued": reserved, "not_issued": unissued}
    listed = {k: (a, b) for k, a, b, _ in build.REASONS}
    # the answers whose id is null, as the /api page and llms.txt list them, are the ones the lookup gives null (A-90:
    # two_versions was listed after it began giving the ID)
    said = re.search(r"null for ((?:`[a-z_]+`(?:, | and )?)+)\)", build.ID_FIELD)
    if not said or set(re.findall(r"`([a-z_]+)`", said.group(1))) != set(NULL_ID):
        errs.append(f"build.ID_FIELD: the answers it says have a null id are not {sorted(NULL_ID)}, as the lookup gives them")
    if set(listed) != set(asks) | {"no_such_version", "not_served", "two_ids", "two_versions", "unknown_form"}:
        errs.append(f"build.REASONS: {sorted(listed)} are not the reasons this check knows how to ask for")
    types = {"": "text/html", "json": "application/json", "txt": "text/plain"}

    def ask(reason: str, place: str, ext: str) -> tuple[int, str, dict | None]:
        e = f".{ext}" if ext else ""
        if reason in asks:
            q = f"/lookup?id={asks[reason]}{e}" if place == "lookup" else f"/r/{asks[reason]}{e}"
        elif reason == "no_such_version":
            q = f"/lookup?id={first}/v2{e}" if place == "lookup" else f"/r/{first}/v2{e}"
        elif reason == "not_served":
            q = f"/r/{first}{e}"
        elif reason == "two_ids":
            other = next(r["id"] for r in recs if r["id"] != first)
            q = f"/lookup?id={first}{e}&id={other}{e}" if place == "lookup" else f"/r/{first},{other}{e}"
        elif reason == "unknown_form":
            q = f"/lookup?id={first}.xml{e}" if place == "lookup" else f"/r/{first}.xml{e}"
        else:
            q = f"/lookup?id={first}/v1{e}&id={first}/v2{e}" if place == "lookup" else f"/r/{first}/v1/v2{e}"
        st, hd, body = mod.answer(q)
        # a Python expression left unformatted in an answer (5 Dec 2026: a string that lost its f printed
        # "{html.escape(head)}" on every page answer, and the text was approved with it)
        if re.search(rb"\{[a-z_]+(?:\.[a-z_]+)*\(", body or b""):
            errs.append(f"api/lookup.py: the answer to {q} shows an unformatted Python expression")
        data = json.loads(body) if ext == "json" and body else None
        return st, hd.get("Content-Type", ""), data

    for reason, (at_lookup, under_r) in listed.items():
        for place, want in (("lookup", at_lookup), ("r", under_r)):
            if want is None:
                continue
            for ext in ("", "json", "txt"):
                st, ctype, data = ask(reason, place, ext)
                where = f"{reason} at {'/lookup' if place == 'lookup' else '/r/'}{' as .' + ext if ext else ''}"
                if st != want:
                    errs.append(f"api/lookup.py: {where} answers HTTP {st}; the pages say {want}")
                if not ctype.startswith(types[ext]):
                    errs.append(f"api/lookup.py: {where} answers {ctype or 'nothing'}, not {types[ext]}")
                if ext == "json" and data is not None:
                    if data.get("reason") != reason:
                        errs.append(f"api/lookup.py: {where} gives reason {data.get('reason')!r}")
                    if (data.get("id") is None) != (reason in NULL_ID):
                        errs.append(f"api/lookup.py: {where} gives id {data.get('id')!r}; the pages say otherwise")
                    # found is true whenever the ID is issued (A-87): the probes ask these three with an issued ID
                    if data.get("found") != (reason in ("no_such_version", "not_served", "unknown_form", "two_versions")):
                        errs.append(f"api/lookup.py: {where} gives found {data.get('found')!r}; the pages say otherwise")

    # 2b. an issued ID as it sits in prose or a citation goes to its record (A-84), in every place and form
    for wrap in ("{}.", "{},", '"{}"', "({})", "<{}>", "DeepFind {}", "DeepFind record {}", "<https://deepfind.com/r/{}>",
                 "\u201c{}\u201d", "{}/V1", "Is this real? {}", "Note #2: {}", "`{}`", "[{}](https://deepfind.com/r/{})",
                 "ID: {}", "{} version 1"):
        for ext in ("", ".json", ".txt"):
            x = (wrap.format(first, first) + ext if any(w in wrap for w in ("V1", "](", "version"))
                 else wrap.format(first + ext))
            for q in (f"/lookup?id={quote(x, safe='')}", f"/r/{quote(x, safe='/:@')}"):   # as a browser sends them
                st, hd, _ = mod.answer(q)
                if st != 302 or hd.get("Location") != f"/r/{first}{ext}":
                    errs.append(f"api/lookup.py: {q} answers {st} {hd.get('Location', '')}, not a redirect to /r/{first}{ext}")
    # a version other than 1, however it is asked for, is never served as version 1 (A-86)
    for spelt in ("/v2", "@v2", "v2", " version 2", ", version 2", "/version/2", "/versions/2", "?v=2", "-v2", " (v2)", "/2",
                  "/v-1", "/v1e3", "/v1.1", "/vv2"):
        for ext in ("", ".json"):
            st, hd, _ = mod.answer("/lookup?id=" + quote(first + spelt + ext))
            if st != 404:
                errs.append(f"api/lookup.py: {first}{spelt}{ext} answers {st} {hd.get('Location', '')}, not 'no such version'")
        # what the pages say of the statuses and of `id` is said from REASONS, the list just checked against the function
    for name, want in (("llms.txt", build.statuses_md()), ("api.html", build.code(build.statuses_md())),
                       ("llms.txt", build.ID_FIELD), ("api.html", build.code(build.ID_FIELD))):
        f = out / name
        have = f.read_text(encoding="utf-8") if f.is_file() else ""
        if name.endswith(".html"):                     # /api lays a long answer out one sentence to a paragraph (D7)
            have, want = text_of(have), text_of(want)
        if f.is_file() and want not in have:
            errs.append(f"{name}: does not give the lookup's statuses and fields as build.REASONS has them")
    # what the issued records say about their claims (A-84), on every page that says what the library holds
    build.set_ledger(store)
    line = build.verdicts(recs)
    # people's pages lay the same facts out in parts (L-10dec-4): build.holdings_blocks(), from the same ledger
    blocks = build.holdings_blocks(recs)
    for name, want in (("llms.txt", line), ("api.html", build.code(line)), ("bulk/index.html", build.code(line)),
                       ("index.html", build.blocks_html(blocks, "h3")), ("r/index.html", build.blocks_html(blocks[1:], "h3"))):
        f = out / name
        if f.is_file() and want not in f.read_text(encoding="utf-8"):
            errs.append(f"{name}: does not say what the records say about their claims (build.verdicts)")
    counted = collections.Counter(r["counts_against_claim"] for r in recs)
    # a run's figures in that line are the store's own (ledger/runs.json), read here apart from build.verdicts
    ledger_lines = [json.loads(x) for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    runs_file = store / "ledger" / "runs.json"
    for r in (json.loads(runs_file.read_text(encoding="utf-8"))["runs"] if runs_file.is_file() else []):
        if r["run"] not in {e.get("run") for e in ledger_lines}:
            continue
        figures = (r["trials_read"], r["records"], r["counts_against_claim"]["yes"]) + \
            tuple(s["records"] for s in r.get("selection", [])[1:])     # and how the issued ones were chosen (L-page-36)
        if r["mapper"].rsplit(" ", 1)[-1] in line and not all(f"{x:,}" in line for x in figures):
            errs.append(f"build.verdicts: run {r['run']}'s figures are not as ledger/runs.json gives them {figures}")
        if len({e["id"] for e in ledger_lines if e.get("run") == r["run"]}) > r["counts_against_claim"]["yes"] and set(counted) == {"yes"}:
            errs.append(f"ledger/runs.json: run {r['run']} issued more records counting against their claim than it made")
    # the count of issued records with a known problem is the store's file's own
    kp_file = store / "known-problems.json"
    if kp_file.is_file():
        n_known = json.loads(kp_file.read_text(encoding="utf-8"))["records_with_a_known_problem"]
        said = re.search(r"found a problem in ([\d,]+) of the ([\d,]+)", line)
        # 20 Dec 2026 (L-site-null-3): the classes check trial records, so the count is of those
        base = len([r for r in recs if r["source"]["name"] == "ClinicalTrials.gov"])
        if n_known and (not said or (int(said.group(1).replace(",", "")), int(said.group(2).replace(",", ""))) != (n_known, base)):
            errs.append(f"build.verdicts: does not say that {n_known} of the {base} have a known problem, as "
                        "known-problems.json lists them")
    if line.startswith("Every record so far was issued counting against its claim") and set(counted) != {"yes"}:
        errs.append("build.verdicts: says every record counts against its claim; the store says otherwise")

    # the format the store's own workflows check with is the one the site is built with (third blind read, 5 Dec 2026)
    lock = dict(re.findall(r"(?m)^([A-Z_]+)=(\S+)$", (Path(__file__).resolve().parent / "site.lock").read_text(encoding="utf-8")))
    for wf in sorted((store / ".github" / "workflows").glob("*.yml")):
        for ref in re.findall(r"(?m)^\s+ref: ([0-9a-f]{40})$", wf.read_text(encoding="utf-8")):
            if ref != lock.get("FORMAT_COMMIT"):
                errs.append(f"store {wf.name}: checks with format {ref[:7]}; the site is built with {lock.get('FORMAT_COMMIT', '?')[:7]}")
    # the list of snapshots: each row's day is the one its four addresses name, and its count is the ledger's for that day
    # (2 Jan 2027: the first was made; until then this refused a promised date that had passed)
    import datetime
    bulk = (out / "bulk" / "index.html").read_text(encoding="utf-8") if (out / "bulk" / "index.html").is_file() else ""
    dates = [json.loads(x)["date"] for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines()
             if x.strip() and json.loads(x)["event"] == "issued"]
    at = "https://github.com/webspider999/deepfind-records/releases"
    rows = re.findall(r'<li><div class="sn"><b>([^<]*)</b> <span>([\d,]+) records</span></div> <div class="sl">(.*?)</div></li>', bulk)
    if bulk and not rows or "not made yet" in bulk or "No snapshot has been made" in bulk or bulk.count('<div class="sn">') != len(rows):
        errs.append("bulk/index.html: its list of snapshots is missing, or has a row that is not a snapshot made")
    for day_, count_, links in rows:
        try:
            iso = datetime.datetime.strptime(day_, "%d %B %Y").date().isoformat()
        except ValueError:
            errs.append(f"bulk/index.html: its snapshot row's day {day_!r} is not a date")
            continue
        name = f"{at}/download/snapshot-{iso}/"
        if re.findall(r'href="([^"]*)"', links)[:4] != [f"{name}deepfind-records-{iso}.jsonl", f"{name}deepfind-records-{iso}.jsonl.sha256",
                                                        f"{name}manifest.json", f"{at}/tag/snapshot-{iso}"]:
            errs.append(f"bulk/index.html: the snapshot row of {day_} does not lead to that day's snapshot")
        if int(count_.replace(",", "")) != sum(d <= iso for d in dates):
            errs.append(f"bulk/index.html: the snapshot row of {day_} says {count_} records; the ledger had issued {sum(d <= iso for d in dates):,}")
    # /where-to-publish: the day its list was last checked is shown, every entry says the same day, and it is rechecked
    # at least every six months (Web, 6 Dec 2026)
    sys.path.insert(0, str(HERE))
    try:
        import publish
    finally:
        sys.path.remove(str(HERE))
    wp = (out / "where-to-publish.html").read_text(encoding="utf-8") if (out / "where-to-publish.html").is_file() else ""
    shown = publish.day(publish.CHECKED)
    if f"Last checked on {shown}," not in wp:
        errs.append(f"where-to-publish.html: does not show the day its list was last checked ({shown})")
    if set(re.findall(r"Checked open on ([^<]*)<", wp)) - {shown}:
        errs.append(f"where-to-publish.html: an entry says it was checked on another day than {shown}")
    age = (datetime.datetime.now(datetime.timezone.utc).date() - publish.CHECKED).days
    if age > publish.RECHECK_DAYS:
        errs.append(f"where-to-publish.html: its list was last checked {age} days ago, on {shown}; recheck every entry "
                    f"(at least every {publish.RECHECK_DAYS} days) and move publish.CHECKED")
    # the format's schema is served at its own $id, byte for byte
    sid = json.loads(build.render.nrr.SCHEMA_PATH.read_text(encoding="utf-8"))["$id"]
    served_schema = out / sid[len(SITE) + 1:]
    if not served_schema.is_file() or served_schema.read_bytes() != build.render.nrr.SCHEMA_PATH.read_bytes():
        errs.append(f"{sid}: the format's schema is not served at its own $id")

    # 3. figures the pages give about the bulk file are the file's own
    raw = (out / "bulk" / "deepfind-records.jsonl").read_bytes()
    digest, mb = hashlib.sha256(raw).hexdigest(), f"{len(raw) / 1e6:.1f} MB"
    for name in ("api.html", "bulk/index.html", "llms.txt", "index.html"):
        f = out / name
        s = f.read_text(encoding="utf-8") if f.is_file() else ""
        # tags become spaces here: with them removed, a digest ran into the next word and no hex was read at all
        # (A-89: the bulk page's digest swapped for another went unseen)
        for h in re.findall(r"(?<![0-9A-Za-z])[0-9a-fA-F]{16,}(?![0-9A-Za-z])", re.sub(r"<[^>]+>", " ", s)):
            if not digest.startswith(h) or len(h) > 64 or (len(h) == 64 and h != digest):
                errs.append(f"{name}: shows {h[:16]}..., which is not the bulk file's SHA-256")
        for m in re.findall(r"\b\d+(?:\.\d+)? MB\b", s):
            if m != mb:
                errs.append(f"{name}: says {m}; the bulk file is {mb}")

    # 4. every example citation's address is its own ID's, and every deepfind.com address written anywhere is served
    # every record's files, not the first 30 (A-89: a bad address on the 31st record's page went unseen)
    for f in sorted(out.glob("*.*")) + sorted((out / "bulk").glob("*.html")) + sorted((out / "r").glob("DF*.*")):
        if f.suffix not in (".html", ".txt", ".md", ".xml"):
            continue
        s = html.unescape(f.read_text(encoding="utf-8"))
        for a, b in re.findall(r"DeepFind (?:record )?(DF\d{12}), " + re.escape(SITE) + r"/r/(DF\d{12})", s):
            if a != b:
                errs.append(f"{f.relative_to(out)}: credits {a} with the address of {b}")
        # an address written another way (www., http:, no scheme) is held too: it must be written as SITE and be served
        # (A-90: "www.deepfind.com/r/DF..." or "deepfind.com/bulk/x" anywhere went unchecked)
        for m in re.finditer(r"(?<![\w@.\-])(?:https?://)?(?:www\.)?deepfind\.com(:[0-9]+)?((?:/[^\s\"'<>)`\]]*)?)", s, re.I):
            if (not m.group(0).startswith(SITE) or m.group(1)) and (m.group(2).rstrip(".,;:") or m.group(1)):
                errs.append(f"{f.relative_to(out)}: names {m.group(0).rstrip('.,;:')}; every address here is written "
                            f"{SITE}/...")
        for url in set(re.findall(re.escape(SITE) + r"(?:/[^\s\"'<>)`\]]*)?", s)):
            url = url.rstrip(".,;:")
            if "<" in url or "&lt;" in url or url.endswith("/r/"):
                continue
            if not served(out, url):
                errs.append(f"{f.relative_to(out)}: names {url}, which this site does not serve")

    # 5. the judge line: the words come from the records (build.judge_line); what they say of the records' layout holds
    line = build.judge_line(recs)
    for name, want in (("llms.txt", line), ("api.html", build.code(line)), ("bulk/index.html", build.code(line))):
        f = out / name
        if f.is_file() and want not in f.read_text(encoding="utf-8"):
            errs.append(f"{name}: does not say who judges counts_against_claim as the records do")
    for r in recs:
        keys = list(r)
        # step 3 (20 Dec 2026): the pages say it of a study stopped early, which a record with stop reasons is
        if "the field just before `counts_against_claim`" in line and r.get("stop_reasons") and \
                keys[keys.index("counts_against_claim") - 1] != "stop_reasons_by":
            errs.append(f"{r['id']}: stop_reasons_by is not the field just before counts_against_claim, as the pages say")
            break
        if "whyStopped" in line and r.get("stop_reasons") and "whyStopped" not in r["source"].get("original_labels", {}) \
                and not re.search(r"^Terminated\. The entry (gives no reason|says:|says that )", r["outcome"]["description"]):
            errs.append(f"{r['id']}: has no source.original_labels.whyStopped, which the pages say keeps the registry's words")
            break
    for f in ("llms.txt", "api.html", "bulk/index.html"):
        if (out / f).is_file() and re.search(r"the field after it", (out / f).read_text(encoding="utf-8"), re.I):
            errs.append(f"{f}: says 'the field after it' (L-page-25: that field is transferability)")
    if not all(build.COVERAGE in (out / f).read_text(encoding="utf-8").replace("&#x27;", "'")
               for f in ("llms.txt", "api.html", "bulk/index.html") if (out / f).is_file()):
        errs.append("llms.txt, /api and /bulk: not every one says what the records are not (the coverage line)")

    # 5b. every line the site itself writes that names a record's ID, fed back to the lookup, goes to that record (fifth
    # blind read, L-page-35: two records' own citations answered two_versions and their titles 404, because the reader
    # took "V404" in a title for a version)
    sys.path.insert(0, str(HERE))
    try:
        import render
    finally:
        sys.path.remove(str(HERE))
    for r in recs:
        rid = r["id"]
        own = [render.citation(r), render.credit(r), render.title_of(r), f"DeepFind record {rid}"]
        txt = (out / "r" / f"{rid}.txt").read_text(encoding="utf-8") if (out / "r" / f"{rid}.txt").is_file() else ""
        own += [x for x in txt.splitlines() if rid in x]
        for line in own:
            st, hd, _ = mod.answer("/lookup?id=" + quote(line))
            # a line naming its version history goes to it (round 5), any other to the record
            to = (f"/r/{rid}/versions.json",) if f"/r/{rid}/versions.json" in line else (f"/r/{rid}", f"/r/{rid}.json", f"/r/{rid}.txt")
            if st != 302 or hd.get("Location") not in to:
                errs.append(f"{rid}: the lookup does not take its own line back to it ({line[:60]!r}: {st})")
                break

    # 6. a record's own files name only itself and its related records, and say what its data says
    for rid, (_, r) in sorted(stored.items()):
        ok = {rid} | {x["id"] for x in r.get("related") or []}
        if not all((out / "r" / f"{rid}.{e}").is_file() for e in ("html", "txt")):
            continue                                       # reported above as missing
        page = (out / "r" / f"{rid}.html").read_text(encoding="utf-8")
        text = (out / "r" / f"{rid}.txt").read_text(encoding="utf-8")
        for where, s in (("page", page), ("text", text)):
            other = set(ANY_ID.findall(s)) - ok
            if other:
                errs.append(f"{rid}: its {where} names {sorted(other)[0]}, which is neither it nor a related record")
        ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
        if not ld or json.loads(ld.group(1)).get("identifier") not in (rid, [rid]) and rid not in json.dumps(json.loads(ld.group(1)).get("identifier")):
            errs.append(f"{rid}: its page's JSON-LD does not give its own ID as identifier")
        for ext in ("json", "txt"):
            if f'rel="alternate" type="{ "application/json" if ext == "json" else "text/plain"}" href="{SITE}/r/{rid}.{ext}"' not in page:
                errs.append(f"{rid}: its page does not point to its own .{ext}")
        m = re.search(r"^Does it count against the claim: (\w+)", text, re.M)
        if not m or m.group(1) != r["counts_against_claim"]:
            errs.append(f"{rid}: its text says counts against {m.group(1) if m else 'nothing'}; its data says "
                        f"{r['counts_against_claim']}")
    return errs


def render_format_url() -> str:
    sys.path.insert(0, str(HERE))
    try:
        import render
        return render.FORMAT_URL
    finally:
        sys.path.remove(str(HERE))


# ------------------------------------------------------------------------------------------------ the approved site text
# Every sentence DeepFind itself writes on the site (the pages around the records, the lookup's answers), with numbers, IDs,
# digests and the generated line of what the library holds put as placeholders, must be in site-text.txt. A new or changed
# sentence fails the build until site-text.txt is updated in the same commit, where the change shows as a diff to review
# and to read blind (sixth check, 3 Dec 2026: word lists can neither catch every claim nor let every true sentence through).
APPROVED = HERE / "site-text.txt"


def site_text(store: Path, out: Path) -> str:
    """Everything DeepFind itself writes on the site, as one text to approve: every built file that is not a record (its
    whole markup, styles and drawings included), the lookup function's every string, the vocabulary the holdings line is
    made from, and the format's worked example rendered as a record page and text (the record template, every code path
    it takes). Only what the store decides is a placeholder: the counts, the bulk file's size, IDs, digests, the holdings
    line itself and the library's rows (one row of the worked example stands for them). Seventh check, 3 Dec 2026: every
    number had been a wildcard and generated words went unapproved."""
    sys.path.insert(0, str(HERE))
    try:
        import build
        recs = [json.loads(p.read_text(encoding="utf-8")) for p in (store / "records").rglob("*.json")]
        held = build.holdings(recs)
        example = json.loads((HERE / "negative-result-record" / "examples" / "stopped-trial.json").read_text(encoding="utf-8"))
        build.EXAMPLE["id"] = build.first_issued(store)
        row = build.row(example)
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            files = build.render.render(example, Path(tmp), example=True)
            example_page, example_txt = files["html"].read_text(encoding="utf-8"), files["txt"].read_text(encoding="utf-8")
        vocab = {"UNIT": build.UNIT, "KIND": build.KIND}
    finally:
        sys.path.remove(str(HERE))

    def norm(t: str, store_values: bool = True) -> str:
        if store_values:
            t = t.replace(html.escape(held), "<HOLDINGS>").replace(held, "<HOLDINGS>")
            t = re.sub(r'<ol class="hits">.*?</ol>', "<ROWS>", t, flags=re.S)
            # the sitemap's one line per record: the records decide them (check_machine_files holds each to the store)
            t = re.sub(r"(?:<url><loc>https://deepfind\.com/r/DF\d{12}</loc><lastmod>[0-9-]+</lastmod></url>\n?)+",
                       "<RECORD-URLS>\n", t)
            # a count only where it counts something (check() holds those numbers to the store's)
            # and the holdings' parts laid out for people ("How the 240 were chosen", "66 have been corrected"; L-10dec-4)
            t = re.sub(r"(?<![\w.,])[\d,]+(?= (?:so far|issued records|issued DeepFind records|records|clinical trials|"
                       r"stopped trials|trials|attempts|replications|were|have been|of the records)\b)", "<N>", t)
            t = re.sub(r"\b\d+\.\d MB\b", "<SIZE> MB", t)
        t = re.sub(r"\bDF\d{12}\b", "<ID>", t)
        t = re.sub(r"\b[0-9a-f]{40,64}\b", "<HEX>", t)
        t = re.sub(r"\b[0-9a-f]{16}…", "<HEX>…", t)
        return "\n".join(x.strip() for x in re.split(r"(?=<(?!/?(?:a|b|i|em|code|span|small|wbr)\b))|\n", t) if x.strip())

    parts = []

    def own(f: Path) -> bool:
        # a record's files, and its versions under /r/<ID>/ (round 5): the store decides them, check_versions holds them,
        # and their words are render.py's and build.py's, approved below; the names the search reads (/names.json,
        # /names.txt) are the store's words, held to it by check_search (Day 11)
        rel = str(f.relative_to(out))
        return bool(re.fullmatch(r"DF\d{12}\.(html|json|txt)", f.name) or re.fullmatch(r"r/DF\d{12}/.+", rel)
                    or rel in ("names.json", "names.txt") or rel.startswith("fields/"))
    # Kelp's frames and their timings, the icons and the share card are the front door's files (static/frontdoor, static/
    # root), held by check_frontdoor to their hashes; they hold no words
    built = sorted(f for f in out.rglob("*") if f.is_file() and not own(f)
                   and f.suffix not in (".woff2", ".jsonl", ".avif", ".webp", ".png", ".ico", ".mp4", ".jpg")
                   and not str(f.relative_to(out)).startswith(("clips/", "s/")))
    parts.append("## files\n" + "\n".join(sorted(str(f.relative_to(out)) for f in out.rglob("*") if f.is_file()
                                                    and not own(f) and not FRAME.match(str(f.relative_to(out))))))
    for f in built:
        t = f.read_text(encoding="utf-8")
        if str(f.relative_to(out)) == "index.html":    # the front door: its styles and script are approved by their hashes
            t = front_marked(t)                        # (the words they show are guide.py's, approved below as build's)
        if f.name == "names.html":                     # its lists are the store's names (check_search holds them)
            t = re.sub(r'<ul class="plain">.*?</ul>', '<ul class="plain"><NAMES></ul>', t, flags=re.S)
        parts.append(f"## /{f.relative_to(out)}\n" + norm(t))
    vfiles = sorted((out / "r").glob("DF*/versions.json"))
    if vfiles:      # every record's is held to this one by check_versions (A-96)
        parts.append("## a record's versions.json, its about\n" + json.loads(vfiles[0].read_text(encoding="utf-8"))["about"])
    parts.append("## a library row (the worked example)\n" + norm(row, store_values=False))
    parts.append("## the holdings line's words\n" + json.dumps(vocab, indent=1, ensure_ascii=False))
    parts.append("## a record page (the worked example)\n" + norm(example_page, store_values=False))
    parts.append("## a record's text (the worked example)\n" + norm(example_txt, store_values=False))
    tree = ast.parse((HERE / "api" / "lookup.py").read_text(encoding="utf-8"))
    block = {id(x) for node in ast.walk(tree) if isinstance(node, ast.Assign)
             and any(getattr(t, "id", "") in ("CSS", "LOGO", "BAR", "MENU", "FNAV", "FOOTER", "FORM", "ISSUED", "EXAMPLE_ID") for t in node.targets)
             for x in ast.walk(node.value)}
    strings = sorted({x.value for x in ast.walk(tree) if isinstance(x, ast.Constant) and isinstance(x.value, str)
                      and id(x) not in block and x.value.strip()})
    parts.append("## the lookup function's words\n" + "\n".join(norm(x, store_values=False).replace("\n", " ") for x in strings))
    # the search function's words (Day 11): every string but the block build.py writes from the store
    src = (HERE / "api" / "search.py").read_text(encoding="utf-8")
    a, b = src.index("# --- look and index"), src.index("# --- end of look and index ---")
    tree = ast.parse(src[:a] + src[b:])
    strings = sorted({x.value for x in ast.walk(tree) if isinstance(x, ast.Constant) and isinstance(x.value, str)
                      and x.value.strip()})
    parts.append("## the search function's words\n" + "\n".join(norm(x, store_values=False).replace("\n", " ") for x in strings))
    # every string the builder and the record template hold, on every path a record can take (eighth check, 3 Dec: one
    # worked example shows one path; the live records take others: the registry tier, a classifier, safety stops)
    for name in ("render.py", "build.py"):
        tree = ast.parse((HERE / name).read_text(encoding="utf-8"))
        strings = sorted({x.value for x in ast.walk(tree) if isinstance(x, ast.Constant) and isinstance(x.value, str)
                          and x.value.strip()})
        parts.append(f"## {name}'s words\n" + "\n".join(re.sub(r"\s+", " ", x).strip() for x in strings))
    return "\n\n".join(parts) + "\n"


FRONTDOOR = Path(__file__).resolve().parent / "static" / "frontdoor"   # the front door's committed sources
FRAME = re.compile(r"(s|clips|media)/")      # Kelp's frames and timings (check_frontdoor) and the film (check_film): held to their hashes, not listed


def front_marked(t: str) -> str:
    """/ with the front door's style block and script replaced by the SHA-256 of the committed files they are made from
    (static/frontdoor/front.css and front.js; tools/frontdoor_make.py makes them): a change to either changes the
    approved text. The data the script is filled with (Kelp's answers, the guide's parts, the example searches) is shown
    in full, since it is words the site says."""
    fd = FRONTDOOR
    css = (fd / "front.css").read_text(encoding="utf-8")
    js = (fd / "front.js").read_text(encoding="utf-8")
    h = lambda s: "SHA-256 " + hashlib.sha256(s.encode("utf-8")).hexdigest().upper()     # capitals: norm() keeps them
    if css not in t:
        return t + "\n<FRONT CSS MISSING>"
    t = t.replace(css, f"<front.css {h(css)}>")
    m = re.search(r"<script>((?:(?!<script>).)*)</script>\s*</body>", t, re.S)      # the last script, the front door's
    if not m:
        return t + "\n<FRONT SCRIPT MISSING>"
    filled = m.group(1)
    # A118-3: the script first makes the front door's markup from its template (frontdoor.MAKE), then is front.js
    sys.path.insert(0, str(HERE))
    try:
        import frontdoor as _fd
    finally:
        sys.path.remove(str(HERE))
    if not filled.startswith(_fd.MAKE):
        return t.replace(m.group(1), "<FRONT SCRIPT CHANGED>")
    # the filled script is front.js with its five placeholders filled: take the fillings back out, in order
    rest, pos, fills = js, len(_fd.MAKE), []
    for name in sorted(("FACTS", "GUIDE", "GUIDEIDS", "KELP", "CHIPS"), key=lambda n: js.index(f'["@@{n}@@"]')):
        k = rest.index(f'["@@{name}@@"]')
        head = rest[:k]
        if not filled.startswith(head, pos):
            return t.replace(m.group(1), "<FRONT SCRIPT CHANGED>")
        pos += len(head)
        rest = rest[k + len(f'["@@{name}@@"]'):]
        nxt = rest[:80].split('["@@')[0]          # up to the next placeholder, which is filled too
        end = filled.index(nxt, pos)
        fills.append((name, filled[pos:end]))
        pos = end
    if filled[pos:] != rest:
        return t.replace(m.group(1), "<FRONT SCRIPT CHANGED>")
    def lines(v):                                 # a list a line an item; the facts (a dict) a line a key, recs a line a record
        v = json.loads(v.replace("<\\/", "</"))
        if isinstance(v, dict):
            return [json.dumps([k, x], ensure_ascii=False) for k, x in v.items() if k != "recs"] + \
                   [json.dumps(["recs", i, x], ensure_ascii=False) for i, x in v.get("recs", {}).items()]
        return [json.dumps(x, ensure_ascii=False) for x in v]
    shown = "".join(f"\n<{n}>\n" + "\n".join(lines(v)) for n, v in fills)
    return t.replace(m.group(1), f"<front.js {h(js)}>{shown}\n")


MARKERS = ("<FRONT SCRIPT CHANGED>", "<FRONT SCRIPT MISSING>", "<FRONT CSS MISSING>")


def check_text(store: Path, out: Path) -> list[str]:
    now = site_text(store, out)
    # a marker means the front door's script or styles could not be held to their files: never approved, never passed
    # (b212a93: the template maker before front.js turned the script into "<FRONT SCRIPT CHANGED>", which was approved)
    bad = [x for x in MARKERS if x in now]
    if bad:
        return [f"site text: {', '.join(bad)}: the front door's script or styles are not the committed files"]
    if not APPROVED.is_file():
        return ["site-text.txt is missing: write it with check_site.py --approve-text and review it"]
    was = APPROVED.read_text(encoding="utf-8")
    if now == was:
        return []
    import difflib
    diff = [x for x in difflib.unified_diff(was.splitlines(), now.splitlines(), "site-text.txt", "this build", lineterm="", n=0)
            if x.startswith(("+", "-")) and not x.startswith(("+++", "---"))]
    # each changed line shown where it changes, not cut at a fixed width (A-91: two long lines that differed only past the
    # cut printed the same, so the reviewer saw no change)
    minus = [x[1:] for x in diff if x.startswith("-")]
    plus = [x[1:] for x in diff if x.startswith("+")]
    shown = []
    for i, x in enumerate(diff[:20]):
        sign, line = x[0], x[1:]
        other = (plus if sign == "-" else minus)
        mine = (minus if sign == "-" else plus)
        pair = other[mine.index(line)] if mine.index(line) < len(other) else ""
        k = next((j for j, (a, b) in enumerate(zip(line, pair)) if a != b), min(len(line), len(pair)))
        lo = max(0, k - 80)
        shown.append(f"  {sign}{'…' if lo else ''}{line[lo:lo + 240]}{'…' if lo + 240 < len(line) else ''}")
    return ["the site's own text differs from site-text.txt (approve a reviewed change with check_site.py --approve-text; "
            "each line is shown from just before where it changes):"] + shown


# Addresses this site has planned for its own pages (design requests 47 and 48, the plan's Days 10 and 11): no redirect may
# take them, even before the page exists.
RESERVED = {"/guide", "/add", "/where-to-publish", "/search", "/privacy", "/about", "/terms", "/contact", "/support",
            "/api", "/llms.txt", "/sitemap.xml", "/changes.json", "/favicon.svg", "/favicon.ico", "/claim", "/report", "/schema"}


LIBRARY_REDIRECT = {"source": "/library", "destination": "/r", "permanent": True}


# A version asked for as a parameter of a record's static file (/r/<ID>.json?v=2) never reached the lookup: Vercel serves
# the file first and rewrites never run for it, so ?v=2 gave version 1 (A-87, L-page-35). Redirects run before files: a
# request under /r/ with a v or version parameter goes to the lookup, which answers it as under /r/ (missing=1); the
# parameter goes with it. These two, exactly, are the only redirects allowed to take /r/ addresses, and only with it.
# /r/:path+, not :path*, so the library (/r) is left alone, and each case a person types, since a query key matches by case
# (A-90: /r?v=1 answered "not a DeepFind ID"; /r/<ID>.json?V=2 served version 1)
# every name the lookup reads a version under, as it is likely written (A-91: &ver=2 and &revision=2 gave version 1)
VERSION_KEY_SPELLINGS = tuple(dict.fromkeys(s for k in ("v", "version", "versions", "ver", "rev", "revision")
                                            for s in (k, k.capitalize(), k.upper())))
VERSION_REDIRECTS = [{"source": "/r/:path+", "has": [{"type": "query", "key": k}], "destination": "/lookup?id=:path+&missing=1",
                      "permanent": False} for k in VERSION_KEY_SPELLINGS]
# the rewrites, exactly and in order (A-90: a rule inserted before the lookup's would serve another record's data for every
# miss under /r/, and the test read them into a dict, keeping the last duplicate where Vercel takes the first match)
REWRITES = [{"source": "/lookup", "destination": "/api/lookup"},
            {"source": "/r/:id+", "destination": "/api/lookup?missing=1&id=:id+"},
            {"source": "/search", "destination": "/api/search"},          # Day 11: the search (api/search.py)
            {"source": "/search.json", "destination": "/api/search"},
            {"source": "/mcp", "destination": "/api/mcp"}]                # Day 19: the connector for AI apps (api/mcp.py)


def redirect_pattern(source: str):
    """The forms a redirect in vercel.json may take: an exact path; "/<folder>/:page" (one page in a folder); or
    "/<folder>/:path*" (the folder and all below). Anything else the check cannot read, so it is refused."""
    seg = r"[A-Za-z0-9._-]+"
    if re.fullmatch(rf"(?:/{seg})+", source):
        return re.compile(re.escape(source) + r"\Z")
    m = re.fullmatch(rf"((?:/{seg})+)/:page", source)
    if m:
        return re.compile(re.escape(m.group(1)) + r"/[^/]+\Z")
    m = re.fullmatch(rf"((?:/{seg})+)/:path\*", source)
    if m:
        return re.compile(re.escape(m.group(1)) + r"(?:/.*)?\Z")
    return None


LAUNCH = HERE / "launch.json"  # its own name: tests that point HERE at a fake function still read the real launch state


def launch_open() -> bool:
    state = json.loads(LAUNCH.read_text(encoding="utf-8")).get("crawlers")
    if state not in ("open", "closed"):
        raise SystemExit(f"launch.json: crawlers is {state!r}, not open or closed")
    return state == "open"


def expected_headers(crawlers_open: bool) -> list:
    """Every header rule vercel.json may hold, exactly (A-89: a header added or dropped there went unseen; L-page-15). Any
    other rule, or any rule missing, fails the build: changing a header is an approved change to this list."""
    rules = [
        {"source": "/(.*)", "headers": [{"key": "Access-Control-Allow-Origin", "value": "*"},
                                        {"key": "X-Content-Type-Options", "value": "nosniff"}]},
        {"source": "/r/(.*)", "headers": [{"key": "Cache-Control", "value": "public, max-age=0, must-revalidate"}]},
        {"source": "/bulk/deepfind-records.jsonl", "headers": [{"key": "Content-Type", "value": "application/jsonl; charset=utf-8"}]},
        {"source": "/bulk/deepfind-records.jsonl.sha256", "headers": [{"key": "Content-Type", "value": "text/plain; charset=utf-8"}]},
        # a record's data and text (and versions.json) are never indexed, in either state: its page is the form to index,
        # and a record listed after its data was indexed could not be taken out once robots.txt keeps crawlers away (A-97)
        {"source": "/r/(.*\\.(?:json|txt))", "headers": [{"key": "X-Robots-Tag", "value": "noindex"}]},
        {"source": "/(.*)", "has": [{"type": "host", "value": "(?<sub>.*)\\.vercel\\.app"}],
         "headers": [{"key": "X-Robots-Tag", "value": "noindex"}]},
    ]
    if not crawlers_open:
        rules.append({"source": "/(.*)", "headers": [{"key": "X-Robots-Tag", "value": "noindex, nofollow"}]})
    return rules


def check_headers(vercel: dict | None = None, crawlers_open: bool | None = None) -> list[str]:
    """vercel.json's headers are exactly the approved rules for the launch state: CORS for every address (/api promises it),
    nosniff, the bulk file's types, noindex on *.vercel.app, and while crawlers are closed noindex, nofollow everywhere."""
    v = vercel if vercel is not None else json.loads((HERE / "vercel.json").read_text(encoding="utf-8"))
    is_open = launch_open() if crawlers_open is None else crawlers_open
    want, have = expected_headers(is_open), v.get("headers", [])
    errs = [f"vercel.json: header rule not approved: {json.dumps(r)[:160]}" for r in have if r not in want]
    errs += [f"vercel.json: approved header rule missing: {json.dumps(r)[:160]}" for r in want if r not in have]
    return errs


def check_redirects(out: Path) -> list[str]:
    """Nothing on this site leads to the old portal: vercel.json and every built file leave its addresses unnamed. And
    no redirect takes an address this site serves (a page, a record, a file, the lookup, an /r/ address the lookup answers)
    or has reserved; Vercel strips ".html" before redirects run (cleanUrls, L-page-22), so a source naming it never runs."""
    errs: list[str] = []
    raw = (HERE / "vercel.json").read_text(encoding="utf-8")
    if [r for r in json.loads(raw).get("redirects", []) if r.get("has")] != VERSION_REDIRECTS:
        errs.append("vercel.json: the redirects that send a version parameter on /r/ to the lookup are missing or changed")
    if json.loads(raw).get("rewrites") != REWRITES:
        errs.append("vercel.json: its rewrites are not exactly the approved five, in order")
    for host in PORTAL_HOSTS:
        if host in raw:
            errs.append(f"vercel.json names {host}: the old portal is not part of this site, and nothing here leads to it")
    v = json.loads(raw)
    served = {"/", "/lookup", "/api/lookup", "/r/DF000000000000", "/r/anything/v2"} | RESERVED
    for f in out.rglob("*"):
        if f.is_file():
            rel = "/" + f.relative_to(out).as_posix()
            data = f.read_bytes()
            for host in PORTAL_HOSTS:
                if host.encode() in data:
                    errs.append(f"{rel}: names {host}: the old portal is not part of this site, and nothing here leads to it")
            served.add(rel)
            if rel.endswith(".html"):
                served.add(rel[:-5])
                if rel.endswith("/index.html"):
                    served.add(rel[: -len("/index.html")] or "/")
    plain = [r for r in v.get("redirects", []) if not r.get("has")]
    if plain != [LIBRARY_REDIRECT]:                   # D2 of 8 Dec: /library is the library DeepFind has, /r
        errs.append(f"vercel.json: the redirects without a condition are {plain}, not the one approved: {LIBRARY_REDIRECT}")
    for r in v.get("redirects", []):
        if r.get("has"):
            if r not in VERSION_REDIRECTS:
                errs.append(f"vercel.json: a conditional redirect that is not one of the approved version redirects: "
                            f"{json.dumps(r)[:160]}")
            continue
        src = r.get("source", "")
        rx = redirect_pattern(src)
        if rx is None:
            errs.append(f"vercel.json: redirect {src!r} is not an exact path, /<folder>/:page or /<folder>/:path*, so the check "
                        "cannot prove what it takes")
            continue
        if src.endswith(".html"):
            errs.append(f"vercel.json: redirect {src!r} names .html, which Vercel strips before redirects run (cleanUrls)")
        for p in sorted(served):
            if rx.match(p):
                errs.append(f"vercel.json: redirect {src!r} would take {p}, an address of this site")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--out", default="public")
    ap.add_argument("--approve-text", action="store_true", help="write site-text.txt from this build (after review)")
    a = ap.parse_args()
    if a.approve_text:
        text = site_text(Path(a.records), Path(a.out))
        if any(x in text for x in MARKERS):
            print("site-text.txt not written: the front door's script or styles are not the committed files")
            return 1
        APPROVED.write_text(text, encoding="utf-8")
        print("site-text.txt written: commit it with the change it approves")
        return 0
    errs = check(Path(a.records), Path(a.out)) + check_text(Path(a.records), Path(a.out)) + check_redirects(Path(a.out)) \
        + check_headers() + check_reader(Path(a.records))
    for e in errs:
        print(e, file=sys.stderr)
    print(f"check_site: {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
