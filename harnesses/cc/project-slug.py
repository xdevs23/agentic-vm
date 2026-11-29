# SPDX-License-Identifier: MIT
import re
import sys

MAX_LEN = 200
INT32 = 1 << 32
INT32_SIGN = 1 << 31
BASE36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def js_string_hash(text: str) -> int:
    acc = 0
    for char in text:
        acc = (acc * 31 + ord(char)) % INT32
        if acc >= INT32_SIGN:
            acc -= INT32
    return acc


def to_base36(value: int) -> str:
    if value == 0:
        return "0"
    digits = []
    while value:
        value, remainder = divmod(value, 36)
        digits.append(BASE36[remainder])
    return "".join(reversed(digits))


def project_slug(path: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]", "-", path)
    if len(slug) <= MAX_LEN:
        return slug
    return f"{slug[:MAX_LEN]}-{to_base36(abs(js_string_hash(path)))}"


if __name__ == "__main__":
    print(project_slug(sys.argv[1]))
