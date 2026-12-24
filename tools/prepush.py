#!/usr/bin/env python3
"""The gate before any push of deepfind-site main (L-day19-7, 20 Dec 2026).

Release bb672ff went live with the connector telling an AI "could not be read just now; try again" for a draft ID: its
tests answered with made-up responses, and the real site answers a draft or mistyped ID with HTTP 400. The checks that
found it were run on the deployment after the push. Web: "find those mistakes before you commit a build".

This runs those checks before the push, against the built site in ./public served as Vercel serves it (tools/devserver.py:
the rewrites, the lookup, the search and the connector), with the connector reading records from that same local site.

    sh build.sh                       # first: public/ built at the pinned store
    python3 tools/prepush.py          # exit 0 = every check holds; anything else blocks the push

The pre-push hook (tools/pre-push-hook.sh, installed as .git/hooks/pre-push) runs it for every push to main.
"""
import json
import os
import socket
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "public"

# Real cases. A draft ID is never a record (DF9… are never issued); a mistyped ID fails its check digits.
DRAFT_ID = "DF900285836258"          # cut on 19 Dec 2026 (known-problem cohort stop); the live connector said "try again"
BAD_CHECK_ID = "DF000000003203"      # DF000000003202 with its last digit changed
ZERO_ID = "DF000000000000"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    if not (PUB / "index.html").is_file() or not (PUB / "known-problems.json").is_file():
        print("prepush: public/ is not built; run build.sh first")
        return 2
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    os.environ["DEEPFIND_SITE"] = base                      # the connector reads records from the local site, not live
    sys.path.insert(0, str(ROOT / "tools"))
    import devserver                                        # loads api/*.py after DEEPFIND_SITE is set
    from http.server import ThreadingHTTPServer
    srv = ThreadingHTTPServer(("127.0.0.1", port), devserver.H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    problems: list[str] = []

    def check(ok: bool, what: str):
        if not ok:
            problems.append(what)

    def get(path: str) -> tuple[int, str]:
        try:
            with urllib.request.urlopen(base + path, timeout=30) as f:
                return f.status, f.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def rpc(method: str, params: dict | None = None, mid: int = 1) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}).encode()
        req = urllib.request.Request(base + "/mcp", body, {"Content-Type": "application/json",
                                                         "Accept": "application/json, text/event-stream"})
        with urllib.request.urlopen(req, timeout=60) as f:
            return json.loads(f.read())

    def tool(name: str, args: dict) -> tuple[str, bool]:
        r = rpc("tools/call", {"name": name, "arguments": args})["result"]
        return "\n".join(c.get("text", "") for c in r.get("content", [])), bool(r.get("isError"))

    try:
        kp = json.loads((PUB / "known-problems.json").read_text(encoding="utf-8"))
        # 1. what the site says about the connector, and that the address it names answers
        for page in ("/ai", "/llms.txt"):
            st, t = get(page)
            check(st == 200 and "/mcp" in t, f"{page}: does not answer, or does not name /mcp")
        init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "prepush", "version": "1"}})
        check("result" in init and init["result"].get("serverInfo", {}).get("name") == "deepfind", "/mcp: no handshake")
        tools = rpc("tools/list")["result"]["tools"]
        check(sorted(t["name"] for t in tools) == ["deepfind_check_answer", "deepfind_get_record", "deepfind_read_field", "deepfind_search"],
              "/mcp: not the four tools")   # 21 Dec 2026: the hallucination checker
        card = rpc("resources/read", {"uri": "ui://deepfind/card.html"})["result"]["contents"][0]
        check(card.get("mimeType", "").startswith("text/html") and len(card.get("text", "")) > 1000, "/mcp: no card")

        # 2. every record with a known problem: the connector gives each of its known problems, word for word,
        #    as the published known-problems.json says them (the note the AI reads is the one the site publishes)
        by_id: dict[str, list[str]] = {}
        for c in kp["classes"].values():
            for i in c["ids"]:
                by_id.setdefault(i, []).append(c["says"])
        sample = sorted(by_id)[:: max(1, len(by_id) // 25)]        # about 25 across the list, the first and the spread
        for rid in sample:
            t, err = tool("deepfind_get_record", {"id": rid})
            check(not err and t.startswith(f"DeepFind record {rid}"), f"get_record {rid}: not the record")
            for says in by_id[rid]:
                check(says in t, f"get_record {rid}: a known problem is not given as published")
        t, err = tool("deepfind_get_record", {"id": sample[0].lower()})
        check(not err and sample[0] in t, "get_record: a lower-case ID is not read")

        # 3. what is not a record: never "try again", always "do not cite"
        for rid in (DRAFT_ID, BAD_CHECK_ID, ZERO_ID):
            t, err = tool("deepfind_get_record", {"id": rid})
            check(err and "No issued record" in t and "Do not cite" in t and "try again" not in t,
                  f"get_record {rid}: answered {t[:90]!r}")
        for junk in ("", "hello", "DF123"):
            t, err = tool("deepfind_get_record", {"id": junk})
            check(err and "Not a DeepFind ID" in t and "try again" not in t, f"get_record {junk!r}: answered {t[:90]!r}")

        # 4. search: a listing, nothing listed, nothing asked
        t, err = tool("deepfind_search", {"names": "sorafenib"})
        check(not err and "attempt" in t.split("\n")[0] and "DF0" in t, "search sorafenib: no listing")
        check("try again" not in t, "search sorafenib: says try again")
        t, err = tool("deepfind_search", {"names": "zzqqxx"})
        check(not err and "does not mean a treatment or an approach is safe" in t, "search with nothing listed: no caution")
        # the hallucination checker answers, and finds a made-up ID (21 Dec 2026)
        t, err = tool("deepfind_check_answer", {"answer": "From DeepFind:\n- Stopped (DF900000010917)."})
        check(not err and "draft_id" in t, "check_answer: did not find a draft ID")
        t, err = tool("deepfind_search", {"names": ""})
        check(err, "search with no name: not an error")

        # 5. the pages the connector links to answer (records, the lookup it names, the search)
        st, _ = get(f"/r/{sample[0]}")
        check(st == 200, f"/r/{sample[0]}: {st}")
        st, t = get(f"/lookup?id={DRAFT_ID}")
        check(st in (200, 400, 404) and DRAFT_ID in t, f"/lookup for a draft ID: {st}")
        st, _ = get("/search?q=sorafenib")
        check(st == 200, f"/search: {st}")
    except Exception as e:  # noqa: BLE001: any failure of the gate blocks the push
        problems.append(f"the gate itself failed: {type(e).__name__}: {e}")
    finally:
        srv.shutdown()

    for p in problems:
        print("prepush: " + p)
    print(f"prepush: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
