import time

import pytest

import auth
from auth import (TOKEN_SECONDS, check_password, hash_password, login, make_token,
                  read_token, signup)


def test_password_hash_roundtrip():
    stored = hash_password("winter2026")
    assert "winter2026" not in stored
    assert check_password("winter2026", stored) is True
    assert check_password("winter2027", stored) is False
    assert check_password("winter2026", "garbage") is False
    assert check_password(None, stored) is False


def test_same_password_gets_different_hashes():
    assert hash_password("winter2026") != hash_password("winter2026")


def test_signup_creates_a_user(users):
    result = signup(users, "  Asha   K ", "Asha@Demo.Test ", "winter2026", "volunteer")
    assert result["ok"] is True and result["token"]
    assert result["user"]["name"] == "Asha K"
    assert result["user"]["email"] == "asha@demo.test"
    assert result["user"]["handle"].startswith("Asha K#")
    stored = users.get_item(Key={"email": "asha@demo.test"})["Item"]
    assert "winter2026" not in stored["passwordHash"]
    assert stored["role"] == "volunteer"


@pytest.mark.parametrize("name,email,password,role,error", [
    ("", "a@b.co", "winter2026", "donor", "invalid_name"),
    ("   ", "a@b.co", "winter2026", "donor", "invalid_name"),
    ("x" * 51, "a@b.co", "winter2026", "donor", "invalid_name"),
    (None, "a@b.co", "winter2026", "donor", "invalid_name"),
    ("Asha", "nope", "winter2026", "donor", "invalid_email"),
    ("Asha", "a@b", "winter2026", "donor", "invalid_email"),
    ("Asha", "", "winter2026", "donor", "invalid_email"),
    ("Asha", None, "winter2026", "donor", "invalid_email"),
    ("Asha", "a@b.co", "short", "donor", "invalid_password"),
    ("Asha", "a@b.co", "x" * 101, "donor", "invalid_password"),
    ("Asha", "a@b.co", None, "donor", "invalid_password"),
    ("Asha", "a@b.co", 12345678, "donor", "invalid_password"),
    ("Asha", "a@b.co", "winter2026", "admin", "invalid_role"),
    ("Asha", "a@b.co", "winter2026", None, "invalid_role"),
])
def test_signup_rejects_bad_input(users, name, email, password, role, error):
    assert signup(users, name, email, password, role) == {"ok": False, "error": error}
    assert users.scan()["Items"] == []


def test_email_is_unique_ignoring_case(users):
    assert signup(users, "Asha", "asha@demo.test", "winter2026", "volunteer")["ok"] is True
    again = signup(users, "Other", "ASHA@demo.test", "winter2026", "donor")
    assert again == {"ok": False, "error": "email_taken"}
    assert users.get_item(Key={"email": "asha@demo.test"})["Item"]["name"] == "Asha"


def test_login_success_and_failure(users):
    signup(users, "Asha", "asha@demo.test", "winter2026", "volunteer")
    good = login(users, "  ASHA@demo.test", "winter2026")
    assert good["ok"] is True and good["user"]["role"] == "volunteer"
    wrong = {"ok": False, "error": "invalid_credentials"}
    assert login(users, "asha@demo.test", "wrong-password") == wrong
    assert login(users, "nobody@demo.test", "winter2026") == wrong
    assert login(users, "", "") == wrong
    assert login(users, None, None) == wrong


def test_token_roundtrip_forgery_and_expiry():
    user = {"email": "a@b.co", "name": "Asha", "role": "volunteer", "handle": "Asha#1234"}
    token = make_token(user)
    payload = read_token(token)
    assert payload["handle"] == "Asha#1234" and payload["role"] == "volunteer"

    body, signature = token.split(".")
    assert read_token(body + "." + signature[:-2] + "xx") is None      # wrong signature
    assert read_token(body[:-2] + "xx." + signature) is None            # edited body
    assert read_token(token, now=time.time() + TOKEN_SECONDS + 10) is None   # expired
    for junk in ("", "abc", "a.b", "a.b.c", None, 42):
        assert read_token(junk) is None


def test_token_signed_with_another_secret_is_rejected(monkeypatch):
    user = {"email": "a@b.co", "name": "Asha", "role": "volunteer", "handle": "Asha#1234"}
    token = make_token(user)
    monkeypatch.setenv("AUTH_SECRET", "a-different-secret")
    assert read_token(token) is None
