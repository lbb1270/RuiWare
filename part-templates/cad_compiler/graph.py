from __future__ import annotations

from typing import Any

from OCP.BRepCheck import BRepCheck_Analyzer

from . import operators as _operators  # noqa: F401
from .errors import CompilerError, fail
from .expressions import resolve_structure
from .geometry_types import GeometryValue, Profile, SweepPath
from .registry import (
    get_operator_contract,
    validate_call_structure,
    validate_resolved_arguments,
    validate_resolved_inputs,
    validate_result_kind,
)


MAX_GRAPH_NODES = 256
MAX_BOOLEAN_NODES = 64


def _references(node: dict[str, Any]) -> set[str]:
    result: set[str] = set()
    for value in node.get("inputs", {}).values():
        refs = value if isinstance(value, list) else [value]
        for reference in refs:
            result.add(reference["node"])
    return result


def _node_order(nodes: list[dict[str, Any]]) -> list[str]:
    identifiers = [node["id"] for node in nodes]
    duplicates = sorted({name for name in identifiers if identifiers.count(name) > 1})
    if duplicates:
        raise fail("DUPLICATE_GEOMETRY_NODES", f"几何节点 ID 重复：{', '.join(duplicates)}", nodes=duplicates)
    known = set(identifiers)
    dependencies = {node["id"]: _references(node) for node in nodes}
    unknown = sorted({ref for refs in dependencies.values() for ref in refs if ref not in known})
    if unknown:
        raise fail("UNKNOWN_GEOMETRY_REFERENCE", f"引用了未知几何节点：{', '.join(unknown)}", nodes=unknown)
    order: list[str] = []
    pending = dict(dependencies)
    while pending:
        ready = sorted(name for name, refs in pending.items() if refs <= set(order))
        if not ready:
            raise fail("GEOMETRY_DEPENDENCY_CYCLE", "几何图存在循环依赖", nodes=sorted(pending))
        for name in ready:
            order.append(name)
            pending.pop(name)
    return order


def validate_graph_contract(geometry: dict[str, Any]) -> None:
    nodes = geometry["nodes"]
    _node_order(nodes)
    by_id = {node["id"]: node for node in nodes}
    contracts = {node_id: get_operator_contract(node["operator"]) for node_id, node in by_id.items()}
    for node_id, node in by_id.items():
        contract = contracts[node_id]
        validate_call_structure(contract, node, node_id)
        for input_name, raw_refs in node.get("inputs", {}).items():
            accepted = set(contract.inputs[input_name].kinds)
            refs = raw_refs if isinstance(raw_refs, list) else [raw_refs]
            for reference in refs:
                source_id = reference["node"]
                possible = set(contracts[source_id].output_kinds)
                if not accepted.intersection(possible):
                    raise fail(
                        "OPERATOR_INPUT_TYPE_MISMATCH",
                        f"节点 {node_id} 的输入 {input_name} 不接受节点 {source_id} 的输出类型",
                        node_id=node_id,
                        expectedSignature=contract.signature(),
                        input=input_name,
                        sourceNode=source_id,
                        expectedKinds=sorted(accepted),
                        possibleSourceKinds=sorted(possible),
                    )


def _validate_result(result: GeometryValue, node_id: str) -> None:
    if result.kind == "profile":
        profile: Profile = result.value  # type: ignore[assignment]
        if profile.face.IsNull() or not BRepCheck_Analyzer(profile.face).IsValid():
            raise fail("INVALID_PROFILE_RESULT", "节点生成了无效草图面", node_id=node_id)
        return
    if result.kind == "path":
        path: SweepPath = result.value  # type: ignore[assignment]
        if path.wire.IsNull() or not BRepCheck_Analyzer(path.wire).IsValid():
            raise fail("INVALID_PATH_RESULT", "节点生成了无效三维路径", node_id=node_id)
        return
    for shape in result.shapes():
        if shape.IsNull():
            raise fail("NULL_SHAPE_RESULT", "节点生成了空形状", node_id=node_id)
        if not BRepCheck_Analyzer(shape).IsValid():
            raise fail("INVALID_BREP_RESULT", "节点生成了无效 B-Rep", node_id=node_id)


def execute_graph(geometry: dict[str, Any], parameters: dict[str, Any]) -> tuple[GeometryValue, dict[str, Any]]:
    nodes = geometry["nodes"]
    if len(nodes) > MAX_GRAPH_NODES:
        raise fail("GEOMETRY_NODE_LIMIT", f"几何节点数量不能超过 {MAX_GRAPH_NODES}")
    boolean_count = sum(1 for node in nodes if node["operator"].startswith("boolean."))
    if boolean_count > MAX_BOOLEAN_NODES:
        raise fail("BOOLEAN_NODE_LIMIT", f"布尔运算节点数量不能超过 {MAX_BOOLEAN_NODES}")
    by_id = {node["id"]: node for node in nodes}
    order = _node_order(nodes)
    validate_graph_contract(geometry)
    results: dict[str, GeometryValue] = {}
    trace: list[dict[str, Any]] = []
    for node_id in order:
        node = by_id[node_id]
        contract = get_operator_contract(node["operator"])
        resolved_inputs: dict[str, Any] = {}
        for name, value in node.get("inputs", {}).items():
            refs = value if isinstance(value, list) else [value]
            resolved = [results[reference["node"]] for reference in refs]
            resolved_inputs[name] = resolved if isinstance(value, list) else resolved[0]
        try:
            validate_resolved_inputs(contract, resolved_inputs, node_id)
            args = resolve_structure(node.get("args", {}), parameters)
            validate_resolved_arguments(contract, args, node_id)
            try:
                result = contract.function(args, resolved_inputs, node_id)
            except CompilerError:
                raise
            except (TypeError, ValueError, OverflowError, RuntimeError) as error:
                raise fail(
                    "OPERATOR_EXECUTION_FAILED",
                    f"节点 {node_id} 执行算子 {contract.name} 失败：{error}",
                    node_id=node_id,
                    operator=contract.name,
                    errorType=type(error).__name__,
                ) from error
            if not isinstance(result, GeometryValue):
                raise fail("INVALID_OPERATOR_RESULT", "算子返回了无效结果类型", node_id=node_id)
            validate_result_kind(contract, result, node_id)
            _validate_result(result, node_id)
        except CompilerError as exc:
            if exc.node_id is None:
                exc.node_id = node_id
            raise
        results[node_id] = result
        trace.append({
            "nodeId": node_id,
            "operator": node["operator"],
            "resultType": result.kind,
            "metadata": result.metadata,
        })
    output_id = geometry["output"]
    if output_id not in results:
        raise fail("UNKNOWN_GEOMETRY_OUTPUT", f"输出节点不存在：{output_id}", node=output_id)
    output = results[output_id]
    if output.kind != "shape":
        raise fail("INVALID_GEOMETRY_OUTPUT", "最终输出必须是单个实体", node_id=output_id, actual=output.kind)
    return output, {"nodeCount": len(nodes), "executionOrder": order, "nodes": trace}
