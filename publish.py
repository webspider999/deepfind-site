"""/where-to-publish: where to publish a failed attempt (design request 47; the design track's page, claude/plain-pages/
publish_page.py in the Deepfind.com project, ported 6 Dec 2026).

Journals and other places that publish negative and null results, failed replications and methods that did not work, by
field. The design track checked every entry on 3 Dec 2026 against its own page (or, where it says so, the publisher's);
the link on each name is the page that says it. Web, 6 Dec 2026, 00:58: "The list was checked on 3 Dec. Show a 'last
checked' date, and recheck it at least every six months." check_site.py fails the build once CHECKED is more than
RECHECK_DAYS old, so the list cannot go stale unseen: recheck every entry, then move CHECKED.

"which DeepFind reads", after the FORRT Replication Database, is left out: DeepFind's build reads it, but no record from
it is issued, and a model would read the words as DeepFind holding replications (check_site.py names no source the store
holds no record from).

Left out of the design's page until each exists (Web: only pages that exist): its card "Or add it to DeepFind", which
described adding a failed attempt (that waits for /add, the deposit service), and its link to search (/search, Day 11).
"""
import datetime
import html

CHECKED = datetime.date(2026, 12, 3)     # the day every entry below was last checked against its own page
RECHECK_DAYS = 183                        # at least every six months


def esc(v) -> str:
    return html.escape(str(v), quote=True)


def day(d: datetime.date) -> str:
    return f"{d.day} {d:%B %Y}"


# (key, heading, its line or None, [(name, link: the page that says it, what it takes in our words, tags,
#  status: None = checked open on CHECKED, "preprint", or a warning)])
SECTIONS = [
    ("any", "Any field", "Journals that judge whether the work is sound, not whether the result is new or positive.", [
        ("PLOS ONE", "https://journals.plos.org/plosone/s/criteria-for-publication",
         "Considers negative and null results, as part of publishing all valid research. Natural sciences, medicine, engineering and the related social sciences.",
         ["Open access", "Peer review before publishing"], None),
        ("Scientific Reports", "https://www.nature.com/srep/guide-to-referees",
         "Judges whether the work is scientifically valid; its guide to referees says it is happy to publish papers that report negative results. Natural and clinical sciences.",
         ["Open access", "Peer review before publishing"], None),
        ("F1000Research", "https://f1000research.com/about",
         "Welcomes confirmatory and negative results and null studies. It publishes first, then named referees review in the open. From the natural sciences to the humanities.",
         ["Open access", "Peer review after publishing"], None),
        ("BMC Research Notes", "https://bmcresnotes.biomedcentral.com/submission-guidelines/preparing-your-manuscript/research-note",
         "Short research notes: null results and replication studies are among what a note is for. Every scientific and clinical field.",
         ["Open access", "Short notes"], None),
        ("Journal of Trial and Error", "https://journal.trialanderror.org/",
         "Asks what went wrong: short reports of results that did not work out, with a reflection on why, and reports on methods that failed. Any field.",
         ["Open access"], None),
        ("PeerJ", "https://peerj.com/about/editorial-criteria",
         "Reviews for soundness, not importance. Life, environmental and medical sciences; PeerJ Computer Science for computing.",
         ["Open access", "Peer review before publishing"], None),
    ]),
    ("replications", "Replications and reproductions", "For an attempt to repeat a published finding, with new data or the same data.", [
        ("Replication Research (R2)", "https://www.uni-muenster.de/Ejournals/index.php/replicationresearch/constitution",
         "Replications, reproductions and robustness studies from many fields, reviewed in the open. Run with FORRT: accepted studies go into the FORRT Replication Database. Open for submissions since October 2025.",
         ["Free to publish and to read"], None),
        ("ReScience C", "https://resciencec.theoj.org/about",
         "Computational replications, written from scratch in open-source code. A failure to replicate is published too. Reviewed in the open on GitHub. Not for repeating your own work.",
         ["Open access"], None),
    ]),
    ("registered", "Accepted before the results exist", "If the attempt has not been run yet, this is the surest route: a failure is published like a success.", [
        ("Registered Reports, over 300 journals", "https://cos.io/rr/",
         "The journal reviews the question and the method before the results are known, and commits to publishing what they turn out to be. The Center for Open Science keeps the list of journals that offer it.",
         ["Many fields"], None),
    ]),
    ("medicine", "Medicine and health", "PLOS ONE, F1000Research and BMC Research Notes (above) take clinical work too.", [
        ("ClinicalTrials.gov results", "https://www.ecfr.gov/current/title-42/chapter-I/subchapter-A/part-11/subpart-C/section-11.44",
         "Post the trial's results in its registry entry, a stopped trial's included. For trials covered by US law, results are due no later than 1 year after the primary completion date. DeepFind reads ClinicalTrials.gov.",
         ["Free", "Required for many trials"], None),
    ]),
    ("psychology", "Psychology", "Replication Research and Registered Reports (above) are widely used in psychology.", [
        ("Journal of Articles in Support of the Null Hypothesis", "https://www.jasnh.com/",
         "Psychology experiments whose results did not reach the usual threshold for significance. Published twice a year.",
         ["Free to read"], None),
    ]),
    ("ecology", "Ecology and evolution", None, [
        ("Journal of Negative Results: Ecology and Evolutionary Biology", "https://www.jnr-eeb.org/",
         "Rigorous work that does not rest on arbitrary significance thresholds: negative or dissenting results, replications, and short notes on data too small for statistics.",
         ["Open access"], "Its latest issue is from May 2023: write to the editors before you submit."),
    ]),
    ("education", "Education", None, [
        ("Journal of Null Results and Replications in Education", "https://arc.lib.montana.edu/ojs/index.php/jnrre/about",
         "Null, inconclusive and replicated findings from every field of education research.",
         ["Open access"], "New: its first issue was planned for fall 2026. Check it is taking submissions."),
    ]),
    ("computing", "Computer science and AI", "ReScience C (above) publishes computational replications.", [
        ("I Can't Believe It's Not Better (ICBINB)", "https://sites.google.com/view/icbinb-2026",
         "A workshop series on negative results in machine learning, held at the main AI conferences: in 2026 at ICLR, on where large language models need to improve, and at NeurIPS, on how AI fails in biology.",
         ["Workshop papers"], "The 2026 deadlines have passed: watch for the next call."),
        ("Replications and Negative Results tracks", "https://cyprusconferences.org/issre2026/cfp-rene-track/",
         "Software engineering conferences run tracks for replications and for research paths that did not pay off: in 2026 at ISSRE, SANER and EASE.",
         ["Conference papers"], "The 2026 deadlines have passed: watch for the next call."),
    ]),
    ("free", "Free and at once: preprints and data", "No peer review, so a preprint is not a publication in a journal; it is public and citable the same week.", [
        ("arXiv", "https://arxiv.org/", "Physics, mathematics, computer science and related fields.", ["Free"], "preprint"),
        ("bioRxiv and medRxiv", "https://www.biorxiv.org/", "Biology (bioRxiv) and the health sciences (medRxiv).", ["Free"], "preprint"),
        ("PsyArXiv", "https://osf.io/preprints/psyarxiv", "Psychology.", ["Free"], "preprint"),
        ("Zenodo", "https://zenodo.org/", "Data, code and reports, each with a DOI you can cite.", ["Free"], "preprint"),
    ]),
]

CASRAI = "https://casrai.org/guides/where-to-publish-negative-and-null-results"
CLOSED = [
    ("Journal of Negative Results in BioMedicine", CASRAI, "Closed: it no longer publishes."),
    ("Experimental Results (Cambridge University Press)", "https://www.cambridge.org/core/journals/experimental-results",
     "Closed: Cambridge lists it as having ceased publication."),
    ("New Negatives in Plant Science", CASRAI, "Closed: it no longer publishes."),
    ("All Results Journals", CASRAI, "Closed: it no longer publishes."),
    ("A journal for replications from NIH", "https://www.insidehighered.com/node/220111",
     "Not open: NIH's director has floated one, and it has not appeared yet."),
]

# Springer Nature, "The state of null results" (checked 6 Dec 2026): of all 11,069 respondents, the 1,489 who had null
# results, agreed they were important to share and had not yet tried to share them; 52% of those said "I don't know which
# journal/s to submit null results to". The design's line said "meant to share"; the source says "agreed important to share".
WHY = ("Why this page: in Springer Nature's survey of 11,069 researchers, 52% of those with null results they thought "
       "important to share, and had not yet tried to, said they did not know which journal to send them to "
       '(<a href="https://stories.springernature.com/the-state-of-null-results-white-paper/main-findings/challenges/">The '
       "state of null results</a>).")

TITLE = "Where to publish negative results: journals by field | DeepFind"
DESC = ("Journals that publish negative and null results, failed replications and methods that did not work, by field, "
        "each checked as open.")

CSS = """
.why{margin:.9rem 0 0;font-size:.88rem;color:var(--muted)}
.checked{margin:.6rem 0 0;font-size:.88rem;color:var(--muted)}
.toc{margin:1.2rem 0 0;font-size:.92rem;display:flex;flex-wrap:wrap;gap:.2rem 1.1rem}
.pub section{margin-top:2.1rem}
.pub h2{font-size:1.15rem;text-transform:none;letter-spacing:0;color:var(--fg);font-weight:650;margin:0 0 .2rem}
.pub .sec{margin:0 0 .55rem;color:var(--muted);font-size:.93rem}
.jl{list-style:none;margin:0;padding:0;border-top:1px solid var(--line)}
.jl li{padding:.75rem 0 .8rem;border-bottom:1px solid var(--line)}
.jl a.n{font-weight:650;text-decoration:none;color:var(--accent)}
.jl a.n:hover{text-decoration:underline}
.jl p{margin:.2rem 0 0;font-size:.95rem;line-height:1.5}
.jl .t{margin:.3rem 0 0;display:flex;flex-wrap:wrap;gap:.3rem .45rem;font-size:.8rem}
.jl .t span{background:var(--bg);border:1px solid var(--line);border-radius:999px;padding:.02rem .55rem;color:var(--muted)}
.jl .t span.ok{border-color:#9ec7a6;color:#2f6b3b}
.jl .t span.warn{border-color:#e0b46a;color:#8a5300}
.closed a.n{color:var(--fg)}
@media (prefers-color-scheme:dark){.jl .t span.ok{border-color:#3d6b47;color:#8fd19e}.jl .t span.warn{border-color:#7a5a20;color:#f0b35a}}
"""


def body() -> str:
    checked = day(CHECKED)
    toc = "".join(f'<a href="#{k}">{esc(t)}</a>' for k, t, _, _ in SECTIONS) + '<a href="#closed">Closed</a>'
    secs = []
    for key, title, lede, items in SECTIONS:
        rows = []
        for name, url, what, tags, status in items:
            t = "".join(f"<span>{esc(x)}</span>" for x in tags)
            if status is None:
                t += f'<span class="ok">Checked open on {checked}</span>'
            elif status == "preprint":
                t += "<span>No peer review</span>"
            else:
                t += f'<span class="warn">{esc(status)}</span>'
            rows.append(f'<li><a class="n" href="{esc(url)}">{esc(name)}</a><p>{esc(what)}</p><p class="t">{t}</p></li>')
        secs.append(f'<section id="{key}"><h2>{esc(title)}</h2>' + (f'<p class="sec">{esc(lede)}</p>' if lede else "")
                    + f'<ul class="jl">{"".join(rows)}</ul></section>')
    closed = "".join(f'<li><a class="n" href="{esc(u)}">{esc(n)}</a><p>{esc(w)}</p></li>' for n, u, w in CLOSED)
    secs.append('<section id="closed"><h2>Closed or not open yet</h2><p class="sec">Older guides still name these.</p>'
                f'<ul class="jl closed">{closed}</ul></section>')
    return ('<div class="pub">\n'
            '<h1 class="big">Where to publish a failed attempt</h1>\n'
            '<p class="lede">Journals and other places that publish negative and null results, failed replications and '
            "methods that did not work, by field.</p>\n"
            f'<p class="checked">Last checked on {checked}, each against its own page: the link on its name is the page that '
            "says what it takes. The list is checked again at least every six months.</p>\n"
            f'<p class="why">{WHY}</p>\n'
            f'<nav class="toc" aria-label="Fields">{toc}</nav>\n'
            + "\n".join(secs) + "\n</div>")
