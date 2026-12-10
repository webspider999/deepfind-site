"""The search (Day 11, the exact-name design, 7 Dec 2026): a damage for each guard in check_site.check_search, run on the
search module in memory, so each costs about a second and the suite stays short on CI (L-check-48, L-check-52).

Each damage breaks one thing a rule in api/search.py's rules() promises, and the check must name it. A damage the check
does not catch is a guard missing (L-check-54: a damage that changes no answer is not a test, so each one asserts first
that the answer it targets did change)."""
import copy
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import check_site  # noqa: E402

STORE, OUT = ROOT / "_records", ROOT / "public"
needs_build = pytest.mark.skipif(not (STORE / "records").is_dir() or not (OUT / "names.json").is_file(),
                                 reason="run build.sh first: it fetches the store and builds the site")


def fresh():
    spec = importlib.util.spec_from_file_location("deepfind_search_damaged", ROOT / "api" / "search.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def caught(m, words: str) -> list:
    errs = check_site.check_search(STORE, OUT, smod=m)
    hits = [e for e in errs if words in e]
    assert hits, f"the check missed the damage (it said: {errs[:3]})"
    return hits


@needs_build
def test_the_undamaged_search_passes_its_check():
    assert check_site.check_search(STORE, OUT) == []


@needs_build
def test_rules_and_tests_are_one_for_one():
    m = fresh()
    assert sorted(i for i, _ in m.rules()) == sorted(check_site.rule_tests(m, []))


@needs_build
def test_damage_conditions_not_read():                       # rules() "names"
    m = fresh()
    keep = m.read

    def read(q, with_near=True, spell=True):
        r = keep(q, with_near, spell)
        r["groups"] = {g: v for g, v in r["groups"].items() if all(m.NAMES[n]["kind"] != "condition" for n in g)}
        return r
    m.read = read
    assert not m.read("Hepatocellular Carcinoma", False)["groups"]
    caught(m, "lists [], not its attempts")


@needs_build
def test_damage_pairs_across_two_attempts():                  # rules() "lists": one tested and one condition of ONE attempt
    m = fresh()
    keep = m.read

    def read(q, with_near=True, spell=True):
        r = keep(q, with_near, spell)
        for g in list(r["groups"]):
            if len(g) == 2:
                r["groups"][g] = set(m.NAMES[g[0]]["ids"]) | set(m.NAMES[g[1]]["ids"])
        return r
    m.read = read
    caught(m, "which do not hold both")


@needs_build
def test_damage_a_question_word_dropped():                    # rules() "words"
    m = fresh()
    keep = m._covered
    m._covered = lambda words, segs, cond_start: "has" not in words and keep(words, segs, cond_start)
    assert not m.read("has Sorafenib has", False)["groups"]
    caught(m, "'has' around")


@needs_build
def test_damage_the_word_list_changed_in_the_code_only():    # the docs print the word list the code reads
    m = fresh()
    m.QUESTION_WORDS = tuple(w for w in m.QUESTION_WORDS if w != "has")
    caught(m, "does not print the search's rule 'Around the names")


@needs_build
def test_damage_a_relation_word_set_aside():                  # rules() "other": "after" must stop the listing
    m = fresh()
    m.QUESTION_WORDS = m.QUESTION_WORDS + ("after",)
    assert m.read("HCC after Sorafenib", False)["groups"] == {} and m.read("Sorafenib after", False)["groups"]
    caught(m, "though 'after' is not read")


@needs_build
def test_damage_a_sign_dropped():                             # rules() "signs" (A-108-F5: a sign dropped unsaid)
    m = fresh()
    m.SEPARATORS = m.SEPARATORS + "+"
    assert m.read("Sorafenib +", False)["groups"]
    caught(m, "though the sign is in no name")


@needs_build
def test_damage_marks_read_as_letters():                      # rules() "signs": NFKC spells ™ as TM (L-search-28)
    m = fresh()
    m.DROPPED_MARKS = ""
    caught(m, "™' lists other attempts")


@needs_build
def test_damage_bracket_forms_missing():                      # rules() "forms"
    m = fresh()
    names = copy.deepcopy(m.NAMES)
    for n in names:
        n["forms"] = n["forms"][:1]
    m.load(names, m.ATTEMPTS)
    caught(m, "a form of")


@needs_build
def test_damage_a_yes():                                      # rules() "never"
    m = fresh()
    keep = m.headline
    m.headline = lambda g, ids: "Yes. " + keep(g, ids)
    caught(m, "answers 'Yes.")


@needs_build
def test_damage_near_shows_names_without_the_words():         # rules() "near"
    m = fresh()
    keep = m.near
    m.near = lambda words, exclude=frozenset(): keep(words, exclude) + [0, 1, 2]
    caught(m, "which holds none of its words")


@needs_build
def test_damage_ids_searched_as_words():                      # rules() "ids" (request 49)
    m = fresh()
    m.ID_SHAPE = check_site.re.compile(r"(?!x)x")
    caught(m, "not a redirect to the lookup")


@needs_build
def test_damage_no_cut():                                     # rules() "cut"
    m = fresh()
    m.MAX_CHARS = 10 ** 6
    m.rules = fresh().rules                                    # the sentence still says 300
    caught(m, "is not read to")


@needs_build
def test_damage_any_word_read():                              # the battery: nothing listed unless every word is read
    m = fresh()
    m._covered = lambda words, segs, cond_start: True
    assert m.read("HCC after Sorafenib", False)["groups"]
    caught(m, "is in none of the names it read")


@needs_build
def test_damage_a_count_off_by_one():                         # the battery: every headline's count is its rows
    m = fresh()
    keep = m.headline
    m.headline = lambda g, ids: keep(g, set(ids) | {"DF000000000000"})
    caught(m, "over")


@needs_build
def test_damage_a_rule_reworded_in_the_code_only():           # the docs print the rules as the code writes them
    m = fresh()
    keep = m.rules
    m.rules = lambda: [(i, s + " Also it reads synonyms.") for i, s in keep()]
    caught(m, "does not print the search's rule")


@needs_build
def test_damage_a_name_held_by_a_record_that_does_not_write_it():
    m = fresh()
    names = copy.deepcopy(m.NAMES)
    target = next(n for n in names if n["kind"] == "tested")
    other = next(i for i in m.ATTEMPTS if i not in target["ids"])
    target["ids"] = sorted(target["ids"] + [other])
    m.load(names, m.ATTEMPTS)
    caught(m, "whose claim and conditions do not write it")


# The fix round after A-109 (7 Dec 2026, night): a damage for each new guard


def _add_name(m, name, kind, rid):
    names = copy.deepcopy(m.NAMES)
    names.append({"name": name, "kind": kind, "written": [name], "forms": [list(f) for f in m.forms(name)], "ids": [rid]})
    m.load(names, m.ATTEMPTS)


@needs_build
def test_damage_a_status_read_beside_its_opposite():          # rules() "conditions" (A-109-1)
    m = fresh()
    _add_name(m, "Estrogen Receptor Positive", "condition", "DF000000015230")
    caught(m, "though its registry also lists")


@needs_build
def test_damage_a_harm_read_as_a_condition():                  # rules() "conditions" (A-109-3)
    m = fresh()
    _add_name(m, "Toxicity", "condition", "DF000000005239")
    caught(m, "a harm of what it tested")


@needs_build
def test_damage_a_listing_without_its_caveat():                # rules() "partial" (A-109-5)
    m = fresh()
    keep = m.answer_data

    def answer_data(q, r=None):
        d = keep(q, r)
        d["partial"] = None
        return d
    m.answer_data = answer_data
    caught(m, "without saying the listing may be a part")


@needs_build
def test_damage_a_joiner_dropped():                            # rules() "signs" (A-110: TAK-875 is TAK 875)
    m = fresh()
    keep = m.tokens
    m.tokens = lambda s: keep(s.replace("-", ""))
    assert not m.read("TAK-875", False)["groups"]
    caught(m, "TAK-875")


@needs_build
def test_damage_an_id_sent_with_an_ending_added():             # rules() "ids" (A-110-4: as typed)
    m = fresh()
    keep = m.respond

    def respond(p):
        st, hd, b = keep(p)
        if st == 302 and p.startswith("/search.json"):
            hd = dict(hd, Location=hd["Location"] + ".json")
        return st, hd, b
    m.respond = respond
    caught(m, "not sent to the lookup as it was typed")


@needs_build
def test_damage_the_data_without_the_known_problem_mark():     # the page and the data say the same (A-109-10)
    m = fresh()
    keep = m.answer_data

    def answer_data(q, r=None):
        d = keep(q, r)
        for a in d["attempts"]:
            a["known_problem"] = False
        return d
    m.answer_data = answer_data
    caught(m, "known problem differs between the page and the data")


@needs_build
def test_damage_the_population_words_said_unread():            # rules() "other" (A-109-7)
    m = fresh()
    keep = m.read

    def read(q, with_near=True, spell=True):
        r = keep(q, with_near, spell)
        if not r["groups"]:
            r["unread"] = r["unread"] + [w for w in r["words"] if w in m.POPULATION_WORDS]
        return r
    m.read = read
    caught(m, "before 'with', which the word list reads")


@needs_build
def test_damage_the_page_says_its_own_reason():                # the page and the data say the same (A-109-8)
    m = fresh()
    keep = m.answer_data

    def answer_data(q, r=None):
        d = keep(q, r)
        if d["why_none"]:
            d["why_none"] = "No attempt of this yet."
        return d
    m.answer_data = answer_data
    caught(m, "is not the rule's")


@needs_build
def test_damage_question_words_said_to_be_in_names():          # rules() "other" (A-110-5)
    m = fresh()
    keep = m.not_listed
    m.not_listed = lambda d: keep(d) if d["not_read"] else "Each word typed is in a name. " + keep(d)
    caught(m, "though they are question words")


@needs_build
def test_damage_near_shows_names_of_the_attempts_listed():     # rules() "near" (A-110-1)
    m = fresh()
    keep = m.near

    def near(words, exclude=frozenset()):
        listed = {i for n in exclude for i in m.NAMES[n]["ids"]}
        return keep(words, exclude) + [n for n, nm in enumerate(m.NAMES) if n not in exclude and listed & set(nm["ids"])]
    m.near = near
    caught(m, "which holds none of its words")


@needs_build
def test_damage_a_single_sign_taken_as_a_run():                # rules() "near" (A-111-1: any single character)
    m = fresh()
    keep = m.near

    def near(words, exclude=frozenset()):
        extra = [n for n, nm in enumerate(m.NAMES) if any("%" in f for f in nm["forms"])] if "%" in words else []
        return keep(words, exclude) + [n for n in extra if n not in exclude]
    m.near = near
    assert m.read("%")["near"]
    caught(m, "through a single character on its own")
