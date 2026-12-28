import json
import os

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import AuditLog
from apps.people.models import Person, PersonDocument
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_employee_record import viewer_client

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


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


def upload(client, person, content=PDF, name="offer letter.pdf", **extra):
    data = {"doc_type": "offer_letter", "title": "Offer letter", "file": SimpleUploadedFile(name, content), **extra}
    return client.post(f"/api/v1/people/{person.id}/documents", data, format="multipart")


def stored_files(root):
    return [f for _, _, files in os.walk(root) for f in files]


def test_upload_list_download_and_delete(admin, person, private_files):
    created = upload(admin, person, expires_on="2031-01-01")
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["original_name"] == "offer letter.pdf" and body["size"] == len(PDF)
    assert "file" not in body and "path" not in json.dumps(body)
    assert len(stored_files(private_files)) == 1

    listed = admin.get(f"/api/v1/people/{person.id}/documents").json()
    assert [d["id"] for d in listed] == [body["id"]]

    download = admin.get(f"/api/v1/people/{person.id}/documents/{body['id']}/download")
    assert download.status_code == 200
    assert b"".join(download.streaming_content) == PDF
    assert "attachment" in download["Content-Disposition"]
    assert download["X-Content-Type-Options"] == "nosniff"

    assert admin.delete(f"/api/v1/people/{person.id}/documents/{body['id']}").status_code == 204
    assert admin.get(f"/api/v1/people/{person.id}/documents").json() == []
    assert stored_files(private_files) == []


def test_the_stored_name_is_random_and_inside_the_company_folder(acme, admin, person):
    upload(admin, person, name="../../etc/passwd.pdf")
    with tenant_context(acme.id):
        stored = PersonDocument.objects.get().file.name
    assert stored.startswith(f"documents/{acme.id}/{person.id}/")
    assert "passwd" not in stored and ".." not in stored
    assert stored.endswith(".pdf")


@pytest.mark.parametrize(
    "name,content",
    [
        ("virus.exe", b"MZ\x90\x00"),
        ("notes.txt", b"hello"),
        ("fake.pdf", b"this is not a pdf"),  # right extension, wrong content
        ("fake.png", PDF),
        ("page.html", b"<script>alert(1)</script>"),
    ],
)
def test_only_real_pdf_and_image_files_are_accepted(admin, person, name, content):
    assert upload(admin, person, content=content, name=name).status_code == 400


def test_a_png_is_accepted(admin, person):
    assert upload(admin, person, content=PNG, name="id card.png").status_code == 201


def test_files_over_5_mb_are_refused(admin, person):
    response = upload(admin, person, content=PDF + b"0" * (5 * 1024 * 1024))
    assert response.status_code == 400
    assert "5 MB" in json.dumps(response.json())


def test_an_unknown_document_type_is_refused(admin, person):
    assert upload(admin, person, doc_type="nuclear_codes").status_code == 400


def test_expired_documents_are_flagged(admin, person):
    assert upload(admin, person, expires_on="2020-01-01").json()["is_expired"] is True


def test_viewers_cannot_touch_documents(acme, admin, person):
    doc = upload(admin, person).json()
    viewer = viewer_client(acme)
    base = f"/api/v1/people/{person.id}/documents"
    assert viewer.get(base).status_code == 403
    assert viewer.get(f"{base}/{doc['id']}/download").status_code == 403
    assert viewer.delete(f"{base}/{doc['id']}").status_code == 403
    assert upload(viewer, person).status_code == 403


def test_another_company_cannot_download_a_document(globex, admin, person):
    doc = upload(admin, person).json()
    make_user(globex, "hr")
    other = logged_in_client(globex)
    assert other.get(f"/api/v1/people/{person.id}/documents/{doc['id']}/download").status_code == 404


def test_uploads_and_deletes_are_audited_without_the_file_content(acme, admin, person):
    doc = upload(admin, person).json()
    admin.delete(f"/api/v1/people/{person.id}/documents/{doc['id']}")
    with tenant_context(acme.id):
        rows = list(AuditLog.objects.filter(action__startswith="people.document").order_by("created_at"))
    assert [r.action for r in rows] == ["people.document.add", "people.document.remove"]
    assert all(r.changes["doc_type"] == "offer_letter" for r in rows)
    assert "%PDF" not in json.dumps([r.changes for r in rows])


def test_a_new_document_waits_for_checking_then_is_verified_or_rejected(acme, admin, person):
    doc = upload(admin, person).json()
    assert doc["review_status"] == "pending" and doc["review_note"] == ""
    url = f"/api/v1/people/{person.id}/documents/{doc['id']}/review"
    assert admin.post(url, {"decision": "maybe"}, format="json").status_code == 400
    assert admin.post(url, {"decision": "rejected"}, format="json").status_code == 400  # a reason is needed
    done = admin.post(url, {"decision": "rejected", "note": "Photo is blurred"}, format="json")
    assert (
        done.status_code == 200
        and done.json()["review_status"] == "rejected"
        and done.json()["review_note"] == "Photo is blurred"
    )
    ok = admin.post(url, {"decision": "verified"}, format="json").json()
    assert ok["review_status"] == "verified" and ok["review_note"] == "" and ok["reviewed_at"]
    with tenant_context(acme.id):
        assert AuditLog.objects.filter(action="people.document.review").count() == 2


def test_reviewing_needs_the_manage_permission_and_the_approvals_list_shows_unchecked_papers(acme, admin, person):
    doc = upload(admin, person).json()
    url = f"/api/v1/people/{person.id}/documents/{doc['id']}/review"
    assert viewer_client(acme).post(url, {"decision": "verified"}, format="json").status_code == 403
    items = admin.get("/api/v1/approvals").json()["items"]
    assert [(i["kind"], i["id"]) for i in items] == [("document", doc["id"])]
    admin.post(url, {"decision": "verified"}, format="json")
    assert admin.get("/api/v1/approvals").json()["items"] == []
