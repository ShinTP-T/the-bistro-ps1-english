"""Programs in pieces: overlays, files with machine code but without a PS-X EXE head, loaded behind the main program one after the other. General.

usage: overlays.py find <main program> <file> [more files]          address of every overlay, calls into the main program, which overlays share a place
       overlays.py image <main program> <out.EXE> <file@address> [more file@address]     main program and overlay in one file, as in memory
The address follows from the file itself: calls (jal) must land on beginnings of functions (addiu sp, sp, -n) of the same file.
All other tools take the image like a normal program (code.py, ghidra.py make, port.py, hazards.py): calls from the overlay into the main program, names of
Sony's functions and variables of the main program then resolve by themselves. One image for each overlay that shares a place with others."""
import struct
import sys
from collections import Counter
from pathlib import Path


def main_program(path):
    b = Path(path).read_bytes()
    base, size = struct.unpack_from("<II", b, 24)
    return b, base, min(size, len(b) - 2048)


def words(b):
    return struct.unpack(f"<{len(b) // 4}I", b[:len(b) // 4 * 4])


def begins(w):
    """Beginnings of functions: addiu sp, sp, -n; and what follows a jr ra with its delay slot"""
    out = {i * 4 for i, x in enumerate(w) if x >> 16 == 0x27BD and x & 0x8000}
    return out | {i * 4 + 8 for i, x in enumerate(w) if x == 0x03E00008}


def address(b, taken=()):
    """-> (address, calls that fit, calls outside the main program, second best) or None. taken = (first, last) address of the main program"""
    w = words(b)
    calls = Counter(0x80000000 | (x & 0x3FFFFFF) << 2 for x in w if x >> 26 == 3)
    own = {t: n for t, n in calls.items() if not (taken and taken[0] <= t < taken[1]) and 0x80010000 <= t < 0x80200000}
    first, votes = begins(w), Counter()
    for t in own:
        for p in first:
            if t >= p and (t - p) % 4 == 0 and 0x80010000 <= t - p <= 0x80200000 - len(b) // 2:
                votes[t - p] += 1
    if not votes:
        return None
    (best, n), *rest = votes.most_common(2)
    return best, n, len(own), rest[0][1] if rest else 0


def pointers(b, base):
    """Words that point into the file itself, if it lies at base: a second proof"""
    return sum(base <= x < base + len(b) for x in words(b))


def image(program, out, parts):
    b, base, size = main_program(program)
    body = bytearray(b[2048:2048 + size])
    for data, at in parts:
        if at < base:
            body[:0], base = bytes(base - at), at
        p = at - base
        if p < size and any(body[p:p + len(data)]) and p + len(data) > 0:
            print(f"note: {at:08X} lies inside the main program (replaced there)")
        body.extend(bytes(max(0, p + len(data) - len(body))))
        body[p:p + len(data)] = data
    body.extend(bytes(-len(body) % 2048))
    head = bytearray(b[:2048])
    struct.pack_into("<II", head, 24, base, len(body))
    Path(out).write_bytes(bytes(head) + bytes(body))
    print(f"{out}: {base:08X}-{base + len(body):08X}")


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    if sys.argv[1] == "image":
        image(sys.argv[2], sys.argv[3], [(Path(x.rpartition("@")[0]).read_bytes(), int(x.rpartition("@")[2], 16)) for x in sys.argv[4:]])
        return
    _, base, size = main_program(sys.argv[2])
    print(f"main program {base:08X}-{base + size:08X}")
    print("file", "bytes", "address", "end", "own calls that fit", "next best", "pointers into itself", "calls into the main program", sep="\t")
    for f in sys.argv[3:]:
        b = Path(f).read_bytes()
        got = address(b, (base, base + size))
        inside = sum(x >> 26 == 3 and base <= (0x80000000 | (x & 0x3FFFFFF) << 2) < base + size for x in words(b))
        if not got or got[1] < 3 or got[1] < got[3] * 1.5:
            print(Path(f).name, len(b), "?", "", f"{got[1]} of {got[2]}" if got else "", got[3] if got else "", "", inside, sep="\t")
            continue
        at, n, own, second = got
        print(Path(f).name, len(b), f"{at:08X}", f"{at + len(b):08X}", f"{n} of {own}", second, pointers(b, at), inside, sep="\t")


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    main()
