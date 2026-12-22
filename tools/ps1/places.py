"""Where the programs lie that the tools call. Every computer names them itself: a variable of the environment, or one line NAME=path in the private file
.git/info/tools.txt of the project (kit.py new copies it from the kit's .git/info/tools.txt). Names: REDUX, GHIDRA, GHIDRA_PSX, CHDMAN, SEVENZIP, PATCH_TOOLS, JPSXDEC (the .jar)."""
import os
from pathlib import Path


def place(name, needed=True):
    f = Path(__file__).resolve().parents[2] / ".git/info/tools.txt"
    known = dict(x.split("=", 1) for x in f.read_text(encoding="utf-8").splitlines() if "=" in x) if f.exists() else {}
    value = os.environ.get(name) or known.get(name, "").strip()
    if not value and needed:
        raise SystemExit(f"{name} is not known: name it in .git/info/tools.txt ({name}=path) or as a variable")
    return Path(value) if value else None
