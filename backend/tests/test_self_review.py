"""Appraisal self-review: the employee rates themselves before the manager's review."""

from datetime import date, timedelta

import pytest

from .conftest import logged_in_client, make_user
from .test_talent_posh_analytics import API, post, world  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def me(acme, world):  # noqa: F811
    user = make_user(acme, "asha", roles=())
    world["hr"].put(f"{API}/people/{world['person'].id}/login", {"user": str(user.id)}, format="json")
    return logged_in_client(acme, "asha")


def cycle(world, start=None, end=None):  # noqa: F811
    today = date.today()
    body = {
        "name": "2026",
        "starts_on": str(start or today - timedelta(days=5)),
        "ends_on": str(end or today + timedelta(days=5)),
    }
    return post(world["hr"], "appraisal-cycles", body).json()


def test_an_employee_writes_and_edits_a_self_review_while_the_cycle_is_open(world, me):  # noqa: F811
    c = cycle(world)
    listed = me.get(f"{API}/me/appraisals").json()
    assert [(x["cycle"], x["open"], x["self_rating"], x["final_rating"]) for x in listed] == [
        (c["id"], True, None, None)
    ]
    url = f"{API}/me/appraisals/{c['id']}"
    assert me.put(url, {"rating": 9, "comments": "x"}, format="json").status_code == 400
    assert me.put(url, {"rating": 4, "comments": "Met my targets"}, format="json").status_code == 200
    assert me.put(url, {"rating": 5, "comments": "Led the audit"}, format="json").status_code == 200  # edit
    row = me.get(f"{API}/me/appraisals").json()[0]
    assert (row["self_rating"], row["self_comments"]) == (5, "Led the audit")


def test_a_closed_cycle_and_a_final_review_lock_the_self_review(world, me):  # noqa: F811
    old = cycle(world, date.today() - timedelta(days=60), date.today() - timedelta(days=30))
    assert me.put(f"{API}/me/appraisals/{old['id']}", {"rating": 3}, format="json").status_code == 409
    c = cycle(world)
    me.put(f"{API}/me/appraisals/{c['id']}", {"rating": 4}, format="json")
    review = post(
        world["hr"], "appraisal-reviews", {"cycle": c["id"], "person": str(world["person"].id), "rating": 3}
    ).json()
    done = world["hr"].patch(f"{API}/appraisal-reviews/{review['id']}", {"status": "final"}, format="json")
    assert done.status_code == 200
    assert me.put(f"{API}/me/appraisals/{c['id']}", {"rating": 5}, format="json").status_code == 409
    assert me.get(f"{API}/me/appraisals").json()[0]["final_rating"] == 3
    shown = world["hr"].get(f"{API}/appraisal-reviews").json()
    shown = shown["results"] if isinstance(shown, dict) else shown
    assert shown[0]["self_rating"] == 4  # the manager sees the self-review beside theirs


def test_a_draft_manager_rating_stays_hidden_from_the_employee(world, me):  # noqa: F811
    c = cycle(world)
    post(world["hr"], "appraisal-reviews", {"cycle": c["id"], "person": str(world["person"].id), "rating": 2})
    assert me.get(f"{API}/me/appraisals").json()[0]["final_rating"] is None
