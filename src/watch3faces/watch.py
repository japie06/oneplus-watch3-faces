"""Everything that talks to the watch through adb. Nothing is written without a backup of what is there now."""
import datetime
import hashlib
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import zipfile

from . import android
from .android import ToolError

TEMP = "/data/local/tmp/watch3faces"
HELPER = "local.watch3faces.helper"
STOCK_FACE = "com.oplus.wearos.watchface.lichengtiaozhanzhe"  # Distance Challenger
TYPE, PICTURES, SCRIPT = 0x35, 2, 3  # see Installer.java
TESTED = json.loads((android.HERE / "tested.json").read_text("utf8"))

sha = lambda data: hashlib.sha256(data).hexdigest()


def adb_command():
    return shlex.split(os.environ["W3F_ADB"], posix=os.name != "nt") if os.environ.get("W3F_ADB") else ["adb"]


def adb(*args, check=True, timeout=300):
    try:
        result = subprocess.run([*adb_command(), *map(str, args)], capture_output=True, text=True, encoding="utf8", errors="replace", timeout=timeout, check=False)
    except FileNotFoundError:
        raise ToolError("adb was not found. Install Android platform-tools and put them on your PATH.") from None
    except subprocess.TimeoutExpired:
        if check:
            raise ToolError("The watch did not answer in time.") from None
        return ""
    if check and result.returncode:
        raise ToolError(f"adb {args[0] if args[0] != '-s' else args[2]} failed: {(result.stderr or result.stdout).strip()[-600:]}")
    return result.stdout


class Watch:
    def __init__(self, serial=None):
        if not serial:
            found = re.findall(r"^(\S+)\s+device\b", adb("devices"), re.M)
            if len(found) != 1:
                raise ToolError(("No watch connected. Turn on Wireless debugging on the watch and run: adb connect ADDRESS:PORT" if not found else
                                 "More than one device is connected. Say which one with --serial (see: adb devices)"))
            serial = found[0]
        self.serial = serial
        self.model, self.build, kind, number = (self.shell(f"getprop {p}").strip() for p in
                                                ("ro.product.model", "ro.build.display.id", "ro.build.characteristics", "ro.serialno"))
        if not self.model:
            raise ToolError("The watch is not reachable.")
        if "watch" not in kind:
            raise ToolError(f"{self.model} is not a watch. Nothing was changed.")
        self.known = next((t for t in TESTED if t["model"] == self.model and t["build"] == self.build), None)
        # the serial number itself is not stored anywhere
        self.folder = android.home() / "watches" / sha(f"watch3faces {self.model} {number}".encode())[:12]
        self.folder.mkdir(parents=True, exist_ok=True)

    def adb(self, *args, **options):
        return adb("-s", self.serial, *args, **options)

    def shell(self, command, **options):
        return self.adb("shell", command, **options)

    def needs_charger(self):
        if "powered: true" not in self.shell("dumpsys battery"):
            raise ToolError("Put the watch on its charger first. Off the charger, Wi-Fi drops as soon as the low-power chip takes over.")

    # the chip

    def chip(self, mode, files=None):
        """Runs the installer on the watch. files: name -> bytes for its work folder. Returns the RESULT lines."""
        tool = android.home() / "chiptool.jar"
        if not tool.exists():
            raise ToolError("Run first: w3f setup")
        self.shell(f"rm -rf {TEMP}; mkdir -p {TEMP}")
        with tempfile.TemporaryDirectory() as temp:
            for name, data in (files or {}).items():
                (pathlib.Path(temp) / name).write_bytes(data)
            shutil.copy(tool, temp)
            self.adb("push", f"{temp}/.", f"{TEMP}/")
        # runs on its own, so that a dropped connection cannot stop it halfway
        self.shell(f"CLASSPATH={TEMP}/chiptool.jar nohup setsid app_process / watch3faces.Main {mode} {TEMP} > {TEMP}/run.log 2>&1 < /dev/null &")
        end = time.time() + float(os.environ.get("W3F_TIMEOUT", 900))
        lines = []
        while time.time() < end:
            log = self.shell(f"cat {TEMP}/run.log", check=False, timeout=30)
            lines = [m.strip() for m in re.findall(r"^RESULT (.*)$", log, re.M)]
            if any(re.match(r"DONE|ERROR|ROLLBACK (ok|failed)", line) for line in lines):
                return lines
            time.sleep(float(os.environ.get("W3F_POLL", 2)))
        raise ToolError(f"No end result from the chip yet. Keep the watch on its charger, reconnect and look at {TEMP}/run.log on the watch before you try again. "
                        f"Last lines: {lines[-3:]}")

    @staticmethod
    def expect(lines, mode):
        if f"DONE {mode}" not in lines:
            raise ToolError(f"{mode} did not succeed:\n  " + "\n  ".join(lines))
        return lines

    # backups

    def backups(self):
        return sorted(p for p in self.folder.glob("backup-*") if (p / "backup.json").exists())

    def backup(self):
        """Copies the whole stand-in folder of the chip to this computer and checks the copy."""
        self.expect(self.chip("backup"), "backup")
        folder = self.folder / f"backup-{datetime.datetime.now():%Y%m%d-%H%M%S}"
        with tempfile.TemporaryDirectory() as temp:
            self.adb("pull", f"{TEMP}/.", temp)
            index = {}
            for line in (pathlib.Path(temp) / "backup.txt").read_text("utf8").splitlines():
                digest, path, name = line.split("\t")
                data = (pathlib.Path(temp) / name).read_bytes()
                if sha(data) != digest or not re.fullmatch(r"([a-z0-9_]+/)*[a-z0-9_]+\.(js|bin)", path):
                    raise ToolError(f"The backup of {path} is damaged. Nothing was changed on the watch.")
                target = folder / "files" / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                index[path] = digest
            self.remember_original((folder / "files/setting.bin").read_bytes())
            (folder / "backup.json").write_text(json.dumps({"model": self.model, "build": self.build, "files": index}, indent=1), "utf8")
        return folder

    def remember_original(self, setting):
        """Keeps OnePlus's own setting.bin. If a script face is already active, only one byte differs from the original."""
        if len(setting) != 256 or not setting.startswith(b"OPPO_WF\0") or setting[TYPE] not in (PICTURES, SCRIPT):
            raise ToolError("setting.bin on this watch looks different from what this tool knows. Nothing was changed.")
        original = setting[:TYPE] + bytes([PICTURES]) + setting[TYPE + 1:]
        store = self.folder / "original.bin"
        if store.exists() and store.read_bytes() == original:
            return
        if setting[TYPE] != PICTURES and not (self.known and sha(original) == self.known["original_setting"]):
            raise ToolError("Another face is already installed on the chip and OnePlus's original is not known for this firmware. Put the original back first.")
        store.write_bytes(original)

    def original(self):
        store = self.folder / "original.bin"
        if not self.backups() or not store.exists():
            raise ToolError("There is no backup of this watch yet. Run: w3f backup")
        return store.read_bytes()

    def replaceable(self):
        """Hashes of files that may be overwritten: those in a backup, and those this tool made."""
        found = {d for b in self.backups() for d in json.loads((b / "backup.json").read_text("utf8"))["files"].values()}
        made = self.folder / "made.txt"
        return found | set(made.read_text("utf8").split() if made.exists() else [])

    # faces

    def package(self, chip_folder, extra=None):
        """What the installer needs on the watch for one face."""
        original = self.original()
        files = {p.relative_to(chip_folder).as_posix(): p.read_bytes() for p in sorted(chip_folder.rglob("*")) if p.is_file()}
        files.pop("setting.bin", None)  # in a backup; the installer makes it from the original
        files["aod/setting.bin"] = original[:TYPE] + bytes([SCRIPT]) + original[TYPE + 1:]
        files.update(extra or {})
        result, lines = {"original.bin": original, "replaceable.txt": "\n".join(sorted(self.replaceable())).encode()}, []
        for n, (path, data) in enumerate(files.items()):
            result[f"{n}.bin"] = data
            lines.append(f"{sha(data)}\t{path}\t{n}.bin")
        result["files.txt"] = ("\n".join(lines) + "\n").encode()
        return result

    def status(self, chip_folder, extra=None):
        return self.expect(self.chip("status", self.package(chip_folder, extra)), "status")

    def install_chip(self, chip_folder, extra=None):
        package = self.package(chip_folder, extra)
        with (self.folder / "made.txt").open("a", encoding="utf8") as made:  # first, so that a half-finished install can be repeated
            made.writelines(line.split("\t")[0] + "\n" for line in package["files.txt"].decode().splitlines())
        lines = self.chip("install", package)
        with (self.folder / "made.txt").open("a", encoding="utf8") as made:
            made.writelines(line.split()[1] + "\n" for line in lines if line.startswith("LEFT "))
        return self.expect(lines, "install")

    def restore(self, remove=False):
        """Makes OnePlus's stand-in active again; with remove also deletes files that were not there in the first backup."""
        first = json.loads((self.backups()[0] / "backup.json").read_text("utf8"))["files"] if self.backups() else {}
        original = self.original()
        made = (self.folder / "made.txt").read_text("utf8").split() if (self.folder / "made.txt").exists() else []
        last = json.loads((self.folder / "installed.json").read_text("utf8")) if (self.folder / "installed.json").exists() else {}
        lines = "".join(f"{d}\t{p}\t-\n" for p, d in last.items() if p not in first)
        package = {"original.bin": original, "replaceable.txt": "\n".join(made).encode(), "files.txt": lines.encode()}
        return self.expect(self.chip("restore-remove" if remove else "restore", package), "restore")

    def find_backup(self, name):
        """first = how the watch was before this tool changed anything."""
        found = self.backups()
        if not found:
            raise ToolError("There is no backup of this watch yet.")
        chosen = {"first": found[0], "last": found[-1]}.get(name) or next((b for b in found if b.name == name), None)
        if not chosen:
            raise ToolError(f"No backup {name}. There are: first, last, {', '.join(b.name for b in found)}")
        for path, digest in json.loads((chosen / "backup.json").read_text("utf8"))["files"].items():
            if not (chosen / "files" / path).is_file() or sha((chosen / "files" / path).read_bytes()) != digest:
                raise ToolError(f"{path} in {chosen} is missing or changed. Nothing was changed on the watch.")
        return chosen

    def restore_backup(self, backup):
        """Puts the low-power face from a backup back, whoever made it."""
        if (backup / "files/setting.bin").read_bytes()[TYPE] == PICTURES:  # OnePlus's own stand-in was active then
            return self.restore()
        return self.install_chip(backup / "files")

    def remember_installed(self, chip_folder, extra=None):
        store = self.folder / "installed.json"
        known = json.loads(store.read_text("utf8")) if store.exists() else {}
        for line in self.package(chip_folder, extra)["files.txt"].decode().splitlines():
            digest, path, _ = line.split("\t")
            known[path] = digest
        store.write_text(json.dumps(known, indent=1), "utf8")

    def oneplus_files(self):
        """Letter files and names from the Distance Challenger app on this watch. They stay on your own computer."""
        found = re.search(r"package:(\S+\.apk)", self.shell(f"pm path {STOCK_FACE}", check=False))
        if not found:
            raise ToolError("Distance Challenger is not on this watch. Install that face from the OnePlus app first.")
        with tempfile.TemporaryDirectory() as temp:
            local = pathlib.Path(temp) / "face.apk"
            self.adb("pull", found[1], local)
            with zipfile.ZipFile(local) as apk:
                root = "assets/mcu-466x466/"
                result = {n[len(root):]: apk.read(n) for n in apk.namelist() if re.fullmatch(root + r"(aod/)?(res/string/[a-z0-9_]+\.bin|script/js_asset\.js)", n)}
        if not result:
            raise ToolError("Distance Challenger on this watch has no files for a 466 x 466 chip face.")
        return result

    # apps

    def install_app(self, apk):
        self.adb("install", "-r", apk)

    def install_helper(self):
        self.install_app(android.home() / "helper.apk")
        self.shell(f"pm grant {HELPER} android.permission.WRITE_SECURE_SETTINGS")
        self.shell(f"am start -n {HELPER}/.MainActivity")
