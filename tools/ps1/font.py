"""Our proportional English font and its character codes.

The game draws two-byte Shift-JIS from DATA/KANJI.BMP, whose cells end at lead byte 0x98. So single bytes 0x9A-0xFE are free (0xFF stands as a mark in dish files): letter = ASCII +
0x80 (0xA0-0xFE); the codes below that and a few ASCII signs that no text needs carry accented letters and symbols.
0x99 n: n < 0x60 = pen to column n - 0x20 (12 pixels each), for tables; n >= 0x60 = letter of the second set (rarer accents and signs).
The font lies in cells of KANJI.BMP that hold only the "undefined" dot (rows 9-13)."""
import re
import struct
from pathlib import Path

FIRST, COUNT = 0x9A, 101
OFFSET, ROOM = 0x3E + (659 - 167) * 120, 5 * 12 * 120       # place in KANJI.BMP: cells 720-1119
INDENT = 4                                                  # pixels before the first letter of a line: distance from the frame
SPECIAL = dict(zip(b"\x9a\x9b\x9c\x9d\x9e\x9f" + bytes(c + 128 for c in b"`^{}|_@<>[]=\\"), "éèêëàâçîïôöûüñÉ…♪★¥"))
CODE = {**{chr(c - 128): c for c in range(0xA0, 0xFF) if c not in SPECIAL}, **{v: k for k, v in SPECIAL.items()}}
SECOND = "ä=○×△□°–œæøßŒùòìáíóúãõåšžčÀÂÄÇÈÊËÎÔÖÜÁÓÚÑ\u2007\u2009"           # last two: spaces as wide as a digit and as a comma, for prices
CODE2 = {c: 0x60 + i for i, c in enumerate(SECOND)}
GLYPHS = (COUNT + len(SECOND) + 1) // 2 * 2                 # widths first, then 24 bytes a letter
MARKS = {"´": ("..#", ".#."), "`": ("#..", ".#."), "^": (".#.", "#.#"), "¨": ("...", "#.#"), "~": (".#.#", "#.#."), "°": (".#.", ".#."),
         "ˇ": ("#.#", ".#.")}
ACCENT = {"é": "e´", "è": "e`", "ê": "e^", "ë": "e¨", "à": "a`", "â": "a^", "ä": "a¨", "î": "ı^", "ï": "ı¨", "ô": "o^", "ö": "o¨",
          "û": "u^", "ü": "u¨", "ñ": "n~", "ù": "u`", "ò": "o`", "ì": "ı`", "á": "a´", "í": "ı´", "ó": "o´", "ú": "u´", "ã": "a~", "õ": "o~",
          "å": "a°", "š": "sˇ", "ž": "zˇ", "č": "cˇ"}
FLAT = {"´": "..##", "`": "##..", "^": ".##.", "¨": "#..#", "~": ".###"}      # over capitals there is room for one row
CAPITAL = {"É": "E´", "È": "E`", "Ê": "E^", "Ë": "E¨", "À": "A`", "Â": "A^", "Ä": "A¨", "Á": "A´", "Î": "I^", "Ô": "O^", "Ö": "O¨", "Ó": "O´",
           "Ü": "U¨", "Ú": "U´", "Ñ": "N~"}

PLACE = re.compile(r"%\d*[sdc]")
CODES = re.compile(r"R|T\d|C[0-9A-Z]|RT|NX|YN|ED|H\d|%\d*[a-z]+|@\d+|#[0-9A-Z]+")


def load(path=Path(__file__).with_name("font_sans.txt")):
    """-> letter: (width without the gap, 12 rows as strings)"""
    out, block = {}, None
    for line in path.read_text(encoding="utf-8").splitlines() + ["@"]:
        if line.startswith(";") or not line:
            continue
        if line.startswith("@"):
            if block:
                start, names, rows = block
                for i, n in enumerate(names):
                    col = [r.split()[i] for r in rows]
                    w = len(col[0])
                    if n in out or any(len(r) != w for r in col) or start + len(col) > 12:
                        raise SystemExit(f"font: letter {n}")
                    out[n] = (w, ["." * w] * start + col + ["." * w] * (12 - start - len(col)))
            f = line.split()
            block = (int(f[1]), f[2:], []) if len(f) > 1 else None
        else:
            block[2].append(line)
    for n, (base, mark) in ACCENT.items():
        w, rows = out[base]
        m = MARKS[mark]
        full = max(w, len(m[0]))
        ink = [i for r in rows for i, c in enumerate(r) if c == "#"]
        at = min(max((min(ink) + max(ink) + 1 - len(m[0]) + 1) // 2, 0), full - len(m[0]))     # mark over the middle of the ink
        rows = [r.ljust(full, ".") for r in rows]
        rows[0], rows[1] = (("." * at + r).ljust(full, ".") for r in m)
        out[n] = full, rows
    for n, (base, mark) in CAPITAL.items():                 # letter two rows shorter: one straight row of each half is left out
        w, rows = out[base]
        rows = [r for i, r in enumerate(rows) if i not in (2, 6)]
        m = FLAT[mark] if w > 3 else FLAT[mark].strip(".")[:3].center(3, ".")
        out[n] = w, [("." * ((w - len(m) + 1) // 2) + m).ljust(w, "."), "." * w] + rows
    w, rows = out["c"]
    out["ç"] = w, rows[:9] + ["..#.", ".##.", "...."]
    w, rows = out["C"]
    out["Ç"] = w, rows[:9] + ["...#..", "..##..", "......"]
    out["\u2007"], out["\u2009"] = (5, ["....."] * 12), (2, [".."] * 12)
    out[" "] = 3, ["..."] * 12
    return out


def numbers(path=Path(__file__).with_name("font_numbers.txt")):
    """-> sign: rows, for cells of 8 pixels"""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("= "):
            out[line[2:]] = rows = []
        elif line and not line.startswith(";"):
            rows.append(line)
    return out


def table(glyphs):
    widths, data = bytearray(GLYPHS), bytearray()
    back = {v: k for k, v in CODE.items()}
    for i, letter in enumerate([back[FIRST + i] for i in range(COUNT)] + list(SECOND)):
        w, rows = glyphs[letter]
        assert w <= 11
        widths[i] = w + 1
        for r in rows:
            data += struct.pack("<H", int(r.replace("#", "1").replace(".", "0").ljust(16, "0"), 2))
    out = bytes(widths + data)
    assert len(out) <= ROOM
    return out


def install(bmp, glyphs=None):
    """KANJI.BMP with our letters in its unused cells. Checks that the cells really hold only the dot."""
    rows = {bytes(bmp[OFFSET + i * 120:OFFSET + i * 120 + 120]) for i in range(60)}
    if len(bmp) != 79262 or len(rows) != 2 or b"\xff" * 120 not in rows:
        raise SystemExit("KANJI.BMP: the free cells are not as expected")
    t = table(glyphs or load())
    return bmp[:OFFSET] + t + bmp[OFFSET + len(t):]


def encode(text):
    """English text (with ordinary Japanese possible) -> bytes. Control codes are written {C1} {R} {T3} {@5}, data of the game {#067};
    everything else is a letter. Unknown codes and characters stop the build: the game would swallow the letter after them."""
    out, i = bytearray(), 0
    while i < len(text):
        c = text[i]
        if c == "{":
            e = text.index("}", i)
            code = text[i + 1:e]
            if not CODES.fullmatch(code):
                raise SystemExit(f"unknown code {{{code}}} in: {text}")
            if code[0] == "@":
                if int(code[1:]) > 23:
                    raise SystemExit(f"column outside the text area: {text}")
                out += bytes([0x99, 0x20 + int(code[1:])])
            else:
                out += code.lstrip("#").encode("ascii")
            i = e + 1
            continue
        m = PLACE.match(text, i)
        if m:                                                     # the game puts a name or a number here
            out += m[0].encode("ascii")
            i = m.end()
            continue
        if c in "\u2018\u2019\u201c\u201d":
            raise SystemExit(f"straight quotation marks, please: {text}")          # they would become wide Japanese ones
        b = bytes([CODE[c]]) if c in CODE else bytes([0x99, CODE2[c]]) if c in CODE2 else c.encode("cp932", "replace")
        if len(b) == 1 and c not in CODE or b[0] > 0x98 and c not in CODE and c not in CODE2:
            raise SystemExit(f"no letter for {c!r} in: {text}")
        out += b
        i += 1
    return bytes(out)


def width(text, glyphs):
    """Pixels that a line of English takes, with the margin at its start"""
    return INDENT + sum(glyphs[c][0] + 1 if c in glyphs else 12 for c in text)


def wrap(text, pixels, glyphs):
    """Set {R} in running text: as few lines as possible, then lines of similar length, and no last line that looks left over.
    Line breaks that are already there stay."""
    out = []
    for part in text.split("{R}"):
        words = part.split(" ")
        best = {len(words): (0, 0, 0, [])}                      # from word i on: lines, penalty, width of the first line, lines
        for i in range(len(words) - 1, -1, -1):
            for j in range(i + 1, len(words) + 1):
                row = " ".join(words[i:j])
                w = width(row, glyphs)
                if w > pixels and j > i + 1:
                    break
                n, bad, after, rows = best[j]
                bad += (pixels - w) ** 2 if rows else 0
                if len(rows) == 1 and len(rows[0].split(" ")) < 3 and after < 0.4 * w:
                    bad += pixels ** 2 * 4
                if i not in best or (n + 1, bad) < best[i][:2]:
                    best[i] = n + 1, bad, w, [row] + rows
        out += best[0][3]
    return "{R}".join(out)
