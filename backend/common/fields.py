from django.db import models

from . import crypto


class EncryptedCharField(models.TextField):
    """Reads and writes like a CharField; the database only ever holds ciphertext.

    `max_length` limits the plain value in forms and serializers. Because the stored value is random,
    it cannot be searched, sorted or made unique in the database: check those in code.
    """

    def __init__(self, *args, max_length=None, **kwargs):
        self.plain_max_length = max_length
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        if self.plain_max_length is not None:
            kwargs["max_length"] = self.plain_max_length
        return name, path, args, kwargs

    def from_db_value(self, value, expression, connection):
        return None if value is None else crypto.decrypt(value)

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return None if value is None else crypto.encrypt(value)

    def formfield(self, **kwargs):
        return super().formfield(**kwargs)
