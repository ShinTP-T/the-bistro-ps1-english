"""Japanese text in standard codes (Shift JIS), told apart from picture, sound and packed data that only looks like it. General.

usage: japanese.py <file> [more files]     characters found: real / by the old rule (runs of four, a quarter kana)
runs(b) -> [(address, bytes)] of real text. A run is weighed in bits: how much better a model of Japanese (kana by their frequency, everyday kanji)
explains it than a model of data (characters by chance, bytes that repeat the bytes just before). STRONG alone is proof even in 600 MB of noise;
a weaker run counts only close to a strong one. Tables of characters in the order of the code (sorting, keyboards) are not text."""
import re
import sys
from bisect import bisect_left
from math import log2
from pathlib import Path

LEAD, TRAIL = rb"\x81-\x9f\xe0-\xea", rb"\x40-\x7e\x80-\xfc"
CHAR = rb"(?:\x82[\x9f-\xf1]|\x83[\x40-\x96]|\x81[\x41\x42\x45\x5b\x75\x76]|[\x88-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc])"
RUN = re.compile(CHAR + rb"{4,}")
KANA = re.compile(rb"\x82[\x9f-\xf1]|\x83[\x40-\x96]")
# second bytes in the order of their frequency in 229,000 characters of four games (numbers only)
STRONG, NEAR, REACH = 26, 6, 2048
CHANCE = log2(1 / 6000)                                                    # one of the characters that the search lets through
ORDER = "\u30fc。、\u306e\u30f3\u307e\u3044\u3067\u3057\u3092\u30eb\u305f\u304c\u306b\u306a\u30a4\u3066\u30b9\u3068\u30e9\u30ea\u30c8\u308a\u306f\u308b\u304b\u30ef\u3063\u30c3\u308c\u30db\u30d6\u30b7\u30c6\u30e5\u30ec\u30bf\u30d5\u3055\u304f\u3046\u3093\u30c9\u3082\u3089\u30d7\u30af\u304d\u304a\u30cb\u30ed\u30a2\u30ab\u30b3\u30aa\u3053\u305b\u30a3\u30ba\u30a7\u3042\u3088\u308f\u30e2\u30de\u30e0\u30c1\u30ca\u30b8\u30df\u3081\u30a6\u3060\u30e1\u30bd\u3084\u30dc\u30cd\u3051\u30b0\u30a8\u3048\u30d0\u307f\u30d1\u306d\u30d9\u30b6\u30ce\u30c7\u30e7\u30d4\u30bb\u3054\u305d\u30e8\u3061\u3083\u30dd\u3064\u30b4\u30a9\u30e3\u3059\u3069\u30b5\u30ad\u3050\u307b\u305a\u3058\u308d\u3079\u3078\u306c\u3080\u3073\u3052\u3072\u3086\u3070\u3088\u3085\u3087\u30b1\u30c4\u30cc\u30d2\u30d8\u30e4\u30e6\u30ac\u30ae\u30bc\u30be\u30c0\u30d3\u30da\u30a1\u30a5\u3041\u304e\u3056\u305c\u305e\u3062\u3065\u3076\u307c\u3071\u3074\u3077\u307a\u307d\u3043\u3045\u3047\u3049\u30cf\u30c5\u305e\u30fb「」"
RANK = {}
for _c in ORDER:
    RANK.setdefault(_c.encode("cp932"), len(RANK))
_sum = sum(1 / (r + 8) for r in range(len(RANK)))
BITS = {c: log2(0.75 / _sum / (r + 8)) for c, r in RANK.items()}
RARE, EVERYDAY, STRANGE = log2(0.004 / 80), log2(0.24 / 2965), log2(0.006 / 3390)


def weight(run, before=b"", after=b"", table=False):
    """Bits in favour of Japanese; table: rows of the alphabet count, too"""
    total, seen, n, last, steps = 0.0, [0] * 256, 0, -1, 0
    for i in range(0, len(run), 2):
        a, z = run[i], run[i + 1]
        text = BITS.get(run[i:i + 2]) or (RARE if a < 0x84 else EVERYDAY if a < 0x98 else STRANGE)
        again = (seen[a] / n) * (seen[z] / n) if n else 0
        total += max(min(text - log2(0.5 * 2 ** CHANCE + 0.5 * again), 9), -9)
        seen[a] += 1
        seen[z] += 1
        n += 2
        code = a << 8 | z
        steps += 0 < code - last <= 2
        last = code
    if steps * 2 > len(run) // 2 and not table:                             # the alphabet itself
        return -99.0
    # kana table with both kinds side by side: the second bytes climb, too
    pairs = [run[i] << 8 | run[i + 1] for i in range(0, len(run), 4)]
    if len(pairs) > 5 and sum(0 <= y - x <= 4 for x, y in zip(pairs, pairs[1:])) * 3 > len(pairs) * 2 and not table:
        return -99.0
    return total + (2 if after[:1] in (b"\0", b"\n", b"\r", b"%", b"\\", b"") else -1) + (1 if before[-1:] in (b"\0", b"\n", b"") else 0)


def candidates(b):
    """All runs of four or more; numpy, if there, passes over the rest of a big file"""
    if len(b) > 1 << 20:
        try:
            import numpy as np
        except ImportError:
            np = None
        if np is not None:
            lead, trail = np.zeros(256, "u1"), np.zeros(256, "u1")
            lead[[0x81, 0x82, 0x83, *range(0x88, 0xA0), *range(0xE0, 0xEB)]] = 1
            trail[[*range(0x40, 0x7F), *range(0x80, 0xFD)]] = 1
            end = 0
            for at in range(0, len(b), 1 << 24):
                a = np.frombuffer(b, "u1", min(len(b) - at, (1 << 24) + 8), at)
                if len(a) < 9:
                    break
                ok = lead[a[:-1]] & trail[a[1:]]
                for p in (np.flatnonzero(ok[:-6] & ok[2:-4] & ok[4:-2] & ok[6:]) + at).tolist():
                    if p >= end:
                        m = RUN.match(b, p)
                        if m:
                            end = m.end()
                            yield p, m.group()
            return
    for m in RUN.finditer(b):
        yield m.start(), m.group()


def runs(b, strong=STRONG, near=NEAR):
    found = [(p, r, weight(r, b[max(p - 1, 0):p], b[p + len(r):p + len(r) + 1])) for p, r in candidates(b)
             if len(KANA.findall(r)) * 8 >= len(r)]
    sure = [p for p, _, w in found if w >= strong]

    def close(p):
        i = bisect_left(sure, p - REACH)
        return i + 1 < len(sure) and sure[i + 1] <= p + REACH                    # two proofs nearby

    def kept(p, r, w):
        if w >= strong:
            return True
        if not close(p):
            return False
        whole = p and b[p - 1] < 0x20 and b[p + len(r):p + len(r) + 1] < b"\x20"     # a string of its own between two that are proven
        return w >= near or whole and weight(r, table=True) > -8
    return [(p, r) for p, r, w in found if kept(p, r, w)]


def count(b):
    return sum(len(r) // 2 for _, r in runs(b))


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    for f in sys.argv[1:]:
        d = Path(f).read_bytes()
        old = sum(len(r) // 2 for _, r in candidates(d) if len(KANA.findall(r)) * 8 >= len(r))
        print(f"{count(d):9,} / {old:9,}  {Path(f).name}")
