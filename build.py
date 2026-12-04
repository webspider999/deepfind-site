#!/usr/bin/env python3
"""Builds deepfind.com's pages from the record store (Day 9, 3 Dec 2026).

  python3 build.py --records <checkout of deepfind-records> --out public
  python3 build.py --look          rewrite the look block in api/lookup.py (the same look as these pages)

Writes, for every issued record in the store, the three files its permanent address serves (render.py: the page, the data
byte for byte as stored, the plain text), and the pages around them:
  /             what DeepFind is, the ID lookup, the way into the library
  /r            the library: every issued record, newest number last
  /bulk         every issued record in one file (JSON Lines), with its SHA-256
  /404.html     the page for any address that holds nothing
  /robots.txt   every crawler welcome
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
FOOTER = ("<p>DeepFind is the library of failed attempts. Each record reports what happened, not a verdict on the claim. "
          "One failed attempt does not settle a question.</p>\n"
          '<p>Records are <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>: reuse them freely, including for '
          "training AI models, and credit each by its ID and link. Content taken from a source stays under that source's terms.</p>\n"
          "<p>For programs: every record as data at <code>/r/&lt;ID&gt;.json</code> and as plain text at <code>/r/&lt;ID&gt;.txt</code>; "
          'every record at once at <a href="/bulk">/bulk</a>. Written on the '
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


def lookup_form(value: str = "") -> str:
    return ('<label class="asklabel" for="id">Look up a DeepFind ID</label>'
            '<form class="ask" action="/lookup" method="get" role="search">'
            f'<input id="id" name="id" type="text" inputmode="text" autocomplete="off" spellcheck="false" placeholder="DF000000000389" value="{esc(value)}">'
            '<button type="submit">Look up</button></form>'
            '<p class="hint">An ID is DF and 12 digits. The last two are check digits, so a mistyped or made-up ID is caught '
            "instead of leading to another record.</p>")


def row(r: dict) -> str:
    tier, n = TIER[r["confidence_tier"]]
    meta = (f'<span class="k">{esc(render.FAILURE_TYPE[r["failure_type"]])}</span>'
            f'<span class="t">{esc(tier)} {stars(n)}</span>'
            + (f'<span>{esc(r["field"])}</span>' if r.get("field") else "")
            + f'<span>{esc(r["source"]["name"])} · <code>{esc(r["id"])}</code></span>')
    return f'<li><a class="s" href="/r/{esc(r["id"])}">{esc(r["summary"])}</a><p class="meta">{meta}</p></li>'


def counts_line(records: list) -> str:
    by_source = {}
    for r in records:
        by_source[r["source"]["name"]] = by_source.get(r["source"]["name"], 0) + 1
    if len(by_source) == 1:
        return f"all from {next(iter(by_source))}"
    return ", ".join(f"{n:,} from {s}" for s, n in sorted(by_source.items(), key=lambda x: -x[1]))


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
    pairs = load_records(store)
    records = [r for _, r in pairs]
    for p, r in pairs:
        files = render.render(r, out)                       # validates; refuses a draft
        stored = p.read_bytes()
        if files["json"].read_bytes() != stored:            # the data at the address is the store's record, byte for byte
            raise SystemExit(f"{r['id']}: the data written differs from the store's file")
    n = len(records)
    src = counts_line(records)

    # /r: the library of issued records
    body = ('<h1 class="big">The library</h1>'
            f'<p class="lede">Every record DeepFind has issued: {n:,} so far ({esc(src)}). Each line is the record\'s first '
            "sentence; open it for the whole record, its source and how to cite it.</p>"
            f'<ol class="hits">{"".join(row(r) for r in records)}</ol>')
    (out / "r" / "index.html").write_text(shell(f"The library: {n:,} records | DeepFind, the library of failed attempts",
                                                f"Every record DeepFind has issued: {n:,} so far.", body, "/r",
                                                canonical=render.SITE + "/r"), encoding="utf-8")

    # /: what DeepFind is, the lookup, the way in
    body = ('<h1 class="big">The library of failed attempts</h1>'
            '<p class="lede">DeepFind keeps what was tried and did not work out: trials that were stopped, experiments that found no '
            "effect, results nobody could repeat, methods that hit a dead end. Each is a record with a permanent ID, a page a person "
            "can read, and the same record as data a model can read.</p>"
            + lookup_form()
            + '<ul class="doors">'
            f'<li><a href="/r"><b>The library</b><span>Every issued record: {n:,} so far ({esc(src)}).</span></a></li>'
            f'<li><a href="/bulk"><b>Every record at once</b><span>One file, one record per line, for programs and AI models.</span></a></li>'
            "</ul>")
    (out / "index.html").write_text(shell("DeepFind, the library of failed attempts",
                                          "DeepFind keeps what was tried and failed, as records with permanent IDs, for researchers and AI models.",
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

    # the font and its licence; robots
    shutil.copytree(HERE / "static" / "fonts", out / "fonts")
    (out / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
    return {"records": n, "bulk_sha256": digest}


LOOK_START = "# --- look: written by build.py --look from render.py and build.py; tests/test_site.py checks it is current ---"
LOOK_END = "# --- end of look ---"


def look_block() -> str:
    return "\n".join([LOOK_START,
                      f"CSS = {json.dumps(render.CSS + chr(10) + EXTRA_CSS)}",
                      f"LOGO = {json.dumps(render.LOGO)}",
                      f"NAV = {json.dumps(render.nav_html('/lookup'))}",
                      f"FOOTER = {json.dumps(FOOTER)}",
                      f"FORM = {json.dumps(lookup_form())}",
                      LOOK_END])


def write_look() -> None:
    """The lookup function carries the pages' look in itself (no imports: Vercel loads it as a lone file)."""
    p = HERE / "api" / "lookup.py"
    s = p.read_text(encoding="utf-8")
    a, b = s.index(LOOK_START), s.index(LOOK_END) + len(LOOK_END)
    p.write_text(s[:a] + look_block() + s[b:], encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records")
    ap.add_argument("--out", default="public")
    ap.add_argument("--look", action="store_true")
    a = ap.parse_args()
    if a.look:
        write_look()
        return 0
    info = build(Path(a.records), Path(a.out))
    print(f"{info['records']} records built; bulk sha256 {info['bulk_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
