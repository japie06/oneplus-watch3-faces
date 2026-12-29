"""Makes the files for the low-power chip: a picture file (pic.bin) and two scripts (awake and always-on)."""
import json
import pathlib
import re
import struct
import zlib

from PIL import Image

from .design import DesignError

# The chip's weather codes: first, last, picture by day, picture by night
WEATHER = [(1, 9, "rain_showers"), (10, 11, "rain_heavy"), (12, 16, "rain_storm"), (17, 17, "freezing_rain"),
           (18, 20, "hail"), (21, 21, "snow_storm"), (22, 25, "thunder"), (26, 30, "snow_light"), (31, 34, "snow_heavy"),
           (35, 36, "snow_storm"), (37, 37, "sleet"), (38, 44, "fog"), (45, 45, "dust"), (46, 49, "sandstorm"),
           (50, 53, "haze"), (54, 55, "clear_day", "clear_night"), (56, 58, "cloudy_day", "cloudy_night"),
           (59, 59, "overcast"), (60, 62, "wind"), (63, 65, "typhoon"), (66, 66, "tornado"), (67, 67, "typhoon")]
WEATHER_NAMES = sorted({name for row in WEATHER for name in row[2:]})
# letters a value can show, most letters at once, and which chip updates change it (none = look every time)
VALUE = {"steps": ("0123456789", 5, ["step"]), "heart_rate": ("0123456789-", 3, ["heart"]),
         "calories": ("0123456789", 4, ["calories"]), "uv": ("0123456789-", 2, ["temperature", "weather"]),
         "battery": ("0123456789%", 4, ["battery"]), "notifications": ("0123456789", 2, None),
         "temperature": ("0123456789-°", 4, ["temperature", "weather", "min"]), "day": ("0123456789", 2, ["day", "min"]),
         "sun": ("0123456789-:", 5, ["min"])}
WEATHER_EDGE = 0.087  # empty edge of the weather pictures, as part of their size

rgb = lambda c: [int(c[i:i + 2], 16) for i in (1, 3, 5)]


class Pictures:
    """Collects pictures for pic.bin and gives each a number. Equal pictures are stored once."""

    def __init__(self):
        self.list, self.numbers = [], {}

    def add(self, image):
        w, h = -(-image.width // 16) * 16, -(-image.height // 4) * 4  # sizes the chip accepts
        padded = Image.new("L", (w, h))
        padded.paste(image, (0, 0))
        key = (w, h, padded.tobytes())
        if key not in self.numbers:
            self.numbers[key] = len(self.list)
            self.list.append(key)
        return self.numbers[key]

    def file(self):
        head, body, start = b"", b"", 8 + 16 * len(self.list)
        for w, h, data in self.list:
            head += struct.pack("<IHHII", start + len(body), w, h, 8, len(data) + 4)
            body += data + struct.pack("<I", zlib.crc32(data))
        return struct.pack("<II", start + len(body), len(self.list)) + head + body


def read_pictures(data):
    """The opposite of Pictures.file(), for the preview and the tests."""
    total, count = struct.unpack("<II", data[:8])
    assert total == len(data), "pic.bin has the wrong length"
    result = []
    for i in range(count):
        at, w, h, kind, size = struct.unpack("<IHHII", data[8 + i * 16:24 + i * 16])
        body, check = data[at:at + size - 4], struct.unpack("<I", data[at + size - 4:at + size])[0]
        assert kind == 8 and len(body) == w * h and zlib.crc32(body) == check, f"picture {i} is damaged"
        result.append(Image.frombytes("L", (w, h), body))
    return result


def weather_layers(folder, main_color):
    """name.svg is drawn in the item's colour; name.FFD027.svg on top of it in that colour."""
    layers = {}
    for name in WEATHER_NAMES:
        files = [f for f in folder.glob(f"{name}*.svg") if re.fullmatch(rf"{name}(\.[0-9A-Fa-f]{{6}})?", f.stem)]
        if not files:
            raise DesignError(f"weather icon {name}.svg is missing in {folder}")
        for file in files:
            tint = f"#{file.stem.split('.')[1].upper()}" if "." in file.stem else main_color
            layers.setdefault(tint, {})[name] = file
    return layers


def tenths(sprite):
    return round(sprite.adv * 10)


def text_part(kind, source, texts, style, item, painter, pictures, gap, count):
    sprites = painter.letters(style, texts)
    first = next(iter(sprites.values()))
    return {"kind": kind, "source": source, "pics": [pictures.add(sprites[t].image) for t in texts],
            "adv": [tenths(sprites[t]) for t in texts], "ox": first.ox, "y": round(item["y"] - first.mid),
            "count": count, "gap": round(gap * 10), "color": rgb(style["color"]),
            **({"chars": "".join(texts).replace("°", "d")} if kind == "value" else {})}


def convert_part(part, item, design, painter, pictures):
    if part["kind"] == "icon":
        sprite = painter.icon(part["file"], part["size"], part["outline"])
        return {"kind": "fixed", "pics": [pictures.add(sprite.image)], "adv": [tenths(sprite)], "ox": 0, "count": 1,
                "y": round(item["y"] - sprite.mid), "gap": round(part["gap"] * 10), "color": rgb(part["color"])}
    if part["kind"] == "text":
        return text_part("fixed", "", [part["text"]], part, item, painter, pictures, part["gap"], 1)
    if part["source"] in ("weekday", "month"):
        names = design.weekdays if part["source"] == "weekday" else design.months
        return text_part(part["source"], "", names, part, item, painter, pictures, part["gap"], 1)
    letters, most, _ = VALUE[part["source"]]
    return text_part("value", part["source"], list(letters), part, item, painter, pictures, part["gap"], most)


def convert_weather(item, painter, pictures):
    size = item["icon_size"]
    layers = weather_layers(item["icons"], item["color"])
    table = [[pictures.add(painter.icon_box(files[n], size, None)) if n in files else -1 for n in WEATHER_NAMES]
             for files in layers.values()]
    edge = round(size * WEATHER_EDGE)
    icon = {"kind": "weather", "pics": [next(p for p in table[0] if p >= 0)], "layers": table, "count": len(table),
            "colors": [rgb(c) for c in layers], "adv": [(round(size) - edge) * 10], "ox": edge,
            "y": round(item["y"] - size / 2), "gap": round(item["gap"] * 10)}
    degrees = text_part("value", "temperature", list(VALUE["temperature"][0]), item, item, painter, pictures, 0, 4)
    return {"type": "row", "x": item["x"], "align": "center", "updates": VALUE["temperature"][2], "parts": [icon, degrees]}


def convert(item, design, painter, pictures):
    """One item from the design, as the script on the chip wants it."""
    if item["kind"] == "box":
        return {"type": "box", "x": round(item["x"] - item["w"] / 2), "y": round(item["y"] - item["h"] / 2), "w": round(item["w"]),
                "h": round(item["h"]), "radius": round(item["radius"]), "color": int(item["color"][1:], 16)}
    if item["kind"] == "time":
        digits = painter.letters(item, list("0123456789"), item["cell"])
        first = digits["0"]
        return {"type": "time", "part": item["part"], "x": round(item["x"] - item["cell"]) - first.ox, "cell": round(item["cell"]),
                "y": round(item["y"] - first.mid), "pics": [pictures.add(digits[d].image) for d in "0123456789"], "color": rgb(item["color"])}
    if item["kind"] == "weather":
        return convert_weather(item, painter, pictures)
    updates = []
    for part in item["parts"]:
        if "source" in part:
            names = VALUE[part["source"]][2] if part["source"] in VALUE else ["day", "min"]  # weekday, month
            updates = None if names is None or updates is None else updates + names
    return {"type": "row", "x": item["x"], "align": item["align"], "updates": updates or None,
            "parts": [convert_part(p, item, design, painter, pictures) for p in item["parts"]]}


def build(design, painter, out):
    """Writes the chip files to out and returns the list of them."""
    runtime = (pathlib.Path(__file__).parent / "runtime.js").read_text("utf8")
    index = {name: n for n, name in enumerate(WEATHER_NAMES)}
    codes = [[a, b, index[names[0]], index[names[-1]]] for a, b, *names in WEATHER]
    pictures, files = Pictures(), {}
    for folder, items in (("", design.awake), ("aod/", design.always_on)):
        data = {"alwaysOn": bool(folder), "clock": design.clock, "weatherCodes": codes,
                "items": [convert(i, design, painter, pictures) for i in items if i]}
        script = runtime.replace("FACE_NAME,", json.dumps(design.id) + ",").replace("FACE_DATA,", json.dumps(data) + ",")
        files[folder + "script/main.js"] = script.encode("ascii")
    files["res/drawable/pic.bin"] = pictures.file()
    for name, data in files.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return sorted(files)
