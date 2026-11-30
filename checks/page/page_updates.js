// Settings > Updates: the tab, Check for updates, the notes, Update, the restart line, Go back, the dot on the ⚙ button.
// The app's answers are stood in for here (the update itself is checked by scripts/update_test.py), so nothing asks GitHub.
// usage: node page_updates.js <port> <shots folder>
const { chromium } = require('playwright');
(async () => {
  const [port, shots] = process.argv.slice(2), url = 'http://127.0.0.1:' + port;
  const b = await chromium.launch(), bad = [], errs = [], out = {};
  const check = (what, ok, got) => { if (!ok) bad.push(what + (got === undefined ? '' : ' [' + JSON.stringify(got) + ']')); };
  const p = await (await b.newContext({ viewport: { width: 1300, height: 850 }, deviceScaleFactor: 2 })).newPage();
  p.on('pageerror', e => errs.push(String(e)));
  await p.goto(url); await p.waitForTimeout(1200);
  await p.click('#b-settings'); await p.evaluate(() => openSettings('Updates')); await p.waitForTimeout(300);
  const text = id => p.textContent('#' + id), shown = id => p.isVisible('#' + id);
  check('the Updates tab is in the Settings window', await p.evaluate(() => [...document.querySelectorAll('#setnav button')].some(x => x.textContent === 'Updates')));
  check('it says the version that is running', /^This is version \d+\.\d+\.\d+\.$/.test(await text('upd-now')), await text('upd-now'));
  check('before anything is known: only Check for updates', await shown('b-updcheck') && !(await shown('b-updinstall')) && !(await shown('b-updback')));
  check('looking at start is on, and the switch saves', await p.isChecked('#s-update_check'));
  await p.uncheck('#s-update_check'); await p.waitForTimeout(400);
  check('switched off: saved', (await p.evaluate(() => fetch('/api/state').then(r => r.json()).then(s => s.settings.update_check))) === false);
  await p.check('#s-update_check'); await p.waitForTimeout(300);

  // from here the app's answers are stood in for
  const latest = { version: '9.1.0', name: 'Coolscan 9.1.0', notes: '- Faster thumbnails\n- <b>not markup</b>', page: '', package: 'x', checksum: 'y' };
  let st = { version: '9.0.0', on_disk: '9.0.0', restart: false, git: false, off: false, latest: null, newer: false, checked: null, error: '', working: '', message: '', back: null, auto: true };
  const asked = [];
  await p.route('**/api/update**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (route.request().method() === 'POST') asked.push(path);
    if (path === '/api/update/check') st = { ...st, latest, newer: true };
    if (path === '/api/update/install') { st = { ...st, working: '', on_disk: '9.1.0', restart: true, newer: false, message: 'Version 9.1.0 is in. Quit Coolscan and open it again to use it.', back: { version: '9.0.0', to: '9.1.0' } }; return route.fulfill({ json: { ok: true } }); }
    if (path === '/api/update/back') { st = { ...st, on_disk: '9.0.0', restart: false, newer: true, message: 'Version 9.0.0 is back. Quit Coolscan and open it again to use it.', back: null }; return route.fulfill({ json: { ok: true } }); }
    route.fulfill({ json: st });
  });
  await p.click('#b-updcheck'); await p.waitForTimeout(400);
  check('a newer version: said, with its notes as plain text', (await text('upd-now')).includes('Version 9.1.0 is out') && (await text('upd-notes')).includes('<b>not markup</b>') && (await text('upd-newtitle')) === 'New in version 9.1.0: Coolscan 9.1.0', [await text('upd-now'), await text('upd-newtitle')]);
  check('the Update button names the version', await shown('b-updinstall') && (await text('b-updinstall')) === 'Update to 9.1.0');
  check('the ⚙ button says a version is out', (await p.getAttribute('#b-settings', 'data-update')) === '9.1.0' && (await p.getAttribute('#b-settings', 'title')).includes('9.1.0'));
  check('nothing was started by looking', asked.join() === '/api/update/check', asked);
  await p.screenshot({ path: shots + '/updates-available.png' });
  await p.click('#b-updinstall'); await p.waitForTimeout(500);
  check('after Update: restart is asked for, the Update button is gone, Go back is offered', (await text('upd-now')).includes('Quit Coolscan and open it again') && !(await shown('b-updinstall')) && (await text('b-updback')) === 'Go back to 9.0.0' && (await text('upd-msg')).includes('9.1.0 is in'), [await text('upd-now'), await text('upd-msg')]);
  await p.screenshot({ path: shots + '/updates-installed.png' });
  await p.click('#b-updback'); await p.waitForTimeout(500);
  check('after Go back: said, and no Go back button', (await text('upd-msg')).includes('9.0.0 is back') && !(await shown('b-updback')), await text('upd-msg'));
  st = { ...st, git: true }; await p.click('#b-updcheck'); await p.waitForTimeout(400);
  check('a copy made with git: the button says with git', (await text('b-updinstall')) === 'Update to 9.1.0 with git', await text('b-updinstall'));
  st = { ...st, working: 'downloading version 9.1.0…' }; await p.click('#b-updcheck'); await p.waitForTimeout(400);
  check('while it works: the step is shown and the buttons are off', (await text('upd-msg')).includes('downloading') && await p.isDisabled('#b-updinstall') && await p.isDisabled('#b-updcheck'), await text('upd-msg'));
  out.bad = bad; out.errs = errs; console.log(JSON.stringify(out, null, 1));
  await b.close();
  process.exit(bad.length || errs.length ? 1 : 0);
})();
