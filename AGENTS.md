# For AI assistants

You are helping someone make or install a watch face for their own OnePlus Watch 3. Read `README.md` and
`docs/install.md` first, and `docs/design-file.md` before you write a design.

## Rules

- **Ask before every write to the watch** (`install`, `restore`), and say what will change. `--yes` and `--untested` are the
  user's decision, never yours. A disclaimer in the README is not permission.
- Never work around a check that stops you: hashes, backups, unknown files, the folder `/wf/wf30`. Find out why it stopped.
- Send nothing else to the chip. Its shell also has commands that crash it or touch payment and transport cards.
- Start with `w3f doctor`, then `w3f backup`. These and `build`, `status` and `report` change nothing on the chip.
- Keep the watch on its charger during a transfer.
- If a transfer ends without a clear result, stop. Read the log on the watch before trying again.
- "The files are on the chip" is not "it works". Only the user can see the low-power face, so ask them to look.
- Never commit keys, apps, backups, logs, addresses, serial numbers, or anything from OnePlus (apps, scripts, fonts, pictures).

## Making a face

1. Ask what should be on it, or for a sketch.
2. `w3f new FOLDER`, then edit `face.yaml`.
3. `w3f build FOLDER --no-app`, and look at `build/preview.png` yourself. Check all samples: long values, no data, always-on.
4. Fix every "Look at this" line. Show the preview to the user before installing.

Use only fonts and icons the user may share if they plan to publish the face.

## Changing this project

- `runtime.js` runs in the chip's small, old JavaScript. Only use functions that are already in it.
- `python -m pytest` tests everything with a pretend adb and a pretend chip. It needs a JDK, the Android SDK and a browser.
- Run `git config core.hooksPath .githooks` once. It checks each commit for secrets and OnePlus files.
