"""How the files of a game are divided and packed: the only place that the other tools ask. The details of a game stand in game.py:

CODEC = "lz"         packing of the pieces: "" (nothing is packed, the default) or "lz" (lz.py: The Bistro). A new packing needs a line in CODECS here,
                     and, so that the player's side can rebuild it, its frame in patch.py, apply.py and installer/patcher.cs.
ARCHIVES = (".BIN",) endings of files that start with a table of u32 addresses. Default: none; plain pictures and files need nothing.
TABLES = {"A.BIN": "file=A.HDT at=0x0 n=245 align=2048 end=1"}
                     archives whose table is of another form or lies in another file: the line that archive.py (disc, find) prints. {} is the default
PLAIN = {"A.DAT"}    files that look packed to first_look.py, but were checked by hand and are not

A piece is named PATH#number inside an archive, or just PATH for a whole file."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive  # noqa: E402
import first_look  # noqa: E402
import game  # noqa: E402
import lz  # noqa: E402
import lzexe  # noqa: E402

CODECS = {"lz": (lz.unpack, lz.pack), "lzexe": (lzexe.unpack, lzexe.pack)}
CODEC = getattr(game, "CODEC", "")
ARCHIVES = tuple(getattr(game, "ARCHIVES", ()))
TABLES = {k: archive.Layout.read(v) for k, v in getattr(game, "TABLES", {}).items()}
if CODEC and CODEC not in CODECS:
    raise SystemExit(f"game.CODEC = {CODEC!r}: known are {', '.join(CODECS)}")


def offsets(b):
    """Table of u32 addresses at the start of an archive, or []: the first address is the size of the table"""
    n = struct.unpack_from("<I", b)[0] if len(b) >= 4 else 0
    return list(struct.unpack_from(f"<{n // 4}I", b)) if n and n % 4 == 0 and n <= len(b) else []


def _original(name):
    """A file of the player's disc, unpacked: for tables outside the archive when the caller has no disc at hand"""
    return (Path(game.FILES) / name).read_bytes()


def pieces(path, b, read=None):
    """-> [(name, address, packed, content or None)]. read(name) = bytes of another file of the same disc (d.read): give it for every disc whose
    archives may have moved, else the table of the original is used."""
    if path in TABLES:
        q = TABLES[path]
        out = []
        for k, (a, n) in enumerate(q.members(len(b), (read or _original)(q.file) if q.file else b)):
            data, packed = b[a:a + n], False
            if CODEC:
                try:
                    data, packed = CODECS[CODEC][0](b, a)[0], True
                except (ValueError, IndexError, struct.error):
                    pass
            out.append((f"{path}#{k}", a, packed, data))
        return out
    places = offsets(b) if path.endswith(ARCHIVES or ("\0",)) else []
    if not places:
        return [(path, 0, False, b)]
    ends, out = sorted({*places, len(b)}), []
    for k, a in enumerate(places):
        data, packed = None, False
        if CODEC:
            try:
                data, packed = CODECS[CODEC][0](b, a)[0], True
            except (ValueError, IndexError, struct.error):
                pass
        elif a <= len(b):
            data = b[a:next((e for e in ends if e > a), len(b))]
        out.append((f"{path}#{k}", a, packed, data))
    return out


def join(d, path, new):
    """Put changed members ({number: stored bytes, packed already if the game packs them}) back. -> {file: new bytes}: the archive and the file with its table.
    The caller writes them (disc.replace, disc.grow)."""
    q, b = TABLES[path], d.read(path)
    nb, nt = q.rebuild(b, d.read(q.file) if q.file else b, new)
    return {path: nb, **({q.file: nt} if q.file else {})}


def piece(d, name):
    """Content of one piece; d = disc.Disc"""
    path, _, k = name.partition("#")
    return pieces(path, d.read(path), d.read)[int(k or 0)][3]


def tims(d, starts=("",)):
    """All pictures of the disc: (name, content)"""
    for path in d.files:
        if not d.stream(path) and path.startswith(tuple(starts)):
            for name, _, _, data in pieces(path, d.read(path), d.read):
                if data and data[:4] == b"\x10\0\0\0":
                    yield name, data


def suspicious(path, b):
    """Name of a packing that this file seems to use although game.py does not know it, else ''. Such a file must not go into a patch unseen:
    the comparison with the original would not see its content."""
    if path in getattr(game, "PLAIN", ()) or path.endswith(ARCHIVES or ("\0",)) and CODEC or b[:4] == b"\x10\0\0\0" or b[:8] == b"PS-X EXE":
        return ""
    method, good, plain = first_look.packing(b, first_look.table(b) or [0])
    return method if good and sum(map(len, plain)) > 256 else ""
