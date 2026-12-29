"""Draws both versions of a face without a watch.

Low-power version: runs the real script for the chip in a browser with a stand-in for the chip's drawing functions.
Wear OS version: draws the generated Watch Face Format file. This is our own approximation, not Google's renderer."""
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops, ImageDraw, ImageFont

from . import SCREEN
from .chip import read_pictures

NORMAL = dict(hour=7, min=37, sec=58, week=4, day=24, month=12, steps=5240, heart=64, calorie=209, temperature=7,
              weatherID=10, uvRay=3, battery=48, notify=2, sunRiseTime=522, sunSetTime=990)
SAMPLES = {
    "normal": NORMAL,
    "long values": dict(NORMAL, hour=20, min=48, sec=0, week=3, day=28, month=11, steps=28888, heart=188, calorie=8888, temperature=-18,
                        weatherID=31, uvRay=10, battery=100, notify=99),
    "no data": dict(NORMAL, hour=0, min=0, sec=0, week=0, day=1, month=1, steps=0, heart=0, calorie=0, temperature=65535, uvRay=65535,
                    battery=5, notify=0, sunRiseTime=-1, sunSetTime=-1),
    "night": dict(NORMAL, hour=23, min=5, week=6, day=30, month=5, temperature=12, weatherID=56, notify=0),
}

SIMULATOR = r"""
window.runFace = ({script, samples}) => {
  const flags = {hour:1,min:2,sec:4,mon:8,day:16,step:32,heart:64,calories:128,stress:256,temperature:512,weather:1024,battery:2048};
  const events = new Proxy({}, {get: (_, k) => String(k)});
  const int = (v, what) => { if (!Number.isInteger(v)) throw Error(what + ' is not a whole number: ' + v); return v; };
  let info = Object.assign({updataFlag: 0xffff}, samples[0]); info.hour24H = info.hour;
  const scene = []; let win = null, item = -1;
  const node = o => {
    const n = Object.assign({visible: true, item}, o);
    n.setColor = (r, g, b) => { [r, g, b].forEach(v => { if (!(v >= 0 && v <= 255)) throw Error('bad colour'); }); n.color = [r, g, b]; };
    n.setPic = i => { n.pic = int(i, 'picture'); };
    n.setLocalStyle = s => { n.style = s['main:default']; };
    scene.push(n); return n;
  };
  new Function('Image', 'View', 'Watchface', 'WindowEvent', 'WatchfaceUpdata', 'subwm', 'ImageRelativePath', script)(
    (p, pic, x, y) => node({kind: 'picture', pic: int(pic, 'picture'), x: int(x, 'x'), y: int(y, 'y')}),
    (p, x, y, w, h) => node({kind: 'box', x: int(x, 'x'), y: int(y, 'y'), w: int(w, 'w'), h: int(h, 'h')}),
    () => info, events, flags, {registerSubWindow: w => { win = w; return true; }}, () => {});
  const create = win.create; win.create = function(i) { item++; create.call(this, i); };
  const page = win.onCreate(null, 466, 466), result = [];
  for (const sample of samples) {
    Object.assign(info, sample); info.hour24H = info.hour;
    win.onEvent('timeChange');
    result.push({shift: [int(page.x, 'x'), int(page.y, 'y')], nodes: scene.filter(n => n !== page && n.visible).map(n => {
      if (n.kind === 'picture') { int(n.x, 'x'); }
      return {kind: n.kind, item: n.item, x: n.x, y: n.y, w: n.w, h: n.h, pic: n.pic, color: n.color, style: n.style};
    })});
  }
  win.onDestory();
  return result;
};
window.evaluate = ({expression, data}) => {
  const code = expression.replace(/\[([A-Z_0-9.]+)\]/g, (_, k) => { if (!(k in data)) throw Error('unknown ' + k); return JSON.stringify(data[k]); });
  return new Function('numberFormat', 'subText', 'textLength', 'return ' + code)((f, v) => String(Math.round(v)), (s, a, b) => s.substring(a, b), s => s.length);
};
"""


def circle():
    big = Image.new("L", (SCREEN * 4, SCREEN * 4))
    ImageDraw.Draw(big).ellipse((0, 0, SCREEN * 4 - 1, SCREEN * 4 - 1), fill=255)
    return big.resize((SCREEN, SCREEN), Image.LANCZOS)


def rounded(w, h, radius):
    big = Image.new("L", (w * 4, h * 4))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), radius=radius * 4, fill=255)
    return big.resize((w, h), Image.LANCZOS)


def add_light(image, layer, x, y):
    image.paste(layer.convert("RGB"), (x, y), layer.getchannel("A"))


def draw_chip(painter, folder, always_on, samples):
    """One picture per sample, and what is wrong with the layout (texts that overlap or fall off the screen)."""
    script = (folder / ("aod/script/main.js" if always_on else "script/main.js")).read_text("ascii")
    pictures = read_pictures((folder / "res/drawable/pic.bin").read_bytes())
    painter.page.add_script_tag(content=SIMULATOR)
    images, warnings = [], []
    names = list(samples)
    for name, scene in zip(names, painter.page.evaluate("a => runFace(a)", {"script": script, "samples": list(samples.values())})):
        image, boxes = Image.new("RGB", (SCREEN, SCREEN)), {}
        for n in scene["nodes"]:
            if n["kind"] == "picture":
                mask = pictures[n["pic"]]
                image.paste(tuple(n["color"]), (n["x"], n["y"]), mask)
                area = mask.point(lambda v: 255 if v > 40 else 0).getbbox()
            else:
                mask, c = rounded(n["w"], n["h"], n["style"]["radius"]), n["style"]["bg-color"]
                image.paste((c >> 16, c >> 8 & 255, c & 255), (n["x"], n["y"]), mask)
                area = None  # a box may lie behind something on purpose
            if area:
                a = (n["x"] + area[0], n["y"] + area[1], n["x"] + area[2], n["y"] + area[3])
                b = boxes.get(n["item"], a)
                boxes[n["item"]] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
        images.append(image)
        warnings += [f"{'always-on' if always_on else 'awake'}, {name}: {w}" for w in layout_warnings(boxes)]
    return images, warnings


def layout_warnings(boxes):
    middle, found = SCREEN / 2, []
    for i, a in boxes.items():
        if any((x - middle) ** 2 + (y - middle) ** 2 > (middle - 1) ** 2 for x in (a[0], a[2]) for y in (a[1], a[3])):
            found.append(f"part {i + 1} on the screen reaches the edge")
        for j, b in boxes.items():
            if j > i and min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1]):
                found.append(f"parts {i + 1} and {j + 1} on the screen overlap")
    return found


def wear_data(s):
    weather = "--" if s["temperature"] == 65535 else f"{s['temperature']}°"
    sun = "--" if s["sunRiseTime"] < 0 else "{:02}:{:02}".format(*divmod(s["sunSetTime"] if s["sunRiseTime"] <= s["hour"] * 60 + s["min"] < s["sunSetTime"] else s["sunRiseTime"], 60))
    return {"BATTERY_PERCENT": s["battery"], "UNREAD_NOTIFICATION_COUNT": s["notify"], "DAY": s["day"], "DAY_OF_WEEK": s["week"] + 1, "MONTH": s["month"],
            "hh": f"{s['hour']:02}", "mm": f"{s['min']:02}", "ss": f"{s['sec']:02}",
            "slots": {"slot_steps": ("", s["steps"]), "slot_heart_rate": ("--" if s["heart"] < 10 else str(s["heart"]), 0), "slot_calories": (str(s["calorie"]), 0),
                      "slot_uv": ("", 0 if s["uvRay"] == 65535 else s["uvRay"]), "slot_weather": (weather, 0), "slot_sun": (sun, 0)}}


def draw_wear(painter, folder, always_on, samples):
    painter.page.add_script_tag(content=SIMULATOR)
    root = ET.parse(folder / "res/raw/watchface.xml").getroot()
    load = lambda name: Image.open(folder / "res/drawable-nodpi" / f"{name}.png").convert("RGBA")
    fonts = {f.get("name"): {c.get("name"): load(c.get("resource")) for c in f} for f in root.find("BitmapFonts")}
    images = []
    for sample in samples.values():
        image, data = Image.new("RGB", (SCREEN, SCREEN)), wear_data(sample)
        value = lambda e: painter.page.evaluate("a => evaluate(a)", {"expression": e, "data": {k: v for k, v in data.items() if k != "slots"}})

        def line(texts, x, y, w, align):
            glyphs = [fonts[f][c] for f, t in texts for c in t]
            total = sum(g.width for g in glyphs)
            if total > w:
                raise AssertionError(f"text is wider than its space: {total} > {w}: {texts}")
            x += {"CENTER": (w - total) // 2, "START": 0, "END": w - total}[align]
            for g in glyphs:
                add_light(image, g, x, y)
                x += g.width

        def draw(node, dx, dy):
            x, y, w, h = (int(node.get(k, 0)) for k in ("x", "y", "width", "height"))
            if node.tag == "ComplicationSlot":
                data["COMPLICATION.TEXT"], data["COMPLICATION.RANGED_VALUE_VALUE"] = data["slots"][node.get("displayName")]
                for child in node.find("Complication"):
                    draw(child, x, y)
                return
            variant = node.find("Variant")
            if (int(variant.get("value")) if always_on and variant is not None else int(node.get("alpha", 255))) == 0:
                return
            x, y = x + dx, y + dy
            if node.tag == "PartText":
                texts = []
                for font in node.find("Text"):
                    template = font.find("Template")
                    p = template.find("Parameter")
                    shown = "" if p is None else str(value(p.get("expression")))
                    full = (template.text or "") + ("" if p is None else p.tail or "")
                    texts.append((font.get("family"), full.replace("%s", shown).replace("%%", "%")))
                line(texts, x, y, w, node.find("Text").get("align"))
            elif node.tag == "DigitalClock":
                text = node.find("TimeText")
                line([(text.find("BitmapFont").get("family"), data[text.get("format")])], x, y, w, "START")
            elif node.tag == "PartDraw":
                shape = node[-1]
                image.paste("#" + shape.find("Fill").get("color")[3:], (x, y), rounded(w, h, int(shape.get("cornerRadiusX", 0))))
            elif node.tag == "PartImage":
                x = dx + int(value(node.find("Transform").get("value")))
                if data["COMPLICATION.TEXT"] != "--":  # stands for the picture from the weather app
                    ImageDraw.Draw(image).rounded_rectangle((x + w * .09, y + h * .17, x + w * .91, y + h * .83), 9, outline=node.get("tintColor")[0] + node.get("tintColor")[3:], width=4)

        for node in root.find("Scene"):
            draw(node, 0, 0)
        images.append(image)
    return images


def sheet(rows, names):
    """All pictures in one, with labels. rows: label -> pictures"""
    mask, step, side = circle(), SCREEN + 14, 150
    result = Image.new("RGB", (side + step * len(names), 34 + step * len(rows)), "#46465F")
    draw, font = ImageDraw.Draw(result), ImageFont.load_default(18)
    for c, name in enumerate(names):
        draw.text((side + step * c + step / 2, 17), name, fill="white", anchor="mm", font=font)
    for r, (label, images) in enumerate(rows.items()):
        draw.multiline_text((side / 2, 34 + step * r + step / 2), label, fill="white", anchor="mm", align="center", font=font)
        for c, image in enumerate(images):
            result.paste(image, (side + step * c + 7, 34 + step * r + 7), mask)
    return result


def difference(a, b):
    """Largest and average difference between two pictures, 0-255."""
    values = ImageChops.difference(a.convert("L"), b.convert("L"))
    histogram = values.histogram()
    return values.getextrema()[1], sum(i * n for i, n in enumerate(histogram)) / sum(histogram)
