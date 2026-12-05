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
# A short list of offensive words. A username is refused if any of them appears anywhere in it, after
# folding case and the usual digit swaps (0->o, 1->i, 3->e, 4->a, 5->s, 8->b, 7->t), so "N4zi_99" is
# caught too. Words that often sit inside ordinary names (for example "kill" in "skill") are left out.
OFFENSIVE_WORDS = ("fuck", "shit", "bitch", "cunt", "pussy", "nazi", "hitler", "rapist", "nigg", "slut",
                   "whore", "retard", "bodoh", "pukimak")
LEET = str.maketrans("0134587", "oieasbt")
# About 100 of the most common passwords (lists such as SecLists' top passwords), lower case.
COMMON_PASSWORDS = frozenset("""
password password1 password12 password123 password1234 passw0rd p@ssword p@ssw0rd 123456 1234567
12345678 123456789 1234567890 0123456789 1111111111 0000000000 9876543210 1q2w3e4r5t 1qaz2wsx3edc qwerty
qwerty123 qwertyuiop qwerty12345 asdfghjkl asdfghjkl1 zxcvbnm123 abc123456 abcd1234 abcdefghij iloveyou
iloveyou1 iloveyou123 letmein letmein123 welcome welcome1 welcome123 admin123 administrator monkey123
dragon123 football football1 baseball1 basketball sunshine sunshine1 princess princess1 superman
batman123 trustno1 master123 shadow123 michael123 charlie123 starwars starwars1 whatever1 freedom123
computer computer1 internet1 changeme changeme123 secret123 mypassword mypassword1 yourpassword passwordpassword
qazwsxedc qazwsxedc123 zaq12wsx 1q2w3e4r 11111111 22222222 12341234 123123123 123qweasd qweasdzxc
aaaaaaaaaa abcabcabc google123 hello12345 helloworld helloworld1 test123456 testtest testing123 loveme123
lovely1234 summer2026 winter2026 spring2026 autumn2026 malaysia123 kualalumpur arcade1234 arcadegame
""".split())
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
    folded = username.casefold().translate(LEET).replace("_", "")
    if username.casefold() in RESERVED_NAMES or any(word in folded for word in OFFENSIVE_WORDS):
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
