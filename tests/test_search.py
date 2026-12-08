"""The search and the library's lists (Day 11, 6 Dec 2026), as api/lookup.py answers them: the controls of an answer
(search within, the two lists to choose from, the order, the pages), the data for programs, and what a hostile or odd
question gets. Which records a question finds, the headlines, the known-problem marks and an ID typed into the search are
held to the store by check_site.check_search on every build; this file holds the rest. Examples are read from the store,
never named (L-page-19).
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "api"), str(ROOT)]
import lookup  # noqa: E402
import build  # noqa: E402
import sitenav  # noqa: E402


def get(path):
    status, headers, body = lookup.answer(path)
    return status, headers, body.decode("utf-8")


def ids_on(page):
    return re.findall(r'<li><a class="s" href="/r/(DF\d{12})">', page)


def biggest():
    """The example the records answer with the most attempts, so the controls have something to narrow."""
    return max(build.SEARCH_EXAMPLES[:3], key=lambda q: json.loads(get("/search.json?q=" + quote(q))[2])["count"])


def test_the_search_page_before_a_question_has_its_own_box_and_no_box_in_its_bar():
    status, _, page = get("/search")
    assert status == 200 and page.count('<form class="ask" action="/search"') == 1
    bar = page.split('<header class="site">', 1)[1].split("</header>", 1)[0]
    assert "<form" not in bar and '<a class="back" href="/">Back to DeepFind</a>' in bar
    for q in build.SEARCH_EXAMPLES:
        assert f'href="{build.search_url(q).replace("&", "&amp;")}"' in page


def test_an_answer_lists_both_lists_and_its_controls_keep_the_question():
    q = biggest()
    status, _, page = get("/search?q=" + quote(q))
    data = json.loads(get("/search.json?q=" + quote(q))[2])
    assert status == 200 and ids_on(page) == data["ids"][:50]
    assert f'<input type="hidden" name="q" value="{q}">' in page and '<input type="hidden" name="pick" value="1">' in page
    # confidence orders nothing when every attempt found has one tier, so no link offers it (A-98-22)
    tiers = {x["confidence_tier"] for x in data["records"]}
    assert ("&amp;order=high" in page) == (len(tiers) > 1) and ("&amp;order=low" in page) == (len(tiers) > 1)
    status, _, low = get("/search?q=" + quote(q) + "&order=low")
    assert sorted(ids_on(low)) == sorted(ids_on(page))


def test_two_tiers_offer_both_orders_and_each_link_keeps_the_question(monkeypatch):
    rows = lookup.INDEX[:2]
    monkeypatch.setitem(lookup.TIERS, "zz-other", ("Other", 1))
    hits = [(2, rows[0]), (2, dict(rows[1], r="zz-other"))]
    st = dict(lookup._state({}, ("match", "high", "low"), sorted({r["k"] for r in rows})), q="some words")
    out = lookup.answer_list(hits, st, "/search", ("attempt", "attempts"), ("match", "high", "low"))
    for o in ("high", "low"):
        assert '<a href="/search?q=some+words&amp;order=' + o + '">' in out
    st = dict(st, order="low")
    out = lookup.answer_list(hits, st, "/search", ("attempt", "attempts"), ("match", "high", "low"))
    assert '<b aria-current="true">lowest confidence first</b>' in out
    assert out.index(rows[1]["i"]) < out.index(rows[0]["i"])


def test_search_within_narrows_and_says_so_and_choosing_nothing_shows_nothing():
    q = biggest()
    rows = json.loads(get("/search.json?q=" + quote(q))[2])["records"]
    word = rows[0]["id"]                                     # an ID is in its own row's text: narrows to one record
    _, _, page = get("/search?q=" + quote(q) + "&in=" + word)
    assert ids_on(page) == [word] and f"Showing 1 of {len(rows)}." in page and f"Show all {len(rows)}" in page
    _, _, page = get("/search?q=" + quote(q) + "&in=zzzqqqnothing")
    assert ids_on(page) == [] and "None of these mention “zzzqqqnothing”." in page
    _, _, page = get("/search?q=" + quote(q) + "&pick=1")    # every box unticked
    assert ids_on(page) == [] and "None of them is chosen to show." in page
    kind = rows[0]["failure_type"]
    _, _, page = get("/search?q=" + quote(q) + f"&pick=1&kind={kind}&other=no&other=unclear")
    assert len(ids_on(page)) == min(50, len(rows)) and "<details>" in page   # all chosen: nothing narrowed, the list shut


def test_a_list_runs_over_pages_of_50_and_says_where_it_continues():
    path = next(p for p, v in lookup.LISTS.items() if sum(1 for r in lookup.INDEX if r[{"fields": "f", "kinds": "k",
                "confidence": "r", "sources": "o"}[v[0]]] == v[1]) > 50)
    status, _, first = get(path)
    n = int(re.search(r'<p class="split">([\d,]+) records?\.</p>', first).group(1).replace(",", ""))
    assert status == 200 and len(ids_on(first)) == 50 and 'rel="next"' in first and 'rel="prev"' not in first
    status, _, second = get(path + "?page=2")
    assert len(ids_on(second)) == min(50, n - 50) and "(continued)" in second and 'rel="prev"' in second
    assert set(ids_on(first)).isdisjoint(ids_on(second))
    last = -(-n // 50)
    _, _, beyond = get(path + "?page=999")                  # past the end: the last page
    assert ids_on(beyond) == ids_on(get(path + f"?page={last}")[2])
    assert 'name="robots" content="noindex, follow"' in second or 'content="noindex, nofollow"' in second
    assert get("/library/nothing/here")[0] == 404


def test_the_data_for_programs_has_every_field_the_api_page_names():
    data = json.loads(get("/search.json?q=" + quote(build.SEARCH_EXAMPLES[3]))[2])
    assert data["answer"] == "found" and data["note"] == build.NOT_A_VERDICT
    fields = {"q", "answer", "headline", "count", "count_against_own_claim", "count_not_or_unclear", "searched",
              "set_aside", "not_on_record", "did_you_mean", "each_word", "other_names", "not_read", "words_past_cut", "ids",
              "records", "note"}
    assert set(data) == fields
    record_fields = {"id", "url", "version", "summary", "matched_in", "where", "failure_type", "confidence_tier",
                     "counts_against_claim", "known_problem", "answer_may_be_unclear"}
    for x in data["records"]:
        assert set(x) == record_fields and x["url"] == f"https://deepfind.com/r/{x['id']}"
    for word in fields | record_fields | {"yes", "found", "some_words", "none", "no_words", "no_question",
                                          "tested", "tested_in_condition", "condition", "as"}:
        assert f"`{word}`" in build.SEARCH_JSON, word
    yes = json.loads(get("/search.json?q=" + quote(build.SEARCH_EXAMPLES[1]))[2])
    assert yes["answer"] == "yes" and "note" not in yes
    status, headers, body = get("/search.json")
    assert status == 400 and json.loads(body)["answer"] == "no_question"
    assert headers["X-Robots-Tag"] == "noindex" and headers["Access-Control-Allow-Origin"] == "*"


@pytest.mark.parametrize("q", ["<script>alert(1)</script>", '"><img src=x onerror=alert(1)>', "x" * 5000,
                               "breast cancer&order=../../etc", "‮\u0000tab\tnull", "%00%0d%0a"])
def test_a_hostile_question_is_text_and_nothing_else(q):
    for path in ("/search?q=", "/library/kinds/stopped-early?in="):
        status, _, page = get(path + quote(q, safe=""))
        assert status == 200 and "<script>" not in page and "<img" not in page and "onerror=alert" not in page.replace(
            "onerror=alert(1)&gt;", "")
    status, _, page = get("/search?q=breast&order=nonsense&page=-4&pick=1&kind=nonsense&other=maybe")
    assert status == 200


def test_the_bar_of_every_function_page_is_the_design_one():
    for path, back, box in (("/search", sitenav.HOME_BACK, False), ("/search?q=breast", sitenav.SEARCH_BACK, False),
                            (next(iter(lookup.LISTS)), sitenav.RECORD_BACK, True), ("/lookup", sitenav.HOME_BACK, True)):
        page = get(path)[2]
        bar = page.split('<header class="site">', 1)[1].split("</header>", 1)[0]
        assert f'<a class="back" href="{back[0]}">{back[1]}</a>' in bar and (sitenav.BOX in bar) == box, path


def test_a_question_that_names_nothing_gets_its_own_answer():
    q = "phase 3 clinical trial"                              # every word describes or asks (A-98-2)
    data = json.loads(get("/search.json?q=" + quote(q))[2])
    assert data["answer"] == "no_words" and data["ids"] == [] and data["searched"] == []
    assert data["set_aside"] == ["phase", "3", "clinical", "trial"] and data["note"] == build.NO_WORDS_NOTE
    _, _, page = get("/search?q=" + quote(q))
    assert "Your question names nothing to search for." in page and "Set aside: phase, 3, clinical, trial." in page


def test_an_answer_says_what_it_searched_for_and_what_it_set_aside():
    name = build.SEARCH_EXAMPLES[1]
    data = json.loads(get("/search.json?q=" + quote(f"is {name} safe"))[2])
    assert data["answer"] == "found" and data["searched"] == [name] and data["set_aside"] == ["is", "safe"]
    assert data["ids"] == json.loads(get("/search.json?q=" + quote(name))[2])["ids"]
    _, _, page = get("/search?q=" + quote(f"is {name} safe"))
    assert f"Searched for: {name}." in page and "Set aside: is, safe." in page


def test_a_mistyped_id_gets_the_lookups_answer_not_a_search():
    first = lookup.INDEX[0]["i"]
    for typed in (first[:-1], first + "7", first[:6] + " " + first[6:-1]):
        status, headers, body = get("/search.json?q=" + quote(typed))
        assert status == 200 and json.loads(body)["reason"] == "not_an_id" and headers["X-Robots-Tag"] == "noindex", typed
        status, _, page = get("/search?q=" + quote(typed))
        assert status == 200 and 'data-reason="not_an_id"' in page and "reads as a DeepFind ID" in page, typed


def test_a_question_is_cut_to_its_limit_and_any_page_past_the_end_is_the_last():
    _, _, page = get("/search?q=" + "x" * 5000)
    assert "x" * lookup.Q_LIMIT in page and "x" * (lookup.Q_LIMIT + 1) not in page
    data = json.loads(get("/search.json?q=" + quote("breast\u0007\u0000can\u00adcer"))[2])
    assert data["q"] == "breastcancer"                     # removed, never read as a space (A-99-12)
    q = biggest()
    _, _, last = get("/search?q=" + quote(q) + "&page=99999999999")
    assert ids_on(last) == ids_on(get("/search?q=" + quote(q) + "&page=" + str(-(-json.loads(
        get("/search.json?q=" + quote(q))[2])["count"] // 50)))[2]) != []


def word_in_no_record():
    """a made-up word no record holds"""
    w = "zqxvbnmt"
    assert w not in lookup.VOCAB
    return w


def test_a_question_no_record_holds_whole_says_so_and_what_each_word_finds():
    name = build.SEARCH_EXAMPLES[1]
    odd = word_in_no_record()
    data = json.loads(get("/search.json?q=" + quote(f"{name} {odd}"))[2])
    alone = json.loads(get("/search.json?q=" + quote(name))[2])
    assert data["answer"] == "some_words" and data["headline"] == "The search found no attempt for all of this."
    assert data["not_on_record"] == [odd] and data["ids"] == [] and data["note"] == build.SOME_WORDS_NOTE
    assert {"words": name, "count": alone["count"], "searched": True} in data["each_word"]
    assert {"words": odd, "count": 0, "searched": True} in data["each_word"]
    _, _, page = get("/search?q=" + quote(f"{name} {odd}"))
    assert html.escape(f"The search finds no attempt for: {odd}.", quote=True) in page
    assert "Yes." not in page.split("<h1>", 1)[1].split("</h1>", 1)[0]
    # a word that says who took part is never left out to list the rest, nor found in a title (round 5, round 7)
    data = json.loads(get("/search.json?q=" + quote(f"{name} in women"))[2])
    assert data["answer"] == "some_words" and data["ids"] == [] and "women" in data["not_on_record"]
    data = json.loads(get("/search.json?q=" + quote(odd))[2])
    assert data["answer"] == "none" and data["ids"] == [] and data["note"] == build.NO_RECORD_NOTE


def test_two_names_no_record_holds_together_each_say_what_they_find():
    first = lookup.INDEX[0]
    other = next(r for r in lookup.INDEX if not ({w for t in r["_T"] for w in t} & {w for t in first["_T"] for w in t})
                 and all(r["_C"][0].isdisjoint(c) for c in first["_C"]))
    q = f"{first['T'][-1]} {other['C'][0]}"
    data = json.loads(get("/search.json?q=" + quote(q))[2])
    if data["answer"] == "some_words" and not data["ids"]:
        assert data["each_word"] and all(x["count"] >= 0 for x in data["each_word"])
        _, _, page = get("/search?q=" + quote(q))
        assert "Each on its own:" in page


def test_a_misspelt_name_is_offered_the_closest_word_on_record():
    word = max((w for w in lookup.SUGGEST if len(w) > 8), key=lambda w: (lookup.DF.get(lookup.SUGGEST[w], 0), w))
    typo = word[:4] + word[5:]                               # one letter dropped
    data = json.loads(get("/search.json?q=" + quote(typo))[2])
    assert data["answer"] == "none" and {"word": typo, "on_record": word} in data["did_you_mean"]


def test_an_id_with_other_words_offers_both_and_drops_neither():
    first = lookup.INDEX[0]
    q = f"{first['i']} {first['T'][0]}"
    status, _, page = get("/search?q=" + quote(q))
    assert status == 200 and 'data-reason="id_and_words"' in page and f'href="/r/{first["i"]}"' in page
    status, headers, body = get("/search.json?q=" + quote(q))
    data = json.loads(body)
    assert status == 200 and data["answer"] == "id_and_words" and data["record"].endswith(f"/r/{first['i']}")
    assert headers["X-Robots-Tag"] == "noindex" and "/search.json?q=" in data["search"]
    assert get("/search?q=" + quote(first["i"]))[0] in (301, 302, 307, 308)


def test_the_search_redefines_no_name_the_lookup_uses():
    """The search lives in the lookup's module: a name it defines again replaces the lookup's own (fix round 2: the
    search's ROMAN replaced the lookup's, and "version II" was no longer read)."""
    import ast
    src = (ROOT / "api" / "lookup.py").read_text(encoding="utf-8")
    start = src.index("# ---------------------------------------------------------------- the search and the library's lists")
    line = src[:start].count("\n") + 1
    before, after = set(), {}
    for node in ast.parse(src).body:
        names = [node.name] if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else [
            n.id for t in getattr(node, "targets", []) for n in ast.walk(t) if isinstance(n, ast.Name)]
        for n in names:
            (before.add(n) if node.lineno < line else after.setdefault(n, node.lineno))
    assert not before & set(after), sorted(before & set(after))


def test_a_record_naming_the_words_only_outside_what_it_tested_and_studied_is_never_listed():
    """round 7 (A-104, the ship gate): only attempts matched by what they tested and the conditions they studied are
    listed; Steri-Drape is only what 20177 was compared with, so the answer is that no attempt names it, saying which
    fields it read; "Yes" counts only attempts that tested the name"""
    drape = json.loads(get("/search.json?q=" + quote("Steri-Drape"))[2])
    assert drape["answer"] == "none" and drape["ids"] == [] and drape["note"] == build.NO_RECORD_NOTE
    assert "what each attempt tested and the conditions it studied" in build.NO_RECORD_NOTE
    surgery = json.loads(get("/search.json?q=" + quote("Has surgery been tried?"))[2])
    assert surgery["answer"] == "found" and "patients' condition" in surgery["headline"]
    assert all(x["matched_in"] in ("tested", "tested_in_condition", "condition") for x in surgery["records"])
    assert all(p["in"] in ("tested", "condition") for x in surgery["records"] for p in x["where"])


def test_the_cut_never_ends_inside_a_word_and_says_how_many_it_left():
    q = "is it " * 49 + "specifically sunitinib"
    data = json.loads(get("/search.json?q=" + quote(q))[2])
    assert data["words_past_cut"] == 2 and "specif" not in " ".join(data["searched"] + data["set_aside"])


def test_a_question_about_prior_treatment_lists_nothing_and_says_so():
    """A-105-5: "previously treated with carboplatin and paclitaxel" listed 3 paclitaxel trials (02814, 06791, 15715); a
    question naming what the patients had before is not searched around, in any phrasing (made-up shape, real records)"""
    for q in ("previously treated with carboplatin and paclitaxel", "HCC after sorafenib", "patients who failed imatinib",
              "sorafenib-experienced HCC", "refractory to lenalidomide and bortezomib"):
        data = json.loads(get("/search.json?q=" + quote(q))[2])
        assert data["answer"] == "not_searched" and data["ids"] == [], q
        assert data["headline"] == "The search does not read part of this question, so it lists no attempt.", q
    assert json.loads(get("/search.json?q=" + quote("noscapine Refractory Multiple Myeloma"))[2])["ids"] == ["DF000000008537"]   # tested noscapine (A-101-1)


def test_a_word_the_search_does_not_read_stops_the_listing_unless_the_attempt_holds_it():
    """A-106-F1: "HCC following sorafenib" listed 08246 and 10671, which tested sorafenib, with "following" set aside; a
    set-aside word outside the reviewed list stops the listing, unless the attempts hold it in what they tested or the
    condition they studied ("Ascites Due to Cirrhosis of the Liver", 03008)"""
    for q in ("HCC following sorafenib", "newly diagnosed glioma", "HCC who stopped sorafenib", "HCC beyond sorafenib"):
        data = json.loads(get("/search.json?q=" + quote(q))[2])
        assert data["answer"] == "not_searched" and data["ids"] == [] and any(
            x.startswith("Not read:") for x in data["not_read"]), q
    assert "DF000000003008" in json.loads(get("/search.json?q=" + quote("Ascites Due to Cirrhosis of the Liver"))[2])["ids"]
    for q in ("Why was the TAK-875 trial stopped?", "bevacizumab trials stopped early", "colchicine 0.5mg", "TAK-875 vs placebo"):
        assert json.loads(get("/search.json?q=" + quote(q))[2])["ids"], q
