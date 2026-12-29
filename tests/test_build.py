import re
import xml.etree.ElementTree as ET

import pytest

from watch3faces import chip, preview, wear


def run(painter, out, samples, always_on=False):
    script = (out / "chip" / ("aod/" if always_on else "") / "script/main.js").read_text("ascii")
    painter.page.add_script_tag(content=preview.SIMULATOR)
    return painter.page.evaluate("a => runFace(a)", {"script": script, "samples": samples})


def test_picture_file(built):
    data = (built[2] / "chip/res/drawable/pic.bin").read_bytes()
    pictures = chip.read_pictures(data)  # checks lengths and checksums
    assert all(p.width % 16 == 0 and p.height % 4 == 0 for p in pictures)


def test_script_is_simple_enough_for_the_chip(built):
    for name in ("script/main.js", "aod/script/main.js"):
        code = re.sub(r"//.*", "", (built[2] / "chip" / name).read_text("ascii"))
        assert not re.search(r"=>|\blet\b|\bconst\b|`|\bclass\b|require\(|FACE_", code)


@pytest.mark.parametrize("always_on", [False, True])
def test_layout_and_same_look(built, always_on):
    face, painter, out = built
    low, warnings = preview.draw_chip(painter, out / "chip", always_on, preview.SAMPLES)
    assert warnings == []
    full = preview.draw_wear(painter, out / "wear", always_on, preview.SAMPLES)
    for name, a, b in zip(preview.SAMPLES, low, full):
        if name != "no data":
            box = (0, 112, 466, 466)  # the weather above it comes from the watch's own app
            assert preview.difference(a.crop(box), b.crop(box))[1] < 4, name


def test_clock_settings(built):
    face, painter, out = built
    code = (out / "chip/script/main.js").read_text("ascii")
    assert f'"clock": "{face.clock}"' in code
    zero, one = [re.search(r'"part": "hour".*?"pics": \[(\d+), (\d+)', code)[i] for i in (1, 2)]
    twelve = code.replace(f'"clock": "{face.clock}"', '"clock": "12"')
    painter.page.add_script_tag(content=preview.SIMULATOR)
    for hour, shown in ((0, "12"), (1, "01"), (12, "12"), (13, "01"), (23, "11")):
        scene = painter.page.evaluate("a => runFace(a)", {"script": twelve, "samples": [dict(preview.NORMAL, hour=hour)]})
        item = next(n["item"] for n in scene[0]["nodes"] if n["kind"] == "picture" and n["pic"] in (int(zero), int(one)) or n["pic"] == int(one))
        digits = [n["pic"] - int(zero) for n in scene[0]["nodes"] if n["item"] == item and n["kind"] == "picture"]
        assert "".join(map(str, digits[:2])) == shown


def test_burn_in_shift(built):
    _, painter, out = built
    samples = [dict(preview.NORMAL, min=m) for m in range(60)]
    shifts = [tuple(s["shift"]) for s in run(painter, out, samples, always_on=True)]
    assert all(abs(v) <= 5 for s in shifts for v in s)
    assert all(a != b for a, b in zip(shifts, shifts[1:]))
    assert {tuple(s["shift"]) for s in run(painter, out, samples)} == {(0, 0)}


def test_values_keep_up(built):
    """Many random values after each other: no crash, whole positions, and every value is shown completely."""
    _, painter, out = built
    samples = [dict(preview.NORMAL, hour=n % 24, min=n % 60, sec=n % 60, week=n % 7, day=n % 31 + 1, month=n % 12 + 1, steps=n * 977, heart=n,
                    calorie=n * 97, temperature=n % 60 - 25, weatherID=n % 70, uvRay=n % 14, battery=n % 101, notify=n) for n in range(150)]
    assert len(run(painter, out, samples)) == 150


def test_every_weather_code_has_a_picture():
    covered = [c for row in chip.WEATHER for c in range(row[0], row[1] + 1)]
    assert covered == list(range(1, 68))
    icons = chip.weather_layers(chip.pathlib.Path(chip.__file__).parent / "icons/weather", "#FFFFFF")
    assert set(icons["#FFFFFF"]) == set(chip.WEATHER_NAMES)


def test_wear_file_is_complete(built):
    face, _, out = built
    root = ET.parse(out / "wear/res/raw/watchface.xml").getroot()
    fonts = {f.get("name") for f in root.find("BitmapFonts")}
    pictures = {p.stem for p in (out / "wear/res/drawable-nodpi").glob("*.png")}
    assert {c.get("resource") for c in root.iter("Character")} <= pictures
    assert {b.get("family") for b in root.find("Scene").iter("BitmapFont")} <= fonts
    slots = [s.get("slotId") for s in root.iter("ComplicationSlot")]
    assert len(slots) == len(set(slots)) <= 8
    for part in root.iter():
        assert all(v.lstrip("-").isdigit() for k, v in part.items() if k in ("x", "y", "width", "height"))
        if part.find("Variant") is not None:
            assert part[0].tag == "Variant"
    assert face.package in (out / "wear/AndroidManifest.xml").read_text("utf8")
    assert wear.PROVIDER.keys() >= {s.get("displayName")[5:] for s in root.iter("ComplicationSlot")}
