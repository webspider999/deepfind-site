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
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402
import sitenav  # noqa: E402
import publish  # noqa: E402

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
          back: tuple[str, str] | None = sitenav.HOME_BACK, css: str = "", box: bool = True) -> str:
    """A page around `body`: the bar (the logo, the way back `back`, the Menu, with `current` marked in it), the footer's
    list of pages and lines, and the Menu's panel (sitenav.py, 6 Dec 2026). `css`: the page's own styles. `box`: the bar's
    search box, left out on a page that has its own (Day 11; L-design-44)."""
    if not crawlers_open():                            # every page says what the headers say while closed (A-92)
        robots = "noindex, nofollow"
    canon = f'\n<link rel="canonical" href="{esc(canonical)}">' if canonical else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">{canon}
<style>
{render.CSS}
{EXTRA_CSS}{chr(10) + css.strip() if css else ""}
</style>
</head>
<body>
{sitenav.bar(render.LOGO, back, box)}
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
    LEDGER["corrected"] = collections.Counter(e.get("run") for e in lines if e.get("event") == "corrected")
    p = store / "ledger" / "runs.json"
    LEDGER["about"] = {r["run"]: r for r in json.loads(p.read_text(encoding="utf-8"))["runs"]} if p.is_file() else {}
    k = store / "known-problems.json"            # the issued records with a known problem (the store, 5 Dec 2026)
    kp = json.loads(k.read_text(encoding="utf-8")) if k.is_file() else {"records_with_a_known_problem": 0, "classes": {}}
    LEDGER["known"] = kp["records_with_a_known_problem"]
    LEDGER["unclear"] = len({i for c in kp["classes"].values() if c.get("answer_if_confirmed") == "unclear" for i in c["ids"]})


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
        out.append({"version": n, "address": at, "data": at + ".json", "content_hash": e["content_hash"], "date": e["date"],
                    "made_by": {"kind": "import", "name": e.get("mapper")}, "why": e.get("why"),
                    "changed": e.get("changed"), "material": e.get("material"),
                    "current": n == current["version"]})
    return {"id": current["id"], "current_version": current["version"], "status": current["status"],
            "about": "Every version of this DeepFind record, newest last. An earlier version keeps its own address, "
                     "/r/<ID>/v<N>, with its data exactly as issued; the plain address is always the current version. "
                     "made_by names the step that made each version; why says why it differs from the one before; changed "
                     "lists the record's fields that differ, but for version, content_hash and dates, which change with "
                     "every version; material is true when any of them is a field a reader concludes "
                     "from (the claim, an answer, what happened, the method, what it was tested on, the confidence or the "
                     "advice).",
            "versions": out}


def first_issued(store: Path) -> str:
    lines = [json.loads(x) for x in (store / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    return min(lines, key=lambda x: x["number"])["id"]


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
    flag = ('<p class="flag">Counts against its own claim for now; a known problem may make it Unclear (its page says why).'
            '</p>' if may_be_unclear(r["id"]) else "")
    return f'<li><a class="s" href="/r/{esc(r["id"])}">{esc(r["summary"])}</a>{flag}<p class="meta">{meta}</p></li>'


# What the library holds, said from the records themselves and nothing else (audit of 3 Dec: the home page listed kinds of
# record the store did not hold). The unit is what a source's records are; the kind is the record's failure_type.
UNIT = {"ClinicalTrials.gov": ("clinical trial", "clinical trials")}
KIND = {"stopped_early": "stopped early", "null_result": "that found no effect", "opposite_result": "that had the opposite effect or did harm",
        "failed_replication": "that did not replicate", "failed_reproduction": "that did not reproduce",
        "method_dead_end": "that hit a dead end", "abandoned": "dropped before a real test"}


def holdings(records: list) -> str:
    """'240 clinical trials stopped early, all from ClinicalTrials.gov' or, for a mixed library, one group per source and kind."""
    groups = {}
    for r in records:
        k = (r["source"]["name"], r["failure_type"])
        groups[k] = groups.get(k, 0) + 1
    parts = []
    for (src, kind), c in sorted(groups.items(), key=lambda x: -x[1]):
        one, many = UNIT.get(src, ("attempt", "attempts"))
        parts.append(f"{c:,} {one if c == 1 else many} {KIND[kind]}, from {src}")
    if len(parts) == 1:
        return parts[0].replace(", from ", ", all from ", 1) if len(records) > 1 else parts[0]
    return "; ".join(parts)


# Who read each stop reason, by the kind stop_reasons_by names (format SPEC); the stop reasons by name, as people read them.
LEDGER = {"runs": set(), "about": {}, "known": 0, "unclear": 0, "corrected": collections.Counter()}   # the runs the issued records came from: set from the store's ledger by build() and check_site.py
STOP_READER = {"model": "a model", "rules": "DeepFind's rules", "curated": "a person at DeepFind", "source": "the registry itself"}
STOP_NAME = {"Negative": "lack of efficacy or futility", "Safety and Side Effects": "safety or side effects"}


def verdicts(records: list) -> str:
    """What the issued records say about their claims, from the records alone (second blind read, 5 Dec 2026: nothing said
    all 240 count against their claim, so a model could take the file for a cross-section of stopped trials)."""
    c = collections.Counter(r["counts_against_claim"] for r in records)
    if set(c) == {"yes"}:
        out = "Every record so far counts against its claim; none that does not, or cannot say, has been issued yet."
    else:
        out = (f"{c['yes']:,} count against their claim, {c['no']:,} do not and {c['unclear']:,} cannot say "
               "(the field `counts_against_claim`).")
    # how they were chosen (third blind read, 5 Dec 2026: the split read as a rate for stopped trials)
    runs = LEDGER["runs"]
    mappers = {m.group(1) for r in records
               for m in [re.search(r"DeepFind .+? mapper ([0-9][0-9.]*[0-9])", r["source"].get("changes") or "")] if m}
    sources = {r["source"]["name"] for r in records}
    if len(runs) == 1 and len(sources) == 1 and (len(mappers) == 1 or (LEDGER["about"].get(next(iter(runs))) or {}).get("mapper")):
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
            for run, n in sorted(LEDGER["corrected"].items()):
                fix = LEDGER["about"].get(run) or {}
                if fix:
                    out += (f". Since then {n:,} have been corrected, each to a new version made by DeepFind's "
                            f"{next(iter(sources))} mapper {fix['mapper'].rsplit(' ', 1)[-1]} in a later run (which read "
                            f"{fix['trials_read']:,} {unit} and made {fix['records']:,} records, "
                            f"{fix['counts_against_claim']['yes']:,} of them counting against their claim) and passed the "
                            "same checks; each earlier version stays at its own address")
            if LEDGER["known"]:
                out += (f". Reviews since the issue found a problem in {LEDGER['known']:,} of the {len(records):,}, each listed "
                        "by class, with what a reader may get wrong, in `known-problems.json` "
                        "(https://deepfind.com/known-problems.json, and in the record store); each one's page, text and "
                        "description say so, and its JSON does not, so a program reading records should read that file "
                        "too")
                if LEDGER["unclear"]:
                    out += (f"; for {LEDGER['unclear']:,} of them the answer may be `unclear`, not the `yes` they carry, "
                            "since the format says evidence from outside a trial never counts against its claim and their "
                            "stop may rest on such evidence")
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
    if stops and sum(stops.values()) == len(records):
        readers = {r["stop_reasons_by"].split(":")[0] for r in records}
        who = STOP_READER[next(iter(readers))] if len(readers) == 1 else "whoever each record's `stop_reasons_by` names"
        parts = [f"{n:,} {'were ' if i == 0 else ''}stopped for {' and '.join(STOP_NAME.get(s, s) for s in k)}"
                 for i, (k, n) in enumerate(sorted(stops.items(), key=lambda x: (-x[1], x[0])))]
        lead = ". Of the issued ones, " if chosen and about and about.get("selection") else ": " if chosen else " "
        out += lead + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]) + \
            f", as {who} read each registry's stop reason. These counts are not a rate for stopped trials in general."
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
                out.setdefault(i, []).append({"says": c["says"], "answer_if_confirmed": c.get("answer_if_confirmed")})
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
        (out / "r" / r["id"] / "versions.json").write_text(json.dumps(versions_doc(r), ensure_ascii=False, indent=1) + "\n",
                                                          encoding="utf-8")
    n = len(records)
    held = holdings(records)
    # the store's known-problems.json, byte for byte, where a program reading records finds it (A-91: only on GitHub)
    if (store / "known-problems.json").is_file():
        (out / "known-problems.json").write_bytes((store / "known-problems.json").read_bytes())

    # /r: the library of issued records
    body = ('<p class="crumbs"><a href="/library">Library</a></p><h1 class="big">Every record</h1>'
            f'<p class="lede">Every record DeepFind has issued: {esc(held)}. {code(verdicts(records))} Each line is the record\'s first '
            "sentence; open it for the whole record, its source and how to cite it. The stars are the record's confidence tier, "
            "from 1 (one depositor, a person or an AI agent, reports it; nobody else has checked) to 5 (an independent team found the same failure again): "
            "how far the record is backed, not how well anything tested worked.</p>"
            f'<ol class="hits">{"".join(row(r) for r in records)}</ol>')
    (out / "r" / "index.html").write_text(shell(f"Every record: {n:,} records | DeepFind, the library of failed attempts",
                                                f"Every record DeepFind has issued: {n:,} so far.", body, "/library",
                                                canonical=render.SITE + "/r", back=sitenav.RECORD_BACK, css=SEARCH_CSS),
                                          encoding="utf-8")

    # /library: the library's front page; its lists are answered by api/lookup.py (Day 11)
    (out / "library.html").write_text(shell(f"The library: every field, kind of failure and source | DeepFind",
                                            "Browse DeepFind by field, kind of failure, confidence and source, with how many "
                                            "records each holds.", library_body(records, held), "/library",
                                            canonical=render.SITE + "/library", css=SEARCH_CSS), encoding="utf-8")

    # /guide: how DeepFind works (design request 13)
    (out / "guide.html").write_text(shell("How DeepFind works: the guide | DeepFind",
                                          "What DeepFind is, why failures matter, how to search, how to read an attempt, the "
                                          "kinds of failure, confidence from 1 to 5, and citing and reuse.",
                                          guide_body(records, held), "/guide", canonical=render.SITE + "/guide",
                                          css=SEARCH_CSS), encoding="utf-8")

    # /: what DeepFind is, the lookup, the way in
    body = ('<h1 class="big">The library of failed attempts</h1>'
            '<p class="lede">DeepFind is a library of attempts that failed: what was tried, what happened, and where the source '
            "records it. Each is a record with a permanent ID, a page a person can read, and the same record as data a model can "
            f"read.</p><p class=\"lede\">So far it holds {esc(held)}. {code(verdicts(records))}</p>"
            + search_form(label=True) + try_line()
            + '<ul class="doors">'
            '<li><a href="/library"><b>The library</b><span>Every field, kind of failure, confidence tier and source, with how '
            "many records each holds.</span></a></li>"
            '<li><a href="/guide"><b>How DeepFind works</b><span>What a record says, how to search, confidence from 1 to 5, '
            "and citing and reuse.</span></a></li>"
            f'<li><a href="/bulk"><b>Download everything</b><span>Every issued record in one file, for a study, a program or an AI model.</span></a></li>'
            f'<li><a href="/api"><b>For programs and AI models</b><span>Every address a program uses, and every answer the ID lookup gives.</span></a></li>'
            "</ul>")
    (out / "index.html").write_text(shell("DeepFind, the library of failed attempts",
                                          f"DeepFind is a library of failed attempts, each a record with a permanent ID. So far it holds {held}.",
                                          body, "/", canonical=render.SITE + "/", back=None, css=SEARCH_CSS, box=False),
                                    encoding="utf-8")

    # /404.html
    (out / "404.html").write_text(shell("Nothing at this address | DeepFind", "Nothing at this address.",
                                        '<h1 class="big">Nothing at this address</h1><p class="lede">DeepFind has no page here. '
                                        "A record's address is <code>/r/</code> and its ID. Search below, or type an ID "
                                        "into the box to go to its record.</p>" + search_form(label=True),
                                        robots="noindex", css=SEARCH_CSS, box=False), encoding="utf-8")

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


# What DeepFind's records are and are not (A-83: a model read the library as every attempt there is).
COVERAGE = ("These are the records DeepFind has issued so far, each after passing every check DeepFind had when it was "
            "issued, not every failed attempt there is: no record of something does not mean it was never tried.")
FAILURE_ORDER = ("source", "curated", "model", "rules")
JUDGE_NAME = {"source": "the source itself", "curated": "a person at DeepFind",
              "model": "a model, named with its version, which can misread a stop reason",
              "rules": "DeepFind's rules, named with their version"}


def judge_line(records: list) -> str:
    """Who answers "does it count against the claim?", said from the records alone (A-83, L-page-25: the field after
    counts_against_claim is transferability; its judge is named by stop_reasons_by, the field before it). Markdown: the
    pages turn the backticks into <code>. check_site.py holds every word of it to the store."""
    stopped = [r for r in records if r.get("stop_reasons_by")]
    if records and len(stopped) == len(records) and {r["failure_type"] for r in records} == {"stopped_early"}:
        kinds = {r["stop_reasons_by"].split(":")[0] for r in records}
        who = (JUDGE_NAME[next(iter(kinds))] if len(kinds) == 1 else
               ", ".join(JUDGE_NAME[k] for k in FAILURE_ORDER if k in kinds))
        return ("In every record so far, each a trial stopped early, the answer is worked out from the record's "
                "`stop_reasons`. Who assigned those from the registry's stop reason is named in `stop_reasons_by`, the field "
                f"just before `counts_against_claim`: in every record so far, {who}. For a `yes`, DeepFind's fixed rules "
                "on the registry's own words also had to agree with that reading, and before its ID was issued each record "
                "passed a model's check against the registry and a blind read; the record itself names only the "
                "classifier. The registry's own words are kept in `source.original_labels.whyStopped`. The categories "
                "in `stop_reasons` are the classifier's: `Negative` means the trial was stopped for lack of efficacy or "
                "futility, nothing more.")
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


# The store's first snapshot, named by the month's last day and due on the 1st (the store's snapshot tool, 2 Dec 2026). The
# page's sentence and its list of snapshots both read it; check_site.py fails the build once the day it is due has passed
# and the list still says "not made yet".
FIRST_SNAPSHOT = ("31 December 2026", "1 January 2027")


def download_page(records: list, held: str, size: int, digest: str) -> str:
    """/bulk, "Download everything", in the design track's layout (request 56; claude/plain-pages/download_page.py, ported
    6 Dec 2026): the file and its facts in one card, the snapshot list as rows, each part a section. Every word is the
    approved page's; the one new line is the snapshot list's first row, the first snapshot, not made yet. It says only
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
    day, due = FIRST_SNAPSHOT
    # a space between the row's parts, which the flex layout does not show, so a program taking the text reads
    # "31 December 2026 due 1 January 2027 not made yet", not the words run together
    snapshots = ('<ul class="snaps"><li class="due"><div class="sn">'
                 f'<b>{day}</b> <span>due {due}</span> <small>not made yet</small></div> '
                 '<div class="sl"><span>Download</span> <span>SHA-256</span> <span>What it holds</span> <span>DOI</span></div></li></ul>')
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
        f"<p><b>No snapshot has been made yet: the first is due on {due}, holding every record issued by "
        f"{day}.</b></p>"
        "<p>Cite the snapshot you used by its own DOI, which always leads to exactly those records. Zenodo also gives all the "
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
        "Once snapshots exist, when you use many records cite the snapshot you used by its DOI as well.</p>"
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


# ---------------------------------------------------------------- Day 11: the search, the library and the guide (6 Dec 2026)
# The design track's plain pages (claude/plain-pages/build_plain.py; design requests 6, 7, 13, 18, 19, 29, 49 and 50), on
# the live records. The search and the library's lists are answered by api/lookup.py, beside the lookup, so an ID typed
# into the search is read by the lookup's own code and nowhere else (request 49); what they need from the store (INDEX,
# LISTS) and the pages' look and words are written into it by build.py --function. The guide and the library's front page
# are built here. Every list names only what the store holds (L-page-9): no kind, tier or source with no record.
SEARCH_EXAMPLES = ("breast cancer", "bevacizumab", "COVID-19", "is bevacizumab safe", "whether acupuncture works")
CLAIM_VERB = re.compile(r" (?:meets this trial's primary outcome|can be used safely as tested|shows a benefit)\b")
CONDITIONS = "Conditions listed in the registry: "
NOT_A_VERDICT = "Each reports what happened in one attempt, not a verdict: none of them answers that question by itself."
SEARCH_READS = ("The search matches names only to what each attempt tested and the conditions it studied, and only in some "
                "of the ways they can be written; it misses others, for example a name joined to another word "
                "(insulin-treated), a drug given alongside what was tested, a disease named only by its organ (breast for "
                "breast cancer), and a record's title, listed terms, comparators, summary or stop reason.")
NO_RECORD_NOTE = ("That the search found no attempt says nothing about whether it was tried, nor whether a record names it: "
                  "DeepFind holds only the records it has issued so far. " + SEARCH_READS)
SOME_WORDS_NOTE = ("The search matched no attempt to all of this question, so none is listed. That says nothing about "
                   "whether it was tried, nor whether a record holds every word. " + SEARCH_READS + " Each name below links "
                   "to what it finds on its own; none of those answers the question by itself.")
NOT_SEARCHED_NOTE = ("A word the search does not read can change what a question asks (after sorafenib, previously treated, "
                     "newly diagnosed, who had been treated with), so no attempt is listed rather than attempts that may not "
                     "be what you asked. The search reads only names and a short list of words that only ask (does, has, "
                     "been, tried, trial, safe, placebo, a dose). Search a name on its own to see what it finds; none of those answers the question by "
                     "itself.")
NO_WORDS_NOTE = ("DeepFind finds attempts by what a trial tested or the condition it studied, for example a drug or a disease, "
                 "and every word of this question describes or asks rather than names.")
CUT_TESTED = re.compile(r",? (?:compared with|added to|given with) .*$")
KIND_MEANS = {"stopped_early": "The study ended before it could finish. A stop counts against the claim only when it was for "
                               "a reason the claim is about; each record says whether its stop does."}
TIER_MEANS = {"registry": "It is on file in an official registry or a curated database."}
SOURCE_MEANS = {"ClinicalTrials.gov": "Medical trials that stopped early, from the US registry of clinical studies."}
DIM_NAMES = {"fields": "Fields", "kinds": "Kinds of failure", "confidence": "Confidence", "sources": "Sources"}
DIM_LEDES = {"fields": "Every field DeepFind's records are in, with how many records each holds.",
             "kinds": "The kinds of failure DeepFind's records hold so far.",
             "confidence": "Who stands behind a record, from 1 to 5.", "sources": "Where the records came from."}
SEARCH_CSS = """
.try{margin:.8rem 0 0;font-size:.92rem;color:var(--muted)}
.try a{white-space:nowrap}
.asked{margin:1.9rem 0 0;color:var(--muted);font-size:.92rem}
.ans h1{margin:.15rem 0 .35rem;font-size:1.65rem;line-height:1.25}
.sub{margin:0 0 .2rem;color:var(--muted)}
.split{margin:.35rem 0 0;font-size:.95rem}
.refine{margin:1.3rem 0 0}
.wrow{display:flex;gap:.5rem}
.refine input[type=search]{flex:1;min-width:0;font:inherit;font-size:.95rem;color:var(--fg);background:var(--bg);border:1px solid #c9ccd3;border-radius:999px;padding:.5rem 1rem}
.refine input[type=search]:focus{outline:2px solid #3558d6;outline-offset:1px;border-color:#3558d6}
.refine button{font:inherit;font-weight:600;font-size:.93rem;color:var(--accent);background:transparent;border:1px solid #c9ccd3;border-radius:999px;padding:.42rem 1.1rem;cursor:pointer;white-space:nowrap}
.refine button:hover{border-color:#3558d6}
.refine details{margin:.65rem 0 0;border:1px solid var(--line);border-radius:14px;background:var(--soft)}
.refine summary{cursor:pointer;padding:.6rem .95rem;font-weight:600;font-size:.95rem;color:var(--accent)}
.refine details[open] summary{border-bottom:1px solid var(--line)}
.pick{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.4rem 1.2rem;padding:.75rem .95rem .9rem}
.pick fieldset{border:0;margin:0;padding:0;min-width:0}
.pick legend{font-size:.75rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);padding:0;margin-bottom:.3rem}
.pick label{display:flex;gap:.5rem;align-items:baseline;font-size:.93rem;padding:.12rem 0}
.pick label.off{color:var(--muted)}
.pick label span{margin-left:auto;color:var(--muted);font-variant-numeric:tabular-nums}
.pick input{accent-color:#3558d6;margin:0;flex:none;transform:translateY(.1rem)}
.pick .gob{grid-column:1/-1;margin:.35rem 0 0}
.order{margin:1.1rem 0 0;font-size:.9rem;color:var(--muted);display:flex;flex-wrap:wrap;gap:.2rem .9rem}
.order b{color:var(--fg);font-weight:600}
.showing{margin:.7rem 0 0;font-size:.92rem}
.hits .flag{margin:.25rem 0 0;font-size:.86rem;color:var(--muted)}
.said{margin:.35rem 0 0;font-size:.88rem;color:var(--muted)}
.where{margin:.25rem 0 0;font-size:.85rem;font-style:italic;color:var(--muted)}
.each{margin:.35rem 0 0;padding-left:1.2rem;font-size:.95rem}
.none{color:var(--muted);padding:.8rem 0}
.pager{display:flex;flex-wrap:wrap;gap:.3rem 1rem;align-items:center;margin:1rem 0 0;font-size:.92rem;color:var(--muted)}
.pager a{font-weight:600}
.crumbs{margin:1.6rem 0 0;font-size:.9rem;color:var(--muted)}
.crumbs a{color:var(--muted)}
.toc{margin:1.2rem 0 0;font-size:.92rem;display:flex;flex-wrap:wrap;gap:.2rem 1.1rem}
.tiles{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.tiles a{display:block;height:100%;background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:.8rem .95rem .9rem;text-decoration:none;color:var(--fg)}
.tiles a:hover{border-color:#3558d6}
.tiles b{display:block;font-weight:650;color:var(--accent)}
.tiles .n{display:block;color:var(--fg);font-size:.9rem;margin-top:.1rem;font-variant-numeric:tabular-nums}
.tiles .d{display:block;color:var(--muted);font-size:.88rem;line-height:1.45;margin-top:.15rem}
.tiles.every{grid-template-columns:minmax(0,1fr);margin-top:1rem}
.tiles .stars{margin:.1rem 0 .25rem}
section>h2:first-child{margin-top:2.2rem}
.gtoc{margin:1rem 0 0;padding-left:1.4rem;columns:2;column-gap:2rem}
.gtoc li{padding:.1rem 0}
.guide .part{margin:2.8rem 0 0;font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
h2.gh{font-size:1.3rem;line-height:1.3;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:.2rem 0 .7rem}
.guide p{margin:.55rem 0}
.terms div{padding:.5rem 0;border-bottom:1px solid var(--line)}
.terms div:first-child{border-top:1px solid var(--line)}
.terms dt{font-size:.98rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650}
.terms dd{margin:.1rem 0 0}
.stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:.9rem 0}
.stats div{background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:.75rem .9rem .85rem}
.stats b{display:block;font-size:1.2rem;font-weight:650;line-height:1.25}
.stats span{display:block;color:var(--muted);font-size:.88rem;line-height:1.45;margin-top:.25rem}
.guide .next{margin:1.1rem 0 0;font-size:.95rem}
.next a{font-weight:600}
@media (max-width:700px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.tiles.every{grid-template-columns:minmax(0,1fr)}}
@media (max-width:560px){.ans h1{font-size:1.4rem}.pick,.stats{grid-template-columns:minmax(0,1fr)}.gtoc{columns:1}}
@media (max-width:340px){.tiles{grid-template-columns:minmax(0,1fr)}}
@media (prefers-color-scheme:dark){.refine input[type=search],.refine button{border-color:#4a4d55}}
""".strip()


def search_form(value: str = "", label: bool = True) -> str:
    """The search box of the home page, the search page, an answer and the 404 page (the design's ask_form). It takes IDs
    too: anything the lookup reads as an ID gets the lookup's own answer (request 49)."""
    return (('<label class="asklabel" for="q">Has this been tried?</label>' if label else "")
            + '<form class="ask" action="/search" method="get" role="search">'
            + ("" if label else '<label class="bn" for="q">Has this been tried? Describe what you want to try</label>')
            + f'<input id="q" name="q" type="search" placeholder="What do you want to try?" value="{esc(value)}" autocomplete="off">'
            '<button type="submit">Search</button></form>')


def search_url(q: str) -> str:
    return "/search?" + urllib.parse.urlencode({"q": q})


def try_line() -> str:
    return ('<p class="try">For example: ' + " · ".join(f'<a href="{esc(search_url(q))}">{esc(q)}</a>' for q in SEARCH_EXAMPLES)
            + "</p>")


def claim_tried(claim: str) -> str:
    """What a claim says was tried: the trial's title and what it gave, up to the claim's own verb, never its outcome. A
    claim in no form known here stops the build, so a new mapper's wording cannot slip its outcome into the search."""
    parts = CLAIM_VERB.split(claim, maxsplit=1)
    if len(parts) != 2:
        raise SystemExit(f"a claim in a form the search does not know: {claim[:90]!r}")
    return parts[0]


# Who a trial's title says it enrolled ("... in Patients With Type 2 Diabetes"), searched as a condition: five type 2 diabetes
# trials list only "Diabetes Mellitus" in the registry, and two small cell lung cancer trials only "Lung Cancer" (Day 11).
# Never a treatment: the phrase stops where the title goes on to what was given, and is dropped if it names what was tested.
TITLE_WHO = re.compile(r"\b(?:Patients|Participants|Subjects|Adults|Women|Men|Children|Adolescents|Infants|Persons|People|"
                       r"Individuals|Volunteers)\b(?: \w+)?,? (?:[Ww]ith|[Ww]ho [Hh]ave|[Hh]aving|[Dd]iagnosed [Ww]ith|"
                       r"[Ii]nfected [Ww]ith)\s+(.*)$")
TITLE_STOP = re.compile(r"(?:\s+(?:Receiving|Treated|Undergoing|Who|Whose|That|Which|Taking|After|Following|Previously|On|Using|"
                        r"Incorporating|Developing|"
                        r"Being|Starting|Stopping|Requiring|Scheduled|Not|Without|in|In|and the|Treatment With|in Combination)\b"
                        r"|\?|:\s*Phase\b).*$")
TITLE_FOR = re.compile(r"\b(?:[Ff]or (?:the )?(?:[Tt]reatment|[Pp]revention|[Mm]anagement) of|[Tt]o [Tt]reat|[Ii]n the "
                       r"[Tt]reatment of|[Ff]or)\s+(.*)$")
TITLE_NOT = re.compile(r"(?i)(combination|addition|comparison|conjunction|healthy|\w+ing\b)")
WHO_ONLY = {"patients", "participants", "subjects", "adults", "adult", "women", "men", "children", "infants", "pediatric",
            "paediatric", "previously", "healthy", "volunteers", "young", "elderly", "older", "the", "of", "and", "or", "with"}
def title_patients(title: str, tested: list) -> str:
    """the patients a trial's title names, as a condition to search, or "" (see TITLE_WHO)"""
    t = re.sub(r"\s*\((?:[^)]*\b(?:trial|study)\b[^)]*)\)", "", title, flags=re.I).strip()
    m = None
    for m in TITLE_WHO.finditer(t):
        pass
    ph = m.group(1) if m else next((x for x in re.split(r" [Ii]n ", t)[1:] if not TITLE_NOT.match(x)), "")
    if not ph:                                         # "for the Treatment of Acute, Ischemic Stroke", "to Treat … MM"
        f = TITLE_FOR.search(t)                        # (A-102-3)
        ph = f.group(1) if f and not TITLE_NOT.match(f.group(1)) and not re.match(r"\d", f.group(1)) else ""
        ph = re.sub(r"\s+(?:[Tt]o\s+(?!Moderate|Severe)|Patients?\b).*$", "", ph)   # "… Flutter to Normal Sinus Rhythm"
    ph = re.sub(r"^(?:(?:Previously|Newly Diagnosed|Heavily) (?:Treated|Pretreated)?\s*|Untreated\s+(?=\w))", "", ph)
    ph = re.sub(r"\s+[Ww]ith\s.*$", "", ph) if not re.match(r".*\b[Ww]ith\s+(?:[A-Z0-9-]{2,}\b)", ph) else ph
    ph = re.sub(r"\s*:.*$|\s+\w*\s*Protocol Number.*$", "", ph)          # a subtitle or a protocol number
    ph = re.sub(r"^(?:the )?(?:Treatment|Management|Prevention|Palliation|Reduction|Creation|Induction|Relief|Improvement)"
                r" (?:of|for) ", "", TITLE_STOP.sub("", ph), flags=re.I)
    ph = re.sub(r"\s*\([A-Za-z][a-z]+\)", "", ph)   # "Pain Management (Sprix)": a brand, never an abbreviation or a stage
    ph = re.sub(r"^(?:an?|the)\s+", "", ph, flags=re.I)                # "a Posterior Vitreous Detachment"
    ph = re.sub(r"\s+", " ", ph).strip(" ,;:?")
    ph = re.sub(r"(?i)\s+(?:and|or)$", "", ph)
    w = set(re.findall(r"[a-z0-9]+", ph.lower()))
    tw = set(re.findall(r"[a-z0-9]+", " ".join(tested).lower()))
    if not w - WHO_ONLY or {x for x in w & tw if len(x) > 2 and x not in {"and", "the", "with", "cancer", "cell"}} \
            or w & {"week", "weeks", "day", "days", "month", "months", "year", "years", "hours", "safety", "efficacy",
                    "study", "trial", "evaluation", "use", "dose", "doses", "associated", "monitoring", "biomarker",
                    "response", "assessment", "creation"} or not w - WHO_ONLY - {"treatment", "the", "of", "symptoms"}:
        return ""
    return ph


def tested_and_conditions(r: dict) -> tuple[list, list]:
    """What a record's trial tested (T) and the conditions it studied (C), as the search reads them (A-98-4): the claim's
    treatment, cut before what it was compared with, added to or given with, and the treatments its tags name; the
    conditions its registry lists, without the note on planned enrolment, and the patients its title names. A tag the
    claim names only after "compared with", "added to" or "given with" is not what was tested (A-99-17). Never the rest
    of the title, the summary or the outcome. A treatment the patients had before stays in the condition: the search
    joins it to its word, so it is never read as tested (A-99-6)."""
    m = re.match(r'^In the trial "((?:[^"]|"(?!, ))*)", (.*)$', claim_tried(r["claim"]))
    treatment = CUT_TESTED.sub("", m.group(2) if m else claim_tried(r["claim"])).strip(" ,")
    treatment = re.sub(r"\s*\(and \d+ more (?:interventions?|treatments?)\)", "", treatment)   # DeepFind's words
    on = r["tested_on"]["description"]
    conds = re.sub(r"\s*\([^)]*enrol[^)]*\)", "", on[len(CONDITIONS):] if on.startswith(CONDITIONS) else on)
    listed = [c.strip() for c in conds.split("; ") if c.strip()]
    low = {c.lower() for c in listed}
    whole = claim_tried(r["claim"]).lower()
    kept = treatment.lower()
    tested = [treatment]
    for t in r.get("tags") or []:
        tl = t.lower()
        if tl in low or all(x.strip() in low for x in tl.split("; ")) or t == treatment:
            continue                                          # a condition (A-99-17: "Complications; Cesarean Section")
        if tl in whole and tl not in kept:
            continue                                          # what it was compared with, added to or given with
        tested.append(t)
    # "Use of Linaclotide as a single agent Colonoscopy prep" tested linaclotide: what it was used as or for is not what
    # was tested (A-101-3: colonoscopy read as tried)
    tested = list(dict.fromkeys(re.split(r"(?i)\s+as\s+", re.sub(r"(?i)^(the\s+)?use\s+of\s+", "", t))[0].strip()
                                for t in tested))
    ol = (r.get("source") or {}).get("original_labels") or {}
    whos = [title_patients(x, tested) for x in dict.fromkeys(
        ([m.group(1)] if m else []) + [ol.get("briefTitle") or "", ol.get("officialTitle") or ""]) if x]
    whos = [w for w in dict.fromkeys(whos) if w and w.lower() not in low]
    return tested, listed + whos


def alongside(r: dict) -> str:
    """What a record's trial was compared with, added to or given with, as its claim names them from the registry's
    treatments (Steri-Drape, placebo): the trial's own names, never the claim's words around them (round 5)."""
    m = re.match(r'^In the trial "((?:[^"]|"(?!, ))*)", (.*)$', claim_tried(r["claim"]))
    c = CUT_TESTED.search(m.group(2) if m else claim_tried(r["claim"]))
    cut = re.sub(r"\s*\(and \d+ more treatments?\)", "", c.group(0) if c else "")   # DeepFind's words, not the trial's
    return " | ".join(x.strip(" ,") for x in re.split(r",? (?:compared with|added to|given with) ", cut) if x.strip(" ,"))


def search_index(records: list) -> list:
    """INDEX for api/lookup.py: every issued record at its current version (the store holds only current files in records/),
    in ID order: what it tested (T) and its conditions (C), which a question must match; its whole text, which search
    within reads (all); its row as the library shows it (h); and what /search.json gives."""
    out = []
    for r in records:
        if r.get("status", "active") != "active":
            continue
        tested, conditions = tested_and_conditions(r)
        ol = r["source"].get("original_labels") or {}
        out.append({"i": r["id"], "v": r["version"], "s": r["summary"], "T": tested, "C": conditions,
                    # the trial's own words, by where they are (A-102-2: never DeepFind's own sentences)
                    "ti": " | ".join(dict.fromkeys(x for x in (ol.get("briefTitle"), ol.get("officialTitle")) if x)),
                    "ws": ol.get("whyStopped") or "", "su": ol.get("briefSummary") or "", "cx": alongside(r),
                    "tg": " | ".join(list(r.get("tags") or []) + [e["name"] for e in r.get("entities") or [] if e.get("name")]),
                    "ids": " ".join(str(x or "") for x in (r["id"], r["source"].get("record_id"))),
                    "all": " ".join(str(x or "") for x in (r["id"], r["source"].get("record_id"), r["summary"], r["claim"],
                                                            r["tested_on"]["description"],
                                                            r["outcome"]["description"], " ".join(r.get("tags") or []),
                                                            r.get("field"),
                                                            (r.get("transferability") or {}).get("does_not_apply_when"))),
                    "k": r["failure_type"], "r": r["confidence_tier"], "a": r["counts_against_claim"],
                    "o": r["source"]["name"], "f": r.get("field") or "", "kp": bool(render.KNOWN.get(r["id"])),
                    "mu": may_be_unclear(r["id"]), "h": row(r)})
    return out


def may_be_unclear(rid: str) -> bool:
    """listed in a known-problem class whose answer, if confirmed, is Unclear (A-98-15)"""
    return any(k.get("answer_if_confirmed") == "unclear" for k in (render.KNOWN.get(rid) or []))


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "none"


def library_lists(records: list) -> dict:
    """/library/<dimension>/<value> -> (dimension, value, label, lede, stars): one list for every value the store holds."""
    out = {}
    for dim, key in (("fields", lambda r: r.get("field") or ""), ("kinds", lambda r: r["failure_type"]),
                     ("confidence", lambda r: r["confidence_tier"]), ("sources", lambda r: r["source"]["name"])):
        for v in sorted({key(r) for r in records}):
            label = (render.FAILURE_TYPE[v] if dim == "kinds" else TIER[v][0] if dim == "confidence"
                     else (v or "No field given"))
            lede = {"kinds": KIND_MEANS, "confidence": TIER_MEANS, "sources": SOURCE_MEANS}.get(dim, {}).get(v, "")
            out[f"/library/{dim}/{slug(v)}"] = (dim, v, label, lede, TIER[v][1] if dim == "confidence" else 0)
    return out


def library_body(records: list, held: str) -> str:
    """/library: every field, kind of failure, confidence tier and source the store holds, with how many records each."""
    lists = library_lists(records)
    secs = []
    for dim in ("fields", "kinds", "confidence", "sources"):
        key = {"fields": lambda r: r.get("field") or "", "kinds": lambda r: r["failure_type"],
               "confidence": lambda r: r["confidence_tier"], "sources": lambda r: r["source"]["name"]}[dim]
        tiles = []
        for path, (d, v, label, lede, star) in lists.items():
            if d != dim:
                continue
            n = sum(1 for r in records if key(r) == v)
            tiles.append(f'<li><a href="{esc(path)}">{stars(star) if star else ""}<b>{esc(label)}</b>'
                         f'<span class="n">{n:,} record{"" if n == 1 else "s"}</span>'
                         + (f'<span class="d">{esc(lede)}</span>' if lede else "") + "</a></li>")
        secs.append(f'<section id="{dim}"><h2>{esc(DIM_NAMES[dim])}</h2><p class="lede">{esc(DIM_LEDES[dim])} Open one to list its '
                    f'records.</p><ul class="tiles">{"".join(tiles)}</ul></section>')
    n = len(records)
    return ('<h1 class="big">The library</h1>'
            '<p class="lede">Every field, kind of failure, confidence tier and source in DeepFind, with how many records each '
            f"holds. So far it holds {esc(held)}. {code(verdicts(records))}</p>"
            '<nav class="toc" aria-label="Parts of the library"><a href="#fields">Fields</a><a href="#kinds">Kinds of failure</a>'
            '<a href="#confidence">Confidence</a><a href="#sources">Sources</a></nav>'
            f'<ul class="tiles every"><li><a href="/r"><b>Every record</b><span class="n">{n:,} records</span><span class="d">'
            "Everything DeepFind has issued, in one list, each line its first sentence.</span></a></li></ul>" + "".join(secs))


def search_home(held: str) -> str:
    """/search before a question (the design's search.html, with what the library holds in place of kinds it does not)."""
    return ('<h1 class="big">The library of failed attempts</h1>'
            '<p class="lede">Name what you want to try: a drug, a treatment, a condition, or one of each. DeepFind lists the '
            "attempts on record that tested that treatment or studied that condition, and whether each one counts against "
            "its own claim. So far it holds "
            f"{esc(held)}.</p>"
            + search_form(label=True) + try_line()
            + '<ul class="doors"><li><a href="/library"><b>Browse the library</b><span>Every field, kind of failure, confidence '
            'tier and source, with how many records each holds.</span></a></li><li><a href="/guide"><b>How DeepFind works</b>'
            "<span>What a record says, how to search, confidence from 1 to 5, and citing and reuse.</span></a></li></ul>")


NO_RECORD_DOORS = ('<ul class="doors"><li><a href="/library"><b>Browse the library</b><span>See every field, kind of failure and '
                   'source DeepFind holds, and the records in each.</span></a></li><li><a href="/guide#g3"><b>How to search</b>'
                   "<span>Name a drug or treatment, a condition, or one of each: every word that names it has to be in what a trial "
                   "tested or the condition it studied."
                   '</span></a></li><li><a href="/where-to-publish"><b>Where to publish a failed attempt</b><span>Journals and '
                   "other places, by field, that take this work.</span></a></li></ul>")


def guide_body(records: list, held: str) -> str:
    """/guide: the front door's guide as a plain page (design request 13; the design's guide_body), with what is not live
    left out: the part on Kelp and the front page's sheet come with the front door at / (Web, 6 Dec, 10:12). What DeepFind
    is says what the library holds so far, from the records (L-page-9)."""
    kinds = sorted({r["failure_type"] for r in records})
    tiers = sorted({r["confidence_tier"] for r in records}, key=lambda t: TIER[t][1])
    one_kind = len(kinds) == 1
    G = [
        ("What DeepFind is", [
            ("p", "DeepFind is a library of attempts that failed: what was tried, what happened, and where the source records "
                  "it. Each is a record with a permanent ID, a page a person can read, and the same record as data a model "
                  "can read."),
            ("p", f"So far it holds {held}. {verdicts(records)}"),
            ("p", "Science keeps what worked and throws away what did not. A failed attempt is rarely written up, so the next "
                  "person, and now the next AI agent, tries the same thing and pays for it again."),
            ("p", "It is for researchers deciding what to try next, and for AI models and agents that need to know what has "
                  "already failed. You search it before you start: has this been tried, and what happened?")]),
        ("Why failures matter", [
            ("p", "The clearest evidence so far is a 2026 study by Hanchun Wang of the University of Cambridge, “Negative "
                  "Knowledge as Failure-aware Shared Memory for AutoResearch”. It gave AI research agents a shared bank of "
                  "records of attempts, most of them failures, each written on a fixed form, and made every agent read the bank and take or "
                  "reject each relevant record before trying anything new."),
            ("stats", [
                ("31.6% to 47.4%", "Tasks passed on the 38 tasks of a 102-task science coding benchmark that can be scored automatically: a plain attempt, against a retry given "
                                   "one record distilled from three failed rounds. Three rounds of raw self-debugging reached 44.7%."),
                ("0 of 3 to 3 of 3", "Maths-physics test tasks solved, three tests on one nonlinear system of equations. With no bank, none. "
                                     "With a bank of what had worked, one. With the bank of what had failed, all three."),
                ("28% less", "Memory handed to the next attempt after three failed rounds: one record distilled from them took "
                             "795 tokens, the raw notes 1,109. A record from a single round took 296. That is the memory handed "
                             "over, not the whole cost of a run."),
                ("0 of 4 to 2 of 4", "A bank built on one problem helped on a different one, though on one of the four tasks it misled.")]),
            ("p", "What DeepFind takes from it:"),
            ("dl", [
                ("A failure is paid for once", "Once it is on record, a failed route is a known limit. The next attempt is steered "
                                               "to ground nobody has covered."),
                ("Worth little to one, a lot to all", "A failed route is of small use to whoever hit it and of great use to "
                                                      "everyone who would have hit it next. That is why it has to be shared to matter."),
                ("Failures say what successes cannot", "In the study a bank holding only what had worked solved one test in three. "
                                                       "The failures were what made the difference: as the study puts it, "
                                                       "negative records “warn where the transfer breaks”."),
                ("Small to keep, cheap to reuse", "A bounded record on a fixed form carries the lesson in less space than the raw logs."),
                ("Written by someone other than whoever failed", "In the study a separate curator wrote each record, which keeps an attempt "
                                                                 "from marking its own work. DeepFind says on every record who judged what.")]),
            ("p", "The study's bank belonged to one project at a time. DeepFind is the same idea made public, permanent and "
                  "citable, and open to any field. From the study it took two things onto its own form: how bad a failure was, and "
                  "advice kept apart with whoever gave it named."),
            ("p", "The study is a pilot, as its author says: small samples and a few models. What DeepFind itself changes for "
                  "the people and agents who use it has not been measured yet; the same with-and-without test is planned."),
            ("src", "Read the study", "https://arxiv.org/abs/2606.21024", "arXiv:2606.21024, ICML 2026 AI4Research Workshop")]),
        ("How to search", [
            ("p", "Type what you want to try into the search box: a drug, a treatment, a condition, or one of each "
                  "(bevacizumab breast cancer). Press Enter."),
            ("p", "To open a record you already know, type its ID (DF and 12 digits) into the same box. A real ID goes straight "
                  "to its record. If a digit is wrong, missing or swapped with its neighbour, the box says so instead of searching."),
            ("p", "An attempt is matched when every name in your question is a whole word of what its trial tested, of one "
                  "condition it studied, or of what it tested and one condition. In that last case the tested side must hold "
                  "a word few records share (a drug's name, not therapy or inhibitor), and the condition side two of the "
                  "condition's words, the word it is about (cancer, diabetes, leukemia) or a word few records hold that names "
                  "the disease (lupus of lupus nephritis), never only a part of the body: pemetrexed cancer finds the cancer "
                  "trials of pemetrexed, bevacizumab lung is not read as bevacizumab in lung cancer, and cell therapy is not "
                  "read as non-small cell plus radiation therapy. In a condition, a word with “cell” after it goes with it: "
                  "renal cell carcinoma is never a transitional cell cancer of the renal pelvis, small cell lung cancer never "
                  "non-small cell. What it tested is its treatment as its record states it, not "
                  "what it was compared with, added to, given with or used as. The conditions are those its registry lists "
                  "and the patients its title names (in patients with …); a condition that only qualifies another, such as "
                  "Estrogen Receptor Positive, is read with it."),
            ("p", "“Yes” answers only a name, or “Has this been tried?”, found as what attempts tested. A name found only as "
                  "the patients' condition (surgery, chemotherapy, a disease) is answered as such: those attempts studied "
                  "patients with it. A body part on its own is never answered “Yes”. A condition's "
                  "name inside the name of what was tested (a TB vaccine) is read as the condition the trial studied. Asked anything else, such as whether something is safe or works, or "
                  "who tried it, the answer lists the attempts found, since none of them answers that by itself."),
            ("p", "Only attempts matched so are listed. A record that names your words only in its title, the terms it is "
                  "listed under, what it was compared with, the registry's summary or the reason it stopped is not listed, "
                  "and DeepFind's own sentences are never searched; Search within, on an answer, reads every word of the "
                  "attempts it lists. When the attempts found are partly matched as tested and partly as the patients' "
                  "condition, each of those says where your words are in it, and under which other name."),
            ("p", "Words that only ask or describe are set aside, such as does, safe, works, trial, dose, take or negative, "
                  "and so are a dose (0.5 mg), what a trial was compared with (placebo, sham) and a phase (phase 3), which "
                  "the answer says it did not search. The search reads names and only this short list of words that ask "
                  "or describe; a question with any other word it does not read (after, following, who, with, previously "
                  "treated, newly diagnosed, positive or negative beside a name) lists no attempt and says which words it "
                  "did not read, since such a word can change what is asked, unless every attempt found holds that word in "
                  "what it tested or a condition it studied (Ascites Due to Cirrhosis of the Liver). Phrases such as "
                  "previously treated with sorafenib, after sorafenib or sorafenib-experienced list no attempt either. "
                  "“Long term” is set aside before a drug, never before a disease (long term covid is not "
                  "COVID-19); and a word like toxicity or failure "
                  "after anything but a condition's word (bevacizumab toxicity); after one it is searched with it (heart "
                  "failure, breast cancer toxicity). The answer says what it searched for and every word it set aside. A question is read up to 300 characters, never ending inside a word; the answer "
                  "says how many words after that it did not read."),
            ("p", "Spellings, plurals, numbers and forms of a word are read alike (tumour and tumor, cancers and cancer, type "
                  "II and type 2, stage four and stage 4, transplant and transplantation, diabetic and diabetes). A treatment "
                  "the patients had before is read as part of their condition when it is joined to its word "
                  "(lamivudine-resistant) or comes just before the condition (imatinib refractory GIST) as a record writes "
                  "it: lamivudine-resistant hepatitis B finds a trial in those patients, and lamivudine alone does not find "
                  "it. A letter, a number or a sign is read with the word typed just before it, as the "
                  "records write them (vitamin A, T cell, stage 4), so a number that begins a name after another word "
                  "(cisplatin 5-fluorouracil) is read with that word and finds nothing: type such a name first or on its "
                  "own. Vitamin A is never vitamin B12, hepatitis A never "
                  "hepatitis B; stage 3 finds Stage II and III and Stage IIIB. Virus or infection after a germ's name is "
                  "read with it or without it (hepatitis C virus, HIV infection); after any other word it must be in the "
                  "record (breast infection is not breast cancer). Other names are searched too, "
                  "both ways: the brand names of the drugs the records test (a brand of one form, such as an inhaled or "
                  "intranasal one, finds only that form), the usual abbreviations of the conditions they study (an "
                  "abbreviation that means several things, such as ER or PR, only with its sign: ER positive), carcinoma "
                  "for cancer, an organ by its adjective (heart and cardiac), and a regimen's drugs (FOLFOX). A group you "
                  "type is searched, for the attempts matched, as each kind the library holds, each a whole name: cancer "
                  "as leukemia, lymphoma, melanoma and the rest, blood cancer, skin cancer as melanoma or basal cell "
                  "carcinoma, NHL. The answer says which other names it used, and each record under which name it holds "
                  "your words."),
            ("p", "When the search matches no attempt to every word, the answer says so, says that this tells nothing about "
                  "whether it was tried (the search misses some ways of naming things), and names the words that find no attempt on their "
                  "own (a word typed with a hyphen or a letter, as one: vitamin A, BCR-ABL), with the closest name on record "
                  "(one letter off or two side by side swapped, leukemai for leukemia; never one of the same drug or disease "
                  "family a consonant apart: afatinib is not apatinib). It lists no attempt for part of the question: it "
                  "shows what each name finds on its own, each linked, and which words it set aside."),
            ("p", "The answer lists every attempt it found, in two lists: those that count against their own claim, and "
                  "those that do not or are unclear. A record counts against its own claim, not against your idea."),
            ("dl", [("Choose which attempts to show", "Pick which kinds of failure are listed, among the attempts that count "
                                                      "against their own claim."),
                    ("Do not count, or unclear", "Attempts that ended for a reason that does not bear on their claim, such as "
                                                 "money or recruitment, and attempts where the source does not say enough to "
                                                 "tell. They are kept apart, not hidden."),
                    ("Search within", "Narrow the attempts found to those whose whole record, what they measured and why they "
                                      "stopped included, has the words you type together and in that order."),
                    ("Sorted by", "Best match first: the attempts whose words were all in one thing tested or one condition "
                                  "come first. When the attempts found differ in confidence, highest or lowest first too."),
                    ("The library", "Every field, kind of failure, confidence tier and source, with how many records each "
                                    "holds. Open one to list its records.")]),
            ("p", "What the search does not match an attempt by: what a trial measured, why it stopped or what it was "
                  "compared with (those words are set aside or find nothing; Search within reads every word of the attempts "
                  "an answer lists); a name a record gives only in its title or its listed terms; a class of drugs (statins) "
                  "or a target "
                  "(PD-1) that a record does not name; “or”, “not” and comparisons, which every answer says it did not "
                  "read (asked with “not”, the answer says its records name the word after it too); and a brand or "
                  "abbreviation of something the library does not hold."),
            ("plink", "Open any attempt to read its full record. Programs ask the same question at /search.json?q= and get the "
                      "answer as data; the details are on the page", "/api", "For programs and AI models")]),
        ("Reading an attempt", [
            ("p", "Each attempt in an answer is one sentence saying what was tested, on what, what happened and how sure. Under "
                  "it are its kind of failure, its confidence, its field, its source and its DeepFind ID, and “Known problem” "
                  "when reviews since it was issued found something a reader may get wrong; its page says what."),
            ("p", "A record's own page answers three questions first."),
            ("dl", [("Does it count against the claim?", "Yes: the claim was tested and did not hold, or a safety problem "
                                                         "stopped it. No: it ended for a reason that does not bear on the claim, such "
                                                         "as money or recruitment. Or unclear: the source does not say enough to "
                                                         "tell. Under the answer it says how that was worked out."),
                    ("Kind of failure", "How it failed. For a stopped study, the reason it stopped and who assigned that reason."),
                    ("Would it fail elsewhere too?", "Whether the failure is likely to carry over, or is tied to the setup or "
                                                     "the sample it was run on, as the source judges it. It is a judgment, not "
                                                     "a check: confidence says how far a record has been checked.")]),
            ("p", "Below those come the claim, what it was tested on, the method, what happened, and where the record came from.")]),
        ("Kinds of failure", [
            ("p", "The record format names seven kinds of failure. " + (
                "So far every record DeepFind holds is one kind:" if one_kind else "So far DeepFind's records hold these:")),
            ("dl", [(render.FAILURE_TYPE[k], KIND_MEANS.get(k, "")) for k in kinds]),
            ("p", "One failed attempt does not settle a question. DeepFind reports what happened; it does not give a verdict on the idea.")]),
        ("Confidence, 1 to 5", [
            ("p", "Confidence says who stands behind a record, shown as a word and as stars out of five: from 1 (one depositor, "
                  "a person or an AI agent, reports it; nobody else has checked) to 5 (an independent team found the same "
                  "failure again). " + ("So far every record is at one tier:" if len(tiers) == 1 else "So far the records are at these tiers:")),
            ("dl", [(f"{TIER[t][1]} of 5: {TIER[t][0]}", TIER_MEANS.get(t, "")) for t in tiers]),
            ("p", "Confidence is not the strength of the evidence. For that, look at what it was tested on and how many.")]),
        ("Citing and reuse", [
            ("p", "Every record has a permanent ID that starts with DF, and its own address. Its last two digits are check "
                  "digits, so the search box catches every single wrong digit and every swap of two neighbouring digits in an "
                  "ID typed into it."),
            ("p", "Records are free to reuse under the CC BY 4.0 licence, including for training AI models. Credit the record "
                  "by its ID and link. Content taken from a source stays under that source's own terms."),
            ("p", "At the foot of each record are the line to cite it by and the same record as data."),
            ("p", "To use many records at once, Download everything in the Menu gives every issued record in one file. From "
                  "1 January 2027 a snapshot is made each month the records change, each with its own DOI to cite."),
            ("p", "A draft, whose ID starts with DF9, cannot be cited or reused, and its DF9 ID is never issued. A draft that "
                  "passes DeepFind's checks is issued as a record with a new ID, which the lookup names; until then, cite "
                  "its source.")]),
    ]
    n = len(G)
    toc = '<ol class="gtoc">' + "".join(f'<li><a href="#g{i + 1}">{esc(t)}</a></li>' for i, (t, _) in enumerate(G)) + "</ol>"
    out = ['<div class="guide" id="top"><h1 class="big">How DeepFind works</h1>',
           f'<p class="lede">The guide, in {n} parts.</p>', toc]
    for i, (title, blocks) in enumerate(G):
        out.append(f'<section id="g{i + 1}"><p class="part">Part {i + 1} of {n}</p><h2 class="gh">{esc(title)}</h2>')
        for b in blocks:
            if b[0] == "p":
                out.append(f"<p>{code(b[1])}</p>")
            elif b[0] == "dl":
                out.append('<dl class="terms">' + "".join(f"<div><dt>{esc(t)}</dt><dd>{esc(d)}</dd></div>" for t, d in b[1]) + "</dl>")
            elif b[0] == "stats":
                out.append('<div class="stats">' + "".join(f"<div><b>{esc(t)}</b><span>{esc(d)}</span></div>" for t, d in b[1]) + "</div>")
            elif b[0] == "plink":
                out.append(f'<p>{code(b[1])} <a href="{esc(b[2])}">{esc(b[3])}</a>.</p>')
            elif b[0] == "src":
                out.append(f'<p><a href="{esc(b[2])}">{esc(b[1])}</a> ({esc(b[3])})</p>')
        out.append(f'<p class="next"><a href="#g{i + 2}">Next: {esc(G[i + 1][0])}</a></p>' if i + 1 < n
                   else '<p class="next"><a href="#top">Back to the top</a></p>')
        out.append("</section>")
    out.append("</div>")
    return "\n".join(out)


SEARCH_JSON = ("`/search.json?q=<what you want to try>`, the answer as data: `answer` is `yes` when a bare name, or “has … been "
               "tried”, is found as what attempts tested; `found` when it is found otherwise (as the patients' condition, or "
               "the question asks something more: whether it is safe or works, who tried it, a phase, “or”, “not” or a "
               "comparison); `some_words` when the search matches no attempt to every word, with no attempt listed (that says nothing "
               "about whether it was tried: the search misses some ways of naming things); `none` when the search finds no "
               "attempt for any typed name as it reads them (a number typed after a word is read with it: cisplatin "
               "5-fluorouracil); `not_searched` when the question holds a word the search does not read (it reads names and a "
               "short list of words that only ask: does, has, been, tried, trial, safe, placebo, a dose) or a phrase such as "
               "previously treated with, with no attempt listed and `not_read` saying what it did not read; `no_words` when the search reads no name in the question; or `id_and_words` for an issued ID with "
               "other words (with `record` and `search`). With the others: `headline`, `count` (every attempt listed), "
               "`count_against_own_claim`, `count_not_or_unclear`, `searched` and "
               "`set_aside` (the question's words as typed), `not_on_record` (typed names the search finds no attempt for on their own) and "
               "`did_you_mean` (the closest name on record), `each_word` (with `some_words`, what each typed name finds on "
               "its own, as its "
               "own search would; `searched` false for a word set aside), `other_names` (other names searched: brands, "
               "abbreviations, the cancers for cancer, a regimen's drugs, other forms of a word), `not_read` (lines on a "
               "phase, “or”, “not”, comparisons, what the patients were treated with before, and on what a trial measured or "
               "why it stopped), `words_past_cut` (words "
               "after the first 300 characters, not read), `ids` in the order shown, `records` (each with `id`, `url`, "
               "`version`, `summary`, `matched_in` (`tested`, `tested_in_condition` or `condition`), `where` (for each place "
               "in the record, the question's words found there: `tested` or `condition`, and `as` for words the record "
               "holds under another name, as the record writes it: Avastin as Bevacizumab), "
               "`failure_type`, `confidence_tier`, `counts_against_claim`, `known_problem` and `answer_may_be_unclear`), and "
               "`note` with every answer but `yes`. A record is matched when every name is a whole word of what its trial "
               "tested (its treatment, not what it was compared with, added to or given with), of one condition it studied "
               "(those its registry lists, and the patients its title names, a treatment they had before joined to its "
               "word), or of what it tested and one condition, the tested side then holding a word at most a tenth of the "
               "records share and the condition side two of its words, the word it is about or a word few records hold that "
               "names the disease. An ID on its own in `q` gets the ID lookup's own answer instead, as data; an empty `q` is "
               "HTTP 400 with `answer` `no_question`")


SITE_PAGES = ("/", "/search", "/library", "/guide", "/r", "/bulk", "/api", "/lookup", "/where-to-publish")   # the site's own pages, first in the sitemap, then the library's lists (check_site.py)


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
    urls = [f"<url><loc>{site}{p}</loc></url>" for p in SITE_PAGES + tuple(library_lists(records))]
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

{COVERAGE} {verdicts(records)}

Read the whole record, not only its first line. `counts_against_claim` says whether the record counts against its claim (`yes`), does not (`no`) or cannot say (`unclear`). {judge_line(records)} Whether a record counts against its claim is about that one attempt alone, not a verdict on the claim; one failed attempt does not settle a question.

{id_line(ex)} Cite an ID exactly as it is; never shorten, renumber or invent one. IDs starting DF9 are drafts and are never issued.

Records are CC BY 4.0: reuse them, including for training AI models, and credit each by its ID and address, for example "DeepFind record {ex}, {site}/r/{ex}". What a record takes from its source stays under the source's own terms, given in the record's `source.licence`.

## Searching

- [Has this been tried?]({site}{search_url(SEARCH_EXAMPLES[1]).replace("/search?", "/search.json?")}): {SEARCH_JSON}. The same answer is a page at `/search?q=`.
- [The library]({site}/library): the records counted by field, kind of failure, confidence and source; each count is a list at `/library/<dimension>/<value>`
- [The guide]({site}/guide): how DeepFind works, for people

## A record

- [A record as data]({site}/r/{ex}.json): `/r/<ID>.json`, the record on the Negative Result Record format 0.1, exactly as the record store holds it
- [A record as plain text]({site}/r/{ex}.txt): `/r/<ID>.txt`
- [Every version of a record]({site}/r/{ex}/versions.json): `/r/<ID>/versions.json`, each version's address, content hash, date, who made it, and for a correction why and what changed; an earlier version keeps its own address, `/r/<ID>/v<N>` (`.json` for its data as issued, `.txt` for its text)
- [A record's page]({site}/r/{ex}): `/r/<ID>`, for people
- [Every record]({site}/r): every issued record, its first line and its ID

## Checking an ID

- [Look up an ID]({site}/lookup?id={ex}.json): `/lookup?id=<ID>` sends an issued ID to its record (302); add `.json` or `.txt` to the ID to be sent to the record's data or text. An ID is found anywhere in what is asked, however it is written (in a sentence, a citation, Markdown or a pasted address, any case, spaces or dashes). Any other ID gets an answer saying what is wrong: a page; when it ends in `.json`, data with `id`, `issued`, `found`, `reason` and `message`, and `issued_as` for a reviewed draft; when it ends in `.txt`, the message as plain text followed by the lines `reason:`, `id:` and `issued:`, and `issued_as:` for a reviewed draft. {ID_FIELD}. {statuses_md()}
- [Every answer the lookup gives]({site}/api): the page for programs, with every `reason` and its HTTP status

## Download everything

- [Download everything]({site}/bulk): the page for the file: how to check your copy, read it and credit it
- [Every record, one per line]({site}/bulk/deepfind-records.jsonl): JSON Lines, the same data as each record's own address
- [Its SHA-256]({site}/bulk/deepfind-records.jsonl.sha256)
- [The sitemap]({site}/sitemap.xml): the pages DeepFind offers to search engines (robots.txt says whether crawlers may come in at all): the site's pages and each record's current page, except records listed in known-problems.json until they are clean; earlier versions are left out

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
            f'address, content hash, date, who made it, and for a correction why and what changed. '
            f'<a href="/r/{ex}/versions.json">Example</a></dd></div>'
            '<div><dt><code>/r</code></dt><dd>Every issued record, its first line and its ID.</dd></div></dl>'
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
            "lookup takes the parameter <code>id</code> and, to ask for a version, any of the version parameters above; "
            "<code>missing=1</code> is the site's own, set when an address under <code>/r/</code> holds no record. The data "
            "holds <code>id</code>, <code>issued</code>, <code>found</code>, <code>reason</code> and <code>message</code>, and "
            f"<code>issued_as</code> for a reviewed draft. {code(ID_FIELD)}. {code(statuses_md())}</dd></div></dl>"
            f'<p class="hint">Every <code>reason</code>:</p><dl class="rows">{reasons}</dl>'
            "<h2>Download everything</h2><dl class=\"rows\">"
            '<div><dt><a href="/bulk"><code>/bulk</code></a></dt><dd>The page for the file: how to check your copy, read it and '
            "credit it.</dd></div>"
            '<div><dt><code>/bulk/deepfind-records.jsonl</code></dt><dd>Every issued record, one per line (JSON Lines, '
            f"<code>application/jsonl</code>), the same data as each record's own address: {n:,} records, {size / 1e6:.1f} MB.</dd></div>"
            f'<div><dt><code>/bulk/deepfind-records.jsonl.sha256</code></dt><dd>Its SHA-256: <code>{digest[:16]}…</code></dd></div>'
            '<div><dt><code>/sitemap.xml</code></dt><dd>The pages DeepFind offers to search engines (<code>/robots.txt</code> says whether crawlers may come in at all): the site\'s pages and each record\'s current page, except records listed in <code>/known-problems.json</code> until they are clean; earlier versions are left out.</dd></div>'
            '<div><dt><code>/llms.txt</code></dt><dd>This page in short, for language models.</dd></div>'
            '<div><dt><a href="/schema/negative-result-record/0.1.json"><code>/schema/negative-result-record/0.1.json</code></a></dt>'
            "<dd>The format's JSON Schema, served at its own <code>$id</code>.</dd></div></dl>"
            "<h2>Search</h2><dl class=\"rows\">"
            f'<div><dt><code>/search?q=&lt;words&gt;</code></dt><dd>“Has this been tried?”, as a page: the attempts on record '
            f'that tested or studied what is asked, in two lists, best match first. <a href="{esc(search_url(SEARCH_EXAMPLES[1]))}">Example</a></dd></div>'
            f'<div><dt><code>/search.json?q=&lt;words&gt;</code></dt><dd>The same answer as data: {code(SEARCH_JSON.split(", the answer as data: ", 1)[1])}. '
            f'<a href="{esc(search_url(SEARCH_EXAMPLES[1]).replace("/search?", "/search.json?"))}">Example</a></dd></div>'
            '<div><dt><code>/library</code></dt><dd>The records counted by field, kind of failure, confidence and source; each '
            "count is a list at <code>/library/&lt;dimension&gt;/&lt;value&gt;</code>, ordered by confidence, 50 to a page.</dd></div></dl>"
            "<h2>Using the records</h2>"
            f"<p>{esc(COVERAGE)} {code(verdicts(records))}</p>"
            "<p>Read the whole record, not only its first line. <code>counts_against_claim</code> says whether the record counts "
            "against its claim (<code>yes</code>), does not (<code>no</code>) or cannot say (<code>unclear</code>). "
            f"{code(judge_line(records))} Whether a record counts against its claim is about that one attempt alone, "
            "not a verdict on the claim; one failed attempt does not settle a question.</p>"
            f"<p>Records are CC BY 4.0: reuse them, including for training AI models, and credit each by its ID and address, for "
            f"example <code>DeepFind record {ex}, {site}/r/{ex}</code> (each record's page also gives the full reference, "
            "under Cite this record). What a record takes from its source stays under the source's own "
            "terms, given in the record's <code>source.licence</code>. Cite an ID exactly as it is; never shorten, renumber or "
            "invent one. IDs starting DF9 are drafts and are never issued.</p>"
            '<p>Every issued record, and the ledger of the checks each passed, is in the '
            '<a href="https://github.com/webspider999/deepfind-records">record store</a>; its AGENTS.md gives the terms in plain '
            "words.</p>")
    (out / "api.html").write_text(shell("For programs and AI models | DeepFind",
                                        "Every address a program uses to read DeepFind's records, and every answer its ID lookup gives.",
                                        body, "/api", canonical=site + "/api"), encoding="utf-8")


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
    set_ledger(store)
    render.KNOWN = known_by_record(store)
    records = [r for _, r in load_records(store)]
    held = holdings(records)
    index = search_index(records)
    kinds = {k: render.FAILURE_TYPE[k] for k in sorted({r["failure_type"] for r in records})}
    tiers = {t: TIER[t] for t in sorted({r["confidence_tier"] for r in records})}
    return "\n".join([FUNCTION_START,
                      f"CSS = {json.dumps(render.CSS + chr(10) + EXTRA_CSS)}",
                      f"LOGO = {json.dumps(render.LOGO)}",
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
                      f"SCSS = {json.dumps(SEARCH_CSS)}",
                      f"BAR_SEARCH = {json.dumps(sitenav.bar(render.LOGO, sitenav.HOME_BACK, False))}",
                      f"BAR_ANSWER = {json.dumps(sitenav.bar(render.LOGO, sitenav.SEARCH_BACK, False))}",
                      f"BAR_LIST = {json.dumps(sitenav.bar(render.LOGO, sitenav.RECORD_BACK))}",
                      f"MENU_SEARCH = {json.dumps(sitenav.menu('/search'))}",
                      f"MENU_LIBRARY = {json.dumps(sitenav.menu('/library'))}",
                      f"ASK = {json.dumps(search_form(label=False))}",
                      f"SEARCH_HOME = {json.dumps(search_home(held))}",
                      f"NO_RECORD_DOORS = {json.dumps(NO_RECORD_DOORS)}",
                      f"NOT_A_VERDICT = {json.dumps(NOT_A_VERDICT)}",
                      f"NO_RECORD_NOTE = {json.dumps(NO_RECORD_NOTE)}",
                      f"NO_WORDS_NOTE = {json.dumps(NO_WORDS_NOTE)}",
                      f"SOME_WORDS_NOTE = {json.dumps(SOME_WORDS_NOTE)}",
                      f"NOT_SEARCHED_NOTE = {json.dumps(NOT_SEARCHED_NOTE)}",
                      f"HELD = {json.dumps(held)}",
                      f"EXAMPLE_QS = {list(SEARCH_EXAMPLES)!r}",
                      f"KINDS = {kinds!r}",
                      f"TIERS = {tiers!r}",
                      f"DIM_NAMES = {DIM_NAMES!r}",
                      f"LISTS = {library_lists(records)!r}",
                      f"INDEX = json.loads({json.dumps(json.dumps(index, ensure_ascii=False, separators=(',', ':')), ensure_ascii=False)})",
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
