"""A profile photo: private file, shown to anyone who may see the person, changed by people.manage."""

import os

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.people.models import Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_employee_record import viewer_client

pytestmark = pytest.mark.django_db

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


@pytest.fixture(autouse=True)
def private_files(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path / "files")
    return tmp_path / "files"


@pytest.fixture
def person(acme):
    with tenant_context(acme.id):
        return Person.objects.create(employee_code="E-1", first_name="Asha")


@pytest.fixture
def admin(acme, person):
    make_user(acme)
    return logged_in_client(acme)


def put(client, person, content=PNG, name="me.png"):
    return client.put(
        f"/api/v1/people/{person.id}/photo", {"file": SimpleUploadedFile(name, content)}, format="multipart"
    )


def stored(root):
    return [f for _, _, files in os.walk(root) for f in files]


def test_upload_show_replace_and_remove(admin, person, private_files):
    assert admin.get(f"/api/v1/people/{person.id}/photo").status_code == 404
    assert admin.get(f"/api/v1/people/{person.id}").json()["has_photo"] is False
    assert put(admin, person).status_code == 200
    assert admin.get(f"/api/v1/people/{person.id}").json()["has_photo"] is True
    shown = admin.get(f"/api/v1/people/{person.id}/photo")
    assert shown.status_code == 200 and shown["Content-Type"] == "image/png"
    assert b"".join(shown.streaming_content) == PNG
    assert "attachment" not in shown.get("Content-Disposition", "")
    assert shown["X-Content-Type-Options"] == "nosniff" and "no-store" in shown["Cache-Control"]
    assert put(admin, person, JPG, "new.jpg").status_code == 200
    assert len(stored(private_files)) == 1  # the old file is gone
    assert admin.delete(f"/api/v1/people/{person.id}/photo").status_code == 204
    assert stored(private_files) == [] and admin.get(f"/api/v1/people/{person.id}/photo").status_code == 404


@pytest.mark.parametrize(
    "name,content",
    [
        ("me.pdf", b"%PDF-1.4"),
        ("me.png", b"not a png"),
        ("me.gif", b"GIF89a"),
        ("me.png", PNG + b"0" * (2 * 1024 * 1024)),
    ],
)
def test_only_real_small_png_or_jpg_photos_are_accepted(admin, person, name, content):
    assert put(admin, person, content, name).status_code == 400


def test_viewers_can_see_but_not_change_a_photo_and_changes_are_audited(acme, admin, person):
    put(admin, person)
    viewer = viewer_client(acme)
    assert viewer.get(f"/api/v1/people/{person.id}/photo").status_code == 200
    assert put(viewer, person).status_code == 403
    assert viewer.delete(f"/api/v1/people/{person.id}/photo").status_code == 403
    from apps.core.models import AuditLog

    with tenant_context(acme.id):
        assert set(AuditLog.objects.filter(action__startswith="people.photo").values_list("action", flat=True)) == {
            "people.photo.set"
        }


def test_another_company_cannot_see_the_photo(acme, globex, admin, person):
    put(admin, person)
    make_user(globex)
    assert logged_in_client(globex).get(f"/api/v1/people/{person.id}/photo").status_code == 404
