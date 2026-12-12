import hashlib
import hmac
import secrets
import re


def generate_credentials() -> tuple[str, str, str]:
    raw_api_key = f"agk_{secrets.token_urlsafe(24)}"
    api_key_hash = hashlib.sha256(raw_api_key.encode()).hexdigest()
    webhook_secret = f"whsec_{secrets.token_urlsafe(24)}"
    return raw_api_key, api_key_hash, webhook_secret


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()


def sign_webhook_payload(secret: str, timestamp: str, payload_json: str) -> str:
    message = f"{timestamp}.{payload_json}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def sanitize_untrusted_text(text: str) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return cleaned.replace("<", "&lt;").replace(">", "&gt;")
