// Tags for a whole roll in Scanned pictures: the row under "Photo taken, whole roll" adds tags to every
// picture of the roll, says which tags are on every picture and which on some, and takes one off them all.
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs'), path = require('path');
const [scans, shotDir, port] = process.argv.slice(2);
const py = process.env.COOLSCAN_PYTHON || 'python3';
execFileSync(py, ['-c', `
import sys, datetime, pathlib, numpy as np
sys.path.insert(0, ${JSON.stringify(path.resolve(__dirname, '..', '..'))})
from coolscan_app.imaging.files import write_tiff
from coolscan_app.imaging.colour import icc_profile
yy, xx = np.mgrid[0:300, 0:450]
for i in (1, 2, 3):
    p = pathlib.Path(sys.argv[1]) / "Roll 001" / f"20261101_{i:03d}_R001.tif"
    p.parent.mkdir(parents=True, exist_ok=True)
    planes = [(20000 + 30000 * np.sin(xx / (20 + 9 * i)) ** 2).astype(np.uint16), (15000 + 35000 * np.cos(yy / (15 + 7 * i)) ** 2).astype(np.uint16), (10000 + 40 * ((xx + yy * i) % 1000)).astype(np.uint16)]
    write_tiff(p, planes, 2900, icc_profile("ProPhoto RGB"), meta={"taken": datetime.datetime(2004, 3, 5, 10, 0, i)})
`, scans]);
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })).newPage();
  const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  const bad = []; const check = (name, ok, extra) => { if (!ok) bad.push(name + (extra !== undefined ? ' [' + JSON.stringify(extra) + ']' : '')); };
  const base = 'http://127.0.0.1:' + port;
  const msg = re => p.waitForFunction(s => new RegExp(s).test(document.getElementById('rtagmsg').textContent), re, { timeout: 15000 });
  const marks = () => JSON.parse(fs.readFileSync(path.join(scans, 'Roll 001', 'Library.json'), 'utf8')).pictures;
  await p.goto(base + '/library');
  await p.waitForSelector('#rolllist button');
  await p.click('#rolllist button:has-text("Roll 001")');
  await p.waitForFunction(() => document.querySelectorAll('#grid .pic').length === 3, null, { timeout: 15000 });
  check('the row is there, the button counts the pictures', await p.isVisible('#rtag') && (await p.textContent('#b-rtag')) === 'Add to all 3 pictures', await p.textContent('#b-rtag'));
  check('no tags yet, nothing to take off', /no tags/.test(await p.textContent('#rtagmsg')) && await p.isHidden('#rtagrm'), await p.textContent('#rtagmsg'));
  await p.click('#b-rtag');
  await msg('Type a tag first');
  // two tags on the whole roll
  await p.fill('#rtag', 'Jurmala, summer 1988');
  await p.press('#rtag', 'Enter');
  await msg('now on all 3 pictures');
  let m = marks();
  check('both tags on all three pictures in the app list', Object.keys(m).length === 3 && Object.values(m).every(x => JSON.stringify(x.tags) === '["Jurmala","summer 1988"]'), m);
  check('the field is emptied and a tag can be taken off', await p.inputValue('#rtag') === '' && await p.isVisible('#rtagrm'));
  const inFile = fs.readFileSync(path.join(scans, 'Roll 001', '20261101_002_R001.tif')).toString('latin1');
  check('the tags are in the file too', inFile.includes('Jurmala') && inFile.includes('summer 1988'));
  check('the grid shows them', (await p.textContent('#grid')).includes('Jurmala'));
  // one picture gets a tag of its own, then the same tag again for the roll: no doubles
  await p.click('#grid .pic input[type=checkbox]');
  await p.fill('#a-tag', 'beach');
  await p.click('#a-addtag');
  await p.waitForFunction(() => /Saved for 1 picture/.test(document.getElementById('actmsg').textContent), null, { timeout: 15000 });
  await p.click('#b-selnone');
  await p.click('#rolllist button:has-text("Roll 001")');
  await msg('on every picture: Jurmala, summer 1988; on some: beach \\(1\\)');
  await p.screenshot({ path: path.join(shotDir, 'roll-tags.png') });
  await p.fill('#rtag', 'jurmala');
  await p.click('#b-rtag');
  await msg('now on all 3 pictures');
  m = marks();
  check('a tag already there is not added twice', Object.values(m).every(x => x.tags.filter(t => t.toLowerCase() === 'jurmala').length === 1), m);
  check('the picture keeps its own tag', Object.values(m).filter(x => x.tags.includes('beach')).length === 1, m);
  // take one off every picture
  await p.selectOption('#rtagrm', 'summer 1988');
  await msg('taken off all 3 pictures');
  m = marks();
  check('the tag is gone from all, the others stay', Object.values(m).every(x => !x.tags.includes('summer 1988') && x.tags.includes('Jurmala')), m);
  check('the Tag filter lists what is left', JSON.stringify(await p.$$eval('#f-tag option', o => o.map(x => x.value))) === '["","beach","Jurmala"]', await p.$$eval('#f-tag option', o => o.map(x => x.value)));
  // with pictures ticked both rows work on the ticked ones only
  const boxes = await p.$$('#grid .pic input[type=checkbox]');
  await boxes[1].click(); await boxes[2].click();
  const texts = async () => [await p.textContent('#rtaglab'), await p.textContent('#b-rtag'), await p.textContent('#rdatelab'), await p.textContent('#b-rdate')];
  check('the labels and buttons say ticked', JSON.stringify(await texts()) === JSON.stringify(['Tags, 2 ticked pictures', 'Add to the 2 ticked pictures', 'Photo taken, 2 ticked pictures', 'Set for the 2 ticked pictures']), await texts());
  await p.screenshot({ path: path.join(shotDir, 'roll-tags-ticked.png') });
  await p.fill('#rtag', 'garden');
  await p.click('#b-rtag');
  await msg('now on the 2 ticked pictures');
  m = marks();
  check('the tag went on the two ticked pictures only', JSON.stringify(Object.keys(m).sort().map(k => m[k].tags.includes('garden'))) === '[false,true,true]', m);
  await p.fill('#rdate', '1991');
  await p.click('#b-rdate');
  await p.waitForFunction(() => /1991 for 2 ticked pictures/.test(document.getElementById('rdatemsg').textContent), null, { timeout: 15000 });
  m = marks();
  check('the year went on the two ticked pictures only, as their own date', JSON.stringify(Object.keys(m).sort().map(k => [(m[k].taken || '').slice(0, 4), !!m[k].taken_own])) === '[["",false],["1991",true],["1991",true]]', m);
  await p.click('#b-selnone');
  check('nothing ticked: whole roll again', JSON.stringify(await texts()) === JSON.stringify(['Tags, whole roll', 'Add to all 3 pictures', 'Photo taken, whole roll', 'Set for all 3 pictures']), await texts());
  // search results have no roll row
  await p.fill('#search', 'Jurmala'); await p.press('#search', 'Enter');
  await p.waitForFunction(() => document.getElementById('rtagrow').hidden, null, { timeout: 15000 }).catch(() => check('the row is hidden for search results', false));
  await b.close();
  console.log(JSON.stringify({ problems: bad, errs }, null, 1));
  process.exit(bad.length ? 1 : 0);
})();
