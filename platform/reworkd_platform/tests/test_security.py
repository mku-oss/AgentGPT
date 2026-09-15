import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

from reworkd_platform.services.security import (
    EncryptionService,
    is_allowed_oauth_redirect,
)


def test_encrypt_decrypt():
    key = Fernet.generate_key()
    service = EncryptionService(key)

    original_text = "Hello, world!"
    encrypted = service.encrypt(original_text)
    decrypted = service.decrypt(encrypted)

    assert original_text == decrypted


def test_invalid_key():
    key = Fernet.generate_key()

    different_key = Fernet.generate_key()
    different_service = EncryptionService(different_key)

    original_text = "Hello, world!"
    encrypted = Fernet(key).encrypt(original_text.encode())

    with pytest.raises(HTTPException):
        different_service.decrypt(encrypted)


@pytest.mark.parametrize(
    "redirect,frontend_url,allowed",
    [
        ("http://localhost:3000/settings", "http://localhost:3000", True),
        ("http://localhost:3000/settings?x=1", "http://localhost:3000", True),
        ("/settings", "http://localhost:3000", True),
        ("https://evil.example/phish", "http://localhost:3000", False),
        ("http://localhost:3000.evil.example/", "http://localhost:3000", False),
        ("//evil.example/phish", "http://localhost:3000", False),
        ("javascript:alert(1)", "http://localhost:3000", False),
        ("", "http://localhost:3000", False),
    ],
)
def test_is_allowed_oauth_redirect(
    redirect: str, frontend_url: str, allowed: bool
) -> None:
    assert is_allowed_oauth_redirect(redirect, frontend_url) is allowed
