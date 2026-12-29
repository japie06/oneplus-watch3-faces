import shutil

import pytest
from conftest import FACES

from watch3faces import design


def change(tmp_path, *swaps):
    folder = tmp_path / "face"
    shutil.copytree(FACES["starter"], folder, ignore=shutil.ignore_patterns("build"))
    text = (folder / "face.yaml").read_text("utf8")
    for old, new in swaps:
        assert old in text
        text = text.replace(old, new, 1)
    (folder / "face.yaml").write_text(text, "utf8")
    return folder


@pytest.mark.parametrize("name", FACES)
def test_examples_load(name):
    face = design.load(FACES[name])
    assert len(face.awake) == len(face.always_on)
    assert all(i is None or i.get("part") != "second" for i in face.always_on)


@pytest.mark.parametrize("old, new, message", [
    ("value: battery", "value: batery", "unknown value 'batery'"),
    ("icon: battery", "icon: ../../secret", "icon names"),
    ("icon: battery", "icon: nothing", "no icon 'nothing'"),
    ('color: "#2ED573"', "color: green", "must look like"),
    ("x: 233", "x: 900", "from 0 to 466"),
    ("id: starter", "id: My Face", "small letters"),
    ("font: main", "font: other", "not in the fonts list"),
    ("cell: 90", "cel: 90", "unknown setting cel"),
    ("- {value: day, gap: 10}", "- {value: steps}\n      - {value: uv}", "only one of"),
    ("items:", "items:\n" + "  - {row: [{value: steps}], x: 233, y: 233, font: main, size: 20}\n" * 9, "Wear OS allows 8"),
    ("items:", "clock: 13\nitems:", "auto, 12 or 24"),
    ("name: Starter", "name: [", "not valid YAML"),
])
def test_mistakes_get_a_clear_message(tmp_path, old, new, message):
    with pytest.raises(design.DesignError, match=message.replace("(", r"\(")):
        design.load(change(tmp_path, (old, new)))


def test_seconds_never_in_always_on(tmp_path):
    folder = change(tmp_path, ("time: minute", "time: second"))
    with pytest.raises(design.DesignError, match="seconds cannot be shown"):
        design.load(folder)


def test_always_on_changes_only_always_on():
    face = design.load(FACES["dark-active"])
    awake, dim = [next(i for i in items if i and i.get("part") == "hour") for items in (face.awake, face.always_on)]
    assert (awake["x"], awake["outline"], awake["color"]) == (96, None, "#FFFFFF")
    assert (dim["x"], dim["outline"], dim["color"]) == (158, {"width": 3, "fill": 0.15}, "#C8C8C8")
