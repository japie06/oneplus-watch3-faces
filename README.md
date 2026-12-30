# Watch faces for the low-power chip of the OnePlus Watch 3

I wanted my own watch face on my OnePlus Watch 3 without the battery drain. OnePlus's own faces run on a small low-power
chip, so the main processor can sleep. Any other face keeps that processor awake, and that costs battery.

This tool puts your own face on the low-power chip. You describe it in a text file, and the tool turns that into a face for
the chip and a matching Wear OS one, then installs both over adb. No root needed, and it doesn't touch the firmware.

![The two example faces, awake and always-on](docs/images/faces.png)

> **Unofficial, and at your own risk.** This is a hobby project, not made or approved by OnePlus. It changes files in a
> hidden part of the watch. It makes a backup, checks everything it writes and can put the original back, but nobody can
> promise that nothing goes wrong.
>
> **Early version.** Tested on one watch: an OPWWE251 with firmware A.165. Installing a face and putting the previous one
> back worked there. Putting OnePlus's own face back has only been tested with a pretend watch. See [tested watches](docs/tested-watches.md).

## Make a face

You need a command line, Python, Java, the Android SDK and adb. [What to install, and how](docs/install.md).

```
w3f new my-face          a small face to start from
w3f build my-face        both versions, and a preview picture
w3f install my-face      onto the watch, after a backup and your confirmation
w3f restore              OnePlus's own low-power face again
```

A face is a short text file:

```yaml
- time: hour
  x: 129
  y: 233
  font: main
  size: 150

- row:
    - {icon: battery, color: "#2ED573", gap: 8}
    - value: battery
  x: 233
  y: 352
  font: main
  size: 34
```

It can show the time, date, weather, steps, heart rate, calories, UV, sunrise and sunset, battery and notifications, with
your own fonts, icons and colours. [Everything you can put in a design file](docs/design-file.md).

Working with an AI assistant such as Claude Code? Open this folder in it and say what face you want. [AGENTS.md](AGENTS.md)
tells it how to work, and to ask you before it changes anything on your watch.

## Good to know

- The low-power chip has room for one face of your own. It also shows when you switch to another face that is not from OnePlus.
- A small helper app has to stay installed. It lets the low-power chip take over after the screen turns off.
- A firmware update can undo or break this.
- Clock hands, rings and full-colour pictures are not possible yet.

[How it works](docs/how-it-works.md) · [Install and go back](docs/install.md) · [Tested watches](docs/tested-watches.md) · [Contributing](CONTRIBUTING.md)

## Thanks and licence

The way to reach the chip was found by [Sichroteph](https://github.com/Sichroteph/oneplus-hands-only-aod). Without that work
this project would not exist.

[MIT](LICENSE). Code and fonts from others are listed in [THIRD_PARTY.md](THIRD_PARTY.md). There are no files from OnePlus in
this project. OnePlus is a trademark of its owner.
