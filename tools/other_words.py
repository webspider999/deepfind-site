#!/usr/bin/env python3
"""Writes static/other-words.txt: real words of medicine, so that a real name is never taken for a misspelling of another.

    python3 tools/other_words.py studies.jsonl.gz      # the pipeline's fetched registry entries (ctgov/fetch.py)

23 Dec 2026: "hypotension" was offered hypertension's records, "axitinib" apatinib's. The words are those of the
registry's own MeSH terms, any word at least four condition or intervention names use, and any word at least ten titles
or stop reasons use ("futility" is not "fertility"). build.py keeps those near a
name of DeepFind's (OTHER_WORDS in api/search.py, "other_words" in names.json)."""
import collections
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))
import search  # noqa: E402

count, prose, mesh = collections.Counter(), collections.Counter(), set()
with gzip.open(sys.argv[1], "rt", encoding="utf-8") as f:
    for line in f:
        d = json.loads(line)
        p, b = d.get("protocolSection", {}), d.get("derivedSection", {})
        names = list(p.get("conditionsModule", {}).get("conditions", []))
        for iv in p.get("armsInterventionsModule", {}).get("interventions", []):
            names += [iv.get("name", "")] + iv.get("otherNames", [])
        count.update({w for x in names for w in search.key(x)})
        i = p.get("identificationModule", {})
        prose.update({w for x in (i.get("briefTitle"), i.get("officialTitle"), p.get("statusModule", {}).get("whyStopped"))
                      if x for w in search.key(x)})
        for m in ("conditionBrowseModule", "interventionBrowseModule"):
            for k in ("meshes", "ancestors"):
                for t in b.get(m, {}).get(k, []):
                    mesh.update(search.key(t["term"]))
words = sorted(w for w in mesh | {w for w, c in count.items() if c >= 4} | {w for w, c in prose.items() if c >= 10} if len(w) > 2 and w.isalpha() and w.isascii())
(ROOT / "static" / "other-words.txt").write_text("\n".join(words) + "\n", encoding="utf-8")
print(len(words), "words")
