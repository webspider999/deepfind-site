"""The release of 8 Dec 2026: the front door at /, /guide, /ai, /api's layout and /library. Each check of check_site.py
that guards them is shown to fail on the damage it exists for (a test per guard, with the real case it came from)."""
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402
import check_site  # noqa: E402
import guide  # noqa: E402

STORE = ROOT / "_records"



def unclear_ones(verb: str) -> list:
    """listed records still at their first answer whose page says it "is" or "may be" unclear: read from the store, for a record
    named here leaves the list with its next version (1 Jan 2027: four did, L-page-19)"""
    known = build.known_by_record(ROOT / "_records")
    return sorted(i for i, k in known.items() if any(x.get("answer_if_confirmed") for x in k) and build.render.answer_verb(k) == verb)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    if not (STORE / "records").is_dir():
        pytest.skip("run build.sh first: it fetches the store")
    out = tmp_path_factory.mktemp("rel") / "public"
    build.build(STORE, out)
    return out


def damaged(site, tmp_path, rel, fn):
    out = tmp_path / "public"
    shutil.copytree(site, out)
    f = out / rel
    if isinstance(fn, bytes):
        f.write_bytes(fn)
    else:
        f.write_text(fn(f.read_text(encoding="utf-8")), encoding="utf-8")
    return out


def test_the_release_pages_pass(site):
    smod = check_site.load_search()
    assert check_site.check_taken(site, smod) == []
    assert check_site.check_frontdoor(site) == []


def test_a_guide_sentence_no_other_page_says_fails(site, tmp_path):
    # D3: the guide may say only what the site says; the prototype's guide said "Yes. We found N attempts" of a search
    # that no longer answers Yes
    out = damaged(site, tmp_path, "guide.html", lambda t: t.replace(
        "<p>Read the whole record, not only its first line.</p>",
        "<p>Read the whole record, not only its first line.</p><p>The search answers Yes when an attempt is on record.</p>", 1))
    errs = check_site.check_taken(out, check_site.load_search())
    assert any("The search answers Yes" in e for e in errs)


def test_a_guide_sentence_that_drifts_from_its_page_fails(site, tmp_path):
    out = damaged(site, tmp_path, "guide.html", lambda t: t.replace("not only its first line", "not only its first lines", 1))
    assert any("first lines" in e for e in check_site.check_taken(out, check_site.load_search()))


def test_kelps_part_is_the_approved_one(site, tmp_path):
    out = damaged(site, tmp_path, "guide.html", lambda t: t.replace("He does not search on his own", "He searches on his own", 1))
    assert any("Kelp part" in e for e in check_site.check_taken(out, check_site.load_search()))


def test_ai_page_takes_its_sentences(site, tmp_path):
    out = damaged(site, tmp_path, "ai.html", lambda t: t.replace(
        "Cite an ID exactly as it is; never shorten, renumber or invent one.", "Cite an ID as you like.", 1))
    assert any("Cite an ID as you like" in e for e in check_site.check_taken(out, check_site.load_search()))


def test_ai_page_has_no_blanks_and_names_the_server_only_as_it_is_served(site):
    # 8 Dec (D6): no server, so nothing about one. Day 19 (19 Dec 2026): the server exists (api/mcp.py at /mcp), so the
    # page names it, in aipage.MCP's sentences, and only with the address vercel.json serves
    t = (site / "ai.html").read_text(encoding="utf-8")
    for w in ("class=\"blank\"", "ADDRESS", "tool name", "Designed ahead", "privacy policy"):
        assert w not in t
    assert "https://deepfind.com/mcp" in t and "deepfind_search" in t and "deepfind_get_record" in t
    v = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert {"source": "/mcp", "destination": "/api/mcp"} in v["rewrites"] and "api/mcp.py" in v["functions"]


def test_the_front_door_keeps_the_plain_home_page(site, tmp_path):
    # design rule 4: the main AI crawlers run no script (the plain pages' README); / must be whole without it
    out = damaged(site, tmp_path, "index.html", lambda t: t.replace('<div class="plainhome">', '<div class="plainhome" hidden>', 1)
                  .replace("<main>", "<main hidden>", 1).replace(build.HOME_LEDE, "", 1))
    assert any("home page" in e for e in check_site.check_frontdoor(out))


def test_kelps_answers_are_the_guides(site, tmp_path):
    out = damaged(site, tmp_path, "index.html", lambda t: t.replace(
        "It never answers Yes or No.", "It answers Yes when something was tried.", 1))
    assert any("which the guide does not say" in e for e in check_site.check_frontdoor(out))


@pytest.mark.parametrize("bad", ["fetch('records.json')", "This prototype holds only drafts", "DF900002388193",
                                 "Yes. We found 3 attempts.", "https://claude.ai/artifact/x", "p/r/DF000000000389.html", "#cosign"])
def test_nothing_of_the_prototype_ships(site, tmp_path, bad):
    out = damaged(site, tmp_path, "index.html", lambda t: t.replace("</body>", f"<!-- {bad} --></body>", 1))
    assert check_site.check_frontdoor(out)


def test_kelps_frames_are_the_prototypes_bytes(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPFIND_LIGHT", "0")             # one full build, frames and all
    out = tmp_path / "public"
    build.build(STORE, out)
    assert check_site.check_frontdoor(out) == []
    (out / "s" / "float-a100.avif").write_bytes(b"not a frame")
    assert any("s/float-a100.avif" in e for e in check_site.check_frontdoor(out))


def test_the_front_door_is_made_from_v170():
    fd = ROOT / "static" / "frontdoor"
    assert hashlib.sha256((fd / "v170.html").read_bytes()).hexdigest() == \
        "c4ebf4412368be002ccd830c7f0f76585199e95b7d1bfd22439f723c2678831d"
    js = (fd / "front.js").read_text(encoding="utf-8")
    for p in ('["@@GUIDE@@"]', '["@@KELP@@"]', '["@@CHIPS@@"]'):
        assert js.count(p) == 1
    for gone in ("records.json", "Yes. We found", "DF9", "This prototype", "claude.ai", "Add a failed attempt"):
        assert gone not in js, gone
    assert "fetch('/search.json?q='" in js and "openStatic('/r/'" in js


def test_the_front_doors_script_and_styles_are_approved_by_hash():
    t = (ROOT / "site-text.txt").read_text(encoding="utf-8")
    fd = ROOT / "static" / "frontdoor"
    for f in ("front.css", "front.js"):
        h = hashlib.sha256((fd / f).read_text(encoding="utf-8").encode("utf-8")).hexdigest().upper()
        assert f"<{f} SHA-256 {h}>" in t, f"{f} changed: approve it with check_site.py --approve-text"


def test_library_goes_to_the_library():
    v = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert [r for r in v["redirects"] if not r.get("has")] == [check_site.LIBRARY_REDIRECT]


def test_an_unapproved_redirect_fails(tmp_path, monkeypatch, site):
    raw = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    raw["redirects"].insert(0, {"source": "/guide", "destination": "/r", "permanent": True})
    fake = tmp_path / "repo"
    fake.mkdir()
    (fake / "vercel.json").write_text(json.dumps(raw), encoding="utf-8")
    monkeypatch.setattr(check_site, "HERE", fake)
    assert any("not the one approved" in e for e in check_site.check_redirects(site))


def test_api_lists_every_reason_as_a_row(site):
    t = (site / "api.html").read_text(encoding="utf-8")
    shown = set(re.findall(r'<th scope="row"><code>([a-z_]+)</code></th>', t))
    assert shown == check_site.lookup_reasons()
    assert '<nav class="parts"' in t and 'id="reasons"' in t and "<th scope=\"col\">Meaning</th>" in t


def test_the_menu_lists_the_guide_and_ai(site):
    for page in ("guide.html", "ai.html", "r/index.html", "api.html"):
        t = (site / page).read_text(encoding="utf-8")
        assert '<a href="/guide"' in t and '<a href="/ai"' in t


def test_the_site_line_carries_the_mark(site):
    for page in ("guide.html", "r/index.html", "r/DF000000000389.html"):
        t = (site / page).read_text(encoding="utf-8")
        assert "DeepFind™ is the library of failed attempts." in t
    assert "AI search engine" not in "".join(f.read_text(encoding="utf-8") for f in site.glob("*.html"))


def test_guide_parts_quote_the_search_rules_word_for_word(site):
    t = (site / "guide.html").read_text(encoding="utf-8")
    smod = check_site.load_search()
    for _, s in smod.rules():
        assert guide.html.escape(s) in t


@pytest.mark.parametrize("q", ["XL999", "XL999 renal cell carcinoma", "flexor tendon injury", "breast cancer"])
def test_no_answer_heads_its_rows_with_the_claim(q):
    # A113-1: DF000000001747 and DF000000014842 were listed under "Counts against the claim" while their pages say the
    # answer is unclear, not yes; an answer lists its attempts with no heading about the claim, on /search and the sheet
    d = build.SEARCH.answer_data(q)
    assert d["listed"]
    page = build.SEARCH.body(d)
    assert "against the claim" not in page.lower()
    assert page.count('<ul class="hits">') == 1



def test_the_sheets_show_lists_a_record_a_known_problem_may_change_with_the_unclear_ones():
    # A113-1 (DF000000001747, DF000000014842 under "Counts against the claim" while their pages say unclear), and the
    # design's two Show lists ported back (Web, 10 Dec 2026: "there should be a show sort and search"): the split is the
    # record's own answer, except that a record a known problem may change is with the unclear ones and says why
    import json as _json
    store = ROOT / "_records"
    recs = [r for _, r in build.load_records(store)]
    build.render.KNOWN = build.known_by_record(store)
    facts = build.front_facts(recs)["recs"]
    kp = _json.loads((store / "known-problems.json").read_text(encoding="utf-8"))
    may = {i for c in kp["classes"].values() if c.get("answer_if_confirmed") for i in c["ids"]}
    assert may
    for i in may:
        assert facts[i][4] == "unclear" and facts[i][5] == "review", i
    for r in recs:
        if r.get("status") == "withdrawn":   # never shown on the sheet (fourth issue: DF000000043263)
            assert r["id"] not in facts, r["id"]
        elif r["id"] not in may:
            assert facts[r["id"]][4] == r["counts_against_claim"], r["id"]
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    assert "Reviews since it was issued found that whether it counts against the claim is or may be unclear" in js


def test_the_search_data_carries_no_copy_of_the_claim_field():
    # A114-1: /search.json gave "counts_against_claim": "yes" for DF000000001747, whose page says the answer is unclear
    d = build.SEARCH.answer_data("XL999")
    assert any(a["id"] == "DF000000001747" for a in d["attempts"])
    assert all("counts_against_claim" not in a for a in d["attempts"])


def test_the_holdings_say_what_the_record_pages_say(site):
    # A114-2: "Every record so far counts against its claim; none that does not, or cannot say, has been issued yet",
    # while two records' pages say their answer is unclear; and the outside-evidence reason given for every class
    t = (site / "llms.txt").read_text(encoding="utf-8")
    assert "Every record so far counts against its claim" not in t
    # 24 Dec 2026, the fifth issue: the first records that say unclear, so the counts are said instead, from the records
    import collections as _c
    got = _c.Counter(json.loads(p.read_text())["counts_against_claim"] for p in (STORE / "records").rglob("*.json"))
    if got["unclear"]:
        assert "Every record so far was issued counting against its claim" not in t
        assert f"{got['yes']:,} count against the claim they tested" in t and f"{got['unclear']:,} say unclear" in t
    else:
        assert "Every record so far was issued counting against its claim" in t
    # the counts come from the store (11 Dec 2026: 10 of them, 5 and 5); check_site holds them to known-problems.json
    import re as _re
    assert _re.search(r"for \d+ of them the answer is or may be `unclear`, not the `yes` they carry, for the reason their "
                      r"class gives: it is for \d+ and may be for \d+", t)
    assert "their stop may rest on such evidence" not in t
    for i in unclear_ones("is"):
        assert 'count against the claim?&quot; is &quot;Unclear&quot;' in (site / "r" / f"{i}.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("q", ["ＤＦ０００００００００３８９",
                               "DF000000­000389", "DF000000​000389", "DF000000⁣000389",
                               "has DF  000000000389 been tried", "NCT٠٠٠٢٣٨٨١"])
def test_an_id_the_lookup_would_not_read_alike_is_not_sent_and_the_answer_says_so(q):
    # A115-1 cut back after A-116 (D14): only the digits 0 to 9, as typed, with at most one space or dash before each,
    # go to the lookup; anything else is said as not read, never sent to be called "not a DeepFind ID"
    status, _, body = build.SEARCH.respond("/search.json?q=" + __import__("urllib.parse").parse.quote(q))
    assert status == 200
    d = json.loads(body)
    assert not d["listed"] and d["not_read"] and "says nothing about whether it was tried" in d["why_none"]


def test_the_ids_rule_says_what_is_sent():
    rule = dict(build.SEARCH.rules())["ids"]
    assert "the digits 0 to 9" in rule and "at most one space or dash" in rule and "is not sent" in rule


def test_the_front_door_sends_every_id_through_the_lookup():
    # A115-2, A115-3: an answer as data or text is opened as it is, an empty answer never shown, #/r/ through the search
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    assert "if (!ans) throw" in js and "location.href = a.away" in js
    hash_route = js[js.index("function startHash()"):]
    hash_route = hash_route[:hash_route.index("\n  }")]
    assert "fetchFor(" in hash_route and "openStatic(" not in hash_route


# After the live reads (A-117, A-118; release decision D18)

@pytest.mark.parametrize("q", ["What were DF000000000389's results?", "DF000000000389’s stop reason", "NCT00023881's results",
                               "'DF000000000389's'", "DF000000000389's."])
def test_a_possessive_after_an_id_is_the_sentences(q):
    # A118-1 (L-release-26): the search sends the question to the lookup as typed, which answered 400 "letters run on to
    # an ID (s)", while /api and llms.txt say an ID is read in a sentence
    from urllib.parse import quote
    st, hd, _ = build.SEARCH.respond("/search?q=" + quote(q))
    assert st == 302 and hd["Location"].startswith("/lookup?id=")
    sys.path.insert(0, str(ROOT / "api"))
    import lookup
    assert lookup.answer("/lookup?id=" + quote(q))[:2][1].get("Location") == "/r/DF000000000389"


@pytest.mark.parametrize("q", ["DF000000000389A", "DF000000000389x.json", "DF000000000389'x", "DF000000000389'S1",
                               "DF000000000389'sx", "DF000000000389's/v1"])
def test_letters_run_on_to_an_id_are_still_not_read(q):
    # the A-92 guard stands: only 's or ’s and a word's end is the sentence's
    from urllib.parse import quote
    sys.path.insert(0, str(ROOT / "api"))
    import lookup
    assert lookup.answer("/lookup?id=" + quote(q))[0] == 400


def test_kelp_says_his_miss_is_his_not_the_guides():
    # A117-1 (L-release-27): "DeepFind's guide does not answer that" to "if nothing is listed, was it never tried?", which
    # the guide answers; the pointer to the search box after it was dead code (search() returned [])
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    assert "guide does not answer that" not in js and "function search()" not in js
    assert js.count("I could not match that to a question I can answer") == 2


def test_no_example_lands_on_a_record_with_a_known_problem(site):
    # A118-4 (L-release-29): the pair example on llms.txt and /api listed DF000000010671, a known fixed-dose backbone
    listed = check_site.listed_ids(site)
    for q, _ in build.search_examples():
        assert not [a["id"] for a in build.SEARCH.answer_data(q)["attempts"] if a["id"] in listed], q
    assert "sorafenib in patients with hepatocellular carcinoma" not in (site / "llms.txt").read_text(encoding="utf-8")


def test_the_examples_check_fails_on_an_example_with_a_known_problem(site, monkeypatch):
    monkeypatch.setattr(build, "SEARCH_EXAMPLES", ("sorafenib in patients with hepatocellular carcinoma",))
    errs = check_site.check_search(STORE, site, check_site.load_search())
    assert any("DF000000010671" in e and "known-problems.json" in e for e in errs)


def test_the_version_parameters_are_where_api_says(site):
    # A117-5 (L-release-30): "the version parameters above", listed below it since the design's layout
    t = (site / "api.html").read_text(encoding="utf-8")
    at = t.index("any of the version parameters below")
    assert re.search(r"<code>v</code>, <code>version</code>", t[at:]) or "rev or revision" in t[at:].replace("</code>", "").replace("<code>", "")


def test_the_card_keeps_room_for_kelps_bar_on_narrow_screens():
    # A117-2 (L-release-28): on a phone the record's last lines sat under "Need help? Ask Kelp."; fdfoot.py measures it
    css = (ROOT / "static" / "frontdoor" / "front.css").read_text(encoding="utf-8")
    narrow = css[css.index("@media (max-width: 999px){"):]
    assert "#page #sp{ padding-bottom: 82px; }" in narrow[:400]


# Web's read of 10 Dec against the prototype (L-10dec-1 to -6)

def test_the_plain_pages_rules_reach_the_front_door_only_without_script(site):
    # L-10dec-1: the home page's `.go` row pushed the front door's search buttons 8 px down, and its `h2` put the guide's
    # titles in capitals; the plain page's rules now apply only without script, but for the Menu's and the base ones
    t = (site / "index.html").read_text(encoding="utf-8")
    plain_css = re.search(r"<style>(.*?)</style>", t[t.index("<head>"):], re.S).group(1)
    assert "html:not(.js) .go{" in plain_css and "html:not(.js) h2{" in plain_css
    assert ".dmenu{" in plain_css.replace("html:not(.js) .dmenu", "X")


def test_kelps_answer_starts_at_its_question():
    # L-10dec-2: a pill's question scrolled out of sight under its own long answer
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    assert js.count("toAsked(log") == 4 and "log.scrollTop = log.scrollHeight; return m;" not in js


def test_every_menu_place_opens_in_the_front_door(site):
    # L-10dec-3: the Menu's Library and its other places sent people to the plain pages
    t = (site / "index.html").read_text(encoding="utf-8")
    menu = t[t.index('<div id="dmenu"'):]
    menu = menu[:menu.index("</nav></div>")]
    links = re.findall(r'<a href="([^"]+)"([^>]*)>', menu)
    assert links and all("data-open=" in attrs for _, attrs in links), links
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    assert "location.href = '/r'" not in js and "location.href = h; return true;" not in js


def test_the_holdings_are_laid_out_for_people(site):
    # L-10dec-4: one 250-word sentence on /, /r and the guide; the long sentence stays for programs
    for name in ("index.html", "r/index.html", "guide.html"):
        t = (site / name).read_text(encoding="utf-8")
        assert '<ol class="steps">' in t, name
        assert "How these were chosen from those, with the number left after each step" not in t.split("<script>")[0], name
    assert "how these were chosen from those" in (site / "llms.txt").read_text(encoding="utf-8").lower()   # one issue or each


def test_the_plain_search_box_has_no_half_ring():
    # L-10dec-5
    import sitenav
    assert ".site form.ps input:focus,.site form.ps input:focus-visible{outline:none}" in sitenav.CSS


@pytest.mark.parametrize("typo,want", [("sorafinib", "sorafenib"), ("has bortezomb been tried", "has bortezomib been tried"),
                                       ("sora", "sorafenib"), ("hepatocelular carcinoma", "hepatocellular carcinoma")])
def test_a_misspelling_offers_what_was_meant(typo, want):
    # L-10dec-6: one wrong letter and the search found nothing; it lists nothing as typed and offers the question
    d = build.SEARCH.answer_data(typo)
    assert not d["listed"] and want in [s["question"] for s in d["did_you_mean"]]
    assert d["did_you_mean_note"] == build.SEARCH.SPELL_NOTE        # A119-2: said where it is shown that these are other names
    for s in d["did_you_mean"]:
        assert build.SEARCH.answer_data(s["question"])["headlines"] == s["headlines"]


@pytest.mark.parametrize("q", ["cisplatin dose", "metformin in dogs", "sorafenib every day"])
def test_a_content_word_is_never_offered_as_a_question_word(q):
    # A119-3: "dose" offered as "does" dropped what was typed
    for s in build.SEARCH.answer_data(q)["did_you_mean"]:
        assert not set(build.SEARCH.key(s["question"])) & {"does", "ever"}, s["question"]


def test_leaving_any_page_in_the_card_gives_the_front_door_its_address_back():
    # A119-1: the address stayed on /names, /api, /bulk after their card was closed; a reload landed on the plain page
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    assert "location.pathname !== '/')) history.replaceState(null, '', '/')" in js


def test_the_corrections_page_counts_and_shows_real_corrections(site):
    # the design's "How records are corrected" (A-120, 1.4), said of the live site only: its count is the records with more
    # than one version, its example is one of them and its first version's address is served; nothing of the report form,
    # ORCID, a correction being checked or a removed record, which are not built (Web, 10 Dec 2026, 11:06)
    import corrections
    t = (site / "corrections.html").read_text(encoding="utf-8")
    multi = sorted(p.parent.name for p in (site / "r").glob("DF*/v1.html"))
    assert f"So far, DeepFind has corrected {len(multi):,} of the records it has issued." in t
    assert f'href="/r/{multi[0]}/v1"' in t and (site / "r" / multi[0] / "v1.html").is_file()
    for gone in ("ORCID", "being checked", "Removed", "Tell DeepFind", "report.html"):
        assert gone not in t, gone
    w = (site / "withdrawn.html").read_text(encoding="utf-8")
    # the store's withdrawn records, not today's count (L-page-19): the fourth issue withdrew the first, DF000000043263
    gone = [r["id"] for _, r in build.load_records(ROOT / "_records") if r.get("status") == "withdrawn"]
    if gone:
        assert corrections.NONE_YET not in w and corrections.NONE_YET not in t
        for i in gone:
            assert f'href="/r/{i}"' in w, i
    else:
        assert corrections.NONE_YET in w and corrections.NONE_YET in t


# The ride-along items of A-121 (10 Dec, after `ffd6231`)

def _fact_q():
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    body = js[js.index("function FACT_Q(t) {"):]
    body = body[:body.index("\n")]
    stop, person = re.findall(r"/(\\b.*?)/i\.test\(t\)", body)
    return lambda q: bool(re.search(stop, q, re.I)) and not re.search(person, q, re.I)


def test_a_question_about_the_stop_gets_the_records_stop_not_the_advice_reply():
    # A-121 (wording): "Was it stopped because of side effects?" on DF000000022020 got "I cannot tell you whether
    # something is safe"; it asks what the record says, so the page's stop answer (rq-stopped) gives it
    fact = _fact_q()
    for q in ("Was it stopped because of side effects?", "Did it stop for safety reasons?", "Why did it end?"):
        assert fact(q), q
    for q in ("Is it safe?", "Should I take it?", "Is it safe? Why was it stopped?",
              "My patient is on this, why was it stopped?", "What dose was used and why did it stop?"):
        assert not fact(q), q
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    route = "if (here && here.scope === 'record' && KA.BY['rq-stopped'] && FACT_Q(t)) { fanswer(KA.BY['rq-stopped']); return; }"
    assert route in js and js.index(route) < js.index("ADVICE_Q.test(t) && !/instead")


def test_kelps_log_fades_and_keeps_room_above_the_chips():
    # A121-8: an answer taller than the log ran to the chips' edge with no gap or fade (home chat on desktop,
    # record answers on the phone); the design has the same fix since v172
    import frontdoor
    assert "#plog{padding-bottom:16px;" in frontdoor.LIVE_CSS and "mask-image:linear-gradient(to bottom,#000 calc(100% - 16px),transparent)" in frontdoor.LIVE_CSS


# A-122, Day 13: three AI models read deepfind.com cold (10 Dec 2026)

def test_the_count_says_how_many_attempts_are_under_other_names():
    # A122-1: Haiku told its user "DeepFind holds three sorafenib attempts"; the store holds six, under three names
    d = build.SEARCH.answer_data("sorafenib")
    u = d["under_other_names"]
    assert len(d["attempts"]) == 5 and u["attempts"] == 3          # 5 since the second issue (19 Dec 2026), 3 before
    assert [(x["name"], x["attempts_not_listed"]) for x in u["names"]] == [("sorafenib tosylate", 2),
                                                                             ("pemetrexed, carboplatin, sorafenib", 1)]
    assert u["sentence"].startswith("3 more attempts, not listed here, are under other names") and "not what was typed" in u["sentence"]
    import html as _h
    assert _h.escape(u["sentence"]) in build.SEARCH.page(d)
    # Sonnet did not open the ketamine name: an answer that lists nothing says it beside "No attempt is listed." too
    k = build.SEARCH.answer_data("ketamine")
    assert not k["listed"] and k["under_other_names"]["sentence"].startswith("1 attempt is under another name")
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    assert "d.under_other_names.sentence" in js


def test_a_name_and_a_condition_are_offered_as_a_pair():
    # A122-6: all three models found "sorafenib breast cancer" listed nothing; DF000000006209 is that attempt
    d = build.SEARCH.answer_data("sorafenib breast cancer")
    assert not d["listed"] and d["pairs_note"] == build.SEARCH.PAIR_NOTE
    assert [(p["question"], p["attempts"]) for p in d["pairs"]] == [("Sorafenib Metastatic Breast Cancer", 1)]
    got = build.SEARCH.answer_data(d["pairs"][0]["question"])
    assert [a["id"] for a in got["attempts"]] == ["DF000000006209"]
    assert "Pairs of these names" in (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")


def test_a_listed_record_is_readable_with_its_notes(site):
    # A122-2: robots.txt kept all three models from /r/DF000000016491.json; with-notes.json is not kept, and carries the note
    import json as _j
    robots = (site / "robots.txt").read_text(encoding="utf-8")
    may = unclear_ones("may be")[0]
    assert f"Disallow: /r/{may}.json" in robots and "with-notes" not in robots
    w = _j.loads((site / "r" / may / "with-notes.json").read_text(encoding="utf-8"))
    assert w["record"]["counts_against_claim"] == "yes" and "`unclear`" in w["answer_note"] and w["known_problems"]
    clean = _j.loads((site / "r" / "DF000000000389" / "with-notes.json").read_text(encoding="utf-8"))
    assert clean["known_problems"] == [] and clean["answer_note"] is None
    assert "/r/<ID>/with-notes.json" in (site / "llms.txt").read_text(encoding="utf-8")


def test_programs_are_told_what_claim_the_tiers_and_versions_mean(site):
    # A122-3 (Haiku read DF000000000389's claim as the record's assertion), A122-4 (the scale), A122-5 (which version)
    llms = (site / "llms.txt").read_text(encoding="utf-8")
    for line in (build.CLAIM_LINE, build.VERSION_LINE, "`registry` (3 of 5:"):
        assert line in llms
    api = (site / "api.html").read_text(encoding="utf-8")
    ai = (site / "ai.html").read_text(encoding="utf-8")
    assert "is the statement its attempt tested" in api and "is the statement its attempt tested" in ai


# The sweep before the maintainer letters (Web, 10 Dec, 21:43: "fully updated with all corrections")

def test_a_pair_answer_counts_the_attempts_under_other_pairs():
    # A123-1: "Cisplatin Lung Cancer" listed DF000000007276 and said nothing of DF000000004657 (small cell lung cancer)
    d = build.SEARCH.answer_data("Cisplatin Lung Cancer")
    u = d["under_other_names"]
    assert [a["id"] for a in d["attempts"]] == ["DF000000007276"] and u["attempts"] == 3   # 1 before the second issue
    assert u["names"][0]["studied"] == "Small Cell Lung Cancer" and "“Cisplatin” with “Small Cell Lung Cancer”" in u["sentence"]


def test_pair_offers_say_how_many_attempts_they_hold_in_all():
    # A123-2: five offers for "paclitaxel breast cancer" were one attempt, DF000000006791, each saying "1 attempt"
    d = build.SEARCH.answer_data("paclitaxel breast cancer")
    assert len(d["pairs"]) == 5 and d["pairs_in_all"] == "These 5 questions list 1 attempt in all: the same one."


def test_with_notes_says_is_or_may_be_and_who_found_it(site):
    # A123-4, A123-5: the answer note's verb is the record page's; each problem says who found it; the version's address
    import json as _j
    w = _j.loads((site / "r" / unclear_ones("may be")[0] / "with-notes.json").read_text(encoding="utf-8"))
    assert "answer may be `unclear`" in w["answer_note"] and all(k["found_by"] for k in w["known_problems"])
    assert "answer is `unclear`" in _j.loads((site / "r" / unclear_ones("is")[0] / "with-notes.json").read_text(encoding="utf-8"))["answer_note"]
    v = _j.loads((site / "r" / "DF000000001068" / "with-notes.json").read_text(encoding="utf-8"))
    assert v["cite_this_version"] == "DeepFind record DF000000001068, version 2, https://deepfind.com/r/DF000000001068/v2"
    assert "or read each record at /r/<ID>/with-notes.json" in (site / "llms.txt").read_text(encoding="utf-8")   # A123-6


def test_search_data_with_an_id_ends_on_the_records_data():
    # A118-2: /search.json?q=<ID> ended on the record's HTML page
    import importlib
    from urllib.parse import quote
    lk = importlib.import_module("api.lookup")
    st, h, _ = build.SEARCH.respond("/search.json?q=" + quote("What were DF000000000389's results?"))
    assert st == 302 and h["Location"].endswith("&as=json")
    assert lk.answer(h["Location"])[1]["Location"] == "/r/DF000000000389.json"
    assert build.SEARCH.respond("/search?q=DF000000000389")[1]["Location"] == "/lookup?id=DF000000000389"


def test_the_lookup_reads_a_doubled_space_in_a_sentence():
    # L-release-23: "DF000000  000389" alone went to the record; inside a sentence it was "not a DeepFind ID"
    import importlib
    from urllib.parse import quote
    lk = importlib.import_module("api.lookup")
    assert lk.answer("/lookup?id=" + quote("What were DF000000  000389 results"))[1]["Location"] == "/r/DF000000000389"


def test_a_reader_without_script_gets_no_front_door_strings(site):
    # A118-3: "Loading.", Kelp's labels and the sheet's headings after the plain home page's footer, for a text reader
    import re as _re
    s = (site / "index.html").read_text(encoding="utf-8")
    outside = _re.sub(r'(?s)<template id="fdt">.*?</template>|<script>.*?</script>', "", s)
    assert '<template id="fdt">' in s and "Loading." not in outside and "Need help? Ask Kelp." not in outside


def test_the_front_door_keeps_the_way_back_and_answers_a_clean_record():
    # A117-3 (the library from an answer lost it), A117-4 (an ID over an answer: "Back to all 6 results"),
    # A117-6 (/names as text), A114-6 (no answer to "Does this record have a known problem?"), the seven's label
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    for s in ("function backToAnswer()", "Back to the answer for \\u201c", "function namesLink(p, text)",
              "Does this record have a known problem?", "That is not a check that it has none.",
              "'Is or may be unclear whether it counts'"):
        assert s in js, s


def test_the_sweeps_read_findings():
    # A124-1 (a listed record: "Does this record have a known problem?" could not match), A124-2 (five pairs, one attempt,
    # under the count), A124-3 (found_by unexplained)
    js = (ROOT / "static" / "frontdoor" / "front.js").read_text(encoding="utf-8")
    assert "add('knownask', 'Does this record have a known problem?'" in js
    assert "Together they hold 1 attempt: the same one." in build.SEARCH.answer_data("Cyclophosphamide Breast Cancer")["under_other_names"]["sentence"]
    assert set(build.FOUND_BY) == {"scan, to be read", "scan, exact", "read by the model check", "read by a person or a blind read"}


def test_a_records_page_links_it_with_its_known_problems(site):
    # A125-2: a model refused a listed record's data by robots.txt never found with-notes.json; the open page links it
    for rid in ("DF000000016491", "DF000000000389"):
        page = (site / "r" / f"{rid}.html").read_text(encoding="utf-8")
        assert f'<link rel="alternate" type="application/json" href="https://deepfind.com/r/{rid}/with-notes.json"' in page
        assert f'href="https://deepfind.com/r/{rid}/with-notes.json">Data with notes</a>' in page


def test_with_notes_says_what_claim_and_tier_mean(site):
    # A125-1: Haiku read "shows a benefit" beside counts_against_claim yes as a contradiction (DF000000000389)
    import json as _j
    w = _j.loads((site / "r" / "DF000000000389" / "with-notes.json").read_text(encoding="utf-8"))
    assert "`claim` is the statement its attempt tested" in w["how_to_read"]
    assert "not how strong its evidence is" in w["how_to_read"]


def test_every_version_has_its_own_address_in_versions_json(site):
    # A125-3: the current version had only the plain address while the page cites /v<N>
    import json as _j
    v = _j.loads((site / "r" / "DF000000001068" / "versions.json").read_text(encoding="utf-8"))["versions"]
    assert [x["this_version"] for x in v] == ["https://deepfind.com/r/DF000000001068/v1", "https://deepfind.com/r/DF000000001068/v2"]
    assert v[-1]["address"] == "https://deepfind.com/r/DF000000001068"


def test_a126_notes_say_what_an_empty_list_means_and_what_a_confirmed_answer_brings(site):
    # A126-4: an empty known_problems said nothing; A126-5: how_to_read pointed nowhere near answer_note; A126-3: a
    # confirmed unclear answer promised only a mapper's fix
    import json as _j
    clean = _j.loads((site / "r" / "DF000000000389" / "with-notes.json").read_text(encoding="utf-8"))
    assert clean["known_problems"] == [] and clean["known_problems_note"].startswith("No known problem is listed")
    assert "read answer_note before counts_against_claim" in clean["how_to_read"]
    # 26 Dec 2026: named DF000000012223 until its listing was withdrawn; read from the store (L-page-19)
    rid = _j.loads((STORE / "known-problems.json").read_text(encoding="utf-8"))["classes"]["stop_points_to_the_drugs_development_ended"]["ids"][0]
    listed = _j.loads((site / "r" / rid / "with-notes.json").read_text(encoding="utf-8"))
    assert listed["known_problems_note"] is None and "answer is `unclear`" in listed["answer_note"]
    page = (site / "r" / f"{rid}.html").read_text(encoding="utf-8")
    assert "Once a version that says &quot;Unclear&quot;, with this reason, passes every check, the record gets version 2" in page


def test_records_corrected_twice_are_counted_once(site):
    # 11 Dec 2026: the first versions 3; "Since then 66 have been corrected ... Since then 18 have been corrected" counted
    # seven records twice and said "since then" twice
    t = (site / "llms.txt").read_text(encoding="utf-8")
    assert t.count("Since then ") + t.count("have since been corrected") == 1       # one issue, or two (19 Dec 2026)
    import json as _j, re as _re
    lines = [_j.loads(x) for x in (STORE / "ledger" / "issued.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    fixed = {e["id"] for e in lines if e.get("event") == "corrected"}
    assert (f"Since then {len(fixed):,} have been corrected" in t
            or f"Of the first issue's records, {len(fixed):,} have since been corrected" in t)


def test_fulltest_never_records_a_file_with_a_failing_test_as_passed(tmp_path):
    """20 Dec 2026 (L-day20-1): fulltest.sh read pytest's last line for " passed"; "2 failed, 647 passed" holds it, so
    test_site.py was recorded as passed on 093bd65's tree, the pre-push hook let it go to main and CI failed the build."""
    import subprocess
    repo = tmp_path / "r"
    (repo / "tests").mkdir(parents=True)
    (repo / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "fulltest.sh", repo / "tools" / "fulltest.sh")
    (repo / "tests" / "test_mixed.py").write_text("def test_ok():\n    assert True\n\n\ndef test_bad():\n    assert False\n")
    (repo / "tests" / "test_good.py").write_text("def test_ok():\n    assert True\n")
    run = lambda *a: subprocess.run(a, cwd=repo, capture_output=True, text=True)
    run("git", "init", "-q")
    run("git", "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "t")
    tree = run("git", "rev-parse", "HEAD^{tree}").stdout.strip()
    bad = run("sh", "tools/fulltest.sh", "tests/test_mixed.py")
    assert bad.returncode != 0 and "1 failed, 1 passed" in bad.stdout
    # 21 Dec 2026: the failing test is named and its log kept (two failures were deleted with the temp folder, unread)
    assert "FAILED tests/test_mixed.py::test_bad" in bad.stdout
    assert "test_bad" in Path("/tmp/fulltest-failed-test_mixed.log").read_text()
    assert not (repo / ".tested" / tree / "test_mixed.py").exists()
    good = run("sh", "tools/fulltest.sh", "tests/test_good.py")
    assert good.returncode == 0 and (repo / ".tested" / tree / "test_good.py").exists()


def test_no_tracked_file_is_a_symbolic_link():
    """20 Dec 2026 (L-day20-2): `git add -A` committed the workspace's _pydeps symlink (.gitignore read /_pydeps/, which
    a symlink does not match); the build then failed installing into it (pipeline run 50675765234). Nothing the site
    builds from may be a link to somewhere outside the repository."""
    import subprocess
    out = subprocess.run(["git", "ls-files", "-s"], cwd=ROOT, capture_output=True, text=True).stdout
    links = [line.split("\t", 1)[1] for line in out.splitlines() if line.startswith("120000 ")]
    assert not links, links


# ---- Web, 23 Dec 2026: four spellings of sorafenib, "diabetes" and "alzhiemers" showed no record -------------------------
@pytest.mark.parametrize("typed", ["sorifeinb", "sorefenab", "sorifenib", "sorifenab", "sor"])
def test_a_misspelling_shows_the_records_of_the_one_close_name_as_its_own(typed):
    S = build.SEARCH
    d = S.full_answer(typed)
    a = d["also"]
    assert not d["listed"] and not d["attempts"]                    # never listed as what was typed
    assert a["spelled"] and a["question"] == "sorafenib" and "not for what was typed" in a["sentence"]
    assert {x["id"] for x in a["attempts"]} == {x["id"] for x in S.reader_answer("sorafenib")["attempts"]}
    p = S.page(d)
    assert "Did you mean “sorafenib”?" in p and "/r/DF000000006209" in p and "No attempt is listed.</b>" not in p


@pytest.mark.parametrize("typed,name", [("alzhiemers", "alzheimers"), ("diabtes", "diabetes"), ("metformn", "metformin")])
def test_a_misspelled_part_of_a_name_finds_it(typed, name):
    a = build.SEARCH.full_answer(typed)["also"]
    assert a["spelled"] and a["question"] == name and a["attempts"]


@pytest.mark.parametrize("typed", ["diabetes", "alzheimer", "sqlite nfs", "sorafenib breast cancer"])
def test_a_word_of_names_shows_its_records_each_with_why(typed):
    d = build.SEARCH.full_answer(typed)
    assert not d["listed"] and not d["also"]["spelled"]
    assert d["also"]["attempts"] and all(x["matched"] for x in d["also"]["attempts"])


def test_another_drugs_records_are_never_shown_when_several_names_are_close():
    # afatinib is a real drug, one letter from apatinib
    d = build.SEARCH.full_answer("afatinib")
    assert d["also"] is None and not d["listed"] and len(d["did_you_mean"]) > 1
    assert "/r/DF" not in build.SEARCH.body(d)


@pytest.mark.parametrize("typed", ["cisplatin dose", "phase 2 trial", "gefitinib", "words"])
def test_a_word_not_read_gives_no_records_apart(typed):
    assert build.SEARCH.full_answer(typed)["also"] is None


@pytest.mark.parametrize("typed", ["hypotension", "hyperglycemia", "axitinib", "ceritinib", "golimumab", "nifedipine", "clozapine",
                                   "prednisolone", "EGFR", "SLE", "TKI", "futility", "arms", "amoxapine", "BCR-ABL", "TDM1"])
def test_a_real_word_is_never_read_as_another_misspelled(typed):
    # 23 Dec 2026, found before release: "hypotension" was shown hypertension's records, "axitinib" apatinib's
    S = build.SEARCH
    d = S.full_answer(typed)
    assert not (d["also"] or {}).get("spelled") and not S.close_names([typed])
    assert d["also"] or "/r/DF" not in S.body(d)


def test_the_film_is_offered_with_its_note_and_opens_over_the_page(site, tmp_path):
    """Web, 25 Dec 2026: on /guide under the first line; on Kelp's sheet its own part, second; in the Menu; on Kelp's answer"""
    import json as _json
    import shutil as _sh
    import film
    import guide
    assert check_site.check_film(site) == []
    g = (site / "guide.html").read_text(encoding="utf-8")
    first = g.index(guide.WHAT[0][:40])
    assert first < g.index('class="film"') < g.index("The film in words") < g.index(guide.WHAT[1][:40].replace("'", "&#x27;"))
    s = (site / "index.html").read_text(encoding="utf-8")
    parts = _json.loads(re.search(r"GUIDE = (\[.*?\]);\n", s).group(1).replace("<\\/", "</"))
    ids = _json.loads(re.search(r"GUIDE_IDS = (\[.*?\]);\n", s).group(1))
    assert [p[0] for p in parts][:3] == ["What DeepFind is", film.PART, "Why failures matter"] and ids[:3] == ["what", "film", "why"]
    assert len(parts) == len(ids) and not any(b[0] == "film" for b in parts[0][1])      # not inside What DeepFind is there
    kelp = {k["id"]: k for k in _json.loads(re.search(r"const E = (\[.*?\]);\n", s, re.S).group(1).replace("<\\/", "</"))}
    assert [k for k, v in kelp.items() if "film" in v] == ["what", "film"] and film.TITLE in kelp["what"]["film"]
    assert '<a href="/film" data-open="film">Watch the film</a>' in s
    out = tmp_path / "bad"
    _sh.copytree(site, out)
    f = out / "guide.html"
    f.write_text(f.read_text(encoding="utf-8").replace(film.NOTE[0], ""), encoding="utf-8")
    assert any("without its note" in e for e in check_site.check_film(out))


def test_a_run_on_github_counts_for_this_tree_only_when_it_tested_this_tree_and_every_part_passed():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fulltest_github", ROOT / "tools" / "fulltest_github.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    run = {"path": m.FLOW, "head_branch": "main", "display_title": "site tests on tree abc", "status": "completed", "conclusion": "success"}
    jobs = [{"name": f"part ({k})", "conclusion": "success"} for k in range(m.PARTS)]
    assert m.refusal(run, jobs, "abc") is None
    assert "another tree" in m.refusal(run, jobs, "abd")
    for k, v in (("path", ".github/workflows/test.yml"), ("head_branch", "x"), ("status", "in_progress"), ("conclusion", "failure")):
        assert m.refusal({**run, k: v}, jobs, "abc")
    assert "[3]" in m.refusal(run, [j if j["name"] != "part (3)" else {**j, "conclusion": "failure"} for j in jobs], "abc")
    assert m.refusal(run, jobs[:-1], "abc") and m.refusal(run, jobs + jobs[:1], "abc")
