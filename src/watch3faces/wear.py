"""Makes the Wear OS version of the face: an app in Google's Watch Face Format, without any code in it.

Every letter is a picture with the same pixels as on the low-power chip, so that both versions look alike.
Each item is drawn twice, awake and always-on, and Wear OS switches between the two."""
import shutil
import xml.etree.ElementTree as ET

from PIL import Image

from . import SCREEN
from .chip import WEATHER_EDGE
from .design import FROM_APPS

HEALTH = "com.heytap.wearable.health/com.heytap.wearable.health.complication.wearos."
WEATHER = "com.heytap.wearable.weather/com.heytap.wearable.weather.complication.wearos."
NUMBER, TEXT = 'numberFormat("#", [COMPLICATION.RANGED_VALUE_VALUE])', "[COMPLICATION.TEXT]"
# value: (expression, letters it can contain, text behind it)
VALUE = {"steps": (NUMBER, "0123456789-", ""), "heart_rate": (TEXT, "0123456789-", ""), "calories": (TEXT, "0123456789-,.", ""),
         "uv": (NUMBER, "0123456789-", ""), "sun": (TEXT, "0123456789-:", ""), "battery": ("[BATTERY_PERCENT]", "0123456789%", "%"),
         "notifications": ("[UNREAD_NOTIFICATION_COUNT] > 99 ? 99 : [UNREAD_NOTIFICATION_COUNT]", "0123456789", ""),
         "day": ("[DAY]", "0123456789", ""),
         # one letter per name: the "letter" is a picture of the whole word
         "weekday": ('subText("ABCDEFG", [DAY_OF_WEEK] - 1, [DAY_OF_WEEK])', "ABCDEFG", ""),
         "month": ('subText("ABCDEFGHIJKL", [MONTH] - 1, [MONTH])', "ABCDEFGHIJKL", "")}
# value: (name shown on the watch, app that provides it, how it is provided)
PROVIDER = {"steps": ("Steps", HEALTH + "StepComplicationService", "RANGED_VALUE"),
            "heart_rate": ("Heart rate", HEALTH + "HeartRateComplicationService", "SHORT_TEXT"),
            "calories": ("Calories", HEALTH + "CaloriesComplicationService", "SHORT_TEXT"),
            "uv": ("UV index", WEATHER + "UVIndexProviderService", "RANGED_VALUE"),
            "sun": ("Sunrise and sunset", WEATHER + "SunriseSunsetProviderService", "SHORT_TEXT"),
            "weather": ("Weather", WEATHER + "WeatherProviderService", "SHORT_TEXT")}
LONGEST = {"steps": 5, "heart_rate": 3, "calories": 5, "uv": 2, "sun": 5, "battery": 4, "notifications": 2, "day": 2, "weekday": 1, "month": 1}


class Builder:
    def __init__(self, design, painter, out):
        self.design, self.painter, self.out = design, painter, out
        self.fonts, self.names, self.strings, self.slots = ET.Element("BitmapFonts"), {}, {"app_name": design.name}, 0

    # pictures and fonts

    def save(self, image, tint):
        """Stores a grey picture in one colour; the same picture is stored once."""
        key = (tint, image.size, image.tobytes())
        if key not in self.names:
            name = self.names[key] = f"p{len(self.names)}"
            solid = Image.new("RGBA", image.size, tint + "00")
            solid.putalpha(image)
            solid.save(self.out / "res/drawable-nodpi" / f"{name}.png", optimize=True)
        return self.names[key]

    def font(self, letters, height, tint):
        """letters: name -> grey picture. Returns the name of a font made of these pictures."""
        name = f"f{len(self.fonts)}"
        font = ET.SubElement(self.fonts, "BitmapFont", name=name)
        for letter, image in letters.items():
            ET.SubElement(font, "Character", name=letter, resource=self.save(image, tint), width=str(image.width), height=str(height))
        return name

    @staticmethod
    def fit(sprite, up, height, width=None):
        """The sprite on a picture that is as wide as the space it takes, and as high as its row."""
        image = Image.new("L", (max(1, round(sprite.adv) if width is None else width), height))
        image.paste(sprite.image, (-sprite.ox, round(up - sprite.mid)))
        return image

    # drawing

    def text(self, spans, box, height, align="CENTER"):
        x, y, w, h = box
        part = element("PartText", x=x, y=y, width=w, height=h)
        text = ET.SubElement(part, "Text", align=align, ellipsis="FALSE")
        for font, template, expression in spans:
            node = ET.SubElement(ET.SubElement(text, "BitmapFont", family=font, size=str(height)), "Template")
            node.text = template
            if expression:
                ET.SubElement(node, "Parameter", expression=expression)
        return part

    def part_sprites(self, part):
        """All pictures one part of a row can show."""
        if part["kind"] == "icon":
            return [self.painter.icon(part["file"], part["size"], part["outline"])]
        if part["kind"] == "text":
            return list(self.painter.letters(part, [part["text"]]).values())
        source = part["source"]
        texts = {"weekday": self.design.weekdays, "month": self.design.months}.get(source) or list(VALUE[source][1])
        found = self.painter.letters(part, texts)
        return [found[t] for t in texts]

    def row(self, item):
        """Returns the text element and its box, with the box in screen pixels."""
        sprites = [self.part_sprites(p) for p in item["parts"]]
        everything = [s for group in sprites for s in group]
        up = max(round(s.mid + 0.5) for s in everything)
        height = up + max(round(s.image.height - s.mid + 0.5) for s in everything)
        spans, width = [], 0
        for part, group in zip(item["parts"], sprites):
            if part["kind"] == "value":
                expression, letters, suffix = VALUE[part["source"]]
                pictures = {c: self.fit(s, up, height) for c, s in zip(letters, group)}
                template = "%s" + suffix.replace("%", "%%")
                width += max(i.width for i in pictures.values()) * LONGEST[part["source"]] + part["gap"]
                if part["gap"]:
                    pictures["z"], template = Image.new("L", (round(part["gap"]), height)), template + "z"
            else:
                expression, template = None, "i"
                pictures = {"i": self.fit(group[0], up, height, round(group[0].adv + part["gap"]))}
                width += pictures["i"].width
            spans.append((self.font(pictures, height, part["color"]), template, expression))
        width = min(SCREEN, 2 * round(width / 2) + 8)
        left = {"center": round(item["x"] - width / 2), "left": round(item["x"]), "right": round(item["x"]) - width}[item["align"]]
        box = [left, round(item["y"]) - up, width, height]
        align = {"center": "CENTER", "left": "START", "right": "END"}[item["align"]]
        return box, lambda dx, dy: [self.text(spans, (left - dx, box[1] - dy, width, height), height, align)]

    def weather(self, item):
        """The picture comes from the watch's own weather app. The text stays centred around a fixed point and
        the picture moves, so that picture and text are centred together for every temperature."""
        letters = list("0123456789-°")
        sprites = self.painter.letters(item, letters)
        digit = max(round(sprites[c].adv) for c in "0123456789")
        up = round(sprites["0"].mid + 0.5)
        height = up + round(sprites["0"].image.height - sprites["0"].mid + 0.5)
        images = {}
        for c in letters:
            wide = digit if c.isdigit() else round(sprites[c].adv)
            images[c] = Image.new("L", (wide, height))
            images[c].paste(sprites[c].image, ((wide - round(sprites[c].adv)) // 2 - sprites[c].ox, round(up - sprites[c].mid)))
        font = self.font(images, height, item["color"])
        size, edge = round(item["icon_size"]), item["icon_size"] * WEATHER_EDGE
        lead = size - edge + item["gap"]  # visible picture and the space behind it
        most = 3 * digit + images["-"].width + images["°"].width
        minus = '(subText([COMPLICATION.TEXT], 0, 1) == "-" ? 1 : 0)'
        wide = f"({images['°'].width} + {images['-'].width} * {minus} + {digit} * (textLength([COMPLICATION.TEXT]) - 1 - {minus}))"
        full = 2 * round((lead + most) / 2) + 8
        box = [round(item["x"] - full / 2), round(item["y"] - max(size, height) / 2), full, max(size, height)]

        def draw(dx, dy):
            start = item["x"] - lead / 2 - edge + 0.5 - dx
            picture = element("PartImage", x=round(start), y=round(item["y"] - size / 2) - dy, width=size, height=size, tintColor="#FF" + item["color"][1:])
            ET.SubElement(picture, "Transform", target="x", value=f"{start:.2f} - {wide} / 2")
            ET.SubElement(picture, "Image", resource="[COMPLICATION.MONOCHROMATIC_IMAGE]")
            text = self.text([(font, "%s", TEXT)], (round(item["x"] + lead / 2 - most / 2) - dx, round(item["y"]) - up - dy, most, height), height)
            return [picture, text]
        return box, draw

    def time(self, item):
        digits = self.painter.letters(item, list("0123456789"), item["cell"])
        zero, cell = digits["0"], round(item["cell"])
        height, up = zero.image.height, round(zero.mid)
        font = self.font({d: self.fit(s, up, height, cell) for d, s in digits.items()}, height, item["color"])
        box = [round(item["x"] - item["cell"]), round(item["y"] - zero.mid), 2 * cell, height]

        def draw(dx, dy):
            clock = element("DigitalClock", x=box[0] - dx, y=box[1] - dy, width=box[2], height=height)
            text = ET.SubElement(clock, "TimeText", format={"hour": "hh", "minute": "mm", "second": "ss"}[item["part"]], align="START",
                                 hourFormat={"auto": "SYNC_TO_DEVICE"}.get(self.design.clock, self.design.clock),
                                 x="0", y="0", width=str(box[2]), height=str(height))
            ET.SubElement(text, "BitmapFont", family=font, size=str(height))
            return [clock]
        return box, draw

    def box(self, item):
        box = [round(item["x"] - item["w"] / 2), round(item["y"] - item["h"] / 2), round(item["w"]), round(item["h"])]

        def draw(dx, dy):
            part = element("PartDraw", x=box[0] - dx, y=box[1] - dy, width=box[2], height=box[3])
            size = dict(x="0", y="0", width=str(box[2]), height=str(box[3]))
            radius = str(round(min(item["radius"], box[2] / 2, box[3] / 2)))
            shape = ET.SubElement(part, "RoundRectangle", cornerRadiusX=radius, cornerRadiusY=radius, **size) if item["radius"] else ET.SubElement(part, "Rectangle", **size)
            ET.SubElement(shape, "Fill", color="#FF" + item["color"][1:])
            return [part]
        return box, draw

    def item(self, scene, awake, dim):
        versions = [(v, *getattr(self, v["kind"])(v)) for v in ([awake] if awake == dim else [awake, dim]) if v]
        source = "weather" if awake["kind"] == "weather" else next((p["source"] for p in awake.get("parts", []) if p.get("source") in FROM_APPS), None)
        parent, dx, dy = scene, 0, 0
        if source:
            dx, dy = min(b[0] for _, b, _ in versions), min(b[1] for _, b, _ in versions)
            right, bottom = max(b[0] + b[2] for _, b, _ in versions), max(b[1] + b[3] for _, b, _ in versions)
            parent = self.slot(scene, source, dx, dy, right - dx, bottom - dy)
        for version, _, draw in versions:
            for part in draw(dx, dy):
                if awake != dim:  # Variant must be the first thing inside a part
                    part.set("alpha", "255" if version is awake else "0")
                    part.insert(0, element("Variant", mode="AMBIENT", target="alpha", value=0 if version is awake else 255))
                parent.append(part)

    def slot(self, scene, source, x, y, w, h):
        label, provider, kind = PROVIDER[source]
        self.strings["slot_" + source] = label
        slot = ET.SubElement(scene, "ComplicationSlot", {k: str(v) for k, v in dict(
            slotId=self.slots, displayName="slot_" + source, x=x, y=y, width=w, height=h, supportedTypes=f"{kind} EMPTY", isCustomizable="TRUE").items()})
        self.slots += 1
        ET.SubElement(slot, "DefaultProviderPolicy", primaryProvider=provider, primaryProviderType=kind, defaultSystemProvider="EMPTY", defaultSystemProviderType="EMPTY")
        ET.SubElement(slot, "BoundingBox", x="0", y="0", width=str(w), height=str(h), outlinePadding="2")
        return ET.SubElement(slot, "Complication", type=kind)


def element(tag, **settings):
    return ET.Element(tag, {k: str(v) for k, v in settings.items()})


def build(design, painter, out):
    """Writes the project for the app to out. The app itself is made by android.build_face()."""
    if out.exists():
        shutil.rmtree(out)
    for folder in ("raw", "xml", "values", "drawable-nodpi"):
        (out / "res" / folder).mkdir(parents=True)
    builder, scene = Builder(design, painter, out), element("Scene", backgroundColor="#FF000000")
    for awake, dim in zip(design.awake, design.always_on):
        builder.item(scene, awake, dim)
    face = element("WatchFace", width=SCREEN, height=SCREEN, clipShape="CIRCLE")
    ET.SubElement(face, "Metadata", key="CLOCK_TYPE", value="DIGITAL")
    ET.SubElement(face, "Metadata", key="PREVIEW_TIME", value="10:08:32")
    face.extend([builder.fonts, scene])
    write(face, out / "res/raw/watchface.xml")
    info = ET.Element("WatchFaceInfo")
    for tag, value in dict(Preview="@drawable/preview", Category="CATEGORY_EMPTY", AvailableInRetail="false", MultipleInstancesAllowed="false", Editable="true").items():
        ET.SubElement(info, tag, value=value)
    write(info, out / "res/xml/watch_face_info.xml")
    strings = ET.Element("resources")
    for name, value in builder.strings.items():
        ET.SubElement(strings, "string", name=name).text = value.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
    write(strings, out / "res/values/strings.xml")
    (out / "AndroidManifest.xml").write_text(f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{design.package}" android:versionCode="{design.version}" android:versionName="{design.version}">
  <uses-sdk android:minSdkVersion="33" android:targetSdkVersion="34"/>
  <uses-feature android:name="android.hardware.type.watch"/>
  <application android:label="@string/app_name" android:icon="@drawable/preview" android:hasCode="false">
    <property android:name="com.google.wear.watchface.format.version" android:value="1"/>
    <meta-data android:name="com.google.android.wearable.standalone" android:value="true"/>
  </application>
</manifest>
''', "utf8")


def write(root, path):
    if root.tag != "WatchFace":  # there, extra spaces inside a Template would show up on the face
        ET.indent(root)
    path.write_bytes(b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="utf-8") + b"\n")
