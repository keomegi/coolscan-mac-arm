"""Draws the app's two icons. Settings > Appearance > App icon chooses between them.
    mac/AppIcon.icns          "Film strip to photo": an orange negative strip whose last frame is a colour picture
    mac/AppIconClassic.icns   "Light beam": an orange negative strip being read by the scanner's light
Only needed to change an icon; the .icns files are kept in git. Needs Pillow:  pip install pillow
    python mac/make_icon.py            draws both
    python mac/make_icon.py strip      only the first    (or: classic)"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

S = 1024
HERE = Path(__file__).resolve().parent


def squircle_mask(size, inset, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((inset, inset, size - inset, size - inset), radius, fill=255)
    return m


def vertical_gradient(size, top, bottom):
    g = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / (size - 1)
        g.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return g.resize((size, size))


def draw_classic():
    inset, radius = 100, 185
    mask = squircle_mask(S, inset, radius)
    bg = vertical_gradient(S, (52, 60, 76), (16, 19, 26))
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # drop shadow under the tile
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(18)).point(lambda v: v * 0.45))
    icon.alpha_composite(shadow, (0, 12))
    tile = bg.convert("RGBA")
    tile.putalpha(mask)
    icon.alpha_composite(tile)

    # the film strip, drawn flat then turned a little
    strip = Image.new("RGBA", (1300, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(strip)
    d.rectangle((0, 0, 1300, 420), fill=(214, 120, 52, 255))            # orange negative base
    for x in range(-10, 1300, 64):                                          # sprocket holes
        d.rounded_rectangle((x, 22, x + 34, 58), 7, fill=(20, 22, 28, 255))
        d.rounded_rectangle((x, 362, x + 34, 398), 7, fill=(20, 22, 28, 255))
    for i, x in enumerate(range(40, 1300, 330)):                            # frames
        d.rounded_rectangle((x, 82, x + 300, 338), 14, fill=(122, 62, 30, 255))
        # a little negative landscape in each frame: a sun and hills, colours inverted
        d.ellipse((x + 180, 110, x + 250, 180), fill=(70, 150, 220, 255))
        d.polygon([(x, 338), (x + 90, 230), (x + 170, 300), (x + 240, 210), (x + 300, 280), (x + 300, 338)],
                  fill=(60, 110, 150, 255))
    strip = strip.rotate(-14, resample=Image.BICUBIC, expand=True)
    sx = (S - strip.width) // 2
    sy = (S - strip.height) // 2 + 30
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    layer.alpha_composite(strip, (sx, sy))

    # the scanner's light: a bright band across the strip, with a soft glow
    beam = Image.new("L", (S, S), 0)
    ImageDraw.Draw(beam).rectangle((502, 0, 522, S), fill=255)
    glow = beam.filter(ImageFilter.GaussianBlur(30)).point(lambda v: min(255, v * 3))
    light = Image.new("RGBA", (S, S), (255, 244, 220, 0))
    light.putalpha(ImageChops.add(glow.point(lambda v: v * 0.55), beam.point(lambda v: v * 0.85)))

    inner = squircle_mask(S, inset, radius)
    for part in (layer, light):
        a = ImageChops.multiply(part.getchannel("A"), inner)
        part.putalpha(a)
        icon.alpha_composite(part)

    # a thin rim so it reads on a dark Dock
    rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((inset, inset, S - inset, S - inset), radius,
                                          outline=(255, 255, 255, 40), width=4)
    icon.alpha_composite(rim)
    return icon


# ---- "Film strip to photo" ----

ORANGE = (224, 128, 54)        # the orange mask of colour negative film
ORANGE_DARK = (150, 74, 30)    # a frame on it: the picture, still negative
HOLE = (27, 24, 26)


def _scene(w, h, colours):
    """A small landscape (sky, sun, two hills) w x h in the given colours."""
    sky_top, sky_low, sun, far, near = colours
    im = vertical_gradient(max(w, h), sky_top, sky_low).resize((w, h)).convert("RGBA")
    d = ImageDraw.Draw(im)
    r = int(h * 0.15)
    cx, cy = int(w * 0.70), int(h * 0.30)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=sun)
    d.polygon([(0, h), (0, int(h * 0.66)), (int(w * 0.30), int(h * 0.42)), (int(w * 0.52), int(h * 0.64)),
               (int(w * 0.74), int(h * 0.50)), (w, int(h * 0.72)), (w, h)], fill=far)
    d.polygon([(0, h), (0, int(h * 0.84)), (int(w * 0.36), int(h * 0.70)), (int(w * 0.66), int(h * 0.86)),
               (w, int(h * 0.76)), (w, h)], fill=near)
    return im


# the same picture twice: as it is on the negative (orange mask, tones turned round) and developed
NEGATIVE = ((116, 52, 24), (146, 72, 32), (58, 60, 104), (190, 98, 62), (236, 150, 96))
POSITIVE = ((58, 150, 232), (170, 218, 250), (255, 208, 64), (62, 158, 104), (30, 112, 76))


def _rounded(im, radius):
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius, fill=255)
    im.putalpha(m)
    return im


def draw_strip(simple=False):
    """simple: the drawing for the smallest sizes (16 and 32 points): one negative frame and the picture."""
    K = 2                                   # drawn at twice the size, then made smaller: smooth edges
    Z = S * K
    inset, radius = 100 * K, 185 * K
    mask = squircle_mask(Z, inset, radius)
    icon = Image.new("RGBA", (Z, Z), (0, 0, 0, 0))

    shadow = Image.new("RGBA", (Z, Z), (0, 0, 0, 0))
    shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(18 * K)).point(lambda v: v * 0.45))
    icon.alpha_composite(shadow, (0, 12 * K))
    tile = vertical_gradient(Z, (250, 244, 232), (226, 214, 196)).convert("RGBA")   # warm paper
    tile.putalpha(mask)
    icon.alpha_composite(tile)

    # the strip, drawn flat: it comes in from the left edge and ends after its last frame
    fw, fh = (430 * K, 330 * K) if simple else (300 * K, 232 * K)     # a frame
    edge = (int(fh * 0.27))                                           # the band with the holes, top and bottom
    gap = 26 * K                                                      # between frames
    n = 2 if simple else 3
    sh = fh + 2 * edge
    sw = n * (fw + gap) + 300 * K                                      # the extra runs off the tile at the left
    strip = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(strip)
    d.rounded_rectangle((0, 0, sw - 1, sh - 1), 16 * K, fill=ORANGE + (255,))
    hole_w, hole_h = int(edge * 0.50), int(edge * 0.50)
    step = int(hole_w * 2.0)
    for x in range(sw - step + (step - hole_w) // 2 - 6 * K, -hole_w, -step):
        for y in ((edge - hole_h) // 2, sh - (edge + hole_h) // 2):
            d.rounded_rectangle((x, y, x + hole_w, y + hole_h), int(hole_w * 0.22), fill=HOLE + (255,))
    xs = [sw - (i + 1) * (fw + gap) for i in range(n + 1)]             # frames from the right end leftwards
    for x in xs[1:]:
        strip.alpha_composite(_rounded(_scene(fw, fh, NEGATIVE), 12 * K), (x, edge))
    # the last frame is the finished picture: a little larger than its place, with a white edge like a print
    grow = int(fh * 0.10)
    border = int(fh * 0.045)
    pw, ph = fw + 2 * grow, fh + 2 * grow
    photo = Image.new("RGBA", (pw, ph), (255, 255, 255, 255))
    photo.alpha_composite(_scene(pw - 2 * border, ph - 2 * border, POSITIVE), (border, border))
    photo = _rounded(photo, 14 * K)
    px, py = xs[0] - grow, edge - grow
    pad = 60 * K
    big = Image.new("RGBA", (sw + 2 * pad, sh + 2 * pad), (0, 0, 0, 0))
    big.alpha_composite(strip, (pad, pad))
    ps = Image.new("RGBA", big.size, (0, 0, 0, 0))                     # the print's shadow on the strip
    sm = Image.new("L", big.size, 0)
    ImageDraw.Draw(sm).rounded_rectangle((pad + px, pad + py + 8 * K, pad + px + pw, pad + py + ph + 8 * K), 14 * K, fill=150)
    ps.putalpha(sm.filter(ImageFilter.GaussianBlur(12 * K)))
    big.alpha_composite(ps)
    big.alpha_composite(photo, (pad + px, pad + py))

    angle = -10
    turned = big.rotate(angle, resample=Image.BICUBIC, expand=True)
    # put the middle of the print a little right of the tile's middle, so strip and print both show
    cx, cy = pad + px + pw / 2 - big.width / 2, pad + py + ph / 2 - big.height / 2
    a = math.radians(-angle)
    rx, ry = cx * math.cos(a) - cy * math.sin(a), cx * math.sin(a) + cy * math.cos(a)
    want_x, want_y = Z * (0.60 if simple else 0.635), Z * (0.545 if simple else 0.56)
    ox, oy = int(want_x - rx - turned.width / 2), int(want_y - ry - turned.height / 2)

    layer = Image.new("RGBA", (Z, Z), (0, 0, 0, 0))
    under = Image.new("RGBA", (Z, Z), (0, 0, 0, 0))                    # the strip's soft shadow on the paper
    sa = Image.new("L", (Z, Z), 0)
    sa.paste(turned.getchannel("A").point(lambda v: v * 0.35), (ox, oy + 14 * K))
    under.putalpha(ImageChops.multiply(sa.filter(ImageFilter.GaussianBlur(16 * K)), mask))
    icon.alpha_composite(under)
    layer.alpha_composite(turned, (max(ox, 0), max(oy, 0)), (max(-ox, 0), max(-oy, 0)))
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    icon.alpha_composite(layer)

    rim = Image.new("RGBA", (Z, Z), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((inset, inset, Z - inset, Z - inset), radius,
                                          outline=(90, 60, 30, 46), width=3 * K)
    icon.alpha_composite(rim)
    return icon.resize((S, S), Image.LANCZOS)


SIZES = [(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)]

if __name__ == "__main__":
    which = sys.argv[1:] or ["strip", "classic"]
    if "strip" in which:
        small = draw_strip(simple=True)          # 16 and 32 points (and their Retina sizes) get the simpler drawing
        draw_strip().save(HERE / "AppIcon.icns", sizes=SIZES,
                          append_images=[small.resize((n, n), Image.LANCZOS) for n in (16, 32, 64)])
        print("wrote", HERE / "AppIcon.icns")
    if "classic" in which:
        draw_classic().save(HERE / "AppIconClassic.icns", sizes=SIZES)
        print("wrote", HERE / "AppIconClassic.icns")
