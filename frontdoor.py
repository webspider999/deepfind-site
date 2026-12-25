"""The front door at / (release of 8 Dec 2026, D4): Kelp, the ocean and the sheet, drawn over the plain home page.

Design rule 4 (claude/plain-pages/README.md): the front door may only sit on top of a plain page, and a reader with no
script (a crawler, an AI model, anyone with scripts off) gets the same page whole. So / is the plain home page build.py
makes, word for word, with the front door's layers and script added: an inline line marks the page html.js when script
runs; front.css hides the plain page only then, and shows the front door's layers only then.

The pieces are made once from the design track's prototype v170 by tools/frontdoor_make.py and committed
(static/frontdoor/front.css, body.html, front.js); this module only assembles them, filling the script's three
placeholders with the site's own data: Kelp's answers and the guide on his sheet (guide.py, the same parts as /guide) and
the example searches (build.SEARCH_EXAMPLES). Kelp's frames, the icons, og.png and site.webmanifest are the prototype's
files, byte for byte (static/frontdoor/assets/, static/root/); the WebP frames, for browsers without AVIF, are made from
its half-size AVIF frames (the AVIF ones are its own).
"""
import re
from pathlib import Path

import film
from guide import as_js

HERE = Path(__file__).resolve().parent / "static" / "frontdoor"
LAYERS = ("#water", "#brand", "#sitenav", "#view", "#chat", "#page", "#sheet", "#load")

# A121-8 (first rule): an answer taller than Kelp's log ran to the chips' edge with no gap; the log's foot now fades
# and keeps room. Fixed in the design too.
LIVE_CSS = """
#plog{padding-bottom:16px;-webkit-mask-image:linear-gradient(to bottom,#000 calc(100% - 16px),transparent);mask-image:linear-gradient(to bottom,#000 calc(100% - 16px),transparent)}

html.js body{font-size:16px;line-height:normal}
#foot:empty{display:none}
.sug{position:fixed;z-index:60;box-sizing:border-box;overflow-y:auto;background:#fff;color:var(--ink);border:1px solid rgba(23,21,31,.14);border-radius:22px;box-shadow:0 10px 34px rgba(23,21,31,.18);padding:8px}
.sug[hidden],.sugnote[hidden]{display:none}
.sug ul{list-style:none;margin:0;padding:0}
.sug li{display:flex;justify-content:space-between;align-items:center;gap:16px;min-height:44px;box-sizing:border-box;padding:8px 14px;border-radius:14px;cursor:pointer;line-height:1.3}
.sug li:hover,.sug li[aria-selected=true]{background:#e9eefc}
.sug li[aria-selected=true]{outline:2px solid var(--navy);outline-offset:-2px}
.sug .sn{font-size:16px;min-width:0;overflow-wrap:anywhere}
.sug .sc{font-size:13.5px;color:#4b546b;flex:none;max-width:45%;text-align:right}
.sugnote{margin:4px 14px 6px;font-size:13.5px;line-height:1.4;color:#4b546b}
.sr{position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
#list li.swapped{margin-top:14px}
#list .why{display:block;margin-top:6px}
html.js #sheet#sheet #list .o,html.js #sheet#sheet #sh{color:#5d6781}
html.js .plainhome{display:none}
html:not(.js) :is(#water,#brand,#sitenav,#view,#chat,#page,#sheet,#load){display:none!important}
#list li.ghead{list-style:none;margin:16px 0 4px;padding:0 26px;font-size:12px;line-height:1.35;letter-spacing:.06em;text-transform:uppercase;font-weight:650;color:#5d6781}
#list li.ghead:first-child{margin-top:4px}
#list li.gnote{list-style:none;margin:0 0 6px;padding:0 26px;font-size:13.5px;line-height:1.45;color:#5d6781}
#foot a{color:inherit;text-decoration:underline;text-underline-offset:.15em}
#ah{text-transform:none;letter-spacing:0}
#list button > span:first-child .flag{display:inline-block;margin-top:8px;font-size:12.5px;line-height:1.3;font-weight:600;color:#2441a8;background:#e9eefc;padding:4px 10px;border-radius:12px}
#plog .m.k .filmgo,#khLog .filmgo{display:block;margin:2px 0 10px;min-height:42px;padding:9px 18px;border:0;border-radius:999px;background:#3558d6;color:#fff;font:inherit;font-size:14.5px;font-weight:600;cursor:pointer}
#plog .m.k .filmgo:hover{background:#2947b8}
#plog .m.k .filmgo:focus-visible{outline:2px solid #3558d6;outline-offset:2px}
#gbody .film{max-width:min(62ch,max(300px,56vh))}
#gbody h3{margin:22px 0 8px;font-size:18px;line-height:1.3;font-weight:600;color:var(--ink)}
""" + film.CSS + "\n"

OG = """<meta property="og:type" content="website">
<meta property="og:site_name" content="DeepFind">
<meta property="og:title" content="DeepFind, the library of failed attempts">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="https://deepfind.com/">
<meta property="og:image" content="https://deepfind.com/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="DeepFind, the library of failed attempts, with Kelp the octopus holding a magnifying glass">
<meta name="twitter:card" content="summary_large_image">
<link rel="manifest" href="/site.webmanifest">
<meta name="theme-color" content="#f4fafc">
<link rel="preload" href="/fonts/DeepFindSans.woff2" as="font" type="font/woff2" crossorigin>"""


def _one(s: str, old: str, new: str) -> str:
    if s.count(old) != 1:
        raise SystemExit(f"frontdoor: {s.count(old)} of {old[:60]!r}")
    return s.replace(old, new)


KEEP = re.compile(r"^(\*|:root|html|body|\.dmenu|\.dbtn|from|to|\d+%)")


def plain_scoped(css: str) -> str:
    """the plain home page's rules apply only without script (L-10dec-1: its `.go` row and its `h2` reached the front
    door's search buttons and the guide's headings); the Menu's rules and the base ones stay, both pages need them"""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, i = [], 0
    for m in re.finditer(r"([^{}@;]+)\{", css):
        sel = m.group(1)
        if not sel.strip() or "font-face" in sel or "keyframes" in sel or sel.strip().startswith("media"):
            continue
        out.append(css[i:m.start(1)])
        lead = sel[:len(sel) - len(sel.lstrip())]
        out.append(lead + ",".join(x if KEEP.match(x.strip()) else "html:not(.js) " + x.strip() for x in sel.split(",")))
        i = m.end(1)
    out.append(css[i:])
    return "".join(out)


MAKE = ("(function () { var t = document.getElementById('fdt'); if (!t) return; "
        "t.parentNode.insertBefore(t.content.cloneNode(true), t); t.parentNode.removeChild(t); })();\n")


def page(plain: str, guide_sheet: list, kelp_items: list, chips: list, guide_ids: list = (), facts: dict | None = None) -> str:
    head = plain[plain.index("<head>") + 6:plain.index("</head>")]
    head = re.sub(r"<style>(.*?)</style>", lambda m: "<style>" + plain_scoped(m.group(1)) + "</style>", head, count=1,
                  flags=re.S)
    body = plain[plain.index("<body>") + 6:plain.index("</body>")]
    desc = re.search(r'<meta name="description" content="([^"]*)">', head).group(1)
    head = _one(head, '<meta name="viewport" content="width=device-width, initial-scale=1">',
                '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                "<script>document.documentElement.classList.add('js')</script>")
    head = _one(head, "</style>", "</style>\n" + OG.format(desc=desc) + "\n<style>\n"
                + (HERE / "front.css").read_text(encoding="utf-8") + LIVE_CSS + "</style>")
    i = body.index('<div id="dmenu"')
    plainpart, menu = body[:i], body[i:]
    menu = _one(menu, '<a href="/search">Search</a>', '<a href="/search" data-open="search">Search</a>')
    menu = _one(menu, '<a href="/guide">Guide</a>', '<a href="/guide" data-open="guide">Guide</a>')
    menu = _one(menu, '<a href="/guide#what">What DeepFind is</a>', '<a href="/guide#what" data-open="guide">What DeepFind is</a>')
    # every other place opens in the front door too: the library on Kelp's sheet, each page in the white card (L-10dec-3)
    menu = _one(menu, '<a href="/film">Watch the film</a>', '<a href="/film" data-open="film">Watch the film</a>')
    menu = _one(menu, '<a href="/r">Library</a>', '<a href="/r" data-open="library">Library</a>')
    menu = re.sub(r'<a href="(/[a-z][a-z-]*)">', lambda m: f'<a href="{m.group(1)}" data-open="page:{m.group(1)}">', menu)
    js = (HERE / "front.js").read_text(encoding="utf-8")
    js = _one(js, '["@@GUIDE@@"]', as_js(guide_sheet))
    js = _one(js, '["@@KELP@@"]', as_js(kelp_items))
    js = _one(js, '["@@CHIPS@@"]', as_js(list(chips)))
    js = _one(js, '["@@GUIDEIDS@@"]', as_js(list(guide_ids)))
    js = _one(js, '["@@FACTS@@"]', as_js(facts))
    return (f'<!doctype html>\n<html lang="en" class="clean">\n<head>{head}</head>\n<body>\n'
            f'<div class="plainhome">{plainpart.strip()}\n</div>\n'
            # A118-3: the front door's own markup in a template, which the script makes before anything else, so a
            # reader with no script (or no CSS) reads the plain home page and the Menu, not "Loading." and Kelp's labels
            + '<template id="fdt">' + (HERE / "body.html").read_text(encoding="utf-8") + "</template>\n"
            + menu.strip() + "\n" + film.box() + "\n<script>" + MAKE + js + "</script>\n</body>\n</html>\n")
