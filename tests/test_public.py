"""The check that keeps secrets, personal data and OnePlus files out of the project."""
import importlib.util

import pytest
from conftest import ROOT

spec = importlib.util.spec_from_file_location("check_public", ROOT / "tools/check_public.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


@pytest.mark.parametrize("name, data", [
    ("key.jks", b""), ("app.apk", b""), ("backup/setting.bin", b""), ("run.log", b""), ("fonts/DIN.ttf", b""),
    ("a.txt", b"-----BEGIN RSA PRIVATE" + b" KEY-----"), ("a.sh", b"--ks-pass pass:" + b"secret99"), ("a.txt", b"me@" + b"mail.nl"),
    ("a.md", b"adb connect 192.168." + b"1.20:5555"), ("a.py", b"C:" + b"\\Users\\me"), ("a.js", "//\u8bbe\u7f6e".encode()),
    ("a.txt", b"OPPO_WF" + b"\x00"), ("a.png", b"\x89PNG tEXt"), ("a.md", b"my NAME here"), ("big.svg", b" " * 1_000_001),
])
def test_blocks(name, data):
    assert list(check.problems(name, data, ["name"]))


def test_allows_normal_files():
    assert not list(check.problems("docs/a.md", b"adb connect ADDRESS:PORT, 192.0.2.10, 1.2.3.4", []))
