"""A login limited to a department sees only that department's people (and its sections)."""

from datetime import date

import pytest

from apps.org.models import OrgUnit
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"


@pytest.fixture
def world(acme):
    make_user(acme)
    plant, prod, designation = make_org(acme)
    with tenant_context(acme.id):
        line = OrgUnit.objects.create(plant=plant, parent=prod, kind="line", code="L1", name="Line 1")
        stores = OrgUnit.objects.create(plant=plant, kind="department", code="STR", name="Stores")
        people = {}
        for code, unit in (("E1", prod), ("E2", line), ("E3", stores), ("E4", None)):
            p = Person.objects.create(employee_code=code, first_name=code)
            Employment.objects.create(
                person=p, designation=designation, plant=plant, org_unit=unit, valid_from=date(2024, 1, 1)
            )
            people[code] = p
    hr = logged_in_client(acme)
    head = make_user(acme, "head", roles=("viewer",))
    return {"hr": hr, "head": head, "people": people, "prod": prod, "stores": stores, "acme": acme}


def codes(client):
    body = client.get(f"{API}/people").json()
    rows = body["results"] if isinstance(body, dict) else body
    return sorted(r["employee_code"] for r in rows)


def test_a_department_limit_shows_that_department_and_its_sections_only(acme, world):
    me = logged_in_client(acme, "head")
    assert codes(me) == ["E1", "E2", "E3", "E4"]
    put = world["hr"].put(
        f"{API}/users/{world['head'].id}/departments", {"departments": [str(world["prod"].id)]}, format="json"
    )
    assert put.status_code == 200
    me = logged_in_client(acme, "head")
    assert codes(me) == ["E1", "E2"]
    assert me.get(f"{API}/people/{world['people']['E3'].id}").status_code == 404
    assert me.get(f"{API}/people/{world['people']['E2'].id}").status_code == 200


def test_the_limit_can_be_read_changed_and_cleared(acme, world):
    url = f"{API}/users/{world['head'].id}/departments"
    world["hr"].put(url, {"departments": [str(world["stores"].id)]}, format="json")
    assert world["hr"].get(url).json() == {"departments": [str(world["stores"].id)]}
    assert codes(logged_in_client(acme, "head")) == ["E3"]
    world["hr"].put(url, {"departments": []}, format="json")
    assert codes(logged_in_client(acme, "head")) == ["E1", "E2", "E3", "E4"]


def test_only_user_managers_may_set_it_and_not_on_their_own_login(acme, world):
    url = f"{API}/users/{world['head'].id}/departments"
    assert logged_in_client(acme, "head").put(url, {"departments": []}, format="json").status_code == 403
    me = world["hr"].get(f"{API}/auth/me").json()
    own = world["hr"].put(
        f"{API}/users/{me['id']}/departments", {"departments": [str(world["prod"].id)]}, format="json"
    )
    assert own.status_code == 400
    bad = world["hr"].put(url, {"departments": ["00000000-0000-0000-0000-000000000000"]}, format="json")
    assert bad.status_code == 400
