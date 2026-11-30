"""A crop kept to a shape (3:2, 4:3, 5:4, square, 16:9, the frame's own), and what the person wants
of each shape.

Auto crop finds the picture inside the frame (the built-in rule, or what it learned from the person's
free crops). With a shape chosen, the crop is the largest box of that shape inside that picture, in
the middle. Where the person then moves or resizes that box by hand, it is remembered for that shape
alone: how large the box is next to the largest that fits, where its middle sits in the picture, and
whether it is turned the other way (tall on a wide picture). The next crop of that shape starts there.
Each shape has its own memory, and wide and tall pictures are kept apart within it.

Only numbers are kept (shapes.json in the crop learning folder): no picture.

All boxes are (x0, y0, x1, y1) fractions of the picture as the person sees it; `aspect` is the
picture's width / height in pixels.
"""
import json
import time
from pathlib import Path
from statistics import median

SHAPES = ("free", "frame", "1.5", "1.3333", "1.25", "1", "1.7778")
NAMES = {"free": "Free", "frame": "Same as the frame", "1.5": "3:2", "1.3333": "4:3", "1.25": "5:4",
         "1": "Square", "1.7778": "16:9"}
WHOLE = (0.0, 0.0, 1.0, 1.0)
LEARN_FROM = 2      # hand crops of a shape before its memory is used
RECENT = 12         # the newest crops of a shape decide (so a change of mind shows soon)
KEPT = 200          # crops remembered for each shape
MATCH = 0.02        # a crop counts as "of the shape" within this share of its ratio
SAME = 0.003        # two boxes this close on every side are the same box
FILE = "shapes.json"


def tidy_shape(shape):
    """One of SHAPES ("free" for anything else)."""
    s = str(shape if shape is not None else "free").strip()
    if s in SHAPES:
        return s
    try:
        v = float(s)
    except ValueError:
        return "free"
    for k in SHAPES[2:]:
        if abs(float(k) - v) < 0.002:
            return k
    return "free"


def ratio_of(shape, aspect):
    """The shape's long side / short side (>= 1), or None for a free crop."""
    shape = tidy_shape(shape)
    if shape == "free" or not aspect or aspect <= 0:
        return None
    r = aspect if shape == "frame" else float(shape)
    return max(r, 1 / r)


def pixel_ratio(rect, aspect):
    """Width / height of a box in pixels."""
    return (rect[2] - rect[0]) * aspect / max(rect[3] - rect[1], 1e-9)


def matches(rect, shape, aspect):
    """Whether the box has the shape, either way round."""
    big = ratio_of(shape, aspect)
    if big is None or not rect:
        return False
    r = pixel_ratio(rect, aspect)
    r = max(r, 1 / max(r, 1e-9))
    return abs(r - big) <= MATCH * big


def same(a, b):
    return bool(a) and bool(b) and all(abs(float(x) - float(y)) <= SAME for x, y in zip(a, b))


def _wide(rect, aspect):
    return pixel_ratio(rect, aspect) >= 1


def turn_rect(rect, k):
    """A box on the picture turned k quarters to the left."""
    x0, y0, x1, y1 = rect
    for _ in range(k % 4):
        x0, y0, x1, y1 = y0, 1 - x1, y1, 1 - x0
    return (x0, y0, x1, y1)


def fit(base, shape, aspect, wanted=None):
    """The crop of `shape` for a picture found at `base` (None: the whole frame). wanted: what was
    learned for the shape ({"size", "dx", "dy", "turned"}), or None for the largest box in the middle.
    None for a free crop."""
    big = ratio_of(shape, aspect)
    if big is None:
        return None
    bx0, by0, bx1, by1 = base or WHOLE
    bw, bh = bx1 - bx0, by1 - by0
    if bw <= 0 or bh <= 0:
        return None
    w = wanted or {}
    wide = _wide((bx0, by0, bx1, by1), aspect)
    if w.get("turned") and big > 1.01:
        wide = not wide
    r = big if wide else 1 / big
    # in units of the picture's height: a box is (width * aspect) wide and (height) tall
    wpx = min(bw * aspect, bh * r) * float(w.get("size") or 1.0)
    fw, fh = wpx / aspect, wpx / r
    s = min(1.0, 1 / fw, 1 / fh)      # never larger than the picture
    fw, fh = fw * s, fh * s
    cx = (bx0 + bx1) / 2 + float(w.get("dx") or 0) * bw
    cy = (by0 + by1) / 2 + float(w.get("dy") or 0) * bh
    cx = min(1 - fw / 2, max(fw / 2, cx))   # and never over its edge
    cy = min(1 - fh / 2, max(fh / 2, cy))
    return tuple(round(v, 4) for v in (cx - fw / 2, cy - fh / 2, cx + fw / 2, cy + fh / 2))


def sample(base, rect, shape, aspect):
    """What a crop of `shape` made by hand says the person wants, next to the picture found at `base`."""
    big = ratio_of(shape, aspect)
    if big is None or not rect:
        return None
    bx0, by0, bx1, by1 = base or WHOLE
    bw, bh = bx1 - bx0, by1 - by0
    if bw <= 0 or bh <= 0:
        return None
    wide_base, wide = _wide((bx0, by0, bx1, by1), aspect), _wide(rect, aspect)
    r = big if wide else 1 / big
    largest = min(bw * aspect, bh * r)
    size = (rect[2] - rect[0]) * aspect / largest
    return {"size": round(min(2.0, max(0.2, size)), 4),
            "dx": round(((rect[0] + rect[2]) - (bx0 + bx1)) / 2 / bw, 4),
            "dy": round(((rect[1] + rect[3]) - (by0 + by1)) / 2 / bh, 4),
            "turned": bool(big > 1.01 and wide != wide_base),
            "wide": bool(wide_base)}


class ShapeMemory:
    """What the person wants of each crop shape, kept as numbers in <store>/shapes.json."""

    def __init__(self, store):
        self.path = Path(store) / FILE

    def _read(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, d):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        tmp.replace(self.path)

    def add(self, shape, base, rect, aspect):
        """A crop of `shape` made by hand: remembered. Returns how many the shape has now (0: not kept)."""
        shape = tidy_shape(shape)
        s = sample(base, rect, shape, aspect) if matches(rect, shape, aspect) else None
        if s is None:
            return 0
        d = self._read()
        rows = [r for r in d.get(shape, []) if isinstance(r, dict)]
        rows.append({**s, "t": int(time.time())})
        d[shape] = rows[-KEPT:]
        self._write(d)
        return len(d[shape])

    def wanted(self, shape, wide=True):
        """What was learned for the shape on a wide (or tall) picture, or None when too little is known."""
        rows = [r for r in self._read().get(tidy_shape(shape), []) if isinstance(r, dict)]
        own = [r for r in rows if bool(r.get("wide", True)) == bool(wide)]
        rows = (own if len(own) >= LEARN_FROM else rows)[-RECENT:]
        if len(rows) < LEARN_FROM:
            return None
        try:
            turned = sum(1 for r in rows if r.get("turned")) * 2 > len(rows)
            use = [r for r in rows if bool(r.get("turned")) == turned]
            return {"size": round(median(float(r["size"]) for r in use), 4),
                    "dx": round(median(float(r["dx"]) for r in use), 4),
                    "dy": round(median(float(r["dy"]) for r in use), 4),
                    "turned": turned, "crops": len(rows)}
        except (KeyError, TypeError, ValueError):
            return None

    def crop(self, base, shape, aspect):
        """(the crop of `shape` for the picture found at `base`, whether it was placed as learned)."""
        w = self.wanted(shape, _wide(base or WHOLE, aspect)) if ratio_of(shape, aspect) else None
        return fit(base, shape, aspect, w), w is not None

    def forget(self, shape=None):
        d = self._read()
        if shape is None:
            d = {}
        else:
            d.pop(tidy_shape(shape), None)
        try:
            self._write(d)
        except OSError:
            pass

    def report(self):
        """For the Settings window: [{"shape", "name", "crops", "text"}], one line a shape with crops kept."""
        out = []
        d = self._read()
        for shape in SHAPES[1:]:
            n = len([r for r in d.get(shape, []) if isinstance(r, dict)])
            if not n:
                continue
            w = self.wanted(shape, True) or self.wanted(shape, False)
            if not w:
                text = f"{n} crop so far; used from {LEARN_FROM} crops"
            else:
                bits = []
                pct = round((w["size"] - 1) * 100)
                bits.append("as large as fits" if pct == 0 else f"{abs(pct)}% {'smaller' if pct < 0 else 'larger'} than the largest that fits")
                for v, neg, pos in ((w["dx"], "left of", "right of"), (w["dy"], "above", "below")):
                    p = round(v * 100)
                    if p:
                        bits.append(f"{abs(p)}% {neg if p < 0 else pos} the middle")
                if w["turned"]:
                    bits.append("turned the other way from the picture")
                text = f"learned from {n} crop{'s' if n != 1 else ''}: " + ", ".join(bits)
            out.append({"shape": shape, "name": NAMES[shape], "crops": n, "text": text})
        return out
