# Troubleshooting

[Guide home](README.md) · [Creating the image](installing.md) · [Playing](playing.md) · **Troubleshooting** ·
[Player's Manual](../../manual/bistro_manual.md)

---

## Creating the image

### Windows SmartScreen warning
Windows shows the warning "Windows protected your PC" because the program is not digitally signed. Choose **More info**, then **Run
anyway**. Smart App Control may block unsigned programs and offers no exception for a single program; the Python program can be used
instead.

### Program flagged by an antivirus program
Unsigned programs are occasionally reported by mistake. The SHA-256 of the file should be compared with the value in `SHA256SUMS` on the
release page:

```powershell
Get-FileHash .\TheBistro-PS1-English-1.1.1.exe
```

If the values differ, the file must not be run and should be downloaded again from the release page.

### Copy of the game not accepted
| Message | Cause and remedy |
|---|---|
| "This copy cannot be used. All tracks together must have ... bytes; this copy has ..." | The image is incomplete, for example because only the data track was selected, or belongs to another disc. For an image with a CUE file, the CUE file should be selected. |
| "This copy cannot be used: ... complete sectors of 2,352 bytes." | The image was made without the complete sectors. The disc must be read again as BIN and CUE. |
| "Track ... of this copy differs from the known disc (SLPS-02294). Nothing was written." | One track differs from the known copy of the disc. The message names the track. The disc should be read again with a program that verifies its result. |
| "... named in the CUE file, is missing." | The BIN files must be in the same folder as the CUE file and have the names given in it. |
| "This archive could not be unpacked. ..." | The archive must be unpacked with 7-Zip or a similar program, and the disc image inside must be selected. |
| "This archive does not contain a disc image that can be read." | The archive holds no file in one of the [accepted forms](installing.md#requirements). |
| "This CHD file is damaged.", "This kind of CHD file cannot be read. ..." | The CHD file should be verified with `chdman verify` or made again with a current version of `chdman createcd`. |
| "This copy is already in English.", "This is the English image of version ... For the update, select the original Japanese copy." | The original Japanese copy must be selected. |
| "The new folder already contains files." | A new or empty folder must be selected. |

## Playing

### Missing music
The emulator must open the CUE, CCD or CHD file and not the BIN file of track 1. The music of tracks 2 and 3 is otherwise not found.

### Saving not possible
The Memory Card must be formatted and have 3 free blocks.

### Old text or faults after an update
A save state of an emulator contains the program of the version with which it was made. After an update, the game must be started anew and
continued from the Memory Card.

### Save states from the original
Save states of an emulator belong to the image with which they were made. States of the Japanese original must not be loaded with the English
image.

## Reporting a problem

Problems are reported with the [bug report form](../../../../issues/new/choose). A report should contain the version of the English Edition,
the emulator or console, the restaurant style, the steps that lead to the problem and, where possible, a screenshot. Game files, disc
images and BIOS files must not be attached or linked.

## Privacy

The patch programs do not use the network and collect no data.
