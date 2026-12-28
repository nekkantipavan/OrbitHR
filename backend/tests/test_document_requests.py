"""Staff ask for a letter or certificate; HR marks it ready or declines it."""

import pytest

from .test_comms import API, world  # noqa: F401

pytestmark = pytest.mark.django_db


def ask(client, **over):
    return client.post(
        f"{API}/me/document-requests",
        {"kind": "employment_certificate", "note": "For a bank loan", **over},
        format="json",
    )


def test_an_employee_asks_and_sees_only_their_own_requests(world):  # noqa: F811
    made = ask(world["asha"])
    assert made.status_code == 201 and made.json()["status"] == "requested"
    assert ask(world["asha"], kind="bogus").status_code == 400
    assert [r["kind"] for r in world["asha"].get(f"{API}/me/document-requests").json()] == ["employment_certificate"]
    assert world["ravi"].get(f"{API}/me/document-requests").json() == []


def test_hr_marks_it_ready_or_declines_with_a_reason_and_it_is_plant_limited(world):  # noqa: F811
    mine = ask(world["asha"]).json()
    theirs = ask(world["ravi"]).json()
    listed = world["local"].get(f"{API}/document-requests").json()
    assert [r["id"] for r in listed] == [mine["id"]]  # the local login is limited to Asha's plant
    assert (
        world["local"].patch(f"{API}/document-requests/{theirs['id']}", {"status": "ready"}, format="json").status_code
        == 404
    )
    url = f"{API}/document-requests/{mine['id']}"
    assert world["hr"].patch(url, {"status": "declined"}, format="json").status_code == 400  # needs a reason
    done = world["hr"].patch(url, {"status": "ready", "response": "Collect from the HR desk"}, format="json")
    assert done.status_code == 200 and done.json()["status"] == "ready" and done.json()["handled_at"]
    seen = world["asha"].get(f"{API}/me/document-requests").json()[0]
    assert seen["status"] == "ready" and seen["response"] == "Collect from the HR desk"
    assert world["asha"].patch(url, {"status": "ready"}, format="json").status_code == 403


def test_the_answer_shows_up_in_my_updates(world):  # noqa: F811
    r = ask(world["asha"]).json()
    world["hr"].patch(
        f"{API}/document-requests/{r['id']}", {"status": "ready", "response": "At the desk"}, format="json"
    )
    items = world["asha"].get(f"{API}/me/updates").json()["items"]
    assert [i["text"] for i in items if i["kind"] == "document"] == ["Your employment certificate request is ready."]


def test_a_lost_id_card_is_requested_and_hr_sees_the_card_queue(world):  # noqa: F811
    new = ask(world["asha"], kind="id_card_new", note="").json()
    lost = ask(world["asha"], kind="id_card_reissue", note="Lost it at the gate").json()
    assert new["kind"] == "id_card_new" and lost["kind"] == "id_card_reissue"
    queue = world["hr"].get(f"{API}/document-requests?kind=id_card").json()
    assert {r["id"] for r in queue} == {new["id"], lost["id"]}
    ask(world["asha"])  # a certificate, not a card
    assert len(world["hr"].get(f"{API}/document-requests?kind=id_card").json()) == 2
    assert len(world["hr"].get(f"{API}/document-requests").json()) == 3
    done = world["hr"].patch(
        f"{API}/document-requests/{lost['id']}",
        {"status": "ready", "response": "Printed, at the gate office"},
        format="json",
    )
    assert done.status_code == 200
    items = world["asha"].get(f"{API}/me/updates").json()["items"]
    assert "Your replacement ID card request is ready." in [i["text"] for i in items]
