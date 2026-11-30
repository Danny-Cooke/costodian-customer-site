"""The daily look at the published sources of the rules: a change is always said, and so is a source that cannot be read."""

import json

import sources

LINK = "https://assets.publishing.service.gov.uk/media/abc/Family_Rules.pdf"
NEWER = "https://assets.publishing.service.gov.uk/media/def/Family_Rules_v2.pdf"

BASELINE = {
    "checks": [
        {"source": "contract", "kind": "govuk-links", "url": "page", "was": {"linked": [LINK]}},
        {
            "source": "amendments",
            "kind": "govuk-set",
            "url": "page",
            "pattern": "Family_Rules",
            "was": {"files": [LINK]},
        },
        {
            "source": "regulations",
            "kind": "legislation",
            "url": "regs",
            "path": "uksi/2013/422",
            "nothing_outstanding_words": "no known outstanding effects",
            "was": {"latest_version": "2026-10-01", "nothing_outstanding": True},
        },
    ]
}
PAGES = {
    "page": f'<a href="{LINK}">Family rules</a>',
    "regs": '<a href="/uksi/2013/422/2014-04-22">a</a><a href="/uksi/2013/422/2026-10-01">b</a> There are currently no known outstanding effects',
}


def looked(pages: dict) -> list:
    return sources.changes(sources.looked(BASELINE, lambda url: pages[url]))


def test_sources_that_are_as_they_were_say_nothing():
    assert looked(PAGES) == []


def test_a_file_that_is_no_longer_the_one_linked_is_said():
    said = looked({**PAGES, "page": f'<a href="{NEWER}">Family rules</a>'})
    assert len(said) == 2 and all("changed" in line for line in said)
    assert said[0].startswith("contract:") and said[1].startswith("amendments:")


def test_a_new_file_beside_the_old_one_is_said():
    said = looked({**PAGES, "page": f'<a href="{LINK}">a</a> <a href="{NEWER}">b</a>'})
    assert [line.split(":")[0] for line in said] == ["amendments"]


def test_a_later_version_of_the_regulations_is_said():
    said = looked({**PAGES, "regs": PAGES["regs"] + '<a href="/uksi/2013/422/2027-04-01">c</a>'})
    assert len(said) == 1 and "latest_version" in said[0] and "2027-04-01" in said[0]


def test_a_change_waiting_to_be_applied_to_the_regulations_is_said():
    said = looked({**PAGES, "regs": '<a href="/uksi/2013/422/2026-10-01">b</a> Changes not yet applied'})
    assert len(said) == 1 and "nothing_outstanding" in said[0]


def test_a_source_that_cannot_be_read_is_said_and_the_rest_are_still_looked_at():
    def fetch(url):
        if url == "regs":
            raise TimeoutError("no answer")
        return PAGES[url]

    said = sources.changes(sources.looked(BASELINE, fetch))
    assert len(said) == 1 and said[0].startswith("regulations: could not be read")


def test_every_source_of_the_rules_has_a_baseline():
    baseline = json.loads(sources.BASELINE.read_text(encoding="utf-8"))
    assert baseline["checks"], "there is something to look at"
    for check in baseline["checks"]:
        assert check["url"].startswith("https://") and check["was"], check["source"]
        assert all(value not in ("", [], None) for value in check["was"].values()), check["source"]
