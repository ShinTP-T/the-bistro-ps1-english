"""Apply an English patch to a player's own copy of the disc. One file, Python 3.8 or later, nothing else needed.

usage: python apply.py <patch file> <copy of the game: .cue, .bin or .img> <new folder>
The copy is only read. The new folder receives the English disc image (BIN and CUE).

The patch holds no data of the game: it lists what to copy from the player's disc and where, and the new bytes of this project.
Layout (made by patch.py): "PS1PATCH1\\n", one line of JSON, then raw-deflated parts, each with a u32 length in front:
  numbers    variable-length integers, see run()
  letters    all new bytes one after the other
  frames     control bytes of packed pieces: the packing without its content
"""
import hashlib
import json
import re
import shutil
import struct
import sys
import zlib
from pathlib import Path

RAW = 2352
MAGIC = b"PS1PATCH1\n"

# ---- sectors: every changed one gets correct checksums, as real consoles need them
EDC = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = (_c >> 1) ^ (0xD8018001 if _c & 1 else 0)
    EDC.append(_c)
FWD = [(i << 1) ^ (0x11D if i & 0x80 else 0) for i in range(256)]
BACK = [0] * 256
for _i in range(256):
    BACK[_i ^ FWD[_i]] = _i


def edc(b):
    c = 0
    for x in b:
        c = (c >> 8) ^ EDC[(c ^ x) & 255]
    return struct.pack("<I", c)


def ecc(s, major, minor, mul, inc):
    size, out = major * minor, bytearray(major * 2)
    for m in range(major):
        k, a, b = (m >> 1) * mul + (m & 1), 0, 0
        for _ in range(minor):
            t = s[k]
            k += inc
            if k >= size:
                k -= size
            a = FWD[a ^ t]
            b ^= t
        a = BACK[FWD[a] ^ b]
        out[m], out[m + major] = a, a ^ b
    return out


def seal(sector):
    """Rebuild EDC/ECC of one raw MODE2 sector (form 1 and form 2)."""
    s = bytearray(sector)
    if s[18] & 0x20:
        s[2348:2352] = edc(s[16:2348])
        return bytes(s)
    s[2072:2076] = edc(s[16:2072])
    head = s[12:16]
    s[12:16] = bytes(4)
    s[2076:2248] = ecc(s[12:], 86, 24, 2, 86)
    s[2248:2352] = ecc(s[12:], 52, 43, 86, 88)
    s[12:16] = head
    return bytes(s)


# ---- the game's packing: u32 size, then control bytes c < 0x80: c + 1 plain bytes follow; otherwise a big-endian word: distance, length
def unpack(b, p=0):
    """-> (data, position after the packed piece)"""
    n, = struct.unpack_from("<I", b, p)
    q, o = p + 4, bytearray()
    while len(o) < n:
        c = b[q]
        if c < 0x80:
            o += b[q + 1:q + 2 + c]
            q += c + 2
        else:
            w = c << 8 | b[q + 1]
            q += 2
            d = (w >> 4) & 0x7FF
            if d == 0 or d > len(o):
                raise ValueError("bad distance")
            for _ in range((w & 15) + 3):
                o.append(o[-d])
    if len(o) != n:
        raise ValueError(f"length {len(o)}, expected {n}")
    return bytes(o), q


def fill(frame, p, data):
    """Control bytes from frame[p:] and the plain content -> packed piece, position in the frame"""
    out, i = bytearray(struct.pack("<I", len(data))), 0
    while i < len(data):
        c = frame[p]
        if c < 0x80:
            out.append(c)
            out += data[i:i + c + 1]
            p, i = p + 1, i + c + 1
        else:
            out += frame[p:p + 2]
            p, i = p + 2, i + (frame[p + 1] & 15) + 3
    return out, p


class Numbers:
    def __init__(self, b):
        self.b, self.p = b, 0

    def next(self):
        v = s = 0
        while True:
            x = self.b[self.p]
            self.p += 1
            v |= (x & 127) << s
            s += 7
            if x < 128:
                return v


def run(b, numbers, letters, frames, step=lambda done: None):
    """Change the track b (bytearray). numbers:
      count of pieces; each: address of the original packed piece + 1 (0 = none), copies
      count of writes; each: first sector, sectors, copies
      count of marks; each: sector, value (kind of sector: end of file or not)
    copies: count; each: new bytes, bytes to copy, jump of the source (zigzag)
    Addresses count only user data: sector * 2048 + position. New packed pieces lie behind the disc, one after the other."""
    n, at, frame = Numbers(numbers), 0, 0
    sectors = len(b) // RAW
    user = memoryview(b"".join(bytes(b[i * RAW + 24:i * RAW + 2072]) for i in range(sectors)))
    made = bytearray()

    def copies(source, more):
        nonlocal at
        out, src = bytearray(), 0
        for _ in range(n.next()):
            new, size, jump = n.next(), n.next(), n.next()
            out += letters[at:at + new]
            at += new
            src += (jump >> 1) ^ -(jump & 1)
            if src >= len(source):
                out += more[src - len(source):src - len(source) + size]
            else:
                out += source[src:src + size]
            src += size
        return out
    for _ in range(n.next()):
        a = n.next()
        old = unpack(user, a - 1)[0] if a else b""
        piece, frame = fill(frames, frame, copies(old, b""))
        made += piece
    count, changed = n.next(), {}
    for _ in range(count):
        first, size = n.next(), n.next()
        data = copies(user, made)
        if len(data) != size * 2048:
            raise ValueError("damaged patch")
        for i in range(size):
            changed[first + i] = data[i * 2048:i * 2048 + 2048]
    for _ in range(n.next()):
        s, v = n.next(), n.next()
        b[s * RAW + 18] = b[s * RAW + 22] = v
        changed.setdefault(s, None)
    for k, (s, data) in enumerate(sorted(changed.items())):
        p = s * RAW
        if data is not None:
            b[p + 24:p + 2072] = data
        b[p:p + RAW] = seal(b[p:p + RAW])
        if k % 200 == 0:
            step(k / len(changed))


def load(path):
    """-> facts, numbers, letters, frames"""
    b = Path(path).read_bytes()
    if not b.startswith(MAGIC):
        raise SystemExit("This is not a patch file.")
    end = b.index(b"\n", len(MAGIC))
    facts, p, parts = json.loads(b[len(MAGIC):end]), end + 1, []
    for _ in range(3):
        n, = struct.unpack_from("<I", b, p)
        parts.append(zlib.decompress(b[p + 4:p + 4 + n], -15))
        p += 4 + n
    return (facts, *parts)


def cue_files(cue):
    """The files that a CUE file names, looked for beside it (CUE files from other computers may hold whole paths)"""
    b = cue.read_bytes()
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        texts = [b.decode("utf-16", "replace")]
    else:
        texts = [b.decode(c, "replace") for c in ("utf-8-sig", "cp932", "latin-1")]
    names = []
    for text in texts:                                              # the reading whose files exist
        names = [(m[1] or m[2]).replace("\\", "/").split("/")[-1].strip()
                 for m in re.finditer(r'^\s*FILE\s+(?:"([^"]+)"|(.+?))\s+\w+\s*$', text, re.M | re.I)]
        if names and all((cue.parent / x).is_file() for x in names):
            break
    return names


def source(path, facts):
    """The player's copy -> all tracks as one row of bytes"""
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"The file does not exist: {path}")
    files = [path]
    if path.suffix.lower() != ".cue":
        for cue in path.parent.glob("*.cue"):
            names = cue_files(cue)
            if names and names[0].lower() == path.name.lower():
                path = cue
                break
    if path.suffix.lower() == ".cue":
        files = [path.parent / x for x in cue_files(path)]
        if not files:
            raise SystemExit("No tracks were found in this CUE file.")
    for f in files:
        if not f.is_file():
            raise SystemExit(f"{f.name}, named in the CUE file, is missing.")
    want = sum(t["size"] for t in facts["tracks"])
    if sum(f.stat().st_size for f in files) != want:
        raise SystemExit(f"This copy cannot be used. All tracks together must have {want:,} bytes. Select the CUE file of a complete copy of the disc.")
    return bytearray(b"".join(f.read_bytes() for f in files))


def write(out, files):
    """Write all files or none"""
    new, done = not out.exists(), []
    try:
        out.mkdir(parents=True, exist_ok=True)
        for name, b in files:
            done.append(out / (name + ".part"))
            done[-1].write_bytes(b)
        for f in done:
            f.rename(f.with_name(f.name[:-5]))
    except BaseException:
        for f in done:                                              # only files of this run
            for x in (f, f.with_name(f.name[:-5])):
                if x.exists():
                    x.unlink()
        if new and out.is_dir() and not any(out.iterdir()):
            out.rmdir()
        raise


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    facts, *parts = load(sys.argv[1])
    out = Path(sys.argv[3]).absolute()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise SystemExit("The new folder already contains files. Select another folder.")
    parent = next((p for p in (out, *out.parents) if p.is_dir()), None)
    if parent is None:
        raise SystemExit(f"The drive or folder does not exist: {out}")
    if shutil.disk_usage(parent).free < sum(t["size"] for t in facts["tracks"]) + (1 << 20):
        raise SystemExit("There is not enough free space for the English disc image.")
    print(facts["title"], facts["version"])
    disc, at, tracks = source(sys.argv[2], facts), 0, []
    for t in facts["tracks"]:
        tracks.append(disc[at:at + t["size"]])
        at += t["size"]
        have = hashlib.sha1(tracks[-1]).hexdigest()
        if have == t["result"] != t["sha1"]:
            raise SystemExit("This copy is already in English.")
        if have != t["sha1"]:
            raise SystemExit(f"Track {len(tracks)} of this copy differs from the known disc ({facts['serial']}). Nothing was written.")
    print("The copy is correct. Working ...")
    run(tracks[0], *parts, step=lambda x: print(f"\r{x:4.0%}", end="", flush=True))
    print("\r100%")
    if hashlib.sha1(tracks[0]).hexdigest() != facts["tracks"][0]["result"]:
        raise SystemExit("The result is not correct. Nothing was written.")
    write(out, [(t["name"], b) for t, b in zip(facts["tracks"], tracks)] + [(facts["cue_name"], facts["cue"].replace("\n", "\r\n").encode("ascii"))])
    print("Finished:", out / facts["cue_name"])


if __name__ == "__main__":
    try:
        main()
    except OSError as e:
        raise SystemExit(f"The image could not be created: {e.strerror or e}{f' ({e.filename})' if e.filename else ''}")
