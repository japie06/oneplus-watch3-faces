# Tested watches

| Watch | Firmware | Result |
|---|---|---|
| OPWWE251 | OPWWE251_11_A.165 | `w3f backup`, `w3f install` with the starter face, the helper, and going back with `w3f restore --backup first` work. **Not tried on a watch yet: `w3f restore` without `--backup`** (OnePlus's own face), and a watch that never had another low-power face on it. |

On anything else, `w3f install` stops with a warning. `--untested` continues at your own risk. It still makes a backup, and
stops when the files on the chip look different from what it knows.

## Send in your result

`w3f report` changes nothing and shows what to send. It has no serial number, network address or health data in it.
Post it with the form "Result from another watch". Without having tried an install it helps too.

A line is added here, and to `src/watch3faces/tested.json`, after someone has seen all of this work: install, the low-power
face after the screen went off, always-on, a restart, and `w3f restore`.
