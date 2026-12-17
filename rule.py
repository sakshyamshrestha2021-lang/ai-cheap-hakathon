
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Arena</title>
<style>
body{margin:0;font-family:system-ui,sans-serif;background:#14112b;color:#eeedf7}
nav{display:flex;flex-wrap:wrap;gap:1rem;padding:1rem;border-bottom:3px solid #c6f432}
nav a,a{color:#c6f432}
main{max-width:46rem;margin:auto;padding:1rem}
.card{background:#211d44;padding:1rem;margin:1rem 0;border-radius:8px}
input,select,textarea,button{font:inherit;padding:.5rem;margin:.25rem 0;border-radius:6px;border:1px solid #6a63a8;box-sizing:border-box;max-width:100%}
.stack input,.stack select,.stack textarea{display:block;width:100%}
button{background:#c6f432;color:#14112b;border:0;cursor:pointer}
p{overflow-wrap:anywhere}
#msg{position:fixed;bottom:1rem;left:1rem;right:1rem;text-align:center}
#msg:not(:empty){background:#fff;color:#14112b;padding:.75rem;border-radius:6px}
</style>
</head>
<body>
<nav><strong>Arena</strong><a href="#">Tournaments</a><a href="#feed">Feed</a><a href="#me">Profile</a><a href="#mod">Moderation</a><a href="#login">Log in</a></nav>
<main id="view"></main>
<div id="msg" role="status"></div>
<script>
const view = document.getElementById('view');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const store = localStorage;

function say(text) {
  document.getElementById('msg').textContent = text;
  setTimeout(() => document.getElementById('msg').textContent = '', 3500);
}

async function api(path, method = 'GET', body) {
  const res = await fetch(path, {method, body: body && JSON.stringify(body),
    headers: {'Content-Type': 'application/json', Authorization: store.getItem('token') || ''}});
  const data = await res.json().catch(() => ({}));
  if (res.ok) return data;
  if (res.status === 401) store.removeItem('token');
  throw new Error(data.error || 'Request failed');
}

const input = (name, label, value = '', attrs = 'type="text"') =>
  `<label>${label}<input name="${name}" value="${esc(value)}" ${attrs}></label>`;
const select = (name, label, options) =>
  `<label>${label}<select name="${name}">${options.map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select></label>`;
const button = (path, text) => `<button type="button" data-post="${path}">${text}</button>`;
const me = () => store.getItem('token') ? api('/me').catch(() => null) : null;

const pages = {
  login: () => `<h1>Log in or sign up</h1><form class="stack" data-api="/login">
    ${input('username', 'Username', '', 'required')}
    ${input('password', 'Password (8+ characters)', '', 'type="password" minlength="8" required')}
    ${select('role', 'Role (sign up only)', [['player', 'Player'], ['hoster', 'Hoster']])}
    <button>Log in</button> <button data-path="/register">Sign up</button></form>`,

  async '' () {
    const u = await me(), list = await api('/tournaments');
    const host = u?.role !== 'hoster' ? '' : `<details class="card"><summary>Host a tournament</summary>
      <form class="stack" data-api="/tournaments">
      ${input('title', 'Title', '', 'required')}${input('game', 'Game', '', 'required')}
      ${input('prize', 'Prize pool')}${input('start', 'Start date', '', 'type="date" required')}
      ${input('slots', 'Max slots', 8, 'type="number" min="2" max="128"')}
      ${select('format', 'Format', [['single', 'Single elimination'], ['double', 'Double elimination'], ['round_robin', 'Round robin']])}
      <button>Create tournament</button></form></details>`;
    return `<h1>Tournaments</h1>${host}` + (list.map(t => `<div class="card">
      <h2><a href="#t/${t.id}">${esc(t.title)}</a></h2>
      <p>${esc(t.game)}, ${t.format.replace('_', ' ')}, starts ${esc(t.start)}</p>
      <p>Prize: ${esc(t.prize || 'none')}. Slots: ${t.taken}/${t.slots}. Host: ${esc(t.org || 'unnamed')}${t.verified ? ' ✔' : ''}</p>
      </div>`).join('') || '<p>No tournaments yet. Hosts can create the first one.</p>');
  },

  async t(id) {
    const u = await me(), t = await api(`/tournaments/${id}`);
    const names = Object.fromEntries(t.regs.map(r => [r.id, r.name]));
    const mine = t.regs.filter(r => u && r.user_id === u.id).map(r => r.id);
    const official = u && (u.role === 'admin' || u.id === t.host);
    let html = `<h1>${esc(t.title)}</h1><p>Entrants: ${esc(Object.values(names).join(', ') || 'none yet')}</p>`;
    if (u?.role === 'player' && t.open && !mine.length)
      html += `<form data-api="/tournaments/${id}/join">${input('team', 'Team name (blank for solo) ')} <button>Register</button></form>`;
    if (official)
      html += `<form data-api="/tournaments/${id}/next_round">${input('minutes', 'Check-in minutes ', 15, 'type="number" min="1"')} <button>Start next round</button></form>`;
    for (const m of t.matches) {
      const a = esc(names[m.a] || 'removed'), b = m.b ? esc(names[m.b] || 'removed') : 'bye';
      const url = `/matches/${m.id}`, playing = mine.includes(m.a) || mine.includes(m.b);
      html += `<div class="card"><p>Round ${m.round}: ${a} vs ${b}${m.sa === null ? '' : `, ${m.sa} to ${m.sb}`} (${m.status})</p>`;
      if (m.b && m.status !== 'confirmed') {
        if (m.until) html += `<p>Checked in: ${a} ${m.ca ? 'yes' : 'no'}, ${b} ${m.cb ? 'yes' : 'no'}. ${Math.max(0, Math.floor(m.until - Date.now() / 1000) / 60 | 0)} min left</p>`;
        if (playing) html += button(url + '/checkin', 'Check in');
        if (playing || official)
          html += `<form data-api="${url}/report">${input('sa', a + ' ', '', 'type="number" min="0" required')} ${input('sb', b + ' ', '', 'type="number" min="0" required')}
            ${playing ? '<button>Report score</button>' : ''}
            ${official ? `<button data-path="${url}/confirm">Set final score</button>` : ''}</form>`;
        if (official && m.status === 'reported') html += button(url + '/confirm', 'Confirm report');
      }
      html += '</div>';
    }
    return html;
  },

  async feed() {
    const posts = await api('/posts');
    return `<h1>Community feed</h1><form class="stack" data-api="/posts">
      ${select('tag', 'Tag', ['LFT', 'LFP', 'Scrim', 'Highlight', 'Announcement'].map(x => [x, x]))}
      <textarea name="body" placeholder="What’s happening?" required></textarea><button>Post</button></form>` +
      posts.map(p => `<div class="card"><p><strong>${p.tag}</strong> ${esc(p.username)}</p><p>${esc(p.body)}</p>
      ${p.comments.map(c => `<p>↳ ${esc(c.username)}: ${esc(c.body)}</p>`).join('')}
      <form data-api="/posts/${p.id}/comment"><input name="body" aria-label="Comment" placeholder="Comment" required> <button>Send</button></form>
      ${button(`/posts/${p.id}/like`, `Like (${p.likes})`)} ${button(`/posts/${p.id}/report`, 'Report')}</div>`).join('');
  },

  async me() {
    const u = await api('/me');
    let fields = '';
    if (u.role === 'player')
      fields = input('ign', 'In-game name / ID', u.ign) + input('rank', 'Rank', u.rank) + input('game_role', 'In-game role', u.game_role) +
        input('team', 'Team', u.team) + `<label><input type="checkbox" name="lft" ${u.lft ? 'checked' : ''} style="display:inline;width:auto"> Looking for team</label>`;
    if (u.role === 'hoster') fields = input('org', 'Organization name', u.org);
    return `<h1>${esc(u.username)} (${u.role})${u.verified ? ' ✔' : ''}</h1>
      ${fields && `<form class="stack" data-api="/me" data-method="PUT">${fields}<button>Save profile</button></form>`}
      <h2>Notifications</h2>${u.notes.map(n => `<p>${esc(n.text)}</p>`).join('') || '<p>Nothing yet.</p>'}`;
  },

  async mod() {
    const u = await api('/me'), d = await api('/mod');
    return '<h1>Moderation</h1>' + d.users.map(x => `<p>${esc(x.username)}${x.banned ? ' (banned)' : ''}
      ${button(`/mod/${x.id}/ban`, x.banned ? 'Unban' : 'Ban')}
      ${u.role === 'admin' && x.role === 'hoster' ? button(`/mod/${x.id}/verify`, x.verified ? 'Unverify' : 'Verify') : ''}</p>`).join('') +
      d.reports.map(r => `<div class="card"><p>Reported post by user #${r.user_id}: ${esc(r.body)}</p></div>`).join('');
  }
};

async function render() {
  const hash = location.hash.slice(1), [name, id] = hash.split('/');
  try {
    const html = await (pages[name] || pages[''])(id);
    if (hash === location.hash.slice(1)) view.innerHTML = html;
  } catch (e) {
    view.innerHTML = `<p>${esc(e.message)}. <a href="#login">Log in</a></p>`;
  }
}

view.addEventListener('submit', async e => {
  e.preventDefault();
  const form = e.target, path = e.submitter?.dataset.path || form.dataset.api;
  const body = Object.fromEntries(new FormData(form));
  if (form.elements.lft) body.lft = form.elements.lft.checked ? 1 : 0;
  try {
    let res = await api(path, form.dataset.method || 'POST', body);
    if (path === '/register') res = await api('/login', 'POST', body);
    if (res.token) { store.setItem('token', res.token); location.hash = 'me'; }
    else { say('Done'); render(); }
  } catch (err) { say(err.message); }
});

view.addEventListener('click', async e => {
  const path = e.target.dataset.post;
  if (!path) return;
  try { await api(path, 'POST', {}); say('Done'); render(); }
  catch (err) { say(err.message); }
});

addEventListener('hashchange', render);
render();
</script>
</body>
</html>
