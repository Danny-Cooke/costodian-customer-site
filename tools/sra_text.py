"""Takes the words of one SRA Standards and Regulations page out of its saved HTML.

    python3 sra_text.py <address of the page> <saved page.html> <date fetched> > <saved text>

What it writes is what build.py reads: a first line of our own saying where
the copy came from, then the document, one paragraph to a block.

The rules themselves are taken from the copy the SRA's page carries for its
own "copy to clipboard" button, because that copy has the paragraph numbers
written into it (1.1, 2.3, (a)), where the page draws them with a style sheet.
The introduction, the headings of the parts and the supplemental notes are
taken from the page as it is written. Nothing is changed in the words; the
spacing the page's mark-up leaves around a defined term is closed up.

A page with no such copy for each of its sections (the Glossary is one) is
refused: its lists are numbered by the style sheet alone, and a letter we
worked out for ourselves is not the SRA's.
"""

import html
import re
import sys

START = re.compile(r"<h2[^>]*>\s*Introduction\s*</h2>")
END = "<noscript>"
SECTION = re.compile(
    r'<div class="panel panel-default.*?<textarea class="copy-to-clipboard-text"[^>]*>(.*?)</textarea>', re.S
)
SECTIONS = re.compile(r'<div class="panel panel-default')
NOT_WORDS = re.compile(r"<script.*?</script>|<style.*?</style>|<a [^>]*class=\"open-all[^>]*>.*?</a>", re.S)
BREAK = re.compile(r"</?(?:p|div|h[1-6]|li|ol|ul|br|tr)\b[^>]*>", re.I)
TAG = re.compile(r"<[^>]+>")
VERSION = re.compile(r"current version in effect from\s*<span class=\"date\">([^<]+)</span>")
KEPT = "\x00%d\x00"


def closed_up(line: str) -> str:
    """One line with the gaps the mark-up left around a defined term taken out."""
    line = re.sub(r'"\s{2,}([^"]+?)\s{2,}"', r'"\1"', line)
    line = re.sub(r"\s{2,}(?=[,.;:)])", "", line)
    return re.sub(r"\s+", " ", line).strip()


def words(page: str) -> tuple:
    """The version the page says it is, and its paragraphs in order."""
    started = START.search(page)
    if not started or END not in page[started.start() :]:
        raise SystemExit(
            "This is not a Standards and Regulations page as they are laid out: no Introduction, or no end."
        )
    body = NOT_WORDS.sub("", page[started.start() : page.index(END, started.start())])
    kept = []

    def keep(found):
        # The page writes this copy with its own marks escaped twice over.
        kept.append(html.unescape(html.unescape(found.group(1))))
        return KEPT % (len(kept) - 1)

    body = SECTION.sub(keep, body)
    if not kept or SECTIONS.search(body):
        raise SystemExit("A section of this page has no copy of its own with the paragraph numbers in it. Not taken.")
    text = html.unescape(TAG.sub("", BREAK.sub("\n", body)))
    text = re.sub(r"\x00(\d+)\x00", lambda found: "\n" + kept[int(found.group(1))] + "\n", text)
    paragraphs = [line for line in (closed_up(raw) for raw in text.splitlines()) if line]
    version = VERSION.search(page)
    return (version.group(1).strip() if version else ""), paragraphs


def main(address: str, saved: str, fetched: str) -> None:
    with open(saved, encoding="utf-8") as file:
        version, paragraphs = words(file.read())
    print(
        f"Source: {address} | Version: in effect from {version} | Fetched: {fetched}; the SRA's page is authoritative"
    )
    print("\n\n".join(paragraphs))


if __name__ == "__main__":
    main(*sys.argv[1:4])
