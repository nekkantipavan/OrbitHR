import pytest
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import connection

from apps.people.models import Person, PersonBankAccount, PersonStatutory
from common import crypto
from common.tenancy import tenant_context

pytestmark = pytest.mark.django_db

PAN = "AAAPL1234C"
ACCOUNT = "123456783456"


@pytest.fixture
def person(acme):
    with tenant_context(acme.id):
        return Person.objects.create(employee_code="E-1", first_name="Asha")


def raw(table, column, tenant):
    """What the database itself holds, bypassing the model."""
    with tenant_context(tenant.id), connection.cursor() as cursor:
        cursor.execute(f"select {column} from {table}")
        return [r[0] for r in cursor.fetchall()]


def test_values_are_unreadable_in_the_database_but_normal_in_code(acme, person):
    with tenant_context(acme.id):
        PersonStatutory.objects.create(person=person, pan=PAN, uan="123456789012")
        PersonBankAccount.objects.create(
            person=person, holder_name="Asha", bank_name="SBI", account_number=ACCOUNT, ifsc="SBIN0001234"
        )
        assert PersonStatutory.objects.get().pan == PAN
        assert PersonBankAccount.objects.get().account_number == ACCOUNT

    stored = raw("people_personstatutory", "pan", acme) + raw("people_personbankaccount", "account_number", acme)
    assert len(stored) == 2
    for value in stored:
        assert value.startswith("enc:v1:")
        assert PAN not in value and ACCOUNT not in value


def test_empty_values_stay_empty(acme, person):
    with tenant_context(acme.id):
        PersonStatutory.objects.create(person=person)
        assert PersonStatutory.objects.get().pan == ""
    assert raw("people_personstatutory", "pan", acme) == [""]


def test_the_same_value_encrypts_differently_each_time(acme, person):
    with tenant_context(acme.id):
        a = crypto.encrypt(PAN)
        b = crypto.encrypt(PAN)
    assert a != b and crypto.decrypt(a) == crypto.decrypt(b) == PAN


def test_a_value_encrypted_with_an_old_key_still_reads_after_rotation(settings):
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    settings.FIELD_ENCRYPTION_KEYS = [old]
    crypto.reset()
    token = crypto.encrypt(PAN)
    settings.FIELD_ENCRYPTION_KEYS = [new, old]  # new key first: used for writing
    crypto.reset()
    assert crypto.decrypt(token) == PAN
    assert crypto.decrypt(crypto.encrypt(PAN)) == PAN
    settings.FIELD_ENCRYPTION_KEYS = [new]  # old key removed: the old value is lost, loudly
    crypto.reset()
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt(token)


def test_reencrypt_moves_every_value_to_the_newest_key(acme, person, settings):
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    settings.FIELD_ENCRYPTION_KEYS = [old]
    crypto.reset()
    with tenant_context(acme.id):
        PersonStatutory.objects.create(person=person, pan=PAN)
    settings.FIELD_ENCRYPTION_KEYS = [new, old]
    crypto.reset()
    call_command("reencrypt_fields")
    settings.FIELD_ENCRYPTION_KEYS = [new]  # now the old key can be dropped
    crypto.reset()
    with tenant_context(acme.id):
        assert PersonStatutory.objects.get().pan == PAN


def test_rows_saved_before_encryption_existed_still_read_and_are_fixed_by_reencrypt(acme, person):
    with tenant_context(acme.id), connection.cursor() as cursor:
        PersonStatutory.objects.create(person=person)
        cursor.execute("update people_personstatutory set pan = %s", [PAN])  # an old plaintext row
        assert PersonStatutory.objects.get().pan == PAN
    call_command("reencrypt_fields")
    assert raw("people_personstatutory", "pan", acme)[0].startswith("enc:v1:")


def test_a_server_without_keys_refuses_to_start_outside_debug(settings):
    settings.FIELD_ENCRYPTION_KEYS = []
    settings.DEBUG = False
    crypto.reset()
    with pytest.raises(ImproperlyConfigured):
        crypto.encrypt(PAN)


def test_a_duplicate_account_is_still_refused_through_the_api(acme, person):
    from .conftest import logged_in_client, make_user

    make_user(acme)
    client = logged_in_client(acme)
    body = {"holder_name": "Asha", "bank_name": "SBI", "account_number": ACCOUNT, "ifsc": "SBIN0001234"}
    assert client.post(f"/api/v1/people/{person.id}/bank-accounts", body, format="json").status_code == 201
    again = client.post(f"/api/v1/people/{person.id}/bank-accounts", body, format="json")
    assert again.status_code == 400 and "already on file" in str(again.json())


def test_debug_mode_without_keys_uses_the_development_key(settings):
    settings.FIELD_ENCRYPTION_KEYS = []
    settings.DEBUG = True
    crypto.reset()
    assert crypto.decrypt(crypto.encrypt(PAN)) == PAN
