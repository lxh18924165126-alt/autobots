import re


def validate_pattern(value: str, pattern: str) -> bool:
    return re.fullmatch(pattern, value) is not None
