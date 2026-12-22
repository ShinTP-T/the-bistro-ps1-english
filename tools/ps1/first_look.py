"""First look at any PlayStation disc: what is on it and how hard a translation would be. General: works before anything of the game is known.

usage: first_look.py <track 1 (.bin) or .cue> <out folder> [.cue or .bin of another version of the game]
report.txt   serial, programs, movies and sound, files by kind, archives with offset tables, packing that a known method can read, plain Japanese
archives     big files without a table of their own: archive.py looks for one in the programs and small files; members are counted by kind, text and overlay address
files.tsv    every file: sector, size, kind, bits of information a byte, Japanese characters, pictures, offset table, packing
pictures.png every plain TIM picture in its first palette, with its name (private; needs Pillow and numpy): look for the font and for lettering
files/       every file except movies and sound (private)
samples.txt  some Japanese lines of every file that has them (private: text of the game)
Packing is tried on the start of each file and on every address of its offset table; a method counts only if the unpacked size equals the size in
front of the data; of two that fit, the one with fewer copies from unwritten memory wins. New methods: packed.FORMS, or a function in METHODS."""
import re
import struct
import sys
import time
from collections import Counter
from math import log2
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive  # noqa: E402
import glyphs  # noqa: E402
import japanese  # noqa: E402
import lzexe  # noqa: E402
import overlays  # noqa: E402
import packed  # noqa: E402
import texttables  # noqa: E402
import tiletext  # noqa: E402
import vrampics  # noqa: E402
from apply import RAW, cue_files, unpack  # noqa: E402

SECONDS = 90                             # for the search for archives; a third of it for each other slow search (Limit)
PICTURE = re.compile(rb"\x10\0\0\0[\0-\x03\x08-\x0b]\0\0\0")


class Limit:
    """One of the slow searches on a large disc: after so many seconds in all it is left out for the remaining files, and the report says so"""

    def __init__(self, seconds):
        self.seconds, self.spent, self.left = seconds, 0.0, 0

    def __call__(self, search, *args):
        if self.spent > self.seconds:
            self.left += 1
            return []
        began = time.monotonic()
        try:
            return search(*args)
        finally:
            self.spent += time.monotonic() - began


LIMIT = {k: Limit(SECONDS / 3) for k in ("lists of texts", "fonts without a header", "hidden text")}


def pictures_in(b):
    """Places of TIM pictures; the head must state sizes that fit, or every big file would have hundreds by chance"""
    out = []
    for m in PICTURE.finditer(b):
        p, at = m.start(), m.start() + 8
        try:
            if b[p + 4] & 8:
                size, w, h = struct.unpack_from("<I4xHH", b, at)
                if size != 12 + w * h * 2 or not w * h:
                    continue
                at += size
            size, w, h = struct.unpack_from("<I4xHH", b, at)
        except struct.error:
            continue
        if size - 12 in (w * h * 2, w * h * 2 + 2) and 0 < w <= 1024 and 0 < h <= 512 and at + size <= len(b) + 2:
            out.append(p)
    return out


def lzss(form):
    """One of the forms of packed.py; chance data also 'unpacks', but it copies from memory that nothing was written to, and grows"""
    def run(b, p):
        if not packed.quick(b, p, form, least=-1):
            raise ValueError
        out, end, copies, blind = packed.unpack(b, p, form)
        if not 16 <= len(out) <= 1 << 22 or copies < 4 or blind > 3 + copies * 0.15 or len(out) < (end - p - 4) * 1.02 or len(set(out[:4096])) < 4:
            raise ValueError
        return out, end, blind
    return run


def bistro(b, p):
    n, = struct.unpack_from("<I", b, p)
    if not 16 <= n <= 1 << 21:
        raise ValueError
    out, end = unpack(b, p)
    if len(out) != n:
        raise ValueError
    return out, end, 0


METHODS = {"size + runs and 2-byte copies (The Bistro)": bistro} | {name: lzss(name) for name in packed.FORMS}


class Image:
    """A file system in MODE2/2352 or MODE1/2352 sectors, or in plain sectors of 2048 bytes"""
    def __init__(self, path):
        self.b, self.files = path.read_bytes(), {}
        raw = self.b[:12] == b"\0" + b"\xff" * 10 + b"\0"
        self.raw, self.head = (RAW, 24 if self.b[15] == 2 else 16) if raw else (2048, 0)
        start = self.data(16, 2048)
        if start[1:6] != b"CD001":
            raise SystemExit("No file system found: not track 1 of a disc, or an unknown form of image.")
        self.name = start[40:72].decode("ascii", "replace").strip()
        self.walk(*struct.unpack_from("<I4xI", start, 158), "")

    def data(self, lba, size):
        return b"".join(self.b[(lba + i) * self.raw + self.head:(lba + i) * self.raw + self.head + 2048] for i in range((size + 2047) // 2048))[:size]

    def walk(self, lba, size, prefix):
        d, i = self.data(lba, size), 0
        while i < size:
            if not d[i]:
                i = (i // 2048 + 1) * 2048
                continue
            name = d[i + 33:i + 33 + d[i + 32]]
            if name not in (b"\0", b"\1"):
                at, length = struct.unpack_from("<I4xI", d, i + 2)
                path = prefix + name.decode("ascii", "replace").split(";")[0]
                if d[i + 25] & 2:
                    self.walk(at, length, path + "/")
                else:
                    self.files[path] = at, length
            i += d[i]

    def stream(self, lba, size):
        """'movie', 'sound' or '' from the sector heads"""
        if self.head != 24:
            return ""
        marks = [self.b[(lba + i) * RAW + 18] for i in range(min((size + 2047) // 2048, 64)) if (lba + i + 1) * RAW <= len(self.b)]
        if not marks:
            return "outside track 1 (CD music?)"
        movie = self.data(lba, 4)[:2] == b"\x60\x01"
        return "movie" if movie else "sound (XA)" if sum(m & 4 > 0 for m in marks) > len(marks) // 3 else ""


def table(b):
    """Addresses of an offset table at the start of a file, or []"""
    if len(b) < 16:
        return []
    for skip in (4, 0):                                  # a count in front of the table, or the table alone (a count of 164 also looks like a table of 41)
        n = struct.unpack_from("<I", b, skip)[0]
        count = (n - skip) // 4 if not skip else struct.unpack_from("<I", b)[0]
        if n % 4 or not 1 < count <= 65536 or skip + count * 4 > min(len(b), n):
            continue
        v = struct.unpack_from(f"<{count}I", b, skip)
        if all(x <= y for x, y in zip(v, v[1:])) and v[-1] <= len(b) and len(set(v)) > 1:
            return sorted(set(x for x in v if x < len(b)))
    return []


def directory(b, lba, reach=1024):
    """Pairs (sector on the disc, size in bytes) near the start of a big file, as in Final Fantasy II and VIII
    -> (address, pairs, how many of them end where another begins) or None"""
    last, best = lba + len(b) // 2048, None
    for start in range(0, min(reach, len(b) - 8), 4):
        pairs = []
        for at in range(start, len(b) - 7, 8):
            sector, size = struct.unpack_from("<II", b, at)
            if not (lba < sector <= last and 0 < size <= (last - sector + 1) * 2048):
                break
            pairs.append((sector, size))
        firsts = {x for x, _ in pairs}
        fits = sum(x + (n + 2047) // 2048 in firsts for x, n in pairs)
        if len(pairs) > 7 and fits * 2 > len(pairs) and (best is None or len(pairs) > len(best[1])):
            best = start, pairs, fits
    return best


def packing(b, places):
    """-> method, pieces read, unpacked contents"""
    best, least = ("", 0, []), 0
    tried = places[:400]
    for name, method in METHODS.items():
        good, plain, blinds = 0, [], 0
        for k, p in enumerate(tried):
            if k == 24 and good < 3:
                break
            try:
                out, end, blind = method(b, p)
            except (ValueError, IndexError, struct.error):
                continue
            after = places[k + 1] if k + 1 < len(places) else len(b)
            if end <= after and after - end < 2048:      # the piece fills its place
                good += 1
                blinds += blind
                plain.append(out)
        if (good, -blinds) > (best[1], -least) and good * 3 >= len(tried):
            best, least = (name, good, plain), blinds
    return best


def filler(b):
    """'' or what a file without content is made of: one repeated sector, or the numbers of a C library's rand() (it looks packed, and by chance it holds
    thousands of "Japanese characters")"""
    if len(b) < 4096:
        return ""
    if b[:2048] * 8 == b[:2048 * 8] and all(b[p:p + 2048] == b[:2048] for p in range(0, len(b) - 2047, max(2048, len(b) // 2048 // 512 * 2048))):
        return "filler: one sector repeated"
    w = struct.unpack("<1024H", b[:2048])
    if max(w) > 0x7FFF or len(set(w)) < 900:
        return ""
    for factor, more in ((214013, 2531011), (1103515245, 12345), (69069, 1)):
        for high in (0, 1):
            for low in range(1 << 16):
                x = high << 31 | w[0] << 16 | low
                for k in range(1, 6):
                    x = x * factor + more & 0xFFFFFFFF
                    if x >> 16 & 0x7FFF != w[k]:
                        break
                else:
                    return "filler: random numbers"
    return "filler?: only 15 of 16 bits used"


def lzexe_pieces(b, most=1 << 18):
    """Pieces in LZEXE's packing need no table and no size: they are found by their own end codes. -> (number, share of the bytes read, contents)"""
    b = b[:most]
    got = lzexe.find(b)
    return len(got), sum(e - p for p, e, _ in got) / max(1, len(b)), [lzexe.unpack(b, p)[0] for p, _, _ in got]


def letters(b):
    """Runs of real Japanese (japanese.py weighs them, or picture and sound data would count as text)"""
    return [r for _, r in japanese.runs(b)]


def deeper(d, data, main_=()):
    """Big files without a table of their own: is it in a program or a small file? And text in unknown 16-bit codes. -> lines for the report.
    Stops after SECONDS (a third of them at most for one archive) and says what was left out."""
    end = time.monotonic() + SECONDS
    small = {n: b for n, b in data.items() if len(b) <= 1 << 21}
    programs = [n for n, b in data.items() if b[:8] == b"PS-X EXE"]
    lines, codes = ["", "archives whose table lies elsewhere (archive.py list / unpack / check with this line; it goes into game.TABLES)"], []
    late = Counter()

    def text(name, b):
        r = LIMIT["hidden text"](tiletext.hidden, b)
        if r:
            codes.append((r[2], f"  {r[2]:6} codes, {r[1]:4} strings, end {r[0]:04X}  {name}"))

    for name, b in data.items():
        if name.upper().endswith((".STR", ".XA", ".DA", ".VB", ".VAB")) or len(b) < 1 << 18 or b[:8] == b"PS-X EXE" or PICTURE.match(b) or len(table(b)) > len(b) >> 18 or not any(b):
            continue
        # tables of the program, of files in the same folder or above it, of the same name; every file of a large disc would give finds by chance
        near = {n: t for n, t in small.items() if n in programs or len(t) <= 1 << 16 and name.startswith(n.rpartition("/")[0]) or Path(n).stem == Path(name).stem}
        if time.monotonic() > end:
            late["archives"] += 1
            continue
        said = []
        found = archive.report(name, b, near, d.files[name][0], said.append, min(SECONDS / 3, end - time.monotonic()))
        lines += [f"  {name}: {x.strip()}" for x in said if "time limit" in x]
        if not found:
            lines.append(f"  {name}: no table found")
            continue
        q = found[0][2]
        t = data[q.file] if q.file else b
        have = q.members(len(b), t)
        names = q.titles(lambda n: data[n])
        lines += [f"  {name}: {len(have)} members. {found[0][1]}", f"    {q}"]
        kinds, loads = Counter(), Counter()
        for k, (a, n) in enumerate(have):
            m = b[a:a + n]
            what = archive.kind(m)
            kinds[what.split(" (")[0] or "data"] += 1
            if what.startswith("code"):
                got = overlays.address(m, main_)
                if got and got[1] >= 5 and got[1] > 2 * got[3]:
                    loads[got[0]] += 1
            text(f"{name}#{k} {names[k] if k < len(names) else ''}", m)
        lines.append("    kinds: " + ", ".join(f"{v} {k}" for k, v in kinds.most_common()))
        lines += [f"    programs without a head run at {a:08X} ({v} agree)" for a, v in loads.most_common(3) if v]
    for name, b in small.items():
        text(name, b)
    lines += [f"  time limit of {SECONDS} seconds: {n} {k} not looked at" for k, n in late.items()]
    codes.sort(reverse=True)
    return lines + ["", "text in 16-bit codes of the game, found by its look (tiletext.hidden; read some before believing it; glyphs.py makes the charmap)"] + [x for _, x in codes[:40]]


def picture_sheet(pictures, out):
    """All plain pictures on one sheet"""
    try:
        from PIL import Image as Pic, ImageDraw
        sheet = Pic.new("RGB", (6 * 264, (len(pictures) + 5) // 6 * 276), (60, 60, 90))
        for i, (name, b) in enumerate(pictures):
            try:
                im = Pic.fromarray(tiletext.tim(b))
            except (ValueError, IndexError, struct.error):
                continue
            at = i % 6 * 264, i // 6 * 276
            ImageDraw.Draw(sheet).text(at, f"{name} {im.width}x{im.height}", fill=(255, 255, 0))
            im.thumbnail((256, 256))
            sheet.paste(im, (at[0], at[1] + 14))
        sheet.save(out)
    except ImportError:
        print("pictures.png needs Pillow and numpy")


def open_image(path):
    path = Path(path)
    return Image(path.parent / cue_files(path)[0] if path.suffix.lower() == ".cue" else path)


def compare(a, b):
    """Which files another version of the game shares"""
    x, y = ({n: d.data(*at) for n, at in d.files.items() if not d.stream(*at)} for d in (a, b))
    changed = sorted(n for n in x if n in y and x[n] != y[n])
    return [f"same files: {sum(x[n] == y.get(n) for n in x)}", "changed: " + (", ".join(changed) or "none"),
            "only here: " + (", ".join(sorted(set(a.files) - set(b.files))) or "none"), "only there: " + (", ".join(sorted(set(b.files) - set(a.files))) or "none")]


def main():
    out = Path(sys.argv[2])
    d = open_image(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    cnf = d.data(*d.files["SYSTEM.CNF"]).decode("ascii", "replace") if "SYSTEM.CNF" in d.files else ""
    boot = re.search(r"([A-Z]{4})[_-](\d{3})\.?(\d{2})", cnf)
    lines = [f"disc name {d.name}; serial {boot[1] + '-' + boot[2] + boot[3] if boot else 'not found'}; {len(d.files)} files, {len(d.b) // d.raw} sectors"]
    kinds, sizes, total, text_in, packed_in, programs, samples = Counter(), Counter(), Counter(), [], Counter(), [], []
    codes, sheet, code_of, folders = [], [], {}, []
    pieces_, listed, blocks_, main_ = [], [], Counter(), (0, 0)
    first = next((d.data(*v) for k, v in d.files.items() if boot and boot[1] in k and d.data(v[0], 8) == b"PS-X EXE"), b"")
    if first:
        at, n = struct.unpack_from("<II", first, 24)
        main_ = at, at + n
    with open(out / "files.tsv", "w", encoding="utf-8", newline="\n") as f:
        print("file", "sector", "size", "kind", "bits", "japanese", "pictures", "table", "packing", sep="\t", file=f)
        for name, (lba, size) in sorted(d.files.items(), key=lambda x: x[1]):
            kind, b, bits, places, method, plain = d.stream(lba, size), b"", 0, [], ("", 0, []), []
            if not kind and size:
                b = d.data(lba, size)
                count = Counter(b[:1 << 20])
                n = sum(count.values())
                bits = -sum(c / n * log2(c / n) for c in count.values())
                kind = "program" if b[:8] == b"PS-X EXE" else "picture" if PICTURE.match(b) else "sound bank" if b[:4] in (b"pBAV", b"VABp") else "data"
                if kind == "data":
                    if size > 1 << 20 and (found := directory(b, lba)):
                        folders.append(f"  {name}: at {found[0]:X} {len(found[1])} pairs (sector on the disc, size), {found[2]} end where another begins")
                    places = table(b)
                    empty = filler(b)
                    if empty:
                        kind, b = empty, b""                             # nothing to read there; the room is free for files that grow
                    method = packing(b, places or [0]) if b else ("", 0, [])
                    if b and bits > 6 and method[1] < len(places or [0]) * 0.6:      # nothing found, or a weak find that may be chance
                        n, share, inside = lzexe_pieces(b)
                        if n > 2 and share > 0.3:
                            method = "LZEXE (pieces found by their end codes, first 256 KB)", n, inside
                    plain = method[2]
                    own = tiletext.end_code(b, places) if places and not method[1] else None
                    if own:
                        code_of[name] = own[0]
                        codes.append(f"  {name}: {len(places)} pieces, end code {own[0]:04X}, other high codes " + " ".join(f"{x:04X}" for x in own[2]))
                if kind == "picture":
                    sheet.append((name, b))
                if kind == "data" and sum(x == 0x03E00008 for x in overlays.words(b)) > 5:
                    got = overlays.address(b, main_)
                    if got and got[1] > max(2, got[3] * 1.5):
                        kind = "overlay"
                        pieces_.append((got[0], len(b), name, got[1], got[2]))
                if kind in ("data", "program", "overlay") and size < 3_000_000:
                    head = 2048 if kind == "program" else 0
                    for end in (0xFFFF, *sorted(set(code_of.values()))):
                        listed += [f"  {name}: {n} texts, table at {at + head:05X} ({how}), end code {end:04X}" for at, how, base, n in LIMIT["lists of texts"](texttables.tables, b[head:], end, 12)
                                   if how != "address" or not b[:8] == b"PS-X EXE" or -base & 0xFFFFFFFF == struct.unpack_from("<I", b, 24)[0]]
                if kind == "data":
                    n = sum(b[max(0, k.at - 8):k.at - 4] != b"\x10\0\0\0" and not (palette and b[max(0, palette.at - 8):palette.at - 4] == b"\x10\0\0\0") for k, _, palette in vrampics.pictures(b))
                    if n:
                        blocks_["files"] += 1
                        blocks_["pictures"] += n
                if set(b) - {0}:
                    (out / "files" / name).parent.mkdir(parents=True, exist_ok=True)
                    (out / "files" / name).write_bytes(b)
            runs = letters(b) if not plain else [r for x in plain for r in letters(x)]
            chars = sum(len(r) // 2 for r in runs)
            pictures = sum(len(pictures_in(x)) for x in (plain or [b]))
            print(name, lba, size, kind, f"{bits:.1f}", chars, pictures, len(places), f"{method[0]} x{method[1]}" if method[1] else "", sep="\t", file=f)
            kinds[kind] += 1
            sizes[kind] += size
            total["japanese"] += chars
            total["pictures"] += pictures
            total["tables"] += bool(places)
            if kind == "data" and bits > 7.2 and not method[1]:
                total["dense"] += 1
            if method[1]:
                packed_in[method[0]] += 1
            if chars:
                text_in.append((chars, name))
                samples.append(f"== {name}\n" + "\n".join(r.decode("cp932", "replace") for r in runs[:8]))
            if kind == "program":
                version = re.search(rb"Library Programs \(c\) [\d-]+ Sony|Ps?-X Libraries[^\0]{0,40}", b)
                programs.append(f"  {name}: loaded at {struct.unpack_from('<I', b, 24)[0]:08X}, {size:,} bytes, {chars} Japanese characters" + (f", {version[0].decode('ascii', 'replace')}" if version else ""))
    lines += ["", "kind of file: number, bytes"] + [f"  {k}: {n}, {sizes[k]:,}" for k, n in kinds.most_common()]
    lines += ["", "programs"] + programs
    if pieces_:
        lines += ["", "programs in pieces (overlays: loaded behind the main program one after the other; overlays.py makes one image for the other tools)"]
        for at in sorted({x[0] for x in pieces_}):
            names = [x for x in sorted(pieces_) if x[0] == at]
            lines.append(f"  at {at:08X}, up to {at + max(x[1] for x in names):08X}: " + ", ".join(x[2] for x in names[:40]))
    if listed:
        lines += ["", "lists that look like texts in 16-bit codes (texttables.py; with known Japanese of another version textmemory.py coding finds the characters)"] + listed[:40]
    lines += ["", f"files with an offset table: {total['tables']}", f"pictures (TIM, with sizes that fit): {total['pictures']}"]
    if blocks_:
        lines.append(f"pictures in other containers (blocks for the picture memory, vrampics.py): {blocks_['pictures']} in {blocks_['files']} files")
    lines += ["big files with a directory of their own"] * bool(folders) + folders
    lines += [f"packing read: {k}: {n} files" for k, n in packed_in.items()] or ["packing: no known method fits (or nothing is packed)"]
    lines += [f"dense files that no method reads: {total['dense']} (packed in another way, or sound)"]
    lines += ["", f"Japanese characters in standard codes (Shift JIS), as far as readable: {total['japanese']:,}"]
    lines += [f"  {n:7,}  {name}" for n, name in sorted(text_in, reverse=True)[:25]]
    if codes:
        lines += ["", "text in the game's own 16-bit codes (a code is probably a cell of a font picture; continue with tiletext.py)"] + codes
        for name in (n for n in d.files if d.data(d.files[n][0], 8) == b"PS-X EXE"):
            b = d.data(*d.files[name])
            for code in sorted(set(code_of.values())):
                lines.append(f"  {name}: about {sum(1 for _ in tiletext.strings(b[2048:], code, 0x800))} strings with the end code {code:04X}")
    unusual, fonts = [], []
    for name, (_, size, *_) in d.files.items():
        if d.stream(*d.files[name][:2]) or not 2000 < size < 2_000_000 or name.upper().endswith((".VB", ".VAB")):
            continue
        b = d.data(*d.files[name][:2])
        if b[:4] == b"\x10\0\0\0":
            continue
        head, base = (2048, struct.unpack_from("<I", b, 24)[0]) if b[:8] == b"PS-X EXE" else (0, 0)
        unusual += [f"  {name}  {base + a:08X}-{base + z:08X}  high bytes {high}; end code perhaps {', '.join(ends)}" for a, z, high, ends in tiletext.regions(b[head:])]
        best = LIMIT["fonts without a header"](glyphs.guess, b)[:1] if not head else []
        if best and "wide" not in best[0][1] and best[0][0] > 0.45 and best[0][2] >= 90:
            fonts.append(f"  {name}: {best[0][2]} cells {best[0][1]}")
    if unusual:
        lines += ["", "places that look like text in 16-bit codes of any kind (tiletext.py find, text)"] + unusual
    if fonts:
        lines += ["", "files without a header that look like a font: cells stored one after the other (glyphs.py sheet and read)"] + fonts
    if total["japanese"] < 2000 and not codes and not unusual:
        lines += ["  Little or nothing: the text is packed in an unknown way, uses the game's own codes (look for a font picture), or is drawn in pictures."]
    if total["japanese"] < 2000:
        lines += ["  Next: kanatable.py <disc> finds texts in 8-bit and 16-bit codes, plain or packed inside big files, and proposes the kana table."]
    lines += deeper(d, {n: d.data(*at) for n, at in d.files.items() if at[1] and at[1] < 1 << 26 and not d.stream(*at)}, main_)
    if len(sys.argv) > 3:
        lines += ["", f"compared with {Path(sys.argv[3]).name}"] + ["  " + x for x in compare(d, open_image(sys.argv[3]))]
    lines += [""] * any(x.left for x in LIMIT.values()) + [f"time limit of {x.seconds:.0f} seconds: the search for {k} left out {x.left} files (SECONDS in first_look.py)" for k, x in LIMIT.items() if x.left]
    if sheet:
        picture_sheet(sheet, out / "pictures.png")
    (out / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (out / "samples.txt").write_text("\n".join(samples) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit(__doc__)
    main()
