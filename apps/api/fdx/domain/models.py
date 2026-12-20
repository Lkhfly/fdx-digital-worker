from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
import re


class DomainError(Exception):
    def __init__(self, message: str, status: int = 422, *, code: str = "validation"):
        self.message, self.status, self.code = message, status, code
        super().__init__(message)


@dataclass(frozen=True)
class Actor:
    id: str
    workspace: str
    handle: str
    name: str
    role: str

    def require(self, *roles: str) -> None:
        if self.role not in roles:
            raise DomainError("Tài khoản này chưa được cấp quyền cho thao tác.", 403, code="forbidden")


def not_found():
    return DomainError("Không tìm thấy hồ sơ trong phạm vi làm việc.", 404, code="not_found")


def stale():
    return DomainError("Hồ sơ đã đổi. Làm mới trang và chọn phiên bản hiện tại.", 409, code="stale")


def fingerprint(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def decimal_text(value: Decimal) -> str:
    string = format(value, "f")
    return string.rstrip("0").rstrip(".") if "." in string else string


def vnd(value: Decimal) -> str:
    return str(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def percentage(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ".2f")


def clean(value, limit=400):
    if value is None:
        return ""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", "", str(value))[:limit]
