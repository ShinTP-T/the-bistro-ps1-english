"""Find the tables that point at texts: where a list of texts begins, how many it has, which number a text has. General, for texts that end with a fixed code.

usage: texttables.py find <file> [more files] [--end FFFF] [--least 8]               table address, kind of entry, base, number of entries
       texttables.py text <charmap.txt> <out.tsv> <file> [more files] [--end FFFF] [--least 8]     every text of the tables: id, codes as text (private)
Tries 16-bit offsets in bytes or in codes, and 32-bit addresses (these also give the address where the file is loaded). Works without knowing the coding."""
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path


def starts(b, end):
    """Places right behind an end code (16 bits): possible starts of texts"""
    code, out, p = struct.pack("<H", end), [], 0
    while (p := b.find(code, p)) >= 0:
        if p % 2 == 0:
            out.append(p + 2)
        p += 1
    return [x for x in out if b[x:x + 2] != code]


def tables(b, end=0xFFFF, least=4):
    """-> [(place of the table, kind, base, entries)], longest first. kind: 'codes' (16 bits, base + 2 x), 'bytes' (16 bits, base + x), 'address' (32 bits, x - base)"""
    s = starts(b, end)
    known, chains = set(s), defaultdict(list)
    for i in range(len(s) - 3):
        d = (s[i + 1] - s[i], s[i + 2] - s[i + 1], s[i + 3] - s[i + 2])
        if len(set(d)) > 1:
            chains[d].append(s[i])
    found = {}
    for kind, form, scale in (("codes", "<{}H", 2), ("bytes", "<{}H", 1), ("address", "<{}I", 1)):
        step = 4 if kind == "address" else 2
        v = struct.unpack(form.format(len(b) // step), b[:len(b) // step * step])
        bases = Counter()
        hits = defaultdict(list)
        for i in range(len(v) - 3):
            if not v[i] < v[i + 1] < v[i + 2] < v[i + 3]:
                continue
            d = tuple((v[i + k + 1] - v[i + k]) * scale for k in range(3))
            for at in chains.get(d, ())[:20]:
                base = at - v[i] * scale
                bases[base] += 1
                hits[base].append(i)
        for base, n in bases.items():
            for i in hits[base]:
                if (i, kind) in found:
                    continue
                good = lambda k: 0 <= k < len(v) and base + v[k] * scale in known                      # noqa: E731
                a = z = i
                miss = 0
                while a > 0 and v[a] and (good(a - 1) or v[a - 1] == 0 and kind != "address"):       # a list begins with one 0, not with two
                    a -= 1
                while z + 1 < len(v) and miss < 3:                                                    # single entries may point elsewhere
                    z += 1
                    miss = 0 if good(z) else miss + 1
                z -= miss
                while z > a and (not v[z] or not good(z)):                                                             # zeros behind a table look like its first text
                    z -= 1
                for k in range(a, z + 1):
                    found[k, kind] = (base, a, z - a + 1)
    out = {(a * (4 if kind == "address" else 2), kind, base, n) for (k, kind), (base, a, n) in found.items() if n >= least}
    keep, wide = [], lambda t: 4 if t[1] == "address" else 2                                           # noqa: E731
    merged = []
    for t in sorted(out):                                                                              # one table with some entries that point elsewhere
        o = next((o for o in merged if o[1:3] == t[1:3] and 0 <= t[0] - o[0] - o[3] * wide(o) < 64 * wide(o)), None)
        if o:
            merged[merged.index(o)] = (o[0], o[1], o[2], (t[0] - o[0]) // wide(o) + t[3])
        elif not any(o[1:3] == t[1:3] and o[0] <= t[0] < o[0] + o[3] * wide(o) for o in merged):
            merged.append(t)
    seen = set()
    for t in sorted(merged, key=lambda t: -t[3]):
        goal = {entry(b, t, i) for i in range(t[3])}
        if len(goal & seen) > len(goal) / 2 and t[1] != "address":                                    # numbers that happen to fit texts of a longer table
            continue
        seen |= goal
        if not any(t[0] < o[0] + o[3] * 4 and o[0] < t[0] + t[3] * 2 for o in keep):
            keep.append(t)
    return keep


def entry(b, table, i):
    """Place of the text number i"""
    at, kind, base, _ = table
    x = struct.unpack_from("<I" if kind == "address" else "<H", b, at + i * (4 if kind == "address" else 2))[0]
    return base + x * (2 if kind == "codes" else 1)


def program(path):
    """-> (contents without the PS-X EXE head, its length, address or None)"""
    b = Path(path).read_bytes()
    return (b[2048:], 2048, struct.unpack_from("<I", b, 24)[0]) if b[:8] == b"PS-X EXE" else (b, 0, None)


def texts(b, table, end=0xFFFF):
    """[(number, place, codes)] of a table"""
    out = []
    for i in range(table[3]):
        p = entry(b, table, i)
        z = p
        while 0 <= z < len(b) - 1 and struct.unpack_from("<H", b, z)[0] != end:
            z += 2
        out.append((i, p, struct.unpack_from(f"<{(z - p) // 2}H", b, p) if 0 <= p <= z else ()))
    return out


def main():
    args = sys.argv[1:]

    def option(name, default, base):
        if name not in args:
            return default
        i = args.index(name)
        v = int(args[i + 1], base)
        del args[i:i + 2]
        return v
    end, least = option("--end", 0xFFFF, 16), option("--least", 8, 10)
    if len(args) < 2 or args[0] not in ("find", "text"):
        raise SystemExit(__doc__)
    rows = ["id\tplace\tjapanese"]
    if args[0] == "text":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from tiletext import charmap, show
        chars = charmap(args[1])
    for f in args[1 if args[0] == "find" else 3:]:
        b, head, load = program(f)
        name, found = Path(f).name, sorted(tables(b, end, least))
        if not found:
            print(f"{name}: no table")
        for k, t in enumerate(found):
            at, kind, base, n = t
            where = lambda p: f"{p + head:05X}" + (f" ({load + p:08X})" if load else "")                # noqa: E731
            print(f"{name}{f'.{k}' if len(found) > 1 else ''}: table at {where(at)}, {n} " + (f"addresses; the file is loaded at {-base & 0xFFFFFFFF:08X}" if kind == "address"
                  else f"offsets in {kind}, base {where(base)}"))
            if args[0] == "text":
                for i, p, c in texts(b, t, end):
                    rows.append(f"{name}{f'.{k}' if len(found) > 1 else ''}#{i}\t{p + head:05X}\t{show(c, chars)}")
    if args[0] == "text":
        Path(args[2]).write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
        print(f"{len(rows) - 1} texts")


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    main()
