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
from urllib.parse import quote, quote_plus
import collections
import functools
import hashlib
import html
import json
import ast
import importlib.util
import re
import unicodedata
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
SHOWN_GLOSS = {"Negative": "Negative (lack of efficacy or futility)"}
SHOWN_TITLE_WORDS = {"Safety and Side Effects": "safety or side effects", "Negative": "lack of efficacy or futility"}
SHOWN_SCOPE = {"broad": "Probably", "setup_bound": "Not necessarily: tied to this setup",
               "sample_bound": "Not necessarily: tied to this sample", "unknown": "Not stated"}
SHOWN_LICENCE = {"CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/"}
SHOWN_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
SHOWN_PERFORMED_BY = {"humans": "People", "ai_agent": "An AI agent", "mixed": "People and AI agents", "unknown": "Not stated"}
SHOWN_REGISTERED_UNKNOWN = "the registry's dates cannot tell whether it was submitted before the study started"


def shown_date(d: str) -> str:
    p = d.split("-")
    return (f"{int(p[2])} {SHOWN_MONTHS[int(p[1]) - 1]} {p[0]}" if len(p) == 3 else
            f"{SHOWN_MONTHS[int(p[1]) - 1]} {p[0]}" if len(p) == 2 else p[0])


def text_of(h: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<wbr>", "", re.sub(r"<(?!wbr)[^>]+>", " ", h)))).strip()
SHOWN_SITE_LINE = ("DeepFind is the library of failed attempts. Each record reports one attempt: what was tried and what "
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
                "Null Registry": r"Null Registry", "PubMed": r"PubMed", "OSF": r"\bOSF\b", "arXiv": r"arXiv", "bioRxiv": r"bioRxiv",
                "medRxiv": r"medRxiv", "Zenodo": r"Zenodo", "EU CTR": r"EU (?:CTR|Clinical Trials Register)|EudraCT",
                "ISRCTN": r"ISRCTN", "Cochrane": r"Cochrane", "WHO ICTRP": r"ICTRP", "PMC": r"\b(?:Europe )?PMC\b",
                "OpenAlex": r"OpenAlex", "Semantic Scholar": r"Semantic Scholar", "Retraction Watch": r"Retraction Watch",
                "FDA": r"\bFDA\b", "EMA": r"\bEMA\b", "NIH": r"\bNIH\b"}
# A name that is also a source, used in a role that is not one: Zenodo as the archive of the store's snapshots (request 56);
# arXiv as where the guide's study is read (Hanchun Wang's, arXiv:2606.21024; Day 11). Only these exact phrases are set
# aside; any other mention still needs a record from it.
NOT_AS_SOURCE = {"Zenodo": r"linked to Zenodo|Zenodo will keep the record store as it stood|Zenodo also gives all the snapshots",
                 "arXiv": r"\(arXiv:2606\.21024, ICML 2026 AI4Research Workshop\)"}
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
        if not m or int(m.group(1)) != tn or m.group(2) != r["confidence_tier"].replace("_", " ") \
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
        want = {"versions.json"} | {f"v{k}.{e}" for k in range(1, r["version"]) for e in ("html", "json", "txt")}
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
    if listed != sorted(stored):
        errs.append(f"library: lists {len(listed)} records ({len(set(listed))} distinct); the store has {n}")

    # what site pages, and the lookup function's own words, say about the library holds of the store
    recs = [r for _, r in stored.values()]
    kinds = {r["failure_type"] for r in recs}
    sources = {r["source"]["name"] for r in recs}
    origins = {r["origin"] for r in recs}
    fields = {r.get("field") for r in recs}
    allowed = {n, len(sources), len(fields - {None})}
    for key in (lambda r: r["failure_type"], lambda r: r["source"]["name"], lambda r: (r["source"]["name"], r["failure_type"])):
        groups = {}
        for r in recs:
            groups[key(r)] = groups.get(key(r), 0) + 1
        allowed |= set(groups.values())
    # a run that issued records may be described by its own figures, as the store's ledger/runs.json gives them (A-86);
    # only for runs that issued records here, and the sentence that states them must give them exactly
    runs_file = store / "ledger" / "runs.json"
    issued_runs = {json.loads(x).get("run") for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}
    runs = [r for r in (json.loads(runs_file.read_text(encoding="utf-8"))["runs"] if runs_file.is_file() else [])
            if r["run"] in issued_runs]
    for r in runs:
        allowed |= {r["trials_read"], r["records"]}
    # the library's list is the records' own first lines (the record checks govern those), so it is left out here
    texts = {f"/{f.relative_to(out)}": visible(re.sub(r'<ol class="hits">.*?</ol>', " ", f.read_text(encoding="utf-8"), flags=re.S))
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
    # the reserved examples are described as reserved, not as held: their descriptions are left out; and the search's INDEX
    # is the store's records themselves (Day 11), which the store's own checks hold, not words DeepFind writes about them
    examples = {id(x) for node in ast.walk(tree) if isinstance(node, ast.Assign)
                and any(getattr(t, "id", "") in ("EXAMPLES", "INDEX") for t in node.targets) for x in ast.walk(node.value)}
    texts["api/lookup.py"] = " ".join(x.value for x in ast.walk(tree) if isinstance(x, ast.Constant)
                                      and isinstance(x.value, str) and id(x) not in examples)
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
    errs += check_bar(out, mod)
    errs += check_search(stored, out, mod)
    errs += check_pasted(out)
    kp_src, kp_out = store / "known-problems.json", out / "known-problems.json"
    if kp_src.is_file() and (not kp_out.is_file() or kp_out.read_bytes() != kp_src.read_bytes()):
        errs.append("/known-problems.json: not the store's file byte for byte (A-91: programs could not find it on the site)")

    # every link inside the site leads somewhere
    def exists(path: str) -> bool:
        path = path.split("#")[0].split("?")[0]
        if path in ("/lookup",) or path in function_paths():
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
SITE_PAGES = ("/", "/search", "/library", "/guide", "/r", "/bulk", "/api", "/lookup", "/where-to-publish")   # as build.SITE_PAGES (A-84: the lookup's page was left out)


@functools.lru_cache(maxsize=None)
def function_module():
    """api/lookup.py as Vercel loads it: alone, by its path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("deepfind_function_checked", HERE / "api" / "lookup.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_examples() -> tuple:
    """The searches the home page and /search offer as examples (build.SEARCH_EXAMPLES)."""
    sys.path.insert(0, str(HERE))
    try:
        import build
    finally:
        sys.path.remove(str(HERE))
    return build.SEARCH_EXAMPLES


def function_paths() -> tuple:
    """The addresses api/lookup.py answers besides /lookup and /r/ (Day 11): the search and each of the library's lists, in
    the order the sitemap gives the lists."""
    return ("/search", "/search.json") + tuple(function_module().LISTS)


def shown_meaning(r: dict, render) -> str:
    """The meaning under the answer, chosen here by the check's own rule from render's approved words."""
    v, reasons = r["counts_against_claim"], r.get("stop_reasons") or []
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
    return paths + list(function_paths())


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
# not exist yet: "Add a failed attempt" until /add, claim and co-sign until /claim (the search box is the site's own since
# Day 11; only a link to the prototype's search page is the prototype's).
PROTOTYPE_ONLY = [(r'class="proto"', "the prototype's strip"), (r">\s*Prototype\b", "the word Prototype"),
                  (r"All screens", "the prototype's index of screens"), (r"claude\.ai", "a link to claude.ai"),
                  (r"\bto come\b", "a 'to come' line"), (r"search\.html", "a link to the prototype's search page"),
                  (r"Add a failed attempt|\bhref=\"/add\b", "'Add a failed attempt'"),
                  (r"Claim a record|Co-sign a record|\bhref=\"/claim\b", "claim or co-sign")]


def check_bar(out: Path, mod=None) -> list[str]:
    """Every page has the bar (the logo to /, its way back, the Menu), the Menu's panel and the footer's list, and the Menu
    and the footer list exactly sitenav.GROUPS, every one an address this site serves (the port of 6 Dec 2026: Web, "The
    Menu and the footer list only pages that exist"). No page carries what only the prototypes have."""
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
        if h.split("?")[0] == "/lookup":           # Day 11: the search box takes IDs, so the lookup is for programs only
            errs.append(f"sitenav.py: lists {t!r}; the search box takes IDs, so /lookup is in no Menu (request 49)")
    pages = {str(f.relative_to(out)): f.read_text(encoding="utf-8") for f in sorted(out.rglob("*.html"))}
    if mod is not None:                                # the function's own pages: the lookup's form and an answer; the
        for q in ("/lookup", "/lookup?id=DF000000000000", "/search", "/search?q=" + quote(build_examples()[0]),   # search,
                  "/search?q=" + quote(build_examples()[-1]), "/search?q=DF000000000000") + function_paths()[2:]:   # its lists
            pages[q] = mod.answer(q)[2].decode("utf-8")
    for name, s in pages.items():
        path = name if name.startswith("/") else "/" + re.sub(r"(?:^|/)index\.html$", "", name).removesuffix(".html")
        path = path if path != "/" or name == "index.html" else "/"
        bars = re.findall(r'<header class="site">(.*?)</header>', s, re.S)
        if len(bars) != 1:
            errs.append(f"{name}: has {len(bars)} bars, not one")
            continue
        b = bars[0]
        if not b.startswith('<a class="home" href="/" aria-label="DeepFind, home">'):
            errs.append(f"{name}: its bar does not open with the logo, to /")
        backs = re.findall(r'<a class="back" href="([^"]*)">([^<]*)</a>', b)
        back = sitenav.back_for(path)
        should = [back] if back else []
        if backs != should:
            errs.append(f"{name}: its way back is {backs}, not {should}")
        if sitenav.has_box(path):                      # the bar's search box (Day 11), but on the pages with their own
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
            links = [(html.unescape(t), h) for h, t in re.findall(r'<a href="([^"]*)"(?: aria-current="page")?>([^<]*)</a>', part)]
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
            if re.search(rx, re.sub(r"<(style|svg)\b.*?</\1>", " ", s, flags=re.S)):
                errs.append(f"{name}: carries {what}, which only the prototypes have")
    return errs


# The search (Day 11). A gold set of questions with the answers a reader checked against the records themselves (A-98: a
# check that re-derives the search's own rule passes whatever that rule gets wrong; L-check-49). Each: the question, the
# answer it must give, records it must find and records it must not. New records may join a list; none may leave it.
def _ids(short: str) -> set:
    return {"DF0000000" + x.lstrip("~") for x in short.split()}


SCLC = "04657 07276 09119 10477 12611 22796"
NSCLC = "00583 01844 02814 03687 04075 04560 04851 05239 09313 11641 15909"
T2D = "03105 03978 07470 07567 07664 07761 10768 11738 11835 12223 12320 15521"
BEV = "03687 04463 05239 06209 06791 07858"
BREAST = "03202 04172 04463 06209 06791 07955 09313 10962 14551 15230 18431 19304"
XL999 = "01553 01650 01747 01844 02232 02426 04851"
COVID = "21341 21438 21632 21729 21826 21923 22020"
HEPB = "00486 20856 21535 22117 22214"
SORAFENIB = "04560 06209 07276 07858 08246 10671"
GOLD = [  # (question, answer, must find, must not find); A-98's and A-99's cases, each read off the records
    ("small cell lung cancer", "found", SCLC, NSCLC),                        # A-98: NSCLC trials for small cell
    ("non-small cell lung cancer", "found", NSCLC, SCLC),
    ("NSCLC", "found", NSCLC, SCLC),
    ("type 2 diabetes", "found", T2D, "12417"),                               # five list only "Diabetes Mellitus"
    ("type II diabetes", "found", T2D, "12417"),                              # A-99-2: numerals read alike
    ("T2DM", "found", T2D, ""),
    ("type 1 diabetes", "some_words", "", T2D),                          # A-98: type 2 trials for type 1; round 5:
    ("type I diabetes", "some_words", "", T2D),                          # 12417's terms list type 1 (A-99-2)
    ("type one diabetes", "some_words", "", T2D),
    ("stage one lung cancer", "some_words", "", "02814 03687 07276 09119 11641"),
    ("stage four breast cancer", "found", "15230", "06791"),
    ("stage IV pancreatic cancer", "found", "05433", ""),
    ("TAK-559 type 2 diabetes", "yes", "07470 07567 07664 07761", ""),
    ("insulin type 2 diabetes", "some_words", "", ""),                     # insulin-treated patients, insulin not tested
    ("hepatitis C", "found", "03493", HEPB),
    ("hepatitis B", "found", HEPB, "03493"),
    ("lamivudine hepatitis B", "some_words", "", HEPB),                     # lamivudine-resistant, lamivudine not tested
    ("lamivudine-resistant hepatitis B", "found", "00486", ""),               # A-99-6: the population still found
    ("imatinib GIST", "some_words", "", "11156"),                           # imatinib refractory, pazopanib tested
    ("imatinib refractory GIST", "found", "11156", ""),
    ("steroid-refractory ulcerative colitis", "found", "01941", ""),
    ("platinum sensitive ovarian cancer", "found", "08440", ""),
    ("chemotherapy-induced neuropathic pain", "found", "16588", ""),
    ("hormone refractory prostate cancer", "found", "12514", ""),
    ("bevacizumab", "yes", BEV, "04075 04172 08731"),                       # A-98: given with, not tested
    ("Avastin", "yes", BEV, "04075 04172 08731"),
    ("is bevacizumab safe", "found", BEV, "04075 04172 08731"),             # A-98: no "Yes" to a question it cannot answer
    ("Should I try bevacizumab?", "found", BEV, ""),
    ("whether bevacizumab works", "found", BEV, ""),
    ("Does bevacizumab work?", "found", BEV, ""),                          # A-99-1: "does" set aside
    ("When was bevacizumab tried?", "found", BEV, ""),                      # A-99-10
    ("Did bevacizumab fail?", "found", BEV, ""),
    ("not bevacizumab", "found", BEV, ""),
    ("bevacizumab or sorafenib", "found", "06209 07858", ""),
    ("bevacizumab vs sorafenib", "found", "06209 07858", ""),
    ("is it " * 20 + "bevacizumab", "found", BEV, ""),                     # A-99-11: no word limit
    ("is it " * 49 + "specifically sunitinib", "no_words", "", ""),        # A-101-19: the cut never splits a word
    ("bevacizumab toxicity", "found", BEV, ""),                             # toxicity after a drug asks
    ("bevacizumab dose", "found", BEV, ""),
    ("can bevacizumab be used for breast cancer", "found", "04463 06209 06791", "04172"),
    ("Has bevacizumab been tested in breast cancer?", "yes", "04463 06209 06791", "04172 03687 05239 07858"),
    ("bevacizumab in women with breast cancer", "some_words", "", "04172"),   # A-99-5; round 6: women in its title
    ("has your library tried sorafenib", "yes", SORAFENIB, "06888"),        # A-99-1: "your" set aside
    ("sorafenib", "yes", SORAFENIB, "06888"),                               # 06888's title names it after "Who"
    ("breast cancer", "found", BREAST, "19207 03784"),
    ("HER2 positive breast cancer", "found", "14551 19304", "06791 18431 15230"),   # 15230: two conditions, never spread
    ("HER2 negative breast cancer", "found", "06791 18431", "14551 19304"),
    ("HER2+ breast cancer", "found", "14551 19304", "06791 18431"),          # A-99-4
    ("TNBC", "found", "07955 15230 18431", ""),
    ("cell therapy", "some_words", "", "00583 01747 01844 02814 04657"),   # A-99-3, A-103-12: never cell and therapy apart
    ("liver failure", "some_words", "", "15036"),                          # round 6: never "hepatic vein" in a summary
    ("heart failure", "found", "15036 18043", ""),
    ("sunitinib", "yes", "04075 04172 08731", "11059"),                    # LY2510924 added to sunitinib
    ("metformin", "none", "", "07761 11835"),                               # added to, compared with
    ("sitagliptin", "none", "", "11835"),
    ("Steri-Drape", "none", "", "20177"),                                   # what 20177 was compared with
    ("XL-999", "yes", XL999, ""),
    ("xl 999", "yes", XL999, ""),
    ("IL-15", "yes", "10865", ""),
    ("IL-2", "yes", "03202", "22020"),                                      # A-99-4: never IL-12 and SARS-CoV-2's 2
    ("COVID-19", "found", COVID, ""),
    ("COVID", "found", COVID, ""),
    ("SARS-CoV-2", "found", COVID, ""),
    ("leukemia", "found", "00389 02426 13678 14939 16006 16976 19983", ""),
    ("MS", "found", "06403 10089 23863", ""),
    ("RA", "found", "07179 08828 23766", ""),
    ("CKD", "found", "10768 11738", ""),
    ("HPV", "found", "00777 02329", ""),
    ("IBD", "found", "01941 02038 09507 16491", ""),
    ("HCC", "found", "02717 06888 10671", "01747 11059"),
    ("liver cancer", "found", "02717 06888 10671", "01747 11059"),
    ("brain cancer", "found", "06694 08731 09895 18140", ""),
    ("neuroendocrine tumours", "found", "08925 12611", ""),
    ("kidney cancer", "found", "01747 11059", "11156 08246"),             # A-102 D14: never liver
    ("RCC", "found", "01747 11059", "02911"),                               # renal cell carcinoma in one piece
    ("Kaletra", "yes", "09895", ""),                                        # a brand's two drugs, in either order
    ("Sprix", "yes", "12708", ""),                                          # a brand in a title's brackets is tested
    ("Etopophos", "none", "", "02717 07276"),                               # etoposide phosphate, another form
    ("ketorolac", "yes", "12708", ""),
    ("sepsis", "found", "15424", ""),
    ("Kadcyla", "yes", "19304", ""),
    ("Tecentriq", "yes", "18916", ""),
    ("Onivyde", "yes", "18140", ""),
    ("IVIG", "yes", "05142", ""),
    ("Taxol", "yes", "06791 15715", "02814"),                               # paclitaxel poliglumex is another drug
    ("radiation", "yes", "02814 22505", "17073"),                           # 17073: given with radiation
    ("FOLFOX", "yes", "07858", ""),
    ("fluorouracil", "yes", "07858 17364", ""),
    ("5-FU", "yes", "17364", ""),
    ("castration resistant prostate cancer", "found", "12514", ""),
    ("sunitnib", "none", "", ""),
    ("phase 3", "no_words", "", ""),                                         # A-98: a part of a trial, not what it tested
    ("toxicity", "no_words", "", ""),
    ("clinical trial", "no_words", "", ""),
    ("meds", "no_words", "", ""),
    ("2", "no_words", "", ""),                                               # A-99: a fragment is never a name
    ("C", "no_words", "", ""),
    ("whether aspirin works", "none", "", "07373"),                        # round 6: summaries are not searched
    ("whether acupuncture works", "none", "", ""),
    ("lack of efficacy", "none", "", ""),                                  # round 6: stop reasons are not searched
]
SAME = [("bevacizumab", "Avastin"), ("leukemia", "leukaemias"), ("XL-999", "xl 999"), ("COVID-19", "SARS-CoV-2"),
        ("small cell lung cancer", "SCLC"), ("bevacizumab", "is bevacizumab safe"), ("solid tumors", "solid tumours"),
        ("glioblastoma", "GBM"), ("type 2 diabetes", "type II diabetes"), ("bevacizumab", "beva\u00adcizumab"),
        ("bevacizumab", "beva\u0000cizumab"), ("bevacizumab", "bev\u200bacizumab"), ("non-small cell lung cancer", "NSCLC")]
SUGGESTED = [("sunitnib", "sunitinib"), ("bevacizumib", "bevacizumab"), ("diabetis", "diabetes"), ("melonoma", "melanoma"),
             ("glioblastma", "glioblastoma"), ("brest cancer", "breast"), ("colon canser", "cancer"),
             ("carcinod", "carcinoid"), ("infaction", "infarction"), ("hipatitis", "hepatitis"),
             ("leukemai", "leukemia"), ("schizophrenai", "schizophrenia")]   # A-101-7: the closest first, never the
# commonest; A-104 D31: two letters side by side swapped count once
# the cancers the store's conditions name, kept here apart from lookup.CANCER_WORDS so that the table is held to them
CANCERS = ("cancer carcinoma neoplasm adenocarcinoma malignancy leukemia lymphoma myeloma melanoma glioma glioblastoma "
           "gliosarcoma sarcoma astrocytoma ependymoma oligodendroglioma neuroblastoma macroglobulinemia fungoides sezary "
           "myelodysplastic myeloproliferative polycythemia").split()
# every brand the search reads, and the drug (and form) it is a brand of, kept here apart from lookup.BRANDS and reviewed
# brand by brand against the records' own treatments (A-102 D2: Tykerb and Nerlynx swapped passed every check). A brand
# finds as tested every record that tested its drug in that form, and no other.
BRAND_TRUTH = {
    'abilify': 'aripiprazole', 'acomplia': 'rimonabant', 'actemra': 'tocilizumab', 'adasuve': 'inhaled loxapine',
    'adcetris': 'brentuximab vedotin', 'adriamycin': 'doxorubicin', 'adrucil': 'fluorouracil',
    'afinitor': 'everolimus', 'alimta': 'pemetrexed', 'alkeran': 'melphalan', 'avastin': 'bevacizumab',
    'avonex': 'interferon beta-1a', 'beleodaq': 'belinostat', 'bendeka': 'bendamustine', 'benlysta': 'belimumab',
    'brevibloc': 'esmolol', 'brinsupri': 'brensocatib', 'busulfex': 'busulfan', 'campath': 'alemtuzumab', 'cabometyx': 'cabozantinib',
    'camptosar': 'irinotecan', 'cellcept': 'mycophenolate mofetil', 'certican': 'everolimus', 'cesamet': 'nabilone',
    'clolar': 'clofarabine', 'colcrys': 'colchicine', 'cometriq': 'cabozantinib', 'cytosar': 'cytarabine',
    'cytoxan': 'cyclophosphamide', 'dacogen': 'decitabine', 'deltasone': 'prednisone', 'doxil': 'caelyx',
    'droxia': 'hydroxyurea', 'duramorph': 'morphine', 'eloxatin': 'oxaliplatin',
    'envarsus': 'extended release tacrolimus', 'erbitux': 'cetuximab', 'erivedge': 'vismodegib',
    'evoltra': 'clofarabine', 'evomela': 'captisol melphalan', 'farydak': 'panobinostat', 'fludara': 'fludarabine',
    'gemzar': 'gemcitabine', 'gleevec': 'imatinib', 'glivec': 'imatinib', 'gohibic': 'vilobelimab',
    'haldol': 'haloperidol', 'herceptin': 'trastuzumab', 'hydrea': 'hydroxyurea', 'idamycin': 'idarubicin',
    'imbruvica': 'ibrutinib', 'imfinzi': 'durvalumab', 'immunoglobulin': 'tegeline', 'indocin': 'indomethacin',
    'intravenous immunoglobulin': 'tegeline', 'ivig': 'tegeline', 'jemperli': 'dostarlimab', 'kadcyla': 't dm1',
    'kaletra': 'lopinavir ritonavir', 'kayexalate': 'sodium polystyrene sulfonate', 'ketalar': 'ketamine',
    'keytruda': 'pembrolizumab', 'korlym': 'mifepristone', 'linzess': 'linaclotide', 'lodoco': 'colchicine',
    'lovenox': 'enoxaparin', 'loxitane': 'loxapine', 'lynparza': 'olaparib', 'mabthera': 'rituximab',
    'marcaine': 'bupivacaine', 'mifeprex': 'mifepristone', 'myleran': 'busulfan', 'namenda': 'memantine',
    'nerlynx': 'neratinib', 'neulasta': 'pegfilgrastim', 'nexavar': 'sorafenib', 'norpramin': 'desipramine',
    'norvir': 'ritonavir', 'novantrone': 'mitoxantrone', 'nuvion': 'visilizumab',
    'onivyde': 'nanoliposomal irinotecan', 'opaxio': 'paclitaxel poliglumex', 'opdivo': 'nivolumab',
    'paraplatin': 'carboplatin', 'perjeta': 'pertuzumab', 'platinol': 'cisplatin', 'prograf': 'tacrolimus',
    'proleukin': 'interleukin 2', 'rebif': 'interferon beta-1a', 'revlimid': 'lenalidomide', 'rifadin': 'rifampicin',
    'rimactane': 'rifampicin', 'rituxan': 'rituximab', 'roactemra': 'tocilizumab', 'sensorcaine': 'bupivacaine',
    'siklos': 'hydroxyurea', 'simulect': 'basiliximab', 'sprix': 'intranasal ketoralac', 'sprycel': 'dasatinib',
    'stivarga': 'regorafenib', 'sutent': 'sunitinib', 'sylvant': 'siltuximab', 'tarceva': 'erlotinib',
    'tasigna': 'nilotinib', 'taxol': 'paclitaxel', 'taxotere': 'docetaxel', 'tecentriq': 'atezolizumab',
    'tegretol': 'carbamazepine', 'temodal': 'temozolomide', 'temodar': 'temozolomide',
    'trastuzumab emtansine': 't dm1', 'treanda': 'bendamustine', 'trental': 'pentoxifylline',
    'trexall': 'methotrexate', 'tykerb': 'lapatinib', 'tyverb': 'lapatinib', 'ultomiris': 'ravulizumab',
    'velcade': 'bortezomib', 'venclexta': 'venetoclax', 'venclyxto': 'venetoclax', 'vepesid': 'etoposide',
    'vidaza': 'azacitidine', 'viprinex': 'ancrod', 'votrient': 'pazopanib', 'voydeya': 'danicopan',
    'xeloda': 'capecitabine', 'xiaflex': 'collagenase', 'xtandi': 'enzalutamide', 'xyotax': 'paclitaxel poliglumex',
    'yervoy': 'ipilimumab', 'zaltrap': 'aflibercept', 'zejula': 'niraparib', 'zocor': 'simvastatin',
    'zofran': 'ondansetron', 'zolinza': 'vorinostat', 'zortress': 'everolimus', 'zyloprim': 'allopurinol',
    'zytiga': 'abiraterone'}
NO_SUGGESTION = ["placebo", "toxic epidermal necrolysis", "My mother has breast cancer", "insulin dependent diabetes",
                 "type-1 diabetes", "grade-3 glioma", "ischemic stroke", "a plan for bevacizumab", "melanoma",
                 "osteoporosis", "hypotension", "arteritis", "myositis", "neuritis", "Graves disease", "foetal", "sedative",
                 "mutant", "colic", "again", "afatinib", "myosis"]   # A-102-13, A-103-10, A-102 D20 and D31: a real disease is never pointed at another
# A-100-14, A-101-7: never a wrong or harmful "did you mean", never one for a word a record holds
GOLD_FILE = HERE / "search-gold.tsv"
LABELS_FILE = HERE / "search-labels.json"   # reviewed labels, word for word: [question, ID, where] (round 6: X106, X134, X135,
                                            # X138, X139 changed labels and nothing else)
# what each typed name finds on its own keeps a number with its word (A-100 D11: "class III", "grade 4")
EACH = [("class III obesity", ["class III", "obesity"]),
        ("refractory Metastatic Colorectal Cancer", ["refractory", "Metastatic Colorectal Cancer"]),   # a condition the
        ("refractory Acute, Ischemic Stroke", ["refractory", "Acute Ischemic Stroke"])]                # store holds: whole
WITHIN = [("diabetes", "type I", ""), ("breast cancer", "HER2+", "14551 19304"),     # A-100-15: phrases, not words
          ("breast cancer", "Avastin", "04172 04463 06209 06791"),          # 04172 names it as what sunitinib was added to
          ("breast cancer", "bevacizumab", "04172 04463 06209 06791")]
OFF_SAID = [("nivolumab-refractory lymphoma", ["nivolumab-refractory"]), ("hepatitis A vaccine", ["hepatitis A"]),
            ("vitamin A deficiency", ["vitamin A", "deficiency"])]   # one typed name no attempt holds is said whole
NOT_READ_NOT_ASKED = ["Graft-vs-Host Disease", "graft-vs-host disease tacrolimus", "Non-Small-Cell Lung Cancer"]   # one
# typed word holds a vs or a not that is part of a name: no not-read line (round 7)
NOT_READ_ASKED = ["bevacizumab or sorafenib", "not bevacizumab", "bevacizumab vs sorafenib", "phase 1 bevacizumab",
                  "breast cancer without bevacizumab", "bevacizumab except breast cancer", "not bevacizumab for children",
                  "dasatinib or imatinib", "ketamine instead of morphine", "neither sorafenib nor sunitinib"]   # A-102 D29
# what a trial measured, why it stopped or what it was compared with: every answer that holds such a word says it is not
# what an attempt is found by (A-101-17)
MEASURE_ASKED = ["placebo", "bevacizumab efficacy", "trials stopped for lack of efficacy in diabetes", "breast cancer toxicity",
                 "withdrawn due to funding", "low enrollment", "poor accrual breast cancer", "HbA1c reduction",
                 "QT prolongation", "accrual", "enrollment"]   # A-102 D24


def gold_file() -> list:
    """the readers' batteries: (question, answer, must, never, exact, source)"""
    rows = []
    for line in GOLD_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            q, kind, must, never, exact, src = (line.split("\t") + [""] * 6)[:6]
            rows.append((q, kind, must, never, {"1": 1, "2": 2}.get(exact, 0), src))
    return rows
HEADLINES = {"yes": "Yes. We found {n}.", "found": "We found {n}.",
             "found_condition": "We found {n} where this is the patients' condition.",   # no negative (A-105-7)
             "found_mixed": "We found {n}: {t} tested it; in {c} it is the patients' condition.",
             "not": "We found {n} naming every word, the one after “not” too.",
             "some_words": "The search found no attempt for all of this.",   # what the search found, never what the
             "none": "The search found no attempt of this.",                   # records hold (the cut after A-105)
             "none_near": "The search found no attempt of this as written.",
             "not_searched": "The search does not read part of this question, so it lists no attempt.",
             "no_words": "Your question names nothing to search for."}
BODY_PARTS = frozenset("knee hip shoulder ankle wrist elbow spine back neck head eye ear nose mouth tooth teeth skin hair "
                       "heart lung liver kidney brain bone breast blood bladder colon stomach pancreas prostate ovary "
                       "uterus cervix thyroid muscle joint foot hand leg arm".split())   # the check's own list, not the search's
KINDS_ANSWERED = ("yes", "found", "some_words", "none", "not_searched", "no_words")   # round 7: no in-text listing
# the places an answer may say a word is in a record, in the order the search takes them, as a reader is told (round 5)
PLACE_SAID = {"tested": "what it tested", "condition": "a condition it studied"}   # round 7: what an attempt is matched by
# the germs whose name may be followed by "virus" or "infection" and name the same condition, the check's own list: after
# any other word those words must be held (A-104-1: breast infection answered with breast cancer trials)
GERMS = frozenset(("hepatitis a", "hepatitis b", "hepatitis c", "hepatitis d", "hepatitis e", "hepatitis", "hav", "hbv",
                   "hcv", "hiv", "hpv", "human papillomavirus", "papillomavirus", "covid19", "covid", "sar cov2", "sar cov",
                   "sar", "coronavirus", "htlv1", "epstein barr", "ebv", "cmv", "cytomegalovirus", "rsv", "influenza",
                   "herpes", "herpes zoster", "zoster", "varicella", "zika", "dengue", "ebola", "rotavirus", "norovirus"))
# given beside what a trial tested (a coating, a supportive drug), never what the search says it tested (A-102-11)
BACKGROUND = frozenset("folic acid vitamin b12 pegfilgrastim filgrastim heparin bioactive neulasta neupogen".split())
# words that make another product of a drug: a brand of the plain drug never finds them (Camptosar is not Onivyde)
FORMS = frozenset("poliglumex liposomal nanoliposomal pegylated nab albumin protein inhaled intranasal extended captisol".split())
# a drug's codes and spellings the records write (LBH589, SU011248, enoxaparine), reviewed against the registry entries
CODES = {"panobinostat": ["lbh589"], "sunitinib": ["su011248", "su11248"], "enoxaparin": ["enoxaparine"]}
# cancers the store's conditions name in more than one word, or as a word that is not on its own a cancer
CANCER_PHRASES = ["solid tumor", "brain tumor", "germ cell tumor", "carcinoid", "mycosis fungoides",
                  "gastrointestinal stromal tumor"]
# the check's own reviewed copies of the search's other names and groups (A-103-21: "aldesleukin" pointed at
# interleukin 15, "renal" added to the kidney cancer group, both unseen)
TABLES = json.loads((HERE / "search-tables.json").read_text(encoding="utf-8"))
# other names an answer must say it searched, through a chain (A-103 D13: other names that stop chaining)
OTHER_SAID = [("Avonex", "rebif")]
# Round 4 (A-101): the store is closed, so the check holds the search to rules over all of it, not only to examples.
# Every word the records test is a drug with its brands (lookup.BRANDS), one with none (lookup.NO_BRAND), or one of these,
# reviewed as not a drug's name (a device, a procedure, a describing word, a code's part): a new record's new word fails
# the check until it is classified (A-101-11)
NOT_DRUG = frozenset((
    "abdominis abi acetate acid adhesive adi adjunct alexis allograft amg amnionic analogue anastomosis angiotensin aqueous "
    "arginine arm autologous bacille ball beacon beam beta bioactive biological birthing block blood body calmette cartilage cell "
    "citrate cliniporator coated concentrate cook cord corneat corvax course cxl daily dca deiminase device dpi dressing "
    "edward endoprosthesis external fibrofix flow folfox ganglion gel gore graft gsk guerin hcl hematopoietic heptcell high "
    "histiolyticum house human hydrochloride hypothermia ide implantation infiltrating infusion inhibitor inj injection "
    "intervention intranasal investigational irradiation jnj killer knee kpro lactate laser leg lensar leo lymphocyte "
    "lymphoid mad magnetic malate membrane methyl microshunt mild monocryl myopia nasal natural nuc nucleo nucleoside "
    "nucleotide occlusion oil ointment oligog ophthalmic osteopathic ova own oxidative oxygen palm pds peanut peg pegylated "
    "phenolic phosphate phosphorylation piv plane plasmid proendotecc pta radiation radiotherapy recombinant regimen sanofi "
    "sapien sbrt seneca seprafilm session shaped short solution soproxil spectranetic stellate stem stent sublingual suis "
    "surface suture system tablet tap therapeutic therapy thrombectomy tissue tosylate total tourniquet tpi transplant "
    "transplantation transversus trichuris tumor umbilical usa vaccine valley valve vascular venous viabahn vicryl "
    "inhouse tumorinfiltrating").split())
# the words the search reads alike by their form (lookup.NORM_GROUP), each group reviewed: a group that is not here fails
# the check until it is reviewed, and kept apart (lookup.NORM_APART) if its words differ in meaning (A-101-14)
REVIEWED_FORMS = frozenset([
    'accordance according', 'achieve achieved achieving', 'advance advanced', 'appear appeared', 'birth birthing',
    'close closed', 'complete completed', 'continuation continued', 'correct corrected', 'critical critically',
    'demonstrate demonstrated', 'detect detected', 'determination determine determined', 'diabete diabetic',
    'difference different', 'discontinuation discontinued', 'enhance enhancing', 'evaluate evaluated evaluating',
    'expectation expected', 'follow followed following', 'hematologic hematological', 'hospital hospitalization',
    'implant implantation', 'injured injury', 'linked linking', 'lymphocyte lymphocytic', 'measure measured',
    'monitored monitoring', 'occurred occurrence occurring', 'optimal optimization', 'oxygen oxygenation',
    'pathologic pathological', 'premature prematurity', 'procedural procedure', 'reach reached',
    'receive received receiving', 'recurrence recurrent', 'relapse relapsed relapsing', 'repeat repeated',
    'review reviewed', 'severe severity', 'showed showing', 'survival survived', 'toxic toxicity',
    'transplant transplantation',
    # round 5 (7 Dec): the groups built from the trials' own title words too, each read and kept as one meaning
    'biologic biological', 'contain containing', 'dependence dependent', 'evaluate evaluating', 'followed following',
    'infusion infusional', 'investigate investigating', 'microdose microdosed', 'pharmacological pharmacology',
    'tolerance toleration', 'vaccination vaccine'])
TYPED = re.compile(r"[^\s,;:!?()\[\]{}\"“”‘’/|<>=*&#@^~`\\]+")


def edits(a: str, b: str) -> int:
    """letters to change, add or drop to make a into b, two side by side swapped counting once (leukemai, leukemia)"""
    d = [[i + j if not i * j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[len(a)][len(b)]



def unclear_ids(out: Path) -> set:
    """the records listed in a known-problem class whose answer, if confirmed, is Unclear"""
    f = out / "known-problems.json"
    if not f.is_file():
        return set()
    return {i for c in json.loads(f.read_text(encoding="utf-8")).get("classes", {}).values()
            if c.get("answer_if_confirmed") == "unclear" for i in c.get("ids", [])}


def check_search(stored: dict, out: Path, mod) -> list[str]:
    """What the search and the library's lists answer, held to the store: the gold set; every record found by what it
    tested and by each condition it studied, by "is X safe" (no Yes) and "has X been tried" (Yes) alike; never by a word
    only its outcome holds; the headline, the order shown and given as data, the known-problem and may-be-unclear marks,
    the counts, the examples the home page offers, and each page's robots for the launch state (L-check-41)."""
    errs = []
    listed, unclear = listed_ids(out), unclear_ids(out)
    if sorted(r["i"] for r in mod.INDEX) != sorted(stored):
        errs.append("api/lookup.py: the search's INDEX is not every issued record, once each; run build.py --function")
    for r in mod.INDEX:
        if r["i"] in stored and (r["v"] != stored[r["i"]][1]["version"] or r["a"] != stored[r["i"]][1]["counts_against_claim"]):
            errs.append(f"api/lookup.py: {r['i']} is in the search at version {r['v']}, not its current one")
        if ('class="kp"' in r["h"]) != (r["i"] in listed) or r["kp"] != (r["i"] in listed):
            errs.append(f"api/lookup.py: {r['i']}'s row in the search marks a known problem as known-problems.json does not")
        if ('class="flag"' in r["h"]) != (r["i"] in unclear) or r["mu"] != (r["i"] in unclear):
            errs.append(f"api/lookup.py: {r['i']}'s row in the search says its answer may be Unclear as known-problems.json "
                        "does not")

    asked = {}
    by_id = {r["i"]: r for r in mod.INDEX}
    seen_fields = {}

    def fields(r: dict) -> dict:
        """each place's words, read from the record's own fields here, apart from the function's token sets"""
        if r["i"] not in seen_fields:
            raw = {"tested": r["T"], "condition": r["C"], "alongside": [r["cx"]], "title": [r["ti"]],
                   "terms": [r["tg"]], "ids": [r["ids"]]}
            out = {}
            for k, v in raw.items():
                t = set(mod._tokens(" | ".join(v), data=True)) | set(mod._text_tokens(" | ".join(v)))
                out[k] = t | {mod._norm(x) for x in t}
            out["text"] = set().union(*out.values())
            seen_fields[r["i"]] = out
        return seen_fields[r["i"]]

    def holds(f: set, word: str, read: dict | None = None) -> bool:
        """the place holds the word as the question's reading gives it (type II as type 2, xl 999 as xl999), or the
        other name"""
        def all_in(toks: list) -> bool:
            return bool(toks) and all(t in f or mod._norm(t) in f for t in toks)
        return all_in([t for part in word.split() for t in (read or {}).get(part.lower(), [])]) or all_in(mod._tokens(word))

    norm = lambda x: re.sub(r"(?<!\S)(\S+) \1(?!\S)", r"\1", " ".join(   # noqa: E731
        mod._norm(t) for t in mod._tokens(x) if t not in mod.FUNCTION_WORDS))
    # a word a record writes twice (Non-small Cell Cell Lung Cancer) read once
    graph, groups, same_of = {}, {}, {}
    for k, vs in list(TABLES["other_names"].items()) + [(b, [g]) for b, g in BRAND_TRUTH.items()]:
        for v in vs:
            a, b = norm(k), norm(v)
            if a and b and a != b:
                graph.setdefault(a, set()).add(b)
                graph.setdefault(b, set()).add(a)
    for k, vs in TABLES["class_names"].items():
        groups.setdefault(norm(k), set()).update(norm(v) for v in vs)

    def same(x: str) -> set:
        """every name meaning the same as x, by the check's own tables"""
        if x not in same_of:
            seen, todo = {x}, [x]
            while todo:
                for y in graph.get(todo.pop(), ()):
                    if y not in seen:
                        seen.add(y)
                        todo.append(y)
            same_of[x] = seen
        return same_of[x]

    def earned(run: str, other: str) -> bool:
        """whether other is a name for run: one meaning the same, a kind of its group, or either with one part of it
        replaced by a name meaning the same or a kind of that part (non-small cell lung adenocarcinoma for NSCLC)"""
        names = same(run) | {k for n in same(run) for k in groups.get(n, ())}
        if other in names:
            return True
        for n in names:
            ws = n.split()
            for a in range(len(ws)):
                for b in range(a + 1, len(ws) + 1):
                    part = " ".join(ws[a:b])
                    for alt in (same(part) | groups.get(part, set())) - {part}:
                        if other in same(" ".join(ws[:a] + alt.split() + ws[b:])):
                            return True
        return False

    def one_piece(name: str, pieces: list) -> bool:
        """a name of several words written in one piece of a record's field: in order, or in any order in a term
        written inverted, with its comma (Lymphoma, Mantle-Cell)"""
        ws = [t for t in mod._tokens(name) if t not in mod.FUNCTION_WORDS]
        if len(ws) < 2:
            return True
        for p in pieces:
            ps = [t for t in mod._tokens(p) if t not in mod.FUNCTION_WORDS]
            for a in range(len(ps) - len(ws) + 1):
                if [mod._norm(t) for t in ps[a:a + len(ws)]] == [mod._norm(t) for t in ws] or \
                        ("," in p and sorted(map(mod._norm, ps[a:a + len(ws)])) == sorted(map(mod._norm, ws))):
                    return True
        return False

    def germ_before(ws: list) -> bool:
        """the typed words end with a germ's name from the check's own list, heads after it left out"""
        ws = [t for w in ws for t in mod._tokens(w)]
        while ws and ws[-1] in ("virus", "infection"):
            ws.pop()
        return any(" ".join(ws[-len(g.split()):]) == g for g in GERMS if len(ws) >= len(g.split()))

    def label_truth(q: str, d: dict) -> None:
        """every place an answer names for a record holds the words it names there (or the other name it says), and no
        place before it holds them (L-search-23: an answer states only what the record holds)"""
        u, read = mod.understand(q), {}
        for i, (_, sh, w) in enumerate(u["items"]):
            rw = u["words"][i] if i < len(u["words"]) else w
            if rw and i in u["names"]:                         # the parts searched: bevacizumab of bevacizumab-based
                read.setdefault(sh.lower(), []).append(rw)
        for x in d["records"]:
            r = by_id.get(x["id"])
            if not r:
                continue
            f, places = fields(r), [w["in"] for w in x["where"]]
            if any(p not in PLACE_SAID for p in places) or places != sorted(places, key=list(PLACE_SAID).index):
                errs.append(f"/search.json?q={q}: {x['id']} names places {places}, not the search's places in order")
                continue
            reads = [t for t in u["words"] if t and t not in mod.FUNCTION_WORDS]
            for w in x["where"]:
                for word in w["words"]:
                    other = (w.get("as") or {}).get(word, "")
                    toks = set(mod._tokens(word)) | {t for part in word.split() for t in read.get(part.lower(), [])}
                    runs = [" ".join(reads[a:b]) for a in range(len(reads)) for b in range(a + 1, min(len(reads), a + 5) + 1)
                            if toks & set(reads[a:b]) and set(reads[a:b]) <= toks]   # the words said, no others (D1)
                    if other and not any(earned(norm(r_), norm(other)) for r_ in runs):    # A-103-1, -15, D1
                        errs.append(f"/search.json?q={q}: says {x['id']} holds {word!r} as {other!r}, which is not a "
                                    "name for it")
                    if other and (holds(f[w["in"]], word, read) or norm(word) == norm(other)):
                        errs.append(f"/search.json?q={q}: says {x['id']} holds {word!r} as {other!r} in {w['in']}, which "
                                    "holds it as typed (round 6: X134)")
                    if not holds(f[w["in"]], other or word, None if other else read):
                        errs.append(f"/search.json?q={q}: says {x['id']} holds {word!r}"
                                    f"{f' (as {other})' if other else ''} in {w['in']}; it does not")
                    if other and word.lower() not in {b.lower() for b in BRAND_TRUTH} and \
                            not one_piece(other, r["T"] if w["in"] == "tested" else r["C"]):   # A-104-3, D27; a brand's
                        # drugs in any order (Kaletra)
                        errs.append(f"/search.json?q={q}: says {x['id']} holds {word!r} as {other!r} in {w['in']}, "
                                    "which does not write it in one piece")
            typed = [t.lower() for t in TYPED.findall(q)]
            heads = {h for k, h in enumerate(typed) if h in ("virus", "infection") and k and germ_before(typed[:k])}
            want = {w.lower().strip("+-") for w in d["searched"]}
            said = {t.lower().strip("+-") for p in x["where"] for w in p["words"] for t in w.split()}
            if want - said - heads:   # every word it was listed for is placed; a head only after a germ (A-104-1)
                errs.append(f"/search.json?q={q}: {x['id']} does not say where {sorted(want - said)} are in it")
            if x["matched_in"] == "tested_in_condition" and set(places) != {"tested", "condition"} or \
                    x["matched_in"] == "tested" and set(places) != {"tested"} or \
                    x["matched_in"] == "condition" and set(places) != {"condition"}:       # A-102 D16
                errs.append(f"/search.json?q={q}: {x['id']} matched as {x['matched_in']}, its words in {places}")

    def ask(q: str):
        if q not in asked:
            asked[q] = ask_once(q)
        return asked[q]

    def ask_once(q: str):
        st, hd, b = mod.answer("/search.json?q=" + quote(q, safe=""))
        if st != 200 or "application/json" not in hd.get("Content-Type", ""):
            errs.append(f"/search.json?q={q}: answers {st} {hd.get('Content-Type')}, not the search's data")
            return None
        d = json.loads(b)
        if d.get("answer") not in KINDS_ANSWERED:
            return None                                       # the lookup's answer to an ID
        kind = d["answer"]
        how = [x["matched_in"] for x in d["records"]]
        n_m = len(how)
        cond = how.count("condition")
        n = f"{n_m:,} attempt{'' if n_m == 1 else 's'}"
        negated = kind == "found" and any(x.startswith("“Not” is not read") for x in d["not_read"])
        head = HEADLINES["not" if negated else "none_near" if kind == "none" and d["did_you_mean"] else
                         ("found_condition" if cond == n_m else "found_mixed" if cond else "found") if kind == "found"
                         else kind].format(n=n, t=f"{n_m - cond:,}", c=f"{cond:,}")
        if d["headline"] != head or d["count"] != len(d["ids"]) or len(d["records"]) != len(d["ids"]) or \
                [x["id"] for x in d["records"]] != d["ids"] or \
                any(h not in ("tested", "tested_in_condition", "condition") for h in how):   # round 7: matched only
            errs.append(f"/search.json?q={q}: says {d['headline']!r} with {d['count']} and {len(d['ids'])} IDs, "
                        f"matched in {how[:6]}")
        if (kind in ("yes", "found") and not n_m) or (kind in ("some_words", "none", "not_searched", "no_words") and d["ids"]) or \
                (kind != "not_searched" and (kind == "no_words") != (not d["searched"])) or \
                (kind == "some_words" and not d["each_word"]) or (kind not in ("some_words", "not_searched") and d["each_word"]) or (kind in ("yes", "found") and d["not_on_record"]):
            errs.append(f"/search.json?q={q}: answers {kind} with {len(d['ids'])} found, searched {d['searched']}, "
                        f"not on record {d['not_on_record']}, each word {d['each_word']}")
        if kind != "yes" and not d.get("note"):
            errs.append(f"/search.json?q={q}: answers {kind} with no note")
        # "Yes" means tried: every attempt it counts tested the name (A-101-3)
        if kind == "yes" and any(h == "condition" for h in how):
            errs.append(f"/search.json?q={q}: says Yes, but in {how.count('condition')} of them it is the patients' "
                        "condition, not what was tested")
        # what was not read is said in every answer (A-101-16)
        low = [w.lower() for w in TYPED.findall(q)]
        low = [w for k, w in enumerate(low) if not (w == "without" and k and low[k - 1] == "or")
               and not (w == "not" and low[k + 1:k + 3] == ["otherwise", "specified"])]   # optional; NOS
        if kind != "no_words" and any(w in ("or", "not", "vs", "versus", "without", "except") for w in low) \
                and not d["not_read"]:
            errs.append(f"/search.json?q={q}: holds “or”, “not” or a comparison and does not say it did not read it")
        # a word said to find no record finds none on its own (A-101-15, round 5)
        for x in d["not_on_record"]:
            alone = d if x == q else ask(x)
            if alone and alone["ids"]:
                errs.append(f"/search.json?q={q}: says no record is found for {x!r}; /search?q={x} finds "
                            f"{len(alone['ids'])}")
        label_truth(q, d)
        # every word typed is said, searched or set aside (A-99-13)
        kept = q[:300]                                        # never inside a word (A-101-19), worked out here apart
        if len(q) > 300 and not q[300].isspace() and not kept[-1].isspace() and re.search(r"\s", kept.strip()):
            kept = re.sub(r"\S+$", "", kept)
        past = len(q[len(kept):].split())
        if d["words_past_cut"] != past:
            errs.append(f"/search.json?q={q[:40]}…: says {d['words_past_cut']} words were past the cut, not {past}")
        clean = re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00ad\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]",
                       "", unicodedata.normalize("NFKC", re.sub("[\u00b2\u00b3\u00b9\u2070-\u2089]", " ",
                                                                re.sub("[\u2122\u2120\u00ae\u00a9]", "", kept))))
        clean = re.sub(r"<[^<>]{1,20}>", " ", html.unescape(clean))   # a tag is not a word (A-101-9, round 5), written
        clean = re.sub("[\u2010-\u2015\u2212\ufe63\uff0d]", "-", clean)   # as &lt;b&gt; too; every dash is a hyphen
        typed = [w.strip(".'’-+") for w in TYPED.findall(clean) if re.search(r"[^\W_]", w)]   # 🧬 is not a word
        said = [w.lower() for w in d["searched"] + d["set_aside"]]
        unsaid = [w for w in typed if w and w.lower() not in said and w not in ("+", "-")]
        if unsaid:
            errs.append(f"/search.json?q={q}: does not say it searched for or set aside {unsaid[:4]}")
        if {w for x in d["not_on_record"] for w in x.split()} - set(d["searched"]):
            errs.append(f"/search.json?q={q}: names {d['not_on_record']} as on no record, but not as searched")
        for x in d["records"]:
            if x["known_problem"] != (x["id"] in listed) or x["answer_may_be_unclear"] != (x["id"] in unclear):
                errs.append(f"/search.json?q={q}: {x['id']}'s known_problem or answer_may_be_unclear is not as "
                            "known-problems.json says")
        return d

    def matched_ids(d) -> set:
        """the records an answer matches as tested or studied: since round 7 every record it lists"""
        return set(d["ids"])

    for q, kind, must, never in GOLD:
        d = ask(q)
        if d is None:
            continue
        missed = _ids(must) - set(d["ids"])
        wrong = _ids(never) & matched_ids(d)
        if d["answer"] != kind or missed or wrong:
            errs.append(f"/search?q={q}: answers {d['answer']} (the gold set: {kind}); misses {sorted(missed)[:4]}; finds "
                        f"{sorted(wrong)[:4]}, which it must not")
    for one, other in SAME:
        a, b = ask(one), ask(other)
        if a and b and matched_ids(a) != matched_ids(b):
            errs.append(f"/search?q={other}: finds {len(b['ids'])}, not the {len(a['ids'])} that {one!r} finds")
    for typo, word in SUGGESTED:
        d = ask(typo)
        if d and word not in [x["on_record"] for x in d["did_you_mean"]]:
            errs.append(f"/search?q={typo}: does not offer {word!r}, the closest word on record")
    for q in NO_SUGGESTION:
        d = ask(q)
        if d and d["did_you_mean"]:
            errs.append(f"/search?q={q}: offers {d['did_you_mean']}, a word that is not what was meant")
    for q, kind, must, never, exact, src in gold_file():
        d = ask(q)
        if d is None:
            errs.append(f"search-gold.tsv: {q!r} is not answered as a search")
            continue
        missed = _ids(must) - set(d["ids"])
        wrong = _ids(never) & matched_ids(d)
        extra = set(d["ids"]) - _ids(must) if exact else set()
        if d["answer"] != kind or missed or wrong or extra:
            errs.append(f"/search?q={q}: answers {d['answer']} with {len(d['ids'])} (search-gold.tsv, {src}: {kind}); misses "
                        f"{sorted(missed)[:4]}; finds {sorted(wrong | extra)[:4]}, which it must not")
    # each word's count is what its own search answers, so a count never contradicts its link (A-100-7); together they
    # are every typed name, none of them twice, and never the whole question again
    for q in [g[0] for g in GOLD] + [g[0] for g in gold_file()]:
        d = ask(q)
        each = (d or {}).get("each_word", [])
        for x in each:
            sub = ask(x["words"])
            got = sub["count"] if sub and sub["answer"] in ("yes", "found") else 0
            if got != x["count"] or (sub and (sub["answer"] == "no_words") == x["searched"]):
                errs.append(f"/search?q={q}: says {x['words']!r} finds {x['count']} (searched: {x['searched']}); "
                            f"/search?q={x['words']} finds {got} ({sub and sub['answer']})")
        if each and (len({x["words"] for x in each}) != len(each) or (len(each) == 1 and len(d["searched"]) > 1)
                     or {w for x in each for w in x["words"].split()} - set(d["searched"])):
            errs.append(f"/search?q={q}: each word on its own is {[x['words'] for x in each]}, not the names typed")
    for q, rid, where in json.loads(LABELS_FILE.read_text(encoding="utf-8")):
        d = ask(q)
        got = next((x["where"] for x in (d or {}).get("records", []) if x["id"] == rid), None)
        if got != where:
            errs.append(f"/search.json?q={q}: says where {rid} holds it as {json.dumps(got, ensure_ascii=False)[:160]}; "
                        f"search-labels.json, reviewed, says {json.dumps(where, ensure_ascii=False)[:160]}")
    for q, want in EACH:
        d = ask(q)
        if d and [x["words"] for x in d["each_word"]] != want:
            errs.append(f"/search?q={q}: each word on its own is {[x['words'] for x in d['each_word']]}, not {want}")
    for q in sorted(BODY_PARTS):   # the guide: a body part on its own is never answered Yes (A-104-13, knee)
        d = ask(q)
        if d and d["answer"] == "yes":
            errs.append(f"/search?q={q}: a body part on its own is answered Yes")
    for q, off in OFF_SAID:
        d = ask(q)
        if d and d["not_on_record"] != off:
            errs.append(f"/search?q={q}: says no attempt holds {d['not_on_record']}, not {off}")
    for q in NOT_READ_NOT_ASKED:
        d = ask(q)
        if d and d["not_read"]:
            errs.append(f"/search?q={q}: says it did not read part of one word: {d['not_read'][:2]}")
    for q in NOT_READ_ASKED:
        d = ask(q)
        if d and not d["not_read"]:
            errs.append(f"/search?q={q}: does not say what it did not read")
    for q, within, ids in WITHIN:
        page = mod.answer("/search?q=" + quote(q) + "&in=" + quote(within))[2].decode("utf-8")
        got = set(re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', page))
        if got != _ids(ids):
            errs.append(f"/search?q={q}&in={within}: search within lists {sorted(got)[:4]}, not {sorted(_ids(ids))[:4]}")
    # what the page says beside the data: words not on record, did you mean, other names, what was searched (A-100)
    for q, d in list(asked.items()):
        for x in (d or {}).get("did_you_mean", []):
            if edits(x["word"].lower(), x["on_record"].lower()) > 1:
                errs.append(f"/search?q={q}: offers {x['on_record']!r} for {x['word']!r}, more than one letter off")
    for q in ["sunitnib", "brest cancer", "Avastin", "lamivudine hepatitis B", "whether aspirin works", "metformin",
              "liver failure", "insulin dependent diabetes", "Steri-Drape", "Sutent kidney cancer",
              "not bevacizumab for children", "sunitinib vegetables", "bevacizumab", "melonoma", "placebo", "dasatinib or imatinib",
              "Has surgery been tried?", "sunitinib breast cancer failure", "transplantation", "NK cell"]:   # the last two mix
              # tested and condition rows, so their rows carry labels (round 7)
        d, raw = ask(q), mod.answer("/search?q=" + quote(q))[2].decode("utf-8")
        page = html.unescape(raw)
        if d and ((d["did_you_mean"] and "Did you mean" not in page) or (d["other_names"] and "Also searched as:" not in page)
                  or (d["not_on_record"] and "The search finds no attempt for:" not in page)
                  or (d["searched"] and "Searched for:" not in page)
                  or (d["set_aside"] and f"Set aside: {', '.join(dict.fromkeys(d['set_aside']))}." not in page)
                  or any(x not in page for x in d["not_read"])):
            errs.append(f"/search?q={q}: the page does not say what the data says it searched, missed or would suggest")
        # each word's link searches that word, the same words the data names (A-101 D24)
        links = re.findall(r'<li><a href="/search\?q=([^"]+)">', raw.split('<ul class="each">')[1]) if '<ul class="each">' in raw else []
        if d and links != [quote_plus(x["words"]) for x in d["each_word"] if x["count"]]:
            errs.append(f"/search?q={q}: each word's links {links[:3]} are not the words it counts")
        # a record found as the patients' condition beside ones that tested it says on its row where each word is, as its
        # data says; no other row carries a label (round 7)
        hows = {x["matched_in"] for x in (d or {}).get("records", [])}
        for x in (d or {}).get("records", [])[:50]:
            row = re.search(r'<li><a class="s" href="/r/' + x["id"] + r'">.*?</li>', raw, re.S)
            label = re.search(r'<p class="where">([^<]*)</p>', row.group(0)) if row else None
            said = "Your words in this record: " + "; ".join(
                ", ".join(w + (f" (as {(p.get('as') or {}).get(w)})" if (p.get("as") or {}).get(w) else "")
                          for w in p["words"]) + ": " + PLACE_SAID[p["in"]] for p in x["where"]) + "."
            labelled = x["matched_in"] == "condition" and len(hows) > 1
            if (labelled and (not label or html.unescape(label.group(1)) != said)) or (label and not labelled):
                errs.append(f"/search?q={q}: {x['id']}'s row does not say where its words are as its data does")
    for q in MEASURE_ASKED:
        d = ask(q)
        if d and not any("not by what it measured, why it stopped or what it was compared with" in x for x in d["not_read"]):
            errs.append(f"/search?q={q}: does not say what a trial measured, why it stopped or what it was compared with "
                        "is not what an attempt is found by")
    # an ID with other words offers both, on the page and as data (A-99-23, A-100-16)
    first_id = sorted(stored)[0]
    words = "bevacizumab breast cancer"
    page = mod.answer("/search?q=" + quote(f"{first_id} {words}"))[2].decode("utf-8")
    data = json.loads(mod.answer("/search.json?q=" + quote(f"{first_id} {words}"))[2] or b"{}")
    if f'/search?q={html.escape(quote_plus(words), quote=True)}"' not in page or f"/r/{first_id}" not in page \
            or data.get("answer") != "id_and_words" or f"/r/{first_id}" not in data.get("record", "") \
            or data.get("words") != words or data.get("search") != "https://deepfind.com/search.json?q=" + quote_plus(words):
        errs.append(f"/search?q={first_id} {words}: does not offer both the record and the search, on the page and as data")
    # any page of an answer past its end is its last page (A-99-14)
    d = ask("cancer")
    if d and d["count"] > 50:
        last = -(-d["count"] // 50)
        a = mod.answer("/search?q=cancer&page=999999999999999")[2].decode("utf-8")
        b = mod.answer(f"/search?q=cancer&page={last}")[2].decode("utf-8")
        one = mod.answer("/search?q=cancer")[2].decode("utf-8")
        if len(re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', one)) != 50:
            errs.append("/search?q=cancer: its first page does not list 50 attempts (pages of 50)")
        if re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', a) != re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', b):
            errs.append("/search?q=cancer&page=999999999999999: is not the answer's last page")
    # a title's patients never name what the trial tested (A-99 X19)
    for r in mod.INDEX:
        on = stored[r["i"]][1]["tested_on"]["description"]
        registry = {c.strip().lower() for c in re.sub(r"\s*\([^)]*enrol[^)]*\)", "", on).split(": ", 1)[-1].split("; ")}
        tested = {w for t in r["T"] for w in re.findall(r"[a-z0-9]+", t.lower())}
        for c in r["C"]:
            shared = set(re.findall(r"[a-z0-9]+", c.lower())) & tested - {"and", "the", "with", "cancer", "cell", "of", "or"}
            if c.lower() not in registry and {w for w in shared if len(w) > 2}:
                errs.append(f"api/lookup.py: {r['i']}'s condition {c!r}, from its title, names what it tested")
    # the guide's How to search, held to what the search does (A-99 X15)
    guide = html.unescape((out / "guide.html").read_text(encoding="utf-8"))
    m = re.search(r"Words that only ask or describe are set aside, such as ([a-z, ]+?) or ([a-z]+),", guide)
    if not m:
        errs.append("guide.html: How to search no longer names the words it sets aside, which this check holds")
    else:
        for w in [x.strip() for x in m.group(1).split(",")] + [m.group(2)]:
            d = ask(f"{w} bevacizumab")
            if d and w not in [x.lower() for x in d["set_aside"]]:
                errs.append(f"guide.html: says {w!r} is set aside; /search?q={w} bevacizumab searches it")
    m = re.search(r"Spellings, plurals, numbers and forms of a word are read alike \(([^)]*)\)", guide)
    if not m:
        errs.append("guide.html: How to search no longer names the words it reads alike, which this check holds")
    for a, b in re.findall(r"([\w\- ]+?) and ([\w\- ]+?)(?:,|$)", m.group(1) if m else ""):
        da, db = ask(a.strip()), ask(b.strip())
        if not da or not db or da["ids"] != db["ids"] or not da["ids"]:
            errs.append(f"guide.html: says {a.strip()!r} and {b.strip()!r} are read alike; the search answers them apart")
    # every record is found by what it tested and by each condition it studied, unless the words only describe (a
    # registry condition "Toxicity"); "is X safe" finds the same and never says Yes; "has X been tried" says Yes
    for r in mod.INDEX:
        for x in r["T"] + r["C"]:
            if set(mod._tokens(x)) & BACKGROUND:                # a supportive drug is not what the search says it tested
                continue
            d = ask(x)
            if d and r["i"] not in matched_ids(d) and d["answer"] != "no_words":
                errs.append(f"/search?q={x}: does not match {r['i']}, which tested it or studied it ({d['answer']})")
        t0 = r["T"][0]
        a, s, h = ask(t0), ask(f"is {t0} safe"), ask(f"has {t0} been tried")
        if a and s and h and a["answer"] == "yes" and (s["ids"] != a["ids"] or s["answer"] != "found" or
                                                       h["ids"] != a["ids"] or h["answer"] != "yes"):
            errs.append(f"/search?q={t0}: asked whether it is safe or has been tried, the answers differ from its own")
    # Rules over the whole store (round 4, A-101): a record is never left out of the answer to what it tested and a
    # condition it studied, typed as a reader would (clofarabine Refractory Multiple Myeloma, atacicept Lupus Nephritis);
    # every abbreviation a condition gives in brackets finds its record; "cancer" finds every record whose condition
    # names a cancer; every word the records test is classified; every group of words read alike was reviewed
    for r in mod.INDEX:
        drugs = list(dict.fromkeys(mod.SURFACE.get(w, w) if mod._tokens(mod.SURFACE.get(w, w)) == [w] else w
                                   for t in r["_T"] for w in sorted(t) if w.isalpha() and len(w) > 3
                                   and mod.DF.get(w, 0) <= mod.SPECIFIC and w not in mod.GENERIC_NOUNS
                                   and w not in mod.FUNCTION_WORDS and w not in mod.QUESTION_WORDS and w not in NOT_DRUG
                                   and w not in BACKGROUND))
        for drug in drugs[:3]:
            for c in r["C"]:
                d = ask(f"{drug} {c}")
                if d and r["i"] not in matched_ids(d):     # matched, never only listed (A-102-19, L-check-56)
                    errs.append(f"/search?q={drug} {c}: does not match {r['i']}, which tested {drug} in {c} "
                                f"({d['answer']})")
        for c in r["C"]:
            # an abbreviation the record spells out before it is searched as that (A-102 D13: PV as pemphigus vulgaris
            # changed no record found, since the record writes PV, only the other name the answer says it used)
            for m in re.finditer(r"([A-Za-z][\w'-]*(?:\s+[A-Za-z][\w'-]*)*)\s*\(([A-Za-z]{2,6})\)", c):
                ws, ab = m.group(1).split(), m.group(2)
                full = " ".join(ws[-len(ab):]) if len(ws) >= len(ab) else ""
                if full and "".join(w[0] for w in ws[-len(ab):]).lower() == ab.lower():
                    d = ask(ab)
                    said = {" ".join(mod._tokens(x["searched"])) for x in (d or {}).get("other_names", [])}
                    if d and " ".join(mod._tokens(full)) not in said:
                        errs.append(f"/search?q={ab}: is not searched as {full!r}, which {r['i']} spells it out as "
                                    f"(it says {sorted(said)[:3]})")
            for ab in re.findall(r"\(([A-Za-z0-9-]{2,8})\)", c):
                d = ask(ab)
                if d and r["i"] not in matched_ids(d):
                    errs.append(f"/search?q={ab}: does not find {r['i']}, whose condition names it ({c})")
    d = ask("cancer")
    cancer_words = {t for x in CANCERS for t in mod._tokens(x)}
    phrases = [set(mod._tokens(x)) for x in CANCER_PHRASES]

    def a_cancer(c: str) -> bool:
        t = set(mod._tokens(c))
        return bool(t & cancer_words) or any(p <= t for p in phrases)
    for r in mod.INDEX:
        is_cancer = any(a_cancer(c) for c in r["C"])
        if d and is_cancer and r["i"] not in matched_ids(d):
            errs.append(f"/search?q=cancer: does not match {r['i']}, whose condition names a cancer ({r['C'][0]})")
        if d and not is_cancer and r["i"] in matched_ids(d):      # A-102 D3: lupus and alopecia read as cancers
            errs.append(f"/search?q=cancer: matches {r['i']}, none of whose conditions names a cancer ({r['C'][0]})")
    if any("hodgkin" in c.lower() and "non" not in c.lower() for r in mod.INDEX for c in r["C"]):
        errs.append("api/lookup.py: a condition names Hodgkin lymphoma, and NHL is read as every lymphoma: no longer so")
    for name, theirs in (("other_names", mod.OTHER_NAMES), ("class_names", mod.CLASS_NAMES)):
        ours = TABLES[name]
        theirs = {k: [v] if isinstance(v, str) else list(v) for k, v in theirs.items()}
        for k in sorted(set(ours) | set(theirs)):
            if ours.get(k) != theirs.get(k):
                errs.append(f"api/lookup.py: {name} reads {k!r} as {theirs.get(k)!r}; search-tables.json, reviewed, says "
                            f"{ours.get(k)!r}")
    for q, other in OTHER_SAID:
        d = ask(q)
        if d and " ".join(mod._tokens(other)) not in {" ".join(mod._tokens(x["searched"])) for x in d["other_names"]}:
            errs.append(f"/search?q={q}: does not say it searched {other!r}, a name meaning the same through a chain")
    if mod.BRANDS != BRAND_TRUTH:                                  # A-102 D2: a swapped brand changed no approved text
        for b in sorted(set(mod.BRANDS) | set(BRAND_TRUTH)):
            if mod.BRANDS.get(b) != BRAND_TRUTH.get(b):
                errs.append(f"api/lookup.py: reads the brand {b!r} as {mod.BRANDS.get(b)!r}; the reviewed table says "
                            f"{BRAND_TRUTH.get(b)!r}")
    for b, g in BRAND_TRUTH.items():
        d = ask(b)
        if not d:
            continue
        want = set(mod._tokens(g))
        names = [want, set(mod._tokens(b))] + [set(mod._tokens(c)) for w in want for c in CODES.get(w, [])]
        tested = set()
        for r in mod.INDEX:
            for seg in r["T"]:
                t = set(mod._tokens(seg, data=True))
                if any(n <= t for n in names) and not (t & FORMS) - want and not want & BACKGROUND:
                    tested.add(r["i"])
        got = {x["id"] for x in d["records"] if x["matched_in"] in ("tested", "tested_in_condition")}
        said = {x["id"] for x in d["records"] if any(w["in"] == "tested" for w in x["where"])}   # every row (A-103-9)
        if got - tested or said - tested or (tested and (tested - got or d["answer"] not in ("yes", "found"))):
            errs.append(f"/search?q={b}: answers {d['answer']}, tested in {sorted(got)[:4]}; the records that tested {g} "
                        f"are {sorted(tested)[:4]}")
    gens = set()
    for b, g in mod.BRANDS.items():
        gens |= set(mod._tokens(g)) | set(mod._tokens(b))
    for w in list(gens):
        for o in mod.OTHER.get(w, ()):
            gens |= set(o.split())
    for w in sorted(mod.TESTED_VOCAB):
        if w.isalpha() and len(w) > 2 and w not in mod.FUNCTION_WORDS and w not in gens and w not in mod.NO_BRAND \
                and w not in NOT_DRUG:
            errs.append(f"api/lookup.py: {w!r}, a word a record tests, is in neither BRANDS, NO_BRAND nor NOT_DRUG")
    for g in sorted({" ".join(sorted(v)) for v in mod.NORM_GROUP.values() if len(v) > 1} - REVIEWED_FORMS):
        errs.append(f"api/lookup.py: reads {g!r} alike by form, a group not reviewed (REVIEWED_FORMS or NORM_APART)")
    # never found by a word that only its outcome holds (A-98: what a trial measured is not what it tested)
    for r in mod.INDEX[::6]:
        tc = " ".join(r["T"] + r["C"]).lower()
        rec = stored[r["i"]][1]
        for w in sorted({w for w in re.findall(r"[a-z]{7,}", rec["outcome"]["description"].lower()) if w[:6] not in tc})[:3]:
            d = ask(w)
            if d and r["i"] in matched_ids(d):
                errs.append(f"/search?q={w}: finds {r['i']}, whose outcome holds that word but not what it tested or "
                            "studied, as if it did")
    open_ = launch_open()
    for q in list(build_examples()) + [g[0] for g in GOLD[:6]]:
        d = ask(q)
        if not d or not d["ids"]:
            continue
        page = mod.answer("/search?q=" + quote(q, safe=""))[2].decode("utf-8")
        shown = re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', page)
        if shown[:50] != d["ids"][:50]:
            errs.append(f"/search?q={q}: the page lists {shown[:3]}..., the data {d['ids'][:3]}...: not one order")
        if f"Searched for: {' '.join(d['searched'])}." not in html.unescape(page):
            errs.append(f"/search?q={q}: the page does not say what it searched for")
        for rid in shown:
            row = re.search(r'<li><a class="s" href="/r/' + rid + r'">.*?</li>', page, re.S).group(0)
            if ('class="kp"' in row) != (rid in listed) or ('class="flag"' in row) != (rid in unclear):
                errs.append(f"/search?q={q}: {rid}'s row marks a known problem or a may-be-Unclear answer as "
                            "known-problems.json does not")
        robots = re.search(r'name="robots" content="([^"]*)"', page).group(1)
        if robots != ("noindex, follow" if open_ else "noindex, nofollow"):
            errs.append(f"/search?q={q}: robots {robots!r}; an answer is noindex, follow (noindex, nofollow while closed)")
        if d["set_aside"] and f"Set aside: {', '.join(dict.fromkeys(d['set_aside']))}." not in html.unescape(page):
            errs.append(f"/search?q={q}: the page does not say what it set aside")
        tiers = {x["confidence_tier"] for x in d["records"]}
        if ("&amp;order=high" in page) != (len(tiers) > 1):
            errs.append(f"/search?q={q}: offers an order by confidence with {len(tiers)} tier(s) among the attempts found")
        # search within reads whole words (A-99 X12): a word cut short finds only records holding the cut word itself
        word = max([w for w in d["searched"] if w.isalpha()] or [""], key=len)
        if len(word) > 6:
            cut = word[:-2].lower()
            narrowed = mod.answer("/search?q=" + quote(q, safe="") + "&in=" + quote(cut))[2].decode("utf-8")
            whole = [i for i in d["ids"] if re.search(r"(?<![a-z0-9])" + re.escape(cut) + r"(?![a-z0-9])",
                                                      json.dumps(stored[i][1], ensure_ascii=False).lower())]
            if sorted(re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', narrowed)) != sorted(whole)[:50]:
                errs.append(f"/search?q={q}&in={cut}: search within does not read whole words")
    # an ID typed into the search is the lookup's own answer, never searched (request 49): the first issued ID however
    # written, one that fails its check digits, a draft's and the issued record's registry number
    first = sorted(stored)[0]
    bad = first[:12] + ("%02d" % ((int(first[12:]) + 1) % 97 or 2))
    reg = stored[first][1]["source"]["record_id"]
    for typed in (first, first.lower(), f"DeepFind record {first}", bad, reg, f"{first} v1"):
        for path in ("/search?q=", "/search.json?q="):
            got, own = mod.answer(path + quote(typed, safe="")), mod.answer("/lookup?id=" + quote(typed, safe=""),
                                                                            force="json" if ".json" in path else "")
            if got[0] != own[0] or got[1].get("Location") != own[1].get("Location") or \
                    (".json" in path and got[2] != own[2]) or \
                    (".json" not in path and getattr(own, "reason", None) and f'data-reason="{own.reason}"' not in got[2].decode()):
                errs.append(f"{path}{typed}: is not the lookup's answer ({got[0]} {got[1].get('Location', '')} against "
                            f"{own[0]} {own[1].get('Location', '')})")
    ex = build_examples()
    kinds = [json.loads(mod.answer("/search.json?q=" + quote(q, safe=""))[2])["answer"] for q in ex]
    if any(k not in ("yes", "found") for k in kinds[:3]) or kinds[3] != "found" or kinds[4] != "none":
        errs.append(f"build.SEARCH_EXAMPLES: answer {kinds}; the home page offers three found, one question that is not "
                    "whether it was tried, and one with no record: choose examples the records answer so")
    page = mod.answer("/search")[2].decode("utf-8")
    robots = re.search(r'name="robots" content="([^"]*)"', page).group(1)
    if robots != ("index, follow" if open_ else "noindex, nofollow"):
        errs.append(f"/search: robots {robots!r}, not as launch.json says")
    # the library's lists: each counts and lists exactly the store's records with its value
    for path, (dim, value, label, _, _) in mod.LISTS.items():
        key = {"fields": lambda r: r.get("field") or "", "kinds": lambda r: r["failure_type"],
               "confidence": lambda r: r["confidence_tier"], "sources": lambda r: r["source"]["name"]}[dim]
        should = sorted(rid for rid, (_, r) in stored.items() if key(r) == value)
        got, page_n = [], 1
        while True:
            st, _, b = mod.answer(f"{path}?page={page_n}" if page_n > 1 else path)
            page = b.decode("utf-8")
            got += re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', page)
            if st != 200 or 'rel="next"' not in page or page_n > 50:
                break
            page_n += 1
        if sorted(got) != should:
            errs.append(f"{path}: lists {len(got)} records over {page_n} pages; the store has {len(should)} with {label}")
        last_ids = re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', page)
        beyond = mod.answer(f"{path}?page=99999999999999")[2].decode("utf-8")
        if re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', beyond) != last_ids:
            errs.append(f"{path}?page=99999999999999: is not its last page (A-99-14)")
        first = mod.answer(path)[2].decode("utf-8")
        if f"{len(should):,} record{'' if len(should) == 1 else 's'}." not in first:
            errs.append(f"{path}: does not say it lists {len(should):,} records")
        if not re.search(r'name="robots" content="' + ("index, follow" if open_ else "noindex, nofollow") + '"', first):
            errs.append(f"{path}: its robots are not as launch.json says for a list")
        lib = (out / "library.html").read_text(encoding="utf-8")
        tile = re.search(r'<a href="' + re.escape(path) + r'">.*?<span class="n">([\d,]+) records?</span>', lib, re.S)
        if not tile or int(tile.group(1).replace(",", "")) != len(should):
            errs.append(f"library.html: the tile for {path} does not count its {len(should)} records")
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
    if sorted(rid for rid, _ in rows) != sorted(stored):
        errs.append("/r: its rows are not exactly the issued records")
    page_r = f.read_text(encoding="utf-8")
    marked = set(re.findall(r'href="/r/(DF\d{12})">[^<]*</a>(?:<p class="flag">[^<]*</p>)?<p class="meta">(?:(?!</p>).)*'
                            r'<span class="kp">Known problem</span>', page_r))
    flagged = set(re.findall(r'href="/r/(DF\d{12})">[^<]*</a><p class="flag">Counts against its own claim for now; a known problem '
                             r'may make it Unclear \(its page says why\)\.</p><p class="meta">', page_r))
    classes = (json.loads(STORE_KP[0].read_text(encoding="utf-8"))["classes"].values()
               if STORE_KP and STORE_KP[0].is_file() else [])
    listed = {i for c in classes for i in c["ids"]}
    unclear = {i for c in classes if c.get("answer_if_confirmed") == "unclear" for i in c["ids"]}
    if marked != listed:
        errs.append(f"/r: the rows marked as having a known problem ({len(marked)}) are not the store's list ({len(listed)})")
    if flagged != unclear:
        errs.append(f"/r: the rows flagged as maybe Unclear ({len(flagged)}) are not the store's list of them ({len(unclear)})")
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
            if reg != f"not known<small>{SHOWN_REGISTERED_UNKNOWN}</small>" or \
                    f"Registered in advance: not known ({SHOWN_REGISTERED_UNKNOWN})" not in t.splitlines():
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


def check_dates(out: Path) -> list[str]:
    """every date a page shows is the date its datetime gives (A-97: '6 Dec 2026' shown as '5 Dec 2026' passed, since
    only the datetime was held to the ledger)"""
    errs = []
    for f in sorted(out.rglob("*.html")):
        for dt, shown in re.findall(r'<time datetime="([^"]+)">([^<]*)</time>', f.read_text(encoding="utf-8")):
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
        if not q or html.unescape(q.group(1)) != aim:
            errs.append(f"{rid}: its page does not give the source's aim in the source's words")
    want("Version", version_row(r, HISTORY_LINES.get(rid, [])))
    if r["content_hash"] not in rows.get("Content hash", ""):
        errs.append(f"{rid}: its page does not give its content hash")
    cite = re.search(r'<p class="cite">(.*?)</p>', h, re.S)
    own = f"DeepFind ({r['dates']['added'][:4]}). Record {rid}, version {r['version']}: {r['summary']} {r['url']}/v{r['version']}"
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
        want_lines.append(f"- {k.replace('_', ' ').capitalize()}: {u}")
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
                  r"Gene|Organism|Other|Behaviour|Procedure)</dt><dd>(.*?)(?:<small>(.*?)</small>)?</dd></div>", h, re.S)]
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
        if path == "/lookup" or path in function_paths():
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
        want = ([SITE + p for p in SITE_PAGES] + [SITE + p for p in function_paths()[2:]]
                + [f"{SITE}/r/{rid}" for rid in sorted(stored) if rid not in listed])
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
        shown = set(re.findall(r"<dt><code>([a-z_]+)</code></dt>", api.read_text(encoding="utf-8")))
        real = lookup_reasons()
        if shown != real:
            errs.append(f"api.html: lists the lookup's reasons {sorted(shown)}; the function gives {sorted(real)}")
    return errs


def served(out: Path, url: str) -> bool:
    """Whether this site serves an address (absolute on deepfind.com, or a path): a file, a page, the lookup, or an /r/
    address the lookup answers."""
    path = url[len(SITE):] if url.startswith(SITE) else url
    path = (path or "/").split("#")[0].split("?")[0]
    if path in ("/lookup", "/") or path in function_paths():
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
        e = next(x for x in ledger_lines if x["version"] == r["version"])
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
                want_v.append({"version": n, "address": at, "data": at + ".json", "content_hash": e["content_hash"],
                               "date": e["date"], "made_by": {"kind": "import", "name": e.get("mapper")},
                               "why": e.get("why"), "changed": e.get("changed"), "material": e.get("material"),
                               "current": n == r["version"]})
            if doc.get("id") != rid or doc.get("current_version") != r["version"] or doc.get("status") != r["status"] \
                    or doc.get("versions") != want_v:
                errs.append(f"{rid}: versions.json is not its ledger lines")
        else:
            errs.append(f"{rid}: no versions.json")
        page = (out / "r" / f"{rid}.html").read_text(encoding="utf-8") if (out / "r" / f"{rid}.html").is_file() else ""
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
                        or set(html.unescape(nm.group(3)).split("; ")) != words:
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
                return set(m.group(1).split("; ")) if m else set()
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
            if not shown_t or set(shown_t.group(1).split("; ")) != set(since) or not shown_h \
                    or set(html.unescape(shown_h.group(1)).split("; ")) != set(since):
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
        if f.is_file() and want not in f.read_text(encoding="utf-8"):
            errs.append(f"{name}: does not give the lookup's statuses and fields as build.REASONS has them")
    # what the issued records say about their claims (A-84), on every page that says what the library holds
    build.set_ledger(store)
    line = build.verdicts(recs)
    for name, want in (("llms.txt", line), ("api.html", build.code(line)), ("bulk/index.html", build.code(line)),
                       ("index.html", build.code(line)), ("r/index.html", build.code(line))):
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
        if n_known and (not said or (int(said.group(1).replace(",", "")), int(said.group(2).replace(",", ""))) != (n_known, len(recs))):
            errs.append(f"build.verdicts: does not say that {n_known} of the {len(recs)} have a known problem, as "
                        "known-problems.json lists them")
    if line.startswith("Every record so far counts against its claim") and set(counted) != {"yes"}:
        errs.append("build.verdicts: says every record counts against its claim; the store says otherwise")

    # the format the store's own workflows check with is the one the site is built with (third blind read, 5 Dec 2026)
    lock = dict(re.findall(r"(?m)^([A-Z_]+)=(\S+)$", (Path(__file__).resolve().parent / "site.lock").read_text(encoding="utf-8")))
    for wf in sorted((store / ".github" / "workflows").glob("*.yml")):
        for ref in re.findall(r"(?m)^\s+ref: ([0-9a-f]{40})$", wf.read_text(encoding="utf-8")):
            if ref != lock.get("FORMAT_COMMIT"):
                errs.append(f"store {wf.name}: checks with format {ref[:7]}; the site is built with {lock.get('FORMAT_COMMIT', '?')[:7]}")
    # a dated promise on the page is kept or changed: the first snapshot's date (third blind read)
    import datetime
    bulk = (out / "bulk" / "index.html").read_text(encoding="utf-8") if (out / "bulk" / "index.html").is_file() else ""
    if "the first is due on 1 January 2027" in bulk and datetime.date.today() > datetime.date(2027, 1, 1):
        errs.append("bulk/index.html: still says the first snapshot is due on 1 January 2027; list the snapshots")
    # the list of snapshots (the design's layout, 6 Dec 2026): each row not made yet names the day and due date the
    # sentence gives, and none stays "not made yet" once it is due
    for day_, due_ in re.findall(r'<li class="due"><div class="sn"><b>([^<]*)</b> <span>due ([^<]*)</span> <small>not made yet</small>', bulk):
        if f"the first is due on {due_}, holding every record issued by {day_}." not in bulk:
            errs.append(f"bulk/index.html: its snapshot row ({day_}, due {due_}) is not the snapshot the page says is due")
        try:
            due_day = datetime.datetime.strptime(due_, "%d %B %Y").date()
        except ValueError:
            errs.append(f"bulk/index.html: its snapshot row's due date {due_!r} is not a date")
            continue
        if datetime.datetime.now(datetime.timezone.utc).date() > due_day:
            errs.append(f"bulk/index.html: the snapshot of {day_} was due on {due_} and is still 'not made yet'; list it")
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
        if "the field just before `counts_against_claim`" in line and keys[keys.index("counts_against_claim") - 1] != "stop_reasons_by":
            errs.append(f"{r['id']}: stop_reasons_by is not the field just before counts_against_claim, as the pages say")
            break
        if "whyStopped" in line and "whyStopped" not in r["source"].get("original_labels", {}):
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
            t = re.sub(r"(?<![\w.,])[\d,]+(?= (?:so far|issued records|issued DeepFind records|records|clinical trials|"
                       r"stopped trials|trials|attempts|replications)\b)", "<N>", t)
            t = re.sub(r"\b\d+\.\d MB\b", "<SIZE> MB", t)
        t = re.sub(r"\bDF\d{12}\b", "<ID>", t)
        t = re.sub(r"\b[0-9a-f]{40,64}\b", "<HEX>", t)
        t = re.sub(r"\b[0-9a-f]{16}…", "<HEX>…", t)
        return "\n".join(x.strip() for x in re.split(r"(?=<(?!/?(?:a|b|i|em|code|span|small|wbr)\b))|\n", t) if x.strip())

    parts = []

    def own(f: Path) -> bool:
        # a record's files, and its versions under /r/<ID>/ (round 5): the store decides them, check_versions holds them,
        # and their words are render.py's and build.py's, approved below
        rel = str(f.relative_to(out))
        return bool(re.fullmatch(r"DF\d{12}\.(html|json|txt)", f.name) or re.fullmatch(r"r/DF\d{12}/.+", rel))
    built = sorted(f for f in out.rglob("*") if f.is_file() and not own(f) and f.suffix not in (".woff2", ".jsonl"))
    parts.append("## files\n" + "\n".join(sorted(str(f.relative_to(out)) for f in out.rglob("*") if f.is_file()
                                                    and not own(f))))
    for f in built:
        parts.append(f"## /{f.relative_to(out)}\n" + norm(f.read_text(encoding="utf-8")))
    vfiles = sorted((out / "r").glob("DF*/versions.json"))
    if vfiles:      # every record's is held to this one by check_versions (A-96)
        parts.append("## a record's versions.json, its about\n" + json.loads(vfiles[0].read_text(encoding="utf-8"))["about"])
    parts.append("## a library row (the worked example)\n" + norm(row, store_values=False))
    parts.append("## the holdings line's words\n" + json.dumps(vocab, indent=1, ensure_ascii=False))
    parts.append("## a record page (the worked example)\n" + norm(example_page, store_values=False))
    parts.append("## a record's text (the worked example)\n" + norm(example_txt, store_values=False))
    tree = ast.parse((HERE / "api" / "lookup.py").read_text(encoding="utf-8"))
    block = {id(x) for node in ast.walk(tree) if isinstance(node, ast.Assign)
             and any(getattr(t, "id", "") in ("CSS", "LOGO", "BAR", "MENU", "FNAV", "FOOTER", "FORM", "ISSUED", "EXAMPLE_ID",
                                              "SCSS", "BAR_SEARCH", "BAR_ANSWER", "BAR_LIST", "MENU_SEARCH", "MENU_LIBRARY",
                                              "ASK", "SEARCH_HOME", "NO_RECORD_DOORS", "NOT_A_VERDICT", "NO_RECORD_NOTE",
                                              "NO_WORDS_NOTE", "SOME_WORDS_NOTE", "HELD", "INDEX", "LISTS")
                     for t in node.targets)
             for x in ast.walk(node.value)}
    strings = sorted({x.value for x in ast.walk(tree) if isinstance(x, ast.Constant) and isinstance(x.value, str)
                      and id(x) not in block and x.value.strip()})
    parts.append("## the lookup function's words\n" + "\n".join(norm(x, store_values=False).replace("\n", " ") for x in strings))
    # every string the builder and the record template hold, on every path a record can take (eighth check, 3 Dec: one
    # worked example shows one path; the live records take others: the registry tier, a classifier, safety stops)
    for name in ("render.py", "build.py"):
        tree = ast.parse((HERE / name).read_text(encoding="utf-8"))
        strings = sorted({x.value for x in ast.walk(tree) if isinstance(x, ast.Constant) and isinstance(x.value, str)
                          and x.value.strip()})
        parts.append(f"## {name}'s words\n" + "\n".join(re.sub(r"\s+", " ", x).strip() for x in strings))
    return "\n\n".join(parts) + "\n"


def check_text(store: Path, out: Path) -> list[str]:
    now = site_text(store, out)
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
RESERVED = {"/library", "/guide", "/add", "/where-to-publish", "/search", "/privacy", "/about", "/terms", "/contact", "/support",
            "/api", "/llms.txt", "/sitemap.xml", "/changes.json", "/favicon.svg", "/favicon.ico", "/claim", "/report", "/schema"}


# A version asked for as a parameter of a record's static file (/r/<ID>.json?v=2) never reached the lookup: Vercel serves
# the file first and rewrites never run for it, so ?v=2 gave version 1 (A-87, L-page-35). Redirects run before files: a
# request under /r/ with a v or version parameter goes to the lookup, which answers it as under /r/ (missing=1); the
# parameter goes with it. These two, exactly, are the only redirects allowed to take /r/ addresses, and only with it.
# /r/:path+, not :path*, so every record's list (/r) is left alone, and each case a person types, since a query key matches by case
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
            {"source": "/search", "destination": "/api/lookup"},          # Day 11: the search and the library's lists, answered
            {"source": "/search.json", "destination": "/api/lookup"},     # by the same function, which reads the path asked for
            {"source": "/library/:path+", "destination": "/api/lookup"}]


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
        errs.append("vercel.json: its rewrites are not exactly the approved two, in order")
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
        APPROVED.write_text(site_text(Path(a.records), Path(a.out)), encoding="utf-8")
        print("site-text.txt written: commit it with the change it approves")
        return 0
    errs = check(Path(a.records), Path(a.out)) + check_text(Path(a.records), Path(a.out)) + check_redirects(Path(a.out)) \
        + check_headers()
    for e in errs:
        print(e, file=sys.stderr)
    print(f"check_site: {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
