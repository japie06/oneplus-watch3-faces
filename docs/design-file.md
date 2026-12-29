# The design file

A face is a folder with `face.yaml`, its fonts, and if you like your own icons:

```
my-face/
  face.yaml
  fonts/MyFont.ttf
  icons/my-icon.svg      (optional)
```

`w3f new my-face` makes one to start from. `w3f build my-face` makes both versions and `build/preview.png`.

## Places and sizes

The screen is 466 by 466 pixels and round. `x` and `y` are the **middle** of what you place, so `x: 233` is the centre.
For text, `y` is the middle of the digits. The build tells you when parts overlap or reach the edge of the screen.
Notifications show a dot at the bottom centre, so it is best to keep that spot empty.

## Top of the file

| Setting | Meaning |
|---|---|
| `name` | The name on the watch |
| `id` | Small letters, digits and `_`. Do not change it later: it decides which app is updated. |
| `version` | A whole number. Raise it when you change a face that is already installed. Default 1. |
| `clock` | `auto` (follows the watch), `12` or `24` |
| `fonts` | Name: `{file: ..., weight: 100 to 1000}`. TTF or OTF; variable fonts work. |
| `names` | `weekdays` (7, starting with Sunday) and `months` (12), for your own language |
| `always_on` | `recolor: {"#FFFFFF": "#C8C8C8"}` replaces colours everywhere in always-on |
| `weather_icons` | Folder with your own weather icons |
| `package` | Own app name, only needed to update an app you already have |

## Items

Every item has `x` and `y`, and most have `color` (`"#RRGGBB"`, with quotes). Later items are drawn on top.

### time

```yaml
- time: hour          # hour, minute or second
  x: 129
  y: 233
  font: main
  size: 150
  cell: 90            # width of one digit, so that the time does not move
  stretch: 0.9        # optional, narrower or wider letters
```

Seconds are never shown in always-on, because it only updates once a minute.

### row

Parts next to each other, placed together around `x`. `align` is `center` (default), `left` or `right`.
Settings on the row count for all parts; a part can have its own.

```yaml
- row:
    - {icon: heart, size: 28, color: "#B60F0F", gap: 8}   # gap = space behind this part
    - value: heart_rate
    - {text: bpm, color: "#8C8C8C"}
  x: 108
  y: 130
  font: main
  size: 26
```

| Value | Shows |
|---|---|
| `steps`, `heart_rate`, `calories`, `uv` | From the watch's own health and weather apps |
| `sun` | The next sunrise or sunset |
| `battery`, `notifications` | Battery in %, number of notifications |
| `weekday`, `day`, `month` | The date |

A row can have one value of `steps`, `heart_rate`, `calories`, `uv` and `sun`, because Wear OS gives one such value per spot.
A face can have eight of these spots in total, and weather is one too.

Icons in the box: `battery`, `flame`, `heart`, `notification`, `steps`, `sun`. Your own icon is an SVG drawn in white in
`icons/`. Use a 24 by 24 drawing area to match the others.

### weather

```yaml
- weather:
  x: 233
  y: 66
  font: main
  size: 74
  icon_size: 72
  gap: 11
```

A picture with the temperature. In the Wear OS version the picture comes from the watch's own weather app, so it looks
a little different from the low-power version. For your own low-power pictures, set `weather_icons` to a folder with the
same file names as [src/watch3faces/icons/weather](../src/watch3faces/icons/weather). An extra file such as
`clear_day.FFD027.svg` is drawn on top in that colour.

### box

```yaml
- {box: [14, 14], x: 233, y: 205, radius: 7, color: "#FF9F43"}   # width, height
```

## Always-on

Each item can change in always-on:

```yaml
  always_on: hide
  always_on: {x: 158, color: "#C8C8C8", outline: {width: 3, fill: 0.15}}
```

`outline` turns letters and icons into a line drawing. `fill` is how solid the inside stays, from 0 to 1.
Lit pixels cost battery on this screen, so thin and dark is better. The low-power version also moves the whole face a few
pixels every minute against burn-in, so stay about 6 pixels away from the edge.

## Not possible yet

Clock hands, rings and arcs, and full-colour pictures. Proposals are welcome.
