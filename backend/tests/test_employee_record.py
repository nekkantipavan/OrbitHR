import json

import pytest
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.people.models import Person
from common.tenancy import tenant_context

from .conftest import PASSWORD, logged_in_client, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def person(acme):
    with tenant_context(acme.id):
        return Person.objects.create(employee_code="E-1", first_name="Asha", last_name="Rao")


@pytest.fixture
def admin(acme, person):
    make_user(acme)
    return logged_in_client(acme)


def viewer_client(tenant, username="view"):
    make_user(tenant, username, roles=("viewer",))
    client = APIClient()
    client.post(
        "/api/v1/auth/login", {"tenant": tenant.code, "username": username, "password": PASSWORD}, format="json"
    )
    return client


def audit_text(tenant, action):
    with tenant_context(tenant.id):
        return json.dumps(list(AuditLog.objects.filter(action=action).values_list("changes", flat=True)))


# ---- contacts -----------------------------------------------------------------------------


def test_add_list_and_remove_a_contact(admin, person):
    url = f"/api/v1/people/{person.id}/contacts"
    created = admin.post(url, {"kind": "mobile", "value": "98765 43210", "is_primary": True}, format="json")
    assert created.status_code == 201
    assert created.json()["value"] == "9876543210"  # spaces removed
    listed = admin.get(url).json()
    assert [c["value"] for c in listed] == ["9876543210"]
    assert admin.delete(f"{url}/{created.json()['id']}").status_code == 204
    assert admin.get(url).json() == []


@pytest.mark.parametrize("bad", ["12345", "5876543210", "98765abcde", ""])
def test_a_mobile_number_must_be_a_valid_indian_mobile(admin, person, bad):
    response = admin.post(f"/api/v1/people/{person.id}/contacts", {"kind": "mobile", "value": bad}, format="json")
    assert response.status_code == 400


def test_plus_91_prefix_is_accepted_and_dropped(admin, person):
    response = admin.post(
        f"/api/v1/people/{person.id}/contacts", {"kind": "mobile", "value": "+91 98765 43210"}, format="json"
    )
    assert response.json()["value"] == "9876543210"


def test_an_emergency_contact_needs_a_name_and_a_phone(admin, person):
    url = f"/api/v1/people/{person.id}/contacts"
    assert admin.post(url, {"kind": "emergency", "value": "9876543210"}, format="json").status_code == 400
    ok = admin.post(
        url, {"kind": "emergency", "value": "9876543210", "contact_name": "Ravi", "relation": "Brother"}, format="json"
    )
    assert ok.status_code == 201


def test_an_email_must_look_like_one(admin, person):
    url = f"/api/v1/people/{person.id}/contacts"
    assert admin.post(url, {"kind": "email", "value": "not-an-email"}, format="json").status_code == 400
    assert admin.post(url, {"kind": "email", "value": "asha@example.com"}, format="json").status_code == 201


def test_a_viewer_can_read_contacts_but_not_change_them(acme, admin, person):
    admin.post(f"/api/v1/people/{person.id}/contacts", {"kind": "mobile", "value": "9876543210"}, format="json")
    viewer = viewer_client(acme)
    assert viewer.get(f"/api/v1/people/{person.id}/contacts").status_code == 200
    assert (
        viewer.post(
            f"/api/v1/people/{person.id}/contacts", {"kind": "mobile", "value": "9876543211"}, format="json"
        ).status_code
        == 403
    )


def test_contacts_of_another_company_are_invisible(globex, admin, person):
    make_user(globex, "hr")
    other = logged_in_client(globex)
    assert other.get(f"/api/v1/people/{person.id}/contacts").status_code == 404


# ---- statutory IDs ------------------------------------------------------------------------


def test_statutory_starts_empty_then_saves_and_uppercases(admin, person):
    url = f"/api/v1/people/{person.id}/statutory"
    assert admin.get(url).json() == {
        "pan": "",
        "uan": "",
        "pf_number": "",
        "esi_number": "",
        "aadhaar_name": "",
        "aadhaar_dob": "",
    }
    saved = admin.put(
        url,
        {"pan": "aaapl1234c", "uan": "100200300400", "pf_number": "MH/BAN/12345/001", "esi_number": "1234567890"},
        format="json",
    )
    assert saved.status_code == 200
    assert saved.json()["pan"] == "AAAPL1234C"
    assert admin.get(url).json()["uan"] == "100200300400"


@pytest.mark.parametrize(
    "body",
    [{"pan": "12345"}, {"pan": "AAAPL12345"}, {"uan": "12345"}, {"uan": "1002003004ab"}, {"esi_number": "123"}],
)
def test_statutory_rejects_malformed_numbers(admin, person, body):
    assert admin.put(f"/api/v1/people/{person.id}/statutory", body, format="json").status_code == 400


def test_a_viewer_cannot_see_statutory_numbers(acme, admin, person):
    admin.put(f"/api/v1/people/{person.id}/statutory", {"pan": "AAAPL1234C"}, format="json")
    viewer = viewer_client(acme)
    assert viewer.get(f"/api/v1/people/{person.id}/statutory").status_code == 403
    assert viewer.put(f"/api/v1/people/{person.id}/statutory", {"pan": "AAAPL1234C"}, format="json").status_code == 403


def test_statutory_audit_names_the_fields_but_never_the_values(acme, admin, person):
    admin.put(f"/api/v1/people/{person.id}/statutory", {"pan": "AAAPL1234C", "uan": "100200300400"}, format="json")
    text = audit_text(acme, "people.statutory.update")
    assert "pan" in text and "uan" in text
    assert "AAAPL1234C" not in text and "100200300400" not in text


def test_changing_only_one_field_keeps_the_others(admin, person):
    url = f"/api/v1/people/{person.id}/statutory"
    admin.put(url, {"pan": "AAAPL1234C", "uan": "100200300400"}, format="json")
    after = admin.put(url, {"uan": "100200300999"}, format="json").json()
    assert after["pan"] == "AAAPL1234C" and after["uan"] == "100200300999"


def test_the_name_and_birth_date_on_aadhaar_are_kept_and_checked(admin, person):
    url = f"/api/v1/people/{person.id}/statutory"
    saved = admin.put(url, {"aadhaar_name": "Asha Rao", "aadhaar_dob": "1990-04-12"}, format="json")
    assert saved.status_code == 200
    assert admin.get(url).json()["aadhaar_name"] == "Asha Rao"
    assert admin.get(url).json()["aadhaar_dob"] == "1990-04-12"
    assert admin.put(url, {"aadhaar_dob": "12/04/1990"}, format="json").status_code == 400
    assert admin.put(url, {"aadhaar_dob": "2999-01-01"}, format="json").status_code == 400


# ---- bank accounts ------------------------------------------------------------------------

BANK = {
    "holder_name": "Asha Rao",
    "bank_name": "State Bank of India",
    "account_number": "123456783456",
    "ifsc": "sbin0001234",
}


def test_bank_account_is_saved_but_only_shown_masked(admin, person):
    url = f"/api/v1/people/{person.id}/bank-accounts"
    created = admin.post(url, BANK, format="json")
    assert created.status_code == 201
    body = created.json()
    assert body["account_number_masked"] == "XXXXXXXX3456"
    assert body["ifsc"] == "SBIN0001234"
    assert "123456783456" not in json.dumps(admin.get(url).json()) + json.dumps(body)
    assert "account_number" not in body


@pytest.mark.parametrize(
    "bad", [{"ifsc": "SBIN1001234"}, {"ifsc": "SBI0001234"}, {"account_number": "12ab"}, {"account_number": "123"}]
)
def test_bank_account_rejects_bad_input(admin, person, bad):
    response = admin.post(f"/api/v1/people/{person.id}/bank-accounts", {**BANK, **bad}, format="json")
    assert response.status_code == 400


def test_only_one_account_can_be_primary(admin, person):
    url = f"/api/v1/people/{person.id}/bank-accounts"
    admin.post(url, {**BANK, "is_primary": True}, format="json")
    admin.post(url, {**BANK, "account_number": "999988887777", "is_primary": True}, format="json")
    rows = admin.get(url).json()
    assert sorted((r["account_number_masked"][-4:], r["is_primary"]) for r in rows) == [("3456", False), ("7777", True)]


def test_the_same_account_cannot_be_added_twice(admin, person):
    url = f"/api/v1/people/{person.id}/bank-accounts"
    assert admin.post(url, BANK, format="json").status_code == 201
    assert admin.post(url, BANK, format="json").status_code == 400


def test_a_viewer_cannot_see_bank_accounts(acme, admin, person):
    admin.post(f"/api/v1/people/{person.id}/bank-accounts", BANK, format="json")
    viewer = viewer_client(acme)
    assert viewer.get(f"/api/v1/people/{person.id}/bank-accounts").status_code == 403
    assert viewer.post(f"/api/v1/people/{person.id}/bank-accounts", BANK, format="json").status_code == 403


def test_bank_audit_has_the_last_four_digits_only(acme, admin, person):
    admin.post(f"/api/v1/people/{person.id}/bank-accounts", BANK, format="json")
    text = audit_text(acme, "people.bank.add")
    assert "3456" in text and "123456783456" not in text


def test_new_permissions_exist_and_viewer_lacks_them():
    from apps.accounts.catalog import PERMISSIONS, SYSTEM_ROLES

    assert {"people.sensitive.view", "people.sensitive.manage"} <= set(PERMISSIONS)
    assert not {"people.sensitive.view", "people.sensitive.manage"} & set(SYSTEM_ROLES["viewer"][1])


def test_unknown_person_is_a_404(admin):
    assert admin.get("/api/v1/people/01a2b0e7-37c5-757f-847c-dcdf59ff15c6/contacts").status_code == 404
