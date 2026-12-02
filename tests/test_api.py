"""The account API: firms, the people who manage them, and what they may do and store."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

import build as build_tool
import build_api as api_tool

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))

OWNER = "11111111-2222-3333-4444-555555555555"
OWNER_EMAIL = "sam@example.test"
STRANGER = "99999999-2222-3333-4444-555555555555"
YOU = {
    "person_name": "Sam Example",
    "person_role": "partner",
    "person_email": OWNER_EMAIL,
    "person_phone": "020 7946 0000",
}
FIRM = {
    "account_type": "partnership",
    "account_name": "Example Law",
    "sra_number": "123456",
    "principals": "Sam Example, Alex Example",
    "office_line1": "1 High Street",
    "office_town": "London",
    "office_postcode": "SE1 1AA",
}
ACCEPT = {"accept_name": "Sam Example", "accept_tick": True}


class ConditionalCheckFailedException(Exception):
    pass


class UsernameExistsException(Exception):
    pass


class UserNotFoundException(Exception):
    pass


class NoSuchKey(Exception):
    pass


ATTRIBUTE = "custom:customer"
FREE = "free"
PATH = "/example-site/test/customers"
VERSIONS = "/example-site/test/versions"
POOL = 12  # more than one page of labels, so that paging is exercised
PAGE = 10


class FakeTable:
    """Items by their two keys. Refuses a conditional write to an item that exists."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}

    def put_item(self, Item: dict[str, Any], **condition: Any) -> None:  # noqa: N803 (boto3's argument names)
        key = (Item["pk"], Item["sk"])
        if condition and key in self.items:
            raise ConditionalCheckFailedException
        self.items[key] = json.loads(json.dumps(Item))

    def get_item(self, Key: dict[str, str]) -> dict[str, Any]:  # noqa: N803
        found = self.items.get((Key["pk"], Key["sk"]))
        return {"Item": found} if found else {}

    def delete_item(self, Key: dict[str, str]) -> None:  # noqa: N803
        self.items.pop((Key["pk"], Key["sk"]), None)

    def query(self, ExpressionAttributeValues: dict[str, str], **_: Any) -> dict[str, Any]:  # noqa: N803
        partition = ExpressionAttributeValues[":partition"]
        return {"Items": [item for (pk, _sk), item in self.items.items() if pk == partition]}

    def sorts(self, partition: str) -> list[str]:
        return sorted(sk for (pk, sk) in self.items if pk == partition)

    def data(self, partition: str, sort: str) -> Any:
        return self.items[(partition, sort)]["data"]


class FakeDirectory:
    """The sign-in service: people, the customer number each carries, and what it was asked."""

    def __init__(self) -> None:
        self.users: dict[str, dict[str, str]] = {}
        self.calls: list[tuple[str, str]] = []
        self.groups: dict[str, list[str]] = {}

    def admin_list_groups_for_user(
        self, UserPoolId: str, Username: str, NextToken: str | None = None
    ) -> dict[str, Any]:  # noqa: N803
        """One group a page, so that every page is asked for."""
        if Username not in self.users:
            raise UserNotFoundException
        held = self.groups.get(Username, [])
        start = int(NextToken or 0)
        page: dict[str, Any] = {"Groups": [{"GroupName": name} for name in held[start : start + 1]]}
        if start + 1 < len(held):
            page["NextToken"] = str(start + 1)
        return page

    def register(self, subject: str, email: str) -> None:
        self.users[subject] = {"sub": subject, "email": email}

    def number_of(self, subject: str) -> str | None:
        return self.users.get(subject, {}).get(ATTRIBUTE)

    def admin_create_user(
        self, UserPoolId: str, Username: str, UserAttributes: list[dict[str, str]], **_: Any
    ) -> dict[str, Any]:  # noqa: N803
        if any(user["email"] == Username for user in self.users.values()):
            raise UsernameExistsException
        subject = f"sub-{len(self.users) + 1}"
        self.users[subject] = {"sub": subject, **{a["Name"]: a["Value"] for a in UserAttributes}}
        self.calls.append(("create", Username))
        return {"User": {"Attributes": [{"Name": "sub", "Value": subject}, {"Name": "email", "Value": Username}]}}

    def admin_get_user(self, UserPoolId: str, Username: str) -> dict[str, Any]:  # noqa: N803
        if Username not in self.users:
            raise UserNotFoundException
        return {"UserAttributes": [{"Name": name, "Value": value} for name, value in self.users[Username].items()]}

    def admin_update_user_attributes(
        self, UserPoolId: str, Username: str, UserAttributes: list[dict[str, str]]
    ) -> None:  # noqa: N803
        self.users[Username].update({a["Name"]: a["Value"] for a in UserAttributes})
        self.calls.append(("attach", Username))

    def admin_user_global_sign_out(self, UserPoolId: str, Username: str) -> None:  # noqa: N803
        self.calls.append(("sign_out", Username))

    def admin_delete_user(self, UserPoolId: str, Username: str) -> None:  # noqa: N803
        self.users.pop(Username, None)
        self.calls.append(("delete", Username))


class FakeParameters:
    """The customer labels, one per number, handed out a page at a time."""

    def __init__(self) -> None:
        self.values = {
            f"{PATH}/{n:04d}": json.dumps({"customer": f"{n:04d}", "status": FREE}) for n in range(1, POOL + 1)
        }
        self.values[VERSIONS] = json.dumps(["v1.0"])
        self.writes = 0

    def versions(self) -> list[str]:
        return json.loads(self.values[VERSIONS])

    def label(self, number: str) -> dict[str, Any]:
        return json.loads(self.values[f"{PATH}/{number}"])

    def get_parameter(self, Name: str) -> dict[str, Any]:  # noqa: N803
        return {"Parameter": {"Name": Name, "Value": self.values[Name]}}

    def put_parameter(self, Name: str, Value: str, **_: Any) -> None:  # noqa: N803
        self.values[Name] = Value
        self.writes += 1

    def get_parameters_by_path(self, Path: str, NextToken: str | None = None, **_: Any) -> dict[str, Any]:  # noqa: N803
        names = sorted(name for name in self.values if name.startswith(Path + "/"))
        start = int(NextToken or 0)
        page: dict[str, Any] = {
            "Parameters": [{"Name": name, "Value": self.values[name]} for name in names[start : start + PAGE]]
        }
        if start + PAGE < len(names):
            page["NextToken"] = str(start + PAGE)
        return page


class FakeBody:
    def __init__(self, raw: bytes) -> None:
        self.raw = raw

    def read(self, amount: int | None = None) -> bytes:
        return self.raw if amount is None else self.raw[:amount]


class FakeFiles:
    """The support bucket: objects by key, listed a few at a time."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def hold(self, key: str, content: Any) -> None:
        self.objects[key] = content if isinstance(content, bytes) else json.dumps(content).encode()

    def held(self, key: str) -> Any:
        return json.loads(self.objects[key])

    def list_objects_v2(self, Bucket: str, Prefix: str, ContinuationToken: str | None = None) -> dict[str, Any]:  # noqa: N803
        keys = sorted(key for key in self.objects if key.startswith(Prefix))
        start = int(ContinuationToken or 0)
        page: dict[str, Any] = {"Contents": [{"Key": key} for key in keys[start : start + 2]]}
        if start + 2 < len(keys):
            page |= {"IsTruncated": True, "NextContinuationToken": str(start + 2)}
        return page

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:  # noqa: N803
        if Key not in self.objects:
            raise NoSuchKey
        return {"Body": FakeBody(self.objects[Key])}

    def put_object(self, Bucket: str, Key: str, Body: bytes, **_: Any) -> None:  # noqa: N803
        self.objects[Key] = Body


CURRENT: dict[str, Any] = {}
GROUPS = "cognito:groups"
OPERATORS = "operators"
OPERATOR = "77777777-2222-3333-4444-555555555555"
OPERATOR_EMAIL = "operator@example.test"

ENVIRONMENT = {
    "TABLE_HASH_KEY": "pk",
    "TABLE_RANGE_KEY": "sk",
    "USER_POOL_ID": "pool",
    "CUSTOMER_ATTRIBUTE": ATTRIBUTE,
    "CUSTOMER_FREE_STATUS": FREE,
    "CUSTOMER_PARAMETER_PATH": PATH,
    "CUSTOMER_TABLE_NAME_TEMPLATE": "test-customer-{number}-tbl",
    "CUSTOMER_TABLE_ARN_TEMPLATE": "arn:aws:dynamodb:eu-west-2:111122223333:table/test-customer-{number}-tbl",
    "CUSTOMER_KEY_ALIAS_TEMPLATE": "alias/test-customer-{number}-key",
    "DATA_ROLE_ARN": "arn:aws:iam::111122223333:role/test-data-role",
    "DATA_ACTIONS": "dynamodb:Query,dynamodb:GetItem",
    "VERSIONS_PARAMETER": VERSIONS,
    "REGISTRY_TABLE_NAME": "registry",
    "VERSION_TAG_PATTERN": r"^v[0-9]+\.[0-9]+(\.[0-9]+)?$",
    "GROUPS_CLAIM": GROUPS,
    "OPERATORS_GROUP": OPERATORS,
    "SUPPORT_BUCKET": "test-support",
    "SUPPORT_REQUESTS_PREFIX": "requests/",
    "SUPPORT_REPLIES_PREFIX": "replies/",
}


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    config = api_tool.build_api(tmp_path / "api", [])
    for name, value in ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    sys.modules.pop("handler", None)
    import handler

    handler.CONFIG_PATH = config
    handler.config.cache_clear()
    handler.tables = {}
    handler.people_service = FakeDirectory()
    handler.labels = FakeParameters()
    handler.uids = FakeTable()
    handler.people_service.register(OWNER, OWNER_EMAIL)
    handler.people_service.register(STRANGER, "other@example.test")

    def store(number: str) -> FakeTable:
        if not handler.CUSTOMER_NUMBER.fullmatch(number):
            raise handler.Refused(400, {"error": "unknown_customer"})
        return handler.tables.setdefault(number, FakeTable())

    monkeypatch.setattr(handler, "store", store)
    monkeypatch.setattr(handler, "directory", lambda: handler.people_service)
    monkeypatch.setattr(handler, "parameters", lambda: handler.labels)
    monkeypatch.setattr(handler, "registry", lambda: handler.uids)
    handler.people_service.register(OPERATOR, OPERATOR_EMAIL)
    handler.people_service.groups[OPERATOR] = ["another", OPERATORS]
    handler.support_files = FakeFiles()
    monkeypatch.setattr(handler, "files", lambda: handler.support_files)
    # No portal has been built unless a test says so; nothing here looks a name up.
    handler.portals = set()
    handler.looks_up = handler.has_address
    monkeypatch.setattr(handler, "has_address", lambda host, port: host in handler.portals)
    CURRENT["directory"] = handler.people_service
    return handler


def event(
    body: Any = None,
    subject: str | None = OWNER,
    email: str = OWNER_EMAIL,
    method: str = "POST",
    stale: bool = False,
    **path: str,
) -> dict[str, Any]:
    """A request as API Gateway passes it on. The token carries the person's customer
    number as the sign-in service holds it now, unless the token is `stale`."""
    claims = {"sub": subject, "email": email} if subject else {}
    number = None if stale or not subject else CURRENT["directory"].number_of(subject)
    if number:
        claims[ATTRIBUTE] = number
    groups = CURRENT["directory"].groups.get(subject or "", [])
    if groups:
        # A list in a token reaches the function as text.
        claims[GROUPS] = f"[{' '.join(groups)}]"
    made: dict[str, Any] = {"requestContext": {"authorizer": {"jwt": {"claims": claims}}, "http": {"method": method}}}
    if body is not None:
        made["body"] = body if isinstance(body, str) else json.dumps(body)
    if path:
        made["pathParameters"] = path
    return made


def answer(response: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    assert response["headers"]["cache-control"] == "no-store"
    assert response["statusCode"] not in (403, 404), "the distribution would replace these with the not-found page"
    return response["statusCode"], json.loads(response["body"])


def view(api: Any, subject: str = OWNER, email: str = OWNER_EMAIL) -> dict[str, Any]:
    return answer(api.read(event(subject=subject, email=email)))[1]


@pytest.fixture
def firm(api: Any) -> Any:
    """An API with one firm in it: the owner enrolled as customer 0001 and the details saved."""
    assert answer(api.enrol(event()))[0] == 200
    assert answer(api.write(event({"values": {**YOU, **FIRM}}, section="signup")))[0] == 200
    return api


def invite(api: Any, email: str = "alex@example.test", role: str = "admin", **who: Any) -> tuple[int, dict[str, Any]]:
    return answer(api.people(event({"values": {"invite_email": email, "invite_role": role}}, **who)))


def member(api: Any, email: str) -> dict[str, Any]:
    return next(person for person in view(api)["people"] if person["email"] == email)


def company_values(api: Any) -> dict[str, Any]:
    """Every question that must be answered, answered."""
    values: dict[str, Any] = {}
    for section in api.config()["company"]["sections"]:
        for field in section["fields"]:
            if field["type"] == "note" or field["id"] in values or not field.get("required"):
                continue
            if field["type"] in ("radio", "select"):
                values[field["id"]] = field["options"][0]["value"]
            elif field["type"] == "number":
                values[field["id"]] = str(field.get("min", 1))
            elif field["type"] == "checkbox":
                values[field["id"]] = True
            else:
                values[field["id"]] = "1A234B" if "account" in field["id"] else "Sam Example"
    return values


# ------------------------------------------------------------ who is asking


def test_a_request_without_a_person_is_refused_everywhere(api: Any) -> None:
    nobody = {"subject": None}
    assert answer(api.read(event(**nobody))) == (401, {"error": "not_signed_in"})
    for handler in (api.enrol, api.accept, api.people):
        assert answer(handler(event({"values": {}}, **nobody)))[0] == 401
    assert answer(api.write(event({"values": {}}, section="signup", **nobody)))[0] == 401


def test_a_signed_in_person_with_no_firm_reads_as_nobody_and_can_save_nothing(api: Any) -> None:
    assert view(api)["member"] is None
    status, body = answer(api.write(event({"values": {**YOU, **FIRM}}, section="signup")))
    assert (status, body["error"]) == (400, "no_firm")
    assert api.tables == {}, "no customer's table was touched"


@pytest.mark.parametrize("claim", ["1; DROP", "../0002", "0001/x", "", "abc", "1" * 13])
def test_a_customer_number_that_is_not_a_number_is_never_used(api: Any, claim: str) -> None:
    request = event()
    request["requestContext"]["authorizer"]["jwt"]["claims"][ATTRIBUTE] = claim
    assert answer(api.read(request))[1]["member"] is None
    assert api.tables == {}


# ------------------------------------------------------------------- enrolling


def test_enrolling_takes_the_lowest_free_customer_number_once(api: Any) -> None:
    status, first = answer(api.enrol(event()))
    assert (status, first) == (200, {"member": {"role": "owner"}, "renew": True})
    assert api.people_service.number_of(OWNER) == "0001"
    assert "customer" not in json.dumps(first), "the number is not shown to the browser"
    assert answer(api.enrol(event())) == (200, {"member": {"role": "owner"}, "renew": False})
    assert list(api.tables) == ["0001"], "a second call takes no second number"

    seen = view(api)
    assert seen["member"] == {"role": "owner", "sub": OWNER}
    assert [person["email"] for person in seen["people"]] == [OWNER_EMAIL]
    assert [change["what"] for change in seen["changes"]] == ["created"]
    label = api.labels.label("0001")
    assert (label["status"], label["customer"]) == ("signed up", "0001")
    assert label["signed_up_on"] and label["delete_after"] is None
    assert api.labels.label("0002")["status"] == FREE


def test_each_firm_gets_a_table_of_its_own(api: Any) -> None:
    api.enrol(event())
    api.enrol(event(subject=STRANGER, email="other@example.test"))
    assert (api.people_service.number_of(OWNER), api.people_service.number_of(STRANGER)) == ("0001", "0002")
    assert sorted(api.tables) == ["0001", "0002"]
    assert "member#" + OWNER in api.tables["0001"].sorts("FIRM")
    assert "member#" + STRANGER in api.tables["0002"].sorts("FIRM")


def test_a_number_someone_else_took_a_moment_ago_is_passed_over(api: Any) -> None:
    # The label still says free, but another sign-up has just claimed the table.
    api.store("0001").put_item({"pk": "FIRM", "sk": "claim", "data": {"by": "someone-else"}})
    api.enrol(event())
    assert api.people_service.number_of(OWNER) == "0002"
    assert api.tables["0001"].sorts("FIRM") == ["claim"], "the other firm's table is left alone"


def test_a_token_from_before_enrolling_does_not_claim_a_second_number(api: Any) -> None:
    api.enrol(event())
    assert answer(api.read(event(stale=True)))[1]["member"] is None, "the old token names no customer"
    assert answer(api.enrol(event(stale=True))) == (200, {"member": {"role": "owner"}, "renew": True})
    assert list(api.tables) == ["0001"]


def test_when_every_number_is_taken_a_new_firm_is_asked_to_wait(api: Any) -> None:
    for name, value in api.labels.values.items():
        if name.startswith(PATH + "/"):
            api.labels.values[name] = json.dumps({**json.loads(value), "status": "signed up"})
    status, body = answer(api.enrol(event()))
    assert (status, body["error"]) == (409, "no_capacity")
    assert body["problems"] == [api.config()["messages"]["no_capacity"]]
    assert api.people_service.number_of(OWNER) is None


def test_the_free_numbers_are_found_across_every_page_of_labels(api: Any) -> None:
    assert POOL > PAGE
    assert api.free_numbers() == [f"{n:04d}" for n in range(1, POOL + 1)]


def test_a_person_the_firm_removed_is_not_given_a_firm_of_their_own(firm: Any) -> None:
    invite(firm)
    alex = member(firm, "alex@example.test")["sub"]
    still_valid_token = event(subject=alex, email="alex@example.test")
    firm.people(event(method="DELETE", member=alex))
    assert answer(firm.read(still_valid_token))[1]["member"] is None
    assert answer(firm.enrol(still_valid_token))[0] == 400
    assert answer(firm.enrol(event(subject=alex, email="alex@example.test", stale=True))) == (
        401,
        {"error": "not_signed_in"},
    )
    assert list(firm.tables) == ["0001"]


# --------------------------------------------------------------- the label


def test_the_label_follows_what_the_firm_has_saved(firm: Any) -> None:
    label = firm.labels.label("0001")
    assert (label["status"], label["name"], label["regulator_number"]) == ("signed up", FIRM["account_name"], "123456")
    assert (label["account_type"], label["portal"], label["regulator"], label["legal_form"]) == (
        "partnership",
        "practice",
        "sra",
        "partnership",
    )
    assert label["slug"] == "example-law"
    assert label["company_number"] is None, "a partnership has no company number"

    firm.write(event({"values": company_values(firm)}, section="company"))
    assert firm.labels.label("0001")["status"] == "signed up", "the agreement is still to do"
    firm.accept(event({"values": ACCEPT}))
    assert firm.labels.label("0001")["status"] == "set-up complete"


def test_the_label_is_written_only_when_it_changes(firm: Any) -> None:
    before = firm.labels.writes
    firm.write(event({"values": {**YOU, **FIRM}}, section="signup"))
    assert firm.labels.writes == before


def test_a_customer_marked_as_left_stays_left(firm: Any) -> None:
    firm.write_label("0001", status="left", left_on="2027-01-10")
    firm.write(event({"values": {**YOU, **FIRM, "account_name": "Renamed LLP"}}, section="signup"))
    label = firm.labels.label("0001")
    assert (label["status"], label["name"], label["slug"]) == ("left", "Renamed LLP", "renamed-llp")
    assert label["delete_after"] == "2034-01-10"


@pytest.mark.parametrize(
    ("left_on", "last_case", "expected"),
    [
        (None, None, None),
        (None, "2026-12-01", None),
        ("2027-01-10", None, "2034-01-10"),
        ("2027-01-10", "2026-12-01", "2033-12-01"),
        ("2027-01-10", "2028-02-29", "2035-02-28"),
    ],
    ids=["still a customer", "still a customer with cases", "left, no case", "left, after last case", "leap day"],
)
def test_records_may_go_seven_years_after_the_last_case_and_never_while_a_customer(
    api: Any, left_on: str | None, last_case: str | None, expected: str | None
) -> None:
    assert api.config()["retention"]["years"] == 7
    assert api.delete_after(left_on, last_case) == expected


# ---------------------------------------------------- reaching one customer


def test_a_request_is_given_one_customers_table_and_key_and_nothing_else(api: Any) -> None:
    policy = api.session_policy("0007")
    table, key = policy["Statement"]
    assert table["Resource"] == "arn:aws:dynamodb:eu-west-2:111122223333:table/test-customer-0007-tbl"
    assert table["Action"] == ["dynamodb:Query", "dynamodb:GetItem"]
    assert key["Condition"] == {"ForAnyValue:StringEquals": {"kms:ResourceAliases": "alias/test-customer-0007-key"}}
    assert "0008" not in json.dumps(policy) and "*" not in table["Resource"]


# ---------------------------------------------------------------------- saving


def test_details_are_split_between_the_person_and_the_firm_and_read_back_whole(firm: Any) -> None:
    seen = view(firm)
    assert seen["signup"]["values"] == {**YOU, **FIRM}
    mine = firm.tables["0001"]
    assert mine.data("PERSON#" + OWNER, "person")["values"] == YOU
    firm_details = mine.items[("FIRM", "firm")]
    assert firm_details["data"]["values"] == FIRM


def test_only_known_fields_on_show_are_kept(firm: Any) -> None:
    sent = {**YOU, **FIRM, "is_admin": True, "person_password": "Secret-password-1", "company_number": "12345678"}
    stored = answer(firm.write(event({"values": sent}, section="signup")))[1]["signup"]["values"]
    assert not {"is_admin", "person_password", "company_number"} & set(stored)


def test_details_that_fail_the_form_rules_are_refused_and_nothing_changes(firm: Any) -> None:
    before = dict(firm.tables["0001"].items)
    bad = {**YOU, **FIRM, "person_email": "sam-at-example", "account_name": ""}
    status, body = answer(firm.write(event({"values": bad}, section="signup")))
    assert status == 422
    assert set(body["errors"]) == {"person_email", "account_name"}
    assert firm.tables["0001"].items == before


@pytest.mark.parametrize("value", [{"nested": 1}, ["a"], 12, "x" * 5000])
def test_a_value_of_the_wrong_shape_or_size_is_refused(firm: Any, value: Any) -> None:
    status, body = answer(firm.write(event({"values": {**YOU, **FIRM, "account_name": value}}, section="signup")))
    assert status == 422
    assert "account_name" in body["errors"]


def test_a_choice_that_is_not_one_of_the_options_is_refused(firm: Any) -> None:
    status, body = answer(firm.write(event({"values": {**YOU, **FIRM, "person_role": "emperor"}}, section="signup")))
    assert status == 422
    assert "person_role" in body["errors"]


@pytest.mark.parametrize("body", ["not json", "[]", '{"values": []}'])
def test_a_body_that_is_not_the_expected_json_is_refused(firm: Any, body: str) -> None:
    assert answer(firm.write(event(body, section="signup")))[0] == 400


def test_a_body_over_the_size_limit_is_refused(firm: Any) -> None:
    oversized = json.dumps({"values": {"account_name": "x" * (firm.config()["limits"]["max_body_bytes"] + 1)}})
    assert answer(firm.write(event(oversized, section="signup"))) == (400, {"error": "too_large"})


def test_an_unknown_section_is_refused(firm: Any) -> None:
    assert answer(firm.write(event({"values": {}}, section="agreement"))) == (400, {"error": "unknown_section"})


def test_company_information_is_saved_without_fee_earners_or_charging_answers(firm: Any) -> None:
    sent = {"values": {**company_values(firm), "private_rate_a": "300"}, "feeEarners": [{"name": "Sam"}]}
    status, body = answer(firm.write(event(sent, section="company")))
    assert status == 200, body
    assert set(body["company"]) == {"values", "savedAt"}
    assert not any(name.startswith(("private_", "position_")) for name in body["company"]["values"])
    assert body["company"]["values"]["product_version"] == "v1.0"


# ----------------------------------------------------------------- separation


def test_two_firms_never_see_each_other(firm: Any) -> None:
    firm.enrol(event(subject=STRANGER, email="other@example.test"))
    other = {**YOU, **FIRM, "account_name": "Other Firm", "person_email": "other@example.test"}
    firm.write(event({"values": other}, section="signup", subject=STRANGER, email="other@example.test"))
    assert view(firm)["signup"]["values"]["account_name"] == FIRM["account_name"]
    theirs = view(firm, STRANGER, "other@example.test")
    assert theirs["signup"]["values"]["account_name"] == "Other Firm"
    assert [person["email"] for person in theirs["people"]] == ["other@example.test"]
    assert firm.tables["0001"].data("FIRM", "firm")["values"]["account_name"] == FIRM["account_name"]
    assert firm.tables["0002"].data("FIRM", "firm")["values"]["account_name"] == "Other Firm"
    assert (firm.labels.label("0001")["name"], firm.labels.label("0002")["name"]) == (
        FIRM["account_name"],
        "Other Firm",
    )


def test_a_person_cannot_act_on_a_member_of_another_firm(firm: Any) -> None:
    firm.enrol(event(subject=STRANGER, email="other@example.test"))
    status, body = answer(firm.people(event(method="DELETE", member=STRANGER)))
    assert (status, body["error"]) == (400, "unknown_member")
    assert view(firm, STRANGER, "other@example.test")["member"] is not None


# --------------------------------------------------------------------- people


def test_an_owner_invites_an_administrator_who_then_belongs_to_the_firm(firm: Any) -> None:
    status, body = invite(firm, "Alex@Example.test")
    assert status == 200
    assert [(person["email"], person["role"]) for person in body["people"]] == [
        (OWNER_EMAIL, "owner"),
        ("alex@example.test", "admin"),
    ]
    assert firm.people_service.calls[-1] == ("create", "alex@example.test")
    invited = member(firm, "alex@example.test")
    assert firm.people_service.number_of(invited["sub"]) == "0001", "their sign-in carries the same customer number"
    assert list(firm.tables) == ["0001"], "an invitation takes no new number"
    theirs = view(firm, invited["sub"], "alex@example.test")
    assert theirs["member"]["role"] == "admin"
    assert theirs["signup"]["values"]["account_name"] == FIRM["account_name"], "they see the firm's details"
    assert theirs["signup"]["values"]["person_email"] == "alex@example.test", "and their own, not the owner's"
    assert "person_name" not in theirs["signup"]["values"]
    assert body["changes"][0]["what"] == "invited"


def test_an_email_address_that_already_has_an_account_cannot_be_invited(firm: Any) -> None:
    invite(firm)
    status, body = invite(firm)
    assert (status, body["error"]) == (409, "invite_exists")
    assert len(view(firm)["people"]) == 2


def test_an_invitation_needs_a_real_address_and_a_known_role(firm: Any) -> None:
    assert invite(firm, "not-an-address")[0] == 422
    status, body = invite(firm, role="emperor")
    assert status == 422
    assert "invite_role" in body["errors"]
    assert not any(call[0] == "create" for call in firm.people_service.calls)


def test_an_administrator_can_save_answers_but_not_invite_accept_or_manage(firm: Any) -> None:
    invite(firm)
    admin = {"subject": member(firm, "alex@example.test")["sub"], "email": "alex@example.test"}
    assert answer(firm.write(event({"values": company_values(firm)}, section="company", **admin)))[0] == 200

    for refused in (
        firm.people(event({"values": {"invite_email": "jo@example.test", "invite_role": "admin"}}, **admin)),
        firm.people(event({"role": "owner"}, method="PUT", member=admin["subject"], **admin)),
        firm.people(event(method="DELETE", member=OWNER, **admin)),
        firm.accept(event({"values": ACCEPT}, **admin)),
    ):
        status, body = answer(refused)
        assert (status, body["error"]) == (400, "not_allowed")
        assert body["problems"] == [firm.config()["messages"]["not_allowed"]]
    assert len(view(firm)["people"]) == 2
    assert view(firm)["agreement"] is None


def test_an_owner_can_make_an_administrator_an_owner_and_back(firm: Any) -> None:
    invite(firm)
    alex = member(firm, "alex@example.test")["sub"]
    assert answer(firm.people(event({"role": "owner"}, method="PUT", member=alex)))[0] == 200
    assert view(firm, alex, "alex@example.test")["member"]["role"] == "owner"
    assert answer(firm.people(event({"role": "admin"}, method="PUT", member=alex)))[0] == 200
    assert member(firm, "alex@example.test")["role"] == "admin"
    assert answer(firm.people(event({"role": "emperor"}, method="PUT", member=alex)))[0] == 422


def test_a_firm_always_keeps_an_owner(firm: Any) -> None:
    invite(firm)
    for last_owner_leaving in (
        firm.people(event({"role": "admin"}, method="PUT", member=OWNER)),
        firm.people(event(method="DELETE", member=OWNER)),
    ):
        status, body = answer(last_owner_leaving)
        assert (status, body["error"]) == (409, "last_owner")
    assert view(firm)["member"]["role"] == "owner"


def test_removing_a_person_ends_their_access_and_their_sign_in(firm: Any) -> None:
    invite(firm)
    alex = member(firm, "alex@example.test")["sub"]
    status, body = answer(firm.people(event(method="DELETE", member=alex)))
    assert status == 200
    assert [person["email"] for person in body["people"]] == [OWNER_EMAIL]
    assert view(firm, alex, "alex@example.test")["member"] is None
    assert firm.tables["0001"].sorts("PERSON#" + alex) == []
    assert "member#" + alex not in firm.tables["0001"].sorts("FIRM")
    assert firm.people_service.calls[-2:] == [("sign_out", alex), ("delete", alex)]
    assert answer(firm.write(event({"values": company_values(firm)}, section="company", subject=alex)))[0] == 400


def test_a_firm_cannot_have_more_people_than_the_limit(firm: Any) -> None:
    firm.config()["limits"]["max_members"] = 2
    assert invite(firm, "one@example.test")[0] == 200
    status, body = invite(firm, "two@example.test")
    assert (status, body["error"]) == (409, "too_many_members")


# ------------------------------------------------------------------ agreement


def test_an_owner_accepting_the_agreement_records_who_and_which_version(firm: Any) -> None:
    status, body = answer(firm.accept(event({"values": ACCEPT})))
    agreement = build_tool.load_site()["agreement"]
    assert status == 200
    assert (body["agreement"]["acceptedBy"], body["agreement"]["acceptedByEmail"]) == ("Sam Example", OWNER_EMAIL)
    assert (body["agreement"]["id"], body["agreement"]["version"]) == (agreement["id"], agreement["version"])
    assert view(firm)["agreement"] == body["agreement"]


def test_an_acceptance_is_written_once_and_accepting_again_answers_with_the_one_on_record(firm: Any) -> None:
    first = answer(firm.accept(event({"values": ACCEPT})))[1]["agreement"]
    changes = len(view(firm)["changes"])
    status, body = answer(firm.accept(event({"values": {**ACCEPT, "accept_name": "Someone Else"}})))
    assert (status, body) == (200, {"agreement": first}), (
        "the record is not rewritten, and the second press is not a failure"
    )
    assert view(firm)["agreement"] == first
    assert len(view(firm)["changes"]) == changes, "and it is not recorded as a second acceptance"


def test_an_acceptance_recorded_before_the_label_was_brought_up_to_date_is_finished_by_accepting_again(
    firm: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What happened on 2 December 2026: the record was written, then bringing the label up to date failed."""
    firm.write(event({"values": company_values(firm)}, section="company"))
    described = firm.describe

    def fails(*_: Any, **__: Any) -> None:
        raise RuntimeError("the label could not be read")

    monkeypatch.setattr(firm, "describe", fails)
    with pytest.raises(RuntimeError):
        firm.accept(event({"values": ACCEPT}))
    assert firm.labels.label("0001")["status"] != firm.config()["customerStatuses"]["complete"]
    monkeypatch.setattr(firm, "describe", described)
    assert answer(firm.accept(event({"values": ACCEPT})))[0] == 200
    assert firm.labels.label("0001")["status"] == firm.config()["customerStatuses"]["complete"]


def test_the_agreement_is_not_accepted_without_the_tick(firm: Any) -> None:
    status, body = answer(firm.accept(event({"values": {**ACCEPT, "accept_tick": False}})))
    assert status == 422
    assert "accept_tick" in body["errors"]


# -------------------------------------------------------------- change record


def test_every_change_is_recorded_with_who_made_it_newest_first(firm: Any) -> None:
    firm.write(event({"values": company_values(firm)}, section="company"))
    invite(firm)
    firm.accept(event({"values": ACCEPT}))
    changes = view(firm)["changes"]
    assert [change["what"] for change in changes] == ["agreement", "invited", "company", "signup", "version", "created"]
    assert all(change["by"] == OWNER_EMAIL and change["at"].endswith("Z") for change in changes)
    assert changes[1]["subject"] == "alex@example.test"


def test_a_refused_change_is_not_recorded(firm: Any) -> None:
    before = len(view(firm)["changes"])
    firm.write(event({"values": {**YOU, **FIRM, "account_name": ""}}, section="signup"))
    assert len(view(firm)["changes"]) == before


# ---------------------------------------------------------------- shared rules


def shared_cases() -> list[dict[str, Any]]:
    return json.loads((ROOT / "tests" / "fixtures" / "validation_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", shared_cases(), ids=lambda case: case["name"])
def test_the_api_applies_the_same_rules_as_the_browser(api: Any, case: dict[str, Any]) -> None:
    import validation

    messages = json.loads((ROOT / "site" / "config" / "forms.json").read_text(encoding="utf-8"))["messages"]
    assert validation.validate_field(case["field"], case["values"], messages, 2000) == case["message"]


# -------------------------------------------------------------------- versions


def tag_made(name: str, kind: str = "tag") -> dict[str, Any]:
    """The event the repository raises when a reference is created."""
    return {"detail": {"event": "referenceCreated", "referenceType": kind, "referenceName": name}}


def choose(api: Any, version: str) -> tuple[int, dict[str, Any]]:
    values = {**company_values(api), "product_version": version}
    return answer(api.write(event({"values": values}, section="company")))


def test_the_versions_on_offer_are_read_with_the_account(firm: Any) -> None:
    assert view(firm)["versions"] == ["v1.0"]
    assert answer(firm.read(event(stale=True)))[1]["versions"] == ["v1.0"], "and before a person has a firm"


def test_tagging_a_release_puts_it_on_offer_in_order(api: Any) -> None:
    assert api.catalogue(tag_made("v1.10")) == {"versions": ["v1.0", "v1.10"]}
    assert api.catalogue(tag_made("v1.2"))["versions"] == ["v1.0", "v1.2", "v1.10"], "by number, not as text"
    assert api.catalogue(tag_made("v1.2"))["versions"] == ["v1.0", "v1.2", "v1.10"], "a tag made twice is offered once"
    assert api.labels.versions() == ["v1.0", "v1.2", "v1.10"]


@pytest.mark.parametrize(
    "event_made",
    [tag_made("release-candidate"), tag_made("v2"), tag_made("v1.1; rm -rf"), tag_made("v1.1", kind="branch"), {}],
    ids=["not a version", "no minor number", "not a clean name", "a branch", "no detail"],
)
def test_anything_that_is_not_a_version_tag_is_left_out(api: Any, event_made: dict[str, Any]) -> None:
    assert api.catalogue(event_made) == {"versions": ["v1.0"]}
    assert api.labels.versions() == ["v1.0"]


def test_a_firm_chooses_a_version_and_can_move_to_a_newer_one(firm: Any) -> None:
    assert choose(firm, "v1.0")[0] == 200
    assert firm.labels.label("0001")["version"] == "v1.0"

    status, body = choose(firm, "v1.1")
    assert status == 422
    assert "product_version" in body["errors"], "a version that is not on offer cannot be chosen"

    firm.catalogue(tag_made("v1.1"))
    assert choose(firm, "v1.1")[0] == 200
    assert view(firm)["company"]["values"]["product_version"] == "v1.1"
    assert firm.labels.label("0001")["version"] == "v1.1"
    moves = [change for change in view(firm)["changes"] if change["what"] == "version"]
    assert [move["subject"] for move in moves] == ["v1.1", "v1.0"], "each move is in the change record"


def test_a_firm_is_not_moved_back_to_an_older_version(firm: Any) -> None:
    firm.catalogue(tag_made("v1.1"))
    choose(firm, "v1.1")
    status, body = choose(firm, "v1.0")
    assert status == 422
    assert body["errors"]["product_version"] == firm.config()["messages"]["version_older"]
    assert view(firm)["company"]["values"]["product_version"] == "v1.1"


def test_a_firm_that_signs_up_runs_the_newest_version_without_being_asked(api: Any) -> None:
    api.catalogue(tag_made("v1.1"))
    assert answer(api.enrol(event()))[0] == 200
    assert answer(api.write(event({"values": {**YOU, **FIRM}}, section="signup")))[0] == 200
    assert view(api)["company"]["values"] == {"product_version": "v1.1", "auto_upgrade": False}
    assert api.labels.label("0001")["version"] == "v1.1"
    # Saving the details again does not move it, or start it again.
    api.catalogue(tag_made("v1.2"))
    assert answer(api.write(event({"values": {**YOU, **FIRM}}, section="signup")))[0] == 200
    assert view(api)["company"]["values"]["product_version"] == "v1.1"
    assert sum(change["what"] == "version" for change in view(api)["changes"]) == 1


def test_a_firm_that_asks_to_be_upgraded_automatically_runs_each_new_version(firm: Any) -> None:
    firm.catalogue(tag_made("v1.1"))
    values = {**company_values(firm), "product_version": "v1.0", "auto_upgrade": True}
    status, body = answer(firm.write(event({"values": values}, section="company")))
    assert status == 200, body
    assert body["company"]["values"]["product_version"] == "v1.1", "it is on the newest from the moment it asks"
    assert firm.labels.label("0001")["auto_upgrade"] is True, "the customer's label says it asked"
    firm.catalogue(tag_made("v1.2"))
    assert view(firm)["company"]["values"]["product_version"] == "v1.2"
    # A firm that has not asked stays where it is.
    assert choose(firm, "v1.2")[0] == 200
    assert firm.labels.label("0001")["auto_upgrade"] is None, "and its label no longer says it asked"
    firm.catalogue(tag_made("v1.3"))
    assert view(firm)["company"]["values"]["product_version"] == "v1.2"


def test_saving_again_on_the_same_version_records_no_move(firm: Any) -> None:
    choose(firm, "v1.0")
    choose(firm, "v1.0")
    assert sum(change["what"] == "version" for change in view(firm)["changes"]) == 1


# ---------------------------------------------------------- kinds of account

OFFICE = {"office_line1": "1 High Street", "office_town": "London", "office_postcode": "SE1 1AA"}
# One complete, valid sign-up for each kind of account, and the facts every kind is reduced to.
KINDS: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "sole_practice": (
        {"account_name": "Sam Example", "trading_name": "Example & Co", "sra_number": "123456", **OFFICE},
        {
            "portal": "practice",
            "regulator": "sra",
            "legal_form": "sole",
            "regulator_number": "123456",
            "company_number": None,
            "slug": "example-co",
        },
    ),
    "partnership": (
        {"account_name": "Example Law", "sra_number": "123456", "principals": "A Partner, B Partner", **OFFICE},
        {
            "portal": "practice",
            "regulator": "sra",
            "legal_form": "partnership",
            "regulator_number": "123456",
            "company_number": None,
            "slug": "example-law",
        },
    ),
    "llp": (
        {
            "account_name": "Example Law LLP",
            "company_number": "OC123456",
            "sra_number": "654321",
            "principals": "A Member, B Member",
            **OFFICE,
        },
        {
            "portal": "practice",
            "regulator": "sra",
            "legal_form": "llp",
            "regulator_number": "654321",
            "company_number": "OC123456",
            "slug": "example-law-llp",
        },
    ),
    "company": (
        {
            "account_name": "Example Law Limited",
            "company_number": "01234567",
            "sra_number": "654321",
            "principals": "A Director",
            **OFFICE,
        },
        {
            "portal": "practice",
            "regulator": "sra",
            "legal_form": "company",
            "regulator_number": "654321",
            "company_number": "01234567",
            "slug": "example-law-limited",
        },
    ),
    "freelance_solicitor": (
        {"account_name": "Sam Example", "sra_number": "112233", "reserved_work": "yes", "insured": "yes", **OFFICE},
        {
            "portal": "practice",
            "regulator": "sra",
            "legal_form": "individual",
            "regulator_number": "112233",
            "company_number": None,
            "slug": "sam-example",
        },
    ),
    "costs_lawyer": (
        {
            "account_name": "Example Costs Ltd",
            "legal_form": "company",
            "company_number": "07654321",
            "cl_number": "cl 1234",
            "instructed_by": "firms",
            "insured": "yes",
            **OFFICE,
        },
        {
            "portal": "costs",
            "regulator": "clsb",
            "legal_form": "company",
            "regulator_number": "CL1234",
            "company_number": "07654321",
            "slug": "example-costs-ltd",
        },
    ),
    "costs_draftsman": (
        {"account_name": "Jo Example", "legal_form": "sole", "instructed_by": "both", "insured": "no", **OFFICE},
        {
            "portal": "costs",
            "regulator": "none",
            "legal_form": "sole",
            "regulator_number": None,
            "company_number": None,
            "slug": "jo-example",
        },
    ),
}


def sign_up_as(api: Any, kind: str, answers: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    return answer(api.write(event({"values": {**YOU, "account_type": kind, **answers}}, section="signup")))


def test_there_is_a_sign_up_for_every_kind_of_account(api: Any) -> None:
    assert [kind["id"] for kind in api.config()["signup"]["types"]] == list(KINDS)


@pytest.mark.parametrize("kind", list(KINDS))
def test_every_kind_of_account_is_reduced_to_the_same_facts(api: Any, kind: str) -> None:
    answers, facts = KINDS[kind]
    api.enrol(event())
    status, body = sign_up_as(api, kind, answers)
    assert status == 200, body

    account = api.tables["0001"].data("FIRM", "firm")["account"]
    assert set(account) == {
        "type",
        "portal",
        "regulator",
        "legal_form",
        "name",
        "trading_name",
        "slug",
        "regulator_number",
        "company_number",
    }
    assert account["type"] == kind
    assert account["name"] == answers["account_name"]
    assert {name: account[name] for name in facts} == facts

    label = api.labels.label("0001")
    assert (label["account_type"], label["name"], label["slug"], label["portal"]) == (
        kind,
        account["name"],
        facts["slug"],
        facts["portal"],
    )
    assert (label["regulator"], label["regulator_number"]) == (facts["regulator"], facts["regulator_number"])


@pytest.mark.parametrize("kind", list(KINDS))
def test_each_kind_is_asked_only_its_own_questions(api: Any, kind: str) -> None:
    """Answers to another kind's questions are not kept, and this kind's required ones are insisted on."""
    answers, _ = KINDS[kind]
    own = {field["id"] for field in next(k for k in api.config()["signup"]["types"] if k["id"] == kind)["fields"]}
    every_question = {field["id"] for k in api.config()["signup"]["types"] for field in k["fields"]}
    strays = {name: "x" for name in every_question - own}
    api.enrol(event())
    status, body = sign_up_as(api, kind, {**answers, **strays})
    assert status == 200, body
    assert not set(strays) & set(body["signup"]["values"])

    status, body = sign_up_as(api, kind, {"account_name": answers["account_name"]})
    assert status == 422 and body["errors"], "the rest of this kind's questions are still required"


def test_what_only_some_kinds_have_is_not_asked_of_the_others(api: Any) -> None:
    asked = {kind["id"]: {field["id"] for field in kind["fields"]} for kind in api.config()["signup"]["types"]}
    assert "trading_name" not in asked["freelance_solicitor"], "a freelance solicitor practises in their own name"
    assert "company_number" not in asked["freelance_solicitor"] | asked["sole_practice"] | asked["partnership"]
    assert "company_number" in asked["llp"] & asked["company"]
    assert "cl_number" in asked["costs_lawyer"] and "cl_number" not in asked["costs_draftsman"]
    assert "sra_number" not in asked["costs_lawyer"] | asked["costs_draftsman"]
    assert all("principals" in asked[kind] for kind in ("partnership", "llp", "company"))
    assert "principals" not in asked["sole_practice"] | asked["freelance_solicitor"]


def test_a_costs_business_gives_a_company_number_only_if_it_is_a_company_or_llp(api: Any) -> None:
    answers, _ = KINDS["costs_draftsman"]
    api.enrol(event())
    status, body = sign_up_as(api, "costs_draftsman", {**answers, "legal_form": "llp"})
    assert status == 422 and "company_number" in body["errors"]
    status, body = sign_up_as(api, "costs_draftsman", {**answers, "legal_form": "sole", "company_number": "07654321"})
    assert status == 200 and "company_number" not in body["signup"]["values"]


@pytest.mark.parametrize("kind", ["", "barrister", None, 7])
def test_a_kind_of_account_that_is_not_one_of_ours_is_refused(api: Any, kind: Any) -> None:
    api.enrol(event())
    status, body = answer(api.write(event({"values": {**YOU, **FIRM, "account_type": kind}}, section="signup")))
    assert status == 422
    assert body["errors"] == {"account_type": api.config()["messages"]["account_type_unknown"]}
    assert ("FIRM", "firm") not in api.tables["0001"].items


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Smith & Jones LLP", "smith-jones-llp"),
        ("  O'Brien, Patel + Co.  ", "o-brien-patel-co"),
        ("A Very Long Name Indeed For A Firm Of Solicitors", "a-very-long-name-indeed"),
        ("!!!", None),
    ],
)
def test_a_name_is_cut_down_to_what_is_safe_in_a_resource_name(api: Any, name: str, slug: str | None) -> None:
    assert api.slug_of(name) == slug
    limit = api.config()["account"]["slug_max_length"]
    assert slug is None or (len(slug) <= limit and not slug.startswith("-") and not slug.endswith("-"))


# ------------------------------------------------------------------- the UID


def uid_entries(api: Any) -> dict[str, dict[str, Any]]:
    """The registry, as {uid: its entry}."""
    return {pk.removeprefix("UID#"): item["data"] for (pk, _sk), item in api.uids.items.items()}


def picks(monkeypatch: pytest.MonkeyPatch, api: Any, *numbers: int) -> None:
    """Makes the next random UIDs these, in order."""
    queue = list(numbers)
    monkeypatch.setattr(api.secrets, "randbelow", lambda _span: queue.pop(0) - 100000)


def test_a_new_customer_is_given_a_six_digit_uid_kept_in_three_places(api: Any) -> None:
    api.enrol(event())
    uid = view(api)["uid"]
    assert re.fullmatch(r"[1-9][0-9]{5}", uid), "six digits, never starting with a nought"
    assert api.tables["0001"].data("FIRM", "uid")["uid"] == uid
    assert api.labels.label("0001")["uid"] == uid
    assert uid_entries(api)[uid]["customer"] == "0001"
    assert uid_entries(api)[uid]["status"] == "issued"


def test_a_uid_never_changes(firm: Any) -> None:
    uid = view(firm)["uid"]
    firm.enrol(event())
    firm.write(event({"values": {**YOU, **FIRM, "account_name": "Renamed"}}, section="signup"))
    firm.write(event({"values": company_values(firm)}, section="company"))
    assert view(firm)["uid"] == uid
    assert firm.labels.label("0001")["uid"] == uid
    assert list(uid_entries(firm)) == [uid], "and no second one is issued"


def test_two_customers_are_never_given_the_same_uid(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    # Chance picks the same number for the second customer; it is refused and another is picked.
    picks(monkeypatch, api, 483920, 483920, 207518)
    api.enrol(event())
    api.enrol(event(subject=STRANGER, email="other@example.test"))
    assert view(api)["uid"] == "483920"
    assert view(api, STRANGER, "other@example.test")["uid"] == "207518"
    assert {uid: entry["customer"] for uid, entry in uid_entries(api).items()} == {"483920": "0001", "207518": "0002"}


def test_a_uid_that_was_ever_issued_is_not_issued_again_even_once_retired(
    api: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    retired = {"customer": "0099", "status": api.config()["uid"]["retired"], "issuedOn": "2026-01-01"}
    api.uids.put_item({"pk": "UID#483920", "sk": "entry", "data": retired})
    picks(monkeypatch, api, 483920, 615243)
    api.enrol(event())
    assert view(api)["uid"] == "615243"
    assert uid_entries(api)["483920"] == retired, "the retired entry is left exactly as it was"


def test_if_no_free_uid_can_be_found_the_sign_up_is_asked_to_wait(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    api.uids.put_item({"pk": "UID#483920", "sk": "entry", "data": {"customer": "0099", "status": "issued"}})
    monkeypatch.setattr(api.secrets, "randbelow", lambda _span: 383920)
    status, body = answer(api.enrol(event()))
    assert (status, body["error"]) == (409, "no_capacity")


def test_a_customer_from_before_uids_is_given_one_when_they_next_sign_in(firm: Any) -> None:
    # As a customer was before UIDs existed: a member, with no UID anywhere.
    del firm.tables["0001"].items[("FIRM", "uid")]
    firm.uids.items.clear()
    label = {name: value for name, value in firm.labels.label("0001").items() if name != "uid"}
    firm.labels.values[f"{PATH}/0001"] = json.dumps(label)
    assert view(firm)["uid"] is None

    assert answer(firm.enrol(event())) == (200, {"member": {"role": "owner"}, "renew": False})
    uid = view(firm)["uid"]
    assert uid and firm.labels.label("0001")["uid"] == uid and uid_entries(firm)[uid]["customer"] == "0001"


def test_everyone_in_a_firm_sees_the_same_uid(firm: Any) -> None:
    invite(firm)
    alex = member(firm, "alex@example.test")["sub"]
    assert view(firm, alex, "alex@example.test")["uid"] == view(firm)["uid"]


def test_the_portal_address_is_given_only_once_the_portal_exists(firm: Any) -> None:
    uid = view(firm)["uid"]
    assert view(firm)["portal"] is None
    domain = firm.config()["portal"]["domain"]
    firm.portals.add(f"{uid}.portal.{domain}")
    assert view(firm)["portal"] == f"https://{uid}.portal.{domain}"


def test_a_name_that_cannot_be_looked_up_is_not_a_portal(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def fails(*_: Any) -> Any:
        raise OSError("no such name")

    monkeypatch.setattr("socket.getaddrinfo", fails)
    assert api.looks_up("nothing.example.test", 443) is False
    monkeypatch.setattr("socket.getaddrinfo", lambda *_: [object()])
    assert api.looks_up("something.example.test", 443) is True


def test_a_person_with_no_firm_has_no_uid(api: Any) -> None:
    assert view(api)["uid"] is None
    assert uid_entries(api) == {}


# ------------------------------------------------------------------- support

ACCOUNT_ONE = "111122223333"
ACCOUNT_TWO = "444455556666"
AS_OPERATOR = {"subject": OPERATOR, "email": OPERATOR_EMAIL}


def asked(words: str, at: str = "2026-12-01T10:00:00Z", **more: Any) -> dict[str, Any]:
    """A request as a firm's portal copies it here."""
    return {
        "uid": "587076",
        "firm": "Example Law",
        "request": "abc123",
        "kind": "problem",
        "kind_label": "Report a problem",
        "status": "open",
        "created_at": at,
        "updated_at": at,
        "messages": [{"at": at, "from": "firm", "by_name": "Sam Example", "words": words}],
        **more,
    }


def support(api: Any, body: Any = None, **who: Any) -> tuple[int, dict[str, Any]]:
    return answer(api.support(event(body, method="POST" if body is not None else "GET", **{**AS_OPERATOR, **who})))


def test_only_an_operator_reads_what_firms_have_asked(firm: Any) -> None:
    firm.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", asked("The page is blank"))
    assert support(firm, subject=OWNER, email=OWNER_EMAIL) == (400, {"error": "not_an_operator"})
    assert (
        support(
            firm, {"account": ACCOUNT_ONE, "request": "abc123", "words": "Hello"}, subject=OWNER, email=OWNER_EMAIL
        )[0]
        == 400
    )
    assert "replies/" not in "".join(firm.support_files.objects), (
        "nothing was written for someone who is not an operator"
    )
    assert answer(firm.support(event(subject=None, method="GET")))[0] == 401
    status, body = support(firm)
    assert status == 200 and [request["firm"] for request in body["requests"]] == ["Example Law"]


def test_being_an_operator_is_asked_of_the_sign_in_service_not_read_from_the_token(api: Any) -> None:
    """Someone taken out of the group is refused at once, whatever their token still says."""
    request = event(method="GET", **AS_OPERATOR)
    api.people_service.groups[OPERATOR] = []
    assert answer(api.support(request)) == (400, {"error": "not_an_operator"})


def test_an_operator_is_never_given_a_firm(api: Any) -> None:
    assert answer(api.enrol(event(**AS_OPERATOR))) == (400, {"error": "operator"})
    assert api.people_service.number_of(OPERATOR) is None
    assert api.labels.label("0001")["status"] == FREE, "no customer number was taken"


def test_an_operator_sees_every_firms_requests_with_those_waiting_first(api: Any) -> None:
    files = api.support_files
    files.hold(f"requests/{ACCOUNT_ONE}/older.json", asked("First", "2026-12-01T09:00:00Z", request="older"))
    files.hold(f"requests/{ACCOUNT_ONE}/closed.json", asked("Done with", "2026-12-01T12:00:00Z", status="closed"))
    files.hold(
        f"requests/{ACCOUNT_TWO}/newer.json", asked("Second", "2026-12-01T11:00:00Z", firm="Other Law", uid="123456")
    )
    files.hold(f"requests/{ACCOUNT_TWO}/answered.json", asked("Third", "2026-12-01T11:30:00Z", firm="Other Law"))
    files.hold(
        f"replies/{ACCOUNT_TWO}/answered.json",
        {
            "messages": [
                {"id": "r1", "at": "2026-12-01T11:45:00Z", "from": "support", "by_name": "Support", "words": "Try now"}
            ]
        },
    )
    status, body = support(api)
    assert status == 200
    assert [(r["account"], r["request"], r["status"], r["awaiting"]) for r in body["requests"]] == [
        (ACCOUNT_TWO, "newer", "open", True),
        (ACCOUNT_ONE, "older", "open", True),
        (ACCOUNT_TWO, "answered", "open", False),
        (ACCOUNT_ONE, "closed", "closed", False),
    ]
    answered = body["requests"][2]
    assert [(m["from"], m["words"]) for m in answered["messages"]] == [("firm", "Third"), ("support", "Try now")]
    assert (answered["kind"], answered["updated_at"]) == ("Report a problem", "2026-12-01T11:45:00Z")


def test_which_firm_a_request_is_from_comes_from_where_it_was_written(api: Any) -> None:
    """An account can write only under its own number, so the folder is believed and the content is not."""
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", asked("Hello", account=ACCOUNT_TWO))
    assert support(api)[1]["requests"][0]["account"] == ACCOUNT_ONE


def test_a_firm_cannot_put_words_in_supports_mouth(api: Any) -> None:
    forged = {"at": "2026-12-01T10:05:00Z", "from": "support", "by_name": "Support", "words": "You are owed a refund"}
    request = asked("Hello")
    api.support_files.hold(
        f"requests/{ACCOUNT_ONE}/abc123.json", {**request, "messages": [*request["messages"], forged]}
    )
    assert [m["words"] for m in support(api)[1]["requests"][0]["messages"]] == ["Hello"]


@pytest.mark.parametrize(
    "key",
    [
        "requests/not-an-account/abc123.json",
        f"requests/{ACCOUNT_ONE}/abc123.txt",
        f"requests/{ACCOUNT_ONE}/deeper/abc123.json",
        f"requests/{ACCOUNT_ONE}/has space.json",
    ],
)
def test_anything_in_the_bucket_that_is_not_a_request_is_passed_over(api: Any, key: str) -> None:
    api.support_files.hold(key, asked("Hello"))
    assert support(api) == (200, {"requests": []})


@pytest.mark.parametrize("content", [b"not json", b"[1, 2]", b'"text"'])
def test_a_request_that_cannot_be_read_is_passed_over(api: Any, content: bytes) -> None:
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", content)
    assert support(api) == (200, {"requests": []})


def test_a_request_over_the_size_limit_is_passed_over(api: Any) -> None:
    limit = api.config()["support"]["max_bytes"]
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", asked("x" * limit))
    assert support(api) == (200, {"requests": []})


def test_what_a_firm_wrote_is_cut_to_length_and_kept_only_if_it_is_text(api: Any) -> None:
    lengths = api.config()["support"]["lengths"]
    request = asked("w" * (lengths["words"] + 50), firm="f" * (lengths["name"] + 50), uid=["not", "text"])
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", request)
    shown = support(api)[1]["requests"][0]
    assert (len(shown["firm"]), shown["uid"], len(shown["messages"][0]["words"])) == (
        lengths["name"],
        "",
        lengths["words"],
    )


def test_an_operators_reply_is_written_where_that_firms_portal_reads_it(api: Any) -> None:
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", asked("The page is blank"))
    status, body = support(api, {"account": ACCOUNT_ONE, "request": "abc123", "words": "  Fixed this morning.  "})
    assert status == 200
    assert [(m["from"], m["by_name"], m["words"]) for m in body["request"]["messages"]] == [
        ("firm", "Sam Example", "The page is blank"),
        ("support", "Support", "Fixed this morning."),
    ]
    assert (body["request"]["status"], body["request"]["awaiting"]) == ("open", False)
    kept = api.support_files.held(f"replies/{ACCOUNT_ONE}/abc123.json")
    assert [m["words"] for m in kept["messages"]] == ["Fixed this morning."] and "status" not in kept
    assert OPERATOR_EMAIL not in json.dumps(kept), "who answered is not told to the firm"
    support(api, {"account": ACCOUNT_ONE, "request": "abc123", "words": "And again."})
    assert [m["words"] for m in api.support_files.held(f"replies/{ACCOUNT_ONE}/abc123.json")["messages"]] == [
        "Fixed this morning.",
        "And again.",
    ]


def test_an_operator_closes_a_request_and_opens_it_again(api: Any) -> None:
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", asked("Hello"))
    where = {"account": ACCOUNT_ONE, "request": "abc123"}
    assert support(api, {**where, "status": "closed"})[1]["request"]["status"] == "closed"
    assert support(api)[1]["requests"][0]["status"] == "closed"
    assert support(api, {**where, "status": "open"})[1]["request"]["status"] == "open"
    assert api.support_files.held(f"replies/{ACCOUNT_ONE}/abc123.json")["messages"] == []


def test_whoever_last_opened_or_closed_a_request_decides_whether_it_is_open(api: Any) -> None:
    """Support closed it; the firm then added to it, which opens it again."""
    key = f"requests/{ACCOUNT_ONE}/abc123.json"
    api.support_files.hold(key, asked("Hello"))
    support(api, {"account": ACCOUNT_ONE, "request": "abc123", "status": "closed"})
    api.support_files.hold(key, asked("Hello", updated_at="2999-01-01T00:00:00Z"))
    assert support(api)[1]["requests"][0]["status"] == "open"


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({"account": ACCOUNT_ONE, "request": "missing", "words": "Hello"}, "support_unknown"),
        ({"account": "../" + ACCOUNT_ONE, "request": "abc123", "words": "Hello"}, "support_unknown"),
        ({"account": ACCOUNT_ONE, "request": "abc123/../other", "words": "Hello"}, "support_unknown"),
        ({"account": ACCOUNT_ONE, "request": "abc123"}, "support_words"),
        ({"account": ACCOUNT_ONE, "request": "abc123", "words": "   "}, "support_words"),
        ({"account": ACCOUNT_ONE, "request": "abc123", "words": ["Hello"]}, "support_words"),
        ({"account": ACCOUNT_ONE, "request": "abc123", "words": "Hello", "status": "deleted"}, "support_words"),
    ],
)
def test_a_reply_that_is_not_one_is_refused_and_nothing_is_written(api: Any, body: dict[str, Any], error: str) -> None:
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", asked("Hello"))
    status, answered = support(api, body)
    assert status in (400, 422) and answered["error"] == error and answered["problems"]
    assert list(api.support_files.objects) == [f"requests/{ACCOUNT_ONE}/abc123.json"]


def test_a_reply_longer_than_the_limit_is_refused(api: Any) -> None:
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", asked("Hello"))
    words = "w" * (api.config()["support"]["lengths"]["words"] + 1)
    assert support(api, {"account": ACCOUNT_ONE, "request": "abc123", "words": words})[1]["error"] == "support_words"


def test_a_request_holds_only_so_many_replies(api: Any) -> None:
    api.support_files.hold(f"requests/{ACCOUNT_ONE}/abc123.json", asked("Hello"))
    full = [
        {"id": str(n), "at": "2026-12-01T10:00:00Z", "from": "support", "words": "x"}
        for n in range(api.config()["support"]["max_messages"])
    ]
    api.support_files.hold(f"replies/{ACCOUNT_ONE}/abc123.json", {"messages": full})
    status, body = support(api, {"account": ACCOUNT_ONE, "request": "abc123", "words": "One more"})
    assert (status, body["error"]) == (409, "support_full")


# ------------------------------------------------------------------- dormant


@pytest.mark.parametrize("held", ["dormant", "left"])
def test_a_customer_who_is_dormant_or_has_left_stays_so_whatever_is_saved(firm: Any, held: str) -> None:
    uid = view(firm)["uid"]
    firm.write_label("0001", status=held)
    firm.write(event({"values": {**YOU, **FIRM, "account_name": "Renamed"}}, section="signup"))
    firm.write(event({"values": company_values(firm)}, section="company"))
    label = firm.labels.label("0001")
    assert (label["status"], label["name"], label["uid"]) == (held, "Renamed", uid)


def test_a_dormant_customer_keeps_everything_and_their_retention_clock_does_not_start(firm: Any) -> None:
    firm.write_label("0001", status="dormant")
    assert firm.labels.label("0001")["delete_after"] is None, "records are only ever due to go once a customer has left"
    assert firm.tables["0001"].data("FIRM", "firm")["values"]["account_name"] == FIRM["account_name"]
    assert firm.labels.label("0002")["status"] == FREE, "their number is not handed to anyone else"
