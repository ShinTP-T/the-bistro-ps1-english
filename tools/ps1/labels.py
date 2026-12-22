"""English lettering in the game's pictures: clears the old lettering and writes in the colours of the picture's own palette. Needs Pillow, numpy.

usage: labels.py left <labels.txt>                 pictures that equal or nearly equal a finished one, but have no steps yet
       labels.py <labels.txt> <out folder> [name of a canvas]     changed pieces for build.py --pictures, and a PNG of every canvas to look at
       labels.py show <out.png> <scale> <piece> [piece@x,y ...] [clut=n]   e.g. show a.png 3 DATA/SET_MENU.BIN#40 DATA/SET_MENU.BIN#41@256,0

labels.txt, one step a line (x y w h in pixels of the canvas):
  @ <piece> [piece@x,y ...] [clut=n]          starts a canvas of one or more pieces; clut = palette used for looking and for finding colours
  @ <canvas> | <canvas> | ...                 the same steps for several canvases (a picture that the game keeps in several files)
  clear x y w h flat|row|disc|ink[=rrggbb,distance]|heal[=rrggbb,distance ...]|from=dx,dy|<rrggbb>
      flat = commonest colour on the edge; row = each row like its left edge; ink = only the letters (bright, or like the given colour, with
      their outline) are filled from the ground beside them; heal = the letters of these colours (without colours: the whole rectangle)
      are filled with a smooth passage from the ground around them, for photos and paintings; from = copy the ground from an offset
  text x y l|c|r font colour[/outline] words   fonts: s, b = our 12-row font, normal and bold; @sans16b, @serif16, @round22 ... = our own collection (fonts.py list),
      with kerning; otherwise a letter and a size:
      n N = Noto Sans, bold; o O = Open Sans condensed light, bold; g G = Georgia-like serif (PT Serif), bold; i I = its italics. y = top of the capitals
      ground = the picture behind the letters, found by comparing pages that share it: needs the step "ground" before it
      disc = the round or oval middle of the rectangle gets palette number 0 (see-through)
  stamp x y degrees font colour>colour words   turned lettering around the point x, y; the colour runs from the top to the bottom
  fit x y w h font colour[>colour][/outline] words     lettering stretched to the rectangle
  quad x,y,x,y,x,y,x,y ground|- font colour words|-    lettering stretched into any four-sided shape, for signs and papers seen at an angle:
      corners at the top left, top right, bottom right and bottom left of the words; ground = colour that fills the shape first
  arc x y rise font colour[/outline] words             lettering along a bow, x = middle, y = top of the capitals there; the ends lie rise lower
  ground <word> <word> <word> ...            the same canvas with the first word replaced by each of the others gives the common ground
  copy x y w h tox toy
  clut n                                      the next steps use palette n
Colours: rrggbb, the nearest colour of the palette is taken; #n = palette number n."""
import hashlib
import struct
import sys
from functools import cache
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import disc  # noqa: E402
import font  # noqa: E402
import fonts  # noqa: E402
import formats  # noqa: E402

FONTS = {"n": "NotoSans-Regular.ttf", "N": "NotoSans-Bold.ttf", "o": "OpenSansCondensed-Light.ttf", "O": "OpenSansCondensed-Bold.ttf",
         "g": "PTSerif-Regular.ttf", "G": "PTSerif-Bold.ttf", "R": "RobotoCondensed-Bold.ttf", "r": "RobotoCondensed-Regular.ttf",
         "i": "PTSerif-Italic.ttf", "I": "PTSerif-BoldItalic.ttf"}


class Tim:
    def __init__(self, data):
        self.data = bytearray(data)
        flag, p, self.cluts = struct.unpack_from("<I", data, 4)[0], 8, []
        self.bits = {0: 4, 1: 8}[flag & 7]
        if flag & 8:
            n, _, _, w, h = struct.unpack_from("<I4H", data, p)
            v = struct.unpack_from(f"<{w * h}H", data, p + 12)
            step = 16 if self.bits == 4 else 256
            self.cluts = [v[i:i + step] for i in range(0, w * h - step + 1, step)]
            p += n
        _, _, _, w, self.h = struct.unpack_from("<I4H", data, p)
        self.at, self.w = p + 12, w * 16 // self.bits
        raw = np.frombuffer(bytes(data[self.at:self.at + w * 2 * self.h]), np.uint8)
        if self.bits == 4:
            raw = np.stack([raw & 15, raw >> 4], 1)
        self.px = raw.reshape(self.h, self.w).copy()

    def bytes(self):
        px = self.px.reshape(-1)
        if self.bits == 4:
            px = px[0::2] | px[1::2] << 4
        self.data[self.at:self.at + len(px)] = px.astype(np.uint8).tobytes()
        return bytes(self.data)


def rgb(v):
    return [(v & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v >> 10 & 31) * 255 // 31]


class Canvas:
    def __init__(self, d, words):
        self.clut = next((int(w[5:]) for w in words if w.startswith("clut=")), 0)
        self.parts = []
        for w in (w for w in words if not w.startswith("clut=")):
            name, _, at = w.partition("@")
            x, y = map(int, at.split(",")) if at else (0, 0)
            old = formats.piece(d, name)
            self.parts.append((name, x, y, Tim(old), old))
        self.w, self.h = max(x + t.w for _, x, _, t, _ in self.parts), max(y + t.h for _, _, y, t, _ in self.parts)
        self.rgb = np.zeros((self.h, self.w, 3), int)          # colours; changed places are put back into the pieces in the end
        self.keep = np.full((self.h, self.w), -1)              # palette number where it is known
        for _, x, y, t, _ in self.parts:
            pal = np.array([rgb(v) for v in t.cluts[min(self.clut, len(t.cluts) - 1)]] if t.cluts else [[i * 16] * 3 for i in range(16)])
            self.rgb[y:y + t.h, x:x + t.w] = pal[t.px]
            self.keep[y:y + t.h, x:x + t.w] = t.px
        self.old = self.keep.copy()

    def use(self, n):
        if (self.keep < 0).any():
            raise SystemExit("labels: a palette can only be changed while every colour is a palette colour (12-row font)")
        self.clut = n
        for _, x, y, t, _ in self.parts:
            pal = np.array([rgb(v) for v in t.cluts[min(n, len(t.cluts) - 1)]])
            self.rgb[y:y + t.h, x:x + t.w] = pal[self.keep[y:y + t.h, x:x + t.w]]

    def clear(self, x, y, w, h, how):
        a, k = self.rgb[y:y + h, x:x + w], self.keep[y:y + h, x:x + w]
        if how.startswith("from="):
            dx, dy = map(int, how[5:].split(","))
            a[:], k[:] = self.rgb[y + dy:y + dy + h, x + dx:x + dx + w].copy(), self.keep[y + dy:y + dy + h, x + dx:x + dx + w].copy()
        elif how == "flat":
            edge = np.concatenate([k[0], k[-1], k[:, 0], k[:, -1]])
            v = np.bincount(edge).argmax()
            a[:], k[:] = a[k == v][0], v
        elif how == "ground":
            back = self.back[y:y + h, x:x + w]
            m = np.pad((a - back).sum(2) > 60, 2)                       # the letters with two pixels around them
            m = np.max([np.roll(np.roll(m, dy, 0), dx, 1) for dy in range(-2, 3) for dx in range(-2, 3)], 0)[2:-2, 2:-2]
            shade = np.median((a - back)[~m], 0) if (~m).any() else 0   # this page may be a little darker
            a[m], k[m] = np.clip(back + shade, 0, 255)[m], -1
        elif how == "disc":
            j, i = np.mgrid[:h, :w]
            m = ((j - (h - 1) / 2) / (h / 2)) ** 2 + ((i - (w - 1) / 2) / (w / 2)) ** 2 <= 1
            a[m], k[m] = self.palette(x, y)[0][0], 0
        elif how == "row":
            a[:], k[:] = a[:, :1].copy(), k[:, :1].copy()
        elif how.startswith("heal"):
            m = np.zeros(a.shape[:2], bool)
            q = how[5:].split(",") if "=" in how else []
            for c, dist in zip(q[::2], q[1::2]):
                m |= np.abs(a - np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)])).max(2) <= int(dist)
            m = np.pad(m, 1) if q else np.pad(np.ones((h, w), bool), 1)
            if q:
                m = np.max([np.roll(np.roll(m, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1)], 0)
            m[0] = m[-1] = m[:, 0] = m[:, -1] = False                    # the pixels around the rectangle stay
            v = np.pad(self.rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")[y:y + h + 2, x:x + w + 2].astype(float)
            v[m] = v[~m].mean(0)
            for _ in range(400):
                v[m] = ((np.roll(v, 1, 0) + np.roll(v, -1, 0) + np.roll(v, 1, 1) + np.roll(v, -1, 1)) / 4)[m]
            m = m[1:-1, 1:-1]
            a[m], k[m] = v[1:-1, 1:-1][m], -1
        elif how.startswith("ink"):
            lum = a.sum(2)
            if "=" in how:
                c, dist = how[4:].split(",")
                ink = np.abs(a - np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)])).max(2) <= int(dist)
            else:
                ink = lum > np.median(lum) + 110
            m = ink.copy()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    m |= np.roll(np.roll(ink, dy, 0), dx, 1)
            rnd = np.random.default_rng(1)
            for j in range(h):
                good = np.flatnonzero(~m[j])
                if not len(good):
                    good, src = np.arange(w), max(j - 1, 0)
                else:
                    src = j
                for i in np.flatnonzero(m[j]):
                    near = good[np.argsort(np.abs(good - i))[:6]]
                    g = rnd.choice(near)
                    a[j, i], k[j, i] = a[src, g], k[src, g]
        else:
            v = self.colour(how, x, y)
            a[:], k[:] = v[0], v[1]

    def palette(self, x, y):
        for _, px, py, t, _ in self.parts:
            if px <= x < px + t.w and py <= y < py + t.h:
                c = t.cluts[min(self.clut, len(t.cluts) - 1)] if t.cluts else [i * 0x842 for i in range(16)]
                return np.array([rgb(v) for v in c]), np.array([v != 0 for v in c])
        raise SystemExit(f"labels: {x},{y} lies in no piece")

    def colour(self, s, x, y):
        pal, ok = self.palette(x, y)
        if s.startswith("#"):
            return pal[int(s[1:])], int(s[1:])
        c = np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)])
        n = np.where(ok, ((pal - c) ** 2).sum(1), 1 << 30).argmin()
        return c, n

    def text(self, x, y, align, face, colour, words):
        if face in "sb":
            rows, G = [""] * 12, GLYPHS
            for c in words:
                w, g = G[c]
                for j in range(12):
                    rows[j] += (g[j] + ".") if face == "s" or c == " " else "".join("#" if q == "#" or i and (g[j] + ".")[i - 1] == "#" else "." for i, q in enumerate(g[j] + ".")) + "."
            m = np.array([[255 * (q == "#") for q in r] for r in rows], int)
            used = np.flatnonzero(m.any(0))
            m = m[:, :used[-1] + 1]
        elif face[0] == "@":
            f = fonts.load(face[1:])
            m = np.array([[255 * (q == 1) for q in r] for r in f.render(words, figures="proportional")], int)
            used = np.flatnonzero(m.any(1))
            m, y = m[used[0]:used[-1] + 1], y + used[0] - (f.baseline - f.capital)
        else:
            f = ImageFont.truetype("C:/Windows/Fonts/" + FONTS[face[0]], int(face[1:]))
            top = f.getbbox("H")[1]
            im = Image.new("L", (int(f.getlength(words)) + 12, int(face[1:]) * 2), 0)
            ImageDraw.Draw(im).text((4, 4 - top), words, 255, font=f)
            m = np.array(im, int)
            used = np.flatnonzero(m.any(0))
            m, y = m[:, used[0]:used[-1] + 1], y - 4
        x -= {"l": 0, "c": m.shape[1] // 2, "r": m.shape[1]}[align]
        if x < 1 or x + m.shape[1] >= self.w:
            raise SystemExit(f"labels: {words!r} does not fit: {x} to {x + m.shape[1]} of {self.w}")
        self.draw(x, y, m, colour)
        return x, m.shape[1]

    def ground(self, d, words, old, others):
        pages = np.stack([Canvas(d, [w.replace(old, o) for w in words]).rgb for o in others])
        order = np.argsort(pages.sum(3), 0, kind="stable")
        pick = np.where(np.arange(self.h)[:, None] < 80, order[0], order[1])      # headings stand at the same place on every page: the darkest
        self.back = np.take_along_axis(pages, pick[None, ..., None], 0)[0]

    def fit(self, x, y, w, h, face, colour, words):
        f = ImageFont.truetype("C:/Windows/Fonts/" + FONTS[face[0]], 120)
        box = f.getbbox(words)
        im = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
        ImageDraw.Draw(im).text((-box[0], -box[1]), words, 255, font=f)
        self.draw(x, y, np.array(im.resize((w, h), Image.LANCZOS), int), colour)

    def quad(self, corners, ground, face, colour, words):
        q = np.array([float(v) for v in corners.split(",")]).reshape(4, 2)
        x, y = np.floor(q.min(0)).astype(int) - 1
        w, h = np.ceil(q.max(0)).astype(int) - (x, y) + 2
        to = [tuple((p - (x, y)) * 4) for p in q]                        # drawn four times larger, then reduced
        if ground != "-":
            im = Image.new("L", (int(w) * 4, int(h) * 4), 0)
            ImageDraw.Draw(im).polygon(to, 255)
            self.blend(x, y, np.array(im.resize((int(w), int(h)), Image.BOX), int), ground)
        if words != "-":
            f = ImageFont.truetype("C:/Windows/Fonts/" + FONTS[face[0]], 60)
            box = f.getbbox(words)
            im = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
            ImageDraw.Draw(im).text((-box[0], -box[1]), words, 255, font=f)
            at = [(0, 0), (im.width, 0), im.size, (0, im.height)]
            rows, want = [], []
            for (a, b), (u, v) in zip(to, at):                             # the map from the shape back to the flat lettering
                rows += [[a, b, 1, 0, 0, 0, -u * a, -u * b], [0, 0, 0, a, b, 1, -v * a, -v * b]]
                want += [u, v]
            im = im.transform((int(w) * 4, int(h) * 4), Image.PERSPECTIVE, np.linalg.solve(np.array(rows), np.array(want)), Image.BICUBIC)
            self.draw(x, y, np.array(im.resize((int(w), int(h)), Image.BOX), int), colour)

    def arc(self, x, y, rise, face, colour, words):
        f = ImageFont.truetype("C:/Windows/Fonts/" + FONTS[face[0]], int(face[1:]))
        half, top = f.getlength(words) / 2, f.getbbox("H")[1]
        m = np.zeros((int(face[1:]) * 2 + rise, int(half * 2) + 8), int)
        for i, c in enumerate(words):
            at = f.getlength(words[:i])
            mid = (at + f.getlength(c) / 2 - half) / half
            im = Image.new("L", (m.shape[1], m.shape[0]), 0)
            ImageDraw.Draw(im).text((4 + at, 4 - top + rise * mid * mid), c, 255, font=f)
            m = np.maximum(m, np.array(im, int))
        self.draw(int(x - half) - 4, y - 4, m, colour)

    def draw(self, x, y, m, colour):
        ink, _, line = colour.partition("/")
        if line:
            p = np.pad(m, 1)
            self.blend(x - 1, y - 1, np.max([np.roll(np.roll(p, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1)], 0), line)
        self.blend(x, y, m, ink)

    def stamp(self, x, y, turn, face, colours, words):
        f = ImageFont.truetype("C:/Windows/Fonts/" + FONTS[face[0]], int(face[1:]) * 4)      # drawn four times larger, then reduced
        im = Image.new("L", (640, 640), 0)
        ImageDraw.Draw(im).text((320, 320), words, 255, font=f, anchor="mm")
        m = np.array(im.rotate(int(turn), Image.BICUBIC).resize((160, 160), Image.BOX), int)
        a, b = ([int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in colours.split(">"))
        rows = np.flatnonzero((m > 100).any(1))
        pal, ok = self.palette(x, y)
        ok = ok & (np.arange(len(ok)) > 0)
        for j, i in zip(*np.nonzero(m > 100)):
            t = (j - rows[0]) / (rows[-1] - rows[0])
            c = np.array(a) * (1 - t) + np.array(b) * t
            n = np.where(ok, ((pal - c) ** 2).sum(1), 1 << 30).argmin()
            self.rgb[y - 80 + j, x - 80 + i], self.keep[y - 80 + j, x - 80 + i] = pal[n], n

    def blend(self, x, y, m, colour):
        ends = [[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in colour.split(">")] if ">" in colour else None
        rows = np.flatnonzero((m > 100).any(1))
        for j, i in zip(*np.nonzero(m)):
            if ends:
                t = min(max((j - rows[0]) / (rows[-1] - rows[0]), 0), 1)
                colour = "".join(f"{round(a * (1 - t) + b * t):02x}" for a, b in zip(*ends))
            if 0 <= y + j < self.h and 0 <= x + i < self.w:
                c, n = self.colour(colour, x + i, y + j) if m[j, i] == 255 else (self.colour(colour, x + i, y + j)[0], -1)
                a = m[j, i] / 255
                self.rgb[y + j, x + i] = (self.rgb[y + j, x + i] * (1 - a) + np.array(c) * a).astype(int)
                self.keep[y + j, x + i] = n

    def pieces(self):
        """-> (piece, old bytes, new bytes) of the changed pieces"""
        for name, x, y, t, old in self.parts:
            k = self.keep[y:y + t.h, x:x + t.w].copy()
            pal, ok = self.palette(x, y)
            for j, i in zip(*np.nonzero(k < 0)):
                k[j, i] = np.where(ok, ((pal - self.rgb[y + j, x + i]) ** 2).sum(1), 1 << 30).argmin()
            t.px[:] = k
            self.rgb[y:y + t.h, x:x + t.w] = pal[k]
            new = t.bytes()
            if len(new) != len(old):
                raise SystemExit(f"{name}: size changed")
            if new != old:
                yield name, old, new

    def image(self, scale=1, grid=False):
        im = Image.fromarray(self.rgb.astype(np.uint8)).resize((self.w * scale, self.h * scale), Image.NEAREST)
        if grid:
            g = ImageDraw.Draw(im)
            for v in range(0, max(self.w, self.h), 16):
                c = (255, 0, 255) if v % 64 == 0 else (0, 120, 120)
                if v < self.w:
                    g.line((v * scale, 0, v * scale, im.height), c)
                    if v % 32 == 0:
                        g.text((v * scale + 1, 0), str(v), (255, 255, 0))
                if v < self.h:
                    g.line((0, v * scale, im.width, v * scale), c)
                    if v % 32 == 0:
                        g.text((0, v * scale), str(v), (255, 255, 0))
        return im


GLYPHS = font.load()


@cache
def the_disc():                    # read once in every process
    return disc.Disc()


def picture(job):
    b, out = job
    d = the_disc()
    c = Canvas(d, b[0])
    try:
        for line in b[1:]:
            step(d, c, b[0], *line.split(None, 1))
        for name, old, new in c.pieces():
            f = out / (name.replace("/", "!") + "." + hashlib.sha1(old).hexdigest()[:12])
            f.write_bytes(new)
    except SystemExit as e:
        return f"{b[0][0]}: {e}"
    c.image(2).save(out / (b[0][0].replace("/", "!") + ".png"))
    return ""


def step(d, c, pieces, what, rest):
    if what == "clear":
        q = rest.split()
        c.clear(*map(int, q[:4]), q[4])
    elif what == "clut":
        c.use(int(rest))
    elif what == "copy":
        x, y, w, h, tx, ty = map(int, rest.split())
        for a in (c.rgb, c.keep):
            a[ty:ty + h, tx:tx + w] = a[y:y + h, x:x + w].copy()
    elif what == "ground":
        q = rest.split()
        c.ground(d, pieces, q[0], q[1:])
    elif what in ("text", "arc", "stamp", "fit"):
        n = {"text": 2, "arc": 3, "stamp": 2, "fit": 4}[what]            # numbers in front, then words, then the lettering
        k = {"text": 5, "arc": 5, "stamp": 5, "fit": 6}[what]
        q = rest.split(None, k)
        getattr(c, what)(*map(int, q[:n]), *q[n:])
    elif what == "quad":
        c.quad(*rest.split(None, 4))
    else:
        raise SystemExit(f"labels: {what} {rest}")


def read(path):
    """labels.txt -> list of [pieces of the canvas, step, step ...]"""
    blocks, open_ = [], []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("@"):
            open_ = [[x.split()] for x in line[1:].split("|")]
            blocks += open_
        elif line and not line.startswith(";"):
            for b in open_:
                b.append(line)
    return blocks


def left(path):
    tims, other = {}, 0
    for name, b in formats.tims(disc.Disc()):
        try:
            tims[name] = Tim(b).px
        except (KeyError, ValueError, struct.error):
            other += 1
    if not tims:
        raise SystemExit("no pictures found: see formats.py")
    print(f"{len(tims)} pictures compared" + (f", {other} of another kind not" if other else ""))
    done = {w.split("@")[0] for b in read(path) for w in b[0]} & set(tims)
    for n in tims:
        if n not in done:
            near = [(float((tims[m] != tims[n]).mean()), m) for m in done if tims[m].shape == tims[n].shape and tims[n].size]
            if near and min(near)[0] < 0.2 and len(np.unique(tims[n])) > 2:
                print(f"{n} is {100 - min(near)[0] * 100:.0f}% the same as {min(near)[1]}")


def main():
    if sys.argv[1] == "show":
        Canvas(disc.Disc(), sys.argv[4:]).image(int(sys.argv[3]), True).save(sys.argv[2])
        return
    if sys.argv[1] == "left":
        left(sys.argv[2])
        return
    out, only = Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else ""
    out.mkdir(parents=True, exist_ok=True)
    blocks = read(sys.argv[1])
    names = [w.split("@")[0] for b in blocks for w in b[0] if not w.startswith("clut=")]
    twice = {n for n in names if names.count(n) > 1}
    if twice:
        raise SystemExit(f"labels: piece in two canvases: {', '.join(sorted(twice))}")
    with Pool(8) as pool:
        bad = [x for x in pool.map(picture, [(b, out) for b in blocks if only in " ".join(b[0])], 4) if x]
    if bad:
        raise SystemExit("\n".join(bad))


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit(__doc__)
    main()
