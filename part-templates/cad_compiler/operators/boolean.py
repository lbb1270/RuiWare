from __future__ import annotations

from typing import Any, Callable

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.TopoDS import TopoDS_Shape

from ..errors import fail
from ..geometry_types import GeometryValue
from ..registry import input_contract, object_schema, operator


def _single(value: Any, name: str, node_id: str) -> TopoDS_Shape:
    return value.value  # type: ignore[return-value]


def _tools(value: Any, node_id: str) -> list[TopoDS_Shape]:
    values = value if isinstance(value, list) else [value]
    shapes: list[TopoDS_Shape] = []
    for item in values:
        shapes.extend(item.shapes())
    if not shapes:
        raise fail("EMPTY_BOOLEAN_TOOLS", "布尔运算至少需要一个工具实体", node_id=node_id)
    return shapes


def _apply(
    args: dict[str, Any],
    inputs: dict[str, Any],
    node_id: str,
    builder: Callable[[TopoDS_Shape, TopoDS_Shape], Any],
) -> GeometryValue:
    result = _single(inputs.get("target"), "target", node_id)
    for tool in _tools(inputs.get("tools"), node_id):
        operation = builder(result, tool)
        operation.Build()
        if not operation.IsDone() or operation.Shape().IsNull():
            raise fail("BOOLEAN_FAILED", "布尔运算失败", node_id=node_id)
        result = operation.Shape()
    return GeometryValue("shape", result)


BOOLEAN_INPUTS = {
    "target": input_contract("shape"),
    "tools": input_contract("shape", "shape-list", multiple=True),
}


@operator(
    "boolean.cut",
    inputs=BOOLEAN_INPUTS,
    argument_schema=object_schema({}),
    output_kinds=("shape",),
    description="Subtract one or more tool shapes from one target shape.",
    capabilities=("boolean-cut",),
    example={"inputs": {"target": {"node": "body"}, "tools": {"node": "holeTools"}}},
)
def cut(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    return _apply(args, inputs, node_id, BRepAlgoAPI_Cut)


@operator(
    "boolean.fuse",
    inputs=BOOLEAN_INPUTS,
    argument_schema=object_schema({}),
    output_kinds=("shape",),
    description="Fuse one target shape with one or more tool shapes.",
    capabilities=("boolean-fuse",),
    example={"inputs": {"target": {"node": "body"}, "tools": [{"node": "first"}, {"node": "second"}]}},
)
def fuse(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    return _apply(args, inputs, node_id, BRepAlgoAPI_Fuse)


@operator(
    "boolean.common",
    inputs=BOOLEAN_INPUTS,
    argument_schema=object_schema({}),
    output_kinds=("shape",),
    description="Intersect one target shape with one or more tool shapes.",
    capabilities=("boolean-common",),
    example={"inputs": {"target": {"node": "body"}, "tools": {"node": "other"}}},
)
def common(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    return _apply(args, inputs, node_id, BRepAlgoAPI_Common)
