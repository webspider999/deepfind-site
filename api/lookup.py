"""Answers /lookup (the form, and /lookup?id=...) and any /r/<address> that holds no record (Day 9, 3 Dec 2026).

An issued ID goes straight to its record. A miswritten form of one (lower case, spaces, dashes, a trailing .html) goes to
the right address. Anything else gets a plain answer saying exactly what is wrong, in the form the address asked for (a
page, .json or .txt), so neither a person nor a program is left guessing:
  not an ID at all          "DF and 12 digits"
  fails the check digits    mistyped or made up
  a draft ID (DF9...)       drafts are never issued
  one of the two examples   the format's worked examples' IDs, never issued to any record
  well formed, not issued   no record has this ID yet
Whether an ID is issued is decided only by ISSUED, the store's running numbers written in by build.py --function from the
store this site is built from (check_site.py fails the build if they differ), never by which address was asked for: an
issued ID always goes to its record (audit of 3 Dec: a direct call could make the old function say an issued record was
not issued).
Standard library only and no imports of its own: Vercel loads this file alone. Its look and ISSUED are written into it by
build.py --function.
"""
from __future__ import annotations

import html
import json
import re
import unicodedata
from http.server import BaseHTTPRequestHandler
import urllib.parse
from urllib.parse import parse_qs, unquote, urlsplit

# --- look: written by build.py --function from render.py, build.py and the store; check_site.py checks it ---
CSS = "@font-face{font-family:\"DeepFind Sans\";src:url(\"/fonts/DeepFindSans.woff2\") format(\"woff2\");font-weight:100 800;font-style:normal;font-display:swap}\n:root{color-scheme:light dark;--fg:#1a1a1a;--muted:#5d5d5d;--line:#e3e3e0;--bg:#fff;--soft:#f6f6f3;--accent:#0b5cad;--warn:#b3261e;--star:#cfd3dc}\n@media (prefers-color-scheme:dark){:root{--fg:#ececec;--muted:#a9a9a9;--line:#343434;--bg:#121212;--soft:#1c1c1c;--accent:#86bdf5;--warn:#f2b8b5;--star:#4a4a4a}}\n*{box-sizing:border-box}\nbody{margin:0;background:var(--bg);color:var(--fg);font:16.5px/1.6 \"DeepFind Sans\",system-ui,-apple-system,\"Segoe UI\",Roboto,sans-serif}\nmain,footer{max-width:44rem;margin:0 auto;padding-left:1.25rem;padding-right:1.25rem}\n.bn{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}\narticle{overflow-wrap:anywhere}\nh1{font-size:1.45rem;line-height:1.38;font-weight:650;margin:1.75rem 0 1.25rem}\nh2{font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600;margin:2.2rem 0 .5rem}\na{color:var(--accent)}\n.note{background:var(--soft);border-left:3px solid var(--muted);padding:.55rem .8rem;margin:0 0 1.25rem;font-size:.92rem}\n.note.withdrawn{border-left-color:var(--warn)}\n.note.corrected{border-left-color:var(--accent)}\narticle.earlier{border-left:3px dashed var(--accent);padding-left:1rem}\n.versions li{margin:0 0 1rem}.versions .why{margin:.3rem 0}.versions del{background:#fde8e8;color:#8a1c1c}\n.versions ins{background:#e6f4ea;text-decoration:underline;color:#14532d}.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);clip-path:inset(50%);white-space:nowrap}.versions .was{color:var(--muted)}\ndl{margin:0}\ndt{font-size:.75rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}\ndd{margin:0}\nsmall{display:block;color:var(--muted);font-size:.86rem;font-weight:400}\n.trust{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0 18px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:.1rem 0}\n.trust div{padding:.55rem 0 .6rem;min-width:0}\n.trust dt{font-size:.7rem}\n.trust dd{margin-top:.1rem;font-weight:600;font-size:.93rem}\n.trust small{font-size:.78rem;line-height:1.35}\n.trust a{overflow-wrap:anywhere}\n.trust a.sid{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;overflow-wrap:normal;font-weight:500}\n.scale{display:flex;gap:2px;margin:.22rem 0 .12rem}\n.scale i{width:.82rem;height:.82rem;background:var(--star);clip-path:polygon(50% 2%,61.8% 36.5%,98% 36.5%,68.7% 58%,79.4% 93%,50% 71.5%,20.6% 93%,31.3% 58%,2% 36.5%,38.2% 36.5%)}\n.scale i.on{background:var(--fg)}\n.answers{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:1.1rem 0 0}\n.answers.four{grid-template-columns:repeat(2,minmax(0,1fr))}\n.answers div{background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:.7rem .9rem .8rem;overflow-wrap:anywhere}\n.answers dt{font-size:.8rem;text-transform:none;letter-spacing:0;font-weight:600;color:var(--accent)}\n.answers dd{margin-top:.22rem;font-size:1.05rem;line-height:1.3;font-weight:650}\n.answers small{margin-top:.3rem;font-size:.8rem;line-height:1.4}\n.answers div.wide{grid-column:1/-1;padding:.65rem .9rem .75rem}\n.answers div.wide dd{margin-top:.2rem;font-size:.93rem;line-height:1.5;font-weight:400}\n.rows{margin-top:.25rem}\n.rows div{display:grid;grid-template-columns:11.5rem minmax(0,1fr);gap:.75rem;padding:.5rem 0;border-bottom:1px solid var(--line)}\n.rows dt{padding-top:.2rem}\n.rows dt,.rows dd{min-width:0}\nblockquote{margin:0;padding:.4rem 0 .4rem 1rem;border-left:3px solid var(--line);font-size:1.06rem}\np{margin:.25rem 0}\ncode{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.86em;word-break:normal;overflow-wrap:anywhere}\nul{margin:0;padding-left:1.1rem}\nul.tags{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:.35rem}\nul.tags li{background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:.05rem .6rem;font-size:.86rem}\n.tail{margin-top:2.8rem;border-top:1px solid var(--line);font-size:.92rem}\n.tailh{margin:1.1rem 0 0;font-size:1rem;font-weight:650}\n.tail h2{margin-top:1.5rem}\n.tail .rows div{grid-template-columns:9.5rem minmax(0,1fr);padding:.4rem 0}\n.cite{background:var(--soft);padding:.6rem .8rem;border-radius:6px}\n.citenote{margin:.4rem 0 0;font-size:.84rem;color:var(--muted)}\nfooter{margin-top:3rem;padding-top:1rem;padding-bottom:2.5rem;border-top:1px solid var(--line);color:var(--muted);font-size:.86rem}\n@media (max-width:700px){.trust{grid-template-columns:repeat(2,minmax(0,1fr))}.answers,.answers.four{grid-template-columns:minmax(0,1fr)}}\n@media (max-width:560px){.rows div,.tail .rows div{grid-template-columns:minmax(0,1fr);gap:.1rem}h1{font-size:1.3rem}}\n:root{--brand:#3558d6;--dm-bg:var(--bg);--dm-fg:var(--fg);--dm-mute:var(--muted);--dm-line:var(--line);--dm-btn:var(--bg)}\n.site{position:sticky;top:0;z-index:20;display:flex;flex-wrap:nowrap;align-items:center;gap:16px;padding:10px 18px;background:var(--bg);border-bottom:1px solid var(--line)}\n.site a.home{display:block;line-height:0;flex:none;color:var(--fg);text-decoration:none}\n.site .sp{flex:1 1 0;min-width:0}\n.site .logo{display:block;height:43.8px;width:auto;overflow:visible;position:relative;top:3px}\n.site a.back{display:inline-flex;align-items:center;margin-left:auto;min-height:40px;padding:0 12px;border-radius:999px;font-size:14px;font-weight:600;line-height:1.2;color:var(--brand);text-decoration:none;white-space:nowrap}\n.site a.back:hover{background:rgba(23,27,43,.06)}\n.site .dbtn{--dm-glass:#fff;--dm-glass-h:#f2f5fc;--dm-edge:rgba(31,42,68,.14);-webkit-backdrop-filter:none;backdrop-filter:none}\n.site .sp+.dbtn{margin-left:auto}\n.site form.ps+.sp{position:absolute}\n.site form.ps{flex:1;display:flex;align-items:center;gap:2px;max-width:560px;min-height:42px;margin:0;padding:0 5px 0 2px;border:1px solid rgba(23,21,31,.13);border-radius:22px;background:var(--bg);box-shadow:0 1px 2px rgba(23,21,31,.04),0 3px 10px rgba(23,21,31,.06)}\n.site form.ps:focus-within{border-color:rgba(23,21,31,.34)}\n.site form.ps input{flex:1;min-width:0;height:40px;border:0;background:none;outline:none;box-shadow:none;padding:0 4px 0 16px;border-radius:999px;font:inherit;font-size:15px;color:var(--fg)}\n.site form.ps button{flex:none;display:flex;align-items:center;justify-content:center;width:32px;height:32px;padding:0;border:0;border-radius:50%;background:var(--brand);color:#fff;cursor:pointer}\n.site form.ps button svg{width:18px;height:18px;display:block}\n.site form.ps button:focus-visible{outline:2px solid var(--brand);outline-offset:2px}\n.site form.ps input:focus,.site form.ps input:focus-visible{outline:none}\n@media (max-width:699px){\n  .site{flex-wrap:wrap;gap:8px 10px;padding:8px 14px 10px}\n  .site a.home{order:1}.site .logo{height:38px}.site .sp{position:absolute}\n  .site a.back{order:2;flex:1 1 0;min-width:0;white-space:normal;justify-content:flex-end;text-align:right;padding:0 4px 0 10px;font-size:13.5px;min-height:36px}\n  .site .dbtn{order:2}\n  .site form.ps{order:3;flex:1 1 100%;max-width:none;min-height:44px}.site form.ps input{font-size:16px}\n}\n@media (prefers-color-scheme:dark){.site form.ps{border-color:rgba(255,255,255,.22)}.site form.ps:focus-within{border-color:rgba(255,255,255,.5)}}\n@media (prefers-color-scheme:dark){.site a.back{color:var(--accent)}.site a.back:hover{background:rgba(255,255,255,.08)}}\nfooter .fnav ul{list-style:none;margin:0;padding:0}\nfooter .fnav{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1rem 1.4rem;margin:0 0 1.4rem;padding-bottom:1.2rem;border-bottom:1px solid var(--line)}\nfooter .fnav h2{margin:0 0 .4rem;font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--fg);font-weight:650}\nfooter .fnav li{margin:.28rem 0;line-height:1.35}\nfooter .fnav a{color:var(--muted);text-decoration:none}\nfooter .fnav a:hover{color:var(--fg);text-decoration:underline}\n@media (max-width:640px){footer .fnav{grid-template-columns:repeat(2,minmax(0,1fr))}}\n.dbtn{display:inline-flex;flex:none;align-items:center;justify-content:center;box-sizing:border-box;width:56px;height:42px;margin:0;padding:0;border:0;border-radius:999px;background:var(--dm-glass,rgba(255,255,255,.55));color:var(--dm-ink,#1c2a80);box-shadow:inset 0 0 0 1px var(--dm-edge,rgba(255,255,255,.95)),0 4px 16px rgba(30,60,110,.13);-webkit-backdrop-filter:blur(12px) saturate(1.4);backdrop-filter:blur(12px) saturate(1.4);font:inherit;line-height:1;cursor:pointer;transition:background .18s ease,transform .18s ease}\n.dbtn:hover{background:var(--dm-glass-h,rgba(255,255,255,.86))}\n.dbtn:active{transform:scale(.96)}\n.dbtn svg,.dmenu .dx svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round}\n.dbtn svg{overflow:visible}\n.dbtn svg path{transform-box:fill-box;transform-origin:center}\n.dbtn:hover svg path{animation:dm-ripple .9s ease-in-out infinite}\n.dbtn:hover svg path:nth-child(2){animation-delay:.15s}\n.dbtn:hover svg path:nth-child(3){animation-delay:.3s}\n@keyframes dm-ripple{0%,100%{transform:translateY(0)}50%{transform:translateY(-1.6px)}}\n.dbtn:focus-visible{outline:2.5px solid var(--dm-brand,#3558d6);outline-offset:3px}\n.dmenu :focus-visible{outline:2px solid var(--dm-brand,#3558d6);outline-offset:2px}\n.dmenu{position:fixed;inset:0;z-index:2147483000;width:auto;height:auto;max-width:none;max-height:none;margin:0;padding:0;border:0;background:transparent;color:var(--dm-fg,#161b2b);overflow:clip;display:block;visibility:hidden;pointer-events:none;transition:visibility 0s linear .42s}\n.dmenu:popover-open{visibility:visible;pointer-events:auto;transition:visibility 0s}\n.dmenu::backdrop{background:transparent}\n.dmenu .scrim{position:absolute;inset:0;display:block;width:100%;height:100%;margin:0;padding:0;border:0;border-radius:0;background:rgba(14,20,36,.32);opacity:0;cursor:default;transition:opacity .42s cubic-bezier(.37,0,.63,1)}\n.dmenu:popover-open .scrim{opacity:1;transition-duration:.46s}\n.dmenu .dpanel{position:absolute;top:0;right:0;bottom:0;width:min(23rem,calc(100vw - 3.25rem));overflow:auto;overscroll-behavior:contain;padding:12px 30px 36px;background:var(--dm-bg,#fff);box-shadow:-20px 0 52px rgba(14,20,36,.16);transform:translateX(100%);transition:transform .42s cubic-bezier(.37,0,.63,1);text-align:left}\n.dmenu:popover-open .dpanel{transform:none;transition-duration:.46s}\n.dmenu .dhead{display:flex;justify-content:flex-end;margin:0 -16px 0 0}\n.dmenu .dx{display:flex;align-items:center;justify-content:center;width:42px;height:42px;padding:0;border:0;border-radius:50%;background:var(--dm-soft,rgba(22,27,43,.06));color:var(--dm-fg,#161b2b);cursor:pointer;transition:background .15s}\n.dmenu .dx:hover{background:var(--dm-soft-h,rgba(22,27,43,.12))}\n.dmenu .dg p{margin:20px 0 4px;font-size:11.5px;line-height:1.3;letter-spacing:.08em;text-transform:uppercase;font-weight:600;color:var(--dm-mute,#5d6781)}\n.dmenu .dg:first-of-type p{margin-top:6px}\n.dmenu ul{list-style:none;margin:0;padding:0}\n.dmenu li{margin:0}\n.dmenu a{display:block;padding:9px 0;font-size:17px;line-height:1.35;font-weight:500;color:var(--dm-fg,#161b2b);text-decoration:none;cursor:pointer}\n.dmenu a:hover{color:var(--dm-brand,#3558d6)}\n.dmenu a[aria-current]{color:var(--dm-brand,#3558d6);font-weight:650}\n@media (max-width:420px){.dbtn{width:54px;height:40px}.dmenu .dpanel{padding:10px 24px 32px}.dmenu .dhead{margin-right:-12px}}\n@media (prefers-reduced-motion:reduce){.dbtn{transition:none}.dbtn:active{transform:none}.dbtn:hover svg path{animation:none}.dmenu .dpanel{transform:none;opacity:0;transition:opacity .42s cubic-bezier(.37,0,.63,1)}.dmenu:popover-open .dpanel{opacity:1;transition-duration:.46s}}\n.big{font-size:2rem;line-height:1.2;margin:2.4rem 0 .6rem;letter-spacing:-.01em}\n.lede{color:var(--muted);font-size:1.02rem;margin:0 0 .2rem}\n.ask{display:flex;gap:.5rem;margin:1.2rem 0 0}\n.ask input{flex:1;min-width:0;font:inherit;font-size:1.04rem;color:var(--fg);background:var(--bg);border:1px solid #c9ccd3;border-radius:999px;padding:.68rem 1.15rem}\n.ask input:focus{outline:2px solid #3558d6;outline-offset:1px;border-color:#3558d6}\n.ask button{font:inherit;font-weight:600;font-size:.98rem;color:#fff;background:#3558d6;border:0;border-radius:999px;padding:.6rem 1.3rem;cursor:pointer;white-space:nowrap}\n.ask button:hover{background:#2a47b3}\n.asklabel{display:block;margin:1.8rem 0 0;font-weight:650;font-size:1.1rem}\n.asklabel+.ask{margin-top:.55rem}\n.hint{margin:.6rem 0 0;font-size:.92rem;color:var(--muted)}\n.answer{margin:1.6rem 0 0;padding:1rem 1.1rem;border:1px solid var(--line);border-radius:14px;background:var(--soft)}\n.answer b{display:block;font-size:1.05rem}\n.doors{list-style:none;padding:0;margin:2.2rem 0 0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}\n.doors a{display:block;height:100%;background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:.8rem .95rem .9rem;text-decoration:none;color:var(--fg)}\n.doors a:hover{border-color:#3558d6}\n.doors b{display:block;font-weight:650;color:var(--accent)}\n.doors span{display:block;color:var(--muted);font-size:.88rem;line-height:1.45;margin-top:.15rem}\n.hits{list-style:none;margin:1rem 0 0;padding:0;border-top:1px solid var(--line)}\n.hits li{padding:.8rem 0 .85rem;border-bottom:1px solid var(--line)}\n.hits a.s{color:var(--fg);text-decoration:none;font-weight:500;line-height:1.5}\n.hits a.s:hover{text-decoration:underline;text-decoration-color:#3558d6;text-underline-offset:.18em}\n.meta{margin:.35rem 0 0;font-size:.84rem;color:var(--muted);display:flex;flex-wrap:wrap;gap:.1rem .7rem;align-items:center}\n.meta .k{color:var(--fg);font-weight:600}\n.go{margin:1.4rem 0 .4rem;display:flex;flex-wrap:wrap;align-items:center;gap:.45rem 1rem}\n.facts{margin:2rem 0 0}.facts h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .5rem}\n.facts h3{font-size:1rem;font-weight:650;margin:1.5rem 0 .35rem}.facts p{margin:.5rem 0 0}\ndetails.facts{margin:1rem 0 1.4rem;border:1px solid var(--line);border-radius:12px;padding:.7rem 1rem}\ndetails.facts summary{cursor:pointer;font-weight:600;color:var(--accent)}details.facts[open] summary{margin-bottom:.3rem}\nol.steps{list-style:none;margin:.6rem 0 .4rem;padding:0;border-left:2px solid var(--line)}\nol.steps li{display:grid;grid-template-columns:5rem minmax(0,1fr);gap:.9rem;align-items:baseline;padding:.4rem 0 .4rem .9rem}\nol.steps b{font-variant-numeric:tabular-nums;text-align:right;font-weight:650;font-size:1.05rem}\n.go a.btn{display:inline-block;background:#3558d6;color:#fff;text-decoration:none;font-weight:600;border-radius:999px;padding:.6rem 1.3rem;white-space:nowrap}\n.go a.btn:hover{background:#2a47b3}\n.go span{color:var(--muted);font-size:.93rem}\n.hash{font-size:.82rem;word-break:break-all}\nmain pre{margin:.6rem 0 0;padding:.7rem .85rem;background:var(--soft);border:1px solid var(--line);border-radius:10px;font-size:.86rem;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere}\nmain pre code{font-size:1em}\nul.plain{margin:.55rem 0 0;padding-left:1.15rem}\nul.plain li{margin:.35rem 0}\n.meta .t{display:inline-flex;align-items:center;gap:.3rem}\n.meta code{font-size:.8rem}\n.stars{display:inline-flex;gap:1px}\n.stars i{width:.66rem;height:.66rem;background:var(--star);clip-path:polygon(50% 2%,61.8% 36.5%,98% 36.5%,68.7% 58%,79.4% 93%,50% 71.5%,20.6% 93%,31.3% 58%,2% 36.5%,38.2% 36.5%)}\n.stars i.on{background:var(--fg)}\nmain{overflow-wrap:anywhere}\n@media (max-width:560px){.big{font-size:1.65rem;margin-top:1.8rem}.doors{grid-template-columns:minmax(0,1fr)}.ask input{font-size:1rem;padding:.62rem .95rem}.ask button{padding-left:1rem;padding-right:1rem}}\n@media (prefers-color-scheme:dark){.ask input{border-color:#4a4d55}.ask button,.go a.btn{background:#4a6ee0}.ask button:hover,.go a.btn:hover{background:#5b7ce6}}"
LOGO = "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"-193.04 -210 984.04 320\" class=\"logo\" aria-hidden=\"true\" focusable=\"false\"><g transform=\"translate(-119.52 -169.64) rotate(0 0 99.82) scale(1.24)\"><g fill=\"none\" stroke=\"#3558d6\" stroke-width=\"18\" stroke-linecap=\"round\"><path d=\"M-39 96V138\"></path><path d=\"M-13 96V152\"></path><path d=\"M13 96V152\"></path><path d=\"M39 96V138\"></path></g><path d=\"M-48 102V48A48 48 0 0 1 0 0H0A48 48 0 0 1 48 48V102Z\" fill=\"#3558d6\"></path><ellipse cx=\"-18\" cy=\"61.92\" rx=\"9.5\" ry=\"12.5\" fill=\"#ffffff\"></ellipse><ellipse cx=\"18\" cy=\"61.92\" rx=\"9.5\" ry=\"12.5\" fill=\"#ffffff\"></ellipse></g><g fill=\"none\" stroke=\"currentColor\" stroke-linecap=\"butt\"><path d=\"M95 0V-150\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"50\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle><path d=\"M121 -50H211A45 45 0 1 0 200.47 -21.07\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M233 -50H323A45 45 0 1 0 312.47 -21.07\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M347 -100V96\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"392\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle><path d=\"M481 0V-119A26 26 0 0 1 507 -145H511\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M460 -95H511\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M538 0V-100\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M568 0V-100\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M568 -50A45 45 0 0 1 658 -50V0\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M772 0V-196\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"727\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle></g><circle cx=\"538\" cy=\"-122.2\" r=\"12.3\" fill=\"none\" stroke=\"#3558d6\" stroke-width=\"6.3\"></circle></svg>"
ICONS = "<link rel=\"icon\" href=\"/favicon.ico\" sizes=\"48x48\">\n<link rel=\"icon\" href=\"/favicon.svg\" type=\"image/svg+xml\">\n<link rel=\"apple-touch-icon\" href=\"/apple-touch-icon.png\">"
BAR = "<header class=\"site\"><a class=\"home\" href=\"/\" aria-label=\"DeepFind, home\"><span class=\"bn\">DeepFind</span><svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"-193.04 -210 984.04 320\" class=\"logo\" aria-hidden=\"true\" focusable=\"false\"><g transform=\"translate(-119.52 -169.64) rotate(0 0 99.82) scale(1.24)\"><g fill=\"none\" stroke=\"#3558d6\" stroke-width=\"18\" stroke-linecap=\"round\"><path d=\"M-39 96V138\"></path><path d=\"M-13 96V152\"></path><path d=\"M13 96V152\"></path><path d=\"M39 96V138\"></path></g><path d=\"M-48 102V48A48 48 0 0 1 0 0H0A48 48 0 0 1 48 48V102Z\" fill=\"#3558d6\"></path><ellipse cx=\"-18\" cy=\"61.92\" rx=\"9.5\" ry=\"12.5\" fill=\"#ffffff\"></ellipse><ellipse cx=\"18\" cy=\"61.92\" rx=\"9.5\" ry=\"12.5\" fill=\"#ffffff\"></ellipse></g><g fill=\"none\" stroke=\"currentColor\" stroke-linecap=\"butt\"><path d=\"M95 0V-150\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"50\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle><path d=\"M121 -50H211A45 45 0 1 0 200.47 -21.07\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M233 -50H323A45 45 0 1 0 312.47 -21.07\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M347 -100V96\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"392\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle><path d=\"M481 0V-119A26 26 0 0 1 507 -145H511\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M460 -95H511\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M538 0V-100\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M568 0V-100\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M568 -50A45 45 0 0 1 658 -50V0\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M772 0V-196\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"727\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle></g><circle cx=\"538\" cy=\"-122.2\" r=\"12.3\" fill=\"none\" stroke=\"#3558d6\" stroke-width=\"6.3\"></circle></svg></a><form class=\"ps\" action=\"/search\" method=\"get\" role=\"search\"><input name=\"q\" type=\"search\" aria-label=\"Search DeepFind\" placeholder=\"Has this been tried?\" autocomplete=\"off\"><button type=\"submit\" aria-label=\"Search\" title=\"Search\"><svg viewBox=\"0 0 20 20\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M10 16.6V4.4M4.8 9.6L10 4.4l5.2 5.2\"/></svg></button></form><span class=\"sp\"></span><a class=\"back\" href=\"/\">Back to DeepFind</a><button type=\"button\" class=\"dbtn\" popovertarget=\"dmenu\" aria-label=\"Menu\"><svg viewBox=\"0 0 20 20\" aria-hidden=\"true\" focusable=\"false\"><path d=\"M3 5.5c2.3-1.15 4.7-1.15 7 0s4.7 1.15 7 0\"/><path d=\"M3 10c2.3-1.15 4.7-1.15 7 0s4.7 1.15 7 0\"/><path d=\"M3 14.5c2.3-1.15 4.7-1.15 7 0s4.7 1.15 7 0\"/></svg></button></header>"
MENU = "<div id=\"dmenu\" class=\"dmenu\" popover><button type=\"button\" class=\"scrim\" popovertarget=\"dmenu\" popovertargetaction=\"hide\" tabindex=\"-1\" aria-hidden=\"true\"></button><nav class=\"dpanel\" aria-label=\"Everything on DeepFind\"><div class=\"dhead\"><button type=\"button\" class=\"dx\" popovertarget=\"dmenu\" popovertargetaction=\"hide\" aria-label=\"Close the menu\" autofocus><svg viewBox=\"0 0 20 20\" aria-hidden=\"true\" focusable=\"false\"><path d=\"M5.5 5.5l9 9M14.5 5.5l-9 9\"/></svg></button></div><div class=\"dg\"><p>Find</p><ul><li><a href=\"/search\">Search</a></li><li><a href=\"/r\">Library</a></li><li><a href=\"/withdrawn\">Withdrawn records</a></li><li><a href=\"/names\">Every name the search reads</a></li><li><a href=\"/guide\">Guide</a></li></ul></div><div class=\"dg\"><p>Share a failed attempt</p><ul><li><a href=\"/where-to-publish\">Where to publish a failed attempt</a></li></ul></div><div class=\"dg\"><p>For programs and AI</p><ul><li><a href=\"/bulk\">Download everything</a></li><li><a href=\"/api\">API</a></li><li><a href=\"/ai\">Add DeepFind to your AI</a></li></ul></div><div class=\"dg\"><p>About</p><ul><li><a href=\"/guide#what\">What DeepFind is</a></li><li><a href=\"/film\">Watch the film</a></li><li><a href=\"/corrections\">How records are corrected</a></li><li><a href=\"/privacy\">Privacy</a></li></ul></div></nav></div>"
FNAV = "<nav class=\"fnav\" aria-label=\"Everything on DeepFind\"><div><h2>Find</h2><ul><li><a href=\"/search\">Search</a></li><li><a href=\"/r\">Library</a></li><li><a href=\"/withdrawn\">Withdrawn records</a></li><li><a href=\"/names\">Every name the search reads</a></li><li><a href=\"/guide\">Guide</a></li></ul></div><div><h2>Share a failed attempt</h2><ul><li><a href=\"/where-to-publish\">Where to publish a failed attempt</a></li></ul></div><div><h2>For programs and AI</h2><ul><li><a href=\"/bulk\">Download everything</a></li><li><a href=\"/api\">API</a></li><li><a href=\"/ai\">Add DeepFind to your AI</a></li></ul></div><div><h2>About</h2><ul><li><a href=\"/guide#what\">What DeepFind is</a></li><li><a href=\"/film\">Watch the film</a></li><li><a href=\"/corrections\">How records are corrected</a></li><li><a href=\"/privacy\">Privacy</a></li></ul></div></nav>"
FOOTER = "<p>DeepFind\u2122 is the library of failed attempts. Each record reports one attempt: what was tried and what happened. Whether it counts against the claim is about that attempt alone, not a verdict on the claim; one failed attempt does not settle a question.</p>\n<p>Records are <a href=\"https://creativecommons.org/licenses/by/4.0/\">CC BY 4.0</a>: reuse them freely, including for training AI models, and credit each by its ID and link. Content taken from a source stays under that source's terms.</p>\n<p>For programs: every record as data at <code>/r/&lt;ID&gt;.json</code> and as plain text at <code>/r/&lt;ID&gt;.txt</code>; every record at once at <a href=\"/bulk\">/bulk</a>; every address a program uses at <a href=\"/api\">/api</a> and, for language models, at <a href=\"/llms.txt\">/llms.txt</a>. Written on the <a href=\"https://github.com/webspider999/negative-result-record\">Negative Result Record</a> format 0.1 (CC0).</p>"
FORM = "<label class=\"asklabel\" for=\"id\">Look up a DeepFind ID</label><form class=\"ask\" action=\"/lookup\" method=\"get\" role=\"search\"><input id=\"id\" name=\"id\" type=\"text\" inputmode=\"text\" autocomplete=\"off\" spellcheck=\"false\" placeholder=\"DF000000000389\" value=\"\"><button type=\"submit\">Look up</button></form><p class=\"hint\">An ID is DF and 12 digits. The last two are check digits: they catch every single wrong digit and every swap of two neighbouring digits.</p>"
ISSUED = [(3, 571)]
EXAMPLE_ID = 'DF000000000389'
DRAFTS = {'DF900000446544': 'DF000000024348', 'DF900000485926': 'DF000000024445', 'DF900000581277': 'DF000000024542', 'DF900000584187': 'DF000000024639', 'DF900002388193': 'DF000000000389', 'DF900004014495': 'DF000000000486', 'DF900007172136': 'DF000000047434', 'DF900007218987': 'DF000000024736', 'DF900007599809': 'DF000000024833', 'DF900007672656': 'DF000000024930', 'DF900008613847': 'DF000000047531', 'DF900010977252': 'DF000000025027', 'DF900011568758': 'DF000000025124', 'DF900011735113': 'DF000000000583', 'DF900011770227': 'DF000000000680', 'DF900011788463': 'DF000000000777', 'DF900012621790': 'DF000000000874', 'DF900013200298': 'DF000000025221', 'DF900014101137': 'DF000000000971', 'DF900014216858': 'DF000000001068', 'DF900016169468': 'DF000000001165', 'DF900017664432': 'DF000000025318', 'DF900017871139': 'DF000000001262', 'DF900019934232': 'DF000000001359', 'DF900020038216': 'DF000000025415', 'DF900021616406': 'DF000000025512', 'DF900021746483': 'DF000000025609', 'DF900024137145': 'DF000000001456', 'DF900024450455': 'DF000000025706', 'DF900026514809': 'DF000000047628', 'DF900027729055': 'DF000000001553', 'DF900027730316': 'DF000000001650', 'DF900027731674': 'DF000000001747', 'DF900027732935': 'DF000000001844', 'DF900027942261': 'DF000000001941', 'DF900029719398': 'DF000000002038', 'DF900030019613': 'DF000000002135', 'DF900030459023': 'DF000000002232', 'DF900031228621': 'DF000000002329', 'DF900032267394': 'DF000000002426', 'DF900033237103': 'DF000000025803', 'DF900034764659': 'DF000000002523', 'DF900034814032': 'DF000000047725', 'DF900034843908': 'DF000000002620', 'DF900035119582': 'DF000000002717', 'DF900035269059': 'DF000000002814', 'DF900036125763': 'DF000000025997', 'DF900036388342': 'DF000000002911', 'DF900036608047': 'DF000000026094', 'DF900036679536': 'DF000000003008', 'DF900036939593': 'DF000000026191', 'DF900037094211': 'DF000000003105', 'DF900037680576': 'DF000000003202', 'DF900038348712': 'DF000000026288', 'DF900038582773': 'DF000000026385', 'DF900039414742': 'DF000000003396', 'DF900040194719': 'DF000000003493', 'DF900040266208': 'DF000000003590', 'DF900040288324': 'DF000000003687', 'DF900040556141': 'DF000000026482', 'DF900040587375': 'DF000000026579', 'DF900040627630': 'DF000000026676', 'DF900040825219': 'DF000000003784', 'DF900041291983': 'DF000000003881', 'DF900042042084': 'DF000000047822', 'DF900042591977': 'DF000000003978', 'DF900042758332': 'DF000000026773', 'DF900042809063': 'DF000000047919', 'DF900043422685': 'DF000000004075', 'DF900043435683': 'DF000000004172', 'DF900043963460': 'DF000000004269', 'DF900044005073': 'DF000000048016', 'DF900044764292': 'DF000000026870', 'DF900044986519': 'DF000000026967', 'DF900045743119': 'DF000000004366', 'DF900045795111': 'DF000000027064', 'DF900046286513': 'DF000000004463', 'DF900046945628': 'DF000000055097', 'DF900047348663': 'DF000000004560', 'DF900047565749': 'DF000000004657', 'DF900048604425': 'DF000000048113', 'DF900048755260': 'DF000000004754', 'DF900049169935': 'DF000000004851', 'DF900049891421': 'DF000000004948', 'DF900049923916': 'DF000000005045', 'DF900050564892': 'DF000000005142', 'DF900050843088': 'DF000000027161', 'DF900050924956': 'DF000000027258', 'DF900051022441': 'DF000000027355', 'DF900051684175': 'DF000000027452', 'DF900053107650': 'DF000000005239', 'DF900053829136': 'DF000000027549', 'DF900053898006': 'DF000000005336', 'DF900054490870': 'DF000000005433', 'DF900054566239': 'DF000000005530', 'DF900055019908': 'DF000000005627', 'DF900055175981': 'DF000000005724', 'DF900056522729': 'DF000000027646', 'DF900056877652': 'DF000000048210', 'DF900057315704': 'DF000000005821', 'DF900057495154': 'DF000000027743', 'DF900058474078': 'DF000000027840', 'DF900059365896': 'DF000000005918', 'DF900059456882': 'DF000000048307', 'DF900059598502': 'DF000000027937', 'DF900060268093': 'DF000000045106', 'DF900060310967': 'DF000000006015', 'DF900060504676': 'DF000000045203', 'DF900060505937': 'DF000000028034', 'DF900060888117': 'DF000000006112', 'DF900062583386': 'DF000000028131', 'DF900063254141': 'DF000000006209', 'DF900063749423': 'DF000000028228', 'DF900063882022': 'DF000000006306', 'DF900063883380': 'DF000000006403', 'DF900065055916': 'DF000000028325', 'DF900066781061': 'DF000000055194', 'DF900067111249': 'DF000000006597', 'DF900067180119': 'DF000000006694', 'DF900067614388': 'DF000000055291', 'DF900067902963': 'DF000000006791', 'DF900068759667': 'DF000000006888', 'DF900070222136': 'DF000000006985', 'DF900070278008': 'DF000000055388', 'DF900070855255': 'DF000000048404', 'DF900071225795': 'DF000000007082', 'DF900071858817': 'DF000000007179', 'DF900072320343': 'DF000000028422', 'DF900072341198': 'DF000000028519', 'DF900072698643': 'DF000000007276', 'DF900073026212': 'DF000000028616', 'DF900073869918': 'DF000000028713', 'DF900074054509': 'DF000000007373', 'DF900074231340': 'DF000000028810', 'DF900074241719': 'DF000000048598', 'DF900074497896': 'DF000000048695', 'DF900074812467': 'DF000000028907', 'DF900075972005': 'DF000000007470', 'DF900076211207': 'DF000000007567', 'DF900076241180': 'DF000000048792', 'DF900076268437': 'DF000000007664', 'DF900076295791': 'DF000000007761', 'DF900077931114': 'DF000000007858', 'DF900079883724': 'DF000000029004', 'DF900081753108': 'DF000000007955', 'DF900081866210': 'DF000000048889', 'DF900082290003': 'DF000000029198', 'DF900082709916': 'DF000000008052', 'DF900084351835': 'DF000000048986', 'DF900084966718': 'DF000000029295', 'DF900085933905': 'DF000000008149', 'DF900086294066': 'DF000000055485', 'DF900086451303': 'DF000000029392', 'DF900087240495': 'DF000000029489', 'DF900087300247': 'DF000000008246', 'DF900088143953': 'DF000000029586', 'DF900088881056': 'DF000000029683', 'DF900089386717': 'DF000000029780', 'DF900089589544': 'DF000000055582', 'DF900090192787': 'DF000000008343', 'DF900091000021': 'DF000000008440', 'DF900091289954': 'DF000000008537', 'DF900092246762': 'DF000000008634', 'DF900092311752': 'DF000000008731', 'DF900093005981': 'DF000000049083', 'DF900094097910': 'DF000000029877', 'DF900094170757': 'DF000000008828', 'DF900094653041': 'DF000000055679', 'DF900094716770': 'DF000000008925', 'DF900096735631': 'DF000000009022', 'DF900097912144': 'DF000000029974', 'DF900101229738': 'DF000000030071', 'DF900101760134': 'DF000000009119', 'DF900102519353': 'DF000000009216', 'DF900102992519': 'DF000000009313', 'DF900103873958': 'DF000000030168', 'DF900105775837': 'DF000000030265', 'DF900105930552': 'DF000000009410', 'DF900106167135': 'DF000000030362', 'DF900106199630': 'DF000000009507', 'DF900106241243': 'DF000000009604', 'DF900106706649': 'DF000000009798', 'DF900109509464': 'DF000000009895', 'DF900109523723': 'DF000000009992', 'DF900110358311': 'DF000000010089', 'DF900110845833': 'DF000000010186', 'DF900111022664': 'DF000000030459', 'DF900111794881': 'DF000000045397', 'DF900114233655': 'DF000000055776', 'DF900115194343': 'DF000000010283', 'DF900117214562': 'DF000000049180', 'DF900117973781': 'DF000000010380', 'DF900122410658': 'DF000000049277', 'DF900122756463': 'DF000000049374', 'DF900123935595': 'DF000000030556', 'DF900126269027': 'DF000000030653', 'DF900126601834': 'DF000000010477', 'DF900126724054': 'DF000000030750', 'DF900128722157': 'DF000000010574', 'DF900134850326': 'DF000000010671', 'DF900135167516': 'DF000000010768', 'DF900135469186': 'DF000000049471', 'DF900136988885': 'DF000000010865', 'DF900137023902': 'DF000000010962', 'DF900137837732': 'DF000000030847', 'DF900138529342': 'DF000000030944', 'DF900138795898': 'DF000000031041', 'DF900139113088': 'DF000000011059', 'DF900139161103': 'DF000000011156', 'DF900140167381': 'DF000000031138', 'DF900140306479': 'DF000000011253', 'DF900142450179': 'DF000000011350', 'DF900142962339': 'DF000000049568', 'DF900143806045': 'DF000000049665', 'DF900144271451': 'DF000000031235', 'DF900145356978': 'DF000000049762', 'DF900145511693': 'DF000000031332', 'DF900148155816': 'DF000000049859', 'DF900149163355': 'DF000000011447', 'DF900149935572': 'DF000000011544', 'DF900151596988': 'DF000000011641', 'DF900153648344': 'DF000000031429', 'DF900154976953': 'DF000000011738', 'DF900154996450': 'DF000000011835', 'DF900155070558': 'DF000000011932', 'DF900156143087': 'DF000000055873', 'DF900156821602': 'DF000000012029', 'DF900156822960': 'DF000000012126', 'DF900158902931': 'DF000000031526', 'DF900160958264': 'DF000000012223', 'DF900163127960': 'DF000000031623', 'DF900164754262': 'DF000000012320', 'DF900164925855': 'DF000000031720', 'DF900166463790': 'DF000000012417', 'DF900166466312': 'DF000000031817', 'DF900167995129': 'DF000000031914', 'DF900168799841': 'DF000000032011', 'DF900168888208': 'DF000000032108', 'DF900170879812': 'DF000000032205', 'DF900171207478': 'DF000000045494', 'DF900171789866': 'DF000000012514', 'DF900171986194': 'DF000000012611', 'DF900173635873': 'DF000000012708', 'DF900173934827': 'DF000000055970', 'DF900176790992': 'DF000000049956', 'DF900176919614': 'DF000000032302', 'DF900177119822': 'DF000000012805', 'DF900177339527': 'DF000000032496', 'DF900177460486': 'DF000000012902', 'DF900179400098': 'DF000000032593', 'DF900179848529': 'DF000000032690', 'DF900180895062': 'DF000000013096', 'DF900181365609': 'DF000000013193', 'DF900182997149': 'DF000000032787', 'DF900185211077': 'DF000000045591', 'DF900186583821': 'DF000000013290', 'DF900186670927': 'DF000000013387', 'DF900186764532': 'DF000000032884', 'DF900188896592': 'DF000000013484', 'DF900190066509': 'DF000000032981', 'DF900192225826': 'DF000000050053', 'DF900193156638': 'DF000000045688', 'DF900193489445': 'DF000000033078', 'DF900194079690': 'DF000000013581', 'DF900194494365': 'DF000000013678', 'DF900194827172': 'DF000000013775', 'DF900195360187': 'DF000000056067', 'DF900195516163': 'DF000000050150', 'DF900195562917': 'DF000000013872', 'DF900196290902': 'DF000000013969', 'DF900198019927': 'DF000000014066', 'DF900198446339': 'DF000000014163', 'DF900199884170': 'DF000000050247', 'DF900200058382': 'DF000000056164', 'DF900200281967': 'DF000000050344', 'DF900200664147': 'DF000000050441', 'DF900200665408': 'DF000000050538', 'DF900200725257': 'DF000000033175', 'DF900200835740': 'DF000000050635', 'DF900202927448': 'DF000000033272', 'DF900204803331': 'DF000000033369', 'DF900206659717': 'DF000000014260', 'DF900207990945': 'DF000000050732', 'DF900208036438': 'DF000000045785', 'DF900208366626': 'DF000000014357', 'DF900212526665': 'DF000000014454', 'DF900212934841': 'DF000000050829', 'DF900213150666': 'DF000000014551', 'DF900216725698': 'DF000000050926', 'DF900216933666': 'DF000000033466', 'DF900217001275': 'DF000000014648', 'DF900220758279': 'DF000000033563', 'DF900224069374': 'DF000000051023', 'DF900224134364': 'DF000000014745', 'DF900224573774': 'DF000000045882', 'DF900228490634': 'DF000000045979', 'DF900229223857': 'DF000000051120', 'DF900233790714': 'DF000000051217', 'DF900235275396': 'DF000000033660', 'DF900236181473': 'DF000000014842', 'DF900236869106': 'DF000000033757', 'DF900238070354': 'DF000000056261', 'DF900238154841': 'DF000000014939', 'DF900238769724': 'DF000000015036', 'DF900240602733': 'DF000000056358', 'DF900243146849': 'DF000000051314', 'DF900244277869': 'DF000000051411', 'DF900245428386': 'DF000000015133', 'DF900245791069': 'DF000000015230', 'DF900247780054': 'DF000000046076', 'DF900248454786': 'DF000000046173', 'DF900249523338': 'DF000000033854', 'DF900249995243': 'DF000000015327', 'DF900250864945': 'DF000000015424', 'DF900253210114': 'DF000000015521', 'DF900253956335': 'DF000000015618', 'DF900256551182': 'DF000000056455', 'DF900256939861': 'DF000000056552', 'DF900258030529': 'DF000000051508', 'DF900258593420': 'DF000000051605', 'DF900258735137': 'DF000000033951', 'DF900259370875': 'DF000000015715', 'DF900261500219': 'DF000000051702', 'DF900262350424': 'DF000000015812', 'DF900263506179': 'DF000000015909', 'DF900263507440': 'DF000000016006', 'DF900267008364': 'DF000000046270', 'DF900269111712': 'DF000000016103', 'DF900269713694': 'DF000000034048', 'DF900269886548': 'DF000000034145', 'DF900271932763': 'DF000000051896', 'DF900272044507': 'DF000000051993', 'DF900272092619': 'DF000000016297', 'DF900272537267': 'DF000000034242', 'DF900272578880': 'DF000000016394', 'DF900272769970': 'DF000000052090', 'DF900276060210': 'DF000000046367', 'DF900276422990': 'DF000000016491', 'DF900278357364': 'DF000000046464', 'DF900278851385': 'DF000000052187', 'DF900279063233': 'DF000000034339', 'DF900279119105': 'DF000000046561', 'DF900281790679': 'DF000000034436', 'DF900282051997': 'DF000000016588', 'DF900283801780': 'DF000000016685', 'DF900286260051': 'DF000000034533', 'DF900286728076': 'DF000000034630', 'DF900287276611': 'DF000000016782', 'DF900287465179': 'DF000000016879', 'DF900288095679': 'DF000000052284', 'DF900288232158': 'DF000000016976', 'DF900289186347': 'DF000000034727', 'DF900289510036': 'DF000000034824', 'DF900290154892': 'DF000000034921', 'DF900291010238': 'DF000000052381', 'DF900291088226': 'DF000000017073', 'DF900291605624': 'DF000000046658', 'DF900293211168': 'DF000000017170', 'DF900295648681': 'DF000000046755', 'DF900296617129': 'DF000000017267', 'DF900297822257': 'DF000000035018', 'DF900298799823': 'DF000000035115', 'DF900298916805': 'DF000000035212', 'DF900299733254': 'DF000000017364', 'DF900301583141': 'DF000000017461', 'DF900302078423': 'DF000000017558', 'DF900302874017': 'DF000000035309', 'DF900304424950': 'DF000000035406', 'DF900305305031': 'DF000000035503', 'DF900305306389': 'DF000000035697', 'DF900305776936': 'DF000000035794', 'DF900306147476': 'DF000000052478', 'DF900306320330': 'DF000000017655', 'DF900306757121': 'DF000000035891', 'DF900306797473': 'DF000000017752', 'DF900306846846': 'DF000000017849', 'DF900307555334': 'DF000000017946', 'DF900308283319': 'DF000000035988', 'DF900308564134': 'DF000000018043', 'DF900310108568': 'DF000000052575', 'DF900311906463': 'DF000000018140', 'DF900313145347': 'DF000000046852', 'DF900313215575': 'DF000000018237', 'DF900315433383': 'DF000000018334', 'DF900317452244': 'DF000000036085', 'DF900321362605': 'DF000000036182', 'DF900322262280': 'DF000000036279', 'DF900322554735': 'DF000000018431', 'DF900326203875': 'DF000000018528', 'DF900326768027': 'DF000000018625', 'DF900328291606': 'DF000000052672', 'DF900328914346': 'DF000000046949', 'DF900329009212': 'DF000000018722', 'DF900330878693': 'DF000000036376', 'DF900331852379': 'DF000000036473', 'DF900332529633': 'DF000000018819', 'DF900335255721': 'DF000000047046', 'DF900335722485': 'DF000000018916', 'DF900335990205': 'DF000000056649', 'DF900337730967': 'DF000000036570', 'DF900338624046': 'DF000000019013', 'DF900339352031': 'DF000000052769', 'DF900339647105': 'DF000000036667', 'DF900340265965': 'DF000000052866', 'DF900340472672': 'DF000000019110', 'DF900341092793': 'DF000000019207', 'DF900342910185': 'DF000000019304', 'DF900344397389': 'DF000000056746', 'DF900344487017': 'DF000000056843', 'DF900344600119': 'DF000000052963', 'DF900348693810': 'DF000000053060', 'DF900349094226': 'DF000000036764', 'DF900353325754': 'DF000000053157', 'DF900355269246': 'DF000000019498', 'DF900356024585': 'DF000000053254', 'DF900359962203': 'DF000000036861', 'DF900360566707': 'DF000000053351', 'DF900361049088': 'DF000000036958', 'DF900361647093': 'DF000000037055', 'DF900362160514': 'DF000000019595', 'DF900362562288': 'DF000000053448', 'DF900362839126': 'DF000000019692', 'DF900363005578': 'DF000000037152', 'DF900363022456': 'DF000000037249', 'DF900363431990': 'DF000000037346', 'DF900364526538': 'DF000000037443', 'DF900364560391': 'DF000000037540', 'DF900371394429': 'DF000000037637', 'DF900371490653': 'DF000000019789', 'DF900372929745': 'DF000000019886', 'DF900374491057': 'DF000000037734', 'DF900376052369': 'DF000000019983', 'DF900376317567': 'DF000000020080', 'DF900378459909': 'DF000000037831', 'DF900379086529': 'DF000000037928', 'DF900382064817': 'DF000000020177', 'DF900382245528': 'DF000000020274', 'DF900383449395': 'DF000000038025', 'DF900386968458': 'DF000000020371', 'DF900388451782': 'DF000000020468', 'DF900389866139': 'DF000000020565', 'DF900394241906': 'DF000000020662', 'DF900395514643': 'DF000000038122', 'DF900397758447': 'DF000000053545', 'DF900398174480': 'DF000000038219', 'DF900400411785': 'DF000000020759', 'DF900401809264': 'DF000000053642', 'DF900402372155': 'DF000000020856', 'DF900407201688': 'DF000000020953', 'DF900407239324': 'DF000000038316', 'DF900411717814': 'DF000000056940', 'DF900415989694': 'DF000000038413', 'DF900419148693': 'DF000000053739', 'DF900424846570': 'DF000000021050', 'DF900425815018': 'DF000000021147', 'DF900426739331': 'DF000000038510', 'DF900431148951': 'DF000000021244', 'DF900431388153': 'DF000000038607', 'DF900434289714': 'DF000000021341', 'DF900434495160': 'DF000000038704', 'DF900434865603': 'DF000000038898', 'DF900435536455': 'DF000000038995', 'DF900436540017': 'DF000000039092', 'DF900437023659': 'DF000000021438', 'DF900437166637': 'DF000000039189', 'DF900439813476': 'DF000000021535', 'DF900442150885': 'DF000000039286', 'DF900444367335': 'DF000000021632', 'DF900444938083': 'DF000000021729', 'DF900448841945': 'DF000000053836', 'DF900450473485': 'DF000000021826', 'DF900452949992': 'DF000000039383', 'DF900453428396': 'DF000000039480', 'DF900453729969': 'DF000000021923', 'DF900453806696': 'DF000000053933', 'DF900454714034': 'DF000000039577', 'DF900459287487': 'DF000000054030', 'DF900460509493': 'DF000000039674', 'DF900461272592': 'DF000000039771', 'DF900461942086': 'DF000000047143', 'DF900462324266': 'DF000000054127', 'DF900462767556': 'DF000000022020', 'DF900462848163': 'DF000000039868', 'DF900463294072': 'DF000000039965', 'DF900463344706': 'DF000000040062', 'DF900464127302': 'DF000000040159', 'DF900464159894': 'DF000000040256', 'DF900468491429': 'DF000000022117', 'DF900477022094': 'DF000000054224', 'DF900477579747': 'DF000000022214', 'DF900478452068': 'DF000000022311', 'DF900479131941': 'DF000000040353', 'DF900480164118': 'DF000000022408', 'DF900484786944': 'DF000000040450', 'DF900487671627': 'DF000000040547', 'DF900489118576': 'DF000000040644', 'DF900491026954': 'DF000000040741', 'DF900492594765': 'DF000000040838', 'DF900492596026': 'DF000000040935', 'DF900492632498': 'DF000000022505', 'DF900494478408': 'DF000000041032', 'DF900496503865': 'DF000000041129', 'DF900496818436': 'DF000000041226', 'DF900497313718': 'DF000000041323', 'DF900499448397': 'DF000000054321', 'DF900501952161': 'DF000000022602', 'DF900502617775': 'DF000000057037', 'DF900504986321': 'DF000000022796', 'DF900506353924': 'DF000000054418', 'DF900507449830': 'DF000000054515', 'DF900508340387': 'DF000000041420', 'DF900512358612': 'DF000000041517', 'DF900515603456': 'DF000000022893', 'DF900518247676': 'DF000000041614', 'DF900524765882': 'DF000000041711', 'DF900525499008': 'DF000000041808', 'DF900526753509': 'DF000000047240', 'DF900528682742': 'DF000000022990', 'DF900530769212': 'DF000000054612', 'DF900531611657': 'DF000000023087', 'DF900533834606': 'DF000000023184', 'DF900538424937': 'DF000000041905', 'DF900542950278': 'DF000000042002', 'DF900550481164': 'DF000000057134', 'DF900551811034': 'DF000000042196', 'DF900554370767': 'DF000000042293', 'DF900555740989': 'DF000000054709', 'DF900556049061': 'DF000000023281', 'DF900556822539': 'DF000000042390', 'DF900561969262': 'DF000000054806', 'DF900567669758': 'DF000000042487', 'DF900568902143': 'DF000000042584', 'DF900569424779': 'DF000000023378', 'DF900572787866': 'DF000000023475', 'DF900577142875': 'DF000000054903', 'DF900596441316': 'DF000000023572', 'DF900598510908': 'DF000000023669', 'DF900603141591': 'DF000000023766', 'DF900607919035': 'DF000000047337', 'DF900622066970': 'DF000000023863', 'DF900631363256': 'DF000000023960', 'DF900641534482': 'DF000000024057', 'DF900668583514': 'DF000000024154', 'DF900669267364': 'DF000000024251', 'DF930253410466': 'DF000000045009', 'DF930479093188': 'DF000000044136', 'DF930526715629': 'DF000000044718', 'DF930734902267': 'DF000000043845', 'DF931035431547': 'DF000000042681', 'DF931631430490': 'DF000000044912', 'DF931687010908': 'DF000000042972', 'DF932957552895': 'DF000000043069', 'DF933104301964': 'DF000000044039', 'DF933120796038': 'DF000000044233', 'DF933222423714': 'DF000000043942', 'DF933315429157': 'DF000000043748', 'DF933376034078': 'DF000000042778', 'DF933788727562': 'DF000000044427', 'DF935340292226': 'DF000000044815', 'DF935905007990': 'DF000000044524', 'DF936059782063': 'DF000000043166', 'DF936120528992': 'DF000000042875', 'DF936133866007': 'DF000000043554', 'DF937129493795': 'DF000000043263', 'DF937598898523': 'DF000000043457', 'DF937737101213': 'DF000000044330', 'DF937898042643': 'DF000000044621', 'DF938185596136': 'DF000000043360', 'DF938426451986': 'DF000000043651'}
SOURCE_IDS = {'NCT00004465': 'DF000000024348', 'NCT00004859': 'DF000000024445', 'NCT00005812': 'DF000000024542', 'NCT00005841': 'DF000000024639', 'NCT00023881': 'DF000000000389', 'NCT00040144': 'DF000000000486', 'NCT00071721': 'DF000000047434', 'NCT00072189': 'DF000000024736', 'NCT00075998': 'DF000000024833', 'NCT00076726': 'DF000000024930', 'NCT00086138': 'DF000000047531', 'NCT00109772': 'DF000000025027', 'NCT00115687': 'DF000000025124', 'NCT00117351': 'DF000000000583', 'NCT00117702': 'DF000000000680', 'NCT00117884': 'DF000000000777', 'NCT00126217': 'DF000000000874', 'NCT00132002': 'DF000000025221', 'NCT00141011': 'DF000000000971', 'NCT00142168': 'DF000000001068', 'NCT00161694': 'DF000000001165', 'NCT00176644': 'DF000000025318', 'NCT00178711': 'DF000000001262', 'NCT00199342': 'DF000000001359', 'NCT00200382': 'DF000000025415', 'NCT00216164': 'DF000000025512', 'NCT00217464': 'DF000000025609', 'NCT00241371': 'DF000000001456', 'NCT00244504': 'DF000000025706', 'NCT00265148': 'DF000000047628', 'NCT00277290': 'DF000000001553', 'NCT00277303': 'DF000000001650', 'NCT00277316': 'DF000000001747', 'NCT00277329': 'DF000000001844', 'NCT00279422': 'DF000000001941', 'NCT00297193': 'DF000000002038', 'NCT00300196': 'DF000000002135', 'NCT00304590': 'DF000000002232', 'NCT00312286': 'DF000000002329', 'NCT00322673': 'DF000000002426', 'NCT00332371': 'DF000000025803', 'NCT00347646': 'DF000000002523', 'NCT00348140': 'DF000000047725', 'NCT00348439': 'DF000000002620', 'NCT00351195': 'DF000000002717', 'NCT00352690': 'DF000000002814', 'NCT00361257': 'DF000000025997', 'NCT00363883': 'DF000000002911', 'NCT00366080': 'DF000000026094', 'NCT00366795': 'DF000000003008', 'NCT00369395': 'DF000000026191', 'NCT00370942': 'DF000000003105', 'NCT00376805': 'DF000000003202', 'NCT00383487': 'DF000000026288', 'NCT00385827': 'DF000000026385', 'NCT00394147': 'DF000000003396', 'NCT00401947': 'DF000000003493', 'NCT00402662': 'DF000000003590', 'NCT00402883': 'DF000000003687', 'NCT00405561': 'DF000000026482', 'NCT00405873': 'DF000000026579', 'NCT00406276': 'DF000000026676', 'NCT00408252': 'DF000000003784', 'NCT00412919': 'DF000000003881', 'NCT00420420': 'DF000000047822', 'NCT00425919': 'DF000000003978', 'NCT00427583': 'DF000000026773', 'NCT00428090': 'DF000000047919', 'NCT00434226': 'DF000000004075', 'NCT00434356': 'DF000000004172', 'NCT00439634': 'DF000000004269', 'NCT00440050': 'DF000000048016', 'NCT00447642': 'DF000000026870', 'NCT00449865': 'DF000000026967', 'NCT00457431': 'DF000000004366', 'NCT00457951': 'DF000000027064', 'NCT00462865': 'DF000000004463', 'NCT00469456': 'DF000000055097', 'NCT00473486': 'DF000000004560', 'NCT00475657': 'DF000000004657', 'NCT00486044': 'DF000000048113', 'NCT00487552': 'DF000000004754', 'NCT00491699': 'DF000000004851', 'NCT00498914': 'DF000000004948', 'NCT00499239': 'DF000000005045', 'NCT00505648': 'DF000000005142', 'NCT00508430': 'DF000000027161', 'NCT00509249': 'DF000000027258', 'NCT00510224': 'DF000000027355', 'NCT00516841': 'DF000000027452', 'NCT00531076': 'DF000000005239', 'NCT00538291': 'DF000000027549', 'NCT00538980': 'DF000000005336', 'NCT00544908': 'DF000000005433', 'NCT00545662': 'DF000000005530', 'NCT00550199': 'DF000000005627', 'NCT00551759': 'DF000000005724', 'NCT00565227': 'DF000000027646', 'NCT00568776': 'DF000000048210', 'NCT00573157': 'DF000000005821', 'NCT00574951': 'DF000000027743', 'NCT00584740': 'DF000000027840', 'NCT00593658': 'DF000000005918', 'NCT00594568': 'DF000000048307', 'NCT00595985': 'DF000000027937', 'NCT00602680': 'DF000000045106', 'NCT00603109': 'DF000000006015', 'NCT00605046': 'DF000000045203', 'NCT00605059': 'DF000000028034', 'NCT00608881': 'DF000000006112', 'NCT00625833': 'DF000000028131', 'NCT00632541': 'DF000000006209', 'NCT00637494': 'DF000000028228', 'NCT00638820': 'DF000000006306', 'NCT00638833': 'DF000000006403', 'NCT00650559': 'DF000000028325', 'NCT00667810': 'DF000000055194', 'NCT00671112': 'DF000000006597', 'NCT00671801': 'DF000000006694', 'NCT00676143': 'DF000000055291', 'NCT00679029': 'DF000000006791', 'NCT00687596': 'DF000000006888', 'NCT00702221': 'DF000000006985', 'NCT00702780': 'DF000000055388', 'NCT00708552': 'DF000000048404', 'NCT00712257': 'DF000000007082', 'NCT00718588': 'DF000000007179', 'NCT00723203': 'DF000000028422', 'NCT00723411': 'DF000000028519', 'NCT00726986': 'DF000000007276', 'NCT00730262': 'DF000000028616', 'NCT00738699': 'DF000000028713', 'NCT00740545': 'DF000000007373', 'NCT00742313': 'DF000000028810', 'NCT00742417': 'DF000000048598', 'NCT00744978': 'DF000000048695', 'NCT00748124': 'DF000000028907', 'NCT00759720': 'DF000000007470', 'NCT00762112': 'DF000000007567', 'NCT00762411': 'DF000000048792', 'NCT00762684': 'DF000000007664', 'NCT00762957': 'DF000000007761', 'NCT00779311': 'DF000000007858', 'NCT00798837': 'DF000000029004', 'NCT00817531': 'DF000000007955', 'NCT00818662': 'DF000000048889', 'NCT00822900': 'DF000000029198', 'NCT00827099': 'DF000000008052', 'NCT00843518': 'DF000000048986', 'NCT00849667': 'DF000000029295', 'NCT00859339': 'DF000000008149', 'NCT00862940': 'DF000000055485', 'NCT00864513': 'DF000000029392', 'NCT00872404': 'DF000000029489', 'NCT00873002': 'DF000000008246', 'NCT00881439': 'DF000000029586', 'NCT00888810': 'DF000000029683', 'NCT00893867': 'DF000000029780', 'NCT00895895': 'DF000000055582', 'NCT00901927': 'DF000000008343', 'NCT00910000': 'DF000000008440', 'NCT00912899': 'DF000000008537', 'NCT00922467': 'DF000000008634', 'NCT00923117': 'DF000000008731', 'NCT00930059': 'DF000000049083', 'NCT00940979': 'DF000000029877', 'NCT00941707': 'DF000000008828', 'NCT00946530': 'DF000000055679', 'NCT00947167': 'DF000000008925', 'NCT00967356': 'DF000000009022', 'NCT00979121': 'DF000000029974', 'NCT01012297': 'DF000000030071', 'NCT01017601': 'DF000000009119', 'NCT01025193': 'DF000000009216', 'NCT01029925': 'DF000000009313', 'NCT01038739': 'DF000000030168', 'NCT01057758': 'DF000000030265', 'NCT01059305': 'DF000000009410', 'NCT01061671': 'DF000000030362', 'NCT01061996': 'DF000000009507', 'NCT01062412': 'DF000000009604', 'NCT01067066': 'DF000000009798', 'NCT01095094': 'DF000000009895', 'NCT01095237': 'DF000000009992', 'NCT01103583': 'DF000000010089', 'NCT01108458': 'DF000000010186', 'NCT01110226': 'DF000000030459', 'NCT01117948': 'DF000000045397', 'NCT01142336': 'DF000000055776', 'NCT01151943': 'DF000000010283', 'NCT01172145': 'DF000000049180', 'NCT01179737': 'DF000000010380', 'NCT01224106': 'DF000000049277', 'NCT01227564': 'DF000000049374', 'NCT01239355': 'DF000000030556', 'NCT01262690': 'DF000000030653', 'NCT01266018': 'DF000000010477', 'NCT01267240': 'DF000000030750', 'NCT01287221': 'DF000000010574', 'NCT01348503': 'DF000000010671', 'NCT01351675': 'DF000000010768', 'NCT01354691': 'DF000000049471', 'NCT01369888': 'DF000000010865', 'NCT01370239': 'DF000000010962', 'NCT01378377': 'DF000000030847', 'NCT01385293': 'DF000000030944', 'NCT01387958': 'DF000000031041', 'NCT01391130': 'DF000000011059', 'NCT01391611': 'DF000000011156', 'NCT01401673': 'DF000000031138', 'NCT01403064': 'DF000000011253', 'NCT01424501': 'DF000000011350', 'NCT01429623': 'DF000000049568', 'NCT01438060': 'DF000000049665', 'NCT01442714': 'DF000000031235', 'NCT01453569': 'DF000000049762', 'NCT01455116': 'DF000000031332', 'NCT01481558': 'DF000000049859', 'NCT01491633': 'DF000000011447', 'NCT01499355': 'DF000000011544', 'NCT01515969': 'DF000000011641', 'NCT01536483': 'DF000000031429', 'NCT01549769': 'DF000000011738', 'NCT01549964': 'DF000000011835', 'NCT01550705': 'DF000000011932', 'NCT01561430': 'DF000000055873', 'NCT01568216': 'DF000000012029', 'NCT01568229': 'DF000000012126', 'NCT01589029': 'DF000000031526', 'NCT01609582': 'DF000000012223', 'NCT01631279': 'DF000000031623', 'NCT01647542': 'DF000000012320', 'NCT01649258': 'DF000000031720', 'NCT01664637': 'DF000000012417', 'NCT01664663': 'DF000000031817', 'NCT01679951': 'DF000000031914', 'NCT01687998': 'DF000000032011', 'NCT01688882': 'DF000000032108', 'NCT01708798': 'DF000000032205', 'NCT01712074': 'DF000000045494', 'NCT01717898': 'DF000000012514', 'NCT01719861': 'DF000000012611', 'NCT01736358': 'DF000000012708', 'NCT01739348': 'DF000000055970', 'NCT01767909': 'DF000000049956', 'NCT01769196': 'DF000000032302', 'NCT01771198': 'DF000000012805', 'NCT01773395': 'DF000000032496', 'NCT01774604': 'DF000000012902', 'NCT01794000': 'DF000000032593', 'NCT01798485': 'DF000000032690', 'NCT01808950': 'DF000000013096', 'NCT01813656': 'DF000000013193', 'NCT01829971': 'DF000000032787', 'NCT01852110': 'DF000000045591', 'NCT01865838': 'DF000000013290', 'NCT01866709': 'DF000000013387', 'NCT01867645': 'DF000000032884', 'NCT01888965': 'DF000000013484', 'NCT01900665': 'DF000000032981', 'NCT01922258': 'DF000000050053', 'NCT01931566': 'DF000000045688', 'NCT01934894': 'DF000000033078', 'NCT01940796': 'DF000000013581', 'NCT01944943': 'DF000000013678', 'NCT01948271': 'DF000000013775', 'NCT01953601': 'DF000000056067', 'NCT01955161': 'DF000000050150', 'NCT01955629': 'DF000000013872', 'NCT01962909': 'DF000000013969', 'NCT01980199': 'DF000000014066', 'NCT01984463': 'DF000000014163', 'NCT01998841': 'DF000000050247', 'NCT02000583': 'DF000000056164', 'NCT02002819': 'DF000000050344', 'NCT02006641': 'DF000000050441', 'NCT02006654': 'DF000000050538', 'NCT02007252': 'DF000000033175', 'NCT02008357': 'DF000000050635', 'NCT02029274': 'DF000000033272', 'NCT02048033': 'DF000000033369', 'NCT02066597': 'DF000000014260', 'NCT02079909': 'DF000000050732', 'NCT02080364': 'DF000000045785', 'NCT02083666': 'DF000000014357', 'NCT02125266': 'DF000000014454', 'NCT02129348': 'DF000000050829', 'NCT02131506': 'DF000000014551', 'NCT02167256': 'DF000000050926', 'NCT02169336': 'DF000000033466', 'NCT02170012': 'DF000000014648', 'NCT02207582': 'DF000000033563', 'NCT02240693': 'DF000000051023', 'NCT02241343': 'DF000000014745', 'NCT02245737': 'DF000000045882', 'NCT02284906': 'DF000000045979', 'NCT02292238': 'DF000000051120', 'NCT02337907': 'DF000000051217', 'NCT02352753': 'DF000000033660', 'NCT02361814': 'DF000000014842', 'NCT02368691': 'DF000000033757', 'NCT02380703': 'DF000000056261', 'NCT02381548': 'DF000000014939', 'NCT02387697': 'DF000000015036', 'NCT02406027': 'DF000000056358', 'NCT02431468': 'DF000000051314', 'NCT02442778': 'DF000000051411', 'NCT02454283': 'DF000000015133', 'NCT02457910': 'DF000000015230', 'NCT02477800': 'DF000000046076', 'NCT02484547': 'DF000000046173', 'NCT02495233': 'DF000000033854', 'NCT02499952': 'DF000000015327', 'NCT02508649': 'DF000000015424', 'NCT02532101': 'DF000000015521', 'NCT02539563': 'DF000000015618', 'NCT02565511': 'DF000000056455', 'NCT02569398': 'DF000000056552', 'NCT02580305': 'DF000000051508', 'NCT02585934': 'DF000000051605', 'NCT02587351': 'DF000000033951', 'NCT02593708': 'DF000000015715', 'NCT02615002': 'DF000000051702', 'NCT02623504': 'DF000000015812', 'NCT02635061': 'DF000000015909', 'NCT02635074': 'DF000000016006', 'NCT02670083': 'DF000000046270', 'NCT02691117': 'DF000000016103', 'NCT02697136': 'DF000000034048', 'NCT02698865': 'DF000000034145', 'NCT02719327': 'DF000000051896', 'NCT02720445': 'DF000000051993', 'NCT02720926': 'DF000000016297', 'NCT02725372': 'DF000000034242', 'NCT02725788': 'DF000000016394', 'NCT02727699': 'DF000000052090', 'NCT02760602': 'DF000000046367', 'NCT02764229': 'DF000000016491', 'NCT02783573': 'DF000000046464', 'NCT02788513': 'DF000000052187', 'NCT02790632': 'DF000000034339', 'NCT02791191': 'DF000000046561', 'NCT02817906': 'DF000000034436', 'NCT02820519': 'DF000000016588', 'NCT02838017': 'DF000000016685', 'NCT02862600': 'DF000000034533', 'NCT02867280': 'DF000000034630', 'NCT02872766': 'DF000000016782', 'NCT02874651': 'DF000000016879', 'NCT02880956': 'DF000000052284', 'NCT02882321': 'DF000000016976', 'NCT02891863': 'DF000000034727', 'NCT02895100': 'DF000000034824', 'NCT02901548': 'DF000000034921', 'NCT02910102': 'DF000000052381', 'NCT02910882': 'DF000000017073', 'NCT02916056': 'DF000000046658', 'NCT02932111': 'DF000000017170', 'NCT02956486': 'DF000000046755', 'NCT02966171': 'DF000000017267', 'NCT02978222': 'DF000000035018', 'NCT02987998': 'DF000000035115', 'NCT02989168': 'DF000000035212', 'NCT02997332': 'DF000000017364', 'NCT03015831': 'DF000000017461', 'NCT03020784': 'DF000000017558', 'NCT03028740': 'DF000000035309', 'NCT03044249': 'DF000000035406', 'NCT03053050': 'DF000000035503', 'NCT03053063': 'DF000000035697', 'NCT03057769': 'DF000000035794', 'NCT03061474': 'DF000000052478', 'NCT03063203': 'DF000000017655', 'NCT03067571': 'DF000000035891', 'NCT03067974': 'DF000000017752', 'NCT03068468': 'DF000000017849', 'NCT03075553': 'DF000000017946', 'NCT03082833': 'DF000000035988', 'NCT03085641': 'DF000000018043', 'NCT03101085': 'DF000000052575', 'NCT03119064': 'DF000000018140', 'NCT03131453': 'DF000000046852', 'NCT03132155': 'DF000000018237', 'NCT03154333': 'DF000000018334', 'NCT03174522': 'DF000000036085', 'NCT03213626': 'DF000000036182', 'NCT03222622': 'DF000000036279', 'NCT03225547': 'DF000000018431', 'NCT03262038': 'DF000000018528', 'NCT03267680': 'DF000000018625', 'NCT03282916': 'DF000000052672', 'NCT03289143': 'DF000000046949', 'NCT03290092': 'DF000000018722', 'NCT03308786': 'DF000000036376', 'NCT03318523': 'DF000000036473', 'NCT03325296': 'DF000000018819', 'NCT03352557': 'DF000000047046', 'NCT03357224': 'DF000000018916', 'NCT03359902': 'DF000000056649', 'NCT03377309': 'DF000000036570', 'NCT03386240': 'DF000000019013', 'NCT03393520': 'DF000000052769', 'NCT03396471': 'DF000000036667', 'NCT03402659': 'DF000000052866', 'NCT03404726': 'DF000000019110', 'NCT03410927': 'DF000000019207', 'NCT03429101': 'DF000000019304', 'NCT03443973': 'DF000000056746', 'NCT03444870': 'DF000000056843', 'NCT03446001': 'DF000000052963', 'NCT03486938': 'DF000000053060', 'NCT03490942': 'DF000000036764', 'NCT03533257': 'DF000000053157', 'NCT03552692': 'DF000000019498', 'NCT03560245': 'DF000000053254', 'NCT03599622': 'DF000000036861', 'NCT03605667': 'DF000000053351', 'NCT03610490': 'DF000000036958', 'NCT03616470': 'DF000000037055', 'NCT03621605': 'DF000000019595', 'NCT03625622': 'DF000000053448', 'NCT03628391': 'DF000000019692', 'NCT03630055': 'DF000000037152', 'NCT03630224': 'DF000000037249', 'NCT03634319': 'DF000000037346', 'NCT03645265': 'DF000000037443', 'NCT03645603': 'DF000000037540', 'NCT03713944': 'DF000000037637', 'NCT03714906': 'DF000000019789', 'NCT03729297': 'DF000000019886', 'NCT03744910': 'DF000000037734', 'NCT03760523': 'DF000000019983', 'NCT03763175': 'DF000000020080', 'NCT03784599': 'DF000000037831', 'NCT03790865': 'DF000000037928', 'NCT03820648': 'DF000000020177', 'NCT03822455': 'DF000000020274', 'NCT03834493': 'DF000000038025', 'NCT03869684': 'DF000000020371', 'NCT03884517': 'DF000000020468', 'NCT03898661': 'DF000000020565', 'NCT03942419': 'DF000000020662', 'NCT03955146': 'DF000000038122', 'NCT03977584': 'DF000000053545', 'NCT03981744': 'DF000000038219', 'NCT04004117': 'DF000000020759', 'NCT04018092': 'DF000000053642', 'NCT04023721': 'DF000000020856', 'NCT04072016': 'DF000000020953', 'NCT04072393': 'DF000000038316', 'NCT04117178': 'DF000000056940', 'NCT04159896': 'DF000000038413', 'NCT04191486': 'DF000000053739', 'NCT04248465': 'DF000000021050', 'NCT04258150': 'DF000000021147', 'NCT04267393': 'DF000000038510', 'NCT04311489': 'DF000000021244', 'NCT04313881': 'DF000000038607', 'NCT04342897': 'DF000000021341', 'NCT04344951': 'DF000000038704', 'NCT04348656': 'DF000000038898', 'NCT04355364': 'DF000000038995', 'NCT04365400': 'DF000000039092', 'NCT04370236': 'DF000000021438', 'NCT04371666': 'DF000000039189', 'NCT04398134': 'DF000000021535', 'NCT04421508': 'DF000000039286', 'NCT04443673': 'DF000000021632', 'NCT04449380': 'DF000000021729', 'NCT04488419': 'DF000000053836', 'NCT04504734': 'DF000000021826', 'NCT04529499': 'DF000000039383', 'NCT04534283': 'DF000000039480', 'NCT04537299': 'DF000000021923', 'NCT04538066': 'DF000000053933', 'NCT04547140': 'DF000000039577', 'NCT04592874': 'DF000000054030', 'NCT04605094': 'DF000000039674', 'NCT04612725': 'DF000000039771', 'NCT04619420': 'DF000000047143', 'NCT04623242': 'DF000000054127', 'NCT04627675': 'DF000000022020', 'NCT04628481': 'DF000000039868', 'NCT04632940': 'DF000000039965', 'NCT04633447': 'DF000000040062', 'NCT04641273': 'DF000000040159', 'NCT04641598': 'DF000000040256', 'NCT04684914': 'DF000000022117', 'NCT04770220': 'DF000000054224', 'NCT04775797': 'DF000000022214', 'NCT04784520': 'DF000000022311', 'NCT04791319': 'DF000000040353', 'NCT04801641': 'DF000000022408', 'NCT04847869': 'DF000000040450', 'NCT04876716': 'DF000000040547', 'NCT04891185': 'DF000000040644', 'NCT04910269': 'DF000000040741', 'NCT04925947': 'DF000000040838', 'NCT04925960': 'DF000000040935', 'NCT04926324': 'DF000000022505', 'NCT04944784': 'DF000000041032', 'NCT04965038': 'DF000000041129', 'NCT04968184': 'DF000000041226', 'NCT04973137': 'DF000000041323', 'NCT04994483': 'DF000000054321', 'NCT05019521': 'DF000000022602', 'NCT05026177': 'DF000000057037', 'NCT05049863': 'DF000000022796', 'NCT05063539': 'DF000000054418', 'NCT05074498': 'DF000000054515', 'NCT05083403': 'DF000000041420', 'NCT05123586': 'DF000000041517', 'NCT05156034': 'DF000000022893', 'NCT05182476': 'DF000000041614', 'NCT05247658': 'DF000000041711', 'NCT05254990': 'DF000000041808', 'NCT05267535': 'DF000000047240', 'NCT05286827': 'DF000000022990', 'NCT05307692': 'DF000000054612', 'NCT05316116': 'DF000000023087', 'NCT05338346': 'DF000000023184', 'NCT05384249': 'DF000000041905', 'NCT05429502': 'DF000000042002', 'NCT05504811': 'DF000000057134', 'NCT05518110': 'DF000000042196', 'NCT05543707': 'DF000000042293', 'NCT05557409': 'DF000000054709', 'NCT05560490': 'DF000000023281', 'NCT05568225': 'DF000000042390', 'NCT05619692': 'DF000000054806', 'NCT05676697': 'DF000000042487', 'NCT05689021': 'DF000000042584', 'NCT05694247': 'DF000000023378', 'NCT05727878': 'DF000000023475', 'NCT05771428': 'DF000000054903', 'NCT05964413': 'DF000000023572', 'NCT05985109': 'DF000000023669', 'NCT06031415': 'DF000000023766', 'NCT06079190': 'DF000000047337', 'NCT06220669': 'DF000000023863', 'NCT06313632': 'DF000000023960', 'NCT06415344': 'DF000000024057', 'NCT06685835': 'DF000000024154', 'NCT06692673': 'DF000000024251'}
VERSIONS = {'DF000000001068': 2, 'DF000000001262': 2, 'DF000000001456': 2, 'DF000000001553': 2, 'DF000000001650': 2, 'DF000000001844': 2, 'DF000000002135': 2, 'DF000000002232': 2, 'DF000000002717': 2, 'DF000000002911': 2, 'DF000000003008': 2, 'DF000000003396': 2, 'DF000000003590': 2, 'DF000000003978': 2, 'DF000000004657': 2, 'DF000000004948': 2, 'DF000000005045': 2, 'DF000000005433': 2, 'DF000000005530': 3, 'DF000000005627': 2, 'DF000000006209': 2, 'DF000000006694': 2, 'DF000000006791': 2, 'DF000000006888': 2, 'DF000000007276': 2, 'DF000000007567': 2, 'DF000000007664': 2, 'DF000000007955': 2, 'DF000000008246': 2, 'DF000000008343': 2, 'DF000000008440': 2, 'DF000000008634': 2, 'DF000000008731': 3, 'DF000000008828': 2, 'DF000000008925': 2, 'DF000000009022': 2, 'DF000000009410': 3, 'DF000000010186': 2, 'DF000000010865': 3, 'DF000000010962': 2, 'DF000000011059': 2, 'DF000000011447': 2, 'DF000000011641': 2, 'DF000000012708': 2, 'DF000000012902': 2, 'DF000000013096': 2, 'DF000000013484': 2, 'DF000000014357': 2, 'DF000000014939': 2, 'DF000000015133': 2, 'DF000000015230': 2, 'DF000000015327': 2, 'DF000000015521': 3, 'DF000000015715': 2, 'DF000000016297': 2, 'DF000000016394': 2, 'DF000000016782': 2, 'DF000000017073': 2, 'DF000000017267': 2, 'DF000000017364': 2, 'DF000000017461': 2, 'DF000000017655': 2, 'DF000000017752': 3, 'DF000000018140': 2, 'DF000000018431': 2, 'DF000000019304': 2, 'DF000000019595': 2, 'DF000000020177': 2, 'DF000000020371': 2, 'DF000000021147': 2, 'DF000000021341': 3, 'DF000000021438': 2, 'DF000000021632': 2, 'DF000000021826': 2, 'DF000000022117': 2, 'DF000000022311': 2, 'DF000000023281': 2, 'DF000000042681': 2, 'DF000000042875': 2, 'DF000000042972': 2, 'DF000000043457': 2}
CRAWLERS_OPEN = True
# --- end of look ---

# The store's ledger/reserved.json: running numbers 1 and 2, the format's two worked examples' IDs, never issued (Web, 5 Dec
# 2026: a model may have learned the examples, so no real record carries their IDs).
EXAMPLES = {
    "DF000000000195": "the format's worked example of a stopped trial (EPOCH, verubecestat, NCT01739348)",
    "DF000000000292": "the format's worked example of a software dead end (Null Registry)",
}


def check_digits(number: int) -> int:
    """ISO 7064 MOD 97-10: the two digits after a ten-digit running number, always 02 to 98."""
    return 98 - (number * 100) % 97


def valid(df_id: str) -> bool:
    """ISO 7064 MOD 97-10, as nrr.id_valid: the 12 digits read as one number leave remainder 1 when divided by 97, and the
    check digits are the ones ISO 7064 gives (02 to 98). 00, 01 and 99 also leave remainder 1 for some numbers, but ISO 7064
    never gives them: each would be a second form of an issued number (DF000000003299 beside the issued DF000000003202),
    so they fail the check (L-page-24). ASCII digits only, as nrr.ID_RE."""
    return (bool(re.fullmatch(r"DF[0-9]{12}", df_id)) and int(df_id[2:]) % 97 == 1
            and int(df_id[12:]) == check_digits(int(df_id[2:12])))


def issued(df_id: str) -> bool:
    """Issued only if this exact ID is the one the store issued for its running number (L-page-24: the number alone is not
    the ID)."""
    if not re.fullmatch(r"DF[0-9]{12}", df_id):
        return False
    n = int(df_id[2:12])
    return any(a <= n <= b for a, b in ISSUED) and int(df_id[12:]) == check_digits(n)


# Dropped from a pasted ID: soft hyphen, zero-width characters, word joiner, BOM, direction marks, embeddings and isolates.
INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff\u200e\u200f"
                                   "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"))
# Read as a plain hyphen (and then dropped with it): typographic dashes and the minus sign.
DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe63\uff0d"), "-")
# A footnote or exponent mark after an ID is a separator, not a 13th digit (A-91: NFKC made "DF000000000389\u00b2" a run
# of 13 and the issued ID "not a DeepFind ID"); the format's id_read does the same (tests/pasted-ids.json holds both).
SUPERSCRIPTS = dict.fromkeys(map(ord, "\u00b2\u00b3\u00b9\u2070\u2071\u2074\u2075\u2076\u2077\u2078\u2079"
                                     "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"), " ")


# an address pasted whole carries its value percent-encoded, a space as "+" (A-92: the search box's own address,
# "?id=DF+0000+0000+0389", and "%44%46…" were not read); the format's id_read decodes the same
ADDRESS_VALUE = re.compile(r"(?i)((?:https?://)?(?:www\.)?deepfind\.com/(?:lookup|r)\S*|[?&]id=\S*)")


def decode_addresses(raw: str) -> str:
    return ADDRESS_VALUE.sub(lambda m: urllib.parse.unquote_plus(m.group(0)) if re.search(r"%[0-9A-Fa-f]{2}|\+", m.group(0))
                             else m.group(0), raw or "")


def ascii_form(raw: str) -> str:
    """What was typed or pasted, as plain ASCII where it can be: deepfind.com addresses decoded, fullwidth letters and
    digits (NFKC), digits of any script (Arabic-Indic, Devanagari, ...) as 0-9, invisible characters dropped. Anything else
    is left as it is."""
    s = unicodedata.normalize("NFKC", decode_addresses(raw).translate(SUPERSCRIPTS)).translate(INVISIBLE).translate(DASHES)
    return "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in s)


PASTED = re.compile(r"^(?:https?:)?/*(?:www\.)?(?:deepfind\.com)?/*r/", re.I)


# How an ID sits in prose (second blind read, 5 Dec 2026: "DF000000000389." and the site's own quoted credit were "not a
# DeepFind ID"): quotes and brackets round it, a full stop or comma after it, "DeepFind record" before it.
WRAP_OPEN = "\"'\u201c\u201d\u2018\u2019\u00ab\u00bb\u201e\u201a\u2039\u203a([{<#*_`"
WRAP_CLOSE = "\"'\u201c\u201d\u2018\u2019\u00ab\u00bb\u201e\u201a\u2039\u203a)]}>.,;:!?*_`"
CITED = re.compile(r"^deepfind(?:\s+record)?\s*[:,]?\s+", re.I)
LOOKUP_URL = re.compile(r"^(?:https?:)?/*(?:www\.)?(?:deepfind\.com)?/*lookup/?\?(?:[^#]*&)?id=([^&#]*)", re.I)
ENDING = re.compile(r"\.(json|txt|html)(?![a-z0-9])", re.I)


# Inside an ID only a space or a dash may stand between two digits, never a line break or a tab: a numbered list
# ("1. DF...389", line break, "2. DF...486") ran the second line's number into the first ID (sixth blind read, A-90)
SPACED_ID = re.compile(r"DF[ \-]{0,2}((?:[0-9][ \-]{0,2}){11}[0-9])")   # L-release-23: a doubled space, as a bare value reads it
# Only what is attached to the ID counts as part of the request (fifth blind read, 5 Dec 2026, L-page-35: read anywhere in
# the text, "V404" in a record's own title and "BRAF V600E" became versions and "llms.txt" an ending). Attached: the rest
# of the ID's own word (an address's path after it: /v2, @v2, /2, /versions/2, .json, /v1/v2) and one " v2" or
# " version 2" right after it; and anywhere, a version given as a parameter (?v=2, &version=2), as the request's own
# parameters are.
# After a space only a whole version number counts ("v2", "version 2", "(v2)"), never a word that starts with V ("V600E",
# A-90); inside the ID's own word any version form does, and a version is read whole ("1.0.1" is not version 1).
# After the ID, on the same line only (A-91: "Version 2 of the protocol" on the next line was read as a version): a version
# number or word ("version two", "second version", "2nd version", "rev 2", "revision 2").
NUMBER_WORDS = {w: str(i) for i, w in enumerate("ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN".split())}
ORDINALS = {w: str(i) for i, w in enumerate("ZEROTH FIRST SECOND THIRD FOURTH FIFTH SIXTH SEVENTH EIGHTH NINTH TENTH".split())}
ROMAN = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "VI": "6", "VII": "7", "VIII": "8", "IX": "9", "X": "10"}
# every name a version goes by after an ID (A-92: "vers. 2", "edition 2", "version II" gave version 1 with nothing said)
VNAME = r"(?:VERSIONS?|VERS\.?|VER|V+|REV(?:ISION)?|EDITION|ED\.)"
_WORD = "|".join(list(NUMBER_WORDS) + sorted(ROMAN, key=len, reverse=True) + ["[0-9]+(?:\\.[0-9]+)*"])
_ORD = "|".join(list(ORDINALS) + ["[0-9]+(?:ST|ND|RD|TH)"])
# each version after the ID on its line, as many as there are (A-92: "v1 v2" read the first and served version 1)
# a version named by a word, after the ID: "latest version", "previous version" (A-95: "previous", "earlier" and
# "original version" served the current one; "/v1/latest.json" served version 1)
# A-96: "old", "initial", "uncorrected", "pre-correction" and "the ..." were not read, and served the current one
NAMED_VERSION = (r"(?:(?:THE[ \t]+)?(?:LATEST|CURRENT|NEWEST|PREVIOUS|EARLIER|PRIOR|OLDER|OLD|ORIGINAL|INITIAL|UNCORRECTED"
                 r"|PRE-?CORRECTION)[ \t]+VERSION)")
FIRST_NAMES = ("ORIGINAL", "INITIAL", "UNCORRECTED", "PRE-CORRECTION", "PRECORRECTION")
# a separator or an opening mark may come before the version, and its closing mark after it (A-95: "- v1", "/ v1", "[v1]",
# "{v1}", "<v1>", '"v1"', "`v1`" and "@ 1" lost the version and the ending, and the current page was served)
# A-96: "| v1", "~ v1" and "\u2192 v1" lost the version too
OPEN_MARK, CLOSE_MARK = r"(?:(?:[\-/:@|~\u2192\u21d2]|->|=>)[ \t]*)?[(\[{<\"'`]?", r"[)\]}>\"'`]?"
# each version after the first, joined to it ("v1 and v2", "v1, v2", "v1/v2", "v1 or v2", "v1 & v2", "v2 vs v1",
# "versions 1 and 2"): two versions asked for, never the first of them (A-96)
LATER_SEP = r"(?:[ \t]*[,&+/][ \t]*|[ \t]+(?:(?:AND|OR|VS\.?|VERSUS)[ \t]+)?)"
BARE_LATER = r"(?:[ \t]*&[ \t]*|[ \t]+(?:AND|OR)[ \t]+)[0-9]+(?![0-9A-Z]|\.[0-9])"
_ITEM = (OPEN_MARK + r"(?:" + VNAME + r"(?:[ \t/=:._]*|-)(?:" + _WORD + r")"
         r"|(?:THE[ \t]+)?(?:" + _ORD + r")[ \t]+VERSION|" + NAMED_VERSION + r"|(?<=@)[ \t]*[0-9]+|(?<=@)[0-9]+)"
         r"(?![0-9A-Z]|\.[0-9])" + CLOSE_MARK + r"(?:\.(?:JSON|TXT|HTML)(?![A-Z0-9]))?")
TAIL = re.compile(r"\x00([^\s\x00]*)((?:[ \t]+" + _ITEM + r"(?:" + LATER_SEP + _ITEM + r"|" + BARE_LATER + r")*)*)")
# after a whole word ("version-1", "rev-2") a hyphen is a separator; after a bare "v" ("v-1") it is a minus, kept as
# written, so it is never served as version 1 (A-95: "/version-1" answered "no version -1")
VERSION_IN = re.compile(r"(?:^|[/@._\-(\s;,&?\[{<\"'`|~+\u2192\u21d2>])" + VNAME + r"(?:(?<=[A-Z]{2})-|[\s/=:._]*)([+\-]?[0-9][0-9A-Z+\-]*(?:\.[0-9]+)*)"
                        r"|[/@.:](?:(?<=@)[ \t]*)?([0-9][0-9A-Z+\-]*(?:\.[0-9]+)*)")
# a version parameter, under any of its names (A-91: &ver=2 and &revision=2 gave version 1 with nothing said)
VERSION_KEYS = ("v", "version", "versions", "ver", "rev", "revision")
PARAM_VERSION = re.compile(r"[?&;](?:V|VERSIONS?|VER|REV|REVISION)=([^&#;\s]*)")
CURRENT = ("LATEST", "CURRENT", "NEWEST")     # the current version, asked for by name (A-91: &v=latest 404, /latest 302)
BEFORE = ("PREVIOUS", "EARLIER", "PRIOR", "OLDER", "OLD")   # the version before the current one, by name (A-95, A-96)


def param_version(v: str):
    """a version given as a parameter's value, read as the same version written after an ID (A-95: &v=v1 said 'has no
    version v1' and pointed to /v1; &v=first and &version=one gave 404): 'latest' and 'previous' are markers the answer
    resolves for the record asked for; None for an empty value"""
    # a value of more words, as after an ID: "original version", "the first", "previous version" (A-96: 404)
    t = re.sub(r"[ \t]+VERSION$", "", re.sub(r"^THE[ \t]+", "", re.sub(r"\s+", " ", v.strip().upper())))
    if not t:
        return None
    if t in CURRENT:
        return "latest"
    if t in BEFORE:
        return "previous"
    if t in FIRST_NAMES:
        return "1"
    bare = re.sub(r"^" + VNAME + r"[\s._:=\-]*", "", t)
    if bare and bare != t:
        t = bare
    elif t in ROMAN and len(t) > 1:              # "II", "IV"; never a lone "V" or "X"
        return ROMAN[t]
    t = NUMBER_WORDS.get(t) or ORDINALS.get(t) or re.sub(r"^([0-9]+)(?:ST|ND|RD|TH)$", r"\1", t)
    return version_of(t)


def words_to_numbers(t: str) -> str:
    """'VERSION TWO' -> 'VERSION 2', 'SECOND VERSION' / '2ND VERSION' -> 'VERSION 2', so one reading serves them all"""
    t = re.sub(r"\b(" + _ORD + r")[ \t]+VERSION", lambda m: "VERSION " + ORDINALS.get(m.group(1), re.sub(r"[A-Z]+$", "",
                                                                                                    m.group(1))), t)
    t = re.sub(r"\b(?:THE[ \t]+)?(?:" + "|".join(FIRST_NAMES) + r")[ \t]+VERSION", "VERSION 1", t)
    t = re.sub(r"\bTHE[ \t]+(VERSION [0-9])", r"\1", t)
    t = re.sub(r"(" + VNAME + r"[ \t/=:._]*)(" + "|".join(NUMBER_WORDS) + r")\b",
               lambda m: m.group(1) + NUMBER_WORDS[m.group(2)], t)
    return re.sub(r"(" + VNAME + r"[ \t/=:._]+)(" + "|".join(sorted(ROMAN, key=len, reverse=True)) + r")\b",
                  lambda m: m.group(1) + ROMAN[m.group(2)], t)
# an ending is a short code in the ID's own word, before the next ending, a query, a slash or its end: ".xml", ".csv";
# never the start of a sentence (".The trial") or a version (".v2")


def find_ids(s: str) -> list[tuple[str, int, int]]:
    """Every ID in s, anywhere and however written (A-86, the fourth blind read: an ID after a '?' or '#' in prose, or
    written with spaces inside a sentence, was missed): DF and 12 digits, a space or dash allowed between any two, run
    together or not, never part of a longer run of digits. (ID, start, end) in order."""
    s = s.upper()
    out, end = [], -1
    for m in SPACED_ID.finditer(s):
        spaced = bool(re.search(r"[ \-]", m.group(0)[2:]))
        nxt = s[m.end():m.end() + 2]
        # a 13th digit makes a longer run, not an ID: right after it, or, for an ID written with spaces or dashes, after
        # one more of them (A-87: "DF 0000 0000 0389 7"); "DF000000000389 2" is an ID and a number (A-90)
        nxt = s[m.end():m.end() + 3]
        if nxt[:1].isdigit() or (spaced and re.match(r"[ \-]{1,2}[0-9]", nxt)):
            continue
        if m.start() > 0 and s[m.start() - 1].isdigit() and m.start() != end:
            continue                                   # digits before it that are not another ID
        out.append(("DF" + re.sub(r"[\s\-]", "", m.group(1)), m.start(), m.end()))
        end = m.end()
    return out


def read_ask(raw: str) -> tuple[list[str], set, str, str]:
    """(IDs, versions asked for, last ending, an ending DeepFind does not serve) in one value, read whole: a version is
    any version request (/v2, @v2, v2, version 2, ?v=2, /versions/2, /2 straight after the ID), never only the forms a
    read happened to list (L-page-31); one that is not a whole number is kept as written, so it is never served as v1."""
    s = ascii_form(raw).upper()
    found = find_ids(s)
    masked, last = "", 0
    for t, a, b in found:                              # each ID becomes one marker, so what is attached to it is read
        masked += s[last:a] + "\x00"
        last = b
    masked += s[last:]
    endings, versions, unknown = [], set(), ""
    orig = ascii_form(raw)                             # the same text in its own case, to tell ".xml" from ".The trial"
    orig_masked = ""
    if len(orig) == len(s):
        last = 0
        for t, a, b in found:
            orig_masked += orig[last:a] + "\x00"
            last = b
        orig_masked += orig[last:]
    for m in TAIL.finditer(masked):
        word = m.group(1)
        path, _, query = word.partition("?")
        # only the run of address characters right after the ID (and any closing marks round it: "[ID](...).txt",
        # "`ID`.json") belongs to it: "](https://..." of a Markdown link or ", see" of a sentence does not (".COM" of the
        # link was read as an ending)
        lead, path = re.match(r"([)\]\"'>*`\u300d\u300f\u3011\u3015\u3009\u300b\u2019\u201d\u00bb\u203a]*)([./@:;,=A-Z0-9_\-+]*)",
                              path.split("#")[0]).groups()
        query = query if lead + path == word.partition("?")[0].split("#")[0] else ""
        # a possessive after the ID is the sentence's, not letters run on to it: "What were DF000000000389's results?",
        # "DF000000000389’s stop reason", "NCT00023881's" (A-118: answered 400 "letters run on to an ID (s)", while /api
        # says an ID is read in a sentence; L-release-26). Only 's or ’s and a word's end: "'x", "'S1" stay unread.
        if lead[-1:] in ("'", "\u2019") and re.fullmatch(r"S[.,;:]*", path):
            path = path[1:]
        # a pasted lookup address: its query continues after the ID ("…?id=ID&v=2") or came before it ("…?v=2&id=ID")
        # (A-92: both served version 1)
        if word.startswith("&"):
            query = word[1:].split("#")[0]
        before = re.search(r"(\S*)$", masked[:m.start()]).group(1)
        if "?" in before and re.search(r"[?&]ID=$", before):
            query = before.split("?", 1)[1] + "&" + query
        tail = words_to_numbers(path + (m.group(2) or ""))
        # "versions 1 and 2": the number joined to a version is a version too (A-96)
        tail = re.sub(r"(?:[ \t]*&[ \t]*|[ \t]+(?:AND|OR)[ \t]+)([0-9]+)(?![0-9A-Z]|\.[0-9])", r" V\1", tail)
        endings += [e.lower() for e in ENDING.findall(tail)]
        versions |= {version_of((a or b).rstrip(".+-")) for a, b in VERSION_IN.findall(tail)}
        if re.search(r"(?:^|/)(?:" + "|".join(CURRENT) + r")(?=/|\.|$)|(?:" + "|".join(CURRENT) + r")[ \t]+VERSION", tail):
            versions.add("latest")
        if re.search(r"\b(?:" + "|".join(BEFORE) + r")[ \t]+VERSION", tail) or \
                re.search(r"(?:^|/)(?:" + "|".join(BEFORE) + r")(?=/|\.|$)", path):
            versions.add("previous")          # /r/<ID>/previous as /latest is read (A-96)
        if re.search(r"(?:^|/)(?:" + "|".join(FIRST_NAMES + ("FIRST",)) + r")(?=/|\.|$)", path):
            versions.add("1")
        # anything else under the ID's address is a path DeepFind does not serve, never the record (A-91: /versions.json,
        # /history, /foo/bar went to the record); /latest and /current name the current version
        rest = VERSION_IN.sub("", ENDING.sub("", words_to_numbers(path))).rstrip("/;,")
        rest = re.sub(r"/(?:" + "|".join(CURRENT + BEFORE + FIRST_NAMES + ("FIRST",)) + r")(?=/|$)", "", rest)
        if re.search(r"/[A-Z0-9]", rest) and not unknown:
            unknown = "/" + rest.split("/")[1].lower()
        # letters run on to the ID's twelve digits are not part of any request DeepFind reads (A-92: DF000000000389A
        # and DF000000000389x.json went to the record)
        glued = re.match(r"[A-Z][A-Z0-9]*", path)
        if glued and not unknown and not VERSION_IN.match("/" + glued.group(0)):
            unknown = "+" + glued.group(0).lower()
        # a version parameter counts only in the ID's own word, an address's query (A-90: a YouTube link's ?v= anywhere
        # in the text was read as a version)
        versions |= {param_version(p) for p in PARAM_VERSION.findall("?" + query) if param_version(p)} if query else set()
        word_case = orig_masked[m.start(1) + len(lead):m.start(1) + len(lead) + len(path)] if orig_masked else ""
        prose = bool(re.match(r"(?:[/@][Vv]?[0-9]+)?\.[A-Z][a-z]", word_case))      # ".The": a sentence, not an ending
        codes = [c for c in re.findall(r"\.([A-Z][A-Z0-9]{0,5})(?=$|[?#/.])", path.split("#")[0])
                 if c.lower() not in ("json", "txt", "html") and not re.fullmatch(r"V+[0-9]+", c)]
        if codes and not prose:                        # any ending DeepFind does not serve, first or last (.xml.json, .json.xml)
            unknown = unknown or codes[0].lower()
    if not found:                                      # no ID at all: the value's own ending is the form asked for
        m = re.search(r"\.(JSON|TXT|HTML)/?$", s.strip())
        endings += [m.group(1).lower()] if m else []
    return [t for t, _, _ in found], versions, (endings[-1] if endings else ""), unknown


def map_registry_numbers(raw: str) -> str:
    """Each ClinicalTrials.gov number of an issued record, written as that record's ID (A-91, A-92)."""
    return re.sub(r"(?i)(?<![A-Z0-9])NCT([0-9]{8})(?![0-9])",
                  lambda m: SOURCE_IDS.get("NCT" + m.group(1), m.group(0)), ascii_form(raw))


def version_of(v: str) -> str:
    """'01' -> '1', '1.0' -> '1', '1.1' stays '1.1', '-1' and '1E3' stay as written: the version asked for, as a string."""
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", v):
        return v
    whole, _, frac = v.partition(".")
    whole = whole.lstrip("0") or "0"
    return whole if not frac.strip("0") else f"{whole}.{frac}"


def unwrap(s: str) -> str:
    prev = None
    while s != prev:
        prev = s
        s = CITED.sub("", s.strip().lstrip(WRAP_OPEN).rstrip(WRAP_CLOSE).strip(), count=1)
    return s


def record_part(raw: str) -> str:
    """The ID part of what was typed or pasted: a record's address (https://deepfind.com/r/<ID>, deepfind.com/r/<ID>,
    /r/<ID>) or a lookup address (deepfind.com/lookup?id=<ID>) gives its ID, with any ending; a slash at the end is
    dropped; quotes, brackets, Markdown marks, closing punctuation and a leading "DeepFind record" round it are dropped."""
    s = unwrap(ascii_form(raw))
    m = LOOKUP_URL.match(s)
    if m:
        s = unwrap(unquote(m.group(1)))
    s = PASTED.sub("", s, count=1)
    s = re.split(r"[?#]", s, maxsplit=1)[0]            # a shared link's query or fragment (?utm=..., #cite)
    return unwrap(s.rstrip("/"))


def judge(raw: str) -> tuple[str, str, str]:
    """(normalised ID, extension, verdict). Verdict: ok, shape, check, draft, zero, example. Whether an ok or example ID
    is issued is answer()'s question, from ISSUED."""
    s = record_part(raw)
    ext = ""
    m = re.search(r"\.(json|txt|html)$", s, re.I)
    if m:
        ext, s = m.group(1).lower(), s[: m.start()]
    s = re.sub(r"[\s\-]", "", s).upper()
    if not re.fullmatch(r"DF[0-9]{12}", s):
        return s, ext, "shape"
    if not valid(s):
        return s, ext, "check"
    if s.startswith("DF9"):
        return s, ext, "draft"
    if int(s[2:12]) == 0:
        return s, ext, "zero"
    if s in EXAMPLES:
        return s, ext, "example"
    return s, ext, "ok"


def message(df_id: str, verdict: str) -> tuple[str, str]:
    """(headline, explanation) in plain words. verdict "missing": well formed, passes the check, not issued."""
    if verdict == "shape":
        return ("That is not a DeepFind ID",
                f"A DeepFind ID is DF followed by 12 digits, for example {EXAMPLE_ID}.")
    if verdict == "check":
        return (f"{df_id} fails the ID check",
                "Its last two digits do not match the ten before them, so it was mistyped or made up. The check catches every "
                "single wrong digit and every swap of two neighbouring digits. Copy the ID again from where you found it.")
    if verdict == "draft":
        if df_id in DRAFTS:
            return (f"{df_id} is a draft ID",
                    "IDs starting DF9 belong to drafts, which are never published as records or cited. This draft passed "
                    f"review and was issued as {DRAFTS[df_id]}: cite that ID, at https://deepfind.com/r/{DRAFTS[df_id]}.")
        return (f"{df_id} is a draft ID",
                "IDs starting DF9 belong to drafts, which are never published as records or cited. No record has been "
                "issued from this draft; the record store's ledger (ledger/issued.jsonl at "
                "github.com/webspider999/deepfind-records) says which draft each issued ID came from.")
    if verdict == "zero":
        return (f"{df_id} is never issued", "Its running number is 0, which DeepFind never issues. Check the digits.")
    if verdict == "example":
        return (f"{df_id} is never issued",
                f"It is the ID of {EXAMPLES[df_id]}: no real record carries it. DeepFind's record of "
                "that study, if there is one, has an ordinary ID.")
    return (f"No record has the ID {df_id} yet",
            "The ID is well formed, but DeepFind has not issued it. Check the digits, or find the record in the library.")


def page(title: str, inner: str, value: str = "", status_ok: bool = True) -> str:
    e = html.escape
    form = FORM.replace('value=""', f'value="{e(value, quote=True)}"', 1)
    # while launch.json keeps crawlers closed, the page says what every response's header says (A-91: "index, follow" here)
    robots = ("index, follow" if status_ok and not inner else "noindex") if CRAWLERS_OPEN else "noindex, nofollow"
    canon = '\n<link rel="canonical" href="https://deepfind.com/lookup">' if not inner else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{ICONS}
<title>{e(title)}</title>
<meta name="description" content="Check a DeepFind ID and open its record.">
<meta name="robots" content="{robots}">{canon}
<style>
{CSS}
</style>
</head>
<body>
{BAR}
<main>
<h1 class="big">Look up an ID</h1>
{inner}{form}
<ul class="doors"><li><a href="/r"><b>The library</b><span>Every issued record.</span></a></li></ul>
</main>
<footer>
{FNAV}
{FOOTER}
</footer>
{MENU}
</body>
</html>
"""


def reply(status: int, ext: str, head: str, text: str, reason: str, df_id: str | None, shown: str,
          found: bool = False) -> tuple[int, dict, bytes]:
    """One plain answer, as a page, .json or .txt. found: the ID is issued (the record exists, this address is not it);
    true whenever the ID is issued, whatever else was wrong with the request (A-87: .xml.json said issued false for an
    issued ID). A draft that was issued names the ID it was issued as (issued_as)."""
    found = found or bool(df_id and issued(df_id))
    issued_as = DRAFTS.get(df_id) if df_id else None
    if ext == "json":
        data = {"id": df_id, "issued": found, "found": found, "reason": reason, "message": f"{head}. {text}"}
        if issued_as:
            data["issued_as"] = issued_as
        body = json.dumps(data, ensure_ascii=False) + "\n"
        return status, {"Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": "*"}, body.encode()
    if ext == "txt":                                   # the same fields as the data, as lines (A-86)
        return status, {"Content-Type": "text/plain; charset=utf-8", "Access-Control-Allow-Origin": "*"}, \
            (f"{head}.\n{text}\n\nreason: {reason}\nid: {df_id or ''}\nissued: {'true' if found else 'false'}\n"
             + (f"issued_as: {issued_as}\n" if issued_as else "")).encode("utf-8")
    inner = (f'<div class="answer" role="status" data-reason="{html.escape(reason)}" data-id="{html.escape(df_id or "")}" '
             f'data-issued="{"true" if found else "false"}"'
             + (f' data-issued-as="{html.escape(issued_as)}"' if issued_as else "")
             + f'><b>{html.escape(head)}</b><p>{html.escape(text)}</p></div>\n')
    return status, HTML_HEAD, page(f"{head} | DeepFind", inner, shown, status_ok=False).encode("utf-8")


HTML_HEAD = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "public, max-age=0, must-revalidate"}


def answer(path_and_query: str) -> tuple[int, dict, bytes]:
    """(status, headers, body) for one request. Works whether the platform hands over the address the reader asked for
    (/r/<x>, /lookup?id=<x>) or the rewritten one (/api/lookup?id=<x>&missing=1). On Vercel it is the first, with the
    rewrite's query merged in (seen on the deployment, 3 Dec: /r/DF000099999920.txt?missing=1&id=DF000099999920.txt%20),
    so the path decides. Every answer keeps the form asked for (.json, .txt or a page) and its place: a miss is HTTP 200 at
    /lookup and 404 under /r/; two IDs or two versions are 400 in both (A-83, A-84)."""
    u = urlsplit(path_and_query)               # never urlparse: it moves a path's ";..." out of the path (A-95)
    q = parse_qs(u.query)
    path = unquote(u.path)
    ids = [v for k, vs in q.items() if k.lower() == "id" for v in vs]   # ?ID= as ?id= (A-86); `path` is gone
    # a version asked for as the request's own parameter, at /lookup and under /r/ alike (A-87: &v=2 gave version 1)
    asked = {param_version(v) for k, vs in q.items() if k.lower() in VERSION_KEYS for v in vs if param_version(v)}
    under_r = path.startswith("/r/") or (q.get("missing") or [""])[0] == "1"
    if path.startswith("/r/"):
        raws = [path[3:]]
    elif ids:
        raws = ids
    elif under_r:
        raws = [""]
    else:                                              # /lookup on its own: the form
        return 200, HTML_HEAD, page("Look up a DeepFind ID | DeepFind", "").encode("utf-8")
    # a ClinicalTrials.gov number of an issued record is read as that record's ID, before anything else, so a version, an
    # ending or a second record beside it is read as for any ID (A-92: "NCT00023881&v=2" said DeepFind has no record of
    # that trial; "DF000000000389 (NCT00040144)" went to one of two records)
    raws = [map_registry_numbers(x) for x in raws]
    found, versions, lasts, unknown = {}, set(asked), set(), ""
    for x in raws:
        clean = record_part(x)                         # a value that is an ID however written: lower case, digits of
        hid, _, verdict = judge(re.sub(r"(?i)(\.(json|txt|html))+$", "", clean))   # other scripts, a pasted address
        if verdict != "shape":
            found[hid] = verdict
        x_ids, x_versions, x_last, x_unknown = read_ask(x)
        for t in x_ids:
            found.setdefault(t, judge(t)[2])
        versions |= x_versions
        lasts |= {x_last} if x_last else set()
        unknown = unknown or x_unknown
    form = next(iter(lasts)) if len(lasts) == 1 and lasts <= {"json", "txt"} else ""
    if not form and not lasts:                         # as=json or as=txt when the value carries no ending (A118-2: the
        want = {v.lower() for k, vs in q.items() if k.lower() == "as" for v in vs}     # search sends /search.json's IDs)
        form = next(iter(want)) if len(want) == 1 and want <= {"json", "txt"} else ""
    if len(found) > 1:                                 # two different IDs, in one value or several: answer neither
        return reply(400, form, "This address carries two different IDs", "Look up one ID at a time.", "two_ids", None, "")
    # "latest" and "previous" name a version of the record asked for (A-95: /v1/latest.json served version 1)
    only = next(iter(found)) if len(found) == 1 else None
    if versions & {"latest", "previous"}:
        cur_v = VERSIONS.get(only, 1) if only else 1
        versions = {str(cur_v) if v == "latest" else (str(cur_v - 1) if cur_v > 1 else v) if v == "previous" else v
                    for v in versions}
    if len(versions) > 1:
        return reply(400, form, "This address asks for two different versions", "Ask for one version at a time.",
                     "two_versions", next(iter(found)) if found else None, "")
    shown = raws[0].strip()
    if not found:                                      # nothing in it is an ID
        ncts = set(re.findall(r"NCT[0-9]{8}(?![0-9])", ascii_form(" ".join(raws)).upper()))
        head, text = message("", "shape")
        if len(ncts) == 1:
            text += (f" {next(iter(ncts))} is a ClinicalTrials.gov number: DeepFind has issued no record of that trial "
                     "so far.")
        return reply(404 if under_r else 200, form, head, text, "not_an_id", None, shown)
    ids = found
    if unknown == "/versions" and form == "txt":                     # the versions are data only (A-95)
        df_id, verdict = next(iter(ids.items()))
        if verdict == "ok" and issued(df_id):
            return reply(404 if under_r else 200, "txt", f"{df_id}'s versions are served as data only",
                         f"Every version of it is listed at /r/{df_id}/versions.json.", "unknown_form", df_id, shown)
    if unknown == "/versions" and form in ("", "json"):              # every version is in it, whichever was named
        # round 5: every record's versions, as data (/r/<ID>/versions.json, a static file; reached here from text)
        df_id, verdict = next(iter(ids.items()))
        if verdict == "ok" and issued(df_id):
            return 302, {"Location": f"/r/{df_id}/versions.json", "Cache-Control": "no-store"}, b""
    if unknown:                                        # an ending DeepFind does not serve: say so, never guess the form
        df_id = next(iter(ids))
        what = (unknown[:13] if unknown.startswith("/") else f"letters run on to an ID ({unknown[1:13]})"
                if unknown.startswith("+") else "." + unknown[:12])
        return reply(400, form, f"DeepFind does not serve {what}",
                     f"A record is served as a page (/r/{df_id}), as data (.json) or as plain text (.txt).",
                     "unknown_form", df_id, shown)
    df_id, verdict = next(iter(ids.items()))           # exactly one ID, whatever is round it: that ID's answer
    n = next(iter(versions)) if versions else None     # a string: any length, no int()
    if verdict == "ok" and issued(df_id):              # a worked example's ID is never served, even if ISSUED held it
        canonical = df_id + (f".{form}" if form else "")
        cur = VERSIONS.get(df_id, 1)                   # round 5: a record's current version (build.py, from the store)
        if n is not None and not (re.fullmatch(r"[0-9]{1,6}", n) and 1 <= int(n) <= cur):
            shown_n = n if len(n) <= 12 else n[:12] + "\u2026"
            had = (f" Its earlier versions are at /r/{df_id}/v1" + (f" to /r/{df_id}/v{cur - 1}" if cur > 2 else "") + "."
                   if cur > 1 else "")
            if n == "previous":
                return reply(404, form, f"{df_id} has no earlier version", f"It is at version 1, its first, at "
                             f"/r/{canonical}.", "no_such_version", df_id, df_id, found=True)
            return reply(404, form, f"{df_id} has no version {shown_n}", f"Its current version is version {cur}, at "
                         f"/r/{canonical}.{had}", "no_such_version", df_id, df_id, found=True)
        if n is not None and int(n) < cur:             # an earlier version, kept at its own address for good
            at = f"/r/{df_id}/v{int(n)}" + (f".{form}" if form else "")
            if u.path == at:                           # its own address reached here: its file did not load (A-95: a
                return reply(503, form, f"Version {int(n)} of {df_id} is kept, but it did not load",   # redirect to itself)
                             "This is DeepFind's fault, not the ID's. Try again in a moment.", "not_served", df_id, df_id,
                             found=True)
            return 302, {"Location": at, "Cache-Control": "no-store"}, b""
        if n is None and u.path == f"/r/{canonical}":  # the record's own address reached here: its file was not
            # served. Vercel hands over the address asked for (read off the deployment, 3 Dec), so a direct call to
            # /api/lookup?missing=1&id=<ID> is a caller's, and goes to the record (3 Dec); if the platform ever handed over
            # the rewritten address instead, a miss would loop: the plan's watch list holds that check
            return reply(503, form, f"{df_id} is issued, but its record did not load",
                         "This is DeepFind's fault, not the ID's. Try again in a moment.", "not_served", df_id, df_id,
                         found=True)
        return 302, {"Location": f"/r/{canonical}", "Cache-Control": "no-store"}, b""
    if verdict == "ok":
        verdict = "missing"
    head, text = message(df_id, verdict)
    reason = {"check": "fails_check_digits", "draft": "draft_id", "zero": "never_issued",
              "example": "reserved_not_issued", "missing": "not_issued"}[verdict]
    return reply(404 if under_r else 200, form, head, text, reason, df_id, shown)


class handler(BaseHTTPRequestHandler):
    def _send(self, with_body: bool) -> None:
        status, headers, body = answer(self.path)
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if with_body and body:
            self.wfile.write(body)

    def do_GET(self):  # noqa: N802 (the runtime's name)
        self._send(True)

    def do_HEAD(self):  # noqa: N802
        self._send(False)
