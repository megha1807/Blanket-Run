"""Accounts for Blanket Run: sign up, log in, and signed tokens.

Passwords are stored as salted PBKDF2 hashes. A login returns a signed token
that the browser sends back in the Authorization header.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone

from botocore.exceptions import ClientError

ROLES = ("donor", "volunteer", "shelter")
TOKEN_SECONDS = 8 * 60 * 60
ITERATIONS = 120_000
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_dummy_hash = None


def _secret():
    # Set AUTH_SECRET to a long random value in any real deployment.
    return os.environ.get("AUTH_SECRET", "local-dev-secret-change-me").encode()


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


def check_password(password, stored):
    try:
        _, iterations, salt, digest = stored.split("$")
        test = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(test, digest)


def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(body):
    return _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())


def make_token(user, now=None):
    payload = {
        "email": user["email"], "name": user["name"], "role": user["role"],
        "handle": user["handle"], "exp": int((now if now is not None else time.time()) + TOKEN_SECONDS),
    }
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{_sign(body)}"


def read_token(token, now=None):
    """Return the token's payload, or None if it is missing, forged or expired."""
    try:
        body, signature = token.split(".")
        if not hmac.compare_digest(signature, _sign(body)):
            return None
        payload = json.loads(_unb64(body))
    except (ValueError, TypeError, AttributeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("exp", 0) < (now if now is not None else time.time()):
        return None
    return payload


def public_user(user):
    return {"email": user["email"], "name": user["name"], "role": user["role"], "handle": user["handle"]}


def signup(users_table, name, email, password, role):
    name = " ".join(name.split()) if isinstance(name, str) else ""
    email = email.strip().lower() if isinstance(email, str) else ""
    if not 1 <= len(name) <= 50:
        return {"ok": False, "error": "invalid_name"}
    if len(email) > 120 or not EMAIL_PATTERN.match(email):
        return {"ok": False, "error": "invalid_email"}
    if not isinstance(password, str) or not 8 <= len(password) <= 100:
        return {"ok": False, "error": "invalid_password"}
    if role not in ROLES:
        return {"ok": False, "error": "invalid_role"}
    user = {
        "email": email, "name": name, "role": role,
        "handle": f"{name}#{secrets.token_hex(2)}",
        "passwordHash": hash_password(password),
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    try:
        users_table.put_item(Item=user, ConditionExpression="attribute_not_exists(email)")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return {"ok": False, "error": "email_taken"}
        raise
    return {"ok": True, "token": make_token(user), "user": public_user(user)}


def login(users_table, email, password):
    global _dummy_hash
    email = email.strip().lower() if isinstance(email, str) else ""
    password = password if isinstance(password, str) else ""
    item = users_table.get_item(Key={"email": email}).get("Item") if email else None
    if item is None:
        # spend the same time as a real check so the answer doesn't reveal which emails exist
        if _dummy_hash is None:
            _dummy_hash = hash_password("not-a-real-password")
        check_password(password, _dummy_hash)
        return {"ok": False, "error": "invalid_credentials"}
    if not check_password(password, item["passwordHash"]):
        return {"ok": False, "error": "invalid_credentials"}
    return {"ok": True, "token": make_token(item), "user": public_user(item)}
