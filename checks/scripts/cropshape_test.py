"""A crop kept to a shape: picking a shape (3:2, 4:3, 5:4, square, 16:9, the frame's own) makes Auto
crop give its crop in that shape, each shape remembers on its own where the person puts its box, a crop
of a shape never teaches where the picture's edges are, and the default shape is a setting."""
import json, os, sys, tempfile, pathlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cs_next as cs
from coolscan_app.imaging import cropshape as sh
from coolscan_app.imaging.files import write_tiff
from coolscan_app.library import tidy_edit, apply_edit, read_small
tmp = pathlib.Path(tempfile.mkdtemp())
cs.SETTINGS_FILE = tmp / "settings.json"
cs._Demo._wait = lambda self, progress, phase, steps=10, dt=0: None
bad = []
def check(name, ok, extra=""):
    print(("   ok   " if ok else "   FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not ok: bad.append(name)

A = 1.5   # a picture 3 wide, 2 tall
def px(r, a=A): return sh.pixel_ratio(r, a)
def inside(r, b, tol=1e-4): return r[0] >= b[0] - tol and r[1] >= b[1] - tol and r[2] <= b[2] + tol and r[3] <= b[3] + tol

print("A the box of a shape")
base = (0.04, 0.05, 0.97, 0.94)
for shape, want in (("1.5", 1.5), ("1.3333", 4 / 3), ("1.25", 1.25), ("1", 1.0), ("1.7778", 16 / 9)):
    r = sh.fit(base, shape, A)
    check(f"{sh.NAMES[shape]}: that shape, inside the picture found, touching it on two sides",
          abs(px(r) - want) < 0.01 and inside(r, base) and (abs(r[0] - base[0]) < 2e-4 or abs(r[1] - base[1]) < 2e-4), f"{r} {px(r):.3f}")
    c = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
    check(f"{sh.NAMES[shape]}: in the middle of it", abs(c[0] - (base[0] + base[2]) / 2) < 2e-4 and abs(c[1] - (base[1] + base[3]) / 2) < 2e-4)
check("Free: no box of its own", sh.fit(base, "free", A) is None)
r = sh.fit(base, "frame", A)
check("Same as the frame: the frame's own shape", abs(px(r) - A) < 0.01 and inside(r, base), str(r))
tall = (0.05, 0.04, 0.94, 0.97)
r = sh.fit(tall, "1.5", 1 / 1.5)
check("a tall picture gets the shape tall (2:3)", abs(px(r, 1 / 1.5) - 1 / 1.5) < 0.01 and inside(r, tall), str(r))
check("no picture found: the largest box of the shape in the whole frame", abs(px(sh.fit(None, "1", A)) - 1) < 0.01 and sh.fit(None, "1", A)[1] == 0.0)
check("shapes are tidied (an unknown one is Free; 1.333 is 4:3)", sh.tidy_shape("7") == "free" and sh.tidy_shape("1.333") == "1.3333" and sh.tidy_shape(None) == "free" and sh.tidy_shape(1) == "1")
check("a box is known to have a shape either way round", sh.matches((0.1, 0.1, 0.6, 0.7), "1", A) is False and sh.matches(sh.fit(base, "1.25", A), "1.25", A)
      and sh.matches((0.3, 0.0, 0.3 + 0.8 / 1.25 / A, 0.8), "1.25", A))

print("B each shape remembers where its box is put")
mem = sh.ShapeMemory(tmp / "mem")
sq = sh.fit(base, "1", A)
check("nothing known yet: the box in the middle", mem.crop(base, "1", A) == (sq, False))
def moved(r, dx=0.0, dy=0.0, k=1.0):
    cx, cy, w, h = (r[0] + r[2]) / 2 + dx, (r[1] + r[3]) / 2 + dy, (r[2] - r[0]) * k, (r[3] - r[1]) * k
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
n = mem.add("1", base, moved(sq, dx=-0.10, k=0.9), A)
check("one crop by hand is kept, and not used alone", n == 1 and mem.crop(base, "1", A) == (sq, False))
mem.add("1", base, moved(sq, dx=-0.12, k=0.9), A)
r, learned = mem.crop(base, "1", A)
check("from the second: the next square starts where they were put (left of the middle, 10% smaller)",
      learned and abs(px(r) - 1) < 0.01 and abs((r[0] + r[2]) / 2 - ((sq[0] + sq[2]) / 2 - 0.11)) < 0.003 and abs((r[2] - r[0]) / (sq[2] - sq[0]) - 0.9) < 0.01, str(r))
other = (0.02, 0.08, 0.99, 0.90)
r2, _ = mem.crop(other, "1", A)
check("on another picture it sits the same way within that picture", abs(px(r2) - 1) < 0.01 and inside(r2, (0, 0, 1, 1))
      and (r2[0] + r2[2]) / 2 < (other[0] + other[2]) / 2 - 0.05, str(r2))
check("the other shapes know nothing of it", mem.crop(base, "1.25", A) == (sh.fit(base, "1.25", A), False) and mem.crop(base, "1.7778", A)[1] is False)
w169 = sh.fit(base, "1.7778", A)
for d in (0.04, 0.05, 0.06):
    mem.add("1.7778", base, moved(w169, dy=-d), A)
r, learned = mem.crop(base, "1.7778", A)
check("16:9 learns its own place (higher up), the square keeps its own", learned and (r[1] + r[3]) / 2 < (w169[1] + w169[3]) / 2 - 0.03
      and abs((mem.crop(base, "1", A)[0][0] + mem.crop(base, "1", A)[0][2]) / 2 - ((sq[0] + sq[2]) / 2 - 0.11)) < 0.003, str(r))
check("a box that is not of the shape teaches the shape nothing", mem.add("1", base, (0.1, 0.1, 0.9, 0.9), A) == 0)
check("a learned box never leaves the picture", inside(sh.fit(base, "1", A, {"size": 1.6, "dx": 0.5, "dy": -0.5}), (0, 0, 1, 1), 0)
      and abs(px(sh.fit(base, "1", A, {"size": 1.6, "dx": 0.5, "dy": -0.5})) - 1) < 0.01)
t45 = sh.fit(base, "1.25", A, {"turned": True})
for _ in range(2):
    mem.add("1.25", base, t45, A)
r, learned = mem.crop(base, "1.25", A)
check("5:4 always made tall on wide pictures: it is offered tall", learned and abs(px(r) - 0.8) < 0.01, str(r))
for k in range(sh.RECENT):
    mem.add("1", base, moved(sq, dx=+0.05), A)
r, _ = mem.crop(base, "1", A)
check("a change of mind shows: the newest crops decide", (r[0] + r[2]) / 2 > (sq[0] + sq[2]) / 2 + 0.03, str(r))
rep = mem.report()
check("the report has a line a shape", [x["name"] for x in rep] == ["5:4", "Square", "16:9"] and all("learned from" in x["text"] for x in rep), json.dumps(rep))
check("what is kept is numbers only", set(json.loads(mem.path.read_text())["1"][0]) == {"size", "dx", "dy", "turned", "wide", "t"})
mem.forget()
check("forgotten: the middle again", mem.crop(base, "1", A) == (sq, False) and mem.report() == [])

print("C on the scanning screen")
app = cs.App(demo=True); out = pathlib.Path(tempfile.mkdtemp())
app.settings.update(outdir=str(out), auto_thumbnail=False)
app.connect(); app.session.borders = True; app.thumbnail()
check("the default shape is Free", app.settings["crop_shape"] == "free" and app.crop_shape_of() == "free")
def asp(i):
    p = next(iter(app.preview_raw[i].values())); return p.shape[1] / p.shape[0]
free = app.auto_crop(1, save=False)
check("Free: Auto crop as before", free["found"] and free["shape"] == "free" and not sh.matches(free["rect"], "1", asp(1)), str(free))
a = app.auto_crop(1, save=False, shape="1")
check("Square picked: Auto crop gives a square inside the picture it finds", a["found"] and a["shape"] == "1" and sh.matches(a["rect"], "1", asp(1))
      and inside(a["rect"], free["rect"], 2e-4), str(a))
h0 = len(app.croplearn.hand_examples())
app.set_crop(1, a["rect"], "1")
check("that box kept as it is teaches nothing", app.cropshapes.report() == [] and len(app.croplearn.hand_examples()) == h0)
def nudged(r, d): return (r[0] + d, r[1], r[2] + d, r[3])
app.set_crop(1, nudged(a["rect"], -0.05), "1")
check("moved by hand: remembered for the square, and not as a crop that marks the picture's edges",
      app.cropshapes.report()[0]["crops"] == 1 and len(app.croplearn.hand_examples()) == h0, json.dumps(app.cropshapes.report()))
a2 = app.auto_crop(2, save=False, shape="1")
app.set_crop(2, nudged(a2["rect"], -0.05), "1")
a3 = app.auto_crop(3, save=False, shape="1")
f3 = app.auto_crop(3, save=False, shape="free")
mid = (f3["rect"][0] + f3["rect"][2]) / 2
check("the next square starts left of the middle, as the two before were put", a3["shape_learned"] and (a3["rect"][0] + a3["rect"][2]) / 2 < mid - 0.02
      and sh.matches(a3["rect"], "1", asp(3)), f"{a3['rect']} middle {mid:.3f}")
b3 = app.auto_crop(3, save=False, shape="1.25")
check("5:4 on the same frame is still in the middle", not b3["shape_learned"] and abs((b3["rect"][0] + b3["rect"][2]) / 2 - mid) < 0.003, str(b3))
app.set_crop(4, (0.07, 0.08, 0.93, 0.92), "1")
check("a crop not of the shape picked counts as a free crop (it teaches the edges)", len(app.croplearn.hand_examples()) == h0 + 1 and app.cropshapes.report()[0]["crops"] == 2)
app.set_crop(4, (0.07, 0.08, 0.93, 0.92))
check("no shape sent (an older page): a free crop", app.cropshapes.report()[0]["crops"] == 2)
app.settings["auto_crop_learn"] = False
a5 = app.auto_crop(5, save=False, shape="1")
app.set_crop(5, nudged(a5["rect"], 0.03), "1")
check("learning switched off: nothing more is remembered, what is known is still used", app.cropshapes.report()[0]["crops"] == 2 and a5["shape_learned"])
app.settings["auto_crop_learn"] = True
# turned frames: "left of the middle" is as the person sees it
app.frame_rot[3] = 1
t3 = app.auto_crop(3, save=False, shape="1")
seen = sh.turn_rect(t3["rect"], app._turns(3)); fseen = sh.turn_rect(f3["rect"], app._turns(3))
check("on a frame turned 90° the square is still left of the middle as seen", (seen[0] + seen[2]) / 2 < (fseen[0] + fseen[2]) / 2 - 0.02
      and sh.matches(t3["rect"], "1", asp(3)), f"{seen}")
app.frame_rot.pop(3)
app.settings["crop_shape"] = "1.5"; app.settings["auto_crop"] = True
app.auto_crop_setting_changed()
got = {i: app.crops.get(i) for i in range(len(app.discovery.frames)) if i in app.crop_auto}
check("default shape 3:2 with 'Crop each frame automatically': every auto crop is 3:2", got and all(sh.matches(r, "1.5", asp(i)) for i, r in got.items()), str(got))
check("frames cropped by hand are left alone", app.crops[4] == (0.07, 0.08, 0.93, 0.92))
app.settings["crop_shape"] = "free"; app.auto_crop_setting_changed()
check("back to Free: the auto crops follow the picture's edges again", any(not sh.matches(r, "1.5", asp(i)) for i, r in app.crops.items() if i in app.crop_auto))
app.settings["auto_crop"] = False; app.auto_crop_setting_changed()

print("D in Scanned pictures")
rng = np.random.default_rng(5)
roll = out / "Roll 001"
def picture(name):
    h, w = 400, 600
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    p = 26000 + 12000 * np.sin(x / 37) * np.cos(y / 29) + rng.normal(0, 300, (h, w))
    p[:14] = p[-16:] = 62000; p[:, :20] = p[:, -12:] = 900
    planes = [np.clip(p * k, 0, 65535).astype(np.uint16) for k in (1.0, 0.9, 0.8)]
    (roll).mkdir(parents=True, exist_ok=True)
    write_tiff(roll / name, planes, 2900, None, meta={})
for k in range(5):
    picture(f"p{k}.tif")
K = "Roll 001"
app.settings.update(roll=K, use_roll=True)
app.cropshapes.forget()
fr = app.library_autocrop(K, ["p0.tif"], save=False, shape="free")
check("Free: the picture's edges are found", fr["found_one"] and fr["rect"][0] > 0.01 and fr["rect"][1] > 0.01, str(fr["rect"]))
s0 = app.library_autocrop(K, ["p0.tif"], save=False, shape="1.3333")
check("4:3 picked: a 4:3 box inside the picture found", s0["found_one"] and sh.matches(s0["rect"], "1.3333", 1.5) and inside(s0["rect"], fr["rect"], 2e-4)
      and s0["pictures"][0]["shape"] == "1.3333", str(s0["rect"]))
res = app.library_crop(K, "p0.tif", s0["rect"], "1.3333")
check("kept as it is: the crop carries its shape, nothing is learned", res["ok"] and res["edit"].get("shape") == "1.3333" and app.cropshapes.report() == [], str(res))
for k in (0, 1):
    s = app.library_autocrop(K, [f"p{k}.tif"], save=False, shape="1.3333")
    res = app.library_crop(K, f"p{k}.tif", nudged(s["rect"], 0.04), "1.3333")
check("moved right twice: remembered for 4:3", app.cropshapes.report()[0]["shape"] == "1.3333" and app.cropshapes.report()[0]["crops"] == 2, json.dumps(app.cropshapes.report()))
s2 = app.library_autocrop(K, ["p2.tif"], save=False, shape="1.3333")
check("the next 4:3 box starts right of the middle", s2["shape_learned"] and (s2["rect"][0] + s2["rect"][2]) / 2 > (fr["rect"][0] + fr["rect"][2]) / 2 + 0.02, str(s2["rect"]))
ex = app.croplearn.library_examples(out, read_small, apply_edit, tidy_edit, app._lib_film_of)
check("crops of a shape are not read as crops that mark the picture's edges", len(ex) == 0, str(len(ex)))
app.library_crop(K, "p3.tif", (0.05, 0.05, 0.96, 0.95), "free")
ex = app.croplearn.library_examples(out, read_small, apply_edit, tidy_edit, app._lib_film_of)
check("a free crop still is", len(ex) == 1 and "shape" not in json.loads((roll / "Library.json").read_text())["pictures"]["p3.tif"]["edit"])
app.settings["crop_shape"] = "1"
bulk = app.library_autocrop(K, ["p3.tif", "p4.tif"], save=True)
e4 = json.loads((roll / "Library.json").read_text())["pictures"]["p4.tif"]["edit"]
check("default shape Square: Auto crop on ticked pictures gives squares, marked as such", bulk["found"] == 2 and sh.matches(e4["crop"], "1", 1.5) and e4["shape"] == "1", str(e4))
tr = app.library_turn(K, "p4.tif", 1)
check("turning a picture keeps its crop's shape", tr["edit"].get("shape") == "1" and sh.matches(tr["edit"]["crop"], "1", 1 / 1.5), str(tr["edit"]))
check("the shape survives tidying; a free or unknown one is dropped", tidy_edit({"turns": 0, "crop": [0.1, 0.1, 0.9, 0.9], "shape": "1"}).get("shape") == "1"
      and "shape" not in tidy_edit({"turns": 0, "crop": [0.1, 0.1, 0.9, 0.9], "shape": "free"}) and "shape" not in tidy_edit({"turns": 1, "crop": None, "shape": "1"}))
rep = app.croplearn_report()
check("the learning report carries the default shape and what each shape knows", rep["shape_default"] == "1" and rep["shapes"] and rep["shapes"][0]["name"] == "4:3")
app.croplearn_reset()
check("Reset to default forgets the shapes too", app.cropshapes.report() == [])

print()
print("FAILED: " + ", ".join(bad) if bad else "all checks passed")
sys.exit(1 if bad else 0)
