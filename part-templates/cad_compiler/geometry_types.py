from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from OCP.TopoDS import TopoDS_Face, TopoDS_Shape, TopoDS_Wire

from .errors import fail


Vector3 = tuple[float, float, float]


def as_vector3(value: Any, name: str) -> Vector3:
    if not isinstance(value, list) or len(value) != 3:
        raise fail("INVALID_VECTOR", f"{name} 必须是三个数值组成的数组", argument=name)
    try:
        result = tuple(float(item) for item in value)
    except (TypeError, ValueError) as exc:
        raise fail("INVALID_VECTOR", f"{name} 包含非数值", argument=name) from exc
    if not all(math.isfinite(item) for item in result):
        raise fail("INVALID_VECTOR", f"{name} 必须包含有限数值", argument=name)
    return result  # type: ignore[return-value]


def vector_length(vector: Vector3) -> float:
    return math.sqrt(sum(item * item for item in vector))


def normalize(vector: Vector3, name: str) -> Vector3:
    length = vector_length(vector)
    if length <= 1e-12:
        raise fail("ZERO_VECTOR", f"{name} 不能是零向量", argument=name)
    return tuple(item / length for item in vector)  # type: ignore[return-value]


def cross(left: Vector3, right: Vector3) -> Vector3:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def dot(left: Vector3, right: Vector3) -> float:
    return sum(a * b for a, b in zip(left, right))


@dataclass(frozen=True)
class Frame:
    origin: Vector3
    x_direction: Vector3
    y_direction: Vector3
    normal: Vector3

    @classmethod
    def from_args(cls, value: Any | None) -> "Frame":
        payload = value or {}
        if not isinstance(payload, dict):
            raise fail("INVALID_FRAME", "plane 必须是对象")
        origin = as_vector3(payload.get("origin", [0, 0, 0]), "plane.origin")
        x_direction = normalize(as_vector3(payload.get("xDirection", [1, 0, 0]), "plane.xDirection"), "plane.xDirection")
        normal = normalize(as_vector3(payload.get("normal", [0, 0, 1]), "plane.normal"), "plane.normal")
        if abs(dot(x_direction, normal)) > 1e-8:
            raise fail("INVALID_FRAME", "plane.xDirection 必须与 plane.normal 垂直")
        y_direction = normalize(cross(normal, x_direction), "plane.yDirection")
        return cls(origin, x_direction, y_direction, normal)

    def point(self, u: float, v: float) -> Vector3:
        return tuple(
            self.origin[index] + self.x_direction[index] * u + self.y_direction[index] * v
            for index in range(3)
        )  # type: ignore[return-value]


@dataclass
class Profile:
    face: TopoDS_Face
    frame: Frame


@dataclass
class SweepPath:
    wire: TopoDS_Wire


@dataclass
class GeometryValue:
    kind: str
    value: Profile | SweepPath | TopoDS_Shape | list[TopoDS_Shape]
    metadata: dict[str, Any] = field(default_factory=dict)

    def shapes(self) -> list[TopoDS_Shape]:
        if self.kind == "shape":
            return [self.value]  # type: ignore[list-item]
        if self.kind == "shape-list":
            return list(self.value)  # type: ignore[arg-type]
        raise fail("GEOMETRY_TYPE_MISMATCH", f"{self.kind} 不能作为实体使用", actual=self.kind)
