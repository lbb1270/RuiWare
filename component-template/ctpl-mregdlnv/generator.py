"""Component template generator for 带柱抓矩管梁.

This generator is intentionally independent from the template-code builder UI.
It resolves user parameters into a component instance for validating assembly
positions, constraint endpoints, and preview transforms.
"""

from __future__ import annotations

import ast
import json
import math
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
TEMPLATE_PATH = ROOT / "template.json"
DEFAULT_OUTPUT = ROOT / "examples" / "instance-default.json"
DEFAULT_PREVIEW = ROOT / "examples" / "preview-default.png"
DEFAULT_GLB = ROOT / "examples" / "component-default.glb"

BASE_BEAM_LENGTH = 3000.0
BASE_HOOK_LENGTH = 120.0
HOOK_FACE_B_CENTER_Z = 27.5


def read_template() -> dict[str, Any]:
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8-sig"))


TEMPLATE: dict[str, Any] = read_template()


def _keyed_items(value: Any):
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                yield item.get("key") or item.get("slotId") or item.get("id"), item
        return
    if isinstance(value, dict):
        for key, item in value.items():
            yield key, item if isinstance(item, dict) else {"value": item}


def _template_parameters() -> list[dict[str, Any]]:
    return [
        {"key": key, **item}
        for key, item in _keyed_items(TEMPLATE.get("parameters", []))
    ]


def _template_slots() -> list[dict[str, Any]]:
    return [
        {"slotId": key, **item}
        for key, item in _keyed_items(TEMPLATE.get("partSlots") or TEMPLATE.get("slots") or [])
    ]


def _template_constraints() -> list[dict[str, Any]]:
    return [
        {"id": key, **item}
        for key, item in _keyed_items(TEMPLATE.get("constraints", []))
    ]


def _default_parameters() -> dict[str, Any]:
    params: dict[str, Any] = {}
    for parameter in _template_parameters():
        key = parameter.get("key")
        if not key:
            continue
        if "defaultValue" in parameter:
            params[key] = parameter["defaultValue"]
        elif "default" in parameter:
            params[key] = parameter["default"]
    return params


def _as_float(value: Any, fallback: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _resolve_parameters(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    params = _default_parameters()
    if overrides:
        params.update(overrides)
    params["beam_length"] = _as_float(params.get("beam_length"), 3000.0)
    params["up_offset"] = _as_float(params.get("up_offset"), 0.0)
    params["front_offser"] = _as_float(params.get("front_offser", params.get("front_offset")), 0.0)
    params["hook_thickness"] = _as_float(params.get("hook_thickness"), 3.0)
    params["hook_length"] = _as_float(params.get("hook_length"), 120.0)
    return params


def _eval_formula(expression: str, params: dict[str, Any]) -> Any:
    expression_params = dict(params)
    operators = {
        ast.Add: lambda a, b: a + b,
        ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b,
        ast.FloorDiv: lambda a, b: a // b,
        ast.Mod: lambda a, b: a % b,
        ast.Pow: lambda a, b: a**b,
    }

    def walk(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, bool)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in expression_params:
                raise ValueError(f"unknown parameter: {node.id}")
            return expression_params[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = walk(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and type(node.op) in operators:
            return operators[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.List):
            return [walk(item) for item in node.elts]
        raise ValueError(f"unsupported expression: {expression}")

    return walk(ast.parse(expression, mode="eval"))


def _value(expression: Any, params: dict[str, Any]) -> Any:
    if isinstance(expression, str):
        if expression in params:
            return params[expression]
        try:
            return _eval_formula(expression, params)
        except Exception:
            return expression
    if isinstance(expression, list):
        return [_value(item, params) for item in expression]
    if isinstance(expression, dict):
        return {key: _value(value, params) for key, value in expression.items()}
    return expression


def _quantity(slot: dict[str, Any], params: dict[str, Any]) -> int:
    value = _value(slot.get("quantity", slot.get("quantityParameter", 1)), params)
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return 1


def _round_vector(values: list[float]) -> list[float]:
    return [round(float(value), 6) for value in values]


def _rotate_z(point: list[float], degrees: float) -> list[float]:
    angle = math.radians(degrees)
    c = math.cos(angle)
    s = math.sin(angle)
    x, y, z = [float(value) for value in point]
    return [c * x - s * y, s * x + c * y, z]


def _scale_point(point: list[float], scale: list[float]) -> list[float]:
    return [float(point[index]) * float(scale[index]) for index in range(3)]


def _world_point(local_point: list[float], transform: dict[str, Any]) -> list[float]:
    scale = transform.get("scale") or [1, 1, 1]
    rotation = transform.get("rotation") or [0, 0, 0]
    position = transform.get("position") or [0, 0, 0]
    scaled = _scale_point(local_point, scale)
    rotated = _rotate_z(scaled, _as_float(rotation[2] if len(rotation) > 2 else 0))
    return _round_vector([rotated[index] + float(position[index]) for index in range(3)])


def _world_normal(local_normal: list[float], transform: dict[str, Any]) -> list[float]:
    rotation = transform.get("rotation") or [0, 0, 0]
    return _round_vector(_rotate_z(local_normal, _as_float(rotation[2] if len(rotation) > 2 else 0)))


def _beam_interfaces(params: dict[str, Any], transform: dict[str, Any]) -> list[dict[str, Any]]:
    beam_length = params["beam_length"]
    return [
        {
            "id": "start_end",
            "type": "end-face",
            "position": _world_point([0, 0, 0], transform),
            "normal": _world_normal([-1, 0, 0], transform),
        },
        {
            "id": "end_end",
            "type": "end-face",
            "position": _round_vector([beam_length, 0, 0]),
            "normal": _world_normal([1, 0, 0], transform),
            "drivenBy": ["beam_length"],
            "resolvedLength": beam_length,
        },
        {
            "id": "beam_axis",
            "type": "axis",
            "position": _world_point([0, 0, 0], transform),
            "normal": _world_normal([1, 0, 0], transform),
            "extent": [0, round(beam_length, 6)],
        },
    ]


def _hook_interfaces(params: dict[str, Any], transform: dict[str, Any]) -> list[dict[str, Any]]:
    local_center = [BASE_HOOK_LENGTH / 2.0, 0, HOOK_FACE_B_CENTER_Z]
    return [
        {
            "id": "faceB_outer_surface",
            "type": "plane",
            "featureType": "planar-mating-face",
            "position": _world_point(local_center, transform),
            "normal": _world_normal([0, -1, 0], transform),
            "drivenBy": ["hook_length"],
        }
    ]


def _slot_interfaces(slot_id: str, params: dict[str, Any], transform: dict[str, Any]) -> list[dict[str, Any]]:
    if slot_id == "beam_body":
        return _beam_interfaces(params, transform)
    if slot_id in {"left_hook", "right_hook"}:
        return _hook_interfaces(params, transform)
    return []


def _constraint_endpoint(constraint: dict[str, Any], role: str) -> tuple[str, str]:
    slot_key = "sourceSlotId" if role == "source" else "targetSlotId"
    iface_key = "sourceInterfaceId" if role == "source" else "targetInterfaceId"
    ref_key = "from" if role == "source" else "to"
    ref = str(constraint.get(ref_key) or "")
    slot_id, _, interface_id = ref.partition(".")
    return str(constraint.get(slot_key) or slot_id), str(constraint.get(iface_key) or interface_id)


def _constraint_id(constraint: dict[str, Any], index: int) -> str:
    return str(constraint.get("id") or constraint.get("type") or ("constraint-" + str(index + 1)))


def _slot_constraint_ids(slot_id: str, constraints: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for index, constraint in enumerate(constraints):
        source_slot, _source_iface = _constraint_endpoint(constraint, "source")
        target_slot, _target_iface = _constraint_endpoint(constraint, "target")
        if constraint.get("drivesTransformOf") == slot_id or source_slot == slot_id or target_slot == slot_id:
            ids.append(_constraint_id(constraint, index))
    return ids


def _find_interface(slots: list[dict[str, Any]], slot_id: str, interface_id: str) -> dict[str, Any] | None:
    slot = next((item for item in slots if item.get("slotId") == slot_id), None)
    if not slot:
        return None
    return next((item for item in slot.get("resolvedInterfaces", []) if item.get("id") == interface_id), None)


def _distance(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((float(a[index]) - float(b[index])) ** 2 for index in range(3)))


def _dot(a: list[float], b: list[float]) -> float:
    return sum(float(a[index]) * float(b[index]) for index in range(3))


def _numeric_values(value: Any):
    if isinstance(value, (int, float)):
        yield float(value)
    elif isinstance(value, list):
        for item in value:
            yield from _numeric_values(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _numeric_values(item)


def _validate_constraints(slots: list[dict[str, Any]], constraints: list[dict[str, Any]], params: dict[str, Any]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for index, constraint in enumerate(constraints):
        constraint_id = _constraint_id(constraint, index)
        source_slot, source_iface = _constraint_endpoint(constraint, "source")
        target_slot, target_iface = _constraint_endpoint(constraint, "target")
        source = _find_interface(slots, source_slot, source_iface)
        target = _find_interface(slots, target_slot, target_iface)
        offset_vector = _value(constraint.get("offsetVector") or [0, 0, 0], params)
        messages: list[str] = []
        distance = None
        normal_dot = None
        if not source:
            messages.append("source interface missing")
        if not target:
            messages.append("target interface missing")
        if source and target:
            target_point = [
                float(target["position"][index]) + float(offset_vector[index])
                for index in range(3)
            ]
            distance = _distance(source["position"], target_point)
            normal_dot = _dot(source.get("normal", [0, 0, 0]), target.get("normal", [0, 0, 0]))
            if distance > 0.001:
                messages.append(f"mating points are {distance:.6f} mm apart")
            if constraint.get("alignNormal", True) and normal_dot > -0.999:
                messages.append(f"normals are not opposed enough: dot={normal_dot:.6f}")
        results.append({
            "id": constraint_id,
            "type": constraint.get("type"),
            "passed": not messages,
            "message": "ok" if not messages else "; ".join(messages),
            "from": source_slot + "." + source_iface,
            "to": target_slot + "." + target_iface,
            "drivesTransformOf": constraint.get("drivesTransformOf") or source_slot,
            "actualDistanceMm": round(distance, 6) if distance is not None else None,
            "normalDot": round(normal_dot, 6) if normal_dot is not None else None,
            "offsetVector": _round_vector(offset_vector),
        })
    for slot in slots:
        values = list(_numeric_values(slot.get("transform", {})))
        bad_values = [value for value in values if value != value or value in (float("inf"), float("-inf"))]
        results.append({
            "id": "transform-" + str(slot.get("slotId")),
            "type": "transform",
            "passed": not bad_values,
            "message": "numeric transform" if not bad_values else "transform contains invalid numeric values",
            "slotId": slot.get("slotId"),
        })
    return results


def _parameter_validation(params: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": "beam-length-positive",
            "type": "parameter",
            "passed": params["beam_length"] > 0,
            "message": "beam_length must be greater than 0",
        },
        {
            "id": "hook-length-positive",
            "type": "parameter",
            "passed": params["hook_length"] > 0,
            "message": "hook_length must be greater than 0",
        },
    ]


def _assembly_summary(params: dict[str, Any], slots: list[dict[str, Any]], validation: list[dict[str, Any]]) -> str:
    lines = [
        "RuiWare component assembly summary",
        "",
        "Parameter semantics:",
        "- beam_length is the rectangular tube beam body length.",
        "- up_offset maps to beam local Z.",
        "- front_offser maps to beam local Y.",
        "",
        "Parameters:",
    ]
    for key, value in params.items():
        lines.append("- " + str(key) + ": " + json.dumps(value, ensure_ascii=False))
    lines.extend(["", "Slots:"])
    for slot in slots:
        lines.append(
            "- "
            + str(slot.get("slotId"))
            + ": part="
            + str(slot.get("partTemplateId") or "")
            + "; params="
            + json.dumps(slot.get("parameters", {}), ensure_ascii=False)
            + "; transform="
            + json.dumps(slot.get("transform", {}), ensure_ascii=False)
        )
    lines.extend(["", "Validation:"])
    for item in validation:
        lines.append("- " + ("PASS" if item.get("passed") else "FAIL") + " " + str(item.get("id")) + ": " + str(item.get("message")))
    return "\n".join(lines)


def _build_instance(params: dict[str, Any]) -> dict[str, Any]:
    constraints = _template_constraints()
    slots = []
    for slot in _template_slots():
        slot_id = str(slot.get("slotId"))
        driven = {
            key: _value(value, params)
            for key, value in (slot.get("drivenParams") or slot.get("assemblyVariableParameters") or {}).items()
        }
        transform = _value(slot.get("transform") or {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]}, params)
        transform = {
            "position": _round_vector(transform.get("position", [0, 0, 0])),
            "rotation": _round_vector(transform.get("rotation", [0, 0, 0])),
            "scale": _round_vector(transform.get("scale", [1, 1, 1])),
        }
        slots.append({
            "slotId": slot_id,
            "slotName": slot.get("slotName") or slot.get("role"),
            "partTemplateId": slot.get("partTemplateId"),
            "partTemplateAlias": slot.get("partTemplateAlias"),
            "quantity": _quantity(slot, params),
            "parameters": driven,
            "transform": transform,
            "assets": slot.get("assets", {}),
            "resolvedInterfaces": _slot_interfaces(slot_id, params, transform),
            "derivedFromConstraints": _slot_constraint_ids(slot_id, constraints),
        })

    constraint_validation = _validate_constraints(slots, constraints, params)
    parameter_validation = _parameter_validation(params)
    validation = parameter_validation + constraint_validation
    return {
        "templateId": TEMPLATE.get("templateId"),
        "componentTemplateId": TEMPLATE.get("componentTemplateId"),
        "templateName": TEMPLATE.get("templateName"),
        "parameters": params,
        "slots": slots,
        "rules": TEMPLATE.get("rules", []),
        "constraints": constraints,
        "constraintValidation": validation,
        "assemblySummary": _assembly_summary(params, slots, validation),
    }


def _write_json(data: dict[str, Any], path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def generate(
    parameter_overrides: dict[str, Any] | None = None,
    output_path: str | Path = DEFAULT_OUTPUT,
    preview_path: str | Path = DEFAULT_PREVIEW,
    glb_path: str | Path = DEFAULT_GLB,
) -> dict[str, Any]:
    params = _resolve_parameters(parameter_overrides)
    instance = _build_instance(params)
    _write_json(instance, output_path)
    return {
        "instanceOutput": str(output_path),
        "previewOutput": str(preview_path),
        "glbOutput": str(glb_path),
        "slotCount": len(instance["slots"]),
        "parameters": params,
        "instanceData": instance,
    }
