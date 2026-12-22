"""Check the machine code of a build for mistakes that emulators forgive and a real console does not.

usage: hazards.py <build folder>
Every program that differs from the original is compared word by word. In changed code: a value used right behind its load (load delay), a load in
a jump's delay slot whose target may use it, a jump in a delay slot, an address that is not aligned. Changed words outside code (texts, tables)
are only counted, unless game.py names them:
CODE = {"SLPS_007.82": [(0x8014C800, 0x8014CA00)]}   own code outside the program's usual code area (addresses, end not included)
DATA = {"SLPS_007.82": [(0x800163B0, 0x80016430)]}   own tables inside the code area: not read as code
OVERLAYS = {"DAT/PART1.BIN": 0x80150000}             programs without a PS-X EXE head and their address
A changed file that looks like a program and is not named there stops the check."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import disc  # noqa: E402
import game  # noqa: E402
import mips  # noqa: E402

LOADS = {32, 33, 34, 35, 36, 37, 38}


def reads(w):
    """Registers that an instruction reads"""
    op, rs, rt = w >> 26, w >> 21 & 31, w >> 16 & 31
    if op == 0:
        return {rt} if w & 63 in (0, 2, 3) else {rs} if w & 63 in (8, 9, 17, 19) else set() if w & 63 in (12, 13, 16, 18) else {rs, rt}
    if op in (2, 3, 15):
        return set()
    if op in (16, 18):                                                # coprocessor 0 and the 3D unit: mtc, ctc read a register
        return {rt} if rs in (4, 6) else set()
    return {rs, rt} if op in (4, 5) or op in (40, 41, 42, 43, 46) else {rs}


def loads(w):
    """Register that arrives one instruction late, or 0"""
    op = w >> 26
    return w >> 16 & 31 if op in LOADS or op in (16, 18) and w >> 21 & 31 in (0, 2) else 0


def jumps(w):
    return w >> 26 in range(1, 8) or w >> 26 == 0 and w & 63 in (8, 9)


def safe(words, k, r):
    """A load in the delay slot of a branch: right if neither the target nor the instruction behind the slot uses the register at once"""
    w = words[k - 1]
    if w >> 26 not in (1, 4, 5, 6, 7) or w >> 26 == 1 and w >> 16 & 16:                       # jumps to elsewhere, calls
        return False
    target = k + ((w & 0xFFFF) ^ 0x8000) - 0x8000
    ways = [target] if w >> 16 == 0x1000 else [target, k + 1]                                  # beq zero,zero always jumps
    return all(0 <= q < len(words) and r not in reads(words[q]) for q in ways)


def scan(words):
    """-> [(number of the word, reason)]"""
    bad = []
    for k, w in enumerate(words):
        before, after = words[k - 1] if k else 0, words[k + 1] if k + 1 < len(words) else 0
        r = loads(w)
        if r:
            if jumps(before) and not safe(words, k, r):
                bad.append((k, "load in a delay slot"))
            elif not jumps(before) and r in reads(after) and not (after >> 26 in (34, 38) and after >> 16 & 31 == r):
                bad.append((k, "load delay"))
        if jumps(w) and jumps(after):
            bad.append((k, "jump in a delay slot"))
        if w >> 26 in (35, 43) and w >> 21 & 31 in (0, 28, 29) and w & 3 or w >> 26 in (33, 37, 41) and w >> 21 & 31 in (0, 28, 29) and w & 1:
            bad.append((k, "not aligned"))
    return bad


def made(old, new):
    """Hazards that the original code does not have itself. The whole area is compared: a changed branch target can make an unchanged branch wrong."""
    known = {h for h in scan(old) if old[max(0, h[0] - 1):h[0] + 2] == new[max(0, h[0] - 1):h[0] + 2]}      # the same words around it, too
    return [h for h in scan(new) if h not in known]


def main():
    # positive controls: each mistake must be found
    assert scan([0x8C880000, 0x01084821]) and scan([0x10000001, 0x10000001]) and scan([0x10000001, 0x8C880000]) and scan([0x8FA20002, 0])
    assert scan([0x8C880000, 0x48880000]) and scan([0x48080000, 0x01084821]) and not scan([0x8C840000, 0x48880000])       # 3D unit
    old, new, wrong, found = disc.Disc(), disc.Disc(Path(sys.argv[1]) / game.TRACK1.name), 0, 0
    own, overlays = getattr(game, "CODE", {}), getattr(game, "OVERLAYS", {})
    for path in old.files:
        if old.stream(path):
            continue
        a, head = old.read(path), 0
        if a[:8] == b"PS-X EXE":                                      # by content: a program can be named SLPS_007.82
            base, head = struct.unpack_from("<I", a, 24)[0], 2048
        found += head > 0
        b = new.read(path)
        if a == b:
            continue
        if path in overlays:
            base = overlays[path]
        elif not head:
            w = struct.unpack(f"<{len(b) // 4}I", b[:len(b) // 4 * 4])
            if sum(x == 0x03E00008 for x in w) > 2 and sum(x >> 16 == 0x27BD for x in w) > 4:
                wrong += 1
                print(f"{path}: NOT CHECKED, looks like a program without a head: name it in game.OVERLAYS")
            continue
        n = (min(len(a), len(b)) - head) // 4
        x, y = struct.unpack_from(f"<{n}I", a, head), struct.unpack_from(f"<{n}I", b, head)
        lo, hi = (v // 4 for v in mips.code_area(a[head:]))
        areas = [(lo, hi)] + [((p - base) // 4, (q - base) // 4) for p, q in own.get(path, [])]
        bad, code = [], set()
        tables = {k for s, e in getattr(game, "DATA", {}).get(path, []) for k in range((s - base) // 4, (e - base) // 4)}
        for p, q in areas:
            code |= {k for k in range(p, min(q, n)) if x[k] != y[k]}
            code -= tables
            bad += [(k + p, why) for k, why in made(x[p:q], y[p:q]) if k + p not in tables]
        wrong += len(bad)
        other = [k for k in range(n) if x[k] != y[k] and k not in code]
        print(f"{path}: {len(code)} words of code changed, {len(other)} other words; "
              + ("no hazard" if not bad else "HAZARDS " + ", ".join(f"{base + 4 * k:08X} {why}" for k, why in bad[:20])))
        if any(y[k] == 0x03E00008 for k in other if k not in tables):
            wrong += 1
            print(f"{path}: NOT CHECKED, own code outside the code area near {base + 4 * next(k for k in other if y[k] == 0x03E00008 and k not in tables):08X}: name it in game.CODE")
    if not found:
        raise SystemExit("no program found on the disc")
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    main()
