"""Draw the test images used by tests/test_colour_reader.py.

These are generated, not photographs. They exist to push the colour reader at
the cases that matter: fruit sitting in a brown woven basket, unripe fruit,
fruit that is actually rotting, an empty basket, and a frame shot in poor
light. Run this file to rebuild them into static/testdata.
"""
from PIL import Image, ImageDraw, ImageFilter
import math
import pathlib
import random

W, H = 800, 600
OUT = pathlib.Path(__file__).resolve().parents[1] / "static" / "testdata"


def grass(d, rng):
    """Out of focus lawn. Smooth, so the texture test does not remove it, and
    green, so a naive hue range counts it as unripe fruit. A real photo of
    ripe tomatoes on grass used to read as Pink, 53% turned red."""
    for y in range(0, H, 6):
        for x in range(0, W, 6):
            d.ellipse([x, y, x + 9, y + 9],
                      fill=(rng.randint(60, 105), rng.randint(120, 170), rng.randint(40, 80)))


def weave(d, rng):
    for y in range(0, H, 18):
        for x in range(0, W, 34):
            off = 17 if (y // 18) % 2 else 0
            d.rounded_rectangle([x + off, y, x + off + 30, y + 15], 5,
                                fill=(rng.randint(118, 152), rng.randint(78, 104), rng.randint(40, 62)))


def sphere(d, cx, cy, r, base):
    for i in range(r, 0, -1):
        k = i / r
        f = 0.45 + 0.55 * (1 - k)
        d.ellipse([cx - i, cy - i * 0.92, cx + i, cy + i * 0.92],
                  fill=tuple(min(255, int(c * f + 255 * 0.10 * (1 - k))) for c in base))
    d.ellipse([cx - r * 0.38, cy - r * 0.62, cx - r * 0.08, cy - r * 0.34], fill=(255, 240, 230))


def calyx(d, cx, cy, r):
    for a in range(5):
        th = a * 72 * math.pi / 180
        d.polygon([(cx, cy - r * 0.86),
                   (cx + math.cos(th) * r * 0.5, cy - r * 0.86 + math.sin(th) * r * 0.3),
                   (cx + math.cos(th + 1.2) * r * 0.45, cy - r * 0.86 + math.sin(th + 1.2) * r * 0.28)],
                  fill=(46, 96, 42))


def build(name, reds, oranges, greens, rot=0, dim=1.0, fruit=True, seed=7,
          background="weave", inset=0):
    rng = random.Random(seed)
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    if background == "grass":
        grass(d, rng)
        # the basket sits in the middle, lawn shows all round the edge
        d.ellipse([W * 0.16, H * 0.12, W * 0.84, H * 0.95], fill=(173, 140, 92))
        weave_box = True
    else:
        weave(d, rng)
        weave_box = False
    spots = []
    if fruit:
        mx, my = (160, 150) if weave_box else (90, 90)
        spots = [(rng.randint(mx, W - mx), rng.randint(my, H - my))
                 for _ in range(reds + oranges + greens)]
        cols = [(198, 38, 28)] * reds + [(222, 120, 40)] * oranges + [(104, 150, 54)] * greens
        rng.shuffle(cols)
        for (cx, cy), c in zip(spots, cols):
            r = rng.randint(52, 76)
            sphere(d, cx, cy, r, c)
            calyx(d, cx, cy, r)
        for cx, cy in spots[:rot]:
            rr = rng.randint(30, 46)
            d.ellipse([cx - rr, cy - rr * 0.8, cx + rr, cy + rr * 0.8], fill=(48, 30, 22))
            d.ellipse([cx - rr * 0.6, cy - rr * 0.5, cx + rr * 0.3, cy + rr * 0.4], fill=(38, 24, 18))
    im = im.filter(ImageFilter.GaussianBlur(0.9))
    if dim < 1.0:
        im = Image.eval(im, lambda v: int(v * dim))
    OUT.mkdir(parents=True, exist_ok=True)
    im.save(OUT / f"{name}.jpg", quality=88)
    print("wrote", name)


if __name__ == "__main__":
    build("ripe_in_basket", 22, 3, 1)
    build("green_in_basket", 0, 1, 20)
    build("mixed_turning", 7, 9, 8)
    build("overripe_spots", 22, 0, 0, rot=16, seed=11)
    build("basket_only", 0, 0, 0, fruit=False)
    build("dim_light", 20, 3, 1, dim=0.42)
    build("ripe_on_grass", 14, 2, 0, background="grass", seed=23)
