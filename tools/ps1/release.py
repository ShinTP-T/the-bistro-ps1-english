"""Make and check the release files in dist/.

usage: release.py <build folder> [<build folder of version 2> ...]
                                                  from finished builds (build.py): makes one patch for all versions of game.OTHERS and the common formats
                                                  for each, tests them, then as below
       ... --trial                                 for tests: pages and boxes may be unfinished
       release.py --patch <file.patch>            from a published patch: gives the identical program for Windows
Checks: no private detail and no Japanese text in the files of the repository and of the release. Needs numpy for the first form."""
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply  # noqa: E402
import game  # noqa: E402

ROOT = game.ROOT
sys.path.insert(0, str(ROOT / "installer"))
import build_patcher  # noqa: E402

JAPANESE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")
PRIVATE = [r"\b[a-z]:[\\/]+users[\\/]", r"/[a-z]/users/", r"AppData[\\/]+Local", r"\b[a-z]:[\\/]+(?:tools|ps1_|downloads)", r"\b[\w.+-]{2,}@[\w-]{2,}(\.[\w-]+)*\.[a-z]{2,}\b"]
ALLOWED = re.compile(r"(?i)noreply@")
# Packed bytes sometimes look like an address (two letters, @, letters in mixed case): in the common patch formats the part after the @ must be written in one case, as addresses are
NOISE = re.compile(r"[\w.+-]+@(?![a-z0-9.-]{5,}$|[A-Z0-9.-]{5,}$)[\w.-]+")
PACKED = (".xdelta", ".ppf", ".bps")


def private():
    found = list(PRIVATE)
    for name in ("COMPUTERNAME", "USERPROFILE"):
        value = os.environ.get(name, "")
        if len(value) > 2:
            found += [re.escape(value), re.escape(value.replace("\\", "/"))]
    found += [re.escape(str(ROOT)), re.escape(ROOT.as_posix())]
    return re.compile("(?i)" + "|".join(f"(?:{x})" for x in found))


def readable(b):
    """A text file in the codings that may hide Japanese: UTF-8, UTF-16, Shift JIS"""
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return [b.decode("utf-16", "replace")]
    if b"\0" in b[:4096]:
        return []
    try:
        return [b.decode("utf-8")]
    except UnicodeDecodeError:
        return [b.decode("cp932", "replace")]


def look(name, b, rx):
    """Private details and Japanese text in a file; private details also inside programs and in the unpacked patch"""
    if b.startswith(apply.MAGIC):
        p, own = 0, b""
        while p < len(b):                                                  # one patch for each version
            p, more = b.index(b"\n", p + len(apply.MAGIC)) + 1, []
            for _ in range(3):
                n, = struct.unpack_from("<I", b, p)
                more.append(zlib.decompress(b[p + 4:p + 4 + n], -15))
                p += 4 + n
            own += more[1] + b"\n"
        return [f"{name}: {m[0]}" for m in rx.finditer(b"\n".join(re.findall(rb"[\x20-\x7e]{6,}", own)).decode("ascii"))]
    japanese = any(JAPANESE.search(t) for t in readable(b))
    return ([f"{name}: Japanese text"] if japanese else []) + details(name, b, rx)


def details(name, b, rx):
    texts = [b.decode("utf-8", "replace")] if b"\0" not in b[:4096] else [
        b"\n".join(re.findall(rb"[\x20-\x7e]{4,}", b)).decode("ascii"),
        "\n".join(m.decode("utf-16-le") for m in re.findall(rb"(?:[\x20-\x7e]\0){4,}", b))]
    return [f"{name}: {m[0]}" for t in texts for m in rx.finditer(t) if not ALLOWED.search(m[0]) and not (name.endswith(PACKED) and NOISE.fullmatch(m[0]))]


def main():
    rx, bad = private(), []
    assert look("control", ("path C:" + "\\Users\\x").encode(), rx) and all(look("control", "\u30d3\u30b9".encode(c), rx) for c in ("utf-8", "utf-16", "cp932"))      # positive controls
    hidden = b"\0\x01\xfe" + "@".join(("someone", "example.org")).encode() + b"\0\x02"
    noise = b"\0aFH" + b"@Tl.UfP\0"
    assert look("control.ppf", hidden, rx) and look("control.exe", noise, rx) and not look("control.ppf", noise, rx)
    empty = [k for k in ("TITLE", "REPO", "SERIAL", "SHORT", "OUT") if not getattr(game, k, "") or re.search(r'[\\/*?"<>|\n]', getattr(game, k)) and k in ("REPO", "SHORT", "OUT")]
    needed = [p for p in ("LICENSE.md", "docs/third_party.md", "docs/release_readme.txt") if not (ROOT / p).exists()]
    if empty or needed:
        raise SystemExit(f"missing or not possible as a file name: {', '.join(['game.' + k for k in empty] + needed)}")
    if (ROOT / ".git").exists():
        names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, check=True)
        for name in filter(None, names.stdout.decode().split("\0")):
            bad += look(name, (ROOT / name).read_bytes(), rx)
    else:
        print("no git repository: the files of the repository are not checked")
    if bad:
        raise SystemExit("private details or Japanese text:\n  " + "\n  ".join(bad[:40]))
    pages = [p for p in (*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.*"), *(ROOT / "manual").rglob("*.md"), *(ROOT / "work").glob("release_notes.md")) if p.suffix in (".md", ".txt")]
    open_places = [f"{p.relative_to(ROOT).as_posix()}: {n}" for p in pages if p.name not in ("CLAUDE.md", "HANDOFF.md")
                   for n in [len(re.findall(r"<FILL|\{\{[A-Z]+\}\}", p.read_text(encoding="utf-8")))] if n]
    trial = "--trial" in sys.argv
    if open_places and not trial:
        raise SystemExit("places that are not filled in (--trial goes on, for tests only):\n  " + "\n  ".join(open_places))
    if trial:
        sys.argv.remove("--trial")
    again, versions = sys.argv[1:2] == ["--patch"], ["1", *sorted(getattr(game, "OTHERS", {}))]
    if len(sys.argv) != 3 if again else len(sys.argv) - 1 != len(versions):
        raise SystemExit(__doc__ if len(sys.argv) < 2 or again else f"a build folder for each version is needed: {', '.join(versions)}")
    for b in () if again else map(Path, sys.argv[1:]):
        told = (b / "report.txt").read_text(encoding="utf-8") if (b / "report.txt").exists() else None
        if not trial and (told is None or "NOT MEASURED" in told):
            raise SystemExit(f"{b}: " + ("no report.txt: build it again with build.py" if told is None else "texts without measured boxes, see report.txt"))
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    stem = f"{game.SHORT}-{game.VERSION}"
    own = {f"{stem}{e}" for e in (".exe", ".patch", "-cheats.zip")} | {"apply.py", "LICENSE.md", "THIRD-PARTY.txt", "README.txt", "SHA256SUMS"}
    own |= {f"{stem}{'' if len(versions) == 1 else '-' + s}{e}" for s in [game.SERIAL, *(o["SERIAL"] for o in getattr(game, "OTHERS", {}).values())] for e in (".xdelta", ".ppf", ".bps")}
    left = sorted({f.name for f in dist.iterdir()} - own)
    if left:
        raise SystemExit(f"dist/ holds files of another run; move them away, then repeat: {', '.join(left)}")
    if again and any(f.suffix in (".xdelta", ".ppf", ".bps") for f in dist.iterdir()):
        raise SystemExit("dist/ holds a complete release; use --patch in a copy of the repository without it")
    (dist / "SHA256SUMS").write_text("not finished\n")
    patch, common = dist / f"{stem}.patch", []
    if sys.argv[1] == "--patch":
        if Path(sys.argv[2]).resolve() != patch.resolve():
            shutil.copy(sys.argv[2], patch)
    else:
        with tempfile.TemporaryDirectory(dir=dist) as td, ThreadPoolExecutor(2) as pool:
            def one(k, build):
                other = [] if k == "1" else ["--other", k]
                part = Path(td) / f"{k}.patch"
                subprocess.run([sys.executable, "-I", "-X", "utf8", str(Path(__file__).with_name("patch.py")), build, str(part), *other], check=True)
                if k == "1":
                    serial, track = game.SERIAL, game.TRACK1
                else:
                    serial, track = game.OTHERS[k]["SERIAL"], ROOT / "private-extracted" / f"disc{k}" / next(iter(game.OTHERS[k]["TRACKS"]))
                name = dist / (f"{stem}-{serial}" if len(versions) > 1 else stem)
                subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("common_patches.py")), str(track),
                                str(Path(build) / track.name), str(name), f"{game.TITLE} {game.VERSION}"], check=True)
                return part.read_bytes(), [name.with_name(name.name + e) for e in (".xdelta", ".ppf", ".bps")]
            done = list(pool.map(one, versions, sys.argv[1:]))
        patch.write_bytes(b"".join(d[0] for d in done))
        common = [f for d in done for f in d[1]]
    if len(apply.load_all(patch)) != 1 + len(getattr(game, "OTHERS", {})):
        raise SystemExit("the patch does not hold every version of the game")
    exe = dist / f"{stem}.exe"
    build_patcher.build(patch, exe)
    first = exe.read_bytes()
    build_patcher.build(patch, exe)
    if exe.read_bytes() != first:
        raise SystemExit("the program for Windows is not reproducible: two builds of the same sources differ")
    files = [exe, patch, *common]
    for source, name in ((Path(__file__).with_name("apply.py"), "apply.py"), (ROOT / "LICENSE.md", "LICENSE.md"), (ROOT / "docs" / "third_party.md", "THIRD-PARTY.txt"), (ROOT / "docs" / "release_readme.txt", "README.txt")):
        shutil.copyfile(source, dist / name)
        files.append(dist / name)
    cheats = [ROOT / "docs" / "cheats.md", *sorted(p for p in (ROOT / "docs" / "cheats").rglob("*") if p.is_file())]
    if len(cheats) > 1 and cheats[0].exists():                                            # the same bytes every time: fixed order, date and attributes
        with zipfile.ZipFile(dist / f"{stem}-cheats.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in cheats:
                name = "CHEATS.txt" if p is cheats[0] else p.relative_to(ROOT / "docs").as_posix()
                info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                z.writestr(info, p.read_bytes())                             # as written by cheats.py: ePSXe wants CR LF
                bad += look(name, p.read_bytes(), rx)
        files.append(dist / f"{stem}-cheats.zip")
    for f in files:
        bad += look(f.name, f.read_bytes(), rx)
    if bad:
        raise SystemExit("private details or Japanese text:\n  " + "\n  ".join(bad[:40]))
    sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files)
    if trial:
        print("TRIAL: not for publication")
    (dist / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
    print(sums, end="")


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    main()
