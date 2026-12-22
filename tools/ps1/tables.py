"""Wine catalogue, cheese catalogue and wine school: files whose fields are separated by commas. The game drops bytes up to 0x20 there and knows
no code but R. We write only the fields that the player sees; every other byte (numbers, prices, picture names, shares) comes from the original.

Rows of a text file: id <TAB> sha1 <TAB> fields separated by " | ", in the order of FIELDS. Ids: WC_DAT/WC_DAT.BIN#27 for an entry,
WS_DAT/WS_DAT.BIN#13/5 for the fifth item of a piece. The two lists (WC#303, CC#7) are made from the names of the entries.

usage: tables.py <new file>       list of all entries with their Japanese text (private)"""
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import font  # noqa: E402

WC, CC, WS = "WC_DAT/WC_DAT.BIN", "CC_DAT/CC_DAT.BIN", "WS_DAT/WS_DAT.BIN"
GAP = b"\x81\x40"
# field: bytes, lines, pixels of a line (with the margin); place in the entry
NAME = ("name", 59, 1, 288)
FIELDS = {
    WC: [(NAME, 2), (("class", 59, 1, 290), 3), (("origin", 119, 2, 464), 7)]
        + [((f"grape {i}", 59, 1, 190), 7 + i) for i in range(1, 5)] + [(("text", 399, 10, 352), 14)],
    CC: [(("name", 59, 1, 280), 2), (("text", 331, 7, 446), 5)],
}
ENTRY = {WC: (17, 18), CC: (8,)}      # parts between the commas of an entry
HEADING = {WC: 384, CC: 400}            # width of the name over the page; every letter is one pixel wider there
LISTS = {WC: (303, 27), CC: (7, 9)}     # piece with the list, piece of the first entry
ROOM = {WC: 0x75000, CC: 0x52000, WS: 0x60000}       # the whole file lies in memory from 0x80100000 (WS: 0x80120000) up to the next thing
TERM = re.compile(rb",([^,]*),([^,]*),(?:[a-f],)?(?:\r\n)*")
QUESTION = re.compile(rb",([^,]*),([^,]*),([^,]*),([^,]*),\r\n([^,]*),(?:\r\n)*")
ITEMS = {13: (TERM, [("term", 49, 1, 240), ("text", 119, 3, 240)])}
ITEMS |= {k: (QUESTION, [("answer", 39, 1, 240)] * 3 + [("question", 119, 3, 240)]) for k in range(14, 20)}


def sha(b):
    return hashlib.sha1(b).hexdigest()[:12]


def encode(where, text, limit, glyphs):
    what, size, lines, pixels = limit
    if re.search(r"\{(?!R\})", text) or "\\n" in text:
        raise SystemExit(f"{where} {what}: only {{R}} may be used here")
    if lines > 2:
        text = font.wrap(text, pixels, glyphs)
    b, rows = font.encode(text), text.split("{R}")
    wide = max(font.width(r, glyphs) for r in rows)
    if len(b) > size or len(rows) > lines or wide > pixels:
        raise SystemExit(f"{where} {what}: {len(b)} bytes, {len(rows)} lines, {wide} pixels; limit {size}, {lines}, {pixels}")
    if any(c <= 0x20 or c == 0x2C for c in b):
        raise SystemExit(f"{where} {what}: a byte that the game would drop")
    return b


def entry(path, k, old, fields, glyphs):
    part, where = old.split(b","), f"{path}#{k}"
    if len(fields) != len(FIELDS[path]):
        raise SystemExit(f"{where}: {len(fields)} fields instead of {len(FIELDS[path])}")
    for (limit, at), text in zip(FIELDS[path], fields):
        before = part[at].rstrip(b"\r\n")
        if bool(text) != bool(before):
            raise SystemExit(f"{where} {limit[0]}: empty in one language only")
        b = encode(where, text, limit, glyphs)
        if limit[0].startswith("grape") and text:
            if before.count(GAP) != 1 and GAP not in before:
                raise SystemExit(f"{where}: no space before the share")
            if "{R}" in text:
                raise SystemExit(f"{where}: a grape has one line")
            b += (font.encode(" ") if len(b) % 2 else b"") + before[before.rindex(GAP):]      # the game looks for the space two bytes at a time
        if limit[0] == "name" and font.width(text, glyphs) - font.INDENT + len(text) > HEADING[path]:
            raise SystemExit(f"{where}: name too wide for the heading")
        part[at] = b + b"\r\n"
    return b",".join(part)


def names(path, old, pieces, fields):
    """The list of names. Wines: the row is the place of the entry; cheeses: a number in the row. The Japanese names must agree first."""
    k, out = LISTS[path][1] - 1, []
    for line in old.split(b"\r\n"):
        part = line.split(b",")
        if len(part) > 4:
            k = k + 1 if path == WC else int(part[-2])
            if pieces[k].split(b",")[2].rstrip(b"\r\n") != part[3]:
                raise SystemExit(f"{path}: the list does not agree with entry #{k}")
            if k in fields:
                part[3] = font.encode(fields[k][0])
        out.append(b",".join(part))
    return b"\r\n".join(out)


def items(k, old):
    """Matches of all items in a piece of the wine school; together with the headline they cover it without a gap."""
    found = list(ITEMS[k][0].finditer(old))
    at = found[0].start()
    for m in found:
        if m.start() != at:
            raise SystemExit(f"{WS}#{k}: unknown form at {at}")
        at = m.end()
    if old[at:].strip(b"\0\r\n"):
        raise SystemExit(f"{WS}#{k}: unknown form at {at}")
    return found


def school(k, old, rows, glyphs):
    out, at = [], 0
    for n, m in enumerate(items(k, old), 1):
        if n not in rows:
            continue
        have, fields = rows[n]
        where = f"{WS}#{k}/{n}"
        if sha(m[0]) != have:
            raise SystemExit(f"{where}: the original text is another one")
        limits = ITEMS[k][1]
        if len(fields) != len(limits):
            raise SystemExit(f"{where}: {len(fields)} fields instead of {len(limits)}")
        new = [encode(where, t, lim, glyphs) for t, lim in zip(fields, limits)]
        if k > 13 and sum(map(len, new[:3])) + 2 > 119:
            raise SystemExit(f"{where}: the three answers together are longer than 119 bytes")
        for g, b in zip(range(1 if k == 13 else 2, 6), new):
            out += [old[at:m.start(g)], b]
            at = m.end(g)
    return b"".join(out) + old[at:]


def write(path, pieces, rows, glyphs):
    """-> {piece: new bytes}. pieces = all original pieces, rows = {"27" or "13/5": (sha, text)}"""
    new, parts = {}, {}
    rows = {k: (have, [x.strip(" ") for x in en.split("|")]) for k, (have, en) in rows.items()}
    if path == WS:
        for i, row in rows.items():
            k, n = map(int, i.split("/"))
            parts.setdefault(k, {})[n] = row
        for k, r in parts.items():
            if max(r) > len(items(k, pieces[k])):
                raise SystemExit(f"{path}#{k}: no item {max(r)}")
            new[k] = school(k, pieces[k], r, glyphs)
        return new
    for i, (have, fields) in rows.items():
        k = int(i)
        if sha(pieces[k]) != have:
            raise SystemExit(f"{path}#{k}: the original text is another one")
        new[k] = entry(path, k, pieces[k], fields, glyphs)
    k = LISTS[path][0]
    new[k] = names(path, pieces[k], pieces, {int(i): f for i, (_, f) in rows.items()})
    return new


def listing(path, pieces):
    """All rows with the Japanese text, for the translators."""
    def show(b):
        return re.sub(r"[\r\n\t\0]", "", b.decode("cp932", "replace"))
    if path == WS:
        for k in sorted(ITEMS):
            for n, m in enumerate(items(k, pieces[k]), 1):
                yield f"{path}#{k}/{n}", sha(m[0]), " | ".join(show(g) for g in (m.groups() if k == 13 else m.groups()[1:]))
        return
    for k, b in enumerate(pieces):
        part = b.split(b",")
        if part[0] == b"" and len(part) in ENTRY[path] and k != LISTS[path][0]:
            yield f"{path}#{k}", sha(b), " | ".join(show(part[at]) for _, at in FIELDS[path])


if __name__ == "__main__":
    import disc  # noqa: E402
    import lz  # noqa: E402
    d = disc.Disc()
    with open(sys.argv[1], "x", encoding="utf-8", newline="\n") as f:
        for p in (WC, CC, WS):
            for row in listing(p, [x[1] for x in lz.container(d.read(p))]):
                f.write("\t".join(row) + "\n")
