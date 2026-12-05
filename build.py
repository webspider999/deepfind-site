#!/usr/bin/env python3
"""Builds deepfind.com's pages from the record store (Day 9, 3 Dec 2026).

  python3 build.py --records <checkout of deepfind-records> --out public
  python3 build.py --function --records <store>   rewrite the block in api/lookup.py: the pages' look and the store's
                                                  issued running numbers (run it whenever site.lock moves)

Writes, for every issued record in the store, the three files its permanent address serves (render.py: the page, the data
byte for byte as stored, the plain text), and the pages around them:
  /             what DeepFind is, the ID lookup, the way into the library
  /r            the library: every issued record, newest number last
  /bulk         every issued record in one file (JSON Lines), with its SHA-256
  /404.html     the page for any address that holds nothing
  /robots.txt   every crawler welcome, and where the sitemap is
  /sitemap.xml  every page's address (Day 10)
  /llms.txt     how a language model reads DeepFind, in short (Day 10, the llmstxt.org layout)
  /api          every address a program uses, and every answer the ID lookup gives (Day 10)
/lookup, and any /r/<address> that holds no record, are answered by api/lookup.py (vercel.json).
Drafts never reach here: the store holds issued records only, and render.py refuses a draft ID.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402

TIER = {c: (name, i) for i, (c, name, _) in enumerate(render.TIERS, start=1)}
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
.meta .t{display:inline-flex;align-items:center;gap:.3rem}
.meta code{font-size:.8rem}
.stars{display:inline-flex;gap:1px}
.stars i{width:.66rem;height:.66rem;background:var(--star);clip-path:polygon(50% 2%,61.8% 36.5%,98% 36.5%,68.7% 58%,79.4% 93%,50% 71.5%,20.6% 93%,31.3% 58%,2% 36.5%,38.2% 36.5%)}
.stars i.on{background:var(--fg)}
main{overflow-wrap:anywhere}
@media (max-width:560px){.big{font-size:1.65rem;margin-top:1.8rem}.doors{grid-template-columns:minmax(0,1fr)}.ask input{font-size:1rem;padding:.62rem .95rem}.ask button{padding-left:1rem;padding-right:1rem}}
@media (prefers-color-scheme:dark){.ask input{border-color:#4a4d55}.ask button{background:#4a6ee0}.ask button:hover{background:#5b7ce6}}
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


def shell(title: str, desc: str, body: str, current: str | None = None, robots: str = "index, follow", canonical: str = "") -> str:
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
{EXTRA_CSS}
</style>
</head>
<body>
<header class="site"><a href="/" aria-label="DeepFind, home"><span class="bn">DeepFind</span>{render.LOGO}</a>{render.nav_html(current)}</header>
<main>
{body}
</main>
<footer>
{FOOTER}
</footer>
</body>
</html>
"""


EXAMPLE = {"id": "DF000000000389"}   # set from the store by build() and function_block(): its first issued ID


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
            + f'<span>{esc(r["source"]["name"])} · <code>{esc(r["id"])}</code></span>')
    return f'<li><a class="s" href="/r/{esc(r["id"])}">{esc(r["summary"])}</a><p class="meta">{meta}</p></li>'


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


def load_records(store: Path) -> list:
    out = []
    for p in sorted((store / "records").rglob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        out.append((p, r))
    out.sort(key=lambda x: x[1]["id"])
    return out


def build(store: Path, out: Path) -> dict:
    if out.exists():
        shutil.rmtree(out)
    (out / "r").mkdir(parents=True)
    EXAMPLE["id"] = first_issued(store)
    pairs = load_records(store)
    records = [r for _, r in pairs]
    for p, r in pairs:
        files = render.render(r, out)                       # validates; refuses a draft
        stored = p.read_bytes()
        if files["json"].read_bytes() != stored:            # the data at the address is the store's record, byte for byte
            raise SystemExit(f"{r['id']}: the data written differs from the store's file")
    n = len(records)
    held = holdings(records)

    # /r: the library of issued records
    body = ('<h1 class="big">The library</h1>'
            f'<p class="lede">Every record DeepFind has issued: {esc(held)}. Each line is the record\'s first '
            "sentence; open it for the whole record, its source and how to cite it. The stars are the record's confidence tier, "
            "from 1 (one person reports it, nobody else has checked) to 5 (an independent team found the same failure again): "
            "how far the record is backed, not how well anything tested worked.</p>"
            f'<ol class="hits">{"".join(row(r) for r in records)}</ol>')
    (out / "r" / "index.html").write_text(shell(f"The library: {n:,} records | DeepFind, the library of failed attempts",
                                                f"Every record DeepFind has issued: {n:,} so far.", body, "/r",
                                                canonical=render.SITE + "/r"), encoding="utf-8")

    # /: what DeepFind is, the lookup, the way in
    body = ('<h1 class="big">The library of failed attempts</h1>'
            '<p class="lede">DeepFind is a library of attempts that failed: what was tried, what happened, and where the source '
            "records it. Each is a record with a permanent ID, a page a person can read, and the same record as data a model can "
            f"read.</p><p class=\"lede\">So far it holds {esc(held)}.</p>"
            + lookup_form()
            + '<ul class="doors">'
            f'<li><a href="/r"><b>The library</b><span>Every issued record, {n:,} so far, each line its first sentence.</span></a></li>'
            f'<li><a href="/bulk"><b>Every record at once</b><span>One file, one record per line, for programs and AI models.</span></a></li>'
            f'<li><a href="/api"><b>For programs and AI models</b><span>Every address a program uses, and every answer the ID lookup gives.</span></a></li>'
            "</ul>")
    (out / "index.html").write_text(shell("DeepFind, the library of failed attempts",
                                          f"DeepFind is a library of failed attempts, each a record with a permanent ID. So far it holds {held}.",
                                          body, canonical=render.SITE + "/"), encoding="utf-8")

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
    body = ('<h1 class="big">Every record at once</h1>'
            f'<p class="lede">All {n:,} issued records in one file, one record per line (JSON Lines): each holding the same data as the record\'s own address.</p>'
            '<ul class="doors">'
            f'<li><a href="/bulk/deepfind-records.jsonl"><b>deepfind-records.jsonl</b><span>{len(lines) / 1e6:.1f} MB, {n:,} records</span></a></li>'
            f'<li><a href="/bulk/deepfind-records.jsonl.sha256"><b>SHA-256</b><span><code>{digest[:16]}…</code></span></a></li></ul>'
            '<p class="hint">Records are CC BY 4.0: credit each by its ID and link. Content taken from a source stays under that '
            "source's terms, given in each record's <code>source.licence</code>.</p>")
    (out / "bulk" / "index.html").write_text(shell("Every record at once | DeepFind", f"All {n:,} issued DeepFind records in one file.",
                                                   body, canonical=render.SITE + "/bulk"), encoding="utf-8")

    # the font and its licence; the machine files (Day 10)
    shutil.copytree(HERE / "static" / "fonts", out / "fonts")
    machine_files(out, records, held, n, len(lines), digest)
    return {"records": n, "bulk_sha256": digest}


# Every answer the lookup gives, as its JSON calls it (api/lookup.py): what a program reads in "reason". check_site.py holds
# this list to the function's own reasons, so the page cannot fall behind it.
REASONS = [
    ("not_an_id", "404 under /r/, 200 at /lookup", "Not shaped like an ID at all: an ID is DF and 12 digits."),
    ("fails_check_digits", "404 under /r/, 200 at /lookup", "The check digits fail: the ID was mistyped or made up."),
    ("draft_id", "404 under /r/, 200 at /lookup", "An ID starting DF9: drafts are never issued or cited."),
    ("never_issued", "404 under /r/, 200 at /lookup", "Running number 0, which is never issued."),
    ("reserved_not_issued", "404 under /r/, 200 at /lookup",
     "Kept for one of the format's two worked examples and issued only to that record, once it clears every check."),
    ("not_issued", "404 under /r/, 200 at /lookup", "Well formed, but no record has this ID yet."),
    ("no_such_version", "404", "The ID is issued (found is true), but the record has no such version."),
    ("not_served", "503", "The ID is issued (found is true), but its record did not load: DeepFind's fault, not the ID's."),
    ("two_ids", "400", "The address carries two different IDs: ask for one at a time."),
    ("two_versions", "400", "The address asks for two different versions: ask for one at a time."),
]


def machine_files(out: Path, records: list, held: str, n: int, size: int, digest: str) -> None:
    """robots.txt, sitemap.xml, llms.txt and the page for programs (/api): what crawlers, models and programs read first.
    Each says only what the build itself serves; check_site.py holds them to the built files and to the store."""
    ex = EXAMPLE["id"]
    site = render.SITE
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {site}/sitemap.xml\n", encoding="utf-8")

    # sitemap: the site's pages, then every issued record's page, newest number last; lastmod only where a record says it
    urls = [f"<url><loc>{site}{p}</loc></url>" for p in ("/", "/r", "/bulk", "/api")]
    for r in records:
        when = r["dates"].get("updated") or r["dates"]["added"]
        urls.append(f"<url><loc>{site}/r/{r['id']}</loc><lastmod>{when}</lastmod></url>")
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "\n".join(urls) + "\n</urlset>\n", encoding="utf-8")

    # llms.txt: the llmstxt.org layout (an H1, a blockquote, then sections of links), every link absolute
    llms = f"""# DeepFind

> DeepFind is the library of failed attempts. Each record reports one attempt: what was tried, what happened, and where the source records it, with a permanent ID, a page for people and the same record as data. So far it holds {held}.

Read the whole record, not only its first line. `counts_against_claim` says whether the record counts against its claim (`yes`), does not (`no`) or cannot say (`unclear`), and the field after it says who judged that and how. Whether a record counts against its claim is about that one attempt alone, not a verdict on the claim; one failed attempt does not settle a question.

A DeepFind ID is DF and 12 digits; the last two are check digits, which catch every single wrong digit and every swap of two neighbouring digits. An ID that passes the check is only well formed: only the lookup below says whether a record has it. Cite an ID exactly as it is; never shorten, renumber or invent one. IDs starting DF9 are drafts and are never issued.

Records are CC BY 4.0: reuse them, including for training AI models, and credit each by its ID and address, for example "DeepFind {ex}, {site}/r/{ex}". What a record takes from its source stays under the source's own terms, given in the record's `source.licence`.

There is no search for programs yet: to find records on a topic, read the library or the file of every record.

## A record

- [A record as data]({site}/r/{ex}.json): `/r/<ID>.json`, the record on the Negative Result Record format 0.1, exactly as the record store holds it
- [A record as plain text]({site}/r/{ex}.txt): `/r/<ID>.txt`
- [A record's page]({site}/r/{ex}): `/r/<ID>`, for people
- [The library]({site}/r): every issued record, its first line and its ID

## Checking an ID

- [Look up an ID]({site}/lookup?id={ex}.json): `/lookup?id=<ID>` sends an issued ID to its record (302); add `.json` or `.txt` to the ID to be sent to the record's data or text. Any other ID gets an answer saying what is wrong, with `found`, `reason` and `message` when the ID ends in `.json`.
- [Every answer the lookup gives]({site}/api): the page for programs

## Everything at once

- [Every record, one per line]({site}/bulk/deepfind-records.jsonl): JSON Lines, the same data as each record's own address
- [Its SHA-256]({site}/bulk/deepfind-records.jsonl.sha256)
- [The sitemap]({site}/sitemap.xml): every page's address

## The format and the record store

- [The Negative Result Record format]({render.FORMAT_URL}): the spec, the JSON Schema and the validator (CC0)
- [The record store](https://github.com/webspider999/deepfind-records): every issued record, and the ledger of the checks each passed; its AGENTS.md gives the terms in plain words
"""
    (out / "llms.txt").write_text(llms, encoding="utf-8")

    # /api: the same, for a person writing a program, with every answer the lookup gives
    reasons = "".join(f"<div><dt><code>{esc(k)}</code></dt><dd>{esc(t)} <small>HTTP {esc(s)}</small></dd></div>" for k, s, t in REASONS)
    body = ('<h1 class="big">For programs and AI models</h1>'
            '<p class="lede">Every DeepFind record has a permanent address, where it is a page for people, data for programs '
            "and plain text. No key or account is needed, and any web page may fetch them "
            "(<code>Access-Control-Allow-Origin: *</code>).</p>"
            "<h2>A record</h2><dl class=\"rows\">"
            f'<div><dt><code>/r/&lt;ID&gt;</code></dt><dd>The record\'s page, for people. <a href="/r/{ex}">Example</a></dd></div>'
            f'<div><dt><code>/r/&lt;ID&gt;.json</code></dt><dd>The record as data (<code>application/json</code>), on the '
            f'<a href="{render.FORMAT_URL}">Negative Result Record</a> format 0.1: exactly the file the record store holds. '
            f'<a href="/r/{ex}.json">Example</a></dd></div>'
            f'<div><dt><code>/r/&lt;ID&gt;.txt</code></dt><dd>The record as plain text. <a href="/r/{ex}.txt">Example</a></dd></div>'
            "<div><dt><code>/r/&lt;ID&gt;/v1</code></dt><dd>The record\'s first version, sent to the record itself: every record is still at its first version.</dd></div>"
            '<div><dt><code>/r</code></dt><dd>The library: every issued record, its first line and its ID.</dd></div></dl>'
            "<h2>Check an ID</h2>"
            "<p>An ID is DF and 12 digits. The last two are check digits: they catch every single wrong digit and every swap of "
            "two neighbouring digits. An ID that passes the check is only well formed; only the lookup says whether a record "
            "has it.</p>"
            '<dl class="rows">'
            f'<div><dt><code>/lookup?id=&lt;ID&gt;</code></dt><dd>An issued ID is sent to its record (302). Add <code>.json</code> '
            f'or <code>.txt</code> to the ID to be sent to the record\'s data or text. <a href="/lookup?id={ex}.json">Example</a></dd></div>'
            "<div><dt>Any other ID</dt><dd>An answer saying what is wrong: a page, or, when the ID ends in <code>.json</code> or "
            "<code>.txt</code>, data or text. The data holds <code>id</code>, <code>found</code>, <code>reason</code> and "
            "<code>message</code>. The same answers come from any address under <code>/r/</code> that holds no record.</dd></div></dl>"
            f'<p class="hint">Every <code>reason</code>:</p><dl class="rows">{reasons}</dl>'
            "<h2>Every record at once</h2><dl class=\"rows\">"
            '<div><dt><code>/bulk/deepfind-records.jsonl</code></dt><dd>Every issued record, one per line (JSON Lines, '
            f"<code>application/jsonl</code>), the same data as each record's own address: {n:,} records, {size / 1e6:.1f} MB.</dd></div>"
            f'<div><dt><code>/bulk/deepfind-records.jsonl.sha256</code></dt><dd>Its SHA-256: <code>{digest[:16]}…</code></dd></div>'
            '<div><dt><code>/sitemap.xml</code></dt><dd>Every page\'s address.</dd></div>'
            '<div><dt><code>/llms.txt</code></dt><dd>This page in short, for language models.</dd></div></dl>'
            "<p>There is no search for programs yet: to find records on a topic, read the library or the file of every record.</p>"
            "<h2>Using the records</h2>"
            "<p>Read the whole record, not only its first line. <code>counts_against_claim</code> says whether the record counts "
            "against its claim (<code>yes</code>), does not (<code>no</code>) or cannot say (<code>unclear</code>), and the field "
            "after it says who judged that and how. Whether a record counts against its claim is about that one attempt alone, "
            "not a verdict on the claim; one failed attempt does not settle a question.</p>"
            f"<p>Records are CC BY 4.0: reuse them, including for training AI models, and credit each by its ID and address, for "
            f"example <code>DeepFind {ex}, {site}/r/{ex}</code>. What a record takes from its source stays under the source's own "
            "terms, given in the record's <code>source.licence</code>. Cite an ID exactly as it is; never shorten, renumber or "
            "invent one. IDs starting DF9 are drafts and are never issued.</p>"
            '<p>Every issued record, and the ledger of the checks each passed, is in the '
            '<a href="https://github.com/webspider999/deepfind-records">record store</a>; its AGENTS.md gives the terms in plain '
            "words.</p>")
    (out / "api.html").write_text(shell("For programs and AI models | DeepFind",
                                        "Every address a program uses to read DeepFind's records, and every answer its ID lookup gives.",
                                        body, canonical=site + "/api"), encoding="utf-8")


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
                      f"NAV = {json.dumps(render.nav_html('/lookup'))}",
                      f"FOOTER = {json.dumps(FOOTER)}",
                      f"FORM = {json.dumps(lookup_form())}",
                      f"ISSUED = {issued_ranges(store)!r}",
                      f"EXAMPLE_ID = {EXAMPLE['id']!r}",
                      FUNCTION_END])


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
