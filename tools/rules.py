"""Checks the rules every customer's portal works to, and lays a release of them out.

    python tools/rules.py --check
    python tools/rules.py --out build/rules

The rules are in rules/: the official texts the portal's assistant may quote
(rules/library), the list of those documents, the legal aid rates in dated
sets, and the rules a bill is drafted by. They are the same for every customer
and are published once, from here, to the rules bucket; each portal fetches
the release the pointer names.

Nothing is laid out unless every check passes:

  * every document listed has its text, and every text is listed
  * every rule and every set of rates says where it comes from, and the words
    it quotes are in the text of the document it names
  * every rate is a figure the Regulations' own text gives
  * no two sets of rates cover the same day

A release is named by what is in it, so the same rules always make the same
release and publishing them twice changes nothing. A release lists each of its
files with its SHA-256; the pointer names the release and gives the SHA-256 of
that list. A portal checks both before it uses a word of it.
"""

import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCES = ROOT / "rules"
PLATFORM = ROOT / "infra" / "envs" / "dev" / "platform.tfvars.json"


class RulesError(Exception):
    """The rules as written cannot be published."""


def read(path: pathlib.Path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def plain(text: str) -> str:
    """Words as they are compared: letters, figures and the pound sign, whatever the spacing and the marks were."""
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"[^a-z0-9£]+", " ", text.lower()).strip()


def checked(source: pathlib.Path = SOURCES) -> dict:
    """The rules, read and checked. Raises RulesError saying every fault found."""
    release = read(source / "release.json")
    files = release["files"]
    documents = read(source / files["documents"])["documents"]
    faults = []

    library = source / files["library_dir"]
    listed = {document["file"] for document in documents}
    held = {path.relative_to(library).as_posix() for path in library.rglob("*.json")}
    faults += [f"The document {name} is listed and has no text." for name in sorted(listed - held)]
    faults += [f"The text {name} is in the library and no document lists it." for name in sorted(held - listed)]
    ids = [document["id"] for document in documents]
    faults += [f"Two documents are called {one}." for one in sorted({one for one in ids if ids.count(one) > 1})]

    texts = {}
    for document in documents:
        if document["file"] not in held:
            continue
        body = read(library / document["file"])
        if body.get("id") != document["id"] or not body.get("source_sha256") or not body.get("passages"):
            faults.append(
                f"The text {document['file']} does not say it is {document['id']}, or has no fingerprint of its source, or no passages."
            )
        texts[document["id"]] = plain(" ".join(passage["text"] for passage in body.get("passages") or []))

    least = release["quotation_least_characters"]

    def quoted(where: str, cited: list) -> None:
        if not cited:
            faults.append(f"{where} does not say where it comes from.")
        for one in cited or []:
            words = plain(one.get("words", ""))
            if one.get("document") not in texts:
                faults.append(f"{where} cites {one.get('document')!r}, which is not a document held.")
            elif len(words) < least:
                faults.append(f"{where} quotes too few words to be found for certain: {one.get('words')!r}.")
            elif words not in texts[one["document"]]:
                faults.append(f"{where} quotes words that are not in {one['document']}: {one['words']!r}.")

    rules = read(source / files["rules"])["rules"]
    names = [rule["rule"] for rule in rules]
    faults += [f"Two rules are called {one}." for one in sorted({one for one in names if names.count(one) > 1})]
    for rule in rules:
        if rule.get("kind") not in release["kinds"]:
            faults.append(f"The rule {rule['rule']} is of a kind the release does not list: {rule.get('kind')!r}.")
        if not rule.get("says"):
            faults.append(f"The rule {rule['rule']} says nothing.")
        quoted(f"The rule {rule['rule']}", rule.get("cited"))

    rates = read(source / files["rates"])
    units = {item["item"]: item["unit"] for item in rates["items"]}
    tables = {table["table"] for table in rates["tables"]}
    courts = {court["court"] for court in rates["courts"]}
    regulations = texts.get(release["rates_document"], "")
    covered = []
    for one in rates["sets"]:
        where = f"The set of rates {one['set']}"
        quoted(where, one.get("cited"))
        try:
            start = datetime.date.fromisoformat(one["applications_from"])
            end = (
                datetime.date.fromisoformat(one["applications_before"])
                if one["applications_before"]
                else datetime.date.max
            )
        except (KeyError, ValueError):
            faults.append(f"{where} does not say the day it starts, or says a day that is not one.")
            continue
        if end <= start:
            faults.append(f"{where} ends before it starts.")
        covered.append((start, end, one["set"]))
        seen = set()
        for row in one["rates"]:
            key = (row["table"], row["item"], row["court"], row["region"])
            if key in seen:
                faults.append(f"{where} gives {key} twice.")
            seen.add(key)
            if (
                row["table"] not in tables
                or row["court"] not in courts
                or row["item"] not in units
                or row["region"] not in [*rates["regions"], "All"]
            ):
                faults.append(f"{where} has a rate for something the release does not list: {key}.")
                continue
            figure = plain(release["rate_words"][units[row["item"]]].replace("{amount}", row["amount"]))
            if figure not in regulations:
                faults.append(
                    f"{where} gives £{row['amount']} for {key}, a figure the Regulations' text does not give."
                )
    covered.sort()
    for (_, end, first), (start, _, second) in zip(covered, covered[1:], strict=False):
        if start < end:
            faults.append(f"The sets of rates {first} and {second} cover the same day.")

    notices = read(source / files["notices"])["notices"]
    told = [one.get("notice") for one in notices]
    faults += [f"Two notices are called {one}." for one in sorted({one for one in told if told.count(one) > 1})]
    for one in notices:
        where = f"The notice {one.get('notice')}"
        if one.get("kind") not in release["notice_kinds"] or one.get("for") not in release["notice_for"]:
            faults.append(f"{where} is of a kind, or for readers, that the release does not list.")
        if not one.get("title") or not one.get("words"):
            faults.append(f"{where} says nothing.")
        try:
            datetime.date.fromisoformat(one.get("date", ""))
        except ValueError:
            faults.append(f"{where} has no day, or a day that is not one.")

    if faults:
        raise RulesError("\n".join(faults))
    return {"release": release, "documents": documents, "rules": rules, "rates": rates, "notices": notices}


def laid_out(out: pathlib.Path, source: pathlib.Path = SOURCES, layout: dict = None) -> dict:
    """The release written under out as it is kept in the bucket. Returns its name and where its files went."""
    release = checked(source)["release"]
    layout = layout or read(PLATFORM)["rules_layout"]
    names = sorted(path.relative_to(source).as_posix() for path in source.rglob("*.json"))
    files = []
    for name in names:
        data = (source / name).read_bytes()
        files.append({"path": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    name = digest[:16]
    manifest = json.dumps(
        {
            "format": release["format"],
            "release": name,
            "platform_versions": release["platform_versions"],
            "files": files,
        },
        indent=1,
        sort_keys=True,
    ).encode()

    folder = out / layout["releases_prefix"] / name
    for one in files:
        target = folder / one["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((source / one["path"]).read_bytes())
    (folder / layout["manifest"]).write_bytes(manifest)

    pointer = json.dumps(
        {"release": name, "manifest_sha256": hashlib.sha256(manifest).hexdigest()}, sort_keys=True
    ).encode()
    pointers = out / layout["pointers_prefix"]
    pointers.mkdir(parents=True, exist_ok=True)
    for version in release["platform_versions"]:
        (pointers / f"{version}.json").write_bytes(pointer)
    return {
        "release": name,
        "files": len(files),
        "releases": layout["releases_prefix"],
        "pointers": layout["pointers_prefix"],
    }


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="check the rules and lay nothing out")
    parser.add_argument("--out", help="the folder to lay the release out in")
    asked = parser.parse_args(arguments)
    try:
        if asked.out:
            made = laid_out(pathlib.Path(asked.out))
            print(f"release={made['release']}")
            print(f"files={made['files']}")
            print(f"releases_prefix={made['releases']}")
            print(f"pointers_prefix={made['pointers']}")
        else:
            found = checked()
            print(
                f"The rules can be published: {len(found['documents'])} documents, {len(found['rules'])} rules, {len(found['rates']['sets'])} set(s) of rates."
            )
    except RulesError as fault:
        print(fault, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
