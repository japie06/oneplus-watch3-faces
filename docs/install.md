# Install a face, and go back

## What you need

- Python 3.11 or newer
- A Java JDK, 17 or newer, with `JAVA_HOME` set
- The Android SDK with build-tools and platform 33 or newer, with `ANDROID_HOME` set
- `adb` (Android platform-tools)
- Chrome or Edge. Without them: `python -m playwright install chromium`

```
git clone https://github.com/japie06/oneplus-watch3-faces
cd oneplus-watch3-faces
python -m venv .venv          then activate it: .venv\Scripts\activate (Windows) or source .venv/bin/activate
pip install -e .
w3f doctor                    checks what is missing
w3f setup                     makes your signing key and the helper app
```

Your key, backups and built apps go to `.watch3faces` in your home folder. Keep a copy of it. Without the key you have to
remove your faces from the watch before you can update them, and the backup is your way back.

## Connect the watch

1. In the watch's settings, find the build number on the page about the watch and tap it seven times.
2. In Developer options, turn on ADB debugging and Wireless debugging.
3. Pair once: `adb pair ADDRESS:PAIRING_PORT`, with the code on the watch.
4. `adb connect ADDRESS:PORT`. This port is a different one from the pairing port.
5. Put the watch on its charger and leave it there.

## Install

```
w3f new my-face
w3f build my-face             look at my-face/build/preview.png
w3f backup                    copies the chip's current files to your computer, changes nothing
w3f install my-face
```

Then restart the watch, choose your face, take the watch off its charger, and let the screen go off once.

The installer compares every file first, reads back everything it writes, and switches to your face last. If something
goes wrong it puts OnePlus's file back. It never overwrites a file that is in no backup.

## Go back

```
w3f restore                   OnePlus's own low-power face is active again after a restart
w3f restore --remove-files    also deletes the files this tool put on the chip
w3f restore --backup first    the low-power face you had before this tool changed anything
```

After that, uninstall your face and Watch 3 Faces helper on the watch.

## When something is wrong

| You see | Do this |
|---|---|
| "no backup" or "in no backup" | `w3f backup`, then try again |
| "ROLLBACK ok" | OnePlus's file is back. You can simply try again. |
| "ROLLBACK failed" | Leave the watch on its charger, reconnect, and run `w3f restore` |
| The old low-power face is still there | Restart the watch, take it off the charger and let the screen go off once |
| The watch keeps showing the Wear OS version | Open Watch 3 Faces helper on the watch. It should say it is running. |
| The low-power face is black | Try `w3f install my-face --with-oneplus-files` |

Turn wireless debugging off when you are done.
