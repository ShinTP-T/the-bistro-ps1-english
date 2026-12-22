"""Build the English disc image from the player's own disc copy.

usage: build.py <new folder in build/ or work/> [--texts file.tsv ...]
Text files: id <TAB> sha1 <TAB> English, as listed by survey.py. In the English text: {R} {T3} {C1} {RT} {NX} ... are the game's codes, {@5} is
our column code, {#067} data that the game reads, \\n is a line end of the file (CR LF)."""
import argparse
import hashlib
import re
import shutil
import struct
import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue  # noqa: E402
import disc  # noqa: E402
import font  # noqa: E402
import game  # noqa: E402
import lz  # noqa: E402
import menus  # noqa: E402
import programs  # noqa: E402
import survey  # noqa: E402
import tables  # noqa: E402
import textcode  # noqa: E402


CACHE = game.ROOT / "work" / "cache"                 # results of the packer: it is slow
PACKER = hashlib.sha1(Path(lz.__file__).read_bytes()).digest()
ENDS = ("{RT}", "{NX}", "{YN}", "{ED}")
DATA = re.compile(r"[0-9A-Z]{1,4}")
KEEP = re.compile(r"H\d|C[0-9A-Z]|%\d*[a-z]+|NX|YN|ED")


def lines(text):
    """English piece -> bytes. The game reads most files two bytes at a time, so every line gets an even length (a space before its code), and so
    does the text before {R}{R} and before the full-width marks that separate parts. Lines that are only codes or data stay as they are."""
    out = []
    for line in text.split("\\n"):
        body, code = line, ""
        if line.endswith(ENDS):
            body, code = line[:-4], line[-4:]
        b = b""
        for part in re.split(r"(\{R\}\{R\}|[\uff20\uff32])", body):
            data = font.encode(part)
            b += data + (font.encode(" ") if len(data) % 2 and not re.fullmatch(r"(\{[^}]*\})+", part) else b"")
        out.append(b + font.encode(code))
    return b"\r\n".join(out)


def codes(original):
    """Codes and data lines that the English must keep, in order. Line breaks and skips may differ."""
    out = []
    for line in original.split("\n"):
        if DATA.fullmatch(line) and line not in ("R", "RR", "RT", "NX", "YN", "ED"):
            out.append("#" + line)
        else:
            out += KEEP.findall(line)
    return out


def plain(line):
    return re.sub(r"\{[^}]*\}", "", line)


def screens(en):
    """The lines as the player sees them, page by page, without empty lines at the end."""
    out = []
    for p in re.split(r"\{NX\}(?:\\n)?|\uff20", en):
        rows = [plain(x) for x in re.split(r"\{RT?\}(?:\\n)?|\\n|\uff32", p)]
        while rows and not rows[-1].strip():
            rows.pop()
        out.append(rows)
    return out


def orphans(en, glyphs):
    """Last lines that look left over: one or two words, less than 40% as wide as the line above."""
    return [p[-1] for p in screens(en) if len(p) > 1 and p[-2].strip() and len(p[-1].split()) < 3
            and font.width(p[-1], glyphs) < 0.4 * font.width(p[-2], glyphs)]


def check(name, old, new, en, glyphs):
    """Stop at a text that the game could not read or show."""
    path, k = name.split("#")
    original = old.rstrip(b"\0").decode("cp932").replace("\r", "")
    want, have = codes(original), [c for c in re.findall(r"\{([^}]*)\}", en) if not re.fullmatch(r"R|RT|T\d|@\d+", c)]
    if want != have:
        raise SystemExit(f"{name}: codes differ from the original: {have} instead of {want}")
    if original.count("\uff20") != en.count("\uff20") or original.count("\uff32") and "{R}" in en:
        raise SystemExit(f"{name}: full-width separators differ from the original")
    if "RR" in original and max(len(font.encode(x.split("{R}{R}")[0])) for x in en.split("\\n") if "{R}{R}" in x) > 126:
        raise SystemExit(f"{name}: more than 126 bytes before {{R}}{{R}}")
    if original.count("RR") != en.count("{R}{R}"):
        raise SystemExit(f"{name}: {{R}}{{R}} marks the place of a name and must stay")
    if "RT" in original and "{R}{T" in en:
        raise SystemExit(f"{name}: {{R}}{{T reads as RT here")
    if len(original) - len(original.rstrip("\n")) != len(en) - len(re.sub(r"(\\n)+$", "", en)) >> 1:
        raise SystemExit(f"{name}: line ends at the end differ from the original")
    lim = game.limits(path, int(k))
    if lim is None:
        return False
    body = new.rstrip(b"\0")
    seen = screens(en)
    size = [max(map(len, re.split(b"NX|\x81\x97", body)))]
    rows = body.split(b"\r\n")
    for what, value in (("bytes", len(body)), ("page", size[0]), ("lines", max(map(len, seen))),
                        ("pixels", max([font.width(x, glyphs) for p in seen for x in p], default=0)),
                        ("line", max([len(r) for r in rows if r[:1] == b"C"], default=0)),
                        ("name", max([len(r) for r in rows if r[:1] != b"C"], default=0))):
        if value > lim.get(what, value):
            raise SystemExit(f"{name}: {what} {value}, limit {lim[what]}")
    return True


def repack(b, new):
    """A .BIN file with some pieces replaced: {number: unpacked bytes}. All other pieces are copied as they are; only when the file would need
    more sectors, they are packed again too (same content, tighter than the original)."""
    out = join(b, new)
    room = (len(b) + 2047) // 2048 * 2048
    if len(out) > room:
        same = {}
        for k, (_, d) in enumerate(lz.container(b)):
            if d is not None and k not in new:
                same[k] = d
                if len(out := join(b, new | same)) <= room:
                    break
    return out


def packed(d):
    f = CACHE / hashlib.sha1(PACKER + d).hexdigest()
    if f.exists():
        b = f.read_bytes()
        if lz.unpack(b)[0] == d:
            return b
    b = lz.pack(d)
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b)
    return b


def pack_ahead(pieces):
    """Packing is slow, so many pieces are packed at once; the results wait in the cache."""
    if pieces:
        with Pool(8) as pool:
            pool.map(packed, pieces, 4)


def drawn(path, k, old, sha, data):
    if hashlib.sha1(old).hexdigest()[:12] != sha or len(old) != len(data):
        raise SystemExit(f"{path}#{k}: the picture was made from another original")
    return data


def tighter(path, b):
    """The same file with every piece packed by our packer"""
    old = lz.container(b)
    out = join(b, {k: d for k, (_, d) in enumerate(old) if d is not None})
    if [d for _, d in lz.container(out)] != [d for _, d in old]:
        raise SystemExit(f"{path}: content changed while packing")
    return out


def put(d, path, data, report):
    """Replace a file; those in game.GROW may take more sectors."""
    if path in game.GROW and (len(data) + 2047) // 2048 > (d.files[path][1] + 2047) // 2048:
        if len(data) > game.GROW[path]:
            raise SystemExit(f"{path}: {len(data)} bytes, the game has memory for {game.GROW[path]}")
        report.append(f"{path}: {len(data)} bytes, moved: {', '.join(d.grow(path, data, tighter))}")
    else:
        d.replace(path, data)


def join(b, new):
    n, = struct.unpack_from("<I", b)
    at = list(struct.unpack_from(f"<{n // 4}I", b))
    order = sorted(set(at))
    if order[0] != n:
        raise SystemExit("unexpected gap after the table")
    out, moved = bytearray(n), {}
    for k, a in enumerate(order):
        end = order[k + 1] if k + 1 < len(order) else len(b)
        users = [i for i, x in enumerate(at) if x == a]
        moved[a] = len(out)
        hit = [i for i in users if i in new]
        if hit:
            d = new[hit[0]]
            out += packed(d)
        else:
            out += b[a:end]
        out += bytes(-len(out) % 4)
    struct.pack_into(f"<{n // 4}I", out, 0, *(moved[a] for a in at))
    return bytes(out)


def read_texts(paths):
    rows = {}
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if line and not line.startswith("#"):
                i, sha, en = line.split("\t")
                if i in rows:
                    raise SystemExit(f"{i}: given twice")
                rows[i] = sha, en
    return rows


def read_pictures(folder):
    """Results of labels.py: files "<path with !>#<piece>.<first 12 digits of the SHA-1 of the original>" -> {path: {piece: (sha, bytes)}}"""
    out = {}
    for f in sorted(folder.iterdir()):
        name, _, sha = f.name.rpartition(".")
        if sha != "png":
            path, k = name.replace("!", "/").split("#")
            out.setdefault(path, {})[int(k)] = sha, f.read_bytes()
    return out


def build(rows, names=None, pictures=None):
    """names = {Japanese: (English, kind)} for dishes, people and places, wherever they stand"""
    names, pictures = names or {}, pictures or {}
    d = disc.Disc()
    d.replace("DATA/KANJI.BMP", font.install(d.read("DATA/KANJI.BMP")))
    packed, strings, report, glyphs, known = {}, {}, [], font.load(), {}
    for i, (sha, en) in rows.items():
        if "#" in i:
            path, k = i.split("#")
            packed.setdefault(path, {})[k if path in tables.ROOM or menus.is_menu(path) else int(k)] = sha, en
        else:
            prog, at = i.split("@")
            strings.setdefault(f"EXE/{prog}.EXE", []).append((int(at, 16), sha, en))
    if names:
        for path in d.files:
            if menus.is_menu(path):
                packed.setdefault(path, {})
    pack_ahead([x for v in pictures.values() for _, x in v.values()])
    if game.NAME_LISTS in pictures and not names:
        packed.setdefault(game.NAME_LISTS, {})
    for path in pictures:
        if path != game.NAME_LISTS:
            packed.setdefault(path, {})
    for path, items in packed.items():
        b, new = d.read(path), {}
        old = lz.container(b)
        if path in tables.ROOM:
            new, items = tables.write(path, [x[1] for x in old], items, glyphs), {}
        if menus.is_menu(path):
            for k, item in enumerate(old):
                part = {int(i.split("/")[1]): v for i, v in items.items() if i.split("/")[0] == str(k)}
                if part or item[1] and survey.kind(item[1])[0] == "text":
                    piece = menus.write(path, k, item[1], part, names, glyphs)
                    if piece != item[1]:
                        new[k] = piece
                        known |= menus.pairs(path, item[1], piece)
                        report.append(f"{path}#{k}: unpacked {len(item[1])} -> {len(piece)}")
            items = {}
        for k, (sha, data) in pictures.get(path, {}).items():
            new[k] = drawn(path, k, old[k][1], sha, data)
        if not new and not items:
            continue
        for k, (sha, en) in items.items():
            if survey.sha(old[k][1]) != sha:
                raise SystemExit(f"{path}#{k}: the original text is another one")
            new[k] = lines(en)
            lost = getattr(game, "CUT_TAIL", {}).get(path, 0)            # the game cuts the end of these texts: blanks take the damage
            if lost and new[k].endswith(b"\r\n"):
                new[k] = new[k][:-2] + font.encode(" ") * lost + b"\r\n"
            tail = old[k][1][len(old[k][1].rstrip(b"\0")):]           # keep zeros at the end
            new[k] += tail
            if not check(f"{path}#{k}", old[k][1], new[k], en, glyphs):
                report.append(f"{path}#{k}: NO LIMIT KNOWN, check by hand")
            report += [f"{path}#{k}: LEFT-OVER LAST LINE: {x}" for x in orphans(en, glyphs)]
            report.append(f"{path}#{k}: unpacked {len(old[k][1])} -> {len(new[k])}")
        out = repack(b, new)
        if (len(out) + 2047) // 2048 * 2048 > tables.ROOM.get(path, len(out) + 2048):
            raise SystemExit(f"{path}: {len(out)} bytes, room for {tables.ROOM[path]} in memory")
        put(d, path, out, report)
        report.append(f"{path}: file {len(b)} -> {len(out)}, room {(len(b) + 2047) // 2048 * 2048}")
    if names:
        b = d.read(game.NAME_LISTS)
        new = {k: drawn(game.NAME_LISTS, k, lz.container(b)[k][1], *v) for k, v in pictures.get(game.NAME_LISTS, {}).items()}
        for k, (_, old) in enumerate(lz.container(b)):
            if old and survey.kind(old)[0] == "text":
                made = menus.name_list(old, names)
                if made != old:
                    new[k] = made
        if new:
            d.replace(game.NAME_LISTS, repack(b, new))
            report.append(f"{game.NAME_LISTS}: {len(new)} pictures and lists of names")
        path, pieces = game.DEFAULTS[0], game.DEFAULTS[1]
        b = d.read(path)
        old = lz.container(b)
        made = {k: menus.defaults(old[k][1], known) for k in pieces}
        made |= {k: menus.district(old[k][1], names) for k in game.DISTRICTS[1]}
        out = repack(b, {k: x for k, (x, n) in made.items() if n})
        put(d, path, out, report)
        report.append(f"{path}: {sum(n for _, n in made.values())} dishes and rivals of ready-made restaurants; file {len(b)} -> {len(out)}")
    for path in d.files:
        if not path.endswith(".EXE"):
            continue
        b = d.read(path)
        out = catalogue.patch(Path(path).stem, b) or textcode.patch(b, game.TICKER.get(Path(path).stem))
        if out is None:
            if path in strings:
                raise SystemExit(f"{path}: no English text routine yet")
            continue
        out = bytearray(out)
        base = textcode.u32(b, 24)
        given = strings.setdefault(path, [])
        table = list(menus.program_items(Path(path).stem, b[2048:], base, names, {x[0] for x in given}))
        try:
            programs.write(Path(path).stem, b, given + table)
            given += table
        except programs.NoRoom as e:                              # other texts are still to come and will make room
            report.append(f"{path}: NOT FINISHED, {len(table)} names stay Japanese: {e}")
        if not strings[path]:
            del strings[path]
        if path in strings:
            texts, more = programs.write(Path(path).stem, b, strings.pop(path))
            report += more
            for p in range(2048, len(b)):                         # the routine and the texts change different bytes
                if texts[p] != b[p]:
                    if out[p] != b[p]:
                        raise SystemExit(f"{path}: a text lies where our code stands")
                    out[p] = texts[p]
        for at, was, word in game.PATCHES.get(Path(path).stem, []):
            p = at - base + 2048
            if textcode.u32(out, p) != was:
                raise SystemExit(f"{path}: {at:08X} is not as expected")
            struct.pack_into("<I", out, p, word)
        d.replace(path, bytes(out))
        report.append(f"{path}: text routine replaced")
    if strings:
        raise SystemExit(f"texts for unknown programs: {', '.join(strings)}")
    return d, report


def main():
    a = argparse.ArgumentParser()
    a.add_argument("out", type=Path)
    a.add_argument("--texts", nargs="*", default=[])
    a.add_argument("--names", type=Path, help="name table: Japanese <TAB> English <TAB> note")
    a.add_argument("--pictures", type=Path, help="folder with the results of labels.py")
    a = a.parse_args()
    for name, (size, sha) in game.TRACKS.items():
        b = (game.DISC / name).read_bytes()
        if (len(b), hashlib.sha1(b).hexdigest()) != (size, sha):
            raise SystemExit(f"not the known disc: {name}")
    d, report = build(read_texts(a.texts), menus.read_names(a.names) if a.names else {}, read_pictures(a.pictures) if a.pictures else {})
    a.out.mkdir(parents=True)
    (a.out / game.TRACK1.name).write_bytes(d.b)
    for name in game.TRACKS:
        if name != game.TRACK1.name:
            shutil.copy(game.DISC / name, a.out / name)
    shutil.copy(game.CUE, a.out / game.CUE.name)
    print("\n".join(report))
    print("track 1 SHA-1", hashlib.sha1(d.b).hexdigest())


if __name__ == "__main__":
    main()
