"""The site around the record pages (Day 9): the build, its own check, and the lookup function.

The build tests run on the real store at the commit pinned in site.lock (build.sh fetches it into _records); without it
they are skipped, so CI runs build.sh first.
"""
from __future__ import annotations

import html
import http.client
import json
import random
import re
import shutil
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))
import build  # noqa: E402
import check_site  # noqa: E402
import lookup  # noqa: E402
import render  # noqa: E402

STORE = ROOT / "_records"
needs_store = pytest.mark.skipif(not (STORE / "records").is_dir(), reason="run build.sh first: it fetches the store")


def mod97(ten: str) -> str:
    return ten + f"{98 - int(ten) * 100 % 97:02d}"


def id_of(number: int) -> str:
    return "DF" + mod97(f"{number:010d}")


# ---------- the lookup function ----------

@needs_store
def test_the_function_carries_the_pages_look_and_the_stores_numbers():
    s = (ROOT / "api" / "lookup.py").read_text(encoding="utf-8")
    assert build.function_block(STORE) in s, "run python3 build.py --function --records _records"


@needs_store
def test_issued_ranges_are_the_ledgers_numbers():
    numbers = {json.loads(x)["number"] for x in (STORE / "ledger" / "issued.jsonl").read_text().splitlines() if x.strip()}
    ranges = build.issued_ranges(STORE)
    assert {k for a, b in ranges for k in range(a, b + 1)} == numbers
    assert all(b + 1 < ranges[i + 1][0] for i, (a, b) in enumerate(ranges[:-1]))      # merged as far as they go
    assert build.issued_ranges.__doc__


def test_check_digits_agree_with_the_format():
    rng = random.Random(9)
    for _ in range(3000):
        df_id = "DF" + mod97(f"{rng.randrange(10**10):010d}")
        assert lookup.valid(df_id) and render.nrr.id_valid(df_id)
        bad = df_id[:-1] + str((int(df_id[-1]) + 1) % 10)
        assert lookup.valid(bad) == render.nrr.id_valid(bad) is False


@pytest.mark.parametrize("raw,norm,ext,verdict", [
    ("DF000000000389", "DF000000000389", "", "ok"),
    (" df 0000-0000-03 89 ", "DF000000000389", "", "ok"),
    ("DF000000000389.json", "DF000000000389", "json", "ok"),
    ("DF000000000389.HTML", "DF000000000389", "html", "ok"),
    ("DF000000000388", "DF000000000388", "", "check"),
    ("DF00000000038", "DF00000000038", "", "shape"),
    ("NCT01739348", "NCT01739348", "", "shape"),
    ("", "", "", "shape"),
    ("DF" + mod97("9000000001"), "DF" + mod97("9000000001"), "", "draft"),
    ("DF000000000195", "DF000000000195", "", "example"),
    ("DF000000000292", "DF000000000292", "", "example"),
])
def test_judge(raw, norm, ext, verdict):
    assert lookup.judge(raw) == (norm, ext, verdict)


def test_examples_match_the_store_reservations():
    reserved = json.loads((STORE / "ledger" / "reserved.json").read_text()) if STORE.is_dir() else None
    if reserved:
        assert set(lookup.EXAMPLES) == {r["id"] for r in reserved["reserved"]}
    assert all(render.nrr.id_valid(x) for x in lookup.EXAMPLES)


def get(path):
    status, headers, body = lookup.answer(path)
    return status, headers, body.decode("utf-8")


def test_lookup_alone_is_the_form():
    status, headers, body = get("/lookup")
    assert status == 200 and '<form class="ask" action="/lookup"' in body
    assert ">Look up an ID</a>" not in body.split('<div id="dmenu"')[1]   # in no Menu since Day 11 (request 49)
    assert '<a class="back" href="/">Back to DeepFind</a>' in body and '<nav class="fnav"' in body
    assert '<link rel="canonical" href="https://deepfind.com/lookup">' in body


def test_an_issued_id_goes_to_its_record():
    assert get("/lookup?id=DF000000000389")[:2] == (302, {"Location": "/r/DF000000000389", "Cache-Control": "no-store"})
    assert get("/lookup?id=df000000000389.json")[1]["Location"] == "/r/DF000000000389.json"
    # a miswritten address under /r/ goes to the right one, through either form the platform may pass
    assert get("/r/df000000000389")[1]["Location"] == "/r/DF000000000389"
    assert get("/api/lookup?missing=1&id=df000000000389.txt")[1]["Location"] == "/r/DF000000000389.txt"
    assert get("/r/DF000000000389.HTML")[1]["Location"] == "/r/DF000000000389"


def test_a_well_formed_id_with_no_record_says_so_and_never_redirects():
    rid = "DF" + mod97("0000999999")
    status, headers, body = get(f"/r/{rid}")
    assert status == 404 and "Location" not in headers and f"No record has the ID {rid} yet" in body
    assert 'name="robots" content="noindex' in body      # "noindex, nofollow" while launch.json keeps crawlers closed
    status, _, body = get(f"/api/lookup?missing=1&id={rid}")
    assert status == 404 and "not issued" in body
    # through the form: answered there, never sent on
    status, headers, body = get(f"/lookup?id={rid}")
    assert status == 200 and "Location" not in headers and "has not issued it" in body


# Audit of 3 Dec 2026, finding 2: a direct call (/api/lookup?missing=1&id=<issued>) made the old function say an issued
# record was not issued. Whether an ID is issued now comes only from ISSUED, written from the store.
@pytest.mark.parametrize("path", ["/api/lookup?missing=1&id=DF000000000389", "/api/lookup?missing=1&id=DF000000000389.json",
                                  "/r/DF000000000389", "/r/%44F000000000389", "/r/DF000000000389%2Ejson",
                                  "/api/lookup?missing=1&id=DF000000000389", "LAST"])
def test_an_issued_id_is_never_called_unissued(path):
    # a redirect to the record, or, where the record's own address reached the function, "issued, but did not load"
    if path == "LAST":
        path = f"/lookup?id={id_of(max(b for a, b in lookup.ISSUED))}"
    status, headers, body = get(path)
    assert (status == 302 and re.fullmatch(r"/r/DF\d{12}(\.json|\.txt)?", headers["Location"])
            and lookup.issued(headers["Location"][3:17])) or (status == 503 and "is issued" in body)
    assert "not issued" not in body and "has not issued" not in body


def test_issued_comes_from_the_store_numbers_only():
    assert lookup.ISSUED and all(isinstance(a, int) and a <= b for a, b in lookup.ISSUED)
    top = max(b for a, b in lookup.ISSUED)
    assert lookup.issued("DF000000000389") and lookup.issued(id_of(top))
    assert not lookup.issued(id_of(top + 1))
    numbers = {k for a, b in lookup.ISSUED for k in range(a, b + 1)}
    for x in lookup.EXAMPLES:
        assert lookup.issued(x) == (int(x[2:12]) in numbers)


# Audit of 3 Dec 2026, finding 3: digits of other scripts crashed the old function or got a false "no record"; the format
# takes ASCII digits only. Zero-width characters in a pasted ID (finding 9) are dropped.
@pytest.mark.parametrize("raw", ["DF\uff10\uff10\uff10\uff10\uff10\uff10\uff10\uff10\uff10\uff13\uff18\uff19",   # fullwidth
                                 "DF\u0660\u0660\u0660\u0660\u0660\u0660\u0660\u0660\u0660\u0663\u0668\u0669",   # Arabic-Indic
                                 "\uff24\uff26000000000389", "DF000000\u200b000389", "\ufeffDF000000000389\u2060"])
def test_other_scripts_and_invisible_characters_read_as_the_id(raw):
    assert lookup.judge(raw)[::2] == ("DF000000000389", "ok")
    status, headers, _ = get("/lookup?id=" + quote(raw))
    assert status == 302 and headers["Location"] == "/r/DF000000000389"
    headers["Location"].encode("ascii")


def test_a_draft_in_other_digits_is_still_a_draft():
    d = "DF" + mod97("9000000001")
    other = "DF" + "".join(chr(0x0660 + int(c)) for c in d[2:])
    assert lookup.judge(other)[2] == "draft"


def test_not_an_id_gives_no_id_in_the_data():
    status, _, body = get("/r/hello.json")
    assert status == 404 and json.loads(body)["id"] is None


# Audit of 3 Dec 2026, finding 4: the check catches every single wrong digit and every swap of neighbours, not every error.
def test_what_the_check_digits_promise_holds_for_every_issued_id():
    ids = [json.loads(x)["id"] for x in (STORE / "ledger" / "issued.jsonl").read_text().splitlines()] if STORE.is_dir() else ["DF000000000389"]
    for df_id in ids:
        d = df_id[2:]
        for i in range(12):
            for c in "0123456789":
                if c != d[i]:
                    assert not lookup.valid("DF" + d[:i] + c + d[i + 1:])
            if i < 11 and d[i] != d[i + 1]:
                assert not lookup.valid("DF" + d[:i] + d[i + 1] + d[i] + d[i + 2:])
    assert "never leads" not in build.lookup_form() and "never leads" not in lookup.message("DF000000000388", "check")[1]


@pytest.mark.parametrize("raw,phrase,reason", [
    ("DF000000000388", "fails the ID check", "fails_check_digits"),
    ("DF" + mod97("9000000001"), "is a draft ID", "draft_id"),
    ("RESERVED", "is never issued", "reserved_not_issued"),
    ("hello", "That is not a DeepFind ID", "not_an_id"),
])
def test_every_miss_says_what_is_wrong_in_the_form_asked_for(raw, phrase, reason):
    if raw == "RESERVED":
        waiting = [x for x in sorted(lookup.EXAMPLES) if not lookup.issued(x)]
        if not waiting:
            pytest.skip("both reserved examples are issued")
        raw = waiting[0]
    status, headers, body = get(f"/r/{raw}")
    assert status == 404 and phrase in body and headers["Content-Type"].startswith("text/html")
    status, headers, body = get(f"/r/{raw}.json")
    data = json.loads(body)
    assert status == 404 and headers["Content-Type"].startswith("application/json")
    assert data["found"] is False and data["reason"] == reason and phrase in data["message"]
    status, headers, body = get(f"/r/{raw}.txt")
    assert status == 404 and headers["Content-Type"].startswith("text/plain") and body.startswith(lookup.message(*lookup.judge(raw)[::2])[0])
    status, _, body = get(f"/lookup?id={raw}")
    assert status == 200 and phrase in body and 'content="noindex' in body


def test_what_was_typed_is_escaped_back_into_the_form():
    status, _, body = get('/lookup?id=%22%3E%3Cscript%3Ealert(1)%3C/script%3E')
    assert "<script>" not in body and "&quot;&gt;&lt;script&gt;" in body


def test_the_handler_over_http():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), lookup.handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
        c.request("GET", "/lookup?id=DF000000000389")
        r = c.getresponse(); r.read()
        assert r.status == 302 and r.getheader("Location") == "/r/DF000000000389"
        c.request("HEAD", "/r/DF000000000388.json")
        r = c.getresponse(); r.read()
        assert r.status == 404 and r.getheader("Content-Type").startswith("application/json")
    finally:
        srv.shutdown()


# ---------- the build and its check ----------

@pytest.fixture(scope="module")
def site(tmp_path_factory):
    if not (STORE / "records").is_dir():
        pytest.skip("run build.sh first: it fetches the store")
    out = tmp_path_factory.mktemp("site") / "public"
    info = build.build(STORE, out)
    return out, info


@needs_store
def test_the_built_site_passes_its_check(site):
    out, info = site
    assert check_site.check(STORE, out) == []
    assert info["records"] == sum(1 for _ in (STORE / "records").rglob("*.json"))


@needs_store
def test_no_static_page_shadows_the_lookup(site):
    out, _ = site
    assert not (out / "lookup.html").exists() and not (out / "lookup").exists()


def tampered(site, tmp_path):
    out, _ = site
    copy = tmp_path / "public"
    shutil.copytree(out, copy)
    return copy


@needs_store
@pytest.mark.parametrize("damage,expect", [
    ("data_changed", "not the store's file byte for byte"),
    ("page_removed", ".html missing"),
    ("stray_file", "not an issued record"),
    ("draft_id", "holds a draft ID"),
    ("library_short", "library: lists"),
    ("bulk_changed", "SHA-256 does not match"),
    ("broken_link", "which is not on the site"),
    ("count_wrong", "the store's counts are"),
    ("canonical_wrong", "canonical address"),
    ("noindex", "does not carry robots"),
    ("kind_not_held", "the store holds no such record"),
    ("kind_synonym", "the store holds no such record"),
    ("kind_split_by_markup", "the store holds no such record"),
    ("kind_in_title", "the store holds no such record"),
    ("kind_on_404", "the store holds no such record"),
    ("source_not_held", "no record from it"),
    ("origin_not_held", "no record in the store came that way"),
    ("count_unknown", "the store's counts are"),
    ("kind_synonym_2", "the store holds no such record"),
    ("kind_across_blocks", "the store holds no such record"),
    ("source_cochrane", "no record from it"),
    ("origin_sent_in", "no record in the store came that way"),
    ("tier_claim", "differs from site-text.txt"),
    ("vague_count", "a count on the site is the store's exact number"),
    ("record_footer", "the store holds no such record"),
    ("txt_last_line", "no record from it"),
])
def test_the_check_catches_damage(site, tmp_path, damage, expect):
    copy = tampered(site, tmp_path)
    first = sorted((copy / "r").glob("DF*.json"))[0]
    rid = first.stem
    page = copy / "r" / f"{rid}.html"
    if damage == "data_changed":
        first.write_bytes(first.read_bytes().replace(b'"summary"', b'"summary" ', 1))
    elif damage == "page_removed":
        page.unlink()
    elif damage == "stray_file":
        top = max(json.loads(x)["number"] for x in (STORE / "ledger" / "issued.jsonl").read_text().splitlines() if x.strip())
        (copy / "r" / f"{id_of(top + 5)}.html").write_text("x")
    elif damage == "draft_id":
        (copy / "index.html").write_text((copy / "index.html").read_text() + "DF" + mod97("9000000001"))
    elif damage == "library_short":
        lib = copy / "r" / "index.html"
        lib.write_text(lib.read_text().replace(f'<a class="s" href="/r/{rid}">', "<a>", 1))
    elif damage == "bulk_changed":
        (copy / "bulk" / "deepfind-records.jsonl").write_bytes((copy / "bulk" / "deepfind-records.jsonl").read_bytes() + b"\n")
    elif damage == "broken_link":
        (copy / "index.html").write_text((copy / "index.html").read_text().replace('href="/bulk"', 'href="/bulk2"', 1))
    elif damage == "count_wrong":
        (copy / "index.html").write_text(re.sub(r"\d[\d,]* so far", "999,999 so far", (copy / "index.html").read_text(), count=1))
    elif damage == "canonical_wrong":
        page.write_text(page.read_text().replace(f'href="https://deepfind.com/r/{rid}"', 'href="https://deepfind.com/r/x"', 1))
    elif damage == "kind_not_held":
        (copy / "index.html").write_text((copy / "index.html").read_text().replace("</main>", "<p>results nobody could repeat</p></main>", 1))
    elif damage in ("kind_synonym", "kind_split_by_markup", "kind_in_title", "kind_on_404", "source_not_held",
                    "origin_not_held", "count_unknown"):
        f = copy / ("404.html" if damage == "kind_on_404" else "index.html")
        t = f.read_text()
        t = {"kind_synonym": t.replace("</main>", "<p>Null findings and dead-end methods.</p></main>", 1),
             "kind_split_by_markup": t.replace("</main>", "<p>methods that hit a dead <em>end</em></p></main>", 1),
             "kind_in_title": t.replace("<title>", "<title>Failed replications | ", 1),
             "kind_on_404": t.replace("</main>", "<p>results nobody could repeat</p></main>", 1),
             "source_not_held": t.replace("</main>", "<p>Records from PubMed and OSF.</p></main>", 1),
             "origin_not_held": t.replace("</main>", "<p>Deposited by researchers and AI agents.</p></main>", 1),
             "count_unknown": t.replace("</main>", "<p>300 clinical trials stopped early.</p></main>", 1)}[damage]
        f.write_text(t)
    elif damage in ("kind_synonym_2", "kind_across_blocks", "source_cochrane", "origin_sent_in", "tier_claim", "vague_count"):
        f = copy / "index.html"
        extra = {"kind_synonym_2": "<p>Trials with no significant effect.</p>",
                 "kind_across_blocks": "<p>methods at a dead</p><p>end</p>",
                 "source_cochrane": "<p>Reviews from Cochrane.</p>",
                 "origin_sent_in": "<p>Sent in by researchers and AI agents.</p>",
                 "tier_claim": "<p>Every record is from a peer-reviewed paper.</p>",
                 "vague_count": "<p>1,000+ records.</p>"}[damage]
        f.write_text(f.read_text().replace("</main>", extra + "</main>", 1))
    elif damage == "record_footer":
        page.write_text(page.read_text().replace("</footer>", "<p>Also failed reproductions.</p></footer>", 1))
    elif damage == "txt_last_line":
        t = copy / "r" / f"{rid}.txt"
        t.write_text(t.read_text().rstrip() + "\nRecords from PubMed.\n")
    elif damage == "noindex":
        page.write_text(re.sub(r'name="robots" content="[^"]*"', 'name="robots" content="none"', page.read_text(), count=1))
    errs = check_site.check(STORE, copy) + check_site.check_text(STORE, copy)
    # a kind the store comes to hold is no longer false; the sentence still waits for approval (seventh check)
    kind = {"kind_not_held": "failed_replication", "kind_on_404": "failed_replication", "kind_in_title": "failed_replication",
            "kind_synonym": "null_result", "kind_split_by_markup": "method_dead_end", "kind_across_blocks": "method_dead_end",
            "kind_synonym_2": "null_result", "record_footer": "failed_reproduction"}.get(damage)
    held = {json.loads(p.read_text())["failure_type"] for p in (STORE / "records").rglob("*.json")}
    if kind in held:
        expect = "differs from site-text.txt" if damage != "record_footer" else expect
    assert any(expect in e for e in errs), errs


@needs_store
def test_every_record_page_says_the_same_as_the_store(site):
    out, _ = site
    for p in (STORE / "records").rglob("*.json"):
        r = json.loads(p.read_text())
        assert (out / "r" / f"{r['id']}.json").read_bytes() == p.read_bytes()
        assert r["id"][:3] != "DF9"


# a record still at version 1 whose first line says "was terminated", read from the store (L-page-19)
V2_ID = next((json.loads(p.read_text(encoding="utf-8"))["id"] for p in sorted((STORE / "records").rglob("*.json"))
              if json.loads(p.read_text(encoding="utf-8"))["version"] == 1
              and "was terminated" in json.loads(p.read_text(encoding="utf-8"))["summary"]), "DF000000014454") \
    if (STORE / "records").is_dir() else "DF000000014454"


def store_with_v2(tmp_path, material=True):
    """the store with one record at version 2, made as review/issue.py --correct makes it (round 5, 6 Dec 2026): version 1
    kept byte for byte under versions/, the record's next version re-hashed, and a "corrected" ledger line"""
    store = tmp_path / "store"
    shutil.copytree(STORE, store, ignore=shutil.ignore_patterns(".git"))
    sys.path.insert(0, str(ROOT / "negative-result-record"))
    try:
        import nrr
    finally:
        sys.path.remove(str(ROOT / "negative-result-record"))
    p = store / "records" / f"{int(V2_ID[2:12]) // 1000:07d}" / f"{V2_ID}.json"
    first = p.read_bytes()
    kept = store / "versions" / f"{int(V2_ID[2:12]) // 1000:07d}" / V2_ID / "v1.json"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(first)
    r = json.loads(first)
    r["summary"] = r["summary"].replace("was terminated", "was stopped", 1)
    assert r["summary"] != json.loads(first)["summary"]
    r["version"], r["dates"]["updated"] = 2, "2026-12-06"
    r["content_hash"] = nrr.content_hash(r)
    p.write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with open(store / "ledger" / "issued.jsonl", "a", encoding="utf-8") as fh:
        # the keys review/issue.py's correct() writes, in its order
        fh.write(json.dumps({"id": V2_ID, "number": int(V2_ID[2:12]), "version": 2, "event": "corrected",
                             "date": "2026-12-06", "source": {k: r["source"].get(k) for k in ("name", "record_id", "url")},
                             "draft_id": "DF900000000001", "content_hash": r["content_hash"], "run": "47190096579",
                             "mapper": "DeepFind ClinicalTrials.gov mapper 0.13.1",
                             "why": "A test: the first line says how the trial ended in other words.",
                             "changed": ["summary"], "material": material,
                             "checks": {"gate": "ok", "scans": "none of 43 find it (test)", "open_gold_items": "none",
                                        "blind_read": {"verdict": "ok", "agent": "A-test"}}}, ensure_ascii=False) + "\n")
    return store


@needs_store
def test_the_repositorys_docs_say_nothing_a_version_2_made_false(tmp_path):
    # L-docs-11 (6 Dec 2026): with 66 records at version 2 live, README.md still said the lookup answers "no such version
    # (every record is at version 1 so far)"; the pages are held by site-text.txt, the docs were held by nothing
    stored = {}
    for p in (STORE / "records").rglob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        stored[r["id"]] = (p, r)
    assert check_site.check_docs(stored) == []                     # the README as committed
    corrected = {"DF-test": (None, {"version": 2})}
    first_only = {"DF-test": (None, {"version": 1})}
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for s in check_site.STALE_ONCE_CORRECTED:
        (tmp_path / "README.md").write_text(readme + "\nIt answers no such version (" + s.capitalize() + " so far).\n",
                                            encoding="utf-8")
        assert check_site.check_docs(corrected, tmp_path), s
        assert check_site.check_docs(first_only, tmp_path) == [], s
    # the sentence as it stood, broken across lines as Markdown may hold it
    (tmp_path / "README.md").write_text(readme + "\nno such version (every record is at\nversion 1 so far)\n", encoding="utf-8")
    assert check_site.check_docs(corrected, tmp_path)


@needs_store
def test_a_record_at_version_2_is_served_with_its_earlier_version_kept(tmp_path, monkeypatch):
    """L-page-47 (6 Dec 2026): version serving was written and never run on a store holding a version 2. The built site of
    such a store passes every check but the lookup's table, which only build.py --function writes; each way an earlier
    version can go wrong stops it."""
    store = store_with_v2(tmp_path)
    out = tmp_path / "public"
    build.build(store, out)
    # the lookup's table as build.py --function writes it for this store, in a copy of the site's own files
    here = tmp_path / "site"
    shutil.copytree(ROOT, here, ignore=shutil.ignore_patterns(".git", "public", "_records", "_pydeps", "__pycache__", "tests"))
    fn = here / "api" / "lookup.py"
    s = fn.read_text(encoding="utf-8")
    a, b = s.index(build.FUNCTION_START), s.index(build.FUNCTION_END) + len(build.FUNCTION_END)
    fn.write_text(s[:a] + build.function_block(store) + s[b:], encoding="utf-8")
    fn = here / "api" / "search.py"                   # the search's index for this store too (Day 11)
    s = fn.read_text(encoding="utf-8")
    a, b = s.index(build.SEARCH_START), s.index(build.SEARCH_END) + len(build.SEARCH_END)
    fn.write_text(s[:a] + build.search_block(store) + s[b:], encoding="utf-8")
    monkeypatch.setattr(check_site, "HERE", here)
    assert check_site.check(store, out) == []
    page = (out / "r" / f"{V2_ID}.html").read_text(encoding="utf-8")
    assert "<dt>Version</dt><dd>2, the current version, corrected on" in page and 'id="versions"' in page
    assert f'<link rel="predecessor-version" href="https://deepfind.com/r/{V2_ID}/v1">' in page
    kept = store / "versions" / f"{int(V2_ID[2:12]) // 1000:07d}" / V2_ID / "v1.json"
    assert (out / "r" / V2_ID / "v1.json").read_bytes() == kept.read_bytes()
    old = (out / "r" / V2_ID / "v1.html").read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex, ' in old and 'rel="canonical"' not in old
    doc = json.loads((out / "r" / V2_ID / "versions.json").read_text(encoding="utf-8"))
    assert doc["current_version"] == 2 and [v["version"] for v in doc["versions"]] == [1, 2]
    # the lookup sends an earlier version to its own address, the current one to the record, a later one nowhere
    monkeypatch.setattr(lookup, "VERSIONS", {V2_ID: 2})
    assert lookup.answer(f"/lookup?id={V2_ID}/v1")[1].get("Location") == f"/r/{V2_ID}/v1"
    assert lookup.answer(f"/lookup?id={V2_ID}/v2")[1].get("Location") == f"/r/{V2_ID}"
    assert lookup.answer(f"/lookup?id={V2_ID}/v3")[0] != 302
    damages = [
        (out / "r" / V2_ID / "v1.json", lambda t: t.replace("was terminated", "was ended", 1), "byte for byte"),
        (out / "r" / V2_ID / "v1.html", lambda t: re.sub(r'content="noindex, (no)?follow"', 'content="index, follow"', t),
         "noindex"),
        (out / "r" / V2_ID / "v1.html", lambda t: t.replace("<strong>An earlier version.</strong>", ""),
         "earlier version"),
        (out / "r" / V2_ID / "versions.json", lambda t: t.replace('"current_version": 2', '"current_version": 1'),
         "versions.json is not its ledger lines"),
        (out / "r" / f"{V2_ID}.html", lambda t: t.replace("<strong>Corrected on ", "<strong>Changed on "),
         "is not said under its first line"),
        (out / "r" / f"{V2_ID}.html", lambda t: t.replace("2, the current version, corrected on", "2, the current version, on"),
         "'Version'"),
    ]
    for f, change, expect in damages:
        was = f.read_text(encoding="utf-8")
        f.write_text(change(was), encoding="utf-8")
        assert f.read_text(encoding="utf-8") != was, f"the damage did not apply: {expect}"
        hit = check_site.check(store, out)
        f.write_text(was, encoding="utf-8")
        assert any(expect in e for e in hit), (expect, hit[:5])


def test_vercel_config():
    v = json.loads((ROOT / "vercel.json").read_text())
    assert v["outputDirectory"] == "public" and v["buildCommand"] == "sh build.sh"
    assert v["cleanUrls"] is True and v["trailingSlash"] is False
    assert v["rewrites"] == check_site.REWRITES               # exactly, in order (A-90: a dict kept the last duplicate)
    lock = dict(line.split("=", 1) for line in (ROOT / "site.lock").read_text().splitlines() if "=" in line and not line.startswith("#"))
    assert len(lock["RECORDS_COMMIT"]) == 40 and len(lock["FORMAT_COMMIT"]) == 40
    # 4 Dec 2026: the old portal is off deepfind.com in every form (GitHub only); nothing here leads there
    raw = (ROOT / "vercel.json").read_text()
    assert "radar.deepfind.com" not in raw and "webworksa1.github.io" not in raw
    assert v.get("redirects") == [check_site.LIBRARY_REDIRECT] + check_site.VERSION_REDIRECTS     # D2 of 8 Dec: /library      # only the version parameter's (A-87, L-page-35)
    assert check_site.check_headers() == []   # L-page-15 was claim-false: this test never read the headers (A-89)


@needs_store
def test_nothing_leads_to_the_old_portal_and_no_redirect_takes_this_sites_addresses(site):
    out, _ = site
    assert check_site.check_redirects(out) == []


@needs_store
@pytest.mark.parametrize("href", ["https://radar.deepfind.com/", "https://webworksa1.github.io/deepfind-com/radar.html"])
def test_a_page_naming_the_old_portal_stops_the_build(site, tmp_path, href):
    copy = tampered(site, tmp_path)
    f = copy / "index.html"
    f.write_text(f.read_text().replace("</main>", f'<a href="{href}">Radar</a></main>', 1))
    assert any("the old portal is not part of this site" in e for e in check_site.check_redirects(copy))


@needs_store
@pytest.mark.parametrize("bad,expect", [
    ({"source": "/radar", "destination": "https://radar.deepfind.com/radar.html", "permanent": True}, "names radar.deepfind.com"),
    ({"source": "/ads.txt", "destination": "https://webworksa1.github.io/deepfind-com/ads.txt", "permanent": True}, "names webworksa1.github.io/deepfind-com"),
    ({"source": "/r/:path*", "destination": "https://example.org/r/:path*", "permanent": True}, "an address of this site"),
    ({"source": "/lookup", "destination": "https://example.org/lookup", "permanent": True}, "an address of this site"),
    ({"source": "/bulk/:path*", "destination": "https://example.org/bulk/:path*", "permanent": True}, "an address of this site"),
    ({"source": "/index", "destination": "https://example.org/", "permanent": True}, "an address of this site"),
    ({"source": "/privacy", "destination": "https://example.org/privacy", "permanent": True}, "an address of this site"),
    ({"source": "/search", "destination": "https://example.org/search", "permanent": True}, "an address of this site"),
    ({"source": "/videos.html", "destination": "https://example.org/videos.html", "permanent": True}, "strips before redirects"),
    ({"source": "/:page(radar|tools)", "destination": "https://example.org/:page", "permanent": True}, "cannot prove"),
])
def test_a_redirect_that_could_take_this_sites_addresses_stops_the_build(site, tmp_path, monkeypatch, bad, expect):
    out, _ = site
    fake = tmp_path / "here"
    fake.mkdir()
    v = json.loads((ROOT / "vercel.json").read_text())
    v["redirects"] = v.get("redirects", []) + [bad]
    (fake / "vercel.json").write_text(json.dumps(v))
    monkeypatch.setattr(check_site, "HERE", fake)
    assert any(expect in e for e in check_site.check_redirects(out))


@needs_store
def test_a_stale_issued_list_stops_the_build(site, tmp_path, monkeypatch):
    out, _ = site
    fake = tmp_path / "site"
    (fake / "api").mkdir(parents=True)
    src, k = re.subn(r"^ISSUED = .*$", "ISSUED = [(3, 4)]", (ROOT / "api" / "lookup.py").read_text(), flags=re.M)
    assert k == 1
    (fake / "api" / "lookup.py").write_text(src)
    shutil.copy(ROOT / "api" / "search.py", fake / "api" / "search.py")   # the search function (Day 11)
    monkeypatch.setattr(check_site, "HERE", fake)
    assert any("ISSUED holds" in e for e in check_site.check(STORE, out))


@needs_store
def test_the_home_page_says_what_the_store_holds(site):
    out, _ = site
    s = (out / "index.html").read_text()
    recs = [json.loads(p.read_text()) for p in (STORE / "records").rglob("*.json")]
    assert f"So far it holds {html.escape(build.holdings(recs))}." in s
    held = {r["failure_type"] for r in recs}
    main = s.split("<main>")[1].split("</main>")[0]
    for kind, words in check_site.KIND_WORDS.items():
        if kind not in held:
            assert not re.search(words, check_site.visible(main), re.I), kind


def test_holdings_for_a_mixed_library():
    rs = [{"source": {"name": "ClinicalTrials.gov"}, "failure_type": "stopped_early"}] * 3 + \
         [{"source": {"name": "FReD"}, "failure_type": "failed_replication"}]
    assert build.holdings(rs) == "3 clinical trials stopped early, from ClinicalTrials.gov, and 1 attempt that did not replicate, from FReD"
    # fourth issue, 21 Dec 2026: the home page said "25 attempts … from the Null Registry" with one of them withdrawn
    gone = {"source": {"name": "FReD"}, "failure_type": "failed_replication", "status": "withdrawn"}
    assert build.holdings(rs + [gone]) == ("3 clinical trials stopped early, from ClinicalTrials.gov, and 1 attempt that did "
                                           "not replicate, from FReD; 1 more was withdrawn")


# The re-check of 3 Dec 2026 (after ab28c16)
def test_a_worked_examples_id_is_never_served_even_if_issued_held_it(monkeypatch):
    # format 0.1.1 (5 Dec 2026): the worked examples' IDs are never issued; the lookup said they went to their records
    # once issued, the policy 0.1.1 dropped (lesson audit, A-89 item 18)
    monkeypatch.setattr(lookup, "ISSUED", [(1, 242)])
    for x in ("DF000000000195", "df000000000195.json", "DF000000000292"):
        status, headers, body = get(f"/lookup?id={x}")
        assert status == 200 and "Location" not in headers and "never issued" in body


def test_the_records_own_address_never_redirects_to_itself():
    for path in ("/r/DF000000000389", "/r/DF000000000389.json"):
        status, headers, body = get(path)
        assert status == 503 and "Location" not in headers and "is issued" in body and "not issued" not in body
    status, _, body = get("/r/DF000000000389.json")
    assert json.loads(body)["found"] is True


# Third check of 3 Dec 2026: a direct call with an issued ID got a false 503 ("did not load", found: false).
@pytest.mark.parametrize("path", ["/api/lookup?missing=1&id=DF000000000389", "/api/lookup?missing=1&id=DF000000000389.json",
                                  "/api/lookup?missing=1&id=DF000000000389.txt"])
def test_a_direct_call_with_an_issued_id_goes_to_the_record(path):
    status, headers, _ = get(path)
    assert status == 302 and headers["Location"].startswith("/r/DF000000000389")


def test_a_huge_version_number_is_answered_not_crashed():
    for path in ("/r/DF000000000389/v" + "9" * 5000, "/api/lookup?missing=1&id=DF000000000389/v" + "9" * 5000):
        status, _, _ = get(path)
        assert status in (200, 404)


def test_versions_in_every_form():
    assert get("/lookup?id=DF000000000389/v1")[1]["Location"] == "/r/DF000000000389"
    assert get("/r/DF000000000389.json/v1")[1]["Location"] == "/r/DF000000000389.json"
    status, _, body = get("/r/DF000000000389/v3.json")
    assert status == 404 and json.loads(body)["found"] is True


def test_two_ids_in_one_address_get_neither():
    status, headers, _ = get("/api/lookup?missing=1&id=DF000000000389&id=DF000000000486")
    assert status == 400 and "Location" not in headers
    assert get("/lookup?id=DF000000000389&id=df000000000389")[0] == 302      # the same ID twice is one ID


@pytest.mark.parametrize("raw", ["\u200fDF000000000389\u200e", "\u202bDF000000000389\u202c", "\u2067DF000000000389\u2069",
                                 "DF\u2010000000000389", "DF\u2013000\u2011000\u2212000389", "DF\u00a0000000000389"])
def test_direction_marks_and_dashes_in_a_pasted_id(raw):
    assert lookup.judge(raw)[::2] == ("DF000000000389", "ok")


def test_the_hint_promises_only_what_the_check_catches():
    assert build.lookup_form().endswith("every swap of two neighbouring digits.</p>")
    assert "another record" not in build.lookup_form()


def test_versions():
    assert get("/r/DF000000000389/v1")[1]["Location"] == "/r/DF000000000389"
    assert get("/r/DF000000000389/v1.json")[1]["Location"] == "/r/DF000000000389.json"
    assert get("/api/lookup?missing=1&id=DF000000000389/v1.txt")[1]["Location"] == "/r/DF000000000389.txt"
    status, _, body = get("/r/DF000000000389/v2.json")
    assert status == 404 and json.loads(body)["reason"] == "no_such_version"
    status, _, body = get("/r/DF000000000388/v1")
    assert status == 404 and "fails the ID check" in body


def test_running_number_zero_is_never_issued():
    rid = "DF" + mod97("0000000000")
    status, _, body = get(f"/r/{rid}.json")
    assert status == 404 and json.loads(body)["reason"] == "never_issued"


@needs_store
def test_check_site_reads_the_value_python_uses(site, tmp_path, monkeypatch):
    out, _ = site
    fake = tmp_path / "site"
    (fake / "api").mkdir(parents=True)
    (fake / "api" / "lookup.py").write_text((ROOT / "api" / "lookup.py").read_text() + "\nISSUED = [(3, 4)]\n")
    shutil.copy(ROOT / "api" / "search.py", fake / "api" / "search.py")   # the search function (Day 11)
    shutil.copy(ROOT / "build.py", fake / "build.py")
    shutil.copy(ROOT / "render.py", fake / "render.py")
    shutil.copy(ROOT / "launch.json", fake / "launch.json")
    monkeypatch.setattr(check_site, "HERE", fake)
    errs = check_site.check(STORE, out)
    assert any("ISSUED holds" in e for e in errs)


@needs_store
def test_check_site_checks_the_functions_footer_and_hint(site, tmp_path, monkeypatch):
    out, _ = site
    fake = tmp_path / "site"
    (fake / "api").mkdir(parents=True)
    (fake / "api" / "lookup.py").write_text((ROOT / "api" / "lookup.py").read_text().replace("every swap", "almost every swap", 1))
    shutil.copy(ROOT / "api" / "search.py", fake / "api" / "search.py")   # the search function (Day 11)
    monkeypatch.setattr(check_site, "HERE", fake)
    assert any("run build.py --function" in e for e in check_site.check(STORE, out))


@needs_store
@pytest.mark.parametrize("change,expect", [
    ("FOOTER = \"<p>changed</p>\"", "FOOTER as served"),
    ("def issued(df_id):\n    return True", "issued("),
    ("def valid(df_id):\n    return df_id.startswith('DF')", "valid("),
])
def test_check_site_checks_the_function_as_python_serves_it(site, tmp_path, monkeypatch, change, expect):
    out, _ = site
    fake = tmp_path / "site"
    (fake / "api").mkdir(parents=True)
    (fake / "api" / "lookup.py").write_text((ROOT / "api" / "lookup.py").read_text() + "\n" + change + "\n")
    shutil.copy(ROOT / "api" / "search.py", fake / "api" / "search.py")   # the search function (Day 11)
    for f in ("build.py", "render.py", "launch.json"):
        shutil.copy(ROOT / f, fake / f)
    (fake / "negative-result-record").symlink_to(ROOT / "negative-result-record")
    monkeypatch.setattr(check_site, "HERE", fake)
    assert any(expect in e for e in check_site.check(STORE, out))


# Fourth check of 3 Dec 2026
@pytest.mark.parametrize("raw", ["https://deepfind.com/r/DF000000000389", "deepfind.com/r/DF000000000389", "/r/DF000000000389",
                                 "DF000000000389/", "http://www.deepfind.com/r/df000000000389.json", " r/DF000000000389 "])
def test_a_pasted_address_reads_as_its_id(raw):
    status, headers, _ = get("/lookup?id=" + quote(raw))
    assert status == 302 and headers["Location"].startswith("/r/DF000000000389")


def test_the_form_answers_anything_with_a_slash():
    status, _, body = get("/lookup?id=" + quote("<script>x</script>"))
    assert status == 200 and "That is not a DeepFind ID" in body and "<script>" not in body


def test_any_version_number_is_answered_as_a_version():
    status, _, body = get("/r/DF000000000389/v1000000.json")
    assert status == 404 and json.loads(body)["reason"] == "no_such_version"
    assert get("/r/DF000000000389/v0001")[1]["Location"] == "/r/DF000000000389"


def test_the_same_id_with_and_without_a_version_is_one_id():
    assert get("/lookup?id=DF000000000389/v1&id=DF000000000389")[0] != 400


def test_the_tests_run_once_in_ci_check_site_on_every_build_and_the_function_leaves_the_site_out():
    # Web, 6 Dec 2026: the tests left Vercel's build (11 of its 12 minutes, billed as build minutes, on top of three runs in
    # CI). The job site-tests runs them once per push, and Vercel's Deployment Check holds deepfind.com until it passes;
    # the store's check and check_site stay in every build, unconditionally, on the files Vercel serves.
    sh = (ROOT / "build.sh").read_text()
    flag = 'if [ "${RUN_TESTS:-0}" = "1" ]; then'
    assert sh.index("check_store.py") < sh.index("check_site.py") < sh.index(flag) < sh.index("-m pytest")
    assert "check_s" not in sh[sh.index(flag):]
    ci = (ROOT / ".github" / "workflows" / "test.yml").read_text()
    assert "\n  site-tests:\n" in ci and ci.count("RUN_TESTS=1 sh build.sh") == 1 and "pytest" not in ci
    assert ci.index("separators=(',', ':')") < ci.index("RUN_TESTS=1 sh build.sh")   # on vercel.json as Vercel sees it
    # 1 Jan 2027: in parts, each test in exactly one, and site-tests passes only when every part did
    n = int(re.search(r"TEST_PART=\$\{\{ matrix\.part \}\}/(\d+) RUN_TESTS=1", ci)[1])
    assert json.loads(re.search(r"\n        part: (\[.*?\])\n", ci)[1]) == list(range(n))
    import conftest
    every = list(range(1003))
    assert sorted(x for k in range(n) for x in conftest.in_part(every, f"{k}/{n}")) == every
    last = ci[ci.index("\n  site-tests:\n"):]
    assert "needs: part" in last and "if: ${{ always() }}" in last and \
        'test "${{ needs.part.result }}" = "success"' in last and "continue-on-error" not in ci
    assert "/tests/" not in (ROOT / ".vercelignore").read_text()
    v = json.loads((ROOT / "vercel.json").read_text())
    assert "public" in v["functions"]["api/lookup.py"]["excludeFiles"]


@needs_store
@pytest.mark.parametrize("extra,expect", [
    ("<p>Failed experiments in physics and chemistry.</p>", "differs from site-text.txt"),
    ("<p>Every record is checked by medical experts.</p>", "differs from site-text.txt"),
    ('<img alt="Null results from 12 registries">', "the store holds no such record"),
    ("<p>dead&shy;ends</p>", "the store holds no such record"),
    ("<p>Records from Retraction Watch.</p>", "no record from it"),
    ("<p>from 12 registries</p>", "the store's counts are"),
])
def test_the_check_reads_more_kinds_of_claim(site, tmp_path, extra, expect):
    copy = tampered(site, tmp_path)
    f = copy / "index.html"
    f.write_text(f.read_text().replace("</main>", extra + "</main>", 1))
    errs = check_site.check(STORE, copy) + check_site.check_text(STORE, copy)
    assert any(expect in e for e in errs) or (names_only_held(extra) and any("differs from site-text.txt" in e for e in errs))


def names_only_held(text: str) -> bool:
    """True if every kind of record the text names is one the store holds (then only the approval check can object)."""
    held = {json.loads(p.read_text())["failure_type"] for p in (STORE / "records").rglob("*.json")}
    named = {k for k, w in check_site.KIND_WORDS.items() if re.search(w, check_site.visible(text), re.I)}
    return bool(named) and named <= held


# Fifth check of 3 Dec 2026
def test_no_test_names_the_current_stores_numbers():
    # CI runs these tests on every push and a failure holds the deploy, so a test bound to today's store would block the next issue
    src = (ROOT / "tests" / "test_site.py").read_text()
    banned = ["[(3, 2" + "42)]", "24" + "0 clinical", "(3, 2" + "41)", "DF0000000" + "24251", "00000002" + "43",
              'startswith("/r/DF0' + '000000")']
    assert not any(b in src for b in banned)


def test_the_build_pins_pytest():
    assert re.search(r"pytest==\d", (ROOT / "build.sh").read_text())


@pytest.mark.parametrize("raw", ["https://deepfind.com/r/DF000000000389?utm=x", "https://deepfind.com/r/DF000000000389#cite"])
def test_a_shared_link_with_a_query_or_fragment(raw):
    assert get("/lookup?id=" + quote(raw))[1]["Location"] == "/r/DF000000000389"


def test_versions_with_the_id_twice_and_other_digits():
    assert get("/lookup?id=DF000000000389/v1&id=DF000000000389")[1]["Location"] == "/r/DF000000000389"
    status, _, body = get("/lookup?id=DF000000000389/v2&id=DF000000000389")
    assert status == 404 and "has no version 2" in body
    assert get("/r/DF000000000389/v\u0661")[1]["Location"] == "/r/DF000000000389"


def test_the_platforms_own_query_shape():
    # seen on the deployment: the original path, with the rewrite's query merged in and a space added
    assert get("/r/DF000099999920.txt?missing=1&id=DF000099999920.txt%20")[0] == 404
    assert get("/r/df000000000389?missing=1&id=df000000000389%20")[1]["Location"] == "/r/DF000000000389"
    assert get("/r/DF000000000389?missing=1&id=DF000000000389%20")[0] == 503
    assert get("/r/DF000099999920?missing=1&id=DF000000000389")[0] == 404          # the path decides, not the query


@needs_store
@pytest.mark.parametrize("extra,false_by_words", [
    ("<p>Hosted with low environmental impact.</p>", False),
    ("<p>No record is reviewed by peers here.</p>", False),
    ("<p>Every record is expert-checked.</p>", False),
    ('<meta property="og:title" content="Null results library">', True),
    ("<img alt='machine learning dead ends'>", True),
    ('<input placeholder="Search null results">', True),
])
def test_the_check_reads_attributes_and_any_new_text_needs_approval(site, tmp_path, extra, false_by_words):
    copy = tampered(site, tmp_path)
    f = copy / "index.html"
    f.write_text(f.read_text().replace("</main>", extra + "</main>", 1))
    if not names_only_held(extra):
        assert bool(check_site.check(STORE, copy)) == false_by_words # a claim the word lists can see is false
    assert check_site.check_text(STORE, copy)                          # every new sentence waits for approval


# Sixth check of 3 Dec 2026
def test_the_reserved_examples_are_never_served(monkeypatch):
    monkeypatch.setattr(lookup, "ISSUED", [(1, 2)] + list(lookup.ISSUED))
    for x in lookup.EXAMPLES:
        status, headers, body = get(f"/r/{x}.json")
        assert status == 404 and json.loads(body)["reason"] == "reserved_not_issued" and "Location" not in headers


# Fifth blind read, 5 Dec 2026 (L-page-35): only what is attached to the ID is part of the request
@pytest.mark.parametrize("value,status,where", [
    ("BRAF V600E DF000000000389", 302, "/r/DF000000000389"),          # a version before the ID is not its version
    ("see llms.txt for DF000000000389", 302, "/r/DF000000000389"),    # nor an ending elsewhere in the text
    ("DF000000000389 (IBSSS at V4)", 302, "/r/DF000000000389"),
    ("DF000000000389/v2", 404, None), ("DF000000000389 version 2", 404, None), ("DF000000000389@2.json", 404, None),
    ("DF000000000389/v1/v2", 400, None),
])
def test_only_what_is_attached_to_the_id_is_its_version_or_ending(value, status, where):
    st, headers, _ = get("/lookup?id=" + quote(value))
    assert st == status and headers.get("Location") == where


def test_a_version_parameter_is_answered_everywhere():
    assert get("/lookup?id=DF000000000389&v=2")[0] == 404
    assert get("/lookup?id=DF000000000389&version=1")[1]["Location"] == "/r/DF000000000389"
    status, _, body = get("/api/lookup?missing=1&id=DF000000000389.json&v=2")     # /r/<ID>.json?v=2, sent here
    assert status == 404 and json.loads(body)["reason"] == "no_such_version"


def test_a_thirteenth_spaced_digit_makes_a_longer_run_not_an_id():
    status, _, body = get("/lookup?id=" + quote("DF 0000 0000 0389 7") + ".json")
    assert json.loads(body)["reason"] == "not_an_id"


def test_issued_is_true_for_an_issued_id_whatever_else_is_wrong_and_a_draft_names_its_issued_id():
    status, _, body = get("/r/DF000000000389.xml.json")
    data = json.loads(body)
    assert status == 400 and data["reason"] == "unknown_form" and data["issued"] is True
    draft, issued_as = next(iter(lookup.DRAFTS.items()))
    data = json.loads(get(f"/lookup?id={draft}.json")[2])
    assert data["reason"] == "draft_id" and data["issued_as"] == issued_as and data["issued"] is False
    assert f"issued_as: {issued_as}" in get(f"/lookup?id={draft}.txt")[2]


def test_the_order_of_a_doubled_id_does_not_matter():
    a = get("/lookup?id=DF000000000389&id=DF000000000389/v2")
    b = get("/lookup?id=DF000000000389/v2&id=DF000000000389")
    assert a[0] == b[0] == 404 and "has no version 2" in a[2] and "has no version 2" in b[2]
    assert get("/lookup?id=DF000000000389/v1&id=DF000000000389/v2")[0] == 400


@needs_store
@pytest.mark.parametrize("extra", ["<p>Every record is checked by experts.</p>", "<p>Records from NIH and medical journals.</p>",
                                   "<p>Not only is every record AI-checked.</p>", "<p>Robotics and astronomy too.</p>"])
def test_any_new_sentence_fails_until_approved(site, tmp_path, extra):
    copy = tampered(site, tmp_path)
    f = copy / "index.html"
    f.write_text(f.read_text().replace("</main>", extra + "</main>", 1))
    errs = check_site.check_text(STORE, copy)
    assert errs and "differs from site-text.txt" in errs[0] and any(extra[3:20] in e for e in errs)


@needs_store
@pytest.mark.parametrize("extra", ["<p>The format is on GitHub.</p>", "<p>Written for artificial intelligence models.</p>",
                                   "<p>No record here is peer-reviewed yet.</p>"])
def test_true_sentences_are_not_refused_by_word_lists(site, tmp_path, extra):
    # they still need approving (above), but no word list calls them false
    copy = tampered(site, tmp_path)
    f = copy / "index.html"
    f.write_text(f.read_text().replace("</main>", extra + "</main>", 1))
    assert check_site.check(STORE, copy) == []


@needs_store
def test_the_approved_text_holds_for_any_store(site):
    # numbers, IDs, digests and the line of what the library holds are placeholders, so a new issue changes nothing
    out, _ = site
    t = check_site.site_text(STORE, out).split("## render.py's words")[0]      # the code's own strings are code, not store
    n = sum(1 for _ in (STORE / "records").rglob("*.json"))
    assert "<HOLDINGS>" in t and f" {n} " not in t and f">{n} " not in t and not re.search(r"\bDF0\d{11}\b", t)


# Seventh check of 3 Dec 2026: fixed numbers, generated words, templates and every string are approved
@needs_store
@pytest.mark.parametrize("where,old,new", [
    ("404.html", "DF and 12 digits", "DF and 10 digits"),
    ("index.html", "CC BY 4.0", "CC BY 2.0"),
    ("r/index.html", "from 1 (one depositor", "from 1 (one checked depositor"),
    ("index.html", "</svg>", "<text>peer-reviewed</text></svg>"),
    ("index.html", "</main>", "<!-- reviewed by doctors --></main>"),
    ("robots.txt", "User-agent: *", "User-agent: Googlebot"),
])
def test_any_change_to_what_the_site_says_needs_approval(site, tmp_path, where, old, new):
    copy = tampered(site, tmp_path)
    f = copy / where
    assert old in f.read_text()
    f.write_text(f.read_text().replace(old, new, 1))
    assert check_site.check_text(STORE, copy)


@needs_store
def test_a_new_file_needs_approval(site, tmp_path):
    copy = tampered(site, tmp_path)
    (copy / "about.html").write_text("<p>About</p>")
    assert check_site.check_text(STORE, copy)


@needs_store
@pytest.mark.parametrize("source,old,new", [
    ("build.py", '"stopped_early": "stopped early"', '"stopped_early": "stopped early and checked by doctors"'),
    ("build.py", "'<span class=\"t\">Tier ", "'<span class=\"t\">Verified, tier "),
    ("render.py", "Whether it counts against the claim is about that attempt alone", "Every record is peer-reviewed"),
    ("api/lookup.py", "Look up one ID at a time.", "Every record is peer-reviewed."),
])
def test_generated_and_template_words_need_approval(site, tmp_path, monkeypatch, source, old, new):
    out, _ = site
    fake = tmp_path / "site"
    for f in ("build.py", "render.py", "check_site.py", "site-text.txt", "launch.json"):
        shutil.copy(ROOT / f, fake / f) if (fake / f).parent.exists() else (fake.mkdir(exist_ok=True), shutil.copy(ROOT / f, fake / f))
    (fake / "api").mkdir(exist_ok=True)
    shutil.copy(ROOT / "api" / "lookup.py", fake / "api" / "lookup.py")
    shutil.copy(ROOT / "api" / "search.py", fake / "api" / "search.py")   # the search function (Day 11)
    (fake / "negative-result-record").symlink_to(ROOT / "negative-result-record")
    (fake / "static").symlink_to(ROOT / "static")
    t = (fake / source).read_text()
    assert old in t, old
    (fake / source).write_text(t.replace(old, new, 1))
    for m in ("build", "render"):
        sys.modules.pop(m, None)
    monkeypatch.setattr(check_site, "HERE", fake)
    monkeypatch.setattr(check_site, "APPROVED", fake / "site-text.txt")
    monkeypatch.syspath_prepend(str(fake))
    import build as fake_build
    rebuilt = tmp_path / "public"
    fake_build.build(STORE, rebuilt)
    try:
        assert check_site.check_text(STORE, rebuilt)
    finally:
        for m in ("build", "render"):
            sys.modules.pop(m, None)


# Sixth blind read, 5 Dec 2026 (A-90): what each of its inputs got before the fix, and what it gets now
@pytest.mark.parametrize("value,status,where,reason", [
    ("1. DF000000000389\n2. DF000000000486", 200, None, "two_ids"),            # numbered lines: two IDs, not one with "2"
    ("DF000000000389 2", 302, "/r/DF000000000389", None),                    # a loose digit is not a 13th digit
    ("https://www.youtube.com/watch?v=2 DF000000000389", 302, "/r/DF000000000389", None),   # another address's ?v=
    ("DF000000000389, see llms.txt", 302, "/r/DF000000000389", None),
    ("DF000000000389.The trial stopped", 302, "/r/DF000000000389", None),   # a sentence, not an ending
    ("DF000000000389.v2", 404, None, "no_such_version"),
    ("DF000000000389 V600E", 302, "/r/DF000000000389", None),
    ("DF000000000389 version 1.0.1", 404, None, "no_such_version"),          # never served as version 1
    ("DF000000000389.xml.json", 400, None, "unknown_form"),                  # an ending not served, first or last
    ("DF000000000389.json.xml", 400, None, "unknown_form"),
    ("DF000000000389 version 1.json", 302, "/r/DF000000000389.json", None),
    ("[DF000000000389](https://deepfind.com/r/DF000000000389).txt", 302, "/r/DF000000000389.txt", None),
])
def test_the_sixth_reads_lookup_inputs(value, status, where, reason):
    st, headers, body = get("/lookup?id=" + quote(value))
    assert st in ((status,) if status != 200 else (200, 400)) and headers.get("Location") == where, (st, headers)
    if reason:
        assert f"reason: {reason}" in get("/lookup?id=" + quote(value + ("" if value.endswith((".json", ".xml")) else ".txt")))[2] \
            or reason in body


# Seventh blind read, 6 Dec 2026 (A-91): what each of its inputs got, and what it gets now
@pytest.mark.parametrize("value,status,where", [
    ("DF000000000389\u00b2", 302, "/r/DF000000000389"),                  # a footnote mark is not a 13th digit
    ("DF000000000389\nVersion 2 of the protocol was amended", 302, "/r/DF000000000389"),   # the next line is not a version
    ("DF000000000389.2", 404, None), ("DF000000000389:2", 404, None),     # accession.version
    ("DF000000000389 version two", 404, None), ("DF000000000389 second version", 404, None),
    ("DF000000000389 (2nd version)", 404, None), ("DF000000000389 rev 2", 404, None),
    ("DF000000000389.1", 302, "/r/DF000000000389"), ("DF000000000389 version one", 302, "/r/DF000000000389"),
    ("\u300cDF000000000389\u300d.json", 302, "/r/DF000000000389.json"),  # CJK closing marks keep the ending
    ("NCT00023881", 302, "/r/DF000000000389"), ("NCT00023881.json", 302, "/r/DF000000000389.json"),
])
def test_the_seventh_reads_lookup_inputs(value, status, where):
    st, headers, _ = get("/lookup?id=" + quote(value))
    assert st == status and headers.get("Location") == where, (st, headers)


@pytest.mark.parametrize("address,status,where", [
    ("/r/DF000000000389/versions.json", 302, "/r/DF000000000389/versions.json"), ("/r/DF000000000389/history", 400, None),
    ("/r/DF000000000389/foo/bar", 400, None),                                # a path not served, never the record
    ("/r/DF000000000389/latest.json", 302, "/r/DF000000000389.json"),        # the current version, by name
    ("/lookup?id=DF000000000389&v=latest", 302, "/r/DF000000000389"),       # the same, as a parameter
    ("/lookup?id=DF000000000389&revision=2", 404, None), ("/lookup?id=DF000000000389&ver=2", 404, None),
])
def test_paths_and_version_names_the_seventh_read_tried(address, status, where):
    st, headers, _ = get(address)
    assert st == status and headers.get("Location") == where, (st, headers)


# Eighth blind read, 6 Dec 2026 (A-92): what each of its inputs got, and what it gets now
@pytest.mark.parametrize("value,status,where", [
    ("NCT00023881&v=2", 404, None), ("NCT00023881.xml", 400, None), ("NCT00023881/v2", 404, None),
    ("NCT00023881/history", 400, None),                                       # a registry number read as its record's ID
    ("NCT00040144 DF000000000389", 400, None), ("DF000000000389 (NCT00040144)", 400, None),   # two records named
    ("DF000000000389 (NCT00023881)", 302, "/r/DF000000000389"),               # the same record twice
    ("https://deepfind.com/lookup?id=DF000000000389&v=2", 404, None),         # a pasted lookup address's own query
    ("https://deepfind.com/lookup?v=2&id=DF000000000389", 404, None),
    ("DF000000000389 v1 v2", 400, None), ("DF000000000389 version II", 404, None), ("DF000000000389 vers. 2", 404, None),
    ("DF000000000389 edition 2", 404, None), ("DF000000000389;v=2", 404, None), ("DF000000000389,v2", 404, None),
    ("https://deepfind.com/r/DF000000000389?versions=2", 404, None),
    ("DF000000000389A", 400, None), ("DF000000000389x.json", 400, None),      # letters run on to an ID
    ("https://deepfind.com/lookup?id=DF+0000+0000+0389", 302, "/r/DF000000000389"),   # the search box's own address
])
def test_the_eighth_reads_lookup_inputs(value, status, where):
    st, headers, _ = get("/lookup?id=" + quote(value))
    assert st == status and headers.get("Location") == where, (st, headers)


def test_a_registry_number_with_a_version_is_read_as_its_records():
    assert get("/lookup?id=NCT00023881&version=1")[1].get("Location") == "/r/DF000000000389"
    assert get("/r/NCT00023881?v=2")[0] == 404


def test_two_versions_gives_the_id_asked_about():                          # A-90: its id was null though one ID was asked
    _, _, body = get("/lookup?id=" + quote("DF000000000389/v1/v2.json"))
    data = json.loads(body)
    assert data["reason"] == "two_versions" and data["id"] == "DF000000000389" and data["found"] is True


def test_two_versions_of_one_id_and_a_wanted_format():
    status, _, body = get("/lookup?id=DF000000000389/v1&id=DF000000000389/v2")
    assert status == 400 and "two different versions" in body
    assert get("/lookup?id=DF000000000389.json&id=DF000000000389/v1")[1]["Location"] == "/r/DF000000000389.json"


# Eighth check of 3 Dec 2026
@needs_store
@pytest.mark.parametrize("source,old,new", [
    ("render.py", '("registry", "Registry", "on file in an official registry', '("registry", "Registry", "checked by doctors and on file in an official registry'),
    ("render.py", 'YES_SAFETY = "stopped for safety or side effects"', 'YES_SAFETY = "stopped because the drug is unsafe"'),
    ("build.py", 'UNIT.get(src, ("attempt", "attempts"))', 'UNIT.get(src, ("peer-reviewed attempt", "peer-reviewed attempts"))'),
    ("build.py", "f\"{c:,} {one if c == 1 else many} {KIND[kind]}, from {THE.get(src, '')}{src}\"", "f\"{c:,} {one if c == 1 else many} {KIND[kind]}, verified, from {THE.get(src, '')}{src}\""),
])
def test_every_template_string_needs_approval(tmp_path, monkeypatch, source, old, new):
    fake = tmp_path / "site"
    fake.mkdir()
    for f in ("build.py", "render.py", "site-text.txt", "launch.json"):
        shutil.copy(ROOT / f, fake / f)
    (fake / "api").mkdir()
    shutil.copy(ROOT / "api" / "lookup.py", fake / "api" / "lookup.py")
    shutil.copy(ROOT / "api" / "search.py", fake / "api" / "search.py")   # the search function (Day 11)
    (fake / "negative-result-record").symlink_to(ROOT / "negative-result-record")
    (fake / "static").symlink_to(ROOT / "static")
    t = (fake / source).read_text()
    assert old in t, old
    (fake / source).write_text(t.replace(old, new, 1))
    monkeypatch.setattr(check_site, "HERE", fake)
    monkeypatch.setattr(check_site, "APPROVED", fake / "site-text.txt")
    for m in ("build", "render"):
        sys.modules.pop(m, None)
    monkeypatch.syspath_prepend(str(fake))
    try:
        import build as fake_build
        out = tmp_path / "public"
        fake_build.build(STORE, out)
        assert check_site.check_text(STORE, out)
    finally:
        for m in ("build", "render"):
            sys.modules.pop(m, None)


# Ninth check of 3 Dec 2026: which record gets which stars is checked against the format's numbering, not only the words
@needs_store
@pytest.mark.parametrize("old,new", [('<i class="on"></i>', '<i class="on"></i><i class="on"></i>'), ("Tier 3 of 5", "Tier 5 of 5")])
def test_every_record_shows_its_own_tier(site, tmp_path, old, new):
    copy = tampered(site, tmp_path)
    lib = copy / "r" / "index.html"
    lib.write_text(lib.read_text().replace(old, new, 1))
    assert any("does not show tier" in e for e in check_site.check(STORE, copy))


def test_check_sites_tiers_are_the_formats():
    spec = (ROOT / "negative-result-record" / "SPEC.md").read_text()
    for tier, n in check_site.TIER_NUMBER.items():
        assert f"`{tier}`" in spec
    assert [t[0] for t in render.TIERS] == sorted(check_site.TIER_NUMBER, key=check_site.TIER_NUMBER.get)


# ---------- the machine files (Day 10, 4 Dec 2026) ----------

def first_id(out):
    return sorted((out / "r").glob("DF*.json"))[0].stem


@needs_store
@pytest.mark.parametrize("damage,expect", [
    ("sitemap_drops_a_record", "sitemap.xml: lists"),
    ("sitemap_adds_an_address", "sitemap.xml: lists"),
    ("sitemap_names_an_address_not_served", "not an address this site serves"),
    ("sitemap_wrong_lastmod", "lastmod is not the record's own date"),
    ("sitemap_broken", "not well-formed XML"),
    ("sitemap_missing", "sitemap.xml: missing"),
    ("robots_without_sitemap", "robots.txt: "),
    ("robots_disallows", "robots.txt: "),
    ("llms_dead_link", "which is not on the site"),
    ("llms_off_site_link", "not one of DeepFind's public repos"),
    ("llms_no_h1", "its one H1"),
    ("llms_no_summary", "blockquote summary"),
    ("llms_kind_not_held", "the store holds no such record"),
    ("llms_source_not_held", "no record from it"),
    ("llms_count_wrong", "the store's counts are"),
    ("llms_draft_id", "holds a draft ID"),
    ("llms_unissued_id", "which is not issued"),
    ("api_misses_a_reason", "api.html: lists the lookup's reasons"),
    ("api_invents_a_reason", "api.html: lists the lookup's reasons"),
    ("api_missing", "api.html: missing"),
])
def test_the_check_catches_damage_to_the_machine_files(site, tmp_path, damage, expect):
    copy = tampered(site, tmp_path)
    rid = first_id(copy)
    sm, robots, llms, api = copy / "sitemap.xml", copy / "robots.txt", copy / "llms.txt", copy / "api.html"
    if damage == "sitemap_drops_a_record":
        sm.write_text(re.sub(rf"<url><loc>[^<]*/r/{rid}</loc>.*?</url>\n", "", sm.read_text()))
    elif damage == "sitemap_adds_an_address":
        sm.write_text(sm.read_text().replace("</urlset>", "<url><loc>https://deepfind.com/about</loc></url>\n</urlset>"))
    elif damage == "sitemap_names_an_address_not_served":
        sm.write_text(sm.read_text().replace("https://deepfind.com/bulk<", "https://deepfind.com/bulky<"))
    elif damage == "sitemap_wrong_lastmod":
        sm.write_text(re.sub(rf"(/r/{rid}</loc><lastmod>)[^<]*", r"\g<1>2001-01-01", sm.read_text()))
    elif damage == "sitemap_broken":
        sm.write_text(sm.read_text().replace("</urlset>", ""))
    elif damage == "sitemap_missing":
        sm.unlink()
    elif damage == "robots_without_sitemap":
        robots.write_text("User-agent: *\nAllow: /\n")
    elif damage == "robots_disallows":
        robots.write_text(robots.read_text() + "Disallow: /r/\n")
    elif damage == "llms_dead_link":
        # /privacy was the made-up page until it was built (20 Dec 2026); /terms is not a page DeepFind serves
        llms.write_text(llms.read_text() + "\n- [Terms](https://deepfind.com/terms): what DeepFind asks of users\n")
    elif damage == "llms_off_site_link":
        llms.write_text(llms.read_text() + "\n- [Mirror](https://example.org/deepfind): a copy\n")
    elif damage == "llms_no_h1":
        llms.write_text(llms.read_text().replace("# DeepFind\n", "DeepFind\n", 1))
    elif damage == "llms_no_summary":
        llms.write_text(re.sub(r"(?m)^> ", "", llms.read_text(), count=1))
    elif damage == "llms_kind_not_held":
        llms.write_text(llms.read_text() + "\nIt also holds reproductions that failed.\n")
    elif damage == "llms_source_not_held":
        llms.write_text(llms.read_text() + "\nRecords also come from PubMed.\n")
    elif damage == "llms_count_wrong":
        llms.write_text(llms.read_text() + "\nIt holds 1,000,000 records.\n")
    elif damage == "llms_draft_id":
        llms.write_text(llms.read_text() + "\nFor example DF900036630163.\n")
    elif damage == "llms_unissued_id":
        llms.write_text(llms.read_text() + f"\nFor example {id_of(999999)}.\n")
    elif damage == "api_misses_a_reason":
        api.write_text(re.sub(r'<tr><th scope="row"><code>two_versions</code></th>.*?</tr>', "", api.read_text(), flags=re.S))
    elif damage == "api_invents_a_reason":
        api.write_text(api.read_text().replace('<th scope="row"><code>two_ids</code></th>', '<th scope="row"><code>rate_limited</code></th>'))
    elif damage == "api_missing":
        api.unlink()
    errs = check_site.check(STORE, copy)
    assert any(expect in e for e in errs), errs


def test_the_lookup_gives_no_reason_its_page_leaves_out():
    seen = set()
    for q in ["/lookup?id=hello.json", "/lookup?id=DF000000000388.json", "/lookup?id=DF900036630163.json",
              f"/lookup?id={id_of(0)}.json", "/lookup?id=DF000000000195.json", f"/lookup?id={id_of(10**9)}.json",
              f"/r/{id_of(3)}/v2.json", f"/lookup?id={id_of(3)}&id={id_of(4)}", f"/r/{id_of(3)}.json",
              f"/lookup?id={id_of(3)}/v2&id={id_of(3)}/v3"]:
        st, hd, body = lookup.answer(q)
        if body and "json" in hd.get("Content-Type", ""):
            seen.add(json.loads(body)["reason"])
        elif st == 400:
            seen.add("two_versions" if b"two different versions" in body else "two_ids")
    assert seen <= check_site.lookup_reasons() == {k for k, _, _, _ in build.REASONS}
    assert {"not_an_id", "fails_check_digits", "draft_id", "never_issued", "reserved_not_issued", "not_issued",
            "no_such_version", "two_ids", "two_versions"} <= seen


@needs_store
def test_the_machine_files_say_only_what_the_site_serves(site):
    out, _ = site
    s = (out / "llms.txt").read_text()
    assert s.startswith("# DeepFind\n\n> ") and "## " in s
    robots = (out / "robots.txt").read_text()
    if build.crawlers_open():
        assert "Sitemap: https://deepfind.com/sitemap.xml" in robots
    else:  # launch.json: served before crawlers are let in (Web, 5 Dec 2026, 15:56)
        assert robots == "User-agent: *\nDisallow: /\n"
    n = sum(1 for _ in (STORE / "records").rglob("*.json"))
    listed = check_site.listed_ids(out)          # a listed record stays out of the sitemap until it is clean (Web, 6 Dec 2026)
    assert listed and all(f"/r/{i}</loc>" not in (out / "sitemap.xml").read_text() for i in listed)
    assert (out / "sitemap.xml").read_text().count("<url>") == n - len(listed) + len(check_site.SITE_PAGES)
    assert check_site.check_machine_files(out, {p.stem: (p, json.loads(p.read_text())) for p in (STORE / "records").rglob("*.json")}) == []
    # nothing on the page for programs promises what is not built: no search API, no key, no snapshot yet
    api = (out / "api.html").read_text()
    assert "/search.json?q=" in api and "snapshot" not in api.lower() and "DOI" not in api


# The blind read of Day 10 (A-83, 5 Dec 2026): what it found, each a damage the check must now catch.
@needs_store
@pytest.mark.parametrize("damage,expect", [
    ("api_sha_wrong", "which is not the bulk file's SHA-256"),
    ("bulk_size_wrong", "the bulk file is"),
    ("credit_wrong_address", "with the address of"),
    ("llms_bare_dead_url", "which this site does not serve"),
    ("llms_field_after", "the field after it"),
    ("llms_no_coverage", "the coverage line"),
    ("llms_indented_link", "indented link"),
    ("llms_quote_runs_on", "no blank line after the blockquote"),
    ("record_text_counts_wrong", "its text says counts against"),
    ("record_page_names_another_id", "which is neither it nor a related record"),
    ("record_page_alternate_wrong", "does not point to its own .json"),
])
def test_the_check_catches_what_the_blind_read_found(site, tmp_path, damage, expect):
    copy = tampered(site, tmp_path)
    rid = first_id(copy)
    llms, api, bulk = copy / "llms.txt", copy / "api.html", copy / "bulk" / "index.html"
    page, text = copy / "r" / f"{rid}.html", copy / "r" / f"{rid}.txt"
    if damage == "api_sha_wrong":
        api.write_text(re.sub(r"<code>[0-9a-f]{16}…", "<code>0123456789abcdef…", api.read_text(), count=1))
    elif damage == "bulk_size_wrong":
        bulk.write_text(re.sub(r"\d+\.\d MB", "9.9 MB", bulk.read_text(), count=1))
    elif damage == "credit_wrong_address":
        llms.write_text(llms.read_text().replace(f"/r/{rid}\"", f"/r/{id_of(4)}\"", 1))
    elif damage == "llms_bare_dead_url":
        llms.write_text(llms.read_text() + "\nSee https://deepfind.com/terms for more.\n")
    elif damage == "llms_field_after":
        llms.write_text(llms.read_text() + "\nThe field after it says who judged that.\n")
    elif damage == "llms_no_coverage":
        llms.write_text(llms.read_text().replace("not every failed attempt there is", "every failed attempt there is"))
    elif damage == "llms_indented_link":
        llms.write_text(llms.read_text().replace("\n- [", "\n  - [", 1))
    elif damage == "llms_quote_runs_on":
        s = llms.read_text()
        i = s.index("\n> ")
        j = s.index("\n\n", i + 1)
        llms.write_text(s[:j] + "\n" + s[j + 2:])
    elif damage == "record_text_counts_wrong":
        text.write_text(text.read_text().replace("Does it count against the claim: yes", "Does it count against the claim: no"))
    elif damage == "record_page_names_another_id":
        page.write_text(page.read_text().replace("</main>", f"<p>See also {id_of(5)}.</p></main>", 1))
    elif damage == "record_page_alternate_wrong":
        page.write_text(page.read_text().replace(f"/r/{rid}.json\" title", f"/r/{id_of(4)}.json\" title", 1))
    errs = check_site.check(STORE, copy)
    assert any(expect in e for e in errs), errs


def test_only_the_issued_spelling_of_a_number_is_valid():
    # A-83: DF000000003299 left remainder 1 and passed, a second spelling of the issued DF000000003202
    assert lookup.valid("DF000000003202") and lookup.issued("DF000000003202")
    for x in ("DF000000003299", "DF000000006500", "DF000000009701", "DF000000012999", "DF000000016200",
              "DF000000019401", "DF000000022699"):
        assert not lookup.valid(x) and not lookup.issued(x)
        st, _, body = lookup.answer(f"/lookup?id={x}.json")
        assert st == 200 and json.loads(body)["reason"] == "fails_check_digits"


@pytest.mark.parametrize("q,status,ctype", [
    ("/lookup?id=DF000000000389.json&id=DF000000000486.json", 400, "application/json"),   # two_ids, in the form asked for
    ("/lookup?id=DF000000000389/v1.txt&id=DF000000000389/v2.txt", 400, "text/plain"),     # two_versions
    ("/lookup?id=DF000000000389/vx/v2", 400, "text/html"),       # crashed (A-83); version 2 (A-85); /vx: a path not served (A-91)
    (f"/r/{id_of(10**9)}/v1.json", 404, "application/json"),                              # a versioned miss keeps its form
    (f"/lookup?id={id_of(10**9)}/v1.json", 200, "application/json"),                      # and its place
])
def test_every_answer_keeps_the_form_and_the_place(q, status, ctype):
    st, hd, _ = lookup.answer(q)
    assert st == status and hd["Content-Type"].startswith(ctype)


# The second blind read of Day 10 (A-84, 5 Dec 2026)
@pytest.mark.parametrize("raw,where", [
    ("DF000000000389.", "/r/DF000000000389"), ('"DF000000000389"', "/r/DF000000000389"),
    ("(DF000000000389)", "/r/DF000000000389"), ("DeepFind record DF000000000389", "/r/DF000000000389"),
    ("<https://deepfind.com/r/DF000000000389>", "/r/DF000000000389"), ("DF000000000389.json.", "/r/DF000000000389.json"),
    ("“DF000000000389”,", "/r/DF000000000389"), ("DF000000000389/V1.json", "/r/DF000000000389.json"),
])
def test_an_id_as_it_sits_in_prose_goes_to_its_record(raw, where):
    for q in (f"/lookup?id={quote(raw)}", f"/r/{quote(raw)}"):
        st, hd, _ = lookup.answer(q)
        assert st == 302 and hd["Location"] == where, q


@pytest.mark.parametrize("q,status,reason", [
    ("/lookup?id=DF000000000389/v1/v2.json", 400, "two_versions"),
    ("/lookup?id=DF000000000389/v1/DF000000000486.json", 400, "two_ids"),
    ("/r/DF000000000389,DF000000000486.json", 400, "two_ids"),
    ("/r/DF000000000389/v2/v1.json", 400, "two_versions"),
])
def test_two_ids_or_versions_in_one_value_are_answered_in_the_form_asked(q, status, reason):
    st, hd, body = lookup.answer(q)
    assert st == status and hd["Content-Type"].startswith("application/json") and json.loads(body)["reason"] == reason


def test_one_id_with_anything_round_it_is_that_id():
    # third blind read (A-85): the site's own credit line, Markdown, a pasted lookup address, '#', the last ending
    assert lookup.answer("/lookup?id=DF000000000389&id=hello")[1]["Location"] == "/r/DF000000000389"
    for raw, where in [("/lookup?id=" + quote("DeepFind record DF000000000389, https://deepfind.com/r/DF000000000389.json"), "/r/DF000000000389.json"),
                       ("/lookup?id=" + quote("[DF000000000389](https://deepfind.com/r/DF000000000389)"), "/r/DF000000000389"),
                       ("/lookup?id=" + quote("`DF000000000389`.txt"), "/r/DF000000000389.txt"),
                       ("/lookup?id=" + quote("https://deepfind.com/lookup?id=DF000000000389.json"), "/r/DF000000000389.json"),
                       ("/lookup?id=%23DF000000000389.json", "/r/DF000000000389.json"),
                       ("/lookup?id=DF000000000389.json.txt", "/r/DF000000000389.txt"),
                       ("/lookup?id=DF000000000389/v1/v01.json", "/r/DF000000000389.json"),
                       ("/lookup?id=DF000000000389@v1", "/r/DF000000000389")]:
        st, hd, _ = lookup.answer(raw)
        assert st == 302 and hd["Location"] == where, raw


@pytest.mark.parametrize("q,status,reason", [
    ("/lookup?id=DF000000000389DF000000000486.json", 400, "two_ids"),
    ("/lookup?id=DF000000000389/v2/v2.json", 404, "no_such_version"),
    ("/lookup?id=DF000000000389/v1.1.json", 404, "no_such_version"),
    ("/lookup?id=DF0000000003890.json", 200, "not_an_id"),
    ("/lookup?id=DF000000000195.json", 200, "reserved_not_issued"),
])
def test_ids_run_together_and_versions_spelt_twice(q, status, reason):
    st, hd, body = lookup.answer(q)
    data = json.loads(body)
    assert st == status and data["reason"] == reason and data["issued"] == data["found"]


@needs_store
def test_the_check_catches_a_missing_verdict_line(site, tmp_path):
    copy = tampered(site, tmp_path)
    s = (copy / "llms.txt").read_text()
    (copy / "llms.txt").write_text(re.sub(r"[\d,]+ count against the claim they tested|Every record so far was issued "
                                               r"counting against its claim", "Many records count against their claim", s, count=1))
    assert any("what the records say about their claims" in e for e in check_site.check(STORE, copy))


def test_an_ending_deepfind_does_not_serve_is_said_never_guessed():
    # fourth blind read (A-86): .xml went to the page
    st, hd, body = lookup.answer("/r/DF000000000389.xml.json")
    assert st == 400 and json.loads(body)["reason"] == "unknown_form"
    st, hd, body = lookup.answer("/lookup?id=DF000000000389.csv")
    assert st == 400 and hd["Content-Type"].startswith("text/html") and 'data-reason="unknown_form"' in body.decode()


def test_text_answers_carry_the_fields():
    st, _, body = lookup.answer("/lookup?id=DF900002388193.txt")
    t = body.decode()
    assert t.endswith("reason: draft_id\nid: DF900002388193\nissued: false\nissued_as: DF000000000389\n") \
        and "issued as DF000000000389" in t


@needs_store
def test_the_run_figures_on_the_site_are_the_stores(site, tmp_path, monkeypatch):
    """A-86: the verdict line gives the run's own figures from ledger/runs.json; a changed figure is caught."""
    out, _ = site
    store = tmp_path / "store"
    shutil.copytree(STORE, store, ignore=shutil.ignore_patterns(".git"))
    p = store / "ledger" / "runs.json"
    runs = json.loads(p.read_text(encoding="utf-8"))
    runs["runs"][0]["trials_read"] += 1
    p.write_text(json.dumps(runs), encoding="utf-8")
    errs = check_site.check(store, out)
    assert any("51,970 trials" in e for e in errs) and any("does not say what the records say" in e for e in errs)
    # and a line that misstates the run is caught apart from the pages that carry it
    shutil.copy(STORE / "ledger" / "runs.json", p)
    import build as current          # the module check_site imports, which an earlier test may have swapped
    real = current.verdicts
    monkeypatch.setattr(current, "verdicts", lambda recs: real(recs).replace("51,970", "51,907"))
    assert any("figures are not as ledger/runs.json" in e for e in check_site.check(store, out))


# 5 Dec 2026, 15:56 (Web: point deepfind.com at the site now and check everything live): crawlers stay closed until the
# issued records' version 2 and the sixth read. vercel.json's headers are held exactly (A-89's S19 to S21 got past every
# check: the bulk file served as HTML, noindex on every record, CORS dropped), in both launch states.
@pytest.mark.parametrize("is_open", [True, False])
def test_vercel_headers_are_exactly_the_approved_rules_in_both_launch_states(is_open):
    v = {"headers": json.loads(json.dumps(check_site.expected_headers(is_open)))}
    assert check_site.check_headers(v, is_open) == []
    damages = {
        "bulk_as_html": lambda h: [r for r in h if r["source"] != "/bulk/deepfind-records.jsonl"]
        + [{"source": "/bulk/deepfind-records.jsonl", "headers": [{"key": "Content-Type", "value": "text/html"}]}],
        "noindex_on_records": lambda h: h + [{"source": "/r/(.*)", "headers": [{"key": "X-Robots-Tag", "value": "noindex"}]}],
        "cors_dropped": lambda h: [r for r in h if not any(x["key"] == "Access-Control-Allow-Origin" for x in r["headers"])],
        "other_state": lambda h: check_site.expected_headers(not is_open),
    }
    for name, damage in damages.items():
        bad = {"headers": damage(json.loads(json.dumps(v["headers"])))}
        assert check_site.check_headers(bad, is_open), name


@needs_store
@pytest.mark.parametrize("is_open", [True, False])
def test_robots_follows_the_launch_state_both_ways(site, tmp_path, monkeypatch, is_open):
    copy = tampered(site, tmp_path)
    monkeypatch.setattr(check_site, "launch_open", lambda: is_open)
    monkeypatch.setattr(build, "crawlers_open", lambda: is_open)
    robots = copy / "robots.txt"
    listed = check_site.listed_ids(copy)            # opened, each listed record by its own line (Web, 6 Dec 2026)
    earlier = [(p.parent.name, int(p.stem[1:])) for p in copy.glob("r/DF*/v*.json") if p.stem[1:].isdigit()]   # A-97
    robots.write_text(build.robots_txt("https://deepfind.com", listed, earlier))
    assert not [e for e in check_site.check(STORE, copy) if e.startswith("robots.txt")]
    if is_open:                                     # a listed record let back in, or the bulk file, is seen
        text = build.robots_txt("https://deepfind.com", listed, earlier)
        for line in (f"Disallow: /r/{min(listed)}/versions.json\n", f"Disallow: /r/{min(listed)}.json\n",
                     re.search(r"Disallow: /r/DF\d{12}/v\d+\.txt\n", text).group(0), "Disallow: /bulk/deepfind-records.jsonl\n"):
            robots.write_text(text.replace(line, ""))
            assert [e for e in check_site.check(STORE, copy) if e.startswith("robots.txt")], line
    monkeypatch.setattr(build, "crawlers_open", lambda: not is_open)
    robots.write_text(build.robots_txt("https://deepfind.com", listed, earlier))
    assert [e for e in check_site.check(STORE, copy) if e.startswith("robots.txt")]


def test_the_launch_state_is_open_or_closed_and_vercel_json_agrees():
    state = json.loads((ROOT / "launch.json").read_text())
    assert state["crawlers"] in ("open", "closed") and state["since"] and state["decided_by"] and state["why"]
    assert state["opens_when"] if state["crawlers"] == "closed" else state["was"]    # closed says when it opens; open, what it was
    assert check_site.check_headers() == []



# ---------- the ninth blind read's lookup inputs (A-95, 6 Dec 2026) ----------
# a corrected record and one still at version 1, read from what the function holds (L-page-19, L-page-48)
CORRECTED = min((i for i, n in lookup.VERSIONS.items() if n == 2), default=None)
FIRST_ONLY = next((i for i in sorted(lookup.SOURCE_IDS.values()) if i not in lookup.VERSIONS), None)


@pytest.mark.skipif(CORRECTED is None or FIRST_ONLY is None, reason="needs a record at version 2 and one at version 1")
@pytest.mark.parametrize("value,status,where", [
    # a separator, bracket or quote before the version kept the version and the ending (5a)
    ("/lookup?id={c} – version 1.json", 302, "/r/{c}/v1.json"), ("/lookup?id={c} [v1].json", 302, "/r/{c}/v1.json"),
    ("/lookup?id={c} - v1.txt", 302, "/r/{c}/v1.txt"), ("/lookup?id={c} / v1", 302, "/r/{c}/v1"),
    ("/lookup?id={c} {{v1}}", 302, "/r/{c}/v1"), ("/lookup?id={c} <v1>", 302, "/r/{c}/v1"),
    ('/lookup?id={c} "v1"', 302, "/r/{c}/v1"), ("/lookup?id={c} `v1`", 302, "/r/{c}/v1"),
    ("/lookup?id={c} @ 1", 302, "/r/{c}/v1"), ("/lookup?id={f} [v2].json", 404, None),
    # "latest" never serves an earlier version (5b)
    ("/r/{c}/v1/latest.json", 400, None), ("/r/{c}/v1?v=latest", 400, None), ("/lookup?id={c} v1 latest version", 400, None),
    ("/r/{c}/latest", 302, "/r/{c}"),
    # the version before, the original, a parameter written as after an ID (5c)
    ("/lookup?id={c} previous version", 302, "/r/{c}/v1"), ("/lookup?id={c} earlier version", 302, "/r/{c}/v1"),
    ("/lookup?id={c} original version", 302, "/r/{c}/v1"), ("/lookup?id={f} previous version", 404, None),
    ("/lookup?id={c}&v=v1", 302, "/r/{c}/v1"), ("/lookup?id={c}&v=first", 302, "/r/{c}/v1"),
    ("/lookup?id={c}&version=one", 302, "/r/{c}/v1"),
    # a path parameter is never "DeepFind's fault" (5d)
    ("/r/{f};v=2", 404, None), ("/r/{f};jsessionid=abc", 302, "/r/{f}"), ("/r/{f}.json;x", 302, "/r/{f}.json"),
    # "version-1" is version 1; "v-1" stays a minus (5e)
    ("/r/{c}/version-1", 302, "/r/{c}/v1"), ("/r/{f}/v-1", 404, None),
    # the list of versions is data only, whichever version was named (5f)
    ("/r/{c}/versions.txt", 404, None), ("/r/{c}/v1/versions.json", 302, "/r/{c}/versions.json"),
    ("/r/{c}/versions.json?v=1", 302, "/r/{c}/versions.json"),
    # an earlier version's own address reaching the function: its file did not load, never a redirect to itself (5g)
    ("/r/{c}/v1", 503, None), ("/r/{c}/v1.json", 503, None),
    # prose round an ID is not a version
    ("/lookup?id=see {f} previous trial", 302, "/r/{f}"), ("/lookup?id={f} latest results", 302, "/r/{f}"),
])
def test_the_ninth_reads_lookup_inputs(value, status, where):
    st, headers, body = get(value.format(c=CORRECTED, f=FIRST_ONLY))
    assert st == status and headers.get("Location") == (where.format(c=CORRECTED, f=FIRST_ONLY) if where else None), \
        (st, headers, body[:200])
    if value.endswith("versions.txt"):
        assert "served as data only" in body and "does not serve" not in body


# ---------- the re-read's lookup inputs (A-96, 6 Dec 2026) ----------
@pytest.mark.skipif(CORRECTED is None or FIRST_ONLY is None, reason="needs a record at version 2 and one at version 1")
@pytest.mark.parametrize("value,status,where", [
    # an earlier version in other words (they served the current one, or lost the ending too)
    ("/lookup?id={c} old version", 302, "/r/{c}/v1"), ("/lookup?id={c} initial version", 302, "/r/{c}/v1"),
    ("/lookup?id={c} uncorrected version", 302, "/r/{c}/v1"), ("/lookup?id={c} pre-correction version", 302, "/r/{c}/v1"),
    ("/lookup?id={c} old version.json", 302, "/r/{c}/v1.json"), ("/lookup?id={c} the first version.json", 302, "/r/{c}/v1.json"),
    ("/lookup?id={c} - the previous version", 302, "/r/{c}/v1"),
    # two versions joined are two versions, never the first of them
    ("/lookup?id={c} v1 and v2", 400, None), ("/lookup?id={c} v1, v2", 400, None), ("/lookup?id={c} v1/v2", 400, None),
    ("/lookup?id={c} v1 / v2", 400, None), ("/lookup?id={c} v1 or v2", 400, None), ("/lookup?id={c} v1 %26 v2", 400, None),
    ("/lookup?id={c} versions 1 and 2", 400, None), ("/lookup?id={c} v2 vs v1", 400, None),
    # more marks before a version
    ("/lookup?id={c} | v1", 302, "/r/{c}/v1"), ("/lookup?id={c} ~ v1", 302, "/r/{c}/v1"),
    ("/lookup?id={c} → v1", 302, "/r/{c}/v1"),
    # a parameter's value of more words
    ("/lookup?id={c}&v=original%20version", 302, "/r/{c}/v1"), ("/lookup?id={c}&v=first+version", 302, "/r/{c}/v1"),
    ("/lookup?id={c}&v=previous%20version", 302, "/r/{c}/v1"), ("/lookup?id={c}&v=the%20first", 302, "/r/{c}/v1"),
    # a version named in the path, as /latest is
    ("/r/{c}/previous", 302, "/r/{c}/v1"), ("/r/{c}/earlier", 302, "/r/{c}/v1"), ("/r/{c}/original", 302, "/r/{c}/v1"),
    ("/r/{c}/first", 302, "/r/{c}/v1"), ("/r/{c}/previous.json", 302, "/r/{c}/v1.json"), ("/r/{f}/previous", 404, None),
    # prose stays prose
    ("/lookup?id={f} and v2 of the protocol", 302, "/r/{f}"), ("/lookup?id=see {f} previous trial", 302, "/r/{f}"),
])
def test_the_rereads_lookup_inputs(value, status, where):
    st, headers, body = get(value.format(c=CORRECTED, f=FIRST_ONLY))
    assert st == status and headers.get("Location") == (where.format(c=CORRECTED, f=FIRST_ONLY) if where else None), \
        (st, headers, body[:200])


@needs_store
def test_a_library_of_two_sources_says_each_issue_from_its_own_source():
    """L-site-null-1 and L-site-null-2 (20 Dec 2026, step 3): with the first Null Registry records the search's index
    stopped the build on a claim that is not a trial's; the sentence on how records were chosen and the known-problem
    sentence dropped out; the tiers line read "So far the records are `deposited`, `registry`."; the holdings said
    "from Null Registry"."""
    records = [r for _, r in build.load_records(STORE)]
    build.set_ledger(STORE)
    render.KNOWN = build.known_by_record(STORE)
    sources = {r["source"]["name"] for r in records}
    if sources == {"ClinicalTrials.gov"}:
        pytest.skip("the store holds one source")
    names, attempts = build.search_index(records)
    assert all(i.startswith("DF") for i in attempts)
    trials = {r["id"] for r in records if r["source"]["name"] == "ClinicalTrials.gov"}
    assert set(attempts) == trials and all(set(n["ids"]) <= trials for n in names)
    line = build.verdicts(records)
    assert "known-problems.json" in line and "checked by none of them" in line
    for src in sources:
        # 1 Jan 2027: the studies have no mapper: an AI model wrote each from its paper, and the line says so
        mapped = any(not r.get("extraction") for r in records if r["source"]["name"] == src)
        assert (f"the {src} mapper" if mapped else f"papers on {src}") in line
    tiers = build.tier_line(records)
    assert "So far the records are" not in tiers and " are `registry`" in tiers
    assert "(each one an entry by its own author, checked by nobody else)" in tiers      # why a registry's are deposited
    assert "from Null Registry" not in build.holdings(records) and " and " in build.holdings(records)
    judge = build.judge_line(records)
    assert "In every trial stopped early so far" in judge and "it has no `stop_reasons`" in judge


def test_a_withdrawn_record_is_listed_only_on_the_withdrawn_page(site):
    # fourth issue, 21 Dec 2026: DF000000043263 sat in the library as an ordinary row, unmarked, and the home page counted
    # it among "25 attempts … from the Null Registry", while /withdrawn says it is listed nowhere but there
    out, _ = site
    recs = [json.loads(p.read_text()) for p in (STORE / "records").rglob("*.json")]
    gone = [r["id"] for r in recs if r.get("status") == "withdrawn"]
    lib = (out / "r" / "index.html").read_text(encoding="utf-8")
    for i in gone:
        assert f'href="/r/{i}"' not in lib and f'href="/r/{i}"' in (out / "withdrawn.html").read_text(encoding="utf-8")
    assert (build.LIBRARY_GONE in html.unescape(lib)) == bool(gone)
    assert f"{len(recs) - len(gone):,} records | DeepFind" in lib
