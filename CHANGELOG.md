# Changelog

## [1.1.1] - 2026-12-22

This version corrects the table descriptions on one settings screen. Players who already use version 1.1.0 can continue with it; the
error affects no other screen that was tested.

### Updating

- The English image is created anew from the original Japanese copy, in a new folder. The patch programs recognise and refuse an English
  image, also one of version 1.0.0 or 1.1.0. <!-- X1 -->
- Saved games of the versions 1.0.0 and 1.1.0 on a Memory Card can be continued. <!-- X2 -->
- Save states of emulators from the older versions must not be loaded, because they contain the text of those versions. <!-- X3 -->

### Cheat codes

- The five cheat codes can also be downloaded from the release page as one ZIP file. <!-- F1 X6 -->

### Corrected

- The 18 descriptions under Interior > Table Color were shown without their last one or two characters, for example "with brown
  stripe" instead of "with brown stripes." They are complete now. The versions 1.0.0 and 1.1.0 have this error. <!-- D1 X4 -->

### Known limits

- The English Edition has not been tested on a console. <!-- X5 -->
- Signs in the background, small magazine covers, voices and songs remain in Japanese. <!-- X5 -->

## [1.1.0] - 2026-12-22

This version revises the English text after a second complete reading and gives the Windows program a new window
that reads and writes more kinds of disc images. It is recommended for all players.

### Updating

- The English image is created anew from the original Japanese copy, in a new folder. The patch programs recognise and refuse an English
  image, also one of version 1.0.0. <!-- X1 -->
- Saved games of version 1.0.0 on a Memory Card can be continued. <!-- X2 -->
- Save states of emulators from version 1.0.0 must not be loaded, because they contain the program and the text of that version. <!-- X3 -->

### Translation

- Further instances of the AI assistant read the entire English text without the original. Lines that sounded stiff, unclear or
  repetitive were compared with the Japanese and reworded: 205 different texts of the staff, the guests, the menus, the catalogs,
  the wine school and the ending. <!-- T1 X4 -->
- Selection prompts are shorter ("Choose a color."), and the question before saved data is overwritten names the action ("Overwrite it?"). <!-- T1 -->

### Display

- Apostrophes, quotation marks and exclamation marks no longer stand too close to the letter before them. <!-- X5 -->

### Patch program

- The Windows program has a new window. It verifies a copy as soon as it is selected or dropped on the window. <!-- P1-6 X6 -->
- It reads BIN and CUE, single BIN or IMG files, CloneCD, Alcohol, Nero and CHD images, also inside ZIP, 7Z and RAR
  archives. <!-- P1-6 X6 -->
- It writes BIN and CUE, CHD, one BIN file with all tracks, or IMG and CCD. The Python program can also write one BIN file with all
  tracks. <!-- P1-6 X6 -->
- Folder and file names with accents, Japanese letters and other special characters are supported by both programs. <!-- X1 -->

### Cheat codes

- Five codes, tested in PCSX-Redux, are available as files for GameShark and for six emulators. <!-- W6-13 X7 -->

### Documentation

- The installation guide describes the new formats, the use of the PPF file without creating an image, and updating. It lists
  the CRC32 and MD5 values of the data track before and after the patch. <!-- W1-5 W14-22 -->

### Corrected

- Four descriptions of wines had a grammatical error ("a exuberant"). <!-- X8 -->
- The part of the Léoville estate bought by the Barton family is dated 1826 instead of 1821. The vineyard name Charmes is no longer
  described as an English word, and the grapes Cannonau and Vermentino no longer as unique to Sardinia. <!-- T1 X8 -->
- In the evening report, "No matching dishes were found." is replaced by "No dishes to show." <!-- T1 -->

### Known limits

- The English Edition has not been tested on a console. <!-- X9 -->
- Signs in the background, small magazine covers, voices and songs remain in Japanese. <!-- X9 -->

## [1.0.0] - 2026-12-22

The first public release of the English Edition: a complete English translation of *The Bistro: Ryouri & Wine no Shokunintachi*
(Syscom Entertainment, 2000) for PlayStation. The patch program creates the English disc image from the player's own copy.

### Translation

- Every menu, message, event, dish, description and conversation in the Western, Italian and French restaurants is in English.
- The wine catalog, the cheese catalog and the wine school, including its examinations, are translated in full.
- Menus, buttons, signs, newspapers and event pictures are lettered in English.
- Clear factual errors about wine in the original texts are corrected.

### Display

- A narrow font drawn for this project replaces the full-width Japanese characters, so that a line holds about twice as many
  letters.
- The catalogs are sorted alphabetically by their English names.
- Restaurant names are entered with letters, digits and signs.

### Technical

- The patch changes files in place, and the checksums of every changed sector are rebuilt.
- The patch is available as a program for Windows and as a Python program for other systems. Both create the identical image.
- The patch is also available in the formats xdelta, PPF and BPS for the data track.

[1.1.1]: https://github.com/ShinTP-T/the-bistro-ps1-english/releases/tag/v1.1.1
[1.1.0]: https://github.com/ShinTP-T/the-bistro-ps1-english/releases/tag/v1.1.0
[1.0.0]: https://github.com/ShinTP-T/the-bistro-ps1-english/releases/tag/v1.0.0
