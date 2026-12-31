"""
Server-side at-rest encryption helpers for Sakhi Connect messages.

Note: This encrypts message bodies stored in the database using Fernet (AES-128-CBC + HMAC-SHA256)
with a key derived from SAKHI_ENCRYPTION_KEY (or SECRET_KEY). Transport security relies on TLS/HTTPS/WSS
in production. This is server-side at-rest encryption, not client-held end-to-end encryption (E2EE).
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _get_fernet() -> Fernet:
    raw = getattr(settings, "SAKHI_ENCRYPTION_KEY", "") or settings.SECRET_KEY
    digest = hashlib.sha256(f"sakhi-connect-at-rest:{raw}".encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_message_body(plaintext: str) -> str:
    if not plaintext:
        return ""
    token = _get_fernet().encrypt(plaintext.encode("utf-8"))
    return token.decode("ascii")


def decrypt_message_body(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return "[Message could not be decrypted]"
