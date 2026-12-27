"""Hiring, training, appraisal, letters, POSH complaints and the headcount figures."""

from datetime import date

import pytest
from django.db import connection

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
        person = Person.objects.create(employee_code="E1", first_name="Asha", joined_on=date(2024, 1, 1))
        Employment.objects.create(
            person=person, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1)
        )
    hr = logged_in_client(acme)
    local = make_user(acme, "local")
    hr.put(f"{API}/users/{local.id}/plants", {"plants": [str(other.id)]}, format="json")
    return {"plant": plant, "other": other, "person": person, "hr": hr, "local": logged_in_client(acme, "local")}


def post(client, path, body=None):
    return client.post(f"{API}/{path}", body or {}, format="json")


def test_openings_and_candidates_move_through_stages(world):
    hr = world["hr"]
    opening = post(hr, "openings", {"plant": str(world["plant"].id), "title": "Fitter", "positions": 2}).json()
    cand = post(hr, "candidates", {"opening": opening["id"], "name": "Ravi", "phone": "9876543210"}).json()
    assert cand["stage"] == "applied"
    moved = hr.patch(f"{API}/candidates/{cand['id']}", {"stage": "interview"}, format="json")
    assert moved.json()["stage"] == "interview"
    assert hr.patch(f"{API}/candidates/{cand['id']}", {"stage": "boss"}, format="json").status_code == 400
    assert world["local"].get(f"{API}/openings").json() == []
    assert world["local"].get(f"{API}/candidates").json() == []
    assert post(world["local"], "candidates", {"opening": opening["id"], "name": "X"}).status_code == 404


def test_training_records_who_attended(world):
    hr = world["hr"]
    body = {"title": "Fire safety", "held_on": "2025-01-10", "hours": "2", "plant": str(world["plant"].id)}
    session = post(hr, "training-sessions", body).json()
    add = {"session": session["id"], "person": str(world["person"].id), "completed": True}
    assert post(hr, "training-attendance", add).status_code == 201
    assert post(hr, "training-attendance", add).status_code == 400  # once only
    assert hr.get(f"{API}/training-attendance").json()[0]["who"] == "E1 Asha"
    assert world["local"].get(f"{API}/training-attendance").json() == []


def test_a_final_appraisal_cannot_be_changed(world):
    hr = world["hr"]
    cycle = post(hr, "appraisal-cycles", {"name": "2025", "starts_on": "2025-01-01", "ends_on": "2025-12-31"}).json()
    body = {"cycle": cycle["id"], "person": str(world["person"].id), "rating": 4, "comments": "Good"}
    review = post(hr, "appraisal-reviews", body).json()
    assert post(hr, "appraisal-reviews", {**body, "rating": 9}).status_code == 400
    url = f"{API}/appraisal-reviews/{review['id']}"
    assert hr.patch(url, {"status": "final"}, format="json").status_code == 200
    assert hr.patch(url, {"rating": 1}, format="json").status_code == 400
    assert world["local"].get(f"{API}/appraisal-reviews").json() == []


def test_a_letter_is_filled_from_the_employee_record(world):
    hr = world["hr"]
    text = "This is to certify that {name} ({employee_code}) works as {designation} at {plant}. {unknown}"
    template = post(hr, "letter-templates", {"name": "Experience letter", "body": text}).json()
    url = f"{API}/people/{world['person'].id}/letters/{template['id']}"
    data = hr.get(url).json()
    assert data["text"] == "This is to certify that Asha (E1) works as Machine Operator at Main Plant. {unknown}"
    pdf = hr.get(f"{url}.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert world["local"].get(url).status_code == 404


def test_posh_complaints_are_for_the_committee_only_and_stored_encrypted(acme, world):
    body = {"received_on": "2025-01-05", "complainant": "Person A", "respondent": "Person B", "details": "Secret text"}
    assert post(world["hr"], "posh-complaints", body).status_code == 403  # HR is not the committee
    make_user(acme, "ic", roles=("posh_committee",))
    ic = logged_in_client(acme, "ic")
    made = post(ic, "posh-complaints", body)
    assert made.status_code == 201
    url = f"{API}/posh-complaints/{made.json()['id']}"
    assert ic.patch(url, {"status": "closed"}, format="json").status_code == 400  # needs an outcome
    closed = ic.patch(url, {"status": "closed", "outcome": "Resolved"}, format="json")
    assert closed.status_code == 200 and closed.json()["closed_on"]
    with tenant_context(acme.id), connection.cursor() as cursor:
        cursor.execute("SELECT complainant, respondent, details, outcome FROM talent_poshcomplaint")
        assert all(value.startswith("enc:") for value in cursor.fetchone())


def test_headcount_figures_respect_plant_limits(world):
    data = world["hr"].get(f"{API}/analytics?on=2025-01-31").json()
    assert data["headcount"] == 1
    assert data["by_plant"] == [{"name": "Main Plant", "count": 1}]
    assert data["by_department"] == [{"name": "Production", "count": 1}]
    assert data["joined_last_year"] == 0 and data["left_last_year"] == 0
    assert world["local"].get(f"{API}/analytics?on=2025-01-31").json()["headcount"] == 0


PDF = b"%PDF-1.4\n%certificate\n"


def test_a_training_certificate_is_kept_privately_and_follows_plant_scope(world, settings, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    settings.MEDIA_ROOT = str(tmp_path / "files")
    hr = world["hr"]
    session = post(hr, "training-sessions", {"title": "Fire safety", "held_on": "2025-02-01", "hours": "2"}).json()
    row = post(hr, "training-attendance", {"session": session["id"], "person": str(world["person"].id)}).json()
    url = f"{API}/training-attendance/{row['id']}/certificate"
    assert row["has_certificate"] is False
    assert hr.get(url).status_code == 404

    def send(client, name="cert.pdf", content=PDF):
        return client.post(url, {"file": SimpleUploadedFile(name, content)}, format="multipart")

    assert send(hr, "cert.exe").status_code == 400
    assert send(hr, "cert.pdf", b"nope").status_code == 400
    assert send(hr).json()["has_certificate"] is True
    got = hr.get(url)
    assert got.status_code == 200 and b"".join(got.streaming_content) == PDF
    assert got["X-Content-Type-Options"] == "nosniff"
    assert hr.get(f"{API}/training-attendance").json()[0]["has_certificate"] is True
    assert send(hr, "second.pdf", PDF + b"2").status_code == 200
    assert len([p for p in (tmp_path / "files").rglob("*") if p.is_file()]) == 1
    # a login limited to another plant cannot see, download or replace it
    assert world["local"].get(url).status_code == 404
    assert send(world["local"]).status_code == 404
