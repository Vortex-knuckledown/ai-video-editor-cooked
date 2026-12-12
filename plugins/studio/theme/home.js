// studio layout for the cooked. page: a create-first Home and a slim sidebar. Loaded in <head> by review.py themed()
// when this file exists; home.html calls studioHero() where its own Home heading was.
(function () {
  try { if (localStorage.getItem('ave-rail') === null) localStorage.setItem('ave-rail', '1'); } catch (e) {}   // the slim sidebar, until the user opens it

  var LENS = [[30, '30 s'], [60, '60 s'], [180, '3 min'], [300, '5 min']];
  var hero = { text: '', len: 60 };
  window.studioHeroState = hero;

  // Go: the New video panel opens already filled in. Nothing starts until the user presses its own button.
  window.studioGo = function () {
    var t = (hero.text || '').trim();
    var box = document.getElementById('cfq');
    if (t.length < 8) { if (box) { box.focus(); box.classList.add('shake'); setTimeout(function () { box.classList.remove('shake'); }, 500); } return; }
    rgo('new');
    if (hero.len > 90) { setKind('long'); nv.long.text = t; nv.long.minutes = Math.round(hero.len / 60); }
    else { setKind('prompt'); nv.prompt.text = t; nv.prompt.length = hero.len; }
    hero.text = '';
    render();
  };
  window.studioKind = function (k) { rgo('new'); setKind(k); render(); };

  // ---- Home: one box. What is in it decides what it does.
  //   words            -> an animated video (up to 60 s) or a long video, at the length picked
  //   video files      -> Edit my clips, with the words as a note for the edit
  //   a link           -> Make one like this, or Clip it into shorts
  var URLRE = /^https?:\/\/\S+$/i;
  function mode() { var t = (hero.text || '').trim(); return URLRE.test(t) ? 'link' : 'text'; }
  function rowHTML() {
    if (mode() === 'link') {
      return '<div class="cf-hint">A link. What should happen with it?</div><div class="cf-acts"><button class="b2 cf-go" onclick="studioLink(\'stream\')">Clip it into shorts</button>' +
        '<button class="b1 cf-go" onclick="studioLink(\'like\')">Make one like this</button></div>';
    }
    var lens = LENS.map(function (l) { return '<button class="pill ' + (hero.len === l[0] ? 'on' : '') + '" onclick="studioLen(' + l[0] + ')">' + l[1] + '</button>'; }).join('');
    return '<div class="cf-lens"><label class="cf-add" title="Add your clips"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 11.5 12.4 19a5 5 0 0 1-7-7l8-8a3.4 3.4 0 0 1 4.8 4.8l-8 8a1.8 1.8 0 0 1-2.5-2.5l7.3-7.3"/></svg>Add clips' +
      '<input type="file" multiple accept="video/*,.mov,.mkv,.mp4" class="hide" onchange="var f=[].slice.call(this.files);this.value=\'\';studioFiles(f)"></label>' +
      '<span class="cf-sep"></span><span class="cf-lab">Length</span>' + lens + '</div><button class="b1 cf-go" onclick="studioGo()">Create video</button>';
  }
  window.studioTyped = function (el) { var was = mode(); hero.text = el.value; if (mode() !== was) { var r = document.getElementById('cf-row'); if (r) r.innerHTML = rowHTML(); } };
  window.studioLen = function (n) { hero.len = n; var r = document.getElementById('cf-row'); if (r) r.innerHTML = rowHTML(); };
  // your own clips: the same path as the old drop zone (New video, Edit my clips), carrying what you typed as the note
  window.studioFiles = function (files) {
    files = [].slice.call(files || []).filter(function (f) { return /^video\//.test(f.type) || /\.(mov|mp4|m4v|mkv|webm|avi)$/i.test(f.name); });
    if (!files.length) { try { toast('Drop video files here. Pictures and links go in on the next screen.'); } catch (e) {} return; }
    var note = (hero.text || '').trim();
    rgo('new'); setKind('clips');
    if (note && !URLRE.test(note)) nv.note = note;
    hero.text = '';
    chooseFiles(files);
  };
  window.studioLink = function (kind) {
    var u = (hero.text || '').trim(); hero.text = '';
    rgo('new'); setKind(kind);
    if (kind === 'like') nv.like.link = u; else nv.stream.links = u;
    render();
  };
  window.studioDrag = function (e, on) {
    if (e.dataTransfer && [].indexOf.call(e.dataTransfer.types || [], 'Files') < 0) return;
    e.preventDefault(); e.stopPropagation();
    var b = document.getElementById('cf-box'); if (b) b.classList.toggle('over', !!on);
    if (on === 'drop') { if (b) b.classList.remove('over'); studioFiles(e.dataTransfer.files); }
  };
  // topic ideas: the app goes on YouTube for a niche and shows what people are watching on it
  var ideas = { open: false, niche: '', busy: false, d: null };
  var post = function (u, b) { return fetch(u, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) }).then(function (r) { return r.json(); }); };
  window.studioIdeas = function (on) { ideas.open = on; render(); if (on) setTimeout(function () { var i = document.getElementById('cf-niche'); if (i) i.focus(); }, 30); };
  window.studioIdeasFind = function () {
    var i = document.getElementById('cf-niche'); ideas.niche = (i ? i.value : ideas.niche).trim();
    if (ideas.niche.length < 3) return;
    ideas.busy = true; ideas.d = null; render();
    post('/studio/ideas', { niche: ideas.niche }).then(function (d) { ideas.busy = false; ideas.d = d; render(); }).catch(function () { ideas.busy = false; ideas.d = { ok: false, msg: 'That did not work. Try again.' }; render(); });
  };
  window.studioIdeaUse = function (k) {
    var x = ideas.d && ideas.d.ideas[k]; if (!x) return;
    hero.text = x.title; hero.len = Math.max(hero.len || 0, 180); ideas.open = false; render();
    setTimeout(function () { var b = document.getElementById('cfq'); if (b) { b.focus(); b.select(); } }, 30);
  };
  function fmtViews(n) { return n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'K' : String(n); }
  function ideasHTML() {
    if (!ideas.open) return '<button class="cf-wait" style="margin-top:10px" onclick="studioIdeas(true)">Not sure what to make?<span>Find topics people are watching</span></button>';
    var d = ideas.d;
    var list = !d ? '' : !d.ok ? '<p class="cf-idea-msg">' + esc(d.msg || '') + '</p>' : '<div class="cf-ideas">' + d.ideas.map(function (x, k) {
      return '<button class="cf-idea" onclick="studioIdeaUse(' + k + ')"><b>' + esc(x.title) + '</b><span>' + fmtViews(x.views) + ' views · ' + esc(x.by) + ' · ' + x.minutes + ' min' + (x['new'] ? ' · recent' : '') + '</span></button>';
    }).join('') + '</div><p class="cf-idea-msg">Pick one to start from its topic. Your video is researched and written fresh; nothing is copied from theirs.</p>';
    return '<div class="cf-ideabox"><div class="cf-idearow"><input id="cf-niche" class="input" placeholder="A niche: space, Bollywood, personal finance, fitness…" value="' + esc(ideas.niche) + '" onkeydown="if(event.key===\'Enter\')studioIdeasFind()">' +
      '<button class="b1" onclick="studioIdeasFind()"' + (ideas.busy ? ' disabled' : '') + '>' + (ideas.busy ? 'Looking on YouTube…' : 'Find topics') + '</button><button class="b2" onclick="studioIdeas(false)">Close</button></div>' + list + '</div>';
  }
  // Home's last section: the newest videos as rows (picture, name, where it stands, Open), so what is waiting for you
  // is a list you can act on and not a count in a pill. The words for each are home.html's own (its video card's).
  function recentHTML(vids, waiting) {
    vids = (vids || []).slice().sort(function (a, b) { return (b.updated || 0) - (a.updated || 0); });
    if (!vids.length) return '';
    var box = document.createElement('div');
    var rows = vids.slice(0, 4).map(function (v) {
      var meta = '', st = '', cls = '';
      try { box.innerHTML = vCard(v); meta = (box.querySelector('.mt') || {}).textContent || ''; var e = box.querySelector('.stt'); st = e ? e.textContent : ''; cls = e ? e.className.replace('stt', '').trim() : ''; } catch (e) {}
      return '<div class="hr-row" role="button" tabindex="0" onclick="openVideo(' + J(v.dir) + ')" onkeydown="if(event.key===\'Enter\'&&event.target===this)openVideo(' + J(v.dir) + ')">' +
        '<span class="hr-pic" style="background-image:url(\'' + esc(v.thumb || '') + '\')"></span><span class="hr-tx"><b>' + esc(v.name) + '</b><span>' + esc(meta) + '</span></span>' +
        '<span class="hr-st ' + cls + '">' + esc(st) + '</span><span class="hr-open">Open</span></div>';
    }).join('');
    return '<section class="hr"><h2>Recent videos<span>' + (waiting ? waiting + ' waiting for you' : '') + '</span><button type="button" onclick="rgo(\'videos\')">All videos</button></h2><div class="hr-list">' + rows + '</div></section>';
  }
  window.studioHome = function (vids) {
    var kinds = KINDS.map(function (k) {
      return '<button class="cf-kind" onclick="studioKind(\'' + k[0] + '\')"><span class="cf-art"><svg viewBox="0 0 120 64" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        KART[k[0]] + '</svg></span><b>' + esc(k[1]) + '</b><span class="cf-sub">' + esc(k[2]) + '</span></button>';
    }).join('');
    var waiting = 0; try { waiting = (vids || []).filter(function (v) { return ['cut', 'approve', 'edit', 'ask'].indexOf(vPh(v)) >= 0 && !(vPh(v) === 'edit' && v.exported); }).length; } catch (e) {}
    return '<div class="pgc cf-home" ondragover="studioDrag(event, true)" ondragleave="studioDrag(event, false)" ondrop="studioDrag(event, \'drop\')"><div class="cf">' +
      '<h1>What do you want to make?</h1>' +
      '<p class="cf-lede">Describe a video, drop in your clips, or paste a link.</p>' +
      '<div class="cf-box" id="cf-box"><textarea id="cfq" rows="2" placeholder="A 60 second explainer on how black holes form…" ' +
      'oninput="studioTyped(this)" onkeydown="if(event.key===\'Enter\'&&(event.metaKey||event.ctrlKey)){event.preventDefault();if(!/^https?:/i.test(this.value.trim()))studioGo()}">' + esc(hero.text) + '</textarea>' +
      '<div class="cf-row" id="cf-row">' + rowHTML() + '</div><div class="cf-drop">Drop your clips to edit them</div></div>' +
      (window.studioResLine ? window.studioResLine() : '') +
      ideasHTML() +
      '<div class="cf-kinds">' + kinds + '</div>' + recentHTML(vids, waiting) + '</div></div>';
  };
  window.studioHero = window.studioHome;

  // a redraw of the page must not take the box out from under someone typing in it
  var had = false, sel = 0;
  document.addEventListener('focusin', function (e) { had = e.target && e.target.id === 'cfq'; });
  document.addEventListener('focusout', function (e) { if (e.target && e.target.id === 'cfq') { sel = e.target.selectionStart || 0; setTimeout(function () { var b = document.getElementById('cfq'); if (had && b && document.activeElement === document.body) { b.focus(); try { b.setSelectionRange(sel, sel); } catch (x) {} } }, 0); } });
  document.addEventListener('mousedown', function (e) { if (!(e.target && e.target.id === 'cfq')) had = false; }, true);
})();

// ============================================================ icons, the Library section, the bell, the Claude account
(function () {
  var get = function (u) { return fetch(u, { credentials: 'same-origin' }).then(function (r) { return r.json(); }); };
  var send = function (u, b) { return fetch(u, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) }).then(function (r) { return r.json(); }); };
  var redraw = function () { try { ui.forceR = true; render(); } catch (e) {} };

  // ---- one icon set, drawn on the same grid with the same weight
  var ICONS = {
    home: '<path d="M3.5 10.8 12 3.5l8.5 7.3"/><path d="M5.5 9.6V19a1.5 1.5 0 0 0 1.5 1.5h2.8v-5.6h4.4v5.6H17a1.5 1.5 0 0 0 1.5-1.5V9.6"/>',
    videos: '<rect x="3" y="4.5" width="18" height="15" rx="3.5"/><path d="m10.2 9.2 4.6 2.8-4.6 2.8z" fill="currentColor" stroke-width="1.2"/>',
    styles: '<path d="m11 3.5 1.9 4.9 4.9 1.9-4.9 1.9L11 17.1l-1.9-4.9-4.9-1.9 4.9-1.9z"/><path d="m18.3 15.3.8 2.1 2.1.8-2.1.8-.8 2.1-.8-2.1-2.1-.8 2.1-.8z"/>',
    brand: '<path d="M12 3.2c3.3 3.7 5.7 6.5 5.7 9.6a5.7 5.7 0 0 1-11.4 0c0-3.1 2.4-5.9 5.7-9.6z"/><path d="M9.3 13.4a2.8 2.8 0 0 0 2.2 2.6"/>',
    skill: '<path d="M13.2 2.8 5 13.6h5.8l-1 7.6 8.2-10.8h-5.8z"/>',
    library: '<path d="M12 2.8 20.2 7v10L12 21.2 3.8 17V7z"/><path d="M3.8 7 12 11.2 20.2 7M12 11.2v10"/>',
    term: '<path d="M3 12h3.8l2.4-6.6 4.8 13.2 2.4-6.6H21"/>',
    gear: '<path d="M4 7.5h9.2M17.6 7.5H20M4 16.5h2.4M10.8 16.5H20"/><circle cx="15.4" cy="7.5" r="2.2"/><circle cx="8.6" cy="16.5" r="2.2"/>',
    bell: '<path d="M6.2 16.4V11a5.8 5.8 0 1 1 11.6 0v5.4l1.6 2.1H4.6z"/><path d="M10 20.6a2.1 2.1 0 0 0 4 0"/>',
    x: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    trends: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    radar: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><path d="M12 12l6.4-6.4"/>',
    channel: '<circle cx="12" cy="12" r="2.2"/><path d="M7.6 16.4a6.2 6.2 0 0 1 0-8.8M16.4 7.6a6.2 6.2 0 0 1 0 8.8M4.8 19.2a10.2 10.2 0 0 1 0-14.4M19.2 4.8a10.2 10.2 0 0 1 0 14.4"/>'
  };
  document.addEventListener('DOMContentLoaded', function () {
    try { for (var k in ICONS) IC[k] = ICONS[k]; } catch (e) {}
    var fav = document.querySelector('link[rel=icon]');
    if (fav) fav.href = "data:image/svg+xml," + encodeURIComponent(LOGO.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" '));
    bellMount();
    redraw();
  });
  // the mark: a frame with a play head cut out of it
  var LOGO = '<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="14" style="fill:var(--ink,#0A0A0A)"/>' +
    '<path d="M19 22a5 5 0 0 1 5-5h9M45 42a5 5 0 0 1-5 5h-9M19 31v11a5 5 0 0 0 5 5M45 33V22a5 5 0 0 0-5-5" fill="none" style="stroke:var(--onink,#FFFFFF)" stroke-width="4.2" stroke-linecap="round"/>' +
    '<path d="M27.5 24.5 40 32l-12.5 7.5z" style="fill:var(--onink,#FFFFFF)"/></svg>';
  window.studioLogo = LOGO;

  // ---- Library: a section of the app, not a window
  var lib = { d: null, tab: 'worlds', at: 0 };
  function libLoad() { lib.at = Date.now(); get('/studio/library?json=1').then(function (d) { lib.d = d; redraw(); }).catch(function () {}); }
  window.studioLibTab = function (t) { lib.tab = t; lib.q = ''; redraw(); };
  // the clip downloader: a link and a from/to time become a clip kept in the library
  var clips = { d: null, at: 0, f: { url: '', start: '', end: '' }, msg: '' };
  function clipsLoad() { clips.at = Date.now(); get('/studio/clips').then(function (d) { var was = JSON.stringify(clips.d); clips.d = d; if (was !== JSON.stringify(d)) redraw(); if (d.busy && d.busy.length) setTimeout(clipsLoad, 3000); }).catch(function () {}); }
  window.studioClipSet = function (k, v) { clips.f[k] = v; };
  window.studioClipGet = function () {
    clips.msg = '';
    send('/studio/clips', clips.f).then(function (r) { if (!r.ok) { clips.msg = r.msg || 'That did not start.'; redraw(); return; } clips.f = { url: '', start: '', end: '' }; clipsLoad(); redraw(); });
  };
  window.studioClipCopy = function (p) { try { navigator.clipboard.writeText(p); } catch (e) {} };
  // The Library page: the same heading and tabs as Skills. Worlds have pictures, so they are a grid; characters and
  // props have none, so they are a list (name, what it is, its movements or tags), not rows of empty tiles.
  function lbxTags(x) {
    if (x.moves) return x.moves.slice(0, 6).map(function (m) { return m.replace(/_/g, ' '); }).join(', ') + (x.moves.length > 6 ? ' and ' + (x.moves.length - 6) + ' more' : '');
    return String(x.text || '').split(',').map(function (s) { return s.trim(); }).filter(function (s) { return s && !/^collection:/.test(s); }).join(', ');
  }
  function lbxHit(x, q) { return !q || (x.name + ' ' + (x.text || '') + ' ' + (x.moves || []).join(' ')).toLowerCase().indexOf(q) >= 0; }
  function lbxBody() {
    var d = lib.d || { worlds: [], characters: [], props: [] }, q = (lib.q || '').trim().toLowerCase(), k = lib.tab;
    var xs = (d[k] || []).filter(function (x) { return lbxHit(x, q); });
    if (!xs.length) return '<p class="skp-none">' + (!lib.d ? 'Loading…' : q ? 'Nothing matches.' : 'Nothing here yet.') + '</p>';
    if (k === 'worlds') return '<div class="lbx-grid">' + xs.map(function (x) {
      return '<figure class="lbx-world"><span' + (x.pic ? ' style="background-image:url(\'' + esc(x.pic) + '\')"' : '') + '></span><figcaption><b>' + esc(x.name) + '</b><p>' + esc(x.text || '') + '</p></figcaption></figure>';
    }).join('') + '</div>';
    var head = k === 'characters' ? ['Character', 'What it is', 'Movements'] : ['Prop', 'Tags', ''];
    return '<div class="lbx-list lbx-' + k + '"><div class="lbx-row lbx-th"><span>' + head[0] + '</span><span>' + head[1] + '</span>' + (head[2] ? '<span>' + head[2] + '</span>' : '') + '</div>' + xs.map(function (x) {
      return '<div class="lbx-row"><b>' + esc(x.name) + '</b>' + (k === 'characters' ? '<span>' + esc(x.text || '') + '</span><span class="lbx-dim">' + esc(lbxTags(x)) + '</span>' : '<span>' + esc(lbxTags(x) || (x.textures ? 'Textures only' : '')) + '</span>') + '</div>';
    }).join('') + '</div>';
  }
  window.studioLibFind = function (v) { lib.q = v; var e = document.getElementById('lbx-body'); if (e) e.innerHTML = lbxBody(); };
  function clipsView() {
    if (!clips.d || Date.now() - clips.at > 15000) clipsLoad();
    var d = clips.d || { clips: [], busy: [], last: '' }, f = clips.f;
    var inp = function (k, label, ph, cls) { return '<label class="lbx-fld ' + cls + '"><span>' + label + '</span><input id="lbx-' + k + '" placeholder="' + ph + '" value="' + esc(f[k]) + '" autocomplete="off" spellcheck="false" oninput="studioClipSet(\'' + k + '\', this.value)" onkeydown="if(event.key===\'Enter\')studioClipGet()"></label>'; };
    var rows = d.clips.map(function (c) {
      return '<div class="lbx-row"><b>' + esc(c.title) + '</b><span>' + esc([c.by, c.seconds ? Math.round(c.seconds) + ' s' : '', c.mb + ' MB'].filter(Boolean).join(' · ')) + '</span><button type="button" class="skp-btn" onclick="studioClipCopy(' + J(c.path) + ');toast(\'Path copied.\')">Copy path</button></div>';
    }).join('');
    return '<section class="lbx-form"><h2>Download a clip</h2><div class="lbx-flds">' + inp('url', 'Video link', 'YouTube, Vimeo, X or TikTok', 'lbx-url') + inp('start', 'From', '1:20', 'lbx-t') + inp('end', 'To', '1:45', 'lbx-t') +
      '<button type="button" class="skp-new" onclick="studioClipGet()">Download clip</button></div>' +
      (clips.msg || d.last ? '<p class="lbx-err" role="alert">' + esc(clips.msg || d.last) + '</p>' : '') +
      (d.busy.length ? '<p class="lbx-hint">Downloading ' + d.busy.length + ' clip' + (d.busy.length > 1 ? 's' : '') + '…</p>' : '') +
      '<p class="lbx-hint">Leave From and To empty for the whole video. To use a clip in a Long video, add the clips folder under Your own clips. Publishing other people\'s footage is your call.</p></section>' +
      '<section><h2 class="lbx-h">Your clips<span>' + d.clips.length + '</span><button type="button" class="skp-btn" onclick="send(\'/studio/clips/reveal\', {})">Show the folder</button></h2>' +
      (rows ? '<div class="lbx-list lbx-clips">' + rows + '</div>' : '<p class="skp-none">' + (clips.d ? 'No clips yet. Paste a link above to save your first one.' : 'Loading…') + '</p>') + '</section>';
  }
  window.studioLibraryView = function () {
    if (!lib.d || Date.now() - lib.at > 15000) libLoad();
    var d = lib.d || {};
    var TABS = [['worlds', 'Worlds', 'Places built once in detail. A script set in one of these uses it as it is.', 'Search worlds'],
      ['characters', 'Characters', 'People and figures a 3D video can cast. Ask for any movement by name and it is fetched.', 'Search characters'],
      ['props', 'Props', 'Free models, fetched the first time a world needs one and then kept.', 'Search props'],
      ['clips', 'Clip downloader', 'Cut a moment out of any video by its link.', '']];
    var cur = TABS.filter(function (t) { return t[0] === lib.tab; })[0] || TABS[0];
    var tabs = TABS.map(function (t) { return '<button type="button" role="tab" aria-selected="' + (t[0] === cur[0]) + '" class="' + (t[0] === cur[0] ? 'on' : '') + '" onclick="studioLibTab(\'' + t[0] + '\')">' + t[1] + '<span>' + (d[t[0]] ? d[t[0]].length : '') + '</span></button>'; }).join('');
    return '<div class="pgc skp lbx"><div class="skp-head"><div><h1>Library</h1><p>Everything your videos can reuse. Each thing is made or fetched once, then kept for every later video.</p></div></div>' +
      '<div class="skp-tabs" role="tablist">' + tabs + '</div><p class="skp-lede">' + cur[2] + '</p>' +
      (cur[0] === 'clips' ? clipsView() : '<input class="skp-find" id="lbx-find" type="search" placeholder="' + cur[3] + '" aria-label="' + cur[3] + '" value="' + esc(lib.q || '') + '" oninput="studioLibFind(this.value)"><div id="lbx-body">' + lbxBody() + '</div>') + '</div>';
  };

  // ---- Skills: the app's own skills and the craft library, above the user's own (home.html vSkills calls this)
  var sk = { d: null, at: 0, q: '', open: {} };
  function skLoad() { sk.at = Date.now(); get('/studio/skills').then(function (d) { sk.d = d; redraw(); }).catch(function () {}); }
  function skBody() {
    var d = sk.d || { own: [], craft: [] }, q = sk.q.trim().toLowerCase();
    var hit = function (x) { return !q || (x.name + ' ' + x.desc + ' ' + (x.repo || '') + ' ' + (x.plugin || '')).toLowerCase().indexOf(q) >= 0; };
    var row = function (x, tag) { return '<div class="sk-row"><code title="' + esc(x.name) + '">/' + esc(x.name) + '</code><p>' + esc(x.desc || 'No description.') + '</p><em>' + esc(tag) +
      ' <button class="hlink" style="font-size:11.5px" onclick="studioSkillShow(' + J(x.path) + ')">Show</button></em></div>'; };
    var own = d.own.filter(hit);
    var by = {}, order = [];
    d.craft.filter(hit).forEach(function (x) { if (!by[x.repo]) { by[x.repo] = []; order.push(x.repo); } by[x.repo].push(x); });
    var all = {}; d.craft.forEach(function (x) { all[x.repo] = 1; });
    var craft = order.map(function (r) {
      var xs = by[r], open = sk.open[r] || (q && order.length <= 6);
      return '<button class="sk-proj" aria-expanded="' + !!open + '" onclick="studioSkillProj(' + J(r) + ')"><s>' + (open ? '▾' : '▸') + '</s><b>' + esc(r) + '</b><i>' + xs.length + '</i><u>' + esc(xs[0].license && xs[0].license !== 'none' ? xs[0].license : 'no licence') + '</u></button>' +
        (open ? '<div class="sk-in">' + xs.map(function (x) { return row(x, ''); }).join('') + '</div>' : '');
    }).join('');
    return '<div class="sk-sec"><div class="sk-h"><b>Framewise</b><i>' + own.length + '</i><span>The steps this app follows to make a video.</span></div>' +
      (own.map(function (x) { return row(x, x.plugin); }).join('') || '<div class="sk-none">' + (sk.d ? 'Nothing matches.' : 'Loading…') + '</div>') + '</div>' +
      '<div class="sk-sec"><div class="sk-h"><b>Craft library</b><i>' + d.craft.filter(hit).length + ' in ' + order.length + (q ? ' of ' + Object.keys(all).length : '') + ' projects</i><span>Installed for reference. Each scene is given the ones that fit it.</span></div>' +
      (craft || '<div class="sk-none">' + (sk.d ? (d.craft.length ? 'Nothing matches.' : 'Not installed yet. Settings, Downloads, Craft library.') : 'Loading…') + '</div>') + '</div>';
  }
  function skPaint() { var e = document.getElementById('sk-body'); if (e) e.innerHTML = skBody(); }
  window.studioSkillFind = function (v) { sk.q = v; skPaint(); };
  window.studioSkillProj = function (r) { sk.open[r] = !sk.open[r]; skPaint(); };
  window.studioSkillShow = function (p) { send('/studio/skills/reveal', { path: p }); };
  window.studioSkillsView = function (yours) {
    if (!sk.d || Date.now() - sk.at > 60000) skLoad();
    return '<div class="sk-top"><input class="sk-search" type="search" placeholder="Search skills" aria-label="Search skills" value="' + esc(sk.q) + '" oninput="studioSkillFind(this.value)"></div>' +
      '<div id="sk-body" style="display:flex;flex-direction:column;gap:16px">' + skBody() + '</div>' +
      '<div class="sk-yours-h"><b>Yours</b><i>' + (yours || 0) + '</i></div>';
  };

  // ---- the Skills page itself (home.html vSkills hands it your skills' rows): three tabs, one list each.
  // Yours: the skills you made, with their actions. Built in: what this app runs, by what it is for, in plain words.
  // Craft library: the open-source skills kept for reference, by project.
  var PLAIN = {
    'start': ['Edit my video', 'The whole edit in order: a few questions, the cut, then the styled video.', 0],
    'animated-video': ['Animated video', 'Makes a fully animated video from a prompt, or one like a video you paste.', 0],
    'long-video': ['Long video', 'Makes a 2 to 10 minute documentary-style video from one prompt.', 0],
    'ugc-ad': ['UGC ad', 'Makes UGC-style ads that open on different hooks, so you can test them.', 0],
    'stream-clips': ['Clip a stream', 'Finds the best moments of a stream and makes shorts of them.', 0],
    'clips': ['Clip a long video', 'Turns a podcast or long video into short vertical clips.', 0],
    'product-video': ['Product video', 'Makes a launch, demo or ad video from a website.', 0],
    'broll-reel': ['Copy a reel', 'Rebuilds a reel you like, cut for cut, from your own b-roll.', 0],
    'trial-reels': ['Trial reels', 'Makes Instagram Trial Reel versions of a reel you already made.', 0],
    'cut': ['Cut', 'Removes retakes, false starts and dead air from your footage.', 1],
    'style-edit': ['Styled edit', 'Turns an approved cut into the finished video in the style you picked.', 1],
    'research': ['Research', 'Researches a topic, with sources, before anything is written.', 1],
    'creator-teardown': ['Creator breakdown', 'Studies a creator\'s videos and measures how they are made.', 1],
    'motion': ['Motion graphics', 'Builds an animated clip for each beat of an edit.', 1],
    'motion-design': ['Motion design rules', 'The animation principles every motion clip follows.', 1],
    'overlays': ['Overlays', 'Changes one visual of a finished edit without redoing the rest.', 1],
    'logo-pack': ['Logos', 'Fetches a clean logo for every company, app or tool you name.', 1],
    'brand': ['Brand kit', 'Applies your colours, fonts and logo to every video.', 1],
    'subtitles': ['Subtitles', 'Makes subtitle files for a finished video in other languages.', 1],
    'post': ['Post', 'Posts a finished video to your social accounts, now or at a set time.', 2],
    'viewer-test': ['Viewer test', 'Tests which thumbnail and title would be clicked.', 2],
    'idea': ['Idea', 'Decides the one viewer, angle and promise before anything is written.', 1],
    'story': ['Story', 'Orders a script so each part leads to the next and people watch to the end.', 1],
    'copywriting': ['Copywriting', 'Writes each line the way a person talks and cuts what sounds generated.', 1],
    'hook': ['Hook', 'Writes and checks the first 30 seconds against the title.', 1],
    'title': ['Titles', 'Writes three titles that are three different promises.', 2],
    'thumbnail': ['Thumbnails', 'Designs three different thumbnails from the video and makes them.', 2],
    'publish': ['Publishing package', 'Titles, thumbnails, description, chapters and tags for every video.', 2],
    'trends': ['Trends', 'Finds the videos in your subject that did far better than their channel usually does.', 2],
    'radar': ['Radar', 'Lists this month\'s new projects, models and talk about making videos with AI.', 2],
    'channel': ['Channel', 'Remembers who your videos are for and what you have made, and finds topics to make next.', 2],
    'taste': ['Taste', 'Remembers how you like your videos edited.', 3],
    'skill-improver': ['Learn from feedback', 'Turns your notes on a finished video into lasting rules for its style.', 3],
    'skill-maker': ['Make a skill', 'Helps you write your own editing skill.', 3],
    'setup': ['Setup', 'Installs and checks everything the editor needs.', 4],
    'update': ['Update', 'Updates the editor to its newest version.', 4],
    'improve': ['Improve the editor', 'Turns corrections into lasting fixes for the editor itself.', 4]
  };
  var GROUPS = ['Make a video', 'Editing steps', 'Publish', 'Learn your taste', 'Upkeep'];
  var skp = { tab: null, open: {} };
  function first(s) { s = String(s || '').replace(/\s+/g, ' ').trim(); var i = s.search(/\. /); s = i > 20 ? s.slice(0, i + 1) : s; return s.length > 150 ? s.slice(0, 147).replace(/\s+\S*$/, '') + '…' : s; }
  function whole(s) { s = String(s || '').trim(); return /[.!?…]$/.test(s) ? s : s.replace(/\s+\S*$/, '') + '…'; }
  function craftList() { var seen = {}; return ((sk.d || {}).craft || []).filter(function (x) { var k = x.repo + '|' + x.name; if (seen[k]) return false; seen[k] = 1; return true; }); }
  function title(n) { n = String(n).replace(/[-_:]+/g, ' '); return n.charAt(0).toUpperCase() + n.slice(1); }
  function skpRow(key, name, desc, full, cmd, path) {
    var open = !!skp.open[key];
    return '<div class="skp-row' + (open ? ' open' : '') + '"><button type="button" class="skp-main" aria-expanded="' + open + '" onclick="studioSkpOpen(' + J(key) + ')"><b>' + esc(name) + '</b><span>' + esc(desc) + '</span></button>' +
      '<code>/' + esc(cmd) + '</code><button type="button" class="skp-btn" onclick="studioSkillShow(' + J(path) + ')">Show file</button>' +
      (open ? '<p class="skp-full">' + esc(whole(full || desc)) + '</p>' : '') + '</div>';
  }
  function skpBuilt(q) {
    var d = sk.d || { own: [] }, hit = function (x, p) { return !q || (x.name + ' ' + x.desc + ' ' + p[0] + ' ' + p[1]).toLowerCase().indexOf(q) >= 0; };
    var by = GROUPS.map(function () { return []; });
    d.own.forEach(function (x) { var p = PLAIN[x.name] || [title(x.name), first(x.desc), 1]; if (hit(x, p)) by[p[2]].push([x, p]); });
    var ord = Object.keys(PLAIN), at = function (r) { var i = ord.indexOf(r[0].name); return i < 0 ? 999 : i; }; by.forEach(function (xs) { xs.sort(function (a, b) { return at(a) - at(b); }); });
    var out = by.map(function (xs, i) { return xs.length ? '<section class="skp-grp"><h2>' + GROUPS[i] + '<span>' + xs.length + '</span></h2><div class="skp-list">' + xs.map(function (r) { return skpRow('b:' + r[0].name, r[1][0], r[1][1], r[0].desc, r[0].name, r[0].path); }).join('') + '</div></section>' : ''; }).join('');
    return out || '<p class="skp-none">' + (sk.d ? 'No built-in skill matches.' : 'Loading…') + '</p>';
  }
  function skpCraft(q) {
    var d = { craft: craftList() }, by = {}, order = [];
    d.craft.forEach(function (x) { if (q && (x.name + ' ' + x.desc + ' ' + x.repo).toLowerCase().indexOf(q) < 0) return; if (!by[x.repo]) { by[x.repo] = []; order.push(x.repo); } by[x.repo].push(x); });
    if (!order.length) return '<p class="skp-none">' + (!sk.d ? 'Loading…' : d.craft.length ? 'No craft skill matches.' : 'The craft library is not installed yet. It downloads from Settings.') + '</p>';
    return '<p class="skp-lede">Open-source video skills kept on this Mac for reference. Each scene of a video is given the ones that fit it. Nothing in them is run.</p><div class="skp-list">' + order.map(function (r) {
      var xs = by[r], open = !!skp.open['p:' + r] || (q && order.length <= 6), lic = xs[0].license && !/^(none|noassertion|other)$/i.test(xs[0].license) ? xs[0].license : 'No licence stated';
      return '<div class="skp-proj' + (open ? ' open' : '') + '"><button type="button" class="skp-main" aria-expanded="' + open + '" onclick="studioSkpOpen(' + J('p:' + r) + ')"><b>' + esc(r) + '</b><span>' + xs.length + ' skill' + (xs.length > 1 ? 's' : '') + ' · ' + esc(lic) + '</span></button>' +
        (open ? '<div class="skp-in">' + xs.map(function (x) { return skpRow('c:' + x.path, title(x.name), first(x.desc), x.desc, x.name, x.path); }).join('') + '</div>' : '') + '</div>';
    }).join('') + '</div>';
  }
  function skpBody() { var q = sk.q.trim().toLowerCase(); return skp.tab === 'built' ? skpBuilt(q) : skpCraft(q); }
  window.studioSkpOpen = function (k) { skp.open[k] = !skp.open[k]; var e = document.getElementById('skp-body'); if (e) e.innerHTML = skpBody(); };
  window.studioSkpTab = function (t) { skp.tab = t; render(); };
  window.studioSkpFind = function (v) { sk.q = v; var e = document.getElementById('skp-body'); if (e) e.innerHTML = skpBody(); };
  window.studioSkillsPage = function (make, yours, n) {
    if (!sk.d || Date.now() - sk.at > 60000) skLoad();
    if (!skp.tab) skp.tab = n ? 'yours' : 'built';
    var d = sk.d || { own: [], craft: [] }, tabs = [['yours', 'Yours', n], ['built', 'Built in', d.own.length], ['craft', 'Craft library', craftList().length]];
    var body = skp.tab === 'yours' ? '<div class="skp-yours">' + make + yours + '</div>'
      : '<input class="skp-find" id="skp-find" type="search" placeholder="' + (skp.tab === 'built' ? 'Search built-in skills' : 'Search the craft library') + '" aria-label="Search skills" value="' + esc(sk.q) + '" oninput="studioSkpFind(this.value)"><div id="skp-body">' + skpBody() + '</div>';
    return '<div class="pgc skp"><div class="skp-head"><div><h1>Skills</h1><p>A skill is a set of steps Claude follows to make or change a video. A style can use one of yours for its edit.</p></div>' +
      '<button type="button" class="skp-new" onclick="studioSkpTab(\'yours\');newSkill()">New skill</button></div>' +
      '<div class="skp-tabs" role="tablist">' + tabs.map(function (x) { return '<button type="button" role="tab" aria-selected="' + (skp.tab === x[0]) + '" class="' + (skp.tab === x[0] ? 'on' : '') + '" onclick="studioSkpTab(' + J(x[0]) + ')">' + x[1] + '<span>' + (sk.d || x[0] === 'yours' ? x[2] : '') + '</span></button>'; }).join('') + '</div>' + body + '</div>';
  };

  // ---- Brand with no kit yet (home.html vBrand hands it the job line and the editor): the form that makes one is the
  // page, not a button that reveals it; bringing your own file is the second, smaller choice
  window.studioBrandEmpty = function (job, ed, run) {
    var pics = bk.pics || [], head = '<div class="skp-head"><div><h1>Brand</h1><p>Your colours, fonts, logo and voice, kept in one place. Once it is set, every video uses it.</p></div></div>' +
      '<input type="file" id="bk-pick" accept=".md,.markdown,.txt,text/markdown,text/plain" hidden onchange="bkFile(this.files[0]);this.value=\'\'">';
    if (bk.edit) return '<div class="pgc skp brx">' + head + job + '<div class="brx-ed">' + ed + '</div></div>';
    var fld = function (label, hint, control) { return '<div class="brx-f"><label>' + label + '</label><div>' + control + (hint ? '<p>' + hint + '</p>' : '') + '</div></div>'; };
    return '<div class="pgc skp brx" ondragover="event.preventDefault()" ondrop="bkDrop(event)">' + head + job +
      '<section class="brx-card"><h2>Make one with Claude</h2><p class="brx-lede">Give any of these. Claude reads them and writes a draft for you to check before anything is saved.</p>' +
      fld('Website', '', '<input id="bk-url" class="brx-in" placeholder="example.com" autocomplete="off" spellcheck="false" value="' + esc(bk.url || '') + '" oninput="bk.url=this.value">') +
      fld('About the brand', 'What you make, who it is for, how it should sound.', '<textarea id="bk-about" class="brx-in" rows="3" oninput="bk.about=this.value">' + esc(bk.about || '') + '</textarea>') +
      fld('Pictures', pics.length ? esc(pics.map(function (x) { return x.name; }).join(', ')) : 'Logos, screenshots or posts. Up to 6.', '<button type="button" class="skp-btn brx-btn" onclick="document.getElementById(\'bk-img\').click()">' + (pics.length ? 'Change pictures' : 'Add pictures') + '</button><input type="file" id="bk-img" accept="image/*" multiple hidden onchange="bkPics(this.files)">') +
      '<div class="brx-act"><button type="button" class="skp-new" ' + (run || !BK.claude ? 'disabled' : '') + ' onclick="bkClaude()">' + (run ? 'Making your brand kit…' : 'Make my brand kit') + '</button>' +
      '<span>' + (BK.claude ? 'Takes a minute or two.' : 'Sign in to Claude in Settings first.') + '</span></div></section>' +
      '<section class="brx-own"><div><h2>Already have a brand file?</h2><p>A text file that lists your colours, fonts, logo and voice. Drop it anywhere on this page, or:</p></div>' +
      '<div class="brx-btns"><button type="button" class="skp-btn brx-btn" onclick="document.getElementById(\'bk-pick\').click()">Import a file</button>' +
      '<button type="button" class="skp-btn brx-btn" onclick="bk.edit=true;bk.text=\'\';render()">Paste text</button>' +
      '<a class="skp-btn brx-btn" href="/brand/template" download="BRAND.md">Download a template</a></div></section></div>';
  };

  // ---- the Claude account that does the editing (Settings)
  var acct = { d: null, at: 0, busy: false };
  function acctLoad() { acct.at = Date.now(); get('/studio/claude').then(function (d) { var was = JSON.stringify(acct.d); acct.d = d; if (was !== JSON.stringify(d)) redraw(); if (d.signing_in && !d.loggedIn) setTimeout(acctLoad, 2500); }).catch(function () {}); }
  window.studioClaude = function (what) {
    if (what === 'logout' && !confirm('Sign this computer out of Claude? Videos cannot be made until someone signs in again.')) return;
    acct.busy = true; redraw();
    send('/studio/claude', { 'do': what }).then(function () { acct.busy = false; setTimeout(acctLoad, what === 'login' ? 1500 : 300); });
  };
  window.studioClaudeCard = function () {
    if (!acct.d || Date.now() - acct.at > 20000) acctLoad();
    var d = acct.d, body;
    if (!d) body = '<div class="t2">Checking…</div>';
    else if (!d.installed) body = '<div class="t2" style="white-space:normal">Claude Code is not installed on this computer. Open Framewise again and its setup screen installs it.</div>';
    else if (d.loggedIn) body = '<div class="fw-acct"><span class="fw-ava">' + esc((d.email || 'C').slice(0, 1).toUpperCase()) + '</span><div style="min-width:0"><div class="t1">' + esc(d.email || 'Signed in') + '</div>' +
      '<div class="t2">' + esc([d.plan ? 'Claude ' + d.plan.charAt(0).toUpperCase() + d.plan.slice(1) : '', d.org].filter(Boolean).join(' · ')) + '</div></div>' +
      '<span class="st-state ok" style="margin-left:auto">Connected</span></div>' +
      '<div class="row" style="gap:8px"><button class="b2 s" onclick="studioClaude(\'login\')">Switch account</button><button class="b2 s" onclick="studioClaude(\'logout\')">Sign out</button></div>';
    else body = '<div class="t2" style="white-space:normal">' + (d.signing_in ? 'Finish signing in on the page that opened in your browser. This card updates by itself.' :
      'Sign in with your own Claude account. Your browser opens on Claude\'s sign-in page; nothing is typed here.') + '</div>' +
      '<div class="row"><button class="b1" ' + (acct.busy ? 'disabled' : '') + ' onclick="studioClaude(\'login\')">' + (d.signing_in ? 'Open the sign-in page again' : 'Connect Claude') + '</button></div>';
    return '<div class="scd" style="gap:14px"><div class="hd"><b>Claude account</b><span class="st-lock">Does the editing</span></div>' + body + '</div>';
  };

  // ---- the bell: what needs you, quietly. Claude's question opens from here, never over the whole window.
  var bell = { open: false, last: '', seen: {} };
  try { bell.seen = JSON.parse(localStorage.getItem('fw-seen') || '{}'); } catch (e) {}
  function asking() { var a = document.getElementById('askq'); return !!(a && (a.classList.contains('on') || a.querySelector('.aq-opt, #asko'))); }   // a question the video's own page also has is drawn but not opened: it still counts
  function items() {
    var out = [];
    if (asking()) out.push({ id: 'ask', kind: 'ask', t: 'A question about your video', s: 'Answer it to carry on', js: "studioAsk()" });
    var wt = document.getElementById('askterm');   // the assistant is waiting on something only it can show: Activity has the way in
    if (wt && wt.classList.contains('on')) { var sp = wt.querySelector('span'); out.push({ id: 'wait|' + (sp ? sp.textContent : ''), kind: 'ask', t: 'A video is waiting for you', s: sp ? sp.textContent.replace(/^Claude asked: /, '') : 'Open Activity to carry on', js: "studioBell(false);rgo('claude')" }); }
    try {
      (L && L.videos || []).forEach(function (v) {
        var ph = vPh(v), words = { cut: 'The cut is ready to check', approve: 'The preview is ready to approve', edit: 'The edit is ready to watch' }[ph];
        if (words) out.push({ id: v.dir + '|' + ph, kind: 'turn', t: v.name, s: words, js: 'studioBell(false);openVideo(' + esc(JSON.stringify(v.dir)) + ')' });
      });
      var ji = jobInfo();
      if (ji) out.push({ id: 'job', kind: 'job', t: ji.label, s: ji.text, js: 'studioBell(false);' + ji.go });
    } catch (e) {}
    return out;
  }
  window.studioAsk = function () { document.body.classList.add('fw-ask'); if (window.askOpen) window.askOpen(); studioBell(false); };
  window.studioBell = function (on) {
    bell.open = on === undefined ? !bell.open : !!on;
    if (bell.open) { items().forEach(function (i) { bell.seen[i.id] = 1; }); try { localStorage.setItem('fw-seen', JSON.stringify(bell.seen)); } catch (e) {} }
    bell.last = ''; bellDraw();
  };
  function fresh() { return items().filter(function (i) { return i.kind === 'ask' || (i.kind === 'turn' && !bell.seen[i.id]); }).length; }
  var BELL = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS.bell + '</svg>';
  // the sidebar draws this where its own items are, so it can never sit on top of one
  window.studioBellSlot = function (rail) {
    var n = fresh(), badge = n ? '<i class="fw-badge">' + n + '</i>' : '';
    return rail ? '<button id="fw-bellb" class="rl-it fw-bellb' + (n ? ' ring' : '') + (bell.open ? ' on' : '') + '" onclick="studioBell()" title="Notifications"><span class="ic">' + BELL + badge + '</span>Alerts</button>'
      : '<button id="fw-bellb" class="sb-row fw-bellb' + (n ? ' ring' : '') + (bell.open ? ' on' : '') + '" onclick="studioBell()">' + BELL + '<span class="lb">Notifications</span>' + (n ? '<span class="fw-badge in">' + n + '</span>' : '') + '</button>';
  };
  function bellDraw() {
    var el = document.getElementById('fw-bell'); if (!el) return;
    var it = items(), n = fresh();
    if (!asking()) document.body.classList.remove('fw-ask');
    var html = bell.open ? '<div class="fw-pop"><div class="fw-pop-h">Notifications</div>' + (it.map(function (i) {
      return '<button class="fw-it ' + i.kind + '" onclick="' + i.js + '"><span class="fw-dot"></span><span><b>' + esc(i.t || '') + '</b><em>' + esc(i.s || '') + '</em></span></button>';
    }).join('') || '<div class="fw-none">Nothing needs you right now.</div>') + '</div>' : '';
    var key = html + '|' + n;
    if (key !== bell.last) {
      el.innerHTML = html; bell.last = key;
      try { paintSide(); } catch (e) {}                       // the badge on the sidebar's button
      try { if (window.webkit && webkit.messageHandlers && webkit.messageHandlers.app) webkit.messageHandlers.app.postMessage('badge:' + n); } catch (e) {}   // the Dock icon, in the app
    }
    if (bell.open) {   // beside the button, wherever the sidebar put it
      var b = document.getElementById('fw-bellb'), pop = el.firstChild;
      if (b && pop) { var r = b.getBoundingClientRect(); pop.style.left = Math.round(r.right + 10) + 'px'; pop.style.bottom = Math.max(12, Math.round(innerHeight - r.bottom)) + 'px'; }
    }
  }
  function bellMount() {
    var el = document.createElement('div'); el.id = 'fw-bell'; document.body.appendChild(el);
    setInterval(bellDraw, 1200); bellDraw();
    addEventListener('resize', bellDraw);
    document.addEventListener('mousedown', function (e) {
      var b = document.getElementById('fw-bellb');
      if (bell.open && !el.contains(e.target) && !(b && b.contains(e.target))) studioBell(false);
      if (document.body.classList.contains('fw-ask')) { var a = document.getElementById('askq'); if (a && e.target === a) document.body.classList.remove('fw-ask'); }
    });
  }

  // ---- Settings: sections down the side, every service a connection you turn on
  var set = { tab: 'account', open: null };
  window.studioSet = function (t) { set.tab = t; set.open = null; redraw(); scrollTo(0, 0); };
  window.studioConn = function (id, on) { set.open = on ? id : null; if (id !== 'modal') ui.keys[id] = on && !(S.keys[id] || {}).set ? { edit: 1 } : {}; redraw(); };
  function conn(k, group) {
    var st = S.keys[k.id] || {}, c = st.check, ok = st.set && (!c || c.ok), bad = st.set && c && !c.ok, open = set.open === k.id;
    var pill = !st.set ? '<span class="fw-pill">Not connected</span>' : bad ? '<span class="fw-pill bad">Needs attention</span>' : '<span class="fw-pill ok">Connected</span>';
    var act = open ? '<button class="b2 s" onclick="studioConn(\'' + k.id + '\', false)">Done</button>'
      : st.set ? '<button class="b2 s" onclick="studioConn(\'' + k.id + '\', true)">Manage</button>' : '<button class="b1 s" onclick="studioConn(\'' + k.id + '\', true)">Connect</button>';
    return '<div class="fw-int' + (open ? ' open' : '') + (ok ? ' is-on' : '') + '"><div class="fw-int-top"><span class="fw-int-logo">' + ((typeof LOGO_PATHS !== 'undefined' && LOGO_PATHS[k.id]) ? logo(k.id, 22) : '<b>' + esc(k.name.slice(0, 1)) + '</b>') + '</span>' +
      '<div class="fw-int-tx"><b>' + esc(k.name) + '</b><span>' + esc(KDS[k.id] || k.tag || '') + '</span></div></div>' +
      '<div class="fw-int-foot">' + pill + act + '</div>' + (open ? '<div class="fw-int-body">' + stKey(k) + '</div>' : '') + '</div>';
  }
  function modalConn() {
    var m = mState(), open = set.open === 'modal';
    var pill = m.ready ? '<span class="fw-pill ok">Connected</span>' : m.busy ? '<span class="fw-pill">Connecting…</span>' : m['in'] ? '<span class="fw-pill bad">One step left</span>' : '<span class="fw-pill">Not connected</span>';
    return '<div class="fw-int' + (open ? ' open' : '') + (m.ready ? ' is-on' : '') + '"><div class="fw-int-top"><span class="fw-int-logo" style="background:#0C0A09">' + logo('modal', 22) + '</span>' +
      '<div class="fw-int-tx"><b>Modal</b><span>Renders your videos in the cloud, so this Mac stays free</span></div></div>' +
      '<div class="fw-int-foot">' + pill + '<button class="' + (m.ready || open ? 'b2' : 'b1') + ' s" onclick="studioConn(\'modal\', ' + (!open) + ')">' + (open ? 'Done' : m.ready ? 'Manage' : 'Connect') + '</button></div>' +
      (open ? '<div class="fw-int-body">' + stModal() + '</div>' : '') + '</div>';
  }
  // the Studio voice: a voice model that runs on this computer, installed with one click
  var pocket = { d: null, at: 0 };
  function pocketLoad() { pocket.at = Date.now(); get('/studio/pocket').then(function (d) { var was = JSON.stringify(pocket.d); pocket.d = d; if (was !== JSON.stringify(d)) { if (d.ready && typeof VO !== 'undefined') VO = null; redraw(); } if (d.busy) setTimeout(pocketLoad, 4000); }).catch(function () {}); }
  window.studioPocket = function () { pocket.d = { ready: false, busy: true }; redraw(); send('/studio/pocket', {}).then(function () { setTimeout(pocketLoad, 3000); }); };
  window.studioMyVoice = function (f) {
    if (!f) return;
    pocket.up = true; pocket.msg = ''; redraw();
    fetch('/studio/myvoice', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/octet-stream' }, body: f }).then(function (r) { return r.json(); })
      .then(function (r) { pocket.up = false; pocket.msg = r.ok ? '' : (r.msg || 'That did not save.'); if (typeof VO !== 'undefined') VO = null; pocketLoad(); redraw(); })
      .catch(function () { pocket.up = false; pocket.msg = 'That did not save.'; redraw(); });
  };
  function pocketConn() {
    if (!pocket.d || Date.now() - pocket.at > 30000) pocketLoad();
    var d = pocket.d || {};
    var pill = d.ready ? '<span class="fw-pill ok">Installed</span>' : d.busy ? '<span class="fw-pill">Installing…</span>' : '<span class="fw-pill">Not installed</span>';
    var mine = !d.ready ? '' : '<div class="fw-int-body"><div class="fw-mine"><div><b>Your own voice</b><span>' +
      (pocket.msg ? esc(pocket.msg) : d.mine ? (d.hf ? 'Saved. Pick "My voice" under Studio when you make a video.' : 'Sample saved. One step left: connect Hugging Face below (free).')
        : 'Add 10 to 30 seconds of yourself speaking clearly, and the narrator speaks in your voice. It stays on this computer.') + '</span></div>' +
      '<label class="b2 s" style="cursor:pointer">' + (pocket.up ? 'Saving…' : d.mine ? 'Replace' : 'Add a recording') + '<input type="file" accept="audio/*,video/*" style="display:none" onchange="studioMyVoice(this.files[0])"></label></div></div>';
    return '<div class="fw-int' + (d.ready ? ' is-on open' : '') + '"><div class="fw-int-top"><span class="fw-int-logo"><b>S</b></span>' +
      '<div class="fw-int-tx"><b>Studio voice</b><span>21 natural narrators that run on this computer: free, offline, nothing sent anywhere. About 1 GB, once.</span></div></div>' +
      '<div class="fw-int-foot">' + pill + (d.ready || d.busy ? '' : '<button class="b1 s" onclick="studioPocket()">Install</button>') + '</div>' + mine + '</div>';
  }
  // the wider craft library: open-source video skills the builders learn from, fetched onto this computer
  var craftx = { d: null, at: 0 };
  function craftxLoad() { craftx.at = Date.now(); get('/studio/craftx').then(function (d) { var was = JSON.stringify(craftx.d); craftx.d = d; if (was !== JSON.stringify(d)) redraw(); if (d.busy) setTimeout(craftxLoad, 5000); }).catch(function () {}); }
  window.studioCraftx = function () { craftx.d = Object.assign({}, craftx.d, { busy: true }); redraw(); send('/studio/craftx', {}).then(function () { setTimeout(craftxLoad, 4000); }); };
  function craftxConn() {
    if (!craftx.d || Date.now() - craftx.at > 30000) craftxLoad();
    var d = craftx.d || {};
    var pill = d.busy ? '<span class="fw-pill">Fetching… ' + (d.projects || 0) + '</span>' : d.ready ? '<span class="fw-pill ok">' + d.projects + ' projects</span>' : '<span class="fw-pill">Not fetched</span>';
    return '<div class="fw-int' + (d.ready ? ' is-on' : '') + '"><div class="fw-int-top"><span class="fw-int-logo"><b>C</b></span>' +
      '<div class="fw-int-tx"><b>Craft library</b><span>Open-source video skills (motion, editing, story, Shorts) fetched from their authors for Framewise to learn from. Kept on this computer; for your team only.</span></div></div>' +
      '<div class="fw-int-foot">' + pill + (d.busy ? '' : '<button class="' + (d.ready ? 'b2' : 'b1') + ' s" onclick="studioCraftx()">' + (d.ready ? 'Refresh' : 'Fetch') + '</button>') + '</div></div>';
  }
  // one setup for every download (voices, models, the 3D kit, sounds, the craft library): Home says when something is
  // missing, Settings > Storage lists each pack; everything lands in the one editor folder
  var res = { d: null, at: 0 };
  function gb(mb) { return mb >= 1000 ? (mb / 1000).toFixed(1) + ' GB' : mb + ' MB'; }
  // first run sets itself up: once per computer the editor's own setup starts by itself (the same as pressing Start setup,
  // which also starts these downloads); on a computer already set up, missing downloads start by themselves once
  function once(k) { try { if (localStorage.getItem(k)) return false; localStorage.setItem(k, '1'); return true; } catch (e) { return false; } }
  function autoSetup(d) {
    try {
      var st = (typeof S !== 'undefined' && S) || {}, gs = st.getting_started || null, jobs = st.jobs || [];
      var hasJob = jobs.some(function (j) { return j.type === 'setup'; });
      if (gs && !gs.setup && !hasJob && !d.base) { if (once('fw-auto-setup')) send('/job', { type: 'setup' }).then(function () { setTimeout(resLoad, 2000); }); return; }
      if (d.base && !d.ready && !d.busy && (d.packs || []).length && once('fw-auto-res')) window.studioSetup();
    } catch (e) {}
  }
  function resLoad() { res.at = Date.now(); get('/studio/resources').then(function (d) { var was = JSON.stringify(res.d); res.d = d; autoSetup(d); if (was !== JSON.stringify(d)) redraw(); if (d.busy) setTimeout(resLoad, 4000); }).catch(function () {}); }
  setTimeout(resLoad, 3500);
  window.studioSetup = function (ids) { if (res.d) res.d.busy = true; redraw(); send('/studio/resources', ids ? { ids: ids } : {}).then(function () { setTimeout(resLoad, 1500); }); };
  function resNow(d) { var b = (d.packs || []).filter(function (p) { return p.busy; })[0]; return b ? 'Downloading: ' + b.name : 'Getting ready'; }
  window.studioResLine = function () {
    if (!res.d || Date.now() - res.at > 60000) resLoad();
    var d = res.d; if (!d || d.ready || !(d.packs || []).length) return '';
    if (d.busy) return '<button class="cf-wait" style="margin-top:10px" onclick="rgo(\'settings\')"><i></i>Setting up: ' + esc(resNow(d)) + '<span style="white-space:nowrap">' + gb(d.left_mb) + ' to go</span></button>';
    return '<button class="cf-wait" style="margin-top:10px" onclick="studioSetup()">Setup is not finished: ' + gb(d.left_mb) + ' left to download<span style="white-space:nowrap">Launch setup</span></button>';
  };
  function resCard() {
    if (!res.d || Date.now() - res.at > 30000) resLoad();
    var d = res.d || { packs: [] };
    var rows = (d.packs || []).map(function (p) {
      var st = p.ready ? '<span class="fw-pill ok">On this computer</span>' : p.busy ? '<span class="fw-pill">Downloading…</span>' : p.waiting ? '<span class="fw-pill">Next</span>' :
        p.error ? '<span class="fw-pill bad" title="' + esc(p.error) + '">Did not download</span>' : '<span class="fw-pill">Not downloaded</span>';
      return '<div class="srow"><div><div>' + esc(p.name) + '</div><div class="t2" style="white-space:normal">' + esc(p.about) + ' · ' + gb(p.mb) + (p.error && !p.ready ? ' · ' + esc(p.error) : '') + '</div></div>' + st + '</div>';
    }).join('');
    var head = d.ready ? 'Everything is on this computer.' : d.busy ? esc(resNow(d)) + ', ' + gb(d.left_mb) + ' to go.' : gb(d.left_mb || 0) + ' not downloaded yet.';
    return '<div class="scd"><div class="srow"><div><div>Tools and resources</div><div class="t2" style="white-space:normal">' + head + ' Each computer downloads its own copies from their publishers into one folder: ' +
      esc(d.folder || '') + '. What came from where is in SOURCES.md there.</div></div>' +
      (d.ready || d.busy ? '' : '<button class="b1 s" onclick="studioSetup()">Launch setup</button>') + '</div>' + rows + '</div>';
  }
  window.studioSetAuto = function (on) { set.autopub = !!on; send('/studio/publish', { auto: !!on }); };
  window.studioSettingsView = function () {
    var by = {}; KEYS.concat(STUDIO_KEYS).forEach(function (k) { by[k.id] = k; });
    var pick = function (ids) { return ids.filter(function (i) { return by[i]; }).map(function (i) { return conn(by[i]); }).join(''); };
    var TABS = [['account', 'Account', 'gear'], ['connections', 'Connections', 'link'], ['publishing', 'Publishing', 'upload'], ['storage', 'Storage', 'folder'], ['appearance', 'Appearance', 'sun'], ['general', 'General', 'check']];
    var group = function (title, note, cards) { return cards ? '<div class="fw-grp"><div class="fw-grp-h"><b>' + title + '</b><span>' + note + '</span></div><div class="fw-ints">' + cards + '</div></div>' : ''; };
    var body = {
      account: function () {
        return '<div class="fw-sec-h"><h2>Account</h2><p>Framewise writes, cuts and animates with Claude. Each person signs in with their own Claude account.</p></div>' + studioClaudeCard();
      },
      connections: function () {
        return '<div class="fw-sec-h"><h2>Connections</h2><p>Optional services that make videos better. Each is your own account with that service; keys stay on this computer.</p></div>' +
          group('Voice', 'The narrator', pocketConn() + pick(['huggingface', 'elevenlabs'])) +
          group('Research', 'What people are watching', pick(['youtube'])) +
          group('Footage and pictures', 'For long videos', pick(['pixabay', 'pexels'])) +
          group('AI video', 'Generated shots, charged by each service', pick(['muapi', 'gemini', 'runway', 'higgsfield'])) +
          group('Rendering', 'Where the video is made', modalConn()) +
          group('Craft', 'What the builders learn from', craftxConn());
      },
      publishing: function () {
        if (set.autopub == null) { set.autopub = true; get('/studio/publish?auto=1').then(function (d) { set.autopub = d.auto !== false; redraw(); }).catch(function () {}); }
        return '<div class="fw-sec-h"><h2>Publishing</h2><p>What every finished video comes with, and where it can be posted.</p></div>' +
          '<div class="scd"><label class="srow" style="cursor:pointer"><div><div>Publishing package for every video</div><div class="t2" style="white-space:normal">When an edit of your own footage is finished, Claude writes its titles, thumbnails, description and tags. Videos made from a prompt always get theirs. Uses your Claude plan for a few minutes a video.</div></div><input type="checkbox" class="st-check" ' + (set.autopub ? 'checked' : '') + ' onchange="studioSetAuto(this.checked)"></label></div>' + (window.studioYouTubeCard ? studioYouTubeCard() : '') + stPost();
      },
      storage: function () {
        return '<div class="fw-sec-h"><h2>Storage</h2><p>Where your videos live, what Framewise downloaded, and what it may look through.</p></div>' + stFolder() + resCard() +
          '<div class="scd"><label class="srow" style="cursor:pointer"><div><div>Recent clips</div><div class="t2">Show clips from Movies, Desktop and Downloads when you start a video</div></div><input type="checkbox" class="st-check" ' + (R && R.scan_home ? 'checked' : '') + ' onchange="scanHome(this.checked)"></label></div>';
      },
      appearance: function () { return '<div class="fw-sec-h"><h2>Appearance</h2><p>The look of the app and the keys the editor uses.</p></div>' + stLook() + stKeys(); },
      general: function () {
        var v = (S.update || {}).installed || '';
        return '<div class="fw-sec-h"><h2>General</h2><p>Alerts, tools and this copy of Framewise.</p></div>' + stAlerts() + '<div class="scd">' + toolsRow() + '</div>' +
          '<div class="scd"><div class="srow"><div><div>Framewise</div><div class="t2" style="white-space:normal">Your own build' + (v ? ', on editor ' + esc(v) : '') + '. Built on the open-source cooked. editor (MIT licence).</div></div></div></div>';
      }
    };
    var cur = body[set.tab] ? set.tab : 'account';
    // the same heading and tabs as Skills and Library; the tab names the section, so its own heading is only its one line
    return '<div class="pgc skp fw-set stg"><div class="skp-head"><div><h1>Settings</h1></div></div><div class="skp-tabs" role="tablist">' +
      TABS.map(function (t) { return '<button type="button" role="tab" aria-selected="' + (t[0] === cur) + '" class="' + (t[0] === cur ? 'on' : '') + '" onclick="studioSet(\'' + t[0] + '\')">' + t[1] + '</button>'; }).join('') +
      '</div><div class="fw-set-body">' + body[cur]() + '</div></div>';
  };
  // ---- the thumbnail and title test: a panel at the side of the window for one video. It starts the test (a job for
  // the video's own Claude, the viewer-test skill), follows it, and shows every option's share once it is counted.
  var vt = { dir: null, name: '', d: null, timer: null, starting: false };
  function vtEsc(x) { return String(x == null ? '' : x).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function vtLoad() {
    if (!vt.dir) return;
    get('/studio/test?dir=' + encodeURIComponent(vt.dir)).then(function (d) {
      vt.d = d; vtDraw();
      clearTimeout(vt.timer);
      if (d.running) vt.timer = setTimeout(vtLoad, 3000);
    }).catch(function () { vt.d = { failed: 'The test could not be read.' }; vtDraw(); });
  }
  function vtBar(share, lead) { return '<span class="vt-bar"><i style="width:' + Math.max(2, share) + '%"' + (lead ? ' class="lead"' : '') + '></i></span>'; }
  function vtDraw() {
    var el = document.getElementById('fw-vt');
    if (!vt.dir) { if (el) el.remove(); return; }
    if (!el) { el = document.createElement('aside'); el.id = 'fw-vt'; document.body.appendChild(el); }
    var d = vt.d || {}, r = d.result, body;
    var run = '<button class="b1 s" onclick="studioTestRun()"' + (d.running || vt.starting ? ' disabled' : '') + '>' + (r ? 'Test again' : 'Run the test') + '</button>';
    if (d.running || vt.starting) {
      body = '<div class="vt-wait"><i></i><div><b>' + vtEsc(d.step || 'Starting the test') + '</b><span>Fifty simulated viewers look at the thumbnails at phone size and pick. A few minutes. You can close this panel; the bell tells you when it is done.</span></div></div>';
    } else if (r) {
      var th = (r.thumbs || []).map(function (t, i) {
        return '<div class="vt-th"><img src="/studio/test/img?dir=' + encodeURIComponent(vt.dir) + '&name=' + encodeURIComponent(t.name) + '&v=' + r.at + '" alt="">' +
          '<div class="vt-row"><b>' + t.share + '%</b>' + vtBar(t.share, i === 0 && r.thumb_verdict !== 'too close to call') + '<em>' + t.votes + ' of ' + r.viewers + '</em></div>' +
          ((t.why || []).length ? '<ul>' + t.why.slice(0, 3).map(function (w) { return '<li>' + vtEsc(w) + '</li>'; }).join('') + '</ul>' : '') + '</div>';
      }).join('');
      var ti = (r.titles || []).map(function (t, i) {
        return '<div class="vt-ti"><span>' + vtEsc(t.name) + '</span><div class="vt-row"><b>' + t.share + '%</b>' + vtBar(t.share, i === 0 && r.title_verdict !== 'too close to call') + '<em>' + t.votes + ' of ' + r.viewers + '</em></div></div>';
      }).join('');
      body = (th ? '<div class="vt-h"><span>Thumbnails</span><em>' + vtEsc(r.thumb_verdict || '') + '</em></div>' + th : '') +
        (ti ? '<div class="vt-h"><span>Titles</span><em>' + vtEsc(r.title_verdict || '') + '</em></div>' + ti : '') +
        '<p class="vt-note">' + vtEsc(r.note || '') + '</p>';
    } else {
      body = (d.failed ? '<p class="vt-fail">' + vtEsc(d.failed) + '</p>' : '') +
        '<p class="vt-lede">Shows this video\'s thumbnails and titles to 50 simulated viewers and counts which each would tap. Every group sees them in a different order, so none wins by being first.</p>' +
        '<p class="vt-note">Simulated viewers are a model\'s judgement of the real pictures, not click data. It uses your Claude plan for a few minutes.</p>';
    }
    el.innerHTML = '<div class="vt-top"><div><span class="vt-cap">Thumbnail and title test</span><b>' + vtEsc(vt.name) + '</b></div><button class="vt-x" aria-label="Close" onclick="studioTest(null)">&times;</button></div>' +
      '<div class="vt-body">' + body + '</div><div class="vt-foot">' + run + '</div>';
  }
  window.studioTest = function (dir, name) {
    clearTimeout(vt.timer);
    vt.dir = dir || null; vt.name = name || ''; vt.d = null; vt.starting = false;
    vtDraw();
    if (dir) vtLoad();
  };
  window.studioTestRun = function () {
    if (!vt.dir || vt.starting) return;
    vt.starting = true; vtDraw();
    send('/job', { type: 'viewertest', dir: vt.dir }).then(function (r) {
      vt.starting = false;
      if (r && r.msg && r.ok === false) { vt.d = { failed: r.msg }; vtDraw(); return; }
      vt.d = { running: true, step: 'Starting the test', result: (vt.d || {}).result }; vtDraw();
      vt.timer = setTimeout(vtLoad, 3000);
    }).catch(function () { vt.starting = false; vt.d = { failed: 'The test did not start.' }; vtDraw(); });
  };
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && vt.dir) window.studioTest(null); });
})();

// ---- New video: its own screen (home.html vNew hands every format but Edit my clips to studioNewView).
// A builder: the format as tabs, the form as labelled rows in sections, and a rail that says what will be made and
// holds the one action. Under 980 px the rail is a bar at the foot. State and sending are home.html's own
// (nv.prompt, makeAnimated() and so on): only the markup is new.
(function () {
  var st = { vopen: false };
  var A = function (s) { return esc(s); };
  function seg(label, opts, cur, set, small) {
    return '<div class="nw-seg' + (small ? ' sm' : '') + '" role="radiogroup" aria-label="' + A(label) + '">' + opts.map(function (o) {
      return '<button type="button" role="radio" aria-checked="' + (cur === o[0]) + '" class="' + (cur === o[0] ? 'on' : '') + '" onclick="' + set + J(o[0]) + ';render()">' + A(o[1]) + '</button>';
    }).join('') + '</div>';
  }
  function field(label, control, hint, opt) {
    return '<div class="nw-f' + (opt && opt.wide ? ' nw-wide' : '') + '"><div class="nw-fl">' + A(label) + (opt && opt.optional ? '<em>Optional</em>' : '') + '</div><div class="nw-fc">' + control + (hint ? '<p class="nw-h">' + hint + '</p>' : '') + '</div></div>';
  }
  function check(kind, key, title, desc) {
    return '<label class="nw-ck"><input type="checkbox"' + (nv[kind][key] ? ' checked' : '') + ' onchange="nv.' + kind + '.' + key + '=this.checked;render()"><span><b>' + A(title) + '</b><small>' + A(desc) + '</small></span></label>';
  }
  function radio(kind, key, val, title, desc) {
    return '<label class="nw-ck"><input type="radio" name="nw-' + key + '"' + (nv[kind][key] === val ? ' checked' : '') + ' onchange="nv.' + kind + '.' + key + '=' + J(val) + ';render()"><span><b>' + A(title) + '</b><small>' + A(desc) + '</small></span></label>';
  }
  function input(kind, key, ph, ready, id) {
    return '<input class="nw-in" id="' + (id || 'nw-' + key) + '" placeholder="' + A(ph) + '" value="' + A(nv[kind][key] || '') + '" oninput="nv.' + kind + '.' + key + '=this.value;studioNwSync()">';
  }
  function area(kind, key, ph, rows, ready, id, change) {
    return '<textarea class="nw-ta" id="' + (id || 'nw-' + key) + '" rows="' + rows + '" placeholder="' + A(ph) + '" oninput="nv.' + kind + '.' + key + '=this.value;studioNwSync()"' + (change ? ' onchange="render()"' : '') + '>' + A(nv[kind][key] || '') + '</textarea>';
  }
  function sec(title, body, note) { return '<section class="nw-sec"><h2>' + A(title) + (note ? '<span>' + A(note) + '</span>' : '') + '</h2>' + body + '</section>'; }
  var shapeSet = "nv.aspectSet=1;nv.aspect=";
  var SHAPES = [['9:16', 'Tall 9:16'], ['16:9', 'Wide 16:9']];

  // the voice actor: one line saying who speaks, and the list behind Change
  var SRC = [['narrator', 'Natural', 'narrator'], ['edge', 'Microsoft', 'edge'], ['pocket', 'Studio', 'pocket'], ['kokoro', 'Offline', 'kokoro'], ['eleven', 'ElevenLabs', 'eleven']];
  function voiceOf() {
    if (typeof VO === 'undefined' || !VO || VO.loading || !nv.voice) return null;
    var src = VO[nv.voice.engine] || { voices: [] }, v = (src.voices || []).filter(function (x) { return x.id === nv.voice.id; })[0];
    var name = (SRC.filter(function (s) { return s[0] === nv.voice.engine; })[0] || [0, ''])[1];
    return { name: v ? v.name : nv.voice.id, desc: [v && v.desc, name].filter(Boolean).join(' · '), preview: (v && v.preview) || '' };
  }
  function voice() {
    voiceSec();                                   // home.html's own: loads the voices and picks the default one
    if (!VO || VO.loading) return '<div class="nw-vo"><div class="nw-vo-cur"><div><span>Loading the voices…</span></div></div></div>';
    var cur = voiceOf() || { name: 'None', desc: '', preview: '' }, tab = nv.vtab, V = nv.voice;
    var head = '<div class="nw-vo-cur"><div><b>' + A(cur.name) + '</b><span>' + A(cur.desc) + '</span></div>' +
      '<button type="button" class="nw-btn" onclick="pickVoice(' + J(V.engine) + ',' + J(V.id) + ',' + J(cur.preview) + ')">Play</button>' +
      '<button type="button" class="nw-btn" aria-expanded="' + st.vopen + '" onclick="studioNwVoice()">' + (st.vopen ? 'Done' : 'Change') + '</button></div>';
    if (!st.vopen) return '<div class="nw-vo">' + head + '</div>';
    var tabs = SRC.filter(function (s) { return s[0] === 'kokoro' || s[0] === 'eleven' || (VO[s[0]] || {}).ready; });
    var src = VO[tab] || { voices: [], ready: false }, list;
    var chip = function (v) { return '<button type="button" class="' + (V.engine === tab && V.id === v.id ? 'on' : '') + '" onclick="pickVoice(' + J(tab) + ',' + J(v.id) + ',' + J(v.preview || '') + ')">' + A(v.name) + '</button>'; };
    if (tab === 'eleven' && !src.ready) list = '<p class="nw-h">Voices from your own ElevenLabs account, paid to ElevenLabs. <button type="button" class="nw-link" onclick="rgo(\'settings\')">Connect it in Settings</button></p>';
    else if (tab === 'eleven') list = src.voices.length ? '<div class="nw-seg sm">' + src.voices.map(chip).join('') + '</div>' : '<p class="nw-h">' + A(src.msg || 'No voices in your ElevenLabs account yet.') + '</p>';
    else {
      var by = {}, order = [];
      (src.voices || []).forEach(function (v) { var g = v.desc || 'Voices'; if (!by[g]) { by[g] = []; order.push(g); } by[g].push(v); });
      list = '<div class="nw-vo-list">' + order.map(function (g) { return '<span>' + A(g) + '</span><div class="nw-seg sm">' + by[g].map(chip).join('') + '</div>'; }).join('') + '</div>';
    }
    var hint = { narrator: 'Runs on this Mac: free, offline, nothing sent anywhere.', pocket: 'Runs on this Mac: free and offline.',
      edge: 'Free Microsoft voices. Your script is sent to Microsoft to be spoken, so they need the internet.',
      kokoro: (VO.kokoro || {}).ready ? 'Runs on this Mac: free and offline.' : 'Installs on your first video (a 350 MB download, once).',
      eleven: src.ready ? 'Each video uses your ElevenLabs plan.' : '' }[tab];
    var paces = tab === 'narrator' ? [[0.92, 'Slower'], [1, 'Normal'], [1.08, 'Faster']] : tab === 'pocket' ? [[0.9, 'Slower'], [1, 'Normal'], [1.1, 'Faster']] : null;
    return '<div class="nw-vo">' + head + '<div class="nw-vo-pick">' + seg('Voice source', tabs.map(function (s) { return [s[0], s[1]]; }), tab, 'nv.vtab=', true) + list +
      '<div class="nw-vo-foot"><p class="nw-h">Click a voice to hear it. ' + hint + '</p>' + (paces ? '<div class="nw-pace"><span>Pace</span>' + seg('Pace', paces, nv.pace || 1, 'nv.pace=', true) + '</div>' : '') + '</div></div></div>';
  }
  window.studioNwVoice = function () { st.vopen = !st.vopen; render(); };
  // while typing nothing is redrawn (the caret stays put): only the action and the line under it follow
  window.studioNwSync = function () {
    var k = nvKind(), b = document.getElementById('make'), n = document.querySelector('.nw-note'); if (!FORMS[k] || !nv[k]) return;
    var f = FORMS[k](nv[k]); if (b) b.disabled = !f.ok; if (n) n.textContent = f.ok ? f.note : f.need;
  };

  // each format: its sections, what the rail says, and its action
  var FORMS = {
    prompt: function (P) {
      var s = P.style || '3d';
      return { body:
        sec('Brief', field('What is the video about?', area('prompt', 'text', 'A 60 second explainer on how a black hole forms, for curious teenagers', 5, 'promptReady()', 'sprompt'), 'Claude researches it, writes a script in scenes and shows it to you before anything is made.', { wide: 1 })) +
        sec('Format', field('Style', seg('Style', [['3d', '3D'], ['2d', 'Flat 2D'], ['auto', 'Let Claude pick']], s, 'nv.prompt.style='), s === '3d' ? 'Lit 3D scenes built from the Library\'s worlds, characters and props. Takes longer to make.' : s === '2d' ? 'Flat drawn graphics and charts. Quicker.' : 'Claude picks what suits the topic.') +
          field('Shape', seg('Shape', SHAPES, aspectOf(), shapeSet), aspectOf() === '9:16' ? 'For TikTok, Reels and Shorts.' : 'For YouTube.') +
          field('Length', seg('Length', [15, 30, 60, 90, 180, 300].map(function (n) { return [n, n < 120 ? n + ' s' : n / 60 + ' min']; }), P.length, 'nv.prompt.length='))) +
        sec('Narration', field('Voiceover', check('prompt', 'voice', 'Narrate the script', 'An AI voice reads it. Off: the video carries itself with text and sound.')) + (P.voice ? field('Voice actor', voice()) : '')) +
        sec('Text and sound', field('Include', check('prompt', 'caption', 'On-screen text', 'Word-timed captions of what is said.') + check('prompt', 'music', 'Music', 'Made for this video, so nothing to licence. It dips under the voice.') +
          ((S.keys.elevenlabs || {}).set ? check('prompt', 'gensfx', 'Sounds made by ElevenLabs', 'Each scene\'s sounds are made for it on your ElevenLabs account. Off: free recordings are used.') : ''))) +
        sec('Reference', field('Videos to copy the look of', area('prompt', 'refs', 'Paste links, one a line', 2), 'Only their style is measured. None of their footage is used.', { optional: 1 })),
        rows: [['Style', { '3d': '3D', '2d': 'Flat 2D', auto: 'Claude picks' }[s]], ['Shape', aspectOf() === '9:16' ? 'Tall 9:16' : 'Wide 16:9'], ['Length', P.length < 120 ? P.length + ' s' : P.length / 60 + ' min'],
          ['Voice', P.voice ? (voiceOf() || {}).name || 'Loading' : 'None'], ['Captions', P.caption ? 'On' : 'Off'], ['Music', P.music ? 'On' : 'Off']],
        ok: P.text.trim().length >= 8 && (P.voice || P.caption || P.music), go: 'Make my video', act: 'makeAnimated()',
        need: P.voice || P.caption || P.music ? 'Say what the video is about to continue.' : 'Turn on a voiceover, on-screen text or music.',
        note: 'You approve the script first. The video opens in the editor, where you can change anything.' };
    },
    long: function (P) {
      var v = P.visuals || 'auto', own = (P.voiceover || '').trim();
      var ai = aiOn() ? check('long', 'ai', 'AI-generated shots', 'A few shots made by ' + aiName() + ' for what nobody filmed. Each spends credits on your account there; Claude tells you how many first.') : '';
      return { body:
        sec('Brief', field('What is the video about?', area('long', 'text', 'Why honey never spoils, for a curious general audience, calm documentary tone', 5, 'longReady()', 'slong'), 'Claude researches it and shows you the script, with its sources, before anything is made.', { wide: 1 })) +
        sec('Format', field('Length', seg('Length', [2, 3, 5, 8, 10, 15].map(function (n) { return [n, n + ' min']; }), P.minutes, 'nv.long.minutes='), 'About ' + P.minutes * 4 + ' minutes to make and ' + P.minutes * 2 + ' to render.') +
          field('Shape', seg('Shape', [['16:9', 'Wide 16:9'], ['9:16', 'Tall 9:16']], P.shape, 'nv.long.shape=')) +
          field('Look', seg('Look', [['auto', 'Auto'], ['mixed', 'Mixed'], ['real', 'Real footage'], ['animated', 'Fully animated']], v, 'nv.long.visuals='),
            { auto: 'Decided from your topic: real footage for real people and events, animation for what no camera can show.', mixed: 'Real footage and photos, with animated graphics for the ideas and numbers.', real: 'Only real footage and photographs. Numbers appear on the footage.', animated: 'Every shot is animated for this video. No found footage.' }[v]) +
          field('Quality', seg('Quality', [['1080', '1080p'], ['4k', '4K']], P.quality || '1080', 'nv.long.quality='), P.quality === '4k' ? '4K takes about four times as long to render.' : '')) +
        sec('Narration', (own ? '' : field('Voice actor', voice())) +
          field('Your own recording', input('long', 'voiceover', '~/Desktop/voiceover.m4a', 'longReady()') , 'The path of a recording of you reading your script. The video is cut to your words: no script is written and no AI voice is used.', { optional: 1 })) +
        sec('Footage', field('Use', check('long', 'youtube', 'Footage found on YouTube', 'A few seconds each from other people\'s videos, listed in your publishing kit. Publishing them is your call.') +
          check('long', 'photos', 'Free pictures', 'From Wikimedia Commons and Openverse: free to reuse, credited in the kit.') +
          ((S.keys.pexels || {}).set || (S.keys.pixabay || {}).set ? check('long', 'licensed', 'Licensed stock first', 'Pexels and Pixabay footage is tried before YouTube for every shot.') : '') + ai,
          'Charts, lists, quotes and big numbers are always made from the script.' + (aiOn() ? '' : ' For AI-generated shots, <button type="button" class="nw-link" onclick="rgo(\'settings\')">connect a service in Settings</button>.')) +
          field('Your own clips', input('long', 'own', '~/Movies/my-broll'), 'A folder of your footage to use where it fits.', { optional: 1 })) +
        sec('Text and sound', field('Include', check('long', 'caption', 'Captions', 'Every word, as it is said.') + check('long', 'music', 'Music and sound', 'A track chosen for this video, quiet under the voice, and a sound where something lands.'))),
        rows: [['Length', P.minutes + ' min'], ['Shape', P.shape === '16:9' ? 'Wide 16:9' : 'Tall 9:16'], ['Look', { auto: 'Auto', mixed: 'Mixed', real: 'Real footage', animated: 'Animated' }[v]], ['Quality', P.quality === '4k' ? '4K' : '1080p'],
          ['Voice', own ? 'Your recording' : (voiceOf() || {}).name || 'Loading'], ['Captions', P.caption ? 'On' : 'Off'], ['Music', P.music ? 'On' : 'Off']],
        ok: P.text.trim().length >= 8 || !!own, go: 'Make my video', act: 'makeLong()', need: 'Say what the video is about to continue.',
        note: 'You approve the script first. The video opens in the editor, where you can change anything.' };
    },
    like: function (P) {
      var inc = check('like', 'match', 'Match the video', 'A voiceover, on-screen text and music wherever the video has them.') +
        (P.match ? '' : check('like', 'voice', 'AI voiceover', 'The voice actor below reads the script.') + check('like', 'caption', 'On-screen text', 'Word-timed captions of what is said.') + check('like', 'music', 'Music', 'Made for this video, so nothing to licence.'));
      return { body:
        sec('Source', field('The video you like', input('like', 'link', 'https://www.youtube.com/shorts/…', 'likeReady()', 'slike'), 'A YouTube, TikTok or Instagram link, or a file\'s path. Its length, pace, structure and look are measured. None of its footage, words or music is reused.', { wide: 1 }) +
          field('What should yours be about?', area('like', 'topic', 'Leave it empty and Claude suggests topics in the same niche for you to pick', 3), '', { wide: 1, optional: 1 })) +
        sec('Format', field('Shape', seg('Shape', [['auto', 'Same as the video'], ['9:16', 'Tall 9:16'], ['16:9', 'Wide 16:9']], P.shape, 'nv.like.shape='))) +
        sec('Narration and sound', field('Include', inc) + (P.match || P.voice ? field('Voice actor', voice(), P.match ? 'Used if the video has a voiceover.' : '') : '')),
        rows: [['Shape', P.shape === 'auto' ? 'Same as the video' : P.shape === '9:16' ? 'Tall 9:16' : 'Wide 16:9'], ['Length', 'Same as the video'],
          ['Sound and text', P.match ? 'Matches the video' : ['voice', 'caption', 'music'].filter(function (k) { return P[k]; }).map(function (k) { return { voice: 'Voice', caption: 'Text', music: 'Music' }[k]; }).join(', ') || 'None']],
        ok: likeOk(), go: 'Make one like this', act: 'makeLike()', need: P.match || P.voice || P.caption || P.music ? 'Paste the video\'s link to continue.' : 'Turn on a voiceover, on-screen text or music.',
        note: 'You approve the script first. The video opens in the editor, where you can change anything.' };
    },
    stream: function (P) {
      var tall = aspectOf() === '9:16', styles = [['', 'Gaming look']].concat(((L && L.styles) || []).filter(function (c) { return c.id && !c.studying; }).map(function (c) { return [c.id, c.name || c.id]; }));
      var LEN = { short: '20 to 40 s', mid: '40 to 60 s', long: '60 to 90 s' };
      return { body:
        sec('Source', field('Streams or gameplay videos', area('stream', 'links', 'https://www.youtube.com/watch?v=…', 4, 'streamReady()', 'slinks'), 'Up to 5, one a line: YouTube, Twitch or Kick links, a channel link for its newest streams, or a video file\'s path. Only clip videos you have the right to use.', { wide: 1 }) +
          field('From a channel link', seg('From a channel link', [[1, 'Newest stream'], [3, 'Newest 3'], [5, 'Newest 5']], P.latest, 'nv.stream.latest='), 'Used only when a link is a channel.')) +
        sec('Clips', field('How many', seg('How many clips', [[1, '1'], [3, '3'], [5, '5']], P.count, 'nv.stream.count=')) +
          field('Each clip', seg('Each clip', [['short', LEN.short], ['mid', LEN.mid], ['long', LEN.long]], P.length, 'nv.stream.length=')) +
          field('Shape', seg('Shape', SHAPES, aspectOf(), shapeSet)) +
          (tall ? field('Layout', radio('stream', 'layout', 'auto', 'Claude decides', 'Facecam on top if there is one, else the best fit.') + radio('stream', 'layout', 'facecam', 'Facecam on top', 'The streamer above, the game below.') +
            radio('stream', 'layout', 'follow', 'Follow the face', 'For IRL and just-chatting streams.') + radio('stream', 'layout', 'fit', 'Whole frame', 'The full picture over a blurred copy of itself.')) : '')) +
        sec('Look', field('Style', seg('Style', styles, P.style, 'nv.stream.style='), P.style ? 'Each clip goes through your styled edit: its captions, zooms and cards. A few minutes a clip.' : 'Big captions and a hook title. Quick.') +
          (P.style ? '' : field('Include', check('stream', 'captions', 'Captions', 'Big word-by-word captions of what is said.') + check('stream', 'titles', 'Hook title', 'A short line on top for the first seconds.')))),
        rows: [['Clips', String(P.count)], ['Each clip', LEN[P.length]], ['Shape', tall ? 'Tall 9:16' : 'Wide 16:9'], ['Look', (styles.filter(function (x) { return x[0] === P.style; })[0] || styles[0])[1]]],
        ok: streamOk(), go: 'Find the best moments', act: 'makeStream()', need: 'Paste a stream or video link to continue.',
        note: 'You pick the moments first. Each clip opens in the editor, where you can change anything.' };
    },
    ugc: function (P) {
      var has = P.clips.trim().length > 0;
      return { body:
        sec('Product', field('Name', input('ugc', 'product', 'The product\'s name', 'ugcReady()')) +
          field('What it does', area('ugc', 'about', 'What it does and why someone would want it', 3, 'ugcReady()'), 'Only what is true. The ad says nothing you do not say here or on its page.') +
          field('Who it is for', input('ugc', 'audience', 'Busy parents, first-time runners…'), '', { optional: 1 }) + field('Its page', input('ugc', 'link', 'https://'), '', { optional: 1 })) +
        sec('Filmed clips', field('Clips of the person talking', area('ugc', 'clips', '~/Movies/ugc-takes, or the clips\' paths, one a line', 2, '', '', true), 'Vertical clips: each hook, and the script in one or two takes. Leave empty to get the script and shot list first.', { optional: 1 })) +
        (has ? sec('The ads', field('Versions', seg('Versions', [[1, '1'], [3, '3'], [5, '5']], P.versions, 'nv.ugc.versions='), 'Each opens on a different hook and shares the rest, so you can test which works.') +
          field('Product pictures or clips', area('ugc', 'media', 'Paths, one a line', 2), 'Shown over the voice while the product is described.', { optional: 1 }) +
          field('Include', check('ugc', 'caption', 'Captions', 'Every word, as it is said.') + check('ugc', 'music', 'Music', 'A quiet bed made for this ad.')) +
          field('Last card', input('ugc', 'cta', 'Link in bio'), '', { optional: 1 })) : ''),
        rows: has ? [['Makes', P.versions + ' version' + (P.versions > 1 ? 's' : '')], ['Shape', 'Tall 9:16'], ['Captions', P.caption ? 'On' : 'Off'], ['Music', P.music ? 'On' : 'Off']] : [['Makes', 'Hooks, a script and a shot list'], ['Then', 'Film it and come back with the clips']],
        ok: P.product.trim().length >= 2 && P.about.trim().length >= 8, go: has ? 'Make my ads' : 'Write what to film', act: 'makeUgc()', need: 'Name the product and say what it does to continue.',
        note: 'Real people and true claims only: never a made-up customer or review.' };
    }
  };

  // the heading and the format tabs, shared with Edit my clips (home.html draws that format's own body)
  window.studioNewHead = function (kind) {
    var k = KINDS.filter(function (x) { return x[0] === kind; })[0] || KINDS[0];
    return '<div class="nw-head"><h1>New video</h1><p>' + A(k[2]) + '</p><div class="nw-tabs" role="tablist" aria-label="What kind of video">' + KINDS.map(function (x) {
      return '<button type="button" role="tab" aria-selected="' + (x[0] === kind) + '" class="' + (x[0] === kind ? 'on' : '') + '" onclick="setKind(' + J(x[0]) + ')">' + A(x[1]) + '</button>';
    }).join('') + '</div></div>';
  };
  // Edit my clips: home.html's own clip picker and its script, attachments, b-roll and notes sections, placed in this
  // screen (their state, uploads and drag handlers are untouched). The rail's action goes on to the style step.
  window.studioClipsView = function (picker) {
    var n = nv.sel.length, k = KINDS[0], up = nv.up.some(function (u) { return !u.bad; }), len = total();
    var order = n ? '<div class="order" id="order">' + nv.sel.map(function (p, i) { var c = clipOf(p);
      return '<div draggable="true" data-i="' + i + '"><div class="th" style="background-image:url(\'' + A(c.thumb || '') + '\')"></div><div style="min-width:0"><div class="nw-on">' + (i + 1) + '</div><div class="nw-od">' + (c.duration ? fmtT(c.duration) : A(c.name)) + '</div></div></div>'; }).join('') + '</div>' : '';
    var join = function (v, title, desc) { return '<label class="nw-ck"><input type="radio" name="nw-join"' + (!!nv.join === v ? ' checked' : '') + ' onchange="nv.join=' + v + ';render()"><span><b>' + title + '</b><small>' + desc + '</small></span></label>'; };
    var body = sec('Clips', picker, n ? n + ' picked' : '') +
      sec('Format', (n >= 2 ? field('These ' + n + ' clips are', join(true, 'One video, joined in this order', 'They play back to back.' + (len ? ' About ' + fmtT(len) + ' long.' : '')) + join(false, 'Separate videos', 'Each clip becomes its own video: ' + n + ' in total.')) : '') +
        (n > 1 ? field('Order', order, 'Drag to change the order they play.') : '') +
        field('Shape', seg('Shape', SHAPES, aspectOf(), shapeSet), aspectOf() === '9:16' ? 'For TikTok, Reels and Shorts.' : 'For YouTube.')) +
      '<div class="nw-old">' + scriptSec() + assetSec() + brollSec() + instrSec() + '</div>';
    var rows = [['Format', k[1]], ['Clips', n ? String(n) + (n > 1 ? (nv.join ? ', joined' : ', separate') : '') : 'None yet'], ['Length', len ? fmtT(len) : 'Not known yet'], ['Shape', aspectOf() === '9:16' ? 'Tall 9:16' : 'Wide 16:9'], ['Script', nv.script ? 'Added' : 'None']];
    var ok = n && !up, steps = ['Pick the clips you want, in the order they play.', 'Pick the style: a creator\'s look, or your own.', 'Claude cuts and styles it, and the video opens in the editor.'];
    return '<div class="nw">' + studioNewHead('clips') + '<div class="nw-body"><div class="nw-form"><div class="nw-col nw-full">' + body + '</div></div>' +
      '<aside class="nw-rail" aria-label="Summary"><div class="nw-sum"><h2>Summary</h2><dl>' + rows.map(function (r) { return '<div><dt>' + A(r[0]) + '</dt><dd>' + A(r[1]) + '</dd></div>'; }).join('') + '</dl></div>' +
      '<p class="nw-line">' + A(n ? n + ' clip' + (n > 1 ? 's' : '') + (len ? ' · ' + fmtT(len) : '') + ' · ' + rows[3][1] : 'No clips picked yet') + '</p>' +
      '<div class="nw-act"><button type="button" class="nw-go" id="next"' + (ok ? '' : ' disabled') + ' onclick="rgo(\'style\')">Next: pick a style</button><p class="nw-note">' + (up ? 'Wait for the clips to finish adding.' : n ? 'Step 1 of 2. Nothing starts until you pick a style.' : 'Pick at least one clip to continue.') + '</p></div>' +
      '<div class="nw-steps"><h2>What happens next</h2><ol>' + steps.map(function (x) { return '<li>' + A(x) + '</li>'; }).join('') + '</ol></div></aside></div></div>';
  };
  // Pick a style (step 2 of Edit my clips): the styles as a grid of radio cards (home.html's own pickCard, with its
  // hover preview), and the same rail: what will be made, and the one action.
  window.studioStyleView = function (cards) {
    var n = nv.sel.length, c0 = clipOf(nv.sel[0]), cur = cards.filter(function (c) { return c.id === nv.style; })[0], len = total();
    var sorted = cards.slice().sort(function (a, b) { return (isDefault(b) - isDefault(a)) || (!!b.studying - !!a.studying) || (!!b.own - !!a.own) || ((b.made || 0) - (a.made || 0)); });
    var name = cur ? dname(cur) : styleName(nv.style);
    var rows = [['Clips', n + (n > 1 ? (nv.join ? ', joined' : ', separate') : '')], ['Length', len ? fmtT(Math.round(len)) : 'Not known yet'], ['Shape', aspectOf() === '9:16' ? 'Tall 9:16' : 'Wide 16:9'], ['Script', nv.script ? 'Added' : 'None'], ['Style', name]];
    var live = S.listening || S.new_claude;
    return '<div class="nw"><div class="nw-head nw-step"><button type="button" class="nw-back" onclick="rgo(\'new\')">' + ic('back', 14, 2) + 'Clips</button><h1>Pick a style</h1><p>Step 2 of 2. The style decides the captions, zooms, cards and sound of the finished video.</p></div>' +
      '<div class="nw-body"><div class="nw-form"><div class="nw-col nw-full"><section class="nw-sec"><h2>Styles<span>' + cards.length + '</span><button type="button" class="nw-btn" onclick="openCreate()">New style</button></h2>' +
      (sorted.length ? '<div class="nw-styles" role="radiogroup" aria-label="Styles">' + sorted.map(function (c) { return pickCard(c, cards.indexOf(c)); }).join('') + '</div>' : '<p class="nw-h">No styles yet. Make one from a creator you like.</p>') + '</section></div></div>' +
      '<aside class="nw-rail" aria-label="Summary"><div class="nw-sum"><h2>Summary</h2><div class="nw-clip"><span style="background-image:url(\'' + A(c0.thumb || '') + '\')"></span><div><b>' + A(n > 1 ? n + ' clips' : c0.name) + '</b><button type="button" class="nw-link" onclick="rgo(\'new\')">Change clips</button></div></div>' +
      '<dl>' + rows.map(function (r) { return '<div><dt>' + A(r[0]) + '</dt><dd>' + A(r[1]) + '</dd></div>'; }).join('') + '</dl>' +
      (cur && cur.runs ? '<p class="nw-h">Runs ' + cur.runs.map(A).join(', then ') + '. <button type="button" class="nw-link" onclick="openStyle(' + J(cur.id) + ')">Open this style</button></p>' : '') + '</div>' +
      '<p class="nw-line">' + A(n + ' clip' + (n > 1 ? 's' : '') + ' · ' + name) + '</p>' +
      (live ? '' : '<div class="nw-err">' + connectHTML('Claude is not listening.') + '</div>') +
      '<div class="nw-act"><button type="button" class="nw-go" id="make" onclick="makeVideo()">Make my video</button><p class="nw-note">First the cut. Captions, zooms and sound start after you approve it.</p></div>' +
      '<div class="nw-steps"><h2>What happens next</h2><ol><li>Claude cuts your clips and shows you the cut.</li><li>On your OK it adds the style: captions, zooms, cards and sound.</li><li>The video opens in the editor, where you can change anything.</li></ol></div></aside></div></div>';
  };
  window.studioNewView = function (kind) {
    var P = nv[kind], f = FORMS[kind](P), k = KINDS.filter(function (x) { return x[0] === kind; })[0];
    var rows = [['Format', k[1]]].concat(f.rows);
    return '<div class="nw">' + studioNewHead(kind) + '<div class="nw-body"><div class="nw-form"><div class="nw-col">' + f.body + '</div></div>' +
      '<aside class="nw-rail" aria-label="Summary"><div class="nw-sum"><h2>Summary</h2><dl>' + rows.map(function (r) { return '<div><dt>' + A(r[0]) + '</dt><dd>' + A(r[1]) + '</dd></div>'; }).join('') + '</dl></div>' +
      '<p class="nw-line">' + A(f.rows.map(function (r) { return r[1]; }).slice(0, 4).join(' · ')) + '</p>' +
      (P.msg ? '<p class="nw-err" role="alert">' + A(P.msg) + '</p>' : '') +
      '<div class="nw-act"><button type="button" class="nw-go" id="make"' + (f.ok ? '' : ' disabled') + ' onclick="' + f.act + '">' + A(f.go) + '</button><p class="nw-note">' + A(f.ok ? f.note : f.need) + '</p></div>' +
      '<div class="nw-steps"><h2>What happens next</h2><ol>' + KHOW[kind].map(function (t) { return '<li>' + A(t) + '</li>'; }).join('') + '</ol></div></aside></div></div>';
  };
})();

// ============================================================ start-up while macOS is still asking for folder access
// The first read of a videos folder in Desktop, Documents or Downloads waits for the user's answer to macOS's own
// question. Until then the page had nothing to draw. This says what is being waited for, and what to do if it was refused.
(function () {
  var el = null, shown = false;
  var A = function (t) { return String(t == null ? '' : t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  var draw = function (a) {
    if (!a || a.state === 'ok') { if (el) { el.remove(); el = null; } return; }
    if (!el) { el = document.createElement('div'); el.className = 'fwa'; el.setAttribute('role', 'alertdialog'); el.setAttribute('aria-live', 'polite'); document.body.appendChild(el); }
    shown = true;
    var key = a.state + '|' + a.folder;
    if (el.dataset.key === key) return;
    el.dataset.key = key;
    el.innerHTML = a.state === 'denied'
      ? '<div class="fwa-box"><h1>Framewise can’t open your videos folder</h1><p>Access to <b>' + A(a.folder) + '</b> is turned off for Framewise.</p>' +
        '<ol><li>Open System Settings.</li><li>Go to Privacy &amp; Security, then Files and Folders.</li><li>Under Framewise, turn the folder on.</li></ol>' +
        '<div class="fwa-act"><button type="button" class="fwa-btn" onclick="studioAccessAgain()">Try again</button></div></div>'
      : '<div class="fwa-box"><h1>Allow access to your videos folder</h1><p>macOS is asking whether Framewise can open <b>' + A(a.folder) + '</b>. Choose Allow in that window.</p>' +
        '<p class="fwa-sub">Your videos stay on this computer.</p><p class="fwa-wait"><i></i>Waiting for your answer</p></div>';
  };
  var tick = function (again) {
    fetch('/studio/access' + (again ? '?again=1' : ''), { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (a) {
      draw(a);
      if (a.state === 'wait') return setTimeout(tick, 1000);
      if (a.state === 'ok' && shown) setTimeout(function () { var blank = false; try { blank = !L; } catch (e) { blank = true; } if (blank) location.reload(); }, 2500);
    }).catch(function () { setTimeout(tick, 2000); });
  };
  window.studioAccessDraw = draw;
  window.studioAccessAgain = function () { tick(true); };
  tick();
})();

// ---- Publish: a video's publishing package as a page (home.html routes rv 'publish' here, the address is
// #publish/<folder>). The title options with the one in use, the thumbnails, the description, tags, chapters and first
// comment, each with Copy; what the checks still flag; and the one action that has Claude make or remake it
// (/job type publish, the studio plugin's publish skill). Read from /studio/publish.
(function () {
  var pb = { dir: null, d: null, at: 0, timer: null, starting: false, open: false };
  var get = function (u) { return fetch(u, { credentials: 'same-origin' }).then(function (r) { return r.json(); }); };
  var send = function (u, b) { return fetch(u, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) }).then(function (r) { return r.json(); }); };
  var E = function (x) { return String(x == null ? '' : x).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var STAGE = { idea: 'The idea', titles: 'Titles', thumb: 'Thumbnails', hook: 'The first 30 seconds', copy: 'The script', kit: 'Description and tags' };
  function redrawPb() { if (typeof rv !== 'undefined' && rv === 'publish' && typeof render === 'function') render(); }
  function load() {
    if (!pb.dir) return;
    var dir = pb.dir;
    pb.at = Date.now();
    get('/studio/publish?dir=' + encodeURIComponent(dir)).then(function (d) {
      if (pb.dir !== dir) return;
      var was = JSON.stringify(pb.d); pb.d = d;
      if (was !== JSON.stringify(d)) redrawPb();
      clearTimeout(pb.timer);
      if (d.running) pb.timer = setTimeout(load, 3000);
    }).catch(function () { if (pb.dir === dir) { pb.d = { ok: false, missing: true }; redrawPb(); } });
  }
  window.studioPublish = function (dir) {
    clearTimeout(pb.timer);
    pb.dir = dir; pb.d = null; pb.starting = false; pb.open = false;
    try { ui.pub = dir; ui.cmenu = null; } catch (e) {}
    rgo('publish');
    load();
  };
  window.studioPublishMake = function () {
    if (!pb.dir || pb.starting) return;
    pb.starting = true; redrawPb();
    send('/job', { type: 'publish', dir: pb.dir }).then(function (r) {
      pb.starting = false;
      if (r && r.ok === false && r.msg) { toast(r.msg); redrawPb(); return; }
      pb.d = Object.assign({}, pb.d || {}, { running: true, step: 'Starting' }); redrawPb();
      pb.timer = setTimeout(load, 2500);
    }).catch(function () { pb.starting = false; toast('The package did not start.'); redrawPb(); });
  };
  window.studioPublishTitle = function (i) {
    var t = ((pb.d || {}).titles || [])[i];
    if (!t || t === pb.d.title) return;
    pb.d.title = t; redrawPb();
    send('/studio/publish', { dir: pb.dir, title: t }).then(function (d) { if (d && d.ok) { pb.d = d; redrawPb(); } });
  };
  window.studioPublishCopy = function (what, i) {
    var d = pb.d || {}, text = what === 'title' ? d.titles[i] : what === 'description' ? d.description : what === 'tags' ? (d.tags || []).join(', ') :
      what === 'hashtags' ? (d.hashtags || []).map(function (h) { return h.charAt(0) === '#' ? h : '#' + h; }).join(' ') :
        what === 'chapters' ? (d.chapters || []).map(function (c) { return c[0] + ' ' + c[1]; }).join('\n') : what === 'pinned' ? d.pinned : '';
    var done = function () { toast('Copied'); };
    var old = function () { var a = document.createElement('textarea'); a.value = text; a.style.position = 'fixed'; a.style.opacity = '0'; document.body.appendChild(a); a.select(); try { document.execCommand('copy'); done(); } catch (e) { toast('Could not copy'); } a.remove(); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, old); else old();
  };
  window.studioPublishAuto = function (on) { send('/studio/publish', { auto: !!on }).then(function () { if (pb.d) pb.d.auto = !!on; }); };
  window.studioPublishToggle = function () { pb.open = !pb.open; redrawPb(); };
  function copyBtn(what, i) { return '<button type="button" class="pb-copy" onclick="studioPublishCopy(\'' + what + '\'' + (i == null ? '' : ',' + i) + ')">Copy</button>'; }
  function sec(title, aside, body) { return '<section class="pb-sec"><div class="pb-h"><h2>' + title + '</h2>' + (aside || '') + '</div>' + body + '</section>'; }
  window.studioPublishView = function () {
    var dir = (typeof ui !== 'undefined' && ui.pub) || pb.dir;
    if (dir && dir !== pb.dir) { pb.dir = dir; pb.d = null; load(); }
    else if (pb.dir && !pb.d && Date.now() - pb.at > 4000) load();
    var v = ((typeof L !== 'undefined' && L && L.videos) || []).filter(function (x) { return x.dir === pb.dir; })[0] || {};
    var d = pb.d, name = v.name || 'This video';
    var back = '<button type="button" class="pb-back" onclick="rgo(\'videos\')">' + ic('chev', 14, 2) + 'Videos</button>';
    var head = function (acts) { return back + '<div class="pb-top"><div class="ph"><h1>Publish</h1><p>' + E(name) + '</p></div><div class="row hact">' + (acts || '') + '</div></div>'; };
    if (!pb.dir) return '<div class="pgc pb">' + head() + '<p class="pb-none">Pick a video from Videos, then choose Publish.</p></div>';
    if (!d) return '<div class="pgc pb">' + head() + '<p class="pb-none">Loading…</p></div>';
    if (d.ok === false) return '<div class="pgc pb">' + head() + '<p class="pb-none">' + (d.missing ? 'This video is no longer in your library.' : 'The publishing tools are not installed with this copy of Framewise.') + '</p></div>';
    var busy = d.running || pb.starting;
    var make = '<button type="button" class="' + (d.has ? 'b2' : 'b1') + '" onclick="studioPublishMake()"' + (busy || !d.video ? ' disabled' : '') + '>' + (busy ? 'Making…' : d.has ? 'Make again' : 'Make the package') + '</button>';
    var acts = (d.has && d.thumbnails.length > 1 && window.studioTest ? '<button type="button" class="b2" onclick="studioTest(' + J(pb.dir) + ',' + J(name) + ')">Test with viewers</button>' : '') +
      (d.has ? '<button type="button" class="b2" onclick="post(\'/reveal\',{export:' + J(pb.dir) + '})">Show files</button>' : '') + make;
    var wait = busy ? '<div class="pb-wait" role="status"><i></i><div><b>' + E(d.step || 'Starting') + '</b><span>Claude is writing the titles, making the thumbnails and the description. A few minutes; you can leave this page.</span></div></div>' : '';
    if (!d.has) {
      return '<div class="pgc pb">' + head(make) + wait + (busy ? '' : '<div class="pb-empty"><b>No publishing package yet</b><p>' +
        (d.video ? 'Three titles, three thumbnails, a description with chapters, tags and a first comment, made from this video and checked against YouTube\'s limits.' : 'This video is not finished yet. The package is made from the finished video.') +
        '</p>' + (d.failed ? '<p class="pb-err" role="alert">' + E(d.failed) + '</p>' : '') + '</div>') + '</div>';
    }
    var img = function (n) { return '/studio/test/img?dir=' + encodeURIComponent(pb.dir) + '&name=' + encodeURIComponent(n) + '&v=' + (d.stamp || (d.thumbnails.length + '-' + (d.length || 0))); };
    var share = {}; ((d.test || {}).thumbs || []).forEach(function (t) { share[t.name] = t.share; });
    var mmss = function (s) { s = Math.round(s || 0); return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2); };
    var cap1 = function (x) { x = String(x || ''); return x.charAt(0).toUpperCase() + x.slice(1); };   // a caption starts with a capital (the theme's own rule is overridden further down)
    var tshare = {}; ((d.test || {}).titles || []).forEach(function (t) { tshare[t.text || t.title] = t.share; });
    var titles = d.titles.length ? '<div class="pb-titles" role="radiogroup" aria-label="Title">' + d.titles.map(function (t, i) {
      var on = t === d.title || (!d.title && i === 0);
      return '<div class="pb-title' + (on ? ' on' : '') + '"><button type="button" role="radio" aria-checked="' + on + '" onclick="studioPublishTitle(' + i + ')"><i></i><span>' + E(t) + '</span></button>' +
        '<em>' + (tshare[t] != null ? tshare[t] + '% · ' : '') + t.length + ' characters</em>' + copyBtn('title', i) + '</div>';
    }).join('') + '</div>' : '<p class="pb-none">No titles yet.</p>';
    var thumbs = d.thumbnails.length ? '<div class="pb-thumbs' + (d.vertical ? ' tall' : '') + '">' + d.thumbnails.map(function (t) {
      return '<figure><img src="' + img(t.name) + '" alt="' + E(t.words || 'Thumbnail') + '" loading="lazy"><figcaption>' + (share[t.name] != null ? '<b>' + share[t.name] + '%</b>' : '') +
        '<span>' + E(cap1(t.why || t.words || t.name)) + (t.ai ? ' <em>Generated picture</em>' : '') + '</span></figcaption></figure>';
    }).join('') + '</div>' +
      // the same three at the size of a phone's "up next" list, beside the chosen title: what cannot be read here is not read
      (d.vertical ? '' : '<p class="pb-sub">In a phone\'s list</p><div class="pb-feed">' + d.thumbnails.map(function (t) {
        return '<div class="pb-feed-i"><img src="' + img(t.name) + '" alt="" loading="lazy"><div><b>' + E(d.title || d.titles[0] || name) + '</b><span>' + E(mmss(d.length)) + '</span></div></div>';
      }).join('') + '</div>') : '<p class="pb-none">No thumbnails yet.</p>';
    var left = d.left ? '<section class="pb-fix"><button type="button" class="pb-fix-h" aria-expanded="' + pb.open + '" onclick="studioPublishToggle()"><b>' + d.left + ' thing' + (d.left > 1 ? 's' : '') + ' the checks still flag</b><span>' + (pb.open ? 'Hide' : 'Show') + '</span></button>' +
      (pb.open ? Object.keys(d.gaps).filter(function (k) { return d.gaps[k].length; }).map(function (k) { return '<div class="pb-fix-g"><em>' + STAGE[k] + '</em><ul>' + d.gaps[k].map(function (g) { return '<li>' + E(g) + '</li>'; }).join('') + '</ul></div>'; }).join('') : '') + '</section>' : '';
    var idea = d.idea && d.idea.promise ? sec('What this video is', '', '<dl class="pb-idea">' + [['For', d.idea.viewer], ['Angle', d.idea.angle], ['Promise', d.idea.promise]].filter(function (r) { return r[1]; }).map(function (r) { return '<dt>' + r[0] + '</dt><dd>' + E(r[1]) + '</dd>'; }).join('') + '</dl>') : '';
    return '<div class="pgc pb">' + head(acts) + wait + left +
      sec('Title', '<span class="pb-aside">The one marked is used in the kit</span>', titles) +
      sec(d.vertical ? 'Covers' : 'Thumbnails', d.test ? '<span class="pb-aside">Share of ' + ((d.test || {}).viewers || 50) + ' simulated viewers</span>' : '', thumbs) +
      (window.studioYouTubeSection ? studioYouTubeSection(pb.dir, img) : '') +
      (d.description ? sec('Description', copyBtn('description'), '<pre class="pb-pre">' + E(d.description) + '</pre>') : '') +
      (d.chapters.length ? sec('Chapters', copyBtn('chapters'), '<ol class="pb-ch">' + d.chapters.map(function (c) { return '<li><em>' + E(c[0]) + '</em><span>' + E(c[1]) + '</span></li>'; }).join('') + '</ol>') : '') +
      (d.tags.length ? sec('Tags', copyBtn('tags'), '<div class="pb-tags">' + d.tags.map(function (t) { return '<span>' + E(t) + '</span>'; }).join('') + '</div>') : '') +
      (d.hashtags.length ? sec('Hashtags', copyBtn('hashtags'), '<div class="pb-tags">' + d.hashtags.map(function (t) { return '<span>' + E(t.charAt(0) === '#' ? t : '#' + t) + '</span>'; }).join('') + '</div>') : '') +
      (d.pinned ? sec('First comment', copyBtn('pinned'), '<p class="pb-p">' + E(d.pinned) + '</p>') : '') + idea + '</div>';
  };
})();

// ---- Channel: who the videos are for, the topics to make next, what has been made and the lessons learned, as a page
// (home.html routes rv 'channel' here). The profile is the user's own words, saved as each field is left. A topic's
// Make video puts it in the New video screen. Find topics has Claude look at what people are watching (/job type
// channel, the studio plugin's channel skill). Read from /studio/channel.
(function () {
  var ch = { d: null, at: 0, timer: null, starting: false, msg: '', all: false };
  var get = function (u) { return fetch(u, { credentials: 'same-origin' }).then(function (r) { return r.json(); }); };
  var send = function (u, b) { return fetch(u, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) }).then(function (r) { return r.json(); }); };
  var E = function (x) { return String(x == null ? '' : x).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  function on() { return typeof rv !== 'undefined' && rv === 'channel'; }
  // a redraw must not take a field out from under someone typing in it
  function typing() { var a = document.activeElement; return !!(a && a.closest && a.closest('.chn') && /^(INPUT|TEXTAREA)$/.test(a.tagName)); }
  function redraw(force) { if (on() && typeof render === 'function' && (force || !typing())) { try { ui.forceR = true; } catch (e) {} render(); } }
  function take(d, force) {
    var was = JSON.stringify(ch.d); ch.d = d; ch.at = Date.now();
    if (was !== JSON.stringify(d)) redraw(force);
    clearTimeout(ch.timer);
    if (d && d.running && on()) ch.timer = setTimeout(load, 3000);
  }
  function load() { get('/studio/channel').then(function (d) { take(d); }).catch(function () { take({ ok: false }); }); }
  window.studioChannelLoad = load;
  function change(body, force) { return send('/studio/channel', body).then(function (d) { ch.msg = d.msg || ''; take(d, force); return d; }).catch(function () { toast('That was not saved.'); }); }
  window.studioChannelSet = function (el) {
    var f = el.getAttribute('data-f'), v = el.value.replace(/\s+/g, ' ').trim();
    if (!ch.d || (ch.d.profile[f] || '') === v) return;
    var s = {}; s[f] = v; ch.d.profile[f] = v;
    change({ set: s });
  };
  window.studioChannelAdd = function () {
    var t = document.getElementById('chn-new'), title = t ? t.value.trim() : '';
    if (!title) { if (t) t.focus(); return; }
    change({ add: { title: title } }, true).then(function (d) { if (d && !d.msg) { var n = document.getElementById('chn-new'); if (n) { n.value = ''; n.focus(); } } });
  };
  window.studioChannelDrop = function (id) { change({ drop: id }, true); };
  window.studioChannelNote = function () {
    var t = document.getElementById('chn-note'), text = t ? t.value.trim() : '';
    if (!text) { if (t) t.focus(); return; }
    change({ note: text }, true).then(function (d) { if (d && !d.msg) { var n = document.getElementById('chn-note'); if (n) n.value = ''; } });
  };
  window.studioChannelUnnote = function (i) { change({ unnote: i }, true); };
  window.studioChannelAll = function () { ch.all = !ch.all; redraw(true); };
  window.studioChannelFind = function () {
    if (ch.starting || (ch.d && ch.d.running)) return;
    ch.starting = true; redraw(true);
    send('/job', { type: 'channel' }).then(function (r) {
      ch.starting = false;
      if (r && r.ok === false && r.msg) { toast(r.msg); redraw(true); return; }
      ch.d = Object.assign({}, ch.d || {}, { running: true, step: 'Starting', failed: null }); redraw(true);
      ch.timer = setTimeout(load, 2500);
    }).catch(function () { ch.starting = false; toast('That did not start.'); redraw(true); });
  };
  // Make video: the topic goes into the New video screen (a long video, or an animated one for a channel of shorts),
  // where the length, voice and look are still the user's to set. Its title stays the first words, so the channel
  // knows which video came from which topic.
  window.studioChannelMake = function (id) {
    var t = ((ch.d || {}).topics || []).filter(function (x) { return x.id === id; })[0]; if (!t) return;
    var text = t.title + (t.angle ? '. ' + t.angle.charAt(0).toUpperCase() + t.angle.slice(1) : '');
    var short = /\b(short|shorts|reel|reels|seconds|60 ?s)\b/i.test((ch.d.profile || {}).length || '');
    rgo('new');
    if (short) { setKind('prompt'); nv.prompt.text = text; } else { setKind('long'); nv.long.text = text; }
    render();
  };
  var ago = function (t) { var d = Math.max(0, Date.now() / 1000 - (t || 0)), n = Math.floor(d / 86400); return n < 1 ? 'today' : n < 2 ? 'yesterday' : n < 30 ? n + ' days ago' : new Date(t * 1000).toLocaleDateString(undefined, { month: 'short', year: 'numeric' }); };
  function sec(title, aside, body) { return '<section class="pb-sec"><div class="pb-h"><h2>' + title + '</h2>' + (aside || '') + '</div>' + body + '</section>'; }
  var FIELDS = [['name', 'Name', 'What the channel is called', 0], ['length', 'Usual length', '8 minutes, wide. Or 45 second shorts', 0], ['about', 'About', 'What it is about, in one line', 1],
    ['viewer', 'Who it is for', 'One person you could describe to a friend', 1], ['promise', 'What every video gives', 'What a viewer has at the end that they did not have at the start', 1],
    ['voice', 'How it talks', 'Plain and dry, warm, fast, like a teacher…', 0], ['avoid', 'Never', 'Topics, words or claims to stay away from', 0]];
  window.studioChannelView = function () {
    if (!ch.d && Date.now() - ch.at > 4000) { ch.at = Date.now(); load(); }
    var d = ch.d, head = '<div class="pb-top"><div class="ph"><h1>Channel</h1><p>Who your videos are for, what to make next and what you have made.</p></div></div>';
    if (!d) return '<div class="pgc pb chn">' + head + '<p class="pb-none">Loading…</p></div>';
    if (d.ok === false) return '<div class="pgc pb chn">' + head + '<p class="pb-none">The channel tools are not installed with this copy of Framewise.</p></div>';
    var busy = d.running || ch.starting, p = d.profile, drafted = d.drafted || [];
    var prof = '<div class="chn-form">' + FIELDS.map(function (f) {
      var id = 'chn-' + f[0], dr = drafted.indexOf(f[0]) >= 0;
      return '<label class="chn-f" for="' + id + '"><span>' + f[1] + (dr ? '<em>Drafted by Claude from your videos</em>' : '') + '</span>' +
        (f[3] ? '<textarea id="' + id + '" class="input" rows="2" data-f="' + f[0] + '" placeholder="' + E(f[2]) + '" maxlength="300" onblur="studioChannelSet(this)">' + E(p[f[0]]) + '</textarea>'
          : '<input id="' + id + '" class="input" data-f="' + f[0] + '" placeholder="' + E(f[2]) + '" maxlength="300" value="' + E(p[f[0]]) + '" onblur="studioChannelSet(this)" onkeydown="if(event.key===\'Enter\')this.blur()">') + '</label>';
    }).join('') + '</div>';
    var wait = busy ? '<div class="pb-wait" role="status"><i></i><div><b>' + E(d.step || 'Starting') + '</b><span>Claude is looking at what people are watching and at what you have made. A few minutes; you can leave this page.</span></div></div>' : '';
    var topics = d.topics || [], ideas = topics.filter(function (t) { return t.state !== 'made'; });
    var row = function (t) {
      var st = t.state === 'making' ? '<span class="chn-st">Being made</span>' : '';
      var act = t.state === 'idea' ? '<button type="button" class="b2" onclick="studioChannelMake(' + J(t.id) + ')">Make video</button>' +
        '<button type="button" class="chn-x" aria-label="Remove this topic" title="Remove" onclick="studioChannelDrop(' + J(t.id) + ')">' + ic('x', 14, 2) + '</button>' : '';
      return '<li class="chn-t"><div class="chn-tx"><b>' + E(t.title) + '</b>' + st + (t.angle ? '<p>' + E(t.angle.charAt(0).toUpperCase() + t.angle.slice(1)) + '</p>' : '') +
        ((t.seen || []).length ? '<span class="chn-ev">People watched: ' + E(t.seen.join(' · ')) + '</span>' : t.from === 'you' ? '<span class="chn-ev">Your own topic</span>' : '') + '</div><div class="chn-ta">' + act + '</div></li>';
    };
    var find = '<button type="button" class="b1" onclick="studioChannelFind()"' + (busy ? ' disabled' : '') + '>' + (busy ? 'Finding…' : 'Find topics') + '</button>';
    var add = '<div class="chn-add"><input id="chn-new" class="input" placeholder="Add your own topic: a working title" maxlength="70" aria-label="A topic of your own" onkeydown="if(event.key===\'Enter\')studioChannelAdd()">' +
      '<button type="button" class="b2" onclick="studioChannelAdd()">Add</button></div>' + (ch.msg ? '<p class="pb-err chn-msg" role="alert">' + E(ch.msg) + '</p>' : '');
    var back = wait + (d.failed && !busy ? '<p class="pb-err chn-msg" role="alert">' + E(d.failed) + '</p>' : '') +
      (ideas.length ? '<ul class="chn-list">' + ideas.map(row).join('') + '</ul>' : busy ? '' : '<p class="pb-none chn-none">Nothing in the backlog yet. Find topics has Claude look at what people are watching in your subject and suggest eight, each with its angle and a video people watched. It uses a few minutes of your Claude plan.</p>') + add;
    var vids = d.videos || [], show = ch.all ? vids : vids.slice(0, 6);
    var made = vids.length ? '<ul class="chn-list">' + show.map(function (v) {
      return '<li class="chn-t"><div class="chn-tx"><b>' + E(v.title) + '</b>' + (v.done ? '' : '<span class="chn-st">Not finished</span>') + (v.angle ? '<p>' + E(v.angle.charAt(0).toUpperCase() + v.angle.slice(1)) + '</p>' : '') +
        '<span class="chn-ev">' + E(ago(v.at)) + (v.tested ? ' · best title tested at ' + v.tested.share + '%' : '') + '</span></div><div class="chn-ta">' +
        (window.studioPublish && (v.done || v.pack) ? '<button type="button" class="b2" onclick="studioPublish(' + J(v.dir) + ')">Publish page</button>' : '') + '</div></li>';
    }).join('') + '</ul>' + (vids.length > 6 ? '<button type="button" class="chn-more" onclick="studioChannelAll()">' + (ch.all ? 'Show fewer' : 'Show all ' + vids.length) + '</button>' : '')
      : '<p class="pb-none chn-none">No videos yet. Each one you make is remembered here with its angle, so the next one does not repeat it.</p>';
    var notes = d.notes || [];
    var less = (notes.length ? '<ul class="chn-notes">' + notes.map(function (n, i) {
      return '<li><span>' + E(n) + '</span><button type="button" class="chn-x" aria-label="Remove this lesson" title="Remove" onclick="studioChannelUnnote(' + i + ')">' + ic('x', 14, 2) + '</button></li>';
    }).join('') + '</ul>' : '<p class="pb-none chn-none">What worked and what did not, one sentence each. Claude reads these before it decides a new video.</p>') +
      '<div class="chn-add"><input id="chn-note" class="input" placeholder="Titles with a number did better than questions" maxlength="240" aria-label="A lesson learned" onkeydown="if(event.key===\'Enter\')studioChannelNote()">' +
      '<button type="button" class="b2" onclick="studioChannelNote()">Add</button></div>';
    return '<div class="pgc pb chn">' + head +
      sec('Profile', '<span class="pb-aside">Saved as you type. Every new video is decided against it.</span>', prof) +
      sec('Topics to make', find, back) +
      sec('What you have made', vids.length ? '<span class="pb-aside">' + vids.length + ' video' + (vids.length > 1 ? 's' : '') + '</span>' : '', made) +
      sec('Lessons learned', '', less) + '</div>';
  };
})();

// ---- Trends: the videos in a subject doing far better than their own channel usually does, from YouTube's Data API
// with the user's free key (the studio plugin's trends skill). One search at a time, in the background; a found video
// can be kept as a topic on the Channel page. Read from /studio/trends.
(function () {
  var tr = { d: null, at: 0, timer: null, q: null, days: 30, kind: 'any', region: 'US', msg: '' };
  var get = function (u) { return fetch(u, { credentials: 'same-origin' }).then(function (r) { return r.json(); }); };
  var send = function (u, b) { return fetch(u, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) }).then(function (r) { return r.json(); }); };
  var E = function (x) { return String(x == null ? '' : x).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  function on() { return typeof rv !== 'undefined' && rv === 'trends'; }
  function typing() { var a = document.activeElement; return !!(a && a.id === 'trd-q'); }
  function redraw(force) { if (on() && typeof render === 'function' && (force || !typing())) { try { ui.forceR = true; } catch (e) {} render(); } }
  function take(d, force) {
    var was = JSON.stringify(tr.d); tr.d = d; tr.at = Date.now();
    if (d && d.result && !d.result.popular && tr.q == null) { tr.q = d.result.q; tr.days = d.result.days; tr.kind = d.result.kind; }
    if (d && d.result) tr.region = d.result.region;
    if (was !== JSON.stringify(d)) redraw(force);
    clearTimeout(tr.timer);
    if (d && d.running && on()) tr.timer = setTimeout(load, 1200);
  }
  function load() { get('/studio/trends').then(function (d) { take(d); }).catch(function () { take({ ok: false }); }); }
  window.studioTrendsLoad = load;
  function keepQ() { var el = document.getElementById('trd-q'); if (el) tr.q = el.value; }
  window.studioTrendsOpt = function (k, v) { keepQ(); tr[k] = v; redraw(true); };
  window.studioTrendsFind = function (popular) {
    keepQ();
    if (tr.d && tr.d.running) return;
    var q = (tr.q == null ? (tr.d || {}).about || '' : tr.q).trim();
    if (!popular && q.length < 2) { tr.msg = 'Say what subject to look in first.'; redraw(true); var el = document.getElementById('trd-q'); if (el) el.focus(); return; }
    tr.msg = '';
    send('/studio/trends', { find: popular ? { popular: true, region: tr.region } : { q: q, days: tr.days, kind: tr.kind, region: tr.region } })
      .then(function (d) { tr.msg = d.msg || ''; take(d, true); }).catch(function () { toast('That did not start.'); });
  };
  window.studioTrendsKeep = function (id) {
    send('/studio/trends', { topic: id }).then(function (d) { if (d.msg) toast(d.msg); else toast('Added to your topics on the Channel page.'); take(d, true); }).catch(function () { toast('That was not added.'); });
  };
  window.studioTrendsKey = function () { rgo('settings'); studioSet('connections'); studioConn('youtube', true); };
  var num = function (v) { return v >= 1e9 ? (v / 1e9).toFixed(1).replace(/\.0$/, '') + 'B' : v >= 1e6 ? (v / 1e6).toFixed(1).replace(/\.0$/, '') + 'M' : v >= 1e3 ? (v / 1e3).toFixed(1).replace(/\.0$/, '') + 'K' : String(v || 0); };
  var len = function (s) { var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ':' + (m < 10 ? '0' : '') : '') + m + ':' + (x < 10 ? '0' : '') + x; };
  var old = function (n) { return n == null ? '' : n <= 1 ? 'today' : n < 60 ? n + ' days ago' : Math.round(n / 30) + ' months ago'; };
  function pills(k, opts) { return '<div class="trd-pills" role="group">' + opts.map(function (o) { return '<button type="button" class="pill' + (tr[k] === o[0] ? ' on' : '') + '" aria-pressed="' + (tr[k] === o[0]) + '" onclick="studioTrendsOpt(\'' + k + '\', ' + J(o[0]) + ')">' + o[1] + '</button>'; }).join('') + '</div>'; }
  window.studioTrendsView = function () {
    if (!tr.d && Date.now() - tr.at > 4000) { tr.at = Date.now(); load(); }
    var d = tr.d, head = '<div class="pb-top"><div class="ph"><h1>Trends</h1><p>Videos doing far better than their own channel usually does. That is the clearest sign an idea worked.</p></div></div>';
    if (!d) return '<div class="pgc pb trd">' + head + '<p class="pb-none">Loading…</p></div>';
    if (d.ok === false) return '<div class="pgc pb trd">' + head + '<p class="pb-none">The trend tools are not installed with this copy of Framewise.</p></div>';
    if (!d.key) return '<div class="pgc pb trd">' + head + '<div class="trd-nokey"><b>Add a free YouTube key first</b><p>Framewise asks YouTube itself what people are watching, through its official service. That needs a key from your own Google account. It is free, takes about two minutes, and stays on this computer.</p>' +
      '<button type="button" class="b1" onclick="studioTrendsKey()">Add the key in Settings</button></div></div>';
    var busy = d.running, q = tr.q == null ? d.about || '' : tr.q, r = d.result;
    var form = '<div class="trd-form"><div class="trd-q"><input id="trd-q" class="input" value="' + E(q) + '" maxlength="120" placeholder="A subject: history explained, home espresso, how planes work" aria-label="The subject to look in" onkeydown="if(event.key===\'Enter\')studioTrendsFind()">' +
      '<button type="button" class="b1" onclick="studioTrendsFind()"' + (busy ? ' disabled' : '') + '>' + (busy ? 'Looking…' : 'Find') + '</button></div>' +
      '<div class="trd-opts"><label><span>Published in the last</span>' + pills('days', [[7, '7 days'], [30, '30 days'], [90, '90 days'], [365, 'Year']]) + '</label>' +
      '<label><span>Length</span>' + pills('kind', [['any', 'Any'], ['long', 'Long'], ['short', 'Shorts']]) + '</label>' +
      '<label for="trd-r"><span>Country</span><select id="trd-r" class="input" onchange="studioTrendsOpt(\'region\', this.value)">' + Object.keys(d.regions).map(function (c) { return '<option value="' + c + '"' + (c === tr.region ? ' selected' : '') + '>' + E(d.regions[c]) + '</option>'; }).join('') + '</select></label></div>' +
      '<button type="button" class="chn-more trd-pop" onclick="studioTrendsFind(true)"' + (busy ? ' disabled' : '') + '>Or see what is most popular in this country today</button>' +
      (tr.msg ? '<p class="pb-err chn-msg" role="alert">' + E(tr.msg) + '</p>' : '') + '</div>';
    var wait = busy ? '<div class="pb-wait" role="status"><i></i><div><b>' + E(d.step || 'Starting') + '</b><span>Asking YouTube and working out what each channel usually gets. Under a minute.</span></div></div>' : '';
    var err = d.error && !busy ? '<p class="pb-err chn-msg" role="alert">' + E(d.error) + '</p>' : '';
    var list = '';
    if (r && !busy) {
      var what = r.popular ? 'Most popular in ' + E(d.regions[r.region] || r.region) + ', fastest first' : '“' + E(r.q) + '”, last ' + r.days + ' days';
      list = '<div class="pb-h trd-h"><h2>' + what + '</h2><span class="pb-aside">' + r.rows.length + ' video' + (r.rows.length === 1 ? '' : 's') + '</span></div>' +
        (r.rows.length ? '<ul class="chn-list">' + r.rows.map(function (v) {
          var big = v.times != null && v.times >= 3;
          var mark = r.popular ? '<span class="trd-x">' + num(v.per_day) + ' views a day</span>' : v.times != null ? '<span class="trd-x' + (big ? ' big' : '') + '">' + v.times + '× its usual</span>' : '<span class="trd-x none">No usual to compare</span>';
          return '<li class="chn-t trd-row"><a class="trd-im" href="https://youtu.be/' + E(v.id) + '" target="_blank" rel="noopener" aria-label="Open on YouTube"><img src="https://i.ytimg.com/vi/' + E(v.id) + '/mqdefault.jpg" alt="" loading="lazy" width="160" height="90"><em>' + len(v.secs) + '</em></a>' +
            '<div class="chn-tx"><b><a href="https://youtu.be/' + E(v.id) + '" target="_blank" rel="noopener">' + E(v.title) + '</a></b>' +
            '<span class="chn-ev">' + E(v.channel) + (v.subs ? ' · ' + num(v.subs) + ' subscribers' : '') + '</span>' +
            '<span class="chn-ev">' + num(v.views) + ' views · ' + old(v.days) + (v.usual != null && !r.popular ? ' · this channel usually gets ' + num(v.usual) : '') + '</span>' + mark + '</div>' +
            '<div class="chn-ta">' + (v.kept ? '<span class="chn-st">In your topics</span>' : '<button type="button" class="b2" onclick="studioTrendsKeep(' + J(v.id) + ')">Add to topics</button>') + '</div></li>';
        }).join('') + '</ul>' : '<p class="pb-none chn-none">Nothing found. Try a broader subject or a longer window.</p>') +
        '<p class="trd-note">' + (r.popular ? 'YouTube\'s own chart for the country. ' : '“Its usual” is the middle view count of the channel\'s other recent videos of the same kind. ') + 'The same search is free for a day; a new one uses a small part of the day\'s free allowance.</p>';
    } else if (!busy && !err) {
      list = '<p class="pb-none chn-none">Type a subject and press Find. Each video is compared with what its own channel usually gets, so a small channel\'s hit ranks above a big channel\'s ordinary day.</p>';
    }
    return '<div class="pgc pb trd">' + head + form + wait + err + list + '</div>';
  };
})();

// ---- Radar: what is new this month for making videos with Claude: new projects on GitHub, the models trending on
// Hugging Face and the tools launched on Hacker News, from three public lists with no key (the studio plugin's radar
// skill). A refresh runs in the background; an item can be kept for later. Read from /studio/radar.
(function () {
  var rd = { d: null, at: 0, timer: null, tab: 'repo', only: false };
  var get = function (u) { return fetch(u, { credentials: 'same-origin' }).then(function (r) { return r.json(); }); };
  var send = function (u, b) { return fetch(u, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) }).then(function (r) { return r.json(); }); };
  var E = function (x) { return String(x == null ? '' : x).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  function on() { return typeof rv !== 'undefined' && rv === 'radar'; }
  function redraw() { if (on() && typeof render === 'function') { try { ui.forceR = true; } catch (e) {} render(); } }
  function take(d) {
    var was = JSON.stringify(rd.d); rd.d = d; rd.at = Date.now();
    if (was !== JSON.stringify(d)) redraw();
    clearTimeout(rd.timer);
    if (d && d.running && on()) rd.timer = setTimeout(load, 1200);
  }
  function load() { get('/studio/radar').then(take).catch(function () { take({ ok: false }); }); }
  window.studioRadarLoad = load;
  window.studioRadarTab = function (k) { rd.tab = k; redraw(); };
  window.studioRadarOnly = function () { rd.only = !rd.only; redraw(); };
  window.studioRadarRefresh = function () {
    if (rd.d && rd.d.running) return;
    send('/studio/radar', { refresh: true }).then(take).catch(function () { toast('That did not start.'); });
  };
  window.studioRadarKeep = function (id, keep) {
    send('/studio/radar', keep ? { keep: id } : { drop: id }).then(function (d) { if (d.msg) toast(d.msg); take(d); }).catch(function () { toast('That was not saved.'); });
  };
  var num = function (v) { return v >= 1e6 ? (v / 1e6).toFixed(1).replace(/\.0$/, '') + 'M' : v >= 1e3 ? (v / 1e3).toFixed(1).replace(/\.0$/, '') + 'K' : String(v || 0); };
  function ago(at) { var m = Math.round((Date.now() / 1000 - at) / 60); return m < 2 ? 'just now' : m < 90 ? m + ' minutes ago' : m < 2880 ? Math.round(m / 60) + ' hours ago' : Math.round(m / 1440) + ' days ago'; }
  var TABS = [['repo', 'Projects'], ['model', 'Models'], ['talk', 'Launched']];
  var NOTE = { repo: 'Projects created on GitHub in the last 30 days about video skills, motion graphics, thumbnails and YouTube tools, most starred first.',
    model: 'The models trending on Hugging Face now for video, pictures, voice and music. Each needs its own download to try.',
    talk: 'Tools people launched on Hacker News in the last 30 days about video, animation, thumbnails or YouTube, most points first.' };
  window.studioRadarView = function () {
    if (!rd.d && Date.now() - rd.at > 4000) { rd.at = Date.now(); load(); }
    var d = rd.d, busy = d && d.running;
    var head = '<div class="pb-top"><div class="ph"><h1>Radar</h1><p>New projects, models and launches for making videos with AI. Nothing here is installed or run.</p></div>' +
      (d && d.ok ? '<div class="rdr-act">' + (d.at ? '<span class="pb-aside">Checked ' + ago(d.at) + '</span>' : '') + '<button type="button" class="' + (d.at ? 'b2' : 'b1') + '" onclick="studioRadarRefresh()"' + (busy ? ' disabled' : '') + '>' + (busy ? 'Checking…' : d.at ? 'Check again' : 'Check now') + '</button></div>' : '') + '</div>';
    if (!d) return '<div class="pgc pb rdr">' + head + '<p class="pb-none">Loading…</p></div>';
    if (d.ok === false) return '<div class="pgc pb rdr">' + head + '<p class="pb-none">The radar is not installed with this copy of Framewise.</p></div>';
    var wait = busy ? '<div class="pb-wait" role="status"><i></i><div><b>' + E(d.step || 'Starting') + '</b><span>Reading three public lists. Under a minute.</span></div></div>' : '';
    var err = d.error && !busy ? '<p class="pb-err chn-msg" role="alert">' + E(d.error) + '</p>' : '';
    var miss = !busy && d.missed && d.missed.length ? '<p class="trd-note rdr-miss">Not refreshed this time: ' + E(d.missed.join('; ')) + '. Its last list is shown.</p>' : '';
    if (!d.at && !d.rows.length) return '<div class="pgc pb rdr">' + head + wait + err + (busy ? '' : '<p class="pb-none chn-none">Nothing checked yet. Press Check now: it asks GitHub, Hugging Face and Hacker News what is new, with no account and no key.</p>') + '</div>';
    var count = function (k) { return d.rows.filter(function (r) { return r.kind === k && (!rd.only || r.kept); }).length; };
    var tabs = '<div class="rdr-bar"><div class="trd-pills" role="tablist">' + TABS.map(function (t) {
      var fresh = d.rows.filter(function (r) { return r.kind === t[0] && r.new; }).length;
      return '<button type="button" role="tab" class="pill' + (rd.tab === t[0] ? ' on' : '') + '" aria-selected="' + (rd.tab === t[0]) + '" onclick="studioRadarTab(\'' + t[0] + '\')">' + t[1] + ' <span class="rdr-n">' + count(t[0]) + '</span>' + (fresh ? '<i class="rdr-dot" title="' + fresh + ' new"></i>' : '') + '</button>';
    }).join('') + '</div><button type="button" class="pill' + (rd.only ? ' on' : '') + '" aria-pressed="' + rd.only + '" onclick="studioRadarOnly()">Kept ' + d.kept + '</button></div>';
    var rows = d.rows.filter(function (r) { return r.kind === rd.tab && (!rd.only || r.kept); });
    var list = rows.length ? '<ul class="chn-list">' + rows.map(function (r) {
      var bits = [num(r.n) + ' ' + r.unit];
      if (r.kind === 'model') bits.unshift(E(r.topic));
      if (r.born) bits.push((r.kind === 'talk' ? 'posted ' : 'created ') + E(r.born));
      if (r.gone) bits.push('no longer on the list');
      return '<li class="chn-t rdr-row"><div class="chn-tx"><b><a href="' + E(r.url) + '" target="_blank" rel="noopener">' + E(r.name) + '</a>' + (r.new ? '<span class="rdr-new">New</span>' : '') + '</b>' +
        (r.what && r.kind === 'repo' ? '<span class="chn-ev rdr-what">' + E(r.what) + '</span>' : '') +
        '<span class="chn-ev">' + bits.join(' · ') + '</span>' +
        (r.use ? '<span class="trd-x' + (r.use === 'Free to use' ? '' : ' none') + '" title="Licence: ' + E(r.licence) + '">' + E(r.use) + (r.licence && r.licence !== 'none' ? ' · ' + E(r.licence) : '') + '</span>' : '') + '</div>' +
        '<div class="chn-ta"><button type="button" class="b2" aria-pressed="' + !!r.kept + '" onclick="studioRadarKeep(' + J(r.id) + ', ' + !r.kept + ')">' + (r.kept ? 'Kept' : 'Keep') + '</button></div></li>';
    }).join('') + '</ul>' : '<p class="pb-none chn-none">' + (rd.only ? 'Nothing kept here yet.' : 'Nothing on this list this time.') + '</p>';
    return '<div class="pgc pb rdr">' + head + wait + err + tabs + list + '<p class="trd-note">' + NOTE[rd.tab] + ' To use one, keep it and ask Claude to study it: it is read for ideas, never run.</p>' + miss + '</div>';
  };
})();

// ---- YouTube: the user's own channel. Settings, Publishing holds the connection (their own Google client, then
// Google's sign-in in the browser); a video's Publish page holds the upload: what will be sent, who can see it, and
// one button that asks once more before anything leaves this computer. Read from /studio/youtube.
(function () {
  var yt = { s: null, at: 0, dir: null, v: null, vat: 0, timer: null, wait: 0, msg: '', ask: false, again: false, edit: false,
    o: { privacy: 'private', category: '27', kids: false, synthetic: false, thumb: null } };
  var get = function (u) { return fetch(u, { credentials: 'same-origin' }).then(function (r) { return r.json(); }); };
  var send = function (u, b) { return fetch(u, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) }).then(function (r) { return r.json(); }); };
  var E = function (x) { return String(x == null ? '' : x).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  function typing() { var a = document.activeElement; return !!(a && a.closest && a.closest('.yt-card') && a.tagName === 'INPUT'); }
  function redraw(force) { try { if ((rv === 'publish' || rv === 'settings') && (force || !typing())) { ui.forceR = true; render(); } } catch (e) {} }
  function loadS() {
    yt.at = Date.now();
    get('/studio/youtube').then(function (d) {
      var was = JSON.stringify(yt.s); yt.s = d;
      if (d.connected) yt.wait = 0;
      if (was !== JSON.stringify(d)) redraw();
      if (yt.wait > Date.now() && !d.connected) setTimeout(loadS, 2500);      // back from Google's page: the card follows by itself
    }).catch(function () {});
  }
  function q() { var o = yt.o; return '&privacy=' + o.privacy + '&category=' + o.category + (o.thumb ? '&thumb=' + encodeURIComponent(o.thumb) : ''); }
  function loadV() {
    if (!yt.dir) return;
    var dir = yt.dir; yt.vat = Date.now();
    get('/studio/youtube?dir=' + encodeURIComponent(dir) + q()).then(function (d) {
      if (yt.dir !== dir) return;
      var was = JSON.stringify(yt.v); yt.v = d; yt.s = d;
      if (was !== JSON.stringify(d)) redraw();
      clearTimeout(yt.timer);
      if (d.up && d.up.state === 'running') yt.timer = setTimeout(loadV, 1500);
    }).catch(function () {});
  }
  addEventListener('focus', function () { try { if (rv === 'settings') loadS(); if (rv === 'publish') loadV(); } catch (e) {} });

  // ---- Settings, Publishing
  window.studioYouTubeSave = function () {
    var i = document.getElementById('yt-id'), k = document.getElementById('yt-secret');
    send('/studio/youtube', { client: { id: i ? i.value : '', secret: k ? k.value : '' } }).then(function (d) { yt.msg = d.ok === false ? d.msg : ''; yt.s = d; yt.edit = d.ok === false; redraw(true); });
  };
  window.studioYouTubeConnect = function () {
    send('/studio/youtube', { connect: true }).then(function (d) {
      yt.msg = d.ok === false ? d.msg : ''; yt.s = d;
      if (d.started) { yt.wait = Date.now() + 300000; setTimeout(loadS, 2500); }
      redraw(true);
    });
  };
  window.studioYouTubeOff = function (forget) { yt.wait = 0; send('/studio/youtube', { disconnect: true, forget: !!forget }).then(function (d) { yt.msg = ''; yt.s = d; yt.v = null; yt.edit = false; redraw(true); }); };
  window.studioYouTubeEdit = function (on) { yt.edit = on; yt.msg = ''; redraw(true); };
  window.studioYouTubeCard = function () {
    if (!yt.s || Date.now() - yt.at > 20000) loadS();
    var s = yt.s || {};
    if (s.ok === false) return '';
    var waiting = yt.wait > Date.now() && !s.connected;
    var pill = s.connected ? '<span class="fw-pill ok">Connected</span>' : waiting ? '<span class="fw-pill">Waiting for Google…</span>' : '<span class="fw-pill">Not connected</span>';
    var err = yt.msg ? '<p class="pb-err yt-msg" role="alert">' + E(yt.msg) + '</p>' : '';
    var body;
    if (s.connected) {
      body = '<div class="srow"><div><div>' + E(s.channel || 'Your channel') + '</div><div class="t2" style="white-space:normal">Uploads go to this channel, only when you press Upload on a video\'s Publish page.</div></div>' +
        '<button class="b2 s" onclick="studioYouTubeOff(false)">Disconnect</button></div>';
    } else if (s.client && !yt.edit) {
      body = '<div class="srow"><div><div>Sign in with Google</div><div class="t2" style="white-space:normal">Your browser opens on Google\'s own page. Pick the account that owns the channel and allow uploads. ' +
        (waiting ? 'This card updates when you are back.' : 'Framewise never sees your password.') + '</div></div>' +
        '<button class="b1 s" onclick="studioYouTubeConnect()">' + (waiting ? 'Open again' : 'Connect YouTube') + '</button></div>' +
        '<div class="yt-foot"><button type="button" class="ul q" onclick="studioYouTubeEdit(true)">Use a different client</button></div>';
    } else {
      body = '<ol class="yt-steps"><li>In <a href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noopener">Google Cloud</a>, make a project and turn on YouTube Data API v3.</li>' +
        '<li>Set up the consent screen as External, and add your own Google account under Test users.</li>' +
        '<li>Under <a href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noopener">Credentials</a>, create an OAuth client ID of type Desktop app.</li>' +
        '<li>Paste its client ID and client secret here.</li></ol>' +
        '<div class="yt-form"><label for="yt-id"><span>Client ID</span><input id="yt-id" class="input" autocomplete="off" spellcheck="false" placeholder="…apps.googleusercontent.com"></label>' +
        '<label for="yt-secret"><span>Client secret</span><input id="yt-secret" class="input" type="password" autocomplete="off" spellcheck="false" placeholder="GOCSPX-…" onkeydown="if(event.key===\'Enter\')studioYouTubeSave()"></label></div>' +
        '<div class="yt-foot"><button class="b1 s" onclick="studioYouTubeSave()">Save</button>' + (s.client ? '<button class="b2 s" onclick="studioYouTubeEdit(false)">Cancel</button>' : '') +
        '<span class="t2">Kept on this computer only.</span></div>' +
        '<p class="yt-note">While your Google project is in testing, Google asks you to sign in again every 7 days, and YouTube keeps every upload private until the project has passed Google\'s review. You can make a video public in YouTube Studio.</p>';
    }
    return '<div class="scd yt-card"><div class="srow"><div><div>YouTube</div><div class="t2" style="white-space:normal">Upload a finished video to your own channel with its title, description, tags and thumbnail. It uses your own Google project, so nothing passes through anyone else.</div></div>' + pill + '</div>' + body + err + '</div>';
  };

  // ---- a video's Publish page
  window.studioYouTubeOpt = function (k, v) { yt.o[k] = v; yt.ask = false; if (k === 'privacy' || k === 'category' || k === 'thumb') loadV(); redraw(true); };
  window.studioYouTubeAsk = function (on) { yt.ask = on; redraw(true); };
  window.studioYouTubeAgain = function () { yt.again = true; yt.ask = false; send('/studio/youtube', { clear: yt.dir }).then(loadV); redraw(true); };
  window.studioYouTubeGo = function () {
    var o = yt.o; yt.ask = false; yt.again = false;
    send('/studio/youtube', { upload: { dir: yt.dir, privacy: o.privacy, category: o.category, kids: o.kids, synthetic: o.synthetic, thumb: o.thumb } }).then(function (d) {
      if (d.ok === false) { toast(d.msg || 'The upload did not start.'); loadS(); redraw(true); return; }
      yt.v = d; redraw(true); yt.timer = setTimeout(loadV, 1200);
    }).catch(function () { toast('The upload did not start.'); });
  };
  var mb = function (b) { return b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : Math.max(1, Math.round(b / 1e6)) + ' MB'; };
  var when = function (t) { var n = Math.floor((Date.now() / 1000 - t) / 86400); return n < 1 ? 'today' : n < 2 ? 'yesterday' : n + ' days ago'; };
  var WHO = { 'private': ['Private', 'Only you can see it'], unlisted: ['Unlisted', 'Anyone with the link'], 'public': ['Public', 'Everyone, at once'] };
  window.studioYouTubeSection = function (dir, img) {
    if (dir !== yt.dir) { clearTimeout(yt.timer); yt.dir = dir; yt.v = null; yt.ask = false; yt.again = false; yt.o.thumb = null; loadV(); }
    else if (!yt.v && Date.now() - yt.vat > 4000) loadV();
    var v = yt.v, wrap = function (aside, body) { return '<section class="pb-sec yt" id="pb-yt"><div class="pb-h"><h2>YouTube</h2>' + (aside || '') + '</div>' + body + '</section>'; };
    if (!v) return wrap('', '<p class="pb-none yt-none">Loading…</p>');
    if (v.ok === false) return '';
    if (!v.connected) {
      return wrap('', '<div class="yt-row"><p class="pb-none yt-none">' + (v.client ? 'Sign in with Google to upload this video to your channel.' : 'Connect your YouTube channel once, and every video can be uploaded from here with its title, description, tags and thumbnail.') +
        '</p><button type="button" class="b2" onclick="rgo(\'settings\');studioSet(\'publishing\')">Connect in Settings</button></div>');
    }
    var p = v.plan || { stop: [], note: [], thumbs: [], tags: [] }, up = v.up, rec = v.record, o = yt.o;
    var aside = '<span class="pb-aside">To ' + E(v.channel || 'your channel') + '</span>';
    if (up && up.state === 'running') {
      var pc = up.total ? Math.min(100, Math.round(100 * up.sent / up.total)) : 0;
      return wrap(aside, '<div class="yt-prog" role="status"><div class="yt-prog-h"><b>' + E(up.step || 'Uploading') + '</b><span>' + (up.total ? pc + '% of ' + mb(up.total) : '') + '</span></div>' +
        '<div class="yt-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + pc + '"><i style="width:' + pc + '%"></i></div><p>Keep Framewise open until it finishes. You can use other pages.</p></div>');
    }
    var failed = up && up.state === 'failed' ? '<p class="pb-err yt-msg" role="alert">' + E(up.error || 'The upload stopped.') + '</p>' : '';
    if (rec && !yt.again) {
      return wrap(aside, '<div class="yt-done"><div><b>' + E(rec.title) + '</b><span>Uploaded ' + when(rec.at) + ' as ' + E((WHO[rec.privacy] || [rec.privacy])[0].toLowerCase()) + (rec.thumb ? ', with its thumbnail' : '') + '</span>' +
        (rec.thumb_note ? '<span>' + E(rec.thumb_note) + '</span>' : '') + '</div><div class="yt-acts"><a class="b2" href="' + E(rec.studio) + '" target="_blank" rel="noopener">Open in YouTube Studio</a>' +
        '<a class="b2" href="' + E(rec.url) + '" target="_blank" rel="noopener">Watch</a></div></div>' + failed +
        '<button type="button" class="chn-more" onclick="studioYouTubeAgain()">Upload again as a new video</button>');
    }
    var pick = o.thumb || p.thumb;
    var who = '<div class="yt-f"><span>Who can see it</span><div class="yt-pills" role="radiogroup" aria-label="Who can see it">' + ['private', 'unlisted', 'public'].map(function (k) {
      return '<button type="button" role="radio" aria-checked="' + (o.privacy === k) + '" class="pill ' + (o.privacy === k ? 'on' : '') + '" onclick="studioYouTubeOpt(\'privacy\',\'' + k + '\')">' + WHO[k][0] + '</button>';
    }).join('') + '</div><em>' + WHO[o.privacy][1] + '</em></div>';
    var cat = '<div class="yt-f"><label for="yt-cat">Category</label><select id="yt-cat" onchange="studioYouTubeOpt(\'category\',this.value)">' + (v.categories || []).map(function (c) {
      return '<option value="' + c[0] + '"' + (o.category === c[0] ? ' selected' : '') + '>' + E(c[1]) + '</option>';
    }).join('') + '</select></div>';
    var th = p.thumbs && p.thumbs.length ? '<div class="yt-f yt-wide"><span>Thumbnail</span><div class="yt-thumbs" role="radiogroup" aria-label="Thumbnail">' + p.thumbs.map(function (n, i) {
      return '<button type="button" role="radio" aria-checked="' + (pick === n) + '" aria-label="Thumbnail ' + (i + 1) + '" class="' + (pick === n ? 'on' : '') + '" onclick="studioYouTubeOpt(\'thumb\',' + J(n) + ')"><img src="' + img(n) + '" alt=""></button>';
    }).join('') + '</div></div>' : '';
    var checks = '<label class="yt-check"><input type="checkbox" class="st-check"' + (o.kids ? ' checked' : '') + ' onchange="studioYouTubeOpt(\'kids\',this.checked)"><span>Made for kids<em>YouTube asks this of every upload. Leave it off unless children are the audience.</em></span></label>' +
      '<label class="yt-check"><input type="checkbox" class="st-check"' + (o.synthetic ? ' checked' : '') + ' onchange="studioYouTubeOpt(\'synthetic\',this.checked)"><span>Shows altered or AI-made scenes that look real<em>YouTube asks you to say so. Animation and graphics that are plainly not real do not count.</em></span></label>';
    var sends = '<dl class="pb-idea yt-sends"><dt>Video</dt><dd>' + E(p.name || 'None') + (p.bytes ? ' · ' + mb(p.bytes) : '') + '</dd><dt>Title</dt><dd>' + E(p.title || 'None yet') + '</dd>' +
      '<dt>Also</dt><dd>The description, ' + (p.tags || []).length + ' tag' + ((p.tags || []).length === 1 ? '' : 's') + (pick ? ' and the thumbnail' : '') + '</dd></dl>';
    var stop = (p.stop || []).map(function (x) { return '<p class="pb-err yt-msg" role="alert">' + E(x) + '</p>'; }).join('');
    var note = (p.note || []).concat(p.left ? [p.left + ' thing' + (p.left > 1 ? 's' : '') + ' the checks still flag, listed at the top of this page.'] : []).map(function (x) { return '<p class="yt-note">' + E(x) + '</p>'; }).join('');
    var go = yt.ask ? '<div class="yt-ask" role="group" aria-label="Confirm the upload"><span>Upload “' + E(p.title) + '” to ' + E(v.channel || 'your channel') + ' as ' + WHO[o.privacy][0].toLowerCase() + '?</span>' +
      '<div class="yt-acts"><button type="button" class="b2" onclick="studioYouTubeAsk(false)">Cancel</button><button type="button" class="b1" onclick="studioYouTubeGo()">Upload now</button></div></div>'
      : '<div class="yt-go"><button type="button" class="b1" onclick="studioYouTubeAsk(true)"' + ((p.stop || []).length ? ' disabled' : '') + '>Upload to YouTube</button></div>';
    return wrap(aside, '<div class="yt-grid">' + who + cat + th + '</div>' + checks + sends + stop + note + failed + go);
  };
})();

