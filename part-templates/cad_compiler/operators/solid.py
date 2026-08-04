from __future__ import annotations

import math
from typing import Any

from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipe, BRepOffsetAPI_ThruSections
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
from OCP.BRepTools import BRepTools
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Vec

from ..errors import fail
from ..geometry_types import GeometryValue, Profile, SweepPath, as_vector3, normalize
from ..registry import POSITIVE_NUMBER_SCHEMA, VECTOR3_SCHEMA, input_contract, object_schema, operator


@operator(
    "solid.extrude",
    inputs={"profile": input_contract("profile")},
    argument_schema=object_schema(
        {"distance": POSITIVE_NUMBER_SCHEMA, "direction": VECTOR3_SCHEMA},
        required=("distance",),
    ),
    output_kinds=("shape",),
    description="Extrude one profile into one B-Rep shape.",
    capabilities=("prismatic-solid",),
    example={"inputs": {"profile": {"node": "profileNode"}}, "args": {"distance": 50}},
)
def extrude(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    profile_value = inputs["profile"]
    distance = float(args.get("distance", 0))
    if distance <= 0:
        raise fail("INVALID_EXTRUDE_DISTANCE", "拉伸距离必须大于 0", node_id=node_id)
    profile: Profile = profile_value.value  # type: ignore[assignment]
    direction = profile.frame.normal
    if "direction" in args:
        direction = normalize(as_vector3(args["direction"], "direction"), "direction")
    prism = BRepPrimAPI_MakePrism(profile.face, gp_Vec(*(item * distance for item in direction)))
    shape = prism.Shape()
    if shape.IsNull():
        raise fail("EXTRUDE_FAILED", "拉伸生成了空实体", node_id=node_id)
    return GeometryValue("shape", shape)


REVOLVE_AXIS_SCHEMA = object_schema(
    {"origin": VECTOR3_SCHEMA, "direction": VECTOR3_SCHEMA},
    required=("origin", "direction"),
)


@operator(
    "solid.revolve",
    inputs={"profile": input_contract("profile")},
    argument_schema=object_schema(
        {
            "axis": REVOLVE_AXIS_SCHEMA,
            "degrees": {"type": "number", "exclusiveMinimum": 0, "maximum": 360},
        },
        required=("axis",),
    ),
    output_kinds=("shape",),
    description="Revolve one planar profile around an axis into one solid.",
    capabilities=("revolved-solid", "axisymmetric-part"),
    example={
        "inputs": {"profile": {"node": "section"}},
        "args": {"axis": {"origin": [0, 0, 0], "direction": [0, 1, 0]}, "degrees": 360},
    },
)
def revolve(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    profile: Profile = inputs["profile"].value  # type: ignore[assignment]
    axis_args = args["axis"]
    origin = as_vector3(axis_args["origin"], "axis.origin")
    direction = normalize(as_vector3(axis_args["direction"], "axis.direction"), "axis.direction")
    angle = math.radians(float(args.get("degrees", 360)))
    builder = BRepPrimAPI_MakeRevol(profile.face, gp_Ax1(gp_Pnt(*origin), gp_Dir(*direction)), angle, True)
    shape = builder.Shape()
    if not builder.IsDone() or shape.IsNull():
        raise fail("REVOLVE_FAILED", "回转生成实体失败", node_id=node_id)
    return GeometryValue("shape", shape)


@operator(
    "solid.loft",
    inputs={"profiles": input_contract("profile", multiple=True)},
    argument_schema=object_schema(
        {
            "ruled": {"type": "boolean"},
            "tolerance": POSITIVE_NUMBER_SCHEMA,
        }
    ),
    output_kinds=("shape",),
    description="Loft two or more ordered profiles into one solid.",
    capabilities=("lofted-solid", "tapered-transition"),
    example={
        "inputs": {"profiles": [{"node": "startProfile"}, {"node": "endProfile"}]},
        "args": {"ruled": False, "tolerance": 0.000001},
    },
)
def loft(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    values = inputs["profiles"] if isinstance(inputs["profiles"], list) else [inputs["profiles"]]
    if len(values) < 2:
        raise fail("LOFT_PROFILE_COUNT", "solid.loft 至少需要两个轮廓", node_id=node_id)
    builder = BRepOffsetAPI_ThruSections(True, bool(args.get("ruled", False)), float(args.get("tolerance", 1e-6)))
    for value in values:
        profile: Profile = value.value  # type: ignore[assignment]
        wire = BRepTools.OuterWire_s(profile.face)
        if wire.IsNull():
            raise fail("LOFT_PROFILE_INVALID", "solid.loft 输入轮廓缺少外边界", node_id=node_id)
        builder.AddWire(wire)
    builder.Build()
    shape = builder.Shape()
    if not builder.IsDone() or shape.IsNull():
        raise fail("LOFT_FAILED", "放样生成实体失败", node_id=node_id)
    return GeometryValue("shape", shape)


@operator(
    "solid.sweep",
    inputs={"profile": input_contract("profile"), "path": input_contract("path")},
    argument_schema=object_schema({}),
    output_kinds=("shape",),
    description="Sweep one profile along one connected three-dimensional path into a solid.",
    capabilities=("path-sweep", "bent-member"),
    example={"inputs": {"profile": {"node": "section"}, "path": {"node": "centerline"}}},
)
def sweep(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    profile: Profile = inputs["profile"].value  # type: ignore[assignment]
    path: SweepPath = inputs["path"].value  # type: ignore[assignment]
    builder = BRepOffsetAPI_MakePipe(path.wire, profile.face)
    shape = builder.Shape()
    if not builder.IsDone() or shape.IsNull():
        raise fail("SWEEP_FAILED", "沿路径扫掠生成实体失败", node_id=node_id)
    return GeometryValue("shape", shape)
