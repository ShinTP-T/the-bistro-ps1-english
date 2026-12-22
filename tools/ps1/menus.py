"""Menus of the restaurants (B_MENU, I_MENU, F_MENU) and names that stand in many places.

A menu is a text file with 7 lines for a dish: name, 4 lines of description (each starts with C1, the colour), two numbers. The wine notes have 8:
name, 4 lines without a code, three numbers. Behind the mark 0xFF comes rubbish that the game does not read; it stays.

Rows of a text file: B_MENU/B_NIKU.BIN#3/1 <TAB> sha1 <TAB> description of the first dish. {C3}...{C1} colours a word. Lines are set here.
Names come from the name table (Japanese <TAB> English <TAB> kind; note), for the menus and for all programs: one name, one spelling.

usage: menus.py <new file>       list of all dishes with their Japanese text (private)"""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import font  # noqa: E402
import game  # noqa: E402
import survey  # noqa: E402

COLOR = re.compile(r"\{(C[0-9A-Z])\}")


def is_menu(path):
    return path[1:7] == "_MENU/"


def size(path):
    return 8 if game.WINE_NOTES.get(path) else 7


def read_names(path):
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            jp, en, kind = line.split("\t")
            if out.setdefault(jp, (en, kind.split(";")[0]))[0] != en:
                raise SystemExit(f"{path}: two names for one Japanese name: {en}")
    return out


def dishes(path, old):
    """-> [lines of a dish], rest of the file"""
    end = old.find(b"\xff")
    body = old[:end] if end >= 0 else old.rstrip(b"\0")
    rows, n = body.split(b"\r\n"), size(path)
    found = [rows[i:i + n] for i in range(0, len(rows) - n + 1, n)]
    for r in found:
        if not all(re.fullmatch(rb"[0-9A-Z]{1,3}", x) for x in r[5:]) or not r[0]:
            raise SystemExit(f"{path}: unknown form of a dish")
    return found, old[sum(len(x) + 2 for r in found for x in r):]


def even(text):
    b = font.encode(text)
    return b + (font.encode(" ") if len(b) % 2 else b"")


def describe(where, text, notes, glyphs):
    """Running text -> exactly four lines; a colour goes on in the next line."""
    if re.search(r"\{(?!C[0-9A-Z]\}|R\})", text):
        raise SystemExit(f"{where}: only {{C1}} to {{CZ}} and {{R}} may be used here")
    marks = dict(glyphs)                                          # the codes take no room: one mark without width for each
    used = COLOR.findall(text)
    for i, c in enumerate(sorted(set(used))):
        marks[chr(0xE000 + i)] = (-1, *glyphs["a"][1:])
        text = text.replace(f"{{{c}}}", chr(0xE000 + i))
    pixels, out, color = 192 if where.split("#")[0] in game.WINE_NOTES else 252, [], "C1"
    rows = font.wrap(text, pixels, marks).split("{R}") if text else []
    for row in rows:
        if font.width(row, marks) > pixels:
            raise SystemExit(f"{where}: a line is too wide")
        for i, c in enumerate(sorted(set(used))):
            row = row.replace(chr(0xE000 + i), f"{{{c}}}")
        line = even(row if notes else f"{{{color}}}{row}")
        color = (COLOR.findall(row) or [color])[-1]
        if len(line) > 54:
            raise SystemExit(f"{where}: {len(line)} bytes in a line, limit 54")
        out.append(line)
    if len(out) > 4 or notes and used:
        raise SystemExit(f"{where}: {len(out)} lines, limit 4" if len(out) > 4 else f"{where}: no colours in wine notes")
    return out + [b""] * (4 - len(out))


def write(path, k, old, rows, names, glyphs):
    """Menu with English names (from the table) and descriptions. rows = {number of the dish: (sha, text)}"""
    found, rest = dishes(path, old)
    notes, out = size(path) == 8, []
    for n, r in enumerate(found, 1):
        where = f"{path}#{k}/{n}"
        jp = r[0].decode("cp932")
        if n in rows:
            have, text = rows[n]
            if survey.sha(b"\r\n".join(r)) != have:
                raise SystemExit(f"{where}: the original text is another one")
            r = r[:1] + describe(where, text, notes, glyphs) + r[5:]
        if jp in names:
            r = [even(names[jp][0])] + r[1:]
            if len(r[0]) > 48:
                raise SystemExit(f"{where}: name longer than 48 bytes")
        out += r
    if rows and max(rows) > len(found):
        raise SystemExit(f"{path}#{k}: no dish {max(rows)}")
    return b"\r\n".join(out) + b"\r\n" + rest


def pairs(path, old, new):
    """{Japanese dish: English dish} of one menu, each as (name, line 1, ... line 4)"""
    return {tuple(a[:5]): tuple(b[:5]) for a, b in zip(dishes(path, old)[0], dishes(path, new)[0]) if a[:5] != b[:5]}


def defaults(old, known):
    """Ready-made menu (game.DEFAULTS) with the dishes that are English in the menu files -> new piece, dishes changed"""
    _, _, count, step = game.DEFAULTS
    out, done = bytearray(old), 0
    if len(old) < count * step:
        raise SystemExit("ready-made menu: unknown size")
    fields = [(0, 49)] + [(49 + 55 * i, 55) for i in range(4)]
    for i in range(count):
        texts = tuple(old[i * step + a:i * step + a + n].split(b"\0")[0] for a, n in fields)
        if texts in known:
            for (a, n), b in zip(fields, known[texts]):
                if len(b) >= n:
                    raise SystemExit("ready-made menu: text too long")
                out[i * step + a:i * step + a + n] = b.ljust(n, b"\0")
            done += 1
    return bytes(out), done


def district(old, names):
    """Piece with the rivals of a district: four offsets (results, magazine, list, end of the list), names, results, magazine, list."""
    results, magazine, first, end = struct.unpack_from("<4I", old)
    out, at, done = bytearray(old), 16, 0
    offsets = struct.unpack_from(f"<{(end - first) // 4}I", old, first)
    if min(offsets) != at or max(offsets) >= results or len(offsets) != 40:
        raise SystemExit("rivals of a district: unknown form")
    out[at:results] = bytes(results - at)
    for i, o in enumerate(offsets):
        b = old[o:].split(b"\0")[0]
        jp = b.decode("cp932")
        if jp in names:
            b = font.encode(names[jp][0])
            done += 1
        if at + len(b) + 1 > results:
            raise SystemExit(f"rivals of a district: no room for {names.get(jp, jp)}")
        out[at:at + len(b)] = b
        struct.pack_into("<I", out, first + 4 * i, at)
        at += len(b) + 1
    jp = old[magazine:first].rstrip(b"\0").decode("cp932")
    if jp in names:
        b = font.encode(names[jp][0])
        if len(b) >= first - magazine:
            raise SystemExit(f"magazine: {names[jp][0]}: room for {first - magazine - 1} bytes")
        out[magazine:first] = b.ljust(first - magazine, b"\0")
        done += 1
    return bytes(out), done


def name_list(old, names):
    """Text piece with one name in a line -> the same with the English names"""
    rows = old.rstrip(b"\0").split(b"\r\n")
    tail = old[len(old.rstrip(b"\0")):]
    new = [even(names[r.decode("cp932")][0]) if r.decode("cp932") in names else r for r in rows]
    return b"\r\n".join(new) + tail


def program_items(name, body, base, names, given):
    """Rows for all strings of a program that are a name. A dish has its colour in front; the same words without it are something else (the
    restaurant that ITALY suggests is called like a spaghetti dish)."""
    for at, _, t in survey.strings(body, base, name):
        color, jp = re.fullmatch(r"(C\d)?(.*)", t, re.S).groups()
        if jp in names and at not in given and bool(color) == (names[jp][1] == "dish"):
            yield at, survey.sha(t.encode("cp932")), (f"{{{color}}}" if color else "") + names[jp][0]


if __name__ == "__main__":
    import disc  # noqa: E402
    import lz  # noqa: E402
    d = disc.Disc()
    with open(sys.argv[1], "x", encoding="utf-8", newline="\n") as f:
        for p in d.files:
            if is_menu(p):
                for k, item in enumerate(lz.container(d.read(p))):
                    if re.match(rb"[^\r\n]+\r\n", item[1]) and b"\r\n" in item[1][:120] and survey.kind(item[1])[0] == "text":
                        for n, r in enumerate(dishes(p, item[1])[0], 1):
                            t = [x.decode("cp932") for x in r]
                            f.write(f"{p}#{k}/{n}\t{survey.sha(b'\r\n'.join(r))}\t{t[0]}\t{'/'.join(x for x in t[1:5] if x)}\n")
