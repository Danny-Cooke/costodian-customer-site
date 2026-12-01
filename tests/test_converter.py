"""The converter image's own code: what kind a file is, decided from what is in it."""

import importlib.util
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("converter_app", ROOT / "images" / "converter" / "app.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def odf(path: Path, mimetype: str) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", mimetype)
        archive.writestr("content.xml", "<office/>")
    return path


def test_an_opendocument_file_is_known_by_what_is_in_it_not_by_its_name(tmp_path: Path) -> None:
    text = odf(tmp_path / "a.bin", "application/vnd.oasis.opendocument.text")
    sheet = odf(tmp_path / "b.bin", "application/vnd.oasis.opendocument.spreadsheet")
    assert app.kind_of(str(text), "merits.docx") == "text"
    assert app.kind_of(str(sheet), "travel.ods") == "sheet"


def test_an_old_office_file_is_told_apart_by_its_name(tmp_path: Path) -> None:
    old = tmp_path / "old"
    old.write_bytes(app.OLE + b"\0" * 64)
    assert app.kind_of(str(old), "letter.doc") == "text"
    assert app.kind_of(str(old), "costs.xls") == "sheet"
    assert app.kind_of(str(old), "slides.ppt") == "slides"


def test_a_file_that_needs_no_converting_or_cannot_be_converted_is_refused_with_the_reason(tmp_path: Path) -> None:
    modern = tmp_path / "modern.docx"
    with zipfile.ZipFile(modern, "w") as archive:
        archive.writestr("word/document.xml", "<w/>")
    with pytest.raises(app.Refused, match="already-modern"):
        app.kind_of(str(modern), "modern.docx")
    other = tmp_path / "other"
    other.write_bytes(b"not a document at all")
    with pytest.raises(app.Refused, match="kind-not-converted"):
        app.kind_of(str(other), "other.odt")
    broken = tmp_path / "broken"
    broken.write_bytes(app.ZIP + b"truncated")
    with pytest.raises(app.Refused, match="damaged"):
        app.kind_of(str(broken), "broken.odt")


def test_every_kind_becomes_something_the_portal_reads() -> None:
    assert {extension for extension, _how in app.OFFICE.values()} <= {"docx", "pdf"}
