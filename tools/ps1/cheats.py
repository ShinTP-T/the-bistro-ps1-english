"""Cheat codes of a game: one source file with our own facts, from it every format that players use, a public page, ports to other versions and a test plan.

usage: cheats.py write <cheats.txt> <new folder> [all]     every format for every version of the game; only codes marked as tested ("all": the others, too)
       cheats.py page <cheats.txt> <cheats.md>             the public page (only tested codes)
       cheats.py plan <cheats.txt> <version> <folder> <plan name> <state> <steps ...>
                                                           a plan for tour.py / walk.py: the steps without a code, then with each code, picture and memory at the end
       cheats.py check <cheats.txt> <version> <folder of runs>     did the memory hold the values at the end of these runs, and was it different without the code?
       cheats.py port <cheats.txt> <version A> <program A> <version B> <program B>     the missing lines of version B (port.py)
       cheats.py compare <cheats.txt> <version> <original> <our build> [name of the program]    does our build have something else at an address of a code?
                                                           both are programs, or both images of track 1 and the name says which file

Source file, UTF-8, "#" = remark:
  game: <title>
  version: <key> <serial> <name of the edition>          key: a letter or number
  guard: <key> <address> <bytes> <value>                 this must hold whenever a code of the version runs (one program of several in the same memory)
  tested: <emulator and version, as the page may say it>
  [Name of the code]                                     English, ASCII, no brackets, "=" or "#"
  about: <one sentence for players>                      for the page and the descriptions
  use: hold | once                                       once: switch it on, then off again (it would block the game otherwise)
  tested: <keys of the versions in which it was tested, original and English build>
  source: <who published the same address, if somebody did: author and page, no link to places that offer games>
  <keys> <address> <bytes 1, 2 or 4> <value> [x<count> +<step in hex>] [if <address> <bytes 1 or 2> = | ! | < | > <value> [+<step in hex>]]
Values are decimal or 0x..., addresses hexadecimal. A line without "x" is written once; "x35 +3C" writes 35 places that are 3C apart;
"x10 +13D8 if 8012B2FC 2 < 0x8000 +13D8" writes ten places, each only if its own condition holds.

Codes: 80 = 16 bits, 30 = 8 bits, 50 = repeat (count, step), D0-D3 / E0-E3 = the next line only if equal, different, less, greater (16 / 8 bits, no sign).
What all devices and emulators do in the same way, and only that, is written: a condition stands before every single line (some skip one line, some the whole
command), never before another condition or a 50; steps stay below 80 (PCSX reads them with a sign); a line with a guard AND an own condition is refused.
Formats, each read in the source or the manual of the program (2026-12-22): see FORMATS. Every writer has a reader, the test compares them."""
import hashlib
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))                       # port.py and disc.py, imported where they are needed

OPS = {"=": 0, "!": 1, "<": 2, ">": 3}
FORMATS = {
    "gameshark": "GameShark, Action Replay, Pro Action Replay: lines to type in",
    "duckstation": "DuckStation (cheats folder, <serial>.cht; source: src/core/cheats.cpp)",
    "pcsxr": "Pcsxr and stand-alone PCSX-ReARMed (.cht with [name]; source: libpcsxcore/cheat.c)",
    "retroarch": "RetroArch (.cht of numbered entries; source: cheat_manager.c, cores PCSX-ReARMed and Beetle PSX: retro_cheat_set)",
    "epsxe": "ePSXe (cheats folder, <SLPS_xxx.xx>.txt with #name)",
    "mednafen": "Mednafen (section for cheats/psx.cht; source: mempatcher.cpp)",
    "redux": "PCSX-Redux (Lua script: this emulator has no cheat list)",
}


class Bad(ValueError):
    pass


def number(s):
    return int(s, 0)


def read(text):
    """Source text -> {"game", "versions": {key: (serial, edition)}, "guards": {key: (address, size, value)}, "tested", "codes": [...]}"""
    g = {"game": "", "versions": {}, "guards": {}, "tested": "", "codes": []}
    code = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#")[0].strip()
        if not line:
            continue
        try:
            head = re.fullmatch(r"\[([^\[\]=\\;]+)\]", line)
            word, _, rest = line.partition(":")
            rest = rest.strip()
            if head:
                name = head[1].strip()
                if not name.isascii() or any(c["name"] == name for c in g["codes"]):
                    raise Bad("name not ASCII, or used twice")
                code = {"name": name, "about": "", "use": "hold", "tested": "", "source": "", "lines": []}
                g["codes"].append(code)
            elif word == "game":
                g["game"] = rest
            elif word == "version":
                key, serial, edition = rest.split(None, 2)
                g["versions"][key] = serial, edition
            elif word == "guard":
                key, a, size, v = rest.split()
                g["guards"][key] = int(a, 16), int(size), number(v)
            elif word == "tested" and code is None:
                g["tested"] = rest
            elif word in ("about", "use", "tested", "source") and code is not None:
                if word == "use" and rest not in ("hold", "once"):
                    raise Bad("use: hold or once")
                code[word] = rest
            elif code is not None:
                code["lines"].append(parse_line(line, g["versions"]))
            else:
                raise Bad("not understood")
        except (ValueError, TypeError) as e:
            raise Bad(f"line {n}: {e}: {raw.strip()[:80]}") from None
    return g


def parse_line(line, versions):
    m = re.fullmatch(r"(\S+)\s+([0-9A-Fa-f]{8})\s+([124])\s+(\S+)(?:\s+x(\d+)\s+\+([0-9A-Fa-f]+))?(?:\s+if\s+([0-9A-Fa-f]{8})\s+([12])\s+([=!<>])\s+(\S+)(?:\s+\+([0-9A-Fa-f]+))?)?", line)
    if not m:
        raise Bad("not a line of a code")
    keys, a, size, value = m[1], int(m[2], 16), int(m[3]), number(m[4])
    if set(keys) - set(versions):
        raise Bad("unknown version")
    if a % (2 if size > 1 else 1) or not 0x80000000 <= a < 0x80200000 or not 0 <= value < 1 << 8 * size:
        raise Bad("address odd or outside of the memory, or value too large")
    count, step = int(m[5] or 1), int(m[6] or "0", 16)
    cond = (int(m[7], 16), int(m[8]), m[9], number(m[10]), int(m[11] or "0", 16)) if m[7] else None
    if not 1 <= count <= 255 or a + step * (count - 1) + size > 0x80200000 or (size > 1 and step % 2):
        raise Bad("count or step")
    if cond and (cond[1] == 2 and cond[0] % 2 or not 0 <= cond[3] < 1 << 8 * cond[1]):
        raise Bad("condition")
    return {"keys": keys, "address": a, "size": size, "value": value, "count": count, "step": step, "if": cond}


def writes(line):
    """The single 8 or 16 bit writes of a line: [(address, bytes, value, how far the address of its condition has moved)]"""
    out = []
    for i in range(line["count"]):
        a = line["address"] + i * line["step"]
        moved = i * line["if"][4] if line["if"] else 0
        out += [(a, 1, line["value"], moved)] if line["size"] == 1 else [(a + 2 * k, 2, line["value"] >> 16 * k & 0xFFFF, moved) for k in range(line["size"] // 2)]
    return out


def lines_of(code, key, guard=None):
    """GameShark lines of a code for a version: [(first word, second word)]"""
    out = []
    for line in code["lines"]:
        if key not in line["keys"]:
            continue
        if guard and line["if"]:
            raise Bad(f'{code["name"]}: guard and condition together; no device understands two conditions in the same way')
        cond = line["if"] or (guard and (guard[0], guard[1], "=", guard[2], 0))
        low = 0xFFFFFF
        if line["count"] > 2 and not cond and line["step"] < 0x80:
            parts = [(line["address"], 1, line["value"])] if line["size"] == 1 else [(line["address"] + 2 * k, 2, line["value"] >> 16 * k & 0xFFFF) for k in range(line["size"] // 2)]
            for a, size, v in parts:
                out += [(0x50000000 | line["count"] << 8 | line["step"], 0), ((0x30 if size == 1 else 0x80) << 24 | a & low, v)]
            continue
        for a, size, v, moved in writes(line):
            if cond:
                out.append((((0xD0 if cond[1] == 2 else 0xE0) + OPS[cond[2]]) << 24 | cond[0] + moved & low, cond[3]))
            out.append(((0x30 if size == 1 else 0x80) << 24 | a & low, v))
    return out


def run(lines, memory):
    """What a cheat device does with these lines once a frame; memory: bytearray of 2 MB"""
    i = 0

    def put(kind, a, v):
        memory[a] = v & 255
        if kind == 0x80:
            memory[a + 1] = v >> 8 & 255
    while i < len(lines):
        a, v = lines[i]
        kind, at = a >> 24, a & 0x1FFFFF
        if kind in (0x80, 0x30):
            put(kind, at, v)
        elif kind == 0x50:
            b, w = lines[i + 1]
            for k in range(a >> 8 & 255):
                put(b >> 24, (b & 0x1FFFFF) + k * (a & 255), w + k * v)
            i += 1
        elif kind >> 4 in (0xD, 0xE) and kind & 15 < 4:
            have = memory[at] | (memory[at + 1] << 8 if kind >> 4 == 0xD else 0)
            if not (have == v, have != v, have < v, have > v)[kind & 15]:
                i += 1
        else:
            raise Bad(f"code {kind:02X}")
        i += 1


def text(lines, join=" ", between="\n"):
    return between.join(f"{a:08X}{join}{v:04X}" for a, v in lines)


# ---- the formats: writers take [(name, about, use, lines)], readers give [(name, lines)] back
def pairs(block):
    return [(int(a, 16), int(v, 16)) for a, v in re.findall(r"^([0-9A-Fa-f]{8}) ([0-9A-Fa-f]{4})\s*$", block, re.M)]


def w_gameshark(codes, **_):
    return "\n\n".join(f"{name}\n{text(lines)}" for name, _, _, lines in codes) + "\n"


def r_gameshark(s):
    return [(b.split("\n")[0], pairs(b)) for b in s.strip().split("\n\n")]


def w_duckstation(codes, **_):
    # Activation: EndFrame = every frame while switched on; Manual = once by a button of the emulator
    return "\n\n".join(f"[{name}]\nType = Gameshark\nActivation = {'EndFrame' if use == 'hold' else 'Manual'}\nDescription = {about.replace('#', '').replace(';', ',')}\n{text(lines)}"
                       for name, about, use, lines in codes) + "\n"


def r_duckstation(s):
    out = []
    for m in re.finditer(r"^\[(.+)\]\n((?:(?!\[).*\n?)*)", s, re.M):
        if "Type = Gameshark\n" not in m[2] or not re.search(r"^Activation = (EndFrame|Manual)$", m[2], re.M):
            raise Bad("DuckStation: Type or Activation missing")
        out.append((m[1], pairs(m[2])))
    return out


def w_pcsxr(codes, **_):
    return "\n".join(f"[{name}]\n{text(lines)}\n" for name, _, _, lines in codes)          # [*name] would be switched on at once


def r_pcsxr(s):
    return [(m[1].lstrip("*"), pairs(m[2])) for m in re.finditer(r"^\[(.+)\]\n((?:(?!\[).*\n?)*)", s, re.M)]


def w_retroarch(codes, **_):
    out = [f"cheats = {len(codes)}"]
    for i, (name, _, _, lines) in enumerate(codes):
        out += ["", f'cheat{i}_desc = "{name}"', f'cheat{i}_code = "{text(lines, "+", "+")}"', f"cheat{i}_enable = false"]
    return "\n".join(out) + "\n"


def r_retroarch(s):
    d = dict(re.findall(r'^(\w+) = "?(.*?)"?$', s, re.M))
    out = []
    for i in range(int(d["cheats"])):
        w = re.findall(r"[0-9A-Fa-f]+", d[f"cheat{i}_code"])                                # as both cores split it: at everything that is not a hex digit
        out.append((d[f"cheat{i}_desc"], [(int(a, 16), int(v, 16)) for a, v in zip(w[::2], w[1::2])]))
    return out


def w_epsxe(codes, **_):
    return "".join(f"#{name}\n{text(lines)}\n" for name, _, _, lines in codes)


def r_epsxe(s):
    return [(b.split("\n")[0], pairs(b)) for b in s.split("#")[1:]]


def w_mednafen(codes, md5="0" * 32, title="", **_):
    """Every write is an entry of its own (type R: written before each vertical blank), and the line after it holds its conditions; I = switched off"""
    out = [f"[{md5}] {title}"]
    for name, _, _, lines in codes:
        single, cond, i = [], "", 0
        while i < len(lines):
            a, v = lines[i]
            kind, at = a >> 24, a & 0x1FFFFF
            if kind == 0x50:
                b, w = lines[i + 1]
                single += [(b >> 24, (b & 0x1FFFFF) + k * (a & 255), w + k * v, "") for k in range(a >> 8 & 255)]
                i += 1
            elif kind >> 4 in (0xD, 0xE):
                cond = f"{2 if kind >> 4 == 0xD else 1} L 0x{at:08x} {('==', '!=', '<', '>')[kind & 15]} 0x{v:x}"
                i += 1
                continue
            else:
                single.append((kind, at, v, cond))
            cond = ""
            i += 1
        for k, (kind, at, v, c) in enumerate(single, 1):
            size = 1 if kind == 0x30 else 2
            out += [f"R I {size} L 0 {at:08x} {v:0{2 * size}x} {name}" + (f" ({k} of {len(single)})" if len(single) > 1 else ""), c]
    return "\n".join(out) + "\n"


def r_mednafen(s):
    """[(name, single writes)] with conditions as lines of D and E codes"""
    rows, out = s.split("\n")[1:], []
    for line, cond in zip(rows[::2], rows[1::2]):
        m = re.fullmatch(r"R I ([12]) L 0 ([0-9a-f]{8}) ([0-9a-f]+) (.*?)(?: \(\d+ of \d+\))?", line)
        if not out or out[-1][0] != m[4]:
            out.append((m[4], []))
        if cond:
            c = re.fullmatch(r"([12]) L 0x([0-9a-f]{8}) (==|!=|<|>) 0x([0-9a-f]+)", cond)
            out[-1][1].append((((0xD0 if c[1] == "2" else 0xE0) + ("==", "!=", "<", ">").index(c[3])) << 24 | int(c[2], 16), int(c[4], 16)))
        out[-1][1].append(((0x30 if m[1] == "1" else 0x80) << 24 | int(m[2], 16), int(m[3], 16)))
    return out


REDUX = """-- Cheat codes for PCSX-Redux: File > Open Lua Console or the start option -dofile <this file>. Set a code to true to switch it on.
%s
cheats = {
%s}
cheatlistener = PCSX.Events.createEventListener('GPU::Vsync', function()
    local m = PCSX.getMemPtr()
    local function put(kind, at, v)
        m[at] = v %% 256
        if kind == 0x80 then m[at + 1] = math.floor(v / 256) %% 256 end
    end
    for _, c in ipairs(cheats) do
        local i = c.on and 1 or #c + 1
        while i <= #c do
            local kind, at, v = math.floor(c[i][1] / 0x1000000), c[i][1] %% 0x200000, c[i][2]
            if kind == 0x50 then
                local n = c[i + 1]
                for k = 0, math.floor(at / 256) %% 256 - 1 do put(math.floor(n[1] / 0x1000000), n[1] %% 0x200000 + k * (at %% 256), n[2] + k * v) end
                i = i + 1
            elseif kind >= 0xD0 then
                local have, how = kind >= 0xE0 and m[at] or m[at] + 256 * m[at + 1], kind %% 16
                if not (how == 0 and have == v or how == 1 and have ~= v or how == 2 and have < v or how == 3 and have > v) then i = i + 1 end
            else put(kind, at, v) end
            i = i + 1
        end
    end
end)
"""


def w_redux(codes, title="", **_):
    rows = "".join(f"    {{ name = '{name.replace(chr(39), '')}', on = false,\n      " + ", ".join(f"{{ 0x{a:08X}, 0x{v:04X} }}" for a, v in lines) + " },\n" for name, _, _, lines in codes)
    return REDUX % (f"-- {title}", rows)


def r_redux(s):
    return [(m[1], [(int(a, 16), int(v, 16)) for a, v in re.findall(r"\{ 0x(\w{8}), 0x(\w{4}) \}", m[2])]) for m in re.finditer(r"\{ name = '(.*?)', on = false,\n(.*?) \},\n", s)]


def file_name(kind, serial, title):
    disc = f"{serial[:4]}_{serial[5:8]}.{serial[8:]}"                                          # SLPS-00782 -> SLPS_007.82
    plain = re.sub(r"[^\w &,-]", "", title)
    return {"gameshark": f"gameshark/{serial}.txt", "duckstation": f"duckstation/{serial}.cht", "pcsxr": f"pcsxr/{serial}.cht", "epsxe": f"epsxe/{disc}.txt",
            "retroarch": f"retroarch/{plain} ({serial}).cht", "mednafen": f"mednafen/{serial}.cht", "redux": f"pcsx-redux/{serial}.lua"}[kind]


def codes_of(g, key, all_of_them=False):
    out = []
    for c in g["codes"]:
        lines = lines_of(c, key, g["guards"].get(key[0]))
        if lines and (all_of_them or key in c["tested"]):
            out.append((c["name"], c["about"], c["use"], lines))
    return out


def layout_md5(cue):
    """Mednafen's name for a disc: MD5 of its table of contents (CalcDiscsLayoutMD5 in mednafen.cpp): first and last track, lead-out, then start and data bit of each"""
    folder, at, tracks, size, mode = Path(cue).parent, 0, [], 0, ""
    for line in Path(cue).read_text(encoding="utf-8").splitlines():
        w = line.split()
        if w[:1] == ["FILE"]:
            at += size
            size = (folder / line.split('"')[1]).stat().st_size // 2352
        elif w[:1] == ["TRACK"]:
            mode = w[2]
        elif w[:2] == ["INDEX", "01"]:
            m, s, f = map(int, w[2].split(":"))
            tracks.append((at + (m * 60 + s) * 75 + f, 0 if mode == "AUDIO" else 4))
    return hashlib.md5(struct.pack(f"<{3 + 2 * len(tracks)}I", 1, len(tracks), at + size, *[x for t in tracks for x in t])).hexdigest()


def write(g, folder, all_of_them=False, md5s=None):
    """Several versions with the same serial (three programs on one disc) go into the same file"""
    found = {}
    for key, (serial, _) in g["versions"].items():
        for c in codes_of(g, key, all_of_them):
            found.setdefault(serial, []).append(c)
    made = []
    for serial, codes in found.items():
        names = [c[0] for c in codes]
        if len(set(names)) < len(names):                                  # the same code for several programs of a disc: one code, all lines
            merged = {}
            for name, about, use, lines in codes:
                merged.setdefault(name, (about, use, []))[2].extend(lines)
            codes = [(name, *rest) for name, rest in merged.items()]
        for kind in FORMATS:
            if kind == "mednafen" and serial not in (md5s or {}):
                continue                                                  # without the sum of the disc Mednafen would never find the section
            p = Path(folder) / file_name(kind, serial, g["game"])
            p.parent.mkdir(parents=True, exist_ok=True)
            s = globals()["w_" + kind](codes, title=g["game"], md5=(md5s or {}).get(serial))
            p.write_text(s, encoding="utf-8", newline="\r\n" if kind == "epsxe" else "\n")
            made.append(p)
    return made


def page(g):
    """docs/cheats.md: only what was tested, in the formal style of the public pages"""
    out = [f"# Cheat codes for {g['game']}", "",
           "The codes on this page change values in the memory of the running game. They were found in the program of the game by this project"
           " and can be used with the Japanese original and with the English edition alike.", "",
           f"> Every code was tested in the original and in the English edition with {g['tested']}. The codes were **not** tested on a console or with a cheat device.", "",
           "## Before use", "",
           "- The game should be saved first, and a copy of the memory card file should be kept in another folder. A saved game that contains changed values cannot be repaired.",
           "- Only the codes that are needed should be switched on, one after another. After use they should be switched off, and the game should be saved under a new entry.",
           "- A code works only with the edition whose serial number stands above it. The serial number is printed on the disc.",
           "- Codes marked \"once\" are switched on for a moment and then switched off again.", "", "## Codes", "", "| Code | Effect | Use |", "|---|---|---|"]
    shown = [c for c in g["codes"] if c["tested"]]
    out += [f"| {c['name']} | {c['about']} | {'permanently' if c['use'] == 'hold' else 'once'} |" for c in shown]
    known = [c for c in shown if c["source"]]
    if known:
        out += ["", "The addresses of the following codes had been published before and were confirmed by this project:", "", *(f"- {c['name']}: {c['source']}" for c in known)]
    serials = {}
    for key, (serial, edition) in g["versions"].items():
        serials.setdefault((serial, edition), []).append(key)
    for (serial, edition), keys in serials.items():
        out += ["", f"## {serial} ({edition})"]
        for c in shown:
            lines = [x for k in keys if k in c["tested"] for x in lines_of(c, k, g["guards"].get(k))]
            if lines:
                out += ["", f"**{c['name']}**", "", "```text", text(lines), "```"]
    out += ["", "## Files for emulators", "", "The folder [cheats](cheats) contains the same codes as ready-made files.", "", "| Folder | Program |", "|---|---|",
            *(f"| `{file_name(k, 'SLPS-00000', '').split('/')[0]}` | {v.split(' (')[0].split(':')[0]} |" for k, v in FORMATS.items()), "",
            "The files follow the published formats of these programs; the form for ePSXe is known only from guides by players. Only the programs that are named at the top of this page were used for the tests.", ""]
    return "\n".join(out)


def plan(g, key, state, steps, folder, name):
    """Routes: plain (without a code), then one for each code; each ends with a picture and a copy of the memory"""
    folder = Path(folder)
    out = [f"# from {state}", f"plain: {steps} ! %"]
    for i, (n, _, use, lines) in enumerate(codes_of(g, key, True)):
        (folder / f"{name}_{key}_{i}.txt").write_text(n + "\n" + text(lines) + "\n", encoding="utf-8", newline="\n")
        out.append(f"c{i}: ={name}_{key}_{i}.txt {steps} ! %")
    (folder / f"{name}.plan").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def check(g, key, folder):
    """[(name, changed by the code, holds at the end)] from the memory copies of a plan"""
    plain, out = bytearray(next(Path(folder).glob("r_plain/*.ram")).read_bytes()), []
    for i, (n, _, _, lines) in enumerate(codes_of(g, key, True)):
        ram = next(iter(Path(folder).glob(f"r_c{i}/*.ram")), None)
        if ram is None:
            out.append((n, None, None))
            continue
        ram, again, control = bytearray(ram.read_bytes()), None, bytearray(plain)
        again = bytearray(ram)
        run(lines, again)
        run(lines, control)
        out.append((n, control != plain, again == ram))
    return out


def port_lines(g, a, program_a, b, program_b):
    import port
    p = port.Port(Path(program_a).read_bytes(), Path(program_b).read_bytes())
    for c in g["codes"]:
        for line in c["lines"]:
            if a not in line["keys"] or b in line["keys"]:
                continue
            spots = [line["address"]] + ([line["if"][0]] if line["if"] else [])
            new = []
            for x in spots:
                y, sure = p.find(x)[:2]
                if not y:                                                 # a field of a table: from the nearest known address before it
                    y, sure = next(((q[0] + d, f"{d:X} behind {x - d:X}") for d in range(1, 65) for q in [p.find(x - d)] if q[0]), (None, "no place: look by hand"))
                new.append((y, sure))
            if all(y for y, _ in new):                                    # the finished line for the source file
                q = line["if"]
                print(f"[{c['name']}] {b} {new[0][0]:08X} {line['size']} 0x{line['value']:X}" + (f" x{line['count']} +{line['step']:X}" if line["count"] > 1 else "")
                      + (f" if {new[1][0]:08X} {q[1]} {q[2]} 0x{q[3]:X} +{q[4]:X}" if q else ""))
            print("    # " + "; ".join(f"{x:08X} -> {y:08X} ({s})" if y else f"{x:08X}: {s}" for x, (y, s) in zip(spots, new)))


def program(path, name):
    """The bytes of a program: a file, or its name inside the first track of a disc image"""
    path = Path(path)
    if path.suffix.lower() not in (".bin", ".img"):
        return path.read_bytes()
    import disc
    d = disc.Disc(path)
    return d.read(next(n for n in d.files if n.upper().split("/")[-1] == name.upper()))


def compare(g, key, original, build, name=""):
    """Codes that touch what our patch changed or moved: [(name, address)]. Memory behind the program (variables without start value) cannot be compared here."""
    x, y, out = program(original, name), program(build, name), []
    base, size = struct.unpack_from("<II", x, 24)
    base_y, size_y = struct.unpack_from("<II", y, 24)
    for c in g["codes"]:
        for line in c["lines"]:
            if key in line["keys"]:
                for a, n in [w[:2] for w in writes(line)] + [(line["if"][0] + w[3], line["if"][1]) for w in writes(line) if line["if"]]:
                    i, j = a - base + 2048, a - base_y + 2048
                    if (i < size + 2048) != (j < size_y + 2048) or i < size + 2048 and x[i:i + n] != y[j:j + n]:
                        out.append((c["name"], a))
    return out, (base, base + size), (base_y, base_y + size_y)


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        raise SystemExit(__doc__)
    g = read(Path(a[1]).read_text(encoding="utf-8"))
    if a[0] == "write":
        md5s = {}
        for x in a[3:]:
            if "=" in x:
                serial, cue = x.split("=", 1)                              # <serial>=<cue>: adds Mednafen's section, which needs the sum of the disc
                md5s[serial] = layout_md5(cue)
        for p in write(g, a[2], "all" in a[3:], md5s):
            print(p)
    elif a[0] == "page":
        Path(a[2]).write_text(page(g), encoding="utf-8", newline="\n")
    elif a[0] == "plan":
        plan(g, a[2], a[5], " ".join(a[6:]), a[3], a[4])
    elif a[0] == "check":
        for n, changes, holds in check(g, a[2], a[3]):
            print(f"{n}: " + ("no memory copy: not in this plan, or the run stopped early" if changes is None else f"{'changes values' if changes else 'the value was there already: no proof'}, {'holds' if holds else 'NOT HELD at the end'}"))
    elif a[0] == "port":
        port_lines(g, *a[2:6])
    elif a[0] == "compare":
        hits, x, y = compare(g, *a[2:6])
        print(f"original {x[0]:08X}-{x[1]:08X}, build {y[0]:08X}-{y[1]:08X}")
        for n, at in hits:
            print(f"WARNING [{n}] {at:08X}: our build has something else there")
        print(f"{len(hits)} conflicts")


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    main()
