"""Check the machine code of a build for mistakes that emulators forgive and a real console does not.

usage: hazards.py <build folder>
Every program that differs from the original is compared word by word. In changed code: a value used right behind its load (load delay), a load in
a jump's delay slot whose target may use it, a jump in a delay slot, an address that is not aligned. Changed words outside code (texts, tables)
are only counted. General: nothing here depends on the game."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import disc  # noqa: E402
import game  # noqa: E402
import survey  # noqa: E402

LOADS = {32, 33, 34, 35, 36, 37, 38}


def reads(w):
    """Registers that an instruction reads"""
    op, rs, rt = w >> 26, w >> 21 & 31, w >> 16 & 31
    if op == 0:
        return {rt} if w & 63 in (0, 2, 3) else {rs} if w & 63 in (8, 9) else {rs, rt}
    if op in (2, 3, 15):
        return set()
    return {rs, rt} if op in (4, 5) or op >= 40 else {rs}


def jumps(w):
    return w >> 26 in range(1, 8) or w >> 26 == 0 and w & 63 in (8, 9)


def scan(words):
    """-> [(number of the word, reason)]"""
    bad = []
    for k, w in enumerate(words):
        before, after = words[k - 1] if k else 0, words[k + 1] if k + 1 < len(words) else 0
        if w >> 26 in LOADS:
            r = w >> 16 & 31
            if r and jumps(before):
                bad.append((k, "load in a delay slot"))
            elif r and r in reads(after) and not (after >> 26 in (34, 38) and after >> 16 & 31 == r):
                bad.append((k, "load delay"))
        if jumps(w) and jumps(after):
            bad.append((k, "jump in a delay slot"))
        if w >> 26 in (35, 43) and w >> 21 & 31 in (0, 28, 29) and w & 3 or w >> 26 in (33, 37, 41) and w >> 21 & 31 in (0, 28, 29) and w & 1:
            bad.append((k, "not aligned"))
    return bad


def main():
    # positive controls: each mistake must be found
    assert scan([0x8C880000, 0x01084821]) and scan([0x10000001, 0x10000001]) and scan([0x10000001, 0x8C880000]) and scan([0x8FA20002, 0])
    old, new, wrong = disc.Disc(), disc.Disc(Path(sys.argv[1]) / game.TRACK1.name), 0
    for path in old.files:
        if not path.endswith(".EXE"):
            continue
        a, b = old.read(path), new.read(path)
        if a == b:
            continue
        base, n = struct.unpack_from("<I", a, 24)[0], (len(a) - 2048) // 4
        x, y = struct.unpack_from(f"<{n}I", a, 2048), struct.unpack_from(f"<{n}I", b, 2048)
        lo, hi = (v // 4 for v in survey.code_area(a[2048:]))
        code = [k for k in range(lo, hi) if x[k] != y[k]]
        near = {k + d for k in code for d in (-1, 0, 1)}
        known = set(scan(x[lo:hi]))
        bad = [(k + lo, why) for k, why in scan(y[lo:hi]) if k + lo in near and (k, why) not in known]
        wrong += len(bad)
        print(f"{path}: {len(code)} words of code changed, {sum(x[k] != y[k] for k in range(n)) - len(code)} other words; "
              + ("no hazard" if not bad else "HAZARDS " + ", ".join(f"{base + 4 * k:08X} {why}" for k, why in bad[:20])))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
