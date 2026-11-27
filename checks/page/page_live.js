// Scanned pictures left open while pictures are saved (a scan under way): they show up by themselves,
// in the roll's grid, in the count and in the folder list, without leaving the page; ticks stay; a
// caption being typed is not disturbed; the small pictures already there are not loaded again.
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const path = require('path');
const [scans, shotDir, port] = process.argv.slice(2);
const py = process.env.COOLSCAN_PYTHON || 'python3';
function save(roll, numbers) {
  execFileSync(py, ['-c', `
import sys, datetime, pathlib, numpy as np
sys.path.insert(0, ${JSON.stringify(path.resolve(__dirname, '..', '..'))})
from coolscan_app.imaging.files import write_tiff
from coolscan_app.imaging.colour import icc_profile
yy, xx = np.mgrid[0:300, 0:450]
roll = sys.argv[2]
for i in map(int, sys.argv[3].split(",")):
    p = pathlib.Path(sys.argv[1]) / roll / f"20261101_{i:03d}_R{roll[-3:]}.tif"
    p.parent.mkdir(parents=True, exist_ok=True)
    planes = [(20000 + 30000 * np.sin(xx / (20 + 9 * i)) ** 2).astype(np.uint16), (15000 + 35000 * np.cos(yy / (15 + 7 * i)) ** 2).astype(np.uint16), (10000 + 40 * ((xx + yy * i) % 1000)).astype(np.uint16)]
    write_tiff(p, planes, 2900, icc_profile("ProPhoto RGB"), meta={"taken": datetime.datetime(2004, 3, 5, 10, 0, i)})
`, scans, roll, numbers.join(',')]);
}
save('Roll 001', [1, 2]);
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })).newPage();
  const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  const bad = []; const check = (name, ok, extra) => { if (!ok) bad.push(name + (extra !== undefined ? ' [' + JSON.stringify(extra) + ']' : '')); };
  const small = []; p.on('request', r => { if (r.url().includes('/library/small.png')) small.push(r.url()); });
  const count = n => p.waitForFunction(k => document.querySelectorAll('#grid .pic').length === k, n, { timeout: 15000 });
  const loaded = () => p.waitForFunction(() => [...document.querySelectorAll('#grid img')].every(i => i.complete && i.naturalWidth));
  await p.goto('http://127.0.0.1:' + port + '/library');
  await p.waitForSelector('#rolllist button');
  await p.click('#rolllist button:has-text("Roll 001")');
  await count(2);
  await loaded();
  await p.click('#grid .pic .tick');
  await p.waitForTimeout(4000);   // a look or two with nothing new
  const before = small.length;
  // a picture is saved while the page is open
  save('Roll 001', [3]);
  await count(3);
  check('the new picture is in the grid, last', (await p.getAttribute('#grid .pic:nth-child(3)', 'title')).startsWith('20261101_003'));
  check('the count beside the path follows', /3 pictures/.test(await p.textContent('#rpath')), await p.textContent('#rpath'));
  await p.waitForFunction(() => /3 pictures/.test(document.querySelector('#rolllist button[aria-current="true"]').textContent), null, { timeout: 15000 });
  check('the tick stays', await p.isChecked('#grid .pic:nth-child(1) .tick') && /1 ticked/.test(await p.textContent('#selcount')));
  await loaded();
  check('only the new small picture was fetched', small.length === before + 1 && /_003_/.test(small[small.length - 1]), small.slice(before));
  // another roll gets its first picture: the folder list shows it
  save('Roll 002', [1]);
  await p.waitForFunction(() => [...document.querySelectorAll('#rolllist button')].some(x => /Roll 002/.test(x.textContent)), null, { timeout: 15000 });
  check('the open roll is still the open one', (await p.textContent('#rname')).includes('Roll 001') && (await p.$$('#grid .pic')).length === 3);
  // a caption being typed in the viewer is left alone; the picture arrives when the field is left
  await p.click('#grid .pic:nth-child(2) .ph');
  await p.waitForSelector('#viewer:not([hidden])');
  const cap = '#edit textarea, #edit input[type="text"]';
  await p.waitForSelector(cap);
  const field = (await p.$$(cap))[0];
  await field.focus(); await p.keyboard.type('half a sent');
  save('Roll 001', [4]);
  await p.waitForTimeout(7000);
  check('nothing is redrawn while typing', (await p.$$('#grid .pic')).length === 3 && await p.evaluate(() => (document.activeElement.value || '').endsWith('half a sent')));
  await p.keyboard.press('Tab');
  await count(4);
  check('the viewer stays on its picture', !(await p.isHidden('#viewer')) && /_002_/.test(await p.textContent('#vtitle')), await p.textContent('#vtitle'));
  await p.screenshot({ path: path.join(shotDir, 'live.png') });
  await p.keyboard.press('Escape');
  // search results are left alone, the folder list still follows
  await p.fill('#search', '20261101'); await p.keyboard.press('Enter');
  await p.waitForFunction(() => document.querySelectorAll('#grid .pic').length >= 4, null, { timeout: 15000 });
  save('Roll 003', [1]);
  await p.waitForFunction(() => [...document.querySelectorAll('#rolllist button')].some(x => /Roll 003/.test(x.textContent)), null, { timeout: 15000 });
  console.log(JSON.stringify({ bad, errs }, null, 1));
  await b.close();
  process.exit(bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
