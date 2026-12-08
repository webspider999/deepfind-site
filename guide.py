"""/guide: how DeepFind works, for people, and the same parts for Kelp on the front door (release of 8 Dec 2026, D3).

Every sentence but the Kelp part's is a sentence the site already says, taken from where it is said at build time (the home
page, the footer, /r, /api, llms.txt and the search's own rules()), so the guide can never say more than the pages and the
code it describes: check_site.py fails on a guide sentence that no other page or rules() holds. The prototype's guide
(claude/search-front-door, GUIDE) described the Yes/No search, kinds of failure and confidence tiers the records do not
vary in, and is not copied (the build prompt of 8 Dec: never copy a sentence about records from a prototype).

parts(src) -> [(id, title, [paragraph or [list items]])]; page_body(), kelp_items() and sheet() lay the same parts out
for the page, Kelp's answers and the guide on Kelp's sheet.
"""
import html
import json
import re

KELP = [
    "Kelp is the octopus on DeepFind's front page.",
    "Type into the box under him and he brings the search's answer on his sheet; open a line of it and the record opens "
    "as its own page beside him.",
    "He answers questions about DeepFind from this guide and, on a record's page, from that page's own notes, and says so "
    "when they do not answer.",
    "He does not search on his own, judge a record or give advice.",
]
# Kelp's part is the only new text in the guide: what Kelp does, checked against the front door's own code by check_site.


def sentence_with(text: str, needle: str) -> str:
    """the one sentence of `text` that holds `needle` (a sentence ends at '. ' before a capital letter)"""
    found = [s for s in re.split(r"(?<=\.)\s+(?=[A-Z])", text.strip()) if needle in s]
    if len(found) != 1:
        raise SystemExit(f"guide: {len(found)} sentences hold {needle!r}: the page it is taken from changed")
    return found[0]


def parts(src: dict) -> list:
    """src: the site's own words, passed by build.py (see build.guide_sources)."""
    r = src["rules"]                                   # {rule id: sentence}, api/search.py rules()
    return [
        ("what", "What DeepFind is", [src["home_lede"], src["holds"], src["verdicts"], src["site_line"], src["coverage"]]),
        ("search", "How to search", [[r[k] for k in r]]),
        ("id", "Opening a record by its ID", [r["ids"], src["id_line"]]),
        ("library", "The library", [src["library"], src["library_line"], src["stars"]]),
        ("record", "Reading a record", [src["read_whole"], src["counts_line"]]),
        ("known", "Known problems", [src["known"]]),
        ("cite", "Citing and reuse", [src["licence"], src["cite_exactly"]]),
        ("programs", "For programs and AI models", [src["api_lede"], src["programs"]]),
        ("kelp", "Kelp", [" ".join(KELP)]),
    ]


def _p(x) -> str:
    if isinstance(x, list):
        return '<ul class="plain">' + "".join(f"<li>{html.escape(s)}</li>" for s in x) + "</ul>"
    return f"<p>{html.escape(x)}</p>"


def page_body(ps: list) -> str:
    toc = '<nav class="parts" aria-label="Parts of the guide">' + "".join(
        f'<a href="#{i}">{html.escape(t)}</a>' for i, t, _ in ps) + "</nav>"
    secs = "".join(f'<section id="{i}"><h2>{html.escape(t)}</h2>' + "".join(_p(x) for x in body)
                   + ('<p class="hint"><a href="/names">Every name the search reads</a> · <a href="/search">Search</a></p>'
                      if i == "search" else "") + "</section>" for i, t, body in ps)
    return ('<div class="guide"><h1 class="big">How DeepFind works</h1><p class="lede">What DeepFind holds, how its search '
            "reads a question, and how to read, cite and reuse a record, in the words the rest of the site uses.</p>"
            + toc + secs + "</div>")


CSS = """
.guide section{margin-top:2.2rem;scroll-margin-top:5.5rem}
.guide h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .45rem}
.guide p{margin:.45rem 0 0}
.guide nav.parts{margin:1.1rem 0 0;display:flex;flex-wrap:wrap;gap:.45rem}
.guide nav.parts a{display:inline-block;font-size:.88rem;text-decoration:none;color:var(--fg);background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:.28rem .8rem}
.guide nav.parts a:hover{border-color:var(--brand);color:var(--brand)}
@media (max-width:640px){.guide section{scroll-margin-top:8rem}}
"""


def _flat(body: list) -> list:
    out = []
    for x in body:
        out += x if isinstance(x, list) else [x]
    return out


def sheet(ps: list) -> list:
    """the front door's GUIDE: [title, [['p', text], ...]] for each part"""
    return [[t, [["p", s] for s in _flat(body)]] for _, t, body in ps]


# Kelp's questions: the question and the words that bring it are the front door's (UI); every answer is guide sentences.
QUESTIONS = [
    # Kelp answers a typed question only when every word of it is one of these words or his question's own (score() in the
    # front door, A112-3): no word here may be one a question about a treatment would use (work, safe, effective, help)
    ("what", "What is DeepFind?", ["deepfind", "library", "site", "purpose", "tell", "explain", "failed", "attempts"], "what", [0, 3]),
    ("holds", "What does DeepFind hold?", ["deepfind", "hold", "holds", "many", "trials", "records", "much", "contain",
                                           "contains", "number", "size", "have", "has", "chosen", "choose"], "what", [1, 2, 4]),
    ("notall", "Is this every failed attempt?", ["every", "all", "complete", "everything", "missing", "never", "exhaustive",
                                                 "failed", "attempt", "attempts", "tried"], "what", [4]),
    ("search", "How does the search read a question?", ["search", "read", "reads", "question", "questions", "type", "words",
                                                         "find", "searching"], "search", None),
    ("none", "Why is nothing listed?", ["nothing", "none", "listed", "empty", "results", "result", "zero", "missing", "found",
                                        "find", "no", "list", "why"], "search", ["other", "never"]),
    ("yesno", "Does the search answer yes or no?", ["yes", "answer", "answers", "verdict", "search"], "search", ["never"]),
    ("names", "Where is every name the search reads?", ["names", "name", "index", "spell", "spelling", "written", "spelt",
                                                        "every", "list", "search", "reads"], "search", ["index", "partial", "forms"]),
    ("id", "How do I open a record by its ID?", ["id", "ids", "df", "nct", "digits", "lookup", "number", "open", "type",
                                                 "record", "check"], "id", None),
    ("library", "Where is every record?", ["library", "every", "list", "browse", "all", "records", "record", "stars", "star",
                                           "tier", "confidence", "see"], "library", None),
    ("record", "How do I read a record?", ["record", "page", "read", "first", "whole", "line", "understand"], "record", None),
    ("counts", "What does counting against the claim mean?", ["counts", "count", "against", "claim", "settle", "verdict",
                                                              "mean", "means", "yes"], "record", [1]),
    ("known", "What is a known problem?", ["known", "problem", "problems", "wrong", "error", "errors", "mistake", "flag",
                                           "flagged", "review", "reviews", "issue", "issues"], "known", None),
    ("cite", "How do I cite a record?", ["cite", "citation", "credit", "reference", "citing", "record", "records", "id"], "cite", None),
    ("licence", "Can I reuse the records?", ["reuse", "licence", "license", "copy", "train", "training", "ccby", "free",
                                             "commercial", "use", "records", "allowed"], "cite", [0]),
    ("programs", "Can a program or an AI model read DeepFind?", ["program", "programs", "api", "json", "ai", "model",
                                                                  "models", "agent", "data", "llms", "bulk", "download",
                                                                  "deepfind", "read"], "programs", None),
    ("kelp", "Who is Kelp?", ["kelp", "octopus", "who", "you", "helper"], "kelp", None),
]


def kelp_items(ps: list, rule_ids: list) -> list:
    """KelpAnswers' E: {id, q, keys, from, a}; a = sentences of one guide part, chosen by index or by rule id"""
    by = {i: (t, body) for i, t, body in ps}
    out = []
    for qid, q, keys, part, pick in QUESTIONS:
        title, body = by[part]
        if part == "search":
            rules = body[0]
            a = rules if pick is None else [rules[rule_ids.index(k)] for k in pick]
        else:
            flat = _flat(body)
            a = flat if pick is None else [flat[k] for k in pick]
        out.append({"id": qid, "q": q, "keys": keys, "from": f"From DeepFind's guide: {title}", "a": a})
    return out


def as_js(x) -> str:
    """JSON for a <script>: no '</' can close it"""
    return json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
