from __future__ import annotations

import math
from typing import Any

from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
from OCP.GeomAbs import GeomAbs_Line
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp
from OCP.TopoDS import TopoDS
from OCP.TopTools import TopTools_IndexedMapOfShape

from ..errors import fail
from ..geometry_types import GeometryValue, as_vector3, dot, normalize
from ..registry import EDGE_SELECTOR_SCHEMA, POSITIVE_NUMBER_SCHEMA, input_contract, object_schema, operator


def _matches(edge: Any, selector: dict[str, Any]) -> bool:
    adaptor = BRepAdaptor_Curve(edge)
    tolerance = float(selector.get("tolerance", 1e-6))
    midpoint = adaptor.Value((adaptor.FirstParameter() + adaptor.LastParameter()) / 2.0)
    if "near" in selector:
        near = as_vector3(selector["near"], "selector.near")
        distance = math.sqrt((midpoint.X() - near[0]) ** 2 + (midpoint.Y() - near[1]) ** 2 + (midpoint.Z() - near[2]) ** 2)
        if distance > tolerance:
            return False
    if "parallelTo" in selector:
        if adaptor.GetType() != GeomAbs_Line:
            return False
        expected = normalize(as_vector3(selector["parallelTo"], "selector.parallelTo"), "selector.parallelTo")
        first = adaptor.Value(adaptor.FirstParameter())
        last = adaptor.Value(adaptor.LastParameter())
        actual = normalize((last.X() - first.X(), last.Y() - first.Y(), last.Z() - first.Z()), "edge.direction")
        if abs(abs(dot(actual, expected)) - 1.0) > tolerance:
            return False
    return True


@operator(
    "feature.fillet",
    inputs={"source": input_contract("shape")},
    argument_schema=object_schema(
        {"radius": POSITIVE_NUMBER_SCHEMA, "selector": EDGE_SELECTOR_SCHEMA},
        required=("radius",),
    ),
    output_kinds=("shape",),
    description="Fillet edges selected by stable geometric predicates.",
    capabilities=("edge-fillet",),
    example={"inputs": {"source": {"node": "body"}}, "args": {"radius": 2, "selector": {"parallelTo": [0, 0, 1]}}},
)
def fillet(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    source = inputs["source"]
    radius = float(args.get("radius", 0))
    if radius <= 0:
        raise fail("INVALID_FILLET_RADIUS", "圆角半径必须大于 0", node_id=node_id)
    selector = args.get("selector", {})
    if not isinstance(selector, dict):
        raise fail("INVALID_EDGE_SELECTOR", "selector 必须是对象", node_id=node_id)
    builder = BRepFilletAPI_MakeFillet(source.value)
    edges = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(source.value, TopAbs_EDGE, edges)
    selected = 0
    for index in range(1, edges.Extent() + 1):
        edge = TopoDS.Edge_s(edges.FindKey(index))
        if _matches(edge, selector):
            builder.Add(radius, edge)
            selected += 1
    if selected == 0:
        raise fail("EDGE_SELECTOR_EMPTY", "圆角选择器没有匹配任何边", node_id=node_id)
    builder.Build()
    if not builder.IsDone() or builder.Shape().IsNull():
        raise fail("FILLET_FAILED", "圆角构造失败", node_id=node_id, selectedEdges=selected)
    return GeometryValue("shape", builder.Shape(), metadata={"selectedEdges": selected})


@operator(
    "feature.chamfer",
    inputs={"source": input_contract("shape")},
    argument_schema=object_schema(
        {"distance": POSITIVE_NUMBER_SCHEMA, "selector": EDGE_SELECTOR_SCHEMA},
        required=("distance",),
    ),
    output_kinds=("shape",),
    description="Chamfer edges selected by stable geometric predicates.",
    capabilities=("edge-chamfer",),
    example={"inputs": {"source": {"node": "body"}}, "args": {"distance": 1, "selector": {"parallelTo": [0, 0, 1]}}},
)
def chamfer(args: dict[str, Any], inputs: dict[str, Any], node_id: str) -> GeometryValue:
    source = inputs["source"]
    distance = float(args["distance"])
    selector = args.get("selector", {})
    builder = BRepFilletAPI_MakeChamfer(source.value)
    edges = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(source.value, TopAbs_EDGE, edges)
    selected = 0
    for index in range(1, edges.Extent() + 1):
        edge = TopoDS.Edge_s(edges.FindKey(index))
        if _matches(edge, selector):
            builder.Add(distance, edge)
            selected += 1
    if selected == 0:
        raise fail("EDGE_SELECTOR_EMPTY", "倒角选择器没有匹配任何边", node_id=node_id)
    builder.Build()
    if not builder.IsDone() or builder.Shape().IsNull():
        raise fail("CHAMFER_FAILED", "倒角构造失败", node_id=node_id, selectedEdges=selected)
    return GeometryValue("shape", builder.Shape(), metadata={"selectedEdges": selected})
