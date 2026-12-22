"""English for the strings inside the programs. A text stays in its place if it fits: the room is the original string, or the whole field if it
stands in a table with fixed fields (game.SLOTS). When a text is longer, all strings to which only pointers in the data lead are packed anew into
the room that they have together, and the pointers are changed. Any other text that is too long stops the build."""
import struct

import font
import game
import mips
import survey
import textcode


class NoRoom(Exception):
    """The texts of a program are longer than the originals together"""


def references(body, base):
    """-> {address: places in the data that hold it}, addresses that the code makes itself"""
    words = struct.unpack(f"<{len(body) // 4}I", body[:len(body) // 4 * 4])
    lo, hi = survey.code_area(body)
    data = {}
    for k, w in enumerate(words):
        if not lo <= 4 * k < hi and base <= w < base + len(body):
            data.setdefault(w, []).append(base + 4 * k)
    gp = next(((w & 0xFFFF) << 16) + mips.lo(words[k + j]) for k, w in enumerate(words) if w >> 16 == 0x3C1C
              for j in range(1, 8) if words[k + j] >> 16 == 0x279C)
    return data, sorted({a for a, w in mips.pairs(words, lo // 4, hi // 4, gp)})


def field(name, body, base, at, room):
    """Room of a string: its own bytes, or its field in a table."""
    for first, last, step in game.SLOTS.get(name, []):
        if first <= at <= last and (at - first) % step == 0:
            p = at - base
            if any(body[p + len(body[p:].split(b"\0")[0]):p + step]):
                raise SystemExit(f"{name}@{at:08X}: the field is not empty behind the text")
            return step, True
    return room, False


def write(name, exe, items):
    """exe with the English texts. items = [(address, sha of the original, English)] -> new exe, report"""
    body, base, out, report = exe[2048:], textcode.u32(exe, 24), bytearray(exe), []
    known = {at: (room, survey.sha(t.encode("cp932")), t) for at, room, t in survey.strings(body, base, name)}
    data, code = references(body, base)
    movable = []

    def put(at, b, room):
        p = at - base + 2048
        out[p:p + room] = b.ljust(room, b"\0")
    for at, sha, en in items:
        where = f"{name}@{at:08X}"
        room, have, jp = known.get(at, (0, None, ""))
        if have != sha:
            raise SystemExit(f"{where}: the original text is another one")
        if font.PLACE.findall(jp) != font.PLACE.findall(en):
            raise SystemExit(f"{where}: the places for names (%s) differ from the original")
        if have in game.CARD and any(c in font.CODE or c in font.CODE2 for c in en):
            raise SystemExit(f"{where}: memory card title, full-width letters only")
        room, fixed = field(name, body, base, at, room)
        b = font.encode(en) + b"\0"
        free = not fixed and at in data and not any(at <= x < at + room for x in code) and not any(x in data for x in range(at + 1, at + room))
        if free:
            movable.append((at, b, room))
        elif len(b) <= room:
            put(at, b, room)
        else:
            raise SystemExit(f"{where}: {len(b) - 1} bytes, room for {room - 1}: {en}")
    if all(len(b) <= room for _, b, room in movable):
        for at, b, room in movable:
            put(at, b, room)
        return bytes(out), report
    areas = []                                                    # neighbouring strings make one area; all texts are packed into the areas
    for at, _, room in sorted(movable):
        put(at, b"", room)
        if areas and areas[-1][1] + areas[-1][0] == at:
            areas[-1][0] += room
        else:
            areas.append([room, at])
    for at, b, room in sorted(movable, key=lambda x: (-len(x[1]), x[0])):
        fit = min((a for a in areas if a[0] >= len(b)), default=None)
        if fit is None:
            raise NoRoom(f"{name}@{at:08X}: {len(b) - 1} bytes and no place left; largest {max(a[0] for a in areas)}")
        put(fit[1], b, len(b))
        for p in data[at]:
            struct.pack_into("<I", out, p - base + 2048, fit[1])
        fit[0] -= len(b)
        fit[1] += len(b)
    report.append(f"{name}: {len(movable)} strings packed again, {sum(a[0] for a in areas)} bytes left")
    return bytes(out), report
