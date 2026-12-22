"""Our own collection of pixel fonts (folder fonts/ of the kit): load, measure, kern, render, and hand the letters to the other tools. General; standard library only.

usage: fonts.py list                                                        every font: rows, widths, what it is for
       fonts.py choose <cell w>x<cell h> <bits> <texts.txt> [pixels] [effect]     which fonts fit, how wide the texts become, how many are too long
                                                                            texts.txt: one text a line, or  pixels<tab>text  with its own limit
       fonts.py show <font> <text>                                          one line as # and . (to look at a pair quickly)
       fonts.py kern <font.txt>                                             the kerning pairs again by the rule, after letters were changed (hand-made pairs: see fonts/README.md)
       fonts.py make <draft.txt> <font.txt> [again]                         a compact draft -> the common format; "again" replaces an existing file and corrections made in it

A font file: "key: value" lines (name, use, licence, height, baseline, capital, xheight, gap, blank, kern), then grids as in font_sans.txt: "@ <first row> <letters>", under it the
rows of these letters side by side. Rows count from 0; the baseline is the first row below the capitals. gap = blank columns after every letter, blank = width of the
word space without the gap. "1.p" = a second form of the 1 for running text ("proportional"); the plain digits all share one width, for columns ("tabular").
"kern: T -1 aeo" = after T, the letters a e o stand 1 pixel closer.

In a program:
  f = fonts.load("sans16b")                                                 f.measure(text), f.wrap(text, pixels), f.advance("a"), f.kern("T", "o")
  grid = f.render("Fresh bread 120¥", effect="outline")                     rows of numbers: 0 ground, 1 ink, 2 second colour, 3 outline or shadow; effects can be joined: "two+outline"
  fonts.pack(grid, 4, colours=(0, 15, 14, 1))                               rows of bytes with 1, 2, 4 or 8 bits a pixel (low bits left, as the console wants them)
  f.cells((12, 16), "ABC", top=1)                                           {letter: grid in the size of a cell}; put_cells() writes them into a font picture (TIM)
  f.for_celltext(first=0x18, spare=[0x67, 0x68], ...)                       glyphs for celltext.put_letters, and letters, widths, twins for game.TEXT
  sjis_print.letters(settings, f.legacy())  labels: face "@sans16b"         the other two tools take legacy(): {letter: (width without one blank column, rows)}
Nothing is ever scaled: a font is used at its own size, or enlarged by whole numbers (zoom)."""
import re
import struct
import sys
from pathlib import Path

LICENCE = "ours, drawn for this kit; same licence as the kit's other fonts and tools"
DIGITS = "0123456789"
THIN = {"\u2006": 2, "\u200a": 1}                                              # blanks for exact centring: this many pixels, without a gap
ACCENT = {**{c: "e" + m for c, m in zip("éèêë", "´`^¨")}, **{c: "a" + m for c, m in zip("áàâäã", "´`^¨~")}, **{c: "ı" + m for c, m in zip("íìîï", "´`^¨")},
          **{c: "o" + m for c, m in zip("óòôöõ", "´`^¨~")}, **{c: "u" + m for c, m in zip("úùûü", "´`^¨")}, "ñ": "n~", "ç": "c¸",
          **{c: "E" + m for c, m in zip("ÉÈÊË", "´`^¨")}, **{c: "A" + m for c, m in zip("ÁÀÂÄ", "´`^¨")}, "Î": "I^", **{c: "O" + m for c, m in zip("ÓÔÖ", "´^¨")},
          "Ú": "U´", "Ü": "U¨", "Ñ": "N~", "Ç": "C¸"}
NEEDED = "".join(map(chr, range(33, 127))) + "…–’‘“”éèüöäñç¥£©™×←→↑↓"             # what every font of the collection must have


def folder():
    """fonts/ beside tools/, wherever the kit was copied"""
    for up in Path(__file__).resolve().parents[1:4]:
        if (up / "fonts").is_dir():
            return up / "fonts"
    raise SystemExit("fonts: no folder fonts/ beside the tools")


def names():
    return sorted(p.stem for p in folder().glob("*.txt"))


# ---- rules that work on grids (lists of strings of # and .)

def bold(w, rows):
    """Every stroke one pixel wider to the right; a gap of one pixel inside a letter stays open"""
    rows = [r.ljust(w, ".") + ".." for r in rows]
    return w + 1, ["".join("#" if r[x] == "#" or x and r[x - 1] == "#" and r[x + 1] != "#" else "." for x in range(w + 1)) for r in rows]


def pen_round(w, rows):
    """A skeleton of one pixel drawn with a pen of three pixels whose corners are missing. The letter grows by one pixel on each side"""
    ink = {(x + 1, y) for y, r in enumerate(rows) for x, c in enumerate(r) if c == "#"}
    ink = {(x + dx, y + dy) for x, y in ink for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))}
    return w + 2, ["".join("#" if (x, y) in ink else "." for x in range(w + 2)) for y in range(len(rows))]


def two(grid, split):
    """Second colour below the row split: lettering in two colours"""
    return [[2 if v == 1 and y >= split else v for v in r] for y, r in enumerate(grid)]


def outline(grid):
    """One pixel around the ink, corners included. The grid grows by one pixel on every side"""
    h, w = len(grid) + 2, len(grid[0]) + 2 if grid else 2
    big = [[0] * w] + [[0, *r, 0] for r in grid] + [[0] * w]
    near = lambda y, x: any(big[j][i] in (1, 2) for j in range(max(y - 1, 0), min(y + 2, h)) for i in range(max(x - 1, 0), min(x + 2, w)))  # noqa: E731
    return [[v or 3 * near(y, x) for x, v in enumerate(r)] for y, r in enumerate(big)]


def shadow(grid, dx=1, dy=1):
    """The same shape again, dx to the right and dy down, behind the ink"""
    h, w = len(grid) + dy, len(grid[0]) + dx if grid else dx
    at = lambda y, x: grid[y][x] if 0 <= y < len(grid) and 0 <= x < len(grid[0]) else 0  # noqa: E731
    return [[at(y, x) or 3 * (at(y - dy, x - dx) > 0) for x in range(w)] for y in range(h)]


def zoom(grid, n):
    """Enlarged by a whole number, every pixel a square"""
    return [[v for v in r for _ in range(n)] for r in grid for _ in range(n)]


BORDER = {"": (0, 0, 0, 0), "outline": (1, 1, 1, 1), "shadow": (0, 0, 1, 1)}     # what an effect adds: left, top, right, bottom


def border(effect):
    out = (0, 0, 0, 0)
    for e in effect.split("+") if effect else []:
        if e not in BORDER and e != "two":
            raise SystemExit(f"fonts: unknown effect {e} (two, outline, shadow)")
        out = tuple(a + b for a, b in zip(out, BORDER.get(e, (0, 0, 0, 0))))
    return out


def colours_of(effect):
    return 2 + ("two" in effect) + ("outline" in effect or "shadow" in effect)


def paint(grid, effect, split):
    for e in effect.split("+") if effect else []:
        border(e)
        grid = two(grid, split) if e == "two" else outline(grid) if e == "outline" else shadow(grid)
    return grid


def pack(grid, bits, colours=(0, 1, 2, 3)):
    """Rows of bytes for a picture of 1, 2, 4 or 8 bits; the first pixel lies in the low bits. colours = numbers for ground, ink, second colour, outline"""
    out = []
    for r in grid:
        v = [colours[x] for x in r]
        if max(v, default=0) >> bits:
            raise SystemExit(f"fonts: colour {max(v)} does not fit in {bits} bits")
        n = 8 // bits
        v += [colours[0]] * (-len(v) % n)
        out.append(bytes(sum(c << bits * i for i, c in enumerate(v[k:k + n])) for k in range(0, len(v), n)))
    return out


# ---- a font

class Font:
    def __init__(self, info, glyphs, kerns=None, path=""):
        self.info, self.glyphs, self.kerns, self.path = info, glyphs, kerns or {}, path
        n = lambda k, d=None: int(info.get(k, d))  # noqa: E731
        try:
            self.height, self.baseline, self.capital, self.xheight = n("height"), n("baseline"), n("capital"), n("xheight")
        except TypeError:
            raise SystemExit(f"fonts: {path}: height, baseline, capital and xheight are needed") from None
        self.name, self.gap, self.blank = info.get("name", Path(str(path)).stem), n("gap", 1), n("blank", 3)
        self.digit = max((glyphs[c][0] for c in DIGITS if c in glyphs), default=self.blank)

    def glyph(self, c, figures="tabular"):
        """(width without the gap, rows). figures: "tabular" = all digits as wide as the widest one, "proportional" = own widths"""
        if c in " \u2007\u2009":
            w = self.blank if c == " " else self.digit if c == "\u2007" else 2
            return w, ["." * w] * self.height
        if c in THIN:
            return max(THIN[c] - self.gap, 0), ["." * max(THIN[c] - self.gap, 0)] * self.height
        if c not in self.glyphs:
            raise SystemExit(f"fonts: {self.name} has no letter {c!r}")
        if c in DIGITS:
            if figures == "proportional":
                return self.glyphs.get(c + ".p", self.glyphs[c])
            w, rows = self.glyphs[c]
            left = (self.digit - w) // 2
            return self.digit, [("." * left + r).ljust(self.digit, ".") for r in rows]
        return self.glyphs[c]

    def advance(self, c, figures="tabular"):
        return THIN[c] if c in THIN else self.glyph(c, figures)[0] + self.gap

    def kern(self, a, b):
        return self.kerns.get((a, b), 0)

    def places(self, text, kern=True, figures="tabular"):
        """[(x, letter)] and the place of the pen behind the last letter"""
        x, out = 0, []
        for i, c in enumerate(text):
            if kern and i:
                x += self.kern(text[i - 1], c)
            out.append((x, c))
            x += self.advance(c, figures)
        return out, x

    def measure(self, text, kern=True, figures="tabular", effect=""):
        """Pixels of the widest line, without the gap behind its last letter; an outline or shadow counts"""
        left, _, right, _ = border(effect)
        return max((self.places(t, kern, figures)[1] - (self.gap if t else 0) + (left + right if t else 0) for t in text.split("\n")), default=0)

    def missing(self, text):
        return sorted({c for c in text if c not in self.glyphs and c not in " \n\u2007\u2009" and c not in THIN})

    def render(self, text, effect="", kern=True, figures="tabular", leading=0):
        """Grid of numbers of one or more lines; leading = rows between lines"""
        lines, w = text.split("\n"), max(self.measure(text, kern, figures), 1)
        grid = [[0] * w for _ in range(len(lines) * (self.height + leading) - leading)]
        for n, line in enumerate(lines):
            for x, c in self.places(line, kern, figures)[0]:
                for y, r in enumerate(self.glyph(c, figures)[1], n * (self.height + leading)):
                    for i, q in enumerate(r):
                        if q == "#":
                            grid[y][x + i] = 1
        if "two" not in effect or len(lines) == 1:
            return paint(grid, effect, self.split())
        parts = [self.render(t, "two", kern, figures) for t in lines]                         # the second colour starts again in every line
        flat = [r + [0] * (w - len(r)) for i, p in enumerate(parts) for r in p + [[]] * (leading if i < len(parts) - 1 else 0)]
        return paint(flat, "+".join(e for e in effect.split("+") if e != "two"), 0)

    def split(self):
        """Row where the second colour begins: the middle of the capitals"""
        return self.baseline - self.capital // 2

    def wrap(self, text, pixels, **how):
        """Lines that fit; a word that is too long alone gets its own line (measure() shows it)"""
        out = []
        for part in text.split("\n"):
            line = ""
            for word in part.split(" "):
                more = line + " " + word if line else word
                if line and self.measure(more, **how) > pixels:
                    out.append(line)
                    more = word
                line = more
            out.append(line)
        return "\n".join(out)

    def rows(self, chars):
        """(first, last + 1) of the rows that these letters really use"""
        used = [y for c in chars if c in self.glyphs for y, r in enumerate(self.glyph(c)[1]) if "#" in r]
        return (min(used), max(used) + 1) if used else (0, self.height)

    # ---- for the other tools

    def cells(self, size, chars, top=0, effect="", figures="tabular"):
        """{letter: grid of the size of a cell}. top = row of the cell for row 0 of the font (may be negative when the letters have no accents).
        The left column of an outline lies in the cell, so the letter stands one pixel further right: the pen still moves by advance()"""
        out, (left, up, right, down) = {}, border(effect)
        for c in chars:
            w, rows = self.glyph(c, figures)
            g = paint([[int(q == "#") for q in r] for r in rows], effect, self.split()) if w else [[]] * self.height
            cell = [[0] * size[0] for _ in range(size[1])]
            for y, r in enumerate(g, top - up):
                for x, v in enumerate(r):
                    if v:
                        if not (0 <= y < size[1] and x < size[0]):
                            raise SystemExit(f"fonts: {self.name}: {c!r} does not fit in a cell of {size[0]}x{size[1]} (first row {top}, {w + left + right} wide)")
                        cell[y][x] = v
            out[c] = cell
        return out

    def twins(self, chars=None):
        """Kerning for games whose letters have one width each: {letter: letters before which it must be one pixel narrower}, the most useful first"""
        out = {}
        for (a, b), k in self.kerns.items():
            if k < 0 and (chars is None or a in chars and b in chars):
                out[a] = out.get(a, "") + b
        order = "rTfyYvLkFPwVWAK"
        return dict(sorted(out.items(), key=lambda t: (order.find(t[0]) % 99, -len(t[1]))))

    def for_celltext(self, chars, first=0, spare=(), cells=None, trim=0):
        """Everything celltext.py needs. chars go into the cells from first on (or cells = {letter: cell}); spare = free cells for narrower twins.
        -> {"glyphs": for put_letters, "letters", "widths", "twins": for game.TEXT}. trim = rows of the font left out at the top (free if no accents are used)"""
        letters = cells or {c: first + i for i, c in enumerate(chars)}
        if set(letters.values()) & set(spare):
            raise SystemExit("fonts: a spare cell already holds a letter")
        cut = lambda c: [r for i, r in enumerate(self.glyph(c)[1]) if i >= trim]  # noqa: E731
        if any("#" in r for c in letters for r in self.glyph(c)[1][:trim]):
            raise SystemExit(f"fonts: trim={trim} cuts letters")
        glyphs = {n: (self.advance(c), cut(c)) for c, n in letters.items()}
        twins = {}
        for n, (c, after) in zip(spare, self.twins(letters).items()):
            glyphs[n], twins[c] = (self.advance(c) - 1, cut(c)), (n, self.advance(c) - 1, after)
        return {"glyphs": glyphs, "letters": letters, "widths": {c: self.advance(c) for c in letters}, "twins": twins}

    def legacy(self):
        """{letter: (width, rows)} as font.load() gives them: every user adds ONE blank column, so a wider gap is part of the width here"""
        more = self.gap - 1
        return {c: (self.glyph(c)[0] + more, [r + "." * more for r in self.glyph(c)[1]]) for c in [*(c for c in self.glyphs if len(c) == 1), " ", "\u2007", "\u2009"]}


def put_cells(tim, size, across, cells, colours, bits=4):
    """Font picture (TIM, 4 or 8 bits) with the grids of Font.cells: cells = {number of the cell: grid}; colours = numbers for ground, ink, second colour, outline"""
    b = bytearray(tim)
    p = 8 + (struct.unpack_from("<I", b, 8)[0] if b[4] & 8 else 0)
    w, h = struct.unpack_from("<8x2H", b, p)
    if b[4] & 7 != {4: 0, 8: 1}[bits]:
        raise SystemExit(f"fonts: the picture has not {bits} bits")
    for n, grid in cells.items():
        x0, y0 = n % across * size[0], n // across * size[1]
        if x0 + size[0] > w * 16 // bits or y0 + size[1] > h:
            raise SystemExit(f"fonts: cell {n} lies outside the picture")
        for y, r in enumerate(grid):
            for x, v in enumerate(r):
                q, s = p + 12 + (y0 + y) * w * 2 + (x0 + x) * bits // 8, (x0 + x) * bits % 8
                b[q] = b[q] & ~((1 << bits) - 1 << s) & 255 | colours[v] << s
    return bytes(b)


# ---- reading and writing files

def read(path):
    info, glyphs, kerns, block = {}, {}, {}, None
    path = Path(path)
    for n, line in enumerate([*path.read_text(encoding="utf-8").splitlines(), "@"], 1):
        if not line or line.startswith(";"):
            continue
        key = re.match(r"([a-z]+): *(.*)", line)
        if key and not block:
            if key[1] == "kern":
                f = key[2].split()
                kerns.update({(f[0], b): int(f[1]) for b in f[2]})
            else:
                info[key[1]] = key[2]
        elif line.startswith("@"):
            if block:
                start, chars, rows = block
                for i, c in enumerate(chars):
                    col = [r[i] for r in rows]
                    if c in glyphs or len({len(r) for r in col}) != 1 or start + len(col) > int(info["height"]):
                        raise SystemExit(f"{path.name}: letter {c}: twice, uneven rows, or too many rows (block that ends before line {n})")
                    glyphs[c] = len(col[0]), ["." * len(col[0])] * start + col + ["." * len(col[0])] * (int(info["height"]) - start - len(col))
            f = line.split()
            block = (int(f[1]), f[2:], []) if len(f) > 1 else None
        else:
            cols = line.split()
            if not block or len(cols) != len(block[1]) or set(line) - set("#. "):
                raise SystemExit(f"{path.name}, line {n}: {len(block[1]) if block else 'no'} letters expected, only # . and blanks")
            block[2].append(cols)
    return Font(info, glyphs, kerns, path)


def load(name):
    """By its short name (file in fonts/) or by path"""
    p = Path(name)
    p = p if p.suffix else folder() / f"{name}.txt"
    if not p.exists():
        raise SystemExit(f"fonts: no font {name}; there are: {', '.join(names())}")
    return read(p)


def write(font, path):
    """The common format, in groups that a person can overlook"""
    out = [f"; {font.name}: a pixel font of our own collection. Format and use: top of tools/ps1/fonts.py, and README.md beside this file.",
           '; "@ <first row> <letters>", then their rows side by side. Correct a letter here, then: fonts.py kern <this file>, tests/test_tools_collection.py, fontsheet.py.']
    out += [f"{k}: {v}" for k, v in font.info.items()]
    groups = {}
    for (a, b), k in font.kerns.items():
        groups.setdefault((a, k), []).append(b)
    out += [f"kern: {a} {k} {''.join(sorted(b))}" for (a, k), b in sorted(groups.items())]
    order = ["ABCDEFGHI", "JKLMNOPQ", "RSTUVWXYZ", "abcdefghijklm", "nopqrstuvwxyzı", "0 1 1.p 2 3 4 5 6 7 8 9".split(), "!\"#$%&'()*+,-./", ":;<=>?@[\\]^_`{|}~", "…–’‘“”¥£©™×←→↑↓"]
    known = {c for g in order for c in g}
    rest = [c for c in font.glyphs if c not in known]
    order += [rest[i:i + 11] for i in range(0, len(rest), 11)]
    for g in order:
        g = [c for c in g if c in font.glyphs]
        if g:
            out.append("@ 0 " + " ".join(g))
            out += [" ".join(font.glyphs[c][1][y] for c in g) for y in range(font.height)]
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def autokern(font, most=0):
    """Pairs that open a hole, by one rule: if every row (and the rows beside it) leaves more than gap + 1 blank columns between two letters, they move together until gap + 1 are left,
    at most 1 pixel in small fonts, 2 in 16 rows, 3 above. Digits never move: columns must stay straight"""
    most = most or (1 if font.height < 14 else 2 if font.height < 18 else 3)
    first = [c for c in font.glyphs if len(c) == 1 and c.isalpha()]
    second = first + [c for c in ".,-…’”'" if c in font.glyphs]
    first += [c for c in ".,’”'-" if c in font.glyphs]
    far = 99
    right = {c: [w - 1 - r.rfind("#") if "#" in r else far for r in rows] for c, (w, rows) in font.glyphs.items()}
    left = {c: [r.find("#") if "#" in r else far for r in rows] for c, (w, rows) in font.glyphs.items()}
    out = {}
    for a in first:
        ra = [min(right[a][max(y - 1, 0):y + 2]) for y in range(font.height)]
        for b in second:
            if not a.isalpha() and not b.isalpha() or b in "’”'" and a not in "AL" or a in "’'" and b != "s" or "-" in a + b and (a + b).strip("-") not in "TVYPFLrf":
                continue                                                          # an apostrophe needs its air: e' would look like an accent
            space = min(x + y for x, y in zip(ra, left[b])) + (a in "fr" and b in "il" and min(left[b]) > 0)     # fi, fl: the blank of the i itself would open a hole
            if space >= 2:
                room = min(space - 1, most, font.glyphs[a][0] - 1)                # space >= far: the letters share no row at all
                if room > 0 and (a.isupper() or not b.isupper()):
                    out[a, b] = -room
    return out


# ---- drafts: a letter a line, "<first row> <letter> <rows parted by />"; row*3 = three times; <b = b mirrored, vb = upside down, r6 = turned; from <font> <rows down> letters = taken over; final before a line = not for the pen; mark = accents

def draft(path):
    info, glyphs, marks, own, pen = {}, {}, {}, [], None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        key = re.match(r"([a-z]+): *(.*)", line)
        if not line or line[0] == ";":
            continue
        if key:
            info[key[1]] = key[2]
            if key[1] == "derive":
                base = load(key[2].split()[0])
                info = {**{k: v for k, v in base.info.items() if k not in ("name", "use")}, **info}
                glyphs.update({c: bold(*g) for c, g in base.glyphs.items() if c not in ACCENT})
            if key[1] == "legacy":
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                import font
                glyphs.update({c: g for c, g in font.load().items() if c not in " \u2007\u2009"})
            continue
        f = line.split(" ")
        if f[0] == "from":
            for c in f[3:]:
                w, rows = load(f[1]).glyphs[c]
                n = int(f[2])
                rows = ["." * w] * n + rows if n >= 0 else rows[-n:]
                glyphs[c] = w, (rows + ["." * w] * int(info["height"]))[:int(info["height"])]
            continue
        if f[0] == "mark":
            marks[f[1]] = f[2].split("/")
            continue
        final = f[0] == "final"                                               # drawn at full weight: no pen
        f = f[1:] if final else f
        start, c, s, height = int(f[0]), f[1], f[2], int(info["height"])
        turn = s[0] in "<vr" and len(s) == 2 and glyphs.get(s[1])
        if turn:
            w, rows = turn
            if s[0] in "<r":
                rows = [r[::-1] for r in rows]
            if s[0] in "vr":
                used = [i for i, r in enumerate(rows) if "#" in r]
                rows = rows[:used[0]] + rows[used[0]:used[-1] + 1][::-1] + rows[used[-1] + 1:]
        else:
            rows = [r for part in s.split("/") for r in [part.split("*")[0]] * int((part.split("*") + ["1"])[1])]
            w = len(rows[0])
            if {len(r) for r in rows} != {w} or start + len(rows) > height:
                raise SystemExit(f"{path}: {c}: uneven rows {[len(r) for r in rows]} or {start + len(rows)} rows")
            rows = ["." * w] * start + rows + ["." * w] * (height - start - len(rows))
        glyphs[c] = w, rows
        if not final:
            own.append(c)
    pen = info.pop("pen", "")
    if info.pop("derive", "") and not marks:
        marks = {m: rows for m, rows in read_marks(load(base.path)).items()}
    if marks:
        compose(info, glyphs, marks, 1 if pen else 0)
    if pen:
        glyphs = {c: pen_round(*g) if c in own or c in ACCENT else g for c, g in glyphs.items()}
    info.pop("legacy", "")
    info["licence"] = LICENCE
    lead = ("name", "use", "licence", "height", "baseline", "capital", "xheight", "gap", "blank")
    info = {"gap": "1", "blank": "3", "use": "", **info}
    font = Font({k: info[k] for k in lead}, glyphs, path=path)
    font.kerns = autokern(font)
    return font


def read_marks(font):
    """The accents of a finished font, two pixels thick where the letters are bold: taken from its letters e, u, n"""
    top = font.baseline - font.xheight
    out = {}
    for m, c in {"´": "é", "`": "è", "^": "ê", "¨": "ü", "~": "ñ"}.items():
        if c in font.glyphs:
            w, rows = bold(*font.glyphs[c])
            rows = [r for r in rows[:top - 1] if "#" in r]
            a, b = min(r.index("#") for r in rows), max(r.rindex("#") for r in rows)
            out[m] = [r[a:b + 1] for r in rows]
    w, rows = font.glyphs["ç"]
    rows = [r for r in rows[font.baseline:] if "#" in r]
    out["¸"] = [r + "." for r in rows]
    return out


def compose(info, glyphs, marks, pen):
    """Letters with accents: the mark over the middle of the ink, one blank row between. Capitals without room above them become one or two rows shorter"""
    height, base, cap, small = (int(info[k]) for k in ("height", "baseline", "capital", "xheight"))
    air = 2 + 2 * pen
    for c, (letter, m) in ACCENT.items():
        if c in glyphs or m not in marks or letter not in glyphs:
            continue
        w, rows = glyphs[letter]
        mark = marks[m]
        if m == "¸":
            at = base - pen
            mark = mark[:height - at]
        elif letter.isupper():
            mark = mark[-1:] if m in "¨" else ["##.."] if m == "`" and len(mark) > 1 else ["..##"] if m == "´" and len(mark) > 1 else [".##."] if m == "^" else [".###"] if len(mark) > 1 else mark
            need = max(air - (base - cap + pen), 0)
            top = next(i for i, r in enumerate(rows) if "#" in r)
            twice = [i for i in range(top + 1, base) if rows[i] == rows[i - 1]]
            out = {twice[(2 * k + 1) * len(twice) // (2 * need)] for k in range(need)}
            rows = ["." * w] * need + [r for i, r in enumerate(rows) if i not in out]
            at = 0
        else:
            at = max(base - small + pen - air - len(mark) + 1, 0)
        n = len(mark[0])
        full = max(w, n)
        ink = [i for r in rows for i, q in enumerate(r) if q == "#"]
        x = min(max((min(ink) + max(ink) + 1 - n + 1) // 2, 0), full - n)
        rows = [r.ljust(full, ".") for r in rows]
        for i, r in enumerate(mark):
            rows[at + i] = "".join("#" if "#" in (q, r[j - x] if 0 <= j - x < n else ".") else "." for j, q in enumerate(rows[at + i]))
        glyphs[c] = full, rows


# ---- which font for a game?

def choose(size, bits, texts, pixels=0, effect="", fonts=None):
    """texts = [(limit in pixels or 0, text)] -> [{font, fits, why, average, widest, over, worst}], the best first: fits, few texts too long, then the largest letters"""
    out, all_ = [], "".join(t for _, t in texts)
    used = sorted(set(all_) - set(" \n"))
    for name in fonts or names():
        f, why = load(name), []
        l, u, r, d = border(effect)
        gone = f.missing(all_)
        if gone:
            why.append("no letter for " + "".join(gone))
        a, b = f.rows(used)
        if b - a + u + d > size[1]:
            why.append(f"{b - a + u + d} rows, the cell has {size[1]}")
        wide = [c for c in used if c not in gone and f.glyph(c)[0] + l + r > size[0]]
        if wide:
            why.append("wider than the cell: " + "".join(wide))
        if colours_of(effect) > 1 << bits:
            why.append(f"{colours_of(effect)} colours, {bits} bits hold {1 << bits}")
        known = [(p or pixels, "".join(c for c in t if c not in gone)) for p, t in texts]
        w = [f.measure(t, effect=effect) for _, t in known]
        over = [(n - p, t) for n, (p, t) in zip(w, known) if p and n > p]
        out.append({"font": name, "fits": not why, "why": "; ".join(why), "average": sum(w) / max(len(w), 1), "widest": max(w, default=0), "over": len(over),
                    "worst": max(over, default=(0, ""))[1], "by": max(over, default=(0, ""))[0], "rows": (a, b), "top": u - a, "xheight": f.xheight})
    return sorted(out, key=lambda x: (not x["fits"], x["over"], -x["xheight"], x["average"]))


def main():
    a = sys.argv[1:]
    sys.stdout.reconfigure(encoding="utf-8")
    if a[:1] == ["list"]:
        for n in names():
            f = load(n)
            print(f"{n:8} {f.height:2} rows, capitals {f.capital}, small letters {f.xheight}, digits {f.digit}, average letter {sum(f.advance(c) for c in 'etaoinshrdlucm') / 14:.1f}: {f.info.get('use', '')}")
    elif a[:1] == ["choose"] and len(a) > 3:
        size = tuple(map(int, a[1].split("x")))
        rows = [r.split("\t") for r in Path(a[3]).read_text(encoding="utf-8").splitlines() if r]
        texts = [(int(r[0]), r[1]) if len(r) > 1 and r[0].isdigit() else (0, r[0]) for r in rows]
        for x in choose(size, int(a[2]), texts, int(a[4]) if len(a) > 4 else 0, a[5] if len(a) > 5 else ""):
            print(f"{'fits' if x['fits'] else 'NO  '} {x['font']:8} average {x['average']:5.1f}, widest {x['widest']:3} pixels, {x['over']} of {len(texts)} too long"
                  + (f" (worst by {x['by']}: {x['worst']})" if x["over"] else "") + f"; rows {x['rows'][0]}-{x['rows'][1] - 1}, top={x['top']}" + (f"; {x['why']}" if x["why"] else ""))
    elif a[:1] == ["show"] and len(a) > 2:
        print("\n".join("".join(".#23"[v] for v in r) for r in load(a[1]).render(" ".join(a[2:]), figures="proportional")))
    elif a[:1] == ["kern"] and len(a) == 2:
        f = load(a[1])
        f.kerns = autokern(f)
        write(f, f.path)
        print(f"{f.name}: {len(f.kerns)} pairs")
    elif a[:1] == ["make"] and len(a) > 2:
        if Path(a[2]).exists() and a[3:] != ["again"]:
            raise SystemExit(f"{a[2]} exists; correct its grids, or add the word again to replace it")
        f = draft(a[1])
        write(f, a[2])
        print(f"{f.name}: {len(f.glyphs)} letters, {len(f.kerns)} pairs" + (f", MISSING {''.join(f.missing(NEEDED))}" if f.missing(NEEDED) else ""))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    main()
