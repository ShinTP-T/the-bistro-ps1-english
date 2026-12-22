"""Pictures that a file holds as blocks for the picture memory: length, x, y, width, height, pixels. TIM files consist of such blocks, and so do many games'
own containers (tag 0000600C of the Shin Theme Park games, picture packs of one frame a block). General: found by the arithmetic of the blocks, no format needed.

usage: vrampics.py list <file or folder> ...                      blocks of every file: pictures, palettes, bytes covered
       vrampics.py sheet <file> <out.png> [first [number]]        numbered pictures with the palette that stands before them
       vrampics.py same <folder A> <folder B> <out.tsv>           the same drawings in two versions of a game (also PC against PlayStation),
                                                                   whatever their colours, palette order and empty border
       vrampics.py bring <folder A> <A with finished pictures> <folder B> <new folder>
                                                                  pictures changed in version A, put into copies of the files of version B
"same" tells which finished picture of version A can be put into version B, and which pictures only B has. Needs numpy, for sheets Pillow."""
import difflib
import hashlib
import sys
from collections import Counter, defaultdict, namedtuple
from pathlib import Path

import numpy as np

Block = namedtuple("Block", "at flags x y w h data")          # at = place of the length; data = place of the pixels


def blocks(b):
    """Every block of a file, in order, none inside another one"""
    out = []
    if len(b) < 20:
        return out
    a = np.frombuffer(b[:len(b) // 2 * 2], "<u2").astype("i8")
    n = len(a) - 6
    low, high, x, y, w, h = (a[i:n + i] for i in range(6))
    flags, size = high >> 8, low | (high & 255) << 16
    good = (size == w * h * 2 + 12) & (w * h >= 8) & (x + w <= 1024) & (y + h <= 512) & np.isin(flags, (0, 1, 2, 3, 0x80, 0x81))
    end = 0
    for i in np.nonzero(good)[0].tolist():
        p = i * 2
        if p >= end and p + int(size[i]) <= len(b):
            end = p + int(size[i])
            out.append(Block(p, int(flags[i]), int(x[i]), int(y[i]), int(w[i]), int(h[i]), p + 12))
    return out


def pictures(b):
    """[(block, bits a pixel, palette block or None)]"""
    out, palette = [], None
    for k in blocks(b):
        tim = int.from_bytes(b[k.at - 4:k.at], "little") if k.at >= 8 and b[k.at - 8:k.at - 4] == b"\x10\0\0\0" else None
        colours = k.w * k.h
        if k.flags & 0x80 or tim is not None and tim & 8 or tim is None and k.h <= 4 and k.w in (16, 256) and k.y >= 224:
            palette = k
        elif tim is not None:
            palette = None
            out.append((k, {0: 4, 1: 8, 2: 16}.get(tim & 7, 16), None))
        else:
            bits = {1: 8, 2: 16}.get(k.flags) or (8 if palette and palette.w == 256 and colours else 4)
            out.append((k, bits, palette))
    return out


def rgb(v):
    v = v.astype("u2")
    return np.stack([(v & 31) << 3, (v >> 5 & 31) << 3, (v >> 10 & 31) << 3], -1).astype("u1")


def pixels(b, k, bits, palette=None):
    d = np.frombuffer(b, "u1", k.w * k.h * 2, k.data)
    if bits == 16:
        return rgb(d.view("<u2").reshape(k.h, k.w))
    cells = d.reshape(k.h, k.w * 2) if bits == 8 else np.stack([d & 15, d >> 4], -1).reshape(k.h, k.w * 4)
    if palette is not None and palette.w * palette.h >= 1 << bits:
        return rgb(np.frombuffer(b, "<u2", 1 << bits, palette.data))[cells]
    return np.repeat((cells * (255 // ((1 << bits) - 1)))[..., None], 3, 2).astype("u1")


def files(path):
    path = Path(path)
    return [path] if path.is_file() else [p for p in sorted(path.rglob("*")) if p.is_file() and p.stat().st_size < 60_000_000]


def key(b, k, bits):
    """The drawing without its colours and its empty border: (colours numbered in the order in which they appear, only its outline); None = nothing drawn"""
    d = np.frombuffer(b, "u1", k.w * k.h * 2, k.data)
    a = d.view("<u2").reshape(k.h, -1) if bits == 16 else d.reshape(k.h, -1) if bits == 8 else np.stack([d & 15, d >> 4], -1).reshape(k.h, -1)
    ink = a != a[0, 0]
    rows, cols = np.nonzero(ink.any(1))[0], np.nonzero(ink.any(0))[0]
    if not len(rows) or ink.sum() < 12:
        return None
    a = a[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    _, first, back = np.unique(a, return_index=True, return_inverse=True)
    order = np.argsort(np.argsort(first))
    shape = ink[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    return (a.shape, hashlib.sha1(order[back].astype("u2").tobytes()).hexdigest()), (a.shape, "outline", hashlib.sha1(shape.tobytes()).hexdigest()) if (~shape).sum() > 12 else None


def numbers(b, k, bits):
    """The picture as numbers of its colours"""
    d = np.frombuffer(b, "u1", k.w * k.h * 2, k.data)
    return d.view("<u2").reshape(k.h, -1) if bits == 16 else d.reshape(k.h, -1) if bits == 8 else np.stack([d & 15, d >> 4], -1).reshape(k.h, -1)


def packed(a, bits):
    return a.astype("<u2").tobytes() if bits == 16 else a.astype("u1").tobytes() if bits == 8 else (a[:, ::2] | a[:, 1::2] << 4).astype("u1").tobytes()


def bring(a, finished, b, out):
    """A picture that somebody changed in version A (lettering in English) goes to its twin in version B. The colours follow from the two originals,
    pixel by pixel; a colour that the original picture did not use becomes the most similar one that it did."""
    Path(out).mkdir(parents=True)
    same(a, b, Path(out) / "same.tsv")
    old = {f.name: f.read_bytes() for f in files(a)}
    new = {f.name: f.read_bytes() for f in files(finished) if f.name in old}
    pics = {}
    for n, x in old.items():                                                     # by number: finished pictures may have another width
        if n in new and new[n] != x:
            one, two = pictures(x), pictures(new[n])
            if len(one) == len(two):
                pics[n] = {k.at: (k, bits, p, q[0]) for (k, bits, p), q in zip(one, two)}
    changed, done, skipped, rows = {}, 0, Counter(), ["picture\tkind\tfrom\tpixels that agree in the originals"]
    for line in (Path(out) / "same.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        name, at, _, how, others = line.split("\t")
        for other in others.split():
            file, _, place_ = other.partition("#")
            k, bits, palette, k2 = pics.get(file, {}).get(int(place_.partition("@")[2], 16), (None, 0, None, None))
            if k is None or old[file][k.data:k.data + k.w * k.h * 2] == new[file][k2.data:k2.data + k2.w * k2.h * 2]:
                continue
            path = name.rpartition("#")[0]
            raw = changed.setdefault(path, bytearray((Path(b) / path if Path(b).is_dir() else Path(b)).read_bytes()))
            mine = next(((q, z) for q, z, _ in pictures(bytes(raw)) if q.at == int(at, 16)), None)
            if not mine or (mine[0].w, mine[0].h, mine[1]) != (k.w, k.h, bits) or bits == 16:
                skipped["the originals have different sizes"] += 1
                break
            x, y, z = numbers(old[file], k, bits), numbers(bytes(raw), mine[0], bits), numbers(new[file], k2, bits)
            ground = z[0, 0]
            if z.shape != x.shape:                                               # narrower: room on the right; wider: only if nothing is lost
                if (z[x.shape[0]:] != ground).any() or (z[:, x.shape[1]:] != ground).any():
                    skipped["the finished picture is larger than the room"] += 1
                    rows.append(f"{name}\tTOO LARGE {z.shape[1]}x{z.shape[0]} for {x.shape[1]}x{x.shape[0]}\t{other}\t")
                    break
                z = z[:x.shape[0], :x.shape[1]]
                z = np.pad(z, ((0, x.shape[0] - z.shape[0]), (0, x.shape[1] - z.shape[1])), constant_values=ground)
            n = 1 << bits
            votes = np.bincount(x.astype("i8").ravel() * n + y.ravel(), minlength=n * n).reshape(n, n)
            to, used = votes.argmax(1), votes.any(1)
            agree = max(votes.max(1).sum() / x.size, ((x != x[0, 0]) == (y != y[0, 0])).mean())         # colours that follow each other, or at least the same strokes
            if agree < 0.9 and how == "place":                                   # the same place, but another picture
                skipped["the same place, but another picture"] += 1
                break
            colours = rgb(np.frombuffer(old[file], "<u2", n, palette.data)).astype("i4") if palette is not None and palette.w * palette.h >= n else np.arange(n)[:, None].repeat(3, 1)
            for i in np.unique(z):
                if not used[i]:
                    to[i] = to[min(np.nonzero(used)[0], key=lambda j: ((colours[i] - colours[j]) ** 2).sum())]
            q = mine[0]
            raw[q.data:q.data + q.w * q.h * 2] = packed(to[z].astype("u2" if bits == 16 else "u1"), bits)
            done += 1
            rows.append(f"{name}\t{how}\t{other}\t{agree:.2f}")
            break
    for path, raw in changed.items():
        p = Path(out) / "files" / path.replace("\\", "/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
    (Path(out) / "brought.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    print(f"{done} pictures brought into {len(changed)} files, not: {dict(skipped) or 'none'}")
    return done


def lined_up(mine, sizes):
    """{number of a picture: place in the file of the other version whose pictures have the same sizes in the same order}"""
    best = ({}, 0)
    if len(set(mine)) < 5:
        return {}
    have = Counter(mine)
    for name, theirs in sizes.items():
        if sum((have & Counter(x[:2] for x in theirs)).values()) < max(best[1], len(mine) * 0.5, 6):
            continue
        m = difflib.SequenceMatcher(None, mine, [x[:2] for x in theirs], autojunk=False)
        found = {i + q: f"{name}#{j + q}@{theirs[j + q][2]:X}" for i, j, n in m.get_matching_blocks() if n >= 3 for q in range(n)}
        if len(found) > best[1]:
            best = found, len(found)
    return best[0]


def same(a, b, out):
    """-> rows (file B, number, size, file A, number)"""
    known, sizes = defaultdict(list), {}
    for f in files(a):
        d = f.read_bytes()
        sizes[f.name] = [(k.w, k.h, k.at) for k, _, _ in pictures(d)]
        for n, (k, bits, _) in enumerate(pictures(d)):
            if (drawing := key(d, k, bits)):
                for x in filter(None, drawing):
                    known[x].append(f"{f.name}#{n}@{k.at:X}")
    rows, kinds, total, hit = ["picture\tbytes at\twords x rows\tkind\tthe same in the other version"], {}, 0, 0
    for f in files(b):
        d = f.read_bytes()
        neighbours = lined_up([(k.w, k.h) for k, _, _ in pictures(d)], sizes)
        for n, (k, bits, _) in enumerate(pictures(d)):
            drawing = key(d, k, bits)
            if not drawing:
                continue
            total += 1
            other = known.get(drawing[0], ())
            how = "same" if other else ""
            if not other and drawing[1] in known:                                   # another palette, where several numbers stand for one colour
                other, how = known[drawing[1]], "outline"
            if not other and n in neighbours:                                        # recoloured or drawn again, but at the same place among equal neighbours
                other, how = [neighbours[n]], "place"
            kinds[how] = kinds.get(how, 0) + 1
            hit += bool(other)
            rows.append(f"{f.relative_to(b).as_posix() if Path(b).is_dir() else f.name}#{n}\t{k.at:X}\t{k.w}x{k.h}\t{how}\t{' '.join(other[:40])}")
    Path(out).write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    print(f"{total} pictures, {kinds.get('same', 0)} with the same drawing in the other version, {kinds.get('outline', 0)} with the same outline and other colours, {kinds.get('place', 0)} only at the same place between pictures of equal size: look at these")
    return total, hit


def sheet(f, out, first=0, number=200, width=1200):
    from PIL import Image, ImageDraw
    b = Path(f).read_bytes()
    ims = [(n, Image.fromarray(pixels(b, k, bits, p))) for n, (k, bits, p) in enumerate(pictures(b)) if first <= n < first + number]
    place_, x, y, row = [], 0, 0, 0
    for n, im in ims:
        w, h = max(im.width, 34) + 6, im.height + 16
        if x + w > width and x:
            x, y, row = 0, y + row, 0
        place_.append((n, im, x, y))
        x, row = x + w, max(row, h)
    big = Image.new("RGB", (width, y + row), (70, 70, 110))
    d = ImageDraw.Draw(big)
    for n, im, x, y in place_:
        d.text((x + 2, y), str(n), fill=(255, 230, 0))
        big.paste(im, (x + 2, y + 13))
    big.save(out)
    print(f"{len(ims)} pictures")


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("list", "sheet", "same", "bring"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "same":
        same(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1] == "bring":
        bring(*sys.argv[2:6])
    elif sys.argv[1] == "sheet":
        sheet(sys.argv[2], sys.argv[3], *map(int, sys.argv[4:6]))
    else:
        for p in (f for x in sys.argv[2:] for f in files(x)):
            b = p.read_bytes()
            k, pics = blocks(b), pictures(b)
            if k:
                print(p.name, f"{len(pics)} pictures, {len(k) - len(pics)} palettes, {sum(q.w * q.h * 2 + 12 for q in k) * 100 // len(b)} % of the file", sep="\t")


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    main()
