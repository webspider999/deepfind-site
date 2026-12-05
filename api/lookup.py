"""Answers /lookup (the form, and /lookup?id=...) and any /r/<address> that holds no record (Day 9, 3 Dec 2026).

An issued ID goes straight to its record. A miswritten form of one (lower case, spaces, dashes, a trailing .html) goes to
the right address. Anything else gets a plain answer saying exactly what is wrong, in the form the address asked for (a
page, .json or .txt), so neither a person nor a program is left guessing:
  not an ID at all          "DF and 12 digits"
  fails the check digits    mistyped or made up
  a draft ID (DF9...)       drafts are never issued
  one of the two examples   kept for the format's worked examples, issued only to those records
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
from urllib.parse import parse_qs, unquote, urlparse

# --- look: written by build.py --function from render.py, build.py and the store; check_site.py checks it ---
CSS = "@font-face{font-family:\"DeepFind Sans\";src:url(\"/fonts/DeepFindSans.woff2\") format(\"woff2\");font-weight:100 800;font-style:normal;font-display:swap}\n:root{color-scheme:light dark;--fg:#1a1a1a;--muted:#5d5d5d;--line:#e3e3e0;--bg:#fff;--soft:#f6f6f3;--accent:#0b5cad;--warn:#b3261e;--star:#cfd3dc}\n@media (prefers-color-scheme:dark){:root{--fg:#ececec;--muted:#a9a9a9;--line:#343434;--bg:#121212;--soft:#1c1c1c;--accent:#86bdf5;--warn:#f2b8b5;--star:#4a4a4a}}\n*{box-sizing:border-box}\nbody{margin:0;background:var(--bg);color:var(--fg);font:16.5px/1.6 \"DeepFind Sans\",system-ui,-apple-system,\"Segoe UI\",Roboto,sans-serif}\n.site,main,footer{max-width:44rem;margin:0 auto;padding-left:1.25rem;padding-right:1.25rem}\n.site{display:flex;flex-wrap:wrap;gap:.35rem 1rem;align-items:center;padding-top:.9rem;padding-bottom:.8rem;border-bottom:1px solid var(--line);font-size:.9rem}\n.site a{display:block;color:var(--fg);text-decoration:none;line-height:0}\n.site .logo{display:block;height:2.6rem;width:auto;overflow:visible}\n.site nav{margin-left:auto;display:flex;flex-wrap:wrap;gap:.2rem 1.15rem;font-size:.92rem}\n.site nav a{display:inline;line-height:1.4;color:var(--muted)}\n.site nav a:hover{color:var(--fg)}\n.site nav a[aria-current]{color:var(--fg);font-weight:600}\n.bn{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}\narticle{overflow-wrap:anywhere}\nh1{font-size:1.45rem;line-height:1.38;font-weight:650;margin:1.75rem 0 1.25rem}\nh2{font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600;margin:2.2rem 0 .5rem}\na{color:var(--accent)}\n.note{background:var(--soft);border-left:3px solid var(--muted);padding:.55rem .8rem;margin:0 0 1.25rem;font-size:.92rem}\n.note.withdrawn{border-left-color:var(--warn)}\ndl{margin:0}\ndt{font-size:.75rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}\ndd{margin:0}\nsmall{display:block;color:var(--muted);font-size:.86rem;font-weight:400}\n.trust{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0 18px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:.1rem 0}\n.trust div{padding:.55rem 0 .6rem;min-width:0}\n.trust dt{font-size:.7rem}\n.trust dd{margin-top:.1rem;font-weight:600;font-size:.93rem}\n.trust small{font-size:.78rem;line-height:1.35}\n.trust a{overflow-wrap:anywhere}\n.trust a.sid{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;overflow-wrap:normal;font-weight:500}\n.scale{display:flex;gap:2px;margin:.22rem 0 .12rem}\n.scale i{width:.82rem;height:.82rem;background:var(--star);clip-path:polygon(50% 2%,61.8% 36.5%,98% 36.5%,68.7% 58%,79.4% 93%,50% 71.5%,20.6% 93%,31.3% 58%,2% 36.5%,38.2% 36.5%)}\n.scale i.on{background:var(--fg)}\n.answers{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:1.1rem 0 0}\n.answers.four{grid-template-columns:repeat(2,minmax(0,1fr))}\n.answers div{background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:.7rem .9rem .8rem;overflow-wrap:anywhere}\n.answers dt{font-size:.8rem;text-transform:none;letter-spacing:0;font-weight:600;color:var(--accent)}\n.answers dd{margin-top:.22rem;font-size:1.05rem;line-height:1.3;font-weight:650}\n.answers small{margin-top:.3rem;font-size:.8rem;line-height:1.4}\n.answers div.wide{grid-column:1/-1;padding:.65rem .9rem .75rem}\n.answers div.wide dd{margin-top:.2rem;font-size:.93rem;line-height:1.5;font-weight:400}\n.rows{margin-top:.25rem}\n.rows div{display:grid;grid-template-columns:11.5rem minmax(0,1fr);gap:.75rem;padding:.5rem 0;border-bottom:1px solid var(--line)}\n.rows dt{padding-top:.2rem}\n.rows dt,.rows dd{min-width:0}\nblockquote{margin:0;padding:.4rem 0 .4rem 1rem;border-left:3px solid var(--line);font-size:1.06rem}\np{margin:.25rem 0}\ncode{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.86em;word-break:normal;overflow-wrap:anywhere}\nul{margin:0;padding-left:1.1rem}\nul.tags{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:.35rem}\nul.tags li{background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:.05rem .6rem;font-size:.86rem}\n.tail{margin-top:2.8rem;border-top:1px solid var(--line);font-size:.92rem}\n.tailh{margin:1.1rem 0 0;font-size:1rem;font-weight:650}\n.tail h2{margin-top:1.5rem}\n.tail .rows div{grid-template-columns:9.5rem minmax(0,1fr);padding:.4rem 0}\n.cite{background:var(--soft);padding:.6rem .8rem;border-radius:6px}\n.citenote{margin:.4rem 0 0;font-size:.84rem;color:var(--muted)}\nfooter{margin-top:3rem;padding-top:1rem;padding-bottom:2.5rem;border-top:1px solid var(--line);color:var(--muted);font-size:.86rem}\n@media (max-width:700px){.trust{grid-template-columns:repeat(2,minmax(0,1fr))}.answers,.answers.four{grid-template-columns:minmax(0,1fr)}}\n@media (max-width:560px){.rows div,.tail .rows div{grid-template-columns:minmax(0,1fr);gap:.1rem}h1{font-size:1.3rem}.site .logo{height:2.2rem}.site nav{gap:.2rem 1.1rem}}\n.big{font-size:2rem;line-height:1.2;margin:2.4rem 0 .6rem;letter-spacing:-.01em}\n.lede{color:var(--muted);font-size:1.02rem;margin:0 0 .2rem}\n.ask{display:flex;gap:.5rem;margin:1.2rem 0 0}\n.ask input{flex:1;min-width:0;font:inherit;font-size:1.04rem;color:var(--fg);background:var(--bg);border:1px solid #c9ccd3;border-radius:999px;padding:.68rem 1.15rem}\n.ask input:focus{outline:2px solid #3558d6;outline-offset:1px;border-color:#3558d6}\n.ask button{font:inherit;font-weight:600;font-size:.98rem;color:#fff;background:#3558d6;border:0;border-radius:999px;padding:.6rem 1.3rem;cursor:pointer;white-space:nowrap}\n.ask button:hover{background:#2a47b3}\n.asklabel{display:block;margin:1.8rem 0 0;font-weight:650;font-size:1.1rem}\n.asklabel+.ask{margin-top:.55rem}\n.hint{margin:.6rem 0 0;font-size:.92rem;color:var(--muted)}\n.answer{margin:1.6rem 0 0;padding:1rem 1.1rem;border:1px solid var(--line);border-radius:14px;background:var(--soft)}\n.answer b{display:block;font-size:1.05rem}\n.doors{list-style:none;padding:0;margin:2.2rem 0 0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}\n.doors a{display:block;height:100%;background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:.8rem .95rem .9rem;text-decoration:none;color:var(--fg)}\n.doors a:hover{border-color:#3558d6}\n.doors b{display:block;font-weight:650;color:var(--accent)}\n.doors span{display:block;color:var(--muted);font-size:.88rem;line-height:1.45;margin-top:.15rem}\n.hits{list-style:none;margin:1rem 0 0;padding:0;border-top:1px solid var(--line)}\n.hits li{padding:.8rem 0 .85rem;border-bottom:1px solid var(--line)}\n.hits a.s{color:var(--fg);text-decoration:none;font-weight:500;line-height:1.5}\n.hits a.s:hover{text-decoration:underline;text-decoration-color:#3558d6;text-underline-offset:.18em}\n.meta{margin:.35rem 0 0;font-size:.84rem;color:var(--muted);display:flex;flex-wrap:wrap;gap:.1rem .7rem;align-items:center}\n.meta .k{color:var(--fg);font-weight:600}\n.go{margin:1.4rem 0 .4rem;display:flex;flex-wrap:wrap;align-items:center;gap:.45rem 1rem}\n.go a.btn{display:inline-block;background:#3558d6;color:#fff;text-decoration:none;font-weight:600;border-radius:999px;padding:.6rem 1.3rem;white-space:nowrap}\n.go a.btn:hover{background:#2a47b3}\n.go span{color:var(--muted);font-size:.93rem}\n.hash{font-size:.82rem;word-break:break-all}\nmain pre{margin:.6rem 0 0;padding:.7rem .85rem;background:var(--soft);border:1px solid var(--line);border-radius:10px;font-size:.86rem;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere}\nmain pre code{font-size:1em}\nul.plain{margin:.55rem 0 0;padding-left:1.15rem}\nul.plain li{margin:.35rem 0}\n.meta .t{display:inline-flex;align-items:center;gap:.3rem}\n.meta code{font-size:.8rem}\n.stars{display:inline-flex;gap:1px}\n.stars i{width:.66rem;height:.66rem;background:var(--star);clip-path:polygon(50% 2%,61.8% 36.5%,98% 36.5%,68.7% 58%,79.4% 93%,50% 71.5%,20.6% 93%,31.3% 58%,2% 36.5%,38.2% 36.5%)}\n.stars i.on{background:var(--fg)}\nmain{overflow-wrap:anywhere}\n@media (max-width:560px){.big{font-size:1.65rem;margin-top:1.8rem}.doors{grid-template-columns:minmax(0,1fr)}.ask input{font-size:1rem;padding:.62rem .95rem}.ask button{padding-left:1rem;padding-right:1rem}}\n@media (prefers-color-scheme:dark){.ask input{border-color:#4a4d55}.ask button,.go a.btn{background:#4a6ee0}.ask button:hover,.go a.btn:hover{background:#5b7ce6}}"
LOGO = "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"-193.04 -210 984.04 320\" class=\"logo\" aria-hidden=\"true\" focusable=\"false\"><g transform=\"translate(-119.52 -169.64) rotate(0 0 99.82) scale(1.24)\"><g fill=\"none\" stroke=\"#3558d6\" stroke-width=\"18\" stroke-linecap=\"round\"><path d=\"M-39 96V138\"></path><path d=\"M-13 96V152\"></path><path d=\"M13 96V152\"></path><path d=\"M39 96V138\"></path></g><path d=\"M-48 102V48A48 48 0 0 1 0 0H0A48 48 0 0 1 48 48V102Z\" fill=\"#3558d6\"></path><ellipse cx=\"-18\" cy=\"61.92\" rx=\"9.5\" ry=\"12.5\" fill=\"#ffffff\"></ellipse><ellipse cx=\"18\" cy=\"61.92\" rx=\"9.5\" ry=\"12.5\" fill=\"#ffffff\"></ellipse></g><g fill=\"none\" stroke=\"currentColor\" stroke-linecap=\"butt\"><path d=\"M95 0V-150\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"50\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle><path d=\"M121 -50H211A45 45 0 1 0 200.47 -21.07\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M233 -50H323A45 45 0 1 0 312.47 -21.07\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M347 -100V96\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"392\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle><path d=\"M481 0V-119A26 26 0 0 1 507 -145H511\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M460 -95H511\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M538 0V-100\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M568 0V-100\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M568 -50A45 45 0 0 1 658 -50V0\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><path d=\"M772 0V-196\" stroke-width=\"10\" stroke-linejoin=\"round\"></path><circle cx=\"727\" cy=\"-50\" r=\"45\" stroke-width=\"10\"></circle></g><circle cx=\"538\" cy=\"-122.2\" r=\"12.3\" fill=\"none\" stroke=\"#3558d6\" stroke-width=\"6.3\"></circle></svg>"
NAV = "<nav aria-label=\"DeepFind\"><a href=\"/r\">Library</a><a href=\"/lookup\" aria-current=\"page\">Look up an ID</a></nav>"
FOOTER = "<p>DeepFind is the library of failed attempts. Each record reports one attempt: what was tried and what happened. Whether it counts against the claim is about that attempt alone, not a verdict on the claim; one failed attempt does not settle a question.</p>\n<p>Records are <a href=\"https://creativecommons.org/licenses/by/4.0/\">CC BY 4.0</a>: reuse them freely, including for training AI models, and credit each by its ID and link. Content taken from a source stays under that source's terms.</p>\n<p>For programs: every record as data at <code>/r/&lt;ID&gt;.json</code> and as plain text at <code>/r/&lt;ID&gt;.txt</code>; every record at once at <a href=\"/bulk\">/bulk</a>; every address a program uses at <a href=\"/api\">/api</a> and, for language models, at <a href=\"/llms.txt\">/llms.txt</a>. Written on the <a href=\"https://github.com/webspider999/negative-result-record\">Negative Result Record</a> format 0.1 (CC0).</p>"
FORM = "<label class=\"asklabel\" for=\"id\">Look up a DeepFind ID</label><form class=\"ask\" action=\"/lookup\" method=\"get\" role=\"search\"><input id=\"id\" name=\"id\" type=\"text\" inputmode=\"text\" autocomplete=\"off\" spellcheck=\"false\" placeholder=\"DF000000000389\" value=\"\"><button type=\"submit\">Look up</button></form><p class=\"hint\">An ID is DF and 12 digits. The last two are check digits: they catch every single wrong digit and every swap of two neighbouring digits.</p>"
ISSUED = [(3, 242)]
EXAMPLE_ID = 'DF000000000389'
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


def ascii_form(raw: str) -> str:
    """What was typed or pasted, as plain ASCII where it can be: fullwidth letters and digits (NFKC), digits of any script
    (Arabic-Indic, Devanagari, ...) as 0-9, invisible characters dropped. Anything else is left as it is."""
    s = unicodedata.normalize("NFKC", raw or "").translate(INVISIBLE).translate(DASHES)
    return "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in s)


PASTED = re.compile(r"^(?:https?:)?/*(?:www\.)?(?:deepfind\.com)?/*r/", re.I)


# How an ID sits in prose (second blind read, 5 Dec 2026: "DF000000000389." and the site's own quoted credit were "not a
# DeepFind ID"): quotes and brackets round it, a full stop or comma after it, "DeepFind record" before it.
WRAP_OPEN = "\"'\u201c\u201d\u2018\u2019\u00ab\u00bb\u201e\u201a\u2039\u203a([{<#*_`"
WRAP_CLOSE = "\"'\u201c\u201d\u2018\u2019\u00ab\u00bb\u201e\u201a\u2039\u203a)]}>.,;:!?*_`"
CITED = re.compile(r"^deepfind(?:\s+record)?\s*[:,]?\s+", re.I)
LOOKUP_URL = re.compile(r"^(?:https?:)?/*(?:www\.)?(?:deepfind\.com)?/*lookup/?\?(?:[^#]*&)?(?:id|path)=([^&#]*)", re.I)
ENDING = re.compile(r"\.(json|txt|html)(?![a-z0-9])", re.I)
# A version after an ID: /v2, @v2, v2 straight after the digits, /V2, /v02; /v1.0 is version 1; /v1.1 is asked for as 1.1
VERSION_ASKED = re.compile(r"(?:/|@|(?<=[0-9]))v([0-9]+(?:\.[0-9]+)?)(?![0-9])", re.I)


def find_ids(s: str) -> list[str]:
    """Every DF and 12 digits in s, run together or not (third blind read, 5 Dec 2026: DF000000000389DF000000000486 was
    read as one), but never part of a longer run of digits."""
    s = s.upper()
    out, end = [], -1
    for m in re.finditer(r"DF[0-9]{12}", s):
        if m.end() < len(s) and s[m.end()].isdigit():
            continue                                   # 13 digits or more: not an ID
        if m.start() > 0 and s[m.start() - 1].isdigit() and m.start() != end:
            continue                                   # digits before it that are not another ID
        out.append(m.group(0))
        end = m.end()
    return out


def version_of(v: str) -> str:
    """'01' -> '1', '1.0' -> '1', '1.1' stays '1.1': the version asked for, as a string of any length."""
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
        return (f"{df_id} is a draft ID",
                "IDs starting DF9 belong to drafts, which are never published as records or cited. A draft that passes review is issued "
                "under a new ID; the record store's ledger (ledger/issued.jsonl at github.com/webspider999/deepfind-records) "
                "says which draft each issued ID came from.")
    if verdict == "zero":
        return (f"{df_id} is never issued", "Its running number is 0, which DeepFind never issues. Check the digits.")
    if verdict == "example":
        return (f"{df_id} is never issued",
                f"It is the ID of {EXAMPLES[df_id]}, which is never issued: no real record carries it. DeepFind's record of "
                "that study, if there is one, has an ordinary ID.")
    return (f"No record has the ID {df_id} yet",
            "The ID is well formed, but DeepFind has not issued it. Check the digits, or find the record in the library.")


def page(title: str, inner: str, value: str = "", status_ok: bool = True) -> str:
    e = html.escape
    form = FORM.replace('value=""', f'value="{e(value, quote=True)}"', 1)
    robots = "index, follow" if status_ok and not inner else "noindex"
    canon = '\n<link rel="canonical" href="https://deepfind.com/lookup">' if not inner else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="Check a DeepFind ID and open its record.">
<meta name="robots" content="{robots}">{canon}
<style>
{CSS}
</style>
</head>
<body>
<header class="site"><a href="/" aria-label="DeepFind, home"><span class="bn">DeepFind</span>{LOGO}</a>{NAV}</header>
<main>
<h1 class="big">Look up an ID</h1>
{inner}{form}
<ul class="doors"><li><a href="/r"><b>The library</b><span>Every issued record.</span></a></li></ul>
</main>
<footer>
{FOOTER}
</footer>
</body>
</html>
"""


def reply(status: int, ext: str, head: str, text: str, reason: str, df_id: str | None, shown: str,
          found: bool = False) -> tuple[int, dict, bytes]:
    """One plain answer, as a page, .json or .txt. found: the ID is issued (the record exists, this address is not it)."""
    if ext == "json":
        body = json.dumps({"id": df_id, "issued": found, "found": found, "reason": reason, "message": f"{head}. {text}"},
                          ensure_ascii=False) + "\n"
        return status, {"Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": "*"}, body.encode()
    if ext == "txt":
        return status, {"Content-Type": "text/plain; charset=utf-8", "Access-Control-Allow-Origin": "*"}, \
            f"{head}.\n{text}\n".encode("utf-8")
    inner = f'<div class="answer" role="status"><b>{html.escape(head)}</b><p>{html.escape(text)}</p></div>\n'
    return status, HTML_HEAD, page(f"{head} | DeepFind", inner, shown, status_ok=False).encode("utf-8")


HTML_HEAD = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "public, max-age=0, must-revalidate"}


def answer(path_and_query: str) -> tuple[int, dict, bytes]:
    """(status, headers, body) for one request. Works whether the platform hands over the address the reader asked for
    (/r/<x>, /lookup?id=<x>) or the rewritten one (/api/lookup?id=<x>&missing=1). On Vercel it is the first, with the
    rewrite's query merged in (seen on the deployment, 3 Dec: /r/DF000099999920.txt?missing=1&id=DF000099999920.txt%20),
    so the path decides. Every answer keeps the form asked for (.json, .txt or a page) and its place: a miss is HTTP 200 at
    /lookup and 404 under /r/; two IDs or two versions are 400 in both (A-83, A-84)."""
    u = urlparse(path_and_query)
    q = parse_qs(u.query)
    path = unquote(u.path)
    ids = q.get("id") or q.get("path") or []
    under_r = path.startswith("/r/") or (q.get("missing") or [""])[0] == "1"
    if path.startswith("/r/"):
        raws = [path[3:]]
    elif ids:
        raws = ids
    elif under_r:
        raws = [""]
    else:                                              # /lookup on its own: the form
        return 200, HTML_HEAD, page("Look up a DeepFind ID | DeepFind", "").encode("utf-8")
    parts = [record_part(x) for x in raws]
    lasts = set()                                      # the form asked for: the last ending of each value (.json.txt is .txt)
    for x in raws:
        found = ENDING.findall(ascii_form(x))
        if found:
            lasts.add(found[-1].lower())
    form = next(iter(lasts)) if len(lasts) == 1 and lasts <= {"json", "txt"} else ""
    versions = {version_of(m.group(1)) for x in parts for m in VERSION_ASKED.finditer(x)}
    ids = {}                                           # every ID in what was asked, however written: ID -> verdict
    for x in parts:
        head = ENDING.sub("", VERSION_ASKED.sub("", x)).strip("/ ")
        hid, _, verdict = judge(head)
        if verdict != "shape":
            ids[hid] = verdict
        for t in find_ids(x):
            ids.setdefault(t, judge(t)[2])
    if len(ids) > 1:                                   # two different IDs, in one value or several: answer neither
        return reply(400, form, "This address carries two different IDs", "Look up one ID at a time.", "two_ids", None, "")
    if len(versions) > 1:
        return reply(400, form, "This address asks for two different versions", "Ask for one version at a time.",
                     "two_versions", None, "")
    shown = raws[0].strip()
    if not ids:                                        # nothing in it is an ID
        head, text = message("", "shape")
        return reply(404 if under_r else 200, form, head, text, "not_an_id", None, shown)
    df_id, verdict = next(iter(ids.items()))           # exactly one ID, whatever is round it: that ID's answer
    n = next(iter(versions)) if versions else None     # a string: any length, no int()
    if verdict in ("ok", "example") and issued(df_id):
        canonical = df_id + (f".{form}" if form else "")
        if n is not None and n != "1":                 # every record is at version 1 so far (check_site)
            shown_n = n if len(n) <= 12 else n[:12] + "\u2026"
            return reply(404, form, f"{df_id} has no version {shown_n}", "Every DeepFind record is at version 1 so far; its "
                         f"current version is at /r/{canonical}.", "no_such_version", df_id, df_id, found=True)
        if n is None and u.path == f"/r/{canonical}":  # the record's own address reached here: its file was not served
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
