# Tested watches

| Watch | Firmware | Result |
|---|---|---|
| OPWWE251 | OPWWE251_11_A.165 | The method works: a low-power face, the helper and the Wear OS face, made with the tools this project grew out of. **This version of the tools itself has not been run on a watch yet.** |

On anything else, `w3f install` stops with a warning. `--untested` continues at your own risk. It still makes a backup, and
stops when the files on the chip look different from what it knows.

## Send in your result

`w3f report` changes nothing and shows what to send. It has no serial number, network address or health data in it.
Post it with the form "Result from another watch". Without having tried an install it helps too.

A line is added here, and to `src/watch3faces/tested.json`, after someone has seen all of this work: install, the low-power
face after the screen went off, always-on, a restart, and `w3f restore`.
