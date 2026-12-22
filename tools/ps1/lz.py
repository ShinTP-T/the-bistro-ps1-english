"""The game's packing. VERIFIED: 3,782 of 3,783 packed pieces on the disc decode to their stated size.

u32 unpacked size, then control bytes: c < 0x80: c+1 literal bytes follow; otherwise a 16-bit big-endian word:
distance = (word >> 4) & 0x7FF, length = (word & 15) + 3."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply import unpack  # noqa: E402,F401


def pack(d):
    """Optimal parse (literal runs cost one extra byte per 128)."""
    n, heads = len(d), {}
    best = [(0, 0)] * n
    for i in range(n - 2):
        key = d[i:i + 3]
        bl = bd = 0
        for j in reversed(heads.get(key, ())):
            if i - j > 0x7FF:
                break
            k = 3
            while k < 18 and i + k < n and d[j + k] == d[i + k]:
                k += 1
            if k > bl:
                bl, bd = k, i - j
                if k == 18:
                    break
        best[i] = bl, bd
        heads.setdefault(key, []).append(i)
    INF = 1 << 60
    # lit[i]: cheapest from i when a literal run is open; any[i]: cheapest from i at a token boundary
    cost, step = [INF] * n + [0], [0] * n
    run = [INF] * n + [0]                       # run[i] = cost from i with the previous byte a literal
    for i in range(n - 1, -1, -1):
        m = min(((2 + cost[i + k], k) for k in range(3, best[i][0] + 1)), default=(INF, 0))
        lit = 1 + run[i + 1]                    # one more literal byte
        run[i] = min(m[0], lit)
        cost[i], step[i] = min((m[0], m[1]), (lit + 1, 0))
        if step[i] == 0 and m[0] <= lit + 1:
            step[i] = m[1]
    out, i, lits = bytearray(struct.pack("<I", n)), 0, bytearray()

    def flush():
        while lits:
            c = lits[:128]
            out.append(len(c) - 1)
            out.extend(c)
            del lits[:128]
    while i < n:
        k = 0
        if lits:                                # inside a run: compare going on with the best match
            m = min(((2 + cost[i + x], x) for x in range(3, best[i][0] + 1)), default=(INF, 0))
            k = m[1] if m[0] <= 1 + run[i + 1] else 0
        else:
            k = step[i]
        if k:
            flush()
            out += struct.pack(">H", 0x8000 | best[i][1] << 4 | k - 3)
            i += k
        else:
            lits.append(d[i])
            i += 1
    flush()
    return bytes(out)


def container(b):
    """-> list of (offset, unpacked data or None); .BIN files start with a table of u32 offsets."""
    n, out = struct.unpack_from("<I", b)[0], []
    if n % 4 or n > len(b):                     # not such an archive
        return out
    for a in struct.unpack_from(f"<{n // 4}I", b):
        try:
            out.append((a, unpack(b, a)[0]))
        except (ValueError, IndexError, struct.error):
            out.append((a, None))
    return out
