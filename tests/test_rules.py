"""The rules every customer's portal works to: nothing is published that cannot be traced to its source."""

import hashlib
import json
import shutil

import pytest

import rules


@pytest.fixture
def source(tmp_path):
    """A copy of the rules that a test may spoil."""
    copy = tmp_path / "rules"
    shutil.copytree(rules.SOURCES, copy)
    return copy


def rewrite(path, change):
    body = json.loads(path.read_text(encoding="utf-8"))
    change(body)
    path.write_text(json.dumps(body), encoding="utf-8")


def test_the_rules_as_written_can_be_published():
    found = rules.checked()
    assert found["documents"] and found["rules"] and found["rates"]["sets"]


def test_a_rule_that_quotes_words_its_source_does_not_have_is_refused(source):
    rewrite(
        source / "legal-aid" / "rules.json",
        lambda body: body["rules"][0]["cited"][0].update(words="a firm may round every unit of time up as it sees fit"),
    )
    with pytest.raises(rules.RulesError, match="words that are not in"):
        rules.checked(source)


def test_a_rule_with_no_source_is_refused(source):
    rewrite(source / "legal-aid" / "rules.json", lambda body: body["rules"][0].update(cited=[]))
    with pytest.raises(rules.RulesError, match="does not say where it comes from"):
        rules.checked(source)


def test_a_rule_that_cites_a_document_not_held_is_refused(source):
    rewrite(
        source / "legal-aid" / "rules.json",
        lambda body: body["rules"][0]["cited"][0].update(document="somebody's blog"),
    )
    with pytest.raises(rules.RulesError, match="not a document held"):
        rules.checked(source)


def test_a_rule_of_a_kind_nobody_listed_is_refused(source):
    rewrite(source / "legal-aid" / "rules.json", lambda body: body["rules"][0].update(kind="probably-fine"))
    with pytest.raises(rules.RulesError, match="of a kind the release does not list"):
        rules.checked(source)


def test_a_rate_the_regulations_do_not_give_is_refused(source):
    rewrite(source / "legal-aid" / "rates.json", lambda body: body["sets"][0]["rates"][0].update(amount="99.99"))
    with pytest.raises(rules.RulesError, match="a figure the Regulations' text does not give"):
        rules.checked(source)


def test_two_sets_of_rates_cannot_cover_the_same_day(source):
    def add(body):
        body["sets"].append({**body["sets"][0], "set": "another", "applications_from": "2020-01-01"})

    rewrite(source / "legal-aid" / "rates.json", add)
    with pytest.raises(rules.RulesError, match="cover the same day"):
        rules.checked(source)


def test_a_text_no_document_lists_is_refused(source):
    shutil.copy(source / "library" / "sra" / "principles.json", source / "library" / "sra" / "stray.json")
    with pytest.raises(rules.RulesError, match="no document lists it"):
        rules.checked(source)


def test_a_release_lists_every_file_with_its_fingerprint_and_the_pointer_names_it(tmp_path):
    layout = {"releases_prefix": "releases/", "pointers_prefix": "current/", "manifest": "manifest.json"}
    made = rules.laid_out(tmp_path, layout=layout)
    folder = tmp_path / "releases" / made["release"]
    manifest_bytes = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)

    assert manifest["release"] == made["release"]
    for one in manifest["files"]:
        assert hashlib.sha256((folder / one["path"]).read_bytes()).hexdigest() == one["sha256"]
    assert {one["path"] for one in manifest["files"]} == {
        path.relative_to(rules.SOURCES).as_posix() for path in rules.SOURCES.rglob("*.json")
    }

    for version in manifest["platform_versions"]:
        pointer = json.loads((tmp_path / "current" / f"{version}.json").read_text())
        assert pointer == {"release": made["release"], "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest()}


def test_the_same_rules_always_make_the_same_release(tmp_path):
    layout = {"releases_prefix": "releases/", "pointers_prefix": "current/", "manifest": "manifest.json"}
    assert (
        rules.laid_out(tmp_path / "one", layout=layout)["release"]
        == rules.laid_out(tmp_path / "two", layout=layout)["release"]
    )


def test_the_layout_the_tool_uses_is_the_one_terraform_is_given():
    layout = json.loads(rules.PLATFORM.read_text())["rules_layout"]
    assert set(layout) == {"releases_prefix", "pointers_prefix", "manifest"}
    assert layout["releases_prefix"].endswith("/") and layout["pointers_prefix"].endswith("/")


def test_a_notice_for_readers_nobody_listed_is_refused(source):
    rewrite(source / "notices.json", lambda body: body["notices"][0].update({"for": "somebody"}))
    with pytest.raises(rules.RulesError, match="for readers, that the release does not list"):
        rules.checked(source)


def test_a_notice_without_a_day_is_refused(source):
    rewrite(source / "notices.json", lambda body: body["notices"][0].update(date="soon"))
    with pytest.raises(rules.RulesError, match="a day that is not one"):
        rules.checked(source)
