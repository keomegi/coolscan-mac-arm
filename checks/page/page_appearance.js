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
  out.bad = bad; out.errs = errs; console.log(JSON.stringify(out, null, 1));
  await b.close();
  process.exit(bad.length || errs.length ? 1 : 0);
})();
