import re

_PHONE_PATTERN = re.compile(r'^\+?[\d\s\-]{7,20}$')


def is_email(value: str) -> bool:
    return '@' in value


def is_phone(value: str) -> bool:
    return bool(_PHONE_PATTERN.match(value))
