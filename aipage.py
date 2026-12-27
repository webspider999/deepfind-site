"""/ai: Add DeepFind to your AI (screens-ahead item 9; the design track's plain/ai_page.py, 6 Dec 2026), release of 8 Dec.

The design drew this page ahead of an MCP server, with dashed blanks for the server's address, its tools, a key and what
DeepFind keeps. There is no server, so this release keeps only what works today (D6): the API, /llms.txt, /bulk and the
lookup, with the search's data, and the rules for using what is found. Day 19 (19 Dec 2026): the MCP server exists
(api/mcp.py, at /mcp), so the page adds it first, in the sentences of MCP below, which /api and /llms.txt print too.
Every sentence under a heading is taken from /api or /llms.txt as build.py writes them (check_site.py fails on one that
is not there); the heading, the lede and the section titles are the page's own.
"""
import html

# the connector (api/mcp.py): /api and /llms.txt print these sentences as they are (build.py), so this page may too
MCP = ["DeepFind's MCP server, for AI apps and agents: add https://deepfind.com/mcp as a connector (in Claude, a custom "
       "connector; in ChatGPT, an app; or any client that speaks MCP over HTTP). No key, no account; it only reads.",
       "It has four tools: deepfind_search, which lists records by the names in what it is given: a treatment, a "
       "condition, or the words of an approach (clinical trials, and dead ends from the Null Registry, so far); deepfind_get_record, which gives one issued record in full, with "
       "any known problem, how far it holds, its source and how to cite it; deepfind_read_field, which gives every record in "
       "one field in one read (Alzheimer's disease, so far); and deepfind_check_answer, the hallucination "
       "checker, which checks an answer's IDs, quotations and claims against the records, by code.",
       "If your app still shows fewer tools or older text, it kept its first copy: refresh the connector's tool list in the "
       "app's settings, or disconnect it and connect it again.",
       "In an app that can show a connector's own view (MCP Apps), each answer also comes as a card in DeepFind's own "
       "words, beside the AI's reply.",
       "Records are CC BY 4.0: anyone may share and adapt them, commercial use included, provided they credit each "
       "record by its DeepFind ID and link, link the licence and say if they changed it; sharing a record without that "
       "credit breaks the licence."]
# the page's own sentences under its headings (check_site allows these and no other new one)
OWN = ["What DeepFind is and every address a program uses, in short, for a language model to read first."]
# sentences taken from /llms.txt, word for word (build.py writes them there; check_site holds them)
USE = ["Read the whole record, not only its first line.",
       "Whether a record counts against its claim is about that one attempt alone, not a verdict on the claim; one failed "
       "attempt does not settle a question.",
       "Cite an ID exactly as it is; never shorten, renumber or invent one."]


def rows(ex: str, n: int, size: float, licence: str, known: str, coverage: str, ids_rule: str, extra: dict) -> tuple:
    """(address shown, link, what it is): each 'what' a sentence /api says of that address"""
    return [
        ("/llms.txt", "/llms.txt", OWN[0]),
        ("/api", "/api", "Every address a program uses, and every answer the ID lookup gives."),
        ("/search.json?q=<question>", "/search.json?q=Sorafenib",
         ("The search's answer as data: the names it read, the words it did not read, the attempts listed with what each "
          "tested, the conditions in its registry entry and whether it has a known problem, the attempts under other names "
          "that hold every word typed, the pairs of names it offers when it lists nothing, the other names that hold the "
          "words typed, and the rules.", ids_rule)),
        ("/r/<ID>/with-notes.json", f"/r/{ex}/with-notes.json", extra["with_notes"]),
        ("/r/<ID>.json", f"/r/{ex}.json",
         "The record as data (application/json), on the Negative Result Record format 0.1: exactly the file the record "
         "store holds."),
        ("/lookup?id=<ID>", f"/lookup?id={ex}.json",
         "An issued ID is sent to its record (302). Add .json or .txt to the ID to be sent to the record's data or text."),
        ("/bulk/deepfind-records.jsonl", "/bulk/deepfind-records.jsonl",
         f"Every issued record, one per line (JSON Lines, application/jsonl), the same data as each record's own address: "
         f"{n:,} records, {size:.1f} MB."),
        ("/fields/alzheimers-disease.txt", "/fields/alzheimers-disease.txt", extra["field"]),
        ("/fields/software-and-methods.txt", "/fields/software-and-methods.txt", extra["methods"]),
    ], [coverage, known, licence, extra["claim"], extra["tiers"], extra["version"]]


def body(ex: str, n: int, size: float, licence: str, known: str, coverage: str, ids_rule: str, extra: dict) -> str:
    today, more = rows(ex, n, size, licence, known, coverage, ids_rule, extra)
    lis = "".join(f'<li><div class="ad"><a href="{html.escape(link)}"><code>{html.escape(a)}</code></a></div>'
                  f'<div class="what">{"".join(f"<p>{html.escape(x)}</p>" for x in (w if isinstance(w, tuple) else (w,)))}'
                  "</div></li>" for a, link, w in today)
    use = "".join(f"<li>{html.escape(s)}</li>" for s in USE + more)
    return ('<div class="ai"><h1 class="big">Add DeepFind to your AI</h1>'
            '<p class="lede">What an AI assistant or agent that can open web addresses can read on DeepFind, and how to use '
            'what it finds.</p>'
            '<nav class="parts" aria-label="On this page"><a href="#connector">Add it as a connector</a>'
            '<a href="#today">What it can read</a><a href="#use">Using what it finds</a></nav>'
            '<section id="connector"><h2>Add it as a connector</h2><ul class="eps"><li><div class="ad"><code>'
            'https://deepfind.com/mcp</code></div><div class="what">' + "".join(f"<p>{html.escape(x)}</p>" for x in MCP)
            + '</div></li></ul></section>'
            f'<section id="today"><h2>What it can read</h2><ul class="eps">{lis}</ul></section>'
            f'<section id="use"><h2>Using what it finds</h2><ul class="plain">{use}</ul></section></div>')


CSS = """
.ai section{margin-top:2.2rem;scroll-margin-top:5.5rem}
.ai h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .45rem}
.ai p{margin:.45rem 0 0}
.ai .lede{margin-bottom:0}
.ai nav.parts{margin:1.1rem 0 0;display:flex;flex-wrap:wrap;gap:.45rem}
.ai nav.parts a{display:inline-block;font-size:.88rem;text-decoration:none;color:var(--fg);background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:.28rem .8rem}
.ai nav.parts a:hover{border-color:var(--brand);color:var(--brand)}
.ai .eps{list-style:none;margin:.7rem 0 0;padding:0;border-top:1px solid var(--line)}
.ai .eps li{display:grid;grid-template-columns:minmax(0,15rem) minmax(0,1fr);gap:.3rem 1.2rem;padding:.75rem 0 .8rem;border-bottom:1px solid var(--line)}
.ai .eps .ad{min-width:0}
.ai .eps .ad code{display:inline-block;max-width:100%;font-size:.86rem;line-height:1.45;background:var(--soft);border:1px solid var(--line);border-radius:8px;padding:.18rem .5rem;overflow-wrap:anywhere;color:var(--brand)}
.ai .eps .ad a{text-decoration:none}
.ai .eps .what{min-width:0;font-size:.95rem}
.ai .eps .what p{margin:0}
.ai .eps .what p+p{margin-top:.4rem;color:var(--muted);font-size:.9rem}
.ai ul.plain{margin:.55rem 0 0;padding-left:1.15rem}
.ai ul.plain li{margin:.4rem 0}
@media (max-width:640px){.ai section{scroll-margin-top:8rem}.ai .eps li{grid-template-columns:minmax(0,1fr)}}
"""
