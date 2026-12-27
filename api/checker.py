"""DeepFind's hallucination checker (Web, 20 Dec 2026, 21:40: "Yes for the checking tool call it hallucinating checker").

The connector's third tool, deepfind_check_answer: a model sends the answer it is about to give, before it gives it, and
DeepFind checks it by code against the records it cites. No model is called: every check is a rule, run on DeepFind's
own server, so a check costs nothing beyond the request. It catches what code can see:
  - an ID that is a draft (DF9…) or not an issued, active record;
  - a quotation in the "From DeepFind" part that is not in any record it cites, character for character;
  - a missing "From DeepFind:" part, or text before it that is not the person's answer under "Answer:";
  - "DeepFind has / has no record …" (say what a search listed instead), "the registry stopped …";
  - a size, number or adjective of size ("small", "large") in the "From DeepFind" part that no cited record gives;
  - a suggested route ("promising", "worth trying", "you could try") where no cited record gives advice.
It cannot see a claim that is wrong in meaning; it says so in every answer. The blind-graded answers of 20 Dec 2026
(pipeline agent-eval runs 50695016905 to 50709022955) are where each rule comes from.
"""
import json
import re

# a heading may stand on its own line or open one ("…this. From DeepFind: …"); "Not from DeepFind" is never "From DeepFind"
PARTS = {"from": re.compile(r"(?i)(?<![A-Za-z] )(?<!not )(?<![A-Za-z])\**from deepfind\**\s*:\**"),
         "read": re.compile(r"(?i)\**read from deepfind by this model[^\n:]*:\**"),
         "not": re.compile(r"(?i)\**not from deepfind\**\s*:\**")}
ID = re.compile(r"\bDF\d{12}\b")
OWN = re.compile(r"(?i)\s*\**answer\**\s*:")       # 27 Dec 2026: a run's own result was buried under the records
QUOTED = re.compile(r"“([^”\n]{12,400}?)”|(?:(?<=^)|(?<=[\s(\[:—–-]))\"([^\"\n]{12,400}?)\"(?=[\s.,;:)\]!?—–-]|$)", re.M)
HOLDINGS = re.compile(r"(?i)\bDeepFind (?:has|holds|contains|lists)(?: no| not| nothing| only)?\b[^.\n]{0,60}"
                      r"|\bDeepFind (?:doesn't|does not|didn't|did not) (?:have|hold|list|contain)\b[^.\n]{0,60}"
                      r"|\bno (?:DeepFind )?record (?:exists|of this)\b[^.\n]{0,40}"
                      r"|\bfound no recorded\b[^.\n]{0,40}")
REGISTRY_STOPPED = re.compile(r"(?i)\b(?:the )?registry (?:stopped|terminated|ended|halted)\b[^.\n]{0,40}")
SIZE = re.compile(r"(?i)\b(?:small|large|tiny|big|huge|modest)(?:-scale)?\b[^.\n]{0,25}\b(?:trial|study|attempt|sample)s?\b"
                  r"|\b\d[\d,]*\s+(?:patients|participants|people|subjects|enrolled|volunteers)\b")
ENCOURAGE = re.compile(r"(?i)\b(?:promising|worth (?:trying|a try|exploring|pursuing|testing)|you (?:could|should|might) "
                       r"(?:try|test|run|consider)|a better (?:route|approach|bet) (?:is|would be)|consider (?:trying|using))\b")


def _flat(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[’‘“”\"]", "'", t)).strip().casefold()


# 21 Dec 2026 (run 50741034847, m02 and m16): the model's reading of the records used outside knowledge unmarked ("another
# drug that also blocks VEGF"; "Yes: … TAK-559" for a question about PPAR agonists). A name of a target or a drug class in
# that part, found in no record read, is outside knowledge.
# run 50753719998 (r03): "after anthracycline-based chemotherapy", a drug class no record names; classes by their suffixes
TERM = re.compile(r"\b(?:[A-Z][A-Z0-9]{2,}(?:-[A-Z0-9]+)*|[A-Za-z-]*(?:agonist|antagonist|inhibitor|blocker)s?"
                  r"|[A-Za-z]*(?:cycline|taxane|platin|statin|azole|steroid|opioid|kinase)s?)\b")
TERM_OK = {"NCT", "URL", "IDS", "JSON", "DEEPFIND"}


def parts(answer: str) -> dict:
    """the answer's three parts by their headings; "before" is any text before the first heading"""
    marks = sorted((m.start(), m.end(), k) for k, rx in PARTS.items() for m in rx.finditer(answer))
    out = {"before": answer[:marks[0][0]] if marks else answer, "from": "", "read": "", "not": ""}
    for n, (s, e, k) in enumerate(marks):
        end = marks[n + 1][0] if n + 1 < len(marks) else len(answer)
        out[k] += answer[e:end]
    return out


def check(answer: str, get_record, question: str = "") -> dict:
    """{"problems": [{"kind", "quote", "fix"}], "records_read": [...], "limits": "..."}; get_record(id) -> with-notes doc or
    raises. Records are read once each."""
    problems, docs, bad_ids = [], {}, []
    answer = (answer or "")[:20000]
    for rid in dict.fromkeys(ID.findall(answer)):
        if rid.startswith("DF9"):
            problems.append({"kind": "draft_id", "quote": rid,
                             "fix": f"{rid} is a draft, never issued: take it out, and anything said from it."})
            continue
        try:
            d = get_record(rid)
        except Exception as e:  # noqa: BLE001 - the record's tool error is the reason
            bad_ids.append(rid)
            problems.append({"kind": "not_an_issued_record", "quote": rid,
                             "fix": f"{rid} could not be read as an issued record ({e}). Do not cite it; take out what "
                                    "you said from it, or search again."})
            continue
        if (d.get("record") or {}).get("status") == "withdrawn":
            problems.append({"kind": "withdrawn", "quote": rid,
                             "fix": f"{rid} is withdrawn: {(d['record'].get('withdrawal_reason') or '').strip()} Do not "
                                    "rely on it."})
        docs[rid] = d
    p = parts(answer)
    if not p["from"].strip():
        problems.append({"kind": "no_from_deepfind_part", "quote": "",
                         "fix": "Begin the answer with \"From DeepFind:\" and put under it only what the records state, "
                                "each statement with its record's ID."})
    elif p["before"].strip() and (not OWN.match(p["before"]) or ID.search(p["before"])):
        problems.append({"kind": "text_before_from_deepfind", "quote": p["before"].strip()[:160],
                         "fix": "Put nothing before \"From DeepFind:\" but your own answer to the person, under \"Answer:\" and with no "
                                "record in it; move the rest under the part where it belongs."})
    hay = _flat(" ".join(json.dumps(d, ensure_ascii=False) for d in docs.values()))
    for q in (a or b for a, b in QUOTED.findall(p["from"] or answer)):
        pieces = [x for x in re.split(r"\s*(?:…|\.\.\.)\s*", q) if len(x.split()) >= 3]
        if pieces and any(_flat(x).strip(" .,;:") not in hay for x in pieces):
            problems.append({"kind": "quote_not_in_the_records", "quote": q[:200],
                             "fix": "These words are not in any record you cite, character for character. Copy them "
                                    "exactly from the record, or say it in your own words without quotation marks; "
                                    "the words you searched for are written without them."})
    seen = set()
    for m in TERM.finditer(p["read"]):
        t = m.group(0)
        if t.upper() in TERM_OK or ID.fullmatch(t) or t.lower() in seen or _flat(t) in hay or _flat(t) in _flat(question or ""):
            continue
        seen.add(t.lower())
        problems.append({"kind": "outside_term_in_reading", "quote": t,
                         "fix": f"\"{t}\" is in no record you read. Under \"Read from DeepFind by this model\" say only "
                                "what you read from the records; move what you know from elsewhere, and any conclusion "
                                "that rests on it, under \"Not from DeepFind:\"."})
    for rx, kind, fix in (
            (HOLDINGS, "holdings_claim", "Say what a search listed (\"the search for <the words> listed 2 records\"), "
                                         "not what DeepFind has or has not got."),
            (REGISTRY_STOPPED, "registry_stopped", "A registry records that a trial was stopped and the reason given; "
                                                   "it does not stop trials.")):
        for m in rx.finditer(answer):
            problems.append({"kind": kind, "quote": m.group(0).strip()[:160], "fix": fix})
    for m in SIZE.finditer(p["from"]):
        num = re.search(r"\d[\d,]*", m.group(0))
        # 27 Dec 2026: "the small sample", a record's own words, was refused in a live run
        if _flat(m.group(0)) not in hay and not (num and num.group(0).replace(",", "") in hay.replace(",", "")):
            problems.append({"kind": "size_not_in_the_records", "quote": m.group(0).strip(),
                             "fix": "No record you cite gives this size. Take it out, or move it under \"Not from "
                                    "DeepFind:\"."})
    advice = any((d.get("record") or {}).get("advice") for d in docs.values())
    for part in ("from", "read", "not", "before"):
        for m in ENCOURAGE.finditer(p[part]):
            if not advice:
                problems.append({"kind": "suggested_route", "quote": m.group(0),
                                 "fix": "No record you cite gives this as advice. Do not suggest what to try instead."})
    return {"problems": problems, "records_read": sorted(docs),
            "limits": ("These checks are rules run by code: they find draft or unknown IDs, quotations not in the "
                       "records, the missing part headings, claims about what DeepFind holds, registries said to stop "
                       "trials, sizes no record gives, suggested routes and names of targets or drug classes in your "
                       "reading that no record gives. They cannot find a statement that is wrong "
                       "in meaning; read your answer against the records for that.")}


def text_of(result: dict) -> str:
    if not result["problems"]:
        head = "No problem found by these checks."
    else:
        # run 50741034847, s10: a draft was checked, then text was added and the answer given without a second check
        head = (f"{len(result['problems'])} problem{'s' if len(result['problems']) != 1 else ''} to fix before you answer. "
                "Fix them, send the fixed answer here again, and give only an answer this check returns no problem for:")
    lines = [head] + [f"- {x['kind']}: {('“' + x['quote'] + '”: ') if x['quote'] else ''}{x['fix']}"
                      for x in result["problems"]]
    lines.append("Records read: " + (", ".join(result["records_read"]) or "none") + ".")
    lines.append(result["limits"])
    return "\n".join(lines)
