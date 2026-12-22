"""Read and patch track 1 (MODE2/2352). Checksums are always rebuilt: real consoles and burned discs need them.

usage: disc.py verify | list | unpack <out folder>"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import game  # noqa: E402
from apply import RAW, seal  # noqa: E402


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

    def replace(self, path, data):
        """Replace a file in place. It may use the sectors it already has; nothing else on the disc moves."""
        assert not self.stream(path)
        lba, size, (rec_lba, rec) = self.files[path]
        room = (size + 2047) // 2048
        if len(data) > room * 2048:
            raise SystemExit(f"{path}: {len(data)} bytes, room for {room * 2048}")
        for i in range(room):
            part = data[i * 2048:(i + 1) * 2048].ljust(2048, b"\0")
            if part != self.data(lba + i, 2048):
                self.put(lba + i, 0, part)
        if len(data) != size:
            self.put(rec_lba, rec + 10, struct.pack("<I", len(data)) + struct.pack(">I", len(data)))
            self.files[path] = (lba, len(data), (rec_lba, rec))

    def grow(self, path, data, tighter):
        """Like replace, for a file that needs more sectors: the files behind it start later and are packed tighter (same content) until
        the extra sectors are absorbed. tighter(path, bytes) -> bytes. The game finds its files by name, so only directory records change."""
        lba, size, (rec_lba, rec) = self.files[path]
        sectors = lambda n: (n + 2047) // 2048  # noqa: E731
        end, new_end = lba + sectors(size), lba + sectors(len(data))
        if new_end <= end:
            return self.replace(path, data)
        moved, order = [(path, lba, data)], sorted((v[0], k) for k, v in self.files.items())
        for at, name in order[order.index((lba, path)) + 1:]:
            if at >= new_end:
                break
            old = self.read(name)
            if self.stream(name) or not name.endswith(".BIN"):
                raise SystemExit(f"{path}: {len(data)} bytes, and {name} behind it cannot move")
            new = tighter(name, old)
            if len(new) > len(old):
                new = old
            moved.append((name, new_end, new))
            end, new_end = at + sectors(len(old)), new_end + sectors(len(new))
        else:
            raise SystemExit(f"{path}: {len(data)} bytes, no room behind it")
        for name, at, new in moved:
            n = sectors(len(new))
            for i in range(n):
                p = (at + i) * RAW
                self.b[p + 18] = self.b[p + 22] = 0x89 if i == n - 1 else 0x08        # end-of-file mark on the last sector
                self.put(at + i, 0, new[i * 2048:(i + 1) * 2048].ljust(2048, b"\0"))
            _, _, (rec_lba, rec) = self.files[name]
            self.put(rec_lba, rec + 2, struct.pack("<I", at) + struct.pack(">I", at) + struct.pack("<I", len(new)) + struct.pack(">I", len(new)))
            self.files[name] = (at, len(new), (rec_lba, rec))
        return [m[0] for m in moved[1:]]


def verify():
    for name, (size, sha) in game.TRACKS.items():
        b = (game.DISC / name).read_bytes()
        print("OK " if (len(b), hashlib.sha1(b).hexdigest()) == (size, sha) else "BAD", name)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "verify":
        verify()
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
