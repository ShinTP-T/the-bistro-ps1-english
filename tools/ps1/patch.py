"""Make the patch file that apply.py and the Windows patcher read, from the original disc and a finished build.

usage: patch.py <build folder> <out.patch>          make and test it
Works for every game whose files are changed in place: programs and tables are compared with the original, pieces packed by lz.py are compared
unpacked and stored as differences plus the "frame" of the packing (its control bytes without content). A test makes sure that no 32 bytes of
the original stand in the patch. Needs numpy."""
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply  # noqa: E402
import disc  # noqa: E402
import game  # noqa: E402
import formats  # noqa: E402
import lz  # noqa: E402

RAW, K = apply.RAW, 8


class Writer:
    def __init__(self):
        self.numbers, self.letters, self.frames = bytearray(), bytearray(), bytearray()
        self.known = b"", {}                                        # the last source and its index: many pieces come from the same one

    def put(self, *values):
        for v in values:
            while v > 127:
                self.numbers.append(v & 127 | 128)
                v >>= 7
            self.numbers.append(v)

    def copies(self, new, source, base=0, more=b"", more_at=0):
        """new as copies from source (which starts at address base) and more (at more_at), and own bytes"""
        both = source + more
        real = lambda p: base + p if p < len(source) else more_at + p - len(source)  # noqa: E731
        if self.known[0] != both:
            self.known = bytes(both), {both[p:p + K]: p for p in range(len(both) - K, -1, -1)}      # the first place wins
        index = self.known[1]
        ops, i, lit, shift = [], 0, 0, 0
        while i < len(new):
            best, at = 0, 0
            for p in ({i + shift, i} | {index.get(new[i:i + K], -1)}):
                if 0 <= p and both[p:p + K] == new[i:i + K]:
                    n = length(both, p, new, i)
                    if p < len(source) < p + n:
                        n = len(source) - p
                    if n > best or n == best and p - i == shift:
                        best, at = n, p
            if best >= K:
                ops.append((new[lit:i], real(at), best))
                shift = at - i
                i += best
                lit = i
            else:
                i += 1
        if lit < len(new) or not ops:
            ops.append((new[lit:], 0, 0))
        self.put(len(ops))
        src = 0
        for text, p, n in ops:
            jump = (p if n else src) - src
            self.put(len(text), n, jump << 1 if jump >= 0 else (-jump << 1) - 1)
            self.letters += text
            src += jump + n


def length(a, p, b, i):
    n, step = 0, 4096
    while step:
        while a[p + n:p + n + step] == b[i + n:i + n + step] and p + n + step <= len(a) and i + n + step <= len(b):
            n += step
        step >>= 1
    return n


def frame(packed):
    """Control bytes of a packed piece"""
    n, = struct.unpack_from("<I", packed)
    out, q, i = bytearray(), 4, 0
    while i < n:
        c = packed[q]
        if c < 0x80:
            out.append(c)
            q, i = q + c + 2, i + c + 1
        else:
            out += packed[q:q + 2]
            q, i = q + 2, i + (packed[q + 1] & 15) + 3
    return out


def pieces(old, new):
    """Packed pieces that were made anew: (number, address in the new file, end, address in the old file)"""
    n = struct.unpack_from("<I", new)[0] if len(new) > 3 else 0
    if n % 4 or not 0 < n <= len(new) or new[:4] != old[:4]:
        return
    seen = set()
    for a, b in zip(struct.unpack_from(f"<{n // 4}I", old), struct.unpack_from(f"<{n // 4}I", new)):
        if b in seen:
            continue
        seen.add(b)
        try:
            end, was = lz.unpack(new, b)[1], lz.unpack(old, a)[1]
        except (ValueError, IndexError, struct.error):
            continue
        if new[b:end] != old[a:was]:
            yield b, end, a


def make(o, n, facts):
    """o, n = original and new disc.Disc"""
    w, body, made, made_at = Writer(), Writer(), 0, len(o.b) // RAW * 2048
    count = len(o.b) // RAW
    A = np.frombuffer(bytes(o.b), "u1").reshape(count, RAW)
    B = np.frombuffer(bytes(n.b), "u1").reshape(count, RAW)
    differs = (A[:, 24:2072] != B[:, 24:2072]).any(1)
    marks = np.flatnonzero((A[:, 16:24] != B[:, 16:24]).any(1))
    if (A[:, :16] != B[:, :16]).any():
        raise SystemExit("sector heads differ")
    todo, writes, packed_pieces = set(np.flatnonzero(differs).tolist()), [], []
    for path, (lba, size, _) in sorted(n.files.items(), key=lambda x: x[1]):
        mine = [s for s in range(lba, lba + (size + 2047) // 2048) if s in todo]
        if not mine:
            continue
        old, new, blobs = o.read(path), n.read(path), []
        if formats.CODEC == "lz" and path.endswith(formats.ARCHIVES):
            blobs = list(pieces(old, new))
        elif formats.suspicious(path, old) or formats.suspicious(path, new):
            raise SystemExit(f"{path} seems to be packed ({formats.suspicious(path, old) or formats.suspicious(path, new)}): name the packing in game.CODEC, or the file in game.PLAIN")
        writes.append((path, lba, size, old, new, blobs))
        packed_pieces += [(path, new[b:e], old, a) for b, e, a in blobs]
        todo -= set(mine)
    # sectors that no file of the new disc uses to its end, and the directories
    body.put(len(writes) + len(todo))
    w.put(len(packed_pieces))
    for path, new, old, a in packed_pieces:
        lba = o.files[path][0]
        w.put(lba * 2048 + a + 1)
        w.copies(lz.unpack(new)[0], lz.unpack(old, a)[0])
        w.frames += frame(new)
    for path, lba, size, old, new, blobs in writes:
        room = (size + 2047) // 2048
        body.put(lba, room)
        more = b"".join(new[b:e] for b, e, _ in blobs)
        body.copies(new.ljust(room * 2048, b"\0"), old, o.files[path][0] * 2048, more, made_at + made)
        made += len(more)
    for s in sorted(todo):
        body.put(s, 1)
        body.copies(n.data(s, 2048), o.data(s, 2048), s * 2048)
    body.put(len(marks))
    for s in marks.tolist():
        if B[s, 18] != B[s, 22] or (A[s, [16, 17, 19]] != B[s, [16, 17, 19]]).any():
            raise SystemExit("unexpected change in a sector's head")
        body.put(s, int(B[s, 18]))
    parts = bytes(w.numbers + body.numbers), bytes(w.letters + body.letters), bytes(w.frames)
    out = apply.MAGIC + json.dumps(facts, ensure_ascii=True).encode("ascii") + b"\n"
    for x in parts:
        z = zlib.compressobj(9, zlib.DEFLATED, -15)
        z = z.compress(x) + z.flush()
        out += struct.pack("<I", len(z)) + z
    return out, parts


def foreign(letters, o):
    """Places in our own bytes where 32 bytes in a row equal the original disc, packed or unpacked. Runs with fewer than 4 different values
    (empty areas) and the standard end of a function do not count."""
    W = 32
    power = np.array([pow(0x9E3779B97F4A7C15, k, 1 << 64) for k in range(W)], "u8")

    def hashes(b):
        a = np.frombuffer(b, "u1").astype("u8")
        h = np.zeros(max(len(a) - W + 1, 0), "u8")
        for k in range(W):
            h += a[k:k + len(h)] * power[k]
        return h
    mine = hashes(letters)
    wanted, found = np.unique(mine), set()

    def look(b):
        if len(b) >= W:
            h = hashes(b)
            k = np.searchsorted(wanted, h)
            k[k == len(wanted)] = 0
            found.update(np.unique(h[wanted[k] == h]).tolist())
    for path in o.files:
        if o.stream(path):
            continue
        b = o.read(path)
        look(b)
        for _, _, packed, content in formats.pieces(path, b):
            if packed and content:
                look(content)
    hit = np.flatnonzero(np.isin(mine, np.array(sorted(found), "u8")))
    usual = [m.span() for m in re.finditer(rb"(?:[\x00-\xff][\x00-\x02][\xb0-\xbf]\x8f){6,}", letters)]     # lw s0-s7,ra: the end of any function
    return [int(p) for p in hit if len(set(letters[p:p + W])) >= 4 and not any(a - 4 <= p and p + W <= b + 4 for a, b in usual)]


def facts(build):
    """Names, sizes and checksums for the player's side"""
    names = [f"{game.OUT} (Track {k:0{len(str(len(game.TRACKS)))}}).bin" for k in range(1, len(game.TRACKS) + 1)] if len(game.TRACKS) > 1 else [f"{game.OUT}.bin"]
    cue = game.CUE.read_text(encoding="ascii")                              # a build need not hold copies of tracks that are not changed (music)
    if not (build / next(iter(game.TRACKS))).exists():
        raise SystemExit(f"{build}: no track 1")
    tracks = []
    for name, (old, (size, sha)) in zip(names, game.TRACKS.items()):
        cue = cue.replace(f'"{old}"', f'"{name}"')
        tracks.append({"name": name, "size": size, "sha1": sha, "result": hashlib.sha1((build / old).read_bytes()).hexdigest() if (build / old).exists() else sha})
    more = {"edition": game.EDITION} if getattr(game, "EDITION", "") else {}
    if getattr(game, "EARLIER", None):                                     # {SHA-1 of track 1 of a published version: its number}: a better answer than "differs from the known disc"
        more["earlier"] = game.EARLIER
    if getattr(game, "COVER", None):                                       # picture that the patch program shows from the player's own disc: TIM file and part of it
        lba, size, _ = disc.Disc().files[game.COVER[0]]
        more["cover"] = [lba, size, *game.COVER[1:]]
    return {"title": game.TITLE, "version": game.VERSION, "serial": game.SERIAL, **more, "tracks": tracks, "cue_name": f"{game.OUT}.cue", "cue": cue}


def main():
    build, out = Path(sys.argv[1]), Path(sys.argv[2])
    o, n = disc.Disc(), disc.Disc(build / game.TRACK1.name)
    b, (numbers, letters, frames) = make(o, n, facts(build))
    print(f"{len(b):,} bytes; unpacked: numbers {len(numbers):,}, own bytes {len(letters):,}, frames {len(frames):,}")
    t = bytearray(o.b)
    apply.run(t, numbers, letters, frames)
    if t != n.b:
        bad = next(i for i in range(len(t)) if t[i] != n.b[i])
        raise SystemExit(f"the patch does not give the build: first difference in sector {bad // RAW}, byte {bad % RAW}")
    print("the patch gives exactly the build")
    hits = foreign(letters, o)
    print(f"places where our bytes equal 32 bytes of the original: {len(hits)}")
    for p in hits[:20]:
        print("  ", p, letters[p:p + 32].hex())
    if hits:
        raise SystemExit("not written")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit(__doc__)
    main()
