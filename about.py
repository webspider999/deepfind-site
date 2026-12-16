"""/about: why DeepFind exists, what it holds today, how a record is made and checked, what it does not do, what is
planned, and who runs it (Day 13, 15 Dec 2026).

The first outside tester, an expert in trial transparency, could not tell what DeepFind is for or who it is for, and
would not use it because "I'm not clear about the use cases". The decisions of 10 Dec had asked for an About page with
the mission and only what is already true (claude/loop/decisions-10dec.md, gap 3). Every sentence here states what the
live site and the store already do; what is planned sits under its own heading that says it is not built, and no page
offers it until it is (D27). The business plan's terms (who pays, depositors' rights) are not here: they describe
services that do not exist yet.
"""
import html

e = html.escape

TITLE = "About DeepFind | DeepFind, the library of failed attempts"
DESC = ("Why DeepFind exists, what it holds today, how every record is made and checked, what it does not do, what is "
        "planned, and who runs it.")

WHY = [
    "Science keeps what worked and loses much of what failed. An attempt that does not work is often never published, so "
    "others, and now the AI models that help them, can try the same dead end again without knowing it was tried.",
    "In Springer Nature's survey of 11,069 researchers, 52% of those with null results they thought important to share, "
    "and had not yet tried to, said they did not know which journal to send them to "
    '(<a href="https://stories.springernature.com/the-state-of-null-results-white-paper/main-findings/challenges/">The '
    "state of null results</a>).",
    "DeepFind keeps failed attempts in one place, one record for each, so that the question “Has this been tried, "
    "and what happened?” has somewhere to go: for a researcher planning work, and for an AI model before it "
    "suggests something.",
]
MADE = [
    "Every record is taken from a public source and links to it. Nothing in a record is invented: every value comes from "
    "the source, or the record says who produced it.",
    "Before a record is given its ID, a model reads it beside its source and checks that it says no more than the source "
    "does; automatic checks look for each kind of mistake found in earlier records; and a separate AI reader, which has not seen how "
    "the record was made, reads it as a newcomer and as a specialist would. A record that fails any of these is held, not "
    "published.",
    "Whether a record counts against what it tested is about that one attempt alone, not a verdict on the claim; one "
    "failed attempt does not settle a question.",
    'A record found wrong later is corrected in the open, as a new version, and every earlier version stays at its own '
    'address (<a href="/corrections">how records are corrected</a>).',
]
NOT = [
    "It never answers Yes or No to whether something works, and a search that finds nothing never means it was never tried.",
    "It does not invent records, and no one can pay to have a record placed, ranked or removed.",
    'Its records are <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>: free to read, to download '
    'all at once (<a href="/bulk">Download everything</a>) and to reuse, including for training AI models, credited by '
    "each record's ID. AI crawlers are welcome.",
]
PLANS_HEAD = "What is planned, not built yet"
PLANS_NOTE = "None of these is live yet, and no page offers one until it is."
PLANS = [
    "Failed replications in psychology and the social sciences, from the FORRT replication databases: mapped, and being "
    "checked; none is issued yet.",
    "A way for researchers to add their own failed attempts that were never published, signed in with ORCID.",
    "A way for AI agents to ask DeepFind directly, beside the addresses for programs that exist today "
    '(<a href="/api">API</a>).',
]
WHO = 'DeepFind is built and run by Vedant Singh. Write to <a href="mailto:hello@deepfind.com">hello@deepfind.com</a>.'

CSS = """
.about section{margin-top:2rem}
.about h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .5rem}
.about p{margin:.55rem 0 0}
.about ul.plain li{margin:.45rem 0}
"""


def body(held: str, n: int, coverage: str) -> str:
    """the page: `held` as build.holdings() says it, `n` records, `coverage` build.COVERAGE"""
    def ps(items):
        return "".join(f"<p>{x}</p>" for x in items)

    def ul(items):
        return '<ul class="plain">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>"
    return ('<div class="about"><h1 class="big">About DeepFind</h1>'
            f'<section id="why"><h2>Why it exists</h2>{ps(WHY)}</section>'
            f'<section><h2>What it holds today</h2><p>So far it holds {e(held)}. {e(coverage)}</p>'
            f'<p><a href="/r">Browse all {n:,} records</a></p></section>'
            f'<section><h2>How a record is made and checked</h2>{ps(MADE)}</section>'
            f'<section><h2>What DeepFind does not do</h2>{ul(NOT)}</section>'
            f'<section id="plans"><h2>{e(PLANS_HEAD)}</h2><p>{e(PLANS_NOTE)}</p>{ul(PLANS)}</section>'
            f'<section><h2>Who runs it</h2><p>{WHO}</p></section></div>')
