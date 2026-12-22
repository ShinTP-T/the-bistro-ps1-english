"""Finds packed pieces anywhere inside big files, without a table of addresses. General; needs numpy.

usage: packed.py <file> [out folder]       list: address, method, bytes packed, bytes unpacked; with a folder the pieces are written there (private)
A piece is a 32-bit size (unpacked, or packed as in Final Fantasy VIII) and an LZSS stream with 4096 bytes of memory. numpy tests every fourth byte:
plausible size, stream inside the file, and the first copy must point to something already written; then the start is unpacked. In chance data the
early copies point into empty memory, so that a few dozen steps decide. New forms: add a line to FORMS."""
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np

# name: (size in front = "packed" or "unpacked", first place in memory, layout of a copy, flag bit of a plain byte)
FORMS = {"size + LZSS 4096, start FEE": ("unpacked", 0xFEE, "low", 1), "size + LZSS 4096, start 0": ("unpacked", 0, "low", 1),
         "size + LZSS 4096, length first": ("unpacked", 0, "high", 1), "packed size + LZSS 4096, start FEE": ("packed", 0xFEE, "low", 1),
         "packed size + LZSS 4096, start 0": ("packed", 0, "low", 1)}
MOST = 1 << 22


def unpack(b, p, form, limit=None):
    """-> contents, end, copies, copies from empty memory; limit: only so many bytes (the end is then not checked)"""
    size, first, layout, plain = FORMS[form]
    n, = struct.unpack_from("<I", b, p)
    p += 4
    if not 8 <= n <= MOST or size == "packed" and p + n > len(b) or size == "unpacked" and n > (len(b) - p) * 9:
        raise ValueError("no size")
    stop, want = (p + n, MOST * 4) if size == "packed" else (len(b), n)
    if limit:
        want = min(want, limit)
    out, copies, blind, low, turn = bytearray(4096), 0, 0, layout == "low", 0 if plain else 255
    # the memory is the output itself with 4096 zeros in front; place 'first' of the ring = start of the output
    end = 4096 + want
    while len(out) < end and p < stop:
        flags = (b[p] ^ turn) | 256
        p += 1
        while flags > 1:
            if len(out) >= end or p >= stop:
                break
            if flags & 1:
                out.append(b[p])
                p += 1
            else:
                x, y = b[p], b[p + 1]
                p += 2
                src, k = (x | (y & 0xF0) << 4, (y & 15) + 3) if low else ((x & 15) << 8 | y, (x >> 4) + 3)
                here = len(out)
                back = (here - 4096 + first - src) & 4095 or 4096
                a = here - back
                copies += 1
                blind += a < 4096
                if back >= k:
                    out += out[a:a + k]
                else:
                    out += (out[a:here] * (k // back + 1))[:k]
            flags >>= 1
    if not limit and (size == "packed" and p != stop or size == "unpacked" and len(out) != end):
        raise ValueError("wrong size")
    return bytes(out[4096:]), p, copies, blind


def places(b, step=4):
    """-> [(address, form)] worth a trial"""
    found, whole = [], np.frombuffer(b, "u1")
    for at in range(0, len(b) - 32, 1 << 24):
        a = whole[at:at + (1 << 24) + 32]
        sizes = np.frombuffer(a[:len(a) // 4 * 4].tobytes(), "<u4") if step == 4 else None
        p = np.flatnonzero((sizes >= 32) & (sizes <= MOST)) * 4
        p = p[p < min(1 << 24, len(a) - 32)]
        n = sizes[p // 4].astype(np.int64)
        flags = a[p + 4]
        for form, (size, first, layout, plain) in FORMS.items():
            f = flags if plain else flags ^ 255
            ok = f & 1 == 1                                                  # nothing to copy yet
            ok &= p + at + 4 + (n if size == "packed" else n // 9) <= len(b)
            q, f, m = p[ok], f[ok].astype(np.int64), n[ok]
            lits = np.zeros(len(q), np.int64)                                # plain bytes before the first copy
            for bit in range(1, 8):
                lits += (f & (1 << bit + 1) - 1) == (1 << bit + 1) - 1
            lits += 1
            some = lits < 8
            x, y = a[q + 5 + np.minimum(lits, 7)].astype(np.int64), a[q + 6 + np.minimum(lits, 7)].astype(np.int64)
            src = x | (y & 0xF0) << 4 if layout == "low" else (x & 15) << 8 | y
            back = (lits + first - src) & 4095
            fine = ~some | (back <= lits) & (back > 0)
            if size == "packed":                                             # zeros or a new piece behind the end
                e = q + at + 4 + m
                fine &= e <= len(b)
            found += [(int(v) + at, form) for v in q[fine]]
    return found


def quick(b, p, form, steps=40, least=8):
    """Follows the first copies without writing; chance data fails after four or five"""
    size, first, layout, plain = FORMS[form]
    n, turn, low = struct.unpack_from("<I", b, p)[0], 0 if plain else 255, layout == "low"
    stop, want = (p + 4 + n, MOST) if size == "packed" else (len(b), n)
    p, done, copies, blind = p + 4, 0, 0, 0
    while copies < steps and done < want and p < stop - 17:
        flags = (b[p] ^ turn) | 256
        p += 1
        while flags > 1:
            if flags & 1:
                p, done = p + 1, done + 1
            else:
                x, y = b[p], b[p + 1]
                src, k = (x | (y & 0xF0) << 4, (y & 15) + 3) if low else ((x & 15) << 8 | y, (x >> 4) + 3)
                p, copies = p + 2, copies + 1
                blind += ((done + first - src) & 4095 or 4096) > done
                if blind > 3 + copies * 0.2:
                    return False
                done += k
            flags >>= 1
    return copies > least


def scan(b, limit=None, sector=2048):
    """-> [(address, form, end, bytes unpacked, contents)] without overlaps; limit: contents only up to so many bytes, sizes then 0 if unknown.
    Pieces between sector borders must be cleaner than those at a border, where files begin."""
    out, end, starts = [], 0, {}
    for p, form in places(b):
        starts.setdefault(p, []).append(form)
    for p in sorted(starts):
        if p < end:
            continue
        fits = []
        for form in starts[p]:                                               # two forms can read the same stream: the one with fewer blind copies is right
            if quick(b, p, form):
                try:
                    start, _, copies, blind = unpack(b, p, form, 4096)
                except (ValueError, IndexError):
                    continue
                if len(set(start)) > 5 and blind <= copies * (0.15 if p % sector == 0 else 0.03):
                    fits.append((blind, len(fits), form))
        done = []
        for blind, k, form in fits:                                          # every form that comes to an end; a tidy end decides
            try:
                data, stop, copies, _ = unpack(b, p, form)
            except (ValueError, IndexError):
                continue
            if len(data) >= (stop - p - 4) * 1.02:
                border = stop + (-stop % sector if p % sector == 0 else -stop % 4)
                done.append((any(b[stop:border]), blind, FORMS[form][0] != "packed", stop, k, form, data))   # packed: the end was named and met
        if done:
            *_, end, _, form, data = min(done, key=lambda x: x[:5])
            out.append((p, form, end, len(data), data[:limit]))
    sure = Counter(form for i, (p, form, *_) in enumerate(out) if p % sector == 0 or i and 0 <= p - out[i - 1][2] < 4)
    return [x for x in out if x[0] % sector == 0 or sure[x[1]] > 2]


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit(__doc__)
    d = Path(sys.argv[1]).read_bytes()
    pieces = scan(d)
    for p, form, stop, n, data in pieces:
        print(f"{p:08X}  {stop - p:9,} -> {n:9,}  {form}")
        if len(sys.argv) > 2:
            Path(sys.argv[2]).mkdir(parents=True, exist_ok=True)
            (Path(sys.argv[2]) / f"{p:08X}.bin").write_bytes(data)
    print(f"{len(pieces)} packed pieces, {sum(x[2] - x[0] for x in pieces):,} -> {sum(x[3] for x in pieces):,} bytes")
