"""The whole way from the w3f command to the chip, with a pretend adb and a pretend chip."""
import json
import os
import shutil
import subprocess
import sys

import pytest
from conftest import FACES, ROOT

from watch3faces import android, cli, watch
from watch3faces.cli import main

ORIGINAL = b"OPPO_WF\0" + bytes(0x35 - 8) + b"\x02" + bytes(256 - 0x36)
FILES = {"setting.bin": ORIGINAL, "style0.bin": b"style" * 1000, "font_en.bin": b"x" * 300}


@pytest.fixture(scope="session")
def shared(tmp_path_factory):
    """Slow things once: the pretend chip, a signing key, the apps and a built face."""
    folder = tmp_path_factory.mktemp("shared")
    java, (_, sdk) = android.find_java(), android.find_sdk()
    sources = [*(ROOT / "src/watch3faces/chiptool").glob("*.java"), ROOT / "tests/java/FakeChip.java"]
    subprocess.run([java / android.exe("javac"), "--release", "11", "-Xlint:-options", "-cp", sdk, "-d", folder / "classes", *sources], check=True)
    os.environ["W3F_HOME"] = str(folder / "home")
    assert main(["setup"]) == 0
    assert main(["build", str(FACES["starter"]), "--out", str(folder / "built")]) == 0
    return folder, java / android.exe("java"), os.pathsep.join([str(folder / "classes"), str(sdk)])


@pytest.fixture
def fake(shared, tmp_path, monkeypatch, request):
    folder, java, classes = shared
    home, root = tmp_path / "home", tmp_path / "watch"
    shutil.copytree(folder / "home", home)
    for name, data in FILES.items():
        file = root / "chip/wf/wf30" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
    (root / "disk/data/local/tmp").mkdir(parents=True)
    adb = f'"{sys.executable}" "{ROOT / "tests/fake_adb.py"}"' if os.name != "nt" else f"{sys.executable} {ROOT / 'tests/fake_adb.py'}"
    for key, value in dict(W3F_HOME=home, W3F_ADB=adb, W3F_POLL="0.01", W3F_TIMEOUT="20", FAKE_WATCH=root, FAKE_JAVA=java, FAKE_CLASSES=classes, FAKE_FAULT="").items():
        monkeypatch.setenv(key, str(value))

    if not request.node.get_closest_marker("real_build"):  # the same face every time, so build it once
        monkeypatch.setattr(cli, "build_face", lambda args: (cli.design.load(args.face), folder / "built"))
        monkeypatch.setattr(android, "build_app", lambda *_: folder / "built/starter.apk")

    class Fake:
        chip, calls = root / "chip/wf/wf30", root / "calls.txt"

        def set(self, charging=True, **props):
            base = {"ro.product.model": "OPWWE251", "ro.build.display.id": "OPWWE251_11_A.165", "ro.build.characteristics": "nosdcard,watch", "ro.serialno": "SECRETSERIAL"}
            (root / "state.json").write_text(json.dumps({"charging": charging, "props": {**base, **{k.replace("_", "."): v for k, v in props.items()}}}))

        def fault(self, text):
            monkeypatch.setenv("FAKE_FAULT", text)

        def files(self):
            return {p.relative_to(self.chip).as_posix(): p.read_bytes() for p in self.chip.rglob("*") if p.is_file()}

    result = Fake()
    result.set()
    return result


def install(tmp_path, *more):
    return main(["install", str(FACES["starter"]), "--out", str(tmp_path / "build"), "--yes", *more])


@pytest.mark.real_build
def test_install_and_restore(fake, tmp_path, capsys):
    assert install(tmp_path) == 0
    now = fake.files()
    assert now["setting.bin"][0x35] == 3 and now["aod/setting.bin"] == now["setting.bin"]
    assert {k: now[k] for k in FILES if k != "setting.bin"} == {k: v for k, v in FILES.items() if k != "setting.bin"}
    assert now["script/main.js"] == (tmp_path / "build/chip/script/main.js").read_bytes()
    assert "SECRETSERIAL" not in capsys.readouterr().out
    assert main(["restore", "--yes"]) == 0
    assert fake.files()["setting.bin"] == ORIGINAL and "script/main.js" in fake.files()
    assert main(["restore", "--yes", "--remove-files"]) == 0
    assert fake.files() == FILES


@pytest.mark.real_build
def test_second_face_replaces_the_first(fake, tmp_path):
    assert install(tmp_path) == 0
    folder = tmp_path / "other"
    assert main(["new", str(folder)]) == 0
    assert main(["install", str(folder), "--yes"]) == 0
    assert fake.files()["script/main.js"] == (folder / "build/chip/script/main.js").read_bytes()


@pytest.mark.parametrize("fault", ["refuse=1", "refuse=3", "damage=2", "damage=5", "refuse=5"])
def test_failed_write_puts_the_original_back(fake, tmp_path, capsys, fault):
    fake.fault(fault)
    assert install(tmp_path) == 1
    assert "ROLLBACK ok" in capsys.readouterr().err
    assert fake.files()["setting.bin"] == ORIGINAL
    fake.fault("")
    assert install(tmp_path) == 0  # and it can simply be tried again


@pytest.mark.parametrize("fault", ["silent=3", "stuck=3"])
def test_chip_that_stops_answering(fake, tmp_path, capsys, fault):
    fake.fault(fault)
    assert install(tmp_path) == 1
    assert "ROLLBACK failed" in capsys.readouterr().err
    assert fake.files()["setting.bin"] == ORIGINAL  # the switch to the new face is the last write


def test_update_of_an_active_face_that_fails(fake, tmp_path):
    assert install(tmp_path) == 0
    (fake.chip / "script/main.js").write_bytes(b"older")
    assert main(["backup"]) == 0
    fake.fault("damage=2")
    assert install(tmp_path) == 1
    assert fake.files()["setting.bin"] == ORIGINAL


def test_unknown_files_are_not_overwritten(fake, tmp_path, capsys):
    assert main(["backup"]) == 0
    (fake.chip / "script").mkdir()
    (fake.chip / "script/main.js").write_bytes(b"made by someone else")
    before = fake.files()
    assert install(tmp_path) == 1
    assert "in no backup" in capsys.readouterr().err and fake.files() == before
    assert main(["backup"]) == 0 and install(tmp_path) == 0


@pytest.mark.parametrize("fault", ["", "damage=4", "refuse=2"])
def test_face_from_before_this_tool_comes_back(fake, tmp_path, monkeypatch, fault):
    """Someone already had their own face on the chip. They can always get exactly that one back."""
    monkeypatch.setattr(watch, "TESTED", [{**watch.TESTED[0], "original_setting": watch.sha(ORIGINAL)}])
    active = ORIGINAL[:0x35] + b"\x03" + ORIGINAL[0x36:]
    mine = {"setting.bin": active, "aod/setting.bin": active, "script/main.js": b"my own face", "aod/script/main.js": b"my always-on",
            "res/drawable/pic.bin": b"my pictures" * 999, "res/string/font_0.bin": b"letters", "script/js_asset.js": b"names"}
    for name, data in mine.items():
        (fake.chip / name).parent.mkdir(parents=True, exist_ok=True)
        (fake.chip / name).write_bytes(data)
    before = fake.files()
    assert install(tmp_path) == 0 and fake.files() != before
    if fault:
        fake.fault(fault)
        assert main(["restore", "--backup", "first", "--yes"]) == 1
        assert fake.files()["setting.bin"] == ORIGINAL  # halfway: OnePlus's own, never a mix
        fake.fault("")
    assert main(["restore", "--backup", "first", "--yes"]) == 0
    assert fake.files() == before


@pytest.mark.parametrize("props, more, message", [
    ({"ro_build_display_id": "OPWWE251_11_A.999"}, [], "--untested"),
    ({"ro_build_characteristics": "phone"}, ["--untested"], "not a watch"),
    ({"charging": False}, [], "charger"),
])
def test_stops_before_writing(fake, tmp_path, capsys, props, more, message):
    fake.set(**props)
    assert install(tmp_path, *more) == 1
    assert message in capsys.readouterr().err and fake.files() == FILES


def test_untested_firmware_can_be_forced(fake, tmp_path, capsys):
    fake.set(ro_build_display_id="OPWWE251_11_A.999")
    assert install(tmp_path, "--untested") == 0
    assert "at your own risk" in capsys.readouterr().out


@pytest.mark.parametrize("setting", [b"something else", ORIGINAL[:0x35] + b"\x07" + ORIGINAL[0x36:], ORIGINAL[:0x35] + b"\x03" + ORIGINAL[0x36:]])
def test_strange_setting_stops_even_when_forced(fake, tmp_path, setting):
    (fake.chip / "setting.bin").write_bytes(setting)
    before = fake.files()
    assert install(tmp_path, "--untested") == 1
    assert fake.files() == before


def test_question_must_be_answered(fake, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", open(os.devnull))
    assert main(["install", str(FACES["starter"]), "--out", str(tmp_path / "build")]) == 1
    assert fake.files() == FILES


def test_status_report_and_backup_change_nothing(fake, tmp_path, capsys):
    assert main(["backup"]) == 0 and main(["report"]) == 0
    assert main(["status", str(FACES["starter"]), "--out", str(tmp_path / "build")]) == 0
    assert fake.files() == FILES
    text = capsys.readouterr().out
    assert "SECRETSERIAL" not in text and "192.0.2.10" not in text and "missing=4" in text
    saved = watch.Watch().backups()[0] / "files"
    assert {p.name: p.read_bytes() for p in saved.iterdir()} == FILES


def test_only_the_standin_folder(shared, tmp_path):
    """The tool on the watch refuses other paths, whatever it is asked."""
    folder, java, classes = shared
    chip, work = tmp_path / "chip/wf/wf30", tmp_path / "work"
    chip.mkdir(parents=True), work.mkdir()
    (chip / "setting.bin").write_bytes(ORIGINAL)
    (work / "original.bin").write_bytes(ORIGINAL)
    (work / "replaceable.txt").write_text("")
    (work / "0.bin").write_bytes(b"x")
    for path in ("../wf5/script/main.js", "/wf/wf5/setting.bin", "script/a;rm.js", "setting.bin", "a/../../b.js"):
        (work / "files.txt").write_text(f"{watch.sha(b'x')}\t{path}\t0.bin\n")
        done = subprocess.run([java, "-cp", classes, "watch3faces.FakeChip", "install", work, tmp_path / "chip"], capture_output=True, text=True)
        assert done.returncode == 1 and "ERROR" in done.stdout, path
    assert [p.name for p in chip.rglob("*")] == ["setting.bin"]
