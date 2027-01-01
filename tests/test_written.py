"""Records an AI model wrote from the registry entry (24 Dec 2026, the fifth issue): what the pages, the text, the search
and the counts say of them. Each test names the mistake it exists for."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402
import render  # noqa: E402

STORE = ROOT / "_records"
WRITTEN = [r for r in (json.loads(p.read_text()) for p in sorted((STORE / "records").rglob("*.json"))) if r.get("extraction")
           and r["source"]["name"] == "ClinicalTrials.gov"] \
    if (STORE / "records").is_dir() else []
needs = pytest.mark.skipif(not WRITTEN, reason="the pinned store has no written record")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("written") / "public"
    build.build(STORE, out)
    return out


@needs
def test_a_written_record_says_who_wrote_it_and_whose_words_its_limits_are(site):
    # its limits were shown as "in the source's words", and its origin as "pulled out of the paper"
    for r in WRITTEN:
        t = (site / "r" / f"{r['id']}.txt").read_text(encoding="utf-8")
        h = (site / "r" / f"{r['id']}.html").read_text(encoding="utf-8")
        assert "Written by: an AI model, Claude Opus 5.6" in t and "written from it by an AI model, Claude Opus 5.6" in h
        assert "Limits of this result, in the words of the AI model that wrote the record" in t
        for wrong in ("Where it does not apply, in the source", "out of the paper", "Where in the paper", "a classifier, anthropic"):
            assert wrong not in t and wrong not in h, (r["id"], wrong)


@needs
def test_an_unclear_record_is_never_counted_as_a_failure(site):
    unclear = [r for r in WRITTEN if r["counts_against_claim"] == "unclear"]
    assert unclear
    for r in unclear:
        t = (site / "r" / f"{r['id']}.txt").read_text(encoding="utf-8")
        assert re.search(r"Does it count against the claim: unclear \(.*does not settle it", t), r["id"]
    home = (site / "index.html").read_text(encoding="utf-8")
    assert "say unclear: the attempt does not settle it, so none of them is evidence that what was tried does not work" in home


@needs
def test_the_search_finds_a_written_record_by_its_drug_and_its_disease():
    parts = {r["source"]["record_id"]: build.search_parts(r) for r in WRITTEN}
    assert parts["NCT01712074"]["along"] == [("added to", "donepezil")]           # the background drug is not what was tested
    assert parts["NCT01712074"]["tested"] == ["PF-05212377 (SAM-760)"]
    assert parts["NCT01852110"]["phrase"] == "MK-7622 added to an acetylcholinesterase inhibitor"
    assert parts["NCT00605046"]["conditions"] == ["Alzheimer Disease"]            # not "SPECT", a tag after the tracer
    assert all(p["tested"] and p["conditions"] for p in parts.values())


@needs
def test_the_count_of_rule_checked_yes_records_leaves_out_the_written_ones():
    # "DeepFind's fixed rules also had to agree" is true of the mapper's records, not of a written one
    recs = [r for _, r in build.load_records(STORE)]
    line = build.judge_line(recs)
    old = [r for r in recs if r.get("stop_reasons_by") and not r.get("extraction") and r["counts_against_claim"] == "yes"]
    assert f"for a `yes` ({len(old):,})" in line and f"In {len([r for r in WRITTEN if r.get('stop_reasons_by')]):,} of them that is the AI model that wrote the record" in line


def test_a_model_name_is_said_as_people_write_it():
    assert render.model_name("claude-opus-5-6") == "Claude Opus 5.6"
    assert render.model_name("other/model") == "other/model"


@needs
@pytest.mark.parametrize("typed", ["alzhiemers", "alzeimers", "alzhiemer", "alzheimers"])
def test_a_second_spelling_of_the_disease_does_not_switch_off_its_misspellings(typed):
    # NCT03131453 writes "Alzheimers Disease": with it, "alzhiemers" was near two spellings and listed nothing
    a = build.SEARCH.full_answer(typed)["also"]
    assert a and len(a["attempts"]) >= len([r for r in WRITTEN if any("lzheimer" in t for t in r["tags"])])


def test_a_real_drug_name_never_opens_another_drugs_records():
    assert build.SEARCH.full_answer("afatinib")["also"] is None            # apatinib is held; afatinib is another drug


# --- trials that ran to a result (24 Dec 2026): skipped until the pinned store holds one -----------------------------------
FINISHED = [r for r in WRITTEN if not r.get("stop_reasons_by")]
ran = pytest.mark.skipif(not FINISHED, reason="the pinned store has no finished trial")


def _made(nct, claim, *names):
    return {"claim": claim, "entities": [{"type": "drug", "name": n} for n in names] + [{"type": "condition", "name": "Alzheimer Disease"}],
            "tags": [], "source": {"name": "ClinicalTrials.gov", "record_id": nct}, "extraction": {"model": "x"}}


def test_a_drug_is_never_said_to_be_added_to_itself():
    # "DHP1401 and donepezil added to donepezil" (NCT03055741)
    r = _made("NCT03055741", "DHP1401 500 mg or 1,000 mg daily, added to donepezil, improves cognition more than adding placebo.",
              "DHP1401", "donepezil")
    p = build.written_parts(r)
    assert p["tested"] == ["DHP1401"] and p["phrase"] == "DHP1401 added to donepezil"


def test_a_drug_only_compared_with_is_not_named_as_tested():
    # risperidone against citalopram (NCT00073658); memantine against donepezil (NCT00505167)
    r = _made("NCT00505167", "Memantine preserves brain N-acetyl-aspartate better, compared with donepezil, in Alzheimer's disease.",
              "memantine", "donepezil")
    assert build.written_parts(r)["tested"] == ["memantine"]


@needs
def test_no_added_to_phrase_holds_a_bracket_or_a_dose():
    # "added to an existing 5) for 13 weeks" (NCT02267057)
    for r in WRITTEN:
        for _, base in build.search_parts(r)["along"]:
            assert not re.search(r"[()\d]{1,}\)|^\d", base) and len(base) < 90, (r["source"]["record_id"], base)


@ran
def test_a_mixed_library_keeps_what_the_stop_reasons_mean():
    # with the first finished trials the pages dropped what `Negative` means, who read the reasons and the counts by reason
    recs = [r for _, r in build.load_records(STORE)]
    line = build.judge_line(recs)
    assert "`Negative` means the trial was stopped for lack of efficacy or futility, nothing more" in line
    assert f"The other {len(FINISHED):,} trials ran to a result and have no `stop_reasons`" in line


@ran
def test_the_pages_never_say_the_registry_gave_a_reason_it_did_not():
    # NCT01739348 (EPOCH): Terminated, whyStopped empty, the reason is in the paper
    empty = [r for r in WRITTEN if r.get("stop_reasons") and "whyStopped" not in r["source"]["original_labels"]]
    line = build.judge_line([r for _, r in build.load_records(STORE)])
    assert not empty or f"but for {len(empty):,} whose registry entry leaves that place empty" in line
    for r in empty:
        assert re.match(r"Terminated\. The entry (gives no reason|says:|says that )", r["outcome"]["description"]), r["id"]


def test_a_run_of_single_characters_is_no_shared_word():
    # "5% minoxidil" offered "human albumin 5%": two characters, each on its own (24 Dec 2026)
    assert not [n for n in build.SEARCH.read("5% minoxidil")["near"] if "minoxidil" not in build.SEARCH.NAMES[n]["name"].casefold()]


def test_a_drugs_code_is_not_listed_as_a_condition():
    # "AZD0530" (NCT02167256), "AGB101" (NCT03486938): the code stood before the tested name in the record's keywords
    r = _made("NCT02167256", "Saracatinib 100 or 125 mg daily slows the fall in brain glucose use more than placebo in Alzheimer's disease.", "saracatinib")
    r["tags"] = ["Alzheimer's disease", "AZD0530", "saracatinib"]
    assert build.written_parts(r)["conditions"] == ["Alzheimer's disease"]


def test_an_ordinary_word_inside_a_treatments_name_is_no_name():
    # "aspirin colorectal cancer prevention" read "prevention" through "Aggression Prevention Training" (NCT02380703)
    assert {"prevention", "training", "care"} <= build.SEARCH.READER_GENERIC


def test_a_model_with_no_second_number_is_still_named_in_words():
    # a few of the finished trials were written by Claude Opus 5 (24 Dec 2026)
    import render
    assert render.model_name("claude-opus-5") == "Claude Opus 5" and render.model_name("claude-opus-5-6") == "Claude Opus 5.6"


def test_a_lone_p_value_says_it_is_one_of_several_and_registry_text_shows_no_backslashes():
    """24 Dec 2026: "p value 0.5836" on DF000000057037, whose result gives five; "\\[AD\\]" in the registry's own words"""
    import render
    o = {"description": "50 mg 5.71, p=0.5335; 100 mg 5.65, p=0.5836.", "p_value": 0.5836}
    assert render.one_of_several(o) and not render.one_of_several({**o, "effect": {}} | {"effect": {"value": 1}})
    assert not render.one_of_several({"description": "no difference, p=0.11", "p_value": 0.11})
    assert render.plain_marks("Disease \\[AD\\] and 5\\*3") == "Disease [AD] and 5*3"


def test_nothing_says_the_library_holds_only_stopped_trials():
    """24 Dec 2026 (L-fin-8 again): the guide, the search's rules, /ai and what the connector tells an AI did"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for f in ("guide.py", "aipage.py", "api/mcp.py"):
        t = (root / f).read_text(encoding="utf-8")
        assert "that were stopped or ended early" not in t and "(stopped trials, and dead ends" not in t and \
            "trials that were stopped early, and is built" not in t, f


PAPERS = [r for r in (json.loads(p.read_text()) for p in sorted((STORE / "records").rglob("*.json"))) if r["source"]["name"] == "PubMed Central"] \
    if (STORE / "records").is_dir() else []


@pytest.mark.skipif(not PAPERS, reason="the pinned store has no record written from a paper")
def test_a_record_written_from_a_paper_says_who_wrote_it_and_that_only_a_sample_was_read_again(site):
    # 1 Jan 2027: the paper's page said "in the source's words" over the model's own, "the trial" of a cohort study, and would have
    # said that a separate reviewer read each
    for r in PAPERS:
        t = (site / "r" / f"{r['id']}.txt").read_text(encoding="utf-8")
        h = (site / "r" / f"{r['id']}.html").read_text(encoding="utf-8")
        assert re.search(r"^Written by: (an AI model|AI models), Claude Opus", t, re.M) and "How it was written" in h, r["id"]
        assert "Limits of this result, in the words of the AI model that wrote the record" in t
        assert "A sample of the records written from papers was also read" in t
        for wrong in ("in the source's words: ", "the trial ran to a result", "and a separate AI reviewer. No person"):
            assert wrong not in t, (r["id"], wrong)


@pytest.mark.skipif(not PAPERS, reason="the pinned store has no record written from a paper")
def test_every_paper_is_found_by_the_disease_and_by_each_of_its_tags():
    S = build.SEARCH
    for r in PAPERS[::9]:
        for tag in r["tags"]:
            if re.search(r"(?i)\b(no|not|without)\b", tag):        # a word that turns the meaning round is never read past
                continue
            got = S.reader_answer(tag)
            assert r["id"] in {a["id"] for a in got["attempts"]} or S._norm(" ".join(got["read"])) != S._norm(tag), (r["id"], tag)      # "early" is not read
