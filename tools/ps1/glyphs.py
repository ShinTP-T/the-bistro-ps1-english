"""Read an unknown Japanese font picture by machine: every cell is compared with the same characters in other fonts, so that a person looks at doubtful cells only.

usage: glyphs.py guess <file> [bytes to skip]                       font without a header: size and order of its cells (the likeliest first)
       glyphs.py sheet <font> <out.png>                             all cells with their numbers, to see whether size, order and colours are right
       glyphs.py read  <font> <new output folder> [--with <library.npz>] ... [--fix <corrections.txt>]
                                                                    charmap.txt, cells.tsv, doubtful.png (every drawing once)
       glyphs.py test  <font> <charmap> [--with <library.npz>] ...  the same against a table that is known: right, wrong, doubtful
       glyphs.py learn <library.npz> <font> <charmap>               keep the glyphs of a finished game as a reference (game data: private, never published)
<font>    picture.tim+more.tim:12x16        cells of a TIM or BMP picture, row after row
          file.bin:16x16x4                  no header, 4 bits a pixel, every cell stored on its own; add @<skip> for bytes before it (hex)
          file.bin:16x16x4/256              no header, a picture 256 pixels wide
          add =2 or =1,3 at the end to say which colours are the letter; default: the commonest colour is paper, the next one the letter
<charmap> text file in cell order (as in tiletext.py), or "sjis:<across>" for a font in Shift JIS order from 8140 on
Corrections: one line a cell, "<cell> <character>"; they count as sure, and cells with the same drawing follow.
References: Japanese fonts of Windows in several sizes (their own bitmaps where they have some) and the libraries given with --with.
Marks: "sure" needs a high score, a clear distance to the second best character and agreement of the references. Twins such as \u30ab and \u529b are decided by the neighbours."""
import hashlib
import os
import struct
import sys
import tempfile
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
S, FIELDS = 32, 8                                                             # side of the normalised glyph, fields a side
SURE = (0.55, 0.10)                                                           # score and distance for "sure"; measured with test
FONTS = (("msgothic.ttc", 12, 0), ("msgothic.ttc", 12, 1), ("msgothic.ttc", 14, 0), ("msgothic.ttc", 16, 0), ("msgothic.ttc", 16, 1), ("msmincho.ttc", 16, 0),
         ("meiryo.ttc", 16, 0), ("BIZ-UDGothicB.ttc", 16, 0), ("YuGothM.ttc", 16, 0), ("YuGothB.ttc", 16, 0), ("YuGothB.ttc", 13, 0), ("YuGothM.ttc", 32, 0))    # name, height, one pixel bolder
TWINS = ("\u5341┼╋┿┃┸┰╂+", "\u53e3\u56d7\u30ed", "\u58eb\u571f", "\u4e00\u30fc―－-‐—─−", "\u53e3\u30ed□\u56d7", "\u4e8c\u30cb=＝", "\u529b\u30ab", "\u5915\u30bf", "\u535c\u30c8", "\u516b\u30cf", "\u5de5\u30a8", "\u3078\u30d8", "\u3079\u30d9", "\u307a\u30da", "\u308a\u30ea", "〇○OoＯ0◯。", "lI1|｜│", "\u4e09\u30df≡", "\u5343\u30c1", "\u624d\u30aa", "\u30fb･.．", "、,，'", "xX×Ⅹ✕",
         "cC", "sS", "vVⅤ", "wW", "zZ", "\u58eb\u571f", "\u65e5\u66f0", "\u672b\u672a", "\u5df1\u5df2\u5df3", "~〜～", "\"″\u309b”", "★☆", "\u9593\u554f", "\u30ed\u53e3", "\u30ce/", "\u4eba\u5165", "pPρ", "kK", "uU", "yY", "iIⅠ")


def picture(b):
    """Numbers of the colours of a TIM or BMP picture, rows from the top"""
    if b[:4] == b"\x10\0\0\0":
        kind, at = struct.unpack_from("<I", b, 4)[0], 8
        if kind & 8:
            at += struct.unpack_from("<I", b, at)[0]
        w, h = struct.unpack_from("<8xHH", b, at)
        return unpack(b[at + 12:at + 12 + w * h * 2], (4, 8, 16)[kind & 3]).reshape(h, -1)
    import io
    im = Image.open(io.BytesIO(b))
    return np.asarray(im if im.mode in "PL" else im.convert("L")).astype(int)


def unpack(b, bits):
    d = np.frombuffer(b, "u1")
    if bits == 16:
        return np.frombuffer(b, "<u2", len(b) // 2).astype(int)
    if bits == 8:
        return d.astype(int)
    if bits == 1:
        return np.unpackbits(d).astype(int)                                   # first pixel = highest bit, as in BMP and BIOS fonts
    if bits == 2:
        return np.stack([d >> s & 3 for s in (0, 2, 4, 6)], -1).reshape(-1).astype(int)
    return np.stack([d & 15, d >> 4], -1).reshape(-1).astype(int)


def cells(spec):
    """-> array (number, height, width), True = letter"""
    spec, _, ink = spec.partition("=")
    path, _, form = spec.rpartition(":")
    form, _, skip = form.partition("@")
    form, _, across = form.partition("/")
    size = [int(x) for x in form.split("x")]
    w, h, out = size[0], size[1], []
    for p in path.split("+"):
        b = Path(p).read_bytes()[int(skip or "0", 16):]
        if len(size) == 3:
            a = unpack(b, size[2])
            if not across:
                out.append(a[:len(a) // (w * h) * w * h].reshape(-1, h, w))
                continue
            a = a[:len(a) // int(across) * int(across)].reshape(-1, int(across))
        else:
            a = picture(b)
        a = a[:a.shape[0] // h * h, :a.shape[1] // w * w]
        out.append(a.reshape(a.shape[0] // h, h, -1, w).swapaxes(1, 2).reshape(-1, h, w))
    a = np.concatenate(out)
    common = np.bincount(a.reshape(-1)).argsort()[::-1]
    letter = [int(x) for x in ink.split(",")] if ink else [common[1]]
    return np.isin(a, letter)


def table(spec, count):
    if spec.startswith("sjis"):
        across = int(spec.partition(":")[2] or 0)
        out = []
        for i in range(count):
            row, col = divmod(i, 188)
            lead, trail = 0x81 + row + (0x40 if row > 30 else 0), 0x40 + col + (col > 62)
            c = bytes([lead, trail]).decode("cp932", "replace")
            out.append(c if len(c) == 1 and c != "\ufffd" else "□")
        return out
    from tiletext import charmap
    known = charmap(spec)
    return [known.get(i, "□") for i in range(count)]


def plain(c):
    """Full-width letters and signs as their simple form"""
    return chr(ord(c) - 0xFEE0) if 0xFF01 <= ord(c) <= 0xFF5E else c


def alphabet():
    out = [chr(i) for i in range(33, 127)]
    for lead in [*range(0x81, 0xA0), *range(0xE0, 0xEB)]:
        for trail in [*range(0x40, 0x7F), *range(0x80, 0xFD)]:
            c = bytes([lead, trail]).decode("cp932", "replace")
            if len(c) == 1 and c != "\ufffd" and c != "\u3000":
                out.append(c)
    seen = {}
    return [seen.setdefault(c, c) for c in out if plain(c) == c and c not in seen]


def kind(c):
    if "\u3041" <= c <= "\u3096":
        return "h"
    if "\u30a1" <= c <= "\u30f6" or c == "\u30fc":
        return "k"
    if "\u4e00" <= c <= "\u9fa5" or c == "々":
        return "j"
    return "a" if c.isascii() and c.isalnum() else "s"


def prior(c):
    k = kind(c)
    if k == "j":
        return 0.0 if c == "々" or c.encode("cp932") < b"\x98\x9f" else -0.05       # level 1 first, rare characters later
    if k == "s":
        return -0.07 if "Α" <= c <= "ё" or "─" <= c <= "╿" else -0.02
    return 0.0


def places(masks):
    """Place of every glyph in its cell: left, top, right, bottom (pixels); zeros if it is empty"""
    out = np.zeros((len(masks), 4), np.float32)
    for i, m in enumerate(masks):
        ys, xs = np.nonzero(m)
        if len(ys):
            out[i] = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return out


def strokes(masks):
    """Features of glyphs that do not depend on size and place: how much edge of each of 8 directions lies in each of 8 x 8 fields, and the ink itself"""
    box, small = places(masks), np.zeros((len(masks), S + 8, S + 8), np.float32)
    for i, (m, (x0, y0, x1, y1)) in enumerate(zip(masks, box)):
        if x1 > x0:
            w, h = max(x1 - x0, 0.45 * (y1 - y0), 3) / 2, max(y1 - y0, 0.45 * (x1 - x0), 3) / 2          # thin glyphs stay thin
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            im = Image.new("L", (S + 8, S + 8))
            im.paste(Image.fromarray(np.asarray(m, "u1") * 255).transform((S, S), Image.Transform.EXTENT, (cx - w, cy - h, cx + w, cy + h), Image.Resampling.NEAREST), (4, 4))
            small[i] = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255
    out = np.zeros((len(masks), 9 * FIELDS ** 2), np.float32)
    for at in range(0, len(masks), 2000):
        a = small[at:at + 2000]
        gy, gx = np.gradient(a, axis=(1, 2))
        angle, much = np.arctan2(gy, gx) / (np.pi / 4), np.hypot(gx, gy)
        low = np.floor(angle).astype(int)
        part = angle - low
        maps = np.stack([much * (np.where(low % 8 == k, 1 - part, 0) + np.where((low + 1) % 8 == k, part, 0)) for k in range(8)] + [a * 0.4], 1)
        q = maps.reshape(len(a), 9, FIELDS, 5, FIELDS, 5).sum((3, 5))
        for axis in (2, 3):                                                   # soft borders between the fields
            wide = np.pad(q, [(0, 0), (0, 0)] + [(1, 1) if k == axis else (0, 0) for k in (2, 3)])
            q = np.take(wide, range(FIELDS), axis) / 4 + np.take(wide, range(1, FIELDS + 1), axis) / 2 + np.take(wide, range(2, FIELDS + 2), axis) / 4
        v = np.sqrt(np.maximum(q, 0)).reshape(len(a), -1)
        out[at:at + 2000] = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-6)
    return out


def drawn(job):
    """One font in one size: name, features, places, which characters it has"""
    path, size, bold, chars = job
    font = ImageFont.truetype(path, size)

    def draw(c):
        im = Image.new("1", (size + 8, size + 8))
        ImageDraw.Draw(im).text((4, 2), c, 1, font=font)
        return np.asarray(im)
    missing = draw("\U0010fffd")
    masks = [draw(c) for c in chars]
    has = [bool(m.any()) and not np.array_equal(m, missing) for m in masks]
    if bold:                                                                  # many game fonts are drawn two pixels wide
        masks = [m | np.pad(m, ((0, 0), (1, 0)))[:, :-1] for m in masks]
    return f"{Path(path).stem} {size}{'+' if bold else ''}", strokes(masks), places(masks), has


def windows_fonts(chars):
    """-> names, features, places, has[font, character]. Drawn once, then kept in the temporary folder."""
    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    use = [(n, s, b) for n, s, b in FONTS if (folder / n).exists()]
    if not use:
        raise SystemExit("no Japanese font of Windows found (msgothic.ttc and others)")
    key = hashlib.sha1(repr((use, "".join(chars), S, FIELDS, strokes.__code__.co_code)).encode()).hexdigest()[:12]
    kept = Path(tempfile.gettempdir()) / f"glyph_references_{key}.npz"
    if kept.exists():
        d = np.load(kept)
        return list(d["names"]), d["f"], d["g"], d["has"]
    with Pool(min(len(use), 8)) as pool:
        names, f, g, has = zip(*pool.map(drawn, [(str(folder / n), s, b, "".join(chars)) for n, s, b in use]))
    out = list(names), np.stack(f), np.stack(g), np.array(has)
    np.savez(kept, names=out[0], f=out[1], g=out[2], has=out[3])
    return out


def recognise(masks, libraries=()):
    """-> [(character, "sure" | "doubtful" | "blank", score, distance, [other candidates])] and the names of the references used"""
    simple = alphabet()
    chars = simple + [chr(ord(c) + 0xFEE0) for c in simple if "!" <= c <= "~"]        # letters also in their wide form
    names, rf, rg, has = windows_fonts(chars)
    where = {c: i for i, c in enumerate(chars)}
    for path in libraries:
        d = np.load(path)
        a, b, f, g, h = strokes(d["masks"]), places(d["masks"]), np.zeros_like(rf[0]), np.zeros_like(rg[0]), np.zeros(len(chars), bool)
        for i, c in enumerate(d["chars"]):
            j = where.get(plain(str(c)))
            if j is not None and a[i].any():
                f[j], g[j], h[j] = a[i], b[i], True
        names, rf, rg, has = [*names, Path(path).stem], np.concatenate([rf, f[None]]), np.concatenate([rg, g[None]]), np.concatenate([has, h[None]])
    # What differs between fonts for the same character counts little, what differs between characters counts much (linear discriminant)
    common = has[:len(names) - len(libraries)].all(0)
    x = rf[:len(names) - len(libraries), common]
    mean = x.mean(0)
    rest = (x - mean[None]).reshape(-1, x.shape[-1])
    within = rest.T @ rest / len(rest)
    e, u = np.linalg.eigh(within + 0.1 * np.trace(within) / len(within) * np.eye(len(within)))
    white = u / np.sqrt(e)
    z = (mean - mean.mean(0)) @ white
    turn = (white @ np.linalg.eigh(z.T @ z)[1][:, -250:]).astype(np.float32)

    def project(a, middle):
        a = (a - middle) @ turn
        return a / (np.linalg.norm(a, axis=-1, keepdims=True) + 1e-6)
    f, g = strokes(masks), places(masks)
    full = np.flatnonzero(f.any(1))
    if not len(full):
        return [(" ", "blank", 0, 0, [])] * len(masks), []
    q = project(f[full], f[full].mean(0) if len(full) > 200 else mean.mean(0))
    size, scored = np.array(masks[0].shape[::-1] * 2, np.float32), []
    for k, name in enumerate(names):
        s = q @ project(rf[k], mean.mean(0)).T
        s[:, ~has[k]] = -1
        best = s.argmax(1)
        good = np.flatnonzero(s.max(1) > np.quantile(s.max(1), 0.4))
        quality = float(np.sort(s.max(1))[len(full) // 5:].mean())
        if len(good) > 30:                                                    # small or raised kana, dots: where this font puts them, carried over to the game's cells
            penalty = np.zeros_like(s)
            for n in range(4):
                u, v = rg[k][best[good], n], g[full[good], n]
                a, b = 1.0, 0.0
                keep = np.ones(len(u), bool)
                for _ in range(4):                                            # straight line, without the outliers
                    if np.ptp(u[keep]) < 2:
                        break
                    a, b = np.polyfit(u[keep], v[keep], 1)
                    off = np.abs(v - a * u - b)
                    keep = off <= max(0.6, np.median(off) * 3)
                penalty += np.clip(np.abs(g[full][:, n:n + 1] - (a * rg[k][None, :, n] + b)) / size[n] - 0.07, 0, 0.35)
            s = np.where(has[k][None], s - 0.6 * penalty, -1)
        n = len(simple)
        for j in range(n, len(chars)):
            i = where[plain(chars[j])]
            s[:, i] = np.maximum(s[:, i], s[:, j])
        scored.append((name, s[:, :n], quality))
    own = scored[len(names) - len(libraries):]
    scored = sorted(scored[:len(names) - len(libraries)], key=lambda r: -r[2])[:5] + own      # the fonts that resemble this one, and the libraries
    chars, kinds = simple, np.array([kind(c) for c in simple])
    all_s = np.stack([s for _, s, _ in scored])
    total = 0.6 * all_s.max(0) + 0.4 * np.maximum(all_s, 0).sum(0) / np.maximum((all_s > -1).sum(0), 1) + np.array([prior(c) for c in chars], np.float32)
    picks = all_s.argmax(2)
    order = np.argsort(-total, 1)[:, :12]
    group = {}
    for n, t in enumerate(TWINS):
        for c in t:
            group.setdefault(plain(c), set()).add(n)
    choice, row = {i: order[k, 0] for k, i in enumerate(full)}, {i: k for k, i in enumerate(full)}
    for _ in range(3):                                                        # neighbours: a run of kana, letters or kanji
        for i in full:
            near = [kinds[choice[j]] for j in (i - 2, i - 1, i + 1, i + 2) if j in choice]
            before = ord(chars[choice[i - 1]]) if i - 1 in choice else None
            after = ord(chars[choice[i + 1]]) if i + 1 in choice else None
            best, score = None, -9
            for j in order[row[i]]:
                c = ord(chars[j])
                v = total[row[i], j] + 0.02 * near.count(kinds[j])
                steps = [x for x in (0 if before is None else c - before, 0 if after is None else after - c) if x in (1, 2)]
                v += 0.25 if steps == [1, 1] else 0.1 if 1 in steps else 0.05 if steps else 0         # A, B, C or the order of the kana
                if v > score:
                    best, score = j, v
            choice[i] = best
    out = []
    for i in range(len(masks)):
        if i not in choice:
            out.append((" ", "blank", 0, 0, []))
            continue
        k, c = row[i], chars[choice[i]]
        others = [j for j in order[k] if j != choice[i]]
        twin = [j for j in others if group.get(chars[j], set()) & group.get(c, set())]
        s, gap = float(total[k, choice[i]]), float(total[k, choice[i]] - max((total[k, j] for j in others if j not in twin), default=-1))
        agree = int(sum(p[k] == choice[i] or p[k] in twin for p in picks))
        near = [kind(chars[choice[j]]) for j in (i - 1, i + 1) if j in choice]
        clear = not [j for j in twin if total[k, j] > s - 0.1] or bool(near) and all(x == kind(c) for x in near)
        if kind(c) == "s" or kind(c) == "a" and not any(j in choice and ord(chars[choice[j]]) - ord(c) == j - i for j in (i - 1, i + 1)):
            clear = False                                                     # signs, and letters outside a run: always for a person
        need = 0.2 if kind(c) in "hk" else SURE[1]                            # ha, ba and pa differ by a dot
        sure = s >= SURE[0] and gap >= need and agree >= 2 and clear or s > 0.93 and gap > 0.2 and clear
        out.append((c, "sure" if sure else "doubtful", s, gap, [chars[j] for j in others[:4]]))
    return out, [f"{n} {q:.2f}" for n, _, q in scored]


def draw_cells(masks, numbers, found, path, scale=3, across=10):
    """Picture for a person: cell, number, what the machine read and its second choices"""
    h, w = masks[0].shape
    font = ImageFont.truetype(str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msgothic.ttc"), 16)
    bw, bh = w * scale + (74 if scale > 2 else 40), max(h * scale, 40 if scale > 2 else 16) + 6
    im = Image.new("RGB", (across * bw, (len(numbers) + across - 1) // across * bh + 1), (30, 30, 60))
    d = ImageDraw.Draw(im)
    for k, i in enumerate(numbers):
        x, y = k % across * bw, k // across * bh
        im.paste(Image.fromarray(masks[i].astype("u1") * 255).resize((w * scale, h * scale), 0), (x + 1, y + 1))
        d.text((x + w * scale + 4, y), str(i), fill=(255, 220, 0), font=font)
        d.text((x + w * scale + 4, y + 20), found[i][0] + "".join(found[i][4][:3]), fill=(255, 255, 255), font=font)
    im.save(path)


def guess(path, skip=0):
    """[(score, form, how many)]: in a cell of its own the next row lies one cell width further on, in a picture one picture width. The height shows in the rows that
    every character leaves free. The number of bits: all places in a byte must be used about equally, and a letter has few colours."""
    b, out = (path if isinstance(path, bytes) else Path(path).read_bytes())[skip:][:200000], []
    for bits in (1, 2, 4, 8):
        a = unpack(b, bits)
        used = np.bincount(a, minlength=2)
        a = (a != used.argmax()).astype(np.float32)
        places_ = a[:len(a) // 8 * 8].reshape(-1, 8)[:, :max(8 // bits, 1)].mean(0)
        if used[16:].sum() > 0.02 * len(a) or not 0.02 < a.mean() < 0.7 or places_.max() > 6 * places_.min() + 0.01:
            continue
        a = a - a.mean()
        spread, size = float((a * a).mean()), len(a)
        like = lambda lag: float((a[lag:] * a[:-lag]).mean()) / spread  # noqa: E731
        for w in (8, 12, 16, 24, 32):
            rows = a[:size // w * w].reshape(-1, w).mean(1)
            total, part = float(rows.var()), {}
            for h in (8, 10, 11, 12, 13, 14, 15, 16, 18, 20, 24, 32):
                n = len(rows) // h
                if w * bits % 8 == 0 and 0.5 <= h / w <= 2 and n >= 32:
                    part[h] = float(rows[:n * h].reshape(n, h).mean(0).var()) / (total + 1e-9)
            for h, v in part.items():                                         # a multiple of the height fits as well: the smallest good one counts
                if v > 0.05 and v > 0.85 * max(part.values()) and not any(h % k == 0 and part[k] > 0.85 * v for k in part if k < h):
                    out.append((like(w) + v / 2 - w / 400, f"{w}x{h}x{bits}", size // (w * h)))
        for wide in (64, 96, 120, 128, 160, 192, 240, 252, 256, 320, 384, 480, 512, 640, 960, 1024):
            if size // wide >= 16:
                out.append((like(wide), f"picture {wide} wide, {bits} bits: {wide * bits // 8} bytes a row", size // wide))
    return sorted(out, reverse=True)


def main():
    args, libraries = sys.argv[1:], []
    fixes = {}
    if "--fix" in args:
        i = args.index("--fix")
        fixes = {int(a): b for a, b in (x.split(None, 1) for x in Path(args[i + 1]).read_text(encoding="utf-8").splitlines() if x.strip())}
        del args[i:i + 2]
    while "--with" in args:
        i = args.index("--with")
        libraries.append(args[i + 1])
        del args[i:i + 2]
    if len(args) < 2:
        raise SystemExit(__doc__)
    if args[0] == "guess":
        for s, form, n in guess(args[1], int(args[2], 0) if len(args) > 2 else 0)[:8]:
            print(f"{s:.3f}  {form}  ({n} {'rows' if 'wide' in form else 'cells'})")
        return
    if args[0] == "learn":
        masks = cells(args[2])
        chars = table(args[3], len(masks))
        keep = [i for i, c in enumerate(chars) if c not in "□ " and masks[i].any()]
        same = max(np.bincount(np.unique(masks[keep].reshape(len(keep), -1), axis=0, return_inverse=True)[1].reshape(-1)))
        np.savez_compressed(args[1], masks=masks[keep], chars=np.array([chars[i] for i in keep]))
        print(f"{len(keep)} glyphs kept" + (f"; one drawing stands for {same} characters: is that a mark for an empty cell?" if same > 3 else ""))
        return
    masks = cells(args[1])
    if args[0] == "sheet":
        draw_cells(masks, range(len(masks)), [("", "", 0, 0, [])] * len(masks), args[2], 2, 24)
        return
    found, used = recognise(masks, libraries)
    print("references (mean score):", ", ".join(used))
    if args[0] == "test":
        truth, count, wrong = [plain(c) for c in table(args[2], len(masks))], {}, []
        for i, (c, mark, s, gap, more) in enumerate(found):
            if mark == "blank" or truth[i] in "□ ":
                continue
            ok = c == truth[i]
            count[mark, ok] = count.get((mark, ok), 0) + 1
            if not ok:
                wrong.append(f"{i} {truth[i]} read as {c} ({mark}, {s:.2f}, {gap:.2f}; next {''.join(more)})")
        for (mark, ok), n in sorted(count.items()):
            print(f"{mark}, {'right' if ok else 'WRONG'}: {n}")
        print("\n".join(wrong))
        return
    first, same = {}, []                                                      # cells with the same drawing
    for i, m in enumerate(masks):
        same.append(first.setdefault(m.tobytes(), i))
    for i, c in fixes.items():
        for j in [i] if found[i][1] == "blank" else [j for j in range(len(masks)) if same[j] == same[i] and (j == i or j not in fixes)]:
            found[j] = (c.strip()[:1], "sure", 1.0, 1.0, [])
    out = Path(args[2])
    out.mkdir(parents=True)
    text = "".join(c for c, *_ in found)
    (out / "charmap.txt").write_text("\n".join(text[i:i + 32] for i in range(0, len(text), 32)) + "\n", encoding="utf-8")
    (out / "cells.tsv").write_text("cell\tread\tmark\tscore\tdistance\tothers\n" + "".join(
        f"{i}\t{c}\t{m}\t{s:.3f}\t{g:.3f}\t{''.join(o)}\n" for i, (c, m, s, g, o) in enumerate(found)), encoding="utf-8")
    doubt = [i for i, x in enumerate(found) if x[1] == "doubtful" and same[i] == i]
    if doubt:
        draw_cells(masks, doubt, found, out / "doubtful.png")
    print(f"{len(found)} cells: {sum(x[1] == 'sure' for x in found)} sure, {sum(x[1] == 'doubtful' for x in found)} doubtful ({len(doubt)} drawings to look at), {sum(x[1] == 'blank' for x in found)} blank -> {out}")


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    main()
