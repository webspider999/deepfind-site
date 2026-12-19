"""/api in the design's layout (screens-ahead item 8; the design track's plain/api_page.py, 6 Dec 2026), release of 8 Dec.

The words are build.py's own: this only lays them out. What the layout does, as the design drew it:
  - a line of the page's parts under the lede, each a link to its section (the headings' own words);
  - every address as an address card: the address on the left, what it is on the right, its example as a small button;
  - the lookup's long answer one paragraph per sentence, across the card's width;
  - every `reason` as a table row: the code, what it means, its HTTP status under "HTTP status" (the two column headings
    "Meaning" and "HTTP status" are the only new words);
  - the parts as sections with anchors.
It stops the build if the page gains a part it has no place for, or loses one it lays out.
"""
import html as _html
import re

SECTION_IDS = {"A record": "record", "Check an ID": "check", "Download everything": "download", "Search": "search", "Connector (MCP)": "connector",
               "Using the records": "using"}


def take(rx: str, text: str) -> str:
    m = re.search(rx, text, re.S)
    if not m:
        raise SystemExit(f"apilayout: /api no longer has {rx!r}: lay the page out again")
    return m.group(0)


def sentences(dd: str) -> str:
    parts = re.split(r'(?<=\.)\s+(?=[A-Z]|<code>)', dd.strip())
    return "".join(f"<p>{p}</p>" for p in parts if p)


def endpoints(dl: str) -> str:
    out = []
    for dt, dd in re.findall(r"<div>\s*<dt>(.*?)</dt>\s*<dd>(.*?)</dd>\s*</div>", dl, re.S):
        ex = ""
        m = re.search(r'\s*<a href="([^"]+)">Example</a>\s*$', dd)
        if m:
            ex = f'<a class="ex" href="{m.group(1)}">Example</a>'
            dd = dd[:m.start()]
        long = len(re.sub(r"<[^>]+>", "", dd)) > 420
        body = sentences(dd) if long else f"<p>{dd}</p>"
        out.append(f'<li{" class=" + chr(34) + "wide" + chr(34) if long else ""}><div class="ad">{dt}</div>'
                   f'<div class="what{" long" if long else ""}">{body}{ex}</div></li>')
    return '<ul class="eps">' + "".join(out) + "</ul>"


def reasons(dl: str) -> str:
    rows = []
    for dt, dd in re.findall(r"<div>\s*<dt>(.*?)</dt>\s*<dd>(.*?)</dd>\s*</div>", dl, re.S):
        m = re.search(r"\s*<small>(.*?)</small>\s*$", dd, re.S)
        status = m.group(1) if m else ""
        meaning = dd[:m.start()] if m else dd
        st = f'<span class="st">{status.strip()}</span>' if status.strip() else ""
        rows.append(f'<tr><th scope="row">{dt}</th><td>{meaning}</td><td class="sts">{st}</td></tr>')
    return ('<div class="rtab"><table class="reasons"><thead><tr><th scope="col"><code>reason</code></th><th scope="col">'
            'Meaning</th><th scope="col">HTTP status</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")


def layout(body: str) -> str:
    h1, lede = take(r'<h1 class="big">.*?</h1>', body), take(r'<p class="lede">.*?</p>', body)
    rest = body[body.index(lede) + len(lede):]
    parts = re.split(r"(<h2>.*?</h2>)", rest)
    names = [_html.unescape(re.sub(r"<[^>]+>", "", parts[k])) for k in range(1, len(parts), 2)]
    for n in names:
        if n not in SECTION_IDS:
            raise SystemExit(f"apilayout: a new part on /api, {n!r}: give it its place in the layout")
    if set(names) != set(SECTION_IDS):
        raise SystemExit(f"apilayout: /api lost a part: {sorted(set(SECTION_IDS) - set(names))}")
    toc, sections = [], []
    for k in range(1, len(parts), 2):
        name = names[(k - 1) // 2]
        sid = SECTION_IDS[name]
        inner = parts[k + 1]
        toc.append(f'<a href="#{sid}">{_html.escape(name)}</a>')
        if sid == "check":
            hint = take(r'<p class="hint">.*?</p>', inner)
            before, after = inner.split(hint, 1)
            lookup = take(r'<dl class="rows">.*?</dl>', before)
            rdl = take(r'<dl class="rows">.*?</dl>', after)
            inner = (before.replace(lookup, endpoints(lookup)) + f'<div id="reasons">{hint}' + reasons(rdl) + "</div>"
                     + after.replace(rdl, ""))
            toc.append('<a href="#reasons">Every <code>reason</code></a>')
        else:
            for dl in re.findall(r'<dl class="rows">.*?</dl>', inner, re.S):
                inner = inner.replace(dl, endpoints(dl))
        sections.append(f'<section id="{sid}">{parts[k]}\n{inner}</section>')
    nav = '<nav class="parts" aria-label="On this page">' + "".join(toc) + "</nav>"
    return f'<div class="api">\n{h1}\n{lede}\n{nav}\n\n' + "\n\n".join(sections) + "\n</div>"


CSS = """
.api section{margin-top:2.2rem;scroll-margin-top:5.5rem}
.api #reasons{scroll-margin-top:5rem}
.api h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .45rem}
.api p{margin:.45rem 0 0}
.api .lede{margin-bottom:0}
.api nav.parts{margin:1.1rem 0 0;display:flex;flex-wrap:wrap;gap:.45rem}
.api nav.parts a{display:inline-block;font-size:.88rem;text-decoration:none;color:var(--fg);background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:.28rem .8rem}
.api nav.parts a:hover{border-color:var(--brand);color:var(--brand)}
.api nav.parts code{font-size:.92em}
.eps{list-style:none;margin:.7rem 0 0;padding:0;border-top:1px solid var(--line)}
.eps li{display:grid;grid-template-columns:minmax(0,13rem) minmax(0,1fr);gap:.3rem 1.2rem;padding:.75rem 0 .8rem;border-bottom:1px solid var(--line)}
.eps .ad{min-width:0}
.eps .ad code,.eps .ad a code{display:inline-block;max-width:100%;font-size:.86rem;line-height:1.45;background:var(--soft);border:1px solid var(--line);border-radius:8px;padding:.18rem .5rem;overflow-wrap:anywhere;color:var(--fg)}
.eps .ad a{text-decoration:none}
.eps .ad a code{color:var(--brand)}
.eps .what{min-width:0;font-size:.95rem}
.eps li.wide{grid-template-columns:minmax(0,1fr)}
.eps li.wide .ad{font-weight:600}
.eps .what p{margin:0}
.eps .what.long p+p{margin-top:.5rem}
.eps a.ex{display:inline-block;margin-top:.4rem;font-size:.84rem;font-weight:600;text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:.12rem .7rem}
.eps a.ex:hover{border-color:var(--brand)}
.api p.hint{margin-top:1.3rem;font-weight:600;color:var(--fg)}
.rtab{margin:.5rem 0 0;overflow-x:auto}
table.reasons{width:100%;border-collapse:collapse;font-size:.92rem}
table.reasons th,table.reasons td{text-align:left;vertical-align:top;padding:.55rem .6rem .6rem 0;border-top:1px solid var(--line)}
table.reasons thead th{font-size:.78rem;color:var(--muted);font-weight:600;border-top:0;padding-bottom:.35rem}
table.reasons tbody th{font-weight:400;white-space:nowrap}
table.reasons tbody th code{font-size:.86rem;background:var(--soft);border:1px solid var(--line);border-radius:8px;padding:.12rem .45rem}
table.reasons td.sts{min-width:9.5rem}
.st{display:block;font-size:.84rem;line-height:1.45;color:var(--muted)}
.api code{overflow-wrap:anywhere}
@media (max-width:640px){
 .api section,.api #reasons{scroll-margin-top:8rem}
 .eps li{grid-template-columns:minmax(0,1fr)}
 table.reasons thead{display:none}
 table.reasons,table.reasons tbody,table.reasons tr,table.reasons th,table.reasons td{display:block;width:auto}
 table.reasons tr{border-top:1px solid var(--line);padding:.55rem 0 .6rem}
 table.reasons th,table.reasons td{border:0;padding:.1rem 0}
 table.reasons td.sts{padding-top:.2rem}
}
"""
