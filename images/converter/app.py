"""Converts one file the portal cannot read into one it can.

As a function it is handed two addresses, each signed for one use by a
function that is trusted where this one is not:

    {"get": "<address to fetch the original from>",
     "put": "<address to store the converted copy at>",
     "name": "<the original's own name, for its kind only>"}

It fetches, converts in /tmp, stores, and says what it made. It has no
permissions of its own and no way out to the internet: if a file takes this
process over, the one thing it can read is itself.

What kind a file is is decided from its first bytes, never from its name
alone: a name can say .docx over a file that is something else.

Run by hand for testing, with no addresses and no network:

    python app.py <file> <folder to write into>
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

SECONDS = int(os.environ.get("CONVERT_SECONDS", "600"))
MAX_BYTES = int(os.environ.get("CONVERT_MAX_BYTES", str(200 * 1024 * 1024)))

OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # Word, Excel and PowerPoint before 2007
ZIP = b"PK\x03\x04"  # every modern office file
RTF = b"{\\rtf"

# What each kind becomes, and the LibreOffice filter that makes it.
OFFICE = {
    "text": ("docx", "docx:MS Word 2007 XML"),
    # A spreadsheet becomes pages, as it would print: the portal reads pages, not cells.
    "sheet": ("pdf", "pdf"),
    "slides": ("pdf", "pdf"),
}
BY_NAME = {
    "doc": "text",
    "dot": "text",
    "rtf": "text",
    "odt": "text",
    "xls": "sheet",
    "xlt": "sheet",
    "ods": "sheet",
    "ppt": "slides",
    "pps": "slides",
    "pptx": "slides",
    "odp": "slides",
}
ODF = {
    "application/vnd.oasis.opendocument.text": "text",
    "application/vnd.oasis.opendocument.spreadsheet": "sheet",
    "application/vnd.oasis.opendocument.presentation": "slides",
}


class Refused(Exception):
    """A file that is not converted, and why, in a word a person can be shown."""


def kind_of(path: str, name: str) -> str:
    """What a file is, from what is in it. Its name only settles which kind of old office file it is."""
    with open(path, "rb") as file:
        head = file.read(64)
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heim", b"heis", b"hevc"):
        return "photo"
    if head.startswith(RTF):
        return "text"
    if head.startswith(OLE):
        # One container for all three; the name says which. A wrong name still
        # converts, as whatever LibreOffice finds inside.
        return BY_NAME.get(extension, "text")
    if head.startswith(ZIP):
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
                if "mimetype" in names:
                    found = ODF.get(archive.read("mimetype").decode("ascii", "replace").strip())
                    if found:
                        return found
                if any(name.startswith("ppt/") for name in names):
                    return "slides"
        except zipfile.BadZipFile:
            raise Refused("damaged") from None
        raise Refused("already-modern")
    raise Refused("kind-not-converted")


def convert(path: str, name: str, into: str) -> str:
    """Converts one file and returns where the copy is. Raises Refused with the reason if it is not converted."""
    if os.path.getsize(path) > MAX_BYTES:
        raise Refused("too-large")
    kind = kind_of(path, name)
    stem = os.path.splitext(os.path.basename(name))[0] or "converted"

    if kind == "photo":
        out = os.path.join(into, f"{stem}.jpg")
        made = subprocess.run(["heif-convert", "-q", "90", path, out], capture_output=True, timeout=SECONDS)
        if made.returncode != 0 or not os.path.exists(out):
            raise Refused("damaged")
        return out

    extension, how = OFFICE[kind]
    # A profile of its own for each file, thrown away afterwards: nothing one
    # file does to LibreOffice's settings is there for the next.
    with tempfile.TemporaryDirectory(dir=into) as profile:
        source = os.path.join(profile, f"in.{name.rsplit('.', 1)[-1].lower() if '.' in name else 'bin'}")
        shutil.copyfile(path, source)
        made = subprocess.run(
            [
                "soffice",
                "--headless",
                "--norestore",
                "--nolockcheck",
                "--nodefault",
                "--nologo",
                f"-env:UserInstallation=file://{profile}/profile",
                "--convert-to",
                how,
                "--outdir",
                profile,
                source,
            ],
            capture_output=True,
            timeout=SECONDS,
            env={**os.environ, "HOME": profile},
        )
        produced = os.path.join(profile, f"in.{extension}")
        if made.returncode != 0 or not os.path.exists(produced) or os.path.getsize(produced) == 0:
            raise Refused("damaged")
        out = os.path.join(into, f"{stem}.{extension}")
        shutil.move(produced, out)
    return out


def handler(event, _context=None) -> dict:
    """The function: fetch from one address, convert, store to the other. Says nothing of what the file holds."""
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/tmp") as work:
        original = os.path.join(work, "original")
        try:
            with urllib.request.urlopen(event["get"], timeout=120) as response, open(original, "wb") as file:  # noqa: S310 - the one address it was given
                shutil.copyfileobj(response, file)
            made = convert(original, event["name"], work)
            with open(made, "rb") as file:
                request = urllib.request.Request(event["put"], data=file.read(), method="PUT")  # noqa: S310
            urllib.request.urlopen(request, timeout=120).close()  # noqa: S310
            return {"converted": True, "kind": made.rsplit(".", 1)[-1], "seconds": round(time.monotonic() - started, 1)}
        except Refused as refused:
            return {"converted": False, "reason": str(refused)}
        except subprocess.TimeoutExpired:
            return {"converted": False, "reason": "took-too-long"}


if __name__ == "__main__":
    source, folder = sys.argv[1], sys.argv[2]
    began = time.monotonic()
    try:
        result = {"converted": True, "made": os.path.basename(convert(source, os.path.basename(source), folder))}
    except Refused as refused:
        result = {"converted": False, "reason": str(refused)}
    except subprocess.TimeoutExpired:
        result = {"converted": False, "reason": "took-too-long"}
    print(json.dumps({**result, "seconds": round(time.monotonic() - began, 1)}))
