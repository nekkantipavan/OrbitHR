import re
from datetime import date

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework import serializers

from .models import PersonBankAccount, PersonContact, PersonStatutory

PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
IFSC = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
MOBILE = re.compile(r"^[6-9][0-9]{9}$")


def normalise_mobile(raw: str) -> str:
    digits = re.sub(r"[\s\-()]", "", raw)
    for prefix in ("+91", "91", "0"):
        if digits.startswith(prefix) and len(digits) - len(prefix) == 10:
            digits = digits[len(prefix) :]
            break
    if not MOBILE.match(digits):
        raise serializers.ValidationError("Enter a valid 10-digit Indian mobile number.")
    return digits


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = PersonContact
        fields = ["id", "kind", "value", "contact_name", "relation", "is_primary"]

    def validate(self, data):
        kind, value = data["kind"], data["value"].strip()
        if kind in (PersonContact.Kind.MOBILE, PersonContact.Kind.EMERGENCY):
            value = normalise_mobile(value)
        elif kind == PersonContact.Kind.EMAIL:
            try:
                validate_email(value)
            except DjangoValidationError:
                raise serializers.ValidationError({"value": "Enter a valid email address."}) from None
        if kind == PersonContact.Kind.EMERGENCY and not data.get("contact_name", "").strip():
            raise serializers.ValidationError({"contact_name": "An emergency contact needs a name."})
        data["value"] = value
        return data


class StatutorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PersonStatutory
        fields = ["pan", "uan", "pf_number", "esi_number", "aadhaar_name", "aadhaar_dob"]
        extra_kwargs = {f: {"required": False, "allow_blank": True} for f in fields}

    def validate_pan(self, value):
        value = value.strip().upper()
        if value and not PAN.match(value):
            raise serializers.ValidationError("A PAN is 5 letters, 4 digits and 1 letter, like AAAPL1234C.")
        return value

    def validate_uan(self, value):
        value = value.strip()
        if value and not re.fullmatch(r"[0-9]{12}", value):
            raise serializers.ValidationError("A UAN has exactly 12 digits.")
        return value

    def validate_esi_number(self, value):
        value = value.strip()
        if value and not re.fullmatch(r"[0-9]{10}|[0-9]{17}", value):
            raise serializers.ValidationError("An ESI number has 10 or 17 digits.")
        return value

    def validate_pf_number(self, value):
        return value.strip().upper()

    def validate_aadhaar_name(self, value):
        return value.strip()

    def validate_aadhaar_dob(self, value):
        value = value.strip()
        if not value:
            return value
        try:
            born = date.fromisoformat(value)
        except ValueError:
            raise serializers.ValidationError("Enter the date as year-month-day, like 1990-04-12.") from None
        if born > date.today():
            raise serializers.ValidationError("A date of birth cannot be in the future.")
        return value


def mask(number: str) -> str:
    return "X" * (len(number) - 4) + number[-4:]


class BankAccountSerializer(serializers.ModelSerializer):
    account_number = serializers.CharField(write_only=True)
    account_number_masked = serializers.SerializerMethodField()

    class Meta:
        model = PersonBankAccount
        fields = ["id", "holder_name", "bank_name", "account_number", "account_number_masked", "ifsc", "is_primary"]

    def get_account_number_masked(self, account):
        return mask(account.account_number)

    def validate_account_number(self, value):
        value = re.sub(r"[\s\-]", "", value)
        if not re.fullmatch(r"[0-9]{9,18}", value):
            raise serializers.ValidationError("An account number has 9 to 18 digits.")
        return value

    def validate_ifsc(self, value):
        value = value.strip().upper()
        if not IFSC.match(value):
            raise serializers.ValidationError(
                "An IFSC is 4 letters, a zero, then 6 letters or digits, like SBIN0001234."
            )
        return value

    def validate(self, data):
        person = self.context["person"]
        # The column is encrypted, so the database cannot compare it: compare the few accounts a person has here.
        if any(a.account_number == data["account_number"] for a in PersonBankAccount.objects.filter(person=person)):
            raise serializers.ValidationError({"account_number": "This account is already on file."})
        return data
