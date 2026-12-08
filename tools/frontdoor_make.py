#!/usr/bin/env python3
"""Dev-time: makes the live front door's sources from the design track's prototype v170 (release of 8 Dec 2026, D4).

    ACORN=/path/to/node_modules/acorn python3 tools/frontdoor_make.py

Reads static/frontdoor/v170.html (the prototype as published: artifact 85dfff6b-12c0-43aa-bd1d-bb89fd8b550f, version
1796601566-4617, SHA-256 below) and writes, next to it:
  - front.css: the prototype's styles, its rules on html, body, :root and canvas scoped to html.js, so a reader with no
    script gets the plain home page untouched;
  - body.html: the prototype's markup, without its no-script notice, its own Menu (the site's is used) and "Add a failed
    attempt" (Stage 1, not built);
  - front.js: the prototype's script with its data layer replaced (the functions below, found by a parser, never by a
    guessed substring): the search is /search.json, an ID goes through the search to the lookup, a record is its live
    page, Kelp's answers are the guide's (injected by build.py at /*@KELP@*/), the guide on his sheet is /guide's parts
    (/*@GUIDE@*/), the example searches are the site's (/*@CHIPS@*/).
Commit the three files with this script; build.py (frontdoor.py) only assembles them, so Vercel's build needs no node.
Everything kept is v170's own: the ocean, Kelp's player and choreography (v158's sturdy player and reduced motion, v161's
laptop and Chromebook sizing), the sheet, the record card and its band, the small Kelp and his chat.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "static" / "frontdoor"
SRC = HERE / "v170.html"
SHA = "c4ebf4412368be002ccd830c7f0f76585199e95b7d1bfd22439f723c2678831d"

RECQ = "['record', 'counts', 'known', 'cite', 'licence']"

FUNCTIONS = {
    # the records: none are held in the page (the live search holds them)
    "addRecords": "function addRecords() {}",
    "search": "function search() { return []; }",
    "footNote": "function footNote() { return ''; }",
    "told": "function told() {}",
    "doors": "function doors() {}",
    "wdLine": "function wdLine() {}",
    "idAnswer": "function idAnswer() { return null; }",
    "idGo": "function idGo() {}",
    "tmplOf": "function tmplOf() { return null; }",
    "openBrowse": "function openBrowse() { location.href = '/r'; }",
    "drawList": "function drawList() { drawRows(); }",
    # the answer on the sheet: every sentence is one /search.json carries, or one the plain answer page says
    "fillSheet": r"""function fillSheet(q, d) {
    appOff(); lastQ = q; listFrom = 'search'; guideOff(); $('sh').textContent = 'Has this been tried?';
    var sh = $('sheet'); sh.classList.remove('swap'); void sh.offsetWidth; sh.classList.add('swap');
    $('sq').textContent = q; var list = $('list'), wb = $('within'); list.textContent = ''; $('kinds').textContent = ''; list.scrollTop = 0;
    lastData = d;
    lastHits = (d.attempts || []).map(function (a, i) { return { n: i + 1, id: a.id, summary: a.summary, tested: a.tested || '', conditions: a.conditions || [], known: !!a.known_problem }; });
    within = wb.value = ''; wb.hidden = true;
    $('sort').hidden = true; $('sort').textContent = '';
    var cut = d.read_first_characters ? 'Only the first ' + d.read_first_characters + ' characters were read. ' : '';
    if (d.listed) { $('ah').textContent = d.headlines.join(' '); $('ap').textContent = cut + (d.partial || ''); }
    else { $('ah').textContent = d.question.trim() ? 'No attempt is listed.' : ''; $('ap').textContent = cut + (d.why_none || ''); }
    drawRows();
  }""",
    "drawRows": r"""function drawRows() {
    var list = $('list'); list.textContent = ''; list.scrollTop = 0;
    var words = within.toLowerCase().split(/\s+/).filter(Boolean);
    var hits = lastHits.filter(function (r) { if (!words.length) return true; var hay = [r.summary, r.tested, r.conditions.join(' '), r.id].join(' ').toLowerCase(); return words.every(function (w) { return hay.indexOf(w) >= 0; }); });
    shown = []; shownBtn = [];
    hits.forEach(function (r) {
      var li = el('li'), b = el('button'); b.type = 'button'; shown.push(r); shownBtn.push(b);
      var l = el('span'); l.appendChild(el('span', 'c', r.summary));
      l.appendChild(el('span', 'o', 'Tested: ' + r.tested + (r.conditions.length ? ' · Conditions in its registry entry: ' + r.conditions.join('; ') : '') + ' · ' + r.id)); b.appendChild(l);
      var m = el('span', 'r'); if (r.known) m.appendChild(el('span', 'k', 'Known problem')); b.appendChild(m);
      b.addEventListener('click', function () { openRecord(r, b); }); li.appendChild(b); list.appendChild(li);
    });
    var near = (lastData && lastData.names_with_these_words) || [];
    if (near.length) {
      list.appendChild(el('li', 'ghead', 'Names with these words'));
      list.appendChild(el('li', 'gnote', 'Other names in DeepFind\'s records that hold the words typed. They are not what was typed: open one to see its attempts.'));
      near.forEach(function (n) {
        var li = el('li', 'near'), b = el('button'), l = el('span'); b.type = 'button';
        l.appendChild(el('span', 'c', n.name)); l.appendChild(el('span', 'o', n.kind + ' · ' + n.attempts + (n.attempts === 1 ? ' attempt' : ' attempts'))); b.appendChild(l);
        b.addEventListener('click', function () { $('q').value = n.name; fetchFor(n.name); }); li.appendChild(b); list.appendChild(li);
      });
    }
    var f = $('foot'); f.textContent = words.length ? 'Showing ' + hits.length + ' of ' + lastHits.length + '. ' : '';
    if (lastData) {
      var q = lastData.question;
      [['How the search reads', '/guide#search'], ['This answer as a page', '/search?q=' + encodeURIComponent(q)], ['as data', '/search.json?q=' + encodeURIComponent(q)]].forEach(function (x, i) {
        if (i) f.appendChild(document.createTextNode(' · ')); var a = el('a', '', x[0]); a.href = x[1]; a.target = '_blank'; a.rel = 'noopener'; f.appendChild(a);
      });
    }
  }""",
    # an ID typed: the search sends it to the lookup as typed (rules(), "ids"); an issued ID ends on its record, anything
    # else on the lookup's own answer, which the sheet shows in the lookup's own words
    "fillId": r"""function fillId(q, head, text) {
    appOff(); guideOff(); lastQ = q; lastHits = []; lastData = null; listFrom = 'search'; $('sh').textContent = 'Has this been tried?';
    var sh = $('sheet'); sh.classList.remove('swap'); void sh.offsetWidth; sh.classList.add('swap');
    $('sq').textContent = q; var list = $('list'); list.textContent = ''; list.scrollTop = 0; $('kinds').textContent = ''; within = $('within').value = ''; $('within').hidden = true; $('sort').hidden = true;
    $('ah').textContent = head; $('ap').textContent = text; $('foot').textContent = '';
  }""",
    "fetchFor": r"""function fetchFor(q) {
    if (busy) return; if (KC.ctx && state !== 'hold') fchat(false, true);
    var tok = ++asking; say('Diving for "' + q + '".', true);
    function show(fill) {
      if (state === 'hold') { fill(); drawChips(); say(''); return; }
      pullSheet(function () { fill(); say(''); }, function () {});
    }
    fetch('/search.json?q=' + encodeURIComponent(q)).then(function (res) {
      var u = new URL(res.url, location.href);
      if (res.redirected && /^\/r\//.test(u.pathname)) return { record: u.pathname };
      if (res.status >= 500) throw new Error(res.status);
      if (res.redirected && u.pathname === '/lookup') {
        // the lookup answers as a page, as data or as text (/api); data and text are opened as they are, as a record's
        // .json and .txt are (A115-2)
        if (!/text\/html/.test(res.headers.get('content-type') || '')) return { away: u.pathname + u.search };
        return res.text().then(function (t) { return { lookup: t }; });
      }
      if (!res.ok) throw new Error(res.status);
      return res.json().then(function (d) { return { data: d }; });
    }).then(function (a) {
      if (tok !== asking) return;
      if (a.away) { say(''); location.href = a.away; return; }
      if (a.record) {
        say('');
        if (/\.(json|txt)$/.test(a.record)) { location.href = a.record; return; }
        var m = a.record.match(/^\/r\/(DF\d{12})(\/v\d+)?$/);
        openStatic(a.record, 'record', RECQ, null, here ? 'link' : 'open', m && !m[2] ? { id: m[1] } : null); return;
      }
      if (a.lookup) {
        var doc = new DOMParser().parseFromString(a.lookup, 'text/html'), ans = doc.querySelector('main .answer'), h = ans && ans.querySelector('b');
        if (!ans) throw new Error('no answer');         // never an empty sheet (A115-2)
        var ps = ans ? Array.prototype.map.call(ans.querySelectorAll('p'), function (p) { return p.textContent.replace(/\s+/g, ' ').trim(); }).filter(Boolean) : [];
        show(function () { fillId(q, h ? h.textContent.replace(/\s+/g, ' ').trim() : '', ps.join(' ')); }); return;
      }
      show(function () { fillSheet(q, a.data); });
    }).catch(function () { if (tok === asking) say('The search did not answer. Try again in a moment.', true); });
  }""",
    # a record opens in the card as its live page (/r/<ID>), with its place among the results
    "openRecord": "function openRecord(r, from, turning) { recStatic(r, from, turning); }",
    "recStatic": """function recStatic(r, from, turning) {
    lastRow = from; var prev = pendingFrom; pendingFrom = null;
    openStatic('/r/' + r.id, 'record', RECQ, prev, turning ? 'turn' : here ? 'link' : 'open', r);
  }""",
    "staticFor": r"""function staticFor(path) { var m = String(path).match(/^\/?r\/(DF\d{12})(\/v\d+)?$/); return m ? ['/r/' + m[1] + (m[2] || ''), 'record', RECQ] : null; }""",
    # a link on a record's page: another record (or its earlier version) opens in the card; data, text and other sites in
    # a new tab; any other page of the site is opened as itself
    "follow": r"""function follow(file, h) {
    var site = /^https?:\/\/(www\.)?deepfind\.com(?=\/|$)/i;
    if (/^[a-z]+:/i.test(h) && !site.test(h)) return false;
    h = h.replace(site, '') || '/';
    if (h.charAt(0) === '#') { var t = $('sp').shadowRoot && $('sp').shadowRoot.getElementById(h.slice(1)); if (t) t.scrollIntoView({ block: 'start', behavior: calm ? 'auto' : 'smooth' }); return true; }
    var m = h.match(/^\/r\/(DF\d{12})(\/v\d+)?$/);
    if (m) { openStatic('/r/' + m[1] + (m[2] || ''), 'record', RECQ, curStatic(), 'link', m[2] ? null : { id: m[1] }); return true; }
    if (/\.(json|jsonl|txt|sha256|xml)(\?|$)/.test(h)) return false;
    location.href = h; return true;
  }""",
    "ctxNow": """function ctxNow() {
    if (here && here.static) return { kind: 'static', scope: here.scope, page: here.ids, sub: 'Questions about this page' };
    if (state === 'hold') {
      if (guideAt >= 0) return { kind: 'guide', scope: 'site', page: ['what', 'search', 'id', 'record', 'kelp'], sub: 'Questions about DeepFind' };
      return { kind: 'answer', scope: 'site', page: ['none', 'names', 'search', 'yesno', 'record'], sub: 'Questions about this answer' };
    }
    return { kind: 'home', scope: 'site', page: ['what', 'holds', 'search', 'id', 'kelp'], sub: 'Questions about DeepFind' };
  }""",
    "route": """function route(to) {
    if (to === 'guide') { whenFront(openGuide); return; }
    if (to === 'kelp') { whenFront(function () { fchat(true); }); return; }
    if (to === 'library') { location.href = '/r'; return; }
    if (KC.ctx) fchat(false, true);
    if (here) { leave(to === 'search' ? 'search' : 'home'); return; }
    if (to === 'search') $('q').focus();
  }""",
    "pask": "function pask(q) { fask(q); }",
    "greet": "function greet() { var gc = chatCtx(); if (gc) fgreet(gc); }",
    "score": r"""function score(e, toks){
    let s = 0; const qw = tokens(e.q);
    for (const t of toks) {
      if (e.keys.includes(t)) s += 3;
      else if (t.length >= 6 && e.keys.some(k => k.length >= 6 && (k.startsWith(t.slice(0, 6)) || t.startsWith(k.slice(0, 6))))) s += 2;
      else if (qw.includes(t)) s += 1;
      else return 0;
    }
    return s;
  }""",
    "startHash": r"""function startHash() {
    var h = location.hash.replace(/^#\/?/, ''), m; if (!h) return;
    // an ID after #/r/ goes the way a typed one does: the search, then the lookup, which answers every form (A115-3)
    if ((m = h.match(/^r\/(.+)$/i))) { var id = m[1]; try { id = decodeURIComponent(id); } catch (e) {} $('q').value = id; fetchFor(id); return; }
    if (h === 'guide' || h === 'kelp' || h === 'search') route(h);
  }""",
}

# The prototype drew a record itself until v168 and kept that code, its own record chat (ASK), its browse and its apps:
# none is reachable once records are their live pages, and each holds sentences about records written for the prototype's
# records. They are emptied, so no such sentence ships in the page's source, where a model reading the HTML would meet it.
UNREACHABLE_FNS = ("countsText", "scopeJudge", "codeText", "whose", "depositorText", "modelText", "byText", "claimWhat",
                   "givenBy", "renderRecord", "draftCite", "draftLicence", "harmLine", "adviceAnswer", "showBrowse",
                   "browseList", "holds")
UNREACHABLE_VARS = {"TIERLINE": "{}", "COUNTS": "{}", "SCOPE": "{}", "ORIGIN": "{}", "DEGREE": "{}", "ACTION": "{}",
                    "RISK": "{}", "TIERSAYS": "{}", "ASK": "[]", "BROWSE": "[]", "DOORS": "[]", "EXAMPLES": "{}",
                    "SIDE": "{}", "FLAG": "{}", "KIND": "{}", "APPNAME": "{}", "APPS": "{}", "FLOWS": "{}",
                    "RANK": "{}", "TIER": "{}", "TIERN": "{}",
                    "HERELABEL": "{ search: 'Search', guide: 'Guide' }"}      # the Menu marks only what the front door opens

VARS = {      # var/const initialisers replaced (the rest of each statement is v170's)
    "PFILES": "{}",
    "STATIC": "{}",
    "GUIDE": '["@@GUIDE@@"]',
    "E": '["@@KELP@@"]',
}

TEXT = [      # (old, new): exact pieces of v170's script, each found exactly once
    # the records file is gone: the page holds no record; the example searches are the site's
    ("fetch('records.json').then(function (r) { return r.json(); })",
     "Promise.resolve({ records: [], topics: [], chips: [\"@@CHIPS@@\"], live: true })"),
    ("if (LIVE) { GUIDE.pop(); document.title = 'DeepFind: the library of failed attempts'; }", ""),
    # a record's page: its known problem is one of the page's own questions (the live page's note, word for word)
    ("    return !!wd;\n",
     "    var kn = m.querySelector('.note.known'); if (kn) add('knownhere', 'What is this record\\'s known problem?', ['known', 'problem', 'problems', 'wrong', 'error', 'mistake', 'flag', 'review', 'reviews'], [txt(kn)]);\n    return !!wd;\n"),
    # openStatic fetches the live page itself, and names it in the address as #/r/<ID>
    ("fetch(tm ? tm.src : file)", "fetch(file)"),
    ("'#/' + file);", "file);"),                       # the address bar shows the record's own address (A112-5)
    # leaving a record: the front page's own address again; a hide that comes after a record opened again is dropped (A112-1)
    ("try { if (location.hash.indexOf('#/r/') === 0 || location.hash.indexOf('#/p/') === 0) history.replaceState(null, '', location.pathname + location.search); } catch (e) {}",
     "try { if (location.hash.indexOf('#/r/') === 0 || /^\\/r\\//.test(location.pathname)) history.replaceState(null, '', '/'); } catch (e) {}"),
    ("setTimeout(function () { pg.hidden = true; pg.classList.remove('out');",
     "setTimeout(function () { if (here) return; pg.hidden = true; pg.classList.remove('out');"),
    # Kelp's frames and timings from the site's root, whatever address the bar shows
    ("return 's/' + name + SUF", "return '/s/' + name + SUF"),
    ("fetch('clips/meta.json')", "fetch('/clips/meta.json')"),
    # the boxes ask for what the search reads (A112-6)
    ("$('q').placeholder = ph ? 'Has this been tried?' : 'Has this been tried? Describe what you want to try'; $('pq').placeholder = ph ? 'Search again' : 'Has this been tried? Describe what you want to try';",
     "$('q').placeholder = ph ? 'A treatment or a condition' : 'Has this been tried? A treatment or a condition'; $('pq').placeholder = ph ? 'A treatment or a condition' : 'Has this been tried? A treatment or a condition';"),
    # "What changed?" keeps an address's words (A112-8); the way back from a record's version is "Back to the record" (A112-9)
    ("function (a) { a.remove(); }", "function (a) { a.replaceWith(a.textContent); }"),
    ("/^p\\/r\\//.test(fromStatic.file)", "/^\\/?r\\//.test(fromStatic.file)"),
]
APPEND_AFTER = ("function footNote() { return ''; }",
                "\n  var lastData = null, asking = 0, RECQ = " + RECQ + ";      // the live front door: the last answer, the search asked last, a record's own questions")


def ranges(js: str) -> dict:
    env = dict(os.environ, ACORN=os.environ.get("ACORN", "acorn"))
    out = subprocess.run(["node", str(Path(__file__).with_name("jsranges.js"))], input=js, capture_output=True, text=True,
                         env=env, check=True)
    return json.loads(out.stdout)


def patch_js(js: str) -> str:
    for old, new in TEXT:
        if js.count(old) != 1:
            raise SystemExit(f"frontdoor_make: v170's script has {js.count(old)} of {old[:60]!r}")
        js = js.replace(old, new)
    r = ranges(js)
    edits = []
    for name, new in FUNCTIONS.items():
        found = r["fns"].get(name) or []
        if len(found) != 1:
            raise SystemExit(f"frontdoor_make: {len(found)} functions named {name}")
        edits.append((found[0][0], found[0][1], new))
    for name in UNREACHABLE_FNS:
        found = r["fns"].get(name) or []
        if len(found) != 1:
            raise SystemExit(f"frontdoor_make: {len(found)} functions named {name}")
        edits.append((found[0][0], found[0][1], f"function {name}() {{ return ''; }}"))
    for name, new in list(VARS.items()) + list(UNREACHABLE_VARS.items()):
        found = r["vars"].get(name) or []
        if len(found) != 1:
            raise SystemExit(f"frontdoor_make: {len(found)} declarations of {name}")
        edits.append((found[0][0], found[0][1], new))
    for a, b, new in sorted(edits, reverse=True):
        js = js[:a] + new + js[b:]
    old, add = APPEND_AFTER
    if js.count(old) != 1:
        raise SystemExit("frontdoor_make: footNote not found once")
    js = js.replace(old, old + add)
    env = dict(os.environ, ACORN=os.environ.get("ACORN", "acorn"))
    js = subprocess.run(["node", str(Path(__file__).with_name("jsstrip.js"))], input=js, capture_output=True, text=True,
                        env=env, check=True).stdout
    ranges(js)                                     # the patched script still parses
    for gone in ("records.json", "p/r/", "claude.ai/artifact", "Prototype.", "This prototype"):
        if gone in js and gone not in ("p/r/",):
            print(f"note: {gone!r} is still in the script (unreachable code)", file=sys.stderr)
    return js


def scope_css(css: str) -> str:
    """the prototype's rules on the whole page apply only with script (html.js); everything else is under its own ids"""
    def one(sel: str) -> str:
        m = re.match(r"^(\s*(?:/\*.*?\*/\s*)*)(.*)$", sel, re.S)      # a comment before a selector stays where it is
        if m.group(1):
            return m.group(1) + one(m.group(2))
        s = sel.strip()
        if s.startswith("html"):
            return "html.js" + s[4:]
        if s.startswith(":root"):
            return ":root.js" + s[5:]
        if s.startswith("::view-transition"):
            return "html.js" + s
        if re.match(r"^(body|canvas)\b", s):
            return "html.js " + s
        return s
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)                 # comments out first: theirs hold ; and @
    css = css.replace('url("fonts/', 'url("/fonts/')
    out, i = [], 0
    for m in re.finditer(r"([^{}@;]+)\{", css):
        sel = m.group(1)
        if re.match(r"^\s*(from|to|\d+%)", sel) or not sel.strip():
            continue
        out.append(css[i:m.start(1)])
        lead = sel[:len(sel) - len(sel.lstrip())]
        out.append(lead + ",".join(one(x) for x in sel.split(",")))
        i = m.end(1)
    out.append(css[i:])
    return "".join(out)


def main() -> int:
    s = SRC.read_text(encoding="utf-8")
    if hashlib.sha256(SRC.read_bytes()).hexdigest() != SHA:
        raise SystemExit("frontdoor_make: v170.html is not the published prototype")
    css = re.search(r"<style>(.*?)</style>", s, re.S).group(1)
    body = s[s.index("<body>") + 6:s.index("<script>")]
    js = re.search(r"<script>(.*?)</script>", s, re.S).group(1)
    body = re.sub(r"\s*<noscript>.*?</noscript>", "", body, count=1, flags=re.S)
    body = re.sub(r"\s*<!-- menu:start -->.*?<!-- menu:end -->", "", body, count=1, flags=re.S)
    body = body.replace("<span>Answers only from this record</span>", "<span>Questions about this page</span>")   # what drawPanel says on a page
    body = body.replace('placeholder="Has this been tried? Describe what you want to try"', 'placeholder="Has this been tried? A treatment or a condition"')
    body = body.replace('aria-label="Search the record"', 'aria-label="Search DeepFind"')
    body, n = re.subn(r'<a class="addb"[^>]*>.*?</a>', "", body, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("frontdoor_make: no Add a failed attempt in the bar")
    (HERE / "front.css").write_text(scope_css(css), encoding="utf-8")
    (HERE / "body.html").write_text(body.strip() + "\n", encoding="utf-8")
    (HERE / "front.js").write_text(patch_js(js), encoding="utf-8")
    print("front.css, body.html, front.js written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
