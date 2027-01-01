#!/usr/bin/env python3
"""Render one Negative Result Record as the three files DeepFind serves at its address.

Usage:
  python render.py RECORD.json OUTDIR [--example | --draft]

For a record with ID DF000000000195 it writes:
  OUTDIR/r/DF000000000195.html   the page, served at https://deepfind.com/r/DF000000000195
  OUTDIR/r/DF000000000195.json   the record as data
  OUTDIR/r/DF000000000195.txt    the record as plain text

The record is checked with nrr.py first; an invalid record is not rendered.
--example marks the page as an example (ID not issued) and keeps it out of search indexes.
A draft (an ID from DF9..., never issued) is refused: drafts are not published. --draft writes a review copy that says
it is a draft on every page and file, cannot be cited or reused yet, and is kept out of search indexes.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (HERE, HERE / "negative-result-record", HERE.parent / "negative-result-record"):
    if (_p / "nrr.py").exists():
        sys.path.insert(0, str(_p))
        break
import nrr  # noqa: E402
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import sitenav  # noqa: E402  the bar, the Menu and the footer's list on every page (6 Dec 2026)

SITE = "https://deepfind.com"
# The site bar's links (design request 28). The design asks for Search, Library and Guide; until search and the guide are
# built (Day 11) the bar links only pages that exist, so no link leads nowhere: the library of issued records and the ID
# lookup (Day 9). The site sets this list; a link is (address, words).
# The site's line, first in every footer (design request 25, as revised 3 Dec). Audit of 3 Dec: "not a verdict on the claim"
# beside "Does it count against the claim? Yes" read as a contradiction to a model; the line now says what the Yes is about.
SITE_LINE = ("DeepFind\u2122 is the library of failed attempts. Each record reports one attempt: what was tried and what happened. "
             "Whether it counts against the claim is about that attempt alone, not a verdict on the claim; one failed attempt "
             "does not settle a question.")
FORMAT_URL = "https://github.com/webspider999/negative-result-record"
# the site's icons, in every page's head (launch dressing, request 21; the files are the front door's, at the site's root)
ICONS = ('<link rel="icon" href="/favicon.ico" sizes="48x48">\n<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
         '<link rel="apple-touch-icon" href="/apple-touch-icon.png">')
BULK_URL = SITE + "/bulk"
LICENCES = {"CC-BY-4.0": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/")}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

FAILURE_TYPE = {
    "null_result": "No effect found",
    "opposite_result": "Had the opposite effect or did harm",
    "failed_replication": "Did not replicate",
    "failed_reproduction": "Did not reproduce",
    "stopped_early": "Stopped early",
    "method_dead_end": "Method dead end",
    "abandoned": "Dropped before a real test",
}
# The row is a plain question, so each value reads as its answer (Web, 29 Nov 2026: "We don't want vague titles").
COUNTS = {
    "yes": ("Yes", "the claim was tested and did not hold, or what was tested did harm"),
    "no": ("No", "it ended for a reason that does not bear on whether the claim holds"),
    "unclear": ("Unclear", "the source does not say enough to tell"),
}
SCOPE = {
    # C2 (second page read, 20 Dec 2026): "Probably" was softer than the source's "universal"
    "broad": ("Expected to", "not tied to one setup"),
    "setup_bound": ("Not necessarily: tied to this setup", "dose, model, protocol, equipment or software environment"),
    "sample_bound": ("Not necessarily: tied to this sample", "this sample, population or dataset"),
    "unknown": ("Not stated", "the source does not say"),
}


WHOSE = {"import": "in the source's words", "mined": "in the source's words", "deposit": "in the depositor's words",
         "agent_log": "in the depositor's words"}


# 20 Dec 2026 (L-site-null-3): "dose, model, protocol, equipment" on a software dead end read as clinical wording
SETUP_SOFTWARE = "software, version, configuration or platform"


def scope_words(r) -> tuple[str, str]:
    """SCOPE's label and meaning for this record; a setup outside medicine is a software setup"""
    label, meaning = SCOPE[r["transferability"]["scope"]]
    if r["transferability"]["scope"] == "setup_bound" and r.get("field") in ("Computer Science", "Mathematics"):
        meaning = SETUP_SOFTWARE
    return label, meaning


def scope_judge(r) -> str | None:
    """Scope is always the source's or the depositor's judgment, never evidence: the tier says how far it was checked."""
    if r["transferability"]["scope"] == "unknown":
        return None
    return "as the depositor judges it" if r["origin"] in ("deposit", "agent_log") else "as the source judges it"
# A stopped study's reasons say which way a "yes" went, as a model read them. When the claim is
# about something else (an efficacy outcome), that outcome may never have been measured, and the page says so; since
# ClinicalTrials.gov mapper 0.7 a safety stop's claim is that the treatment can be used safely as tested (Day 7).
YES_NEGATIVE = "stopped for lack of efficacy or futility"
YES_SAFETY = "stopped for safety or side effects"
# never "because of the harm": a registry's words often do not say the harm was the treatment's (A-92: DF000000008828,
# "a single, unexpected serious event" in a placebo-controlled trial)
YES_SAFETY_HARM = "stopped for what a model read as safety or side effects; the registry's own words say what was seen"
YES_SAFETY_ONLY = YES_SAFETY_HARM + "; the outcome the claim is about may never have been measured"
SAFETY_CLAIM = re.compile(r"\b(safe|safely|safety|tolerab\w*|harm\w*|adverse|side[- ]effects?|toxicit\w*)\b", re.I)
TIERS = [
    ("deposited", "Deposited", "one identified person or agent reports it; nobody else has checked"),
    ("co_signed", "Co-signed", "a second identified researcher puts their name to it"),
    ("registry", "Registry", "on file in an official registry or a curated database"),
    ("published", "Published", "written up in a peer-reviewed paper"),
    ("reproduced", "Reproduced", "the same failure was found again by an independent team"),
]
WRITTEN_CHECKS = ("code, for every quoted phrase and number; a different AI model, against the source; and a separate AI "
                  "reviewer. No person has checked it against the source.")
PAPER_CHECKS = ("code, for the numbers and the quoted passage; and a different AI model, against the whole paper. A sample of the records written from "
                "papers was also read by separate AI reviewers. No person has checked it against the paper.")
ORIGIN = {
    "import": "Imported from a structured source",
    "mined": "Written from a published paper by an AI model",
    "deposit": "Entered by a person",
    "agent_log": "Logged by an AI agent",
}
PERFORMED_BY = {"humans": "People", "ai_agent": "An AI agent", "mixed": "People and AI agents", "unknown": "Not stated"}
DEPOSITOR_KIND = {"person": "person", "agent": "AI agent", "organisation": "organisation", "import": "import"}
LINK_LABELS = [
    ("tested_work", "Where the claim came from"),
    ("report", "Where this result is written up"),
    ("registration", "Registration"),
    ("data", "Data"),
    ("code", "Code"),
]
DEGREE = {
    "contradicted": "Contradicted: the result went against the claim",
    "partial": "Partial: the claim held only in part",
    "inconclusive": "Inconclusive: the test could not tell either way",
    "unstable": "Unstable: the result did not hold steady",
    "artifact_driven": "Artifact: an earlier positive result came from an artifact",
    "overclaimed": "Overclaimed: the claim was broader than the evidence",
}
# the deposit interview's words for the four actions (design request 35, 3 Dec 2026)
ACTION = {"retry": "Try it again as it was", "change_method": "Change the method", "narrow_claim": "Narrow the claim",
          "abandon_route": "Drop this route"}
RISK = {"low_risk_omission": "Low: missing this costs little",
        "medium_risk_drift": "Medium: ignoring it lets work drift",
        "high_risk_false_progress": "High: ignoring it risks false progress"}
RELATION = {"same_finding": "Same finding", "same_claim": "Same claim", "contradicts": "Contradicts", "supersedes": "Supersedes"}

# The logo (claude/logo/deepfind-logo.svg, v140), inline so the page loads no second file; its letters take the text colour,
# so it reads in dark mode too. "DeepFind" stays in the page as text for screen readers and crawlers (design request 16).
LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-193.04 -210 984.04 320" class="logo" aria-hidden="true" focusable="false"><g transform="translate(-119.52 -169.64) rotate(0 0 99.82) scale(1.24)"><g fill="none" stroke="#3558d6" stroke-width="18" stroke-linecap="round"><path d="M-39 96V138"></path><path d="M-13 96V152"></path><path d="M13 96V152"></path><path d="M39 96V138"></path></g><path d="M-48 102V48A48 48 0 0 1 0 0H0A48 48 0 0 1 48 48V102Z" fill="#3558d6"></path><ellipse cx="-18" cy="61.92" rx="9.5" ry="12.5" fill="#ffffff"></ellipse><ellipse cx="18" cy="61.92" rx="9.5" ry="12.5" fill="#ffffff"></ellipse></g><g fill="none" stroke="currentColor" stroke-linecap="butt"><path d="M95 0V-150" stroke-width="10" stroke-linejoin="round"></path><circle cx="50" cy="-50" r="45" stroke-width="10"></circle><path d="M121 -50H211A45 45 0 1 0 200.47 -21.07" stroke-width="10" stroke-linejoin="round"></path><path d="M233 -50H323A45 45 0 1 0 312.47 -21.07" stroke-width="10" stroke-linejoin="round"></path><path d="M347 -100V96" stroke-width="10" stroke-linejoin="round"></path><circle cx="392" cy="-50" r="45" stroke-width="10"></circle><path d="M481 0V-119A26 26 0 0 1 507 -145H511" stroke-width="10" stroke-linejoin="round"></path><path d="M460 -95H511" stroke-width="10" stroke-linejoin="round"></path><path d="M538 0V-100" stroke-width="10" stroke-linejoin="round"></path><path d="M568 0V-100" stroke-width="10" stroke-linejoin="round"></path><path d="M568 -50A45 45 0 0 1 658 -50V0" stroke-width="10" stroke-linejoin="round"></path><path d="M772 0V-196" stroke-width="10" stroke-linejoin="round"></path><circle cx="727" cy="-50" r="45" stroke-width="10"></circle></g><circle cx="538" cy="-122.2" r="12.3" fill="none" stroke="#3558d6" stroke-width="6.3"></circle></svg>"""

CSS = """
@font-face{font-family:"DeepFind Sans";src:url("/fonts/DeepFindSans.woff2") format("woff2");font-weight:100 800;font-style:normal;font-display:swap}
:root{color-scheme:light dark;--fg:#1a1a1a;--muted:#5d5d5d;--line:#e3e3e0;--bg:#fff;--soft:#f6f6f3;--accent:#0b5cad;--warn:#b3261e;--star:#cfd3dc}
@media (prefers-color-scheme:dark){:root{--fg:#ececec;--muted:#a9a9a9;--line:#343434;--bg:#121212;--soft:#1c1c1c;--accent:#86bdf5;--warn:#f2b8b5;--star:#4a4a4a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16.5px/1.6 "DeepFind Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main,footer{max-width:44rem;margin:0 auto;padding-left:1.25rem;padding-right:1.25rem}
.bn{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
article{overflow-wrap:anywhere}
h1{font-size:1.45rem;line-height:1.38;font-weight:650;margin:1.75rem 0 1.25rem}
h2{font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600;margin:2.2rem 0 .5rem}
a{color:var(--accent)}
.note{background:var(--soft);border-left:3px solid var(--muted);padding:.55rem .8rem;margin:0 0 1.25rem;font-size:.92rem}
.note.withdrawn{border-left-color:var(--warn)}
.note.corrected{border-left-color:var(--accent)}
article.earlier{border-left:3px dashed var(--accent);padding-left:1rem}
.versions li{margin:0 0 1rem}.versions .why{margin:.3rem 0}.versions del{background:#fde8e8;color:#8a1c1c}
.versions ins{background:#e6f4ea;text-decoration:underline;color:#14532d}.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);clip-path:inset(50%);white-space:nowrap}.versions .was{color:var(--muted)}
dl{margin:0}
dt{font-size:.75rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}
dd{margin:0}
small{display:block;color:var(--muted);font-size:.86rem;font-weight:400}
.trust{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0 18px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:.1rem 0}
.trust div{padding:.55rem 0 .6rem;min-width:0}
.trust dt{font-size:.7rem}
.trust dd{margin-top:.1rem;font-weight:600;font-size:.93rem}
.trust small{font-size:.78rem;line-height:1.35}
.trust a{overflow-wrap:anywhere}
.trust a.sid{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;overflow-wrap:normal;font-weight:500}
.scale{display:flex;gap:2px;margin:.22rem 0 .12rem}
.scale i{width:.82rem;height:.82rem;background:var(--star);clip-path:polygon(50% 2%,61.8% 36.5%,98% 36.5%,68.7% 58%,79.4% 93%,50% 71.5%,20.6% 93%,31.3% 58%,2% 36.5%,38.2% 36.5%)}
.scale i.on{background:var(--fg)}
.answers{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:1.1rem 0 0}
.answers.four{grid-template-columns:repeat(2,minmax(0,1fr))}
.answers div{background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:.7rem .9rem .8rem;overflow-wrap:anywhere}
.answers dt{font-size:.8rem;text-transform:none;letter-spacing:0;font-weight:600;color:var(--accent)}
.answers dd{margin-top:.22rem;font-size:1.05rem;line-height:1.3;font-weight:650}
.answers small{margin-top:.3rem;font-size:.8rem;line-height:1.4}
.answers div.wide{grid-column:1/-1;padding:.65rem .9rem .75rem}
.answers div.wide dd{margin-top:.2rem;font-size:.93rem;line-height:1.5;font-weight:400}
.rows{margin-top:.25rem}
.rows div{display:grid;grid-template-columns:11.5rem minmax(0,1fr);gap:.75rem;padding:.5rem 0;border-bottom:1px solid var(--line)}
.rows dt{padding-top:.2rem}
.rows dt,.rows dd{min-width:0}
blockquote{margin:0;padding:.4rem 0 .4rem 1rem;border-left:3px solid var(--line);font-size:1.06rem}
p{margin:.25rem 0}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.86em;word-break:normal;overflow-wrap:anywhere}
ul{margin:0;padding-left:1.1rem}
ul.tags{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:.35rem}
ul.tags li{background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:.05rem .6rem;font-size:.86rem}
.tail{margin-top:2.8rem;border-top:1px solid var(--line);font-size:.92rem}
.tailh{margin:1.1rem 0 0;font-size:1rem;font-weight:650}
.tail h2{margin-top:1.5rem}
.tail .rows div{grid-template-columns:9.5rem minmax(0,1fr);padding:.4rem 0}
.cite{background:var(--soft);padding:.6rem .8rem;border-radius:6px}
.citenote{margin:.4rem 0 0;font-size:.84rem;color:var(--muted)}
footer{margin-top:3rem;padding-top:1rem;padding-bottom:2.5rem;border-top:1px solid var(--line);color:var(--muted);font-size:.86rem}
@media (max-width:700px){.trust{grid-template-columns:repeat(2,minmax(0,1fr))}.answers,.answers.four{grid-template-columns:minmax(0,1fr)}}
@media (max-width:560px){.rows div,.tail .rows div{grid-template-columns:minmax(0,1fr);gap:.1rem}h1{font-size:1.3rem}}
""".strip() + "\n" + sitenav.CSS


# ---------- small helpers ----------

def esc(v) -> str:
    return html.escape(str(v), quote=True)


REGISTERED_UNKNOWN = "the registry's dates cannot tell whether it was submitted before the study started"
# 1 Jan 2027, a page read: NCT entries submitted months after the study began said "cannot tell", for a record that had never
# worked it out (30 of them: 18 live, 12 to come). Left out is not the same as looked at and not known (null)
REGISTERED_UNSAID = "this record does not say; the registry entry gives both dates"


def registered_unknown(r: dict) -> str:
    return REGISTERED_UNKNOWN if "preregistered" in (r.get("method") or {}) else REGISTERED_UNSAID


def registered_basis(r: dict) -> str:
    """How "registered in advance" was worked out, where a mapper derived it (second blind read, 5 Dec 2026: a bare "no"
    on a registry record read as "not registered"). ClinicalTrials.gov: the registry's first-submitted date against the
    study's start date (pipeline ctgov/mapper.py, _registered_in_advance)."""
    v = (r.get("method") or {}).get("preregistered")
    if r["source"]["name"] != "ClinicalTrials.gov" or v is None:
        return ""
    # "on or before": the same day counts (A-91: two records submitted on their start date said "before")
    return ("first submitted to the registry on or before the day the study started" if v else
            "first submitted to the registry after the study started") + ", by the registry's dates"


def plain_marks(t: str) -> str:
    """the registry's text without the backslashes its data puts before a bracket or a star (\\[AD\\]); shown so on its own page"""
    return re.sub(r"\\([\[\]*_<>~^])", r"\1", t)


# 24 Dec 2026: 18 written records give one p value with no effect beside it, and their result text compares several doses
# or outcomes: "p value 0.5836" read as the trial's one answer
ONE_P = "for one of the comparisons in the result above, which says which"


def one_of_several(o: dict) -> bool:
    """a p value with no effect to say what it compares, in a result that gives more than one"""
    return not o.get("effect") and len(set(re.findall(r"[pP] ?[=<>\u2264] ?(0?\.\d+)", o["description"]))) > 1


def result_label(r: dict) -> tuple[str, str]:
    """(label, note) for dates.result: for ClinicalTrials.gov it is the registry's completion date (format SPEC)."""
    if r["source"]["name"] == "ClinicalTrials.gov":
        return "Ended", "the registry's completion date"
    return "Result date", ""


def num(v) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def nice_date(d: str) -> str:
    parts = d.split("-")
    if len(parts) == 3:
        return f"{int(parts[2])} {MONTHS[int(parts[1]) - 1]} {parts[0]}"
    if len(parts) == 2:
        return f"{MONTHS[int(parts[1]) - 1]} {parts[0]}"
    return parts[0]


def time_tag(d: str) -> str:
    return f'<time datetime="{esc(d)}">{esc(nice_date(d))}</time>'


def a(url: str, text: str | None = None) -> str:
    return f'<a href="{esc(url)}">{esc(text if text is not None else url)}</a>'


def maybe_link(value: str) -> str:
    return a(value) if value.startswith(("https://", "http://")) else esc(value)


def tier_info(code: str) -> tuple[int, str, str]:
    for i, (c, label, meaning) in enumerate(TIERS, start=1):
        if c == code:
            return i, label, meaning
    raise ValueError(code)


def effect_text(e: dict) -> str:
    s = f"{e['measure']} {num(e['value'])}"
    lo, hi, lvl = e.get("interval_low"), e.get("interval_high"), e.get("interval_level")
    if lo is not None and hi is not None:
        s += f" ({num(lvl)}% interval {num(lo)} to {num(hi)})" if lvl is not None else f" (interval {num(lo)} to {num(hi)})"
    return s


def sample_text(t: dict) -> str | None:
    if t.get("sample_size") is None:
        return None
    n = t["sample_size"]
    return f"{n:,} {t['sample_unit']}" if t.get("sample_unit") else f"{n:,}"


def depositor_text(r: dict) -> str:
    d = r["depositor"]
    if d["kind"] == "import":
        # check of v153, item 8: "DeepFind (import from FORRT Replication Database (FReD))" put brackets inside brackets
        return f"{d.get('name') or 'DeepFind'}, imported from {r['source']['name']}"
    kind = DEPOSITOR_KIND[d["kind"]]
    return f"{d['name']} ({kind})" if d.get("name") else kind


def label_value(v) -> str:
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


# Why a study stopped, in a title, for the stop reasons that bear on the claim (fifth blind read, 5 Dec 2026: "Stopped
# early. Claim tested: ... XL999 can be used safely as tested", read alone as a preview shows it, said the claim, not what
# happened to it, L-page-37). Other reasons stay out of the title: the page says them.
# In the classifier's own full words, as read, not as fact (sixth blind read, A-90: "for lack of efficacy" narrowed "lack of
# efficacy or futility" and stated a model's reading as what happened)
TITLE_REASON = {"Safety and Side Effects": "safety or side effects", "Negative": "lack of efficacy or futility"}
STOP_GLOSS = {"Negative": "lack of efficacy or futility",
              # 24 Dec 2026: the first records that say unclear; the model's check called the bare names unreadable
              "No Context": "the reason does not say enough to judge", "Interim Analysis": "stopped after an interim look",
              "Another Study": "rests on evidence from another trial",
              "Business or Administrative": "a business or administrative reason"}
# Set by the builder from the record store and launch.json: the issued records with a known problem (the store's
# known-problems.json; A-90: a reader of one record could not learn the store calls its answer wrong) and whether crawlers
# are let in (every page's robots tag says the same as the header).
KNOWN: dict = {}
CRAWLERS_OPEN = True


def known_note(r: dict) -> list[str]:
    """What reviews since the record was issued found, in the store's own words, and the answer the format's rule gives."""
    found = KNOWN.get(r["id"]) or []
    if not found:
        return []
    out = ["Reviews since this record was issued found: " + " ".join(k["says"] for k in found)]
    answers = {k.get("answer_if_confirmed") for k in found} - {None}
    if answers:
        # A-91: "by the format's own rule ... should be" was not what the format's validator gives. A-96: the reason
        # given here was the outside-evidence class's for every class, and "may be" where the class itself says "is";
        # the reason is the class's own, above, and the answer is said as the class says it
        a = sorted(answers)[0]
        out.append(f"Its answer to \"Does it count against the claim?\" {answer_verb(found)} \"{a.capitalize()}\", not "
                   f"\"{COUNTS[r['counts_against_claim']][0]}\", for the reason above.")
    # round 5 (6 Dec 2026): earlier versions are served now, so a correction no longer waits on that; A-96: the next
    # version, not "a version 2", which two listed records already are
    if answers and answer_verb(found) == "is":
        # A126-3: a confirmed answer gets a new version that says it (Web, 6 Dec 2026), not only a mapper's fix
        out.append(f"Once a version that says \"{sorted(answers)[0].capitalize()}\", with this reason, passes every check, "
                   f"the record gets version {r['version'] + 1}, with this version kept; until then, read it with this in "
                   "mind.")
    else:
        out.append(f"If a later version of DeepFind's mapper fixes this and passes every check, the record gets version "
                   f"{r['version'] + 1}, with this version kept; until then, read it with this in mind.")
    return out


def answer_verb(found: list) -> str:
    """"is" when a class lists the answer as settled ("so the record's answer is unclear"), "may be" when only if
    something is so ("if the stop rests on such evidence the record's answer is unclear"); A-96"""
    def settled(k):
        said = next((x for x in re.split(r"(?<=[.:;])\s+", k["says"]) if "answer is" in x), "")
        return bool(k.get("answer_if_confirmed")) and bool(said) and not re.search(r"\bif\b", said)
    return "is" if any(settled(k) for k in found) else "may be"


KNOWN_FILE = "https://deepfind.com/known-problems.json"


def description(r: dict, earlier: bool = False) -> str:
    """The summary, and for a record with a known problem a note of it: what a search result, a link preview and the
    page's structured data carry (seventh blind read, A-91: none of them said a record had a known problem)."""
    if earlier:     # A-97: an earlier version's description and structured data carried its claim with no mark
        return f"Version {r['version']}, since corrected: {r['summary']}"
    found = KNOWN.get(r["id"]) or []     # an earlier version's body has no note either (A-96)
    if not found:
        return r["summary"]
    may = f" Its answer {answer_verb(found)} unclear, not yes." if any(k.get("answer_if_confirmed") for k in found) else ""
    return f"{r['summary']} Known problem, listed at {KNOWN_FILE}.{may}"


def title_of(r: dict) -> str:
    """What happened first, with why it stopped where that bears on the claim, then the claim, marked as tested (P-page-2: a
    result never shows the claim as a finding). Audit of 3 Dec: with the kind last, a title cut short in a preview lost
    what happened."""
    claim = r["claim"].rstrip(".")
    kind = FAILURE_TYPE[r["failure_type"]]
    why = [TITLE_REASON[s] for s in TITLE_REASON if s in (r.get("stop_reasons") or [])]
    if r["failure_type"] == "stopped_early" and why:
        kind += " (read as " + ", and as ".join(why) + ")"
    return f"{kind}. Claim tested: {claim} | DeepFind {r['id']}"


def model_text(by: str) -> str:
    """'model:name@version' (or 'rules:name@version') as words. The full name and version stay, so rule 1 holds."""
    name, _, version = by.split(":", 1)[1].partition("@")
    return f"{name} at version {version}" if version else name


def given_by_text(by: str) -> str:
    """Who judged a degree or gave advice. The format's rule 1 calls curated work 'a person at DeepFind'."""
    if by == "source":
        return "the source"
    if by == "depositor":
        return "the depositor"
    if by == "curated":
        return "a person at DeepFind"
    if by.startswith("rules:"):
        return f"DeepFind's fixed rules, {model_text(by)}"
    return f"a model, {model_text(by)}"


def writer(ex: dict, named: bool = False) -> str:
    """who wrote a record: "an AI model, Claude Opus 5.6", with the model's own name in brackets when `named`"""
    m, n = ex["model"], model_name(ex["model"])
    return ("AI models, " if " and " in m else "an AI model, ") + n + (f" ({m})" if named and "(" not in m else "")


def limits_label(r: dict) -> str:
    """what introduces transferability.does_not_apply_when, and whose words it is in (24 Dec 2026: a written record's limits
    are the model's words, and say what the result covers as well as what it does not)"""
    if r.get("extraction"):                      # 1 Jan 2027: a paper's record too, whose origin is "mined"
        return "Limits of this result, in the words of the AI model that wrote the record"
    return f"Where it does not apply, {WHOSE[r['origin']]}"


def model_name(model: str) -> str:
    """"Claude Opus 5.6" from the name an extraction gives ("claude-opus-5-6")"""
    if " and " in (model or ""):                 # 1 Jan 2027: a draft one model wrote and another corrected
        return " and ".join(model_name(x) for x in model.split(" and "))
    if model == "claude-opus (version not recorded)":
        return "Claude Opus (version not recorded)"
    m = re.fullmatch(r"claude-([a-z]+)-(\d+)(?:-(\d+))?", model or "")
    return f"Claude {m[1].capitalize()} {m[2]}" + (f".{m[3]}" if m[3] else "") if m else model


def stop_reasons_by_text(by: str) -> str:
    if by == "source":
        return "the source"
    if by == "curated":
        return "a person at DeepFind, from the source's text"
    if by.startswith("rules:"):          # format 0.1 (Day 7): fixed rules that replace a classifier's misreading, named
        return f"DeepFind's fixed rules, {model_text(by)}, from the source's text"
    if by.startswith("model:anthropic/"):   # 24 Dec 2026: the model that wrote the record, not a classifier
        return f"the AI model that wrote this record, {model_text(by)}, from the source's text"
    return f"a classifier, {model_text(by)}, from the source's text"


def counts_text(r: dict) -> tuple[str, str, str]:
    """The answer to "Does it count against the claim?", what it means for this record, and who worked it out."""
    value = r["counts_against_claim"]
    label, meaning = COUNTS[value]
    reasons = r.get("stop_reasons") or []
    if value == "unclear" and "Another Study" in reasons:
        meaning = "the stop rests on evidence from another trial, so this one does not settle it"
    elif value == "unclear" and reasons:
        meaning = "the source does not say enough, or does not agree with itself, so this one does not settle it"
    elif value == "unclear" and r.get("extraction"):       # 24 Dec 2026: "the source does not say enough to tell" was
        meaning = f"the {'study' if r['source']['name'] == 'PubMed Central' else 'trial'} ran to a result, but does not settle it: its limits say why"     # untrue of a small trial
    if value == "yes" and reasons:
        neg, safe = "Negative" in reasons, "Safety and Side Effects" in reasons
        if neg and safe:
            meaning = f"{YES_NEGATIVE}, and {YES_SAFETY}"
        elif neg:
            meaning = YES_NEGATIVE
        elif safe:
            meaning = YES_SAFETY_HARM if SAFETY_CLAIM.search(r["claim"]) else YES_SAFETY_ONLY
    elif value == "yes" and r["failure_type"] != "opposite_result":
        meaning = "the claim was tested and did not hold"      # harm is named only where the kind of failure allows it
    if reasons:
        how = "worked out from the stop reason" + ("s" if len(reasons) > 1 else "")
    elif r["origin"] in ("deposit", "agent_log"):
        how = "as the depositor reports it"
    else:
        # 24 Dec 2026: a written record's answer is the AI model's judgment of the result, so it says so
        how = "as the AI model that wrote this record judged the source's result" if r.get("extraction") else "from the source's own result"
    return label, meaning, how


def credit(r: dict) -> str:
    return f"DeepFind record {r['id']}, {r['url']}"


def licence_scope(r: dict) -> str:
    name, _ = LICENCES[r["record_licence"]]
    return (f"{name} covers what DeepFind adds (summary sentence, classifications, structure). "
            f"Content from {r['source']['name']} stays under its own terms: {r['source']['licence']}.")


def is_draft(r: dict) -> bool:
    return nrr.is_draft_id(r["id"])


def draft_note(r: dict) -> str:
    return (f"Made by DeepFind's first run on {r['source']['name']} and not yet reviewed by a person. "
            "Its ID starts with DF9: draft IDs are never issued, so this address will never be live.")


def draft_cite(r: dict) -> str:
    src = r["source"]
    return ("Not citable yet: no person has reviewed this draft and its ID will never be issued. Until it is issued, cite "
            f"the source: {src['name']}, {src['record_id']}" + (f", {src['url']}" if src.get("url") else "") + ".")


def draft_licence(r: dict) -> str:
    return (f"Not released for reuse or for training AI models yet: no person has reviewed this draft. Once reviewed and "
            f"issued it will be {LICENCES[r['record_licence']][0]}. Content from {r['source']['name']} stays under its "
            f"own terms: {r['source']['licence']}.")


def version_url(r: dict, n: int | None = None) -> str:
    return f"{r['url']}/v{n or r['version']}"


# 21 Dec 2026 (page read of the fourth issue): a withdrawn record's page read as if it stood everywhere but its notice
WITHDRAWN_BELOW = ("Everything below is kept as it was issued, so that a copy made before it was withdrawn can be put "
                   "right; do not rely on any part of it.")


def citation(r: dict) -> str:
    """the version and its own address (design request 40): a citation leads to what was read, as arXiv and Zenodo do"""
    # the year of the version cited (1 Jan 2027: a version made in 2027 was cited as 2026)
    year = max(r["dates"]["added"], r["dates"].get("updated") or "")[:4]
    gone = " (withdrawn)" if r.get("status") == "withdrawn" else ""
    return f"DeepFind ({year}). Record {r['id']}, version {r['version']}{gone}: {r['summary']} {version_url(r)}"


CITE_NOTE = "The plain address, {url}, cites the record in whatever its current version is."

# ---------- versions (round 5, 6 Dec 2026; design requests 40 and 41) ----------

# {ID: [the store's ledger lines for it, version 1 first]}, set by build.py from ledger/issued.jsonl
HISTORY: dict = {}
# a field of the record, in the page's words, for "Changed:" and the Versions section
FIELD_WORDS = {"summary": "the first line", "claim": "the claim tested", "counts_against_claim": "whether it counts against "
               "the claim", "stop_reasons": "the stop reasons", "stop_reasons_by": "who read the stop reasons",
               "failure_type": "the kind of failure", "failure_degree": "how bad the failure was", "failure_degree_by":
               "who judged how bad", "transferability": "whether it would fail elsewhere", "tested_on": "what it was tested on",
               "method": "the method", "outcome": "what happened", "confidence_tier": "the confidence", "advice": "the advice",
               "tags": "the tags", "entities": "the entities named", "source": "where this record came from", "links": "the links",
               "related": "the related records", "field": "the field", "subject": "the subject"}
COUNTS_WORD = {"yes": "Yes", "no": "No", "unclear": "Unclear"}


def version_words(r: dict, current: dict) -> str:
    """design request 41 (3): "2, the current version, corrected on <date>"; an earlier one says it was corrected"""
    if r["version"] != current["version"]:
        w = f"{r['version']}, an earlier version, since corrected"
    elif r["version"] > 1:
        w = f"{r['version']}, the current version, corrected on {nice_date(corrected_on(r) or r['dates'].get('updated') or '')}"
    else:
        w = "1, the first and current version"
    return esc(w) + ("" if r["status"] == "active" else f" · {esc(r['status'])}")


def history(r: dict) -> list:
    return HISTORY.get(r["id"]) or []


def corrected_on(r: dict) -> str | None:
    """the date of the version this record is at, when it is a correction"""
    h = [e for e in history(r) if e.get("version") == r["version"]]
    return h[0]["date"] if h and r["version"] > 1 else None


def changed_words(e: dict, old: dict | None, new: dict | None) -> str:
    """the fields a version changed, in the page's words; an answer with its from and to"""
    out = []
    for f in e.get("changed") or []:
        w = FIELD_WORDS.get(f, f.replace("_", " "))
        if f == "counts_against_claim" and old and new:
            w += f" (from {COUNTS_WORD.get(old.get(f), old.get(f))} to {COUNTS_WORD.get(new.get(f), new.get(f))})"
        out.append(w)
    return "; ".join(out)


def made_by(e: dict) -> str:
    m = e.get("mapper")
    w = re.match(r"written by (.+?)(?: for DeepFind.*)?$", m or "")     # 1 Jan 2027: "made by written by claude-opus-5-6"
    if w:
        names = [model_name(x) for x in re.split(r" and |, ", w[1])]
        return ("an AI model, " if len(names) == 1 else "AI models, ") + " and ".join(names)
    return f"DeepFind's {m[len('DeepFind '):]}" if m and m.startswith("DeepFind ") else (m or "DeepFind")


def word_diff(a: str, b: str) -> str:
    """a short change word by word (struck through, underlined); a rewrite as Was and Now"""
    import difflib
    wa, wb = a.split(" "), b.split(" ")
    sm = difflib.SequenceMatcher(a=wa, b=wb, autojunk=False)
    if sm.ratio() < 0.5:
        return f'<p class="was">Was: {esc(a)}</p><p>Now: {esc(b)}</p>'
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            out.append(esc(" ".join(wa[i1:i2])))
        if op in ("delete", "replace"):
            # words a reader of the text alone can tell apart (A-97: a text extractor ran the struck and the new words
            # together, "Time to Progression, Progression (one of 2 primary outcomes)")
            out.append(f'<del><span class="vh">[removed: </span>{esc(" ".join(wa[i1:i2]))}<span class="vh">]</span></del>')
        if op in ("insert", "replace"):
            out.append(f'<ins><span class="vh">[added: </span>{esc(" ".join(wb[j1:j2]))}<span class="vh">]</span></ins>')
    return "<p>" + " ".join(out) + "</p>"


def field_text(r: dict, f: str) -> str:
    v = r.get(f)
    if f == "outcome":
        return (v or {}).get("description", "")
    if f == "tested_on":
        return (v or {}).get("description", "")
    if f == "counts_against_claim":
        return COUNTS_WORD.get(v, str(v))
    if isinstance(v, list):
        return "; ".join(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False, sort_keys=True)
    return "" if v is None else str(v)


# each earlier version as published, {ID: {N: record}}, set by build.py from the store's versions/
KEPT: dict = {}


def version_record(r: dict, n: int) -> dict | None:
    return r if n == r["version"] else (KEPT.get(r["id"]) or {}).get(n)


def versions_section(r: dict, current: dict) -> str:
    """newest first: each version, who made it, why, and what changed field by field; links to read each as it was"""
    h = history(current)
    if len(h) < 2:
        return ""
    items = []
    for e in reversed(h):
        n = e["version"]
        rec = version_record(current, n)
        here = " (this page)" if n == r["version"] else ""
        head = (f"<b>Version {n}</b>{here}, {time_tag(e['date'])}, made by {esc(made_by(e))}"
                + ("" if n == current["version"] else f" · {a(version_url(current, n), 'read it as it was')} · "
                   f"{a(version_url(current, n) + '.json', 'as data')}"))
        if n == 1:
            items.append(f"<li>{head}<p class='why'>The first version.</p></li>")
            continue
        prev = version_record(current, n - 1)
        diffs = ""
        if rec and prev:
            for f in e.get("changed") or []:
                if f in ("summary", "claim", "counts_against_claim", "stop_reasons", "outcome", "tested_on"):
                    diffs += f"<p><b>{esc(FIELD_WORDS.get(f, f).capitalize())}</b></p>" + word_diff(field_text(prev, f), field_text(rec, f))
            rest = [FIELD_WORDS.get(f, f) for f in e.get("changed") or []
                    if f not in ("summary", "claim", "counts_against_claim", "stop_reasons", "outcome", "tested_on")]
            if rest:
                diffs += f"<p>Also changed: {esc('; '.join(rest))}.</p>"
        items.append(f"<li>{head}<p class='why'>{esc(e.get('why') or '')}</p>{diffs}</li>")
    return '<h2 id="versions">Versions</h2><ol class="versions" reversed>' + "".join(items) + "</ol>"


def version_links(r: dict, current: dict) -> str:
    """RFC 5829's links between versions"""
    n, cur = r["version"], current["version"]
    out = [f'<link rel="version-history" href="{esc(current["url"])}/versions.json">']
    if n != cur:
        out.append(f'<link rel="latest-version" href="{esc(current["url"])}">')
        out.append(f'<link rel="successor-version" href="{esc(current["url"] if n + 1 == cur else version_url(current, n + 1))}">')
    if n > 1:
        out.append(f'<link rel="predecessor-version" href="{esc(version_url(current, n - 1))}">')
    return "\n".join(out)


def rows(items: list[tuple[str, str]], cls: str = "rows") -> str:
    body = "".join(f"<div><dt>{esc(k)}</dt><dd>{v}</dd></div>" for k, v in items)
    return f'<dl class="{cls}">{body}</dl>'


# ---------- structured data for search engines and crawlers ----------

def json_ld(r: dict, earlier: bool = False) -> str:
    """schema.org data for the page. An earlier version's page describes that version at its own address, never the
    current record's (A-95: all 66 version 1 pages gave the current record's @id, url and files with version 1's words)"""
    src = r["source"]
    based_on = {"@type": "CreativeWork", "name": src["name"], "license": src["licence"]}
    if src.get("record_id"):
        based_on["identifier"] = src["record_id"]
    if src.get("url"):
        based_on["url"] = src["url"]
    dep = r["depositor"]
    if dep["kind"] == "person":
        creator = {"@type": "Person", "name": dep.get("name")}
        if dep.get("id"):
            creator["@id"] = dep["id"]
    else:
        creator = {"@type": "Organization", "name": dep.get("name") or "DeepFind"}
    here = version_url(r) if earlier else r["url"]
    data = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "@id": here,
        "url": here,
        "identifier": r["id"],
        "name": (f"Version {r['version']}, since corrected: " if earlier else "") + title_of(r).split(" | ")[0],
        "description": description(r, earlier),
        "version": r["version"],
        "dateCreated": r["dates"]["added"],
        "creator": creator,
        "publisher": {"@type": "Organization", "name": "DeepFind", "url": SITE},
        "isBasedOn": based_on,
        "license": LICENCES[r["record_licence"]][1],
        "creditText": credit(r),
        "copyrightNotice": licence_scope(r),
        "isAccessibleForFree": True,
        "distribution": [
            {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": here + ".json"},
            {"@type": "DataDownload", "encodingFormat": "text/plain", "contentUrl": here + ".txt"},
        ],
    }
    if earlier:
        data["isPartOf"] = {"@type": "Dataset", "@id": r["url"], "url": r["url"]}   # the record, at its current version
    if r["dates"].get("updated"):
        data["dateModified"] = r["dates"]["updated"]
    if r.get("tags"):
        data["keywords"] = r["tags"]
    if r.get("field"):
        data["about"] = r["field"]
    if (r.get("links") or {}).get("report"):
        data["citation"] = r["links"]["report"]
    if r["status"] == "withdrawn":
        data["creativeWorkStatus"] = "Withdrawn"
    # "</" would end the script element early; JSON allows the escaped slash.
    return json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")


# ---------- the page ----------

def render_html(r: dict, example: bool = False, draft: bool = False, current: dict | None = None) -> str:
    """current: the record's current version, when r is an earlier one (its page at /r/<ID>/v<N>)"""
    current = current or r
    earlier = current is not r and r["version"] != current["version"]
    rid, url = r["id"], r["url"]
    draft = draft or is_draft(r)                 # a draft is marked as one however the page is asked for
    t_no, t_label, t_meaning = tier_info(r["confidence_tier"])
    src = r["source"]
    links = r.get("links") or {}

    scale = "".join('<i class="on"></i>' if i <= t_no else "<i></i>" for i in range(1, 6))
    # The source's own ID on a line of its own, cut with an ellipsis when it is longer than the column; the whole ID is
    # under "Where this record came from" and in the link's title (design request 18)
    source_bits = esc(src["name"])
    if src.get("record_id"):
        source_bits += (f'<a class="sid" href="{esc(src["url"])}" title="{esc(src["record_id"])}">{esc(src["record_id"])}</a>'
                        if src.get("url") else f'<code class="sid">{esc(src["record_id"])}</code>')
    elif src.get("url"):
        source_bits += f'<a class="sid" href="{esc(src["url"])}">link</a>'

    trust = (
        '<dl class="trust" aria-label="Who stands behind this record">'
        f'<div><dt>Confidence</dt><dd>{esc(t_label)}<span class="scale" aria-hidden="true">{scale}</span>'
        f'<small>tier {t_no} of 5: {esc(t_meaning)}</small></dd></div>'
        f"<div><dt>Source</dt><dd>{source_bits}<small>{esc(src['licence'])}</small>"
        + (f"<small>written from it by {esc(writer(r['extraction']))}</small>"
           if r.get("extraction") else "") + "</dd></div>"
        f"<div><dt>Added</dt><dd>{time_tag(r['dates']['added'])}"
        + (f"<small>updated {time_tag(r['dates']['updated'])}</small>" if r["dates"].get("updated") else "")
        + "</dd></div>"
        f"<div><dt>Deposited by</dt><dd>{esc(depositor_text(r))}</dd></div>"
        "</dl>"
    )

    counts_label, counts_meaning, counts_how = counts_text(r)
    kind = esc(FAILURE_TYPE[r["failure_type"]])
    if r.get("stop_reasons"):
        label = "stop reason" if len(r["stop_reasons"]) == 1 else "stop reasons"
        # the category's name as the source's classifier gives it, and what it means where the name alone misleads
        # (fifth blind read, 5 Dec 2026: "stop reason: Negative" read as a negative result, not lack of efficacy)
        named = [s + (f" ({STOP_GLOSS[s]})" if s in STOP_GLOSS else "") for s in r["stop_reasons"]]
        kind += f"<small>{label}: {esc('; '.join(named))}</small>"
        kind += f"<small>assigned by: {esc(stop_reasons_by_text(r['stop_reasons_by']))}</small>"
    scope_label, scope_meaning = scope_words(r)
    judge = scope_judge(r)
    scope = f"{esc(scope_label)}<small>{esc(scope_meaning + (', ' + judge if judge else ''))}</small>"
    # The answers a reader came for, as plain questions, right under the trust strip (design rule 5).
    counted = f"{esc(counts_label)}<small>{esc(counts_meaning)}</small><small>{esc(counts_how)}</small>"
    if r["status"] == "withdrawn":
        counted = (f"Withdrawn<small>{esc('Do not rely on it. As issued, it said: ' + counts_label + ', ' + counts_meaning)}"
                   "</small>")
    answers = [
        ("Does it count against the claim?", counted),
        ("Kind of failure", kind),
        ("Would it fail elsewhere too?", scope),
    ] + ([("How bad was the failure?", esc(DEGREE[r["failure_degree"]])
           + f"<small>judged by: {esc(given_by_text(r['failure_degree_by']))}</small>")]
         if r.get("failure_degree") else [])
    key = rows(answers, "answers four" if len(answers) == 4 else "answers")
    if r["transferability"].get("does_not_apply_when"):
        # where the failure does not apply, in the source's or the depositor's words, as a strip across the foot of the
        # tiles: inside a tile a long answer stretched all of them to its height (design request 18)
        key = key[:-len("</dl>")] + (f'<div class="wide"><dt>{esc(limits_label(r))}</dt>'
                                     f'<dd>{esc(r["transferability"]["does_not_apply_when"])}</dd></div></dl>')

    parts = [f"<h1>{esc(r['summary'])}</h1>"]
    if earlier:
        # design request 41 (4): an earlier version says so first, and where the current one is
        e_next = [e for e in history(current) if e["version"] > r["version"]]
        since = "; ".join(changed_words(e, version_record(current, e["version"] - 1), version_record(current, e["version"]))
                          for e in e_next)
        parts.append(f'<p class="note corrected"><strong>An earlier version.</strong> This is version {r["version"]} of '
                     f'{esc(rid)}. It has been corrected: version {current["version"]} is the current one, at '
                     f'{a(url)}. Changed since: {esc(since)}.</p>')
    elif r["version"] > 1 and not draft and not example:
        # design request 41 (1): a correction that changes what a reader concludes is said under the first line
        e = next((x for x in history(r) if x["version"] == r["version"]), None)
        if e and e.get("material"):
            parts.append(f'<p class="note corrected"><strong>Corrected on {time_tag(e["date"])}.</strong> This is version '
                         f'{r["version"]}. Changed: {esc(changed_words(e, version_record(r, r["version"] - 1), r))}. '
                         f'<a href="#versions">What changed, and why</a> · '
                         f'{a(version_url(r, r["version"] - 1), "the previous version")}</p>')
    if known_note(r) and not draft and not example and not earlier:
        parts.append('<p class="note known"><strong>Known problem.</strong> ' + esc(" ".join(known_note(r))) + "</p>")
    if r["status"] == "withdrawn":
        parts.append(f'<p class="note withdrawn"><strong>Withdrawn.</strong> {esc(r["withdrawal_reason"])} '
                     f'{esc(WITHDRAWN_BELOW)}</p>')
    if example:
        parts.append('<p class="note"><strong>Example page.</strong> This ID is an example and has not been issued.</p>')
    if draft:
        parts.append(f'<p class="note"><strong>Draft record.</strong> {esc(draft_note(r))}</p>')
    parts += [trust, key]

    parts.append(f"<h2>The claim tested</h2><blockquote>{esc(r['claim'])}</blockquote>")

    tested = [("What", esc(r["tested_on"]["description"]))]
    if sample_text(r["tested_on"]):
        tested.append(("Sample", esc(sample_text(r["tested_on"]))))
    parts.append("<h2>Tested on</h2>" + rows(tested))

    m = r.get("method") or {}
    method = []
    if m.get("description"):
        method.append(("How", esc(m["description"])))
    if m.get("design"):
        method.append(("Design", esc(m["design"])))
    if m.get("preregistered") is not None:
        basis = registered_basis(r)
        method.append(("Registered in advance", num(m["preregistered"]) + (f"<small>{esc(basis)}</small>" if basis else "")))
    elif r["source"]["name"] == "ClinicalTrials.gov":   # said, not left out (A-90: 38 records left the row out silently)
        method.append(("Registered in advance", f"not known<small>{esc(registered_unknown(r))}</small>"))
    if method:
        parts.append("<h2>Method</h2>" + rows(method))

    o = r["outcome"]
    outcome = [("Result", esc(o["description"]))]
    if o.get("effect"):
        outcome.append(("Effect", esc(effect_text(o["effect"]))))
    if o.get("original_effect"):
        outcome.append(("Original study's effect", esc(effect_text(o["original_effect"]))))
    if o.get("p_value") is not None:
        outcome.append(("p value", esc(num(o["p_value"])) + (f"<small>{esc(ONE_P)}</small>" if one_of_several(o) else "")))
    if r["dates"].get("result"):
        label, note = result_label(r)
        outcome.append((label, time_tag(r["dates"]["result"]) + (f"<small>{esc(note)}</small>" if note else "")))
    parts.append("<h2>What happened</h2>" + rows(outcome))

    adv = r.get("advice")
    if adv:
        arows = []
        if adv.get("recommended_action"):
            arows.append(("Recommended", esc(ACTION[adv["recommended_action"]])))
        if adv.get("recommended_alternative"):
            arows.append(("Recommended instead", esc(adv["recommended_alternative"])))
        if adv.get("risk"):
            arows.append(("Risk of ignoring it", esc(RISK[adv["risk"]])))
        if adv.get("evidence_location"):
            arows.append(("Where in the source", esc(adv["evidence_location"])))
        # who gave it is in the heading (design request 35): "Advice from the source", "Advice from the depositor"
        parts.append(f"<h2>Advice from {esc(given_by_text(adv['by']))}</h2>" + rows(arows))

    link_rows = [(label, a(links[k])) for k, label in LINK_LABELS if links.get(k)]
    if link_rows:
        parts.append("<h2>Links</h2>" + rows(link_rows))

    subject = []
    if r.get("field"):
        subject.append(("Field", esc(r["field"])))
    if r.get("tags"):
        subject.append(("Keywords", '<ul class="tags">' + "".join(f"<li>{esc(t)}</li>" for t in r["tags"]) + "</ul>"))
    for e in r.get("entities") or []:
        val = esc(e["name"]) + (f" <small>{maybe_link(e['id'])}</small>" if e.get("id") else "")
        subject.append((e["type"].capitalize(), val))
    if subject:
        parts.append("<h2>Subject</h2>" + rows(subject))

    srows = [("Source", esc(src["name"]))]
    if src.get("record_id"):
        srows.append(("Source's own ID", f"<code>{esc(src['record_id'])}</code>"))
    if src.get("url"):
        srows.append(("Link", a(src["url"])))
    srows += [
        ("Source's terms", esc(src["licence"])),
        ("Taken on", time_tag(src["retrieved"])),
        ("What DeepFind changed", esc(src["changes"])),
    ]
    labels = src.get("original_labels") or {}
    aim = labels.get("briefSummary")
    if isinstance(aim, str) and aim.strip():
        # loop run 1 (Web, 1 Dec 2026): the source's own account of what the study set out to do, for the reader and Kelp;
        # the aim as registered, never a finding
        srows.append(("What it set out to do, in the source's words", f"<blockquote>{esc(plain_marks(aim.strip()))}</blockquote>"
                      "<small>The aim as the source registered it, not a result.</small>"))
        labels = {k: v for k, v in labels.items() if k != "briefSummary"}
    if labels:
        # Shown as values, never as headings, so the source's own spelling and case survive.
        items = "".join(f"<li><code>{esc(k)}</code>: <code>{esc(label_value(v))}</code></li>" for k, v in labels.items())
        srows.append(("The source's own codes", f"<ul>{items}</ul>"))
    srows += [("How it got here", esc(ORIGIN[r["origin"]])), ("Work done by", esc(PERFORMED_BY[r["performed_by"]]))]
    dep = r["depositor"]
    if dep.get("id"):
        srows.append(("Depositor ID", maybe_link(dep["id"])))
    parts.append("<h2>Where this record came from</h2>" + rows(srows))

    ex = r.get("extraction")
    if ex:
        xrows = [("Written by", esc(writer(ex, True))), ("Its instructions", esc(ex["prompt_version"])),
                 ("Where in the source", esc(ex["evidence_location"]))]
        if ex.get("evidence_quote"):
            xrows.append(("Passage", f"<blockquote>{esc(ex['evidence_quote'])}</blockquote>"))
        xrows.append(("Checked by", esc(PAPER_CHECKS)))
        if r["origin"] == "import":            # 24 Dec 2026: written from a registry entry, not pulled out of a paper
            xrows = [("Written by", esc(writer(ex, True))),
                     ("Its instructions", esc(ex["prompt_version"])),
                     ("Written from", maybe_link(ex["evidence_location"]) if "://" not in ex["evidence_location"] else
                      esc(ex["evidence_location"])),
                     ("Checked by", esc(WRITTEN_CHECKS))]
        parts.append("<h2>How it was written</h2>" + rows(xrows))

    if r.get("related"):
        rel = [(RELATION[x["relation"]], a(f"{SITE}/r/{x['id']}", x["id"])) for x in r["related"]]
        parts.append("<h2>Related records</h2>" + rows(rel))

    here = version_url(r) if earlier else url
    formats = " · ".join([a(here, "Page"), a(here + ".json", "Data (JSON)"), a(here + ".txt", "Plain text")]
                         # A125-2: the record with its known problems, readable where robots.txt keeps its data from
                         # assistants, linked from the page robots.txt leaves open
                         + ([] if draft or example else [a(url + "/with-notes.json", "Data with notes")])
                         + ([] if draft or example else [a(url + "/versions.json", "Every version, as data")])
                         + [a(BULK_URL, "All records")])
    # Everything for citing and reusing the record: all of it on the page and open (rule 4), set quieter after the content.
    licence_row = (esc(draft_licence(r)) if draft else
                   a(LICENCES[r["record_licence"]][1], LICENCES[r["record_licence"]][0])
                   + f"<small>Credit: {esc(credit(r))}</small>"
                   + f"<small>{esc(licence_scope(r).split('. ', 1)[1])}</small>")
    tail = ['<section class="tail"><p class="tailh">For citing and reuse</p>', "<h2>This record</h2>" + rows([
        ("ID", f"<code>{esc(rid)}</code>" + ("<small>a draft ID: never issued</small>" if draft else "")),
        ("Address", f"<code>{esc(url)}</code><small>never live: drafts are not published</small>" if draft else a(url)),
        ("Version", version_words(r, current)),
    ] + ([] if draft or example else [("This version", a(version_url(r)))]) + [
        ("Licence", licence_row),
        ("Format", a(FORMAT_URL, f"Negative Result Record {r['format_version']}")),
        ("Content hash", f"<code>{esc(r['content_hash'])}</code>"
         "<small>a fingerprint of the record's content, for spotting copies and changes</small>"),
        ("Also available as", "None yet: a draft is not published" if draft else formats),
    ]), ("" if draft or example else versions_section(r, current)),
        f'<h2>Cite this record</h2><p class="cite">{esc(draft_cite(r) if draft else citation(r))}</p>'
        + ("" if draft else '<p class="citenote">The full reference, for a paper or a dataset\'s notes; to credit reuse, the '
           f'Credit line above is enough. {esc(CITE_NOTE.format(url=url))}</p>'), "</section>"]
    parts.append("".join(tail))

    # an earlier version is never indexed; its links are followed only once crawlers are let in (launch.json)
    # a record with a known problem stays out of indexes once crawlers are let in, until it is clean (Web, 6 Dec 2026)
    robots = ("noindex, nofollow" if draft else "noindex, follow" if example or (earlier and CRAWLERS_OPEN) else
              "noindex, follow" if CRAWLERS_OPEN and KNOWN.get(r["id"]) else
              "index, follow, max-snippet:-1" if CRAWLERS_OPEN else "noindex, nofollow")
    title = (f"Version {r['version']}, since corrected: " if earlier else "") + title_of(r)
    head = f"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{ICONS}
<title>{esc(title)}</title>
<meta name="description" content="{esc(description(r, earlier))}">
<meta name="robots" content="{robots}">
{"" if draft else ("" if earlier else f'<link rel="canonical" href="{esc(url)}">' + chr(10)) + ("" if example else version_links(r, current) + chr(10)) + f"""<link rel="alternate" type="application/json" href="{esc(here)}.json" title="This record as data">
<link rel="alternate" type="text/plain" href="{esc(here)}.txt" title="This record as plain text">
""" + ("" if example else f"""<link rel="alternate" type="application/json" href="{esc(url)}/with-notes.json" title="This record with its notes: any known problem, its versions and its citation, as data">
""") + f"""<meta property="og:type" content="article">
<meta property="og:site_name" content="DeepFind">
<meta property="og:title" content="{esc(title.split(' | ')[0])}">
<meta property="og:description" content="{esc(description(r, earlier))}">
<meta property="og:url" content="{esc(here)}">
<script type="application/ld+json">
{json_ld(r, earlier)}
</script>"""}
<style>
{CSS}
</style>"""

    body = "\n".join(parts)
    return f"""<!doctype html>
<html lang="en">
<head>
{head}
</head>
<body>
{sitenav.bar(LOGO, sitenav.RECORD_BACK)}
<main>
<article data-record-id="{esc(rid)}"{' class="earlier"' if earlier else ""}>
{body}
</article>
</main>
<footer>
{sitenav.footer_nav()}
<p>{esc(SITE_LINE)}</p>
<p>{"This draft is not released: no person has reviewed it, so it is not for citing, reuse or training AI models yet. Issued records are " + a(LICENCES[r["record_licence"]][1], LICENCES[r["record_licence"]][0]) + "." if draft else "Records are " + a(LICENCES[r["record_licence"]][1], LICENCES[r["record_licence"]][0]) + ": reuse them freely, including for training AI models, and credit each by its ID and link."} Content taken from a source stays under that source's terms.</p>
<p>Written on the {a(FORMAT_URL, "Negative Result Record")} format {esc(r['format_version'])} (CC0).</p>
</footer>
{sitenav.menu()}
</body>
</html>
"""


# ---------- the text file ----------

def render_txt(r: dict, example: bool = False, draft: bool = False, current: dict | None = None) -> str:
    draft = draft or is_draft(r)
    current = current or r
    earlier = current is not r and r["version"] != current["version"]
    t_no, _, t_meaning = tier_info(r["confidence_tier"])
    src, links, o, m = r["source"], r.get("links") or {}, r["outcome"], r.get("method") or {}
    L = [r["summary"], ""]
    if earlier:
        e_next = [e for e in history(current) if e["version"] > r["version"]]
        since = "; ".join(changed_words(e, version_record(current, e["version"] - 1), version_record(current, e["version"]))
                          for e in e_next)
        L += [f"An earlier version: this is version {r['version']} of {r['id']}. It has been corrected: version "
              f"{current['version']} is the current one, at {r['url']}. Changed since: {since}.", ""]
    elif r["version"] > 1 and not draft and not example:
        e = next((x for x in history(r) if x["version"] == r["version"]), None)
        if e and e.get("material"):
            L += [f"Corrected on {e['date']}: this is version {r['version']}. Changed: "
                  f"{changed_words(e, version_record(r, r['version'] - 1), r)}. Why: {e.get('why') or ''}", ""]
    if known_note(r) and not draft and not example and not earlier:
        L += ["Known problem: " + " ".join(known_note(r)), ""]
    if example:
        L += ["Example record: this ID is an example and has not been issued.", ""]
    if draft:
        L += ["Draft record: " + draft_note(r), ""]
    if r["status"] == "withdrawn":
        L += [f"Withdrawn: {r['withdrawal_reason']} {WITHDRAWN_BELOW}", ""]
    L += [f"Record {r['id']}, version {r['version']}, {r['status']}",
          f"Address: {r['url']}"] + ([] if draft or example else [f"This version: {version_url(r)}",
                                                                  f"Every version, as data: {r['url']}/versions.json"]) + [
          f"Data: {(version_url(r) if earlier else r['url'])}.json",
          "",
          f"Claim tested: {r['claim']}",
          f"Tested on: {r['tested_on']['description']}"]
    if r["tested_on"].get("sample_size") is not None:
        L.append(f"Sample: {r['tested_on']['sample_size']}" + (f" {r['tested_on']['sample_unit']}" if r["tested_on"].get("sample_unit") else ""))
    if m.get("description"):
        L.append(f"Method: {m['description']}")
    if m.get("design"):
        L.append(f"Design: {m['design']}")
    if m.get("preregistered") is not None:
        basis = registered_basis(r)
        L.append(f"Registered in advance: {num(m['preregistered'])}" + (f" ({basis})" if basis else ""))
    elif r["source"]["name"] == "ClinicalTrials.gov":
        L.append(f"Registered in advance: not known ({registered_unknown(r)})")
    L.append(f"What happened: {o['description']}")
    if o.get("effect"):
        L.append(f"Effect: {effect_text(o['effect'])}")
    if o.get("original_effect"):
        L.append(f"Original study's effect: {effect_text(o['original_effect'])}")
    if o.get("p_value") is not None:
        L.append(f"p value: {num(o['p_value'])}" + (f" ({ONE_P})" if one_of_several(o) else ""))
    if r["dates"].get("result"):
        label, note = result_label(r)
        L.append(f"{label}: {r['dates']['result']}" + (f" ({note})" if note else ""))
    kind = r["failure_type"] + (f" (stop reasons: {'; '.join(s + (f' ({STOP_GLOSS[s]})' if s in STOP_GLOSS else '') for s in r['stop_reasons'])}; assigned by "
                                f"{r['stop_reasons_by']})" if r.get("stop_reasons") else "")
    _, counts_meaning, counts_how = counts_text(r)
    L += [f"Kind of failure: {kind}",
          f"Does it count against the claim: {r['counts_against_claim']} ({counts_meaning}; {counts_how})",
          f"Would it fail elsewhere too: {r['transferability']['scope']} ({scope_words(r)[1]}"
          + (f", {scope_judge(r)})" if scope_judge(r) else ")")]
    if r["transferability"].get("does_not_apply_when"):
        L.append(f"{limits_label(r)}: {r['transferability']['does_not_apply_when']}")
    if r.get("failure_degree"):
        L.append(f"How bad was the failure: {r['failure_degree']} ({DEGREE[r['failure_degree']].split(': ', 1)[1]}; "
                 f"judged by {r['failure_degree_by']})")
    L += [f"Confidence tier: {r['confidence_tier']} (tier {t_no} of 5: {t_meaning})", ""]
    adv = r.get("advice")
    if adv:
        L.append(f"Advice (given by {adv['by']}):")
        if adv.get("recommended_action"):
            L.append(f"- action: {adv['recommended_action']}")
        if adv.get("recommended_alternative"):
            L.append(f"- instead: {adv['recommended_alternative']}")
        if adv.get("risk"):
            L.append(f"- risk of ignoring it: {adv['risk']}")
        if adv.get("evidence_location"):
            L.append(f"- where in the source: {adv['evidence_location']}")
        L.append("")

    if r.get("field"):
        L.append(f"Field: {r['field']}")
    if r.get("tags"):
        L.append("Keywords: " + "; ".join(r["tags"]))
    for e in r.get("entities") or []:
        L.append(f"Entity: {e['name']} ({e['type']}" + (f", {e['id']})" if e.get("id") else ")"))
    present = [(k, label) for k, label in LINK_LABELS if links.get(k)]
    if present:
        L.append("Links:")
        L += [f"- {label}: {links[k]}" for k, label in present]
    L += ["", f"Source: {src['name']}"]
    if src.get("record_id"):
        L.append(f"- source's own ID: {src['record_id']}")
    if src.get("url"):
        L.append(f"- link: {src['url']}")
    L += [f"- source's terms: {src['licence']}",
          f"- taken on: {src['retrieved']}",
          f"- what DeepFind changed: {src['changes']}"]
    for k, v in (src.get("original_labels") or {}).items():
        L.append(f"- source label {k}: {label_value(v)}")
    L += [f"How it got here: {r['origin']} ({ORIGIN[r['origin']].lower()})",
          f"Work done by: {r['performed_by']}",
          f"Deposited by: {depositor_text(r)}" + (f", {r['depositor']['id']}" if r["depositor"].get("id") else "")]
    ex = r.get("extraction")
    if ex:
        if r["origin"] == "import":
            L += [f"Written by: {writer(ex, True)}, instructions {ex['prompt_version']}",
                  f"Written from: {ex['evidence_location']}", f"Checked by: {WRITTEN_CHECKS}"]
        else:
            L += [f"Written by: {writer(ex, True)}, instructions {ex['prompt_version']}",
                  f"Where in the source: {ex['evidence_location']}", f"Checked by: {PAPER_CHECKS}"]
        if ex.get("evidence_quote") and r["origin"] != "import":
            L.append(f"Passage: {ex['evidence_quote']}")
    for x in r.get("related") or []:
        L.append(f"Related ({x['relation']}): {SITE}/r/{x['id']}")
    L += [f"Added: {r['dates']['added']}"]
    if r["dates"].get("updated"):
        L.append(f"Updated: {r['dates']['updated']}")
    L += [f"Content hash: {r['content_hash']}"]
    L += ([f"Licence: {draft_licence(r)}"] if draft else
          [f"Licence: {r['record_licence']} ({LICENCES[r['record_licence']][1]}). {licence_scope(r)}", f"Credit: {credit(r)}"])
    L += [f"Format: Negative Result Record {r['format_version']}, {FORMAT_URL}",
          "",
          draft_cite(r) if draft else f"Cite as: {citation(r)}",
          ] + ([] if draft else [CITE_NOTE.format(url=r["url"])]) + [
          "This record reports one attempt. Whether it counts against the claim is about this attempt alone, not a verdict on the claim.",
          ""]
    return "\n".join(L)


DRAFT_DATA_NOTICE = ("A draft: no person has reviewed this record and its ID will never be issued. It is not released for "
                     "reuse or for training AI models; its record_licence applies only once a reviewed version is issued.")


def render_json(r: dict, draft: bool = False) -> str:
    """Check of v153, item 1: a draft's own data said "record_licence": "CC-BY-4.0" while its page said it is not released.
    A draft's data file wraps the record (unchanged, format 0.1) in a notice, so a copy of the data carries it."""
    if draft or is_draft(r):
        return json.dumps({"draft_notice": DRAFT_DATA_NOTICE, "record": r}, ensure_ascii=False, indent=2) + "\n"
    return json.dumps(r, ensure_ascii=False, indent=2) + "\n"


def with_breaks(page: str, r: dict) -> str:
    """Check of v153, item 7: long judge names break after "/", "_" and "@", not in the middle of a word."""
    head, sep, body = page.partition("<body")
    for key in ("stop_reasons_by", "failure_degree_by", "scope_by"):
        by = r.get(key) or ""
        if ":" in by:
            name = by.split(":", 1)[1].partition("@")[0]
            body = body.replace(esc(name), re.sub(r"([/_@])", r"\1<wbr>", esc(name)))
    return head + sep + body


def render_version(record: dict, current: dict, outdir: Path, stored: bytes) -> dict[str, Path]:
    """an earlier version at /r/<ID>/v<N>: its page and text say what it is; its data is the store's file, byte for byte"""
    errors, _ = nrr.validate(record)
    if errors:
        raise ValueError(f"{record['id']} version {record['version']} is not valid:\n  " + "\n  ".join(errors))
    folder = Path(outdir) / "r" / record["id"]
    folder.mkdir(parents=True, exist_ok=True)
    n = record["version"]
    out = {"html": folder / f"v{n}.html", "json": folder / f"v{n}.json", "txt": folder / f"v{n}.txt"}
    out["html"].write_text(with_breaks(render_html(record, current=current), record), encoding="utf-8")
    out["json"].write_bytes(stored)
    out["txt"].write_text(render_txt(record, current=current), encoding="utf-8")
    return out


def render(record: dict, outdir: Path, example: bool = False, draft: bool = False) -> dict[str, Path]:
    errors, _ = nrr.validate(record)
    if errors:
        raise ValueError("record is not valid, not rendered:\n  " + "\n  ".join(errors))
    if is_draft(record) and not draft:
        raise ValueError(f"{record['id']} is a draft ID (DF9...): drafts are never published. "
                         "Use --draft for a review copy, which says it is a draft and is kept out of search indexes.")
    folder = Path(outdir) / "r"
    folder.mkdir(parents=True, exist_ok=True)
    rid = record["id"]
    out = {
        "html": folder / f"{rid}.html",
        "json": folder / f"{rid}.json",
        "txt": folder / f"{rid}.txt",
    }
    out["html"].write_text(with_breaks(render_html(record, example, draft), record), encoding="utf-8")
    out["json"].write_text(render_json(record, draft), encoding="utf-8")
    out["txt"].write_text(render_txt(record, example, draft), encoding="utf-8")
    return out


def main(argv: list[str]) -> int:
    args = [x for x in argv if not x.startswith("--")]
    if len(args) != 2:
        print(__doc__)
        return 2
    record = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    try:
        out = render(record, Path(args[1]), example="--example" in argv, draft="--draft" in argv)
    except ValueError as exc:
        print(exc)
        return 1
    for p in out.values():
        print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
