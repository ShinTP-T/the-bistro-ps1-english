# Creating the English disc image

[Guide home](README.md) · **Creating the image** · [Playing](playing.md) · [Troubleshooting](troubleshooting.md) ·
[Player's Manual](../../manual/bistro_manual.md)

---

## Requirements

| | |
|---|---|
| **Game** | *The Bistro: Ryouri & Wine no Shokunintachi* for PlayStation, Japanese edition, SLPS-02294, as a disc image of the player's own disc |
| **Forms accepted by the Windows program** | BIN and CUE, a single BIN or IMG file with all tracks, CloneCD (CCD and IMG), Alcohol (MDS and MDF), Nero (NRG) and CHD (version 5, as made by `chdman createcd`); each of them also inside a ZIP, 7Z or RAR archive |
| **Forms accepted by the Python program** | BIN and CUE, or a single BIN or IMG file with all tracks |
| **Size** | All three tracks (one data track, two music tracks), 179,372,928 bytes together |
| **Windows program** | Windows 11: tested. Windows 10 is expected to work but has not been tested. |
| **Python program** | Written for Python 3.8 or later. Tested only with Python 3.12 on Windows 11; other systems have not been tested. |
| **Disk space** | 190 MB. For a copy inside an archive, about 200 MB more on the drive with the temporary folder while it is read |

PBP, ECM and ISO files cannot be read, because they do not contain the complete sectors of the disc in a form that these programs
support. ZIP archives are unpacked by the program itself; 7Z and RAR archives are unpacked with 7-Zip, if it is installed, or with the
`tar` program included in Windows. If neither can read an archive, it must be unpacked beforehand.

## Windows program

1. Download `TheBistro-PS1-English-1.1.1.exe` from [the latest release](../../../../releases/latest) and start it. The program is not
   digitally signed. If Windows shows the message "Windows protected your PC", choose **More info** > **Run anyway**.
2. Under **Copy of the game**, choose **Browse...** and select the copy, or drop the file on the window. The copy is read and verified at
   once, and the program shows whether it is the supported edition.
3. Under **Format of the English image**, one of these forms is selected:

   | Format | Files | Use |
   |---|---|---|
   | **BIN + CUE** | One BIN file for each track and a CUE file | The usual form for emulators and for burning a disc |
   | **CHD** | One compressed file | Emulators that support CHD; the smallest form |
   | **One BIN + CUE** | One BIN file with all tracks and a CUE file | Devices and programs that require a single BIN file |
   | **IMG + CCD** | One IMG file, a CCD file and a SUB file with subchannel data | The CloneCD form |

4. The program proposes a new folder for the English image. Another folder can be selected.
5. Choose **Create image**. The English image is written within a few seconds, and the program names the file to be opened in an emulator.

   ![The window of the patch program with the message that the English image is ready](../media/patcher.png)

The program can also be used from a command prompt. `/format` accepts `cue`, `chd`, `ccd` and `single`; without it, BIN and CUE are
written.

```
TheBistro-PS1-English-1.1.1.exe /source "<copy of the game>" /out "<new folder>" /format chd
```

The program does not use the network, installs nothing and requires no administrator rights.

## Python program

For systems other than Windows, `apply.py` and `TheBistro-PS1-English-1.1.1.patch` are downloaded from
[the latest release](../../../../releases/latest) into one folder. A terminal is opened in that folder and the following command is
entered. On some systems the command is `python3` instead of `python`.

```
python apply.py TheBistro-PS1-English-1.1.1.patch "<copy of the game>.cue" "<new folder>"
```

Both programs create the identical BIN and CUE files. With the additional word `single` at the end of the command, all tracks are written
into one BIN file. The Python program writes no other form.

## Other patch programs (xdelta, PPF, BPS)

The release also contains the patch in three common formats. The three files have the same effect; only one of them is needed. They
store the changed bytes of the disc and therefore also hold parts of changed game files.

| File | Tested with |
|---|---|
| `TheBistro-PS1-English-1.1.1.xdelta` | xdelta3 3.0.11, RomPatcher.js |
| `TheBistro-PS1-English-1.1.1.ppf` (PPF 3.0) | RomPatcher.js |
| `TheBistro-PS1-English-1.1.1.bps` | Flips 198, RomPatcher.js |

These files apply to **track 1 only**, the BIN file of 105,306,096 bytes. A copy with all tracks in one file cannot be used with them.

1. Copy the folder with the CUE file and the three BIN files.
2. In the new folder, apply the patch to the BIN file of track 1.
3. Give the result the original name of the track 1 file, in place of the Japanese file. The CUE file and tracks 2 and 3 remain unchanged.
4. Open the CUE file of the new folder in an emulator.

With xdelta3, the command for step 2 is:

```
xdelta3 -d -s "<original track 1>.bin" TheBistro-PS1-English-1.1.1.xdelta "<new track 1>.bin"
```

The SHA-1 of the English track 1 is `bb300c635c449744af691ca52bb2dd4f1b73590d`. An IPS file is not available, because that format
cannot address data beyond the first 16 MB of a file.

### Applying the PPF file while the disc is loaded

Some emulators apply a PPF file that lies beside the disc image each time the disc is loaded. No English image is created, and the Japanese
image remains unchanged. These emulators do not refuse a wrong copy of the game, so the copy should first be compared with the checksums
in the next section.

| Emulator | Name and place of the PPF file | Setting | Status |
|---|---|---|---|
| PCSX-Redux | Name of the CUE file with the ending `.ppf`, in the same folder | None | Tested up to the title screen |
| DuckStation | Name of the opened image file with the ending `.ppf`, in the same folder | The setting for image patches must be switched on; it is off by default | Not tested; according to the source code of the emulator |

## Verifying the copy

The two patch programs of this project accept only an exact copy of the disc and refuse any other file. The checksums (SHA-1) are:

| Track | Size in bytes | SHA-1 |
|---|---|---|
| 1 (data) | 105,306,096 | `36f417029abfa72d27fb812c2f974f2ce7ebfb11` |
| 2 (music) | 23,181,312 | `fdde93a93c1042e861656794bb22c60e58da1430` |
| 3 (music) | 50,885,520 | `d5610aa26d456e0a0aec55bb861ffbba6e503028` |

Other patch programs and databases often use CRC32 or MD5. The values for track 1, before and after the patch:

| Track 1 | Size in bytes | CRC32 | MD5 |
|---|---|---|---|
| Original | 105,306,096 | `d0e7d4d9` | `3bf9a935d991059bfb8e96d2cde6f430` |
| English | 105,306,096 | `e6fc5efa` | `53788f2572e18a3563596631d5b9f89b` |

## Updating

1. The original Japanese copy is selected again. A newer version cannot be applied to an English image; the two patch programs of this
   project recognise and refuse it.
2. The English image is created in another new folder. If the usual folder name is taken, the program proposes a name with the number of the
   version.
3. The new image is opened in the emulator. A PPF file of the older version beside the disc image must be replaced with the new one.

Saved games on Memory Cards remain usable as long as the release notes do not state otherwise. Save states of emulators contain the
program of the older version and must not be loaded with a newer one.
