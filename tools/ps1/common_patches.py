"""Patches in the common formats xdelta (VCDIFF), PPF 3.0 and BPS for track 1, made and tested with the programs that players use.

usage: common_patches.py <original track 1> <new track 1> <output, without ending> <description, up to 50 letters>
Needs xdelta3, Flips and a copy of RomPatcher.js with node (folder named by the variable PATCH_TOOLS); every patch is applied again by two different programs where two exist.
These formats store the changed bytes themselves, so they also contain packed parts of changed files of the game; patch.py does not."""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

TOOLS = Path(os.environ.get("PATCH_TOOLS", "patchers"))
XDELTA, FLIPS, ROMPATCHER = TOOLS / "xdelta3/xdelta3-3.0.11-x86_64.exe", TOOLS / "flips/flips.exe", TOOLS / "RomPatcher.js/rom-patcher-js"
NODE = """const p = process.argv.slice(1), f = require('fs');
const R = require(p[0] + '/RomPatcher.js'); const B = globalThis.BinFile || require(p[0] + '/modules/BinFile.js');
const out = R.applyPatch(new B(p[1]), R.parsePatchFile(new B(p[2])), {requireValidation: false, outputSuffix: false});
f.writeFileSync(p[3], out._u8array);"""
CHECK, GAP = 0x9320, 8                                           # place of the PPF check block in a raw image; short equal runs join two records


def ppf(old, new, about):
    if len(old) != len(new):
        raise SystemExit("PPF needs images of the same size")
    at = np.flatnonzero(old != new)
    cut = np.flatnonzero(np.diff(at) > GAP)
    starts, ends = at[np.r_[0, cut + 1]], at[np.r_[cut, len(at) - 1]] + 1
    raw, out = new.tobytes(), [b"PPF30\x02" + about.encode("ascii").ljust(50)[:50] + bytes((0, 1, 0, 0)) + old[CHECK:CHECK + 1024].tobytes()]
    for s, e in zip(starts.tolist(), ends.tolist()):
        for p in range(s, e, 255):
            part = raw[p:min(p + 255, e)]
            out.append(struct.pack("<QB", p, len(part)) + part)
    return b"".join(out)


def run(*cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"{Path(str(cmd[0])).name} failed: {(p.stdout + p.stderr)[-600:]}")


def sha(path):
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def main():
    old, new, stem, about = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), sys.argv[4]
    x, p, b = (stem.with_name(stem.name + e) for e in (".xdelta", ".ppf", ".bps"))
    stem.parent.mkdir(parents=True, exist_ok=True)
    run(XDELTA, "-e", "-f", "-9", "-S", "none", "-A=", "-B", 1 << 28, "-s", old, new, x)      # no secondary packing, no file names inside
    p.write_bytes(ppf(np.fromfile(old, "u1"), np.fromfile(new, "u1"), about))
    run(FLIPS, "--create", "--bps-delta", old, new, b)
    want = sha(new)
    with tempfile.TemporaryDirectory(dir=stem.parent, ignore_cleanup_errors=True) as folder:
        t = Path(folder)
        tests = [(x, "xdelta3", (XDELTA, "-d", "-f", "-s", old, x, t / "1.bin")), (b, "Flips", (FLIPS, "--apply", b, old, t / "2.bin"))]
        tests += [(f, "RomPatcher.js", ("node", "-e", NODE, ROMPATCHER.as_posix(), old, f, t / f"{i}.bin")) for i, f in enumerate((x, p, b), 3)]
        for f, name, cmd in tests:
            run(*cmd)
            if sha(cmd[-1]) != want:
                raise SystemExit(f"{f.name}: {name} gives another image")
            print(f"{f.name}: {f.stat().st_size:,} bytes, right with {name}")
    print("SHA-1 of track 1: original", sha(old), "English", want)


if __name__ == "__main__":
    main()
