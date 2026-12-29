"""Stops secrets, personal data and OnePlus files from being committed.

python tools/check_public.py             checks every file git knows about
python tools/check_public.py --staged    checks what is about to be committed (the git hook does this)

Your own name, addresses and so on belong in a private word list, one per line, OUTSIDE this project:
git config watch3faces.privatewords /path/to/private-words.txt
"""
import pathlib
import re
import subprocess
import sys

BLOCKED_TYPES = {".jks", ".keystore", ".p12", ".pem", ".apk", ".aab", ".jar", ".dex", ".class", ".bin",
                 ".log", ".pkl", ".env", ".csv", ".db", ".mp4", ".zip"}
FONTS_ALLOWED = {"Figtree.ttf", "SofiaSans.ttf"}
MAX_BYTES = 1_000_000
PATTERNS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "access token": r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|sk-[A-Za-z0-9-]{20,}|AKIA[0-9A-Z]{16})\b",
    "password": r"(?i)(pass:|password\s*=\s*|passwd\s*=\s*)[\"']?[A-Za-z0-9]{6,}",
    "email address": r"[\w.+-]+@(?!users\.noreply\.github\.com|example\.)[\w-]+\.[a-z]{2,}\b",
    "network address": r"\b(?:10|127|169|172|192)\.\d{1,3}\.\d{1,3}\.\d{1,3}\b(?<!192\.0\.2\.10)",
    "own folder": r"(?i)\b[a-z]:[\\/]+(users|onedrive|tools)\b|/home/(?!runner)\w+/|/Users/\w+/",
    "private link": r"claude\.ai/(artifact|chat|code)/",
}
# Contents that only OnePlus's own watch files have.
VENDOR_BYTES = [b"OPPO_WF\x00", "设置".encode(), b"lichengtiaozhanzhe:"]


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=False).stdout


def problems(name, data, words):
    """Yields what is wrong with one file."""
    path = pathlib.PurePosixPath(name)
    if path.suffix.lower() in BLOCKED_TYPES or path.name.startswith(".env"):
        yield "this type of file is never published"
    if path.suffix.lower() in (".ttf", ".otf") and path.name not in FONTS_ALLOWED:
        yield "font without a checked licence"
    if len(data) > MAX_BYTES:
        yield f"larger than {MAX_BYTES} bytes"
    if path.name == "check_public.py":
        return
    if any(v in data for v in VENDOR_BYTES):
        yield "contains OnePlus's own code or data"
    if path.suffix.lower() == ".png" and re.search(rb"(tEXt|iTXt|zTXt|eXIf)", data):
        yield "picture with hidden information in it"
    if path.suffix.lower() in (".ttf", ".png"):
        return
    text = data.decode("utf8", "replace")
    for what, pattern in PATTERNS.items():
        if path.name.startswith("OFL-") and what == "email address":
            continue
        for match in re.finditer(pattern, text):
            yield f"{what} on line {text.count(chr(10), 0, match.start()) + 1}"
    for word in words:
        if word.lower() in text.lower() or word.lower() in name.lower():
            yield "a word from your private list"  # the word itself is not shown, logs can be public too


def main():
    staged = "--staged" in sys.argv
    listed = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z") if staged else git("ls-files", "-z")
    file = git("config", "watch3faces.privatewords").decode().strip()
    if file and not pathlib.Path(file).is_file():
        sys.exit(f"Private word list not found: {file}")
    words = [w.strip() for w in pathlib.Path(file).read_text("utf8").splitlines() if w.strip()] if file else []
    bad = 0
    names = [n for n in listed.decode().split("\0") if n]
    for name in names:
        for problem in problems(name, git("show", f":{name}"), words):
            print(f"{name}: {problem}")
            bad += 1
    print(f"Checked {len(names)} files, {bad} problems" + ("" if words else " (no private word list set)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
