"""Make and check the release files in dist/.

usage: release.py <build folder>                  from a finished build (build.py): makes the patch and the common formats, tests them, then as below
       release.py --patch <file.patch>            from a published patch: gives the identical program for Windows
Checks: no private detail and no Japanese text in the files of the repository and of the release. Needs numpy for the first form."""
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply  # noqa: E402
import game  # noqa: E402

ROOT = game.ROOT
sys.path.insert(0, str(ROOT / "installer"))
import build_patcher  # noqa: E402

JAPANESE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")
PRIVATE = [r"\b[a-z]:[\\/]+users[\\/]", r"/[a-z]/users/", r"AppData[\\/]+Local", r"\b[\w.+-]{2,}@[\w-]{2,}(\.[\w-]+)*\.[a-z]{2,}\b"]
ALLOWED = re.compile(r"(?i)noreply@")


def private():
    found = list(PRIVATE)
    for name in ("COMPUTERNAME", "USERPROFILE"):
        value = os.environ.get(name, "")
        if len(value) > 2:
            found += [re.escape(value), re.escape(value.replace("\\", "/"))]
    found += [re.escape(str(ROOT)), re.escape(ROOT.as_posix())]
    return re.compile("(?i)" + "|".join(f"(?:{x})" for x in found))


def look(name, b, rx):
    """Private details and Japanese text in a file; private details also inside programs and in the unpacked patch"""
    if b.startswith(apply.MAGIC):
        p, more = b.index(b"\n", len(apply.MAGIC)) + 1, []
        for _ in range(3):
            n, = struct.unpack_from("<I", b, p)
            more.append(zlib.decompress(b[p + 4:p + 4 + n], -15))
            p += 4 + n
        return [f"{name}: {m[0]}" for m in rx.finditer(b"\n".join(re.findall(rb"[\x20-\x7e]{6,}", more[1])).decode("ascii"))]
    japanese = b"\0" not in b[:4096] and JAPANESE.search(b.decode("utf-8", "replace"))
    return ([f"{name}: Japanese text"] if japanese else []) + details(name, b, rx)


def details(name, b, rx):
    texts = [b.decode("utf-8", "replace")] if b"\0" not in b[:4096] else [
        b"\n".join(re.findall(rb"[\x20-\x7e]{4,}", b)).decode("ascii"),
        "\n".join(m.decode("utf-16-le") for m in re.findall(rb"(?:[\x20-\x7e]\0){4,}", b))]
    return [f"{name}: {m[0]}" for t in texts for m in rx.finditer(t) if not ALLOWED.search(m[0])]


def main():
    rx, bad = private(), []
    assert look("control", ("path C:" + "\\Users\\x").encode(), rx) and look("control", "\u30d3".encode(), rx)      # positive controls
    if (ROOT / ".git").exists():
        names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, check=True)
        for name in filter(None, names.stdout.decode().split("\0")):
            bad += look(name, (ROOT / name).read_bytes(), rx)
    else:
        print("no git repository: the files of the repository are not checked")
    if bad:
        raise SystemExit("private details or Japanese text:\n  " + "\n  ".join(bad[:40]))
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    (dist / "SHA256SUMS").write_text("not finished\n")
    stem = f"{game.SHORT}-{game.VERSION}"
    patch, common = dist / f"{stem}.patch", []
    if sys.argv[1] == "--patch":
        if Path(sys.argv[2]).resolve() != patch.resolve():
            shutil.copy(sys.argv[2], patch)
    else:
        subprocess.run([sys.executable, "-I", "-X", "utf8", str(Path(__file__).with_name("patch.py")), sys.argv[1], str(patch)], check=True)
        common = [dist / f"{stem}{e}" for e in (".xdelta", ".ppf", ".bps")]
        subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("common_patches.py")), str(game.TRACK1),
                        str(Path(sys.argv[1]) / game.TRACK1.name), str(dist / stem), f"{game.TITLE} {game.VERSION}"], check=True)
    exe = dist / f"{stem}.exe"
    build_patcher.build(patch, exe)
    files = [exe, patch, *common]
    for source, name in ((Path(__file__).with_name("apply.py"), "apply.py"), (ROOT / "LICENSE.md", "LICENSE.md"), (ROOT / "docs" / "third_party.md", "THIRD-PARTY.txt")):
        shutil.copyfile(source, dist / name)
        files.append(dist / name)
    for f in files:
        bad += look(f.name, f.read_bytes(), rx)
    if bad:
        raise SystemExit("private details or Japanese text:\n  " + "\n  ".join(bad[:40]))
    sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files)
    (dist / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
    print(sums, end="")


if __name__ == "__main__":
    main()
