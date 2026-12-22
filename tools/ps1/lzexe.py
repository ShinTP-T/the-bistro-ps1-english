"""Packing in the scheme of LZEXE (1989), used by Technosoft on the PlayStation. No size in front; the piece ends with its own end code.

16-bit flag words, lowest bit first, the next word is read as soon as the last bit is used. Bit 1: one byte. Bits 0 0 x y + byte d: copy xy+2 bytes from
distance d (1-255). Bits 0 1 + bytes p q: distance p | (q & F8h) << 5, length (q & 7) + 2; if q & 7 is 0, a third byte follows: 0 = end, 1 = nothing,
else length = byte + 1 (up to 256).
usage: lzexe.py find <file> [first address] [step, default 4]      places where a piece begins (it must decode to its end code and give 32 bytes or more)"""
import sys
from pathlib import Path


def unpack(b, p=0, most=1 << 21):
    """-> (content, end)"""
    out, flags, left = bytearray(), b[p] | b[p + 1] << 8, 16
    p += 2

    def bit():
        nonlocal flags, left, p
        r = flags & 1
        flags >>= 1
        left -= 1
        if not left:
            flags, left = b[p] | b[p + 1] << 8, 16
            p += 2
        return r

    while len(out) <= most:
        if bit():
            out.append(b[p])
            p += 1
            continue
        if bit():
            x, y = b[p], b[p + 1]
            p += 2
            far, n = x | (y & 0xF8) << 5, (y & 7) + 2
            if n == 2:
                n = b[p] + 1
                p += 1
                if n == 1:
                    return bytes(out), p
                if n == 2:
                    continue
        else:
            n = bit() << 1
            n += bit() + 2
            far = b[p]
            p += 1
        if not 0 < far <= len(out):
            raise ValueError(f"copy from before the start at {p:#x}")
        if far >= n:
            out += out[-far:len(out) - far + n]
        else:
            out += (out[-far:] * (n // far + 1))[:n]
    raise ValueError("too long")


def pack(d, depth=64):
    """Cheapest path through all matches (depth = how many earlier places are tried)"""
    n, heads, found = len(d), {}, [()] * len(d)
    for i in range(n - 1):
        places, best, most = heads.setdefault(d[i:i + 2], []), [], 1
        for j in reversed(places[-depth:]):
            if i - j > 0x1FFF:
                break
            if i + most < n and d[j + most] != d[i + most]:
                continue
            k = 2
            while k < 256 and i + k < n and d[j + k] == d[i + k]:
                k += 1
            if k > most:
                best.append((k, i - j))
                most = k
                if k == 256:
                    break
        found[i] = best
        places.append(i)
    cost, step = [0] * (n + 1), [None] * n                              # in bits
    for i in range(n - 1, -1, -1):
        cost[i], step[i] = cost[i + 1] + 9, (1, 0)
        low = 2
        for k, far in found[i]:
            for m in range(low, k + 1):
                c = 12 if far < 256 and m <= 5 else 18 if 3 <= m <= 9 else 26 if m > 2 else 1 << 30
                if cost[i + m] + c < cost[i]:
                    cost[i], step[i] = cost[i + m] + c, (m, far)
            low = k + 1
    out, at, flags, left = bytearray(2), 0, 0, 16

    def bits(*new):
        nonlocal at, flags, left
        for x in new:
            flags |= x << 16 - left
            left -= 1
            if not left:
                out[at:at + 2] = flags & 255, flags >> 8
                at, flags, left = len(out), 0, 16
                out.extend(b"\0\0")

    i = 0
    while i < n:
        m, far = step[i]
        if m == 1:
            bits(1)
            out.append(d[i])
        elif far < 256 and m <= 5:
            bits(0, 0, m - 2 >> 1, m - 2 & 1)
            out.append(far)
        else:
            bits(0, 1)
            out.extend((far & 255, far >> 5 & 0xF8 | (m - 2 if m <= 9 else 0)))
            if m > 9:
                out.append(m - 1)
        i += m
    bits(0, 1)
    out += b"\0\xF0\0"
    out[at:at + 2] = flags & 255, flags >> 8
    return bytes(out)


def find(b, start=0, step=4, least=32):
    """-> [(address, end, size)]; after a piece the search goes on behind it"""
    p, out = start, []
    while p < len(b) - 8:
        if b[p] & 1:                                                     # a piece always begins with a plain byte
            try:
                d, end = unpack(b, p)
                if len(d) >= least and len(d) > (end - p) * 0.9:
                    out.append((p, end, len(d)))
                    p = -(-end // step) * step
                    continue
            except (ValueError, IndexError):
                pass
        p += step
    return out


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    if len(sys.argv) < 3 or sys.argv[1] != "find":
        raise SystemExit(__doc__)
    got = find(Path(sys.argv[2]).read_bytes(), *[int(x, 0) for x in sys.argv[3:5]])
    for p, end, size in got:
        print(f"{p:#x}\t{end - p} -> {size}")
    print(len(got), "pieces")
