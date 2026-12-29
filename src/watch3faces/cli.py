"""The w3f command."""
import argparse
import pathlib
import re
import shutil
import sys

from . import __version__, android, chip, design, preview, sprites, watch, wear

STARTER = pathlib.Path(__file__).parent / "starter"
UNTESTED = """
WARNING: {model} with firmware {build} has not been tested.
The face may not work, and nobody has checked that restoring works there. You do this at your own risk.
The tool still makes a backup first, and stops when something looks different from what it knows."""


def build_face(args):
    """Builds both versions and the preview. Returns the design and the build folder."""
    face = design.load(args.face)
    out = pathlib.Path(args.out) if args.out else face.folder / "build"
    with sprites.Painter(face.fonts) as painter:
        shutil.rmtree(out / "chip", ignore_errors=True)
        chip.build(face, painter, out / "chip")
        wear.build(face, painter, out / "wear")
        rows, warnings = {}, []
        for dim in (False, True):
            rows["low-power\n" + ("always-on" if dim else "awake")], found = preview.draw_chip(painter, out / "chip", dim, preview.SAMPLES)
            warnings += found
        rows["low-power\nawake"][0].save(out / "wear/res/drawable-nodpi/preview.png")  # the picture in the watch's list of faces
        for dim in (False, True):
            rows["Wear OS\n" + ("always-on" if dim else "awake")] = preview.draw_wear(painter, out / "wear", dim, preview.SAMPLES)
    preview.sheet(rows, list(preview.SAMPLES)).save(out / "preview.png")
    for warning in dict.fromkeys(warnings):
        print("Look at this:", warning)
    print("Preview:", out / "preview.png")
    return face, out


def build(args):
    face, out = build_face(args)
    if not args.no_app:
        print("App:", android.build_app(out / "wear", out / f"{face.id}.apk"))


def new(args):
    target = pathlib.Path(args.folder)
    if target.exists() and any(target.iterdir()):
        raise android.ToolError(f"{target} already has files in it")
    name = re.sub(r"[^a-z0-9_]+", "_", target.resolve().name.lower()).strip("_")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,30}", name):
        raise android.ToolError("Start the folder name with a letter; it becomes the id of your face")
    shutil.copytree(STARTER, target, dirs_exist_ok=True)
    text = (target / "face.yaml").read_text("utf8").replace("name: Starter", f"name: {target.resolve().name}").replace("id: starter", f"id: {name}")
    (target / "face.yaml").write_text(text, "utf8")
    print(f"Made {target / 'face.yaml'}. Change it, then run: w3f build {target}")


def doctor(_):
    """Checks this computer only."""
    def browser():
        with sprites.Painter({}):
            return "ok"

    good = True
    for name, check in {"Java": android.find_java, "Android SDK": lambda: android.find_sdk()[0], "Browser": browser,
                        "adb": lambda: watch.adb("version").splitlines()[0]}.items():
        try:
            print(f"{name}: {check()}")
        except (android.ToolError, RuntimeError) as problem:
            good = False
            print(f"{name}: MISSING. {problem}")
    return 0 if good else 1


def setup(_):
    print("Signing key:", android.signing_key()[0], "\n  Keep a copy of this folder. Without the key you must remove your faces from the watch before you can update them.")
    print("Helper app:", android.build_helper())
    print("Installer for the chip:", android.build_chip_tool())


def connect(args, writes=False):
    found = watch.Watch(args.serial)
    print(f"Watch: {found.model}, firmware {found.build}" + ("" if found.known else " (not tested)"))
    if writes and not found.known:
        print(UNTESTED.format(model=found.model, build=found.build))
        if not args.untested:
            raise android.ToolError("Nothing was changed. To continue anyway, add --untested")
    found.needs_charger()
    return found


def agree(args, question):
    if args.yes:
        return
    try:
        answer = input(f"{question} Type yes to continue: ")
    except EOFError:  # nobody there to answer
        answer = ""
    if answer.strip().lower() != "yes":
        raise android.ToolError("Nothing was changed.")


def show(lines):
    for line in lines:
        print(" ", line)


def extra_files(found, args):
    return found.oneplus_files() if args.with_oneplus_files else {}


def status(args):
    found = connect(args)
    face, out = build_face(args)
    show(found.status(out / "chip", extra_files(found, args)))
    print(f"This is what it means for {face.name}: same = already on the chip, missing or different = would be written by install.")


def backup(args):
    print("Backup:", connect(args).backup())


def install(args):
    found = connect(args, writes=True)
    face, out = build_face(args)
    apk = android.build_app(out / "wear", out / f"{face.id}.apk")
    if not (android.home() / "helper.apk").exists() or not (android.home() / "chiptool.jar").exists():
        setup(args)
    if not found.backups():
        print("Backup:", found.backup())
    extra = extra_files(found, args)
    lines = found.status(out / "chip", extra)
    show(lines)
    if any(line.startswith("UNKNOWN") for line in lines):
        raise android.ToolError("There are files on the chip that are in no backup. Run w3f backup first, then install again. Nothing was changed.")
    agree(args, f"This puts {face.name} on the low-power chip and installs two apps: the face and the helper.")
    show(found.install_chip(out / "chip", extra))
    found.remember_installed(out / "chip", extra)
    found.install_app(apk)
    found.install_helper()
    print(f"Done. Restart the watch, choose {face.name} as its face, and take it off the charger to see the low-power version.")


def restore(args):
    found = connect(args, writes=True)
    if args.backup:
        chosen = found.find_backup(args.backup)
        agree(args, f"This puts the low-power face from {chosen.name} back.")
        show(found.restore_backup(chosen))
        print("Done. Restart the watch, and choose the face that belongs to it.")
        return
    agree(args, "This puts OnePlus's own low-power face back.")
    show(found.restore(args.remove_files))
    print("Done. Restart the watch. To remove the apps too: uninstall your face and Watch 3 Faces helper on the watch.")


def report(args):
    """For the issue form. Has no serial number, address or health data in it."""
    found = connect(args)
    print("\n--- copy from here ---")
    print(f"tool: {__version__}\nmodel: {found.model}\nfirmware: {found.build}\ntested before: {'yes' if found.known else 'no'}")
    print(f"Wear OS: Android {found.shell('getprop ro.build.version.release').strip()}")
    print("chip: " + "; ".join(line for line in found.chip("backup")))
    print("--- to here ---")


def parser():
    main_parser = argparse.ArgumentParser(prog="w3f", description="Make watch faces that run on the low-power chip of the OnePlus Watch 3.")
    main_parser.add_argument("--version", action="version", version=__version__)
    commands = main_parser.add_subparsers(dest="command", required=True, metavar="command")

    def command(function, text, face=False, uses_watch=False, writes=False):
        sub = commands.add_parser(function.__name__, help=text, description=text)
        sub.set_defaults(function=function)
        if face:
            sub.add_argument("face", help="folder with face.yaml")
            sub.add_argument("--out", help="where to build (default: a build folder next to face.yaml)")
        if uses_watch:
            sub.add_argument("--serial", help="ADDRESS:PORT of the watch, when more than one device is connected")
        if writes:
            sub.add_argument("--untested", action="store_true", help="continue on a model or firmware nobody has tested, at your own risk")
            sub.add_argument("--yes", action="store_true", help="do not ask for confirmation")
        return sub

    command(doctor, "check that this computer has what is needed")
    command(setup, "make your signing key and build the helper")
    command(new, "start a new face").add_argument("folder", help="new folder for the face")
    command(build, "build a face and its preview", face=True).add_argument("--no-app", action="store_true", help="skip the app; needs no Java or Android SDK")
    for function, text, writes in ((status, "compare a face with what is on the watch (changes nothing)", False), (install, "put a face on the watch", True)):
        command(function, text, face=True, uses_watch=True, writes=writes).add_argument(
            "--with-oneplus-files", action="store_true", help="also use letter files from the Distance Challenger app on your own watch")
    command(backup, "copy the chip's stand-in face to this computer (changes nothing)", uses_watch=True)
    back = command(restore, "put OnePlus's low-power face back, or the one from a backup", uses_watch=True, writes=True).add_mutually_exclusive_group()
    back.add_argument("--remove-files", action="store_true", help="also delete the files this tool put on the chip")
    back.add_argument("--backup", metavar="NAME", help="put the face from this backup back: first, last, or the name of a backup")
    command(report, "show what to send in for a watch that is not tested yet (changes nothing)", uses_watch=True)
    return main_parser


def main(arguments=None):
    args = parser().parse_args(arguments)
    try:
        return args.function(args) or 0
    except (android.ToolError, design.DesignError, RuntimeError, AssertionError) as problem:
        print(f"Error: {problem}", file=sys.stderr)
        return 1
