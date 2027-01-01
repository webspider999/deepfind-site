"""Checks the record page against the seven design rules in the DeepFind plan."""
import copy
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import render  # noqa: E402
import sitenav  # noqa: E402
import nrr  # noqa: E402

NRR_DIR = Path(nrr.__file__).resolve().parent
TRIAL = json.loads((NRR_DIR / "examples" / "stopped-trial.json").read_text(encoding="utf-8"))
VOID = {"meta", "link", "br", "hr", "img", "input", "source", "wbr"}


class Page(HTMLParser):
    """Collects tags, visible text and balance errors."""

    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.tags, self.text = [], [], [], []
        self.in_hidden = 0

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag in ("script", "style", "head"):
            self.in_hidden += 1
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.in_hidden -= 1
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unexpected </{tag}>, open: {self.stack[-3:]}")
        else:
            self.stack.pop()

    def handle_data(self, data):
        if not self.in_hidden and data.strip():
            self.text.append(data.strip())


def parse(s):
    p = Page()
    p.feed(s)
    p.close()
    return p


def rehash(r):
    r["content_hash"] = nrr.content_hash(r)
    return r


@pytest.fixture(autouse=True)
def fresh_render_state(monkeypatch):
    # the builder sets these on the module for a whole build; a test run after a build saw its values (A-91: the crawler
    # test failed when test_site ran first), so every test here starts from the module's own defaults
    monkeypatch.setattr(render, "KNOWN", {})
    monkeypatch.setattr(render, "CRAWLERS_OPEN", True)


@pytest.fixture
def out(tmp_path):
    files = render.render(TRIAL, tmp_path)
    return {k: v.read_text(encoding="utf-8") for k, v in files.items()} | {"paths": files}


def leaves(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for v in obj:
            yield from leaves(v, path)
    else:
        yield path, obj


def test_page_is_well_formed(out):
    p = parse(out["html"])
    assert p.errors == [] and p.stack == []
    assert out["html"].startswith("<!doctype html>")


# Rule 1: one record, one page, one permanent address
def test_one_permanent_address(out):
    rid, url = TRIAL["id"], TRIAL["url"]
    assert out["paths"]["html"].name == f"{rid}.html"  # served at /r/<ID> with clean URLs
    assert f'<link rel="canonical" href="{url}">' in out["html"]
    assert f'<meta property="og:url" content="{url}">' in out["html"]
    assert f'data-record-id="{rid}"' in out["html"]


# Rule 2: the first line is the one plain sentence
def test_summary_is_the_first_line(out):
    p = parse(out["html"])
    article = out["html"].split("<article", 1)[1]
    first_tag = re.search(r"<(\w+)", article.split(">", 1)[1]).group(1)
    assert first_tag == "h1"
    h1 = re.search(r"<h1>(.*?)</h1>", out["html"], re.S).group(1)
    assert html.unescape(h1) == TRIAL["summary"]
    # only the site bar (the name, kept as text, and the way back; the Menu is a drawing with a name) comes before it on
    # screen (design requests 25 and 28; the bar since 6 Dec 2026)
    assert p.text[:3] == ["DeepFind", "Back to the library", TRIAL["summary"]]
    assert out["txt"].splitlines()[0] == TRIAL["summary"]
    assert f'<meta name="description" content="{html.escape(TRIAL["summary"])}">' in out["html"]


# Rule 3: same record as data and plain text at predictable addresses, plus bulk
def test_data_and_text_at_predictable_addresses(out):
    url = TRIAL["url"]
    assert f'<link rel="alternate" type="application/json" href="{url}.json"' in out["html"]
    assert f'<link rel="alternate" type="text/plain" href="{url}.txt"' in out["html"]
    assert f'href="{render.BULK_URL}"' in out["html"]
    assert out["paths"]["json"].name == TRIAL["id"] + ".json"
    assert out["paths"]["txt"].name == TRIAL["id"] + ".txt"
    data = json.loads(out["json"])
    assert data == TRIAL
    assert nrr.validate(data) == ([], [])


def test_nothing_in_the_record_is_dropped(out):
    page_text = html.unescape(" ".join(parse(out["html"]).text))
    for path, v in leaves(TRIAL):
        if v is None:
            continue
        raw = render.num(v)
        assert raw in out["txt"] or str(v) in out["txt"], ("txt", path, v)
        if isinstance(v, str) and path not in {"format_version", "status", "record_licence", "stop_reasons_by", "failure_type", "failure_degree", "failure_degree_by", "counts_against_claim",
                                               "transferability.scope", "confidence_tier", "origin",
                                               "depositor.kind", "performed_by", "dates.added", "source.retrieved"}:
            assert v in page_text or v in html.unescape(out["html"]), ("html", path, v)
    assert "1,958 patients" in page_text
    assert "29 Nov 2026" in page_text


def test_source_labels_keep_their_own_spelling(out):
    # headings (<dt>) are uppercased by the stylesheet, so source codes must sit in <dd>
    assert "<li><code>overallStatus</code>: <code>TERMINATED</code></li>" in out["html"]
    assert "overallStatus" not in "".join(re.findall(r"<dt>.*?</dt>", out["html"]))


# Rule 4: nothing hidden behind scripts, logins or popups
def test_no_scripts_no_outside_resources(out):
    tags = parse(out["html"]).tags
    scripts = [a for t, a in tags if t == "script"]
    assert scripts == [{"type": "application/ld+json"}]
    # one form, the bar's search box (Day 11, request 50): a GET to /search, which needs no script
    assert [a for t, a in tags if t == "form"] == [{"class": "ps", "action": "/search", "method": "get", "role": "search"}]
    assert [a.get("name") for t, a in tags if t == "input"] == ["q"]
    for t, attrs in tags:
        assert t not in ("img", "iframe", "object", "embed", "dialog", "details", "noscript")
        assert "src" not in attrs
        assert not any(k.startswith("on") for k in attrs), (t, attrs)
        if t == "link":
            # round 5: RFC 5829's links between versions
            assert attrs.get("rel") in ("icon", "apple-touch-icon", "canonical", "alternate", "version-history", "predecessor-version",
                                        "successor-version", "latest-version")
    assert "display:none" not in out["html"].replace(" ", "")
    # The one file a page may load is DeepFind Sans, from the same site, and the text shows at once without it
    # (font-display: swap, system fonts after it).
    assert re.findall(r"url\(([^)]*)\)", out["html"]) == ['"/fonts/DeepFindSans.woff2"']
    assert "font-display:swap" in out["html"] and '"DeepFind Sans",system-ui' in out["html"]
    # the record's own page stays under 20 KB; the bar's styles, the Menu and the footer's list, the same on every page
    # (the design's, requests 48 to 54, 6 Dec 2026), add about 7 KB, and the bar's search box (Day 11, request 50) about
    # 1.5 KB more, and the Guide and Add DeepFind to your AI in the Menu and the footer (the release of 8 Dec 2026) about
    # 150 bytes: held to 9.5 KB together
    shared = len((sitenav.CSS + sitenav.BOX + sitenav.menu() + sitenav.footer_nav()).encode())
    assert len(out["html"].encode()) - shared < 20_000 and shared < 9_600


# Rule 5: trust visible at a glance: tier, source, date, depositor
def test_trust_strip_comes_right_after_the_summary(out):
    after_h1 = out["html"].split("</h1>", 1)[1]
    strip = re.match(r'\s*<dl class="trust".*?</dl>', after_h1, re.S)
    assert strip, "trust strip must follow the summary"
    text = html.unescape(re.sub(r"<[^>]+>", " ", strip.group(0)))
    for needle in ("Confidence", "Published", "tier 4 of 5", "Source", "ClinicalTrials.gov", "NCT01739348",
                   "Added", "29 Nov 2026", "Deposited by", "DeepFind, imported from ClinicalTrials.gov"):
        assert needle in text, needle


def test_result_at_a_glance(out):
    text = html.unescape(re.sub(r"<[^>]+>", " ", out["html"]))
    assert re.search(r"Does it count against the claim\?\s+Yes\s+stopped for lack of efficacy or futility\s+"
                     r"worked out from the stop reason", text)
    # fifth blind read, 5 Dec 2026: "stop reason: Negative" read as a negative result; the page says what it means
    assert re.search(r"Kind of failure\s+Stopped early\s+stop reason: Negative \(lack of efficacy or futility\)\s+"
                     r"assigned by: a person at DeepFind, from the source.s text", text)
    assert re.search(r"Would it fail elsewhere too\?\s+Not stated\s+the source does not say", text)
    assert "Does it count against the claim: yes (stopped for lack of efficacy or futility; worked out from the stop reason)" in out["txt"]


def _stopped(reasons, counts, by="model:opentargets/clinical_trial_stop_reasons@5594f9e5cb21"):
    r = copy.deepcopy(TRIAL)
    r["stop_reasons"], r["stop_reasons_by"], r["counts_against_claim"] = reasons, by, counts
    return rehash(r)


def test_counts_says_only_what_the_stop_reason_can_tell(tmp_path):
    # A safety stop is never shown as "tested and did not hold", and never "because of the harm": the registry's words often
    # do not say the harm was the treatment's (A-92: DF000000008828, "a single, unexpected serious event").
    page = render.render(_stopped(["Safety and Side Effects"], "yes"), tmp_path / "a")["html"].read_text()
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    assert "stopped for what a model read as safety or side effects; the registry's own words say what was seen" in text
    assert "did not hold" not in text
    # A stop for money or recruitment does not bear on the claim; it is never shown as "never tested".
    page = render.render(_stopped(["Insufficient Enrolment"], "no"), tmp_path / "b")["html"].read_text()
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    assert re.search(r"Does it count against the claim\?\s+No\s+it ended for a reason that does not bear on whether the claim holds", text)
    assert "without testing" not in text and "before the claim was tested" not in text


def test_a_model_is_named_with_its_version_and_long_names_wrap(tmp_path):
    page = render.render(_stopped(["Negative"], "yes"), tmp_path)["html"].read_text()
    text = html.unescape(re.sub(r"<[^>]+>", " ", page.replace("<wbr>", "")))
    assert "assigned by: a classifier, opentargets/clinical_trial_stop_reasons at version 5594f9e5cb21, from the source's text" in text
    # check of v153, item 7: the name breaks after "/" and "_", never mid-word
    assert "opentargets/<wbr>clinical_<wbr>trial_<wbr>stop_<wbr>reasons" in page
    # the answer tiles share the width evenly and break long words, so a long model name cannot squeeze the others
    assert "grid-template-columns:repeat(3,minmax(0,1fr))" in page and ".answers div{" in page and "overflow-wrap:anywhere" in page


# Rule 6: AI crawlers welcome
def test_crawlers_welcome_and_structured_data(out):
    assert '<meta name="robots" content="index, follow, max-snippet:-1">' in out["html"]
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', out["html"], re.S).group(1))
    assert ld["@type"] == "Dataset" and ld["identifier"] == TRIAL["id"] and ld["url"] == TRIAL["url"]
    assert ld["description"] == TRIAL["summary"]
    assert ld["isBasedOn"]["identifier"] == "NCT01739348"
    assert {d["contentUrl"] for d in ld["distribution"]} == {TRIAL["url"] + ".json", TRIAL["url"] + ".txt"}


# Rule 7 is about where design effort goes; the page stays plain (checked by the size and no-script tests).


def test_licence_is_stated_in_both_layers_and_never_overclaimed(out):
    cc_by = "https://creativecommons.org/licenses/by/4.0/"
    scope = ("CC BY 4.0 covers what DeepFind adds (summary sentence, classifications, structure). "
             "Content from ClinicalTrials.gov stays under its own terms: ClinicalTrials.gov terms and conditions.")
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', out["html"], re.S).group(1))
    assert ld["license"] == cc_by
    assert ld["copyrightNotice"] == scope
    assert ld["creditText"] == "DeepFind record DF000000000195, https://deepfind.com/r/DF000000000195"
    assert ld["isBasedOn"]["license"] == "ClinicalTrials.gov terms and conditions"
    page_text = html.unescape(" ".join(parse(out["html"]).text))
    assert "Credit: DeepFind record DF000000000195, https://deepfind.com/r/DF000000000195" in page_text
    assert "Content from ClinicalTrials.gov stays under its own terms: ClinicalTrials.gov terms and conditions." in page_text
    assert f"Licence: CC-BY-4.0 ({cc_by}). {scope}" in out["txt"]
    # the source's data is never described as CC BY
    assert not re.search(r"ClinicalTrials\.gov[^.]{0,40}(is|are) (licensed )?(under )?CC BY", page_text + out["txt"])


def test_example_pages_are_marked_and_kept_out_of_indexes(tmp_path):
    files = render.render(TRIAL, tmp_path, example=True)
    page, txt = files["html"].read_text(), files["txt"].read_text()
    assert '<meta name="robots" content="noindex, follow">' in page
    assert "This ID is an example and has not been issued." in page
    assert txt.splitlines()[0] == TRIAL["summary"]
    assert "has not been issued" in txt.splitlines()[2]


def test_invalid_record_is_not_rendered(tmp_path):
    r = copy.deepcopy(TRIAL)
    r["tested_on"]["sample_size"] = 19580  # hash no longer matches
    with pytest.raises(ValueError):
        render.render(r, tmp_path)
    assert not (tmp_path / "r").exists()


def test_withdrawn_numbers_mined_related_all_render(tmp_path):
    r = copy.deepcopy(TRIAL)
    r["status"] = "withdrawn"
    r["withdrawal_reason"] = "Duplicate of DF000000000292."
    r["origin"] = "mined"
    r["extraction"] = {"model": "example-model", "prompt_version": "1", "evidence_location": "Results, paragraph 2",
                       "evidence_quote": "No difference <between> arms & groups."}
    r["outcome"]["effect"] = {"measure": "Mean difference", "value": -0.4, "interval_low": -1.2,
                              "interval_high": 0.4, "interval_level": 95}
    r["outcome"]["p_value"] = 0.31
    r["related"] = [{"id": "DF000000000292", "relation": "same_claim"}]
    r["entities"] = [{"type": "drug", "name": "verubecestat", "id": "https://www.wikidata.org/wiki/Q27270653"}]
    r["dates"]["updated"] = "2026-12-01"
    files = render.render(rehash(r), tmp_path)
    page = files["html"].read_text()
    assert parse(page).errors == []
    after_h1 = page.split("</h1>", 1)[1].lstrip()
    assert after_h1.startswith('<p class="note withdrawn"><strong>Withdrawn.</strong> Duplicate of DF000000000292.')
    assert "Mean difference -0.4 (95% interval -1.2 to 0.4)" in page
    assert "No difference &lt;between&gt; arms &amp; groups." in page
    assert 'href="https://deepfind.com/r/DF000000000292"' in page
    # page read, 21 Dec 2026 (DF000000043263): the rest of a withdrawn page read as if the record stood
    assert render.WITHDRAWN_BELOW.replace(";", ";") in page
    assert "<dd>Withdrawn<small>Do not rely on it. As issued, it said:" in page
    assert f"version {r['version']} (withdrawn):" in page
    assert '"creativeWorkStatus": "Withdrawn"' in page
    txt = files["txt"].read_text()
    assert txt.splitlines()[0] == r["summary"]
    assert "Withdrawn: Duplicate of DF000000000292." in txt


def test_deposit_by_a_person(tmp_path):
    soft = json.loads((NRR_DIR / "examples" / "software-dead-end.json").read_text(encoding="utf-8"))
    soft["origin"] = "deposit"
    soft["depositor"] = {"kind": "person", "id": "https://orcid.org/0000-0002-1825-0097", "name": "A Researcher"}
    files = render.render(rehash(soft), tmp_path)
    page = files["html"].read_text()
    assert "A Researcher (person)" in page
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))
    assert ld["creator"] == {"@type": "Person", "name": "A Researcher", "@id": "https://orcid.org/0000-0002-1825-0097"}


def test_degree_and_advice_show_whose_they_are(tmp_path):
    soft = json.loads((NRR_DIR / "examples" / "software-dead-end.json").read_text(encoding="utf-8"))
    soft["origin"] = "agent_log"
    soft["depositor"] = {"kind": "agent", "id": "agent:example", "name": "Example agent"}
    soft["failure_degree"] = "contradicted"
    soft["failure_degree_by"] = "depositor"
    soft["advice"] = {"recommended_action": "change_method",
                      "recommended_alternative": "Use processes instead of threads for CPU-bound work.",
                      "risk": "high_risk_false_progress", "by": "depositor"}
    files = render.render(rehash(soft), tmp_path)
    page, txt = files["html"].read_text(), files["txt"].read_text()
    assert parse(page).errors == []
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    assert re.search(r"How bad was the failure\?\s+Contradicted: the result went against the claim", text)
    # design request 35: who gave it in the heading, the interview's words in the rows
    assert re.search(r"Advice from the depositor\s+Recommended\s+Change the method\s+Recommended instead\s+Use processes", text)
    assert "Given by" not in text
    assert "Advice (given by depositor):" in txt and "- action: change_method" in txt
    assert "How bad was the failure: contradicted (the result went against the claim; judged by depositor)" in txt
    assert re.search(r"How bad was the failure\?\s+Contradicted: the result went against the claim\s+judged by: the depositor", text)
    assert re.search(r"Does it count against the claim\?\s+Yes\s+the claim was tested and did not hold\s+as the depositor reports it", text)


def test_curated_and_model_judges_read_the_same_everywhere():
    assert render.given_by_text("curated") == "a person at DeepFind"
    assert render.stop_reasons_by_text("curated").startswith("a person at DeepFind")
    assert render.given_by_text("model:wang-curator@2") == "a model, wang-curator at version 2"
    assert render.FAILURE_TYPE["opposite_result"] == "Had the opposite effect or did harm"


def test_scope_is_the_sources_judgment_and_its_limits_are_in_its_words():
    dead_end = json.loads((NRR_DIR / "examples" / "software-dead-end.json").read_text(encoding="utf-8"))
    page, txt = render.render_html(dead_end, example=True), render.render_txt(dead_end, example=True)
    assert "tied to this setup" in page and "as the source judges it" in page
    # where it does not apply is a strip of its own across the foot of the answer tiles (design request 18)
    strip = page.split('<div class="wide">', 1)[1].split("</div>", 1)[0]
    assert "Where it does not apply, in the source&#x27;s words" in strip and "Does not transfer to multiprocessing" in strip
    assert "Does not transfer" not in page.split("Would it fail elsewhere too?")[1].split("</div>", 1)[0]
    assert "Where it does not apply, in the source's words: Does not transfer to multiprocessing" in txt
    broad = copy.deepcopy(dead_end)
    broad["transferability"]["scope"] = "broad"
    page = render.render_html(broad, example=True)
    assert "several independent settings" not in page and "not tied to one setup, as the source judges it" in page
    deposit = copy.deepcopy(broad)
    deposit["origin"] = "deposit"
    assert "as the depositor judges it" in render.render_html(deposit, example=True)
    # A scope nobody stated has no judge.
    assert "judges it" not in render.render_html(TRIAL, example=True).split("Would it fail elsewhere too?")[1][:300]



def a_draft():
    r = copy.deepcopy(TRIAL)
    r["id"] = nrr.id_make(9_001_739_348)
    r["url"] = "https://deepfind.com/r/" + r["id"]
    r["content_hash"] = nrr.content_hash(r)
    assert nrr.is_draft_id(r["id"]) and nrr.validate(r)[0] == []
    return r


def test_a_draft_is_never_published_as_a_record(tmp_path):
    # check of v146, issue 4: render.py wrote a DF9 draft as an ordinary page, indexed, citable, with no notice
    with pytest.raises(ValueError, match="draft"):
        render.render(a_draft(), tmp_path)
    (tmp_path / "draft.json").write_text(json.dumps(a_draft()), encoding="utf-8")
    assert render.main([str(tmp_path / "draft.json"), str(tmp_path)]) == 1
    assert not (tmp_path / "r").exists()


def test_a_draft_review_copy_says_so_everywhere_and_is_not_citable(tmp_path):
    r = a_draft()
    files = render.render(r, tmp_path, draft=True)
    page, txt = files["html"].read_text(), files["txt"].read_text()
    assert '<meta name="robots" content="noindex, nofollow">' in page
    assert "application/ld+json" not in page and 'rel="canonical"' not in page
    assert "<strong>Draft record.</strong>" in page and "draft IDs are never issued" in page
    cite = page.split('<p class="cite">', 1)[1].split("</p>", 1)[0]
    assert cite.startswith("Not citable yet") and "NCT01739348" in cite and "DeepFind (20" not in cite
    assert "Not released for reuse or for training AI models yet" in page
    assert "reuse them freely" not in page and "This draft is not released" in page
    assert txt.splitlines()[2].startswith("Draft record: ") and "Cite as:" not in txt and "Not citable yet" in txt
    assert "Credit: DeepFind record" not in txt
    # however the page is asked for, a draft is marked
    assert "<strong>Draft record.</strong>" in render.render_html(r) and "noindex" in render.render_html(r)


def test_the_source_id_has_a_line_of_its_own_in_the_trust_row(out):
    trust = out["html"].split('<dl class="trust"', 1)[1].split("</dl>", 1)[0]
    assert '<a class="sid" href="https://clinicaltrials.gov/study/NCT01739348" title="NCT01739348">NCT01739348</a>' in trust
    assert " · " not in trust
    assert ".trust a.sid{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" in out["html"]


def test_no_row_can_grow_past_the_page(out):
    # check of v146, issue 5, and design request 17: on a 390 px phone the page was 504 px wide, pushed out by one
    # 58-character word in "What DeepFind changed" (the classifier's name)
    css = out["html"]
    assert ".rows div{display:grid;grid-template-columns:11.5rem minmax(0,1fr)" in css
    assert ".tail .rows div{grid-template-columns:9.5rem minmax(0,1fr)" in css
    assert ".rows div,.tail .rows div{grid-template-columns:minmax(0,1fr)" in css
    assert "article{overflow-wrap:anywhere}" in css and "word-break:break-all" not in css
    assert ".trust{grid-template-columns:repeat(2,minmax(0,1fr))}" in css      # on a phone too: a 70-character source ID pushed it to 740 px


def test_the_logo_is_drawn_in_the_page_and_the_name_stays_text(out):
    bar = out["html"].split('<header class="site">', 1)[1].split("</header>", 1)[0]
    assert '<span class="bn">DeepFind</span><svg' in bar and 'class="logo"' in bar and 'aria-hidden="true"' in bar
    assert "library of failed" not in bar        # design request 25: the site's line left the bar for the footer
    # the bar is the logo, the way back and the Menu (the port of the design's bar, 6 Dec 2026); the pages it once listed
    # are in the Menu and the footer
    assert '<a class="back" href="/r">Back to the library</a>' in bar and 'popovertarget="dmenu"' in bar and "<nav" not in bar
    assert 'stroke="currentColor"' in bar          # the letters follow the text colour, dark mode included


def test_day7_rules_as_judge_and_a_safety_claim():
    # format 0.1 (Day 7): stop reasons read by DeepFind's named rules; a safety stop's claim is about safety
    import copy as _copy
    r = _copy.deepcopy(TRIAL)
    r["stop_reasons"], r["stop_reasons_by"], r["counts_against_claim"] = ["Another Study"], "rules:deepfind-ctgov@0.7", "unclear"
    assert render.stop_reasons_by_text(r["stop_reasons_by"]) == "DeepFind's fixed rules, deepfind-ctgov at version 0.7, from the source's text"
    r = _copy.deepcopy(TRIAL)
    r["stop_reasons"] = ["Safety and Side Effects"]
    r["claim"] = "In Test Condition, Testdrug-A can be used safely as tested in this trial."
    assert render.counts_text(r)[1] == "stopped for what a model read as safety or side effects; the registry's own words say what was seen"
    r["claim"] = "Verubecestat slows cognitive and functional decline in mild-to-moderate Alzheimer's disease."
    assert render.counts_text(r)[1].endswith("the outcome the claim is about may never have been measured")


# ----- loop run 1 (1 Dec 2026) -----
def test_a_drafts_data_carries_the_notice(tmp_path):
    # check of v153, item 1: the data said CC BY while the page said not released
    r = _stopped(["Negative"], "yes")
    r = dict(r, id=nrr.id_make(9000000123), url=nrr.URL_PREFIX + nrr.id_make(9000000123))
    r["content_hash"] = nrr.content_hash(r)
    data = json.loads(render.render(r, tmp_path, draft=True)["json"].read_text())
    assert data["draft_notice"].startswith("A draft") and data["record"]["id"] == r["id"]


def test_the_sources_own_aim_is_shown_as_its_words(tmp_path):
    r = _stopped(["Negative"], "yes")
    r["source"]["original_labels"]["briefSummary"] = "This test trial asks whether a test drug lowers a test marker."
    r["content_hash"] = nrr.content_hash(r)
    page = render.render(r, tmp_path)["html"].read_text()
    page = html.unescape(page)
    assert "What it set out to do, in the source's words" in page and "The aim as the source registered it, not a result." in page


def test_the_sites_line_opens_the_footer_after_its_list_of_pages_that_exist(out):
    # design request 25 (revised 3 Dec 2026): the line opens the footer's text; since 6 Dec the footer's list of pages comes
    # first (requests 48 to 54), and the Menu and the footer list only pages that exist (Web, 6 Dec 2026, 00:58)
    foot = out["html"].split("<footer>", 1)[1]
    assert foot.lstrip().startswith(sitenav.footer_nav() + f"\n<p>{html.escape(render.SITE_LINE)}</p>")
    assert 'class="home" href="/" aria-label="DeepFind, home"' in out["html"]
    assert out["html"].count('<div id="dmenu" class="dmenu" popover>') == 1 and "<script>" not in out["html"]
    assert sitenav.menu("/r").count('aria-current="page"') == 1 and sitenav.menu().count('aria-current="page"') == 0


def test_the_menu_and_the_footer_list_only_live_pages_and_nothing_from_the_prototypes():
    # Web, 6 Dec 2026, 00:58: "Find: Library (/r), and Look up an ID until Day 11. For programs and AI: Download everything
    # (/bulk), API (/api). About: What DeepFind is. Leave out 'Add a failed attempt' until /add exists, the search box until
    # /search exists, and every 'to come' line"; /where-to-publish joins "Share a failed attempt" once it is live
    # Day 11 (7 Dec 2026): Search and every name the search reads are live, and the search box takes IDs, so "Look up an
    # ID" is in no Menu (request 49)
    # the release of 8 Dec 2026: the guide and Add DeepFind to your AI are live (D3, D6)
    # 10 Dec 2026 (A-120, 1.3 and 1.4): the design's Withdrawn records and How records are corrected, live with versions
    assert sitenav.GROUPS == [("Find", [("Search", "/search"), ("Library", "/r"), ("Withdrawn records", "/withdrawn"),
                                        ("Every name the search reads", "/names"), ("Guide", "/guide")]),
                              ("Share a failed attempt", [("Where to publish a failed attempt", "/where-to-publish")]),
                              ("For programs and AI", [("Download everything", "/bulk"), ("API", "/api"),
                                                       ("Add DeepFind to your AI", "/ai")]),
                              ("About", [("What DeepFind is", "/guide#what"), ("Watch the film", "/film"),
                                         ("How records are corrected", "/corrections"),
                                         ("Privacy", "/privacy")])]   # 20 Dec 2026: the privacy page, approved by Web
    assert sitenav.BOX in sitenav.bar(render.LOGO) and "<form" not in sitenav.bar(render.LOGO, sitenav.HOME_BACK, False)
    assert [sitenav.has_box(p) for p in ("/", "/search", "/search?q=x", "/404", "/r/DF000000000389", "/names")] == \
        [False, False, False, False, True, True]
    assert sitenav.back_for("/search?q=x") == sitenav.SEARCH_BACK and sitenav.back_for("/r/DF000000000389") == sitenav.RECORD_BACK
    for part in (sitenav.bar(render.LOGO), sitenav.menu(), sitenav.footer_nav(), sitenav.CSS):
        for word in ("to come", "claude.ai", "Prototype", "Add a failed attempt", "Look up an ID", "<script"):
            assert word not in part, word
    assert sitenav.bar(render.LOGO, None).count('class="back"') == 0          # the home page has no way back
    # the Menu slides in from the right and back out; with less motion asked for it fades where it stands
    assert ".dmenu .dpanel{" in sitenav.CSS and "transform:translateX(100%)" in sitenav.CSS
    assert "@media (prefers-reduced-motion:reduce){" in sitenav.CSS and ".dmenu .dpanel{transform:none;opacity:0" in sitenav.CSS
    # on the white bar the Menu is a solid white pill (Web, 4 Dec 2026, 13:53)
    assert ".site .dbtn{--dm-glass:#fff;" in sitenav.CSS and "backdrop-filter:none" in sitenav.CSS


def test_the_four_actions_read_as_in_the_deposit_interview():
    assert render.ACTION == {"retry": "Try it again as it was", "change_method": "Change the method",
                             "narrow_claim": "Narrow the claim", "abandon_route": "Drop this route"}


# Audit of 3 Dec 2026, finding 6: with the kind last, a title cut short in a preview lost what happened.
def test_the_title_says_what_happened_first_and_marks_the_claim_as_tested(out):
    title = html.unescape(re.search(r"<title>(.*?)</title>", out["html"]).group(1))
    assert title == f"Stopped early (read as lack of efficacy or futility). Claim tested: {TRIAL['claim'].rstrip('.')} | DeepFind {TRIAL['id']}"
    assert f'<meta property="og:title" content="{html.escape(title.split(" | ")[0])}">' in out["html"]


# Fifth blind read, 5 Dec 2026 (L-page-37): "Stopped early. Claim tested: ... XL999 can be used safely as tested", read
# alone as a preview shows it, said the claim and not what happened to it; the stop's reason now comes first.
@pytest.mark.parametrize("reasons,starts", [
    (["Safety and Side Effects"], "Stopped early (read as safety or side effects). Claim tested: "),
    (["Negative"], "Stopped early (read as lack of efficacy or futility). Claim tested: "),
    # sixth blind read, A-90: "for safety and lack of efficacy" stated a model's reading as fact, and "lack of efficacy"
    # dropped futility; the title now says it is a reading and gives the classifier's whole category
    (["Negative", "Safety and Side Effects"],
     "Stopped early (read as safety or side effects, and as lack of efficacy or futility). Claim tested: "),
    (["Business/Administrative"], "Stopped early. Claim tested: "),
])
def test_the_title_says_why_a_trial_stopped_where_that_bears_on_the_claim(reasons, starts):
    r = copy.deepcopy(TRIAL)
    r["stop_reasons"] = reasons
    assert render.title_of(r).startswith(starts)


# Audit of 3 Dec 2026, finding 5: "not a verdict on the claim" beside "Does it count against the claim? Yes" read as a
# contradiction; the site's line says what the Yes is about, on the page and at the end of the text.
def test_the_sites_line_says_what_counts_against_is_about(out):
    assert "about that attempt alone, not a verdict on the claim" in render.SITE_LINE
    assert out["txt"].rstrip().endswith("Whether it counts against the claim is about this attempt alone, not a verdict on the claim.")


# Sixth blind read, 5 Dec 2026 (A-90): a record the store lists in known-problems.json said nothing of it on its own page
# or text, so a reader of one record could not learn its answer is called wrong. Made-up wording; the real classes are
# the store's.
def test_a_record_with_a_known_problem_says_so_on_its_page_and_in_its_text(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "KNOWN", {TRIAL["id"]: [{"says": "Its stop may rest on another trial.",
                                                        "answer_if_confirmed": "unclear"}]})
    files = render.render(TRIAL, tmp_path)
    page, txt = (files[k].read_text(encoding="utf-8") for k in ("html", "txt"))
    note = re.search(r'<p class="note known"><strong>Known problem\.</strong> (.*?)</p>', page, re.S)
    assert note and "Its stop may rest on another trial." in html.unescape(note.group(1))
    assert 'may be "Unclear", not "Yes", for the reason above.' in html.unescape(note.group(1))
    assert "the record gets version 2, with this version kept" in html.unescape(note.group(1))
    assert any(x.startswith("Known problem: Reviews since this record was issued found: Its stop may rest") for x in txt.splitlines())


def test_a_record_without_a_known_problem_has_no_note(out):
    assert 'class="note known"' not in out["html"] and "Known problem:" not in out["txt"]


# A-90: 38 ClinicalTrials.gov records left "Registered in advance" out silently, which read as "not registered".
def test_registered_in_advance_says_not_known_when_the_registry_cannot_tell(tmp_path):
    r = copy.deepcopy(TRIAL)
    r["method"]["preregistered"] = None
    rehash(r)
    files = render.render(r, tmp_path)
    page, txt = (files[k].read_text(encoding="utf-8") for k in ("html", "txt"))
    assert re.search(r"<dt>Registered in advance</dt><dd>not known<small>the registry&#x27;s dates cannot tell", page)
    assert "Registered in advance: not known (the registry's dates cannot tell whether it was submitted before the study started)" in txt
    # 1 Jan 2027: left out is not the same: 30 written trials had never worked it out, and the dates could tell for 18 live ones
    del r["method"]["preregistered"]
    rehash(r)
    txt = render.render(r, tmp_path)["txt"].read_text(encoding="utf-8")
    assert "Registered in advance: not known (this record does not say; the registry entry gives both dates)" in txt


def test_a_version_written_by_a_model_says_so_and_is_cited_by_its_own_year():
    # 1 Jan 2027, a page read: "made by written by claude-opus-5-6", and "DeepFind (2026)" for a version made in 2027
    assert render.made_by({"mapper": "written by claude-opus-5-6"}) == "an AI model, Claude Opus 5.6"
    assert render.made_by({"mapper": "DeepFind ctgov mapper 0.13"}) == "DeepFind's ctgov mapper 0.13"
    r = copy.deepcopy(TRIAL)
    r["dates"].update(added="2026-12-04", updated="2027-01-01")
    assert render.citation(r).startswith("DeepFind (2027)")


# A-90: every page said "index" in its robots tag while every response's header said noindex, nofollow.
@pytest.mark.parametrize("open_,want", [(True, "index, follow, max-snippet:-1"), (False, "noindex, nofollow")])
def test_the_robots_tag_follows_the_launch_state(tmp_path, monkeypatch, open_, want):
    monkeypatch.setattr(render, "CRAWLERS_OPEN", open_)
    files = render.render(TRIAL, tmp_path)
    assert f'<meta name="robots" content="{want}">' in files["html"].read_text(encoding="utf-8")


# Re-read of the ninth read's fixes (A-96, 6 Dec 2026): the note gave the outside-evidence reason for every class, said
# "may be" where the class says "is", and promised "a version 2" to records already at version 2. Made-up wording.
def test_a_known_problem_note_says_the_answer_as_its_class_does_and_names_the_next_version(tmp_path, monkeypatch):
    r = copy.deepcopy(TRIAL)
    r["version"] = 2
    monkeypatch.setattr(render, "KNOWN", {r["id"]: [{"says": "A pilot with no bar: the record's answer is unclear, not yes.",
                                                     "answer_if_confirmed": "unclear"}]})
    assert render.answer_verb(render.KNOWN[r["id"]]) == "is"
    note = " ".join(render.known_note(r))
    assert 'is "Unclear", not "Yes", for the reason above.' in note and "outside a trial" not in note
    assert "the record gets version 3, with this version kept" in note and "version 2," not in note
    monkeypatch.setattr(render, "KNOWN", {r["id"]: [{"says": "So if the stop rests on such evidence the record's answer is "
                                                             "unclear, not yes.", "answer_if_confirmed": "unclear"}]})
    assert render.answer_verb(render.KNOWN[r["id"]]) == "may be"


# 1 Jan 2027, before any paper was issued: a paper's record said "in the source's words" over the model's own limits, and a cohort study
# read as "the trial ran to a result". Made-up record.
def test_limits_a_model_wrote_are_not_called_the_sources_words_and_a_paper_is_a_study():
    r = copy.deepcopy(TRIAL)
    for k in ("stop_reasons", "stop_reasons_by"):
        r.pop(k, None)
    r["counts_against_claim"], r["failure_type"] = "unclear", "null_result"
    r["extraction"] = {"model": "claude-opus-5-6", "prompt_version": "x"}
    assert render.counts_text(r)[1].startswith("the trial ran")
    r["source"]["name"] = "PubMed Central"
    assert render.counts_text(r)[1].startswith("the study ran")
    r["origin"] = "mined"
    assert render.limits_label(r) == "Limits of this result, in the words of the AI model that wrote the record"
    assert render.model_name("claude-opus-5-6 and claude-opus-5") == "Claude Opus 5.6 and Claude Opus 5"
