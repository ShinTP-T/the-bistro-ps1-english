"""Reading a PlayStation program: disassembly, callers and users of an address. Needs capstone.

usage: code.py <program.EXE> dis <address> <number of instructions>
       code.py <program.EXE> refs <address> ...       instructions that read, write or form the address (lui + low half, or from gp), pointers to it
       code.py <program.EXE> calls <address> ...      every call of a function with the instructions that prepare it
       code.py <program.EXE> twin <other.EXE> <address> ...   the same variable or function in a sister program (found through equal code around its users)
Paths without a folder are looked up in private-extracted/files; the ending .EXE may be left out."""
import struct
import sys
from collections import defaultdict
from pathlib import Path

from capstone import CS_ARCH_MIPS, CS_MODE_LITTLE_ENDIAN, CS_MODE_MIPS32, Cs

KIND = {9: "address", 13: "address", 32: "lb", 33: "lh", 35: "lw", 36: "lbu", 37: "lhu", 40: "sb", 41: "sh", 43: "sw"}
MIPS = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)


class Program:
    def __init__(self, path):
        path = Path(path)
        if not path.exists():
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import game                                                       # only for this search
            files = game.FILES
            path = next((p for p in sorted(files.rglob("*")) if p.name.upper() in (path.name.upper(), path.name.upper() + ".EXE")), path)
        b = path.read_bytes()
        self.base, size = struct.unpack_from("<II", b, 0x18)
        self.words = struct.unpack_from(f"<{min(size, len(b) - 2048) // 4}I", b, 2048)
        self.gp, self.users, self.pointers = 0, None, None
        for w, x in zip(self.words, self.words[1:]):
            if w >> 16 == 0x3C1C and x >> 16 == 0x279C:                       # lui gp / addiu gp: the start-up code
                self.gp = ((w & 0xFFFF) << 16) + ((x & 0xFFFF) ^ 0x8000) - 0x8000
                break

    def text(self, i):
        q = list(MIPS.disasm(struct.pack("<I", self.words[i]), self.base + 4 * i))
        return f"{q[0].mnemonic} {q[0].op_str}" if q else f"data {self.words[i]:08X}"

    def dis(self, address, count):
        for i in range((address - self.base) // 4, (address - self.base) // 4 + count):
            print(f"{self.base + 4 * i:08X} {self.words[i]:08X} {self.text(i)}")

    def index(self):
        """{address: [(number of the word, kind)]} of all instructions that use an address, made in one pass"""
        users = defaultdict(list)
        lui = {}                                                              # register -> (place, upper half) of the last lui
        for i, w in enumerate(self.words):
            op, r, imm = w >> 26, w >> 21 & 31, w & 0xFFFF
            if op in KIND:
                near = (imm ^ 0x8000) - 0x8000
                own = self.gp + near if r == 28 and self.gp else None
                if own is not None:
                    users[own].append((i, KIND[op]))
                if r in lui and lui[r][0] > i - 40:
                    a = lui[r][1] << 16 | imm if op == 13 else (lui[r][1] << 16) + near & 0xFFFFFFFF      # ori has no sign
                    if a != own:
                        users[a].append((i, KIND[op]))
            elif op == 15:
                lui[w >> 16 & 31] = (i, imm)
        return users

    def refs(self, address):
        """-> list of (kind, address of the instruction)"""
        if self.users is None:
            self.users, self.pointers = self.index(), defaultdict(list)
            for i, w in enumerate(self.words):
                self.pointers[w].append(i)
        found = {i: kind for i, kind in self.users.get(address, ())} | {i: "pointer" for i in self.pointers.get(address, ())}
        return [(found[i], self.base + 4 * i) for i in sorted(found)]

    def shape(self, i):
        """The instruction without the parts that differ between sister programs: addresses, offsets from gp"""
        w = self.words[i]
        op = w >> 26
        if op in (2, 3):
            return op << 26
        return w & 0xFFFF0000 if op in KIND or op == 15 else w

    def value(self, i):
        """Address that the instruction reads, writes, forms or calls"""
        w = self.words[i]
        op, r = w >> 26, w >> 21 & 31
        if op in (2, 3):
            return 0x80000000 | (w & 0x3FFFFFF) << 2
        low = ((w & 0xFFFF) ^ 0x8000) - 0x8000
        if r == 28:
            return self.gp + low
        for j in range(i - 1, max(-1, i - 40), -1):
            v = self.words[j]
            if v >> 26 == 15 and v >> 16 & 31 == r:
                return ((v & 0xFFFF) << 16) + (w & 0xFFFF if op == 13 else low)
        return None

    def twin(self, other, address, around=12):
        """-> {address in the other program: number of places that say so}"""
        users = [(i - self.base) // 4 for k, i in self.refs(address) if k != "pointer"]
        users += [(i - self.base) // 4 for i, _ in self.calls(address)]
        shapes = [other.shape(i) for i in range(len(other.words))]
        found = {}
        for u in users:
            for a, b in ((around, around), (2 * around, 0), (0, 2 * around)):
                want = [self.shape(i) for i in range(max(0, u - a), min(len(self.words), u + b + 1))]
                hits = [i for i in range(len(shapes) - len(want)) if shapes[i] == want[0] and shapes[i:i + len(want)] == want]
                if len(hits) == 1:
                    v = other.value(hits[0] + min(a, u))
                    found[v] = found.get(v, 0) + 1
                    break
        return found

    def calls(self, address, before=4):
        jal = 3 << 26 | address >> 2 & 0x3FFFFFF
        for i, w in enumerate(self.words):
            if w == jal:
                yield self.base + 4 * i, [self.text(j) for j in (*range(max(0, i - before), i), i + 1)]


def main():
    p, what = Program(sys.argv[1]), sys.argv[2]
    if what == "twin":
        other = Program(sys.argv[3])
        for a in sys.argv[4:]:
            print(a, "->", ", ".join(f"{v:08X} ({n})" for v, n in sorted(p.twin(other, int(a, 16)).items(), key=lambda q: -q[1]) if v) or "not found")
        return
    rest = [int(a, 16) for a in sys.argv[3:]]
    if what == "dis":
        p.dis(rest[0], int(sys.argv[4]))
    for a in rest if what != "dis" else ():
        if what == "refs":
            print(f"{a:08X}:", *(f"{k} {i:08X}" for k, i in p.refs(a)), sep="  ")
        else:
            for i, lines in p.calls(a):
                print(f"{a:08X} from {i:08X}:", " | ".join(lines))


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit(__doc__)
    main()
