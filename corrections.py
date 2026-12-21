"""/corrections and /withdrawn: how a record is corrected, and the records that were withdrawn (10 Dec 2026).

The design's "How records are corrected" (About) and "Withdrawn records" (Find), from the simple pages prototype
(claude/plain-pages/corrections_page.py; design requests 41 to 46), joined the Menu once version serving was live
(sitenav.py). The design is the layout; the words say only what the live site does (Web, 10 Dec 2026, 11:06: the
prototype is for the UI, the site's rules for what is said). So the parts about the report form, signing in with ORCID,
a correction being checked and a removed record are left out until those are built, and every example is a real record.
"""
import html

e = html.escape

TITLE = "How records are corrected | DeepFind, the library of failed attempts"
DESC = ("How a DeepFind record is corrected in the open: a new version, every earlier version kept at its own address, "
        "and records withdrawn with the reason.")
WD_TITLE = "Withdrawn records | DeepFind, the library of failed attempts"
WD_DESC = "Records DeepFind has withdrawn, each with why, kept readable so a citation to it still leads somewhere."

LEDE = ("A record can be wrong. DeepFind corrects it in the open: the record gets a new version, and every earlier version "
        "stays readable at its own address.")
VERSION = [
    "When anything in a record changes, it becomes a new version. The record lists its versions, each with the date, who "
    "made it and why.",
    "If the change alters what a reader would conclude (the claim, an answer, the kind of failure, what happened or the "
    "confidence), a note under the record's first line says so.",
]
CITE = ("Each version keeps its own address, such as /r/<ID>/v1, and the line to cite a record by names its version. The "
        "record's plain address always gives its current version.")
KNOWN = ("A problem that reviews have found but no new version has fixed yet is noted at the top of the record's page "
         "instead, and listed, with what a reader may get wrong, in known-problems.json.")
WITHDRAWN = [
    "A record that should not have been a record is withdrawn: a duplicate, a claim that misstated what was tested, "
    "something that is not a failed attempt, or a source that was itself withdrawn.",
    "Its page stays, marked withdrawn, and says why, with the record to use instead when there is one, so a citation to it still leads somewhere. "
    "A withdrawn record is never counted or listed in an answer, nor in the library but for its list of withdrawn records.",
]
NONE_YET = "None has been withdrawn so far."

CSS = """
.corr section{margin-top:2rem}
.corr h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .35rem}
.corr p{margin:.35rem 0 0}
.corr ul.ex{list-style:none;margin:.7rem 0 0;padding:0;display:grid;gap:6px}
.corr ul.ex a{display:block;padding:.55rem .85rem;border:1px solid var(--line);border-radius:12px;background:var(--soft);text-decoration:none;font-weight:550}
.corr ul.ex a:hover{border-color:var(--brand)}
"""


def _links(items: list) -> str:
    return ('<ul class="ex">' + "".join(f'<li><a href="{e(h)}">{e(t)}</a></li>' for t, h in items) + "</ul>") if items else ""


def body(corrected: list, n_corrected: int, withdrawn: list) -> str:
    """corrected: IDs of records with more than one version, oldest first; withdrawn: [(ID, summary)]"""
    ex = []
    if corrected:
        i = corrected[0]
        ex = [("A corrected record: its note, its versions and why each was made", f"/r/{i}"),
              ("The same record, version 1, at its own address", f"/r/{i}/v1")]
    made = (f"So far, DeepFind has corrected {n_corrected:,} of the records it has issued." if n_corrected
            else "No record has been corrected so far.")
    secs = [
        ("version", "A correction makes a new version", "".join(f"<p>{e(p)}</p>" for p in VERSION + [made]) + _links(ex)),
        ("cite", "Citing one version", f"<p>{e(CITE)}</p>"),
        ("known", "Known problems", f"<p>{e(KNOWN)}</p>" + _links([("Every known problem, as data", "/known-problems.json")])),
        ("withdrawn", "Withdrawn, not corrected", "".join(f"<p>{e(p)}</p>" for p in WITHDRAWN)
         + (f"<p>{e(NONE_YET)}</p>" if not withdrawn else "") + _links([("Withdrawn records", "/withdrawn")])),
    ]
    return ('<div class="corr"><h1 class="big">How records are corrected</h1>'
            f'<p class="lede">{e(LEDE)}</p>'
            + "".join(f'<section id="{k}"><h2>{e(t)}</h2>{h}</section>' for k, t, h in secs) + "</div>")


def withdrawn_body(withdrawn: list) -> str:
    rows = ("<p>" + e(NONE_YET) + "</p>") if not withdrawn else (
        '<ol class="hits">' + "".join(f'<li><a class="s" href="/r/{e(i)}">{e(s)}</a></li>' for i, s in withdrawn) + "</ol>")
    return ('<div class="corr"><h1 class="big">Withdrawn records</h1>'
            f'<p class="lede">{e(WITHDRAWN[0])}</p><p>{e(WITHDRAWN[1])}</p>{rows}'
            + _links([("How records are corrected", "/corrections")]) + "</div>")
