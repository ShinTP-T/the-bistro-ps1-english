"""Text in a game's own 16-bit codes, where a code is a cell of a font picture. General; first seen in The Conveni.

usage: tiletext.py sheet <cell width> <cell height> <out.png> <font.tim> [more.tim]   numbered cells, to write down the characters once
       tiletext.py text <charmap.txt> <file> [end code, default found]                id, SHA-1 and text of a file with an offset table or of a program
       tiletext.py find <file> ...                            where 16-bit text lies in any file or program, with its likely codes (nothing of the game must be known)
"text" with --flags 3000: a code is a cell only with one of these bits (they mean half or full width, colour ...), the cell is the rest; other codes up to FF are
marks of the text (The Conveni 2: 1xxx half, 2xxx full width, 23 end, 2F new line). glyphs.py reads the characters of an unknown font.
charmap.txt: the characters in the order of the cells, any number a line; codes without a cell appear as <4002>. Output of "text" is private."""
import hashlib
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np


def pieces(b, places):
    """Contents of the pieces between the addresses of an offset table as 16-bit codes"""
    ends = list(places[1:]) + [len(b)]
    return [struct.unpack_from(f"<{(e - p) // 2}H", b, p) for p, e in zip(places, ends) if e > p]


def end_code(b, places):
    """-> (end code, share of the pieces that contain it, other high codes) if the pieces look like text in 16-bit codes, else None"""
    parts = [p for p in pieces(b, places) if p]
    if len(parts) < 8:
        return None
    code, n = Counter(p[-1] for p in parts).most_common(1)[0]
    body = Counter(x for p in parts for x in p if x != code)
    low = sum(c for x, c in body.items() if x < 0x1000)
    if n < len(parts) * 0.8 or code < 0x100 or not body or low < sum(body.values()) * 0.85 or len(body) < 24:
        return None
    return code, n / len(parts), [x for x, _ in body.most_common() if x >= 0x1000][:12]


def strings(b, code, highest, base=0):
    """Strings of a program: (address, codes) that finish with the end code; a code is a cell below highest or a control code of the same kind"""
    w, start = struct.unpack(f"<{len(b) // 2}H", b[:len(b) // 2 * 2]), None
    for i, x in enumerate(w):
        good = x < highest or x != code and x >> 8 == code >> 8
        if x == code and start is not None:
            while start < i and w[start] == 0:           # zero words in front belong to other data
                start += 1
            if i - start > 1:
                yield base + start * 2, w[start:i]
            start = None
        elif good:
            start = i if start is None else start
        else:
            start = None


def flagged(b, code, flags, highest, base=0, near=512):
    """Like strings, for codes whose high bits are flags -> (address, codes). A lone hit far from all others is chance (code, tables) and is left out."""
    w, start, out = struct.unpack(f"<{len(b) // 2}H", b[:len(b) // 2 * 2]), None, []
    for i, x in enumerate(w):
        cell = x & flags and x & ~flags & 0xFFFF < highest
        if x == code:
            if start is not None and any(y & flags for y in w[start:i]):
                out.append((base + start * 2, w[start:i]))
            start = None
        elif cell or 0x20 <= x < 0x80:
            start = i if start is None else start
        else:
            start = None
    ends = [a + 2 * len(c) + 2 for a, c in out]
    return [x for k, x in enumerate(out) if k and x[0] - ends[k - 1] < near or k + 1 < len(out) and out[k + 1][0] - ends[k] < near]


def regions(b, step=1024):
    """Places that look like text in 16-bit codes -> [(start, end, high bytes, end codes)]. In text the high bytes are few and the low bytes many; in code, sound and
    pictures it is not so. End codes: what stands most often before a zero or, without zeros, the commonest codes outside the letters."""
    w = np.frombuffer(b[:len(b) // 2 * 2], "<u2")
    n, good = len(w) // step, []
    for i in range(n):
        x = w[i * step:i * step + step]
        x = x[x != 0]
        if len(x) < step * 0.6:
            continue
        high, low = np.bincount(x >> 8, minlength=256), np.unique(x & 255).size
        top = np.sort(high)[::-1]
        letters = np.flatnonzero(high > len(x) * 0.02)
        same = np.bincount(x).max() / len(x)
        steps = np.mean(np.abs(np.diff(x.astype(int))) <= 1)
        if top[:9].sum() > 0.93 * len(x) and low > 90 and np.unique(x).size > 0.12 * len(x) and same < 0.3 and steps < 0.15 and np.unique(x[x >= 0xC000]).size < 12 \
                and (letters < 0x80).sum() >= 2 and np.ptp(letters[letters < 0x80]) < 0x48:
            good.append(i)
    out = []
    for i in good:
        if out and i - out[-1][1] <= 2:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    result = []
    for a, z in out:
        x = w[a * step:z * step]
        high = np.bincount(x >> 8, minlength=256)
        before = Counter(int(v) for v, y in zip(x, x[1:]) if v and not y)
        ends = [f"{c:04X} ({k}x before zeros)" for c, k in before.most_common(2) if k > 8 and 3 * k > (x == c).sum()] + [f"{c:04X} ({k}x)" for c, k in Counter(x.tolist()).most_common(4) if c][:3]
        result.append((a * step * 2, z * step * 2, " ".join(f"{h:02X}" for h in np.flatnonzero(high > (z - a) * step * 0.01)), ends))
    return result


def charmap(path):
    return dict(enumerate("".join(Path(path).read_text(encoding="utf-8").splitlines())))


def hidden(b, ends=()):
    """Text in 16-bit codes anywhere in a file, without a table: -> (end code, strings, codes, [(address, codes) ...]) or None. Needs numpy.
    A string is a run of at least 8 low codes (below 1000h; single higher ones may be controls) in front of the end code. Its codes jump up and down and hardly
    repeat; coordinates, maps, curves and sound rarely look like that. A find is a hint: read some of it with a charmap before believing it."""
    w = np.frombuffer(b[:len(b) // 2 * 2], "<u2")
    if len(w) < 32:
        return None
    high = Counter(w[w >= 0x4000].tolist())
    best = None
    for end in dict.fromkeys([*ends, 0xFFFF, *(c for c, n in high.most_common(4) if n >= 8)]):
        found, stops = [], np.flatnonzero(w == end)
        for a, z in zip(np.concatenate([[-1], stops[:-1]]) + 1, stops):
            t = w[max(a, z - 600):z]
            bad = np.flatnonzero((t >= 0x1000) & (np.concatenate([t[1:] >= 0x1000, [False]]) | (t < 0x2000)))      # two high ones in a row: not text
            t = t[bad[-1] + 1:] if len(bad) else t
            low = t[(t < 0x1000) & (t > 0)]
            if len(low) < 8 or len(low) < len(t) * 0.75:
                continue
            way = np.diff(low.astype(int))
            step, turns = np.abs(way), (way[1:] * way[:-1] < 0).mean()                     # curves go one way for long, text turns all the time
            if turns > 0.4 and (step == 0).mean() < 0.12 and (step < 4).mean() < 0.3 and np.median(step) > 15 and len(set(low.tolist())) > len(low) * 0.35:
                found.append((int(z - len(t)) * 2, t.tolist()))
        n = sum(len(t) for _, t in found)
        codes = {c for _, t in found for c in t}
        if len(found) >= 6 and len(codes) >= 40 and n > len(codes) * 1.5 and (not best or n > best[2]):
            best = end, len(found), n, found
    return best


def show(codes, chars, flags=0):
    if flags:
        return "".join(chars.get(x & ~flags, f"<{x:04X}>") if x & flags else f"<{x:02X}>" for x in codes)
    return "".join(chars.get(x, f"<{x:04X}>") for x in codes)


def tim(b, palette=0):
    """Rows of colours (0-255 grey for a font without palette) of a 4, 8 or 16-bit picture"""
    import numpy as np
    kind, at, colours = struct.unpack_from("<I", b, 4)[0], 8, None

    def rgb(v):
        v = np.asarray(v, dtype=np.uint16)
        return np.stack([(v & 31) << 3, (v >> 5 & 31) << 3, (v >> 10 & 31) << 3], -1).astype("uint8")
    if kind & 8:
        size, w, h = struct.unpack_from("<I4xHH", b, at)
        colours = np.frombuffer(b, "<u2", w * h, at + 12)
        at += size
    w, h = struct.unpack_from("<8xHH", b, at)
    data = np.frombuffer(b, "u1", w * h * 2, at + 12)
    if kind & 7 == 2:
        return rgb(data.view("<u2").reshape(h, w))
    n = 256 if kind & 7 else 16
    cells = data.reshape(h, w * 2) if kind & 7 else np.stack([data & 15, data >> 4], -1).reshape(h, w * 4)
    return rgb(colours[palette * n:palette * n + n])[cells] if colours is not None else np.repeat((cells * (255 // (n - 1)))[..., None], 3, 2).astype("uint8")


def main():
    if sys.argv[1] == "find":
        for f in sys.argv[2:]:
            b = Path(f).read_bytes()
            head, base = (2048, struct.unpack_from("<I", b, 24)[0]) if b[:8] == b"PS-X EXE" else (0, 0)
            for a, z, high, ends in regions(b[head:]):
                print(f"{Path(f).name}  {base + a:08X}-{base + z:08X}  high bytes {high}; end code perhaps {', '.join(ends)}")
        return
    flags = 0
    if "--flags" in sys.argv:
        i = sys.argv.index("--flags")
        flags = int(sys.argv[i + 1], 16)
        del sys.argv[i:i + 2]
    if sys.argv[1] == "sheet":
        import numpy as np
        from PIL import Image, ImageDraw
        cw, ch, out, rows, first = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], [], 0
        for f in sys.argv[5:]:
            a = tim(Path(f).read_bytes())
            a = np.where(a.any(-1, keepdims=True), 255, 0).astype("uint8").repeat(3, 2)
            across = a.shape[1] // cw
            for y in range(a.shape[0] // ch):
                rows.append((first, a[y * ch:y * ch + ch, :across * cw]))
                first += across
        im = Image.new("RGB", (70 + max(r.shape[1] for _, r in rows) * 3, len(rows) * (ch * 3 + 4)), (40, 40, 80))
        d = ImageDraw.Draw(im)
        for i, (n, r) in enumerate(rows):
            d.text((4, i * (ch * 3 + 4) + ch), f"{n} {n:X}", fill=(255, 220, 0))
            im.paste(Image.fromarray(r).resize((r.shape[1] * 3, ch * 3), 0), (70, i * (ch * 3 + 4)))
        im.save(out)
        print(f"{len(rows)} rows, {first} cells")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from first_look import table
    chars, b = charmap(sys.argv[2]), Path(sys.argv[3]).read_bytes()
    name, places = Path(sys.argv[3]).name, [] if flags else table(b)
    code = int(sys.argv[4], 16) if len(sys.argv) > 4 else (end_code(b, places) or [0])[0]
    if not code:
        raise SystemExit("No end code found; name it.")
    if flags:
        head, base = (2048, struct.unpack_from("<I", b, 24)[0]) if b[:8] == b"PS-X EXE" else (0, 0)
        found = [(f"{name}@{p:08X}", c) for p, c in flagged(b[head:], code, flags, len(chars), base)]
    elif b[:8] == b"PS-X EXE":
        found = [(f"{name}@{p:08X}", c) for p, c in strings(b[2048:], code, len(chars), struct.unpack_from("<I", b, 24)[0])]
    else:
        found = [(f"{name}#{i}", c) for i, c in enumerate(pieces(b, places))]
    for i, c in found:
        text = show(c, chars, flags)
        print(i, hashlib.sha1(text.encode("utf-8")).hexdigest()[:12], text, sep="\t")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    main()
