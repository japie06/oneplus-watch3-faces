# How it works

The OnePlus Watch 3 has two brains: a main processor that runs Wear OS, and a low-power chip with its own small system.
With a face made by OnePlus, the chip shows the time and the main processor can sleep. With any other face, the watch
normally keeps the main processor in charge, and that costs battery.

This project gets the chip to draw your own face too.

## The four parts

1. **The low-power face.** The chip keeps faces in folders. When the active face is not made by OnePlus, it uses the
   stand-in in `/wf/wf30`. OnePlus's stand-in is a simple picture. One byte in its `setting.bin` (position 0x35, 2 to 3)
   makes the chip run a script instead: ours, which draws your design.
2. **The Wear OS face.** An ordinary app in Google's Watch Face Format with the same design. You see it when the main
   processor is awake, for example around apps.
3. **The helper app.** Two system settings keep the main processor in charge: `bs_third_wf` (a face not made by OnePlus)
   and `bs_launcher_transfering` (something ongoing, such as music). Just after the screen turns off, the helper sets
   them to 0 and the chip takes over. It leaves them alone during workouts and navigation, just after a face change or a
   restart, and with OnePlus's own faces. It has no internet access.
4. **The installer.** Through adb, a small program on the watch passes files to the chip. How to reach the chip this way
   was found by [Sichroteph](https://github.com/Sichroteph/oneplus-hands-only-aod).

There is no root and no change to the firmware. OnePlus's own faces are not touched.

## The files on the chip

| File in `/wf/wf30` | What it is |
|---|---|
| `script/main.js` | The awake face: [runtime.js](../src/watch3faces/runtime.js) with your design filled in |
| `aod/script/main.js` | The same for always-on |
| `res/drawable/pic.bin` | All letters and icons |
| `setting.bin`, `aod/setting.bin` | Made from the original on your own watch, with one byte changed |

`pic.bin` starts with its length and the number of pictures. Then, for each picture: position, width, height, type and
length (4, 2, 2, 4 and 4 bytes, lowest byte first). Type 8 is one byte per pixel for how solid it is; the script gives it a colour.
Widths are a multiple of 16 and heights of 4. After each picture comes its CRC-32.

Every number and word is a picture, so no font from OnePlus is needed. This smaller set of files has not been proven on a
watch yet. If a face stays black, `--with-oneplus-files` adds the letter files from the Distance Challenger app on your own watch.

## Limits

- The chip has one stand-in. Your low-power face also shows when you choose another face that is not from OnePlus.
- New chip files load after a restart of the watch, and then after the screen has been off once.
- A firmware update may put the original back or change how this works.
- Off the charger, Wi-Fi drops when the chip takes over. That is why the tool wants the watch on its charger.
