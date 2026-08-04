from __future__ import annotations

from typing import Any

from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire
from OCP.GC import GC_MakeArcOfCircle
from OCP.gp import gp_Pnt

from ..errors import fail
from ..geometry_types import GeometryValue, SweepPath, as_vector3
from ..registry import VECTOR3_SCHEMA, object_schema, operator


MAX_PATH_SEGMENTS = 512

PATH_SEGMENT_SCHEMA = {
    "oneOf": [
        object_schema(
            {"type": {"const": "line"}, "start": VECTOR3_SCHEMA, "end": VECTOR3_SCHEMA},
            required=("type", "start", "end"),
        ),
        object_schema(
            {"type": {"const": "arc"}, "start": VECTOR3_SCHEMA, "mid": VECTOR3_SCHEMA, "end": VECTOR3_SCHEMA},
            required=("type", "start", "mid", "end"),
        ),
    ]
}


def _point(value: Any, name: str) -> gp_Pnt:
    return gp_Pnt(*as_vector3(value, name))


@operator(
    "path.wire",
    argument_schema=object_schema(
        {"segments": {"type": "array", "minItems": 1, "maxItems": MAX_PATH_SEGMENTS, "items": PATH_SEGMENT_SCHEMA}},
        required=("segments",),
    ),
    output_kinds=("path",),
    description="Create one connected three-dimensional wire from line and three-point arc segments.",
    capabilities=("spatial-path",),
    example={
        "args": {
            "segments": [
                {"type": "line", "start": [0, 0, 0], "end": [50, 0, 0]},
                {"type": "arc", "start": [50, 0, 0], "mid": [57.071, 2.929, 0], "end": [60, 10, 0]},
            ]
        }
    },
)
def wire(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    builder = BRepBuilderAPI_MakeWire()
    previous_end: tuple[float, float, float] | None = None
    for index, segment in enumerate(args["segments"]):
        start = as_vector3(segment["start"], f"segments[{index}].start")
        end = as_vector3(segment["end"], f"segments[{index}].end")
        if previous_end is not None and any(abs(left - right) > 1e-7 for left, right in zip(start, previous_end)):
            raise fail("DISCONNECTED_PATH", f"路径段 {index} 与前一段不连续", node_id=node_id, segment=index)
        if segment["type"] == "line":
            edge = BRepBuilderAPI_MakeEdge(gp_Pnt(*start), gp_Pnt(*end)).Edge()
        else:
            arc = GC_MakeArcOfCircle(gp_Pnt(*start), _point(segment["mid"], f"segments[{index}].mid"), gp_Pnt(*end))
            if not arc.IsDone():
                raise fail("INVALID_PATH_ARC", f"路径段 {index} 无法构造圆弧", node_id=node_id, segment=index)
            edge = BRepBuilderAPI_MakeEdge(arc.Value()).Edge()
        builder.Add(edge)
        previous_end = end
    if not builder.IsDone() or builder.Wire().IsNull():
        raise fail("PATH_WIRE_FAILED", "路径无法连接为三维线框", node_id=node_id)
    return GeometryValue("path", SweepPath(builder.Wire()))
