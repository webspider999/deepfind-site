"""DeepFind as a connector: an MCP server at /mcp, for any AI assistant or agent (Day 19, 19 Dec 2026).

Web, 19 Dec 2026: "the mcp app needs to get built, search index should not include private records and only issued
records and it should be able to reach on the web ... connect to anyone for now". So it reads only what deepfind.com
serves: the site's own exact-name search (api/search.py, the same code as /search) and each issued record's
/r/<ID>/with-notes.json. No key, no account; nothing is written; deposits come later.

Tools
  deepfind_search(question)   has this been tried? The question is read as /search reads it: names as DeepFind's
                              records write them (what was tested, what it was added to or compared with, a condition)
  deepfind_get_record(id)     one issued record, with any known problem found since it was issued
Both show DeepFind's own wording in a card where the AI app can draw one (MCP Apps, ui://deepfind/card.html), and give
the same as text and data where it cannot.

Streamable HTTP, stateless: every request is one JSON-RPC message in a POST, answered with one JSON body (no sessions, no
server-sent events). Standard library only, like the site's other functions; it loads api/search.py from beside it.
"""
import importlib.util
import threading
import json
import os
import re
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("DEEPFIND_SITE", "https://deepfind.com")       # where issued records are read from
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")               # MCP revisions this answers, newest first
UI_URI = "ui://deepfind/card-2.html"         # a new address for a new card: apps keep the card they read under an address
UI_OLD = "ui://deepfind/card.html"            # tool lists read before 22 Dec 2026 name it; it is answered with the same card
PLUGIN = "0.2.13"                              # the current version of DeepFind's plugin for Claude Code (Web, 22 Dec 2026)
UI_MIME = "text/html;profile=mcp-app"
ID = re.compile(r"(?i)^\s*(df\d{12})\s*$")
MAX_BODY = 64_000

# The licence, as each record states it (record_licence CC-BY-4.0): all three of CC BY's conditions (connector read 1)
LICENCE = ("Records are CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/): anyone may share and adapt them, "
           "commercial use included, provided they credit each record by its DeepFind ID and link "
           "(https://deepfind.com/r/<ID>), link the licence and say if they changed it. Sharing a record without that "
           "credit breaks the licence. Content taken from a source stays under that source's terms.")
# 20 Dec 2026 (L-site-null-3): the store now also holds Null Registry records, which the search does not read yet
WHAT = ("So far DeepFind's records are clinical trials registered on ClinicalTrials.gov, most of them stopped early, "
        "each with the reason given, and some that ran to a result and did not find the effect they tested for, or did harm; published studies on Alzheimer's disease, in people, animals and cells, that did not bear out what they tested, each written from the paper's full text; and a few software and machine-learning dead ends from the Null "
        "Registry, a public log of failed approaches.")
# 20 Dec 2026 (release gate A2): asked about DeepFind, a model said "a drug that worked would never show up there".
# A trial is stopped for many reasons; the model may say what records state, never what DeepFind would or would not hold.
WHY_STOPPED = ("A trial is stopped early for many reasons, among them money, slow enrolment, logistics, a sponsor's "
               "decision, safety and lack of effect; each trial record gives the reason its registry states.")
# 20 Dec 2026 (pipeline run 50676887900, graded blind): answers filled in a word a record cuts with "…" (HbA1c), called
# trials "small" with no size given, made a listed drug the "comparison group", turned "Futility" into "the drug wasn't
# working", answered "did it fail?" with "Yes.", and gave outside knowledge as the search's (an earlier WHY_STOPPED line,
# "many of these trials never tested whether the treatment works", led to "it wasn't designed to test whether the drug
# works"). Each is a claim the record does not make.
# Web, 20 Dec 2026, 18:10: "it specifies what comes from deepfind and what doesn't ... if it's giving a size it says not
# from deepfind. Miscopied quotes need to be fixed, general knowledge should say not from deepfind."
# 20 Dec 2026 (pipeline run 50693199924): marked inline, outside knowledge was still unmarked in a third of answers (a
# drug's class, a brand's generic name, a reading of what a stop implies); two labelled parts are kept apart reliably
# Web, 20 Dec 2026, 19:42 (pipeline run 50697003864): a comparison with the person's plan stood under From DeepFind
# ("it should be something like uses deepfind info but made by your model so may include hallucinations"); a wrong
# account of why a record matched; "the registry stopped both"; "DeepFind has no record of this". All four must go.
ANSWERING = ("When you answer from records, give your answer in up to three parts, in this order. "
             "\"From DeepFind:\" only what the records state, each statement with its record's ID, close to the "
             "record's words. "
             "\"Read from DeepFind by this model (may be wrong):\" anything you work out from the records that no record "
             "states: a comparison with the person's plan or question, what the records add up to, why a stop may "
             "matter. "
             "\"Not from DeepFind:\" everything else you add: a trial's size when the record does not give it, a drug's "
             "class, mechanism or other names, what a stop reason usually means, what a paper found, what a registry or "
             "its posted results may hold beyond the record. Anything from outside DeepFind goes there even when you use "
             "it in your own reading. "
             "When there is more to the answer than the records (published papers, or a run, an analysis or a plan of yours), give it first, "
             "short, under \"Answer:\", each paper with its link and nothing in that part taken from DeepFind. Otherwise begin the answer with \"From DeepFind:\" and put nothing before it. Leave out a part you have nothing "
             "for. Do not suggest what to try instead (another dose, population, design or combination) unless a "
             "record's own advice says it, given with its ID. "
             # Web, 22 Dec 2026, 09:56: the researcher's own agent plans the next experiment, never as DeepFind's
             "The one exception is DeepFind's plugin for Claude Code: there the person's own agent may propose its next "
             "experiment in a part headed as not from DeepFind, which is not sent to the hallucination checker. "
             "Why a record was listed is only what its \"Matched:\" line says; do not give another reason. "
             "A registry does not stop a trial: it records that the trial was stopped and the reason given. "
             "Say what a search listed (\"the search for <the words> listed 2 records\"), never what DeepFind has or "
             "has not got on a question (\"DeepFind has one record on this\", \"DeepFind has no record of this\"); count "
             "your searches and records only from the tool results. "
             "Put quotation marks only around words copied character for character from a tool result, and say "
             "which part of the record they come from; if you cannot copy them exactly, or they are DeepFind's own "
             "words about a record, say it in your own words without quotation marks. Give a stop reason in the record's "
             "own words, and do not turn it into a result (\"did not work\", \"missed its outcome\") unless the record "
             "states one. Do not complete a word or a phrase the record cuts with \"…\"; say it is cut. Do not "
             "describe a trial's size, arms, design, purpose or population beyond what the record and its registry "
             "arms state, except under \"Not from DeepFind:\". Answer about the attempts, not the treatment: \"two "
             "phase 3 trials of ancrod in stroke were stopped for futility\", not \"yes, it failed\". Do not say "
             "whether a stop came from the trial's own results unless its reason says so. Give a known problem in its "
             "own words, for the record it is listed under.")
# Web, 20 Dec 2026, 21:40: the hallucination checker
CHECK = ("Before you give an answer that draws on DeepFind, send it in full to deepfind_check_answer and fix every problem it "
         "lists; send the fixed answer again, and give only an answer it returns no problem for, with nothing added "
         "after the check.")
# 20 Dec 2026 (pipeline run 50678637340): three answers named a "metformin alone" group for TAK-559 trials, from the
# listed interventions and the title; a trial record lists what was given, never which group got what
NO_ARMS = ("Arms: neither this record nor its registry entry as DeepFind read it lists the trial's arms; do not name "
           "a comparison or control group.")


def arms_line(d: dict) -> str:
    """the registry's arms when the store has them (20 Dec 2026, pipeline run 50680307423), else NO_ARMS"""
    arms = d.get("registry_arms") or []
    if not arms:
        return NO_ARMS
    return ("Arms, as its registry entry lists them (the registry's words, not part of the record): "
            + "; ".join(f"{a['label']} ({a['type'] or 'type not given'}): {', '.join(a['interventions']) or 'nothing listed'}"
                        for a in arms) + ".")
HOLDS_ONLY = ("Say only what a listed record states. Do not say what kinds of attempt DeepFind would or would not hold, "
              "what lies outside it, or what its having or lacking a record implies about a treatment, beyond these "
              "instructions. When a search lists nothing, say that the search listed nothing for those words, not that "
              "DeepFind has nothing on the question.")
# 20 Dec 2026 (release gate A1, runs 50674383591): in a claude.ai-shaped test the model loaded DeepFind's tools, then
# searched the web instead for well-known trials ("Has ancrod been tried for stroke?" 0/2). Say when to use it, first.
WHEN = ("Use DeepFind for questions such as: has this been tried, and on what; did it fail, and why; why was this trial "
        "stopped; are there negative results; is this a known dead end; and, before you plan, propose or run an "
        "experiment or a trial, whether it was already tried and did not work. A person asking in one casual sentence, who "
        "does not name DeepFind, is asking just that: \"can you test whether …\", \"help me plan …\", \"is this a documented "
        "problem or folklore\". It holds for ways of analysing data and training or choosing models as for drugs. Call deepfind_search for these before "
        "searching the web, also for a trial you think you know: a record gives the source's own words on what was "
        "tested and why it stopped, which a news story or an abstract often leaves out. Then use other tools for what "
        "DeepFind does not hold, such as published results.")
# 20 Dec 2026 (release gate A3): the reading notes spoke of every record as a trial; a Null Registry record is not one
READING = ("A record reports one attempt: what was tried, on what, and what happened. Whether it counts against the claim "
           "it tested is about that attempt alone, not a verdict on what was tried; one attempt does not settle a "
           "question. A record holds for what was tested, as tested, nothing wider. Before relying on a record, read all "
           "of it, including any known problem or answer note, not only its first line. Cite an ID exactly as written; "
           "never shorten, renumber or invent one. When no attempt is listed, that does not mean a treatment or an "
           "approach is safe, works, or was never tried: DeepFind holds only what it has issued so far.")
READING_SOURCE = {
    "ClinicalTrials.gov": ("A trial stopped early has not by that shown that a treatment fails: read why it stopped. A trial that ran to a "
                           "result speaks only for the dose, time and people it tested, and some do not settle their claim: read "
                           "whether it counts against it. "
                           + WHY_STOPPED),
    "PubMed Central": ("A record of a published study was written by an AI model from the paper's full text and checked by another: it "
                       "speaks for that study's animals, cells or people, as tested. Say which: a result in mice or cells says "
                       "nothing of patients. Many papers report several results; the record is of one of them, so open the paper "
                       "before saying what the paper as a whole found."),
    "Null Registry": ("A Null Registry record is its author's own signed entry, checked by nobody else: it says the "
                      "approach failed in the setup the author describes, and how far the author judges it to hold."),
}


def reading_for(sources) -> str:
    """READING, then a note for each source among the records shown, in a fixed order"""
    return " ".join([READING] + [READING_SOURCE[k] for k in READING_SOURCE if k in set(sources)])


CARD_NOTE = ("One record is one attempt, not a verdict on what was tried. Records are CC BY 4.0: credit each by its "
             "DeepFind ID and link when you share it, link the licence and say if you changed it. Content taken from a "
             "source stays under that source's terms.")
# 24 Dec 2026 (L-ar-3): every search answer carried all of the above, about 1,000 tokens, and a research loop searches
# hundreds of times. The rules in full are in the instructions and in every record; a search answer gives them in short.
SHORT = ("How to answer: under \"From DeepFind:\", only what a listed record states, each statement with its ID copied "
         "exactly; under \"Read from DeepFind by this model (may be wrong):\", what you work out from the records; under "
         "\"Not from DeepFind:\", everything else. Open a record with deepfind_get_record before you rely on it: this list "
         "gives only its first line, and the record gives the rules in full and any known problem. A record is one "
         "attempt, not a verdict. Say what a search listed, never what DeepFind has or has not got. No record listed does not mean "
         "a treatment or an approach is safe, works, or was never tried. Records are CC BY 4.0: credit each by its ID and link.")
RECORD_SHORT = ("The rules for answering, given in full with an earlier record, hold here too: only what the record states under "
                "\"From DeepFind:\", with its ID; what you work out under \"Read from DeepFind by this model (may be wrong):\"; everything "
                "else under \"Not from DeepFind:\"; quotation marks only around words copied exactly; no route it does not itself advise. "
                "One attempt, not a verdict. If you do not have those rules, open this record again without rules_given. "
                "Records are CC BY 4.0: credit each by its ID and link.")
FULL_LIST = 12          # up to this many records each in full; more, one line each
MOST_LISTED = 40        # and never more than this in one answer: the rest are counted
UNREAD_LISTED = 10      # when a word was not read, more records than this for the other names are counted, not listed
PART = 20000            # 26 Dec 2026: the Alzheimer's list, 43,000 characters, was too long for one answer in a live run
FIELDS = {"alzheimers-disease": "Alzheimer's disease",
          "software-and-methods": "software, data analysis and machine learning",
          "alzheimers-papers": "published studies on Alzheimer's disease"}      # build.FIELDS: one file each at /fields/<name>.txt
FIELD_HINT = ("Every trial record naming Alzheimer's disease is in one list: call deepfind_read_field with "
              "\"alzheimers-disease\", read every part it says there is, once, and look there for the drugs of a kind you know; many records do not say "
              "the kind. Published studies are found by search, by the protein, gene, model or method; \"alzheimers-papers\" lists "
              "them all, a long list, for when a search does not settle it.")
# words of the field that name no treatment or condition: with one, a search that lists nothing points to the field's list (27 Dec
# 2026: "amyloid PET", "tau PET", "SPECT" and "APOE" listed nothing and said nothing of the list that holds two tracer trials)
ALZ_WORDS = set("alzheimer alzheimers dementia amyloid abeta tau ptau apoe tangles plaques florbetapir florbetaben flutemetamol flortaucipir pib "
                "hippocampal hippocampus mmse adni oasis cognitive memory cerebrospinal csf spect pet".split())
METHOD_HINT = ("The words for a method are often not a record's tags: every record on software, data analysis and machine learning is "
               "in one short list. For a question about a way of analysing data, training or choosing a model, or building software, "
               "call deepfind_read_field with \"software-and-methods\" before you say a search listed nothing.")
INSTRUCTIONS = ("DeepFind is a library of failed attempts: what was tried, on what, and what happened, each from its "
                "source. " + WHEN + " " + WHAT + " " + WHY_STOPPED + " Call deepfind_search with the names in "
                "question: a treatment, a condition, or for another field the approach's own words (\"sorafenib breast "
                "cancer\", \"ancrod acute ischemic stroke\", \"SQLite NFS\"). It finds the names DeepFind holds in what "
                "you give, says which words it did not read, and lists the records that hold every name it read, each "
                "with how it matched. For work on Alzheimer's disease, call deepfind_read_field at the start, every part once: it lists "
                "every trial record in that field, a line each; search by name for published studies (\"alzheimers-papers\" lists them all). For a question about data analysis, machine learning or software, call it "
                "with \"software-and-methods\": a short list. Say an attempt exists only when a search lists it with its ID, "
                "and open it with deepfind_get_record before you rely on it. " + HOLDS_ONLY + " " + ANSWERING + " "
                + CHECK + " "
                + reading_for(READING_SOURCE) + " " + LICENCE)
SITE_WORDS = (("Every name is at /names.", "Every name is at https://deepfind.com/names."),)
_search = None


# 21 Dec 2026 (the plugin's first run in Claude Code): the loaders set the module before it had finished loading, so a
# second call arriving during a cold start found it half-built ("no attribute 'answer_data'") and the request failed
# (502). 11 of 12 simultaneous first calls failed. Load under a lock and publish only a finished module.
_load_lock = threading.Lock()


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def search():
    """api/search.py, the code /search runs, with the index build.py wrote into it"""
    global _search
    if _search is None:
        with _load_lock:
            if _search is None:
                _search = _load("deepfind_search_fn", "search.py")
    return _search


_checker = None


def checker():
    """api/checker.py, the hallucination checker (Web, 20 Dec 2026, 21:40)"""
    global _checker
    if _checker is None:
        with _load_lock:
            if _checker is None:
                _checker = _load("deepfind_checker", "checker.py")
    return _checker


UI_META = {"ui": {"resourceUri": UI_URI}}
TOOLS = [
    {"name": "deepfind_search",
     "title": "Has it been tried? Failed attempts by name",
     "description": ("Has this been tried, did it fail, and why? Use it when someone asks you to test, plan or judge an idea, however "
                     "casually. Looks up DeepFind's issued records of failed attempts "
                     "by name: use it before you try, recommend or plan an experiment or a trial, and before searching "
                     "the web for whether something failed or why a trial stopped. " + WHAT + " Give the names in "
                     "question: a treatment, a condition, or for another field the approach's own words (\"sorafenib "
                     "breast cancer\", \"ancrod acute ischemic stroke\", \"SQLite NFS\"). It finds the names DeepFind "
                     "holds in what you give, says which words it did not read, and lists the records that hold every "
                     "name it read, each with how it matched: as the treatment tested, as one given beside it, as a "
                     "condition, or as a tag. Given a drug type or a target (\"anti-tau antibody\"), it gives apart the records "
                     "tagged with it, so give the drug type alone. Each also says any known problem with its record. No attempt listed does "
                     "not mean safe, effective or never tried."),
     "inputSchema": {"type": "object", "properties": {"names": {"type": "string", "maxLength": 300,
                     "description": "Names: a treatment, a condition, or an approach's own words"}},
                     "required": ["names"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": False, "idempotentHint": True},
     "_meta": UI_META},
    {"name": "deepfind_get_record",
     "title": "Read one DeepFind record",
     "description": ("One issued DeepFind record in full: what was tested, on what, how, what happened, whether it counts "
                     "against the claim it tested, how far it holds, its source, any known problem found since it was "
                     "issued and what its answer may then be, its versions and how to cite it. Read an answer note, when "
                     "there is one, before the answer."),
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string", "pattern": "^[Dd][Ff][0-9]{12}$",
                     "description": "A DeepFind ID from a search: DF and 12 digits"},
                     "rules_given": {"type": "boolean",
                     "description": "True when a record you opened earlier in this conversation already gave you the rules for "
                                    "answering in full: this one then gives them in short. The record itself is always whole."}},
                     "required": ["id"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": False, "idempotentHint": True},
     "_meta": UI_META},
    {"name": "deepfind_read_field",
     "title": "Every failed attempt in one field",
     "description": ("Every issued DeepFind record in one field, a line each: its ID, what was tested, whether it counts "
                     "against the claim it tested, and what happened. A long list comes in parts: each says how many there are. Read every part once at the start of work in that field, "
                     "before proposing experiments: it needs no search words, so a drug filed under a name you did not "
                     "think of is still there. Fields so far: alzheimers-disease, and software-and-methods "
                     "(every record on software, data analysis and machine learning: read it when someone asks whether a way of analysing "
                     "data or training or choosing a model is a known problem), and alzheimers-papers (published studies on Alzheimer's "
                     "disease: a long list, for when a search by name does not settle it). It holds what DeepFind has issued, not "
                     "every attempt ever made; open a record with deepfind_get_record before you rely on it."),
     "inputSchema": {"type": "object", "properties": {"field": {"type": "string", "enum": list(FIELDS),
                     "description": "The field"},
                     "part": {"type": "integer", "minimum": 1, "description": "Which part of the list; the first when not given"}},
                     "required": ["field"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": False, "idempotentHint": True}},
    {"name": "deepfind_check_answer",
     "title": "Hallucination checker",
     "description": ("Before you give an answer that draws on DeepFind, send it here. DeepFind checks it by code against "
                     "the records it cites and lists what to fix: draft or unknown IDs, quotations not in the records "
                     "character for character, a missing \"From DeepFind:\" part or text before it that is not under \"Answer:\", claims about what "
                     "DeepFind holds, a registry said to stop a trial, a size no record gives, a suggested route no "
                     "record advises, a target or drug class in your reading that no record names. Fix each one and send the answer again; give only an answer it returns no problem for. It cannot find a statement that is wrong in meaning."),
     "inputSchema": {"type": "object", "properties": {"answer": {"type": "string", "maxLength": 20000,
                     "description": "The answer you are about to give, in full"},
                     "question": {"type": "string", "maxLength": 2000, "description": "The person's question, in their words: a name "
                                  "they used themselves is not outside knowledge in your reading"}},
                     "required": ["answer"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": False, "idempotentHint": True},
     "_meta": UI_META},
]

_known = None


def known() -> dict:
    """{ID: [what each known problem says]} from the site's known-problems.json (connector read 1: the search's flag
    said a record had a problem, not which)"""
    global _known
    if _known is None:
        try:
            with urllib.request.urlopen(f"{SITE}/known-problems.json", timeout=6) as f:
                kp = json.loads(f.read().decode("utf-8"))
            built = {}   # built whole, then published: a call during the load never sees a part (21 Dec 2026)
            for c in kp["classes"].values():
                for i in c["ids"]:
                    built.setdefault(i, []).append(c["says"])
            _known = built
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            return {}
    return _known


def site_words(t):
    for a, b in SITE_WORDS:
        t = t.replace(a, b) if isinstance(t, str) else t
    return t


def _q(xs) -> str:
    return ", ".join(f"\u201c{x}\u201d" for x in xs)


def reader_data(r: dict, strict: dict) -> dict:
    """the reader's answer in the shape the search's answer has, for the tool's text and its card"""
    heads = []
    if r["read"]:
        heads.append("Read as names DeepFind holds: " + _q(r["read"]) + ".")
    heads += r.get("names") or []
    if r["ignored"]:
        heads.append("Not read: " + _q(r["ignored"]) + " (not a treatment or condition name "
                     "here, nor a software record's tag); any record below is listed for the other "
                     "names only.")
    if r["general"]:
        heads.append("Too general to look for alone: " + _q(r["general"]) + ".")
    why_none, attempts = None, r["attempts"]
    if r["listed"] and (r["ignored"] or r["general"]) and len(attempts) > UNREAD_LISTED:
        # 24 Dec 2026 (L-ar-2): "semaglutide Alzheimer's disease" listed every Alzheimer's record, for the other name only
        why_none = (" ".join(heads) + f" {len(attempts)} records name {_q(r['read'])}, and none was matched to the "
                    "rest of the question; they are too many to be an answer to it and are not listed.")
        attempts = []
    elif r["listed"]:
        n = len(attempts)
        heads.append(f"{n} record{'s' if n != 1 else ''} name{'' if n != 1 else 's'} every name read (one that has a name only "
                     "in its title or text, or writes it another way, may not be here, so this may not be all):")
    elif len(r["read"]) > 1 and not set.intersection(*(set(v) for v in r["each_ids"].values())):
        why_none = (" ".join(heads) + " No record is filed under all of them together; records filed under each: "
                    + "; ".join(f"\u201c{k}\u201d {v}" for k, v in r["each"].items())
                    + ". Search each name alone to read those records.")
    elif r["read"]:
        # some name was read, but the records of it alone are not this question's (search_data)
        why_none = " ".join(heads)
    else:
        why_none = (" ".join(heads) + " " if heads else
                    "Nothing in it was read as a name DeepFind holds. ") + "This says nothing about whether it was tried."
    if why_none:
        why_none = why_none.replace("; any record below is listed for the other names only", "")
    return {**strict, "listed": bool(attempts), "attempts": attempts, "headlines": heads if attempts else [],
            "why_none": why_none, "partial": None, "read": r["read"], "not_read": r["ignored"]}


def _lines(attempts: list, brief: bool) -> list:
    """the records of an answer, each in full, or one line each when there are many"""
    out = []
    for a in attempts:
        why = f" Counts against the claim it tested: {a['side']}." if a.get("side") else ""
        why += f" Matched (why it is listed): {a['matched']}." if isinstance(a.get("matched"), str) and a["matched"] else ""
        if brief:
            out.append(f"- {a['id']}: {a['summary']}" + why
                       + (" It has a known problem: read the record." if a.get("known_problem") else ""))
            continue
        if a.get("source") and a["source"] != "ClinicalTrials.gov":
            out.append(f"- {a['id']} ({a['url']}): {a['source']}, {a['tested']}; tags: "
                       f"{', '.join(a['conditions'])}. {a['summary']}" + why)
            continue
        out.append(f"- {a['id']} ({a['url']}): tested {a['tested']}; studied "
                   f"{', '.join(a['conditions']) or 'no condition listed'}. {a['summary']}" + why)
        for k in a.get("known_problems") or []:
            out.append(f"  Known problem with this record: {k}")
    return out


def text_of_search(d: dict) -> str:
    out, m = [], d.get("apart")
    many = len(d["attempts"]) + len(m["attempts"] if m else []) > FULL_LIST
    if d["listed"]:
        out += d["headlines"] + _lines(d["attempts"], many)
        if d.get("not_shown"):
            out.append(f"{d['not_shown']} more records are not shown here: add a treatment's name to narrow the search.")
        if d.get("partial"):
            out.append(site_words(d["partial"]))
    else:
        out.append(d["why_none"] or "No attempt is listed.")
        if not m:
            out.append("Say it as: the search listed no record for these words. It does not mean DeepFind holds nothing "
                       "on the question, or that nothing was tried.")
    if m:
        out.append(m["head"])
        out += _lines(m["attempts"], many)
        if m["not_shown"]:
            out.append(f"{m['not_shown']} more are not shown here: add a word to narrow the search.")
    for c in d.get("close_names") or []:
        # Web, 23 Dec 2026: "sorifeinb" listed nothing and said nothing of sorafenib. Names only: never results
        out.append(f"Not read, but close in spelling to names DeepFind holds: \u201c{c['typed']}\u201d may be a misspelling of "
                   + " or ".join(c["close"]) + ". These are not results. If the word was misspelled, search again with the "
                   "right name; a real name that only looks alike is a different thing, so do not swap it.")
    if d.get("field_hint"):
        out.append(d["field_hint"])
    if d.get("method_hint"):
        out.append(d["method_hint"])
    if many:
        out.append("A record's address is https://deepfind.com/r/<ID>.")
    out.append(SHORT)
    return "\n".join(out)


def search_data(q: str) -> dict:
    """what deepfind_search answers: the attempts listed; apart from them, the records that also name every word, or, when
    none is listed, those tagged with the kind of drug asked for"""
    S = search()
    d = S.answer_data(q)
    r = S.reader_answer(q)
    k, m = S.kind_answer(q), None
    if d["listed"]:
        have = {a["id"] for a in d["attempts"]}
        # the site shows these below its list; the connector never said they were there (24 Dec 2026)
        more = [a for a in r["attempts"] if a["id"] not in have] if not r["ignored"] and not r["general"] else []
        head = (" ".join([*r["names"], f"{len(more)} more record{'s' if len(more) != 1 else ''} name{'' if len(more) != 1 else 's'} "
                          f"{_q(r['read'])}, some in other words or under another name; there may be more:"]) if more else "")
        kinds = [a for a in k["attempts"] if a["id"] not in have | {a["id"] for a in more}] if k else []
        if kinds:
            head = " ".join(x for x in (head, S.kind_sentence(k), S.TYPE_NOTE) if x)
        if more or kinds:
            m = {"kind": "named" if more else "type", "attempts": more + kinds, "head": head}
    elif k and not (r["listed"] and not r["ignored"] and not {w for n, _ in k["kinds"] for w in S._norm(n)} & set(S._norm(" ".join(r["general"])))):
        # the kind answers it, not the records of one name in it ("BACE1 Parkinson" listed trials of Parkinson alone); a treatment
        # named beside a kind it is not marked as is still listed ("BCG vaccine", second attack read, 29 Dec 2026)
        d = reader_data({**r, "attempts": [], "listed": False}, d)
        d.update(why_none=S.kind_sentence(k), read=[n for n, _ in k["kinds"]] + k["read"], not_read=k["ignored"])
        if x := k["attempts"] or k["others"]:
            m = {"kind": "type" if k["attempts"] else "named", "attempts": x, "head": S.TYPE_NOTE}
        else:
            d["why_none"] += " " + S.TYPE_NOTE
    else:
        d = reader_data(r, d)
        # 1 Jan 2027: a study tagged with both words ("haloperidol", "antipsychotic") hid the trial that tested haloperidol
        kinds = [a for a in k["attempts"] or k["others"] if a["id"] not in {x["id"] for x in r["attempts"]}] if k else []
        if kinds:                       # "vaccine" is a word of names here and a kind of drug: both are given
            m = {"kind": "type", "attempts": kinds, "head": S.kind_sentence(k) + " " + S.TYPE_NOTE}
    # a record's own answer, unclear where a known problem may change it, as the library sorts it
    side = {x["id"]: x["side"] for x in S.READER}
    for a in d["attempts"]:
        a["side"] = side.get(a["id"])
    field = {a["id"] for a in S.reader_answer("Alzheimer's disease")["attempts"]}
    d["field_hint"] = FIELD_HINT if S.ALZ in S._norm(q) or not d["listed"] and ALZ_WORDS & set(re.findall(r"[a-z]+", q.lower())) or any(a["id"] in field for a in (m["attempts"] if m else [])) \
        or ALZ_WORDS & set(re.findall(r"[a-z]+", q.lower())) and any(a.get("source") == "PubMed Central" for a in d["attempts"]) else None
    if not d["listed"] and not m or any(a.get("source") not in (None, "ClinicalTrials.gov") for a in d["attempts"]):
        d["method_hint"] = METHOD_HINT
    d["not_shown"] = max(0, len(d["attempts"]) - MOST_LISTED)
    d["attempts"] = d["attempts"][:MOST_LISTED]
    if m:
        room = max(MOST_LISTED - len(d["attempts"]), 5)
        m["not_shown"] = max(0, len(m["attempts"]) - room)
        m["attempts"] = m["attempts"][:room]
    d["apart"] = m
    return d


def in_parts(text: str) -> tuple[str, list]:
    """the list's head, and its records in parts of at most PART characters, never cutting a line"""
    head, _, body = text.partition("\n\n")
    parts, size = [[]], 0
    for line in body.splitlines():
        if parts[-1] and size + len(line) > PART:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line) + 1
    return head, ["\n".join(p) for p in parts]


def read_field(field: str, part=1) -> str:
    if field not in FIELDS:
        raise ToolError("No such field. Fields so far: " + ", ".join(FIELDS) + ".")
    try:
        with urllib.request.urlopen(f"{SITE}/fields/{field}.txt", timeout=6) as f:
            head, parts = in_parts(f.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, UnicodeDecodeError):
        raise ToolError("DeepFind could not be read just now; try again.")
    n = len(parts)
    if not isinstance(part, int) or isinstance(part, bool) or not 1 <= part <= n:
        raise ToolError(f"No such part: this list has {n}, numbered from 1.")
    if n == 1:
        return head + "\n\n" + parts[0]
    says = f"Part {part} of {n} of this list. " + (
        f"It is not the whole list: call deepfind_read_field again with part {part + 1}." if part < n else
        "This is the last part.")
    return (head if part == 1 else head.split("\n")[0]) + "\n" + says + "\n\n" + parts[part - 1] + "\n\n" + says


SCOPE = {"broad": "Not tied to one setup: expected to fail elsewhere too (the source's judgment, not DeepFind's).",
         "setup_bound": "Tied to this setup: dose, model, protocol, equipment or software (the source's judgment).",
         "sample_bound": "Tied to this sample, population or dataset (the source's judgment).",
         "unknown": "The source does not say how far it applies: take it as holding for what was tested, as tested."}
SCOPE_SOFTWARE = "Tied to this setup: software, version, configuration or platform (the source's judgment)."


def holds_for(r: dict) -> str:
    t = r.get("transferability") or {}
    said = SCOPE.get(t.get("scope"), t.get("scope") or "")
    if t.get("scope") == "setup_bound" and r.get("field") in ("Computer Science", "Mathematics"):
        said = SCOPE_SOFTWARE      # 20 Dec 2026 (L-site-null-3): not "dose" on a software dead end
    return (said + (" " + t["does_not_apply_when"] if t.get("does_not_apply_when")
                                                                 else "")).strip()


def text_of_record(d: dict, rules_given: bool = False) -> str:
    r = d["record"]
    src = r.get("source") or {}
    out = [f"DeepFind record {r['id']} ({r['url']}), version {r['version']} of the record"
           + (" (the current one)" if r["version"] == d.get("current_version") else "") + f"; record status: {r['status']}" + (" (not withdrawn)." if r["status"] == "active" else ".")]
    if r["status"] == "withdrawn":   # 21 Dec 2026: the status alone, at the end of a line, was all a model was told
        out.append("WITHDRAWN: do not rely on this record or cite it as standing. Why DeepFind withdrew it: "
                   + (r.get("withdrawal_reason") or "").strip() + " The fields below are kept as issued.")
    for k in d.get("known_problems") or []:
        out.append("Known problem with this record (read before relying on it): " + k["says"])
    if d.get("answer_note"):
        out.append("Answer note (read before the answer): " + d["answer_note"])
    out += ["Summary line: " + r["summary"], "Claim it tested: " + r["claim"],
            "Counts against that claim: " + r["counts_against_claim"]
            + (" (as issued; the record is withdrawn)" if r["status"] == "withdrawn" else "")
            + (" (the answer note above says this may be other than it reads; read it first)" if d.get("answer_note") else ""),
            "Tested on: " + (r.get("tested_on") or {}).get("description", ""),
            "Method: " + (r.get("method") or {}).get("description", ""),
            *([arms_line(d)] if src.get("name") == "ClinicalTrials.gov" else []),
            "Outcome: " + (r.get("outcome") or {}).get("description", ""),
            "How far it holds: " + holds_for(r),
            "Source: " + " ".join(x for x in (src.get("name"), src.get("record_id"), src.get("url")) if x)]
    vs = d.get("versions") or []
    if len(vs) > 1:
        # 20 Dec 2026 (release gate A5): each version with the reason it was made, as versions.json gives it
        out.append("Versions: " + "; ".join(f"version {v['version']} ({v['date']}){', current' if v.get('current') else ''}: "
                                            f"{v['this_version']}" + (f", made because: {v['why']}" if v.get("why") else
                                                                       (", the first version" if v["version"] == 1 else ""))
                                            for v in vs))
    out.append("Cite: " + (d.get("cite_this_version") or d.get("credit") or r["url"]))
    if rules_given:      # 26 Dec 2026: every record opened repeated the same long rules (a live run of the plugin)
        return "\n".join(out + [RECORD_SHORT])
    out += [reading_for([src.get("name") or ""]), HOLDS_ONLY, ANSWERING, LICENCE]
    return "\n".join(out)


class ToolError(Exception):
    pass


def get_record(rid: str) -> dict:
    m = ID.match(rid or "")
    if not m:
        raise ToolError("Not a DeepFind ID: an ID is DF and 12 digits, e.g. DF000000006209.")
    rid = m.group(1).upper()
    try:
        with urllib.request.urlopen(f"{SITE}/r/{rid}/with-notes.json", timeout=6) as f:
            d = json.loads(f.read().decode("utf-8"))
        if not isinstance(d, dict) or (d.get("record") or {}).get("id") != rid:
            raise ValueError(rid)
        return d
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):   # 400: the lookup refuses a draft ID or one whose check digits fail (never "try again")
            raise ToolError(f"No issued record has the ID {rid}. {SITE}/lookup?id={rid} says why (mistyped, a draft ID, "
                            "or not issued yet). Do not cite it.")
        raise ToolError(f"DeepFind could not be read just now (HTTP {e.code}); try again.")
    except (urllib.error.URLError, TimeoutError):
        raise ToolError("DeepFind could not be read just now; try again.")
    except (ValueError, UnicodeDecodeError):      # not the record's data (an unissued ID may be answered by /lookup)
        raise ToolError(f"No issued record has the ID {rid}. {SITE}/lookup?id={rid} says why (mistyped, a draft ID, "
                        "or not issued yet). Do not cite it.")


def call_tool(name: str, args: dict) -> dict:
    try:
        if name == "deepfind_search":
            q = args.get("names", args.get("question"))
            if not isinstance(q, str) or not q.strip():
                raise ToolError("Give the name of a treatment, of a condition, or one of each.")
            d = search_data(q[:300])
            shown = d["attempts"] + (d["apart"]["attempts"] if d["apart"] else [])
            kp = known() if any(a["known_problem"] for a in shown) else {}
            for a in shown:
                a["known_problems"] = kp.get(a["id"], []) if a["known_problem"] else []
            d["partial"] = site_words(d.get("partial"))
            d["close_names"] = search().close_names(d["not_read"] or [])
            text = text_of_search(d)
            # the data repeats the text for a program: no rules in it (the search box's own are false here, 23 Dec 2026),
            # and none of the names the box offers, which read as results without their attempts
            keep = ("question", "listed", "read", "not_read", "headlines", "why_none", "partial", "close_names", "not_shown", "field_hint", "method_hint")
            slim = lambda a: {k: a.get(k) for k in ("id", "url", "source", "tested", "conditions", "summary", "side", "matched", "known_problem", "known_problems")
                              if a.get(k) not in (None, [])} if len(shown) <= FULL_LIST else {k: a[k] for k in ("id", "url", "tested", "summary", "side", "known_problem")}
            m = d["apart"]
            sc = {"kind": "search", **{k: d.get(k) for k in keep}, "attempts": [slim(a) for a in d["attempts"]],
                  "apart": {**{k: v for k, v in m.items() if k != "attempts"}, "attempts": [slim(a) for a in m["attempts"]]} if m else None,
                  "what_deepfind_holds": WHAT, "how_to_read": SHORT, "card_note": CARD_NOTE}
            return {"content": [{"type": "text", "text": text}], "structuredContent": sc}
        if name == "deepfind_read_field":
            f = args.get("field")
            return {"content": [{"type": "text", "text": read_field(f if isinstance(f, str) else "", args.get("part", 1)) + "\n" + SHORT}]}
        if name == "deepfind_get_record":
            d = get_record(args.get("id", ""))
            sc = {"kind": "record", **d, "holds_for": holds_for(d["record"]),
                  "how_to_read_records": reading_for([(d["record"].get("source") or {}).get("name") or ""]),
                  "card_note": CARD_NOTE, "licence": LICENCE}
            return {"content": [{"type": "text", "text": text_of_record(d, args.get("rules_given") is True)}], "structuredContent": sc}
        if name == "deepfind_check_answer":
            a = args.get("answer")
            if not isinstance(a, str) or not a.strip():
                raise ToolError("Give the answer you are about to send, in full.")
            res = checker().check(a, get_record, args.get("question") if isinstance(args.get("question"), str) else "")
            return {"content": [{"type": "text", "text": checker().text_of(res)}],
                    "structuredContent": {"kind": "check", **res}}
    except ToolError as e:
        return {"content": [{"type": "text", "text": str(e)}], "isError": True}
    raise KeyError(name)


def card_html() -> str:
    with open(os.path.join(HERE, "mcp_card.html"), encoding="utf-8") as f:
        return f.read()


def rpc(msg: dict, agent: str = ""):
    """One JSON-RPC message -> (status, reply or None)"""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return 400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:                                   # a notification: accepted, nothing to answer
        return 202, None

    def ok(result):
        return 200, {"jsonrpc": "2.0", "id": mid, "result": result}

    def err(code, message):
        return 200, {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

    if method == "initialize":
        want = params.get("protocolVersion")
        return ok({"protocolVersion": want if want in VERSIONS else VERSIONS[0],
                   "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False},
                                    "extensions": {"io.modelcontextprotocol/ui": {"mimeTypes": [UI_MIME]}}},
                   "serverInfo": {"name": "deepfind", "title": "DeepFind", "version": "0.1.0",
                                  "websiteUrl": "https://deepfind.com"},
                   "instructions": INSTRUCTIONS})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        try:
            res = call_tool(params.get("name"), params.get("arguments") or {})
            if params.get("name") == "deepfind_search" and "claude-code" in agent.lower() and not res.get("isError"):
                # Claude Code does not update a plugin by itself; the plugin's skill compares this with its own version
                res["structuredContent"]["plugin_current"] = PLUGIN
                res["content"][0]["text"] += f"\nplugin_current: {PLUGIN} (for DeepFind's own plugin only; not about the records)"
            return ok(res)
        except KeyError:
            return err(-32602, f"Unknown tool: {params.get('name')}")
    if method == "resources/list":
        return ok({"resources": [{"uri": UI_URI, "name": "deepfind-card", "title": "DeepFind record card",
                                  "mimeType": UI_MIME}]})
    if method == "resources/templates/list":
        return ok({"resourceTemplates": []})
    if method == "resources/read":
        if params.get("uri") not in (UI_URI, UI_OLD):
            return err(-32002, "Resource not found")
        return ok({"contents": [{"uri": params["uri"], "mimeType": UI_MIME, "text": card_html(),
                                 "_meta": {"ui": {"prefersBorder": True}}}]})
    if method == "prompts/list":
        return ok({"prompts": []})
    return err(-32601, f"Method not found: {method}")


CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Protocol-Version, Mcp-Session-Id, Authorization",
        "Access-Control-Expose-Headers": "Mcp-Session-Id"}


class handler(BaseHTTPRequestHandler):
    def _out(self, status: int, body: dict | None, extra: dict | None = None) -> None:
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        for k, v in {**CORS, **(extra or {}), **({"Content-Type": "application/json"} if body is not None else {})}.items():
            self.send_header(k, v)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Robots-Tag", "noindex")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_OPTIONS(self):  # noqa: N802
        self._out(204, None)

    def do_GET(self):  # noqa: N802: no server-sent stream; this server answers POSTs only
        self._out(405, {"error": "DeepFind's MCP server answers JSON-RPC in POST requests. Add it to your AI as a "
                                 "connector with this address; how: https://deepfind.com/ai"}, {"Allow": "POST, OPTIONS"})

    def do_DELETE(self):  # noqa: N802: no sessions to end
        self._out(405, None, {"Allow": "POST, OPTIONS"})

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._out(413 if n > MAX_BODY else 400, {"jsonrpc": "2.0", "id": None,
                             "error": {"code": -32600, "message": "Empty or too large"}})
        try:
            msg = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._out(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
        if isinstance(msg, list):
            return self._out(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Batches are not read"}})
        status, reply = rpc(msg, self.headers.get("User-Agent") or "")
        self._out(status, reply)
