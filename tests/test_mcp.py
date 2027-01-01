"""api/mcp.py, the connector for AI apps (Day 19, 19 Dec 2026), and the search wording it carries."""
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


MCP = load("mcp_fn", "api/mcp.py")
SEARCH = load("search_fn", "api/search.py")


def call(method, params=None, mid=1):
    return MCP.rpc({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}})


def then(ids: set) -> set:
    """of an answer's records (by their last six digits), those held when these exact lists were read, before the studies of 2027"""
    return {i for i in ids if int(i) <= 57134}


def test_it_answers_the_handshake_lists_four_read_only_tools_and_serves_the_card():
    st, r = call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
    assert st == 200 and r["result"]["protocolVersion"] == "2025-06-18"
    assert "CC BY 4.0" in r["result"]["instructions"] and "never shorten, renumber or invent" in r["result"]["instructions"]
    tools = call("tools/list")[1]["result"]["tools"]
    assert [t["name"] for t in tools] == ["deepfind_search", "deepfind_get_record", "deepfind_read_field", "deepfind_check_answer"]
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    assert all(t["_meta"]["ui"]["resourceUri"] == MCP.UI_URI for t in tools if t["name"] != "deepfind_read_field") and tools[3]["title"] == "Hallucination checker"
    card = call("resources/read", {"uri": MCP.UI_URI})[1]["result"]["contents"][0]
    assert card["mimeType"] == "text/html;profile=mcp-app" and "ui/initialize" in card["text"]
    assert MCP.rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}) == (202, None)
    assert call("nope")[1]["error"]["code"] == -32601


def test_the_licence_line_names_all_three_conditions_of_cc_by():
    # connector read 1 (19 Dec 2026): it named only credit
    for words in ("share and adapt", "DeepFind ID and link", "link the licence", "say if they changed it",
                  "commercial use included"):
        assert words in MCP.LICENCE


def test_a_search_lists_attempts_with_their_known_problems_spelled_out(monkeypatch):
    name = next(n["name"] for n in SEARCH.NAMES if n["kind"] == "tested"
                and any(SEARCH.ATTEMPTS[i]["known"] for i in n["ids"]))
    kid = next(i for n in SEARCH.NAMES if n["name"] == name for i in n["ids"] if SEARCH.ATTEMPTS[i]["known"])
    monkeypatch.setattr(MCP, "_known", {kid: ["A made-up problem the record has."]})
    r = call("tools/call", {"name": "deepfind_search", "arguments": {"names": name}})[1]["result"]
    assert not r.get("isError") and r["structuredContent"]["listed"]
    assert "Known problem with this record: A made-up problem the record has." in r["content"][0]["text"]


def test_nothing_listed_says_it_is_not_safe_or_untried_and_suggestions_are_names_not_results():
    r = call("tools/call", {"name": "deepfind_search", "arguments": {"names": "zzqx unheard of words"}})[1]["result"]
    assert not r["structuredContent"]["listed"]
    t = r["content"][0]["text"]
    assert "does not mean a treatment or an approach is safe, works, or was never tried" in t


def test_a_record_gives_the_ai_every_field_the_card_shows(monkeypatch):
    # connector read 1: the card showed the method, outcome, how far it holds and the source; the AI's text did not
    rec = json.loads((ROOT / "negative-result-record" / "examples" / "stopped-trial.json").read_text())
    d = {"record": rec, "known_problems": [{"says": "A made-up known problem."}], "answer_note": None,
         "current_version": rec["version"], "versions": [], "cite_this_version": f"DeepFind record {rec['id']}, version 1"}
    monkeypatch.setattr(MCP, "get_record", lambda rid: d)
    r = call("tools/call", {"name": "deepfind_get_record", "arguments": {"id": rec["id"]}})[1]["result"]
    t = r["content"][0]["text"]
    for label in ("Claim it tested:", "Counts against that claim:", "Tested on:", "Method:", "Outcome:", "How far it holds:",
                  "Source:", "Cite:", "Known problem with this record (read before relying on it): A made-up known problem."):
        assert label in t
    assert t.index("Known problem") < t.index("Summary line:")


def test_a_bad_id_is_a_tool_error_not_a_crash():
    r = call("tools/call", {"name": "deepfind_get_record", "arguments": {"id": "nonsense"}})[1]["result"]
    assert r["isError"] and "DF and 12 digits" in r["content"][0]["text"]


def test_a_headline_says_when_the_name_was_part_of_a_combination():
    # L-day19-3: "3 attempts tested Sorafenib" headed three combinations, one with sorafenib as a fixed backbone
    for n in SEARCH.NAMES:
        if n["kind"] != "tested":
            continue
        h = SEARCH.headline((SEARCH.NAMES.index(n),), set(n["ids"]))
        heads = [SEARCH.key(SEARCH.ATTEMPTS[i]["tested"]) for i in n["ids"]]
        if all(SEARCH.key(n["name"]) == k for k in heads):
            assert "combination" not in h, (n["name"], h)


def test_a_question_lists_whole_attempts_with_how_each_matched_never_bare_names():
    # connector read 2 (19 Dec 2026): "Ketamine Hcl 100Mg/Ml Inj: tested in 1 attempt" was read as "ketamine was tried";
    # release gate B2 (20 Dec): the reader lists the attempt itself, says how it matched, and which words it did not read
    r = call("tools/call", {"name": "deepfind_search", "arguments": {"names": "is ketamine safe"}})[1]["result"]
    sc, t = r["structuredContent"], r["content"][0]["text"]
    assert not {"names_with_these_words", "did_you_mean", "pairs", "under_other_names"} & set(sc)
    assert sc["listed"] and sc["read"] == ["ketamine"] and sc["not_read"] == ["safe"]
    assert "Not read: “safe” (not a treatment or condition name here, nor a software record's tag)" in t
    lines = [x for x in t.split("\n") if x.startswith("- DF")]
    assert any("Matched (why it is listed): “ketamine” as the treatment tested." in x for x in lines)
    assert all("Matched (why it is listed): “ketamine” as " in x for x in lines)           # a study of 2027 names it otherwise


def test_a_draft_id_or_a_mistyped_one_is_not_a_record_never_try_again(monkeypatch):
    # Day 19 live check of the deployment (bb672ff): DF900285836258 (a draft) and DF000000003203 (check digits fail) are
    # answered 400 by /r/<id>/with-notes.json, and the connector said "could not be read just now (HTTP 400); try again"
    import io
    import urllib.error

    def refuse(url, timeout=0):
        raise urllib.error.HTTPError(url, 400, "Bad Request", {}, io.BytesIO(b""))
    monkeypatch.setattr(MCP.urllib.request, "urlopen", refuse)
    for rid in ("DF900285836258", "DF000000003203"):
        t = call("tools/call", {"name": "deepfind_get_record", "arguments": {"id": rid}})[1]["result"]
        assert t["isError"]
        text = t["content"][0]["text"]
        assert f"No issued record has the ID {rid}" in text and "Do not cite it" in text and "try again" not in text


def test_the_connector_says_when_to_use_it_first_and_what_a_stopped_trial_may_mean():
    """20 Dec 2026 (release gate A1, A2): in Web's claude.ai, "Has ancrod been tried for stroke?" went to web search; in a
    claude.ai-shaped test (pipeline run 50674383591) the model loaded DeepFind, then searched the web for well-known
    trials. Asked about DeepFind, a model said "a drug that worked would never show up there"."""
    ins = call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})[1]["result"]["instructions"]
    for words in ("has this been tried", "why was this trial stopped", "before you plan, propose or run an experiment",
                  "before searching the web, also for a trial you think you know", "money, slow enrolment",
                  "Do not say whether a stop came from the trial's own results unless its reason says so",
                  "Do not complete a word or a phrase the record cuts", "Answer about the attempts, not the treatment",
                  "Read from DeepFind by this model (may be wrong):", "begin the answer with \"From DeepFind:\" and put nothing before it", "short, under \"Answer:\", each paper with its link",
                  "Why a record was listed is only what its \"Matched:\" line says", "A registry does not stop a trial",
                  "never what DeepFind has or has not got on a question",
                  "Do not suggest what to try instead", "The one exception is DeepFind's plugin for Claude Code", "not sent to the hallucination checker",
                  "\"Not from DeepFind:\" everything else you add",
                  "Put quotation marks only around words copied character for character from a tool result",
                  "Do not say what kinds of attempt DeepFind would or would not hold"):
        assert words in ins, words
    tools = {t["name"]: t for t in call("tools/list")[1]["result"]["tools"]}
    d = tools["deepfind_search"]["description"]
    assert d.startswith("Has this been tried, did it fail, and why?") and "before searching the web" in d


def test_reading_notes_follow_the_source_of_each_record_shown():
    """20 Dec 2026 (release gate A3): every record was read as a trial ("a trial stopped early …") on a Null Registry
    record"""
    trial, nr = MCP.reading_for(["ClinicalTrials.gov"]), MCP.reading_for(["Null Registry"])
    assert "A trial stopped early" in trial and "Null Registry" not in trial
    assert "its author's own signed entry, checked by nobody else" in nr and "trial" not in nr.lower()
    assert "verdict on the treatment" not in MCP.READING and "verdict on the treatment" not in MCP.CARD_NOTE


def test_every_licence_line_keeps_the_source_terms():
    """20 Dec 2026 (release gate A4, page read 2): the card's note and the AI page's licence sentence dropped "content
    taken from a source stays under that source's terms" """

    for line in (MCP.LICENCE, MCP.CARD_NOTE):
        assert "stays under that source's terms" in line, line


def test_a_corrected_record_lists_each_version_with_why(monkeypatch):
    """20 Dec 2026 (release gate A5, 19 Dec list): the versions line gave addresses without the reason for each"""
    d = {"record": {"id": "DF000000000001", "url": "u", "version": 2, "status": "active", "summary": "s", "claim": "c",
                    "counts_against_claim": "yes", "source": {"name": "ClinicalTrials.gov"}},
         "current_version": 2,
         "versions": [{"version": 1, "date": "2026-12-01", "this_version": "u/v1", "why": None},
                      {"version": 2, "date": "2026-12-19", "this_version": "u/v2", "current": True,
                       "why": "The stop reason was cut short."}]}
    t = MCP.text_of_record(d)
    assert "version 1 (2026-12-01): u/v1, the first version" in t
    assert "version 2 (2026-12-19), current: u/v2, made because: The stop reason was cut short." in t


def test_search_and_record_texts_carry_the_answering_rules():
    """20 Dec 2026 (pipeline run 50676887900): the rules sit in the tool results too, where a model reads them beside
    the record; 24 Dec 2026 (L-ar-3): in full with a record, in short with a search, which a loop runs hundreds of times"""
    t = MCP.text_of_search({"listed": False, "why_none": "", "attempts": []})
    assert MCP.SHORT in t and MCP.ANSWERING not in t and len(MCP.SHORT) < 1100
    assert MCP.ANSWERING in MCP.INSTRUCTIONS
    for part in ("From DeepFind:", "Read from DeepFind by this model (may be wrong):", "Not from DeepFind:", "copied "):
        assert part in MCP.SHORT
    d = {"record": {"id": "DF000000000001", "url": "u", "version": 1, "status": "active", "summary": "s", "claim": "c",
                    "counts_against_claim": "yes", "source": {"name": "ClinicalTrials.gov"}}, "current_version": 1}
    assert MCP.ANSWERING in MCP.text_of_record(d)


def test_a_trial_record_says_it_names_no_arms_and_an_empty_search_is_not_an_empty_library():
    """20 Dec 2026 (pipeline run 50678637340): "TAK-559 plus metformin and metformin alone" (DF000000007761 lists no
    arms); "DeepFind had nothing on this" after a search that listed nothing"""
    d = {"record": {"id": "DF000000007761", "url": "u", "version": 1, "status": "active", "summary": "s", "claim": "c",
                    "counts_against_claim": "yes", "source": {"name": "ClinicalTrials.gov"}}, "current_version": 1}
    assert MCP.NO_ARMS in MCP.text_of_record(d)
    d["registry_arms"] = [{"label": "Metformin QD", "type": "active comparator", "interventions": ["Metformin"]}]
    assert "Arms, as its registry entry lists them (the registry's words, not part of the record): Metformin QD (active " \
           "comparator): Metformin." in MCP.text_of_record(d)
    d["record"]["source"] = {"name": "Null Registry"}
    assert "Arms" not in MCP.text_of_record(d)
    assert "say that the search listed nothing for those words, not that DeepFind has nothing" in MCP.HOLDS_ONLY


def test_the_answer_never_carries_the_search_boxs_rules():
    """23 Dec 2026 (Windows run): told "stopped trials only", the model went round the search. Listed or not, both sources"""
    for q in ("L2 normalization", "test set overfitting", "sorafenib breast cancer", "ancrod"):
        d = call("tools/call", {"name": "deepfind_search", "arguments": {"names": q}})[1]["result"]["structuredContent"]
        assert "rules" not in d
        assert "is not listed by it" not in json.dumps(d) and "it lists no attempt" not in json.dumps(d)
    assert "Null Registry" in MCP.WHAT


def test_the_reader_finds_names_inside_questions_other_names_and_every_source():
    """release gate B1 to B4, each from its live case of 20 Dec 2026"""
    ask = lambda q: call("tools/call", {"name": "deepfind_search", "arguments": {"names": q}})[1]["result"]
    ids = lambda q: [a["id"] for a in ask(q)["structuredContent"]["attempts"]]
    assert "DF000000006209" in ids("sorafenib breast cancer")                 # B2: two names in one question
    assert "DF000000007761" in ids("metformin type 2 diabetes")               # B3: type 2 named in the title
    assert {"DF000000000971", "DF000000002135"} <= set(ids("Has ancrod been tried for acute ischemic stroke?"))  # B4
    assert set(ids("Nexavar")) >= {"DF000000007858"}                          # B4: the registry's other name
    assert ids("regular expression balanced parentheses") == ["DF000000042681"]  # B1: a Null Registry record
    assert ids("zzqx unheard of words") == []        # 21 Dec 2026: one word inside the tag "word-splitting" is no match
    t = ask("metformin type 2 diabetes")["content"][0]["text"]
    assert "“metformin” as what the tested treatment was added to" in t      # never a metformin attempt
    none = ask("zolmitriptan colorectal cancer prevention")["content"][0]["text"]
    assert "Not read: “zolmitriptan”" in none and "Too general to look for alone: “prevention”" in none and "listed for the other names only" in none
    empty = ask("zzqx nothing at all")["content"][0]["text"]
    assert "Say it as: the search listed no record for these words." in empty


def test_the_hallucination_checker_finds_each_slip_the_graded_answers_made(monkeypatch):
    """Web, 20 Dec 2026, 21:40: the hallucination checker. Each case is a slip from the blind-graded answers of that day
    (pipeline agent-eval runs 50695016905 to 50709022955)."""
    rec = {"record": {"id": "DF000000002135", "status": "active", "summary": "A phase 3 trial of ancrod in acute ischemic "
                      "stroke was terminated (277 enrolled).", "outcome": {"description": "Stop reason: \"Futility\"."}}}
    monkeypatch.setattr(MCP, "get_record", lambda rid: rec if rid == "DF000000002135" else (_ for _ in ()).throw(MCP.ToolError("no")))
    ask = lambda a: MCP.call_tool("deepfind_check_answer", {"answer": a})["structuredContent"]["problems"]
    kinds = lambda a: sorted({p["kind"] for p in ask(a)})
    good = ("From DeepFind:\n- A phase 3 trial of ancrod in acute ischemic stroke was terminated, 277 enrolled, the reason "
            "given \"Futility\" (DF000000002135).\n\nNot from DeepFind:\n- Futility usually means an interim analysis.")
    assert ask(good) == []
    assert kinds("Yes. " + good) == ["text_before_from_deepfind"]
    assert "quote_not_in_the_records" in kinds(good.replace('"Futility"', '"Futility after the interim analysis"'))
    assert "holdings_claim" in kinds(good + "\nDeepFind has one record on this.")
    assert "registry_stopped" in kinds(good.replace("was terminated", "was stopped; the registry stopped it"))
    assert "size_not_in_the_records" in kinds(good.replace("277 enrolled", "a small trial"))
    assert kinds(good.replace("277 enrolled", "300 patients"))[0] == "size_not_in_the_records"
    assert "suggested_route" in kinds(good + "\nA shorter window could be worth trying.")
    assert "draft_id" in kinds(good + " See DF900000010917.") and "not_an_issued_record" in kinds(good + " See DF000000099982.")
    assert "no_from_deepfind_part" in kinds("Two trials were stopped (DF000000002135).")
    # run 50741034847 (m16): the model's reading named a drug class no record gives ("Yes: … TAK-559" for PPAR agonists)
    read = good.replace("\n\nNot from DeepFind:", "\n\nRead from DeepFind by this model (may be wrong):\n- %s\n\nNot from DeepFind:")
    assert kinds(read % "Yes: the trial of this PPAR agonist stopped.") == ["outside_term_in_reading"]
    assert kinds(read % "It ended for futility, as the record says.") == []
    # run 50753719998 (r03): a drug class the record does not name
    assert kinds(read % "It came after anthracycline-based chemotherapy.") == ["outside_term_in_reading"]
    assert "send the fixed answer here again" in MCP.call_tool("deepfind_check_answer", {"answer": "Yes. " + good})["content"][0]["text"]


def test_a_withdrawn_record_is_named_withdrawn_before_anything_a_model_could_rely_on(monkeypatch):
    # page read, 21 Dec 2026: DF000000043263's text said "record status: withdrawn." at the end of its first line, then
    # gave its claim and "Counts against that claim: yes" as if the record stood
    rec = json.loads((ROOT / "negative-result-record" / "examples" / "stopped-trial.json").read_text())
    rec = dict(rec, status="withdrawn", withdrawal_reason="Withdrawn on 1 Jan 2027. A made-up reason.")
    d = {"record": rec, "known_problems": [], "answer_note": None, "current_version": rec["version"], "versions": [],
         "cite_this_version": "x"}
    monkeypatch.setattr(MCP, "get_record", lambda rid: d)
    t = call("tools/call", {"name": "deepfind_get_record", "arguments": {"id": rec["id"]}})[1]["result"]["content"][0]["text"]
    assert t.index("WITHDRAWN: do not rely on this record") < t.index("Summary line:")
    assert "A made-up reason." in t and "(as issued; the record is withdrawn)" in t


def test_many_first_calls_at_once_all_get_the_finished_search_and_checker(monkeypatch):
    # the plugin's first run in Claude Code, 21 Dec 2026: parallel searches on a cold start failed with "module
    # 'deepfind_search_fn' has no attribute 'answer_data'" (502); 11 of 12 simultaneous first calls failed
    import threading
    monkeypatch.setattr(MCP, "_search", None)
    monkeypatch.setattr(MCP, "_checker", None)
    errs = []

    def go(i):
        try:
            if i % 2:
                MCP.search().answer_data("sorafenib")
            else:
                MCP.checker().check("From DeepFind:\n- nothing.", lambda rid: None)
        except Exception as e:   # noqa: BLE001 — any failure is the bug
            errs.append(repr(e))
    ts = [threading.Thread(target=go, args=(i,)) for i in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errs == []


def test_a_word_that_names_no_attempt_alone_lists_nothing():
    # the plugin's first run, 21 Dec 2026: "feature normalization" listed DF000000028228 (psychotic features) and
    # DF000000041420 (HPI Software Feature), read from "feature" alone
    for q in ("feature normalization", "features", "model", "data", "linear discriminant analysis projection", "weights", "sample group", "Fisher discriminant metric learning nearest neighbour", "accuracy"):   # and the first run on the web, 22 Dec 2026
        assert not MCP.call_tool("deepfind_search", {"names": q})["structuredContent"]["listed"], q


def test_the_privacy_page_says_what_the_checker_is_sent():
    # plugin review, 21 Dec 2026: the connector gained deepfind_check_answer, which is sent a whole answer, while /privacy
    # still said an app sends only "the names it searches"
    import privacy
    assert any(t["name"] == "deepfind_check_answer" for t in MCP.TOOLS)
    assert "it also sends the text of the answer being checked" in " ".join(privacy.PARAS)


def test_an_app_that_kept_the_old_tool_list_still_gets_the_card():
    # 22 Dec 2026: an app may keep the first tool list it read, which names the card's old address
    for uri in (MCP.UI_URI, MCP.UI_OLD):
        c = call("resources/read", {"uri": uri})[1]["result"]["contents"][0]
        assert c["uri"] == uri and "function checkView" in c["text"]
    assert call("resources/read", {"uri": "ui://deepfind/other.html"})[1]["error"]["code"] == -32002


def test_only_claude_code_is_told_the_plugins_current_version():
    ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "deepfind_search", "arguments": {"names": "zzqx"}}}
    r = MCP.rpc(ask, "claude-code/2.1.355 (cli)")[1]["result"]
    assert r["structuredContent"]["plugin_current"] == MCP.PLUGIN and MCP.PLUGIN in r["content"][0]["text"]
    assert "plugin_current" not in json.dumps(MCP.rpc(ask, "Claude-User")[1])


def test_a_misspelling_is_pointed_out_and_lists_nothing():
    """Web, 23 Dec 2026: "sorifeinb" listed nothing and the model was told nothing of sorafenib"""
    for typed in ("sorifeinb", "sorefenab", "sorifenib", "sorifenab"):
        res = MCP.call_tool("deepfind_search", {"names": typed})
        sc, t = res["structuredContent"], res["content"][0]["text"]
        assert not sc["listed"] and not sc["attempts"] and "DF0000" not in t
        assert sc["close_names"] == [{"typed": typed, "close": ["sorafenib"]}]
        assert "may be a misspelling of sorafenib" in t and "These are not results" in t
    assert not MCP.call_tool("deepfind_search", {"names": "sorafenib"})["structuredContent"]["close_names"]
    assert not MCP.call_tool("deepfind_search", {"names": "metformin has anyone tried"})["structuredContent"]["close_names"]


def ask(q):
    r = MCP.call_tool("deepfind_search", {"names": q})
    return r["structuredContent"], r["content"][0]["text"]


def test_one_condition_however_it_is_spelled():
    """24 Dec 2026 (L-ar-1): "Alzheimer's disease" listed 115 records, "Alzheimer Disease" 3, "Alzheimers disease" 1, and
    "solanezumab Alzheimer Disease" none, though four such trials are held"""
    lists = [[a["id"] for a in SEARCH.answer_data(q)["attempts"]] for q in
             ("Alzheimer's disease", "Alzheimer Disease", "Alzheimers disease", "Alzheimer\u2019s Disease", "Alzheimer\u00b4s Disease")]
    assert lists[0] and all(x == lists[0] for x in lists)
    for q in ("solanezumab Alzheimer Disease", "solanezumab Alzheimer's disease", "solanezumab Alzheimer dementia",
              "solanezumab dementia of the Alzheimer type"):
        assert "DF000000032981" in [a["id"] for a in ask(q)[0]["attempts"]], q
    for a, b in (("Parkinson Disease", "Parkinson's Disease"), ("Crohn Disease", "Crohn's disease"), ("solid tumor", "solid tumors")):
        assert SEARCH.key(a) == SEARCH.key(b)
    # a last s that is part of the word, or of a short one, stays; an S of its own is a name
    for a, b in (("sepsis", "sepsi"), ("lupus", "lupu"), ("aids", "aid"), ("protein S deficiency", "protein deficiency")):
        assert SEARCH.key(a) != SEARCH.key(b)


def test_every_name_of_a_drug_finds_its_records():
    """28 Dec 2026 (L-search-82): "Aricept" and "Avandia Alzheimer's" listed nothing on the live connector while 12 records of
    donepezil and 3 of rosiglitazone are held, and intepirdine did not find the trial filed as SB-742457"""
    every = lambda q: {a["id"] for m in (ask(q)[0], ask(q)[0]["apart"] or {}) for a in m.get("attempts") or []}
    for a, b, n in (("Aricept", "donepezil", 12), ("Avandia Alzheimer's", "rosiglitazone Alzheimer's", 3), ("intepirdine", "SB-742457", 3),
                    ("CNP520", "umibecestat", 2), ("LY-2886721", "LY2886721", 1), ("BIIB 092", "gosuranemab", 2), ("Zoloft", "sertraline", 1)):
        assert every(a) >= every(b) and every(b) >= every(a) and len(every(a)) >= n, (a, b)
    sc, t = ask("Aricept")
    assert "\u201cAricept\u201d is a brand name of donepezil." in t and "the record writes \u201cdonepezil\u201d: the same drug" in t
    # the background drug is never told as the treatment tested
    assert "\u201cAricept\u201d as what the tested treatment was added to" in t
    # one drug's name never brings another's records: names that look or sound alike, and a code two drugs share
    for q in ("Aricin", "Actonel", "Namzarin", "Zolft", "AL101", "2,4-dinitrophenol", "Leqembi", "Kisunla"):
        assert not ask(q)[0]["attempts"], q
    # a drug's opposite, a lone qualifier, a substance and another number are none of them (own checks, 28 Dec 2026)
    kind = lambda q: {a["id"] for a in ((ask(q)[0]["apart"] or {}).get("attempts") or [])}
    assert "DF000000054806" not in kind("NMDA receptor negative allosteric modulator") and "DF000000054806" in kind("NMDA receptor positive allosteric modulator")
    for q in ("positive", "melatonin", "serotonin", "interleukin 17", "XL 999", "GSK3 Parkinson"):
        assert not kind(q) - {a["id"] for a in SEARCH.reader_answer(q)["attempts"]} and "DF000000033951" not in every(q), q
    assert "\u201cmemantine\u201d" not in ask("mementine")[1].split("Not read, but close")[0]


def test_the_attack_read_of_28_dec():
    """a separate reader's 683 questions (28 Dec 2026): each line is one of its faults, by what an agent now gets"""
    def every(q):
        sc = ask(q)[0]
        return {a["id"][-6:] for m in (sc, sc["apart"] or {}) for a in m.get("attempts") or []}
    # a kind of drug beside any condition or drug, in a plural or a full sentence
    for q, want in (("tau antibody PSP", {"017849"}), ("statin COPD", {"030362"}), ("antipsychotics for agitation in dementia", {"034436", "050053"}),
                    ("BACE1 inhibitor MCI", {"055873", "056067"}), ("SSRIs", {"047531", "055388"}), ("SSRI depression", {"047531"}),
                    ("list all failed gamma-secretase inhibitors", {"048307", "048792"}),
                    ("is there any evidence that statins prevent Alzheimer's disease?", {"048113", "055776"}),
                    ("p38 MAPK", {"052866"}), ("TREM2 agonist", {"054030"}), ("GSK3 beta inhibitor", {"050829"}),
                    # a dose beside a drug, and short names of a condition
                    ("azeliragon 5 mg", {"045785", "046658"}), ("gantenerumab vs solanezumab", {"054127"})):
        assert then(every(q)) == want, (q, every(q))
    full = lambda q: {a["id"] for a in SEARCH.reader_answer(q)["attempts"]}       # an answer lists at most 40
    assert full("AD") == full("Alzheimer's disease") and len(then(every("drugs targeting BACE1"))) == 11
    assert {"050053", "054709"} <= every("agitation in Alzheimer's disease")
    assert {"049471", "049568", "056940"} <= every("cholinesterase") and "049374" in every("vaccine")
    assert len(then(every("monoclonal antibody"))) == 19 and len(then(every("monoclonal antibody Alzheimer's"))) == 18
    # near-infrared light is not bright light therapy
    assert then(every("light therapy")) == {"053642", "055679"} and "another name of" not in ask("light therapy")[1]
    # a word cut from its name is not a name or a kind
    for q in ("beta blocker", "vitamin B3", "PPAR alpha agonist", "BACE1 Parkinson", "tau PET", "amyloid PET", "BACE1 expression"):
        assert not then(every(q)), q
    # the drug tested, asked for by a name only the registry gives, is told as the drug tested
    for q in ("lumateperone", "umibecestat", "MK-0249"):
        assert "not named as the treatment tested" not in ask(q)[1], q
    # what was left out of the question is said
    for q, x in (("phase II sorafenib", "phase II"), ("azeliragon 5 mg", "5 mg"), ("ketamine 100mg/ml", "100mg/ml"), ("BACE1 inhibitor phase 3", "phase 3")):
        assert every(q) and f"Not looked for: \u201c{x}\u201d" in ask(q)[1], q
    # and words that end a name stay in it: "failure" and "negative" (the battery, the same night)
    assert every("heart failure") >= {a["id"][-6:] for a in SEARCH.answer_data("heart failure")["attempts"]} and len(then(every("heart failure"))) == 4
    assert len(then(every("chronic heart failure"))) == 4


def test_the_second_attack_read_of_29_dec():
    """a second reader's 715 questions: "none of them also name sepsis" was said while a statin trial in sepsis is held"""
    def both(q):
        sc, t = ask(q)
        return {a["id"][-6:] for m in (sc, sc["apart"] or {}) for a in m.get("attempts") or []}, t
    # a kind that no record here is marked as, beside a name that is held: the name's own records or how many, and what the list covers
    for q in ("statin sepsis", "monoclonal antibody breast cancer", "BACE1 Parkinson"):
        got, t = both(q)
        assert not got and "not marked as that kind do" in t and "so this is not a full count" in t, q
    for q, x in (("BCG vaccine malaria", {"000874"}), ("haloperidol antipsychotic", {"019692"}), ("TAK-559 PPAR agonist", {"007470", "007567", "007664", "007761"})):
        assert then(both(q)[0]) == x, q
    # one word no such record holds does not empty the answer, and is said
    got, t = both("We plan a phase 2 trial of an oral BACE1 inhibitor in prodromal AD, has it been tried?")
    assert len(got) == 11 and "none names \u201coral\u201d in its names, title or summary" in t and "11 name \u201cAlzheimer's disease\u201d" in t and "\u201cphase 2\u201d" in t
    assert both("AD and PSP tau antibody")[0] == {"017849", "046949", "047046", "047143", "052284"}
    # two kinds in one question are both read
    assert len(both("BACE1 inhibitor vs gamma-secretase inhibitor")[0]) == 13 and "Not read" not in both("anti-amyloid and anti-tau antibodies")[1]
    # what was left out is said
    assert "so left out: \u201ccancer\u201d" in both("gamma secretase inhibitors in cancer")[1]
    # short names beside a code, doses in capitals, a drip, a cell type
    for q, x in (("BACE1 AD", 11), ("CNP520 AD", 2), ("BIIB092 PSP", 1), ("AGB101 MCI", 1), ("donepezil 10 MG", 12), ("bapineuzumab IV", 2),
                 ("venetoclax T-cell lymphoma", 1), ("phase 1b/2a crenezumab", 3), ("stage IV melanoma", 4)):
        assert len(then(both(q)[0])) == x, (q, len(then(both(q)[0])))
    assert "19 records name \u201cleukemia\u201d" in both("ALL leukemia")[1]
    assert "MCI-186" in both("MCI-186")[1] and not both("MCI-186")[0] and "056164" not in both("dasatinib ALL")[0]


def test_the_third_read_of_29_dec():
    """a third reader's 320 questions: "none names liver" was said of BACE1 trials stopped over liver tests, and "elenbecestat
    beta-secretase inhibitor" listed two gamma-secretase trials"""
    def both(q):
        sc, t = ask(q)
        return {a["id"][-6:] for m in (sc, sc["apart"] or {}) for a in m.get("attempts") or []}, t
    for q, x in (("BACE inhibitor liver toxicity", {"055873", "056358", "056552"}), ("nicotinic agonist MCI", {"051993"}),
                 ("orexin antagonist agitation AD", {"054612"}), ("anti-tau antibody MCI", {"047046", "052284"}),
                 ("5-HT6 antagonist Parkinson's disease dementia", {"052381"}), ("elenbecestat beta-secretase inhibitor AD", {"046755"}),
                 ("MCI beta-secretase inhibitor", {"055873", "056067"}), ("BI 425809 glycine transporter inhibitor", {"052187"}),
                 ("SSRI treatment AD", {"047531", "055388"}), ("nicotine mild cognitive impairment", {"051993"}), ("seltorexant agitation", {"054612"})):
        assert then(both(q)[0]) == x, (q, both(q)[0])
    assert "in the title or summary" in both("BACE inhibitor liver toxicity")[1] and "Listed: the 3 that name" in both("BACE inhibitor liver toxicity")[1]
    assert "3 records not marked as that kind do" in both("statin sepsis AD")[1]
    for q in ("anti-tau antibody IV", "anti-amyloid antibodies IV in AD"):
        assert "Not looked for: \u201cIV\u201d" in both(q)[1], q
    # whatever a kind's answer says none of its records names is in none of their names, titles or summaries
    text = {r["id"][-6:]: " ".join([r["title"], r["summary"], *(t for t, _ in r["treat"]), *r["cond"]]).casefold() for r in SEARCH.READER}
    for kind in ("BACE1 inhibitor", "anti-amyloid antibody", "5-HT6 antagonist", "anti-tau antibody", "statin", "NMDA antagonist"):
        ids = {a["id"][-6:] for a in SEARCH.of_type(kind)}                 # the records the sentence speaks of
        for w in ("liver", "agitation", "aggression", "memory", "sleep", "sepsis", "dementia", "psychosis", "stroke", "pain", "impairment"):
            if f"none names \u201c{w}\u201d" in both(f"{kind} {w}")[1]:
                assert not [i for i in ids if re.search(rf"\b{w}\b", text[i])], (kind, w)


def test_two_kinds_side_by_side_are_each_read_whole():
    """the gate read of 29 Dec 2026: "BACE inhibitor, anti-amyloid antibody" was read as "inhibitor, anti-amyloid" """
    n = {k: SEARCH.kind_answer(k)["of_kind"] for k in
         ("BACE inhibitor", "gamma-secretase inhibitor", "anti-amyloid antibody", "anti-tau antibody", "cholinesterase inhibitor", "NMDA receptor antagonist",
          "5-HT6 antagonist", "statin", "atypical antipsychotic", "SSRI", "PPAR gamma agonist", "RAGE inhibitor", "OGA inhibitor", "TREM2 agonist")}
    for a in n:
        for b in n:
            for q in (f"{a}, {b}", f"{a} {b}", f"{a} and {b} in Alzheimer's disease"):
                if a != b:
                    assert dict(SEARCH.kind_answer(q)["kinds"]) == {a: n[a], b: n[b]}, q
    # a target no record holds is not swapped for the held one after it
    for x in ("caspase", "mTOR", "PDE4", "CDK5", "HDAC6"):
        for y in ("amyloid", "tau", "BACE1", "NMDA"):
            for q in (f"{x} inhibitor {y}", f"{x} antibody {y} Alzheimer's"):
                assert all(k.split()[0].lower() not in SEARCH.TYPE_WORDS for k, _ in (SEARCH.kind_answer(q) or {"kinds": []})["kinds"]), q
    for q in ("beta-2 agonist", "beta2 agonist asthma", "alpha-4 agonist", "transporter inhibitor", "alpha agonist", "partial agonist"):
        assert SEARCH.kind_answer(q) is None, q
    # a drug's opposite, or another enzyme, is never told as the kind asked for: every held kind that says so, asked without the word
    for k in {k for r in SEARCH._reader_index() for k in [*r["types"], *(x for x, _ in r["_kinds"])]}:
        for w in ("inverse ", "negative ", "kinase "):
            if w in k:
                got = SEARCH.kind_answer(k.replace(w, ""))
                assert not got or all(w.strip() not in a["matched"].split("; it also")[0] for a in got["attempts"]), k
    assert SEARCH.kind_answer("alpha-7 agonist")["of_kind"] == 1 and SEARCH.kind_answer("H3 agonist") is None and SEARCH.kind_answer("glycogen synthase inhibitor") is None
    assert len(SEARCH.kind_answer("oral BACE inhibitors")["attempts"]) == 11
    assert SEARCH.kind_answer("quetiapine atypical antipsychotic")["kinds"][0][0] == "atypical antipsychotic"
    assert "therapeutic vaccine" in SEARCH.kind_answer("AN1792 therapeutic vaccine Alzheimer's")["kinds"][0][0]
    assert "Not looked for" not in ask("bevacizumab stage III/IV melanoma")[1]


def test_a_kind_of_drug_gives_the_records_tagged_with_it_and_no_other():
    """24 Dec 2026 (L-ar-2): an agent asks by drug type; "BACE inhibitor" listed trials of other inhibitors. Records whose text
    merely holds the words are not given: that listing was cut on 7 Dec (L-search-54), built again and cut again on 24 Dec"""
    got = lambda q: {a["id"] for a in ((ask(q)[0]["apart"] or {}).get("attempts") or [])}
    bace = {"DF000000055873", "DF000000055970", "DF000000056067", "DF000000056358", "DF000000056455", "DF000000056552",
            # no tag of their own, found by the drug they tested (L-search-82): lanabecestat, LY3202626, elenbecestat, CNP520
            "DF000000045882", "DF000000046464", "DF000000046561", "DF000000046755", "DF000000046852"}
    for q in ("BACE inhibitor", "BACE-1 inhibitor", "BACE1 inhibition", "beta-secretase inhibitor", "BACE inhibitor early Alzheimer's disease"):
        assert got(q) == bace, q
    assert got("gamma secretase inhibitor") == got("\u03b3-secretase inhibitor") == {"DF000000048307", "DF000000048792"}
    # semorinemab, BIIB092, posdinemab and tilavonemab: by tag or by the drug, never by the record's text (L-search-54)
    assert got("anti-tau antibody Alzheimer's disease") == {"DF000000046949", "DF000000047046", "DF000000047143", "DF000000052284"}
    sc, t = ask("5-HT6 antagonist Alzheimer's disease")
    assert not sc["listed"] and not sc["attempts"] and sc["not_read"] == [] and len(sc["apart"]["attempts"]) == 9
    assert "its tag says \u201c5-HT6 receptor antagonist\u201d" in t and "so this is not a full count" in t
    assert "the search listed no record for these words" not in t
    for q in ("BACE inhibitor Parkinson disease", "tau PET", "liver safety", "inhibitor", "features",
              "inoperable cervical cancer", "stage III sepsis", "EGFR inhibitor lung cancer"):
        assert not got(q) or ask(q)[0]["apart"]["kind"] == "named", q
    # a kind inside a longer question: its records are counted and pointed to, and the other name's are not listed in their place
    for q, kind, n in (("OGA inhibitor Parkinson disease", "OGA inhibitor", 1), ("BACE1 inhibition slows cognitive decline", "BACE1 inhibition", 11)):
        sc, t = ask(q)
        assert not sc["attempts"] and not sc["apart"] and f"{n} record" in t and f"\u201c{kind}\u201d, {n} record" in t and "Search each name alone" in t, q
    assert "Counts against the claim it tested: unclear." in ask("bapineuzumab")[1]


def test_part_of_a_name_with_its_head_word_is_one_name_held_or_not():
    """L-search-55 (7 Dec 2026: "breast infection" gave breast cancer trials) was live again in the connector until 24 Dec:
    "oral cancer" listed trials of oral tablets"""
    for q in ("oral cancer", "breast infection", "brain stem cell therapy", "sinus infection"):
        sc, _ = ask(q)
        assert not sc["attempts"] and not sc["apart"] and any(w.split()[-1] in SEARCH.HEADS for w in sc["not_read"]), q
    assert ask("lung cancer")[0]["listed"] and ask("ancrod stroke disease")[0]["listed"]


def test_a_word_not_read_never_lists_the_whole_field():
    """24 Dec 2026: "semaglutide Alzheimer's disease" listed every Alzheimer's record, for the other name only"""
    sc, t = ask("zolmitriptan Alzheimer's disease")
    assert not sc["listed"] and not sc["attempts"] and "Not read: \u201czolmitriptan\u201d" in t and "- DF" not in t
    assert "too many to be an answer" in t and "deepfind_read_field" in t
    # a letter or digit on its own names nothing, and what it follows is not that name without it
    assert ask("ZQ-1 antibody")[0]["read"] == [] and "vitamin" not in ask("vitamin E Alzheimer")[0]["read"]


def test_a_long_answer_is_a_line_each_and_says_what_it_leaves_out():
    sc, t = ask("Alzheimer's disease")
    lines = [x for x in t.split("\n") if x.startswith("- DF")]
    n = len(SEARCH.answer_data("Alzheimer's disease")["attempts"])
    assert n > MCP.MOST_LISTED and len(sc["attempts"]) == MCP.MOST_LISTED and sc["not_shown"] == n - MCP.MOST_LISTED
    assert f"{sc['not_shown']} more records are not shown here" in t and len(lines) <= MCP.MOST_LISTED + 5
    assert len(ask("solanezumab")[1]) < 4500


def test_the_alzheimers_list_holds_every_record_the_search_finds(monkeypatch):
    """24 Dec 2026: one read at the start of a loop; the tool gives the site's own file"""
    import build
    assert MCP.FIELDS == build.FIELDS
    f = ROOT / "public" / "fields" / "alzheimers-disease.txt"
    if not f.is_file():
        import pytest
        pytest.skip("no built site here")
    text = f.read_text(encoding="utf-8")
    rows = {x.split(" | ")[0]: x for x in text.split("\n") if x.startswith("DF")}
    found = SEARCH.reader_answer("Alzheimer's disease")["attempts"]
    assert set(rows) == {a["id"] for a in found if a["source"] == "ClinicalTrials.gov"}
    papers = (ROOT / "public" / "fields" / "alzheimers-papers.txt").read_text(encoding="utf-8")      # the studies have a list of their own
    assert set(re.findall(r"^DF\d{12}", papers, re.M)) == {a["id"] for a in found if a["source"] == "PubMed Central"}
    for i, line in rows.items():
        assert SEARCH.ATTEMPTS[i]["summary"] in line and line.split(" | ")[2].split(" (")[0] in ("yes", "no", "unclear")
        assert ("known problem" in line.split(" | ")[2]) == SEARCH.ATTEMPTS[i]["known"]
    assert "a drug missing here may have been tried" in text

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return text.encode()
    monkeypatch.setattr(MCP.urllib.request, "urlopen", lambda url, timeout: R())
    out = MCP.call_tool("deepfind_read_field", {"field": "alzheimers-disease"})["content"][0]["text"]
    assert out.startswith("# DeepFind: every record naming Alzheimer's disease") and MCP.SHORT in out
    assert MCP.call_tool("deepfind_read_field", {"field": "cancer"})["isError"]
    # 26 Dec 2026: too long for one answer in a live run of the plugin, so it comes in parts that lose no record
    n = int(out.split("Part 1 of ")[1].split(" ")[0])
    parts = [MCP.call_tool("deepfind_read_field", {"field": "alzheimers-disease", "part": k})["content"][0]["text"] for k in range(1, n + 1)]
    assert n > 1 and parts[0] == out and all(len(p) < MCP.PART + 4000 for p in parts)
    assert [x for p in parts for x in p.split("\n") if x.startswith("DF")] == [x for x in text.split("\n") if x.startswith("DF")]
    assert all(f"again with part {k + 1}" in parts[k - 1] for k in range(1, n)) and "This is the last part" in parts[-1]
    for bad in (0, n + 1, "2", True, None):
        assert MCP.call_tool("deepfind_read_field", {"field": "alzheimers-disease", "part": bad})["isError"], bad


def test_a_second_record_gives_the_rules_in_short_and_loses_nothing_of_the_record(monkeypatch):
    """26 Dec 2026, a live run of the plugin: every record opened repeated the same long rules"""
    d = {"record": {"id": "DF000000000389", "url": "https://deepfind.com/r/DF000000000389", "version": 1, "status": "active", "summary": "S.",
                    "claim": "C.", "counts_against_claim": "yes", "source": {"name": "ClinicalTrials.gov"}}, "current_version": 1,
         "known_problems": [{"says": "A problem."}], "answer_note": "A note.", "cite_this_version": "Cite me."}
    monkeypatch.setattr(MCP, "get_record", lambda i: d)
    said = lambda **k: MCP.call_tool("deepfind_get_record", {"id": "DF000000000389", **k})["content"][0]["text"]
    full, short = said(), said(rules_given=True)
    assert MCP.ANSWERING in full and full == said(rules_given="yes") and MCP.ANSWERING not in short
    assert short.endswith(MCP.RECORD_SHORT) and full.startswith(short[:-len(MCP.RECORD_SHORT)]) and "Cite me." in short
    assert "A problem." in short and "A note." in short and len(MCP.RECORD_SHORT) < len(full) / 4


def test_a_records_own_words_on_size_are_not_refused():
    """27 Dec 2026, a live run of the plugin: "the small sample", quoted from DF000000053157, was refused"""
    import os
    import importlib.util as iu
    spec = iu.spec_from_file_location("checker_alone", os.path.join(os.path.dirname(MCP.__file__), "checker.py"))
    checker = iu.module_from_spec(spec)
    spec.loader.exec_module(checker)
    d = {"record": {"status": "active", "outcome": {"description": "due most likely to the small sample and the short treatment"}}}
    kinds = lambda t: [x["kind"] for x in checker.check("From DeepFind:\n" + t + " (DF000000053157).", lambda i: d)["problems"]]
    assert kinds("It says \"most likely to the small sample and the short treatment\"") == [] and kinds("The small trial ended") == ["size_not_in_the_records"]


def test_every_question_about_a_method_reaches_the_methods_list(monkeypatch):
    """27 Dec 2026: asked "is the keep trying models until one wins thing a documented problem", a chat went to the papers alone;
    DF000000043457 is that problem. Its tags are not the words people use, and "one" listed cancer trials"""
    monkeypatch.setattr(MCP, "known", lambda: {})
    ask = lambda q: MCP.call_tool("deepfind_search", {"names": q})
    for q in ("trying models until one wins", "logistic regression", "data leakage", "APOE genotype", "model selection"):
        r = ask(q)
        assert MCP.METHOD_HINT in r["content"][0]["text"] and r["structuredContent"]["method_hint"], q
    assert not ask("trying models until one wins")["structuredContent"]["listed"]
    assert MCP.METHOD_HINT not in ask("solanezumab")["content"][0]["text"]
    for q in ("Alzheimer's disease cerebrospinal fluid biomarker", "amyloid PET", "tau PET", "APOE genotype", "MRI brain volume dementia"):
        assert MCP.FIELD_HINT in ask(q)["content"][0]["text"], q
    assert MCP.FIELD_HINT not in ask("logistic regression")["content"][0]["text"]
    for w in ("one casual sentence", "documented", "training or choosing models", "software-and-methods"): assert w in MCP.INSTRUCTIONS, w


def test_the_methods_list_holds_every_active_record_that_is_not_a_trial():
    import pytest
    f = ROOT / "public" / "fields" / "software-and-methods.txt"
    if not f.is_file():
        pytest.skip("no built site here")
    rows = {x.split(" | ")[0]: x for x in f.read_text(encoding="utf-8").split("\n") if x.startswith("DF")}
    want = {i for i, a in SEARCH.ATTEMPTS.items() if a.get("source") not in (None, "ClinicalTrials.gov")} or {x["id"] for x in SEARCH.READER if x["source"] == "Null Registry"}
    assert set(rows) == want and "DF000000043457" in rows and "DF000000043263" not in rows      # the second is withdrawn
    alz = (ROOT / "public" / "fields" / "alzheimers-disease.txt").read_text(encoding="utf-8").split("\n")
    tests = [x for x in alz if "[imaging test, not a treatment]" in x]
    assert tests and all("SPECT" in x or "PET" in x for x in tests)


def test_the_persons_own_answer_may_come_first_and_their_words_are_not_outside_knowledge(monkeypatch):
    """27 Dec 2026: the result of a run stood under the records, and "APOE", a word of the question, was refused in the reading"""
    rec = {"record": {"id": "DF000000002135", "status": "active", "summary": "A phase 3 trial of ancrod was terminated."}}
    monkeypatch.setattr(MCP, "get_record", lambda rid: rec)
    kinds = lambda a, **k: [p["kind"] for p in MCP.call_tool("deepfind_check_answer", {"answer": a, **k})["structuredContent"]["problems"]]
    body = "From DeepFind:\n- A phase 3 trial of ancrod was terminated (DF000000002135).\n\nRead from DeepFind by this model (may be wrong):\n- It does not bear on APOE."
    assert kinds(body) == ["outside_term_in_reading"] and kinds(body, question="does APOE help?") == []
    q = {"question": "does APOE help?"}
    assert kinds("**Answer:** No, in these 333 people.\n\n" + body, **q) == []
    assert kinds("No, in these 333 people.\n\n" + body, **q) == ["text_before_from_deepfind"]
    assert kinds("Answer: No (DF000000002135).\n\n" + body, **q) == ["text_before_from_deepfind"]
