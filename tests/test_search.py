"""The search and the library's lists (Day 11, 6 Dec 2026), as api/lookup.py answers them: the controls of an answer
(search within, the two lists to choose from, the order, the pages), the data for programs, and what a hostile or odd
question gets. Which records a question finds, the headlines, the known-problem marks and an ID typed into the search are
held to the store by check_site.check_search on every build; this file holds the rest. Examples are read from the store,
never named (L-page-19).
"""
from __future__ import annotations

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
    # each order link keeps the question and names its order
    for o in ("high", "low"):
        assert re.search(r'<a href="/search\?q=' + re.escape(quote(q).replace("%20", "+")) + r'&amp;order=' + o + '">', page)
    status, _, low = get("/search?q=" + quote(q) + "&order=low")
    assert "<b aria-current=\"true\">lowest confidence first</b>" in low and sorted(ids_on(low)) == sorted(ids_on(page))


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
    assert set(data) == {"q", "answer", "headline", "count", "counts_against_claim", "not_or_unclear", "words_matched", "ids",
                         "records", "note"}
    for x in data["records"]:
        assert set(x) == {"id", "url", "version", "summary", "failure_type", "confidence_tier", "counts_against_claim",
                          "known_problem"} and x["url"] == f"https://deepfind.com/r/{x['id']}"
    for word in ("answer", "headline", "count", "words_matched", "ids", "records"):
        assert f"`{word}`" in build.SEARCH_JSON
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
