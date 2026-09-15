from typing import Union
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from reworkd_platform.settings import settings
from reworkd_platform.web.api.http_responses import forbidden


class EncryptionService:
    def __init__(self, secret: bytes):
        self.fernet = Fernet(secret)

    def encrypt(self, text: str) -> bytes:
        return self.fernet.encrypt(text.encode("utf-8"))

    def decrypt(self, encoded_bytes: Union[bytes, str]) -> str:
        try:
            return self.fernet.decrypt(encoded_bytes).decode("utf-8")
        except InvalidToken:
            raise forbidden()


encryption_service = EncryptionService(settings.secret_signing_key.encode())


def is_allowed_oauth_redirect(redirect: str, frontend_url: str) -> bool:
    """Allow only same-origin absolute URLs or same-site relative paths."""
    if not redirect:
        return False

    parsed = urlparse(redirect)
    allowed = urlparse(frontend_url)

    if parsed.scheme in {"javascript", "data", "vbscript"}:
        return False

    if not parsed.scheme and not parsed.netloc:
        return redirect.startswith("/") and not redirect.startswith("//")

    if parsed.scheme not in {"http", "https"}:
        return False

    return (
        parsed.scheme == allowed.scheme
        and parsed.netloc.lower() == allowed.netloc.lower()
    )
