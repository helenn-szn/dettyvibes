// DettyVibes shared code: config, helpers, layout, posters.
const SB = 'https://zvqgpdqgurnnrbllwouz.supabase.co';
const KEY = 'sb_publishable_OR4yVR1iQBHQwssNT8CtFA_7bwJ0LRb';
const AGENT_URL = 'https://agentverse.ai/agents/details/agent1qfx2wufnwusua7p08ysyz9ju9mjemrp97j3kwk6veajzarwlzpmvvd8j65g/profile';

async function rest(path) {
  const r = await fetch(`${SB}/rest/v1/${path}`, { headers: { apikey: KEY } });
  if (!r.ok) throw new Error('Could not load. Check your connection and refresh.');
  return r.json();
}
async function rpc(fn, args) {
  const r = await fetch(`${SB}/rest/v1/rpc/${fn}`, { method: 'POST', headers: { apikey: KEY, 'Content-Type': 'application/json' }, body: JSON.stringify(args) });
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    const m = (data && data.message) || 'Something went wrong.';
    throw new Error(/full/.test(m) ? 'Sorry, this party is full.' : /name and email/.test(m) ? 'Add your name and a real email.' : /not found/.test(m) ? 'This link is not valid any more.' : m);
  }
  return data;
}
async function uploadFlyer(file) {
  if (!/^image\/(jpeg|png|webp)$/.test(file.type)) throw new Error('Flyer must be a JPG, PNG or WebP image.');
  if (file.size > 5 * 1024 * 1024) throw new Error('Flyer must be under 5 MB.');
  const name = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}.${file.type.split('/')[1]}`;
  const r = await fetch(`${SB}/storage/v1/object/flyers/${name}`, { method: 'POST', headers: { apikey: KEY, Authorization: `Bearer ${KEY}`, 'Content-Type': file.type }, body: file });
  if (!r.ok) throw new Error('Flyer upload failed. Try a smaller image.');
  return `${SB}/storage/v1/object/public/flyers/${name}`;
}
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const param = (k) => new URLSearchParams(location.search).get(k);
const naira = (n) => (n == null ? '' : '₦' + Number(n).toLocaleString('en-NG'));
function when(s) {
  if (!s) return 'Date TBC';
  return new Date(s).toLocaleString('en-NG', { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Africa/Lagos' });
}
function safeUrl(u) { return /^https:\/\//i.test(u || '') ? u : ''; }

// ---- places, distance, rough travel time
const AREAS = { Yaba: [6.5095, 3.3711], Surulere: [6.4991, 3.355], Ikeja: [6.6018, 3.3515], Gbagada: [6.555, 3.392], Maryland: [6.572, 3.366], Ikoyi: [6.452, 3.435], 'Victoria Island': [6.4281, 3.4219], 'Lagos Island': [6.4541, 3.3947], Oniru: [6.428, 3.446], Lekki: [6.4474, 3.4723], Ajah: [6.467, 3.57], Festac: [6.466, 3.283], Ikorodu: [6.6194, 3.5105], Magodo: [6.62, 3.387], Ogba: [6.628, 3.343], Oshodi: [6.555, 3.343], Apapa: [6.4489, 3.359], Iganmu: [6.4746, 3.375], Ibadan: [7.3775, 3.947], Abuja: [9.0765, 7.3986], 'Port Harcourt': [4.8156, 7.0498] };
function km(a, b) { const p = Math.PI / 180, h = Math.sin((b[0] - a[0]) * p / 2) ** 2 + Math.cos(a[0] * p) * Math.cos(b[0] * p) * Math.sin((b[1] - a[1]) * p / 2) ** 2; return 2 * 6371 * Math.asin(Math.sqrt(h)); }
function trip(here, lat, lng) {
  if (!here || lat == null) return null;
  const road = km(here, [lat, lng]) * 1.35;
  const mins = road > 60 ? Math.round(road / 70 * 60 / 10) * 10 : Math.max(5, Math.round(road / 18 * 60 / 5) * 5);
  const t = mins >= 60 ? `${Math.floor(mins / 60)}h ${mins % 60 ? (mins % 60) + 'm' : ''}`.trim() : `${mins} min`;
  return { km: road, text: `${road < 1 ? '<1' : road.toFixed(0)} km · ~${t} by road` };
}
function directions(lat, lng) { return `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`; }
const HERE_KEY = 'dv.here';
function savedHere() { try { return JSON.parse(localStorage.getItem(HERE_KEY) || 'null'); } catch { return null; } }
function saveHere(v) { try { localStorage.setItem(HERE_KEY, JSON.stringify(v)); } catch {} }
function locateMe() {
  return new Promise((ok, no) => {
    if (!navigator.geolocation) return no(new Error('Your browser can’t share location. Pick your area instead.'));
    navigator.geolocation.getCurrentPosition((p) => ok({ label: 'you', ll: [p.coords.latitude, p.coords.longitude] }),
      () => no(new Error('Location is off. Pick your area instead.')), { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 });
  });
}


// ---- countdown text
function countdownText(s) {
  const ms = new Date(s) - Date.now();
  if (!(ms > 0)) return 'Happening now';
  const d = Math.floor(ms / 864e5), h = Math.floor(ms / 36e5) % 24, m = Math.floor(ms / 6e4) % 60;
  return d ? `${d}d ${h}h to go` : h ? `${h}h ${m}m to go` : `${m}m to go`;
}
function dateBadge(s) {
  if (!s) return '';
  const d = new Date(s), mon = d.toLocaleString('en-NG', { month: 'short', timeZone: 'Africa/Lagos' }).toUpperCase(), day = d.toLocaleString('en-NG', { day: 'numeric', timeZone: 'Africa/Lagos' });
  return `<div class="date"><small>${mon}</small><b>${day}</b></div>`;
}

// ---- icons (line style)
const I = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const ICONS = {
  discover: I('<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>'),
  host: I('<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4M16 3v4M3 10h18M12 13v5M9.5 15.5h5"/>'),
  plug: I('<path d="M12 3a7 7 0 0 1 7 7c0 3-2 5-4 6v3H9v-3c-2-1-4-3-4-6a7 7 0 0 1 7-7z"/><path d="M9 21h6"/>'),
  gift: I('<rect x="3" y="8" width="18" height="13" rx="2"/><path d="M12 8v13M3 12h18M12 8c-2-4-6-4-6-1s6 1 6 1zm0 0c2-4 6-4 6-1s-6 1-6 1z"/>'),
  search: I('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>'),
  pin: I('<path d="M12 21s7-6.2 7-12a7 7 0 1 0-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="9" r="2.5"/>'),
  heart: I('<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>'),
  friends: I('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.5-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><circle cx="17" cy="9" r="2.8"/><path d="M16 14.6c2.6.2 4.6 2 5.4 5.4"/>'),
  msg: I('<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.6A8 8 0 1 1 21 12z"/><path d="M8.5 11h7M8.5 14h4"/>'),
  me: I('<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4.5 4.5-6.5 8-6.5s7 2 8 6.5"/>'),
};
const HAT = `<svg class="hat" viewBox="0 0 60 48"><path d="M8 38 C14 14 34 2 52 12 C44 16 42 26 44 36 Z" fill="#e63946"/><rect x="4" y="34" width="44" height="11" rx="5.5" fill="#fff"/><circle cx="52" cy="12" r="6" fill="#fff"/></svg>`;
const LOGO_HTML = `<a class="logo" href="/discover.html" aria-label="DettyVibes home"><span class="d">d${HAT}</span>etty<span class="vb">vibes</span></a>`;

// ---- flat festive characters (original) and event art
const MHAT = (x, y, r = 0) => `<g transform="translate(${x} ${y}) rotate(${r})"><path d="M-22 0 Q-6 -46 26 -30 Q14 -18 18 0 Z" fill="#e5383b"/><rect x="-26" y="-4" width="50" height="12" rx="6" fill="#fff"/><circle cx="27" cy="-31" r="7" fill="#fff"/></g>`;
const EYES = (x, y, gap = 22) => `<g><circle cx="${x}" cy="${y}" r="10" fill="#fff"/><circle cx="${x + gap}" cy="${y}" r="10" fill="#fff"/><circle cx="${x + 3}" cy="${y + 2}" r="4.5" fill="#111"/><circle cx="${x + gap + 3}" cy="${y + 2}" r="4.5" fill="#111"/></g>`;
const MASCOTS = [
  // bauble
  `<svg viewBox="0 -22 120 144"><rect x="50" y="18" width="20" height="12" rx="3" fill="#f6b93b"/><circle cx="60" cy="68" r="40" fill="#ffd43b"/><path d="M22 60 Q60 80 98 60" stroke="#fff" stroke-width="5" fill="none" opacity=".7"/>${EYES(46, 66)}<path d="M50 88 Q60 96 70 88" stroke="#111" stroke-width="4" fill="none" stroke-linecap="round"/>${MHAT(64, 26, 14)}</svg>`,
  // gift box
  `<svg viewBox="0 -22 120 144"><rect x="20" y="44" width="80" height="64" rx="10" fill="#fff4e6"/><rect x="54" y="44" width="12" height="64" fill="#e5383b"/><rect x="16" y="36" width="88" height="16" rx="6" fill="#ffe0b8"/><path d="M60 36 C44 14 30 28 46 36 M60 36 C76 14 90 28 74 36" stroke="#e5383b" stroke-width="7" fill="none" stroke-linecap="round"/>${EYES(42, 74, 36)}<path d="M38 94 Q48 100 58 94" stroke="#111" stroke-width="4" fill="none" stroke-linecap="round"/></svg>`,
  // tree
  `<svg viewBox="0 -22 120 144"><polygon points="60,10 66,24 80,24 69,33 73,47 60,38 47,47 51,33 40,24 54,24" fill="#f6b93b"/><path d="M60 30 L96 92 H24 Z" fill="#2ecc71"/><path d="M60 52 L104 110 H16 Z" fill="#1f9d55"/><rect x="52" y="108" width="16" height="10" fill="#8a5a2b"/>${EYES(46, 78)}<path d="M50 96 Q60 104 70 96" stroke="#111" stroke-width="4" fill="none" stroke-linecap="round"/><circle cx="32" cy="100" r="5" fill="#e5383b"/><circle cx="88" cy="96" r="5" fill="#f6b93b"/><circle cx="76" cy="66" r="4" fill="#ff5d8f"/></svg>`,
  // snowball
  `<svg viewBox="0 -22 120 144"><circle cx="60" cy="70" r="40" fill="#f7f5ef"/>${EYES(44, 66)}<path d="M58 76 L76 80 L58 84 Z" fill="#f6b93b"/><path d="M46 94 Q60 102 74 94" stroke="#111" stroke-width="4" fill="none" stroke-linecap="round"/><path d="M28 98 Q60 112 92 98 L94 108 Q60 122 26 108 Z" fill="#e5383b"/>${MHAT(58, 34, -10)}</svg>`,
];

function hash(s) { let h = 0; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; }
function artHTML(e) {
  return safeUrl(e.flyer_url) ? `<img class="flyer" src="${esc(e.flyer_url)}" alt="Flyer for ${esc(e.title)}" loading="lazy">`
    : `<div class="char">${MASCOTS[hash((e.id || e.title) + 'm') % 4]}</div>`;
}
function colorOf(e) { return 'c' + (hash((e.id || e.title) + 'c') % 5); }
function tiles(s) {
  const ms = new Date(s) - Date.now();
  if (!(ms > 0)) return '<div class="tiles"><span class="live">● Happening now</span></div>';
  const d = Math.floor(ms / 864e5), h = Math.floor(ms / 36e5) % 24, m = Math.floor(ms / 6e4) % 60;
  const two = (n) => String(Math.min(n, 99)).padStart(2, '0').split('').map((x) => `<b>${x}</b>`).join('');
  return `<div class="tiles"><span class="hg">⌛</span>${two(d)}<i>Days</i>${two(h)}<i>Hours</i>${two(m)}<i>Mins</i></div>`;
}

// ---- layout: sidebar on desktop, bottom tabs on phones
function header(active, title) {
  if (active === 'meet' && /[?&]chat=/.test(location.search)) active = 'messages';
  if (!document.querySelector('link[href="/photo.css"]')) document.head.insertAdjacentHTML('beforeend', '<link rel="stylesheet" href="/photo.css">');
  let me = null; try { me = JSON.parse(localStorage.getItem('dv.me') || 'null'); } catch {}
  const face = me && me.img ? `<img class="meimg" src="${esc(me.img)}" alt="">` : `<span class="meimg none">${ICONS.me}</span>`;
  const meCard = `<a class="mecard ${active === 'me' ? 'on' : ''}" href="/me.html">${face}<span><b>${me && me.name ? esc(me.name) : 'Make your profile'}</b><small>${me && me.name ? 'My profile & friends' : 'Avatar, vibes, friends'}</small></span></a>`;
  const nav = [['discover', '/discover.html', 'Discover', ICONS.discover], ['host', '/host.html', 'Host an event', ICONS.host], ['santa', '/santa.html', 'Secret Santa', ICONS.gift], ['meet', '/meet.html', 'Friends', ICONS.friends], ['messages', '/messages.html', 'Messages', ICONS.msg], ['plug', '#plug', 'Ask Femi (AI)', ICONS.plug]];
  const tabs = [nav[0], nav[2], nav[4], nav[5], ['me', '/me.html', 'Me', me && me.img ? `<img class="tabme" src="${esc(me.img)}" alt="">` : ICONS.me]];
  const link = ([k, href, label, ic]) => `<a href="${href}" class="${active === k ? 'on' : ''}"${k === 'plug' ? ' data-plug' : ''}>${ic}<span>${label}</span></a>`;
  const main = document.querySelector('main');
  const shell = document.createElement('div');
  shell.className = 'shell';
  shell.innerHTML = `<aside class="side">${LOGO_HTML}<nav class="nav">${nav.map(link).join('')}</nav>
      ${meCard}</aside>
    <div class="main"><div class="mob">${LOGO_HTML}<a class="btn sm gold" href="/host.html">Host</a></div>
      <div class="topbar"><div class="title">${esc(title || 'Detty December, sorted.')}</div><div id="topslot"></div><a class="btn sm gold" href="/host.html">+ Host an event</a></div>
    </div>
    <nav class="tabbar">${tabs.map(([k, h, l, ic]) => link([k, h, l.replace(' an event', '').replace(' (AI)', '').replace('Secret Santa', 'Santa'), ic])).join('')}</nav>`;
  main.replaceWith(shell);
  const col = shell.querySelector('.main');
  col.appendChild(main);
  // in-app links to "/" mean the event list ("/" is now the landing page)
  main.addEventListener('click', (e) => { const a = e.target.closest('a[href="/"]'); if (a) { e.preventDefault(); location.href = '/discover.html'; } });
  col.insertAdjacentHTML('beforeend', '<footer><a href="/">What is DettyVibes?</a> · Merry Shipmas 2026 · Femi, our AI, runs on Fetch.ai Agentverse</footer>');
  plugSetup();
}

// ---- Femi, the in-app AI (same agent as on ASI:One)
const PLUG = { session: null, last: 0, timer: null, waiting: false, waitSince: 0, seen: new Set() };
const PLUG_HELLO = `<div class="msg bot">Heyy 👋 I'm Femi. Ask me what's on near you, or tell me about the party you wanna throw and I'll sort invites, RSVPs, potluck and Secret Santa. No cap.</div>`;
function newSessionId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(36).padStart(2, '0')).join('').replace(/[^a-z0-9]/g, '').slice(0, 32).padEnd(28, 'x');
}
function plugSession() {
  let s; try { s = localStorage.getItem('dv.plug'); } catch {}
  if (!s) { s = newSessionId(); try { localStorage.setItem('dv.plug', s); } catch {} }
  return s;
}
function md(t) {
  return esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/\*(.+?)\*/g, '<i>$1</i>')
    .replace(/(https:\/\/[^\s<]+)/g, (u) => `<a href="${u}" ${u.startsWith(location.origin) ? '' : 'target="_blank" rel="noopener"'}>${u.replace(/^https:\/\/(www\.)?/, '').slice(0, 42)}${u.length > 50 ? '…' : ''}</a>`)
    .replace(/\n/g, '<br>');
}
function plugSetup() {
  document.body.insertAdjacentHTML('beforeend', `<button class="fab" data-plug aria-label="Ask Femi, the DettyVibes AI">${HAT}<span>Ask Femi</span></button>
  <section class="plug" id="plug" aria-label="Chat with Femi" hidden>
    <header><div><b>Femi</b><span>Your Detty December AI · finds vibes, plans parties</span></div><div class="hb"><button class="new hist" type="button" aria-label="Your past chats with Femi">History</button><button class="new" type="button" aria-label="Start a new chat with Femi">＋ New</button><button class="x" aria-label="Close">✕</button></div></header>
    <div class="msgs" id="msgs">${PLUG_HELLO}</div>
    <div class="plist" id="plist" hidden></div>
    <div class="sugg" id="sugg"></div>
    <form id="plugf"><input id="plugin" autocomplete="off" placeholder="Ask Femi anything…" maxlength="1500"><button class="btn gold sm">Send</button></form>
    <a class="also" href="${AGENT_URL}" target="_blank" rel="noopener">Femi also lives on Fetch.ai Agentverse ↗</a>
  </section>`);
  document.addEventListener('click', (e) => { const t = e.target.closest('[data-plug]'); if (t) { e.preventDefault(); openPlug(t.dataset.plug || ''); } });
  $('#plug .x').onclick = () => { $('#plug').hidden = true; };
  $('#plug .new:not(.hist)').onclick = newPlugChat;
  $('#plug .hist').onclick = togglePlugHistory;
  $('#plugf').addEventListener('submit', (e) => { e.preventDefault(); sendPlug($('#plugin').value); });
  if (location.hash === '#plug') openPlug('');
}
function plugSuggestions() {
  const here = savedHere(); const area = here && here.label !== 'you' ? here.label : 'Yaba';
  $('#sugg').innerHTML = [`What's on near ${area} this weekend?`, 'Plan a Christmas hangout for 15 people', 'Run a Secret Santa for my friends'].map((q) => `<button class="chip" type="button">${esc(q)}</button>`).join('');
  $$('#sugg .chip').forEach((b) => (b.onclick = () => sendPlug(b.textContent)));
}
/* Past chats live on this phone: [{s: session, t: first message, at: time}] */
function plugList() { try { return JSON.parse(localStorage.getItem('dv.plug.list') || '[]'); } catch { return []; } }
function rememberChat(text) {
  const list = plugList().filter((c) => c.s !== PLUG.session);
  const old = plugList().find((c) => c.s === PLUG.session);
  list.unshift({ s: PLUG.session, t: (old && old.t) || String(text).slice(0, 70), at: Date.now() });
  try { localStorage.setItem('dv.plug.list', JSON.stringify(list.slice(0, 25))); } catch {}
}
function switchPlugChat(session, fresh) {
  try { localStorage.setItem('dv.plug', session); } catch {}
  PLUG.session = session; PLUG.last = 0; PLUG.seen = new Set(); PLUG.waiting = false; PLUG.waitSince = 0;
  $('#plist').hidden = true; $('#msgs').hidden = false; $('#sugg').hidden = false; $('#plug .hist').classList.remove('on');
  $('#msgs').innerHTML = PLUG_HELLO; $('#sugg').innerHTML = '';
  if (fresh) plugSuggestions(); else pollPlug(true);
  $('#plugin').value = ''; $('#plugin').focus();
}
/* Fresh conversation: new session id, so Femi starts with no memory of the old chat. */
function newPlugChat() { switchPlugChat(newSessionId(), true); }
function ago(ms) {
  const m = Math.round((Date.now() - ms) / 60000);
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : new Date(ms).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}
function togglePlugHistory() {
  const box = $('#plist'), open = box.hidden;
  if (!open) { box.hidden = true; $('#msgs').hidden = false; $('#sugg').hidden = false; $('#plug .hist').classList.remove('on'); return; }
  const list = plugList();
  box.innerHTML = '<p class="ph">Your chats with Femi on this phone</p>' + (list.length
    ? list.map((c) => `<button type="button" class="pitem${c.s === PLUG.session ? ' cur' : ''}" data-s="${esc(c.s)}"><b>${esc(c.t)}</b><span>${c.s === PLUG.session ? 'Open now · ' : ''}${ago(c.at)}</span></button>`).join('')
    : '<p class="muted ph">No chats yet. Ask Femi something to start one.</p>');
  $$('#plist .pitem').forEach((b) => (b.onclick = () => switchPlugChat(b.dataset.s, false)));
  box.hidden = false; $('#msgs').hidden = true; $('#sugg').hidden = true; $('#plug .hist').classList.add('on');
}
function openPlug(prefill) {
  if (!PLUG.session || PLUG.last === 0) plugSuggestions();
  $('#plug').hidden = false; PLUG.session = plugSession();
  if (!PLUG.timer) { pollPlug(); PLUG.timer = setInterval(pollPlug, 2000); }
  if (prefill) sendPlug(prefill); else $('#plugin').focus();
}
function addMsg(role, html) { const m = $('#msgs'); m.insertAdjacentHTML('beforeend', `<div class="msg ${role}">${html}</div>`); m.scrollTop = m.scrollHeight; }
async function sendPlug(text) {
  text = String(text || '').trim(); if (!text) return;
  $('#plugin').value = ''; $('#sugg').innerHTML = ''; addMsg('me', esc(text));
  try {
    const id = await rpc('send_chat', { p_session: PLUG.session, p_body: text });
    if (id) PLUG.seen.add(Number(id));
    rememberChat(text); PLUG.waiting = true; PLUG.waitSince = Date.now(); showTyping();
  }
  catch (e) { addMsg('bot', esc(e.message)); }
}
function showTyping() { if (!$('#typing')) addMsg('bot typing" id="typing', '<span></span><span></span><span></span>'); }
async function pollPlug(force) {
  if (!force && $('#plug').hidden && !PLUG.waiting) return;
  if (!PLUG.session) PLUG.session = plugSession();
  try {
    const asked = PLUG.session, first = PLUG.last === 0;
    const rows = await rpc('get_chat', { p_session: asked, p_after: PLUG.last });
    if (asked !== PLUG.session) return;
    if (first && rows.length) $('#sugg').innerHTML = '';
    for (const r of rows) {
      PLUG.last = Math.max(PLUG.last, r.id);
      if (PLUG.seen.has(Number(r.id))) continue;
      PLUG.seen.add(Number(r.id));
      if (r.role === 'user') addMsg('me', esc(r.body));
      else { const t = $('#typing'); if (t) t.remove(); addMsg('bot', md(r.body)); PLUG.waiting = false; }
    }
    if (first && rows.length && !plugList().some((c) => c.s === asked)) { const u = rows.find((r) => r.role === 'user'); if (u) rememberChat(u.body); }
    if (first && rows.length && rows[rows.length - 1].role === 'user') { PLUG.waiting = true; PLUG.waitSince = Date.now(); showTyping(); }
    if (PLUG.waiting && Date.now() - PLUG.waitSince > 25000 && !$('#slow')) addMsg('bot" id="slow', 'Femi is taking a sec… still on it. 🙏');
  } catch {}
}
