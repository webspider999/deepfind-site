"""The bar, the Menu and the footer's list of pages, on every page the site serves (design requests 48, 50, 51, 53 and 54).

Ported on 6 Dec 2026 from the design track's simple pages (claude/plain-pages/sitenav.py and drawer.py in the Deepfind.com
project; the hand-off, claude/handoff/README.md). Web, 6 Dec 2026, 00:58: "The bar is the logo (to /), the way back and
the Menu. On a white bar the Menu is a solid white pill. The Menu and the footer list only pages that exist ... Leave out
'Add a failed attempt' until /add exists, the search box until /search exists, and every 'to come' line. The Menu is a
popover and needs no script. It slides in from the right and back out, and with less motion asked for it fades in place."

- GROUPS is the one list of pages, for the Menu and the footer both: only pages this site serves. check_site.py holds every
  page to it and every link in it to an address the site serves. A page joins when it is live, never before: Search and
  the Guide with Day 11, Withdrawn records and How records are corrected with version serving (in since 10 Dec 2026), Add a failed attempt,
  Claim and Co-sign with their services, Privacy with the privacy policy.
- The way back goes one step up: a record to the library; every other page to the home page. The home page has none.
- The Menu is a popover (Chrome and Edge 114, Safari 17, Firefox 125): the browser opens and closes it, Escape included,
  with no script. Its links are in the page for crawlers and models, and the footer lists the same.
- Nothing here is prototype-only: no strip, no claude.ai link, no "to come" (check_site.py fails on any).
- Since Day 11 (7 Dec 2026) the bar carries the search box (request 50), on every page but the search pages, which
  have their own under the heading (L-design-44); an ID typed into it goes to the lookup's own answer (request 49). Search
  and every name join the Menu; "Look up an ID" leaves it, and /lookup stays for programs (/api, llms.txt).
"""
import html

# (heading, [(label, address)]): what the Menu and the footer list. Since Day 11 the search box takes IDs, so "Look up an
# ID" is in no Menu (request 49); /lookup stays for programs (/api, llms.txt).
GROUPS = [
    ("Find", [("Search", "/search"), ("Library", "/r"), ("Withdrawn records", "/withdrawn"), ("Every name the search reads", "/names"),
              ("Guide", "/guide")]),
    ("Share a failed attempt", [("Where to publish a failed attempt", "/where-to-publish")]),
    ("For programs and AI", [("Download everything", "/bulk"), ("API", "/api"), ("Add DeepFind to your AI", "/ai")]),
    ("About", [("What DeepFind is", "/guide#what"), ("Watch the film", "/film"), ("How records are corrected", "/corrections"),
               ("Privacy", "/privacy")]),      # the guide's first part, which a reader with script reaches too (A112-4)
]
HOME_BACK = ("/", "Back to DeepFind")          # a top page: the search, the library, /names, /bulk, /api ...
RECORD_BACK = ("/r", "Back to the library")    # a record's page
SEARCH_BACK = ("/search", "Back to search")    # an answer of the search


def back_for(path: str) -> tuple[str, str] | None:
    """The way back of the page at `path` (a site path, query and all): one step up, as the design's back_of()."""
    p = path.split("#")[0]
    base = p.split("?")[0].rstrip("/") or "/"
    if base == "/":
        return None
    if base.startswith("/r/"):
        return RECORD_BACK
    if base in ("/search", "/search.json") and "q=" in p:
        return SEARCH_BACK
    return HOME_BACK


def has_box(path: str) -> bool:
    """The bar's search box: on every page but the search pages, which have their own under the heading (L-design-44)."""
    base = path.split("#")[0].split("?")[0].rstrip("/") or "/"
    return base not in ("/", "/search", "/404")

WAVE = "c2.3-1.15 4.7-1.15 7 0s4.7 1.15 7 0"     # the Menu's three waves (drawer.py, 4 Dec 2026)
BURGER = ('<svg viewBox="0 0 20 20" aria-hidden="true" focusable="false">'
          f'<path d="M3 5.5{WAVE}"/><path d="M3 10{WAVE}"/><path d="M3 14.5{WAVE}"/></svg>')
CLOSE = '<svg viewBox="0 0 20 20" aria-hidden="true" focusable="false"><path d="M5.5 5.5l9 9M14.5 5.5l-9 9"/></svg>'


def esc(v) -> str:
    return html.escape(str(v), quote=True)


ARROW = ('<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" '
         'stroke-linejoin="round" aria-hidden="true"><path d="M10 16.6V4.4M4.8 9.6L10 4.4l5.2 5.2"/></svg>')
BOX = ('<form class="ps" action="/search" method="get" role="search"><input name="q" type="search" '
       'aria-label="Search DeepFind" placeholder="Has this been tried?" autocomplete="off">'
       f'<button type="submit" aria-label="Search" title="Search">{ARROW}</button></form>')


def bar(logo: str, back: tuple[str, str] | None = HOME_BACK, box: bool = True) -> str:
    """The bar: the logo (to /), the search box (request 50; not on the search pages), the way back, the Menu button."""
    way = f'<a class="back" href="{esc(back[0])}">{esc(back[1])}</a>' if back else ""
    return (f'<header class="site"><a class="home" href="/" aria-label="DeepFind, home"><span class="bn">DeepFind</span>{logo}</a>'
            f'{BOX if box else ""}<span class="sp"></span>{way}'
            f'<button type="button" class="dbtn" popovertarget="dmenu" aria-label="Menu">{BURGER}</button></header>')


def menu(current: str | None = None) -> str:
    """The Menu's panel: straight inside <body>, outside the bar (a box with a backdrop filter around it would hold it)."""
    groups = []
    for head, items in GROUPS:
        li = "".join(f'<li><a href="{esc(h)}"' + (' aria-current="page"' if h == current else "") + f">{esc(t)}</a></li>"
                     for t, h in items)
        groups.append(f'<div class="dg"><p>{esc(head)}</p><ul>{li}</ul></div>')
    return ('<div id="dmenu" class="dmenu" popover>'
            '<button type="button" class="scrim" popovertarget="dmenu" popovertargetaction="hide" tabindex="-1" aria-hidden="true"></button>'
            '<nav class="dpanel" aria-label="Everything on DeepFind"><div class="dhead">'
            f'<button type="button" class="dx" popovertarget="dmenu" popovertargetaction="hide" aria-label="Close the menu" autofocus>{CLOSE}</button></div>'
            + "".join(groups) + "</nav></div>")


def footer_nav() -> str:
    """The footer's list: the Menu's groups, first in every footer, before the site's line."""
    cols = "".join(f'<div><h2>{esc(head)}</h2><ul>' + "".join(f'<li><a href="{esc(h)}">{esc(t)}</a></li>' for t, h in items)
                   + "</ul></div>" for head, items in GROUPS)
    return f'<nav class="fnav" aria-label="Everything on DeepFind">{cols}</nav>'


# The bar and the footer's list (sitenav.py in the design), then the Menu (drawer.py), as the design track wrote them,
# less what is prototype-only: the strip, the search box, the card in the still ocean and "to come". One addition: in dark
# mode the way back takes the site's link colour, since the brand blue on the dark page is about 3:1, under the 4.5:1 that
# text this size needs (a note for the design track). And on a phone the spacer leaves the row by position:absolute, not
# display:none, which no page uses (test_render: nothing on a page is hidden from a reader by display:none).
CSS = """
:root{--brand:#3558d6;--dm-bg:var(--bg);--dm-fg:var(--fg);--dm-mute:var(--muted);--dm-line:var(--line);--dm-btn:var(--bg)}
.site{position:sticky;top:0;z-index:20;display:flex;flex-wrap:nowrap;align-items:center;gap:16px;padding:10px 18px;background:var(--bg);border-bottom:1px solid var(--line)}
.site a.home{display:block;line-height:0;flex:none;color:var(--fg);text-decoration:none}
.site .sp{flex:1 1 0;min-width:0}
.site .logo{display:block;height:43.8px;width:auto;overflow:visible;position:relative;top:3px}
.site a.back{display:inline-flex;align-items:center;margin-left:auto;min-height:40px;padding:0 12px;border-radius:999px;font-size:14px;font-weight:600;line-height:1.2;color:var(--brand);text-decoration:none;white-space:nowrap}
.site a.back:hover{background:rgba(23,27,43,.06)}
.site .dbtn{--dm-glass:#fff;--dm-glass-h:#f2f5fc;--dm-edge:rgba(31,42,68,.14);-webkit-backdrop-filter:none;backdrop-filter:none}
.site .sp+.dbtn{margin-left:auto}
.site form.ps+.sp{position:absolute}
.site form.ps{flex:1;display:flex;align-items:center;gap:2px;max-width:560px;min-height:42px;margin:0;padding:0 5px 0 2px;border:1px solid rgba(23,21,31,.13);border-radius:22px;background:var(--bg);box-shadow:0 1px 2px rgba(23,21,31,.04),0 3px 10px rgba(23,21,31,.06)}
.site form.ps:focus-within{border-color:rgba(23,21,31,.34)}
.site form.ps input{flex:1;min-width:0;height:40px;border:0;background:none;outline:none;box-shadow:none;padding:0 4px 0 16px;border-radius:999px;font:inherit;font-size:15px;color:var(--fg)}
.site form.ps button{flex:none;display:flex;align-items:center;justify-content:center;width:32px;height:32px;padding:0;border:0;border-radius:50%;background:var(--brand);color:#fff;cursor:pointer}
.site form.ps button svg{width:18px;height:18px;display:block}
.site form.ps button:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
.site form.ps input:focus,.site form.ps input:focus-visible{outline:none}
@media (max-width:699px){
  .site{flex-wrap:wrap;gap:8px 10px;padding:8px 14px 10px}
  .site a.home{order:1}.site .logo{height:38px}.site .sp{position:absolute}
  .site a.back{order:2;flex:1 1 0;min-width:0;white-space:normal;justify-content:flex-end;text-align:right;padding:0 4px 0 10px;font-size:13.5px;min-height:36px}
  .site .dbtn{order:2}
  .site form.ps{order:3;flex:1 1 100%;max-width:none;min-height:44px}.site form.ps input{font-size:16px}
}
@media (prefers-color-scheme:dark){.site form.ps{border-color:rgba(255,255,255,.22)}.site form.ps:focus-within{border-color:rgba(255,255,255,.5)}}
@media (prefers-color-scheme:dark){.site a.back{color:var(--accent)}.site a.back:hover{background:rgba(255,255,255,.08)}}
footer .fnav ul{list-style:none;margin:0;padding:0}
footer .fnav{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1rem 1.4rem;margin:0 0 1.4rem;padding-bottom:1.2rem;border-bottom:1px solid var(--line)}
footer .fnav h2{margin:0 0 .4rem;font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--fg);font-weight:650}
footer .fnav li{margin:.28rem 0;line-height:1.35}
footer .fnav a{color:var(--muted);text-decoration:none}
footer .fnav a:hover{color:var(--fg);text-decoration:underline}
@media (max-width:640px){footer .fnav{grid-template-columns:repeat(2,minmax(0,1fr))}}
.dbtn{display:inline-flex;flex:none;align-items:center;justify-content:center;box-sizing:border-box;width:56px;height:42px;margin:0;padding:0;border:0;border-radius:999px;background:var(--dm-glass,rgba(255,255,255,.55));color:var(--dm-ink,#1c2a80);box-shadow:inset 0 0 0 1px var(--dm-edge,rgba(255,255,255,.95)),0 4px 16px rgba(30,60,110,.13);-webkit-backdrop-filter:blur(12px) saturate(1.4);backdrop-filter:blur(12px) saturate(1.4);font:inherit;line-height:1;cursor:pointer;transition:background .18s ease,transform .18s ease}
.dbtn:hover{background:var(--dm-glass-h,rgba(255,255,255,.86))}
.dbtn:active{transform:scale(.96)}
.dbtn svg,.dmenu .dx svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round}
.dbtn svg{overflow:visible}
.dbtn svg path{transform-box:fill-box;transform-origin:center}
.dbtn:hover svg path{animation:dm-ripple .9s ease-in-out infinite}
.dbtn:hover svg path:nth-child(2){animation-delay:.15s}
.dbtn:hover svg path:nth-child(3){animation-delay:.3s}
@keyframes dm-ripple{0%,100%{transform:translateY(0)}50%{transform:translateY(-1.6px)}}
.dbtn:focus-visible{outline:2.5px solid var(--dm-brand,#3558d6);outline-offset:3px}
.dmenu :focus-visible{outline:2px solid var(--dm-brand,#3558d6);outline-offset:2px}
.dmenu{position:fixed;inset:0;z-index:2147483000;width:auto;height:auto;max-width:none;max-height:none;margin:0;padding:0;border:0;background:transparent;color:var(--dm-fg,#161b2b);overflow:clip;display:block;visibility:hidden;pointer-events:none;transition:visibility 0s linear .42s}
.dmenu:popover-open{visibility:visible;pointer-events:auto;transition:visibility 0s}
.dmenu::backdrop{background:transparent}
.dmenu .scrim{position:absolute;inset:0;display:block;width:100%;height:100%;margin:0;padding:0;border:0;border-radius:0;background:rgba(14,20,36,.32);opacity:0;cursor:default;transition:opacity .42s cubic-bezier(.37,0,.63,1)}
.dmenu:popover-open .scrim{opacity:1;transition-duration:.46s}
.dmenu .dpanel{position:absolute;top:0;right:0;bottom:0;width:min(23rem,calc(100vw - 3.25rem));overflow:auto;overscroll-behavior:contain;padding:12px 30px 36px;background:var(--dm-bg,#fff);box-shadow:-20px 0 52px rgba(14,20,36,.16);transform:translateX(100%);transition:transform .42s cubic-bezier(.37,0,.63,1);text-align:left}
.dmenu:popover-open .dpanel{transform:none;transition-duration:.46s}
.dmenu .dhead{display:flex;justify-content:flex-end;margin:0 -16px 0 0}
.dmenu .dx{display:flex;align-items:center;justify-content:center;width:42px;height:42px;padding:0;border:0;border-radius:50%;background:var(--dm-soft,rgba(22,27,43,.06));color:var(--dm-fg,#161b2b);cursor:pointer;transition:background .15s}
.dmenu .dx:hover{background:var(--dm-soft-h,rgba(22,27,43,.12))}
.dmenu .dg p{margin:20px 0 4px;font-size:11.5px;line-height:1.3;letter-spacing:.08em;text-transform:uppercase;font-weight:600;color:var(--dm-mute,#5d6781)}
.dmenu .dg:first-of-type p{margin-top:6px}
.dmenu ul{list-style:none;margin:0;padding:0}
.dmenu li{margin:0}
.dmenu a{display:block;padding:9px 0;font-size:17px;line-height:1.35;font-weight:500;color:var(--dm-fg,#161b2b);text-decoration:none;cursor:pointer}
.dmenu a:hover{color:var(--dm-brand,#3558d6)}
.dmenu a[aria-current]{color:var(--dm-brand,#3558d6);font-weight:650}
@media (max-width:420px){.dbtn{width:54px;height:40px}.dmenu .dpanel{padding:10px 24px 32px}.dmenu .dhead{margin-right:-12px}}
@media (prefers-reduced-motion:reduce){.dbtn{transition:none}.dbtn:active{transform:none}.dbtn:hover svg path{animation:none}.dmenu .dpanel{transform:none;opacity:0;transition:opacity .42s cubic-bezier(.37,0,.63,1)}.dmenu:popover-open .dpanel{opacity:1;transition-duration:.46s}}
""".strip()
