/* Echo UI prototype app: state, rendering, routing, and the API layer.
   Live mode: when the page is served from localhost and the Echo API answers at API_BASE
   (default http://127.0.0.1:8000, or ?api=<url>), every view reads and writes through the API.
   Otherwise (the published artifact, ?api=off, or the API is down) it runs on window.ECHO_MOCKS. */
(() => {
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const clone = o => JSON.parse(JSON.stringify(o));
const wait = ms => new Promise(r => setTimeout(r, ms));
const norm = s => String(s || '').replace(/\s+/g, ' ').trim().toLowerCase();
const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const smooth = reduce ? 'auto' : 'smooth';

/* ---------- mock data (contract/examples) ---------- */
const M = window.ECHO_MOCKS || {};   // set by js/mock-data.js (generated from contract/examples)
let TOPIC = M['topic.atlas-launch-date'];
const L1 = M['upload.L1'];
const DEMO_DRAFT = M['echo-check.C2'].matches[0].trigger.quote.text;

/* ---------- live API ---------- */
const API_BASE = (() => {
  const qp = new URLSearchParams(location.search).get('api');
  if (qp === 'off') return null;
  if (qp) return qp.replace(/\/+$/, '');
  if (window.ECHO_API) return String(window.ECHO_API).replace(/\/+$/, '');
  return /^(localhost|127\.0\.0\.1)$/.test(location.hostname) ? 'http://127.0.0.1:8000' : null;
})();
let LIVE = false;
class ApiErr extends Error {
  constructor(code, message, extra = {}) { super(message); this.code = code; Object.assign(this, extra); }
}
async function api(method, path, body, { form = false, timeout = 90000 } = {}) {
  const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), timeout);
  const headers = {};
  if (S.pass) headers['X-Writer-Passcode'] = S.pass;
  let payload;
  if (body !== undefined) {
    if (form) payload = body;
    else { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
  }
  try {
    const r = await fetch(API_BASE + '/api' + path, { method, headers, body: payload, signal: ctl.signal });
    if (r.status === 204) return null;
    const data = await r.json().catch(() => null);
    if (!r.ok) {
      const e = (data && data.error) || {};
      throw new ApiErr(e.code || 'internal', e.message || `Request failed (${r.status}).`, { retry_after_s: e.retry_after_s ?? null, details: e.details || null });
    }
    return data;
  } catch (e) {
    if (e instanceof ApiErr) throw e;
    if (e.name === 'AbortError') throw new ApiErr('timeout', 'The server took too long to answer. Please try again.');
    throw new ApiErr('network', 'Could not reach the Echo API.');
  } finally { clearTimeout(timer); }
}
const encPath = s => encodeURIComponent(String(s));
function pickTopic(topics) {
  if (!topics.length) return null;
  return topics.find(t => t.topic_key === 'atlas-launch-date')
    || topics.find(t => t.pending_review_count > 0)
    || topics.find(t => t.timeline.length > 1) || topics[0];
}
async function loadAll() {
  const [docs, stats, alerts, reviews, gaps, topics] = await Promise.all([
    api('GET', '/documents'), api('GET', '/stats'), api('GET', '/alerts'),
    api('GET', '/reviews?state=pending'), api('GET', '/gaps'), api('GET', '/topics')]);
  S.docs = docs.documents; S.stats = stats; S.alerts = alerts.alerts; S.gaps = gaps.gaps; S.topics = topics.topics;
  const done = S.reviews.filter(r => r.review_state !== 'pending' && r.live);
  S.reviews = reviews.reviews.map(r => ({ ...r, live: true })).concat(done.filter(d => !reviews.reviews.some(r => r.link_id === d.link_id)));
  TOPIC = S.topics.find(t => t.topic_key === S.topicKey) || pickTopic(S.topics);   // keep the topic the user picked
  S.details = {};
  showUsage();
}
/* Email (.eml) and transcript (.vtt, .srt) files go through the connector import endpoint. */
const CONNECTOR_FILE = /\.(eml|vtt|srt)$/i;
/* What Echo has spent on Adaption (GET /api/usage). Fire and forget: an API without it changes nothing. */
function showUsage() {
  if (!API_BASE) return;
  api('GET', '/usage', undefined, { timeout: 8000 }).then(u => {
    const p = $('#footTxt'); if (!p) return;
    const budget = u.budget_credits > 0 ? ` of ${u.budget_credits.toLocaleString()}` : '';
    p.textContent = `Live data · Kestrel Labs (fictional) · Adaption: ${u.calls.toLocaleString()} calls, ${u.cost.toFixed(3)}${budget} credits used`;
    p.title = u.by_task.map(t => `${t.task}: ${t.calls} calls, ${t.cost.toFixed(4)} credits`).join('\n');
  }).catch(() => {});
}
// Shown whenever the page runs on sample data, so nobody mistakes it for the real memory.
function showOffline(on, msg) {
  const box = $('#offline'); if (!box) return;
  box.hidden = !on;
  $('#sys .led').className = 'led' + (on ? ' amber' : '');
  if (on) $('#offlineWhy').textContent = msg;
}
async function goLive() {
  if (!API_BASE) {
    showOffline(true, location.protocol === 'file:'
      ? 'This copy was opened as a file, so it shows sample data and saves nothing. Start the backend and open http://127.0.0.1:8000 instead.'
      : 'This copy has no server address, so it shows sample data and saves nothing. Open Echo from its own address (http://127.0.0.1:8000 locally, or the Render site).');
    $('[data-act=retry-live]').hidden = true;
    return;
  }
  try {
    const h = await api('GET', '/health', undefined, { timeout: 5000 });
    await loadAll();          // only switch to live once every list loaded
    LIVE = true;
    document.body.classList.add('live');
    $('#sysTxt').textContent = `API ${h.status} · DB ${h.db} · v${h.version} · Live`;
    $('#sys').title = `Live: ${API_BASE}`;
    $('.mock-note') && ($('.mock-note').hidden = true);
    const pass = $('#writerPop .note'); if (pass) pass.textContent = 'Writer mode lets you add, delete and review. The passcode is checked by the server and kept only in this tab.';
    fillUploadOptions();
    renderView();
    showOffline(false);
  } catch (_) {   // API not reachable: stay on sample data and say so
    showOffline(true, `The server at ${API_BASE} is not answering, so you are seeing sample data and nothing is saved. ` +
      (/onrender\.com$/.test(location.hostname) ? 'The free Render tier sleeps; it takes about a minute to wake up.' : 'Check that the backend is running.'));
  }
}
async function refresh() {
  if (!LIVE) return;
  try { await loadAll(); renderView(); } catch (e) { toast(e.message); }
}
function apiFail(e, el) {
  const msg = e.code === 'provider_busy' && e.retry_after_s ? `${e.message}` : e.message;
  if (el) el.textContent = msg; else toast(msg);
  if (e.code === 'unauthorized') { S.pass = ''; setWriter(false); openPop(); }
}

/* ---------- labels ---------- */
const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function fmtDate(d) {
  if (!d) return 'Undated';
  const p = String(d).slice(0, 10).split('-').map(Number);
  if (p.length < 3 || !p[1]) return esc(d);
  return `${p[2]} ${MONTHS[p[1] - 1]} ${p[0]}`;
}
const fmtStamp = iso => iso ? `${fmtDate(iso)}, ${esc(String(iso).slice(11, 16))} UTC` : '';
const secs = ms => (ms / 1000).toFixed(ms < 1000 ? 2 : 1) + ' s';
const cap = s => s ? String(s).charAt(0).toUpperCase() + String(s).slice(1).replace(/_/g, ' ') : '';
const TYPE_LABEL = { meeting: 'Meeting', email: 'Email', report: 'Report', ticket: 'Ticket', postmortem: 'Postmortem', adr: 'ADR', note: 'Note', other: 'Other' };
const TYPE_FOLDER = { meeting: 'Meetings', email: 'Emails', report: 'Reports', ticket: 'Tickets', postmortem: 'Postmortems', adr: 'Decision records', note: 'Notes', other: 'Other' };
const FACT_LABEL = { decision: 'Decision', discussion: 'Discussion', issue: 'Problem', solution: 'Fix', event: 'Event', project_update: 'Update', lesson: 'Lesson', action: 'Action' };
const KIND = {
  potential_solution: { label: 'Potential solution', lead: "We've encountered this before", icon: 'bulb' },
  prior_decision: { label: 'Past decision', lead: 'A past decision covers this', icon: 'flag' },
  possible_conflict: { label: 'Possible conflict', lead: 'This disagrees with what memory holds', icon: 'swap' },
  related_lesson: { label: 'Related lesson', lead: 'Your team learned this before', icon: 'book' }
};
const ASSUME = { still_holds: { label: 'Still holds', icon: 'check' }, changed: { label: 'Changed', icon: 'delta' }, unknown: { label: 'Unknown', icon: 'help' } };
const SCOPE = { same: 'Same scope', different: 'Different scope', unclear: 'Scope unclear' };
const MEM = { current: 'Current', superseded: 'Superseded', pending_review: 'Pending review', none: '' };
const SRC_LABEL = { current: 'Current', superseded: 'Superseded', pending_review: 'Pending review', plan: 'Plan', completed: 'Completed', recommendation: 'Recommendation' };
const REL = { resolves: 'Resolves', revises: 'Revises', supersedes: 'Supersedes', related: 'Related', possible_conflict: 'Possible conflict' };
const REL_OUT = { resolves: 'Resolves', revises: 'Revises', supersedes: 'Supersedes', related: 'Related to', possible_conflict: 'May conflict with' };
const REL_IN = { resolves: 'Resolved by', revises: 'Revised by', supersedes: 'Superseded by', related: 'Related to', possible_conflict: 'Possibly contradicted by' };
const RS = { auto: 'Linked automatically', pending: 'Pending review', confirmed: 'Confirmed', dismissed: 'Dismissed' };
const ACTION_LABEL = { confirm_supersede: 'Confirmed as superseding', keep_current: 'Kept current', not_related: 'Marked not related' };
const ANSWER = { answered: 'Answered', partial: 'Partly answered', conflicting: 'Sources disagree', not_found: 'Not found' };
const CORE_TXT = { idle: 'Core idle · listening', working: 'Reading and checking memory', found: 'Echo found something', quiet: 'Nothing related found', error: 'Request failed' };

/* ---------- icons ---------- */
const ICONS = {
  folder: '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2.2 2.2h7.3A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/>',
  bulb: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z"/>',
  flag: '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
  swap: '<path d="M4 8h14M14 4l4 4-4 4"/><path d="M20 16H6M10 12l-4 4 4 4"/>',
  book: '<path d="M3 5h6a3 3 0 0 1 3 3v12a2 2 0 0 0-2-2H3z"/><path d="M21 5h-6a3 3 0 0 0-3 3v12a2 2 0 0 1 2-2h7z"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  delta: '<path d="M12 4.5 3.5 19.5h17z"/>',
  help: '<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.6.3-1 .8-1 1.5v.4"/><path d="M12 16.8v.2"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="1.5"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
  unlock: '<rect x="5" y="10.5" width="14" height="10" rx="1.5"/><path d="M8 10.5V7.5a4 4 0 0 1 7.6-1.7"/>',
  back: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
  send: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  doc: '<path d="M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  upload: '<path d="M12 15V4M7.5 8.5 12 4l4.5 4.5"/><path d="M4 15v4.5h16V15"/>',
  x: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.4-4.4"/>',
  trash: '<path d="M4 7h16M9 7V4.5h6V7M6.5 7l1 13h9l1-13"/>',
  retry: '<path d="M20 12a8 8 0 1 1-2.3-5.6M20 4v4.5h-4.5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
  clip: '<path d="M20.5 11.5 12 20a5 5 0 0 1-7.1-7.1l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7l-8.4 8.5a1.7 1.7 0 0 1-2.4-2.4l7.8-7.8"/>',
  chat: '<path d="M20 11.5a7.5 7.5 0 0 1-10.9 6.7L4.5 19.5l1.3-4.2A7.5 7.5 0 1 1 20 11.5z"/><path d="M9 10h6M9 13.5h4"/>',
  expand: '<path d="M14 4h6v6M20 4l-7.5 7.5"/><path d="M11 5H5.5A1.5 1.5 0 0 0 4 6.5v12A1.5 1.5 0 0 0 5.5 20h12a1.5 1.5 0 0 0 1.5-1.5V13"/>'
};
const icon = n => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ''}</svg>`;

/* ---------- state ---------- */
const S = {
  writer: false,
  docs: clone(M['documents.list'].documents),
  stats: clone(M.stats),
  alerts: clone(M['alerts.list'].alerts),
  reviews: clone(M['reviews.pending'].reviews),
  details: { D04: clone(M['document.D04']), L1: clone(L1.document) },
  uploadedL1: false, newDocId: null, lastFound: null,
  fProject: '', fType: '', q: '', qRes: null, qBusy: false, qErr: '', tab: 'new', upMode: 'paste',
  thread: [], sel: null, asking: false, busy: false,
  focusQuote: null, pendingScroll: null, view: 'library', docId: null, deleted: new Set(),
  pass: '', gaps: clone(M.gaps.gaps), topics: [], loading: new Set(), attach: null
};
const docById = id => S.docs.find(d => d.id === id) || null;
function docTitle(id) {
  const d = docById(id) || S.details[id];
  if (d) return d.title;
  for (const a of S.alerts) {
    if (a.trigger.document_id === id) return a.trigger.document_title;
    if (a.prior.document_id === id) return a.prior.document_title;
  }
  return id;
}
const docProject = id => (docById(id) || S.details[id] || {}).project || null;
const allTopics = () => S.topics.length ? S.topics : (TOPIC ? [TOPIC] : []);   // mock mode has the one example topic
const topicOf = itemId => allTopics().find(t => t.timeline.some(e => e.item.id === itemId)) || null;
function selectTopic(key) {
  const t = allTopics().find(x => x.topic_key === key);
  if (t) { TOPIC = t; S.topicKey = key; }
}

/* ---------- theme (the head script sets it before first paint; this keeps the toggle in step) ---------- */
const themeNow = () => document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
function paintThemeBtn() {
  const b = $('#themeBtn'), next = themeNow() === 'light' ? 'dark' : 'light';
  if (!b) return;
  b.innerHTML = icon(next === 'light' ? 'sun' : 'moon');
  b.setAttribute('aria-label', `Switch to ${next} theme`); b.title = `Switch to ${next} theme`;
}
function setTheme(t) {
  document.documentElement.setAttribute('data-theme', t);
  try { localStorage.setItem('echo-theme', t); } catch (e) { /* private window: the choice lasts for this visit */ }
  paintThemeBtn();
}

/* ---------- Echo core ---------- */
const coreHTML = () => `<div class="core" data-state="idle" aria-hidden="true"><div class="c-halo"></div><svg class="c-dial" viewBox="0 0 200 200"><circle class="ticks" cx="100" cy="100" r="98"/><circle class="arc" cx="100" cy="100" r="92"/></svg><div class="c-rings"><i></i><i></i><i></i></div><div class="c-body"></div><div class="c-rim"></div><div class="c-rim c-bloom"></div><div class="c-face"><i class="eye l"></i><i class="eye r"></i><i class="c-scan"></i><b class="c-glyph">“</b></div><div class="c-spec"></div></div>`;
function mountCores(root = document) { $$('[data-core]', root).forEach(el => { if (!el.querySelector('.core')) el.innerHTML = coreHTML(); }); }
let coreTimer = 0;
function setCore(state) {
  clearTimeout(coreTimer);
  $$('.core').forEach(c => { c.dataset.state = state; });
  $('#heroStatus span').textContent = CORE_TXT[state];
  const led = $('#heroStatus .led');
  led.className = 'led' + (state === 'error' ? ' red' : state === 'working' ? ' amber' : '');
  if (state === 'found' || state === 'quiet') coreTimer = setTimeout(() => setCore('idle'), 4200);
}
let ptr = null, raf = 0;
function track() {
  raf = 0; if (!ptr) return;
  $$('.core').forEach(c => {
    const r = c.getBoundingClientRect(); if (!r.width) return;
    const dx = ptr.clientX - (r.left + r.width / 2), dy = ptr.clientY - (r.top + r.height / 2);
    const d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 420) * r.width * 0.035;
    c.style.setProperty('--lx', (dx / d * k).toFixed(1) + 'px');
    c.style.setProperty('--ly', (dy / d * k).toFixed(1) + 'px');
  });
}
if (!reduce) window.addEventListener('pointermove', e => { ptr = e; if (!raf) raf = requestAnimationFrame(track); }, { passive: true });

/* ---------- memory signal ribbons ---------- */
function ribbons(cv) {
  const ctx = cv.getContext('2d'); if (!ctx) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
  let w = 0, h = 0, run = false, id = 0;
  function size() { const r = cv.getBoundingClientRect(); w = r.width; h = r.height; cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); }
  function draw(t) {
    ctx.clearRect(0, 0, w, h); if (!w || !h) return;
    const g = ctx.createLinearGradient(0, 0, w, 0);
    const light = themeNow() === 'light';   // 'lighter' blending vanishes on a white page, so light mode draws deeper colours normally
    const stops = light ? ['#0891b2', '#6b4fd3', '#c8307f', '#d26a00'] : ['#7fe3ff', '#a98cff', '#ff7cc6', '#ffbd7a'];
    g.addColorStop(0, stops[0]); g.addColorStop(0.35, stops[1]); g.addColorStop(0.65, stops[2]); g.addColorStop(1, stops[3]);
    ctx.strokeStyle = g; ctx.lineWidth = 1; ctx.globalCompositeOperation = light ? 'source-over' : 'lighter';
    for (let r = 0; r < 3; r++) {
      const base = h * (0.36 + r * 0.14), amp = h * (0.11 + r * 0.025), sp = 0.00018 * (1 + r * 0.35);
      for (let i = 0; i < 18; i++) {
        const p = i / 17;
        ctx.globalAlpha = 0.04 + 0.075 * Math.sin(p * Math.PI);
        ctx.beginPath();
        for (let x = 0; x <= w + 10; x += 10) {
          const k = x / w;
          const y = base + Math.sin(k * 3.1 + t * sp + p * 1.1 + r * 2.1) * amp * (0.55 + 0.45 * Math.sin(k * 2.3 + p * 2 + t * sp * 0.6)) + (p - 0.5) * h * 0.07;
          if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
  }
  function loop(t) { if (!run) return; draw(t); id = requestAnimationFrame(loop); }
  size(); draw(1200);
  if ('ResizeObserver' in window) new ResizeObserver(() => { size(); draw(performance.now()); }).observe(cv);
  if (reduce || !('IntersectionObserver' in window)) return;
  new IntersectionObserver(es => {
    const vis = es[0].isIntersecting;
    if (vis && !run) { run = true; id = requestAnimationFrame(loop); }
    else if (!vis) { run = false; cancelAnimationFrame(id); }
  }).observe(cv);
}

/* ---------- toast ---------- */
let toastT = 0;
function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('on'), 2600); }

/* ---------- writer mode ---------- */
function setWriter(on) {
  S.writer = on;
  if (!on) S.pass = '';   // writer mode off means the passcode is no longer sent with requests
  const b = $('#writerBtn');
  b.classList.toggle('on', on);
  b.innerHTML = `${icon(on ? 'unlock' : 'lock')}<span class="wt">${on ? 'Writer mode on' : 'Writer mode off'}</span>`;
  b.setAttribute('aria-label', on ? 'Writer mode is on. Turn it off.' : 'Writer mode is off. Turn it on.');
  $('#upLocked').hidden = on;
  $('#upForm').hidden = !on;
  renderView();
  if (S.lastFound && !$('#found').hidden) renderFound(S.lastFound, false);
}
function closePop() { $('#writerPop').hidden = true; $('#writerOnPop').hidden = true; $('#writerBtn').setAttribute('aria-expanded', 'false'); }
function openOnPop() {
  $('#writerOnPop').hidden = false; $('#writerBtn').setAttribute('aria-expanded', 'true');
  $('#inviteNote').textContent = ''; $('#inviteUrl').hidden = true;
  $('[data-act=copy-invite]', $('#writerOnPop')).focus();
}
// A team invite link (/#join=<key>) turns writer mode on in one click. The key is a server secret, so only a
// writer can fetch it; whoever opens the link gets writer mode in that tab, like entering the passcode.
async function copyInvite(btn) {
  const note = $('#inviteNote'), box = $('#inviteUrl');
  if (!LIVE) { note.textContent = "Invite links need Echo's server. Open Echo from its own address."; return; }
  btn.disabled = true;
  try {
    const { key } = await api('GET', '/auth/invite');
    const link = `${location.origin}${location.pathname}#join=${encodeURIComponent(key)}`;
    box.value = link; box.hidden = false;
    let copied = false;
    try { await navigator.clipboard.writeText(link); copied = true; } catch (_) { /* clipboard blocked: the link is shown to copy by hand */ }
    if (!copied) { box.focus(); box.select(); }
    note.textContent = copied ? 'Copied. Paste it in your team chat or email. Anyone with this link can change memory; to cancel every link, change TEAM_INVITE_KEY or the passcode on the server.'
                              : 'Copy the link above and share it in your team chat or email.';
    if (copied) toast('Team invite link copied');
  } catch (e) {
    note.textContent = e.code === 'not_found' ? 'Team invite links are turned off on this server.' : e.message;
  } finally { btn.disabled = false; }
}
// Opened from a team invite link: take the key out of the address bar at once, then use it once Echo is live.
// Runs on page load and on hashchange (the link opened in a tab that already shows Echo does not reload).
function takeJoinKey() {
  const m = location.hash.match(/^#join=([^&]+)/);
  if (!m) return '';
  history.replaceState(null, '', location.pathname + location.search + '#library');
  try { return decodeURIComponent(m[1]); } catch (_) { return ''; }
}
const JOIN_KEY = takeJoinKey();
async function joinFromLink(key = JOIN_KEY) {
  if (!key) return;
  if (!LIVE) { toast('Open the invite link again once Echo is connected.'); return; }
  const err = await unlock(key);
  toast(err ? 'This team invite link no longer works. Ask a teammate for a new one.' : 'Welcome to Echo. Writer mode is on for this tab.');
}
function openPop() { $('#writerPop').hidden = false; $('#writerBtn').setAttribute('aria-expanded', 'true'); $('#passErr').textContent = ''; $('#pass').focus(); }

/* ---------- Library ---------- */
function renderStats() {
  const newCount = S.alerts.filter(a => a.review_status === 'new').length;
  const pend = S.reviews.filter(r => r.review_state === 'pending').length;
  const cells = [
    ['c-tl', 'Documents', S.stats.documents, 'in memory', ''],
    ['c-tr', 'Facts', S.stats.items, 'remembered from them', ''],
    ['c-bl', 'New echoes', newCount, 'waiting in the feed', '#echo'],
    ['c-br', 'Reviews', pend, 'decisions to confirm', '#echo']
  ];
  $('#callouts').innerHTML = cells.map(([c, k, v, d, href]) => {
    const inner = `<span class="k">${k}</span><b class="v">${v}</b><span class="d">${d}</span>`;
    return `<li class="${c}">${href ? `<a href="${href}">${inner}</a>` : `<div>${inner}</div>`}</li>`;
  }).join('');
  const nc = $('#navCount'); nc.textContent = newCount; nc.hidden = !newCount;
  const rc = $('#rvCount'); rc.textContent = pend; rc.classList.toggle('zero', !pend);
}
/* Folders: every document sits in one project folder and one type folder, filed automatically from the
   project and type chosen when it was added. A project folder and a type folder can be combined. */
function folderBtn(kind, value, label, n, on, tone) {
  return `<button class="folder${on ? ' on' : ''}${tone ? ` ${tone}` : ''}" type="button" data-act="folder" data-kind="${kind}" data-v="${esc(value)}" aria-pressed="${on}">${icon('folder')}<span class="fn">${esc(label)}</span><span class="fc">${n}</span></button>`;
}
function renderFilters() {
  const docs = S.docs, count = f => docs.filter(f).length;
  const projects = Array.from(new Set(docs.map(d => d.project))).sort((a, b) => projName(a).localeCompare(projName(b)));
  const types = Object.keys(TYPE_FOLDER).filter(t => docs.some(d => d.source_type === t));
  if (S.fProject && !projects.includes(S.fProject)) S.fProject = '';
  if (S.fType && !types.includes(S.fType)) S.fType = '';
  $('#folders').innerHTML = docs.length ? `
    <div class="fgroup"><span class="flabel">Folders</span>${folderBtn('all', '', 'All documents', docs.length, !S.fProject && !S.fType)}</div>
    <div class="fgroup"><span class="flabel">By project</span>${projects.map(p => folderBtn('project', p, projName(p), count(d => d.project === p), S.fProject === p)).join('')}</div>
    <div class="fgroup"><span class="flabel">By type</span>${types.map(t => folderBtn('type', t, TYPE_FOLDER[t], count(d => d.source_type === t), S.fType === t, `t-${t}`)).join('')}</div>` : '';
}
function folderName() {
  return [S.fProject && projName(S.fProject), S.fType && TYPE_FOLDER[S.fType]].filter(Boolean).join(' · ');
}
function inFolder(d) { return (!S.fProject || d.project === S.fProject) && (!S.fType || d.source_type === S.fType); }

/* Search: as you type, documents are matched by the server's hybrid search (the same one Ask uses, no AI
   call) over their full text, titles and recorded facts. Mock mode matches titles and summaries. */
const SEARCH_STOP = new Set('the a an and or of to in on for with about from by is are was were be what which who how why when do does did we our us you your it this that these those'.split(' '));
function searchTerms(q) {
  const out = [];
  for (const w of q.toLowerCase().match(/[\p{L}\p{N}][\p{L}\p{N}.-]*/gu) || []) {
    if ((w.length >= 3 || /^\d+$/.test(w)) && !SEARCH_STOP.has(w) && !out.includes(w)) out.push(w);
  }
  return out;
}
// The same rough stem as the server, so "timezones" also highlights "timezone".
const stemTerm = t => { for (const s of ['ing', 'ies', 'es', 'ed', 's']) if (t.endsWith(s) && t.length - s.length >= 4) return t.slice(0, -s.length); return t; };
function markTerms(text, terms) {
  let html = esc(text);
  if (!terms.length) return html;
  const re = new RegExp(`(${terms.map(t => esc(t).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi');
  return html.replace(re, '<mark>$1</mark>');
}
let searchT = 0, searchSeq = 0;
function onSearchInput() {
  clearTimeout(searchT);
  searchT = setTimeout(runSearch, 250);
}
async function runSearch() {
  const q = $('#docSearch').value.trim(), seq = ++searchSeq;
  S.q = q.length >= 2 ? q : '';
  if (!S.q) { S.qRes = null; renderDocs(); return; }
  S.qBusy = true; S.qRes = null; S.qErr = ''; renderDocs();   // never show old results under the new words
  let res;
  if (LIVE) {
    try { res = (await api('GET', `/documents/search?q=${encodeURIComponent(S.q)}`)).results; }
    catch (e) { if (seq === searchSeq) { S.qBusy = false; S.qRes = []; S.qErr = e.message; renderDocs(); } return; }
  } else {
    const terms = searchTerms(S.q).map(stemTerm);
    res = S.docs.filter(d => terms.length && terms.every(t => `${d.title} ${d.summary || ''} ${d.project}`.toLowerCase().includes(t)))
      .map(d => ({ document: d, match: 'text', snippet: d.summary || '', facts: [] }));
  }
  if (seq !== searchSeq) return;   // a newer search started meanwhile
  S.qBusy = false; S.qErr = ''; S.qRes = res; renderDocs();
}
function clearSearch() {
  $('#docSearch').value = ''; S.q = ''; S.qRes = null; S.qErr = ''; searchSeq++; renderDocs();
}
function statusHTML(d) {
  if (d.status === 'processing') return '<span class="led amber"></span>Processing';
  if (d.status === 'failed') return '<span class="led red"></span>Failed';
  if (d.discovery_status === 'failed') return '<span class="led amber"></span>Echo check failed';
  return '';
}
const projName = p => (p === 'All' ? 'Company-wide' : p);
function docRowHTML(d, hit, terms) {
  const type = esc(TYPE_LABEL[d.source_type] || d.source_type), st = statusHTML(d);
  const facts = `${d.item_count} fact${d.item_count === 1 ? '' : 's'} remembered`;
  const body = hit
    ? `<b>${markTerms(d.title, terms)}</b>${hit.snippet ? `<span class="snip">${markTerms(hit.snippet, terms)}</span>` : ''}
       ${hit.facts && hit.facts.length ? `<span class="hit-facts">${hit.facts.map(f => `<span class="hit-fact"><i>${esc(FACT_LABEL[f.type] || cap(f.type))}</i>${markTerms(f.title, terms)}</span>`).join('')}</span>` : ''}`
    : `<b>${esc(d.title)}</b><span class="sum">${esc(d.summary || '')}</span>`;
  return `<a class="doc-row${hit ? ' hit' : ''}${d.id === S.newDocId ? ' is-new' : ''}" href="#doc-${esc(d.id)}" title="${esc(d.id)}">
    <span class="dtype t-${esc(d.source_type)}">${type}</span>
    <span class="t">${body}
      <span class="dmeta">${icon('folder')}${esc(projName(d.project))} · ${fmtDate(d.source_date)} · ${facts}</span></span>
    <span class="dright">${d.alert_count ? `<span class="echo-badge"><i class="sdot" aria-hidden="true"></i>${d.alert_count} echo${d.alert_count === 1 ? '' : 'es'}</span>` : ''}${st ? `<span class="status">${st}</span>` : ''}</span></a>`;
}
function renderDocs() {
  const note = $('#searchNote');
  if (!S.docs.length) { note.hidden = true; $('#docList').innerHTML = '<div class="empty"><b>Every great memory starts somewhere.</b><p class="hint">Add a document to start building memory.</p></div>'; return; }
  const where = folderName();
  if (S.q) {   // search results, narrowed to the open folder
    const terms = searchTerms(S.q).map(stemTerm);
    const alive = new Set(S.docs.map(d => d.id));
    const hits = (S.qRes || []).filter(r => alive.has(r.document.id) && inFolder(r.document));
    const clear = `<button class="btn-hud sm" type="button" data-act="search-clear">${icon('x')}Clear search</button>`;
    note.hidden = false;
    note.innerHTML = S.qBusy && !S.qRes ? `<span>Searching for “${esc(S.q)}”…</span>`
      : S.qErr ? `<span>Search failed: ${esc(S.qErr)}</span>${clear}`
      : `<span><b>${hits.length}</b> document${hits.length === 1 ? '' : 's'} match “${esc(S.q)}”${where ? ` in ${esc(where)}` : ''}</span>${clear}`;
    $('#docList').innerHTML = hits.map(r => docRowHTML(r.document, r, terms)).join('')
      || (S.qRes ? `<div class="empty"><b>No documents match “${esc(S.q)}”${where ? ` in ${esc(where)}` : ''}.</b><p class="hint">Try other words${where ? ', open All documents' : ''}, or ask Echo: it reads every document in full.</p>
          <button class="btn-hud" type="button" data-act="search-ask">${icon('chat')}Ask Echo instead</button></div>` : '');
    return;
  }
  note.hidden = true;
  const list = S.docs.filter(inFolder);
  $('#docList').innerHTML = list.map(d => docRowHTML(d)).join('') || `<p class="empty">No documents in ${esc(where || 'this folder')}.</p>`;
}
function setUpMode(mode) {
  S.upMode = mode;
  $$('[data-act="up-mode"]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.mode === mode)));
  $('#pastePane').hidden = mode !== 'paste';
  $('#filePane').hidden = mode !== 'file';
}
function updateUpCount() {
  const n = $('#upText').value.length, c = $('#upCount');
  c.textContent = `${n.toLocaleString('en-US')} / 20,000`;
  c.classList.toggle('over', n > 20000);
}
let elapsedT = 0;
function startElapsed() {
  const t0 = Date.now(), el = $('#upElapsed');
  const tick = () => { const s = Math.floor((Date.now() - t0) / 1000); el.textContent = `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; };
  tick(); elapsedT = setInterval(tick, 1000);
}
function summaryOf(d) {
  const keys = ['id', 'title', 'source_type', 'project', 'source_date', 'ingested_at', 'status', 'discovery_status', 'summary', 'item_count', 'alert_count'];
  const o = {}; keys.forEach(k => { o[k] = d[k]; }); return o;
}
async function submitUpload(e) {
  e.preventDefault(); if (S.busy) return;
  const title = $('#upTitle').value.trim(), text = $('#upText').value, file = $('#upFile').files[0];
  const errs = [];
  if (S.upMode === 'paste') {
    if (!text.trim()) errs.push('Paste some text first.');
    else if (text.length > 20000) errs.push(`The text is ${text.length.toLocaleString('en-US')} characters. The limit is 20,000.`);
  } else if (!file) errs.push('Choose a file.');
  else {
    if (!/\.(pdf|txt|md|markdown|eml|vtt|srt)$/i.test(file.name)) errs.push('Use a PDF, TXT, Markdown, .eml, .vtt or .srt file.');
    if (file.size > 200 * 1024 * 1024) errs.push('This file is larger than 200 MB.');
  }
  const viaConnector = S.upMode === 'file' && file && CONNECTOR_FILE.test(file.name);   // title and type come from the file
  if (!title && !viaConnector) errs.push('Add a title.');
  if (!$('#upType').value && !viaConnector) errs.push('Choose a source type.');
  if (!$('#upProject').value) errs.push('Choose a project.');
  $('#upErr').textContent = errs.join(' ');
  if (errs.length) return;
  if (LIVE) return liveUpload(title, text, file);
  const isDemo = S.upMode === 'paste' && norm(text) === norm(L1.document.source_text);
  S.busy = true; $('#upSubmit').disabled = true; $('#upForm').classList.add('busy');
  $('#upWorking').hidden = false; $('#found').hidden = true;
  setCore('working'); startElapsed();
  await wait(reduce ? 500 : 3600);
  clearInterval(elapsedT);
  S.busy = false; $('#upSubmit').disabled = false; $('#upForm').classList.remove('busy'); $('#upWorking').hidden = true;
  if (isDemo && S.uploadedL1) {
    $('#upErr').textContent = `This text is already in memory as ${L1.document.id}, “${L1.document.title}”.`;
    setCore('quiet'); return;
  }
  if (isDemo) {
    const r = clone(L1);
    S.uploadedL1 = true; S.newDocId = r.document.id;
    S.docs.unshift(summaryOf(r.document));
    S.stats.documents += 1; S.stats.items += r.document.item_count;
    r.alerts.forEach(a => { if (!S.alerts.some(x => x.id === a.id)) S.alerts.unshift(clone(a)); });
    renderStats(); renderDocs();
    $('#upForm').reset(); updateUpCount(); $('#fileName').textContent = '';
    renderFound(r, true);
    setCore(r.alerts.length ? 'found' : 'quiet');
  } else {
    S.lastFound = null;
    const f = $('#found');
    f.innerHTML = `<div class="frame pad calm"><div data-core="work"></div><div><p class="eyebrow">Mock mode</p><p class="hint">Mock mode only has a response for the demo ticket. With the live API, “${esc(title)}” would be read, saved and checked against memory the same way.</p></div></div>`;
    mountCores(f); f.hidden = false; setCore('quiet');
  }
  $('#found').scrollIntoView({ behavior: smooth, block: 'start' });
}
async function liveUpload(title, text, file) {
  const fd = new FormData(), viaConnector = S.upMode === 'file' && CONNECTOR_FILE.test(file.name);
  if (title || !viaConnector) fd.append('title', title);
  if (!viaConnector) fd.append('source_type', $('#upType').value);
  fd.append('project', $('#upProject').value);
  if ($('#upDate').value) fd.append('source_date', $('#upDate').value);
  if (S.upMode === 'paste') fd.append('text', text); else fd.append('file', file);
  const path = viaConnector ? '/connectors/import' : '/documents';
  S.busy = true; $('#upSubmit').disabled = true; $('#upForm').classList.add('busy');
  $('#upWorking').hidden = false; $('#found').hidden = true;
  setCore('working'); startElapsed();
  try {
    const r = await api('POST', path, fd, { form: true, timeout: 180000 });
    S.newDocId = r.document.id;
    await loadAll();
    S.details[r.document.id] = r.document;
    renderStats(); renderDocs();
    $('#upForm').reset(); updateUpCount(); $('#fileName').textContent = '';
    renderFound(r, true);
    setCore(r.alerts.length ? 'found' : 'quiet');
    $('#found').scrollIntoView({ behavior: smooth, block: 'start' });
  } catch (e) {
    setCore('error');
    const existing = e.code === 'duplicate' && e.details && e.details.existing_document_id;
    if (existing) $('#upErr').innerHTML = `This text is already in memory as <a href="#doc-${esc(existing)}">${esc(existing)}</a>.`;
    else apiFail(e, $('#upErr'));
  } finally {
    clearInterval(elapsedT);
    S.busy = false; $('#upSubmit').disabled = false; $('#upForm').classList.remove('busy'); $('#upWorking').hidden = true;
  }
}
function renderFound(r, fresh) {
  S.lastFound = r;
  const f = $('#found'), n = r.alerts.length, tm = r.timings_ms, d = r.document;
  const warn = r.warnings.length ? `<ul class="gapl">${r.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : '';
  const retry = d.discovery_status === 'failed' ? `<button class="btn-hud" type="button" data-act="retry-echo" data-id="${esc(d.id)}">${icon('retry')}Retry Echo check</button>` : '';
  const head = n
    ? `<p class="eyebrow spectral">Echo found something</p><h2>${n === 1 ? '1 echo' : n + ' echoes'} from memory for <q>${esc(d.title)}</q></h2>`
    : `<p class="eyebrow">Saved to memory</p><h2>No related knowledge found for <q>${esc(d.title)}</q></h2>`;
  f.innerHTML = `<div class="found-head"><div data-core="found"></div><div>${head}
    <p class="hud"><span>${esc(d.id)}</span><span>Parse ${secs(tm.parse)}</span><span>Extract ${secs(tm.extract)}</span><span>Embed ${secs(tm.embed)}</span><span>Discover ${secs(tm.discover)}</span><span>${d.item_count} item${d.item_count === 1 ? '' : 's'} extracted</span></p>${warn}${retry}</div></div>
    <div class="found-cards">${r.alerts.map(a => alertCard(S.alerts.find(x => x.id === a.id) || a, { fresh })).join('')}</div>`;
  mountCores(f);
  if (fresh) { const c = $('.core', f); if (c) c.dataset.state = 'found'; }
  f.hidden = false;
}

/* ---------- Echo card ---------- */
// Generated text names documents by id ("doc_1f94a56f43be"); readers see the title instead.
const withTitles = s => String(s || '').replace(/\bdoc_[0-9a-f]{12}\b/g, id => { const d = S.docs.find(x => x.id === id); return d ? `“${d.title}”` : id; });
// "From project Orion · 3 months earlier": how far away (project) and how long ago (time) the past knowledge was written.
function forgotTag(a) {
  const p = a.prior, td = a.trigger.document_id && S.docs.find(d => d.id === a.trigger.document_id);
  if (!td) return '';
  const bits = [];
  if (td.project && p.project && td.project !== p.project) bits.push('From project ' + p.project);
  const days = td.source_date && p.source_date ? (new Date(td.source_date) - new Date(p.source_date)) / 864e5 : NaN;
  if (days >= 1) bits.push(days < 45 ? `${Math.round(days)} day${Math.round(days) === 1 ? '' : 's'} earlier` : `${Math.round(days / 30.4)} months earlier`);
  return bits.join(' · ');
}
const memChip = s => s && s !== 'none' ? `<span class="state ${esc(s)}">${esc(MEM[s] || cap(s))}</span>` : '';
const apprChip = s => s && s !== 'unknown' ? `<span class="state ${esc(s)}">${esc(cap(s))}</span>` : '';
function alertCard(a, o = {}) {
  const k = KIND[a.kind] || KIND.related_lesson, p = a.prior, t = a.trigger, isDraft = a.id === null;
  const tp = t.document_id ? docProject(t.document_id) : 'Draft';
  const route = tp ? `${esc(tp)} <span aria-hidden="true">←</span><span class="sr">, surfaced from</span> ${esc(p.project)}` : esc(p.project);
  const acts = [];
  if (a.review_status && a.review_status !== 'new') acts.push(`<span class="tag-st">${a.review_status === 'useful' ? 'Marked useful' : 'Dismissed'}</span>`);
  if (!isDraft && a.review_status === 'new') {
    if (S.writer) acts.push(`<button class="btn-hud" type="button" data-act="useful" data-id="${esc(a.id)}">${icon('check')}Useful</button><button class="btn-hud" type="button" data-act="dismiss" data-id="${esc(a.id)}">${icon('x')}Dismiss</button>`);
    else acts.push('<span class="hint">Turn on writer mode to mark this useful or dismiss it.</span>');
  }
  acts.push('<span class="spacer"></span>');
  const topic = topicOf(p.id);
  if (topic) acts.push(`<button class="btn-hud" type="button" data-act="history" data-topic="${esc(topic.topic_key)}">${icon('clock')}Decision history</button>`);
  if (a.review_link_id) acts.push(`<button class="btn-hud" type="button" data-act="open-review" data-id="${esc(a.review_link_id)}">${icon('flag')}Open review</button>`);
  acts.push(`<a class="btn-hud" href="#doc-${esc(p.document_id)}" data-act="open-src" data-doc="${esc(p.document_id)}" data-quote="${esc(p.quote.text)}">${icon('doc')}Open source</a>`);
  const trigFoot = t.document_id
    ? `<a href="#doc-${esc(t.document_id)}" data-act="open-src" data-doc="${esc(t.document_id)}" data-quote="${esc(t.quote.text)}">${esc(t.document_id)} · ${esc(t.document_title)}</a>`
    : 'Your draft (not saved)';
  const assumptions = a.assumptions.length
    ? `<ul class="assume">${a.assumptions.map(s => { const m = ASSUME[s.status] || ASSUME.unknown; return `<li><span class="st-badge st-${esc(s.status)}">${icon(m.icon)}${m.label}</span><span>${esc(s.assumption)}</span>${s.evidence ? `<em>${esc(s.evidence)}</em>` : ''}</li>`; }).join('')}</ul>`
    : '<p class="hint">No assumptions were recorded for this decision.</p>';
  return `<article class="echo-card${o.fresh ? ' fresh' : ''}"${a.id ? ` id="al-${esc(a.id)}"` : ''} aria-label="${esc(k.label)}: ${esc(p.title)}">
    <div class="ec-sweep" aria-hidden="true"></div>
    <header class="ec-head"${a.id ? ` title="${esc(a.id)}"` : ''}>
      <span class="kind k-${esc(a.kind)}">${icon(k.icon)}${k.label}</span>
      ${a.strength === 'strong' ? '' : '<span class="strength weak">Needs review</span>'}
      <span class="route">${route}</span>
      ${forgotTag(a) ? `<span class="forgot-age" title="Forgotten knowledge: written earlier, often in another project">${icon('clock')}${esc(forgotTag(a))}</span>` : ''}
      ${isDraft ? '<span class="ec-meta">Draft check · not saved</span>' : ''}
    </header>
    <h3 class="ec-title">${esc(p.title)}</h3>
    <p class="ec-why">${esc(withTitles(a.why_relevant))}</p>
    <details class="ec-more"${o.fresh ? ' open' : ''}>
    <summary>Show evidence, what still applies and what to check</summary>
    <div class="ec-grid">
      <section class="ec-part"><h4><span class="n">01</span>Past knowledge</h4>
        <p>${esc(p.statement)}</p>
        <blockquote class="evidence"><p>${esc(p.quote.text)}</p><footer>${esc(p.document_id)} · ${esc(p.document_title)} · ${fmtDate(p.source_date)}${p.quote.locator ? ' · ' + esc(p.quote.locator) : ''}</footer></blockquote>
        <div class="chips">${memChip(p.memory_state)}${apprChip(p.approval_state)}</div>
      </section>
      <section class="ec-part"><h4><span class="n">02</span>Why it matters now<span class="gen">Generated</span></h4>
        <p>${esc(withTitles(a.why_relevant))}</p>
        <blockquote class="evidence"><p>${esc(t.quote.text)}</p><footer>${trigFoot}</footer></blockquote>
      </section>
    </div>
    <section class="ec-part ec-applies"><h4><span class="n">03</span>Still applies?<span class="scope ${esc(a.scope_match)}">${SCOPE[a.scope_match] || 'Scope unclear'}</span></h4>${assumptions}</section>
    <section class="ec-part ec-check"><h4><span class="n">04</span>Suggested check<span class="advice">Advice, not fact</span></h4><p>${esc(withTitles(a.next_check))}</p></section>
    </details>
    <footer class="ec-actions">${acts.join('')}</footer>
  </article>`;
}
async function markAlert(id, act) {
  const a = S.alerts.find(x => x.id === id); if (!a) return;
  const status = act === 'useful' ? 'useful' : 'dismissed';
  if (LIVE) {
    try { Object.assign(a, await api('PATCH', '/alerts/' + encPath(id), { review_status: status })); }
    catch (e) {
      // The page is older than memory: the echo went with its document (deleted in another tab or by a script).
      if (e.code === 'not_found') {
        await loadAll().catch(() => {});
        renderStats(); renderView();
        toast('That echo is no longer in memory: its document was deleted. The list is refreshed.');
        return;
      }
      apiFail(e); return;
    }
  } else a.review_status = status;
  renderStats(); renderView();
  if (S.lastFound && !$('#found').hidden) renderFound(S.lastFound, false);
  toast(act === 'useful' ? 'Marked useful' : 'Dismissed');
}

/* ---------- Echo page ---------- */
const EMPTY_TAB = { new: 'No new echoes. Echo checks every upload against memory and puts anything related here.', useful: 'Nothing marked useful yet.', dismissed: 'Nothing dismissed.', all: 'No echoes yet.' };
function renderEcho() {
  const counts = { new: 0, useful: 0, dismissed: 0 };
  S.alerts.forEach(a => { counts[a.review_status] = (counts[a.review_status] || 0) + 1; });
  $('#tabs').innerHTML = [['new', 'New'], ['useful', 'Useful'], ['dismissed', 'Dismissed'], ['all', 'All']].map(([k, l]) =>
    `<button class="tab" type="button" role="tab" data-act="tab" data-tab="${k}" aria-selected="${S.tab === k}">${l}<span class="c">${k === 'all' ? S.alerts.length : counts[k] || 0}</span></button>`).join('');
  const list = S.alerts.filter(a => S.tab === 'all' || a.review_status === S.tab);
  $('#alertList').innerHTML = list.length ? list.map(a => alertCard(a)).join('') : `<div class="frame pad"><p class="hint">${EMPTY_TAB[S.tab]}</p></div>`;
  renderReviews(); renderGaps(); renderHistory();
}
function renderReviews() {
  $('#reviewList').innerHTML = S.reviews.map(r => {
    const id = esc(r.link_id), done = r.review_state !== 'pending';
    const item = (it, lb, cls) => `<div class="rv-item${cls}"><span class="lb">${lb}</span><b>${esc(it.title)}</b><a href="#doc-${esc(it.document_id)}">${esc(it.document_id)} · ${esc(it.document_title)} · ${fmtDate(it.source_date)}</a></div>`;
    const body = done
      ? `<p class="rv-done">${esc(ACTION_LABEL[r.action] || 'Reviewed')} by ${esc(r.reviewer)}: “${esc(r.reason)}”</p>`
      : S.writer
        ? `<div class="rv-form"><label for="rr-${id}">Reason</label><textarea id="rr-${id}" rows="2" placeholder="Why you decided this"></textarea><label for="rn-${id}">Your name</label><input id="rn-${id}" type="text" placeholder="Reviewer"><p class="form-err" role="alert"></p>
           <div class="rv-actions"><button class="btn-hud" type="button" data-act="review" data-id="${id}" data-action="keep_current">Keep current decision</button><button class="btn-hud" type="button" data-act="review" data-id="${id}" data-action="confirm_supersede">Confirm newer replaces it</button><button class="btn-hud" type="button" data-act="review" data-id="${id}" data-action="not_related">Not related</button></div></div>`
        : '<p class="hint">Turn on writer mode to review this.</p>';
    return `<article class="review" id="rv-${id}"><header class="rv-h"><span>${esc(REL[r.relation] || r.relation)}</span><span class="state ${done ? esc(r.review_state) : 'pending'}">${done ? esc(RS[r.review_state] || r.review_state) : 'Pending'}</span></header>
      <div class="rv-pair">${item(r.old_item, 'Memory holds' + (r.old_item.memory_state === 'current' ? ' · current' : ''), '')}${item(r.new_item, 'Newer source says', ' new')}</div>
      ${r.explanation ? `<p class="rv-x">${esc(r.explanation)}</p>` : ''}${body}</article>`;
  }).join('') || '<p class="hint">No reviews waiting.</p>';
}
async function doReview(b) {
  const id = b.dataset.id, card = document.getElementById('rv-' + id), r = S.reviews.find(x => x.link_id === id);
  if (!card || !r) return;
  const reason = $('textarea', card).value.trim(), reviewer = $('input', card).value.trim();
  if (!reason || !reviewer) { $('.form-err', card).textContent = 'Add a reason and your name first.'; return; }
  if (LIVE) {
    $$('button', card).forEach(x => { x.disabled = true; });
    try {
      const out = await api('POST', '/reviews/' + encPath(id), { action: b.dataset.action, reason, reviewer });
      Object.assign(r, out, { action: b.dataset.action, live: true });
      await loadAll();
      renderView();
      toast('Review saved. Memory updated.');
    } catch (e) { $$('button', card).forEach(x => { x.disabled = false; }); apiFail(e, $('.form-err', card)); }
    return;
  }
  r.action = b.dataset.action; r.review_state = r.action === 'not_related' ? 'dismissed' : 'confirmed';
  r.reason = reason; r.reviewer = reviewer; r.reviewed_at = new Date().toISOString();
  renderStats(); renderReviews(); renderHistory();
  toast('Review saved. Memory states refresh from the server.');
}
const GAPS_SHOWN = 5;
function renderGaps() {
  const shown = S.allGaps ? S.gaps : S.gaps.slice(0, GAPS_SHOWN);
  $('#gapList').innerHTML = shown.map(g => `<li><b>${esc(g.question)}</b><span>Asked ${g.count}× · last ${fmtStamp(g.last_asked_at)}</span></li>`).join('')
    || '<li><span>No unanswered questions yet.</span></li>';
  const more = S.gaps.length - GAPS_SHOWN;
  if (more > 0) $('#gapList').insertAdjacentHTML('beforeend', `<li class="gap-more"><button class="btn-ghost sm" type="button" data-act="gaps-all">${S.allGaps ? 'Show fewer' : `Show all ${S.gaps.length}`}</button></li>`);
}
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
function renderHistory() {
  if (!TOPIC) { $('#history').innerHTML = '<header class="sec-h"><div><p class="eyebrow">Decision history</p><h2>No decision history yet</h2></div></header>'; return; }
  const titles = {}; TOPIC.timeline.forEach(e => { titles[e.item.id] = e.item.title; });
  const rv = {}; S.reviews.forEach(r => { rv[r.link_id] = r; });
  // Oldest first, by the date each source was written (the effective date can be a future target, which misorders the story).
  const when = it => it.source_date || it.effective_date || '';
  const entries = TOPIC.timeline.map((e, i) => ({ e, i }))
    .sort((a, b) => when(a.e.item).localeCompare(when(b.e.item)) || a.i - b.i).map(x => x.e);
  const n = st => entries.filter(e => e.item.memory_state === st).length;
  const sum = [plural(entries.length, 'entry', 'entries'), n('current') && `${n('current')} current`,
    n('superseded') && `${n('superseded')} superseded`, n('pending_review') && `${n('pending_review')} pending review`].filter(Boolean).join(' · ');
  const nodes = entries.map(e => {
    const it = e.item, st = it.memory_state, stCls = st === 'none' ? it.approval_state : st;
    const label = st !== 'none' ? MEM[st] : cap(it.approval_state);
    const eff = it.effective_date && it.effective_date !== when(it) ? `<span class="tl-eff">Effective ${fmtDate(it.effective_date)}</span>` : '';
    const links = e.links.map(l => {
      const out = l.src_item_id === it.id, otherId = out ? l.dst_item_id : l.src_item_id;
      const r = rv[l.id], rs = r ? r.review_state : l.review_state, who = r && r.reviewer ? r.reviewer : l.reviewer;
      return `<li><span class="rel">${esc((out ? REL_OUT : REL_IN)[l.relation] || l.relation)}</span><span class="tl-other">${esc(titles[otherId] || otherId)}</span><span class="state ${esc(rs)}">${esc(RS[rs] || rs)}${who && rs === 'confirmed' ? ' · ' + esc(who) : ''}</span></li>`;
    }).join('');
    return `<li class="tl-e st-${esc(st)}">
      <div class="tl-when"><time datetime="${esc(when(it))}">${fmtDate(when(it))}</time>${eff}</div>
      <span class="dot" aria-hidden="true"></span>
      <article class="tl-card">
        <header class="tl-top"><span class="state ${esc(stCls)}">${esc(label)}</span><a class="tl-src" href="#doc-${esc(it.document_id)}" title="${esc(it.document_id)} · ${esc(it.document_title)}">${icon('doc')}<span>${esc(it.document_title)}</span></a></header>
        <h3>${esc(it.title)}</h3><p class="tl-stmt">${esc(it.statement)}</p>${links ? `<ul class="tl-links">${links}</ul>` : ''}
      </article></li>`;
  }).join('');
  const topics = allTopics().slice().sort((a, b) => a.label.localeCompare(b.label));
  const pick = topics.length > 1 ? `<select class="fsel" id="topicSel" aria-label="Choose a topic">${topics.map(t =>
    `<option value="${esc(t.topic_key)}"${t.topic_key === TOPIC.topic_key ? ' selected' : ''}>${esc(t.label)} (${t.timeline.length})</option>`).join('')}</select>` : '';
  $('#history').innerHTML = `<header class="sec-h"><div><p class="eyebrow">Decision history</p><h2>${esc(TOPIC.label)}</h2></div>
    <p class="sec-note">Oldest first, by the date each source was written. Only a person can mark a decision as replaced; Echo never does it on its own.</p></header>
    <div class="tl-bar">${pick}<p class="tl-sum">${esc(TOPIC.project || 'All projects')} · ${sum}</p></div><ol class="tl">${nodes}</ol>`;
}
async function submitDraft(e) {
  e.preventDefault();
  const txt = $('#draft').value.trim(), out = $('#draftResult');
  const limit = LIVE ? 5000 : 20000;
  if (!txt) { out.innerHTML = '<div class="frame pad"><p class="form-err">Paste a draft first.</p></div>'; return; }
  if (txt.length > limit) { out.innerHTML = `<div class="frame pad"><p class="form-err">Drafts can be up to ${limit.toLocaleString('en-US')} characters.</p></div>`; return; }
  out.innerHTML = '<div class="frame pad"><div class="scanner" aria-hidden="true"><i></i></div><p class="hint" style="margin-top:14px">Checking your draft against memory. Nothing is saved.</p></div>';
  if (LIVE) {
    if (!S.writer) { out.innerHTML = '<div class="frame pad"><p class="hint">Turn on writer mode to run Draft Check.</p></div>'; return; }
    try {
      const ms = (await api('POST', '/echo-check', { text: txt })).matches;
      out.innerHTML = ms.length
        ? `<p class="hud"><span>${ms.length} match${ms.length === 1 ? '' : 'es'}</span><span>Not saved</span></p>` + ms.map(m => alertCard(m, { fresh: true })).join('')
        : '<div class="frame pad"><p class="hint">Nothing in memory bears on this draft. Nothing was saved.</p></div>';
    } catch (err) { out.innerHTML = `<div class="frame pad"><p class="form-err">${esc(err.message)}</p></div>`; if (err.code === 'unauthorized') apiFail(err); }
    return;
  }
  await wait(reduce ? 300 : 1500);
  if (norm(txt) === norm(DEMO_DRAFT)) {
    const ms = clone(M['echo-check.C2'].matches);
    out.innerHTML = `<p class="hud"><span>${ms.length} match${ms.length === 1 ? '' : 'es'}</span><span>Not saved</span></p>` + ms.map(m => alertCard(m, { fresh: true })).join('');
  } else {
    out.innerHTML = '<div class="frame pad"><p class="hint">Mock mode has a result only for the demo draft. With the live API, any text is checked the same way and nothing is stored.</p></div>';
  }
}

/* ---------- Ask ---------- */
function renderThread() {
  const has = S.thread.length > 0;
  $('#askHead').classList.toggle('compact', has);
  $('#newConv').hidden = !has;
  $('#thread').innerHTML = S.thread.map((t, i) => t.role === 'user'
    ? `<div class="turn-q"><span class="who">You</span><p>${esc(t.q)}</p>${t.file ? `<span class="att">${icon('clip')}${esc(t.file.name)} · ${fmtSize(t.file.size)}</span>` : ''}${t.ctx ? `<span class="att" title="Asked while reading this document">${icon('doc')}About ${esc(t.ctx.title)}</span>` : ''}</div>`
    : t.role === 'action' ? actionHTML(t, i) : answerHTML(t, i)).join('') +
    (S.asking ? '<div class="answer"><p class="hud"><span class="st">Searching memory</span></p><div class="scanner" aria-hidden="true"><i></i></div></div>' : '');
  tickRetry(); paintDrawer();
}
// The reply: lead sentences as paragraphs, "- " lines as a point list.
function replyHTML(text) {
  const out = []; let pts = [];
  const flush = () => { if (pts.length) { out.push(`<ul class="reply-pts">${pts.map(p => `<li>${esc(p)}</li>`).join('')}</ul>`); pts = []; } };
  for (const line of String(text).split('\n')) {
    const m = line.match(/^- (.+)$/);
    if (m) pts.push(m[1]); else if (line.trim()) { flush(); out.push(`<p class="reply">${esc(line)}</p>`); }
  }
  flush();
  return `<div class="reply-wrap">${out.join('')}</div>`;
}
function answerHTML(t, i) {
  if (t.err) {
    return `<div class="answer err"><p class="hud"><span class="st">${esc(cap(t.err.code))}</span></p><p>${esc(t.err.message)}</p>
      <button class="btn-hud" type="button" data-act="retry" data-i="${i}" data-until="${t.until}">${icon('retry')}Retry<span class="retry-n"></span></button></div>`;
  }
  const r = t.res;
  const read = r.documents_read ? (r.memory_scope === 'full_text' ? `Read all ${r.documents_read} documents` : `Checked ${r.documents_read} documents`) : '';
  const hud = `<p class="hud" title="Run ${esc(r.run_id)}"><span class="st">${ANSWER[r.status] || cap(r.status)}</span>${read ? `<span>${read}</span>` : ''}<span>${secs(r.latency_ms)}</span></p>`;
  const gaps = r.gaps.length ? `<ul class="gapl">${r.gaps.map(g => `<li>${esc(g)}</li>`).join('')}</ul>` : '';
  if (r.status === 'not_found') {
    return `<div class="answer nf">${hud}<h3>Memory doesn't have this yet.</h3>${gaps}<p class="hint" style="margin-top:12px">Echo only answers from what is in memory, so it won't guess. If you have a document that covers this, attach it with the paperclip below to add it. The question is also listed under Unanswered questions on the Echo page.</p></div>`;
  }
  const sq = r.standalone_question && norm(r.standalone_question) !== norm(t.q) ? `<p class="sq"><span class="mono">Understood as</span>${esc(r.standalone_question)}</p>` : '';
  const reply = r.answer ? replyHTML(r.answer) : '';
  const open = !r.answer || t.open;   // with a written answer, the point-by-point evidence is one click away
  const claims = open ? `<ol class="claims">${r.claims.map((c, ci) => {
    const sel = S.sel && S.sel.t === i && S.sel.ci === ci;
    return `<li class="claim${sel ? ' sel' : ''}">${esc(c.text)}${c.evidence.map(e => `<button class="chip" type="button" data-act="src" data-t="${i}" data-ci="${ci}" data-ref="${esc(e.ref)}" aria-pressed="${!!(sel && S.sel.ref === e.ref)}" aria-label="Show source ${esc(e.ref)}">${esc(e.ref)}</button>`).join('')}</li>`;
  }).join('')}</ol>` : '';
  const n = r.claims.length;
  const toggle = r.answer ? `<button class="pts-toggle" type="button" data-act="pts" data-i="${i}" aria-expanded="${open}">${open ? '− Hide the evidence' : `+ Show the evidence: ${n} quoted point${n === 1 ? '' : 's'}`}</button>` : '';
  const srcs = r.sources.map(s => `<button class="src-btn" type="button" data-act="src" data-t="${i}" data-ref="${esc(s.ref)}"><span class="chip as">${esc(s.ref)}</span>${esc(s.document_title)}${s.label ? `<span class="state ${esc(s.label)}">${esc(SRC_LABEL[s.label] || s.label)}</span>` : ''}</button>`).join('');
  return `<article class="answer st-${esc(r.status)}">${hud}${sq}${reply}${toggle}${claims}${gaps}<div class="srcs"><span class="srcs-h">Sources</span>${srcs}</div>${forgottenHTML(r.forgotten)}</article>`;
}
// Forgotten Knowledge Discovery inside Ask: past knowledge connected to the cited documents, asked for or not.
function forgottenHTML(list) {
  if (!list || !list.length) return '';
  return `<section class="forgot-box" aria-label="Connected past knowledge"><p class="forgot-h">${icon('clock')}You may have forgotten</p>${list.map(a => {
    const k = KIND[a.kind] || KIND.related_lesson, p = a.prior;
    const age = forgotTag(a);
    return `<div class="forgot-item"><p class="forgot-top"><span class="kind k-${esc(a.kind)}">${icon(k.icon)}${k.label}</span>${age ? `<span class="forgot-age">${esc(age)}</span>` : ''}</p>
      <p class="forgot-title">${esc(p.title)}</p><p class="forgot-why">${esc(withTitles(a.why_relevant))}</p>
      <a class="forgot-src" href="#doc-${esc(p.document_id)}" data-act="open-src" data-doc="${esc(p.document_id)}" data-quote="${esc(p.quote.text)}">${icon('doc')}${esc(p.document_title)} · ${esc(p.project)} · ${fmtDate(p.source_date)}</a></div>`;
  }).join('')}</section>`;
}
function renderEvidence() {
  const el = $('#evidence');
  const t = S.sel && S.thread[S.sel.t], r = t && t.res;
  const src = r && r.sources.find(s => s.ref === S.sel.ref);
  if (!src) {
    el.innerHTML = '<p class="eyebrow">Evidence</p><h3>Every claim points to its source.</h3><p class="hint">Select a source tag such as <span class="chip as">S1</span> to see the exact words a claim came from.</p>';
    return;
  }
  const claim = S.sel.ci != null ? r.claims[S.sel.ci] : null;
  const ev = claim ? claim.evidence.find(e => e.ref === S.sel.ref) : null;
  el.innerHTML = `<p class="eyebrow">Source ${esc(src.ref)}</p><h3>${esc(src.document_title)}</h3>
    <p class="meta">${esc(src.document_id)} · ${esc(TYPE_LABEL[src.source_type] || src.source_type)} · ${esc(src.project)} · ${fmtDate(src.source_date)}</p>
    ${src.label ? `<span class="state ${esc(src.label)}">${esc(SRC_LABEL[src.label] || src.label)}</span>` : ''}
    ${claim ? `<p class="lbl">Claim</p><p class="ev-claim">${esc(claim.text)}</p>` : ''}
    ${ev ? `<p class="lbl">Exact quote</p><blockquote class="evidence"><p>${esc(ev.quote.text)}</p>${ev.quote.locator ? `<footer>${esc(ev.quote.locator)}</footer>` : ''}</blockquote>` : ''}
    <p class="lbl">Excerpt</p><p class="ev-ex">${esc(src.excerpt)}</p>
    <a class="btn-ghost sm" href="#doc-${esc(src.document_id)}" data-act="open-src" data-doc="${esc(src.document_id)}" data-quote="${esc(ev ? ev.quote.text : '')}">${icon('doc')}Open full document</a>`;
}
function selectSource(tIdx, ciRaw, ref) {
  const r = S.thread[tIdx] && S.thread[tIdx].res; if (!r) return;
  let ci = ciRaw === undefined ? null : Number(ciRaw);
  if (ci === null) { const found = r.claims.findIndex(c => c.evidence.some(e => e.ref === ref)); ci = found >= 0 ? found : null; }
  S.sel = { t: tIdx, ci, ref };
  renderThread(); renderEvidence();
  if (window.innerWidth <= 1040) $('#evidence').scrollIntoView({ behavior: smooth, block: 'start' });
}
function updateQCount() { const n = $('#q').value.length; $('#qCount').textContent = `${n} / 500`; }
function growQ() { const q = $('#q'); q.style.height = 'auto'; q.style.height = Math.min(q.scrollHeight, 160) + 'px'; }
async function ask(raw, docCtx) {   // docCtx: the document "this" means, when not the page being read
  const q = String(raw || '').trim(), err = $('#askErr');
  if (!q || S.asking) return;
  if (q.length > 500) { err.textContent = 'Questions can be up to 500 characters.'; return; }
  err.textContent = '';
  const page = docCtx || pageContext(), ctx = page && DEICTIC.test(q) ? page : null;
  S.thread.push({ role: 'user', q, ctx }); S.asking = true;
  $('#q').value = ''; updateQCount(); growQ(); $('#askSend').disabled = true;
  renderThread(); setCore('working');
  if (LIVE) {
    const history = S.thread.slice(0, -1).filter(t => t.role !== 'action' && !t.file).slice(-6)
      .map(t => t.role === 'user' ? { role: 'user', content: t.ctx ? `${t.q} (about the document “${t.ctx.title}”)` : t.q } : { role: 'assistant', content: t.res ? (t.res.answer || t.res.claims.map(c => c.text).join(' ')) : '' })
      .filter(t => t.content).slice(ctx ? -4 : -6).concat(contextTurns(ctx));
    try {
      const res = await api('POST', '/ask', { question: q, history });
      S.thread.push({ role: 'assistant', q, res });
      setCore(res.status === 'not_found' ? 'quiet' : 'found');
      if (res.claims.length && window.innerWidth > 1040) S.sel = { t: S.thread.length - 1, ci: 0, ref: res.claims[0].evidence[0].ref };
      if (res.status === 'not_found') api('GET', '/gaps').then(g => { S.gaps = g.gaps; }).catch(() => {});
    } catch (e) {
      S.thread.push({ role: 'assistant', q, err: { code: e.code, message: e.message }, until: Date.now() + (e.retry_after_s || 0) * 1000 });
      setCore('error');
    }
    S.asking = false; $('#askSend').disabled = false;
    renderThread(); renderEvidence(); showUsage();
    const lastLive = $('#thread').lastElementChild; if (lastLive) lastLive.scrollIntoView({ behavior: smooth, block: 'nearest' });
    return;
  }
  await wait(reduce ? 250 : 1500);
  S.asking = false; $('#askSend').disabled = false;
  const res = /postgres|tracking event|mongo/i.test(q) ? clone(M['ask.answered']) : clone(M['ask.not_found']);
  S.thread.push({ role: 'assistant', q, res });
  setCore(res.status === 'not_found' ? 'quiet' : 'found');
  if (res.claims.length && window.innerWidth > 1040) S.sel = { t: S.thread.length - 1, ci: 0, ref: res.claims[0].evidence[0].ref };
  renderThread(); renderEvidence();
  const last = $('#thread').lastElementChild; if (last) last.scrollIntoView({ behavior: smooth, block: 'nearest' });
}
function tickRetry() {
  $$('[data-act="retry"]').forEach(b => {
    const left = Math.ceil((Number(b.dataset.until) - Date.now()) / 1000);
    b.disabled = left > 0;
    $('.retry-n', b).textContent = left > 0 ? ` in ${left} s` : '';
  });
  $$('[data-since]').forEach(el => { el.textContent = `${Math.floor((Date.now() - Number(el.dataset.since)) / 1000)} s`; });
}
setInterval(tickRetry, 1000);
function retryAsk(i) {
  const t = S.thread[i]; if (!t) return;
  S.thread.splice(i - 1, 2);
  if (S.sel && S.sel.t >= i - 1) S.sel = null;
  ask(t.q);
}

/* ---------- chat actions: turn on writer mode and add files to memory from the Ask chat ----------
   A file attached in the composer becomes an "upload" card in the thread. Without writer mode the card
   first asks for the passcode (checked by POST /api/auth/check, kept in memory for this tab only and never
   put in the thread). Then it shows the suggested title, type and project, and uploads through the same
   endpoints as the Library form. A question typed with the file is answered once the file is in memory. */
const CHAT_FILE = /\.(pdf|txt|md|markdown|eml|vtt|srt)$/i;
const SAYS_WRITER_ON = /^(please\s+)?(turn on|switch on|enable|unlock|activate|start|enter|go into)\b.{0,20}\b(writ(er|e|ing)|edit(ing)?)\b.{0,12}$|^(writer|write) mode( on)?\W*$/i;
const SAYS_WRITER_OFF = /^(please\s+)?(turn off|switch off|disable|lock|exit|leave|stop)\b.{0,20}\b(writ(er|e|ing)|edit(ing)?)\b.{0,12}$/i;
const SAYS_PUSH = /\b(add|upload|push|save|store|import|ingest|put)\b/i;
const IS_QUESTION = /\?\s*$|^(what|why|how|who|when|where|which|does|do|did|is|are|was|can|could|should|summari[sz]e|explain|tell me|list|compare)\b/i;
const fmtSize = b => b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`;
const isConnectorFile = name => CONNECTOR_FILE.test(name);
function projectChoices() {
  return Array.from(new Set(['Atlas', 'Beacon', 'Comet', 'Platform', 'Sales', 'All'].concat(S.stats.projects || []))).sort();
}
function guessType(name) {
  const ext = (name.match(/\.(\w+)$/) || [])[1] || '';
  return { eml: 'email', vtt: 'meeting', srt: 'meeting', pdf: 'report' }[ext.toLowerCase()] || 'note';
}
function guessProject(text) {
  const hit = projectChoices().filter(p => p !== 'All').find(p => new RegExp(`\\b${p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'i').test(text));
  return hit || (/\b(company|everyone|all[- ]hands|company-wide)\b/i.test(text) ? 'All' : '');
}
function titleFrom(name) {
  const t = name.replace(/\.[^.]+$/, '').replace(/[-_]+/g, ' ').replace(/\s+/g, ' ').trim();
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : name;
}
async function unlock(pass) {   // shared by the top-bar passcode box and the chat; returns an error message or ''
  if (!pass) return 'Enter the passcode.';
  if (LIVE) {
    try { await api('POST', '/auth/check', { passcode: pass }); }
    catch (err) { return err.code === 'unauthorized' ? 'That passcode is not correct.' : err.message; }
    S.pass = pass;   // kept in memory for this tab only, never stored
  }
  setWriter(true);
  return '';
}
function renderAttach() {
  const f = S.attach, row = $('#attachRow');
  row.hidden = !f;
  row.innerHTML = f ? `<span class="att-chip">${icon('doc')}<span class="att-name">${esc(f.name)}</span><span class="dim">${fmtSize(f.size)}</span><button type="button" data-act="detach" aria-label="Remove ${esc(f.name)}">${icon('x')}</button></span>
    <span class="hint">Press send to add it to memory. Type a question too and Echo answers it once the file is in.</span>` : '';
  $('#askSend').setAttribute('aria-label', f ? 'Send' : 'Ask');
}
function attachFile(file) {
  if (!file) return;
  const err = !CHAT_FILE.test(file.name) ? 'Use a PDF, TXT, Markdown, .eml, .vtt or .srt file.'
    : file.size > 200 * 1024 * 1024 ? 'This file is larger than 200 MB.' : '';
  $('#askErr').textContent = err;
  if (err) return;
  S.attach = file; renderAttach(); $('#q').focus();
}
function pushNote(html) { S.thread.push({ role: 'action', kind: 'note', html }); }
function showLatest() {
  renderThread();
  const last = $('#thread').lastElementChild; if (last) last.scrollIntoView({ behavior: smooth, block: 'nearest' });
  const first = last && last.querySelector('input:not([type=hidden]),select');
  if (first) first.focus({ preventScroll: true });
}
function send() {   // the composer: a file to add, a writer-mode request, or a question
  const text = $('#q').value.trim(), file = S.attach;
  if (S.asking || S.busy) return;
  if (file) {
    S.attach = null; renderAttach(); $('#q').value = ''; updateQCount(); growQ();
    S.thread.push({ role: 'user', q: text || 'Add this file to memory.', file: { name: file.name, size: file.size } });
    // "Add this to Comet. When do the exports run now?" -> the question part is answered after the upload
    const followQ = text.split(/(?<=[.!?])\s+/).map(s => s.trim())
      .filter(s => IS_QUESTION.test(s) && !/^(please\s+)?(add|upload|push|save|store|import|put)\b/i.test(s)).join(' ') || null;
    // No project named in the message or file name: start at Company-wide, which the person can change or overtype.
    const guessed = guessProject(`${text} ${file.name}`);
    const form = { title: isConnectorFile(file.name) ? '' : titleFrom(file.name), type: guessType(file.name),
                   project: guessed || 'All', date: '' };
    const t = { role: 'action', kind: 'upload', file, form, followQ, auto: SAYS_PUSH.test(text) && !!guessed,
                state: S.writer ? 'confirm' : 'pass' };
    S.thread.push(t);
    if (t.state === 'confirm' && t.auto) { chatUpload(S.thread.length - 1); return; }
    showLatest(); return;
  }
  if (!text) return;
  if (text.length <= 60 && SAYS_WRITER_OFF.test(text)) {
    $('#q').value = ''; updateQCount();
    S.thread.push({ role: 'user', q: text });
    if (S.writer) { setWriter(false); toast('Writer mode off'); }
    pushNote('Writer mode is off. Reading and asking still work; adding files needs the passcode again.');
    showLatest(); return;
  }
  if (text.length <= 60 && SAYS_WRITER_ON.test(text)) {
    $('#q').value = ''; updateQCount();
    S.thread.push({ role: 'user', q: text });
    S.thread.push({ role: 'action', kind: 'writer', state: S.writer ? 'done' : 'pass' });
    showLatest(); return;
  }
  if (text.length <= 80 && SAYS_PUSH.test(text) && /\b(file|document|doc|pdf|email|transcript|this|it)\b/i.test(text) && !IS_QUESTION.test(text)) {
    $('#q').value = ''; updateQCount();
    S.thread.push({ role: 'user', q: text });
    pushNote(`Attach the file first: use the paperclip next to the message box, or drop the file on it. Then press send and I'll add it.<div class="row chat-row"><button class="btn-hud" type="button" data-act="attach">${icon('clip')}Choose a file</button></div>`);
    showLatest(); return;
  }
  ask(text);
}
function passFormHTML(t, i, why) {
  return `<p>${why}</p><form class="chat-form" data-form="pass" data-i="${i}">
    <div class="chat-pass"><label class="sr" for="cp-${i}">Writer passcode</label><input id="cp-${i}" type="password" autocomplete="off" placeholder="Writer passcode">
    <button class="btn-primary sm" type="submit">${icon('unlock')}Turn on writer mode</button>
    <button class="btn-ghost sm" type="button" data-act="chat-cancel" data-i="${i}">Cancel</button></div>
    <p class="form-err" role="alert">${esc(t.passErr || '')}</p></form>`;
}
function uploadFormHTML(t, i) {
  const f = t.form, conn = isConnectorFile(t.file.name);
  const opt = (v, label, cur) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(label)}</option>`;
  const projects = projectChoices().map(p => `<option value="${esc(p)}">${p === 'All' ? 'Company-wide' : ''}</option>`).join('');
  const types = Object.keys(TYPE_LABEL).map(k => opt(k, TYPE_LABEL[k], f.type)).join('');
  return `<p>I'll read <b>${esc(t.file.name)}</b>, save it and check it against memory. Check the details, then add it.</p>
    <form class="chat-form" data-form="upload" data-i="${i}">
      <div class="two">
        <div><label for="cu-t-${i}">Title${conn ? ' <span class="opt">optional, read from the file</span>' : ''}</label><input id="cu-t-${i}" type="text" maxlength="200" data-f="title" value="${esc(f.title)}"></div>
        <div><label for="cu-p-${i}">Project <span class="opt">pick or type a new one</span></label><input id="cu-p-${i}" type="text" maxlength="60" list="cu-pl-${i}" autocomplete="off" data-f="project" value="${esc(f.project)}" placeholder="e.g. Atlas"><datalist id="cu-pl-${i}">${projects}</datalist></div>
      </div>
      <div class="two">
        ${conn ? '' : `<div><label for="cu-y-${i}">Type</label><select id="cu-y-${i}" data-f="type">${types}</select></div>`}
        <div><label for="cu-d-${i}">Date <span class="opt">optional</span></label><input id="cu-d-${i}" type="date" data-f="date" value="${esc(f.date)}"></div>
      </div>
      <p class="form-err" role="alert">${t.err || ''}</p>
      <div class="row"><button class="btn-primary sm" type="submit">${icon('upload')}Add to memory</button><button class="btn-ghost sm" type="button" data-act="chat-cancel" data-i="${i}">Cancel</button></div>
    </form>`;
}
function uploadDoneHTML(t) {
  const r = t.result, d = r.document, n = r.alerts.length;
  const echoes = n ? `<ul class="chat-echoes">${r.alerts.map(a => `<li><span class="k">${esc((KIND[a.kind] || {}).label || cap(a.kind))}</span>${esc(a.prior.title)} <span class="dim">· ${esc(a.prior.document_title)}</span></li>`).join('')}</ul>` : '';
  const warn = (r.warnings || []).length ? `<ul class="gapl">${r.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : '';
  return `<h3>${esc(d.title)}</h3>
    <p>Saved in ${esc(projName(d.project))}. Echo recorded ${d.item_count} fact${d.item_count === 1 ? '' : 's'} from it${n ? ` and found ${n} related thing${n === 1 ? '' : 's'} your team already knows:` : '. Nothing related was found in memory.'}</p>
    ${echoes}${warn}
    <div class="row chat-row"><a class="btn-hud" href="#doc-${esc(d.id)}">${icon('doc')}Open document</a>${n ? `<a class="btn-hud" href="#echo">${icon('bulb')}See the echoes</a>` : ''}
    <button class="btn-hud" type="button" data-act="ask-q" data-q="${esc(`What does “${d.title}” say?`)}">${icon('search')}Ask about it</button></div>`;
}
function actionHTML(t, i) {
  if (t.kind === 'note') return `<div class="answer act"><p class="hud"><span class="st">Echo</span></p><p class="note-p">${t.html}</p></div>`;
  if (t.kind === 'writer') {
    const body = t.state === 'pass' ? passFormHTML(t, i, 'Enter the writer passcode to turn on writer mode. It lets you add files, delete documents and confirm reviews.')
      : t.state === 'cancel' ? '<p class="note-p">Cancelled. Writer mode stays off.</p>'
      : '<p class="note-p">Writer mode is on. Attach a file with the paperclip and I can add it to memory.</p>';
    return `<div class="answer act"><p class="hud"><span class="st">Writer mode</span></p>${body}</div>`;
  }
  const head = { pass: 'Add to memory · writer mode needed', confirm: 'Add to memory', working: 'Adding to memory', done: 'Added to memory', cancel: 'Not added', mock: 'Not connected' }[t.state] || 'Add to memory';
  let body = '';
  if (t.state === 'pass') body = passFormHTML(t, i, `Adding <b>${esc(t.file.name)}</b> to memory needs writer mode. Enter the writer passcode to turn it on.`);
  else if (t.state === 'confirm') body = uploadFormHTML(t, i);
  else if (t.state === 'working') body = `<p>Reading <b>${esc(t.file.name)}</b>, pulling out decisions, problems, fixes and lessons, then checking them against memory. This usually takes 15 to 25 seconds. <span class="mono dim" data-since="${t.t0}"></span></p><div class="scanner" aria-hidden="true"><i></i></div>`;
  else if (t.state === 'done') body = uploadDoneHTML(t);
  else if (t.state === 'mock') body = `<p class="note-p">Not connected to Echo's server, so “${esc(t.form.title || t.file.name)}” was not saved or read. Open Echo at its own address (http://127.0.0.1:8000 with the backend running, or the Render site) and attach it again.</p>`;
  else body = '<p class="note-p">Cancelled. Nothing was added.</p>';
  return `<div class="answer act${t.state === 'done' ? ' ok' : ''}"><p class="hud"><span class="st">${head}</span></p>${body}</div>`;
}
async function chatUnlock(i, form) {
  const t = S.thread[i]; if (!t) return;
  const input = $('input[type=password]', form), btn = $('button[type=submit]', form);
  btn.disabled = true;
  const err = await unlock(input.value.trim());
  input.value = '';
  if (err) { t.passErr = err; btn.disabled = false; renderThread(); const again = $(`#cp-${i}`); if (again) again.focus(); return; }
  t.passErr = ''; toast('Writer mode on');
  if (t.kind === 'writer') { t.state = 'done'; renderThread(); return; }
  t.state = 'confirm';
  if (t.auto) { chatUpload(i); return; }
  showLatest();
}
async function chatUpload(i) {
  const t = S.thread[i]; if (!t || S.busy) return;
  const f = t.form, conn = isConnectorFile(t.file.name), errs = [];
  if (!f.title.trim() && !conn) errs.push('Add a title.');
  f.project = f.project.trim();
  if (!f.project) errs.push('Pick a project or type a new one. Use All for company-wide material.');
  if (!conn && !f.type) errs.push('Choose a type.');
  if (errs.length) { t.err = esc(errs.join(' ')); t.state = 'confirm'; showLatest(); return; }
  if (!S.writer) { t.state = 'pass'; showLatest(); return; }
  t.err = ''; t.state = 'working'; t.t0 = Date.now(); S.busy = true;
  $('#askSend').disabled = true; showLatest(); setCore('working');
  if (!LIVE) {
    await wait(reduce ? 300 : 2000);
    S.busy = false; $('#askSend').disabled = false;
    t.state = 'mock'; renderThread(); setCore('quiet'); return;
  }
  const fd = new FormData();
  if (f.title.trim()) fd.append('title', f.title.trim());
  if (!conn) fd.append('source_type', f.type);
  fd.append('project', f.project);
  if (f.date) fd.append('source_date', f.date);
  fd.append('file', t.file);
  try {
    const r = await api('POST', conn ? '/connectors/import' : '/documents', fd, { form: true, timeout: 180000 });
    t.result = r; t.state = 'done'; S.newDocId = r.document.id;
    await loadAll().catch(() => {});
    S.details[r.document.id] = r.document;
    renderStats(); renderDocs();
    setCore(r.alerts.length ? 'found' : 'quiet');
  } catch (e) {
    setCore('error');
    const existing = e.code === 'duplicate' && e.details && e.details.existing_document_id;
    if (e.code === 'unauthorized') { setWriter(false); t.state = 'pass'; t.passErr = 'The passcode was not accepted. Enter it again.'; }
    else { t.state = 'confirm'; t.err = existing ? `This file is already in memory as <a href="#doc-${esc(existing)}">${esc(existing)}</a>.` : esc(e.message); }
  } finally {
    S.busy = false; $('#askSend').disabled = false;
  }
  showLatest();
  // "Tell me about this" sent with the file: "this" is the file just added, not the page.
  if (t.state === 'done' && t.followQ) { const d = t.result.document; ask(t.followQ, { id: d.id, title: d.title }); }
}

/* ---------- Document ---------- */
function highlight(text, qs) {
  const ranges = [], extras = [];
  qs.forEach(({ id, q, cls }) => {
    if (!q || !q.text) return;
    let s = q.start, e = q.end;
    if (!(Number.isInteger(s) && Number.isInteger(e) && e > s && e <= text.length && text.slice(s, e) === q.text)) {
      s = text.indexOf(q.text); e = s >= 0 ? s + q.text.length : -1;
    }
    if (s >= 0) ranges.push({ s, e, id, cls }); else extras.push(q.text);
  });
  ranges.sort((a, b) => a.s - b.s);
  let out = '', pos = 0;
  ranges.forEach(r => { if (r.s < pos) return; out += esc(text.slice(pos, r.s)) + `<mark id="${esc(r.id)}"${r.cls ? ` class="${r.cls}"` : ''}>${esc(text.slice(r.s, r.e))}</mark>`; pos = r.e; });
  return { html: out + esc(text.slice(pos)), missing: extras };
}
function itemHTML(it) {
  const rows = [];
  if (it.rationale) rows.push(['Why', esc(it.rationale)]);
  if (it.alternatives && it.alternatives.length) rows.push(['Rejected options', `<ul>${it.alternatives.map(a => `<li><b>${esc(a.option)}</b>${a.why_rejected ? `: ${esc(a.why_rejected)}` : ''}</li>`).join('')}</ul>`]);
  if (it.assumptions && it.assumptions.length) rows.push(['Assumptions', `<ul>${it.assumptions.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`]);
  if (it.scope) rows.push(['Scope', esc(it.scope)]);
  if (it.people && it.people.length) rows.push(['People', esc(it.people.join(', '))]);
  if (it.effective_date) rows.push(['Effective', fmtDate(it.effective_date)]);
  const hist = it.topic_key && allTopics().some(t => t.topic_key === it.topic_key) ? `<button class="btn-hud" type="button" data-act="history" data-topic="${esc(it.topic_key)}">${icon('clock')}Decision history</button>` : '';
  return `<article class="item frame" id="it-${esc(it.id)}"><header class="item-h"><span class="tag">${esc(cap(it.type))}</span>${memChip(it.memory_state)}${apprChip(it.approval_state)}<span class="mono dim">${esc(it.id)}</span></header>
    <h3>${esc(it.title)}</h3><p>${esc(it.statement)}</p>${rows.length ? `<dl>${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>` : ''}
    <button class="qbtn" type="button" data-act="jump" data-target="q-${esc(it.id)}"><span class="qt">${esc(it.quote.text)}</span><span class="go">${it.quote.locator ? esc(it.quote.locator) + ' · ' : ''}Show in source</span></button>${hist}</article>`;
}
function deleteHTML(id, title) {
  return `<div class="del"><button class="btn-hud danger" type="button" data-act="del-ask">${icon('trash')}Delete document</button>
    <div class="del-confirm" hidden><p>Delete <b>${esc(title)}</b>? This removes the document and the items extracted from it. It does not mark any decision as superseded.</p>
    <div class="row"><button class="btn-hud danger" type="button" data-act="del-yes" data-id="${esc(id)}">Delete</button><button class="btn-hud" type="button" data-act="del-no">Cancel</button></div></div></div>`;
}
function renderDoc(id) {
  const v = $('#v-doc'), d = S.details[id], s = docById(id), base = d || s;
  const inMemory = !!s || (id === 'L1' ? S.uploadedL1 : !!d);
  const title = base ? base.title : docTitle(id);
  const meta = id === 'GUIDE' ? ['Built into Echo', 'How the website works'] : base ? [esc(id), esc(TYPE_LABEL[base.source_type] || base.source_type), esc(base.project), fmtDate(base.source_date), base.status === 'ready' ? 'Ready' : esc(cap(base.status))] : [esc(id)];
  let html = `<a class="back" href="#library">${icon('back')}Library</a><header class="doc-head"><p class="doc-meta">${meta.map(m => `<span>${m}</span>`).join('')}</p><h1 class="doc-title">${esc(title)}</h1>${base && base.summary ? `<p class="lede">${esc(base.summary)}</p>` : ''}${S.writer && inMemory && s ? deleteHTML(id, title) : ''}</header>`;
  const fq = S.focusQuote && S.focusQuote.doc === id ? S.focusQuote.text : '';
  if (S.deleted.has(id)) {
    v.innerHTML = `<a class="back" href="#library">${icon('back')}Library</a><div class="frame pad limited"><p class="eyebrow">Deleted</p><h1 class="doc-title">${esc(title)}</h1><p>This document was deleted. Decisions it supported keep their memory state until someone reviews them.</p></div>`;
    S.focusQuote = null; return;
  }
  if (!d && LIVE) {
    if (!S.loading.has(id)) {
      S.loading.add(id);
      api('GET', '/documents/' + encPath(id))
        .then(doc => { S.details[id] = doc; })
        .catch(e => { S.details[id] = null; S.loadErr = { id, message: e.code === 'not_found' ? 'This document is not in memory.' : e.message }; })
        .finally(() => { S.loading.delete(id); if (S.view === 'doc' && S.docId === id) { if (fq) S.focusQuote = { doc: id, text: fq }; renderDoc(id); } });
    }
    const failed = S.details[id] === null && S.loadErr && S.loadErr.id === id;
    html += failed
      ? `<div class="frame pad limited"><p class="eyebrow">Not available</p><p>${esc(S.loadErr.message)}</p></div>`
      : '<div class="frame pad limited"><div class="scanner" aria-hidden="true"><i></i></div><p class="hint" style="margin-top:14px">Loading the document from memory.</p></div>';
    if (failed) delete S.details[id];
    v.innerHTML = html; return;
  }
  if (!d) {
    html += `<div class="frame pad limited"><p class="eyebrow">Source text not in mock data</p><p>This prototype has full source text for D04 and L1 only. With the live API, this page loads <code>GET /api/documents/${esc(id)}</code> and highlights the quote in place.</p>${fq ? `<blockquote class="evidence"><p>${esc(fq)}</p><footer>Quote from the echo you opened</footer></blockquote>` : ''}</div>`;
    v.innerHTML = html; S.focusQuote = null; return;
  }
  const qs = d.items.map(it => ({ id: 'q-' + it.id, q: it.quote }));
  if (fq && !d.items.some(it => it.quote.text === fq)) qs.push({ id: 'q-focus', q: { text: fq, start: null, end: null }, cls: 'focus' });
  const hl = highlight(d.source_text, qs);
  const related = d.related.length ? `<section><p class="eyebrow" style="margin-top:8px">Related in memory</p><ul class="related">${d.related.map(r => {
    const out = r.link.src_item_id === r.this_item_id, o = r.other;
    return `<li><span class="rel">${esc((out ? REL_OUT : REL_IN)[r.link.relation] || r.link.relation)} · ${esc(RS[r.link.review_state] || r.link.review_state)}</span><b>${esc(o.title)}</b><a class="mono" href="#doc-${esc(o.document_id)}">${esc(o.document_id)} · ${esc(o.document_title)}</a></li>`;
  }).join('')}</ul></section>` : '';
  const missing = hl.missing.length ? `<p class="lbl">Quotes not found in this text</p>${hl.missing.map(m => `<blockquote class="evidence"><p>${esc(m)}</p></blockquote>`).join('')}` : '';
  html += `<div class="doc-grid"><div class="doc-items"><p class="eyebrow">Extracted items · ${d.items.length}</p>${d.items.map(itemHTML).join('')}${related}</div>
    <aside class="source frame brk" aria-label="Source text"><p class="eyebrow">Source text</p><pre>${hl.html}</pre>${missing}</aside></div>`;
  v.innerHTML = html;
  if (fq) requestAnimationFrame(() => {
    const target = d.items.find(it => it.quote.text === fq);
    jumpTo(target ? 'q-' + target.id : 'q-focus');
  });
  S.focusQuote = null;
}
function jumpTo(id) {
  const m = document.getElementById(id);
  if (!m) { toast('That quote is not in the source text.'); return; }
  const box = m.closest('.source');
  if (box && box.scrollHeight > box.clientHeight) box.scrollTo({ top: m.offsetTop - box.clientHeight / 3, behavior: smooth });
  if (window.innerWidth <= 1040 || !box || box.scrollHeight <= box.clientHeight) m.scrollIntoView({ behavior: smooth, block: 'center' });
  m.classList.remove('flash'); void m.offsetWidth; m.classList.add('flash');
}
async function deleteDoc(id) {
  const t = docTitle(id);
  if (LIVE) {
    try { await api('DELETE', '/documents/' + encPath(id)); }
    catch (e) { apiFail(e); return; }
    toast(`Deleted “${t}”`);
    location.hash = '#library';
    await refresh();
    return;
  }
  S.docs = S.docs.filter(d => d.id !== id);
  S.stats.documents = Math.max(0, S.stats.documents - 1);
  if (id === 'L1') S.uploadedL1 = false; else S.deleted.add(id);
  toast(`Deleted “${t}”`);
  location.hash = '#library';
}

/* ---------- routing ---------- */
const VIEWS = ['library', 'ask', 'echo', 'doc'];
function renderView() {
  if (S.view === 'library') { renderStats(); renderFilters(); renderDocs(); }
  else if (S.view === 'echo') { renderStats(); renderEcho(); }
  else if (S.view === 'doc') renderDoc(S.docId);
}
function scrollToId(id) {
  const el = document.getElementById(id); if (!el) return;
  requestAnimationFrame(() => {
    el.scrollIntoView({ behavior: smooth, block: 'start' });
    el.classList.remove('flash-frame'); void el.offsetWidth; el.classList.add('flash-frame');
  });
}
function goScroll(view, id) {
  if (S.view === view) scrollToId(id);
  else { S.pendingScroll = id; location.hash = '#' + view; }
}
function route() {
  const h = decodeURIComponent(location.hash.slice(1));
  let v = 'library', arg = null;
  if (h.startsWith('doc-')) { v = 'doc'; arg = h.slice(4); }
  else if (VIEWS.includes(h)) v = h;
  S.view = v; S.docId = arg;
  VIEWS.forEach(n => { $('#v-' + n).hidden = n !== v; });
  const nav = v === 'doc' ? 'library' : v;
  $$('[data-nav]').forEach(a => { if (a.dataset.nav === nav) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  $('#railLbl').textContent = { library: 'Library', ask: 'Ask', echo: 'Echo', doc: 'Document' }[v];
  $('#askFab').hidden = v === 'ask';
  if (v === 'ask' || (S.drawer && window.innerWidth <= 760)) closeDrawer();   // on a phone the panel covers the page
  renderView();
  paintDrawer();
  if (S.pendingScroll) { const id = S.pendingScroll; S.pendingScroll = null; scrollToId(id); }
  else window.scrollTo(0, 0);
}
window.addEventListener('hashchange', () => { const key = takeJoinKey(); if (key) { route(); joinFromLink(key); return; } route(); });
// Back on this tab after a while: teammates may have added, deleted or reviewed things meanwhile, so the lists
// are reloaded (at most once a minute, and never while the person is typing or Echo is busy).
let lastRefresh = Date.now();
document.addEventListener('visibilitychange', async () => {
  if (document.hidden || !LIVE || S.busy || S.asking || Date.now() - lastRefresh < 60000) return;
  if (document.activeElement && document.activeElement.closest('input,textarea,select')) return;
  lastRefresh = Date.now();
  try { await loadAll(); renderStats(); renderView(); } catch (_) { /* keep what is shown */ }
});

/* ---------- Ask from any page ----------
   The panel reuses the Ask page's own thread and message box (moved into it while it is open), so
   uploads, writer mode and follow-ups work the same, and the conversation carries over to the Ask page. */
const DEICTIC = /\b(this|these|it|its|here|above|page|document|doc|file)\b/i;
function pageContext() {   // the document being read, if any
  if (S.view !== 'doc' || !S.docId) return null;
  const d = S.details[S.docId] || S.docs.find(x => x.id === S.docId);
  return d ? { id: d.id, title: d.title, project: d.project, type: d.source_type, date: d.source_date } : null;
}
// "Summarize this" on a document page: a short note before the question tells the rewrite step which
// document "this" is. It goes last in the history so the server's six-turn window always keeps it.
function contextTurns(c) {
  if (!c) return [];
  return [{ role: 'user', content: `I am reading the document “${c.title}”.` },
          { role: 'assistant', content: `Understood: “this document”, “this” and “it” mean the document “${c.title}”.` }];
}
function drawerStarters(c) {
  const b = (q, live) => `<button class="starter${live ? ' live-only' : ' mock-only'}" type="button" data-act="starter">${esc(q)}</button>`;
  if (c) return b('Summarize this document.', 1) + b('What decisions does this document record?', 1) + b('Is anything in this document out of date?', 1);
  if (S.view === 'echo') return b('Should the Mobile App switch to QuickMail?', 1) + b('What did we learn about emails going to spam?', 1) + b('Why did we choose PostgreSQL for tracking events?');
  return b('Why did we choose PostgreSQL for tracking events?') + b('Why are customer emails going to spam?', 1) + b('How do I add a document to Echo?', 1);
}
function paintDrawer() {
  if (!S.drawer) return;
  const c = pageContext(), has = S.thread.length > 0;
  $('#drCtx').innerHTML = c ? `${icon('doc')}<span>Reading <b>${esc(c.title)}</b>. Ask about “this document” or anything in memory.</span>`
    : '<span>Ask about anything in memory. The conversation continues on the Ask page.</span>';
  $('#drNew').hidden = !has;
  const empty = $('#drEmpty');
  empty.hidden = has;
  if (!has) empty.innerHTML = `<p class="hint">Echo reads everything in memory and answers with the exact quotes behind it. You can also attach a file to add it.</p><div class="starters">${drawerStarters(c)}</div>`;
}
function placeChat(inDrawer) {
  const q = $('#q');
  q.dataset.ph = q.dataset.ph || q.placeholder;
  if (inDrawer) { $('#drBody').append($('#thread')); $('#drFoot').append($('#askForm'), $('#askErr')); q.placeholder = 'Ask anything, or attach a file'; }
  else { $('.ask-main').append($('#thread'), $('#askForm'), $('#askErr')); q.placeholder = q.dataset.ph; }
}
function openDrawer() {
  if (S.view === 'ask') { $('#q').focus(); return; }
  if (!S.drawer) {
    S.drawer = true; placeChat(true);
    document.documentElement.style.setProperty('--top-h', $('.top').offsetHeight + 'px');
    $('#askDrawer').hidden = false; document.body.classList.add('drawer-open');
    $('#askFab').setAttribute('aria-expanded', 'true');
    renderThread();
  }
  const body = $('#drBody'); body.scrollTop = body.scrollHeight;
  $('#q').focus({ preventScroll: true });
}
function closeDrawer(refocus) {
  if (!S.drawer) return;
  S.drawer = false;
  $('#askDrawer').hidden = true; document.body.classList.remove('drawer-open');
  $('#askFab').setAttribute('aria-expanded', 'false');
  placeChat(false);
  if (refocus) $('#askFab').focus();
}
// In the panel there is no evidence column, so a source tag opens its document at the quote.
function openSourceDoc(tIdx, ciRaw, ref) {
  const r = S.thread[tIdx] && S.thread[tIdx].res; if (!r) return;
  const src = r.sources.find(s => s.ref === ref); if (!src) return;
  const ci = ciRaw === undefined ? r.claims.findIndex(c => c.evidence.some(e => e.ref === ref)) : Number(ciRaw);
  const ev = ci >= 0 && r.claims[ci] ? r.claims[ci].evidence.find(e => e.ref === ref) : null;
  S.sel = { t: tIdx, ci: ci >= 0 ? ci : null, ref };
  S.focusQuote = { doc: src.document_id, text: ev ? ev.quote.text : '' };
  if (S.view === 'doc' && S.docId === src.document_id) { renderDoc(src.document_id); renderThread(); }
  else location.hash = '#doc-' + src.document_id;
}

/* ---------- events ---------- */
document.addEventListener('click', e => {
  if ((!$('#writerPop').hidden || !$('#writerOnPop').hidden) && !e.target.closest('.writer-wrap')) closePop();
  const b = e.target.closest('[data-act]'); if (!b) return;
  const act = b.dataset.act;
  switch (act) {
    case 'writer':
      e.preventDefault();
      if (S.writer) { if ($('#writerOnPop').hidden) openOnPop(); else closePop(); }
      else if ($('#writerPop').hidden) { if (b.id !== 'writerBtn') window.scrollTo({ top: 0, behavior: smooth }); openPop(); }
      else closePop();
      break;
    case 'writer-off': closePop(); setWriter(false); toast('Writer mode off'); break;
    case 'copy-invite': copyInvite(b); break;
    case 'goto-upload':
      $('#upload').scrollIntoView({ behavior: smooth, block: 'start' });
      if (S.writer) setTimeout(() => $('#upText').focus({ preventScroll: true }), 350);
      break;
    case 'up-mode': setUpMode(b.dataset.mode); break;
    case 'fproj': S.fProject = b.dataset.v; renderFilters(); renderDocs(); break;
    case 'folder':
      if (b.dataset.kind === 'all') { S.fProject = ''; S.fType = ''; }
      else if (b.dataset.kind === 'project') S.fProject = S.fProject === b.dataset.v ? '' : b.dataset.v;
      else S.fType = S.fType === b.dataset.v ? '' : b.dataset.v;
      renderFilters(); renderDocs(); break;
    case 'search-clear': clearSearch(); $('#docSearch').focus(); break;
    case 'search-ask': { const q = S.q; openDrawer(); ask(q); break; }
    case 'useful': case 'dismiss': markAlert(b.dataset.id, act); break;
    case 'open-review': goScroll('echo', 'rv-' + b.dataset.id); break;
    case 'history': if (b.dataset.topic) { selectTopic(b.dataset.topic); renderHistory(); } goScroll('echo', 'history'); break;
    case 'theme': setTheme(themeNow() === 'light' ? 'dark' : 'light'); break;
    case 'open-src': S.focusQuote = { doc: b.dataset.doc, text: b.dataset.quote || '' }; if (S.view === 'doc' && S.docId === b.dataset.doc) { e.preventDefault(); renderDoc(S.docId); } break;
    case 'tab': S.tab = b.dataset.tab; renderEcho(); break;
    case 'starter': if (!S.attach) { $('#q').value = b.textContent; send(); } else ask(b.textContent); break;
    case 'src': if (S.drawer) openSourceDoc(Number(b.dataset.t), b.dataset.ci, b.dataset.ref); else selectSource(Number(b.dataset.t), b.dataset.ci, b.dataset.ref); break;
    case 'drawer': if (S.drawer) closeDrawer(true); else openDrawer(); break;
    case 'drawer-close': closeDrawer(true); break;
    case 'new-conv': S.thread = []; S.sel = null; renderThread(); renderEvidence(); setCore('idle'); $('#q').focus(); break;
    case 'gaps-all': S.allGaps = !S.allGaps; renderGaps(); break;
    case 'attach': $('#askFile').click(); break;
    case 'detach': S.attach = null; renderAttach(); $('#q').focus(); break;
    case 'pts': { const t = S.thread[Number(b.dataset.i)]; if (t) { t.open = !t.open; renderThread(); } break; }
    case 'chat-cancel': { const t = S.thread[Number(b.dataset.i)]; if (t && t.state !== 'working') { t.state = 'cancel'; renderThread(); } break; }
    case 'ask-q': ask(b.dataset.q); break;
    case 'retry-live': b.disabled = true; b.textContent = 'Connecting…'; goLive().finally(() => { b.disabled = false; b.textContent = 'Try again'; }); break;
    case 'retry': retryAsk(Number(b.dataset.i)); break;
    case 'retry-echo':
      if (!LIVE) { toast('With the live API this calls POST /api/documents/' + b.dataset.id + '/discover'); break; }
      b.disabled = true; setCore('working');
      api('POST', '/documents/' + encPath(b.dataset.id) + '/discover', undefined, { timeout: 120000 })
        .then(async r => {
          await loadAll();
          if (S.lastFound && S.lastFound.document.id === b.dataset.id) {
            S.lastFound.alerts = r.alerts; S.lastFound.document.discovery_status = 'done';
            renderFound(S.lastFound, true);
          }
          renderView(); setCore(r.alerts.length ? 'found' : 'quiet');
          toast(r.alerts.length ? `Echo found ${r.alerts.length} related item${r.alerts.length === 1 ? '' : 's'}` : 'Echo check done: nothing related');
        })
        .catch(e => { b.disabled = false; setCore('error'); apiFail(e); });
      break;
    case 'jump': jumpTo(b.dataset.target); break;
    case 'del-ask': b.hidden = true; b.nextElementSibling.hidden = false; break;
    case 'del-no': { const box = b.closest('.del'); $('.del-confirm', box).hidden = true; $('[data-act="del-ask"]', box).hidden = false; break; }
    case 'del-yes': deleteDoc(b.dataset.id); break;
    case 'review': doReview(b); break;
  }
});
document.addEventListener('change', e => {
  if (e.target.id === 'topicSel') { selectTopic(e.target.value); renderHistory(); $('#topicSel').focus(); }
  if (e.target.id === 'askFile') { attachFile(e.target.files[0]); e.target.value = ''; }
});
// Chat card fields keep their values in the thread, so re-rendering the thread does not lose them.
document.addEventListener('input', e => {
  const el = e.target.closest('[data-f]'), form = el && el.closest('form[data-form="upload"]');
  if (!form) return;
  const t = S.thread[Number(form.dataset.i)]; if (t && t.form) t.form[el.dataset.f] = el.value;
});
document.addEventListener('submit', e => {
  const form = e.target.closest('form[data-form]'); if (!form) return;
  e.preventDefault();
  const i = Number(form.dataset.i);
  if (form.dataset.form === 'pass') chatUnlock(i, form);
  if (form.dataset.form === 'upload') {
    const t = S.thread[i];
    if (t) $$('[data-f]', form).forEach(el => { t.form[el.dataset.f] = el.value; });
    chatUpload(i);
  }
});
['dragenter', 'dragover'].forEach(ev => $('#askForm').addEventListener(ev, e => { e.preventDefault(); $('#askForm').classList.add('drag'); }));
['dragleave', 'drop'].forEach(ev => $('#askForm').addEventListener(ev, e => { e.preventDefault(); $('#askForm').classList.remove('drag'); }));
$('#askForm').addEventListener('drop', e => { attachFile(e.dataTransfer && e.dataTransfer.files[0]); });
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && (!$('#writerPop').hidden || !$('#writerOnPop').hidden)) { closePop(); $('#writerBtn').focus(); return; }
  if (e.key === 'Escape' && S.drawer) { closeDrawer(true); return; }
  // "/" asks from anywhere, unless the person is typing somewhere
  if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest('input,textarea,select,[contenteditable]')) { e.preventDefault(); openDrawer(); }
});
window.addEventListener('resize', () => { if (S.drawer) document.documentElement.style.setProperty('--top-h', $('.top').offsetHeight + 'px'); });
$('#writerPop').addEventListener('submit', async e => {
  e.preventDefault();
  const err = await unlock($('#pass').value.trim());
  if (err) { $('#passErr').textContent = err; return; }
  $('#pass').value = ''; closePop(); toast('Writer mode on');
});
$('#upForm').addEventListener('submit', submitUpload);
$('#docSearch').addEventListener('input', onSearchInput);
$('#docSearch').addEventListener('keydown', e => { if (e.key === 'Escape' && $('#docSearch').value) { e.stopPropagation(); clearSearch(); } });
$('#docSearchForm').addEventListener('submit', e => { e.preventDefault(); clearTimeout(searchT); runSearch(); });
$('#upText').addEventListener('input', updateUpCount);
$('#upFile').addEventListener('change', () => { const f = $('#upFile').files[0]; $('#fileName').textContent = f ? `${f.name} · ${(f.size / 1024).toFixed(0)} KB` : ''; });
const drop = $('#drop');
['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('over'); }));
['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, () => drop.classList.remove('over')));
drop.addEventListener('drop', e => {
  e.preventDefault();
  if (e.dataTransfer && e.dataTransfer.files.length) {
    try { $('#upFile').files = e.dataTransfer.files; } catch (_) { /* older browsers */ }
    $('#upFile').dispatchEvent(new Event('change'));
  }
});
$('#askForm').addEventListener('submit', e => { e.preventDefault(); send(); });
$('#q').addEventListener('input', () => { updateQCount(); growQ(); });
$('#q').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#askForm').requestSubmit(); } });
$('#draftForm').addEventListener('submit', submitDraft);
window.addEventListener('scroll', () => {
  const max = document.documentElement.scrollHeight - window.innerHeight;
  $('#railBar').style.height = (max > 0 ? Math.min(100, window.scrollY / max * 100) : 0) + '%';
}, { passive: true });

/* ---------- init ---------- */
$$('[data-i]').forEach(el => { el.outerHTML = icon(el.dataset.i); });
const hlth = M.health;
$('#sysTxt').textContent = `Not connected · sample data · v${hlth.version}`;
function fillUploadOptions() {
  const projects = Array.from(new Set(['Atlas', 'Beacon', 'Comet', 'Platform', 'Sales', 'All'].concat(S.stats.projects))).sort();
  $('#upType').innerHTML = '<option value="">Choose</option>' + Object.keys(TYPE_LABEL).map(t => `<option value="${t}">${TYPE_LABEL[t]}</option>`).join('');
  $('#upProject').innerHTML = '<option value="">Choose</option>' + projects.map(p => `<option value="${esc(p)}">${esc(p)}</option>`).join('');
}
fillUploadOptions();
paintThemeBtn();
mountCores();
setWriter(false);
renderThread(); renderEvidence();
route();
ribbons($('#ribbons'));
goLive().then(() => joinFromLink());
})();
