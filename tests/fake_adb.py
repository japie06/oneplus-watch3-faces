"""Pretends to be adb with one watch. Its state is in the folder FAKE_WATCH."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

root = pathlib.Path(os.environ["FAKE_WATCH"])
state = json.loads((root / "state.json").read_text())
args = sys.argv[1:]
if args[0] == "-s":
    args = args[2:]
local = lambda p: root / "disk" / p.strip("/")


def shell(line):
    if line.startswith("getprop"):
        return state["props"].get(line.split()[1], "")
    if line == "dumpsys battery":
        return "AC powered: " + str(state["charging"]).lower()
    if line.startswith("rm -rf /data/local/tmp/watch3faces; mkdir -p"):
        shutil.rmtree(local("/data/local/tmp/watch3faces"), ignore_errors=True)
        local("/data/local/tmp/watch3faces").mkdir(parents=True)
        return ""
    if line.startswith("CLASSPATH="):
        mode = re.search(r"watch3faces\.Main (\S+)", line)[1]
        work = local("/data/local/tmp/watch3faces")
        done = subprocess.run([os.environ["FAKE_JAVA"], "-cp", os.environ["FAKE_CLASSES"], "watch3faces.FakeChip", mode, work, root / "chip", os.environ.get("FAKE_FAULT", "")],
                              capture_output=True, text=True)
        (work / "run.log").write_text(done.stdout + done.stderr)
        return ""
    if line.startswith("cat "):
        return local(line[4:]).read_text()
    if line.startswith("pm path"):
        return "package:/data/app/face.apk\n" if local("/data/app/face.apk").exists() else ""
    if line.startswith(("pm grant", "am start")):
        return ""
    raise SystemExit("unexpected command: " + line)


with (root / "calls.txt").open("a") as calls:
    calls.write(" ".join(args) + "\n")
if args[0] == "devices":
    print("List of devices attached\n192.0.2.10:5555\tdevice")
elif args[0] == "push":
    shutil.copytree(args[1], local(args[2]), dirs_exist_ok=True)
elif args[0] == "pull":
    source = local(args[1].removesuffix("/."))
    shutil.copytree(source, args[2], dirs_exist_ok=True) if source.is_dir() else shutil.copy(source, args[2])
elif args[0] == "install":
    assert pathlib.Path(args[-1]).is_file()
elif args[0] == "shell":
    print(shell(args[1]), end="")
else:
    raise SystemExit("unexpected: " + str(args))
