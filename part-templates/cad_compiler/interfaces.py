from __future__ import annotations

import math
from typing import Any

from .errors import fail
from .expressions import resolve_structure


VECTOR_FIELDS = {"origin", "axis", "normal", "xDirection"}
MAX_EXPANDED_INTERFACES = 1024


def _vector(value: Any, name: str, *, normalize: bool = False) -> list[float]:
    if not isinstance(value, list) or len(value) != 3:
        raise fail("INVALID_INTERFACE_VECTOR", f"接口字段 {name} 必须是三维向量", field=name)
    try:
        result = [float(item) for item in value]
    except (TypeError, ValueError) as exc:
        raise fail("INVALID_INTERFACE_VECTOR", f"接口字段 {name} 包含非数值", field=name) from exc
    if not all(math.isfinite(item) for item in result):
        raise fail("INVALID_INTERFACE_VECTOR", f"接口字段 {name} 包含非有限值", field=name)
    if normalize:
        length = math.sqrt(sum(item * item for item in result))
        if length <= 1e-12:
            raise fail("INVALID_INTERFACE_VECTOR", f"接口方向 {name} 不能是零向量", field=name)
        result = [item / length for item in result]
    return result


def _validate_interface(interface: dict[str, Any], identifiers: set[str]) -> dict[str, Any]:
    identifier = interface["id"]
    if identifier in identifiers:
        raise fail("DUPLICATE_INTERFACE", f"接口 ID 重复：{identifier}", interfaceId=identifier)
    identifiers.add(identifier)
    for field in VECTOR_FIELDS & interface.keys():
        interface[field] = _vector(interface[field], field, normalize=field != "origin")
    interface_type = interface["type"]
    required_directions = {
        "axis": ("axis",),
        "plane": ("normal",),
        "frame": ("normal", "xDirection"),
    }.get(interface_type, ())
    missing = [field for field in required_directions if field not in interface]
    if missing:
        raise fail(
            "MISSING_INTERFACE_DIRECTION",
            f"{interface_type} 接口 {identifier} 缺少 {', '.join(missing)}",
            interfaceId=identifier,
        )
    if interface_type == "frame":
        normal = interface["normal"]
        x_direction = interface["xDirection"]
        if abs(sum(left * right for left, right in zip(normal, x_direction))) > 1e-8:
            raise fail(
                "INVALID_INTERFACE_FRAME",
                f"frame 接口 {identifier} 的 normal 与 xDirection 必须垂直",
                interfaceId=identifier,
            )
    return interface


def resolve_interfaces(document: dict[str, Any], parameters: dict[str, Any]) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    identifiers: set[str] = set()
    for definition in document.get("interfaces", []):
        interface = resolve_structure(definition, parameters)
        resolved.append(_validate_interface(interface, identifiers))
    for definition in document.get("patterns", []):
        pattern = resolve_structure(definition, parameters)
        count = pattern.pop("count")
        step = _vector(pattern.pop("step"), "step")
        prefix = pattern.pop("idPrefix")
        if not isinstance(count, int) or isinstance(count, bool) or not 0 <= count <= MAX_EXPANDED_INTERFACES:
            raise fail(
                "INTERFACE_PATTERN_COUNT",
                f"接口阵列数量必须是 0 到 {MAX_EXPANDED_INTERFACES} 的整数",
                idPrefix=prefix,
            )
        base_origin = _vector(pattern["origin"], "origin")
        for index in range(count):
            interface = dict(pattern)
            interface["id"] = f"{prefix}.{index + 1}"
            interface["origin"] = [base_origin[axis] + step[axis] * index for axis in range(3)]
            resolved.append(_validate_interface(interface, identifiers))
            if len(resolved) > MAX_EXPANDED_INTERFACES:
                raise fail("INTERFACE_LIMIT", f"展开后的接口总数不能超过 {MAX_EXPANDED_INTERFACES}")
    return resolved
