"""Draws invented pictures to try the pass that looks at pictures, with an answer sheet. Needs Pillow, which organize-me itself does not.

    python3 examples/invented/draw.py FOLDER        # FOLDER/files and FOLDER/truth.jsonl

Trips by the sea, scanned letters, children's drawings, screenshots, and a heap in which web graphics lie among a few birthday pictures.
The names of the files say nothing. Each picture holds one word that no other has, so a mix-up between pictures shows. They are drawings:
how well a model knows real photos, this can't tell.
"""
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

WORDS = """anchor basil candle dahlia ember fennel garnet hazel indigo juniper kettle lantern maple nectar olive pepper quartz raven saffron thistle umber velvet willow
yarrow zephyr acorn bramble clover drift elder feather ginger heron ivory jasmine kelp lichen meadow nutmeg orchid pebble quill rowan sorrel tansy violet walnut amber
birch cedar daisy fern glacier harbor iris jade kiwi lotus mint nettle opal plum rosemary slate tulip vanilla wren cobalt denim flint granite hollow""".split()


def font(size):
    return ImageFont.load_default(size)


def sea(pick, word):
    """A bay with hills, soft and grainy like a photo, and a boat with its name."""
    w, h = 1600, 1200
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        k = y / h
        d.line((0, y, w, y), fill=(int(120 + 90 * k), int(160 + 60 * k), 225) if k < 0.55 else (int(40 + 40 * k), int(80 + 50 * k), int(110 + 30 * k)))
    for tone in (110, 85, 60):
        x, points = 0, [(0, 660)]
        while x < w:
            points.append((x, pick.randrange(380, 600)))
            x += pick.randrange(120, 300)
        d.polygon(points + [(w, 660)], fill=(tone, tone + 30, tone))
    im = im.filter(ImageFilter.GaussianBlur(3))
    d, x, y = ImageDraw.Draw(im), pick.randrange(300, 900), pick.randrange(760, 900)
    d.polygon([(x, y), (x + 460, y), (x + 390, y + 130), (x + 70, y + 130)], fill=(235, 235, 230))
    d.line((x + 230, y, x + 230, y - 260), fill=(90, 60, 40), width=10)
    d.polygon([(x + 240, y - 250), (x + 240, y - 20), (x + 400, y - 20)], fill=(200, 60, 50))
    d.text((x + 100, y + 25), word.upper(), fill=(20, 40, 90), font=font(70))
    return Image.blend(im, Image.effect_noise((w, h), 60).convert("RGB"), 0.08)


def letter(pick, word):
    im = Image.new("RGB", (1240, 1754), (248, 244, 232))
    d = ImageDraw.Draw(im)
    lines = ["12 March %d" % pick.randrange(1995, 2009), "", "Dear Nell,", "", "thank you for the %s you sent." % word, "The lake is still frozen and the", "children skate every afternoon.", "Come and see us at Easter.", "", "Love, Agnes"]
    for n, line in enumerate(lines):
        d.text((130, 180 + n * 95), line, fill=(40, 40, 90), font=font(64))
    return im.rotate(pick.uniform(-1.5, 1.5), fillcolor=(120, 120, 120))


def crayon(pick, word):
    im = Image.new("RGB", (1400, 1000), "white")
    d = ImageDraw.Draw(im)
    color = lambda: tuple(pick.randrange(20, 230) for _ in range(3))  # noqa: E731
    d.polygon([(300, 450), (520, 250), (740, 450)], outline=color(), width=14)
    d.rectangle((330, 450, 710, 800), outline=color(), width=14)
    d.ellipse((1050, 80, 1250, 280), outline=(240, 180, 20), width=20)
    for x in (900, 1050):
        c = color()
        d.ellipse((x - 45, 480, x + 45, 570), outline=c, width=12)
        d.line((x, 570, x, 720), fill=c, width=12)
        d.line((x - 70, 630, x + 70, 630), fill=c, width=12)
        d.line((x, 720, x - 50, 810), fill=c, width=12)
        d.line((x, 720, x + 50, 810), fill=c, width=12)
    d.text((80, 850), "WREN AGE %d   %s" % (pick.randrange(4, 8), word.upper()), fill=color(), font=font(90))
    return im


def screen(pick, word):
    im = Image.new("RGB", (1440, 900), (52, 92, 130))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1440, 28), fill=(235, 235, 235))
    d.text((20, 4), "Finder   File   Edit   View   Window   Help", fill="black", font=font(18))
    d.rectangle((160, 110, 1240, 800), fill="white")
    d.rectangle((160, 110, 1240, 160), fill=(214, 214, 214))
    for k, c in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        d.ellipse((180 + k * 30, 125, 200 + k * 30, 145), fill=c)
    d.text((560, 120), "%s settings" % word, fill="black", font=font(28))
    for n in range(7):
        d.rectangle((220, 220 + n * 75, 250, 250 + n * 75), outline="gray", width=3)
        d.text((280, 218 + n * 75), "Option %d for %s" % (n + 1, word), fill=(60, 60, 60), font=font(30))
    return im


def banner(pick, word):
    im = Image.new("RGB", (728, 300), tuple(pick.randrange(256) for _ in range(3)))
    d = ImageDraw.Draw(im)
    d.text((30, 30), "%s DEALS" % word.upper(), fill="white", font=font(72), stroke_width=3, stroke_fill="black")
    d.text((30, 130), "%d%% OFF TODAY ONLY" % pick.choice((20, 30, 50, 70)), fill="yellow", font=font(48), stroke_width=2, stroke_fill="black")
    d.rounded_rectangle((480, 210, 700, 275), 20, fill=(230, 60, 30))
    d.text((505, 222), "SHOP NOW", fill="white", font=font(36))
    return im


def cake(pick, word):
    im = Image.new("RGB", (1200, 900), (150 + pick.randrange(60), 110, 90)).filter(ImageFilter.GaussianBlur(2))
    d = ImageDraw.Draw(im)
    d.ellipse((150, 640, 1050, 860), fill=(240, 240, 240))
    d.rectangle((280, 420, 920, 720), fill=(110, 60, 35))
    d.ellipse((280, 350, 920, 490), fill=(250, 235, 240))
    for n in range(pick.randrange(4, 9)):
        x = 350 + n * 65
        d.rectangle((x, 260, x + 16, 400), fill=tuple(pick.randrange(100, 256) for _ in range(3)))
        d.ellipse((x - 4, 215, x + 20, 262), fill=(255, 190, 40))
    d.text((330, 530), "HAPPY BIRTHDAY", fill="white", font=font(66))
    d.text((480, 610), word.upper(), fill="white", font=font(60))
    return Image.blend(im, Image.effect_noise(im.size, 60).convert("RGB"), 0.08)


KINDS = {"sea": (sea, "here", "photo"), "letter": (letter, "here", "scan"), "crayon": (crayon, "here", "drawing"), "screen": (screen, "here", "screenshot"),
         "banner": (banner, "elsewhere", "web graphic"), "cake": (cake, "here", "photo")}


def make(folder, seed=4):
    pick, folder, truth = random.Random(seed), Path(folder), []
    words = iter(pick.sample(WORDS, len(WORDS)))
    plan = [("Skye 2009/IMG_%04d.jpg", "sea", 14), ("old scans/scan%04d.png", "letter", 10), ("from the fridge/%04d.jpg", "crayon", 8), ("desk/Bild %d.png", "screen", 8)]
    plan += [("flat/%05d.jpg", kind, 1) for kind in pick.sample(["banner"] * 20 + ["cake"] * 4, 24)]
    for n, (name, kind, count) in enumerate(plan):
        for k in range(count):
            word, path = next(words), name % (1200 + n * 37 + k)
            draw, home, type = KINDS[kind]
            (folder / "files" / path).parent.mkdir(parents=True, exist_ok=True)
            draw(pick, word).save(folder / "files" / path)
            truth.append({"path": path, "home": home, "type": type, "kind": kind, "word": word})
    (folder / "truth.jsonl").write_text("\n".join(map(json.dumps, truth)) + "\n", "utf-8")


if __name__ == "__main__":
    make(sys.argv[1])
