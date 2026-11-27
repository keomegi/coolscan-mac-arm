// Settings > Appearance: Light, Dark and Use system, on every page, whatever the system says.
// usage: node page_appearance.js <port> <shots folder>
const { chromium } = require('playwright');
(async () => {
  const [port, shots] = process.argv.slice(2), url = 'http://127.0.0.1:' + port;
  const b = await chromium.launch(), bad = [], errs = [], out = {};
  const check = (what, ok, got) => { if (!ok) bad.push(what + (got === undefined ? '' : ' [' + JSON.stringify(got) + ']')); };
  const bg = pg => pg.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const isDark = c => { const m = c.match(/\d+/g).map(Number); return m[0] + m[1] + m[2] < 300; };
  const post = (pg, body) => pg.evaluate(bd => fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(bd) }).then(r => r.json()), body);
  for (const system of ['light', 'dark']) {
    const ctx = await b.newContext({ viewport: { width: 1300, height: 850 }, colorScheme: system }), p = await ctx.newPage();
    p.on('pageerror', e => errs.push(String(e)));
    await p.goto(url); await p.waitForTimeout(1500);
    await post(p, { appearance: 'system' }); await p.reload(); await p.waitForTimeout(1200);
    check('Use system follows a ' + system + ' Mac', isDark(await bg(p)) === (system === 'dark'), await bg(p));
    // picked in the Settings window: the page changes at once, with no reload
    await p.click('#b-settings'); await p.waitForTimeout(300); await p.evaluate(() => openSettings('Appearance'));
    for (const mode of ['dark', 'light']) {
      await p.selectOption('#s-appearance', mode); await p.waitForTimeout(500);
      check(mode + ' at once on a ' + system + ' Mac', isDark(await bg(p)) === (mode === 'dark'), await bg(p));
      check(mode + ' is saved', (await p.evaluate(() => fetch('/api/state').then(r => r.json()).then(s => s.settings.appearance))) === mode);
      for (const page of ['/library', '/develop', '/']) {
        const q = await ctx.newPage(); q.on('pageerror', e => errs.push(String(e)));
        await q.goto(url + page); await q.waitForTimeout(700);
        check(mode + ' on ' + page + ' on a ' + system + ' Mac', isDark(await bg(q)) === (mode === 'dark'), await bg(q));
        if (page === '/library' && system === 'light' && mode === 'dark') await q.screenshot({ path: shots + '/appearance-dark-library.png' });
        await q.close();
      }
    }
    await p.selectOption('#s-appearance', 'system'); await p.waitForTimeout(500);
    check('back to Use system on a ' + system + ' Mac', isDark(await bg(p)) === (system === 'dark'), await bg(p));
    out[system] = await p.evaluate(() => document.documentElement.dataset.appearance);
    await ctx.close();
  }
  // a value that is not one of the three is not taken
  const ctx = await b.newContext(), p = await ctx.newPage(); await p.goto(url); await p.waitForTimeout(800);
  await post(p, { appearance: 'purple' });
  check('an unknown value is not saved', (await p.evaluate(() => fetch('/api/state').then(r => r.json()).then(s => s.settings.appearance))) === 'system');
  // App icon: two choices, both pictures come from the app, the choice is saved, an unknown one is not
  await p.click('#b-settings'); await p.waitForTimeout(300); await p.evaluate(() => openSettings('Appearance'));
  const icon = () => p.evaluate(() => fetch('/api/state').then(r => r.json()).then(s => s.settings.app_icon));
  check('the app icon starts as the film strip', (await icon()) === 'strip', await icon());
  for (const name of ['strip', 'classic']) {
    const got = await p.evaluate(n => fetch('/appicon/' + n + '.png').then(async r => [r.status, r.headers.get('content-type'), (await r.arrayBuffer()).byteLength]), name);
    check('picture of the ' + name + ' icon', got[0] === 200 && got[1] === 'image/png' && got[2] > 5000, got);
  }
  check('both pictures are drawn', await p.evaluate(() => [...document.querySelectorAll('#iconpick img')].every(i => i.complete && i.naturalWidth === 256)));
  check('no picture for an unknown icon', (await p.evaluate(() => fetch('/appicon/purple.png').then(r => r.status))) === 404);
  await p.selectOption('#s-app_icon', 'classic'); await p.waitForTimeout(500);
  check('the chosen icon is saved', (await icon()) === 'classic', await icon());
  check('the chosen picture is marked', (await p.evaluate(() => document.querySelector('#iconpick figure.on').dataset.icon)) === 'classic');
  check('in a browser it says the choice is for the Mac app', /browser/.test(await p.evaluate(() => document.getElementById('iconmsg').textContent)));
  await p.screenshot({ path: shots + '/app-icon-setting.png' });
  await post(p, { app_icon: 'purple' });
  check('an unknown icon is not saved', (await icon()) === 'classic', await icon());
  await p.reload(); await p.waitForTimeout(1200);
  check('the choice is still there after a reload', (await p.evaluate(() => document.getElementById('s-app_icon').value)) === 'classic');
  // inside the Mac app the page tells the app (here a stand-in for it)
  const q = await ctx.newPage();
  await q.addInitScript(() => { window.__told = []; window.webkit = { messageHandlers: { appearance: { postMessage() {} }, appicon: { postMessage(m) { window.__told.push(m); } } } }; });
  await q.goto(url); await q.waitForTimeout(1200);
  check('the Mac app is told the icon when a page opens', (await q.evaluate(() => window.__told.join())) === 'classic', await q.evaluate(() => window.__told));
  await q.click('#b-settings'); await q.waitForTimeout(300); await q.evaluate(() => openSettings('Appearance'));
  await q.selectOption('#s-app_icon', 'strip'); await q.waitForTimeout(400);
  check('the Mac app is told at once when it is changed', (await q.evaluate(() => window.__told.join())) === 'classic,strip', await q.evaluate(() => window.__told));
  check('no note inside the Mac app', (await q.evaluate(() => document.getElementById('iconmsg').textContent)) === '');
  out.bad = bad; out.errs = errs; console.log(JSON.stringify(out, null, 1));
  await b.close();
  process.exit(bad.length || errs.length ? 1 : 0);
})();
