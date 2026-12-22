"""Find the places of one version of a program in another version (reissue, other region, demo), so that patches and texts work for both.

usage: port.py <program A> <program B> <address in A> ...          prints address in A, address in B, how sure
       port.py <program A> <program B> --strings <strings.tsv> <out.tsv>      the same table for B (room checked again in B)
Code is lined up by instructions without their addresses; data follows from the instructions that load its address (votes). Offsets from gp: gp+<hex>.
"no place" means: not found, look by hand; for code the line then names the places of the nearest code before and after it, which hold the same functions
in the same order. A variable that is reached from gp is found through gp by its plain address too. An address in code counts only if the instructions around it are the same in both."""
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

WINDOW = 10


def words(b):
    base, size = struct.unpack_from("<II", b, 24)
    return base, struct.unpack_from(f"<{min(size, len(b) - 2048) // 4}I", b, 2048)


def shape(w):
    """An instruction without what the linker fills in"""
    op = w >> 26
    if op in (2, 3):
        return op << 26
    if op == 15 or op in (9, 13) or 32 <= op < 47:                        # lui, addiu, ori, loads and stores; the stack keeps its offsets
        return w if w >> 21 & 31 in (29, 30) and op != 15 else w & 0xFFFF0000
    return w


def gp_of(b):
    _, w = words(b)
    for v, x in zip(w, w[1:]):
        if v >> 16 == 0x3C1C and x >> 16 == 0x279C:                       # lui gp / addiu gp: the start-up code
            return ((v & 0xFFFF) << 16) + ((x & 0xFFFF) ^ 0x8000) - 0x8000
    return 0


class Port:
    def __init__(self, a, b):
        self.a, self.b, (self.base_a, x), (self.base_b, y) = a, b, words(a), words(b)
        p, q = [shape(w) for w in x], [shape(w) for w in y]
        at = []
        for s in (p, q):
            seen = {}
            for i in range(len(s) - WINDOW):
                key = tuple(s[i:i + WINDOW])
                seen[key] = -1 if key in seen else i
            at.append(seen)
        self.code, self.votes, self.gp = {}, defaultdict(Counter), defaultdict(Counter)
        for key, i in sorted(at[0].items(), key=lambda k: k[1]):
            j = at[1].get(key, -1)
            if i < 0 or j < 0 or i in self.code or len(set(key)) < 5:
                continue
            while i and j and p[i - 1] == q[j - 1] and i - 1 not in self.code:
                i, j = i - 1, j - 1
            high_a, high_b = {}, {}
            while i < len(p) and j < len(q) and p[i] == q[j] and i not in self.code:
                self.code[i] = j
                self.follow(x[i], y[j], high_a, high_b)
                i, j = i + 1, j + 1

    def follow(self, v, w, high_a, high_b):
        op, rs, rt = v >> 26, v >> 21 & 31, v >> 16 & 31
        if op in (2, 3):
            self.votes[self.base_a & 0xF0000000 | (v & 0x3FFFFFF) << 2][self.base_b & 0xF0000000 | (w & 0x3FFFFFF) << 2] += 1
        elif op == 15:
            high_a[rt], high_b[rt] = (v & 0xFFFF) << 16, (w & 0xFFFF) << 16
        elif op in (9, 13) or 32 <= op < 47:
            low = (lambda z: z & 0xFFFF) if op == 13 else (lambda z: ((z & 0xFFFF) ^ 0x8000) - 0x8000)
            if rs == 28:
                self.gp[low(v)][low(w)] += 1
            elif rs in high_a:
                self.votes[high_a[rs] + low(v)][high_b[rs] + low(w)] += 1
            if op < 39:                                                    # the register now holds a loaded value or a finished address
                high_a.pop(rt, None)
        elif op == 0 and v & 63 in (8, 9):
            high_a.clear()
        elif op == 0 and not (v & 63 == 0x21 and (rs in high_a or rt in high_a) and (v >> 11 & 31) in (rs, rt)):       # base + index keeps the upper half
            high_a.pop(v >> 11 & 31, None)
        elif op in (8, 10, 11, 12, 14):
            high_a.pop(rt, None)

    def find(self, address):
        """-> (address in B or None, how). References count first: tables of data can look alike and lie elsewhere"""
        v = self.votes.get(address)
        if v:
            (best, n), rest = v.most_common(1)[0], sum(v.values())
            if n * 2 > rest:
                return best, f"{n} of {rest} references"
        near = self.by_gp(address)
        if near:
            return near, "through gp"
        i = (address - self.base_a) // 4
        if address % 4 == 0 and i in self.code:
            return self.base_b + self.code[i] * 4, "code"
        return None, "no place"

    def by_gp(self, address):
        """A variable of the small data area, by its plain address"""
        if not hasattr(self, "small"):
            self.small = gp_of(self.a), gp_of(self.b)
        a, b = self.small
        n = self.offset(address - a) if a and b and -0x8000 <= address - a < 0x8000 else None
        return None if n is None else b + n

    def beside(self, address):
        """Places in B of the nearest known instructions before and after an address of the code (None where there is none)"""
        i, out = (address - self.base_a) // 4, []
        for step in (-1, 1):
            j = i
            while abs(j - i) < 2000 and j not in self.code:
                j += step
            out.append((self.base_a + 4 * j, self.base_b + 4 * self.code[j]) if j in self.code else None)
        return out

    def offset(self, n):
        v = self.gp.get(n)
        if v and v.most_common(1)[0][1] * 2 > sum(v.values()):
            return v.most_common(1)[0][0]
        return None

    def text(self, address, room):
        """Place of a string: by its references, else by its content if that stands only once in both"""
        p = address - self.base_a + 2048
        raw = self.a[p:p + room].rstrip(b"\0")
        raw += b"\0" * (-len(raw) % 4)
        got, how = self.find(address)
        if got is None and len(raw) >= 8 and self.a.count(raw) == self.b.count(raw) == 1:
            got, how = self.b.index(raw) - 2048 + self.base_b, "same content"
        if got is None:                                                    # a table of strings: the neighbours moved by the same distance
            near = [self.find(address + d)[0] for d in range(-256, 257, 4)]
            moves = Counter(g - address - d for d, g in zip(range(-256, 257, 4), near) if g)
            for move, _ in moves.most_common(3):
                q = address + move - self.base_b + 2048
                if self.b[q:q + len(raw)] == raw:
                    got, how = address + move, "moved with its neighbours"
                    break
        if got is None:
            return None, "no place", 0
        q = got - self.base_b + 2048
        if self.b[q:q + len(raw)] != raw:
            return None, "another text", 0
        free = len(raw)
        while free < room and self.b[q + free:q + free + 1] == b"\0":
            free += 1
        return got, how, free


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    port = Port(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes())
    if sys.argv[3] != "--strings":
        for x in sys.argv[3:]:
            if x.startswith("gp+"):
                n = port.offset(int(x[3:], 16))
                print(x, "no place" if n is None else f"gp+{n:x}")
            else:
                at = int(x, 16)
                got, how = port.find(at)
                if not got:
                    how += "".join(f"; {word} it {k[0]:08X} -> {k[1]:08X}" for word, k in zip(("before", "after"), port.beside(at)) if k)
                print(x, f"{got:08X}" if got else "-", how)
        return
    lines = Path(sys.argv[4]).read_text(encoding="utf-8").splitlines()
    out, bad = [lines[0] + "\tin the first version"], []
    for line in lines[1:]:
        r = line.split("\t")
        if len(r) > 2 and r[2].isdigit():
            got, how, room = port.text(int(r[0], 16), int(r[2]))
            if got is None:
                bad.append(f"{r[0]} {how}")
                continue
            first, r[0], r[2] = r[0], f"{got:08X}", str(room)
            out.append("\t".join([*r, first]))
    Path(sys.argv[5]).write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(out) - 1} strings found, {len(bad)} not:", *bad, sep="\n")


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    main()
