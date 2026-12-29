"""Reads a design file (face.yaml) and turns it into two plain lists of things to draw:
one for the awake face and one for the always-on face. See docs/design-file.md."""
import copy
import pathlib
import re
from dataclasses import dataclass

import yaml

from . import SCREEN

VALUES = {"steps", "heart_rate", "calories", "uv", "battery", "notifications", "sun", "day", "weekday", "month"}
# These reach the Wear OS version through another app, and Wear OS allows one of them per row.
FROM_APPS = {"steps", "heart_rate", "calories", "uv", "sun"}
WEEKDAYS = "Sun Mon Tue Wed Thu Fri Sat".split()
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
ICONS = pathlib.Path(__file__).parent / "icons"

TOP_KEYS = {"name", "id", "package", "version", "clock", "fonts", "names", "always_on", "items", "weather_icons"}
TEXT_KEYS = {"font", "size", "stretch", "color", "outline"}
ITEM_KEYS = {
    "time": {"time", "x", "y", "cell", "always_on"} | TEXT_KEYS,
    "box": {"box", "x", "y", "radius", "color", "always_on"},
    "row": {"row", "x", "y", "align", "always_on"} | TEXT_KEYS,
    "weather": {"weather", "x", "y", "icon_size", "gap", "always_on"} | TEXT_KEYS,
}
PART_KEYS = {"icon", "value", "text", "gap", "always_on"} | TEXT_KEYS


class DesignError(Exception):
    """Something in the design file is wrong; the message is meant for the person who wrote it."""


@dataclass
class Design:
    folder: pathlib.Path
    name: str
    id: str
    package: str
    version: int
    clock: str
    fonts: dict
    weekdays: list
    months: list
    weather_icons: pathlib.Path
    awake: list
    always_on: list  # same length and order as awake; None = hidden


def need(ok, message):
    if not ok:
        raise DesignError(message)


def number(value, where, low=0, high=SCREEN):
    need(isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high,
         f"{where} must be a number from {low} to {high}, not {value!r}")
    return value


def color(value, where):
    need(isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value),
         f'{where} must look like "#FF8800" (with the quotes), not {value!r}')
    return value.upper()


def known(keys, allowed, where):
    extra = sorted(set(keys) - allowed)
    need(not extra, f"{where}: unknown setting {', '.join(map(str, extra))}. Possible: {', '.join(sorted(allowed))}")


def outline(value, where):
    if not value:
        return None
    need(isinstance(value, dict), f"{where}: outline needs width and fill")
    known(value, {"width", "fill"}, f"{where} outline")
    return {"width": number(value.get("width", 2), f"{where} outline width", 0, 20),
            "fill": number(value.get("fill", 0), f"{where} outline fill", 0, 1)}


def text_style(src, fonts, where):
    need(src.get("font") in fonts, f"{where}: font {src.get('font')!r} is not in the fonts list ({', '.join(fonts)})")
    return {"font": src["font"], "size": number(src.get("size"), f"{where} size", 6, 400),
            "stretch": number(src.get("stretch", 1), f"{where} stretch", 0.3, 3)}


def icon_file(folder, name, where):
    need(re.fullmatch(r"[\w-]+", str(name)), f"{where}: icon names have only letters, digits, - and _")
    for path in (folder / "icons" / f"{name}.svg", ICONS / f"{name}.svg"):
        if path.is_file():
            return path
    raise DesignError(f"{where}: no icon {name!r}. Put {name}.svg in an icons folder next to the design file, "
                      f"or use: {', '.join(sorted(p.stem for p in ICONS.glob('*.svg')))}")


def resolve_part(raw, row, fonts, folder, where):
    known(raw, PART_KEYS, where)
    kinds = [k for k in ("icon", "value", "text") if k in raw]
    need(len(kinds) == 1, f"{where}: needs exactly one of icon, value or text")
    kind = kinds[0]
    part = {"kind": kind, "color": color(raw.get("color", row["color"]), f"{where} color"),
            "gap": number(raw.get("gap", 0), f"{where} gap", 0, 200), "outline": outline(raw.get("outline"), where)}
    if kind == "icon":
        part.update(file=icon_file(folder, raw["icon"], where), size=number(raw.get("size", 28), f"{where} size", 8, 300))
        return part
    part.update(text_style({**row, **raw}, fonts, where))
    if kind == "value":
        need(raw["value"] in VALUES, f"{where}: unknown value {raw['value']!r}. Possible: {', '.join(sorted(VALUES))}")
        part["source"] = raw["value"]
    else:
        part["text"] = str(raw["text"])
        need(part["text"].strip(), f"{where}: text is empty")
    return part


def resolve_item(raw, folder, fonts, weather_icons, where):
    kind = next((k for k in ITEM_KEYS if k in raw), None)
    need(kind, f"{where}: needs one of {', '.join(ITEM_KEYS)}")
    known(raw, ITEM_KEYS[kind], where)
    item = {"kind": kind, "x": number(raw.get("x"), f"{where} x"), "y": number(raw.get("y"), f"{where} y")}
    base = {**raw, "color": color(raw.get("color", "#FFFFFF"), f"{where} color")}
    if kind == "box":
        size = raw["box"]
        need(isinstance(size, list) and len(size) == 2, f"{where}: box must be [width, height]")
        item.update(w=number(size[0], f"{where} width", 1), h=number(size[1], f"{where} height", 1),
                    radius=number(raw.get("radius", 0), f"{where} radius", 0, 233), color=base["color"])
    elif kind == "row":
        need(isinstance(raw["row"], list) and raw["row"], f"{where}: row must be a list of parts")
        need(raw.get("align", "center") in ("left", "center", "right"), f"{where}: align is left, center or right")
        parts = [resolve_part(p, base, fonts, folder, f"{where}, part {n}") for n, p in enumerate(raw["row"], 1)]
        slots = [p["source"] for p in parts if p.get("source") in FROM_APPS]
        need(len(slots) <= 1, f"{where}: only one of {', '.join(sorted(FROM_APPS))} fits in a row. Use a second row for {slots[-1:]}")
        item.update(align=raw.get("align", "center"), parts=parts)
    else:
        item.update(text_style(raw, fonts, where), color=base["color"], outline=outline(raw.get("outline"), where))
        if kind == "time":
            need(raw["time"] in ("hour", "minute", "second"), f"{where}: time is hour, minute or second")
            item.update(part=raw["time"], cell=number(raw.get("cell", round(item["size"] * 0.6)), f"{where} cell", 4))
        else:
            item.update(icons=weather_icons, icon_size=number(raw.get("icon_size", 72), f"{where} icon_size", 16, 200),
                        gap=number(raw.get("gap", 10), f"{where} gap", 0, 200))
    return item


def always_on_item(raw, where):
    """The item with its always_on settings applied, or None when it is hidden."""
    if raw.get("time") == "second":
        need(raw.get("always_on", "hide") == "hide", f"{where}: seconds cannot be shown in always-on, it only updates once a minute")
        return None
    change = raw.get("always_on") or {}
    if change == "hide":
        return None
    need(isinstance(change, dict), f"{where}: always_on is hide, or a list of settings")
    need(not {"time", "box", "row", "weather", "always_on"} & set(change), f"{where}: always_on can only change settings")
    result = {**copy.deepcopy(raw), **change}
    if "row" in raw:
        parts = []
        for part in raw["row"]:
            extra = part.get("always_on") or {}
            if extra == "hide":
                continue
            need(isinstance(extra, dict), f"{where}: always_on of a part is hide, or a list of settings")
            merged = {**part, **extra}
            if "color" in change and "color" not in extra:
                merged["color"] = change["color"]
            if "icon" in part and "outline" in change and "outline" not in extra:
                merged["outline"] = change["outline"]
            parts.append(merged)
        if not parts:
            return None
        result["row"] = parts
    return result


def recolor(item, table):
    for thing in [item, *item.get("parts", [])]:
        if "color" in thing:
            thing["color"] = table.get(thing["color"], thing["color"])
    return item


def load(path):
    path = pathlib.Path(path)
    if path.is_dir():
        path = path / "face.yaml"
    need(path.is_file(), f"No design file at {path}")
    try:
        raw = yaml.safe_load(path.read_text("utf8"))
    except yaml.YAMLError as error:
        raise DesignError(f"{path.name} is not valid YAML: {error}") from None
    need(isinstance(raw, dict), f"{path.name} is empty")
    known(raw, TOP_KEYS, path.name)
    folder = path.parent
    for key in ("name", "id", "fonts", "items"):
        need(raw.get(key), f"{path.name}: {key} is missing")
    need(re.fullmatch(r"[a-z][a-z0-9_]{1,30}", str(raw["id"])), "id: use small letters, digits and _, starting with a letter")
    package = raw.get("package", f"local.watch3faces.{raw['id']}")
    need(re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", package), "package must look like local.watch3faces.my_face")
    clock = str(raw.get("clock", "auto"))
    need(clock in ("auto", "12", "24"), "clock is auto, 12 or 24")

    fonts = {}
    for name, font in raw["fonts"].items():
        need(isinstance(font, dict) and font.get("file"), f"font {name}: file is missing")
        known(font, {"file", "weight"}, f"font {name}")
        need((folder / font["file"]).is_file(), f"font {name}: no file {font['file']}")
        fonts[name] = {"file": folder / font["file"], "weight": number(font.get("weight", 400), f"font {name} weight", 1, 1000)}

    names = raw.get("names") or {}
    known(names, {"weekdays", "months"}, "names")
    weekdays, months = names.get("weekdays", WEEKDAYS), names.get("months", MONTHS)
    need(len(weekdays) == 7, "names: weekdays needs 7 names, starting with Sunday")
    need(len(months) == 12, "names: months needs 12 names")

    weather_icons = folder / raw["weather_icons"] if raw.get("weather_icons") else ICONS / "weather"
    need(weather_icons.is_dir(), f"weather_icons: no folder {raw.get('weather_icons')}")
    settings = raw.get("always_on") or {}
    known(settings, {"recolor"}, "always_on")
    table = {color(a, "recolor"): color(b, "recolor") for a, b in (settings.get("recolor") or {}).items()}

    awake, dim = [], []
    for n, item in enumerate(raw["items"], 1):
        where = f"item {n}"
        need(isinstance(item, dict), f"{where} is not a list of settings")
        awake.append(resolve_item(item, folder, fonts, weather_icons, where))
        changed = always_on_item(item, where)
        dim.append(recolor(resolve_item(changed, folder, fonts, weather_icons, where), table) if changed else None)
    spots = sum(i["kind"] == "weather" or any(p.get("source") in FROM_APPS for p in i.get("parts", [])) for i in awake)
    need(spots <= 8, f"This face has {spots} spots with weather or health data. Wear OS allows 8.")
    return Design(folder, str(raw["name"]), raw["id"], package, int(raw.get("version", 1)), clock, fonts,
                  [str(x) for x in weekdays], [str(x) for x in months], weather_icons, awake, dim)
