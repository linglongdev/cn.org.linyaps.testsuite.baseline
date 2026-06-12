from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from typing import Literal


Status = Literal["fail", "warn", "pass", "info"]

STATUS_ORDER = {
    "fail": 0,
    "warn": 1,
    "pass": 2,
    "info": 3,
}


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: Status
    summary: str
    details: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(cls, name: str):
        def result(status: Status, summary: str, details: dict[str, Any] | None = None) -> CheckResult:
            return cls(name=name, status=status, summary=summary, details=details or {})

        return result

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def worst_status(results: list[CheckResult]) -> str:
    failed = [item.status for item in results if item.status != "info"]
    if not failed:
        return "info"
    return min(failed, key=lambda status: STATUS_ORDER.get(status, 99))
