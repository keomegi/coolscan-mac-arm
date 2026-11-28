// The order of the rolls in Scanned pictures: newest first (by the scan date in the file names), the
// Sort box over the list, the choice remembered, Loose pictures on top, the newest roll opened first.
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const path = require('path');
const [scans, shotDir, port] = process.argv.slice(2);
const py = process.env.COOLSCAN_PYTHON || 'python3';
execFileSync(py, ['-c', `
import sys, os, pathlib, numpy as np
sys.path.insert(0, ${JSON.stringify(path.resolve(__dirname, '..', '..'))})
from coolscan_app.imaging.files import write_tiff
from coolscan_app.imaging.colour import icc_profile
plane = (np.arange(60 * 90).reshape(60, 90) * 9 % 60000).astype(np.uint16)
# Roll 002 was scanned before Roll 001 and Roll 010 on the same day as Roll 003; "Album" has no date in its names (it goes by its file's time, long ago)
for folder, name, age in (("Roll 001", "20261120_001_R001.tif", 1), ("Roll 002", "20261105_001_R002.tif", 2), ("Roll 003", "20261112_001_R003.tif", 3),
                          ("Roll 010", "20261112_001_R010.tif", 4), ("Album", "picture.tif", 900), ("", "20250101_001.tif", 5)):
    p = pathlib.Path(sys.argv[1]) / folder / name
    p.parent.mkdir(parents=True, exist_ok=True)
    write_tiff(p, [plane, plane, plane], 2900, icc_profile("ProPhoto RGB"))
    t = 1795000000 - age * 86400
    os.utime(p, (t, t))
`, scans]);
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })).newPage();
  const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  const bad = []; const check = (name, ok, extra) => { if (!ok) bad.push(name + (extra !== undefined ? ' [' + JSON.stringify(extra) + ']' : '')); };
  const names = () => p.$$eval('#rolllist .rname', l => l.map(x => x.firstChild.textContent));
  const want = async (what, list) => {
    await p.waitForFunction(s => JSON.stringify([...document.querySelectorAll('#rolllist .rname')].map(x => x.firstChild.textContent)) === s, JSON.stringify(list), { timeout: 15000 }).catch(() => {});
    check(what, JSON.stringify(await names()) === JSON.stringify(list), await names());
  };
  await p.goto('http://127.0.0.1:' + port + '/library');
  await p.waitForSelector('#rolllist button');
  check('the Sort box is there and says Newest first', await p.isVisible('#rollsort') && await p.inputValue('#rollsort') === 'newest');
  await want('newest first: by scan date, one day by roll number, a folder without a date in its names by the time of its files, Loose pictures on top', ['Loose pictures', 'Roll 001', 'Roll 010', 'Roll 003', 'Roll 002', 'Album']);
  await p.waitForFunction(() => document.getElementById('rname').textContent === 'Roll 001', null, { timeout: 15000 }).catch(() => {});
  check('the newest roll is the one opened', await p.textContent('#rname') === 'Roll 001', await p.textContent('#rname'));
  await p.screenshot({ path: path.join(shotDir, 'roll-sort.png') });
  await p.selectOption('#rollsort', 'oldest');
  await want('oldest first', ['Loose pictures', 'Album', 'Roll 002', 'Roll 003', 'Roll 010', 'Roll 001']);
  check('changing the order keeps the open roll', await p.textContent('#rname') === 'Roll 001' && await p.getAttribute('#rolllist button[data-key="Roll 001"]', 'aria-current') === 'true');
  await p.selectOption('#rollsort', 'number');
  await want('by roll number', ['Loose pictures', 'Roll 001', 'Roll 002', 'Roll 003', 'Roll 010', 'Album']);
  await p.selectOption('#rollsort', 'name');
  await want('by name', ['Loose pictures', 'Album', 'Roll 001', 'Roll 002', 'Roll 003', 'Roll 010']);
  await p.reload();
  await p.waitForSelector('#rolllist button');
  check('the choice is remembered', await p.inputValue('#rollsort') === 'name');
  await want('and used after a reload', ['Loose pictures', 'Album', 'Roll 001', 'Roll 002', 'Roll 003', 'Roll 010']);
  await p.waitForFunction(() => document.getElementById('rname').textContent === 'Roll 001', null, { timeout: 15000 }).catch(() => {});
  check('the newest roll is still the one opened', await p.textContent('#rname') === 'Roll 001', await p.textContent('#rname'));
  await b.close();
  console.log(JSON.stringify({ problems: bad, errs }, null, 1));
  process.exit(bad.length ? 1 : 0);
})();
