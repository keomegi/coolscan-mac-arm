// Settings, Updates: a newer version from the app's page on GitHub, put in on a click, and a way back.
// This file comes before app.js: it adds its tab to the Settings window, which app.js then builds.
// It asks the app itself (/api/update), so it does not depend on what the main page draws.
(() => {
  const dlg = document.getElementById('setdlg');
  if (!dlg) return;
  const tab = document.createElement('section');
  tab.className = 'settab'; tab.dataset.tab = 'Updates';
  tab.innerHTML = `
<div class="sub">Updates</div>
<p class="what">Newer versions of Coolscan, from its page on GitHub. Nothing is downloaded until you press Update.</p>
<p id="upd-now"></p>
<div id="upd-new" hidden><b id="upd-newtitle"></b><div id="upd-notes" style="white-space:pre-wrap;max-height:220px;overflow:auto;margin:6px 0;padding:8px 10px;border:1px solid var(--line,#8884);border-radius:8px;font-size:12px"></div></div>
<div class="btnrow" style="justify-content:flex-start"><button id="b-updcheck">Check for updates</button><button id="b-updinstall" class="primary" hidden></button><button id="b-updback" hidden></button></div>
<p class="hint" id="upd-msg" role="status" aria-live="polite"></p>
<label class="row"><span>Look for updates when the app starts</span><input type="checkbox" id="s-update_check"></label>
<p class="help"><b>Check for updates:</b> asks GitHub for the latest release of Coolscan and shows what is new in it. That is the only thing sent: no pictures, settings or names.</p>
<p class="help"><b>Update:</b> downloads the release, checks it against its checksum, keeps a copy of the files it replaces, and puts the new ones in. Your pictures, rolls, settings and what auto crop and auto rotate have learned are not touched. Afterwards quit Coolscan and open it again.</p>
<p class="help"><b>Go back:</b> puts the version from before the last update back, from the copy that was kept (in the <code>.updates</code> folder next to the app; the last three are kept).</p>
<p class="help"><b>Look for updates when the app starts:</b> one question to GitHub at start. A dot on the ⚙ button says a newer version is out. Off: only the button here looks.</p>
<p class="help"><b>Copies made with git clone:</b> the update is done by git (a fast-forward to the release). If the folder has commits or changes of its own in the way, git refuses, nothing is changed, and you update it yourself with git. There is no Go back button: go back with git.</p>`;
  dlg.appendChild(tab);
  const $ = id => document.getElementById(id);
  const post = async (path, body) => { try { return await (await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})})).json(); } catch (e) { return {ok: false, error: 'The app did not answer.'}; } };
  let st = null, timer = null, asking = false;
  function draw() {
    if (!st) return;
    const busy = !!st.working, l = st.latest;
    let now = 'This is version ' + st.version + '.';
    if (st.restart) now = 'Version ' + st.on_disk + ' is in the folder; version ' + st.version + ' is still running. Quit Coolscan and open it again to use it.';
    else if (st.newer) now += ' Version ' + l.version + ' is out.';
    else if (l && !st.error) now += ' It is the newest.';
    $('upd-now').textContent = now;
    $('upd-new').hidden = !(st.newer && l.notes);
    if (st.newer) { $('upd-newtitle').textContent = 'New in version ' + l.version + (l.name && l.name !== l.version && l.name !== 'v' + l.version ? ': ' + l.name : ''); $('upd-notes').textContent = l.notes; }
    const can = st.newer && !st.restart;
    $('b-updinstall').hidden = !can; $('b-updinstall').textContent = can ? 'Update to ' + l.version + (st.git ? ' with git' : '') : '';
    $('b-updback').hidden = !st.back || st.git; $('b-updback').textContent = st.back ? 'Go back to ' + st.back.version : '';
    for (const b of ['b-updcheck', 'b-updinstall', 'b-updback']) $(b).disabled = busy || asking;
    $('upd-msg').textContent = busy ? 'Working: ' + st.working : asking ? 'Asking GitHub…' : (st.error || st.message || '');
    if (document.activeElement !== $('s-update_check')) $('s-update_check').checked = !!st.auto;
    const gear = $('b-settings');
    if (gear) {
      const tell = st.newer && !st.restart;
      gear.style.boxShadow = tell ? 'inset 0 0 0 2px var(--accfill,#0a84ff)' : '';
      gear.title = tell ? 'Settings (⌘,): version ' + l.version + ' is out, see Updates' : 'Settings (⌘,)';
      gear.dataset.update = tell ? l.version : '';
    }
    clearTimeout(timer);
    timer = setTimeout(load, busy ? 700 : 60000);
  }
  async function load() {
    try { st = await (await fetch('/api/update')).json(); } catch (e) { return; }
    if (st && 'version' in st) draw();
  }
  $('b-updcheck').onclick = async () => { asking = true; draw(); const r = await post('/api/update/check'); asking = false; if ('version' in r) st = r; draw(); };
  const go = path => async () => { const r = await post(path); if (!r.ok) { st.message = ''; st.error = r.error || 'That did not work.'; draw(); return; } await load(); };
  $('b-updinstall').onclick = go('/api/update/install');
  $('b-updback').onclick = go('/api/update/back');
  $('s-update_check').addEventListener('change', async () => { await post('/api/settings', {update_check: $('s-update_check').checked}); load(); });
  load();
  setTimeout(load, 8000);   // the question asked at start has its answer by now
})();
