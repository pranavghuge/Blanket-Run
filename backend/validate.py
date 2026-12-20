"""Strict input validation at the API boundary."""
import re

from .common import ApiError

ID_RE = re.compile(r"\A[A-Za-z0-9_-]{1,64}\Z")
KEY_RE = re.compile(r"\A[A-Za-z0-9_.:-]{8,80}\Z")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

CATEGORIES = ("BLANKET", "JACKET")
SIZE_BANDS = ("NA", "ADULT", "CHILD")
GRADES = ("A", "B")
URGENCIES = ("URGENT", "HIGH", "NORMAL")
ROLES = ("OPERATOR", "SHELTER", "VOLUNTEER", "COORDINATOR")
QUARANTINE_REASONS = ("WET", "DIRTY", "DAMAGED", "UNSUITABLE", "UNVERIFIED")


def bad(message):
    return ApiError(400, "BAD_REQUEST", message)


def ident(payload, name, required=True):
    value = payload.get(name)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not ID_RE.match(value):
        raise bad(f"{name} must be 1-64 letters, digits, '-' or '_'")
    return value


def integer(payload, name, lo, hi, required=True, default=None):
    value = payload.get(name)
    if value is None:
        if required:
            raise bad(f"{name} is required")
        return default
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise bad(f"{name} must be a whole number from {lo} to {hi}")
    return value


def number(payload, name, lo, hi):
    value = payload.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise bad(f"{name} must be a number from {lo} to {hi}")
    return value


def choice(payload, name, options, required=True, default=None):
    value = payload.get(name)
    if value is None:
        if required:
            raise bad(f"{name} is required")
        return default
    if value not in options:
        raise bad(f"{name} must be one of {', '.join(options)}")
    return value


def text(payload, name, max_len=120, required=False):
    value = payload.get(name)
    if value is None or value == "":
        if required:
            raise bad(f"{name} is required")
        return None
    if not isinstance(value, str) or len(value) > max_len:
        raise bad(f"{name} must be text of at most {max_len} characters")
    return value.strip()


def date(payload, name):
    value = payload.get(name)
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise bad(f"{name} must be a date like 2026-12-21")
    return value


def size_for(category, payload):
    """Blankets have no size band; jackets must say ADULT or CHILD."""
    if category == "BLANKET":
        return "NA"
    return choice(payload, "sizeBand", ("ADULT", "CHILD"))
