"""Builds the apps with Google's command line tools: the face, the helper, and the installer for the chip."""
import json
import os
import pathlib
import re
import secrets
import shutil
import subprocess
import tempfile
import zipfile

HERE = pathlib.Path(__file__).parent
WINDOWS = os.name == "nt"


class ToolError(Exception):
    """Something outside this program is missing or failed; the message is meant for the user."""


def home():
    """Keys, backups and built apps. Outside the project on purpose, so they are never published by accident."""
    folder = pathlib.Path(os.environ.get("W3F_HOME") or pathlib.Path.home() / ".watch3faces")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def run(command, **options):
    result = subprocess.run([str(c) for c in command], capture_output=True, text=True, encoding="utf8", errors="replace", check=False, **options)
    if result.returncode:
        raise ToolError(f"{pathlib.Path(str(command[0])).name} failed:\n{(result.stdout + result.stderr).strip()[-2000:]}")
    return result.stdout


def exe(name):
    return name + ".exe" if WINDOWS else name


def numbers(path):
    return [int(n) for n in re.findall(r"\d+", path.name)]


def find_java():
    for folder in (os.environ.get("W3F_JDK"), os.environ.get("JAVA_HOME")):
        if folder and (pathlib.Path(folder) / "bin" / exe("javac")).is_file():
            return pathlib.Path(folder) / "bin"
    found = shutil.which("javac")
    if found:
        return pathlib.Path(found).resolve().parent
    raise ToolError("No Java JDK found. Install JDK 17 or newer (for example from adoptium.net) and set JAVA_HOME.")


def find_sdk():
    """Returns the newest build-tools folder and android.jar."""
    user = pathlib.Path.home()
    guesses = [os.environ.get(k) for k in ("W3F_SDK", "ANDROID_HOME", "ANDROID_SDK_ROOT")]
    guesses += [user / "Library/Android/sdk", user / "Android/Sdk"]
    if os.environ.get("LOCALAPPDATA"):
        guesses.append(pathlib.Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk")
    for guess in filter(None, guesses):
        sdk = pathlib.Path(guess)
        tools = [p for p in sdk.glob("build-tools/*") if (p / exe("aapt2")).is_file() and (p / "lib/d8.jar").is_file()]
        platforms = [p for p in sdk.glob("platforms/android-*") if (p / "android.jar").is_file() and numbers(p)[0] >= 33]
        if tools and platforms:
            return max(tools, key=numbers), max(platforms, key=numbers) / "android.jar"
    raise ToolError("No Android SDK found with build-tools and platform 33 or newer. Install both with Android Studio "
                    "or Google's command line tools, and set ANDROID_HOME.")


def signing_key():
    """Your own key, made on first use. W3F_KEYSTORE and W3F_KEYSTORE_PASSWORD use an existing one instead."""
    if os.environ.get("W3F_KEYSTORE"):
        return pathlib.Path(os.environ["W3F_KEYSTORE"]), os.environ.get("W3F_KEYSTORE_PASSWORD", "")
    store, config = home() / "key.p12", home() / "key.json"
    if not store.exists():
        secret = secrets.token_urlsafe(24)
        run([find_java() / exe("keytool"), "-genkeypair", "-keystore", store, "-storetype", "PKCS12", "-alias", "watch3faces", "-keyalg", "RSA",
             "-keysize", "3072", "-validity", "10000", "-dname", "CN=watch3faces", "-storepass:env", "W3F_SECRET"], env={**os.environ, "W3F_SECRET": secret})
        config.write_text(json.dumps({"secret": secret}), "utf8")
        if not WINDOWS:
            config.chmod(0o600)
            store.chmod(0o600)
    return store, json.loads(config.read_text("utf8"))["secret"]


def compile_java(sources, work):
    """Compiles Java for the watch and returns classes.dex."""
    java, (tools, android) = find_java(), find_sdk()
    classes, jar = work / "classes", work / "classes.jar"
    run([java / exe("javac"), "--release", "11", "-Xlint:-options", "-encoding", "utf8", "-cp", android, "-d", classes, *sources])
    run([java / exe("jar"), "cf", jar, "-C", classes, "."])
    run([java / exe("java"), "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8", "--min-api", "33", "--lib", android, "--output", work, jar])
    return work / "classes.dex"


def build_app(project, out, sources=None):
    """project holds AndroidManifest.xml and res/. sources: folder with Java code, for apps that have any."""
    java, (tools, android) = find_java(), find_sdk()
    store, secret = signing_key()
    with tempfile.TemporaryDirectory() as temp:
        work = pathlib.Path(temp)
        run([tools / exe("aapt2"), "compile", "--dir", project / "res", "-o", work / "res.zip"])
        generated = work / "generated"
        run([tools / exe("aapt2"), "link", "-o", work / "raw.apk", "-I", android, "--manifest", project / "AndroidManifest.xml",
             *(["--java", generated] if sources else []), work / "res.zip"])
        if sources:
            dex = compile_java([*sources.rglob("*.java"), *generated.rglob("*.java")], work)
            with zipfile.ZipFile(work / "raw.apk", "a", zipfile.ZIP_DEFLATED) as apk:
                apk.write(dex, "classes.dex")
        run([tools / exe("zipalign"), "-f", "4", work / "raw.apk", work / "aligned.apk"])
        out.parent.mkdir(parents=True, exist_ok=True)
        run([java / exe("java"), "-jar", tools / "lib/apksigner.jar", "sign", "--v4-signing-enabled", "false", "--ks", store, "--ks-pass", "env:W3F_SECRET", "--out", out, work / "aligned.apk"],
            env={**os.environ, "W3F_SECRET": secret})
    return out


def build_helper():
    return build_app(HERE / "helper", home() / "helper.apk", HERE / "helper/src")


def build_chip_tool():
    out = home() / "chiptool.jar"
    with tempfile.TemporaryDirectory() as temp:
        dex = compile_java(sorted((HERE / "chiptool").glob("*.java")), pathlib.Path(temp))
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as jar:
            jar.write(dex, "classes.dex")
    return out
