"""Looks at each published source of the rules and says whether it has changed.

    python tools/sources.py            look, and exit 1 if anything has changed
    python tools/sources.py --record   look, and write what is found as the new baseline

The rules in rules/ were written from official texts: the Legal Aid Agency's
contract and guidance on GOV.UK, the Remuneration Regulations on
legislation.gov.uk, and the SRA's Standards and Regulations. rules/sources.json
lists each one and what it looked like when the rules were last checked
against it. This looks again and compares:

  govuk-links   the publication page still links the very file the rules were
                written from; a replaced file has a new address
  govuk-set     the files on a publication page whose names match a pattern are
                the same set: a new table of amendments is a new file
  legislation   the instrument has no version later than the last one read,
                and no change waiting to be applied to it
  sra-page      the page says the same "in effect from" date and has the same
                words

It changes nothing in the rules. A change found here is for a person to read:
what a new regulation means, and which cases it reaches, is in its own
transitional provisions and cannot be worked out by comparing two files.
"""

import argparse
import hashlib
import json
import pathlib
import re
import sys
import urllib.request

import sra_text

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASELINE = ROOT / "rules" / "sources.json"
ASSET = re.compile(r'https://assets\.publishing\.service\.gov\.uk/[^"\\ <>]+')


def fetched(url: str, agent: str, seconds: int) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(request, timeout=seconds) as response:  # noqa: S310 - the addresses are in rules/sources.json
        return response.read().decode("utf-8", errors="replace")


def seen(check: dict, fetch) -> dict:
    """What one source looks like now, in the same shape the baseline keeps."""
    page = fetch(check["url"])
    kind = check["kind"]
    if kind == "govuk-links":
        return {"linked": sorted(link for link in check["was"]["linked"] if link in page)}
    if kind == "govuk-set":
        return {"files": sorted({link for link in ASSET.findall(page) if re.search(check["pattern"], link)})}
    if kind == "legislation":
        versions = sorted(set(re.findall(re.escape(check["path"]) + r"/(\d{4}-\d{2}-\d{2})", page)))
        return {
            "latest_version": versions[-1] if versions else "",
            "nothing_outstanding": check["nothing_outstanding_words"] in page,
        }
    if kind == "sra-page":
        version, paragraphs = sra_text.words(page)
        return {"in_effect_from": version, "sha256": hashlib.sha256("\n".join(paragraphs).encode("utf-8")).hexdigest()}
    raise ValueError(f"No such kind of check: {kind}")


def looked(baseline: dict, fetch) -> list:
    """Each source with what it was, what it is now, and whether it could be read at all."""
    found = []
    for check in baseline["checks"]:
        try:
            now, fault = seen(check, fetch), ""
        except (Exception, SystemExit) as failed:  # noqa: BLE001 - a source that cannot be read is reported, not fatal to the rest
            now, fault = None, f"{type(failed).__name__}: {failed}"[:200]
        found.append({"source": check["source"], "url": check["url"], "was": check["was"], "now": now, "fault": fault})
    return found


def changes(found: list) -> list:
    """One line for each source that has changed or could not be read."""
    said = []
    for one in found:
        if one["fault"]:
            said.append(f"{one['source']}: could not be read ({one['fault']}). {one['url']}")
        elif one["now"] != one["was"]:
            differs = sorted(name for name in one["was"] if one["now"].get(name) != one["was"][name])
            said.append(
                f"{one['source']}: changed ({', '.join(differs)}). Was {json.dumps({n: one['was'][n] for n in differs})}; now {json.dumps({n: one['now'].get(n) for n in differs})}. {one['url']}"
            )
    return said


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write what is found as the new baseline")
    asked = parser.parse_args(arguments)
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    found = looked(baseline, lambda url: fetched(url, baseline["user_agent"], baseline["timeout_seconds"]))
    if asked.record:
        unread = [one["source"] for one in found if one["fault"]]
        if unread:
            print(f"Not recorded: could not read {', '.join(unread)}.", file=sys.stderr)
            return 1
        for check, one in zip(baseline["checks"], found, strict=True):
            check["was"] = one["now"]
        BASELINE.write_text(json.dumps(baseline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Recorded {len(found)} sources.")
        return 0
    said = changes(found)
    if said:
        print("\n".join(said))
        return 1
    print(f"No change in {len(found)} sources.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
