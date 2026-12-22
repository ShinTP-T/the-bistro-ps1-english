"""List everything on the disc that may hold text or pictures. Output is private (work/survey).

usage: survey.py <out folder>
pieces.tsv    every packed piece: id, kind, unpacked bytes, packed bytes, sha1, picture size and place in video memory
texts.tsv     every text piece: id, sha1, text (line ends as \\n, \\r left out)
programs.tsv  every Japanese string in the programs: id (program@address), bytes available, sha1, text"""
import hashlib
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import disc  # noqa: E402
import game  # noqa: E402
import lz  # noqa: E402
import mips  # noqa: E402

SJIS = re.compile(rb"(?:[\x81-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc]|[\x20-\x7e\r\n])+(?=\0)")


def sha(b):
    return hashlib.sha1(b).hexdigest()[:12]


def tim(d):
    """-> 'WxH bpp vram x,y' of a TIM picture, or None."""
    if d[:4] != b"\x10\0\0\0":
        return None
    flag, = struct.unpack_from("<I", d, 4)
    p = 8 + (struct.unpack_from("<I", d, 8)[0] if flag & 8 else 0)
    _, x, y, w, h = struct.unpack_from("<I4H", d, p)
    mode = flag & 7
    return f"{w * (4, 2, 1, 1)[mode & 3]}x{h} {(4, 8, 16, 24)[mode & 3]}bpp {x},{y}"


def japanese(t):
    return sum(ord(c) > 0x2FFF for c in t)


def kind(d):
    if tim(d):
        return "tim", None
    try:
        t = d.rstrip(b"\0").decode("cp932")
    except UnicodeDecodeError:
        t = None
    if t and all(c >= " " or c in "\r\n\t\x1a" for c in t) and japanese(t):
        return "text", t
    if any(japanese(m.group().decode("cp932", "ignore")) > 1 for m in SJIS.finditer(d + b"\0")):
        return "mixed", None                    # tables that contain strings
    return "data", None


def pieces(d):
    for path in d.files:
        if path.endswith(".BIN") and not d.stream(path):
            b = d.read(path)
            n, = struct.unpack_from("<I", b)
            for i, a in enumerate(struct.unpack_from(f"<{n // 4}I", b)):
                try:
                    data, end = lz.unpack(b, a)
                except (ValueError, IndexError, struct.error):
                    yield f"{path}#{i}", None, 0
                    continue
                yield f"{path}#{i}", data, end - a


def used(b, base):
    """Addresses inside the program that its code loads or its data points to."""
    words = struct.unpack(f"<{len(b) // 4}I", b[:len(b) // 4 * 4])
    gp = next((((w & 0xFFFF) << 16) + mips.lo(words[k + j]) for k, w in enumerate(words) if w >> 16 == 0x3C1C
               for j in range(1, 8) if k + j < len(words) and words[k + j] >> 16 == 0x279C), 0)
    out = {w for w in words if base <= w < base + len(b)}
    return out | {at for at, w in mips.pairs(words, 0, len(words), gp) if base <= at < base + len(b) and w >> 26 in (9, 32, 33, 35, 36, 37)}


def code_area(b):
    """First and last byte of the machine code: from the first stack frame to the last return. Words there are not text."""
    words = struct.unpack(f"<{len(b) // 4}I", b[:len(b) // 4 * 4])
    frames = [k for k, w in enumerate(words) if w >> 16 == 0x27BD and w & 0x8000]
    ends = [k for k, w in enumerate(words) if w == 0x03E00008]
    return (frames[0] * 4, ends[-1] * 4 + 8) if frames and ends else (0, 0)


def strings(b, base, name=""):
    """Japanese strings of a program outside its code -> address, bytes available, text. A string starts at the first address in it that the
    program uses, else after a zero byte. Room: the string with its end; up to the next multiple of 4 if it starts on one (zeros after
    that can be variables). Real fields can be larger. name = program: its tables with fixed fields (game.SLOTS) come first."""
    fields = [at - base for first, last, step in game.SLOTS.get(name, []) for at in range(first, last + 1, step)]
    refs, (lo, hi), seen = sorted(x - base for x in used(b, base)), code_area(b), set()
    for start in fields + [0] + [x for x in refs if not lo <= x < hi] + [m.end() for m in re.finditer(rb"\0+", b)]:
        m = SJIS.match(b, start)
        if not m or lo <= start < hi or m.end() in seen:
            continue
        try:
            t = m.group().decode("cp932")
        except UnicodeDecodeError:
            continue
        if not japanese(t):
            continue
        # an earlier start that ends at the same zero is the whole string: starts come first from the references, in order
        seen.add(m.end())
        size = m.end() - start + 1
        yield base + start, size if start % 4 else (size + 3) // 4 * 4, t


def flat(t):
    return t.replace("\r", "").replace("\t", "\\t").replace("\n", "\\n")


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    d, count = disc.Disc(), {}
    with open(out / "pieces.tsv", "w", encoding="utf-8") as p, open(out / "texts.tsv", "w", encoding="utf-8") as t:
        for name, data, packed in pieces(d):
            k, text = kind(data) if data is not None else ("undecodable", None)
            count[k] = count.get(k, 0) + 1
            print(name, k, len(data or b""), packed, sha(data or b""), data is not None and tim(data) or "", sep="\t", file=p)
            if text is not None:
                print(name, sha(data), flat(text), sep="\t", file=t)
    with open(out / "programs.tsv", "w", encoding="utf-8") as f:
        for path in d.files:
            if path.endswith(".EXE") or path.startswith("SLPS"):
                b = d.read(path)
                base, = struct.unpack_from("<I", b, 24)
                n = 0
                for at, room, text in sorted(strings(b[2048:], base, Path(path).stem)):
                    print(f"{Path(path).stem}@{at:08X}", room, sha(text.encode("cp932")), flat(text), sep="\t", file=f)
                    n += 1
                count[path] = n
    for k, v in count.items():
        print(f"{v:6} {k}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
