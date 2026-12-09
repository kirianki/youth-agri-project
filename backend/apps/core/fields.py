"""Encrypted fields (design §20): payment details / national IDs encrypted
at rest. In dev without FIELD_ENCRYPTION_KEY they store plainly with a
clear prefix so this is never mistaken for encryption in production."""
from django.conf import settings
from django.db import models

class EncryptedTextField(models.TextField):
    def _fernet(self):
        key = getattr(settings, "FIELD_ENCRYPTION_KEY", "")
        if not key:
            return None
        from cryptography.fernet import Fernet
        return Fernet(key.encode() if isinstance(key, str) else key)
    def get_prep_value(self, value):
        if value is None:
            return None
        f = self._fernet()
        if f is None:
            return f"PLAIN:{value}"
        return f.encrypt(str(value).encode()).decode()
    def from_db_value(self, value, *args, **kwargs):
        return self.to_python(value)
    def to_python(self, value):
        if value is None or not isinstance(value, str):
            return value
        if value.startswith("PLAIN:"):
            return value[6:]
        f = self._fernet()
        if f is None:
            return value
        try:
            return f.decrypt(value.encode()).decode()
        except Exception:
            return value

class EncryptedCharField(EncryptedTextField):
    def __init__(self, *args, **kwargs):
        kwargs.pop("max_length", None)
        super().__init__(*args, **kwargs)
    def db_type(self, connection):
        return "text"
