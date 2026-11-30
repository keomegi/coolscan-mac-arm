"""Where each frame sits on the strip: the driver's frame positions, fitted to the gaps between the
negatives in the thumbnail, and moved by hand.

The driver (nkscan) finds the frames in its thumbnail pass and gives each one as scanner addresses
(top, left, bottom, right): top and bottom run along the strip (the feed), left and right across it.
Those positions are also the window the scanner reads when the frame is scanned. When they are a
little off, a frame's picture starts late or runs on into the gap and the next frame.

Strip wraps the driver's result so the rest of the app keeps using `discovery.frames` as before:
`frames` holds the windows in use (fitted and moved), `found` keeps the driver's own.
"""
import bisect

import numpy as np

MOST_MOVE = 0.15        # an edge is never moved further than this share of the frame's length
SEARCH = 0.25           # look for a gap this share of a frame's length either side of the driver's edge
NUDGE = 0.01            # one press of a nudge arrow moves a frame by this share of its length
NUDGE_MOST = 1.0        # and all the presses together by no more than this (a whole picture)


class Strip:
    """The driver's discovery with the frame windows the app uses. Everything else is passed through."""

    def __init__(self, raw):
        self._raw = raw
        self.found = [tuple(int(v) for v in f) for f in raw.frames]
        self.realigned = None         # frames the driver put across a gap, moved onto their own picture
        self.realign_note = ""
        self.realign_tried = False
        self.fitted = None            # the windows fitted to the gaps, once worked out
        self.fit_note = ""
        self.shift = {}               # frame -> nudge presses (+ = later along the strip)
        self.strip_shift = 0          # nudge presses for every frame on the strip together
        self.frames = list(self.found)
        self.driver_found = list(self.found)   # as the driver gave them, whatever happens to `found`
        self.rebuilt = False          # the driver's frames overlapped: laid out again from the gaps
        self.rebuild_note = ""
        self.recentred = set()        # frames that sat a little off their picture: moved between the gaps

    def __getattr__(self, name):      # thumbnail, column_addresses, base_density, ... as the driver gave them
        return getattr(self._raw, name)

    def rebuild(self):
        """When the driver's frames overlap one another, take the frames laid out from the gaps
        as this strip's own (their number can differ from the driver's). Returns the note, or ""."""
        new, note = rebuild_frames(self, self.driver_found)
        if new:
            self.found, self.frames = list(new), list(new)
            self.rebuilt, self.rebuild_note = True, note
            self.realigned = self.fitted = None
            self.realign_tried = False
            self.shift = {}
        note = note if new else ""
        moved, note2 = recentre_frames(self, self.found)
        if moved:
            self.recentred = {i for i, (a, b) in enumerate(zip(self.found, moved)) if a != b}
            self.found, self.frames = list(moved), list(moved)
            self.realigned = self.fitted = None
            self.realign_tried = False
            self.rebuild_note = "; ".join(n for n in (note, note2) if n)
        return "; ".join(n for n in (note, note2 if moved else "") if n)

    def placed(self, realign=True):
        """The driver's windows, with the ones it put across a gap moved onto their own picture."""
        return self.realigned if (realign and self.realigned) else self.found

    def windows(self, fit, realign=True):
        """Work out `frames` from the driver's windows, the realigned ones, the fitted ones (when fit is
        on) and the nudges (each frame's own plus the whole strip's)."""
        base = self.fitted if (fit and self.fitted) else self.placed(realign)
        lo, hi = _address_range(self._raw)
        out = []
        for i, (top, left, bottom, right) in enumerate(base):
            n = self.shift.get(i, 0) + self.strip_shift
            if n:
                move = int(round(n * NUDGE * (bottom - top)))
                if lo is not None:
                    move = max(lo - top, min(hi - bottom, move))
                top, bottom = top + move, bottom + move
            out.append((top, left, bottom, right))
        self.frames = out
        return out

    def state(self, i, fit, realign=True):
        """How frame i's window was placed, for the page."""
        n = self.shift.get(i, 0)
        base = self.placed(realign)
        fitted = bool(fit and self.fitted and self.fitted[i] != base[i])
        realigned = bool(realign and self.realigned and self.realigned[i] != self.found[i])
        return {"shift": n, "fitted": fitted, "realigned": realigned, "rebuilt": self.rebuilt, "recentred": i in self.recentred,
                "moved": round(n * NUDGE * 100),
                "strip_shift": self.strip_shift, "strip_moved": round(self.strip_shift * NUDGE * 100)}


def _address_range(d):
    cols = list(getattr(d, "column_addresses", None) or [])
    return (cols[0], cols[-1]) if cols else (None, None)


def _levels(thumbnail):
    """Per thumbnail column (along the strip): median log brightness across the middle of the film,
    and how much it varies there (small for clear film or the black between slides)."""
    planes = [np.asarray(p, np.float32) for k, p in thumbnail.items() if k in ("red", "green", "blue", "gray", "grey")]
    if not planes:
        planes = [np.asarray(p, np.float32) for p in thumbnail.values()]
    L = np.log2(np.mean(planes, axis=0) + 16.0)
    rows = L.shape[0]
    mid = L[int(rows * 0.15):max(int(rows * 0.85), int(rows * 0.15) + 1)]
    return np.median(mid, axis=0), np.percentile(mid, 90, axis=0) - np.percentile(mid, 10, axis=0)


def _by_spacing(gaps, slack):
    """Gaps not seen, placed from the ones that were: frames on a strip follow one another at a nearly
    fixed spacing, so the seen gaps' middles lie on a straight line over their number. Only when at least
    three were seen and they all lie within `slack` columns of that line; otherwise nothing is placed."""
    seen = [(k, g) for k, g in enumerate(gaps) if g is not None]
    missing = [k for k, g in enumerate(gaps) if g is None]
    if len(seen) < 3 or not missing:
        return {}
    ks = np.array([k for k, _ in seen], float)
    mids = np.array([(g0 + g1) / 2 for _, (g0, g1) in seen])
    slope, at0 = np.polyfit(ks, mids, 1)
    if np.max(np.abs(mids - (slope * ks + at0))) > slack:
        return {}
    width = int(round(np.median([g1 - g0 for _, (g0, g1) in seen])))
    out = {}
    for k in missing:
        mid = slope * k + at0
        g0 = int(round(mid - width / 2))
        out[k] = (g0, g0 + width)
    return out


def fit_frames(d, frames=None):
    """Frame windows moved onto the gaps found in the thumbnail, and a note saying what moved.

    For each pair of neighbouring frames the gap between them is looked for near the driver's edges:
    columns that are even across the film and at least as bright as the brightest of the two pictures
    (clear film, between negatives) or as dark as their darkest (between slides). The earlier frame then
    ends where the gap starts and the later one starts where it ends. An edge with no clear gap near it,
    or one that would move too far, stays where the driver put it. `frames`: the windows to start
    from (the driver's, or the realigned ones), d.frames when not given."""
    found = [tuple(int(v) for v in f) for f in (frames if frames is not None else d.frames)]
    cols = list(getattr(d, "column_addresses", None) or [])
    thumb = getattr(d, "thumbnail", None)
    if thumb is None or len(cols) < 8 or len(found) < 2:
        return None, "no thumbnail to fit the frames to"
    m, even = _levels(thumb)
    ncols = len(m)
    if ncols != len(cols):
        return None, "the thumbnail and its addresses do not match"

    def col(address):
        return min(ncols - 1, max(0, bisect.bisect_left(cols, address)))

    order = sorted(range(len(found)), key=lambda i: found[i][0])
    new = [list(f) for f in found]

    def span(f):
        return col(f[0]), col(f[2])

    def runs_near(frames, centre, length):
        """Runs of gap columns within SEARCH of `centre`: even across the film (clear film or the black
        between slides is even; a picture hardly ever is) and as bright as the brightest, or as dark as the
        darkest, of the neighbouring pictures' middles."""
        inner = np.concatenate([m[c0 + (c1 - c0) // 5: c1 - (c1 - c0) // 5] for c0, c1 in map(span, frames)])
        if inner.size < 4:
            return []
        inner_even = np.concatenate([even[c0 + (c1 - c0) // 5: c1 - (c1 - c0) // 5] for c0, c1 in map(span, frames)])
        hi, lo = np.percentile(inner, 99), np.percentile(inner, 1)
        flat = min(0.25, 0.6 * float(np.percentile(inner_even, 10)))   # clearly more even than the pictures
        start = max(0, int(centre - length * SEARCH))
        stop = min(ncols, int(centre + length * SEARCH) + 1)
        w = slice(start, stop)
        gap = np.zeros(ncols, bool)
        gap[w] = (even[w] <= flat) & ((m[w] >= hi - 0.1) | (m[w] <= lo + 0.1) | (even[w] <= 0.5 * flat))
        runs, k = [], start
        while k < stop:
            if gap[k]:
                j = k
                while j + 1 < stop and gap[j + 1]:
                    j += 1
                runs.append((k, j))
                k = j + 1
            else:
                k += 1
        # a gap is clearly more even than the pictures beside it; with none like that, nothing is moved
        # and its level steps away from the pictures on both sides (a flat patch of sky or base at a
        # picture's edge runs on into the picture at the same level)
        def stands_out(r):
            level = float(np.median(m[r[0]:r[1] + 1]))
            before, after = m[max(0, r[0] - 3):r[0]], m[r[1] + 1:r[1] + 4]
            return all(s.size == 0 or abs(float(np.median(s)) - level) >= 0.3 for s in (before, after))
        runs = [r for r in runs if float(np.median(even[r[0]:r[1] + 1])) <= flat and stands_out(r)]
        def key(r):   # the flattest first (bare film, the black between slides), then the nearest
            very_flat = float(np.median(even[r[0]:r[1] + 1])) <= 0.5 * flat
            return (not very_flat, 0 if r[0] <= centre <= r[1] else min(abs(r[0] - centre), abs(r[1] - centre)))
        return sorted(runs, key=key)

    def set_edge(i, which, address):
        f = found[i]
        length = f[2] - f[0]
        if abs(address - f[which]) > MOST_MOVE * length:
            return False
        trial = list(new[i])
        trial[which] = address
        if trial[2] - trial[0] > 0.7 * length:
            new[i] = trial
            return True
        return False

    gaps = []                                   # per boundary: the gap's columns (g0, g1), or None
    for a, b in zip(order, order[1:]):          # the gap between two neighbouring frames
        (ca0, ca1), (cb0, cb1) = span(found[a]), span(found[b])
        runs = runs_near([found[a], found[b]], (ca1 + cb0) / 2, max(ca1 - ca0, cb1 - cb0, 4))
        gaps.append(None)
        if runs:
            g0, g1 = runs[0]
            ok_a, ok_b = set_edge(a, 2, cols[g0]), set_edge(b, 0, cols[min(ncols - 1, g1 + 1)])
            if ok_a and ok_b:
                gaps[-1] = (g0, g1)
    by_spacing = _by_spacing(gaps, max(1.0, 0.015 * float(np.median([c1 - c0 for c0, c1 in map(span, found)]))))
    for k, g in by_spacing.items():             # faint gaps: placed at the strip's frame spacing
        a, b = order[k], order[k + 1]
        set_edge(a, 2, cols[max(0, g[0])])
        set_edge(b, 0, cols[min(ncols - 1, g[1] + 1)])
    for i, which in ((order[0], 0), (order[-1], 2)):   # the outer ends of the first and the last frame
        c0, c1 = span(found[i])
        edge = c0 if which == 0 else c1
        runs = runs_near([found[i]], edge, max(c1 - c0, 4))
        if runs:
            g0, g1 = runs[0]
            if which == 0 and g0 <= edge + (c1 - c0) * SEARCH:
                set_edge(i, 0, cols[min(ncols - 1, g1 + 1)])
            elif which == 2:
                set_edge(i, 2, cols[g0])
    moved = [i for i in range(len(found)) if tuple(new[i]) != found[i]]
    fitted = [tuple(f) for f in new]
    if not moved:
        return fitted, "the frames already sit on the gaps"
    shares = []
    for i in sorted(moved):
        f, g = found[i], fitted[i]
        length = f[2] - f[0]
        shares.append(f"{i + 1} ({(g[0] - f[0]) / length:+.0%} / {(g[2] - f[2]) / length:+.0%})")
    return fitted, "fitted to the gaps: frame " + ", ".join(shares) + " (start / end)"


# -- frames put on the wrong pictures: the driver counted from the strip's cut end ---------------------

PITCH_SLACK = 0.03      # a gap may sit this share of a frame's length off the strip's even spacing


def _gap_runs(m, even, length):
    """Every gap the thumbnail shows along the whole strip, as (first, last) columns: columns even across
    the film and as bright as clear film (between negatives) or as dark as the black between slides,
    whose level steps away from the pictures on both sides."""
    ncols = len(m)
    flat = min(0.35, 0.3 * float(np.median(even)))
    hi, lo = float(np.percentile(m, 99)), float(np.percentile(m, 1))
    gap = (even <= flat) & ((m >= hi - 0.15) | (m <= lo + 0.15))
    runs, k = [], 0
    while k < ncols:
        if gap[k]:
            j = k
            while j + 1 < ncols and gap[j + 1]:
                j += 1
            runs.append((k, j))
            k = j + 1
        else:
            k += 1
    out = []
    for a, b in runs:
        if b - a + 1 < 2 or b - a + 1 > 0.2 * length:
            continue
        if a == 0 or b == ncols - 1:            # the strip's end: not a gap between two pictures
            continue
        level, flatness = float(np.median(m[a:b + 1])), float(np.median(even[a:b + 1]))
        steps = [abs(float(np.median(m[s])) - level) for s in (slice(max(0, a - 3), a), slice(b + 1, b + 4))]
        uneven = [float(np.median(even[s])) for s in (slice(max(0, a - 3), a), slice(b + 1, b + 4))]
        # its level steps away from the picture on both sides, or on one side while the picture on
        # the other is clearly less even (a bright edge of a picture running into the gap)
        sides = [st >= 0.3 or (st >= 0.1 and u >= 2 * max(flatness, 0.05)) for st, u in zip(steps, uneven)]
        if all(sides) and max(steps) >= 0.3:
            out.append((a, b))
    return out


def _lattice(runs, length):
    """The gaps that lie on one even spacing near `length` columns (a strip's frames follow one another
    at a nearly fixed pitch): (pitch, middle of gap 0, {number: (first, last)}) with at least three
    gaps on it, or None."""
    if len(runs) < 3:
        return None
    mids = np.array([(a + b) / 2 for a, b in runs])
    tol = max(1.5, PITCH_SLACK * length)
    best = None
    for pitch in np.arange(0.9 * length, 1.1 * length + 0.01, 0.25):
        for anchor in mids:
            k = np.round((mids - anchor) / pitch)
            off = np.abs(mids - (anchor + k * pitch))
            on = off <= tol
            # one gap per place on the spacing: the nearest
            ks = {}
            for i in np.nonzero(on)[0]:
                if int(k[i]) not in ks or off[i] < off[ks[int(k[i])]]:
                    ks[int(k[i])] = i
            score = (len(ks), -float(sum(off[i] for i in ks.values())))
            if best is None or score > best[0]:
                best = (score, ks)
    (count, _), ks = best
    if count < 3:
        return None
    k0 = min(ks)
    ns = sorted(ks)
    pitch, at0 = np.polyfit(np.array(ns, float) - k0, [mids[ks[n]] for n in ns], 1)
    return float(pitch), float(at0), {n - k0: runs[ks[n]] for n in ns}


def realign_frames(d, frames=None):
    """Frames the driver put across a gap, moved onto the picture they mostly show, and a note.

    The driver places the frames from the strip's start at the film's frame pitch. When the strip was cut
    through a picture, the first frame then holds that cut-off picture plus the start of the next one, and
    the frames after it are shifted the same way until the driver catches up. Here every gap along the
    strip is found in the thumbnail; when at least three of them lie on one even spacing, a frame that
    holds one of those gaps whole, with more than 3% of its length of picture beyond it, is moved to lie
    between the gaps of the picture it overlaps most. Frames with no gap inside them are left as they are."""
    found = [tuple(int(v) for v in f) for f in (frames if frames is not None else d.frames)]
    cols = list(getattr(d, "column_addresses", None) or [])
    thumb = getattr(d, "thumbnail", None)
    if thumb is None or len(cols) < 8 or len(found) < 2:
        return None, ""
    m, even = _levels(thumb)
    ncols = len(m)
    if ncols != len(cols):
        return None, ""

    def col(address):
        return min(ncols - 1, max(0, bisect.bisect_left(cols, address)))

    spans = [(col(f[0]), col(f[2])) for f in found]
    length = float(np.median([c1 - c0 for c0, c1 in spans]))
    if length < 8:
        return None, ""
    lat = _lattice(_gap_runs(m, even, length), length)
    if lat is None:
        return None, ""
    pitch, at0, seen = lat
    width = int(round(np.median([b - a + 1 for a, b in seen.values()])))
    # the gaps on the spacing over the whole strip: the ones seen, the others where the spacing puts them
    n_lo = int(np.floor((0 - at0) / pitch)) - 1
    n_hi = int(np.ceil((ncols - at0) / pitch)) + 1
    gaps = {}
    for n in range(n_lo, n_hi + 1):
        if n in seen:
            gaps[n] = seen[n]
        else:
            mid = at0 + n * pitch
            a = int(round(mid - width / 2))
            gaps[n] = (a, a + width - 1)
    inner = [seen[n][0] - seen[n - 1][1] - 1 for n in seen if n - 1 in seen]
    picture = int(round(np.median(inner))) if inner else int(round(pitch - width))
    # the pictures between neighbouring gaps, in columns (first, last + 1)
    pictures = [(gaps[n][1] + 1, gaps[n + 1][0]) for n in range(n_lo, n_hi)]
    pictures = [(a, b) for a, b in pictures if b > 0 and a < ncols]

    def overlap(s, p):
        return max(0, min(s[1], p[1]) - max(s[0], p[0]))

    new, moved = list(found), []
    taken = set()
    for i, (c0, c1) in enumerate(spans):
        margin = max(2.0, 0.03 * length)       # the whole gap and more than this of the picture beyond it
        inside = [g for n, g in seen.items() if c0 + margin <= g[0] and g[1] <= c1 - margin]
        if not inside:
            continue
        best = max(range(len(pictures)), key=lambda k: overlap((c0, c1), pictures[k]))
        a, b = pictures[best]
        if overlap((c0, c1), (a, b)) < 0.5 * (b - a) or best in taken:
            continue
        f = found[i]
        start = cols[a] if a > 0 else min(f[0], cols[0])
        if a <= 0 and b - picture > 0:          # a picture cut by the strip's start
            start = cols[b - picture]
        end = cols[b] if b < ncols else max(f[2], cols[-1])
        if a < ncols and b >= ncols and a + picture < ncols:
            end = cols[a + picture]
        if end - start < 0.2 * (f[2] - f[0]):
            continue
        taken.add(best)
        new[i] = (int(start), f[1], int(end), f[3])
        moved.append(i)
    if not moved:
        return None, ""
    words = ", ".join(str(i + 1) for i in moved)
    return new, (f"frame{'s' if len(moved) > 1 else ''} {words} ran across a gap between pictures: "
                 f"moved onto {'their' if len(moved) > 1 else 'its'} own picture")


# -- frames laid out again: the driver's frames overlap one another -------------------------------------
# Seen on slide film (ORWOCHROM, a strip starting with a cut-off picture): the driver gave two frames on
# the same half picture, the next ones a third of a frame off, and none for the last picture.

GRID_SLACK = 0.05       # a gap may sit this share of a frame's length off the strip's even spacing
OVERLAP_WRONG = 0.10    # driver frames sharing more than this share of a frame's length are plainly wrong
DIP = 0.5               # a dark gap is at least this much (log2) darker than the picture on both sides
PART_KEPT = 1 / 3       # a picture cut by the strip's end gets a frame when this share of it is there


def _dark_dips(m, length):
    """Narrow dark bands across the film, as (first, last) columns: the black between two slides, darker
    than the picture on both sides by a clear step. Found by the steps, not by a level: the black is
    not equally dark along a strip (light from a bright picture spreads into it)."""
    n, most = len(m), max(4, int(0.1 * length))
    out, a = [], 1
    while a < n - 1:
        if m[a - 1] - m[a] < DIP:
            a += 1
            continue
        hit = None
        for b in range(a + 1, min(n - 1, a + most)):
            if m[b + 1] - m[b] >= DIP:
                hit = b
                break
        if hit is not None:
            inside = m[a:hit + 1]
            before = float(np.median(m[max(0, a - 3):a]))
            after = float(np.median(m[hit + 1:hit + 4]))
            if float(inside.max()) <= min(before, after) - DIP:
                out.append((a, hit))
                a = hit + 1
                continue
        a += 1
    return out


def _blank(m, even):
    """Columns with no film in them: the light past the strip's end (as bright as it gets and the same
    all the way across), and columns the scanner sent nothing for."""
    top = float(m.max())
    return ((m >= top - 0.4) & (even <= 0.3) & (top >= 11.0)) | (m <= 4.2)


def _grid(runs, length, m=None, blank=None):
    """The gaps that lie on one even spacing near `length` columns: (pitch, {number: (first, last)}) with
    at least two gaps on it, or None. Like _lattice, with more slack (old cameras space their pictures
    unevenly) and happy with two gaps (the driver's frame length says what the spacing must be near).
    A wide band counts for more than a thin one (a post or a tree trunk in a picture is a thin dark
    band too), and a place on the spacing where no band was seen still counts a little when the
    brightness steps clearly there (the black beside a dark picture)."""
    if len(runs) < 2:
        return None
    mids = np.array([(a + b) / 2 for a, b in runs])
    weight = np.array([min(b - a + 1, 6) / 6 for a, b in runs])
    tol = max(2.0, GRID_SLACK * length)
    n = len(m) if m is not None else 0
    step = np.abs(np.diff(m)) >= 0.7 if n else None
    if n and blank is not None:
        step &= ~(blank[1:] | blank[:-1])
    reach = int(tol / 2)
    near_step = None
    if n:                                       # per column: a clear step within half the slack
        near_step = np.convolve(step.astype(float), np.ones(2 * reach + 1), "same") > 0
    best = None
    for pitch in np.arange(0.93 * length, 1.05 * length + 0.01, 0.25):
        for anchor in mids:
            k = np.round((mids - anchor) / pitch)
            off = np.abs(mids - (anchor + k * pitch))
            ks = {}
            for i in np.nonzero(off <= tol)[0]:
                if int(k[i]) not in ks or off[i] < off[ks[int(k[i])]]:
                    ks[int(k[i])] = i
            if len(ks) < 2:
                continue
            score = float(sum(weight[i] for i in ks.values()))
            if n:
                j = int(np.ceil((reach + 1 - anchor) / pitch))
                while anchor + j * pitch < n - reach - 2:
                    if j not in ks and near_step[int(anchor + j * pitch)]:
                        score += 0.4
                    j += 1
            score = (round(score, 3), -float(sum(off[i] for i in ks.values())))
            if best is None or score > best[0]:
                best = (score, float(pitch), float(anchor), ks)
    if best is None:
        return None
    _, pitch, anchor, ks = best
    return pitch, anchor, {n: runs[i] for n, i in ks.items()}


def find_pictures(d, length=None):
    """The pictures along the strip as the thumbnail shows them: a list of (first, last + 1, whole)
    columns, in order, or None when the gaps cannot be told. `whole` is False for a picture cut by
    the strip's end. The gaps are the dark bands between slides and the clear ones between negatives;
    the ones not seen (a dark picture beside the black) are put where the spacing says, then onto the
    nearest clear step in brightness."""
    cols = list(getattr(d, "column_addresses", None) or [])
    thumb = getattr(d, "thumbnail", None)
    if thumb is None or len(cols) < 8:
        return None
    m, even = _levels(thumb)
    ncols = len(m)
    if ncols != len(cols):
        return None
    if length is None:
        frames = [tuple(int(v) for v in f) for f in d.frames]
        if not frames:
            return None
        length = float(np.median([bisect.bisect_left(cols, f[2]) - bisect.bisect_left(cols, f[0]) for f in frames]))
    if length < 8:
        return None
    blank = _blank(m, even)
    runs = sorted(set(_dark_dips(m, length)) | set(_gap_runs(m, even, length)))
    runs = [r for i, r in enumerate(runs) if i == 0 or r[0] > runs[i - 1][1]]     # the two ways found the same gap
    runs = [r for r in runs if not blank[r[0]:r[1] + 1].any()]
    g = _grid(runs, length, m, blank)
    if g is None:
        return None
    pitch, anchor, seen = g
    width = int(round(np.median([b - a + 1 for a, b in seen.values()])))
    tol = max(2.0, GRID_SLACK * length)
    n_lo = int(np.floor((0 - anchor) / pitch)) - 1
    n_hi = int(np.ceil((ncols - anchor) / pitch)) + 1
    gaps = {}
    for n in range(n_lo, n_hi + 1):
        if n in seen:
            gaps[n] = seen[n]
            continue
        # carried on from the nearest seen gap, so uneven spacing does not add up along the strip
        near = min(seen, key=lambda k: abs(k - n))
        mid = (seen[near][0] + seen[near][1]) / 2 + (n - near) * pitch
        a = int(round(mid - width / 2))
        lo, hi = max(1, int(mid - tol)), min(ncols - 1, int(mid + tol) + 1)
        if hi - lo >= 2:                        # onto the clearest step near there, when there is one
            step = m[lo:hi] - m[lo - 1:hi - 1]
            k = int(np.argmax(np.abs(step)))
            if abs(step[k]) >= 0.7 and not blank[max(0, lo + k - 1):lo + k + 1].any():
                a = lo + k - width if step[k] > 0 else lo + k
        gaps[n] = (a, a + width - 1)
    out = []
    for n in range(n_lo, n_hi):
        a, b = gaps[n][1] + 1, gaps[n + 1][0]
        full = b - a
        a, b = max(0, a), min(ncols, b)
        if b - a < 2:
            continue
        film = np.nonzero(~blank[a:b])[0]
        if film.size < PART_KEPT * full:
            continue
        a, b = a + int(film[0]), a + int(film[-1]) + 1
        out.append((a, b, b - a >= 0.9 * full))
    return out or None


def rebuild_frames(d, frames=None):
    """New frame windows, one per picture seen on the thumbnail, when the driver's frames are plainly
    wrong: two of them share more than a tenth of a frame. Returns (frames, note), or (None, "") when
    the driver's frames do not overlap or the pictures cannot be told from the thumbnail.

    The number of frames can change (a picture the driver gave no frame gets one; two frames on one
    picture become one). Each window keeps the driver's frame length and sits centred on its picture;
    a picture cut by the strip's end keeps its frame against the gap it has."""
    found = [tuple(int(v) for v in f) for f in (frames if frames is not None else d.frames)]
    cols = list(getattr(d, "column_addresses", None) or [])
    if len(found) < 2 or len(cols) < 8:
        return None, ""
    by_start = sorted(found)
    length_a = float(np.median([f[2] - f[0] for f in found]))
    if not any(a[2] - b[0] > OVERLAP_WRONG * length_a for a, b in zip(by_start, by_start[1:])):
        return None, ""
    pictures = find_pictures(d)
    if not pictures or len(pictures) < 2:
        return None, ""
    ncols = len(cols)
    step = (cols[-1] - cols[0]) / (ncols - 1)             # scanner addresses per thumbnail column
    lo, hi = cols[0], cols[-1]
    left = int(np.median([f[1] for f in found]))
    right = int(np.median([f[3] for f in found]))
    spare = max(0.0, length_a - float(np.median([(b - a) * step for a, b, _ in pictures]))) / 2

    def address(c):                              # a column (it may fall between two) as a scanner address
        return float(np.interp(c, np.arange(ncols), cols))

    new = []
    for k, (a, b, whole) in enumerate(pictures):
        if whole:
            mid = (address(a) + address(b)) / 2
            top, bottom = mid - length_a / 2, mid + length_a / 2
        elif k == 0:                             # cut by the strip's start: against the gap after it
            bottom = address(b) + spare
            top = bottom - length_a
        else:                                    # cut by the strip's end: against the gap before it
            top = address(a) - spare
            bottom = top + length_a
        top, bottom = max(lo, int(round(top))), min(hi, int(round(bottom)))
        if bottom - top >= PART_KEPT * length_a:
            new.append((top, left, bottom, right))
    if len(new) < 2 or new == found:
        return None, ""
    was, now = len(found), len(new)
    count = f"{now} frames instead of {was}" if now != was else f"{now} frames"
    return new, (f"the scanner's frames overlapped one another, so the frames were laid out again from the "
                 f"gaps between the pictures: {count}")


# -- frames a few percent off their pictures: put in the middle between the gaps ------------------------
# Seen on negatives (FUJI S-400): the driver's frames do not overlap much, but one ends before its
# picture does and another starts 6% late, so each shows a slice of its neighbour.

OFF_LEAST = 0.025       # a frame less than this share of its length off the middle of its picture stays
OFF_MOST = 0.2          # one further off than this is not a small slip: left to the other rules
GAPS_AGREE = 0.03       # the two gaps beside a picture must put its middle within this share of a frame


def recentre_frames(d, frames=None):
    """Frames that sit a little off their pictures, moved to the middle between the gaps beside them.

    The gaps are taken from the thumbnail as either the clear bands between negatives or the dark ones
    between slides, whichever lie on the better even spacing (at least three of them). A frame moves
    only when a gap right beside its picture was really seen (both, when both were seen, must agree),
    by between 2.5% and 20% of its length; it keeps its length. Returns (frames, note) or (None, "")."""
    found = [tuple(int(v) for v in f) for f in (frames if frames is not None else d.frames)]
    cols = list(getattr(d, "column_addresses", None) or [])
    thumb = getattr(d, "thumbnail", None)
    if thumb is None or len(cols) < 8 or len(found) < 2:
        return None, ""
    m, even = _levels(thumb)
    ncols = len(m)
    if ncols != len(cols):
        return None, ""
    at = np.arange(ncols)

    def col(address):                            # a scanner address as a column (between two when it is)
        return float(np.interp(address, cols, at))

    spans = [(col(f[0]), col(f[2])) for f in found]
    length = float(np.median([b - a for a, b in spans]))
    if length < 8:
        return None, ""
    best = None
    for runs in (_gap_runs(m, even, length), _dark_dips(m, length)):
        runs = [r for r in runs if r[0] > 0.04 * length and r[1] < ncols - 0.04 * length]   # not the strip's own ends
        g = _grid(runs, length)
        if g is not None and len(g[2]) >= 3 and (best is None or len(g[2]) > len(best[2])):
            best = g
    if best is None:
        return None, ""
    pitch, anchor, seen = best
    mids = {n: (a + b) / 2 for n, (a, b) in seen.items()}
    steps = [mids[n + 1] - mids[n] for n in mids if n + 1 in mids]
    if steps:
        pitch = float(np.median(steps))
    new, moved, cells = list(found), [], {}
    for i, (c0, c1) in enumerate(spans):
        centre = (c0 + c1) / 2
        n = int(np.floor((centre - anchor) / pitch))          # the picture between gap n and gap n + 1
        guesses = ([mids[n] + pitch / 2] if n in mids else []) + ([mids[n + 1] - pitch / 2] if n + 1 in mids else [])
        if not guesses or max(guesses) - min(guesses) > GAPS_AGREE * length:
            continue
        cells.setdefault(n, []).append(i)
        off = float(np.mean(guesses)) - centre
        if not OFF_LEAST * length < abs(off) <= OFF_MOST * length:
            continue
        f = found[i]
        move = int(round(off * (f[2] - f[0]) / (c1 - c0)))
        move = max(cols[0] - f[0], min(cols[-1] - f[2], move))
        if move:
            new[i] = (f[0] + move, f[1], f[2] + move, f[3])
            moved.append((i, off / length))
    moved = [(i, s) for i, s in moved if not any(len(v) > 1 and i in v for v in cells.values())]   # two frames on one picture: not this rule's
    if not moved:
        return None, ""
    new = [new[i] if any(i == k for k, _ in moved) else found[i] for i in range(len(found))]
    words = ", ".join(f"{i + 1} ({s:+.0%})" for i, s in moved)
    return new, (f"frame{'s' if len(moved) > 1 else ''} {words} sat off the picture: moved to the middle between the gaps")
