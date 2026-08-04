from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CompilerError(Exception):
    code: str
    message: str
    node_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.node_id is not None:
            payload["nodeId"] = self.node_id
        if self.details:
            payload["details"] = self.details
        return payload


def fail(
    code: str,
    message: str,
    *,
    node_id: str | None = None,
    **details: Any,
) -> CompilerError:
    return CompilerError(code, message, node_id=node_id, details=details)
