"""/guide: how DeepFind works, for people, and the same parts for Kelp on the front door (release of 8 Dec 2026, D3;
rewritten 10 Dec 2026, L-10dec-4).

What DeepFind is and why failures matter are the prototype's own words (claude/search-front-door, GUIDE, v170), the design
track's, said of DeepFind's purpose, never of what the records show; what the library holds is laid out from the records
and the store's ledger by build.holdings_blocks(), the same facts as the long sentence programs read; the other parts are
sentences the site already says (the footer, /r, /api, llms.txt and the search's own rules()). Every word is approved in
site-text.txt, and check_site.py holds the facts to the store.

parts(src) -> [(id, title, [paragraph or [list items]])]; page_body(), kelp_items() and sheet() lay the same parts out
for the page, Kelp's answers and the guide on Kelp's sheet.
"""
import film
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


WHAT = [
    "DeepFind is a library of failed attempts: what was tried, what happened, and where the source records it. It starts "
    "with clinical trials, and is built to hold every kind of failed attempt, in every field.",
    "Science keeps what worked and throws away what did not. A failed attempt is rarely written up, so the next person, and "
    "now the next AI agent, tries the same thing and pays for it again.",
    "DeepFind keeps each failure as one record on one shared form: what was claimed, what it was tested on, what happened, "
    "how it failed and who stands behind it. Every record has a permanent ID you can cite, a plain page a person can read, "
    "and the same record as data a model can read.",
    "It is for researchers deciding what to try next, and for AI models and agents that need to know what has already "
    "failed. You search it before you start: has this been tried, and what happened?",
]
# the prototype's "Why failures matter", word for word (v170's GUIDE): about Hanchun Wang's study, not about the records
WHY = [
    "The clearest evidence so far is a 2026 study by Hanchun Wang of the University of Cambridge, \u201cNegative Knowledge as "
    "Failure-aware Shared Memory for AutoResearch\u201d. It gave AI research agents a shared bank of records of failed "
    "attempts, each written on a fixed form, and made every agent read the bank and take or reject each relevant record "
    "before trying anything new.",
    ("stats", [
        ["31.6% to 47.4%", "Tasks passed on a science coding benchmark of 38 tasks: a plain attempt, against a retry given one "
                           "record distilled from three failed rounds. Three rounds of raw self-debugging reached 44.7%."],
        ["0 of 3 to 3 of 3", "Maths-physics test tasks solved, three tests of one nonlinear equation. With no bank, none. With "
                             "a bank of what had worked, one. With the bank of what had failed, all three."],
        ["28% less", "Memory handed to the next attempt after three failed rounds: one record distilled from them took 795 "
                     "tokens, the raw notes 1,109. A record from a single round took 296. That is the memory handed over, "
                     "not the whole cost of a run."],
        ["0 of 4 to 2 of 4", "A bank built on one problem helped on a different one, though on one of the four tasks it "
                             "misled."]]),
    "What DeepFind takes from it:",
    ("dl", [
        ["A dead end is paid for once", "Once it is on record, a failed route is a known limit. The next attempt is steered "
                                        "to ground nobody has covered."],
        ["Worth little to one, a lot to all", "A failed route is of small use to whoever hit it and of great use to everyone "
                                              "who would have hit it next. That is why it has to be shared to matter."],
        ["Failures say what successes cannot", "In the study a bank holding only what had worked solved one test in three. "
                                               "The failures were what made the difference: as the study puts it, negative "
                                               "records \u201cwarn where the transfer breaks\u201d."],
        ["Small to keep, cheap to reuse", "A bounded record on a fixed form carries the lesson in less space than the raw "
                                          "logs."],
        ["Written by someone other than whoever failed", "A separate curator wrote each record, which keeps an attempt from "
                                                         "marking its own work. DeepFind says on every record who judged "
                                                         "what."]]),
    "The study's bank belonged to one project at a time. DeepFind is the same idea made public: every field, failures from "
    "people as well as from agents, permanent and citable. From the study it took two things onto its own form: how bad a "
    "failure was, and advice kept apart with whoever gave it named.",
    "The study is a pilot, as its author says: small samples and a few models. What DeepFind itself changes for the people "
    "and agents who use it has not been measured yet; the same with-and-without test is planned.",
    ("src", "Read the study", "https://arxiv.org/abs/2606.21024", "arXiv:2606.21024, ICML 2026 AI4Research Workshop"),
]


# The design's (v170 GUIDE) parts the port had left out (A-120, 6.2 to 6.5; Web, 10 Dec 2026: the design is the spec),
# in its words, but where the live site works otherwise: the search reads names as the records write them, so the sheet
# is "every attempt on record for what was read"; a summary does not say how sure; a record a known problem may change is
# listed with the unclear ones.
SEARCH_SHEET = [
    "Kelp brings up one sheet with every attempt on record for what the search read. Its top line says how many were found.",
    ("dl", [
        ["Show", "Pick which kinds of failure are listed, among the attempts that count against the claim."],
        ["Do not count, or unclear", "Attempts that ended for a reason that does not bear on the claim, such as money or "
                                     "recruitment, and attempts where the source does not say enough to tell. They are kept "
                                     "apart, not hidden: a trial stopped for money may still have posted results. A record "
                                     "that reviews since found may not count against its claim is listed here too, and says "
                                     "why."],
        ["Search within", "Narrow the attempts already on the sheet by typing more words."],
        ["Sorted by", "Best match first. Press it for highest confidence first, then lowest."],
        ["The home key", "The small house at the left of the search box. It lays the library out on the sheet: every field, "
                         "kind of failure, confidence tier and source, with how many records each holds. Press one to list "
                         "its records."]]),
    "Press any attempt to open its full record. The round key at the top right of the sheet puts the sheet away.",
]
READING = [
    "Each attempt on the sheet is one sentence saying what was tested, on what and what happened. Under it are its source "
    "and its DeepFind ID. With it are three tags.",
    ("dl", [["Kind of failure", "How it failed. The seven kinds are explained in the next part."],
            ["Confidence", "Who stands behind the record, from 1 to 5."],
            ["Field", "The area of research."]]),
    "A record's own page answers three questions first.",
    ("dl", [["Does it count against the claim?", "Yes: the claim was tested and did not hold, or what was tested did harm. "
                                                 "No: it ended for a reason that does not bear on the claim, such as money "
                                                 "or recruitment. Or unclear: the source does not say enough to tell. Under "
                                                 "the answer it says how that was worked out."],
            ["Kind of failure", "The same tag as on the sheet. For a stopped study, the reason it stopped and who assigned "
                                "that reason: the source, a person at DeepFind, or a named AI model or classifier."],
            ["Would it fail elsewhere too?", "Whether the failure is likely to carry over, or is tied to the setup or the "
                                             "sample it was run on, as the source or the depositor judges it. It is a "
                                             "judgment, not a check: confidence says how far a record has been checked."]]),
    "Below those come the claim, what it was tested on, the method, what happened, and where the record came from.",
]
KINDS = {
    "null_result": "Looked for an effect and found none.",
    "opposite_result": "The effect went the other way from the claim, or what was tested did harm.",
    "failed_replication": "An earlier finding did not hold when the study was repeated with new data.",
    "failed_reproduction": "Running the original data or code again gave a different answer.",
    "stopped_early": "The study ended before it could finish. Most stopped studies did not stop because the idea failed, so "
                     "each one says whether it counts against the claim.",
    "method_dead_end": "The technique or approach did not work.",
    "abandoned": "A line of work was dropped before any real test.",
}
KINDS_END = ("One failed attempt does not settle a question. DeepFind reports what happened; it does not give a verdict on the "
             "idea.")
TIERS_LEAD = "Confidence says who stands behind a record. It is shown as a word and as stars out of five."
TIERS_END = "Confidence is not the strength of the evidence. For that, look at what it was tested on and how many."


def own_text() -> list:
    """every sentence of the design's parts above, as /guide shows them (for check_site.check_taken)"""
    import render
    out = [x for x in SEARCH_SHEET + READING if isinstance(x, str)]
    for x in SEARCH_SHEET + READING:
        if isinstance(x, tuple):
            out += [f"{a}: {b}" for a, b in x[1]] + [a for a, _ in x[1]] + [b for _, b in x[1]]
    out += [f"{render.FAILURE_TYPE[k]}: {m}" for k, m in KINDS.items()]
    out += list(KINDS.values()) + [render.FAILURE_TYPE[k] for k in KINDS] + [KINDS_END, TIERS_LEAD, TIERS_END]
    out += [f"{i} of 5: {n}: {d[0].upper() + d[1:]}." for i, (_, n, d) in enumerate(render.TIERS, 1)]
    return out + [film.LINE, film.note(), film.WORDS]


def render_tiers() -> list:
    """the format's five tiers, (id, name, meaning), for check_site"""
    import render
    return render.TIERS


def parts(src: dict) -> list:
    """src: the site's own words and facts, passed by build.py (see build.guide_sources)."""
    r = src["rules"]                                   # {rule id: sentence}, api/search.py rules()
    hb = [x if k == "p" else (k, x) for k, x in src["holdings"]]
    import render
    kinds = [(render.FAILURE_TYPE[k], m) for k, m in KINDS.items()]
    tiers = [(n, d[0].upper() + d[1:] + ".") for _, n, d in render.TIERS]
    # the design's order (v170 GUIDE): what, why, how to search, reading, kinds, confidence, Kelp, citing; then the
    # live site's own parts (the ID lookup, the library, known problems, programs)
    return [
        ("what", "What DeepFind is", WHAT[:1] + [("film",)] + WHAT[1:] + hb),      # the film under the first line (film.py)
        ("why", "Why failures matter", WHY),
        ("search", "How to search", [src["search_lead"]] + SEARCH_SHEET + [("h", "How the search reads a question"),
                                                                           [r[k] for k in r]]),
        ("record", "Reading an attempt", READING + [src["read_whole"], src["counts_line"]]),
        ("kinds", "Kinds of failure", [("dl", kinds), src["kinds_held"], KINDS_END]),
        ("tiers", "Confidence, 1 to 5", [TIERS_LEAD, ("tiers", tiers), TIERS_END]),
        ("kelp", "Kelp", [" ".join(KELP)]),
        ("cite", "Citing and reuse", [src["licence"], src["cite_exactly"]]),
        ("id", "Opening a record by its ID", [r["ids"], src["id_line"]]),
        ("library", "The library", [src["library"], src["library_line"], src["stars"]]),
        ("known", "Known problems", [src["known"]]),
        ("programs", "For programs and AI models", [src["api_lede"], src["programs"]]),
    ]


def _p(x) -> str:
    e = html.escape
    if isinstance(x, list):
        return '<ul class="plain">' + "".join(f"<li>{e(s)}</li>" for s in x) + "</ul>"
    if isinstance(x, tuple):
        k = x[0]
        if k == "film":
            return film.block()
        if k == "h":
            return f"<h3>{e(x[1])}</h3>"
        if k == "steps":
            return '<ol class="steps">' + "".join(f"<li><b>{n:,}</b><span>{e(s)}</span></li>" for n, s in x[1]) + "</ol>"
        if k == "stats":
            return '<div class="stats">' + "".join(f"<div><b>{e(a)}</b><span>{e(b)}</span></div>" for a, b in x[1]) + "</div>"
        if k == "dl":
            return '<dl class="points">' + "".join(f"<div><dt>{e(a)}</dt><dd>{e(b)}</dd></div>" for a, b in x[1]) + "</dl>"
        if k == "src":
            return f'<p class="src"><a href="{e(x[2])}">{e(x[1])}</a> ({e(x[3])})</p>'
        if k == "tiers":                               # the design's star rows, 1 of 5 to 5 of 5
            return '<ol class="tiers">' + "".join(
                f'<li><span class="stars" aria-hidden="true">{"".join("<i class=on></i>" if j <= i else "<i></i>" for j in range(1, 6))}</span>'
                f"<b>{i} of 5: {e(n)}:</b> <span>{e(d)}</span></li>" for i, (n, d) in enumerate(x[1], 1)) + "</ol>"
    return f"<p>{e(x)}</p>"


def page_body(ps: list) -> str:
    toc = '<nav class="parts" aria-label="Parts of the guide">' + "".join(
        f'<a href="#{i}">{html.escape(t)}</a>' for i, t, _ in ps) + "</nav>"
    secs = "".join(f'<section id="{i}"><h2>{html.escape(t)}</h2>' + "".join(_p(x) for x in body)
                   + ('<p class="hint"><a href="/names">Every name the search reads</a> · <a href="/search">Search</a></p>'
                      if i == "search" else "") + "</section>" for i, t, body in ps)
    return ('<div class="guide"><h1 class="big">How DeepFind works</h1><p class="lede">What DeepFind holds, how its search '
            "reads a question, and how to read, cite and reuse a record, in the words the rest of the site uses.</p>"
            + toc + secs + "</div>")


CSS = film.CSS + """
.guide .filml{font-weight:650;margin-top:.8rem}
.guide .filmn{font-size:.93rem;color:var(--muted)}
.guide section{margin-top:2.2rem;scroll-margin-top:5.5rem}
.guide h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .45rem}
.guide p{margin:.45rem 0 0}
.guide h3{font-size:1rem;font-weight:650;margin:1.4rem 0 .3rem}
.guide ol.steps{list-style:none;margin:.6rem 0 .4rem;padding:0;border-left:2px solid var(--line)}
.guide ol.steps li{display:grid;grid-template-columns:5rem minmax(0,1fr);gap:.9rem;align-items:baseline;padding:.4rem 0 .4rem .9rem}
.guide ol.steps b{font-variant-numeric:tabular-nums;text-align:right;font-weight:650;font-size:1.05rem}
.guide .stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.7rem;margin:.9rem 0}
.guide .stats div{background:var(--soft);border:1px solid var(--line);border-radius:12px;padding:.75rem .9rem}
.guide .stats b{display:block;font-size:1.2rem;font-weight:700;margin-bottom:.25rem}
.guide .stats span{font-size:.9rem;color:var(--muted)}
.guide dl.points div{padding:.5rem 0;border-bottom:1px solid var(--line)}
.guide dl.points dt{font-size:1rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650}
.guide dl.points dd{margin:.15rem 0 0}
@media (max-width:640px){.guide .stats{grid-template-columns:minmax(0,1fr)}}
.guide ol.tiers{list-style:none;margin:.6rem 0;padding:0}
.guide ol.tiers li{display:grid;grid-template-columns:5.5rem minmax(0,1fr);gap:.2rem .9rem;padding:.45rem 0;border-bottom:1px solid var(--line)}
.guide ol.tiers .stars{grid-row:span 2;align-self:center}
.guide ol.tiers li > span:last-child{color:var(--muted)}
.guide nav.parts{margin:1.1rem 0 0;display:flex;flex-wrap:wrap;gap:.45rem}
.guide nav.parts a{display:inline-block;font-size:.88rem;text-decoration:none;color:var(--fg);background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:.28rem .8rem}
.guide nav.parts a:hover{border-color:var(--brand);color:var(--brand)}
@media (max-width:640px){.guide section{scroll-margin-top:8rem}}
"""


def _flat(body: list) -> list:
    """the part as sentences, for Kelp's answers"""
    out = []
    for x in body:
        if isinstance(x, list):
            out += x
        elif isinstance(x, tuple):
            if x[0] == "film":
                out += [film.LINE, film.note()]
            elif x[0] == "steps":
                out += [f"{n:,}: {s}." for n, s in x[1]]
            elif x[0] in ("stats", "dl"):
                out += [f"{a}: {b}" for a, b in x[1]]
            elif x[0] == "tiers":
                out += [f"{i} of 5: {a}: {b}" for i, (a, b) in enumerate(x[1], 1)]
        else:
            out.append(x)
    return out


def sheet(ps: list) -> list:
    """the front door's GUIDE: [title, [['p', text] | ['h', text] | ['stats', rows] | ['dl', rows] | ['src', ...]]]"""
    def blk(x):
        if isinstance(x, list):
            return [["p", s] for s in x]
        if isinstance(x, tuple):
            if x[0] == "steps":
                return [["stats", [[f"{n:,}", s] for n, s in x[1]]]]
            return [list(x)]
        return [["p", x]]
    out = [[t, [b for x in body if x != ("film",) for b in blk(x)]] for _, t, body in ps]
    out.insert(FILM_AT, [film.PART, [["film", film.poster('popovertarget="filmbox"')], ["h", film.LINE], ["p", film.note()], ["link", film.WORDS, "/film"]]])
    return out


FILM_AT = 1      # on Kelp's sheet the film is a part of its own, after What DeepFind is (Web, 25 Dec 2026, 08:51)


def sheet_ids(ps: list) -> list:
    """the ids of sheet()'s parts, in its order"""
    out = [i for i, _, _ in ps]
    out.insert(FILM_AT, "film")
    return out


# Kelp's questions: the question and the words that bring it are the front door's (UI); every answer is guide sentences.
QUESTIONS = [
    # Kelp answers a typed question only when every word of it is one of these words or his question's own (score() in the
    # front door, A112-3): no word here may be one a question about a treatment would use (work, safe, effective, help)
    ("what", "What is DeepFind?", ["deepfind", "library", "site", "purpose", "tell", "explain", "failed", "attempts", "about",
                                    "me", "is", "what"], "what", ["DeepFind is a library", "DeepFind keeps", "It is for"]),
    ("film", "Is there a short film about DeepFind?", ["film", "movie", "video", "watch", "trailer", "sabbatical", "play", "show", "see", "me"],
     "what", [film.LINE, film.NOTE[0]]),
    ("why", "Why do failures matter?", ["why", "failures", "failure", "matter", "matters", "point", "study", "wang",
                                        "evidence", "important", "useful"], "why", [0, "The study's bank", "The study is"]),
    ("holds", "What does DeepFind hold?", ["deepfind", "hold", "holds", "many", "trials", "records", "much", "contain",
                                           "contains", "number", "size", "have", "has", "chosen", "choose"], "what",
     ["So far it holds", "Reviews since", "These are the records"]),
    ("notall", "Is this every failed attempt?", ["every", "all", "complete", "everything", "missing", "never", "exhaustive",
                                                 "failed", "attempt", "attempts", "tried", "nothing", "listed", "mean",
                                                 "does", "that", "was", "it", "if", "is"], "what", ["These are the records"]),
    ("search", "How does the search read a question?", ["search", "read", "reads", "question", "questions", "type", "words",
                                                         "find", "searching"], "search", ["names", "lists", "never", "spelling"]),
    ("none", "Why is nothing listed?", ["nothing", "none", "listed", "empty", "results", "result", "zero", "missing", "found",
                                        "find", "no", "list", "why"], "search", ["other", "never"]),
    ("yesno", "Does the search answer yes or no?", ["yes", "answer", "answers", "verdict", "search"], "search", ["never"]),
    ("names", "Where is every name the search reads?", ["names", "name", "index", "spell", "spelling", "written", "spelt",
                                                        "every", "list", "search", "reads"], "search", ["index", "partial", "forms"]),
    ("id", "How do I open a record by its ID?", ["id", "ids", "df", "nct", "digits", "lookup", "number", "open", "type",
                                                 "record", "check"], "id", None),
    ("library", "Where is every record?", ["library", "every", "list", "browse", "all", "records", "record", "stars", "star",
                                           "tier", "confidence", "see"], "library", None),
    ("record", "How do I read a record?", ["record", "page", "read", "first", "whole", "line", "understand"], "record",
     ["Each attempt on the sheet", "A record's own page", "Does it count against the claim?:", "Kind of failure: The same tag",
      "Would it fail elsewhere too?:", "Read the whole record"]),
    ("counts", "What does counting against the claim mean?", ["counts", "count", "against", "claim", "settle", "verdict",
                                                              "mean", "means", "yes"], "record",
     ["Does it count against the claim?:", "Whether a record counts"]),
    # the design's questions about the sheet, its kinds and its tiers (v170 E: lists, narrow, kinds, tiers; A-120 7.2)
    ("lists", "What are the two lists in an answer?", ["lists", "list", "show", "two", "hidden", "apart", "second", "unclear",
                                                       "dont", "not"], "search", ["Show:", "Do not count, or unclear:"]),
    ("narrow", "How do I narrow or sort an answer?", ["sort", "sorted", "order", "within", "narrow", "filter", "best", "match",
                                                      "lowest", "highest"], "search", ["Search within:", "Sorted by:"]),
    ("kinds", "What kinds of failure are there?", ["kinds", "kind", "failure", "failures", "types", "type", "failed",
                                                   "stopped", "early"], "kinds", None),
    ("tiers", "What does confidence 1 to 5 mean?", ["confidence", "tier", "tiers", "stars", "star", "trust", "five",
                                                    "deposited", "registry", "published"], "tiers", None),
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
        if part == "search" and (pick is None or all(k in rule_ids for k in pick)):
            rules = next(x for x in body if isinstance(x, list))     # the rules, after the part's lead
            a = rules if pick is None else [rules[rule_ids.index(k)] for k in pick]
        else:
            flat = _flat(body)
            a = flat if pick is None else [flat[k] if isinstance(k, int) else next(s for s in flat if s.startswith(k))
                                           for k in pick]
        out.append({"id": qid, "q": q, "keys": keys, "from": f"From DeepFind's guide: {title}", "a": a})
        if qid in ("what", "film"):                    # his answer carries the button that opens the film
            out[-1]["film"] = f"{film.TITLE} (4 minutes)"
    return out


def as_js(x) -> str:
    """JSON for a <script>: no '</' can close it"""
    return json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
