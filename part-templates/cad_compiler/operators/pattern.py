from __future__ import annotations

from typing import Any

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
import math

from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

from ..errors import fail
from ..geometry_types import GeometryValue, as_vector3, cross, normalize, vector_length
from ..registry import NUMBER_SCHEMA, VECTOR3_SCHEMA, input_contract, object_schema, operator


MAX_PATTERN_COUNT = 512


@operator(
    "pattern.linear",
    inputs={"source": input_contract("shape")},
    argument_schema=object_schema(
        {
            "count": {"type": "integer", "minimum": 1, "maximum": MAX_PATTERN_COUNT},
            "step": VECTOR3_SCHEMA,
        },
        required=("count", "step"),
    ),
    output_kinds=("shape-list",),
    description="Create a linear list of copies from one shape.",
    capabilities=("linear-pattern",),
    example={"inputs": {"source": {"node": "tool"}}, "args": {"count": 2, "step": [20, 0, 0]}},
)
def linear(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    source = inputs["source"]
    count = int(args.get("count", 0))
    if not 1 <= count <= MAX_PATTERN_COUNT:
        raise fail("PATTERN_COUNT_LIMIT", f"阵列数量必须在 1 到 {MAX_PATTERN_COUNT} 之间", node_id=node_id)
    step = as_vector3(args.get("step", [0, 0, 0]), "step")
    if count > 1 and vector_length(step) <= 1e-12:
        raise fail("INVALID_PATTERN_STEP", "多实例线性阵列的 step 不能是零向量", node_id=node_id)
    shapes = []
    for index in range(count):
        transform = gp_Trsf()
        transform.SetTranslation(gp_Vec(*(item * index for item in step)))
        shapes.append(BRepBuilderAPI_Transform(source.value, transform, True).Shape())
    return GeometryValue("shape-list", shapes, metadata={"count": count})


@operator(
    "pattern.grid",
    inputs={"source": input_contract("shape")},
    argument_schema=object_schema(
        {
            "count1": {"type": "integer", "minimum": 1, "maximum": MAX_PATTERN_COUNT},
            "count2": {"type": "integer", "minimum": 1, "maximum": MAX_PATTERN_COUNT},
            "step1": VECTOR3_SCHEMA,
            "step2": VECTOR3_SCHEMA,
        },
        required=("count1", "count2", "step1", "step2"),
    ),
    output_kinds=("shape-list",),
    description="Create a two-direction rectangular grid of shape copies.",
    capabilities=("grid-pattern",),
    example={"inputs": {"source": {"node": "holeTool"}}, "args": {"count1": 3, "count2": 2, "step1": [50, 0, 0], "step2": [0, 40, 0]}},
)
def grid(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    count1 = int(args["count1"])
    count2 = int(args["count2"])
    if count1 * count2 > MAX_PATTERN_COUNT:
        raise fail("PATTERN_COUNT_LIMIT", f"网格阵列总数不能超过 {MAX_PATTERN_COUNT}", node_id=node_id)
    step1 = as_vector3(args["step1"], "step1")
    step2 = as_vector3(args["step2"], "step2")
    if count1 > 1 and vector_length(step1) <= 1e-12:
        raise fail("INVALID_PATTERN_STEP", "count1 大于 1 时 step1 不能是零向量", node_id=node_id)
    if count2 > 1 and vector_length(step2) <= 1e-12:
        raise fail("INVALID_PATTERN_STEP", "count2 大于 1 时 step2 不能是零向量", node_id=node_id)
    if count1 > 1 and count2 > 1 and vector_length(cross(step1, step2)) <= 1e-12:
        raise fail("INVALID_GRID_PATTERN", "二维网格的 step1 与 step2 不能共线", node_id=node_id)
    source = inputs["source"]
    shapes = []
    for first in range(count1):
        for second in range(count2):
            offset = tuple(step1[index] * first + step2[index] * second for index in range(3))
            transform = gp_Trsf()
            transform.SetTranslation(gp_Vec(*offset))
            shapes.append(BRepBuilderAPI_Transform(source.value, transform, True).Shape())
    return GeometryValue("shape-list", shapes, metadata={"count": len(shapes)})


@operator(
    "pattern.polar",
    inputs={"source": input_contract("shape")},
    argument_schema=object_schema(
        {
            "count": {"type": "integer", "minimum": 1, "maximum": MAX_PATTERN_COUNT},
            "axis": VECTOR3_SCHEMA,
            "center": VECTOR3_SCHEMA,
            "stepDegrees": {"type": "number", "not": {"const": 0}},
        },
        required=("count", "axis", "center", "stepDegrees"),
    ),
    output_kinds=("shape-list",),
    description="Create angular copies around an axis.",
    capabilities=("polar-pattern",),
    example={"inputs": {"source": {"node": "holeTool"}}, "args": {"count": 6, "axis": [0, 0, 1], "center": [0, 0, 0], "stepDegrees": 60}},
)
def polar(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    count = int(args["count"])
    axis = normalize(as_vector3(args["axis"], "axis"), "axis")
    center = as_vector3(args["center"], "center")
    source = inputs["source"]
    shapes = []
    for index in range(count):
        transform = gp_Trsf()
        transform.SetRotation(gp_Ax1(gp_Pnt(*center), gp_Dir(*axis)), math.radians(float(args["stepDegrees"]) * index))
        shapes.append(BRepBuilderAPI_Transform(source.value, transform, True).Shape())
    return GeometryValue("shape-list", shapes, metadata={"count": count})
