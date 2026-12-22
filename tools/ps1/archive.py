"""Archives of an unknown game: find how a big file is divided, list its members, take them out, put changed ones back. General. Needs numpy for the search.

usage: archive.py disc <track 1 or .cue> [archive on the disc]   search on the whole disc: every big file against every other file and against itself
       archive.py find <archive> [other files ...]               the same for unpacked files; "@195" behind the archive's name = its first sector
       archive.py borders <archive>                              no table found: borders guessed from the data (filled-up sectors, chains of packed pieces)
       archive.py list <archive> "<layout>"                      members: number, address, size, room, head, kind, name
       archive.py unpack <archive> "<layout>" <new folder>
       archive.py check <archive> "<layout>"                     rebuild without changes = identical; one member grown = all others found again
       archive.py put <archive> "<layout>" <new folder> <number>=<file> ...     writes the archive and the file with the table, whichever changed
Search: tables of addresses (u32, u16; bytes, 4, 16, 2048; from the start of the archive, from the end of the table, or as sectors of the disc in numbers or in
minutes, seconds, frames), alone or as a field of records up to 64 bytes, with a size field; tables of sizes only; lists of names with a constant distance.
A find is CERTAIN when the last border is exactly the end of the archive, or every member's size leads to the next border; else PROBABLE.
A layout is one line, printed by the search, and goes into game.TABLES (formats.py reads the members through it):
  file=<file with the table, empty = the archive itself> at=<position> n=<entries> step=<bytes a record> width=2|4 start=<field or -1> size=<field or -1>
  unit=<bytes a count> sunit=<unit of the sizes> base=<added to every address> msf=0|1 align=<borders are multiples> end=1 (last entry is only the end)
  names=<file>,<position>,<step>"""
import re
import struct
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
SECTOR = 2048
MAGIC = {b"pBAV": "sound head", b"VABp": "sound bank", b"pQES": "music (SEQ)", b"PS-X": "program", b"\x41\0\0\0": "model (TMD)", b"\x60\x01": "movie"}
NAME = re.compile(rb"[A-Za-z0-9_\\/.:-]{1,60}\.[A-Za-z0-9]{1,4}(?=[;\0 ])")


def up(v, a):
    return (v + a - 1) // a * a


def msf(v):
    """Position on the disc in minutes, seconds, frames (decimal digits in half bytes, as in CdlLOC) -> sector, or -1"""
    m, s, f = v & 255, v >> 8 & 255, v >> 16 & 255
    if v >> 24 or any(x & 15 > 9 or x >> 4 > 9 for x in (m, s, f)) or s > 0x59 or f > 0x74:
        return -1
    return (int(f"{m:x}") * 60 + int(f"{s:x}")) * 75 + int(f"{f:x}") - 150


def to_msf(lba):
    f = lba + 150
    return int(str(f // 4500), 16) | int(str(f // 75 % 60), 16) << 8 | int(str(f % 75), 16) << 16


class Layout:
    """How an archive is divided. The table may lie in another file (then its bytes are asked for by read(name))."""
    FIELDS = dict(file="", at=0, n=0, step=4, width=4, start=0, size=-1, unit=1, sunit=1, base=0, msf=0, align=1, end=0, names="")

    def __init__(self, **q):
        self.__dict__.update({**self.FIELDS, **q})

    @classmethod
    def read(cls, line):
        q = {}
        for part in line.split():
            k, _, v = part.partition("=")
            if k not in cls.FIELDS:
                raise SystemExit(f"layout: unknown word {k!r}")
            q[k] = int(v, 0) if isinstance(cls.FIELDS[k], int) else v
        return cls(**q)

    def __str__(self):
        show = {"at": "{:#x}", "base": "{:#x}"}
        return " ".join(f"{k}=" + show.get(k, "{}").format(getattr(self, k)) for k, v in self.FIELDS.items() if k in ("at", "n") or getattr(self, k) != v)

    def _value(self, t, k, field):
        return struct.unpack_from("<H" if self.width == 2 else "<I", t, self.at + k * self.step + field)[0]

    def members(self, size, t):
        """-> [(address, size)], in the order of the table. size = length of the archive, t = bytes of the file with the table"""
        out, at = [], self.base
        for k in range(self.n):
            long = self._value(t, k, self.size) * self.sunit if self.size >= 0 else None
            if self.start < 0:                                    # only sizes: one member behind the other
                out.append((at, long))
                at = up(at + long, self.align)
                continue
            v = self._value(t, k, self.start)
            v = msf(v) if self.msf else v
            out.append((v * self.unit + self.base, long))
        if self.size >= 0:
            return out
        if self.end:
            size = out.pop()[0]
        ends = sorted({a for a, _ in out} | {size})
        return [(a, next((e for e in ends if e > a), size) - a) for a, _ in out]

    def rooms(self, size, t):
        """-> [bytes from the member's start to the next border]"""
        have = self.members(size, t)
        borders = sorted({a for a, _ in have} | {size})
        return [next((e for e in borders if e > a), size) - a for a, _ in have]

    def rebuild(self, b, t, new):
        """new = {number: bytes}. -> (archive, bytes of the file with the table). Members with the same address stay together; what lies behind a
        member up to the next border stays as it was, unless the member changed (then zeros). Borders keep the alignment of the original."""
        have, rooms = self.members(len(b), t), self.rooms(len(b), t)
        inside = not self.file
        for k in new:
            if [a for a, _ in have].count(have[k][0]) > 1 and any(have[j][0] == have[k][0] and new.get(j) != new[k] for j in range(len(have))):
                raise SystemExit(f"member {k} shares its place with another one: give both the same content")
        order = sorted({a: k for k, (a, _) in enumerate(have) if k in new or True}.items())
        first = order[0][0] if order else len(b)
        out, moved = bytearray(b[:first]), {}
        for a, k in order:
            data = next((new[j] for j in range(len(have)) if have[j][0] == a and j in new), None)
            moved[a] = len(out)
            if data is None:
                out += b[a:a + rooms[k]]
            else:
                out += data.ljust(rooms[k], b"\0") if len(data) <= rooms[k] and self.start >= 0 else data + bytes(up(len(data), self.align) - len(data))
        moved[len(b)] = len(out)
        w = bytearray(out if inside else t)
        code = "<H" if self.width == 2 else "<I"

        def put(k, field, v):
            if v >> 8 * self.width:
                raise SystemExit(f"member {k}: {v} does not fit into the table")
            struct.pack_into(code, w, self.at + k * self.step + field, v)

        for k in range(self.n):
            last = self.end and k == self.n - 1
            if self.start >= 0:
                old = len(b) if last else have[k][0]
                if last:
                    v = self._value(t, k, self.start)
                    old = (msf(v) if self.msf else v) * self.unit + self.base
                    if old != len(b):
                        moved.setdefault(old, old + len(out) - len(b))
                if moved[old] != old:
                    v, rest = divmod(moved[old] - self.base, self.unit)
                    if rest:
                        raise SystemExit(f"member {k}: address {moved[old]:#x} is no multiple of {self.unit}")
                    put(k, self.start, to_msf(v) if self.msf else v)
            if self.size >= 0 and k in new and len(new[k]) != have[k][1]:
                put(k, self.size, up(len(new[k]), self.sunit) // self.sunit)
        return (bytes(w), bytes(w)) if inside else (bytes(out), bytes(w))

    def titles(self, read):
        if not self.names:
            return []
        name, at, step = self.names.split(",")
        t = read(name)
        return [t[p:p + 64].split(b"\0")[0].decode("ascii", "replace") for p in (int(at, 0) + k * int(step, 0) for k in range(self.n))]


# ---- search

def _runs(ok, least, values=None, far=0):
    """Stretches where ok holds at least this often; with values: only those that also grow by more than far"""
    import numpy as np
    e = np.concatenate([[-1], np.flatnonzero(~ok), [len(ok)]])
    long = np.diff(e) - 1
    pick = long >= least
    if values is not None:
        pick &= values[np.minimum(e[1:], len(values) - 1)] - values[np.minimum(e[:-1] + 1, len(values) - 1)] > far
    return [(int(e[k]) + 1, int(e[k + 1])) for k in np.flatnonzero(pick)]


def _msfs(w):
    import numpy as np
    m, s, f = w & 255, w >> 8 & 255, w >> 16 & 255
    good = (w >> 24 == 0) & (s <= 0x59) & (f <= 0x74)
    for x in (m, s, f):
        good &= (x & 15) < 10
        good &= (x >> 4) < 10
    d = lambda x: (x >> 4) * 10 + (x & 15)  # noqa: E731
    return np.where(good, (d(m) * 60 + d(s)) * 75 + d(f) - 150, -1)


def evidence(b, places):
    """How much a list of borders looks like borders: share with zeros or fill before and a head that several members share, less the same at places nearby"""
    def share(ps):
        ps = [p for p in ps if 8 <= p <= len(b) - 4]
        if not ps:
            return 0.0
        heads = Counter(b[p:p + 3] for p in ps)
        return sum((b[p - 4:p] == b"\0\0\0\0" and b[p:p + 4] != b"\0\0\0\0") or (heads[b[p:p + 3]] > 1 and b[p:p + 3] != b"\0\0\0") for p in ps) / len(ps)
    places = sorted(set(places))[:600]
    return share(places) - share([p + 20 for p in places])


class Late(Exception):
    """The time for a search is used up"""


def search(b, t, name="", lba=None, least=3, until=None):
    """Tables of the archive b in the bytes t (name = "": t is the archive itself). -> [(points, words, Layout)]. until = time.monotonic() at which it gives up (Late)"""
    import numpy as np
    size, found = len(b), []
    own = not name
    t = t[:1 << 18 if own else 1 << 21]

    def add(points, words, q):
        q.file = name
        found.append((points, words, q))

    def judge(v, p, step, width, start, unit, mode, a, z, counted=0):
        """v = borders in bytes, entries a..z of this column; p = position of the first field in t; counted = number of entries stated in front of the table (-1: some other number stood there)"""
        s = v[a:z + 1]
        while len(s) > 1 and s[1] == s[0]:                       # zeros in front of the table
            s, a, p = s[1:], a + 1, p + step
        while len(s) > 1 and s[-1] == s[-2]:
            s, z = s[:-1], z - 1
        # a number in front of the addresses (their count, the size of a record) is not the first of them: then the next one lies at the end of the table
        if own and not counted and unit == 1 and mode == "rel" and len(s) > least and p - start < 64:
            behind, count = p + (len(s) - 1) * step, int(s[0])
            fits = step == 4 and 3 <= count < len(s) and int(s[1]) >= p + 4 + 4 * count and (count == len(s) - 1 or int(s[1]) != p - start + len(s) * step)
            from_end = not int(s[0]) and any(up(behind + step, y) + int(s[-1]) == size for y in (1, 4, 16, SECTOR))      # a real 0: counted from the end of the table
            if fits or not from_end and int(s[0]) < min(behind, SECTOR) <= int(s[1]) and int(s[0]) != p - start + len(s) * step:
                return judge(v, p + step, step, width, start, unit, mode, a + 1, a + count if fits else z, count if fits else -1)
        # the first address is exactly the end of the table: this says how long the table is, even if the data behind it goes on rising
        head = own and mode == "rel" and unit == 1 and p - start <= 16 and (int(s[0]) - (p - start)) % step == 0 and (int(s[0]) - (p - start)) // step
        exact = bool(head) and step <= 8 and 3 <= head <= len(s)
        if exact:
            s = s[:head]
        elif counted > 0 and counted == len(s):                      # the number in front is exactly the number of addresses
            exact = True
        n = len(s)
        if (n < least or len(set(s.tolist())) < least) and not exact:
            return
        behind = p - start + n * step                            # end of the table
        base = 0
        if own and int(s[0]) == 0 and size - int(s[-1]) >= behind and p < SECTOR:     # counted from the end of the table
            base = next((x for x in (up(behind, y) for y in (1, 4, 16, 2048)) if x + int(s[-1]) == size), 0)
        first, last = int(s[0]) + base, int(s[-1]) + base
        begins = first == 0 or own and 0 <= first - behind < SECTOR
        whole = last == size
        few = 3 if own and p - start < 16 and step <= 8 and unit in (1, 2048) else 6                 # a short list counts only at the very start of the archive itself
        if n < few and not exact:
            return
        q = Layout(at=p, n=n, step=step, width=width, unit=unit, base=base, msf=int(mode == "msf"))
        if mode != "rel":
            q.base = -lba * SECTOR
        gaps = s[1:] - s[:-1]
        q.align = next(x for x in (2048, 1024, 512, 256, 128, 64, 32, 16, 8, 4, 2, 1) if not (s % x).any())
        # a size beside it?
        best = None
        for f in sorted(range(width - step, step, width), key=abs):       # the size may stand before or behind the address
            c = p + f
            if not f or c < 0 or c + (n - 1) * step + width > len(t):
                continue
            col = np.frombuffer(t, "<u2" if width == 2 else "<u4", count=max(0, min((len(t) - c) // width, n * step // width)), offset=c)[::step // width].astype(np.int64)[:n]
            if len(col) < n or not col.any():
                continue
            for su in (1, unit, 4, 2048):
                z2 = col * su
                rest = gaps - z2[:-1]
                if (rest >= 0).all() and (rest < max(q.align, 4)).all() and last + int(z2[-1]) <= up(size, max(q.align, 4)) and (z2[:-1] > 0).mean() > 0.5:
                    best = f, su, last + int(z2[-1])
                    break
            if best:
                break
        if best:
            q.at, q.start, q.size, q.sunit = p + min(0, best[0]), max(0, -best[0]), max(0, best[0]), best[1]
            closed = size - best[2] < max(q.align, 4)
            if closed and begins and len(set((gaps[:-1] if n > 3 else gaps).tolist())) >= min(3, n - 1):      # 0, 1, 2, 3 ... with ones beside it is a numbering
                add(100 + n, "CERTAIN: every size leads to the next border, the last one to the end", q)
            elif n >= 8 and best[2] - first > size // 2:
                add(50 + min(n, 30), f"PROBABLE: every size leads to the next border, covers {first:#x} to {best[2]:#x} of {size:#x}", q)
        elif exact and not whole:
            add(95 + n, "CERTAIN: " + ("the number in front fits" if counted > 0 else "the first address is the end of the table"), q)
        elif whole and (begins or n >= 12):
            q.end = 1
            if not own and n > 3 and int(abs(gaps[1:] - gaps[:-1]).max()) <= 2 * unit:             # even steps: a curve or a numbering reaches every size by chance
                add(30, "PROBABLE: ends at the end of the archive, but all steps are even (perhaps a curve or a numbering)", q)
                return
            if evidence(b, s.tolist()) > -0.2:
                add(90 + n, "CERTAIN: ends exactly at the end of the archive" if begins else "PROBABLE: ends exactly at the end of the archive", q)
        elif n >= 6 and unit in (1, 2048) and begins and last > size * 0.8 and last < size:
            e = evidence(b, (s + base).tolist())
            if e > (0.3 if q.align >= SECTOR else 0.4):
                add(40 + min(n, 20) + 20 * e, f"PROBABLE: starts right, covers {last / size:.0%}, borders look {'right' if e > 0.3 else 'doubtful'} ({e:.2f})", q)
        elif n >= 6 and mode != "rel" and last - first > size * 0.8 and evidence(b, s.tolist()) > 0.3:
            add(45, "PROBABLE: sectors of the disc", q)

    for width in (4, 2):
        for shift in range(0, 4 if width == 4 else 2, 2):
            count = (len(t) - shift) // width
            if count < least:
                continue
            w = np.frombuffer(t, "<u4" if width == 4 else "<u2", count=count, offset=shift).astype(np.int64)
            views = [(u, "rel", w * u) for u in ((1, 4, 16, 2048) if width == 4 else (4, 8, 16, 2048))]
            if lba is not None and width == 4:
                views += [(2048, "abs", (w - lba) * 2048), (2048, "msf", (_msfs(w) - lba) * 2048)]
            for unit, mode, v in views:
                inside = (v >= 0) & (v <= size)
                if not inside.any():
                    continue
                for st in range(1, (64 if width == 4 else 32) // width + 1):
                    if until and time.monotonic() > until:
                        raise Late
                    for off in range(st):
                        s = v[off::st]
                        if len(s) < least:
                            continue
                        i = inside[off::st]
                        ok = (s[1:] >= s[:-1]) & i[1:] & i[:-1]
                        for a, z in _runs(ok, 1 if own else 5, s, 0 if own else size // 2):
                            if own and shift + a * st * width > 64:         # a table of its own stands at the head
                                continue
                            lead = off * width                                # place of the field in its record
                            judge(s, shift + a * st * width + lead, st * width, width, lead, unit, mode, a, z)
    # sizes only: a stretch whose sum is the whole archive, and the fill behind every member is zeros
    if len(t) <= 1 << 21:
        w = np.frombuffer(t, "<u4", count=len(t) // 4).astype(np.int64)
        for st in range(1, 9):
            if until and time.monotonic() > until:
                raise Late
            for off in range(st):
                s = w[off::st]
                if len(s) < 4:
                    continue
                good = (s > 0) & (s < size)
                for a, z in _runs(good, 4):
                    c = s[a:z]
                    for al in (2048, 4, 1):
                        r = up(c, al)
                        P = np.concatenate([[0], np.cumsum(r)])
                        at = 4 * (off + a * st)
                        if own:                                                    # the members begin behind the table
                            if at > 16:
                                continue
                            behind = [up(at + 4 * st * k, al) for k in range(len(P))]
                            good_n = [k for k in range(4, len(P)) if P[k] + behind[k] in (size, up(size, al)) and len(set(c[:k].tolist())) > 2
                                      and (al < 2048 or sum(not any(b[int(behind[k] + P[i] + c[i]):int(behind[k] + P[i + 1])]) for i in range(k)) > 0.9 * k)]
                            if good_n:
                                k = good_n[0]
                                add(80 + min(k, 20), "CERTAIN: sizes, sum and table = archive", Layout(at=at, n=k, step=4 * st, start=-1, size=0, align=al, base=behind[k]))
                                break
                            continue
                        j = np.searchsorted(P, P + up(size, al))
                        hit = np.flatnonzero((j < len(P)) & (P[np.minimum(j, len(P) - 1)] == P + up(size, al)) & (j - np.arange(len(P)) >= 4))
                        for i in hit[:50]:
                            n = int(j[i] - i)
                            begin = P[i:i + n] - P[i]
                            ends = begin + c[i:i + n]
                            slack = [(int(e), int(g)) for e, g in zip(ends, begin + r[i:i + n]) if g > e]
                            clean = sum(not any(b[e:g]) for e, g in slack) / len(slack) if slack else 0
                            ev = evidence(b, begin.tolist())
                            if len(slack) >= 3 and clean > 0.9 or ev > 0.5 and n >= 5:
                                add(70 + min(n, 20), f"CERTAIN: sizes, sum = archive; fill behind the members is zeros in {clean:.0%} of {len(slack)}" if clean > 0.9 else f"PROBABLE: sizes ({ev:.2f})",
                                    Layout(at=int(at + 4 * st * i), n=n, step=4 * st, start=-1, size=0, align=al))
                        if hit.size:
                            break
    # one entry for every table: the finest one with the most entries
    best, out = sorted(found, key=lambda x: (-x[0], x[2].step)), []
    for x in best:
        q, span = x[2], lambda q: (q.at, q.at + q.n * q.step)
        if all(span(q)[1] <= span(y[2])[0] or span(q)[0] >= span(y[2])[1] for y in out):
            out.append(x)
    return out[:8]


def name_lists(t, least=5):
    """Lists of file names with a constant distance: (position, step, number, first name, last name)"""
    hits = [(m.start(), m.group().decode()) for m in NAME.finditer(t)] if t.count(b".") * 8 < len(t) else []
    hits = [(p, s) for p, s in hits if re.search(r"[A-Za-z]{2}", s)]
    out, i = [], 0
    while i + least <= len(hits):
        step = hits[i + 1][0] - hits[i][0]
        j = i + 1
        while j + 1 < len(hits) and hits[j + 1][0] - hits[j][0] == step:
            j += 1
        if j - i + 1 >= least:
            out.append((hits[i][0], step, j - i + 1, hits[i][1], hits[j][1]))
        i = max(j, i + 1)
    return out


def chain(b, methods, most=100000):
    """Packed pieces one behind the other from the start of b: -> (method, [(address, packed size, size)])"""
    best = "", []
    for name, method in methods.items():
        p, got = 0, []
        while p < len(b) and len(got) < most:
            for al in (1, 2, 4, 16, 2048):
                q = up(p, al)
                if any(b[p:q]):
                    break
                try:
                    data, end, _ = method(b, q)
                except (ValueError, IndexError, struct.error):
                    continue
                got.append((q, end - q, len(data)))
                p = end
                break
            else:
                break
            if got and got[-1][0] + got[-1][1] != p:
                break
        if len(got) > len(best[1]):
            best = name, got
    return best


def borders(b, fill=16):
    """Without a table: sector borders where the sector before ends in zeros and something begins"""
    return [0] + [p for p in range(SECTOR, len(b), SECTOR) if not any(b[p - fill:p]) and any(b[p:p + fill])]


def kind(d):
    for m, k in MAGIC.items():
        if d.startswith(m):
            return k
    if d[:4] == b"\x10\0\0\0" and len(d) > 20 and d[4] in (0, 1, 2, 3, 8, 9) and d[5:8] == b"\0\0\0":
        return "picture (TIM)"
    n = min(len(d) // 4, 4096)
    if n >= 32:
        w = struct.unpack_from(f"<{n}I", d)
        jr = sum(x == 0x03E00008 for x in struct.unpack_from(f"<{len(d) // 4}I", d))
        frames = sum(x >> 16 == 0x27BD for x in struct.unpack_from(f"<{len(d) // 4}I", d))
        if jr > 2 and frames > 2:
            return f"code ({jr} functions)"
        if sum(0x80010000 <= x < 0x80200000 for x in w) * 3 > n:
            return "addresses"
    return ""


def inner(b):
    """Table at the start of a member, the common form only (cheap enough for thousands of members)"""
    import first_look
    return first_look.table(b)


def link_names(q, texts):
    """Add the list of names that has about as many entries as the table"""
    want = q.n - q.end
    for name, t in texts.items():
        for at, step, n, *_ in name_lists(t):
            if abs(n - want) <= max(2, want // 50):
                q.names = f"{name},{at:#x},{step:#x}"
                return n
    return 0


def report(path, b, texts, lba=None, out=print, seconds=None):
    """Search in the archive itself and in texts = {name: bytes}, programs first; prints and returns the layouts, best first. seconds = limit; what could not be searched is said"""
    if not any(b):
        return []                                             # an empty file fits every table
    until, found, left = seconds and time.monotonic() + seconds, [], []
    for name, t in [("", b), *sorted(texts.items(), key=lambda x: (x[1][:8] != b"PS-X EXE", len(x[1])))]:
        if name == path or len(t) < 16:
            continue
        try:
            found += search(b, t, name, lba, until=until)
        except Late:
            left.append(name or path)
    if left:
        out(f"  time limit of {seconds:.0f} seconds: {len(left)} files not searched to the end ({', '.join(left[:4])} ...); archive.py find without a limit does it")
    found.sort(key=lambda x: -x[0])
    if found and found[0][1].startswith("CERTAIN"):
        found = [x for x in found if x[1].startswith("CERTAIN")]
    for points, words, q in found[:6]:
        n = link_names(q, texts) if points >= 60 else 0
        out(f"  {words}; {q.n - q.end} members" + (f", {n} names" if n else ""))
        out(f"    {q}")
    return found


def fixed_places(files, programs):
    """Does the program know the sectors of files by number? files = {name: sector}; -> {program: (numbers found, msf found)}"""
    out = {}
    for name, t in programs.items():
        w = set(struct.unpack_from(f"<{len(t) // 4}I", t))
        big = {n: a for n, a in files.items() if a > 255}
        out[name] = sum(a in w for a in big.values()), sum(to_msf(a) in w for a in big.values()), sum(a + 1 in w for a in big.values()), len(big)
    return out


def main():
    what, target = sys.argv[1], sys.argv[2]
    if what == "disc":
        import first_look
        d = first_look.open_image(target)
        data = {n: d.data(*at) for n, at in d.files.items() if at[1] and not d.stream(*at) and at[1] < 1 << 26}
        small = {n: t for n, t in data.items() if len(t) <= 1 << 21}
        programs = {n: t for n, t in data.items() if t[:8] == b"PS-X EXE"}
        for n, (a, m, control, big) in fixed_places({n: at[0] for n, at in d.files.items()}, programs).items():
            print(f"{n}: contains the sector of {a} of {big} files as a number, of {m} as minutes and seconds (chance: about {control})")
        only = sys.argv[3:]
        for n, b in data.items():
            if (n in only) if only else len(b) >= 1 << 18 and n not in programs and b[:4] != b"\x10\0\0\0":
                print(f"{n}, {len(b):,} bytes")
                near = small if only else {k: t for k, t in small.items() if k in programs or len(t) <= 1 << 16 or Path(k).stem == Path(n).stem}
                if not report(n, b, near, d.files[n][0]):
                    print("    no table found (borders: archive.py borders)")
        return
    lba = None
    if "@" in target:
        target, _, x = target.rpartition("@")
        lba = int(x)
    path = Path(target)
    b = path.read_bytes()
    if what == "find":
        texts = {p.name: p.read_bytes() for p in map(Path, sys.argv[3:]) if p.is_file() and p.stat().st_size <= 1 << 21}
        if not report(path.name, b, texts, lba):
            print("no table found")
        return
    if what == "borders":
        import first_look
        name, got = chain(b, first_look.METHODS)
        if len(got) > 1:
            print(f"chain of {len(got)} packed pieces, {name}, up to {got[-1][0] + got[-1][1]:#x} of {len(b):#x}")
        ps = borders(b)
        print(f"{len(ps)} sector borders behind zeros:", " ".join(f"{p:x}" for p in ps[:400]))
        return
    q = Layout.read(sys.argv[3])

    def read(name):
        """a file of the table: beside the archive or further up"""
        for up_ in (path.parent, *path.parents[:4]):
            if (up_ / name).is_file():
                return (up_ / name).read_bytes()
        raise SystemExit(f"{name} not found beside {path}")

    t = read(q.file) if q.file else b
    have, rooms, names = q.members(len(b), t), q.rooms(len(b), t), q.titles(read)
    if what == "list":
        print("number\taddress\tsize\troom\thead\tkind\tinner table\tname")
        for k, ((a, n), room) in enumerate(zip(have, rooms)):
            m = b[a:a + n]
            print(k, f"{a:#x}", n, room, m[:8].hex(), kind(m), len(inner(m)) or "", names[k] if k < len(names) else "", sep="\t")
    elif what == "unpack":
        out = Path(sys.argv[4])
        out.mkdir(parents=True)
        for k, (a, n) in enumerate(have):
            tail = re.sub(r"[^A-Za-z0-9_.-]", "_", names[k]) if k < len(names) else "bin"
            (out / f"{k:04}_{tail}").write_bytes(b[a:a + n])
        print(len(have), "members")
    elif what == "check":
        same = q.rebuild(b, t, {}) == (b, t)
        again = q.rebuild(b, t, {k: b[a:a + n] for k, (a, n) in enumerate(have)})
        k = max(range(len(have)), key=lambda k: have[k][1] * (k < len(have) // 2 + 1))
        old = b[have[k][0]:have[k][0] + have[k][1]]
        grown = old + b"\x55" * (rooms[k] - len(old) + 5000)
        twins = {j: grown for j, m in enumerate(have) if m[0] == have[k][0]}
        nb, nt = q.rebuild(b, t, twins)
        after = q.members(len(nb), nt)
        right = all(nb[a:a + n] == b[x:x + y] for j, ((a, n), (x, y)) in enumerate(zip(after, have)) if j not in twins)
        got = nb[after[k][0]:after[k][0] + len(grown)] == grown
        print(f"rebuilt without changes: {'identical' if same else 'DIFFERENT'}; with every member put again: {'identical' if again == (b, t) else 'different (something other than zeros behind the members)'}")
        print(f"member {k} grown by {len(nb) - len(b)} bytes: {'found' if got else 'LOST'}, the other {len(have) - len(twins)} {'all found' if right else 'DAMAGED'}")
        sys.exit(0 if same and got and right else 1)
    elif what == "put":
        out = Path(sys.argv[4])
        new = {int(x.partition("=")[0]): Path(x.partition("=")[2]).read_bytes() for x in sys.argv[5:]}
        for k in new:
            print(f"member {k}: {have[k][1]} -> {len(new[k])} bytes, room {rooms[k]}")
        nb, nt = q.rebuild(b, t, new)
        out.mkdir(parents=True)
        (out / path.name).write_bytes(nb)
        if q.file:
            (out / Path(q.file).name).write_bytes(nt)
        print(f"archive {len(b)} -> {len(nb)} bytes")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit(__doc__)
    main()
