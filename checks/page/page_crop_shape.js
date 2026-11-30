// A crop kept to a shape, on the page: picking a shape in the Shape box makes the crop in that shape at once,
// a box moved by hand is remembered for that shape, and Settings > Crop has the default shape.
// Start the app with COOLSCAN_DEMO_BORDERS=1 so the pretend film has edges to find.
const { chromium } = require('playwright');
const [port, shotDir] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })).newPage();
  const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  await p.goto('http://127.0.0.1:' + port + '/');
  await p.waitForFunction(() => document.querySelectorAll('.tile img').length >= 4, null, { timeout: 30000 });
  const state = () => p.evaluate(() => fetch('/api/state').then(r => r.json()));
  const report = () => p.evaluate(() => fetch('/api/croplearn').then(r => r.json()));
  // the crop box's width / height in screen pixels, and where its middle is across the picture (0..1)
  const box = () => p.evaluate(() => { const c = document.getElementById('cropbox'), g = document.getElementById('big').getBoundingClientRect();
    if (c.hidden) return null; const r = c.getBoundingClientRect(); return { ratio: +(r.width / r.height).toFixed(3), mid: +(((r.left + r.right) / 2 - g.left) / g.width).toFixed(3) }; });
  const out = {}, problems = [];
  const want = (name, ok, extra) => { if (!ok) problems.push(name + (extra ? ' ' + JSON.stringify(extra) : '')); };
  const open = async i => { await p.click('.tile[data-i="' + i + '"] .pic'); await p.waitForTimeout(500); await p.click('#b-crop'); await p.waitForTimeout(700);
    await p.$eval('#stage', e => e.scrollIntoView({ block: 'center' })); await p.waitForTimeout(200); };
  // 1 the Shape box starts at the default (Free) and has the shapes
  await open(1);
  out.start = { shape: await p.$eval('#cropratio', e => e.value), box: await box(), options: await p.$$eval('#cropratio option', o => o.map(x => x.textContent)) };
  want('starts Free', out.start.shape === 'free' && out.start.box && out.start.box.ratio > 1.2, out.start);
  // 2 Square picked: the box is a square at once, in the middle
  await p.selectOption('#cropratio', '1'); await p.waitForTimeout(800);
  out.square = { box: await box(), size: await p.textContent('#cropsize') };
  want('square at once', out.square.box && Math.abs(out.square.box.ratio - 1) < 0.02 && Math.abs(out.square.box.mid - 0.5) < 0.02 && /square/.test(out.square.size), out.square);
  out.handles = await p.$$eval('#cropbox .h', h => h.filter(x => getComputedStyle(x).display !== 'none').map(x => x.dataset.h).sort().join(' '));
  want('with a shape the box has corner handles only', out.handles === 'ne nw se sw', out.handles);
  await p.screenshot({ path: shotDir + '/shape-square.png', clip: await p.$eval('#stage', e => { const q = e.getBoundingClientRect(); return { x: q.left, y: q.top - 50, width: q.width, height: q.height + 90 }; }) });
  // 3 moved left by hand on two frames, kept with Done: remembered for the square
  const moveLeft = async () => {
    const c = await p.$eval('#cropbox', e => { const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width }; });
    await p.mouse.move(c.x, c.y); await p.mouse.down(); await p.mouse.move(c.x - c.w * 0.12, c.y, { steps: 6 }); await p.mouse.up(); await p.waitForTimeout(300);
  };
  await moveLeft(); out.moved = await box(); await p.click('#b-cropdone'); await p.waitForTimeout(800);
  await open(2); out.second = await box(); await moveLeft(); await p.click('#b-cropdone'); await p.waitForTimeout(800);
  want('second frame: square, still in the middle', out.second && Math.abs(out.second.ratio - 1) < 0.02 && Math.abs(out.second.mid - 0.5) < 0.02, out.second);
  out.learned = (await report()).shapes;
  want('two squares remembered', out.learned.length === 1 && out.learned[0].name === 'Square' && out.learned[0].crops === 2, out.learned);
  // 4 the third square starts where the two were put
  await open(3); out.third = await box();
  want('third frame: square, left of the middle', out.third && Math.abs(out.third.ratio - 1) < 0.02 && out.third.mid < 0.47, out.third);
  // 5 another shape knows nothing of it
  await p.selectOption('#cropratio', '1.25'); await p.waitForTimeout(800); out.fiveFour = await box();
  want('5:4 in the middle', out.fiveFour && Math.abs(out.fiveFour.ratio - 1.25) < 0.03 && Math.abs(out.fiveFour.mid - 0.5) < 0.02, out.fiveFour);
  await p.keyboard.press('Escape'); await p.waitForTimeout(300);
  // 6 Settings > Crop: the default shape; the Shape box follows it
  await p.evaluate(s => openSettings(s), 'Crop'); await p.waitForTimeout(400);
  out.setting = { value: await p.$eval('#s-crop_shape', e => e.value), known: await p.textContent('#cropshapemsg') };
  want('setting there, Free', out.setting.value === 'free' && /Square/.test(out.setting.known), out.setting);
  await p.selectOption('#s-crop_shape', '1.7778'); await p.waitForTimeout(900);
  await p.screenshot({ path: shotDir + '/shape-setting.png' });
  await p.click('#b-setdone'); await p.waitForTimeout(300);
  out.afterSetting = { saved: (await state()).settings.crop_shape, shape: await p.$eval('#cropratio', e => e.value) };
  want('default 16:9 kept, Shape box follows', out.afterSetting.saved === '1.7778' && out.afterSetting.shape === '1.7778', out.afterSetting);
  await open(4); out.wide = await box();
  want('a new crop starts 16:9', out.wide && Math.abs(out.wide.ratio - 16 / 9) < 0.04, out.wide);
  await p.keyboard.press('Escape'); await p.waitForTimeout(200);
  await p.evaluate(() => fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ crop_shape: 'free' }) }));
  // 7 Slide / positive: "Show negatives as positives" is off and cannot be changed; a negative gets it back
  const post = body => p.evaluate(b => fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then(r => r.json()), body);
  await post({ film: 'positive' }); await p.waitForTimeout(900);
  out.slide = { name: await p.$eval('#s-film option[value="positive"]', e => e.textContent), disabled: await p.isDisabled('#s-invert_preview'), ticked: await p.isChecked('#s-invert_preview') };
  want('slide: named Slide / positive, the switch off and disabled', out.slide.name === 'Slide / positive' && out.slide.disabled && !out.slide.ticked, out.slide);
  await post({ film: 'mono' }); await p.waitForTimeout(900);
  out.bw = { disabled: await p.isDisabled('#s-invert_preview'), ticked: await p.isChecked('#s-invert_preview') };
  want('B&W negative: the switch works and is still ticked', !out.bw.disabled && out.bw.ticked, out.bw);
  await post({ film: 'negative' }); await p.waitForTimeout(500);
  out.problems = problems; out.errs = errs.concat(problems);
  console.log(JSON.stringify(out, null, 1));
  await b.close();
  process.exit(problems.length ? 1 : 0);
})();
