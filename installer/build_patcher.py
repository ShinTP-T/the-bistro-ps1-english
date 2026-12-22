"""Compile the Windows patcher with the C# compiler that is part of Windows (.NET Framework 4.x, csc.exe). The patch file is embedded.

usage: python -I installer/build_patcher.py <patch file> <out.exe>"""
import hashlib
import re
import struct
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools" / "ps1"))
import game  # noqa: E402

FW = next((d for d in (Path(r"C:\Windows\Microsoft.NET") / x / "v4.0.30319" for x in ("Framework64", "Framework")) if (d / "csc.exe").exists()), None)
REFS = ["System.dll", "System.Core.dll", "System.Web.Extensions.dll", "System.IO.Compression.dll", "System.IO.Compression.FileSystem.dll", "System.Xaml.dll",
        "WPF/PresentationCore.dll", "WPF/PresentationFramework.dll", "WPF/WindowsBase.dll", "WPF/UIAutomationTypes.dll"]


def build(patch, out):
    if FW is None:
        raise SystemExit("The C# compiler of the .NET Framework 4 (csc.exe) was not found.")
    if not re.fullmatch(r"\d+\.\d+\.\d+", game.VERSION):                    # Windows does not start a program with any other form
        raise SystemExit(f"game.VERSION = {game.VERSION!r}: three numbers are needed, for example 1.0.0")
    out.parent.mkdir(parents=True, exist_ok=True)
    title = f"{game.TITLE} - English Edition"
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "App.cs").write_text("namespace EnglishPatch { static class App { public const string Title = \"%s\"; public const string Version = \"%s.0\"; } }\n"
                                   % (title.replace("\\", "\\\\").replace('"', '\\"'), game.VERSION), encoding="utf-8")
        xml = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")  # noqa: E731
        (td / "app.manifest").write_text((HERE / "patcher.manifest").read_text(encoding="utf-8").replace("{SLUG}", game.REPO)
                                         .replace("{TITLE}", xml(title)).replace("{VERSION}", game.VERSION + ".0"), encoding="utf-8")
        exe = td / "Patcher.exe"
        r = subprocess.run([str(FW / "csc.exe"), "/nologo", "/optimize+", "/warnaserror+", "/platform:anycpu", "/target:winexe", "/debug-",
                            f"/out:{exe}", f"/win32manifest:{td / 'app.manifest'}", f"/resource:{patch},patch", f"/resource:{HERE / 'window.xaml'},window"]
                           + [f"/r:{FW / x}" for x in REFS] + [str(td / "App.cs"), *(str(HERE / n) for n in ("patcher.cs", "images.cs", "archive.cs", "window.cs"))], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("csc failed:\n" + r.stdout + r.stderr)
        out.write_bytes(reproducible(exe.read_bytes()))


def reproducible(b):
    """The compiler stamps the build time into the head of the file and a random module id into the metadata. Both are replaced with values
    derived from the rest, so that the same sources always give the same program."""
    b = bytearray(b)
    struct.pack_into("<I", b, struct.unpack_from("<I", b, 0x3C)[0] + 8, 0)
    for m in re.finditer(rb"<PrivateImplementationDetails>\{([0-9A-F-]{36})\}", bytes(b)):       # the same id as text, in the name of the class for constant tables
        b[m.start(1):m.end(1)] = b"00000000-0000-0000-0000-000000000000"
    root = b.index(b"BSJB\1\0\1\0")                               # metadata: version text, then the list of streams
    p = root + 16 + struct.unpack_from("<I", b, root + 12)[0]
    count, p = struct.unpack_from("<H", b, p + 2)[0], p + 4
    for _ in range(count):
        at, size = struct.unpack_from("<II", b, p)
        name = bytes(b[p + 8:b.index(b"\0", p + 8)])
        if name == b"#GUID":
            if size != 16:
                raise SystemExit("reproducible: more than one id")
            b[root + at:root + at + 16] = bytes(16)
            b[root + at:root + at + 16] = uuid.UUID(bytes=hashlib.sha256(bytes(b)).digest()[:16], version=4).bytes_le
            return bytes(b)
        p += 8 + (len(name) + 4) // 4 * 4
    raise SystemExit("reproducible: no id found")


if __name__ == "__main__":
    target = Path(sys.argv[2])
    build(Path(sys.argv[1]).resolve(), target)
    first = target.read_bytes()
    build(Path(sys.argv[1]).resolve(), target)
    if target.read_bytes() != first:
        raise SystemExit("two builds of the same sources differ")
