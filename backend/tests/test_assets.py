"""Company equipment (laptops, phones, ID cards) issued to an employee when they join and taken back when they leave."""

from datetime import date

import pytest

from apps.core.models import AuditLog
from apps.org.models import Plant
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"


@pytest.fixture
def world(acme):
    make_user(acme)
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        other = Plant.objects.create(legal_entity=plant.legal_entity, code="P2", name="Other")
        asha = Person.objects.create(employee_code="E1", first_name="Asha", joined_on=date(2024, 1, 1))
        ravi = Person.objects.create(employee_code="E2", first_name="Ravi", joined_on=date(2024, 1, 1))
        Employment.objects.create(person=asha, designation=designation, plant=plant, valid_from=date(2024, 1, 1))
        Employment.objects.create(person=ravi, designation=designation, plant=other, valid_from=date(2024, 1, 1))
    hr = logged_in_client(acme)
    local = make_user(acme, "local")
    hr.put(f"{API}/users/{local.id}/plants", {"plants": [str(plant.id)]}, format="json")
    return {"asha": asha, "ravi": ravi, "hr": hr, "local": logged_in_client(acme, "local")}


def new_asset(client, tag="LT-001", **over):
    body = {"tag": tag, "kind": "Laptop", "make_model": "Dell Latitude 5440", "serial_no": "SN123", **over}
    return client.post(f"{API}/assets", body, format="json")


def test_an_asset_is_issued_then_returned_and_can_be_issued_again(acme, world):
    hr, asha, ravi = world["hr"], world["asha"], world["ravi"]
    made = new_asset(hr)
    assert made.status_code == 201 and made.json()["status"] == "in_stock" and made.json()["holder"] is None
    assert new_asset(hr).status_code == 400  # one tag, one asset
    asset = made.json()["id"]

    issue = hr.post(
        f"{API}/people/{asha.id}/assets", {"asset": asset, "issued_on": "2025-01-06", "note": "With bag"}, format="json"
    )
    assert issue.status_code == 201 and issue.json()["returned_on"] is None
    assert (
        hr.post(
            f"{API}/people/{ravi.id}/assets", {"asset": asset, "issued_on": "2025-01-07"}, format="json"
        ).status_code
        == 400
    )
    listed = hr.get(f"{API}/assets").json()
    assert listed[0]["status"] == "issued" and listed[0]["holder"]["employee_code"] == "E1"

    back = hr.post(
        f"{API}/asset-issues/{issue.json()['id']}/return",
        {"returned_on": "2025-06-30", "condition": "Scratched lid"},
        format="json",
    )
    assert back.status_code == 200 and back.json()["returned_on"] == "2025-06-30"
    assert (
        hr.post(
            f"{API}/asset-issues/{issue.json()['id']}/return", {"returned_on": "2025-07-01"}, format="json"
        ).status_code
        == 400
    )
    assert hr.get(f"{API}/assets").json()[0]["status"] == "in_stock"
    again = hr.post(f"{API}/people/{ravi.id}/assets", {"asset": asset, "issued_on": "2025-07-01"}, format="json")
    assert again.status_code == 201
    history = hr.get(f"{API}/people/{asha.id}/assets").json()
    assert [h["returned_on"] for h in history] == ["2025-06-30"] and history[0]["condition_back"] == "Scratched lid"


def test_a_return_cannot_precede_the_issue_and_a_retired_asset_cannot_be_issued(acme, world):
    hr, asha = world["hr"], world["asha"]
    asset = new_asset(hr).json()["id"]
    issue = hr.post(f"{API}/people/{asha.id}/assets", {"asset": asset, "issued_on": "2025-03-10"}, format="json").json()
    early = hr.post(f"{API}/asset-issues/{issue['id']}/return", {"returned_on": "2025-03-09"}, format="json")
    assert early.status_code == 400
    assert (
        hr.patch(f"{API}/assets/{asset}", {"is_retired": True}, format="json").status_code == 400
    )  # still with someone
    hr.post(f"{API}/asset-issues/{issue['id']}/return", {"returned_on": "2025-03-11"}, format="json")
    assert hr.patch(f"{API}/assets/{asset}", {"is_retired": True}, format="json").json()["status"] == "retired"
    assert (
        hr.post(
            f"{API}/people/{asha.id}/assets", {"asset": asset, "issued_on": "2025-04-01"}, format="json"
        ).status_code
        == 400
    )


def test_assets_follow_permissions_plant_limits_and_audit(acme, world):
    hr, local, asha, ravi = world["hr"], world["local"], world["asha"], world["ravi"]
    asset = new_asset(hr).json()["id"]
    elsewhere = new_asset(hr, "LT-002").json()["id"]
    hr.post(f"{API}/people/{ravi.id}/assets", {"asset": elsewhere, "issued_on": "2025-01-06"}, format="json")
    # a limited login sees stock and what its own people hold, and cannot touch other plants' people
    tags = sorted(a["tag"] for a in local.get(f"{API}/assets").json())
    assert tags == ["LT-001"]
    assert local.get(f"{API}/people/{ravi.id}/assets").status_code == 404
    assert (
        local.post(
            f"{API}/people/{ravi.id}/assets", {"asset": asset, "issued_on": "2025-01-06"}, format="json"
        ).status_code
        == 404
    )
    assert (
        local.post(
            f"{API}/people/{asha.id}/assets", {"asset": asset, "issued_on": "2025-01-06"}, format="json"
        ).status_code
        == 201
    )
    with tenant_context(acme.id):
        assert AuditLog.objects.filter(action="assets.asset.issue").count() == 2


def test_settlement_lists_what_has_not_been_returned(acme, world):
    hr, asha = world["hr"], world["asha"]
    asset = new_asset(hr).json()["id"]
    hr.post(f"{API}/people/{asha.id}/assets", {"asset": asset, "issued_on": "2025-01-06"}, format="json")
    owed = hr.get(f"{API}/people/{asha.id}/settlement?on=2025-06-30").json()
    assert owed["assets_not_returned"] == [{"tag": "LT-001", "kind": "Laptop", "make_model": "Dell Latitude 5440"}]
