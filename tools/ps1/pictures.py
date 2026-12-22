"""Overview of the pictures on the disc: contact sheets for finding Japanese lettering, one sheet a file group. Needs Pillow, numpy.

usage: pictures.py <out.png> <scale> [file or start of a path] ... [all]
Shows every picture of these files with its name; pictures with steps in labels.txt are left out unless "all" is given.
Example for a first survey of a new game: pictures.py work/title.png 1 DATA/TITLE"""
import sys
from pathlib import Path

if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    raise SystemExit(__doc__)

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import disc
import formats
import labels

out, scale = sys.argv[1], float(sys.argv[2])
wanted = [a for a in sys.argv[3:] if a != "all"]
d, cells = disc.Disc(), []
steps = Path(__file__).with_name("labels.txt")
done = set() if "all" in sys.argv or not steps.exists() else {w.split("@")[0] for b in labels.read(steps) for w in b[0]}
for name, _ in formats.tims(d, wanted or ("",)):
    if name not in done:
        try:
            im = labels.Canvas(d, [name]).image(1)
        except Exception as e:                              # a kind of picture that labels.py cannot draw into
            print(f"{name}: {e}")
            continue
        cells.append((name.split("/")[-1], im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), 0)))
if not cells:
    raise SystemExit("no pictures found")
x = y = row = 0
place = []
for name, im in cells:
    w = max(im.width, 6 * len(name)) + 6
    if x and x + w > 1600:
        x, y, row = 0, y + row, 0
    place.append((x, y))
    x, row = x + w, max(row, im.height + 16)
sheet = Image.new("RGB", (1600, y + row), (70, 60, 100))
draw = ImageDraw.Draw(sheet)
for (name, im), (x, y) in zip(cells, place):
    draw.text((x, y), name, (255, 255, 0))
    sheet.paste(im, (x, y + 12))
sheet.save(out)
print(len(cells), "pictures")
