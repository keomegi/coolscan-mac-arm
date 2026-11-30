// While a strip is being scanned, a frame that is saved already can be cropped and turned on the main
// screen (kept for its saved picture, as in Scanned pictures; the file stays as it is). The frame being
// scanned at that moment cannot be turned.
const { chromium } = require('playwright');
const [port, shotDir] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })).newPage();
  const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  await p.goto('http://127.0.0.1:' + port + '/');
  await p.waitForFunction(() => document.querySelectorAll('.tile img').length >= 4, null, { timeout: 30000 });
  const post = (path, body) => p.evaluate(([path, body]) => fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) }).then(r => r.json()), [path, body]);
  const state = () => p.evaluate(() => fetch('/api/state').then(r => r.json()));
  const out = {}, problems = [];
  const want = (name, ok, extra) => { if (!ok) problems.push(name + (extra !== undefined ? ' ' + JSON.stringify(extra) : '')); };
  await post('/api/settings', { eject_after: false });
  await p.waitForTimeout(500);
  await p.click('#b-scan');
  // wait until frame 1 is saved and the scan is still going
  for (let k = 0; k < 400; k++) { const q = await state(); if ((q.queue || []).some(x => x.i === 0 && x.state === 'done') && (q.tiles[0].saved || []).length) break; await p.waitForTimeout(300); }
  await p.click('.tile[data-i="0"] .pic'); await p.waitForTimeout(500);
  let s = await state();
  out.during = { job: s.job, saved: (s.tiles[0].saved || []).length, crop: await p.isEnabled('#b-crop'), left: await p.isEnabled('#b-rl'), right: await p.isEnabled('#b-rr') };
  want('scan still running, frame 1 saved', out.during.job === 'scan' && out.during.saved >= 1, out.during);
  want('Crop and the turn buttons can be pressed', out.during.crop && out.during.left && out.during.right, out.during);
  // turn it
  await p.click('#b-rl'); await p.waitForTimeout(700);
  s = await state(); out.turned = { job: s.job, turns: s.tiles[0].turns };
  want('turned while scanning', out.turned.turns === 1, out.turned);
  await p.click('#b-rr'); await p.waitForTimeout(700);
  // crop it: drag the box's left side in, Done
  await p.click('#b-crop'); await p.waitForTimeout(700);
  await p.$eval('#stage', e => e.scrollIntoView({ block: 'center' })); await p.waitForTimeout(200);
  const c = await p.$eval('#cropbox', e => { const r = e.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; });
  await p.mouse.move(c.x + 2, c.y + c.h / 2); await p.mouse.down(); await p.mouse.move(c.x + c.w * 0.25, c.y + c.h / 2, { steps: 6 }); await p.mouse.up();
  await p.waitForTimeout(300);
  out.stillOpen = await p.$eval('#b-crop', e => e.getAttribute('aria-pressed'));
  want('the crop box stays open while the scan goes on', out.stillOpen === 'true', out.stillOpen);
  await p.click('#b-cropdone'); await p.waitForTimeout(900);
  s = await state(); out.cropped = { job: s.job, crop: s.tiles[0].crop };
  want('cropped while scanning', !!out.cropped.crop && out.cropped.crop[0] > 0.1, out.cropped);
  out.log = (await p.textContent('#log')).split('\n').filter(l => /kept for/.test(l)).slice(-2);
  want('the change is kept for the saved picture', out.log.length >= 1, out.log);
  // the frame being scanned right now: Crop is fine (it is saved with the crop it had when its scan began), turning is not
  s = await state(); const now = (s.queue || []).find(q => q.state === 'scanning');
  if (s.job === 'scan' && now) {
    await p.click('.tile[data-i="' + now.i + '"] .pic'); await p.waitForTimeout(400);
    const s2 = await state(), still = (s2.queue || []).find(q => q.state === 'scanning');
    if (s2.job === 'scan' && still && still.i === now.i) { out.scanningFrame = { left: await p.isEnabled('#b-rl') }; want('the frame being scanned cannot be turned', !out.scanningFrame.left, out.scanningFrame); }
  }
  await p.waitForFunction(() => document.getElementById('busy').hidden, null, { timeout: 240000 });
  out.problems = problems; out.errs = errs.concat(problems);
  console.log(JSON.stringify(out, null, 1));
  await b.close();
  process.exit(problems.length ? 1 : 0);
})();
