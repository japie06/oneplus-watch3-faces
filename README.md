# Watch faces for the low-power chip of the OnePlus Watch 3

**Standard watch faces drain more battery.** With a face that OnePlus did not make, the watch keeps its main processor
in charge of showing the time. OnePlus's own faces do better: the watch has a second, low-power chip that draws them while
the main processor sleeps.

**This project lets that low-power chip draw your own face too.** You describe the face once, in one file. The tool makes
the low-power version and a matching Wear OS version, and puts both on your watch. No root, and no changes to the firmware.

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
