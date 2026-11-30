'use strict';
// Re-develop: RAW files made into finished pictures again, with other settings, without the scanner.
let S = null, lastV = -1, shownFiles = '', shownLook = '', lookDrawn = false, filled = '', cropping = false, drag = null, asked = 0;
const ticked = new Set();
const $ = id => document.getElementById(id);
const FILM_WORDS = {negative: 'Colour negative', positive: 'Slide / positive', kodachrome: 'Kodachrome', mono: 'B&W negative', chromo: 'B&W chromogenic (C-41)'};
const SPACES = ['ProPhoto RGB', 'Adobe RGB (1998)', 'sRGB IEC61966-2.1', 'Apple RGB', 'ColorMatch RGB', 'Bruce RGB', 'Wide Gamut RGB', 'scanner'];

async function api(path, body) {
  const r = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
  return r.json();
}
function opt(sel, value, text) { const o = document.createElement('option'); o.value = value; o.textContent = text; sel.appendChild(o); }
function dev() { return S.develop; }
function curFrame() { const D = dev(); return (D.current && D.frames[D.current]) || {turns: 0, crop: null}; }
function set(body) { return api('/api/develop/set', body).then(r => { if (r.busy) $('foldermsg').textContent = 'Wait for the files being developed to be done.'; }); }

// ---------------------------------------------------------------- 0. pictures sent from Scanned pictures
// "Re-develop ticked…" in Scanned pictures: open their RAW folder with their RAW files ticked (once)
async function takeHandoff() {
  let h = null;
  try { h = await (await fetch('/api/library/redo?take=1')).json(); } catch (e) { h = null; }
  const r = h && h.ok && h.rolls && h.rolls[0];
  if (r && r.raw_count) openTagged(r);
}
async function openTagged(r) {
  const res = await api('/api/develop/folder', {path: r.path});
  if (!res.ok) { $('foldermsg').textContent = res.busy ? 'Re-develop is busy. Try again when it is done.' : res.error; return; }
  $('path').value = r.path;
  const raws = r.pictures.map(p => p.raw).filter(Boolean);
  ticked.clear(); for (const n of raws) ticked.add(n);
  shownFiles = '';
  const skipped = r.pictures.length - raws.length;
  $('foldermsg').textContent = raws.length + ' picture' + (raws.length > 1 ? 's' : '') + ' from Scanned pictures ticked.' + (skipped ? ' ' + skipped + ' without a RAW file left out.' : '');
  if (raws.length) await set({current: raws[0]});
}
takeHandoff();

// ---------------------------------------------------------------- 1. files
$('b-look').onclick = async () => {
  const path = $('path').value.trim();
  const r = await api('/api/develop/folder', path ? {path} : {roll: $('roll').value});
  ticked.clear();
  $('foldermsg').textContent = r.ok ? '' : (r.busy ? 'Re-develop is busy. Try again when it is done.' : r.error);
};
$('roll').onchange = () => { $('path').value = ''; $('b-look').click(); };
$('tickall').onchange = () => { ticked.clear(); if ($('tickall').checked) for (const f of dev().files) ticked.add(f.name); shownFiles = ''; render(); };
$('files').addEventListener('click', ev => {
  const tr = ev.target.closest('tr'); if (!tr) return;
  const name = tr.dataset.name;
  if (ev.target.matches('input[type=checkbox]')) { ev.target.checked ? ticked.add(name) : ticked.delete(name); shownFiles = ''; render(); return; }
  set({current: name});
});
function drawFiles() {
  const D = dev(), sig = JSON.stringify(D.files) + D.current + [...ticked].join('|');
  $('filetable').hidden = !D.files.length; $('nofiles').hidden = !!D.files.length;
  $('filesum').textContent = !D.files.length ? '' : ticked.size ? ticked.size + ' of ' + D.files.length + ' ticked' : D.files.length + ' file' + (D.files.length > 1 ? 's' : '') + ' · none ticked, so all are developed';
  if (sig === shownFiles) return;
  shownFiles = sig;
  const body = $('files'); body.innerHTML = '';
  for (const f of D.files) {
    const tr = document.createElement('tr'); tr.dataset.name = f.name; if (f.name === D.current) tr.className = 'cur';
    tr.title = f.size[0] + ' × ' + f.size[1] + ' pixels' + (f.dpi ? ', ' + f.dpi + ' dpi' : '');
    const cell = (text, cls) => { const td = document.createElement('td'); if (cls) td.className = cls; td.textContent = text; tr.appendChild(td); return td; };
    const t = cell('', 'x'), box = document.createElement('input'); box.type = 'checkbox'; box.checked = ticked.has(f.name);
    box.setAttribute('aria-label', 'Develop ' + f.name); t.appendChild(box);
    cell(f.name); cell(f.film ? FILM_WORDS[f.film] : 'not written down');
    cell(f.size[0] + '×' + f.size[1] + (f.dpi ? ' · ' + f.dpi + ' dpi' : ''));
    const notes = [];
    if (!f.ir) notes.push('no infrared: no dust removal');
    if (!f.exposures && (f.film === 'negative' || !f.film)) notes.push('no exposures kept: film profiles cannot be used');
    if (f.crop) notes.push('cropped when scanned');
    cell(notes.join(' · ') || '');
    body.appendChild(tr);
  }
  $('tickall').checked = D.files.length > 0 && ticked.size === D.files.length;
}

// ---------------------------------------------------------------- 2. how
function fillForm() {
  const D = dev(), profs = (S.film_profiles || []).map(p => p.name);
  const want = profs.join('\n') + '|' + S.rolls.join('\n') + '|' + (D.roll_film || '');
  if (want !== filled) {
    filled = want;
    const fp = $('h-film_profile'); fp.innerHTML = ''; opt(fp, '', 'Off: each frame on its own');
    if (D.roll_film !== undefined) { opt(fp, '@roll', D.roll_film ? 'This roll\'s: ' + D.roll_film : 'This roll\'s (none set in Scanned pictures)'); fp.lastChild.disabled = !D.roll_film; }
    for (const n of profs) opt(fp, n, 'Film profile: ' + n);
    const cs = $('h-colour_space'); if (!cs.options.length) for (const s of SPACES) opt(cs, s, s === 'scanner' ? 'Scanner RGB (Nikon profile)' : s);
    const roll = $('roll'), keep = roll.value || S.settings.roll; roll.innerHTML = '';
    for (const r of S.rolls) opt(roll, r, r);
    roll.value = S.rolls.includes(keep) ? keep : (S.rolls[S.rolls.length - 1] || '');
  }
  for (const k of ['film', 'film_profile', 'tone', 'colour_space', 'restore', 'grain', 'dust_method']) {
    const e = $('h-' + k); if (document.activeElement !== e) e.value = String(D.how[k]);
  }
  $('h-clean').checked = D.how.clean;
  // film correction: said plainly, since Film correction and Negative tone do nothing on slides
  const films = new Set(D.how.film ? [D.how.film] : (D.files || []).map(f => f.film || 'negative'));
  const slides = [...films].filter(f => f === 'positive' || f === 'kodachrome').length, negs = films.size - slides;
  for (const k of ['film_profile', 'tone']) { $('h-' + k).disabled = !!slides && !negs; $('h-' + k).closest('label').style.opacity = slides && !negs ? .5 : ''; }
  const fpv = $('h-film_profile').value, fpWords = fpv === '@roll' ? 'on, with this roll\'s film correction from Scanned pictures (' + (D.roll_film || 'none set') + ')' : fpv ? 'on, with the film profile chosen above' : 'off (each frame on its own)';
  const slideWords = 'no film correction is applied (it is for negatives). Their colours are the scan\'s own; only Restore faded colours changes them. Film correction and Negative tone are not used.';
  const negWords = 'film correction is ' + fpWords + '. It is put into the file here; Scanned pictures adds none of its own to re-developed pictures.';
  $('filmnote').textContent = !films.size ? '' : slides && negs ? 'Film correction: slides, ' + slideWords + ' Negatives: ' + negWords
    : slides ? 'Film correction: these are slides, so ' + slideWords : 'Film correction: for negatives, ' + negWords;
  const kodachrome = D.how.film === 'kodachrome' || (!D.how.film && (D.files || []).some(f => f.film === 'kodachrome'));
  $('kchint').hidden = !(D.how.clean && kodachrome);
  $('extras').checked = D.extras;
  $('replacerow').hidden = $('replacehint').hidden = D.replace === undefined; $('replace').checked = !!D.replace;
  const words = id => { const e = $(id), o = e.options[e.selectedIndex]; return o ? o.textContent : ''; };
  $('dsum-files').textContent = D.folder ? D.folder.replace(/\/+$/, '').split('/').slice(-2).join(' / ') : 'none chosen';
  $('dsum-how').textContent = [words('h-film'), D.how.clean ? 'dust removed' : 'no dust removal'].join(' · ');
  $('dsum-save').textContent = D.replace ? 'into Scanned pictures, old ones kept' : D.extras ? 'with the in-between steps' : 'a new folder each run';
}
for (const k of ['film', 'film_profile', 'tone', 'colour_space', 'restore', 'grain', 'dust_method'])
  $('h-' + k).onchange = () => set({how: {[k]: ['restore', 'grain'].includes(k) ? +$('h-' + k).value : $('h-' + k).value}});
$('h-clean').onchange = () => set({how: {clean: $('h-clean').checked}});
$('extras').onchange = () => set({extras: $('extras').checked});
$('replace').onchange = () => set({replace: $('replace').checked});

// ---------------------------------------------------------------- 3. look
$('b-left').onclick = () => set({frame: {name: dev().current, turns: (curFrame().turns + 1) % 4}});
$('b-right').onclick = () => set({frame: {name: dev().current, turns: (curFrame().turns + 3) % 4}});
$('b-crop').onclick = () => { cropping = !cropping; document.body.classList.toggle('cropping', cropping); $('b-crop').setAttribute('aria-pressed', String(cropping)); shownLook = ''; render(); };
$('b-cropclear').onclick = () => set({frame: {name: dev().current, crop: null}});
function frac(ev) { const b = $('overimg').getBoundingClientRect(); return [Math.min(1, Math.max(0, (ev.clientX - b.left) / b.width)), Math.min(1, Math.max(0, (ev.clientY - b.top) / b.height))]; }
function placeCrop(r) { const box = $('cropbox'); box.hidden = !r; if (r) Object.assign(box.style, {left: r[0] * 100 + '%', top: r[1] * 100 + '%', width: (r[2] - r[0]) * 100 + '%', height: (r[3] - r[1]) * 100 + '%'}); }
$('over').addEventListener('mousedown', ev => { if (!cropping) return; ev.preventDefault(); drag = frac(ev); });
window.addEventListener('mousemove', ev => { if (!drag) return; const p = frac(ev); placeCrop([Math.min(drag[0], p[0]), Math.min(drag[1], p[1]), Math.max(drag[0], p[0]), Math.max(drag[1], p[1])]); });
window.addEventListener('mouseup', async ev => {
  if (!drag) return;
  const a = drag, b = frac(ev); drag = null;
  const r = [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])];
  if (r[2] - r[0] < 0.05 || r[3] - r[1] < 0.05) { shownLook = ''; render(); return; }
  cropping = false; document.body.classList.remove('cropping'); $('b-crop').setAttribute('aria-pressed', 'false');
  await set({frame: {name: dev().current, crop: r}});
});
$('over').addEventListener('click', ev => { if (!cropping) set({piece: frac(ev)}); });
$('pieces').addEventListener('click', ev => {
  // the four boxes choose what the large picture shows; a click on the one already chosen enlarges its piece
  const fig = ev.target.closest('figure'); if (!fig) return;
  if (fig.dataset.view !== dev().view) { set({view: fig.dataset.view}); return; }
  const img = fig.querySelector('img'); if (!img) return;
  $('zoomimg').src = img.src; $('zoomimg').className = 'pixels'; $('zoomcap').textContent = img.alt + ' · twice its size · click or press Esc to close'; $('zoom').showModal();
});
$('zoom').addEventListener('click', () => $('zoom').close());

function drawLook() {
  // while another file's pictures are being made the ones on show stay where they are, dimmed: nothing jumps
  const D = dev(), ready = D.have.length > 0 && !!D.current, has = ready || (!!D.current && lookDrawn), f = curFrame();
  $('dlook').classList.toggle('making', has && !ready);
  $('nolook').hidden = has; $('over').hidden = !has; $('overhint').hidden = !has; $('pieces').hidden = !has;
  for (const id of ['b-left', 'b-right', 'b-crop']) $(id).disabled = !D.current || (S.dev_job === 're-develop');
  $('b-cropclear').hidden = !f.crop;
  $('lookhint').textContent = D.current ? D.current + (D.stale || S.dev_job === 're-develop preview' ? ' · making the pictures…' : '') : '';
  const notes = $('notes'); const nsig = D.notes.join('|');
  if (notes.dataset.sig !== nsig) { notes.dataset.sig = nsig; notes.innerHTML = ''; for (const n of D.notes) { const p = document.createElement('p'); p.className = 'hint warn'; p.textContent = n; notes.appendChild(p); } }
  if (!D.current) lookDrawn = false;
  if (!ready) return;
  lookDrawn = true;
  const sig = [D.current, D.v, D.view, D.have.join(), f.turns, JSON.stringify(f.crop), cropping, D.piece.join()].join('|');
  if (sig === shownLook) return;
  shownLook = sig;
  if (!ready) return;
  // the two versions with the dust removed come a little after the other two: until then the large picture
  // is the developed one, and their boxes wait
  const view = D.have.includes(D.view) ? D.view : D.have.includes('film') ? 'film' : D.have[0], made = D.made || {};
  $('overhint').textContent = (view === D.view ? 'Shown large: ' + D.view_words[view] : 'Shown large for now: ' + D.view_words[view] + ' (' + D.view_words[D.view] + ' is being made)') + '. Click a spot to see it at full size in all four versions, below. Click one of the four to show it large; click it again to enlarge its piece.';
  const stampOf = v => encodeURIComponent(D.current) + '-' + (made[v] || D.v) + '-' + f.turns + '-' + JSON.stringify(f.crop || 0);
  const big = '/develop/view/' + view + '.png?s=' + stampOf(view); if ($('overimg').getAttribute('src') !== big) $('overimg').src = big;
  $('overimg').alt = D.view_words[view] + ', ' + D.current;
  const m = $('mark'); m.style.left = 100 * D.piece[0] + '%'; m.style.top = 100 * D.piece[1] + '%'; m.hidden = cropping;
  if (!drag) placeCrop(f.crop);
  const box = $('pieces');
  if (box.children.length !== D.views.length || [...box.children].some((x, k) => x.dataset.view !== D.views[k])) {
    box.innerHTML = '';   // the boxes are made once and filled again after that, so they never collapse between pictures
    for (const v of D.views) { const fig = document.createElement('figure'); fig.appendChild(document.createElement('img')); fig.appendChild(document.createElement('figcaption')); fig.dataset.view = v; box.appendChild(fig); }
  }
  for (const v of D.views) {
    const fig = box.querySelector('figure[data-view="' + v + '"]'), there = D.have.includes(v); fig.className = (v === D.view ? 'on' : '') + (there ? '' : ' wait');
    fig.dataset.view = v; fig.tabIndex = 0; fig.setAttribute('role', 'button'); fig.setAttribute('aria-pressed', String(v === D.view)); fig.title = v === D.view ? 'Shown large above. Click to enlarge this piece' : 'Show this version large';
    const img = fig.querySelector('img'); img.alt = D.view_words[v] + ', a piece at full size';
    const src = '/develop/piece/' + v + '.png?s=' + stampOf(v) + '-' + D.piece.join('-'); if (there && img.getAttribute('src') !== src) img.src = src;
    const cap = fig.querySelector('figcaption'); cap.textContent = D.view_words[v] + (there ? ' · full size' + (v === view ? ' · shown large' : '') : ' · being made…');
  }
}

// ---------------------------------------------------------------- 4. save
$('b-run').onclick = async () => {
  const r = await api('/api/develop/run', {names: [...ticked]});
  if (!r.ok) $('foldermsg').textContent = 'Something else is running. Wait for it to finish, then try again.';
};
$('b-stop').onclick = () => api('/api/develop/stop');
function drawResults() {
  const res = dev().results, box = $('results');
  const sig = JSON.stringify(res);
  if (box.dataset.sig === sig) return;
  box.dataset.sig = sig; box.innerHTML = '';
  if (!res) return;
  const p = document.createElement('p'); p.className = 'hint';
  p.textContent = (res.running ? 'Saving into ' : 'Saved into ') + res.folder + ': ' + res.saved.length + ' file(s)'
    + (res.took ? ' in ' + res.took : '') + (res.replaced ? '. ' + res.replaced + ' put in Scanned pictures in place of the finished one' + (res.replaced > 1 ? 's' : '') + ' (the earlier kept in Earlier versions)' : '') + (res.failed.length ? '. Failed: ' + res.failed.join(', ') + ' (see the Activity list)' : '');
  box.appendChild(p);
  if (res.saved.length) { const q = document.createElement('p'); q.className = 'hint'; q.textContent = res.saved.join(', '); box.appendChild(q); }
}

// ---------------------------------------------------------------- drawing
function render() {
  if (!S) return;
  const D = dev(), busy = !!S.dev_job;
  const pr = S.dev_progress, doing = busy ? S.dev_job + (pr ? ': ' + pr.phase + (pr.total ? ' ' + Math.round(100 * pr.done / pr.total) + '%' : '') : '…') : '';
  $('status').textContent = (S.demo ? 'DEMO · ' : '') + (D.folder ? D.folder : 'no folder picked yet') + (S.dev_job === 're-develop' ? ' · ' + doing : '');
  const n = ticked.size;
  $('b-run').textContent = n ? 'Develop ' + n + ' selected' : D.files.length ? 'Develop ' + D.files.length + ' file' + (D.files.length > 1 ? 's' : '') : 'Develop';
  $('b-run').disabled = busy || !D.files.length;
  $('b-look').disabled = S.dev_job === 're-develop';
  $('b-stop').disabled = !(S.dev_job === 're-develop' || S.dev_job === 're-develop preview');
  $('busy').hidden = !busy;
  if (busy) {
    const p = S.dev_progress, prog = $('prog');
    if (p && p.total) { prog.max = p.total; prog.value = p.done; } else prog.removeAttribute('value');
    $('progtxt').textContent = S.dev_job + (p ? ': ' + p.phase + (p.total ? ' ' + Math.round(100 * p.done / p.total) + '%' : '') : '…');
  }
  fillForm(); drawFiles(); drawLook(); drawResults();
  if (S.version !== lastV) { $('log').textContent = S.log.join('\n'); $('log').scrollTop = 1e9; lastV = S.version; }
  // the pictures are made again whenever they no longer match (a scan may be running: re-develop works beside it)
  if (D.stale && !busy && Date.now() - asked > 1500) { asked = Date.now(); api('/api/develop/look'); }
}

async function poll() {
  let next = null;
  try { next = await (await fetch('/api/state')).json(); }
  catch (e) { $('status').textContent = 'The app has stopped. Start it again in Terminal: python coolscan.py'; }
  if (next && !next.develop) { $('status').textContent = 'This app is older than this page. Stop it in Terminal (Ctrl-C) and start it again.'; next = null; }
  try { if (next) { S = next; render(); } }
  finally { setTimeout(poll, 500); }
}
poll();

// the Settings window is the scanning screen's own, shown here in a frame, so there is one of it and not a copy
(function () {
  const b = document.getElementById('b-settings'); if (!b) return;
  let dlg = null;
  function open() {
    if (dlg && dlg.open) return;
    if (!dlg) { dlg = document.createElement('dialog'); dlg.id = 'setframe'; dlg.setAttribute('aria-label', 'Settings'); document.body.appendChild(dlg);
      dlg.addEventListener('close', () => { dlg.textContent = ''; }); }
    const f = document.createElement('iframe'); f.src = '/?settings=1'; f.title = 'Settings'; dlg.textContent = ''; dlg.appendChild(f); dlg.showModal();
  }
  b.onclick = open;
  window.addEventListener('message', ev => { if (ev.origin === location.origin && ev.data === 'coolscan-settings-closed' && dlg && dlg.open) dlg.close(); });
  document.addEventListener('keydown', ev => { if ((ev.metaKey || ev.ctrlKey) && ev.key === ',') { ev.preventDefault(); open(); } });
})();
