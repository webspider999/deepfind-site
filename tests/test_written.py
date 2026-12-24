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
WRITTEN = [r for r in (json.loads(p.read_text()) for p in sorted((STORE / "records").rglob("*.json"))) if r.get("extraction")] \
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
    assert all(p["tested"] and any("lzheimer" in c for c in p["conditions"]) for p in parts.values())


@needs
def test_the_count_of_rule_checked_yes_records_leaves_out_the_written_ones():
    # "DeepFind's fixed rules also had to agree" is true of the mapper's records, not of a written one
    recs = [r for _, r in build.load_records(STORE)]
    line = build.judge_line(recs)
    old = [r for r in recs if r.get("stop_reasons_by") and not r.get("extraction") and r["counts_against_claim"] == "yes"]
    assert f"for a `yes` ({len(old):,})" in line and f"In {len(WRITTEN):,} of them that is the AI model that wrote the record" in line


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
