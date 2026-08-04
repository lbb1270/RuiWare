from __future__ import annotations

import math
from typing import Any

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
from OCP.TopoDS import TopoDS

from ..errors import fail
from ..geometry_types import Frame, GeometryValue, Profile, as_vector3, normalize
from ..registry import ROTATION_SCHEMA, VECTOR3_SCHEMA, input_contract, object_schema, operator


def _transform_shape(shape: Any, transform: gp_Trsf) -> Any:
    return BRepBuilderAPI_Transform(shape, transform, True).Shape()


def _transform_frame(frame: Frame, transform: gp_Trsf) -> Frame:
    origin = gp_Pnt(*frame.origin)
    x_direction = gp_Vec(*frame.x_direction)
    y_direction = gp_Vec(*frame.y_direction)
    normal = gp_Vec(*frame.normal)
    origin.Transform(transform)
    x_direction.Transform(transform)
    y_direction.Transform(transform)
    normal.Transform(transform)
    return Frame(
        (origin.X(), origin.Y(), origin.Z()),
        normalize((x_direction.X(), x_direction.Y(), x_direction.Z()), "frame.xDirection"),
        normalize((y_direction.X(), y_direction.Y(), y_direction.Z()), "frame.yDirection"),
        normalize((normal.X(), normal.Y(), normal.Z()), "frame.normal"),
    )


@operator(
    "transform.place",
    inputs={"source": input_contract("profile", "shape", "shape-list")},
    argument_schema=object_schema(
        {"translation": VECTOR3_SCHEMA, "rotation": ROTATION_SCHEMA},
        min_properties=1,
    ),
    output_kinds=("profile", "shape", "shape-list"),
    description="Translate and/or rotate one profile, shape, or shape-list. Canonical input name is source.",
    capabilities=("rigid-transform",),
    example={"inputs": {"source": {"node": "sourceNode"}}, "args": {"translation": [10, 0, 0]}},
)
def place(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    source = inputs["source"]
    profile = source.value if source.kind == "profile" else None
    shapes = [] if profile else source.shapes()
    transforms: list[gp_Trsf] = []
    if "rotation" in args:
        rotation = args["rotation"]
        if not isinstance(rotation, dict):
            raise fail("INVALID_ROTATION", "rotation 必须是对象", node_id=node_id)
        axis = normalize(as_vector3(rotation.get("axis", [0, 0, 1]), "rotation.axis"), "rotation.axis")
        center = as_vector3(rotation.get("center", [0, 0, 0]), "rotation.center")
        angle = float(rotation.get("degrees", 0))
        trsf = gp_Trsf()
        trsf.SetRotation(gp_Ax1(gp_Pnt(*center), gp_Dir(*axis)), math.radians(angle))
        transforms.append(trsf)
    if "translation" in args:
        translation = as_vector3(args["translation"], "translation")
        trsf = gp_Trsf()
        trsf.SetTranslation(gp_Vec(*translation))
        transforms.append(trsf)
    if profile is not None:
        transformed_profile: Profile = profile  # type: ignore[assignment]
        face = transformed_profile.face
        frame = transformed_profile.frame
        for transform in transforms:
            face = TopoDS.Face_s(_transform_shape(face, transform))
            frame = _transform_frame(frame, transform)
        return GeometryValue("profile", Profile(face, frame))
    for transform in transforms:
        shapes = [_transform_shape(shape, transform) for shape in shapes]
    return GeometryValue("shape" if len(shapes) == 1 else "shape-list", shapes[0] if len(shapes) == 1 else shapes)


MIRROR_PLANE_SCHEMA = object_schema(
    {"origin": VECTOR3_SCHEMA, "normal": VECTOR3_SCHEMA, "xDirection": VECTOR3_SCHEMA},
    required=("origin", "normal", "xDirection"),
)


@operator(
    "transform.mirror",
    inputs={"source": input_contract("shape", "shape-list")},
    argument_schema=object_schema({"plane": MIRROR_PLANE_SCHEMA}, required=("plane",)),
    output_kinds=("shape", "shape-list"),
    description="Mirror one shape or shape-list across a declared plane.",
    capabilities=("mirror-transform",),
    example={"inputs": {"source": {"node": "sourceNode"}}, "args": {"plane": {"origin": [0, 0, 0], "normal": [1, 0, 0], "xDirection": [0, 1, 0]}}},
)
def mirror(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    plane = args["plane"]
    origin = as_vector3(plane["origin"], "plane.origin")
    normal = normalize(as_vector3(plane["normal"], "plane.normal"), "plane.normal")
    x_direction = normalize(as_vector3(plane["xDirection"], "plane.xDirection"), "plane.xDirection")
    if abs(sum(left * right for left, right in zip(normal, x_direction))) > 1e-8:
        raise fail("INVALID_MIRROR_PLANE", "镜像平面的 normal 与 xDirection 必须垂直", node_id=node_id)
    transform = gp_Trsf()
    transform.SetMirror(gp_Ax2(gp_Pnt(*origin), gp_Dir(*normal), gp_Dir(*x_direction)))
    source = inputs["source"]
    shapes = [_transform_shape(shape, transform) for shape in source.shapes()]
    return GeometryValue("shape" if len(shapes) == 1 else "shape-list", shapes[0] if len(shapes) == 1 else shapes)
