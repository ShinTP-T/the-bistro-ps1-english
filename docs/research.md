# Research notes

These notes describe how the game was examined, translated and adapted. They refer to the Japanese edition SLPS-02294.

## Structure of the disc

The disc has one data track and two music tracks. A small loader starts one of thirteen programs: the title screen, the selection of
the restaurant, one main program for each restaurant style, the wine school, the two catalogs, the ending and several short ones. Each
program is loaded to a fixed address together with its own copy of the text routines. A routine or variable that has been found in one
program can therefore be located in the others by comparing the code; `tools/ps1/code.py` does this.

Text and pictures are held in archives with a table of offsets. Each piece is packed separately with a simple dictionary method:
groups of up to 128 plain bytes alternate with references of 3 to 18 bytes to the preceding 2,047 bytes. The packer in
`tools/ps1/lz.py` searches for the shortest result and is slightly more efficient than the original, which creates part of the room for
the English text.

## Text

| Place | Contents |
|---|---|
| Data archives | Conversations, introductions of the staff, descriptions of dishes, wines and cheeses, lectures and examinations |
| Programs | Messages, names of staff and restaurants, tables |

Every text is identified by its place and a short hash of the original. The build stops if a text is missing, belongs to another
original, contains other control codes than the original, or exceeds the memory or the window in which the game shows it. The limits
were measured in the programs. Names of dishes, wines, people and places are held in one table and inserted wherever they
occur, so that a name is the same in every menu.

## Lettering

The game draws text from a bitmap with full-width characters of 12 by 12 pixels. The English font has letters of different widths and
is stored in an unused part of that bitmap, so that no additional memory is required. The new routine occupies the place of the
old one in each program. It reads English letters from single bytes above the range used for Japanese; both languages can occur in
the same text. An assembler written for the project refuses code that breaks the timing rules of the processor for loads and
jumps, because emulators tolerate such errors and consoles do not. A second program checks the finished build in the same way.

## Pictures

Lettering in pictures is redrawn at build time from descriptions, which contain only text, positions, typefaces and colours. The
original lettering is removed and the English lettering drawn in the palette of the picture. For signs and newspapers seen at an angle
the lettering is distorted accordingly.

## Disc image

Files are replaced in place. The error detection and correction codes of every changed sector are calculated anew. One file requires
more sectors than in the original; the files behind it are packed more tightly and moved by a few sectors until the difference is
absorbed. The game finds files by name, so only the directory changes. The size of the image and the position of the music
remain the same.

## Patch

The patch of this project is not a general difference between two images; the files in the common formats (xdelta, PPF, BPS) are. It
describes each changed archive piece in unpacked form: parts to be copied from the player's disc, the new data of this project, and
the pattern of the packing without its content. The patch program unpacks the original piece, applies the changes and packs it again. The
result is compared with the known checksum before anything is written.

## Tests

The game was run in PCSX-Redux with scripted button presses, and pictures of the screens were compared with those of the original.
Events, the end of a month, bankruptcy and the ending were started by changing values in memory. The image created by the patch
program was also run in DuckStation. No copy protection was found in the programs. No test on a console has been made.
