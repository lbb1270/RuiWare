from __future__ import annotations

import math
from typing import Any

from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge,
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_MakeWire,
)
from OCP.GC import GC_MakeArcOfCircle
from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Pnt

from ..errors import fail
from ..geometry_types import Frame, GeometryValue, Profile
from ..registry import PLANE_SCHEMA, POSITIVE_NUMBER_SCHEMA, VECTOR2_SCHEMA, object_schema, operator


MAX_PROFILE_SEGMENTS = 512


def _point(frame: Frame, value: Any, name: str) -> gp_Pnt:
    if not isinstance(value, list) or len(value) != 2:
        raise fail("INVALID_SKETCH_POINT", f"{name} 必须是二维坐标", argument=name)
    try:
        xyz = frame.point(float(value[0]), float(value[1]))
    except (TypeError, ValueError) as exc:
        raise fail("INVALID_SKETCH_POINT", f"{name} 包含非数值", argument=name) from exc
    return gp_Pnt(*xyz)


def _profile_from_wire(wire: Any, frame: Frame, node_id: str) -> GeometryValue:
    face_builder = BRepBuilderAPI_MakeFace(wire)
    if not face_builder.IsDone():
        raise fail("SKETCH_FACE_FAILED", "封闭草图无法生成面", node_id=node_id)
    face = face_builder.Face()
    if face.IsNull():
        raise fail("SKETCH_FACE_NULL", "封闭草图生成了空面", node_id=node_id)
    return GeometryValue("profile", Profile(face, frame))


@operator(
    "sketch.rectangle",
    argument_schema=object_schema(
        {"width": POSITIVE_NUMBER_SCHEMA, "height": POSITIVE_NUMBER_SCHEMA, "center": VECTOR2_SCHEMA, "plane": PLANE_SCHEMA},
        required=("width", "height"),
    ),
    output_kinds=("profile",),
    description="Create a rectangular closed profile on a plane.",
    capabilities=("prismatic-profile", "rectangular-section"),
    example={"args": {"width": 100, "height": 40}},
)
def rectangle(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    width = float(args.get("width", 0))
    height = float(args.get("height", 0))
    if width <= 0 or height <= 0:
        raise fail("INVALID_RECTANGLE_SIZE", "矩形宽度和高度必须大于 0", node_id=node_id)
    center = args.get("center", [0, 0])
    if not isinstance(center, list) or len(center) != 2:
        raise fail("INVALID_RECTANGLE_CENTER", "矩形 center 必须是二维坐标", node_id=node_id)
    cx, cy = float(center[0]), float(center[1])
    frame = Frame.from_args(args.get("plane"))
    points = [
        frame.point(cx - width / 2, cy - height / 2),
        frame.point(cx + width / 2, cy - height / 2),
        frame.point(cx + width / 2, cy + height / 2),
        frame.point(cx - width / 2, cy + height / 2),
    ]
    polygon = BRepBuilderAPI_MakePolygon()
    for point in points:
        polygon.Add(gp_Pnt(*point))
    polygon.Close()
    return _profile_from_wire(polygon.Wire(), frame, node_id)


@operator(
    "sketch.circle",
    argument_schema=object_schema(
        {"radius": POSITIVE_NUMBER_SCHEMA, "center": VECTOR2_SCHEMA, "plane": PLANE_SCHEMA},
        required=("radius",),
    ),
    output_kinds=("profile",),
    description="Create a circular closed profile on a plane.",
    capabilities=("prismatic-profile", "circular-section"),
    example={"args": {"radius": 6, "plane": {"origin": [0, 0, -1]}}},
)
def circle(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    radius = float(args.get("radius", 0))
    if radius <= 0:
        raise fail("INVALID_CIRCLE_RADIUS", "圆半径必须大于 0", node_id=node_id)
    center = args.get("center", [0, 0])
    if not isinstance(center, list) or len(center) != 2:
        raise fail("INVALID_CIRCLE_CENTER", "圆 center 必须是二维坐标", node_id=node_id)
    frame = Frame.from_args(args.get("plane"))
    origin = frame.point(float(center[0]), float(center[1]))
    axis = gp_Ax2(gp_Pnt(*origin), gp_Dir(*frame.normal), gp_Dir(*frame.x_direction))
    edge = BRepBuilderAPI_MakeEdge(gp_Circ(axis, radius)).Edge()
    wire = BRepBuilderAPI_MakeWire(edge).Wire()
    return _profile_from_wire(wire, frame, node_id)


@operator(
    "sketch.oblong",
    argument_schema=object_schema(
        {"length": POSITIVE_NUMBER_SCHEMA, "width": POSITIVE_NUMBER_SCHEMA, "center": VECTOR2_SCHEMA, "plane": PLANE_SCHEMA},
        required=("length", "width"),
    ),
    output_kinds=("profile",),
    description="Create an oblong closed profile on a plane.",
    capabilities=("prismatic-profile", "oblong-hole"),
    example={"args": {"length": 20, "width": 8}},
)
def oblong(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    length = float(args.get("length", 0))
    width = float(args.get("width", 0))
    if width <= 0 or length < width:
        raise fail("INVALID_OBLONG_SIZE", "长圆孔要求 length >= width > 0", node_id=node_id)
    center = args.get("center", [0, 0])
    if not isinstance(center, list) or len(center) != 2:
        raise fail("INVALID_OBLONG_CENTER", "长圆孔 center 必须是二维坐标", node_id=node_id)
    cx, cy = float(center[0]), float(center[1])
    radius = width / 2.0
    half_straight = (length - width) / 2.0
    frame = Frame.from_args(args.get("plane"))
    local = {
        "topLeft": [cx - half_straight, cy + radius],
        "topRight": [cx + half_straight, cy + radius],
        "rightMid": [cx + half_straight + radius, cy],
        "bottomRight": [cx + half_straight, cy - radius],
        "bottomLeft": [cx - half_straight, cy - radius],
        "leftMid": [cx - half_straight - radius, cy],
    }
    edges = [
        BRepBuilderAPI_MakeEdge(_point(frame, local["topLeft"], "topLeft"), _point(frame, local["topRight"], "topRight")).Edge(),
        BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(
            _point(frame, local["topRight"], "topRight"),
            _point(frame, local["rightMid"], "rightMid"),
            _point(frame, local["bottomRight"], "bottomRight"),
        ).Value()).Edge(),
        BRepBuilderAPI_MakeEdge(_point(frame, local["bottomRight"], "bottomRight"), _point(frame, local["bottomLeft"], "bottomLeft")).Edge(),
        BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(
            _point(frame, local["bottomLeft"], "bottomLeft"),
            _point(frame, local["leftMid"], "leftMid"),
            _point(frame, local["topLeft"], "topLeft"),
        ).Value()).Edge(),
    ]
    wire_builder = BRepBuilderAPI_MakeWire()
    for edge in edges:
        wire_builder.Add(edge)
    if not wire_builder.IsDone():
        raise fail("SKETCH_WIRE_FAILED", "长圆孔轮廓无法闭合", node_id=node_id)
    return _profile_from_wire(wire_builder.Wire(), frame, node_id)


PROFILE_SEGMENT_SCHEMA = {
    "oneOf": [
        object_schema(
            {"type": {"const": "line"}, "start": VECTOR2_SCHEMA, "end": VECTOR2_SCHEMA},
            required=("type", "start", "end"),
        ),
        object_schema(
            {"type": {"const": "arc"}, "start": VECTOR2_SCHEMA, "mid": VECTOR2_SCHEMA, "end": VECTOR2_SCHEMA},
            required=("type", "start", "mid", "end"),
        ),
    ]
}


@operator(
    "sketch.closedProfile",
    argument_schema=object_schema(
        {
            "segments": {"type": "array", "minItems": 3, "maxItems": MAX_PROFILE_SEGMENTS, "items": PROFILE_SEGMENT_SCHEMA},
            "plane": PLANE_SCHEMA,
        },
        required=("segments",),
    ),
    output_kinds=("profile",),
    description="Create a closed profile from ordered line and three-point arc segments.",
    capabilities=("prismatic-profile", "custom-section"),
    example={
        "args": {
            "segments": [
                {"type": "line", "start": [0, 0], "end": [10, 0]},
                {"type": "line", "start": [10, 0], "end": [0, 10]},
                {"type": "line", "start": [0, 10], "end": [0, 0]},
            ]
        }
    },
)
def closed_profile(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    segments = args.get("segments")
    if not isinstance(segments, list) or not 3 <= len(segments) <= MAX_PROFILE_SEGMENTS:
        raise fail("INVALID_PROFILE_SEGMENTS", "闭合轮廓必须包含 3 到 512 条线或圆弧", node_id=node_id)
    frame = Frame.from_args(args.get("plane"))
    wire_builder = BRepBuilderAPI_MakeWire()
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise fail("INVALID_PROFILE_SEGMENT", f"轮廓段 {index} 必须是对象", node_id=node_id)
        kind = segment.get("type")
        if kind == "line":
            edge = BRepBuilderAPI_MakeEdge(
                _point(frame, segment.get("start"), f"segments[{index}].start"),
                _point(frame, segment.get("end"), f"segments[{index}].end"),
            ).Edge()
        elif kind == "arc":
            curve = GC_MakeArcOfCircle(
                _point(frame, segment.get("start"), f"segments[{index}].start"),
                _point(frame, segment.get("mid"), f"segments[{index}].mid"),
                _point(frame, segment.get("end"), f"segments[{index}].end"),
            )
            if not curve.IsDone():
                raise fail("INVALID_PROFILE_ARC", f"轮廓段 {index} 无法构造圆弧", node_id=node_id)
            edge = BRepBuilderAPI_MakeEdge(curve.Value()).Edge()
        else:
            raise fail("UNKNOWN_PROFILE_SEGMENT", f"轮廓段 {index} 类型不支持：{kind}", node_id=node_id)
        wire_builder.Add(edge)
    if not wire_builder.IsDone():
        raise fail("SKETCH_WIRE_FAILED", "轮廓线无法连接为闭合线框", node_id=node_id)
    return _profile_from_wire(wire_builder.Wire(), frame, node_id)
