"""First look at any PlayStation disc: what is on it and how hard a translation would be. General: works before anything of the game is known.

usage: first_look.py <track 1 (.bin) or .cue> <out folder>
report.txt   serial, programs, movies and sound, files by kind, archives with offset tables, packing that a known method can read, plain Japanese
files.tsv    every file: sector, size, kind, bits of information a byte, Japanese characters, pictures, offset table, packing
samples.txt  some Japanese lines of every file that has them (private: text of the game)
Packing is tried on the start of each file and on every address of its offset table; a method counts only if the unpacked size equals the size in
front of the data; of two that fit, the one with fewer copies from unwritten memory wins. New methods: add a function to METHODS."""
import re
import struct
import sys
from collections import Counter
from math import log2
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply import RAW, cue_files, unpack  # noqa: E402

JAPANESE = re.compile(rb"(?:\x82[\x9f-\xf1]|\x83[\x40-\x96]|\x81[\x41\x42\x45\x5b\x75\x76]|[\x88-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc]){4,}")
KANA = re.compile(rb"\x82[\x9f-\xf1]|\x83[\x40-\x96]")
PICTURE = re.compile(rb"\x10\0\0\0[\0-\x03\x08-\x0b]\0\0\0")


def okumura(first, low_first):
    """LZSS with 4096 bytes of memory: flag bits (lowest first), 1 = byte, 0 = 12-bit place and 4-bit length"""
    def run(b, p):
        n, = struct.unpack_from("<I", b, p)
        if not 16 <= n <= 1 << 21:
            raise ValueError
        ring, at, out, p, blind = bytearray(4096), first, bytearray(), p + 4, 0
        while len(out) < n:
            flags = b[p]
            p += 1
            for k in range(8):
                if len(out) >= n:
                    break
                if flags >> k & 1:
                    out.append(b[p])
                    ring[at] = b[p]
                    p, at = p + 1, at + 1 & 4095
                else:
                    x, y = b[p], b[p + 1]
                    p += 2
                    src, size = (x | (y & 0xF0) << 4, (y & 15) + 3) if low_first else ((x & 15) << 8 | y, (x >> 4) + 3)
                    blind += (src - first & 4095) >= len(out) and len(out) < 4096        # from memory that nothing was written to
                    for i in range(size):
                        c = ring[src + i & 4095]
                        out.append(c)
                        ring[at] = c
                        at = at + 1 & 4095
        if len(out) != n:
            raise ValueError
        return bytes(out), p, blind
    return run


def bistro(b, p):
    n, = struct.unpack_from("<I", b, p)
    if not 16 <= n <= 1 << 21:
        raise ValueError
    out, end = unpack(b, p)
    if len(out) != n:
        raise ValueError
    return out, end, 0


METHODS = {"size + runs and 2-byte copies (The Bistro)": bistro, "size + LZSS 4096, start FEE": okumura(0xFEE, True),
           "size + LZSS 4096, start 0": okumura(0, True), "size + LZSS 4096, length first": okumura(0, False)}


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
    for skip in (0, 4):                                  # table alone, or a count in front of it
        n = struct.unpack_from("<I", b, skip)[0]
        count = (n - skip) // 4 if not skip else struct.unpack_from("<I", b)[0]
        if n % 4 or not 1 < count <= 65536 or skip + count * 4 > min(len(b), n):
            continue
        v = struct.unpack_from(f"<{count}I", b, skip)
        if all(x <= y for x, y in zip(v, v[1:])) and v[-1] <= len(b) and len(set(v)) > 1:
            return sorted(set(x for x in v if x < len(b)))
    return []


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


def letters(b):
    """Runs of Japanese; at least a quarter must be kana, or picture data would count as text"""
    runs = [m.group() for m in JAPANESE.finditer(b)]
    return [r for r in runs if len(KANA.findall(r)) * 8 >= len(r)]


def main():
    path, out = Path(sys.argv[1]), Path(sys.argv[2])
    if path.suffix.lower() == ".cue":
        path = path.parent / cue_files(path)[0]
    d = Image(path)
    out.mkdir(parents=True, exist_ok=True)
    cnf = d.data(*d.files["SYSTEM.CNF"]).decode("ascii", "replace") if "SYSTEM.CNF" in d.files else ""
    boot = re.search(r"([A-Z]{4})[_-](\d{3})\.?(\d{2})", cnf)
    lines = [f"disc name {d.name}; serial {boot[1] + '-' + boot[2] + boot[3] if boot else 'not found'}; {len(d.files)} files, {len(d.b) // d.raw} sectors"]
    kinds, sizes, total, text_in, packed_in, programs, samples = Counter(), Counter(), Counter(), [], Counter(), [], []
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
                    places = table(b)
                    method = packing(b, places or [0])
                    plain = method[2]
            runs = letters(b) if not plain else [r for x in plain for r in letters(x)]
            chars = sum(len(r) // 2 for r in runs)
            pictures = sum(len(PICTURE.findall(x)) for x in (plain or [b]))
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
    lines += ["", f"files with an offset table: {total['tables']}", f"pictures (TIM): {total['pictures']}"]
    lines += [f"packing read: {k}: {n} files" for k, n in packed_in.items()] or ["packing: no known method fits (or nothing is packed)"]
    lines += [f"dense files that no method reads: {total['dense']} (packed in another way, or sound)"]
    lines += ["", f"Japanese characters in standard codes (Shift JIS), as far as readable: {total['japanese']:,}"]
    lines += [f"  {n:7,}  {name}" for n, name in sorted(text_in, reverse=True)[:25]]
    if total["japanese"] < 2000:
        lines += ["  Little or nothing: the text is packed in an unknown way, uses the game's own codes (look for a font picture), or is drawn in pictures."]
    (out / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (out / "samples.txt").write_text("\n".join(samples) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
