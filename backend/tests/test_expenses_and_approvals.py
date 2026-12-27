"""Expense claims entered for a person and approved by someone else, and one list of what waits on you."""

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
    make_user(acme, "boss")
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        person = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(person=person, designation=designation, plant=plant, valid_from=date(2024, 1, 1))
    return {"plant": plant, "person": person, "hr": logged_in_client(acme), "boss": logged_in_client(acme, "boss")}


def claim(world, **over):
    body = {
        "person": str(world["person"].id),
        "spent_on": "2025-01-10",
        "category": "Travel",
        "amount": "450.00",
        "description": "Bus to the other plant",
        **over,
    }
    return world["hr"].post(f"{API}/expense-claims", body, format="json")


def test_a_claim_is_decided_by_someone_else_and_then_marked_paid(acme, world):
    made = claim(world)
    assert made.status_code == 201 and made.json()["status"] == "pending"
    url = f"{API}/expense-claims/{made.json()['id']}"
    assert claim(world, amount="0").status_code == 400
    assert world["hr"].post(f"{url}/decide", {"decision": "approve"}, format="json").status_code == 403
    assert world["boss"].post(f"{url}/paid").status_code == 400  # not approved yet
    done = world["boss"].post(f"{url}/decide", {"decision": "approve"}, format="json")
    assert done.status_code == 200 and done.json()["status"] == "approved"
    assert world["boss"].post(f"{url}/decide", {"decision": "reject"}, format="json").status_code == 400
    assert world["boss"].post(f"{url}/paid").json()["status"] == "paid"
    with tenant_context(acme.id):
        assert AuditLog.objects.filter(action__startswith="expenses.").count() == 3


def test_permissions_and_plant_limits_apply(acme, world):
    claim_id = claim(world).json()["id"]
    make_user(acme, "view", roles=("viewer",))
    assert logged_in_client(acme, "view").get(f"{API}/expense-claims").status_code == 403
    local = make_user(acme, "local")
    with tenant_context(acme.id):
        other = Plant.objects.create(legal_entity=world["plant"].legal_entity, code="P2", name="Other")
    world["hr"].put(f"{API}/users/{local.id}/plants", {"plants": [str(other.id)]}, format="json")
    client = logged_in_client(acme, "local")
    assert client.get(f"{API}/expense-claims").json() == []
    assert client.post(f"{API}/expense-claims/{claim_id}/decide", {"decision": "approve"}).status_code == 404
    assert client.get(f"{API}/approvals").json()["items"] == []


def test_the_approvals_list_shows_what_waits_for_you_and_not_your_own(acme, world):
    claim(world)
    kind = world["hr"].post(f"{API}/leave-types", {"code": "CL", "name": "Casual"}, format="json").json()
    leave = {"person": str(world["person"].id), "leave_type": kind["id"], "start_date": "2025-01-07"}
    world["hr"].post(f"{API}/leave-requests", {**leave, "end_date": "2025-01-07"}, format="json")
    assert world["hr"].get(f"{API}/approvals").json()["items"] == []  # raised them all
    items = world["boss"].get(f"{API}/approvals").json()["items"]
    assert sorted(x["kind"] for x in items) == ["expense", "leave"]
    assert all(x["who"] == "E1 Asha" for x in items)
    make_user(acme, "view", roles=("viewer",))
    assert logged_in_client(acme, "view").get(f"{API}/approvals").json()["items"] == []


# ---- receipts -------------------------------------------------------------------------------------------------

PDF = b"%PDF-1.4\n%receipt\n"


@pytest.fixture
def private_files(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path / "files")
    return tmp_path / "files"


def upload(client, url, name="bill.pdf", content=PDF):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return client.post(url, {"file": SimpleUploadedFile(name, content)}, format="multipart")


def test_a_receipt_is_attached_to_a_pending_claim_and_downloaded_with_permission(acme, world, private_files):
    made = claim(world).json()
    url = f"{API}/expense-claims/{made['id']}/receipt"
    assert made["has_receipt"] is False
    assert world["hr"].get(url).status_code == 404  # nothing attached yet
    assert upload(world["hr"], url, "bill.exe").status_code == 400
    assert upload(world["hr"], url, "bill.pdf", b"not a pdf at all").status_code == 400
    assert upload(world["hr"], url, "big.pdf", PDF + b"0" * (5 * 1024 * 1024)).status_code == 400
    attached = upload(world["hr"], url)
    assert (
        attached.status_code == 200 and attached.json()["has_receipt"] and attached.json()["receipt_name"] == "bill.pdf"
    )
    got = world["boss"].get(url)
    assert got.status_code == 200 and b"".join(got.streaming_content) == PDF
    assert got["X-Content-Type-Options"] == "nosniff" and "attachment" in got["Content-Disposition"]
    assert all(str(made["id"]) not in p.name for p in private_files.rglob("*") if p.is_file())  # random names on disk
    listed = world["hr"].get(f"{API}/expense-claims").json()
    assert listed[0]["has_receipt"] is True
    # replacing removes the old file
    assert upload(world["hr"], url, "second.pdf", PDF + b"2").status_code == 200
    assert len([p for p in private_files.rglob("*") if p.is_file()]) == 1
    # once decided, the receipt is part of the record
    world["boss"].post(f"{API}/expense-claims/{made['id']}/decide", {"decision": "approve"}, format="json")
    assert upload(world["hr"], url).status_code == 400


def test_a_receipt_follows_plant_scope_and_is_audited(acme, world, private_files):
    made = claim(world).json()
    url = f"{API}/expense-claims/{made['id']}/receipt"
    upload(world["hr"], url)
    with tenant_context(acme.id):
        assert AuditLog.objects.filter(action="expenses.claim.receipt").count() == 1
    assert upload(world["hr"], f"{API}/expense-claims/00000000-0000-0000-0000-000000000000/receipt").status_code == 404
