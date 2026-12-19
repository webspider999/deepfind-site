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
import json
import os
import re
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("DEEPFIND_SITE", "https://deepfind.com")       # where issued records are read from
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")               # MCP revisions this answers, newest first
UI_URI = "ui://deepfind/card.html"
UI_MIME = "text/html;profile=mcp-app"
ID = re.compile(r"(?i)^\s*(df\d{12})\s*$")
MAX_BODY = 64_000

# The licence, as each record states it (record_licence CC-BY-4.0) and the site's footer says it
LICENCE = ("Records are CC BY 4.0: free for anyone to use, commercial use included, on one condition: credit each record "
           "by its DeepFind ID and link (https://deepfind.com/r/<ID>). Content taken from a source stays under that "
           "source's terms.")
READING = ("Each record reports one attempt: what was tried and what happened. Whether it counts against its claim is about "
           "that attempt alone, not a verdict on the claim; one failed attempt does not settle a question. A record holds "
           "for what was tested, as tested (its claim and tested_on), nothing wider. Read the whole record, and any known "
           "problem or answer note, before its first line. Cite an ID exactly as it is; never shorten, renumber or invent "
           "one. No record listed does not mean it was never tried: DeepFind holds only what it has issued so far.")
INSTRUCTIONS = ("DeepFind is a library of failed attempts. Before you try or recommend something, ask deepfind_search "
                "whether it has been tried. The search reads names, not meaning: put the name of what was tried, as a "
                "trial registry would write it, optionally with one condition (\"sorafenib\", \"metformin\", "
                "\"bevacizumab metastatic breast cancer\"), and follow the names it suggests when it lists nothing. Open "
                "a record with deepfind_get_record before you rely on it. " + READING + " " + LICENCE)

_search = None


def search():
    """api/search.py, the code /search runs, with the index build.py wrote into it"""
    global _search
    if _search is None:
        spec = importlib.util.spec_from_file_location("deepfind_search_fn", os.path.join(HERE, "search.py"))
        _search = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_search)
    return _search


UI_META = {"ui": {"resourceUri": UI_URI}}
TOOLS = [
    {"name": "deepfind_search",
     "title": "Has this been tried?",
     "description": ("Search DeepFind's issued records of failed attempts before you try something. The question is read "
                     "as DeepFind's own search reads it: names only, as its records write them: what an attempt tested, "
                     "what that was added to, given with or compared with, and the conditions its trial studied. Give one "
                     "name, or one name and one condition (\"sorafenib\", \"bevacizumab metastatic breast cancer\"). Other "
                     "words stop it listing anything; it then says which words it did not read and suggests names it "
                     "holds. Each attempt listed says what it tested and whether it has a known problem; open it with "
                     "deepfind_get_record before relying on it. No attempt listed does not mean never tried."),
     "inputSchema": {"type": "object", "properties": {"question": {"type": "string", "maxLength": 300,
                     "description": "A name of what was tried, optionally with one condition"}},
                     "required": ["question"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": False, "idempotentHint": True},
     "_meta": UI_META},
    {"name": "deepfind_get_record",
     "title": "Read one DeepFind record",
     "description": ("One issued DeepFind record in full (Negative Result Record 0.1), with any known problem found since "
                     "it was issued and what its answer may then be, how to read it, its versions and how to cite it. "
                     "When answer_note is set, read it before counts_against_claim."),
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string", "pattern": "^[Dd][Ff][0-9]{12}$",
                     "description": "A DeepFind ID: DF and 12 digits, e.g. DF000000006209"}},
                     "required": ["id"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": False, "idempotentHint": True},
     "_meta": UI_META},
]


def text_of_search(d: dict) -> str:
    out = []
    if d["listed"]:
        out += d["headlines"]
        for a in d["attempts"]:
            kp = " Known problem: open the record before relying on it." if a["known_problem"] else ""
            out.append(f"- {a['id']} ({a['url']}): tested {a['tested']}; studied {', '.join(a['conditions']) or 'no condition listed'}."
                       f" {a['summary']}{kp}")
        if d.get("partial"):
            out.append(d["partial"])
    else:
        out.append(d["why_none"] or "No attempt is listed.")
        sugg = [n["name"] + " (" + n["kind"] + ")" for n in d.get("names_with_these_words") or []][:8]
        sugg += [x.get("question", "") for x in d.get("did_you_mean") or []][:4]
        if sugg:
            out.append("Names DeepFind holds that you could ask for: " + "; ".join(s for s in sugg if s) + ".")
    out += [READING, LICENCE]
    return "\n".join(out)


def text_of_record(d: dict) -> str:
    r = d["record"]
    out = [f"{r['id']} ({r['url']}), version {r['version']}, {r['status']}.", "Summary: " + r["summary"],
           "Claim tested: " + r["claim"]]
    if d.get("answer_note"):
        out.append("Answer note (read before counts_against_claim): " + d["answer_note"])
    out.append("Counts against its claim: " + r["counts_against_claim"])
    out.append("Tested on: " + r["tested_on"]["description"])
    for p in d.get("known_problems") or []:
        out.append("Known problem: " + p["says"])
    out += [READING, LICENCE, "Cite: " + json.dumps(d.get("cite_this_version"), ensure_ascii=False)]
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
        if e.code == 404:
            raise ToolError(f"No issued record has the ID {rid}. {SITE}/lookup?id={rid} says why (mistyped, a draft ID, "
                            "or not issued yet).")
        raise ToolError(f"DeepFind could not be read just now (HTTP {e.code}); try again.")
    except (urllib.error.URLError, TimeoutError):
        raise ToolError("DeepFind could not be read just now; try again.")
    except (ValueError, UnicodeDecodeError):      # not the record's data (an unissued ID may be answered by /lookup)
        raise ToolError(f"No issued record has the ID {rid}. {SITE}/lookup?id={rid} says why (mistyped, a draft ID, "
                        "or not issued yet).")


def call_tool(name: str, args: dict) -> dict:
    try:
        if name == "deepfind_search":
            q = args.get("question")
            if not isinstance(q, str) or not q.strip():
                raise ToolError("Give a question: a name of what was tried, optionally with one condition.")
            d = search().answer_data(q[:300])
            sc = {"kind": "search", **d, "how_to_read": READING, "licence": LICENCE}
            return {"content": [{"type": "text", "text": text_of_search(d)}], "structuredContent": sc}
        if name == "deepfind_get_record":
            d = get_record(args.get("id", ""))
            sc = {"kind": "record", **d, "how_to_read_records": READING, "licence": LICENCE}
            return {"content": [{"type": "text", "text": text_of_record(d)}], "structuredContent": sc}
    except ToolError as e:
        return {"content": [{"type": "text", "text": str(e)}], "isError": True}
    raise KeyError(name)


def card_html() -> str:
    with open(os.path.join(HERE, "mcp_card.html"), encoding="utf-8") as f:
        return f.read()


def rpc(msg: dict):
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
            return ok(call_tool(params.get("name"), params.get("arguments") or {}))
        except KeyError:
            return err(-32602, f"Unknown tool: {params.get('name')}")
    if method == "resources/list":
        return ok({"resources": [{"uri": UI_URI, "name": "deepfind-card", "title": "DeepFind record card",
                                  "mimeType": UI_MIME}]})
    if method == "resources/templates/list":
        return ok({"resourceTemplates": []})
    if method == "resources/read":
        if params.get("uri") != UI_URI:
            return err(-32002, "Resource not found")
        return ok({"contents": [{"uri": UI_URI, "mimeType": UI_MIME, "text": card_html(),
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
        status, reply = rpc(msg)
        self._out(status, reply)
