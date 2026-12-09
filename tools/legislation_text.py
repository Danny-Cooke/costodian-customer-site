"""Takes the words of an Act or a statutory instrument out of legislation.gov.uk's own XML.

    python3 tools/legislation_text.py <document id> [<saved data.xml>]

The document's details are in rules/documents.json and nowhere else: its
address there is the legislation.gov.uk address of the revised text, and the
XML is that address with /data.xml added. Without a saved copy it is fetched.

What it writes is the library's own form (rules/library/<file>): the text cut
into passages, one to a section, rule, article or paragraph of a schedule,
each labelled as the legislation numbers it ("section 8", "rule 12.3",
"Schedule 2, paragraph 4"), and the SHA-256 of the XML it was cut from, so
the passages can be traced to that copy. A provision longer than a passage is
cut where a subsection ends, each piece keeping the provision's label.

Taken as legislation.gov.uk gives it, revised to the date it states. Left out:
the editorial notes (commentaries), the versions that are no longer in force
(Match="false"), provisions shown only as repealed, and provisions that amend another
enactment (that enactment is held as revised, with the change in it). Nothing is changed in
the words but the spacing.

legislation.gov.uk is under the Open Government Licence v3.0.
"""

import hashlib
import json
import pathlib
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
RULES = ROOT / "rules"
NS = "{http://www.legislation.gov.uk/namespaces/legislation}"
USER_AGENT = "Mozilla/5.0 (rules-source-check)"
# What is not the law's own words.
LEFT_OUT = {"Commentaries", "CommentaryRef", "FootnoteRef", "Footnotes", "MarginNotes", "Contents", "Metadata"}
# The words one Act puts into another. The Act they go into is held as revised, with them in it: here they would
# only stand between a question and the provision it is about.
AMENDING = {"BlockAmendment", "InlineAmendment"}
# A provision: its own place in the legislation is the end of its address.
PLACE = re.compile(r"/(section|rule|regulation|article|schedule)/([^/]+)(?:/paragraph/([^/]+))?$")
LEVELS = {"P2": "({})", "P3": "({})", "P4": "({})", "P5": "({})", "P6": "({})"}
DOTS = re.compile(r"^(?:\([0-9A-Za-z]+\)\s*)*[.\s…]*$")


def tag(element) -> str:
    return element.tag.split("}")[-1]


def current(element) -> bool:
    return element.get("Match") != "false" and element.get("Status") != "Repealed"


def label(address: str) -> str:
    found = PLACE.search(address)
    if not found:
        return ""
    kind, number, paragraph = found.groups()
    if kind == "schedule":
        return f"Schedule {number}, paragraph {paragraph}" if paragraph else f"Schedule {number}"
    return f"{kind} {number}"


def words(element) -> str:
    """The words of an element and all inside it, on one line, the editorial notes left out."""
    if tag(element) in LEFT_OUT or not current(element):
        return (element.tail or "") if tag(element) in LEFT_OUT else ""
    inner = (element.text or "") + "".join(
        words(child) + (child.tail or "") if tag(child) not in LEFT_OUT else (child.tail or "") for child in element
    )
    return inner


def lines(element, out: list) -> None:
    """The provision as lines: each numbered part on a line of its own, with its number."""
    for child in element:
        name = tag(child)
        if name in LEFT_OUT or not current(child):
            continue
        if name in LEVELS:
            number = child.find(f"{NS}Pnumber")
            mark = LEVELS[name].format(" ".join(words(number).split())) if number is not None else ""
            before = len(out)
            lines(child, out)
            if mark and len(out) > before:
                out[before] = f"{mark} {out[before]}"
            elif mark:
                out.append(mark)
        elif name in ("Text", "Title", "Para") or (name.startswith("UnorderedList") or name == "ListItem"):
            if name in ("Text", "Title"):
                said = " ".join(words(child).split())
                if said:
                    out.append(said)
            else:
                lines(child, out)
        elif name == "Pnumber":
            continue
        elif name in ("Tabular", "table", "Figure"):
            said = " ".join(words(child).split())
            if said:
                out.append(said)
        else:
            lines(child, out)


def provisions(tree) -> list:
    """Every provision in force, in order: its label, its heading and its lines."""
    made = []

    def walk(element, heading: str) -> None:
        for child in element:
            name = tag(child)
            if name in LEFT_OUT or not current(child):
                continue
            if name == "P1group":
                title = child.find(f"{NS}Title")
                walk(child, " ".join(words(title).split()) if title is not None else heading)
            elif name == "P1" and child.get("DocumentURI"):
                # A provision that amends another enactment: that enactment is held as revised, with the change in it.
                if any(tag(inner) in AMENDING for inner in child.iter()):
                    continue
                out = []
                lines(child, out)
                said = [line for line in out if not DOTS.match(line)]
                if said:
                    number = child.find(f"{NS}Pnumber")
                    made.append(
                        {
                            "label": label(child.get("DocumentURI")),
                            "number": " ".join(words(number).split()) if number is not None else "",
                            "heading": heading,
                            "lines": said,
                        }
                    )
            elif name == "Schedule":
                title = child.find(f"{NS}TitleBlock/{NS}Title")
                walk(child, " ".join(words(title).split()) if title is not None else heading)
            else:
                walk(child, heading)

    for part in ("Body", "Schedules"):
        for found in tree.iter(f"{NS}{part}"):
            walk(found, "")
    return made


def pieces(head: str, body: list, limit: int) -> list:
    """A provision as one passage, or as several cut where a numbered part ends."""
    made, current_piece = [], head
    for line in body:
        if len(current_piece) + len(line) + 1 > limit and current_piece != head:
            made.append(current_piece)
            current_piece = f"{head} (continued)"
        current_piece = f"{current_piece}\n{line}"
    made.append(current_piece)
    return made


def passages(tree, limit: int) -> list:
    made = []
    for one in provisions(tree):
        place = one["label"][:1].upper() + one["label"][1:] if one["label"] else one["number"]
        head = ": ".join(part for part in (place, one["heading"].rstrip(".")) if part)
        for text in pieces(head, one["lines"], limit):
            made.append({"n": len(made) + 1, "page": 0, "label": one["label"], "text": text})
    return made


def main(document: str, saved: str = "") -> None:
    documents = json.loads((RULES / "documents.json").read_text(encoding="utf-8"))["documents"]
    release = json.loads((RULES / "release.json").read_text(encoding="utf-8"))
    found = [one for one in documents if one["id"] == document]
    if not found:
        raise SystemExit(f"No document {document!r} in rules/documents.json.")
    address = found[0]["url"].removesuffix("/contents")
    if saved:
        data = pathlib.Path(saved).read_bytes()
    else:
        with urllib.request.urlopen(
            urllib.request.Request(f"{address}/data.xml", headers={"User-Agent": USER_AGENT}), timeout=120
        ) as response:
            data = response.read()
    tree = ET.fromstring(data)
    made = passages(tree, release["passage_characters"])
    if not made:
        raise SystemExit(f"{document}: no provisions found in {address}/data.xml.")
    body = {"id": document, "source_sha256": hashlib.sha256(data).hexdigest(), "passages": made}
    target = RULES / release["files"]["library_dir"] / found[0]["file"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(body, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{document}: {len(made)} passages -> {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
