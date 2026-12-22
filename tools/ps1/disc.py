"""Read and patch track 1 (MODE2/2352). Checksums are always rebuilt: real consoles and burned discs need them.

usage: disc.py verify | list | unpack <out folder> | check <track 1 of a build>"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import first_look  # noqa: E402
import game  # noqa: E402
from apply import RAW, seal  # noqa: E402
try:
    import sectors  # noqa: E402   (needs numpy)
except ImportError:
    sectors = None


def seal_all(raw):
    return sectors.seal(raw) if sectors else b"".join(seal(raw[i:i + RAW]) for i in range(0, len(raw), RAW))


class Disc:
    def __init__(self, path=game.TRACK1):
        self.b = bytearray(Path(path).read_bytes())
        self.files = {}                         # path -> (first sector, size, position of the directory record)
        root = self.data(16, 2048)[156:190]
        self._walk(*struct.unpack_from("<I4xI", root, 2), "")

    def data(self, lba, size):
        n = (size + 2047) // 2048
        return b"".join(bytes(self.b[(lba + i) * RAW + 24:(lba + i) * RAW + 2072]) for i in range(n))[:size]

    def _walk(self, lba, size, prefix):
        d, i = self.data(lba, size), 0
        while i < size:
            n = d[i]
            if n == 0:
                i = (i // 2048 + 1) * 2048
                continue
            name = d[i + 33:i + 33 + d[i + 32]]
            at, length = struct.unpack_from("<I4xI", d, i + 2)
            if name not in (b"\0", b"\1"):
                path = prefix + name.decode("ascii").split(";")[0]
                if d[i + 25] & 2:
                    self._walk(at, length, path + "/")
                else:
                    self.files[path] = (at, length, (lba + i // 2048, i % 2048))
            i += n

    def stream(self, path):
        """True for movies, XA sound and CD audio: not ordinary data files."""
        return path.endswith((".STR", ".XA", ".DA"))

    def read(self, path):
        lba, size, _ = self.files[path]
        return self.data(lba, size)

    def put(self, lba, off, data):
        """Write bytes into the user data of one sector and rebuild its checksums."""
        p = lba * RAW
        assert not self.b[p + 18] & 0x20 and off + len(data) <= 2048
        self.b[p + 24 + off:p + 24 + off + len(data)] = data
        self.b[p:p + RAW] = seal(self.b[p:p + RAW])

    def put_all(self, parts):
        """{sector: its 2,048 bytes}: all checksums in one go"""
        raw = bytearray()
        for lba, part in parts.items():
            s = self.b[lba * RAW:(lba + 1) * RAW]
            assert not s[18] & 0x20 and len(part) == 2048
            s[24:2072] = part
            raw += s
        raw = seal_all(bytes(raw))
        for i, lba in enumerate(parts):
            self.b[lba * RAW:(lba + 1) * RAW] = raw[i * RAW:(i + 1) * RAW]

    def replace(self, path, data):
        """Replace a file in place. It may use the sectors it already has; nothing else on the disc moves."""
        assert not self.stream(path)
        lba, size, (rec_lba, rec) = self.files[path]
        room = (size + 2047) // 2048
        if len(data) > room * 2048:
            raise SystemExit(f"{path}: {len(data)} bytes, room for {room * 2048}")
        new = {i: part for i in range(room) if (part := data[i * 2048:(i + 1) * 2048].ljust(2048, b"\0")) != self.data(lba + i, 2048)}
        self.put_all({lba + i: part for i, part in new.items()})
        if len(data) != size:
            self.put(rec_lba, rec + 10, struct.pack("<I", len(data)) + struct.pack(">I", len(data)))
            self.files[path] = (lba, len(data), (rec_lba, rec))

    def grow(self, path, data, tighter=lambda path, b: b):
        """Like replace, for a file that needs more sectors: the files behind it start later and are packed tighter (same content) until
        the extra sectors are absorbed. tighter(path, bytes) -> bytes. Only for games that find their files by name:
        game.MOVABLE = endings of the files that may move ("" = all) says that this was checked.
        If the disc has a file of zeros (game.FILLER = its path), the grown file goes to its end instead and nothing else moves."""
        lba, size, (rec_lba, rec) = self.files[path]
        sectors = lambda n: (n + 2047) // 2048  # noqa: E731
        end, new_end = lba + sectors(size), lba + sectors(len(data))
        if new_end <= end:
            return self.replace(path, data)
        if getattr(game, "FILLER", ""):
            return self.settle(path, data)
        moved, order = [(path, lba, data)], sorted((v[0], k) for k, v in self.files.items())
        for at, name in order[order.index((lba, path)) + 1:]:
            if at >= new_end:
                break
            old = self.read(name)
            if self.stream(name) or not name.endswith(tuple(getattr(game, "MOVABLE", ())) or "\0"):
                raise SystemExit(f"{path}: {len(data)} bytes, and {name} behind it cannot move (game.MOVABLE)")
            new = tighter(name, old)
            if len(new) > len(old):
                new = old
            moved.append((name, new_end, new))
            end, new_end = at + sectors(len(old)), new_end + sectors(len(new))
        else:                                                 # the last file moved too: it must end where it ended before
            if new_end > end:
                raise SystemExit(f"{path}: {len(data)} bytes, no room behind it")
        for name, at, new in moved:
            self.place(name, at, new)
        return [m[0] for m in moved[1:]]

    def record(self, path, lba, size):
        """New place and size of a file in its directory"""
        rec_lba, rec = self.files[path][2]
        self.put(rec_lba, rec + 2, struct.pack("<I", lba) + struct.pack(">I", lba) + struct.pack("<I", size) + struct.pack(">I", size))
        self.files[path] = (lba, size, (rec_lba, rec))

    def place(self, path, lba, data):
        n = (len(data) + 2047) // 2048
        for i in range(n):
            p = (lba + i) * RAW
            self.b[p + 18] = self.b[p + 22] = 0x89 if i == n - 1 else 0x08            # end-of-file mark on the last sector
        self.put_all({lba + i: data[i * 2048:(i + 1) * 2048].ljust(2048, b"\0") for i in range(n)})
        self.record(path, lba, len(data))

    def settle(self, path, data):
        """Put a grown file at the end of the disc's file of zeros, which becomes shorter"""
        n = (len(data) + 2047) // 2048
        lba, size, _ = self.files[game.FILLER]
        left = (size + 2047) // 2048 - n
        if left < 1 or any(self.data(lba + left, n * 2048)) and not first_look.filler(self.data(lba, 4096)):      # zeros, or random numbers as filler
            raise SystemExit(f"{game.FILLER}: no {n} free sectors at its end")
        self.record(game.FILLER, lba, left * 2048)
        p = (lba + left - 1) * RAW
        self.b[p + 18] = self.b[p + 22] = 0x89
        self.put(lba + left - 1, 0, b"")
        self.place(path, lba + left, data)
        return [game.FILLER]


def damaged(raw):
    """Numbers of the sectors with wrong checksums; form 2 may leave its checksum empty"""
    if sectors:
        return sectors.damaged(raw)
    bad = []
    for i in range(0, len(raw), RAW):
        s, t = raw[i:i + RAW], seal(raw[i:i + RAW])
        if s != t and not (s[18] & 0x20 and s[2348:] == b"\0\0\0\0"):
            bad.append(i // RAW)
    return bad


def check(path):
    """Checksums of every sector of a track 1. Discs with music often have a faulty empty sector at the end of track 1 from the factory:
    a sector that is byte for byte that of the original disc is not our mistake"""
    if Path(path).stat().st_size < 17 * RAW:
        raise SystemExit(f"{path} is no track (give the .bin, not the .cue)")
    bad, n, same, step = [], 0, 0, 4096 * RAW
    own = Path(game.TRACK1)
    with open(path, "rb") as f, open(own if own.exists() else path, "rb") as first:
        while raw := f.read(step):
            old = first.read(step) if own.exists() else b""
            for i in damaged(raw):
                if raw[i * RAW:(i + 1) * RAW] == old[i * RAW:(i + 1) * RAW]:
                    same += 1
                else:
                    bad.append(n + i)
            n += len(raw) // RAW
    if same:
        print(f"{same} sectors with wrong checksums are the same on the original disc")
    print(f"{n} sectors, " + (f"{len(bad)} with wrong checksums: {bad[:20]}" if bad else "all other checksums right" if same else "all checksums right"))
    return not bad


def verify():
    right = True
    for name, (size, sha) in game.TRACKS.items():
        b = (game.DISC / name).read_bytes()
        good = (len(b), hashlib.sha1(b).hexdigest()) == (size, sha)
        print("OK " if good else "BAD", name)
        right &= good
    return right


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit(__doc__)
    cmd = sys.argv[1]
    if cmd == "verify":
        sys.exit(0 if verify() else 1)
    elif cmd == "check":
        sys.exit(0 if check(sys.argv[2]) else 1)
    else:
        d = Disc()
        for path, (lba, size, _) in d.files.items():
            if cmd == "list":
                print(f"{lba:6} {size:9} {path}")
            elif not d.stream(path):
                out = Path(sys.argv[2]) / path
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(d.read(path))
        print(len(d.files), "files")
