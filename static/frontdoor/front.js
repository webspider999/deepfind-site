// L-10dec-2: an answer puts the question that asked it at the top of the log, with the answer's start under it;
// the reader scrolls on. Anything else (a question on its own, a greeting) shows the log's end.
function toAsked(log, m) { var q = m.previousElementSibling;
  if (/(^| )k( |$)/.test(m.className) && q && /(^| )u( |$)/.test(q.className)) log.scrollTop += q.getBoundingClientRect().top - log.getBoundingClientRect().top - 8;
  else if (!(/(^| )k( |$)/.test(m.className) && q && /(^| )k( |$)/.test(q.className))) log.scrollTop = log.scrollHeight; }


const KelpAnswers = (() => {
  const esc = v => String(v == null ? "" : v).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const G = n => `From DeepFind's guide, part ${n}`;

  const E = ["@@KELP@@"];
  const BY = Object.fromEntries(E.map(e => [e.id, e]));
  const STOP = new Set("a an the is are was were be been being do does did i im my me we our you your it its this that these those to of in on for and or with about there here if so at by from as can could would should will what whats how which when where am".split(" "));

  const KEEP = new Set(["who","why","not","me","you","ai","id","see","been"]);
  function norm(t){
    return " " + t.toLowerCase().replace(/co[\s-]?sign/g, "cosign").replace(/e-mail/g, "email").replace(/cc[\s-]?by/g, "ccby").replace(/sign[\s-]?in|log[\s-]?in/g, "signin").replace(/\b[1-5] (of|out of) 5\b/g, "tier").replace(/[^a-z0-9@]+/g, " ") + " ";
  }
  function tokens(t){ return norm(t).trim().split(/\s+/).filter(w => w && (KEEP.has(w) || (!STOP.has(w) && w.length > 1))); }
  function score(e, toks){
    let s = 0; const qw = tokens(e.q);
    for (const t of toks) {
      if (e.keys.includes(t)) s += 3;
      else if (t.length >= 6 && e.keys.some(k => k.length >= 6 && (k.startsWith(t.slice(0, 6)) || t.startsWith(k.slice(0, 6))))) s += 2;
      else if (qw.includes(t)) s += 1;
      else return 0;
    }
    return s;
  }
  function answerHTML(e){
    return (e.film ? `<button type="button" class="filmgo" popovertarget="filmbox">${esc(e.film)}</button>` : "") + e.a.map(p => Array.isArray(p) ? `<ul>${p.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p style="margin:0 0 .35rem">${esc(p)}</p>`).join("") + `<span class="from">${esc(e.from)}</span>`;
  }
  const inScope = (e, scope) => !e.only || e.only.includes(scope);

  function rank(text, scope, page){
    const toks = tokens(text);
    return E.filter(e => inScope(e, scope)).map(e => [e, score(e, toks) + ((page || []).includes(e.id) ? 0.5 : 0)]).sort((a, b) => b[1] - a[1]);
  }
  return {E, BY, esc, answerHTML, inScope, rank};
})();

const KelpHelp = typeof document !== "undefined" && document.getElementById("kh") ? (() => {
  const $ = s => document.querySelector(s);
  const {E, BY, esc, answerHTML, inScope, rank} = KelpAnswers;
  const EMBED = window.parent !== window && document.documentElement.hasAttribute("data-embed");
  const post = m => { try { window.parent.postMessage(Object.assign({deepfind: "kelp"}, m), "*"); } catch (x) {} };
  let page = [], asked = new Set(), opened = false, scope = "deposit";
  const here = e => inScope(e, scope);
  const log = () => $("#khLog");
  function say(html, cls){ const d = document.createElement("div"); d.className = "m " + cls; d.innerHTML = html; log().append(d); toAsked(log(), d); }
  function chips(list){
    const box = $("#khChips"); box.innerHTML = "";
    for (const id of list) {
      const e = BY[id]; if (!e) continue;
      const b = document.createElement("button"); b.type = "button"; b.className = "chip"; b.textContent = e.q;
      b.onclick = () => { say(esc(e.q), "u"); answer(e); }; box.append(b);
    }
    const all = document.createElement("button"); all.type = "button"; all.className = "chip"; all.textContent = "Every question I can answer";
    const others = E.filter(here).map(e => e.id).filter(id => !list.includes(id));
    all.onclick = () => chips(others);
    if (others.length) box.append(all);
  }
  function rest(){ return page.filter(id => !asked.has(id) && here(BY[id])).concat(E.filter(here).map(e => e.id).filter(id => !page.includes(id) && !asked.has(id))).slice(0, 6); }
  function answer(e){ asked.add(e.id); say(answerHTML(e), "k"); chips(rest()); const l = log(); toAsked(l, l.lastElementChild); }
  function ask(text){
    const t = text.trim(); if (!t) return;
    say(esc(t), "u");
    if (/^(hi|hello|hey|good (morning|afternoon|evening))\b/i.test(t) && t.split(/\s+/).length <= 3) { say("Hello. Ask me anything about DeepFind or this page.", "k"); return; }
    if (/^(thanks|thank you|thx|cheers)\b/i.test(t)) { say("You're welcome.", "k"); return; }
    if (/\b(who|what) are you\b/i.test(t)) { answer(BY.kelp); return; }
    const ranked = rank(t, scope, page);
    const [best, s1] = ranked[0], [second, s2] = ranked[1];
    if (s1 < 3) {
      say("I could not match that to a question I can answer, and I answer only from DeepFind's guide and the page that is open, so I won't guess. These are questions I can answer here:", "k");
      chips(rest()); return;
    }
    answer(best);
    if (s2 >= 3 && s1 - s2 <= 1) say(`Or did you mean: <button type="button" class="lnk" data-kh="${second.id}">${esc(second.q)}</button>`, "k");
  }

  function place(){
    const k = $("#kh"), bar = document.querySelector("header.bar, .bar");
    k.style.top = matchMedia("(min-width:861px)").matches && bar ? Math.max(16, Math.round(bar.getBoundingClientRect().bottom + 10)) + "px" : "";
  }
  addEventListener("resize", () => { if ($("#kh").classList.contains("open")) place(); });
  function open(focusInput){
    const k = $("#kh"); place(); k.classList.add("open"); k.setAttribute("aria-hidden", "false");
    if (!opened) { opened = true; say("Ask me anything about DeepFind or this page. I answer from DeepFind's own guide, so if it does not say, I'll tell you.", "k"); chips(rest()); }
    if (focusInput !== false && matchMedia("(min-width:861px)").matches) $("#khIn").focus({preventScroll:true});
    else $("#khX").focus({preventScroll:true});
  }
  function close(){ const k = $("#kh"); k.classList.remove("open"); k.setAttribute("aria-hidden", "true"); if (lastOpener) lastOpener.focus({preventScroll:true}); }
  let lastOpener = null;
  document.addEventListener("click", e => {

    const o = e.target.closest("[data-help]");
    if (o && EMBED) { e.preventDefault(); post({type: "help", id: o.dataset.help || "", scope, page}); return; }
    if (o) { lastOpener = o; const e2 = BY[o.dataset.help]; open(!e2); if (e2) { say(esc(e2.q), "u"); answer(e2); } return; }
    const c = e.target.closest("[data-kh]"); if (c && BY[c.dataset.kh]) { say(esc(BY[c.dataset.kh].q), "u"); answer(BY[c.dataset.kh]); }
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && $("#kh").classList.contains("open") && !document.querySelector(".dmenu:popover-open")) close(); });
  $("#khX").onclick = close;
  $("#khAsk").onsubmit = e => { e.preventDefault(); const i = $("#khIn"); ask(i.value); i.value = ""; };
  return {

    setPage(ids){ page = ids.slice(); if (EMBED) post({type: "page", scope, page}); if (opened) chips(rest()); },
    setScope(name){ scope = name; if (EMBED) post({type: "page", scope, page}); },
    open, close, ask, entries: E
  };
})() : null;
if (typeof module !== "undefined") module.exports = KelpAnswers;

(function () {
  'use strict';
  var FPS = 12, calm = !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches), still = false;
  var $ = function (id) { return document.getElementById(id); };
  var view = $('view'), stage = $('stage'), tool = $('tool'), cv = $('cv'), over = $('over'), ctx = cv.getContext('2d'), octx = over.getContext('2d');
  var mcv = $('mcv'), mctx = mcv.getContext('2d');

  var mf = null, mfw = 0, mraf = 0, mjob = 0, mdirty = false, MF = {};
  function miniSize() {
    var pg = $('page'), was = pg.hidden; if (was) { pg.style.visibility = 'hidden'; pg.hidden = false; }
    var kw = $('kwp').getBoundingClientRect().width || 200; if (was) { pg.hidden = true; pg.style.visibility = ''; }
    var d = window.devicePixelRatio || 1, w = Math.max(2, Math.round(kw * d)); return { w: w, h: Math.round(w * 1.1), d: d };
  }
  function fitMini() {
    var z = miniSize(); if (mcv.width !== z.w || mcv.height !== z.h) { mcv.width = z.w; mcv.height = z.h; mdirty = true; }
    mcv.style.width = z.w / z.d + 'px'; mcv.style.height = z.h / z.d + 'px'; mcv.style.transform = '';
    if (!$('page').hidden) { var r = mcv.getBoundingClientRect(), dx = Math.round(r.left * z.d) / z.d - r.left, dy = Math.round(r.top * z.d) / z.d - r.top; if (Math.abs(dx) > 0.001 || Math.abs(dy) > 0.001) mcv.style.transform = 'translate(' + dx.toFixed(4) + 'px,' + dy.toFixed(4) + 'px)'; }
    return z;
  }
  function drawMini(bmp, sx, sy, k) {
    k = k || K; mctx.imageSmoothingEnabled = true; mctx.imageSmoothingQuality = 'high'; mctx.clearRect(0, 0, mcv.width, mcv.height); mctx.drawImage(bmp, sx + 120 * k, sy + 150 * k, 850 * k, 935 * k, 0, 0, mcv.width, mcv.height);
  }

  var scv = document.createElement('canvas'); scv.width = 850; scv.height = 935; var sctx = scv.getContext('2d', { willReadFrequently: true });
  function taps(sn, dn) {
    var r = sn / dn, n = Math.ceil(r) + 1, st = new Int32Array(dn), ct = new Int32Array(dn), wt = new Float32Array(dn * n), d, i, c;
    for (d = 0; d < dn; d++) { var a0 = d * r, a1 = a0 + r; st[d] = Math.floor(a0); c = 0; for (i = st[d]; i < a1 && i < sn; i++) wt[d * n + c++] = Math.min(i + 1, a1) - Math.max(i, a0); ct[d] = c; }
    return { st: st, ct: ct, wt: wt, n: n };
  }
  function shrink(src, sw, sh, dw, dh) {
    var X = taps(sw, dw), Y = taps(sh, dh), tmp = new Float32Array(dw * sh * 4), out = new Uint8ClampedArray(dw * dh * 4), area = (sw / dw) * (sh / dh), x, y, k, p, o, w, a, r, g, b, al, row, c, base;
    for (y = 0; y < sh; y++) { row = y * sw * 4; for (x = 0; x < dw; x++) {
      r = g = b = al = 0; p = row + X.st[x] * 4; c = X.ct[x]; base = x * X.n;
      for (k = 0; k < c; k++, p += 4) { a = src[p + 3]; if (a) { a *= X.wt[base + k]; r += src[p] * a; g += src[p + 1] * a; b += src[p + 2] * a; al += a; } }
      if (al) { o = (y * dw + x) * 4; tmp[o] = r; tmp[o + 1] = g; tmp[o + 2] = b; tmp[o + 3] = al; }
    } }
    for (y = 0; y < dh; y++) { c = Y.ct[y]; base = y * Y.n; for (x = 0; x < dw; x++) {
      r = g = b = al = 0; p = (Y.st[y] * dw + x) * 4;
      for (k = 0; k < c; k++, p += dw * 4) { a = tmp[p + 3]; if (a) { w = Y.wt[base + k]; r += tmp[p] * w; g += tmp[p + 1] * w; b += tmp[p + 2] * w; al += a * w; } }
      if (al) { o = (y * dw + x) * 4; out[o] = r / al; out[o + 1] = g / al; out[o + 2] = b / al; out[o + 3] = al / area; }
    } }
    return out;
  }
  function buildMini() {
    var z = miniSize(), job = ++mjob, out = [], k = 0, B = bins.float, sheets = B.length;
    function drop(a) { a.forEach(function (b) { if (b.close) b.close(); }); }
    function next() {
      if (job !== mjob) { drop(out); return; }
      if (k >= sheets) { MF[z.w] = out; mf = out; mfw = z.w; mdirty = true; if (here && !mraf) startMini(); return; }
      createImageBitmap(B[k]).then(function (sh) {
        var j = 0;
        (function one() {
          if (job !== mjob) { if (sh.close) sh.close(); drop(out); return; }
          if (j === 4) { if (sh.close) sh.close(); k++; setTimeout(next, 12); return; }
          var cw = Math.round(850 * B.K), ch = Math.round(935 * B.K); if (scv.width !== cw) { scv.width = cw; scv.height = ch; } sctx.clearRect(0, 0, cw, ch); sctx.drawImage(sh, (j % 2) * B.W + 120 * B.K, Math.floor(j / 2) * B.H + 150 * B.K, 850 * B.K, 935 * B.K, 0, 0, cw, ch);
          var c = document.createElement('canvas'); c.width = z.w; c.height = z.h;
          if (z.w >= cw) { var uc = c.getContext('2d'); uc.imageSmoothingEnabled = true; uc.imageSmoothingQuality = 'high'; uc.drawImage(scv, 0, 0, cw, ch, 0, 0, z.w, z.h); out.push(c); j++; setTimeout(one, 8); return; }
          c.getContext('2d').putImageData(new ImageData(shrink(sctx.getImageData(0, 0, cw, ch).data, cw, ch, z.w, z.h), z.w, z.h), 0, 0);
          out.push(c); j++; (window.requestIdleCallback ? function (f) { requestIdleCallback(f, { timeout: 120 }); } : function (f) { setTimeout(f, 16); })(one);
        })();
      }).catch(function () {});
    }
    next();
  }
  function paintMini(bmp) {
    mctx.clearRect(0, 0, mcv.width, mcv.height);
    if (bmp.width === mcv.width && bmp.height === mcv.height) mctx.drawImage(bmp, 0, 0);
    else { mctx.imageSmoothingEnabled = true; mctx.imageSmoothingQuality = 'high'; mctx.drawImage(bmp, 0, 0, mcv.width, mcv.height); }
  }
  function startMini() {
    cancelAnimationFrame(mraf); cancelAnimationFrame(raf); cur = null;
    var t0 = 0, last = -1;
    function tick(now) {
      mraf = 0; if (!here) return; if (!t0) t0 = now;
      var f = still ? 0 : Math.floor((now - t0) * FPS / 1000) % mf.length;
      if (f !== last || mdirty) { paintMini(mf[f]); last = f; mdirty = false; $('mini').classList.remove('wait'); }
      mraf = requestAnimationFrame(tick);
    }
    mraf = requestAnimationFrame(tick);
  }
  var mre = 0;
  window.addEventListener('resize', function () { clearTimeout(mre); mre = setTimeout(function () { if (!meta || !bins.float) return; var z = here ? fitMini() : miniSize(); if (z.w !== mfw) { MF = {}; buildMini(); } }, 180); });
  function refitMini() { var z = fitMini(); if (MF[z.w]) { mf = MF[z.w]; mfw = z.w; } else if (meta && bins.float) buildMini(); mdirty = true; }
  var says = $('says'), meta = null, bins = {}, state = 'loading', busy = true, lastRow = null, here = null, lastQ = '', lastHits = [];

  // each issued record's kind of failure, tier, field, source and side (build.front_facts), for Show, Sorted by and the
  // library's tiles, as the design has them (Web, 10 Dec 2026: the design is the spec)
  var FACTS = ["@@FACTS@@"];
  var KIND = FACTS.kinds, RANK = {}, TIER = {};
  Object.keys(FACTS.tiers).forEach(function (k) { TIER[k] = FACTS.tiers[k][0]; RANK[k] = FACTS.tiers[k][1]; });
  function withFacts(r) {
    var f = FACTS.recs[r.id] || ['', '', '', '', 'unclear', ''];
    r.failure_type = f[0]; r.confidence_tier = f[1]; r.field = f[2]; r.source = { name: f[3] }; r.counts_against_claim = f[4]; r.review = f[5] === 'review';
    return r;
  }
  var R = [];
  function addRecords() {}
  function listTopics() { return TOPICS.length < 2 ? TOPICS.join('') : TOPICS.slice(0, -1).join(', ') + ' and ' + TOPICS[TOPICS.length - 1]; }

  var STOP = ' the what was were does did and for with without how why this that has have had been being tried try trying are any not work works worked working can could would should will you your our its about tell show give from into onto than then when where which who whom whether there their they them also just like want know need much many more most some other others ever anyone someone something anything thing things way ways use used using get got does done doing make made very really still here only out off over under yes ';
  function words(s) { return (s || '').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean); }
  function stem(x) { return x.length > 3 && /[^s]s$/.test(x) ? x.slice(0, -1) : x; }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function nid(r) { return r.id; }
  function src(r) { return r.source.name; }
  function fillSheet(q, d) {
    appOff(); lastQ = q; listFrom = 'search'; guideOff(); $('sh').textContent = 'Has this been tried?';
    var sh = $('sheet'); sh.classList.remove('swap'); void sh.offsetWidth; sh.classList.add('swap');
    $('sq').textContent = q; var list = $('list'); list.textContent = ''; $('kinds').textContent = ''; list.scrollTop = 0;
    lastData = d;
    var na = (d.attempts || []).length;      // best match first is the search's own order
    lastHits = (d.attempts || []).map(function (a, i) { return withFacts({ n: i + 1, score: na - i, id: a.id, summary: a.summary, tested: a.tested || '', conditions: a.conditions || [], known: !!a.known_problem }); });
    // Web, 23 Dec 2026: the records that name every word typed, or the one spelling close to it, after the attempts listed
    // and each with why it is here (api/search.py also(): never part of the attempts)
    var al = d.also || null;
    if (al) al.attempts.forEach(function (a, i) { lastHits.push(withFacts({ n: na + i + 1, score: -1 - i, id: a.id, summary: a.summary, tested: a.tested || '', conditions: a.conditions || [], known: !!a.known_problem, why: a.matched, source: a.source })); });
    fillWithin(lastHits.length, al ? 'records' : 'attempts');
    var cut = d.read_first_characters ? 'Only the first ' + d.read_first_characters + ' characters were read. ' : '';
    // beside the count, the attempts under other names holding every word typed (A122-1: a model read the count as all)
    var oth = d.under_other_names && d.under_other_names.sentence ? ' ' + d.under_other_names.sentence : '';
    if (d.listed) { $('ah').textContent = d.headlines.join(' '); namesLink($('ap'), cut + (d.partial || '') + (al ? ' ' + al.title + ' They are below, after these.' : oth)); }
    else if (al) { $('ah').textContent = al.title; namesLink($('ap'), cut + al.sentence); }
    else { $('ah').textContent = d.title || ''; namesLink($('ap'), cut + (d.why_none || '') + oth); }
    answerBefore = null; fromId = false;
    pick = {}; other = {}; noFail = false; noOther = false; open = ''; drawList();
  }
  // A117-6: "/names" in the answer's line is a link to the page of every name, opened in the card like the Menu's places
  function namesLink(p, text) {
    p.textContent = ''; var parts = text.split(/(\/names)(?=[.\s]|$)/);
    parts.forEach(function (x) {
      if (x !== '/names') { if (x) p.appendChild(document.createTextNode(x)); return; }
      var a = el('a', '', '/names'); a.href = '/names'; a.addEventListener('click', function (e) { e.preventDefault(); openPage('/names'); }); p.appendChild(a);
    });
  }
  // A117-3: the library opened from an answer keeps a way back to it, and the browser's Back returns to it;
  // A117-4: a record opened from an ID typed over an answer says what Back returns to
  var answerBefore = null, fromId = false;
  // the box beside the headline searches inside the list already on the sheet (the design's; Web, 30 Nov 2026)
  function fillWithin(n, what) {
    var wb = $('within'), w = what === 'records' ? recs(n) : n + ' attempts'; within = wb.value = ''; wb.hidden = n < 2;
    wb.placeholder = (phone() ? 'Search these ' : 'Search within these ') + w; wb.setAttribute('aria-label', 'Search within these ' + w);
  }

  // Two Show buttons and the order, as the design's sheet (Web, 30 Nov 2026). The split is the record's own answer to
  // "Does it count against the claim?"; a record a known problem may change (build.front_facts) is with the unclear ones.
  var SIDE = { yes: ['counts against the claim', 'Counts against the claim'], no: ['do not count', 'Does not count against the claim'], unclear: ['is or may be unclear', 'Is or may be unclear whether it counts'] };
  var FLAG = { no: 'Does not count against the claim: it ended for a reason that does not bear on it', unclear: 'Unclear whether it counts against the claim: the source does not say enough',
               review: 'Reviews since it was issued found that whether it counts against the claim is or may be unclear: open the record' };
  function sideOf(r) { return r.counts_against_claim === 'yes' ? 'yes' : r.counts_against_claim === 'no' ? 'no' : 'unclear'; }
  var pick = {}, other = {}, noFail = false, noOther = false, open = '', within = '', order = 'match';
  function drawList() {
    var bar = $('sort'), count = {}, oc = { no: 0, unclear: 0 }, nf = 0, no = 0; bar.textContent = '';
    lastHits.forEach(function (r) { var sd = sideOf(r); if (sd === 'yes') { nf++; count[r.failure_type] = (count[r.failure_type] || 0) + 1; } else { no++; oc[sd]++; } });
    var kinds = Object.keys(KIND).sort(function (a, b) { return (count[b] || 0) - (count[a] || 0); });
    var anyK = Object.keys(pick).length > 0, anyO = Object.keys(other).length > 0;
    bar.hidden = lastHits.length < 2;
    function opt(to, text, on, fn, off) { var b = el('button', '', text); b.type = 'button'; b.setAttribute('aria-pressed', on ? 'true' : 'false'); b.disabled = !!off; b.addEventListener('click', fn); to.appendChild(b); }
    function menu(id, text) { var b = el('button', 'show', text); b.type = 'button'; b.dataset.m = id; b.setAttribute('aria-expanded', open === id ? 'true' : 'false'); b.addEventListener('click', function () { open = open === id ? '' : id; drawList(); $('sort').querySelector('[data-m="' + id + '"]').focus({ preventScroll: true }); }); return b; }
    var top = el('div', 'top');
    top.appendChild(menu('k', 'Show: ' + (noFail ? 'none that count against the claim' : anyK ? kinds.filter(function (k) { return pick[k]; }).map(function (k) { return KIND[k].toLowerCase(); }).join(', ') : nf === 1 ? 'the 1 that counts against the claim' : 'all ' + nf + ' that count against the claim')));
    if (no) top.appendChild(menu('o', 'Do not count, or unclear: ' + (noOther ? 'none' : anyO ? ['no', 'unclear'].filter(function (k) { return other[k]; }).map(function (k) { return SIDE[k][0]; }).join(', ') : no === 1 ? 'the 1' : 'all ' + no)));
    var OL = { match: 'best match first', high: 'highest confidence first', low: 'lowest confidence first' }, NEXT = { match: 'high', high: 'low', low: 'match' };
    var ob = el('button', 'order', 'Sorted by: ' + OL[order]); ob.type = 'button'; ob.setAttribute('aria-label', 'Sorted by ' + OL[order] + '. Press for ' + OL[NEXT[order]] + '.');
    ob.addEventListener('click', function () { order = NEXT[order]; drawList(); $('sort').querySelector('.order').focus({ preventScroll: true }); });
    top.appendChild(ob); bar.appendChild(top);
    if (open === 'k') {
      var box = el('div', 'opts'); box.appendChild(el('span', 'lab', 'Kinds of failure, among those that count against the claim'));
      opt(box, 'All ' + nf, !noFail && !anyK, function () { pick = {}; noFail = false; drawList(); }, !nf);
      kinds.forEach(function (k) { opt(box, KIND[k] + ' ' + (count[k] || 0), !noFail && !!pick[k], function () { noFail = false; if (pick[k]) delete pick[k]; else pick[k] = 1; drawList(); }, !count[k]); });
      opt(box, 'None', noFail, function () { noFail = !noFail; pick = {}; drawList(); }, !nf);
      bar.appendChild(box);
    }
    if (open === 'o' && no) {
      var bx = el('div', 'opts'); bx.appendChild(el('span', 'lab', 'Attempts that do not count against the claim, or where it is unclear'));
      opt(bx, 'All ' + no, !noOther && !anyO, function () { other = {}; noOther = false; drawList(); });
      ['no', 'unclear'].forEach(function (k) { opt(bx, SIDE[k][1] + ' ' + oc[k], !noOther && !!other[k], function () { noOther = false; if (other[k]) delete other[k]; else other[k] = 1; drawList(); }, !oc[k]); });
      opt(bx, 'None', noOther, function () { noOther = !noOther; other = {}; drawList(); });
      bar.appendChild(bx);
    }
    drawRows();
  }
  var shown = [], shownBtn = [];
  function drawRows() {
    var list = $('list'), anyK = Object.keys(pick).length > 0, anyO = Object.keys(other).length > 0, narrowed = anyK || anyO || noFail || noOther; list.textContent = ''; list.scrollTop = 0;
    var hits = lastHits.filter(function (r) { var sd = sideOf(r); return sd === 'yes' ? !noFail && (!anyK || pick[r.failure_type]) : !noOther && (!anyO || other[sd]); });
    var words = within.toLowerCase().split(/\s+/).filter(Boolean);
    var hayOf = function (r) { return [r.summary, r.tested, (r.conditions || []).join(' '), r.field, KIND[r.failure_type], TIER[r.confidence_tier], src(r), r.id].join(' ').toLowerCase(); }, swaps = [];
    if (words.length) {
      var hays = lastHits.map(hayOf);
      words = words.map(function (w) {
        if (w.length < 4 || hays.some(function (h) { return h.indexOf(w) >= 0; })) return w;
        var near = closest(w, wordsOf(hays)); if (near) swaps.push([w, near]); return near || w;
      });
      hits = hits.filter(function (r) { var hay = hayOf(r); return words.every(function (w) { return hay.indexOf(w) >= 0; }); });
    }
    hits.sort(function (a, b) { var t = (RANK[b.confidence_tier] || 0) - (RANK[a.confidence_tier] || 0); return order === 'match' ? (b.score - a.score) || t || a.n - b.n : (order === 'low' ? -t : t) || (b.score - a.score) || a.n - b.n; });
    shown = hits.slice(); shownBtn = [];
    if (swaps.length && hits.length) list.appendChild(el('li', 'gnote swapped', swaps.map(function (x) { return 'Nothing here is spelled \u201c' + x[0] + '\u201d. These hold \u201c' + x[1] + '\u201d, the closest spelling.'; }).join(' ')));
    var also = listFrom === 'search' && lastData && lastData.listed && lastData.also, headed = false;
    hits.forEach(function (r) {
      if (also && r.why && !headed && order === 'match') { headed = true; list.appendChild(el('li', 'ghead', also.title.replace(/\.$/, ''))); list.appendChild(el('li', 'gnote', also.sentence)); }
      var li = el('li'), b = el('button'); b.type = 'button'; shownBtn.push(b);
      var l = el('span'); l.appendChild(el('span', 'c', r.summary)); l.appendChild(el('span', 'o', [src(r), r.id].filter(Boolean).join(' · '))); if (r.why) l.appendChild(el('span', 'o why', 'Why it is here: ' + r.why)); b.appendChild(l);
      var m = el('span', 'r'); if (r.failure_type) m.appendChild(el('span', 'k', KIND[r.failure_type])); if (r.confidence_tier) m.appendChild(el('span', '', TIER[r.confidence_tier])); if (r.field) m.appendChild(el('span', '', r.field));
      if (sideOf(r) !== 'yes') l.appendChild(el('span', 'flag', FLAG[r.review ? 'review' : sideOf(r)]));
      if (r.known && !r.review) l.appendChild(el('span', 'flag', 'Known problem: open the record for what a reader may get wrong'));
      b.appendChild(m); b.addEventListener('click', function () { openRecord(r, b); }); li.appendChild(b); list.appendChild(li);
    });
    if (!hits.length && lastHits.length) list.appendChild(el('li', 'none', words.length && narrowed ? 'Nothing matches "' + within.trim() + '" with what is chosen above.' : words.length ? 'None of these ' + lastHits.length + (listFrom === 'browse' ? ' records ' : ' attempts ') + (lastHits.length === 1 ? 'mentions' : 'mention') + ' "' + within.trim() + '".' : 'Nothing is chosen to show. Pick something in either list.'));
    var dym = (listFrom === 'search' && lastData && !lastData.also && lastData.did_you_mean) || [];
    if (dym.length) {
      list.appendChild(el('li', 'ghead', 'Did you mean'));
      if (lastData.did_you_mean_note) list.appendChild(el('li', 'gnote', lastData.did_you_mean_note));
      dym.forEach(function (s) {
        var li = el('li', 'near'), b = el('button'), l = el('span'); b.type = 'button';
        l.appendChild(el('span', 'c', s.question)); l.appendChild(el('span', 'o', s.headlines.join(' '))); b.appendChild(l);
        b.addEventListener('click', function () { $('q').value = s.question; fetchFor(s.question); }); li.appendChild(b); list.appendChild(li);
      });
    }
    var prs = (listFrom === 'search' && lastData && !lastData.also && lastData.pairs) || [];      // A122-6
    if (prs.length) {
      list.appendChild(el('li', 'ghead', 'Pairs of these names'));
      if (lastData.pairs_note) list.appendChild(el('li', 'gnote', lastData.pairs_note + (lastData.pairs_in_all ? ' ' + lastData.pairs_in_all : '')));
      prs.forEach(function (s) {
        var li = el('li', 'near'), b = el('button'), l = el('span'); b.type = 'button';
        l.appendChild(el('span', 'c', s.question)); l.appendChild(el('span', 'o', s.headlines.join(' '))); b.appendChild(l);
        b.addEventListener('click', function () { $('q').value = s.question; fetchFor(s.question); }); li.appendChild(b); list.appendChild(li);
      });
    }
    var near = (listFrom === 'search' && lastData && lastData.names_with_these_words) || [];
    if (near.length) {
      list.appendChild(el('li', 'ghead', 'Names with these words'));
      list.appendChild(el('li', 'gnote', 'Other names in DeepFind\'s records that hold the words typed. They are not what was typed: open one to see its attempts.'));
      near.forEach(function (n) {
        var li = el('li', 'near'), b = el('button'), l = el('span'); b.type = 'button';
        l.appendChild(el('span', 'c', n.name)); l.appendChild(el('span', 'o', n.kind + ' · ' + n.attempts + (n.attempts === 1 ? ' attempt' : ' attempts'))); b.appendChild(l);
        b.addEventListener('click', function () { $('q').value = n.name; fetchFor(n.name); }); li.appendChild(b); list.appendChild(li);
      });
    }
    if (!lastHits.length && listFrom === 'search') doors(list);
    $('foot').textContent = (narrowed || words.length) && lastHits.length ? 'Showing ' + hits.length + ' of ' + lastHits.length + '.' : '';
  }
  // an answer that lists nothing: the design's ways on (request 47); the way to add one waits for /add
  var DOORS = [['Browse the library', 'See every field, kind of failure and source DeepFind holds, and the records in each.', function () { route('library'); }],
    ['How to search', 'Name the drug, material, method or claim itself; every word that names it has to be on record.', function () { showGuide(guideIndex('search')); $('gbody').focus({ preventScroll: true }); }],
    ['Where to publish a failed attempt', 'Journals and other places, by field, that take this work.', function () { openPage('/where-to-publish'); }]];
  function doors(list) {
    DOORS.forEach(function (d) {
      var li = el('li', 'door'), b = el('button'), l = el('span'); b.type = 'button'; l.appendChild(el('span', 'c', d[0])); l.appendChild(el('span', 'o', d[1])); b.appendChild(l); b.addEventListener('click', d[2]); li.appendChild(b); list.appendChild(li);
    });
  }
  function footNote() { return ''; }
  var lastData = null, asking = 0, RECQ = ['record', 'counts', 'known', 'cite', 'licence'];

  $('within').addEventListener('input', function () { within = this.value; drawRows(); });
  $('within').addEventListener('keydown', function (e) { if (e.key === 'Escape' && within) { e.stopPropagation(); within = this.value = ''; drawRows(); } });

  var TIERN = {};
  var TIERLINE = {};

  var COUNTS = {};
  function countsText() { return ''; }

  var SCOPE = {};
  function scopeJudge() { return ''; }
  function sid(src) { var a = A(src.url, src.record_id); a.className = 'sid'; a.title = src.record_id; return a; }
  function codeText() { return ''; }
  function whose() { return ''; }
  var ORIGIN = {};
  var BY = { humans: 'People', ai_agent: 'An AI agent', mixed: 'People and AI agents', unknown: 'Not stated' };
  var DKIND = { person: 'person', agent: 'AI agent', organisation: 'organisation' };
  function depositorText() { return ''; }
  function modelText() { return ''; }
  function byText() { return ''; }

  function claimWhat() { return ''; }
  var DEGREE = {};
  var ACTION = {};
  var RISK = {};
  function givenBy() { return ''; }
  function day(d) { var m = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'], p = d.split('-'); return +p[2] + ' ' + m[+p[1] - 1] + ' ' + p[0]; }
  function jsonOf(r) { return r.j; }
  function N(tag, cls, kids, k) { var e = document.createElement(tag); if (cls) e.className = cls; (kids == null ? [] : [].concat(kids)).forEach(function (c) { if (c != null) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); }); if (k) e.dataset.k = k; return e; }
  function A(href, text) { var a = N('a', '', text || href); a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a; }
  function row(label, kids, k) { return N('div', '', [N('dt', '', label), N('dd', '', kids)], k); }
  function sect(title, rows) { return [N('h2', '', title), N('dl', 'rows', rows)]; }
  function renderRecord() { return ''; }

  function softBreaks(root) {
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, { acceptNode: function (t) { return t.parentNode.closest('pre, code') ? NodeFilter.FILTER_REJECT : /[\w.-]{4,}[\/_][\w./-]{4,}/.test(t.nodeValue) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP; } }), list = [];
    while (w.nextNode()) list.push(w.currentNode);
    list.forEach(function (t) {
      var f = document.createDocumentFragment();
      t.nodeValue.split(/([\/_])(?=\w)/).forEach(function (part, i) { if (i % 2) { f.appendChild(document.createTextNode(part)); f.appendChild(document.createElement('wbr')); } else if (part) f.appendChild(document.createTextNode(part)); });
      t.parentNode.replaceChild(f, t);
    });
  }
  function openRecord(r, from, turning) { recStatic(r, from, turning); }
  function step(d) { if (!here || here.flow || (here.static && !here.rec)) return; var i = shown.indexOf(here.static ? here.rec : here) + d; if (i < 0 || i >= shown.length) return; openRecord(shown[i], shownBtn[i], true); }
  $('rprev').addEventListener('click', function () { step(-1); $('rprev').disabled ? $('rnext').focus() : $('rprev').focus(); });
  $('rnext').addEventListener('click', function () { step(1); $('rnext').disabled ? $('rprev').focus() : $('rnext').focus(); });
  function leave(how) {
    if (!here) return; var fl = here.flow; here = null; cancelAnimationFrame(mraf);
    if (fl === 'add') { var cf = $('app-add'); try { if (cf) cf.contentWindow.location.reload(); } catch (e) {} } mraf = 0; panel(false, true); $('water').classList.remove('calm');

    var pg = $('page'); if (still) { pg.hidden = true; flowOff(); } else { pg.classList.add('out'); setTimeout(function () { if (here) return; pg.hidden = true; pg.classList.remove('out'); if (!here || !here.flow) flowOff(); }, 190); }
    try { if (fl && /^#\/(add|claim|cosign)\//.test(location.hash)) history.replaceState({ app: fl }, '', '#/' + fl); } catch (e) {}
    try { if (!fl && (location.hash.indexOf('#/r/') === 0 || location.pathname !== '/')) history.replaceState(null, '', '/'); } catch (e) {}   // any page closed: the address is the front door's again (L-10dec-8)
    var back = how === 'back' && state === 'hold', done = false, t0 = performance.now(), wait = still ? 0 : 200;
    function reveal() {
      if (done) return; var left = wait - (performance.now() - t0); if (left > 4) { setTimeout(reveal, left); return; }
      done = true; document.body.classList.remove('reading');
      if (back && lastRow && document.contains(lastRow)) { lastRow.scrollIntoView({ block: 'nearest' }); lastRow.focus({ preventScroll: true }); }
      if (how === 'search') $('q').focus();
    }
    if (back) { frameView(false); told(lastQ, lastHits); play(phone() ? 'float' : 'hold', { loop: true, onframe: reveal }); }
    else { place(null); set('float', false); frameView(false); $('q').value = ''; say('Ask whether something has been tried.'); play('float', { loop: true, onframe: reveal }); delete PIN['push:0']; delete PIN['push:1']; PIN['pull:0'] = PIN['pull:1'] = 1; ready('pull'); }
    setTimeout(function () { wait = 0; reveal(); }, 900);
  }

  var ptok = 0;
  function panel(on, now) {
    var p = $('panel'), mi = $('mini'), tok = ++ptok, was = !p.hidden && !p.classList.contains('out');
    if (calm && !now && on !== was && viewSwap(function () { panel(on, true); })) return;
    mi.setAttribute('aria-expanded', on ? 'true' : 'false'); mi.querySelector('span').textContent = on ? 'Close' : 'Need help? Ask Kelp.'; mi.setAttribute('aria-label', on ? 'Kelp. Close the chat' : 'Kelp. Open the chat about this record');
    if (on && !calm && p.hidden && p.closest('#page')) {
      p.style.transform = matchMedia('(max-width: 999px)').matches ? 'translateY(calc(100% + 80px))' : 'translateX(calc(-100% - 24px))';
      var unpin = function () { p.removeEventListener('animationstart', unpin); p.style.transform = ''; }; p.addEventListener('animationstart', unpin); setTimeout(unpin, 700);
    }
    if (on) { p.classList.remove('out'); p.hidden = false; $('page').classList.add('chat'); mi.classList.remove('gone'); if (here) refitMini(); $('pa').focus({ preventScroll: true }); var lg = $('plog'); lg.scrollTop = lg.scrollHeight; return; }
    if (!was || now || still) { p.hidden = true; p.classList.remove('out'); $('page').classList.remove('chat'); mi.classList.remove('gone'); if (here) refitMini(); return; }
    p.classList.add('out'); mi.classList.add('gone'); $('page').classList.remove('chat'); if (here) refitMini();
    setTimeout(function () { if (tok !== ptok) return; p.hidden = true; p.classList.remove('out'); mi.classList.remove('gone'); }, 420);
  }

  function pmsg(cls, t) { var log = $('plog'), m = el('div', 'm ' + cls, t); log.appendChild(m); toAsked(log, m); return m; }
  function psay(t) { pmsg('k', t); }
  function greet() { var gc = chatCtx(); if (gc) fgreet(gc); }
  function draftCite() { return ''; }
  function draftLicence() { return ''; }

  var ADVICE_Q = /\b(safe|safely|safety|unsafe|danger\w*|harm\w*|risk\w*|side effects?)\b|\bshould (i|we|you|my|they|he|she)\b|\bcan (i|we) (take|use|give|try)\b|\bmy (patient|patients|child|kid|son|daughter|baby|mother|father|mum|mom|dad|wife|husband|partner|doctor|client)\b|\b(dose|dosage|dosing|prescri\w*)\b/i;
  function harmLine() { return ''; }
  function adviceAnswer() { return ''; }
  function fin(s) { s = String(s).replace(/\s+$/, ''); return /[.!?…"”)]$/.test(s) && !/\)$/.test(s) ? s : s + '.'; }
  function pask(q) { fask(q); }
  function drawPanel() { var dc = chatCtx(), ph = dc ? (dc.kind === 'home' ? 'Ask Kelp about DeepFind' : here && here.scope === 'record' ? 'Ask Kelp about this record' : 'Ask Kelp about this page') : 'Ask Kelp about this record';
    $('phead').querySelector('.who span').textContent = dc ? dc.sub : 'Answers only from this record'; $('pa').placeholder = ph; $('pa').setAttribute('aria-label', ph); if (dc) { fchips(dc); return; } var c = $('pchips'); c.textContent = ''; CHIPS_REC.forEach(function (i) { var b = el('button', '', ASK[i][0]); b.type = 'button'; b.addEventListener('click', function () { pask(ASK[i][0]); }); c.appendChild(b); }); }
  $('mini').addEventListener('click', function () { panel($('panel').hidden); });
  $('pclose').addEventListener('click', function () { if (KC.ctx) { fchat(false); $('kelpq').focus({ preventScroll: true }); return; } panel(false); $('mini').focus(); });
  $('phome').addEventListener('click', function () { leave('home'); });
  $('pback').addEventListener('click', function () { if (here && fromStatic && goBackStatic()) return; leave('back'); });
  $('psearch').addEventListener('submit', function (e) { e.preventDefault(); var q = $('pq').value.trim(); if (!q) return; var iv = idAnswer(q); if (iv && iv.open) { $('pq').value = ''; idGo(q, iv); return; } leave('back'); $('q').value = q; fetchFor(q); });
  $('pask').addEventListener('submit', function (e) {
    e.preventDefault(); var q = $('pa').value.trim(); if (!q) return; $('pa').value = ''; pask(q);
  });
  $('pnew').addEventListener('click', function () { if (here || KC.ctx) greet(); $('pa').focus({ preventScroll: true }); });
  window.addEventListener('popstate', function () { if (KC.ctx) { fchat(false); return; }
    if (!here && answerBefore && state === 'hold' && guideAt >= 100) { backToAnswer(); return; } if (here && fromStatic) { goBackStatic(); return; } if (here) leave('back'); else if (location.pathname !== '/') reopen(location.pathname); else if (appOn && state === 'hold' && !/^#\/(add|claim|cosign)$/.test(location.hash)) putAway(); });
  // the browser's Back or Forward to a page's address with nothing open: the front door opens that page, as a link would
  // (A121-3); while Kelp is busy, the address goes back to the front door's own
  function reopen(pth) {
    if (busy) { try { history.replaceState(null, '', '/'); } catch (e) {} return; }
    var sf = staticFor(pth), m = pth.match(/DF\d{12}/);
    if (/^\/(r|library)\/?$/.test(pth)) { try { history.replaceState(null, '', '/'); } catch (e) {} route('library'); return; }
    if (sf) { openStatic(sf[0], sf[1], sf[2], null, 'back', /\/v\d+$/.test(pth) || !m ? null : { id: m[0] }); return; }
    openStatic(pth, 'page', [], null, 'back');
  }
  document.addEventListener('keydown', function (e) { if ($('dmenu') && $('dmenu').matches(':popover-open')) return;
    if (here && (e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !/^(INPUT|TEXTAREA)$/.test(e.target.tagName) && !e.metaKey && !e.ctrlKey && !e.altKey) { step(e.key === 'ArrowLeft' ? -1 : 1); return; }
    if (e.key === 'Escape' && KC.ctx) { fchat(false); return; }
    if (e.key !== 'Escape' || !here) return; if (!$('panel').hidden) { panel(false); $('mini').focus(); } else leave('back'); });

  var TIERSAYS = {};
  var ASK = [];
  var CHIPS_REC = [0, 4, 5, 6, 9, 8];
  var BYID = {};
  function answer(q) {
    var t = q.toLowerCase(), hit = null;
    for (var i = 0; i < ASK.length; i++) if (ASK[i][0].toLowerCase() === t) hit = ASK[i];
    for (i = 0; !hit && i < ASK.length; i++) if (ASK[i][1].test(t)) hit = ASK[i];
    document.querySelectorAll('#rec .lit').forEach(function (e) { e.classList.remove('lit'); });
    if (!hit) return false;
    var on = BYID[$('rec').dataset.recordId] || here;
    psay(hit[3](on));
    if (hit[2]) { var cells = document.querySelectorAll('#rec [data-k="' + hit[2] + '"]'); cells.forEach(function (e) { e.classList.add('lit'); }); if (cells[0]) cells[0].scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' }); }
    return true;
  }

  var KELP = [58, 72, 488, 545], BAR0 = 880, SW = 520, LX = 0;

  function phone() { return window.innerWidth < 700 || window.innerHeight < 520; }
  function dock() {
    var sh = $('sheet'), ph = phone();
    if (ph && sh.parentNode !== document.body) { document.body.appendChild(sh); sh.classList.add('psheet'); sh.style.width = ''; }
    else if (!ph && sh.parentNode === document.body) { sh.classList.remove('psheet'); tool.appendChild(sh); }
    document.documentElement.classList.toggle('pup', ph && state === 'hold');
    $('q').placeholder = ph ? 'Has this been tried?' : 'Has this been tried? A treatment or a condition'; $('pq').placeholder = ph ? 'Search again' : 'Has this been tried? A treatment or a condition';
    return ph;
  }
  function sizeSheet() {
    if (dock()) { $('sheet').classList.add('narrow'); return; }
    var w = view.clientWidth - LX, h = view.clientHeight, s = holdScale(), sh = $('sheet');
    SW = Math.round(Math.max(520, Math.min(1500, (w - 20) / s - 402 - 8))); sh.style.width = SW + 'px';
    HB = Math.max(HOLD_MIN, Math.min(SHEET_MAX, (h - 20) / s)); sh.style.height = Math.round(HB - 26) + 'px';
    sh.style.setProperty('--sz', Math.max(1, EMIN / s).toFixed(3)); $('sheet').classList.toggle('narrow', SW < 640);
  }
  function box() { sizeSheet(); return view.clientWidth < 700 ? [400, 66, 460 + SW + 6, 66 + HB] : [58, 66, 460 + SW + 6, 66 + HB]; }
  function centred() {
    var w = view.clientWidth - LX, h = view.clientHeight;
    var s = Math.min(h / (KELP[3] - KELP[1] + 76), w / (KELP[2] - KELP[0] + 40));
    return { s: s, x: LX + w / 2 - 273 * s, y: h / 2 - 308 * s };
  }

  var FLOATY = [78, 526], FLOATX = [58, 484], HOLD_MIN = 464, SHEET_MAX = 566, EMIN = 1, HB = 566;
  function heroH() { var v = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--heroh')); return v > 0 ? v : 172; }

  function floatScale(hv, w) { return Math.min(hv / (FLOATY[1] - FLOATY[0] + 24), w / (FLOATX[1] - FLOATX[0] + 40)); }

  function holdScale() {
    var w = view.clientWidth - LX, h = view.clientHeight;
    var hold = document.documentElement.classList.contains('hero') ? 0 : window.innerHeight - view.getBoundingClientRect().bottom;
    var hv = document.documentElement.classList.contains('hero') ? h : h + hold - heroH();
    var sOld = Math.min(centred().s, (h - 20) / SHEET_MAX, (w - 20) / 928);
    return Math.max(sOld, Math.min(floatScale(hv, view.clientWidth - LX), (h - 20) / HOLD_MIN, (w - 20) / 928));
  }
  function rest() {
    var c = centred(); if (phone()) return c;
    var w = view.clientWidth - LX, h = view.clientHeight;
    var s = Math.max(c.s, floatScale(h, w));
    return { s: s, x: LX + w / 2 - (FLOATX[0] + FLOATX[1]) / 2 * s, y: h / 2 - (FLOATY[0] + FLOATY[1]) / 2 * s };
  }

  function mix(p, q, k) { k = Math.max(0, Math.min(1, k)); k = k * k * (3 - 2 * k); return { s: p.s + (q.s - p.s) * k, x: p.x + (q.x - p.x) * k, y: p.y + (q.y - p.y) * k }; }
  function curtain(on) { stage.style.clipPath = on ? 'inset(-200px ' + (950 - BAR0 + 8) + 'px -200px -2000px)' : ''; }

  function edge() { sizeSheet(); var h = view.clientHeight, s = holdScale(); return { s: s, x: Math.max(view.clientWidth / 2 - 273 * s, view.clientWidth - (BAR0 - 8) * s), y: (h - (66 + 66 + HB) * s) / 2 }; }
  function fit(box) {
    var w = view.clientWidth - LX, h = view.clientHeight, m = 10;
    var s = Math.min(holdScale(), (w - 2 * m) / (box[2] - box[0]), (h - 2 * m) / (box[3] - box[1]));
    return { s: s, x: LX + (w - (box[0] + box[2]) * s) / 2, y: (h - (box[1] + box[3]) * s) / 2 };
  }
  function want() { sizeSheet(); return state === 'hold' && !phone() ? fit(box()) : rest(); }
  function setCam(c, glide) { stage.style.transition = glide ? '' : 'none'; stage.style.transform = 'translate(' + c.x + 'px,' + c.y + 'px) scale(' + c.s + ')'; }
  function frameView(glide) { setCam(want(), glide === true); }
  window.addEventListener('resize', function () { if (KC.ctx) LX = paneRoom(); frameView(); if (state === 'hold' && !busy && !here && meta) { var clip = phone() ? 'float' : 'hold'; if (cur !== clip) load(clip).then(function () { if (state === 'hold') play(clip, { loop: true }); }); } });

  var cur = null, cache = {}, raf = 0, W = 1900, H = 1200, K = 1, SUF = '-w1', EXT = '.webp';
  var gen = 0;

  function sheetUrl(name, k) { return '/s/' + name + SUF + ('0' + k).slice(-2) + EXT; }
  function pickSheets() {
    return new Promise(function (res) { var im = new Image(); im.onload = function () { res(im.width === 2); }; im.onerror = function () { res(false); }; im.src = 'data:image/avif;base64,AAAAIGZ0eXBhdmlmAAAAAGF2aWZtaWYxbWlhZk1BMUIAAADrbWV0YQAAAAAAAAAhaGRscgAAAAAAAAAAcGljdAAAAAAAAAAAAAAAAAAAAAAOcGl0bQAAAAAAAQAAAB5pbG9jAAAAAEQAAAEAAQAAAAEAAAETAAAAJgAAAChpaW5mAAAAAAABAAAAGmluZmUCAAAAAAEAAGF2MDFDb2xvcgAAAABqaXBycAAAAEtpcGNvAAAAFGlzcGUAAAAAAAAAAgAAAAIAAAAQcGl4aQAAAAADCAgIAAAADGF2MUOBAAwAAAAAE2NvbHJuY2x4AAEADQAGgAAAABdpcG1hAAAAAAAAAAEAAQQBAoMEAAAALm1kYXQSAAoIGAA2iAhoNCAyGBlHh4Yhh5555oAAAJBAyRxglBEg+gv56A=='; }).then(function (ok) {
      var iw = window.innerWidth, ih = window.innerHeight, tch = navigator.maxTouchPoints > 0, need = Math.max((iw < 700 || ih < 520 ? Math.min((ih - 224) / 549, iw / 470) : Math.min((ih - 52 - (ih <= 700 ? 140 : 172)) / 472, iw / 466)), tch ? Math.min((iw - 224) / 549, ih / 470) : 0) * (window.devicePixelRatio || 1);
      if (ok) { EXT = '.avif'; SUF = need <= 1.15 ? '-h1' : '-a1'; } else SUF = '-w1';
      if (SUF !== '-a1') { W = 950; H = 600; K = 0.5; cv.width = over.width = W; cv.height = over.height = H; }
    });
  }
  function decode(name, i) {
    var k = name + ':' + Math.floor(i / 4); if (cache[k]) return cache[k];
    var B = bins[name]; if (!B) { var t = Date.now(); if (!loading[name] && t > (again[name] || 0)) { again[name] = t + 1000; load(name).catch(function () {}); } return null; }
    var e = cache[k] = { bmp: null, W: B.W, H: B.H, K: B.K };
    createImageBitmap(B[Math.floor(i / 4)]).then(function (b) { if (cache[k] === e) e.bmp = b; else if (b.close) b.close(); }, function () { setTimeout(function () { if (cache[k] === e) delete cache[k]; }, 300); unpackFailed(); });
    return e;
  }

  var PIN = { 'float:0': 1, 'hold:0': 1, 'pull:0': 1, 'pull:1': 1 };
  function ready(name) { if ((name !== 'float' && phone()) || (calm && (name === 'pull' || name === 'push'))) return Promise.resolve(); return load(name).then(function () { decode(name, 0); if (PIN[name + ':1']) decode(name, 4); }).catch(function () {}); }
  var warmed = false; function warm() { if (warmed || !meta || phone()) return; warmed = true; ready('pull'); ready('hold'); }
  function trim(name, i, n) {
    var a = Math.floor(i / 4), sheets = Math.ceil(n / 4);
    Object.keys(cache).forEach(function (k) { var p = k.split(':'), ahead = (+p[1] - a + sheets) % sheets; if (PIN[k]) return; if (p[0] !== name || ahead > 2) { if (cache[k].bmp && cache[k].bmp.close) cache[k].bmp.close(); delete cache[k]; } });
  }
  function place(T) {
    if (!T) { tool.style.visibility = 'hidden'; return; }
    tool.style.visibility = 'visible'; tool.style.transform = 'translate(' + T[0] + 'px,' + T[1] + 'px) rotate(' + T[2] + 'deg)';
  }

  var LENS = {float:'104.36,319.01;104.33,318.72;104.28,318.4;104.62,318.22;104.66,318.07;104.89,317.47;104.88,317.06;104.88,316.76;104.86,316.28;104.9,315.75;104.84,315.42;104.88,315.24;104.81,315.22;104.82,315.01;104.79,315.2;104.83,315.2;104.86,315.45;104.84,315.75;104.87,316.04;104.91,316.48;104.67,316.76;104.7,317.06;104.36,317.23;104.34,317.26;104.36,317.25;104.35,317.25;104.08,317.26;104.09,317.06;103.84,316.7;103.84,316.42;103.85,316.21;103.65,316;103.67,315.76;103.65,315.47;103.36,315.2;103.38,315.23;103.29,315.17;103.33,315.38;103.65,315.73;103.63,316.04;103.65,316.16;103.81,316.76;103.86,317.24;103.87,317.76;103.82,318.22;104.05,318.23;104.33,318.4;104.33,318.75',pull:'112.05,322.42;112.35,320.41;110.02,317.71;108.07,317.01;120.35,314.23;150.87,302.25;182.36,301.01;234.84,305.23;289.01,298.36;328.83,298.41;374.84,308.22;403.86,312.02;412.85,315.25;422.11,318.46;422.09,318.45;422.09,318.46;420.34,317.75;410.04,314.23;391.81,309.2;362.63,306.02;325.31,304.19;285.85,304.05;247.01,305;211.32,306.73;181.06,308.74;155.33,310.42;135.03,312.22;122.36,315;114.34,317.39;111.8,318.22;111.83,318.25;111.86,318.23;112.02,318.4;111.82,318.4;111.61,318.42;111.37,318.41;110.65,318.42;110.08,319.04;109.87,319.46;109.06,320.02;108.83,320.39;109.03,321.22;109.33,321.37;109.86,322.04;110.02,322.24;110.66,322.22;111.09,322.43;111.63,322.45',hold:'112.03,322.42;112.63,322.22;113,321.99;113.65,321.74;114.05,321.19;114.67,320.69;114.83,320.21;115.35,319.74;115.63,319.02;115.85,318.22;115.82,317.39;116.06,316.71;116.02,316.03;116.03,315.26;115.83,314.4;115.84,313.74;115.62,313.03;115.37,312.43;114.83,311.68;114.34,311.37;114.06,311.03;113.66,310.75;113.02,310.47;112.68,310.47;112.34,310.44;111.83,310.48;110.99,310.71;110.64,311;110.04,311.44;109.72,312.26;109.35,312.44;109.03,313.32;108.62,314;108.34,314.72;108.02,315.4;108.06,316.23;108.13,317.05;108.06,317.79;108.08,318.45;108.37,319.27;108.66,320.02;108.85,320.43;109.33,321.01;109.67,321.43;110.08,321.71;110.67,322.26;111.04,322.18;111.64,322.46',push:'112.03,322.4;112.37,321.19;112.34,319.42;110.35,316.4;106.33,311.7;100.84,305.39;95.83,299.23;91.82,294.24;89.8,292.35;88.32,295.73;84.04,303.41;79.84,311.04;78.05,314.43;78.39,314.41;79.28,314.39;80.83,314.75;82.39,315.03;83.65,315.05;84.33,315.19;84.84,315.23;85.02,315.23;85.83,315.22;87.01,315.4;88.67,315.71;90.66,316.02;92.65,316.22;94.85,316.41;97.33,316.75;99.64,317.03;101.99,317.22;104.32,317.38;106.35,317.72;108.03,317.99;109.83,318.2;111.04,318.21;111.65,318.42;111.34,318.43;110.36,318.7;109.35,319.02;108.34,319.24;107.35,319.42;106.69,319.77;106.08,319.45;105.69,319.44;105,319.21;104.88,319.03;104.3,318.72;104.33,318.69'};
  Object.keys(LENS).forEach(function (k) { LENS[k] = LENS[k].split(';').map(function (p) { return p.split(',').map(Number); }); });
  function lensAt(name, i) { var q = $('lensq'), p = LENS[name] && LENS[name][i]; if (!p) { q.style.visibility = 'hidden'; return; } q.style.transform = 'translate(' + p[0] + 'px,' + p[1] + 'px)'; q.style.visibility = 'visible'; if (!q.classList.contains('hi')) q.classList.add('hi'); }
  function show(name, i) {
    var c = cache[name + ':' + Math.floor(i / 4)]; if (!c || !c.bmp) return false;
    var j = i % 4, sx = (j % 2) * c.W, sy = Math.floor(j / 2) * c.H;
    if (cv.width !== c.W) { cv.width = over.width = c.W; cv.height = over.height = c.H; }
    ctx.clearRect(0, 0, cv.width, cv.height); ctx.drawImage(c.bmp, sx, sy, c.W, c.H, 0, 0, c.W, c.H); place(meta[name].T[i]); lensAt(name, i); if (here) drawMini(c.bmp, sx, sy, c.K); return true;
  }
  function play(name, opt) {
    opt = opt || {}; cancelAnimationFrame(raf);
    if (opt.fade) { octx.clearRect(0, 0, over.width, over.height); octx.drawImage(cv, 0, 0); over.style.transition = 'none'; over.style.opacity = 1; requestAnimationFrame(function () { over.style.transition = 'opacity 0.2s'; over.style.opacity = 0; }); }
    var n = meta[name].n, shown = -1, t0 = 0, first = still && !opt.loop ? n - 1 : 0;
    var prev = 0, last = 0, wn = 0;
    cur = name; for (var j = 0; j < 8; j++) decode(name, (first + j) % n);
    return new Promise(function (done) {
      function tick(now) {
        if (cur !== name) return;
        if (still) { if (show(name, first)) { if (opt.onframe) opt.onframe(first, n); if (!opt.loop) return done(); return; } decode(name, first); raf = requestAnimationFrame(tick); return; }
        if (!t0) t0 = now; var dt = prev ? now - prev : 0; prev = now;
        var want = Math.floor((now - t0) * FPS / 1000); if (opt.loop) want %= n; else want = Math.min(want, n - 1);
        if (want !== shown) {
          var next = shown < 0 ? 0 : opt.loop ? (shown + 1) % n : shown + 1;
          if (show(name, next)) { shown = next; if (last && now - last > 170 && dt < 1500 && now > 5000) stalled(); last = now; wn = 0; if (opt.onframe) opt.onframe(shown, n); for (var j = 1; j < 9; j++) { var f = shown + j; if (opt.loop) f %= n; if (f < n) decode(name, f); } trim(name, shown, n); }
          else { t0 += dt; decode(name, next); }
        }
        if (!wn && last && now - last > 250 && dt < 1500 && now > 5000) { wn = 1; stalled(); }
        if (!opt.loop && shown === n - 1) return done();
        raf = requestAnimationFrame(tick);
      }
      raf = requestAnimationFrame(tick);
    });
  }
  var loading = {};
  function load(name) {
    if (loading[name]) return loading[name];
    var set = { W: W, H: H, K: K }, all = []; for (var i = 0; i < Math.ceil(meta[name].n / 4); i++) all.push(fetch(sheetUrl(name, i)).then(function (r) { if (!r.ok) throw new Error(r.status); return r.blob(); }));
    var g = gen, p = loading[name] = Promise.all(all).then(function (b) {
      if (g !== gen) return load(name);
      b.W = set.W; b.H = set.H; b.K = set.K; bins[name] = b; refresh(name);
    }, function (e) { if (loading[name] === p) delete loading[name]; throw e; });
    return p;
  }
  function refresh(name) {
    Object.keys(cache).forEach(function (k) { if (k.split(':')[0] === name && cache[k].K !== bins[name].K) { if (cache[k].bmp && cache[k].bmp.close) cache[k].bmp.close(); delete cache[k]; } });
    Object.keys(PIN).forEach(function (k) { var q = k.split(':'); if (q[0] === name) decode(name, +q[1] * 4); });
  }

  var waits = 0, fails = 0, again = {};
  function stalled() { if (++waits >= 3) lighter(); }
  function unpackFailed() { if (++fails >= 2) lighter(); }
  function lighter() {
    if (SUF !== '-a1') return;
    SUF = '-h1'; W = 950; H = 600; K = 0.5; gen++;
    var had = Object.keys(loading); loading = {}; had.forEach(function (n) { load(n).catch(function () {}); });
  }

  function say(t, need) { says.textContent = need ? t : ''; }
  var TOPICS = [], CHIPS = [], DRAFTS = {}, LIVE = false;
  function holds() { return ''; }
  function drawChips() {
    var c = $('chips'); c.textContent = '';
    function add(text, fn, off) { var b = el('button', '', text); b.type = 'button'; b.disabled = busy || !!off; b.addEventListener('click', fn); c.appendChild(b); }
    (CHIPS.length ? CHIPS : TOPICS).forEach(function (t) { add(t, function () { $('q').value = t; fetchFor(t); }); });
    add('Put it away', putAway, state !== 'hold');
  }
  function chips() { drawChips(); $('ask').querySelector('button.go').disabled = busy; }

  function mic(btn, input, form, tell, what) {
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition, rec = null;
    btn.addEventListener('click', function () {
      if (rec) { rec.stop(); return; }
      if (!SR) { tell('This browser cannot listen. Type your ' + what + ' instead.'); input.focus(); return; }
      try {
        rec = new SR(); rec.lang = navigator.language || 'en-US'; rec.interimResults = true; rec.maxAlternatives = 1;
        rec.onresult = function (e) { var t = '', fin = false; for (var i = 0; i < e.results.length; i++) { t += e.results[i][0].transcript; fin = fin || e.results[i].isFinal; } input.value = t.trim(); if (fin && input.value) { rec.stop(); if (form.requestSubmit) form.requestSubmit(); else form.dispatchEvent(new Event('submit', { cancelable: true })); } };
        rec.onerror = function (e) { tell(e.error === 'not-allowed' || e.error === 'service-not-allowed' ? 'I am not allowed to use the microphone here. Type your ' + what + ' instead.' : e.error === 'no-speech' ? 'I did not hear anything. Try again, or type it.' : 'I could not listen just now. Type your ' + what + ' instead.'); };
        rec.onend = function () { rec = null; btn.classList.remove('on'); btn.setAttribute('aria-pressed', 'false'); };
        rec.start(); btn.classList.add('on'); btn.setAttribute('aria-pressed', 'true'); tell('Listening.');
      } catch (err) { rec = null; btn.classList.remove('on'); tell('I could not listen just now. Type your ' + what + ' instead.'); }
    });
  }
  mic($('micq'), $('q'), $('ask'), function (t) { say(t, t !== 'Listening.'); }, 'search'); (function () { var hold = 0, i = $('pa'), h0 = i.placeholder; mic($('mica'), i, $('pask'), function (t) { clearTimeout(hold); i.placeholder = t; if (t !== 'Listening.') hold = setTimeout(function () { i.placeholder = h0; }, 4000); }, 'question'); })();
  var holdHint = 0, hint0 = $('pq').placeholder;
  mic($('micp'), $('pq'), $('psearch'), function (t) { var i = $('pq'); clearTimeout(holdHint); i.placeholder = t; if (t !== 'Listening.') holdHint = setTimeout(function () { i.placeholder = hint0; }, 4000); }, 'search');
  function set(s, b) { state = s; busy = !!b; document.documentElement.classList.toggle('busy', busy); chips(); document.documentElement.classList.toggle('hero', s === 'float'); dock(); fitHelp(); }
  function told() {}
  function fetchFor(q) {
    if (busy) return; if (KC.ctx && state !== 'hold') fchat(false, true);
    var tok = ++asking; say('Diving for "' + q + '".', true);
    function show(fill) {
      if (state === 'hold') { fill(); drawChips(); say(''); return; }
      pullSheet(function () { fill(); say(''); }, function () {});
    }
    fetch('/search.json?q=' + encodeURIComponent(q)).then(function (res) {
      var u = new URL(res.url, location.href);
      // /search.json sends an ID to the lookup asking for data (A118-2); the front door shows the record's page and the
      // lookup's page unless the question itself asked for data or text
      var asked = /\.(json|txt)\s*$/i.test(q);
      if (res.redirected && /^\/r\//.test(u.pathname)) return { record: asked ? u.pathname : u.pathname.replace(/\.(json|txt)$/, '') };
      if (res.status >= 500) throw new Error(res.status);
      if (res.redirected && u.pathname === '/lookup') {
        if (!/text\/html/.test(res.headers.get('content-type') || '')) {
          if (asked) return { away: u.pathname + u.search };
          return fetch('/lookup?id=' + encodeURIComponent(q)).then(function (r2) { return r2.text(); }).then(function (t) { return { lookup: t }; });
        }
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
        fromId = state === 'hold' && !!lastQ;
        openStatic(a.record, 'record', RECQ, null, here ? 'link' : 'open', m && !m[2] ? { id: m[1] } : null); return;
      }
      if (a.lookup) {
        var doc = new DOMParser().parseFromString(a.lookup, 'text/html'), ans = doc.querySelector('main .answer'), h = ans && ans.querySelector('b');
        if (!ans) throw new Error('no answer');
        var ps = ans ? Array.prototype.map.call(ans.querySelectorAll('p'), function (p) { return p.textContent.replace(/\s+/g, ' ').trim(); }).filter(Boolean) : [];
        show(function () { fillId(q, h ? h.textContent.replace(/\s+/g, ' ').trim() : '', ps.join(' ')); }); return;
      }
      show(function () { fillSheet(q, a.data); });
    }).catch(function () { if (tok === asking) say('The search did not answer. Try again in a moment.', true); });
  }

  function pullSheet(fill, after) {
    if (calm) { calmTo(phone() ? 'float' : 'hold', function () { fill(); set('hold', false); frameView(false); after(); }).then(function () { if (!phone()) { delete PIN['pull:0']; delete PIN['pull:1']; PIN['push:0'] = PIN['push:1'] = 1; ready('push'); } }); return; }
    if (phone()) { fill(); set('hold', false); frameView(true); after(); return; }
    var c = rest();
    set('pull', true); fill();
    load('pull').then(function () { return load('hold'); }).then(function () {
      var a = edge(), b = fit(box());

      return play('pull', { fade: true, onframe: function (f) { curtain(f < 12); setCam(f < 16 ? mix(c, a, f / 10) : mix(a, b, (f - 20) / 10), false); } });
    }).then(function () { curtain(false); set('hold', false); frameView(false); after(); play('hold', { loop: true }); delete PIN['pull:0']; delete PIN['pull:1']; PIN['push:0'] = PIN['push:1'] = 1; ready('push'); }, function () { curtain(false); set('hold', false); frameView(false); after(); play('hold', { loop: true }); });
  }

  var GUIDE = ["@@GUIDE@@"];
  var GUIDE_IDS = ["@@GUIDEIDS@@"];
  var guideAt = -1;
  function guideOff() { if (guideAt < 0) return; guideAt = -1; $('sheet').classList.remove('guide'); $('guide').hidden = true; $('sh').textContent = 'Has this been tried?'; $('sheet').setAttribute('aria-label', 'Search results'); }
  function showGuide(i) {
    appOff(); guideAt = i; var sh = $('sheet'); sh.classList.add('guide'); sh.setAttribute('aria-label', 'Guide to DeepFind'); $('guide').hidden = false; $('sh').textContent = 'Guide'; $('sq').textContent = 'How DeepFind works';
    var nav = $('gnav'), body = $('gbody'); nav.textContent = ''; body.textContent = ''; body.scrollTop = 0;
    GUIDE.forEach(function (g, k) { var b = el('button', '', g[0]); b.type = 'button'; if (k === i) b.setAttribute('aria-current', 'true'); b.addEventListener('click', function () { showGuide(k); $('gbody').focus({ preventScroll: true }); }); nav.appendChild(b); });
    body.appendChild(el('p', 'gstep', 'Part ' + (i + 1) + ' of ' + GUIDE.length)); body.appendChild(el('h2', '', GUIDE[i][0]));
    GUIDE[i][1].forEach(function (blk) {
      if (blk[0] === 'p') body.appendChild(el('p', '', blk[1].replace('{topics}', listTopics())));
      else if (blk[0] === 'h') body.appendChild(el('h3', '', blk[1]));
      else if (blk[0] === 'film') { var fd = el('div'); fd.innerHTML = blk[1]; body.appendChild(fd); }
      else if (blk[0] === 'link') { var lp = el('p', 'gsrc'), la = el('a', '', blk[1]); la.href = blk[2]; la.addEventListener('click', function (e) { e.preventDefault(); route('page:' + blk[2]); }); lp.appendChild(la); body.appendChild(lp); }
      else if (blk[0] === 'dl') { var dl = el('dl'); blk[1].forEach(function (r) { var d = el('div'); d.appendChild(el('dt', '', r[0])); d.appendChild(el('dd', '', r[1])); dl.appendChild(d); }); body.appendChild(dl); }
      else if (blk[0] === 'stats') { var sg = el('div', 'gstats'); blk[1].forEach(function (r) { var d = el('div'); d.appendChild(el('b', '', r[0])); d.appendChild(el('span', '', r[1])); sg.appendChild(d); }); body.appendChild(sg); }
      else if (blk[0] === 'src') { var sp = el('p', 'gsrc'), sa = el('a', '', blk[1]); sa.href = blk[2]; sa.target = '_blank'; sa.rel = 'noopener noreferrer'; sp.appendChild(sa); sp.appendChild(document.createTextNode(' (' + blk[3] + ')')); body.appendChild(sp); }
      else if (blk[0] === 'tiers') { var ol = el('ol', 'gtiers'); blk[1].forEach(function (r, n) { var li = el('li'), st = el('span', 'gstars'); st.setAttribute('aria-hidden', 'true'); for (var q = 0; q < 5; q++) st.appendChild(el('i', q <= n ? 'on' : '')); li.appendChild(st); var t = el('span'); t.appendChild(el('b', '', (n + 1) + ' of 5: ' + r[0])); t.appendChild(el('span', '', r[1])); li.appendChild(t); ol.appendChild(li); }); body.appendChild(ol); }
    });
    var foot = el('div', 'gfoot');
    if (i > 0) { var pb = el('button', '', 'Back: ' + GUIDE[i - 1][0]); pb.type = 'button'; pb.addEventListener('click', function () { showGuide(i - 1); }); foot.appendChild(pb); }
    if (i < GUIDE.length - 1) { var nb = el('button', 'next', 'Next: ' + GUIDE[i + 1][0]); nb.type = 'button'; nb.addEventListener('click', function () { showGuide(i + 1); }); foot.appendChild(nb); }
    else { var db = el('button', 'next', 'Close the guide'); db.type = 'button'; db.addEventListener('click', putAway); foot.appendChild(db); }
    body.appendChild(foot);
  }

  // the library on Kelp's sheet, as the design's browse: every field, kind of failure, confidence tier and source as a
  // tile with how many records it holds, and one tile for every record (Web, 30 Nov 2026; 10 Dec 2026)
  var BROWSE = [
    ['Fields', 'Every field in DeepFind, with how many records it holds. Press one to list its records.', function (r) { return r.field || ''; }, null, 'No field given'],
    ['Kinds of failure', 'Every kind of failure the record format has. Press one to list its records.', function (r) { return r.failure_type; }, Object.keys(KIND), null, KIND],
    ['Confidence', 'Who stands behind a record, from 1 to 5. Press a tier to list its records.', function (r) { return r.confidence_tier; }, Object.keys(TIER).sort(function (a, b) { return RANK[b] - RANK[a]; }), null, TIER],
    ['Sources', 'Where the records came from. Press a source to list its records.', function (r) { return r.source.name; }, null, null],
    ['Withdrawn', 'Records that should not have been records: duplicates, claims that misstated what was tested, and records of sources that were themselves withdrawn. Each keeps its page and says why, so a citation to it still leads somewhere. None is counted in an answer or in the library\'s other parts.', null, null, null]
  ];
  function recs(n) { return n.toLocaleString('en') + (n === 1 ? ' record' : ' records'); }
  function browseList(label, hits) {                      // a tile's records, on the sheet, with a way back to the tiles
    hits.forEach(function (r) { r.score = 0; });
    appOff(); guideOff(); lastQ = label; lastData = null; listFrom = 'browse';
    var sh = $('sheet'); sh.classList.remove('swap'); void sh.offsetWidth; sh.classList.add('swap');
    $('sq').textContent = label; $('kinds').textContent = ''; $('list').textContent = '';
    lastHits = hits; fillWithin(hits.length, 'records'); $('ah').textContent = recs(hits.length) + '.'; $('ap').textContent = '';
    var s = $('sh'), back = el('button', 'backb', 'Back to browse'); back.type = 'button'; back.addEventListener('click', function () { showBrowse(browseAt); }); s.textContent = ''; s.appendChild(back);
    pick = {}; other = {}; noFail = false; noOther = false; open = ''; drawList();
  }
  var browseAt = 0, listFrom = 'search';
  function showBrowse(i) {
    appOff(); browseAt = i; guideAt = 100 + i; var sh = $('sheet'); sh.classList.add('guide'); sh.setAttribute('aria-label', 'Browse DeepFind'); $('guide').hidden = false; $('sh').textContent = 'Browse'; $('sq').textContent = 'The library';
    var nav = $('gnav'), body = $('gbody'); nav.textContent = ''; body.textContent = ''; body.scrollTop = 0;
    BROWSE.forEach(function (g, k) { var b = el('button', '', g[0]); b.type = 'button'; if (k === i) b.setAttribute('aria-current', 'true'); b.addEventListener('click', function () { showBrowse(k); $('gbody').focus({ preventScroll: true }); }); nav.appendChild(b); });
    var B = BROWSE[i], key = B[2], count = {}, ord, grid = el('div', 'bgrid');
    if (answerBefore) { var ab = el('button', 'backb', 'Back to the answer for \u201c' + answerBefore.q + '\u201d'); ab.type = 'button'; ab.addEventListener('click', backToAnswer); $('sh').textContent = ''; $('sh').appendChild(ab); }
    body.appendChild(el('p', 'gstep', 'Browse')); body.appendChild(el('h2', '', B[0] === 'Withdrawn' ? 'Withdrawn records' : B[0])); body.appendChild(el('p', '', B[1]));
    function tile(name, n, fn, cls, stars) {
      var b = el('button', 'bt' + (cls ? ' ' + cls : '')); b.type = 'button'; b.disabled = !n;
      if (stars) { var st = el('span', 'gstars'); st.setAttribute('aria-hidden', 'true'); for (var q = 1; q <= 5; q++) st.appendChild(el('i', q <= stars ? 'on' : '')); b.appendChild(st); }
      b.appendChild(el('b', '', name)); b.appendChild(el('span', '', n ? recs(n) : 'None yet')); if (n) b.addEventListener('click', fn); grid.appendChild(b);
    }
    if (!key) { tile('Withdrawn records', FACTS.withdrawn, function () { openPage('/withdrawn'); }, 'all'); body.appendChild(grid); return; }
    R.forEach(function (r) { var v = key(r); count[v] = (count[v] || 0) + 1; });
    ord = B[3] ? B[3].slice() : Object.keys(count).sort(function (a, b) { return (a === '') - (b === '') || count[b] - count[a] || a.localeCompare(b); });
    tile('Every record', R.length, function () { browseList('Every record', R.slice()); }, 'all');
    ord.forEach(function (v) {
      var name = v === '' ? B[4] : B[5] ? B[5][v] : v;
      tile(name, count[v] || 0, function () { browseList(B[0] === 'Fields' || B[0] === 'Sources' ? name : B[0] === 'Confidence' ? 'Confidence: ' + name : 'Kind of failure: ' + name, R.filter(function (r) { return key(r) === v; })); }, '', B[0] === 'Confidence' ? RANK[v] : 0);
    });
    body.appendChild(grid);
  }
  // the records themselves: the live /r page's own lines, with each record's facts (L-10dec-3)
  var LIB = null;
  function libRows() {
    if (LIB) return Promise.resolve(LIB);
    return fetch('/r').then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); }).then(function (t) {
      var doc = new DOMParser().parseFromString(t, 'text/html');
      var rows = Array.prototype.map.call(doc.querySelectorAll('main ol.hits > li'), function (li, i) {
        var a = li.querySelector('a.s'), m = li.querySelector('p.meta'), id = (a.getAttribute('href').match(/DF\d{12}/) || [''])[0];
        return withFacts({ n: i + 1, score: 0, id: id, summary: a.textContent.replace(/\s+/g, ' ').trim(), tested: '', conditions: [], known: !!(m && m.querySelector('.kp')) });
      });
      if (!rows.length) throw new Error('no rows');
      LIB = R = rows; return rows;
    });
  }
  function openBrowse() {
    if (busy) return;
    if (here) { whenFront(openBrowse); return; }
    if (state === 'hold' && listFrom === 'search' && lastData && guideAt < 0 && !appOn) {
      answerBefore = { q: lastQ, d: lastData }; try { history.pushState({ lib: 1 }, '', location.pathname); } catch (e) {}
    }
    if (KC.ctx) fchat(false, true);
    say('Bringing the library.', true);
    libRows().then(function (rows) {
      if (state === 'hold') { showBrowse(0); say(''); $('gbody').focus({ preventScroll: true }); return; }
      pullSheet(function () { showBrowse(0); say(''); }, function () { $('gbody').focus({ preventScroll: true }); });
    }).catch(function () { say('The library did not load. Try again in a moment.', true); });
  }
  $('plus').addEventListener('click', openBrowse);
  function backToAnswer() { var a = answerBefore; if (!a) return; guideOff(); fillSheet(a.q, a.d); $('q').value = a.q; }
  function openGuide() {
    if (busy || here) return;
    if (state === 'hold') { showGuide(0); return; }
    pullSheet(function () { showGuide(0); say(''); }, function () { $('gbody').focus({ preventScroll: true }); });
  }

  document.querySelectorAll('#dmenu [data-open], #sitenav [data-open]').forEach(function (a) {
    function go(e) {
      e.preventDefault(); var m = $('dmenu'); if (m && m.hidePopover && m.matches(':popover-open')) { try { m.hidePopover(); } catch (x) {} }
      route(a.dataset.open);
    }
    a.removeAttribute('href'); a.removeAttribute('target'); a.setAttribute('role', 'button'); a.tabIndex = 0; a.style.cursor = 'pointer';
    a.addEventListener('click', go); a.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') go(e); });
  });

  function fitHelp() {
    var h = $('hero'), b = $('help'); if (!b || !h.offsetHeight) return;
    var cs = getComputedStyle(b), c = document.createElement('canvas').getContext('2d'); c.font = cs.fontStyle + ' ' + cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
    var m = c.measureText('?'), up = m.actualBoundingBoxAscent, down = m.actualBoundingBoxDescent, l = -m.actualBoundingBoxLeft, r = m.actualBoundingBoxRight; if (!up) return;
    var em = parseFloat(cs.fontSize), d = Math.round((up + down) * 1.28), cx = (l + r) / 2, cyUp = (up - down) / 2;
    b.style.marginLeft = (em * 0.1 + d / 2 - cx).toFixed(2) + 'px'; b.style.marginRight = Math.max(0, d / 2 - (m.width - cx)).toFixed(2) + 'px';
    var br = b.getBoundingClientRect(), base = $('hbase').getBoundingClientRect();
    b.style.setProperty('--d', d + 'px'); b.style.setProperty('--cx', (cx - d / 2).toFixed(2) + 'px'); b.style.setProperty('--cy', (base.top - br.top - cyUp - d / 2).toFixed(2) + 'px');
  }
  window.addEventListener('resize', fitHelp); if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitHelp);

  function viewSwap(fn) { if (!document.startViewTransition || document.hidden) return false; try { document.startViewTransition(fn); return true; } catch (e) { return false; } }
  function unpacked(name, i) { return new Promise(function (res) { var t = 0; (function wait() { var c = decode(name, i); if ((c && c.bmp) || (t += 30) > 3000) res(); else setTimeout(wait, 30); })(); }); }
  function calmTo(clip, change) {
    busy = true; document.documentElement.classList.add('busy');
    return ready(clip).catch(function () {}).then(function () { return unpacked(clip, 0); }).then(function () {
      function apply() { change(); show(clip, 0); play(clip, { loop: true }); }
      if (viewSwap(apply)) return new Promise(function (r) { setTimeout(r, 480); });
      var v = $('view'); v.style.transition = 'opacity 0.2s ease-in'; v.style.opacity = '0';
      return new Promise(function (r) { setTimeout(function () { apply(); v.style.transition = 'opacity 0.26s ease-out'; v.style.opacity = ''; setTimeout(function () { v.style.transition = ''; r(); }, 280); }, 210); });
    });
  }
  function putAway() {
    if (busy || state !== 'hold') return;
    if (calm) { calmTo('float', function () { if (KC.ctx) fchat(false, true); appOff(); place(null); set('float', false); frameView(false); say('Ask whether something has been tried.'); }).then(function () { delete PIN['push:0']; delete PIN['push:1']; PIN['pull:0'] = PIN['pull:1'] = 1; ready('pull'); }); return; }
    if (KC.ctx) fchat(false, true); appOff();
    if (phone()) { set('float', false); frameView(true); say('Ask whether something has been tried.'); if (cur !== 'float') play('float', { loop: true, fade: true }); return; }
    set('push', true); say('Putting it away.');

    load('push').then(function () { var b = fit(box()), a = edge(); return play('push', { fade: true, onframe: function (f) {

      if (f === 24) { document.documentElement.classList.add('hero'); fitHelp(); }
      setCam(f < 24 ? mix(b, a, (f - 4) / 12) : mix(a, rest(), (f - 24) / 20), false);
    } }); }).then(function () { place(null); set('float', false); frameView(true); say('Ask whether something has been tried.'); play('float', { loop: true, fade: true }); delete PIN['push:0']; delete PIN['push:1']; PIN['pull:0'] = PIN['pull:1'] = 1; ready('pull'); }, function () { place(null); set('float', false); frameView(true); say('Ask whether something has been tried.'); play('float', { loop: true }); });
  }
  $('shx').addEventListener('click', putAway);
  // Web, 23 Dec 2026: the box answers while it is typed in, as the search within a list does. The names come from
  // /names.json, read once when a box is first used, and are matched here: what is typed is not sent until it is asked
  function osa(a, b, limit) {      // letters left out, added, changed, or two neighbours swapped (api/search.py _osa)
    if (Math.abs(a.length - b.length) > limit) return limit + 1;
    var p2 = null, p = [], c, i, j; for (j = 0; j <= b.length; j++) p.push(j);
    for (i = 1; i <= a.length; i++) {
      c = [i]; var low = i;
      for (j = 1; j <= b.length; j++) {
        var x = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) x = Math.min(x, p2[j - 2] + 1);
        c.push(x); if (x < low) low = x;
      }
      if (low > limit) return limit + 1; p2 = p; p = c;
    }
    return p[b.length];
  }
  function plainWords(t) { return t.normalize('NFKD').replace(/[\u0300-\u036f'\u2019]/g, '').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean); }
  // the words of some texts, each with how often it is there
  function wordsOf(texts) { var m = Object.create(null); texts.forEach(function (t) { plainWords(t).forEach(function (w) { if (w.length > 3) m[w] = (m[w] || 0) + 1; }); }); return m; }
  // the word nearest to the one typed, or whose start is, with the first letter the same; '' when none is near
  function closest(w, vocab) {
    var limit = w.length < 7 ? 1 : 2, best = '', bd = limit + 0.9, bn = 0;
    if (w.length < 4 || REAL.some(function (x) { return x.indexOf(w) === 0; })) return '';
    for (var v in vocab) {
      if (v[0] !== w[0]) continue;
      var d = osa(w, v, limit);
      if (w.length > 4 && v.length > w.length) { var h = osa(w, v.slice(0, w.length), limit); if (h <= limit) d = Math.min(d, h + 0.5); }
      if (d < bd || (d === bd && best && vocab[v] > bn)) { bd = d; best = v; bn = vocab[v]; }
    }
    return best;
  }
  $('within').addEventListener('focus', function () { loadNames(); });
  var REAL = [];      // real words close in spelling to a name (names.json): hypotension is not hypertension misspelled
  var NAMELIST = null, KW = { tested: 'tested', condition: 'studied' };
  function loadNames() {
    if (NAMELIST) return NAMELIST;
    NAMELIST = fetch('/names.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
      var by = Object.create(null), out = [], vocab = Object.create(null);
      d.names.forEach(function (n) {
        var ws = plainWords(n.name), k = ws.join(' '), o = by[k]; if (!k) return;
        if (!o) { o = by[k] = { name: n.name, key: k, words: ws, kinds: [], ids: {} }; out.push(o); ws.forEach(function (w) { if (w.length > 3) vocab[w] = (vocab[w] || 0) + n.attempts.length; }); }
        var kw = KW[n.kind] || n.kind; if (o.kinds.indexOf(kw) < 0) o.kinds.push(kw); n.attempts.forEach(function (i) { o.ids[i] = 1; });
      });
      out.forEach(function (o) { o.n = Object.keys(o.ids).length; });
      REAL = d.other_words || [];
      return { names: out, vocab: vocab };
    }).catch(function () { NAMELIST = null; return null; });
    return NAMELIST;
  }
  function suggest(L, typed) {
    var ws = plainWords(typed), from = '';
    if (!ws.length || ws.join('').length < 2) return { rows: [], from: '' };
    function find(q) {
      var k = q.join(' ');
      return L.names.filter(function (o) { return q.every(function (w) { return o.words.some(function (x) { return x.indexOf(w) === 0; }); }); })
        .sort(function (a, b) { return (b.key.indexOf(k) === 0) - (a.key.indexOf(k) === 0) || b.n - a.n || a.name.length - b.name.length || (a.name < b.name ? -1 : 1); });
    }
    var rows = find(ws);
    if (!rows.length) {
      var fixed = ws.map(function (w) { if (L.names.some(function (o) { return o.words.some(function (x) { return x.indexOf(w) === 0; }); })) return w; return closest(w, L.vocab) || w; });
      if (fixed.join(' ') !== ws.join(' ')) { rows = find(fixed); if (rows.length) from = fixed.join(' '); }
    }
    return { rows: rows.slice(0, phone() ? 5 : 7), from: from };
  }
  function suggestOn(input, form, id, go) {
    var box = el('div', 'sug'), note = el('p', 'sugnote'), ul = el('ul'), live = el('p', 'sr'), at = -1, rows = [], turn = 0;
    box.id = id + 'box'; ul.id = id; ul.setAttribute('role', 'listbox'); ul.setAttribute('aria-label', 'Names in DeepFind'); live.setAttribute('role', 'status'); box.hidden = true;
    box.appendChild(note); box.appendChild(ul); document.body.appendChild(box); document.body.appendChild(live);
    input.setAttribute('role', 'combobox'); input.setAttribute('aria-autocomplete', 'list'); input.setAttribute('aria-controls', id); input.setAttribute('aria-expanded', 'false');
    function close() { turn++; at = -1; if (box.hidden) return; box.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); live.textContent = ''; }
    function put() {
      var r = form.getBoundingClientRect(), top = r.top - 12, below = innerHeight - r.bottom - 12, up = top > below;
      box.style.left = r.left + 'px'; box.style.width = r.width + 'px'; box.style.maxHeight = Math.max(120, Math.min(up ? top : below, 440)) + 'px';
      box.style.top = up ? 'auto' : r.bottom + 8 + 'px'; box.style.bottom = up ? innerHeight - r.top + 8 + 'px' : 'auto';
    }
    function mark(i) {
      at = i; Array.prototype.forEach.call(ul.children, function (li, k) { li.setAttribute('aria-selected', k === i ? 'true' : 'false'); if (k === i) li.scrollIntoView({ block: 'nearest' }); });
      if (i < 0) input.removeAttribute('aria-activedescendant'); else input.setAttribute('aria-activedescendant', id + i);
    }
    function pickRow(i) { var o = rows[i]; close(); input.value = o.name; go(o.name); }
    function draw() {
      var typed = input.value.trim(), t = ++turn;
      if (typed.length < 2 || /^\s*(df|nct)\s*\d/i.test(typed)) { close(); return; }
      loadNames().then(function (L) {
        if (t !== turn || !L || document.activeElement !== input) return;
        var s = suggest(L, typed); rows = s.rows; ul.textContent = '';
        if (!rows.length) { close(); return; }
        note.hidden = !s.from; note.textContent = s.from ? 'No name here is spelled \u201c' + typed + '\u201d. Close to it:' : '';
        rows.forEach(function (o, i) {
          var li = el('li'); li.id = id + i; li.setAttribute('role', 'option');
          li.appendChild(el('span', 'sn', o.name)); li.appendChild(el('span', 'sc', o.kinds.join(', ') + ' \u00b7 ' + o.n + (o.n === 1 ? ' attempt' : ' attempts')));
          li.addEventListener('mousedown', function (e) { e.preventDefault(); }); li.addEventListener('click', function () { pickRow(i); }); ul.appendChild(li);
        });
        put(); box.hidden = false; box.scrollTop = 0; input.setAttribute('aria-expanded', 'true'); mark(-1);
        live.textContent = (note.textContent ? note.textContent + ' ' : '') + rows.length + (rows.length === 1 ? ' name' : ' names') + '. Use the arrow keys to choose.';
      });
    }
    input.addEventListener('focus', function () { loadNames(); });
    input.addEventListener('input', draw);
    input.addEventListener('blur', close);
    input.addEventListener('keydown', function (e) {
      if (e.isComposing) return;
      if (box.hidden) { if (e.key === 'ArrowDown' && input.value.trim()) { e.preventDefault(); draw(); } return; }
      if (e.key === 'ArrowDown') { e.preventDefault(); mark(at + 1 >= rows.length ? -1 : at + 1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); mark(at < 0 ? rows.length - 1 : at - 1); }
      else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
      else if (e.key === 'Enter' && at >= 0) { e.preventDefault(); pickRow(at); }
    });
    form.addEventListener('submit', close, true);
    addEventListener('resize', function () { if (!box.hidden) put(); });
  }
  suggestOn($('q'), $('ask'), 'sugq', function (t) { fetchFor(t); });
  suggestOn($('pq'), $('psearch'), 'sugp', function (t) { $('pq').value = ''; leave('back'); $('q').value = t; fetchFor(t); });
  $('ask').addEventListener('submit', function (e) {
    e.preventDefault(); var q = $('q').value.trim(); if (!q) return;
    fetchFor(q);
  });

  (function () { var w = $('water'), seed = 7; function rnd() { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }
    for (var i = 0; i < 90; i++) { var m = document.createElement('i'), sz = 2 + rnd() * 4, dur = 28 + rnd() * 34, lf = 2 + rnd() * 96; m.className = 'mote'; m.style.left = lf + '%'; m.style.setProperty('--cx', ((50 - lf) * 0.62).toFixed(1) + 'vw'); m.style.width = m.style.height = sz.toFixed(1) + 'px'; m.style.animationDuration = dur.toFixed(1) + 's'; m.style.animationDelay = (-rnd() * dur).toFixed(1) + 's'; m.style.setProperty('--dx', ((rnd() - 0.5) * 60).toFixed(0) + 'px'); w.appendChild(m); } })();

  (function () { try { localStorage.removeItem('deepfind-look'); localStorage.removeItem('deepfind-logo'); localStorage.removeItem('deepfind-kelp'); } catch (e) {} document.documentElement.classList.add('intro'); setTimeout(function () { document.documentElement.classList.remove('intro'); }, 1600); setTimeout(fitHelp, 0); })();

  var KA = KelpAnswers;
  var KC = { ctx: null }, ktok = 0;

  function ctxNow() {
    if (here && here.static) return { kind: 'static', scope: here.scope, page: here.ids, sub: here.scope === 'record' ? 'Answers from this record' : 'Questions about this page' };
    if (state === 'hold') {
      // the design's questions for where he is (v170 ctxNow; A-120 2.13, 4.7): the library, an answer, the guide
      if (guideAt >= 100) return { kind: 'library', scope: 'site', page: ['library', 'kinds', 'tiers', 'narrow', 'record'], sub: 'Questions about the library' };
      if (listFrom === 'browse') return { kind: 'answer', scope: 'site', page: ['narrow', 'lists', 'kinds', 'tiers', 'record'], sub: 'Questions about this list' };
      if (guideAt >= 0) return { kind: 'guide', scope: 'site', page: ['what', 'search', 'id', 'record', 'kelp'], sub: 'Questions about DeepFind' };
      if (!lastHits.length) return { kind: 'answer', scope: 'site', page: ['none', 'names', 'search', 'yesno', 'library'], sub: 'Questions about this answer' };
      return { kind: 'answer', scope: 'site', page: ['counts', 'lists', 'narrow', 'record', 'tiers'], sub: 'Questions about this answer' };
    }
    return { kind: 'home', scope: 'site', page: ['what', 'search', 'why', 'kinds', 'tiers'], sub: 'Questions about DeepFind' };
  }

  var HERELABEL = { search: 'Search', guide: 'Guide' };
  function hereKey() {
    if (here && here.static) return { 'p/lib-withdrawn.html': 'withdrawn', 'p/publish.html': 'publish', 'p/corrections.html': 'corrections', 'p/download.html': 'download', 'p/api.html': 'api', 'p/ai.html': 'ai' }[here.file] || '';
    if (here && here.flow) return here.flow === 'add' || here.flow === 'cosign' ? here.flow : 'claim';
    if (here) return '';
    if (state === 'hold' || state === 'pull') {
      if (appOn) return appOn === 'add' || appOn === 'cosign' ? appOn : 'claim';
      if (guideAt >= 100) return 'library';
      if (guideAt >= 0) return 'guide';
    }
    return 'search';
  }
  function markHere() {
    var lab = HERELABEL[hereKey()] || '';
    document.querySelectorAll('#dmenu a').forEach(function (a) {
      if (lab && a.textContent.trim() === lab) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
  }
  (function () { var m = document.getElementById('dmenu'); if (m) m.addEventListener('beforetoggle', function (e) { if (e.newState === 'open') markHere(); }); })();
  function chatCtx() { return KC.ctx || (here && (here.static || here.flow) ? ctxNow() : null); }
  var asked = {};
  function pmsgHTML(cls, h) { var log = $('plog'), m = el('div', 'm ' + cls); m.innerHTML = h; log.appendChild(m); toAsked(log, m); return m; }
  function fgreet(c) { $('plog').textContent = ''; asked = {}; if (c.kind === 'static' && here && here.wd) { psay('This record is withdrawn: do not use it as evidence. Ask me why it was withdrawn, or anything else about this page.'); return; }
    var rid = here && here.scope === 'record' && KA.BY['rq-happened'] && (here.file.match(/DF\d{12}/) || [''])[0];
    if (c.kind === 'static' && rid) { psay('This is record ' + rid + '. Ask me anything about it. I tell you only what the record says, and what DeepFind\'s guide says about reading it.'); return; } psay(c.kind === 'home' ? 'Ask me anything about DeepFind. I answer only from DeepFind\'s own guide, so if it does not say, I\'ll tell you.' : 'Ask me anything about this page or DeepFind. I answer only from DeepFind\'s own guide and this page, so if they do not say, I\'ll tell you.'); }
  function fchips(c, all) {
    var box = $('pchips'); box.textContent = '';
    if (!all && c.kind === 'static' && here && here.scope === 'record' && KA.BY['rq-happened']) {
      RECCHIPS.concat(KA.BY.knownhere ? ['knownhere'] : [], KA.BY.changed ? ['changed'] : []).filter(function (id) { return KA.BY[id]; }).forEach(function (id) { var b = el('button', '', KA.BY[id].q); b.type = 'button'; b.addEventListener('click', function () { var qq = KA.BY[id].q; pmsg('u', qq); fanswer(KA.BY[id]); Array.prototype.forEach.call($('pchips').children, function (x) { if (x.textContent === qq) x.focus({ preventScroll: true }); }); }); box.appendChild(b); });
      return;
    }
    var ids = (all ? KA.E.map(function (e) { return e.id; }) : c.page.concat(KA.E.map(function (e) { return e.id; })))
      .filter(function (id, i, a) { return a.indexOf(id) === i && KA.BY[id] && KA.inScope(KA.BY[id], c.scope) && !asked[id]; });
    (all ? ids : ids.slice(0, 5)).forEach(function (id) { var b = el('button', '', KA.BY[id].q); b.type = 'button'; b.addEventListener('click', function () { fask(KA.BY[id].q); }); box.appendChild(b); });
    if (!all && ids.length > 5) { var m = el('button', '', 'Every question I can answer'); m.type = 'button'; m.addEventListener('click', function () { fchips(c, true); }); box.appendChild(m); }
    if (c.kind === 'home') { var g = el('button', '', 'Read the guide'); g.type = 'button'; g.addEventListener('click', function () { route('guide'); }); box.appendChild(g); }
  }
  function fanswer(e) { asked[e.id] = 1; var m = pmsgHTML('k', KA.answerHTML(e)); var c = chatCtx(); if (c) fchips(c); toAsked($('plog'), m); if (here && here.scope === 'record') recLight(e); }   // again once the chips are drawn (A119-5)
  function fask(q) {
    var c = chatCtx(); if (!c) return; var t = q.trim(); if (!t) return;
    pmsg('u', t);
    if (/^(hi|hello|hey|good (morning|afternoon|evening))\b/i.test(t) && t.split(/\s+/).length <= 3) { psay('Hello. Ask me anything about DeepFind or what is open.'); return; }
    if (/^(thanks|thank you|thx|cheers)\b/i.test(t)) { psay('You\'re welcome.'); return; }
    if (/\b(who|what) are you\b/i.test(t)) { fanswer(KA.BY.kelp); return; }
    var own = here && here.scope === 'record' && RECASK.filter(function (q) { return q[1].toLowerCase() === t.toLowerCase() && KA.BY[q[0]]; })[0];
    if (own) { fanswer(KA.BY[own[0]]); return; }
    if (here && here.scope === 'record' && KA.BY['rq-stopped'] && FACT_Q(t)) { fanswer(KA.BY['rq-stopped']); return; }   // "Was it stopped because of side effects?": the page's stop reason, not the advice reply
    if (here && here.scope === 'record' && KA.BY['rq-happened'] && !RECASK.some(function (q) { return q[1].toLowerCase() === t.toLowerCase(); }) && ADVICE_Q.test(t) && !/instead|alternativ|advice|advise|recommend|ignor/i.test(t)) { recLight(null); var adv = recAdvice(), am = pmsgHTML('k', adv.map(function (x) { return '<p style="margin:0 0 .35rem">' + KA.esc(x) + '</p>'; }).join('') + '<span class="from">From this record</span>'); toAsked($('plog'), am); return; }
    var r = KA.rank(t, c.scope, c.page);
    if (!r.length || r[0][1] < 3) {
      psay('I could not match that to a question I can answer, and I answer only from DeepFind\'s guide and the page that is open, so I won\'t guess. These are questions I can answer here.');
      fchips(c); return;
    }
    fanswer(r[0][0]);
    if (r[1] && r[1][1] >= 3 && r[0][1] - r[1][1] <= 1) { var m = pmsgHTML('k', 'Or did you mean: '), b = el('button', 'lnk', r[1][0].q); b.type = 'button'; b.addEventListener('click', function () { fask(r[1][0].q); }); m.appendChild(b); }
  }

  function paneRoom() {
    if (window.innerWidth < 1000) return 0;
    var right = 18 + Math.min(400, Math.max(264, window.innerWidth - 704 - 52)) + 12, keep = LX; LX = 0;
    var c = want(); LX = keep;
    return c.x + (state === 'hold' ? 58 : KELP[0]) * c.s < right ? right : 0;
  }

  function fchat(on, now) {
    var pg = $('page'), p = $('panel'), tok = ++ktok;
    if (calm && !now && !here && on !== !!KC.ctx && viewSwap(function () { fchat(on, true); })) return;
    if (on) {
      if (here) { panel(true); return; }
      var c = ctxNow(), fresh = !KC.ctx || KC.ctx.kind !== c.kind || !$('plog').childNodes.length; KC.ctx = c;
      pg.classList.add('only'); pg.hidden = false; p.classList.remove('out'); p.hidden = false;
      drawPanel(); if (fresh) greet();
      LX = paneRoom(); frameView(true);
      $('pa').focus({ preventScroll: true }); return;
    }
    if (!KC.ctx) return;
    KC.ctx = null; if (LX) { LX = 0; frameView(true); }
    function done() { if (tok !== ktok) return; p.hidden = true; p.classList.remove('out'); pg.classList.remove('only'); if (!here) pg.hidden = true; }
    if (now || still) { done(); return; }
    p.classList.add('out'); setTimeout(done, 420);
  }
  function kelpPress() { if (busy) return; if (KC.ctx) fchat(false); else fchat(true); }
  $('kelpq').addEventListener('click', kelpPress);
  $('lensq').addEventListener('click', kelpPress);

  var appOn = '', APPCTX = { scope: 'deposit', page: [] };
  var APPS = {};
  var APPNAME = {};

  var FLOWS = {};
  function flowOff() { var pg = $('page'); if (!pg.classList.contains('flow')) return; pg.classList.remove('flow'); $('fp').textContent = ''; }
  function openFlow(name, start) {
    if (busy && !here && FLOWS[name]) { var n = 0; (function wait() { if (!busy) openFlow(name, start); else if (++n < 200) setTimeout(wait, 60); })(); return; }
    if (busy || here || !FLOWS[name]) return;
    if (KC.ctx) fchat(false, true);
    fromStatic = null; here = { flow: name, ids: [] };
    APPCTX = { scope: name === 'add' ? 'deposit' : name, page: [] };
    var pg = $('page'), fp = $('fp'), fr = document.createElement('iframe');
    fr.title = APPNAME[name]; fr.src = FLOWS[name] + encodeURIComponent(start || '');
    fp.textContent = ''; fp.appendChild(fr); pg.classList.add('flow');
    $('pback').textContent = backLabel();
    document.body.classList.add('reading'); $('water').classList.add('calm');
    pg.classList.remove('out'); pg.classList.remove('only'); $('pq').value = ''; panel(false, true); drawPanel(); greet();
    try { history.pushState({ flow: name }, '', '#/' + name + '/' + (start || 'open')); } catch (e) {}
    pg.hidden = false; pg.scrollTop = 0;
    fr.addEventListener('load', function () { try { fr.focus(); } catch (e) {} });
  }
  function appOff() {
    if (!appOn) return; appOn = ''; $('sheet').classList.remove('app'); $('appbox').hidden = true;
    try { if (/^#\/(add|claim|cosign)$/.test(location.hash)) history.replaceState(null, '', location.pathname + location.search); } catch (e) {}
  }
  function showApp(name) {
    guideOff(); var sh = $('sheet'), key = name === 'add' ? 'add' : 'claim', box = $('appbox'), fr = $('app-' + key);
    sh.classList.add('app'); box.hidden = false; sh.setAttribute('aria-label', APPNAME[name]);
    Array.prototype.forEach.call(box.querySelectorAll('iframe'), function (f) { f.hidden = f.id !== 'app-' + key; });
    if (!fr) { fr = document.createElement('iframe'); fr.id = 'app-' + key; fr.title = APPNAME[name]; fr.src = APPS[name]; box.appendChild(fr); }
    else if (key === 'claim' && appOn !== name && (appOn === 'claim' || appOn === 'cosign' || fr.dataset.flow !== name)) fr.src = APPS[name];
    fr.dataset.flow = name; appOn = name;
    APPCTX = { scope: name === 'add' ? 'deposit' : name, page: [] };
    try { history[/^#\/(add|claim|cosign)$/.test(location.hash) ? 'replaceState' : 'pushState']({ app: name }, '', '#/' + name); } catch (e) {}
  }
  function openApp(name) {
    if (busy) return;
    if (KC.ctx) fchat(false, true);
    if (here) { whenFront(function () { openApp(name); }); return; }
    if (state === 'hold') { showApp(name); return; }
    pullSheet(function () { showApp(name); say(''); }, function () { var f = $('app-' + (name === 'add' ? 'add' : 'claim')); if (f) f.focus(); });
  }

  window.addEventListener('message', function (e) {
    var d = e.data, ok = false; if (!d || d.deepfind !== 'kelp') return;
    Array.prototype.forEach.call(document.querySelectorAll('#appbox iframe, #fp iframe'), function (f) { if (f.contentWindow === e.source) ok = true; }); if (!ok) return;
    if (d.type === 'page') { APPCTX = { scope: d.scope || APPCTX.scope, page: d.page || [] }; if (KC.ctx && KC.ctx.kind === 'app') { KC.ctx = ctxNow(); fchips(KC.ctx); } }
    else if (d.type === 'help') { APPCTX = { scope: d.scope || APPCTX.scope, page: d.page || [] }; if (!KC.ctx) fchat(true); else { KC.ctx = ctxNow(); fchips(KC.ctx); } var x = KA.BY[d.id]; if (x) { pmsg('u', x.q); fanswer(x); } }
    else if (d.type === 'open') route(d.to);
    else if (d.type === 'flow') { if (appOn && !here) openFlow(appOn, d.start); }
    else if (d.type === 'flow-back') { if (here && here.flow) { if (d.to && d.to !== here.flow) route(d.to); else leave('back'); } }
    else if (d.type === 'esc') { if (here && here.flow) { if (!$('panel').hidden) panel(false); else leave('back'); } }
  });

  var PFILES = {};
  var STATIC = {};
  var SPCSS = ':host{display:block;--bg:#fff;--fg:#1a1a1a;background:#fff;color:#1a1a1a}.sp .lit{background:#fff3c9;border-radius:8px;transition:background .3s}.sp main,.sp footer{max-width:none;margin:0;padding:0 1.75rem}.sp footer{padding-bottom:1.6rem}'
    + '@media (max-width:999px){.sp main,.sp footer{padding:0 1.25rem}}@media (max-width:699px){.sp main,.sp footer{padding:0 1.1rem}}.sp main>.corr>h1:first-child,.sp main>.pub>h1:first-child,.sp main>.dl>h1:first-child{margin-top:1.5rem}';
  function resolve(file, h) {
    var dir = file.slice(0, file.lastIndexOf('/') + 1).split('/').filter(Boolean), parts = h.split('#')[0].split('/');
    parts.forEach(function (p) { if (p === '..') dir.pop(); else if (p && p !== '.') dir.push(p); });
    return dir.join('/');
  }
  function staticFor(path) { var m = String(path).match(/^\/?r\/(DF\d{12})(\/v\d+)?$/); return m ? ['/r/' + m[1] + (m[2] || ''), 'record', RECQ] : null; }

  function follow(file, h) {
    var site = /^https?:\/\/(www\.)?deepfind\.com(?=\/|$)/i;
    if (/^[a-z]+:/i.test(h) && !site.test(h)) return false;
    h = h.replace(site, '') || '/';
    if (h.charAt(0) === '#') { var t = $('sp').shadowRoot && $('sp').shadowRoot.getElementById(h.slice(1)); if (t) t.scrollIntoView({ block: 'start', behavior: calm ? 'auto' : 'smooth' }); return true; }
    var m = h.match(/^\/r\/(DF\d{12})(\/v\d+)?$/);
    if (m) { openStatic('/r/' + m[1] + (m[2] || ''), 'record', RECQ, curStatic(), 'link', m[2] ? null : { id: m[1] }); return true; }
    if (/\.(json|jsonl|txt|sha256|xml)(\?|$)/.test(h) || /^\/(bulk\/|lookup)/.test(h)) return false;
    var path = h.split('#')[0].split('?')[0], frag = h.indexOf('#') >= 0 ? h.slice(h.indexOf('#') + 1) : '';
    if (path === '/' || path === '') { leave('home'); return true; }
    if (path === '/r' || path === '/r/' || path === '/library') { route('library'); return true; }
    if (path === '/guide') { route('guide:' + frag); return true; }
    if (path === '/search') { var sq = new URLSearchParams(h.split('?')[1] || '').get('q') || ''; leave('back'); if (sq.trim()) { $('q').value = sq; setTimeout(function () { fetchFor(sq); }, 450); } return true; }
    openPage(path, frag); return true;
  }
  function staticInto(host, doc, file) {
    var sr = host.shadowRoot || host.attachShadow({ mode: 'open' });
    var css = Array.prototype.map.call(doc.querySelectorAll('style'), function (s) { return s.textContent; }).join('\n');
    var cut = css.indexOf('/* the simple pages look like a record page'); if (cut >= 0) css = css.slice(0, cut);
    css = css.replace(/@font-face\s*\{[^}]*\}/g, '').replace(/:root/g, ':host').replace(/(^|[\s,}])(html|body)(?=[\s,{.:\[])/g, '$1:host').replace(/prefers-color-scheme\s*:\s*dark/g, 'prefers-color-scheme:none');
    var main = doc.querySelector('main'), foot = doc.querySelector('footer'); if (foot) { var nv = foot.querySelector('nav.fnav'); if (nv) nv.remove(); }
    sr.innerHTML = '<style>' + css + SPCSS + '</style><div class="sp">' + (main ? main.outerHTML : '') + (foot ? foot.outerHTML : '') + '</div>';
    if (!host.dataset.wired) {
      host.dataset.wired = '1';
      sr.addEventListener('click', function (e) { var a = e.target.closest && e.target.closest('a[href]'); if (!a) return; var h = a.getAttribute('href'); if (follow(host.dataset.file, h)) e.preventDefault(); else { a.target = '_blank'; a.rel = 'noopener noreferrer'; } });
      sr.addEventListener('submit', function (e) { var f = e.target; e.preventDefault(); var act = f.getAttribute('action') || ''; if (f.method === 'get' && /search\.html$/.test(act)) { var q = (f.querySelector('input[name=q]') || {}).value || ''; leave('back'); if (q.trim()) { $('q').value = q.trim(); setTimeout(function () { fetchFor(q.trim()); }, 260); } return; } follow(host.dataset.file, act); });
    }
    host.dataset.file = file;
  }

  var fromStatic = null, pendingFrom = null;
  function curStatic() { return here && here.static ? { file: here.file, scope: here.scope, ids: here.base, title: here.title, back: fromStatic, rec: here.rec } : null; }
  function goBackStatic() { var f = fromStatic; if (!f) return false; if (f.js) { pendingFrom = f.back || null; openRecord(f.rec, lastRow); return true; } openStatic(f.file, f.scope, f.ids, f.back, 'back', f.rec); return true; }
  function backLabel() {
    if (here && fromStatic) return /^\/?r\//.test(fromStatic.file) ? 'Back to the record' : ({ 'p/corrections.html': 'Back to corrections' }[fromStatic.file] || 'Back to ' + fromStatic.title);
    if (state === 'hold') {
      if (appOn) return 'Back to ' + APPNAME[appOn];
      if (guideAt >= 100) return 'Back to the library';
      if (guideAt >= 0) return 'Back to the guide';
      if (listFrom === 'browse') return lastHits.length > 1 ? 'Back to all ' + lastHits.length + ' records' : 'Back to the record list';
      if (fromId || !lastHits.length) return 'Back to the answer for \u201c' + lastQ + '\u201d';
      return lastHits.length > 1 ? 'Back to all ' + lastHits.length + ' results' : 'Back to the result';
    }
    return 'Back to DeepFind';
  }

  var WD = [];
  var WDN = 0;
  var REVIEW = {};
  var wdLast = [], wdSkip = false;
  function wdLine() {}


  var ZEROS = [48, 1632, 1776, 1984, 2406, 2534, 2662, 2790, 2918, 3046, 3174, 3302, 3430, 3558, 3664, 3792, 3872, 4160, 4240, 6112, 6160, 6470, 6608, 6784, 6800, 6992, 7088, 7232, 7248, 42528, 43216, 43264, 43472, 43504, 43600, 44016, 65296, 66720, 68912, 69734, 69872, 69942, 70096, 70384, 70736, 70864, 71248, 71360, 71472, 71904, 72016, 72784, 73040, 73120, 73552, 92768, 92864, 93008, 120782, 120792, 120802, 120812, 120822, 123200, 123632, 124144, 125264, 130032];
  var EXAMPLES = {};
  function asciiForm(raw) {
    var s = (raw || '').normalize('NFKC').replace(/[­​‌‍⁠﻿‎‏‪-‮⁦-⁩]/g, '').replace(/[‐-―−﹣－]/g, '-'), out = '';
    for (var ch of s) {
      if (/\p{Nd}/u.test(ch)) { var cp = ch.codePointAt(0), z = 0; for (var k = 0; k < ZEROS.length && ZEROS[k] <= cp; k++) z = ZEROS[k]; out += String(cp - z); } else out += ch;
    }
    return out;
  }
  function idAnswer() { return null; }
  function idGo() {}
  function fillId(q, head, text) {
    appOff(); guideOff(); lastQ = q; answerBefore = null; fromId = false; lastHits = []; lastData = null; listFrom = 'search'; $('sh').textContent = 'Has this been tried?';
    var sh = $('sheet'); sh.classList.remove('swap'); void sh.offsetWidth; sh.classList.add('swap');
    $('sq').textContent = q; var list = $('list'); list.textContent = ''; list.scrollTop = 0; $('kinds').textContent = ''; within = $('within').value = ''; $('within').hidden = true; $('sort').hidden = true;
    $('ah').textContent = head; $('ap').textContent = text; $('foot').textContent = '';
    DOORS.slice(0, 2).forEach(function (d) { var li = el('li', 'door'), b = el('button'), l = el('span'); b.type = 'button'; l.appendChild(el('span', 'c', d[0])); l.appendChild(el('span', 'o', d[1])); b.appendChild(l); b.addEventListener('click', d[2]); li.appendChild(b); list.appendChild(li); });
  }

  function recStatic(r, from, turning) {
    lastRow = from; fromId = false; var prev = pendingFrom; pendingFrom = null;
    openStatic('/r/' + r.id, 'record', RECQ, prev, turning ? 'turn' : here ? 'link' : 'open', r);
  }

  function tmplOf() { return null; }

  var PQ = [];
  function pageQs(doc, scope) {
    PQ.forEach(function (id) { delete KA.BY[id]; for (var i = KA.E.length - 1; i >= 0; i--) if (KA.E[i].id === id) KA.E.splice(i, 1); }); PQ = [];
    function txt(e) { return e ? e.textContent.replace(/\s+/g, ' ').trim() : ''; }
    function add(id, q, keys, a) { var e = { id: id, only: [scope], q: q, keys: keys, from: 'From this record\'s page', a: a.filter(Boolean) }; KA.E.unshift(e); KA.BY[id] = e; PQ.push(id); }
    var m = doc.querySelector('main'); if (!m) return false;
    var wd = m.querySelector('.notice'), ver = m.querySelector('.note.ver, .note.corrected'), old = m.querySelector('.note.old'), rv = m.querySelector('.note.rev');
    if (wd) add('whywd', 'Why was it withdrawn?', ['why', 'withdrawn', 'withdraw', 'withdrawal', 'removed', 'instead', 'replaced', 'replaces', 'duplicate', 'evidence'],
      Array.prototype.map.call(wd.children, function (c) { var t = txt(c); if (c.matches('a.instead')) return 'Use instead: record ' + txt(c.querySelector('code')) + ': ' + txt(c.querySelector('span')); return t === 'Use instead:' ? '' : t; }));
    if (ver || old) { var cur = m.querySelector('ol.versions > li'), why = ver && cur ? txt(cur.querySelector(':scope > p.why') || cur.querySelector(':scope > p')) : '';
      add('changed', 'What changed?', ['changed', 'change', 'changes', 'corrected', 'correction', 'version', 'versions', 'different', 'updated', 'earlier'], [(function (n) { var c = n.cloneNode(true); Array.prototype.forEach.call(c.querySelectorAll('a'), function (a) { a.replaceWith(a.textContent); }); return txt(c).replace(/[\s·]+$/, ''); })((ver || old).querySelector('p') || ver || old), why ? 'Why: ' + why : '']); }
    if (rv) add('checking', 'What correction is being checked?', ['checked', 'checking', 'check', 'correction', 'pending', 'review', 'sent', 'author'], [txt(rv.querySelector('p'))]);
    var kn = m.querySelector('.note.known');
    if (kn) { add('knownhere', 'What is this record\'s known problem?', ['known', 'problem', 'problems', 'wrong', 'error', 'mistake', 'flag', 'review', 'reviews'], [txt(kn)]);
      // A124-1: asked as a yes-or-no question it said it could not match
      add('knownask', 'Does this record have a known problem?', ['known', 'problem', 'problems', 'have', 'has', 'any'], ['It is in DeepFind\'s list of known problems (known-problems.json). ' + txt(kn)]); }
    // A114-6: on a record with no known problem the same question had no answer; it says what the list says, no more
    else if (scope === 'record' && !wd && !old) add('knownhere', 'Does this record have a known problem?', ['known', 'problem', 'problems', 'wrong', 'error', 'mistake', 'flag', 'review', 'reviews'],
      ['This record is not in DeepFind\'s list of known problems (known-problems.json): no review since it was issued has listed a problem in it. That is not a check that it has none.']);
    if (!kn && KA.BY.knownhere) KA.BY.knownhere.from = 'From DeepFind\'s list of known problems';
    if (scope === 'record' && !wd) recQs(m, kn, add);
    return !!wd;
  }

  // Kelp on a record: the design's questions (ASK, CHIPS_REC), each answered in the words of the record's own page, with
  // the row it comes from lit and scrolled to (Web, 10 Dec 2026: the design is the spec). A record with a known problem
  // says so under every answer, as its page does at the top.
  var RECASK = [
    ['rq-happened', 'What happened?', ['happened', 'happen', 'result', 'results', 'outcome', 'found', 'show', 'shows'], [['What happened', 'Result'], ['What happened', 'Results posted']]],
    ['rq-claim', 'What was the claim?', ['claim', 'hypothesis', 'idea', 'tried', 'trying'], [['The claim tested', '']]],
    ['rq-how', 'How was it tested?', ['method', 'design', 'protocol', 'how', 'run', 'done'], [['Method', 'How'], ['Method', 'Design']]],
    ['rq-on', 'Tested on what?', ['sample', 'many', 'patients', 'people', 'participants', 'size', 'subjects', 'enrolled'], [['Tested on', 'What'], ['Tested on', 'Sample']]],
    ['rq-counts', 'Does it count against the claim?', ['count', 'counts', 'against', 'disprove', 'false', 'wrong', 'settle'], [['', 'Does it count against the claim?']]],
    ['rq-carry', 'Would it fail elsewhere?', ['elsewhere', 'carry', 'transfer', 'apply', 'general', 'generalise', 'generalize', 'setting'], [['', 'Would it fail elsewhere too?']]],
    ['rq-trust', 'How much can I trust it?', ['trust', 'reliable', 'sure', 'confidence', 'tier', 'checked', 'strong', 'behind'], [['', 'Confidence']]],
    ['rq-from', 'Where is it from?', ['source', 'origin', 'registry', 'link', 'paper', 'taken'], [['Where this record came from', 'Source'], ['Where this record came from', 'Source\'s own ID'], ['Where this record came from', 'Taken on']]],
    ['rq-reuse', 'Can I reuse it?', ['reuse', 'licence', 'license', 'copy', 'train', 'training', 'allowed', 'use'], [['This record', 'Licence']]],
    ['rq-stopped', 'Why was it stopped?', ['stopped', 'stop', 'halted', 'ended', 'terminated', 'kind'], [['', 'Kind of failure'], ['What happened', 'Result']]]
  ];
  var RECCHIPS = ['rq-happened', 'rq-counts', 'rq-carry', 'rq-trust', 'rq-from', 'rq-reuse'];
  function recText(dd) {                                  // a row as one sentence: its value, then its notes
    var main = '', notes = [];
    Array.prototype.forEach.call(dd.childNodes, function (n) { var t = (n.textContent || '').replace(/\s+/g, ' ').trim(); if (!t) return; if (n.nodeName === 'SMALL') notes.push(t); else if (!(n.classList && n.classList.contains('scale'))) main += (main ? ' ' : '') + t; });
    return main + (notes.length ? ': ' + notes.join('; ') : '');
  }
  function recRows(m, want) {                             // [section heading, row label] → the rows on the page
    var out = [];
    want.forEach(function (w) {
      if (!w[1]) { Array.prototype.forEach.call(m.querySelectorAll('h2'), function (h) { if (h.textContent.trim() === w[0] && h.nextElementSibling && h.nextElementSibling.tagName === 'BLOCKQUOTE') out.push([w[0], h.nextElementSibling.textContent.replace(/\s+/g, ' ').trim(), h.nextElementSibling]); }); return; }
      Array.prototype.forEach.call(m.querySelectorAll('dt'), function (dt) {
        if (dt.textContent.trim() !== w[1]) return; var dl = dt.closest('dl'), h = dl; while (h && h.previousElementSibling && h.tagName !== 'H2') h = h.previousElementSibling;
        if (w[0] && (!h || h.tagName !== 'H2' || h.textContent.trim() !== w[0])) return;
        if (out.some(function (o) { return o[2] === dt.parentNode; })) return;
        out.push([w[1], recText(dt.nextElementSibling), dt.parentNode]);
      });
    });
    return out;
  }
  function recNotes(m) {                                  // the page's own top notes, as lines under an answer
    var out = [];
    var cn = m.querySelector('.note.corrected');
    if (m.querySelector('.note.old') || (cn && /^\s*An earlier version/.test(cn.textContent))) out.push('This is an earlier version of the record, corrected since; the current version is at its plain address. Ask me what changed.');
    if (m.querySelector('.note.known')) out.push('This record has a known problem, noted at the top of its page: ask me what it is.');
    return out;
  }
  function recQs(m, kn, add) {
    RECASK.forEach(function (q) {
      var rows = recRows(m, q[3]); if (!rows.length) return;
      var a = rows.map(function (r) { return (rows.length > 1 || q[0] === 'rq-claim' ? r[0] + ': ' : '') + r[1].replace(/([^.!?…"”)])$/, '$1.'); });
      var rid = (here && here.file || '').match(/DF\d{12}/), fr = rid && FACTS.recs[rid[0]];
      if (q[0] === 'rq-counts' && fr && fr[5] === 'review') a.push('Reviews since it was issued found that this answer is or may be unclear, not yes: ask me what the known problem is, or read the note at the top of the page.');
      if (q[0] === 'rq-counts') a.push('One attempt does not settle a question.');
      recNotes(m).forEach(function (x) { if (!(q[0] === 'rq-counts' && fr && fr[5] === 'review' && /known problem/.test(x))) a.push(x); });
      add(q[0], q[1], q[2], a); KA.BY[q[0]].from = 'From this record'; KA.BY[q[0]].lit = q[3];
    });
  }
  function recLight(e) {                                  // the rows an answer comes from, lit and scrolled to
    var sp = $('sp').shadowRoot || $('sp'), old = sp.querySelectorAll('.lit'); Array.prototype.forEach.call(old, function (x) { x.classList.remove('lit'); });
    if (!e || !e.lit) return; var main = sp.querySelector('main') || sp, rows = recRows(main, e.lit);
    rows.forEach(function (r) { r[2].classList.add('lit'); }); if (rows[0]) rows[0][2].scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
  }
  // Kelp never answers whether something is safe or what someone should do (the design's ADVICE_Q, check of v146, issue 6)
  var ADVICE_Q = /\b(safe|safely|safety|unsafe|danger\w*|harm\w*|risk\w*|side effects?)\b|\bshould (i|we|you|my|they|he|she)\b|\bcan (i|we) (take|use|give|try)\b|\bmy (patient|patients|child|kid|son|daughter|baby|mother|father|mum|mom|dad|wife|husband|partner|doctor|client)\b|\b(dose|dosage|dosing|prescri\w*)\b/i;
  // A question about why the study stopped or ended is a question about the record, not advice (A-121, "Was it stopped because of side effects?"):
  // it is answered from the page; a question that asks what someone should do, or whether something is safe, still gets the advice reply.
  function FACT_Q(t) { return /\b(stop|stops|stopped|stopping|end|ended|terminat\w*|halt\w*)\b/i.test(t) && !/\bshould (i|we|you|my|they|he|she)\b|\bcan (i|we) (take|use|give|try)\b|\bmy (patient|patients|child|kid|son|daughter|baby|mother|father|mum|mom|dad|wife|husband|partner|doctor|client)\b|\b(dose|dosage|dosing|prescri\w*)\b|\b(is|are) (it|this|that|they) (safe|unsafe|dangerous|harmful)\b/i.test(t); }
  function recAdvice() {
    var sr = $('sp').shadowRoot || $('sp'), main = sr.querySelector('main') || sr, k = recRows(main, [['', 'Kind of failure']])[0],
        f = recRows(main, [['Subject', 'Field']])[0], res = recRows(main, [['What happened', 'Result']])[0];
    var out = ['I cannot tell you whether something is safe, or what anyone should do: this record reports what happened in one study, and it is not advice for any person. On harm and side effects, read what the record says:'];
    if (k) out.push('Kind of failure: ' + k[1].replace(/([^.!?…"”)])$/, '$1.'));
    if (res) out.push('What happened: ' + res[1].replace(/([^.!?…"”)])$/, '$1.'));
    if (f && /^Medicine/.test(f[1])) out.push('A decision about a patient is for their clinician.');
    return out.concat(recNotes(main));
  }

  function openStatic(file, scope, ids, prev, how, rec) {
    if (busy) return;
    if (KC.ctx) fchat(false, true);
    var tm = tmplOf(file);
    fetch(file).then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); }).then(function (t) {
      if (tm) t = t.split('@@ID@@').join(tm.r.id).split('@@SUM@@').join(KA.esc(tm.r.summary));
      var doc = new DOMParser().parseFromString(t, 'text/html'), h1 = doc.querySelector('h1');
      flowOff(); var was = here; here = { static: true, file: file, scope: scope, base: ids || [], ids: ids || [], rec: rec || null, title: h1 ? h1.textContent.trim().replace(/\s+/g, ' ') : '' }; fromStatic = prev || null;
      here.wd = pageQs(doc, scope); here.ids = PQ.concat(here.base);
      var card = $('card'), sp = $('sp'); card.classList.add('static'); card.classList.toggle('asrec', !!rec); sp.hidden = false;
      if (rec) { var ri = shown.indexOf(rec); $('rid').textContent = 'Record ' + rec.id; $('rnav').hidden = ri < 0 || shown.length < 2; $('rpos').textContent = (ri + 1) + ' of ' + shown.length; $('rprev').disabled = ri <= 0; $('rnext').disabled = ri < 0 || ri >= shown.length - 1; }
      staticInto(sp, doc, file);
      $('pback').textContent = backLabel();
      document.body.classList.add('reading'); $('water').classList.add('calm');
      $('page').classList.remove('out'); $('page').classList.remove('only'); $('pq').value = ''; drawPanel(); greet();
      try { history[how === 'link' ? 'pushState' : how === 'back' || was ? 'replaceState' : 'pushState']({ p: file }, '', file); } catch (e) {}
      if (was) { panel(false, true); $('page').scrollTop = 0; card.classList.remove('turn'); void card.offsetWidth; card.classList.add('turn'); sp.focus({ preventScroll: true }); return; }
      panel(false, true); card.classList.remove('turn'); $('mini').classList.add('wait'); $('page').hidden = false; $('page').scrollTop = 0;
      fitMini(); if (mf && mfw !== mcv.width) buildMini(); if (mf) startMini(); else { var seen = false; play('float', { loop: true, onframe: function () { if (!seen) { seen = true; $('mini').classList.remove('wait'); } } }); }
      sp.focus({ preventScroll: true });
    }).catch(function () { say('That page did not load. Try again.', true); });
  }

  function openPage(path, frag) {
    openStatic(path, 'page', [], curStatic(), here ? 'link' : 'open');
    if (frag) setTimeout(function () { var s = $('sp').shadowRoot, t = s && s.getElementById(frag); if (t) t.scrollIntoView({ block: 'start' }); }, 700);
  }
  window.addEventListener('keydown', function (e) { var fb = $('filmbox'); if (e.key === 'Escape' && fb && fb.showPopover && fb.matches(':popover-open')) e.stopPropagation(); }, true);
  function guideIndex(id) { var ids = GUIDE_IDS; var k = ids.indexOf(id); return k < 0 ? 0 : k; }
  function whenFront(fn) {
    if (KC.ctx) fchat(false, true);
    if (!here) { fn(); return; }
    leave(state === 'hold' ? 'back' : 'home');
    var n = 0; (function when() { if (!here && !busy && !document.body.classList.contains('reading')) fn(); else if (++n < 60) setTimeout(when, 60); })();
  }
  function route(to) {
    if (to === 'guide') { whenFront(openGuide); return; }
    if (to === 'kelp') { whenFront(function () { fchat(true); }); return; }
    if (to === 'library') { openBrowse(); return; }
    if (to === 'film') { var fb = $('filmbox'); if (fb && fb.showPopover) fb.showPopover(); else openPage('/film'); return; }
    if (to.indexOf('page:') === 0) { openPage(to.slice(5)); return; }
    if (to.indexOf('guide:') === 0) { var gi = guideIndex(to.slice(6)); whenFront(function () { if (state === 'hold') showGuide(gi); else if (!busy) pullSheet(function () { showGuide(gi); say(''); }, function () { $('gbody').focus({ preventScroll: true }); }); }); return; }
    if (KC.ctx) fchat(false, true);
    if (here) { leave(to === 'search' ? 'search' : 'home'); return; }
    if (to === 'search') $('q').focus();
  }
  function startHash() {
    var h = location.hash.replace(/^#\/?/, ''), m; if (!h) return;

    if ((m = h.match(/^r\/(.+)$/i))) { var id = m[1]; try { id = decodeURIComponent(id); } catch (e) {} $('q').value = id; fetchFor(id); return; }
    if (h === 'guide' || h === 'kelp' || h === 'search') route(h);
  }

  pickSheets().then(function () { return Promise.all([fetch('/clips/meta.json').then(function (r) { return r.json(); }), Promise.resolve({ records: [], topics: [], chips: ["@@CHIPS@@"], live: true })]); }).then(function (a) { meta = a[0]; addRecords(a[1].records); TOPICS = a[1].topics; CHIPS = a[1].chips || []; DRAFTS = a[1].drafts || {}; LIVE = a[1].live === true;  return load('float'); }).then(function () {
    $('load').remove(); set('float', false); frameView(); say('Ask whether something has been tried.'); play('float', { loop: true }); setTimeout(buildMini, 4500); $('kelpq').style.visibility = 'visible'; setTimeout(startHash, 500);
    ['focusin', 'pointerdown'].forEach(function (ev) { $('ask').addEventListener(ev, warm); }); $('lensq').addEventListener('pointerenter', warm); $('lensq').addEventListener('focus', warm);
  }).catch(function () { $('load').textContent = 'Could not load. Refresh the page.'; });
})();
