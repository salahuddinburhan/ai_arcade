"""Account validation and credential handling shared by the gateway routes."""

import hashlib
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from email_validator import EmailNotValidError, validate_email

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]{3,20}")
RESERVED_NAMES = {"admin", "root", "moderator", "support", "system"}
COMMON_PASSWORDS = {"password123", "1234567890", "qwertyuiop", "letmein123"}
LOGIN_ERROR = "Email or password is wrong."
RESET_MESSAGE = "If that email has an account, a link is on its way."


class AccountError(ValueError):
    pass


def clean_email(email):
    try:
        return validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as error:
        raise AccountError("Type a valid email address.") from error


def check_username(username):
    username = username.strip()
    if not USERNAME_PATTERN.fullmatch(username):
        raise AccountError("Use 3 to 20 letters, numbers or underscores.")
    if username.casefold() in RESERVED_NAMES:
        raise AccountError("Choose a different username.")
    return username


def check_password(password, email, username):
    if not 10 <= len(password) <= 256:
        raise AccountError("Use 10 to 256 characters.")
    if password.casefold() in COMMON_PASSWORDS | {email.casefold(), username.casefold()}:
        raise AccountError("Choose a less predictable password.")


def registration_values(email, username, password, again):
    email = clean_email(email)
    username = check_username(username)
    check_password(password, email, username)
    if password != again:
        raise AccountError("The passwords must match.")
    return email, username, hasher.hash(password)


def verify_login(password, stored_hash):
    try:
        matches = hasher.verify(stored_hash or DUMMY_HASH, password)
    except VerifyMismatchError:
        matches = False
    if stored_hash is None or not matches:
        raise AccountError(LOGIN_ERROR)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()
