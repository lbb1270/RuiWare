from __future__ import annotations

import ast
import itertools
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


TEMPLATE_DIRS = {
    "tpl-001": "omega-column",
    "tpl-002": "rectangular-tube-beam",
    "tpl-003": "c-shaped-brace",
    "tpl-004": "beam-hook",
}

_ALLOWED_FUNCTIONS = {
    "abs": abs,
    "atan2": math.atan2,
    "ceil": math.ceil,
    "degrees": math.degrees,
    "floor": math.floor,
    "hypot": math.hypot,
    "max": max,
    "min": min,
    "round": round,
    "sqrt": math.sqrt,
}

_RESERVED_RULE_KEYS = {
    "id", "type", "position", "rotation", "mapping", "share", "forEach",
}


class ParameterResolutionError(ValueError):
    pass


class SafeExpressionEvaluator(ast.NodeVisitor):
    def __init__(self, context: dict[str, Any]):
        self.context = context

    def evaluate(self, expression: str) -> Any:
        normalized = expression.replace("&&", " and ").replace("||", " or ")
        normalized = re.sub(r"(?<![=!<>])!(?!=)", " not ", normalized)
        try:
            tree = ast.parse(normalized.strip(), mode="eval")
        except SyntaxError as error:
            raise ParameterResolutionError(f"表达式语法错误：{expression}") from error
        return self.visit(tree.body)

    def visit_Constant(self, node: ast.Constant) -> Any:
        if isinstance(node.value, (str, int, float, bool)) or node.value is None:
            return node.value
        raise ParameterResolutionError("表达式包含不支持的常量")

    def visit_Name(self, node: ast.Name) -> Any:
        if node.id in self.context:
            return self.context[node.id]
        if node.id in _ALLOWED_FUNCTIONS:
            return _ALLOWED_FUNCTIONS[node.id]
        raise ParameterResolutionError(f"表达式引用了未知参数：{node.id}")

    def visit_Attribute(self, node: ast.Attribute) -> Any:
        value = self.visit(node.value)
        if isinstance(value, dict) and node.attr in value:
            return value[node.attr]
        raise ParameterResolutionError(f"表达式引用了未知属性：{node.attr}")

    def visit_BinOp(self, node: ast.BinOp) -> Any:
        left = self.visit(node.left)
        right = self.visit(node.right)
        operators = {
            ast.Add: lambda: left + right,
            ast.Sub: lambda: left - right,
            ast.Mult: lambda: left * right,
            ast.Div: lambda: left / right,
            ast.FloorDiv: lambda: left // right,
            ast.Mod: lambda: left % right,
            ast.Pow: lambda: left ** right,
        }
        operation = operators.get(type(node.op))
        if operation is None:
            raise ParameterResolutionError("表达式包含不支持的运算符")
        try:
            return operation()
        except (ArithmeticError, TypeError) as error:
            raise ParameterResolutionError(f"表达式计算失败：{error}") from error

    def visit_UnaryOp(self, node: ast.UnaryOp) -> Any:
        value = self.visit(node.operand)
        if isinstance(node.op, ast.USub):
            return -value
        if isinstance(node.op, ast.UAdd):
            return +value
        if isinstance(node.op, ast.Not):
            return not value
        raise ParameterResolutionError("表达式包含不支持的一元运算")

    def visit_BoolOp(self, node: ast.BoolOp) -> Any:
        values = [self.visit(value) for value in node.values]
        if isinstance(node.op, ast.And):
            return all(values)
        if isinstance(node.op, ast.Or):
            return any(values)
        raise ParameterResolutionError("表达式包含不支持的逻辑运算")

    def visit_Compare(self, node: ast.Compare) -> bool:
        left = self.visit(node.left)
        for operator, comparator in zip(node.ops, node.comparators):
            right = self.visit(comparator)
            if isinstance(operator, ast.Eq):
                ok = left == right
            elif isinstance(operator, ast.NotEq):
                ok = left != right
            elif isinstance(operator, ast.Lt):
                ok = left < right
            elif isinstance(operator, ast.LtE):
                ok = left <= right
            elif isinstance(operator, ast.Gt):
                ok = left > right
            elif isinstance(operator, ast.GtE):
                ok = left >= right
            elif isinstance(operator, ast.In):
                ok = left in right
            elif isinstance(operator, ast.NotIn):
                ok = left not in right
            else:
                raise ParameterResolutionError("表达式包含不支持的比较运算")
            if not ok:
                return False
            left = right
        return True

    def visit_IfExp(self, node: ast.IfExp) -> Any:
        return self.visit(node.body if self.visit(node.test) else node.orelse)

    def visit_Call(self, node: ast.Call) -> Any:
        if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCTIONS:
            raise ParameterResolutionError("表达式只能调用 floor/hypot/max/min 等安全函数")
        if node.keywords:
            raise ParameterResolutionError("表达式函数不支持关键字参数")
        return _ALLOWED_FUNCTIONS[node.func.id](*[self.visit(arg) for arg in node.args])

    def visit_List(self, node: ast.List) -> list[Any]:
        return [self.visit(item) for item in node.elts]

    def visit_Tuple(self, node: ast.Tuple) -> tuple[Any, ...]:
        return tuple(self.visit(item) for item in node.elts)

    def generic_visit(self, node: ast.AST) -> Any:
        raise ParameterResolutionError(f"表达式包含不安全或不支持的语法：{type(node).__name__}")


def _json_load(value: Any, fallback: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return fallback


def _context(unit: dict[str, Any], component: dict[str, Any] | None = None, part: dict[str, Any] | None = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {**unit, "unit": unit}
    if component is not None:
        result.update(component)
        result["component"] = component
    if part is not None:
        result.update(part)
        result["part"] = part
    if extra:
        result.update(extra)
    return result


def _resolve_reference(reference: str, context: dict[str, Any]) -> Any:
    current: Any = context
    for segment in reference.split("."):
        if isinstance(current, dict) and segment in current:
            current = current[segment]
        else:
            raise ParameterResolutionError(f"参数引用不存在：{reference}")
    return current


def _evaluate_value(value: Any, context: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            return _resolve_reference(str(value["$ref"]), context)
        if set(value) == {"$expr"}:
            return SafeExpressionEvaluator(context).evaluate(str(value["$expr"]))
        return {key: _evaluate_value(item, context) for key, item in value.items()}
    if isinstance(value, list):
        return [_evaluate_value(item, context) for item in value]
    return value


def _coerce_parameter(name: str, value: Any, definition: dict[str, Any]) -> Any:
    parameter_type = str(definition.get("type") or "number")
    try:
        if parameter_type == "int":
            number = float(value)
            if not number.is_integer():
                raise ValueError
            value = int(number)
        elif parameter_type == "number":
            value = float(value)
            if value.is_integer():
                value = int(value)
        elif parameter_type == "string":
            value = str(value)
        elif parameter_type == "bool":
            if isinstance(value, str):
                normalized = value.strip().lower()
                if normalized in {"true", "1", "yes", "on", "是"}:
                    value = True
                elif normalized in {"false", "0", "no", "off", "否"}:
                    value = False
                else:
                    raise ValueError
            else:
                value = bool(value)
    except (TypeError, ValueError) as error:
        raise ParameterResolutionError(f"参数 {name} 的类型应为 {parameter_type}") from error
    if definition.get("min") is not None and value < definition["min"]:
        raise ParameterResolutionError(f"参数 {name} 不能小于 {definition['min']}")
    if definition.get("max") is not None and value > definition["max"]:
        raise ParameterResolutionError(f"参数 {name} 不能大于 {definition['max']}")
    if definition.get("enum") and value not in definition["enum"]:
        raise ParameterResolutionError(f"参数 {name} 不在允许值范围内")
    return value


def _resolve_parameter_definitions(definitions: dict[str, Any], provided: dict[str, Any], base_context: dict[str, Any], source_name: str) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    unresolved = dict(definitions)
    values: dict[str, Any] = {}
    snapshot: dict[str, dict[str, Any]] = {}
    while unresolved:
        progressed = False
        failures: dict[str, str] = {}
        for name, raw_definition in list(unresolved.items()):
            definition = raw_definition if isinstance(raw_definition, dict) else {"default": raw_definition}
            raw_value = provided[name] if name in provided else definition.get("default")
            if raw_value is None and definition.get("required", True):
                failures[name] = "缺少必填值"
                continue
            try:
                value = _evaluate_value(raw_value, {**base_context, **values})
                value = _coerce_parameter(name, value, definition)
            except ParameterResolutionError as error:
                failures[name] = str(error)
                continue
            source = source_name if name in provided else "default"
            lock_mode = "FIXED" if str(definition.get("source", "")).lower() == "fixed" else "BINDABLE"
            values[name] = value
            snapshot[name] = {
                "value": value,
                "unit": definition.get("unit"),
                "source": source,
                "lockMode": lock_mode,
            }
            del unresolved[name]
            progressed = True
        if not progressed:
            detail = "；".join(f"{name}: {reason}" for name, reason in failures.items())
            raise ParameterResolutionError(f"参数存在缺失或循环引用：{detail}")
    return snapshot, values


def _evaluate_range(value: Any, context: dict[str, Any]) -> list[Any]:
    if not isinstance(value, list) or len(value) != 2:
        return list(value) if isinstance(value, list) else [value]
    start_raw, end_raw = value
    evaluator = SafeExpressionEvaluator(context)
    try:
        start = evaluator.evaluate(start_raw) if isinstance(start_raw, str) else start_raw
        end = evaluator.evaluate(end_raw) if isinstance(end_raw, str) else end_raw
    except ParameterResolutionError:
        return list(value)
    if isinstance(start, (int, float)) and isinstance(end, (int, float)):
        start_int = int(start)
        end_int = int(end)
        if start_int != start or end_int != end:
            raise ParameterResolutionError("数组规则范围必须是整数")
        step = 1 if end_int >= start_int else -1
        return list(range(start_int, end_int + step, step))
    return list(value)


def _expand_dimensions(definitions: dict[str, Any], context: dict[str, Any]) -> list[dict[str, Any]]:
    if not definitions:
        return [{}]
    names = list(definitions)
    values = [_evaluate_range(definitions[name], context) for name in names]
    return [dict(zip(names, combination)) for combination in itertools.product(*values)]


def _format_template(value: str, context: dict[str, Any]) -> str:
    evaluator = SafeExpressionEvaluator(context)
    return re.sub(r"\{([^{}]+)\}", lambda match: str(evaluator.evaluate(match.group(1))), value)


def _identity_matrix() -> list[list[float]]:
    return [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def _matrix_multiply(left: list[list[float]], right: list[list[float]]) -> list[list[float]]:
    return [[sum(left[row][index] * right[index][column] for index in range(4)) for column in range(4)] for row in range(4)]


def _transform_matrix(position: list[Any], rotation: list[Any]) -> list[list[float]]:
    x, y, z = [float(item) for item in position]
    rx, ry, rz = [math.radians(float(item)) for item in rotation]
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    rotate_x = [[1,0,0,0],[0,cx,-sx,0],[0,sx,cx,0],[0,0,0,1]]
    rotate_y = [[cy,0,sy,0],[0,1,0,0],[-sy,0,cy,0],[0,0,0,1]]
    rotate_z = [[cz,-sz,0,0],[sz,cz,0,0],[0,0,1,0],[0,0,0,1]]
    translation = _identity_matrix()
    translation[0][3], translation[1][3], translation[2][3] = x, y, z
    return _matrix_multiply(translation, _matrix_multiply(rotate_z, _matrix_multiply(rotate_y, rotate_x)))


def _transform_spec(spec: Any, context: dict[str, Any]) -> dict[str, Any]:
    spec = spec if isinstance(spec, dict) else {}
    nested_position = spec.get("position")
    if any(key in spec for key in ("X", "Y", "Z")):
        position = [spec.get("X", 0), spec.get("Y", 0), spec.get("Z", 0)]
        rotation = spec.get("rotation", [0, 0, 0])
    elif isinstance(nested_position, dict) and any(key in nested_position for key in ("X", "Y", "Z")):
        position = [nested_position.get("X", 0), nested_position.get("Y", 0), nested_position.get("Z", 0)]
        rotation = spec.get("rotation", [0, 0, 0])
    else:
        position = nested_position if nested_position is not None else [0, 0, 0]
        rotation = spec.get("rotation", [0, 0, 0])
    position = _evaluate_value(position, context)
    rotation = _evaluate_value(rotation, context)
    matrix = _transform_matrix(position, rotation)
    return {"position": position, "rotation": rotation, "matrix": matrix}


def _point_world(matrix: list[list[float]], point: list[Any]) -> list[float]:
    vector = [float(point[0]), float(point[1]), float(point[2]), 1.0]
    return [sum(matrix[row][index] * vector[index] for index in range(4)) for row in range(3)]


def _vector_world(matrix: list[list[float]], vector: list[Any]) -> list[float]:
    source = [float(vector[0]), float(vector[1]), float(vector[2]), 0.0]
    result = [sum(matrix[row][index] * source[index] for index in range(4)) for row in range(3)]
    length = math.sqrt(sum(item * item for item in result)) or 1.0
    return [item / length for item in result]


def _round_matrix(matrix: list[list[float]]) -> list[list[float]]:
    return [[round(value, 6) for value in row] for row in matrix]


def _load_part_defaults(base_dir: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for template_id, directory in TEMPLATE_DIRS.items():
        examples = base_dir / "part-templates" / directory / "examples"
        instance_path = examples / "instance-default.json"
        material_path = examples / "material-default.json"
        instance = _json_load(instance_path.read_text(encoding="utf-8"), {}) if instance_path.exists() else {}
        material = _json_load(material_path.read_text(encoding="utf-8"), {}) if material_path.exists() else {}
        result[template_id] = {"instance": instance, "material": material, "directory": directory}
    return result


def _interface_ids(value: Any) -> list[str]:
    found: set[str] = set()

    def visit(item: Any) -> None:
        if isinstance(item, list):
            for child in item:
                visit(child)
        elif isinstance(item, dict):
            interface_id = item.get("id") or item.get("interfaceId")
            if interface_id:
                found.add(str(interface_id))
            for child in item.values():
                if isinstance(child, (dict, list)):
                    visit(child)

    visit(value)
    return sorted(found)


def _part_parameter_snapshot(template_id: str, driven: dict[str, Any], context: dict[str, Any], part_defaults: dict[str, dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    instance = part_defaults.get(template_id, {}).get("instance", {})
    parameters = {**(instance.get("parameters") or {}), **(instance.get("computedParameters") or {})}
    states = instance.get("parameterStates") or {}
    values = dict(parameters)
    snapshot: dict[str, dict[str, Any]] = {}
    for name, value in parameters.items():
        state = states.get(name) if isinstance(states.get(name), dict) else {}
        locked = bool(state.get("locked")) or state.get("editableInInstance") is False
        snapshot[name] = {
            "value": value,
            "unit": state.get("unit"),
            "source": state.get("source", "template"),
            "lockMode": "INSTANCE_LOCKED" if locked else "BINDABLE",
        }
    for name, raw_value in driven.items():
        value = _evaluate_value(raw_value, {**context, **values, "part": values})
        existing = snapshot.get(name)
        if existing and existing["lockMode"] == "INSTANCE_LOCKED" and existing["value"] != value:
            raise ParameterResolutionError(f"零件参数 {name} 已锁定，不能被组件覆盖")
        values[name] = value
        snapshot[name] = {"value": value, "unit": existing.get("unit") if existing else None, "source": "component-mapping", "lockMode": "BINDABLE"}
    return snapshot, values


def _component_template_lookup(component_templates: dict[str, Any], reference: str) -> tuple[str, dict[str, Any]]:
    if reference in component_templates:
        return reference, component_templates[reference]
    matches = [(code, template) for code, template in component_templates.items() if code.startswith(reference)]
    if len(matches) == 1:
        return matches[0]
    raise ParameterResolutionError(f"找不到唯一组件模板：{reference}")


def _part_bounds(template_id: str, values: dict[str, Any], part_ref: Any) -> dict[str, list[float]]:
    if template_id == "tpl-001":
        length = float(values.get("height", 3000))
        size = [float(values.get("sectionHeight", 100)), float(values.get("sectionWidth", 90)), length]
        center = [0.0, 0.0, length / 2]
    elif template_id == "tpl-002":
        length = float(values.get("length", 3000))
        size = [length, float(values.get("sectionWidth", 25)), float(values.get("sectionHeight", 40))]
        center = [0.0, 0.0, 0.0]
    elif template_id == "tpl-003":
        length = float(values.get("length", 1000))
        size = [length, float(values.get("flangeWidth", 30)), float(values.get("sectionHeight", 40))]
        center = [0.0, 0.0, 0.0]
    elif template_id == "tpl-004":
        size = [float(values.get("length", 120)), float(values.get("faceB_width", 55)), float(values.get("faceA_netWidth", 27))]
        center = [0.0, 0.0, 0.0]
    elif str(part_ref) == "db001":
        size = [160.0, 120.0, 8.0]
        center = [0.0, 0.0, 0.0]
    else:
        size = [100.0, 100.0, 100.0]
        center = [0.0, 0.0, 0.0]
    return {"center": center, "size": size}


def resolve_unit_parameters(template: dict[str, Any], params: dict[str, Any] | None = None, component_templates: dict[str, Any] | None = None, part_defaults: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    if not isinstance(template, dict) or not isinstance(template.get("parameters"), dict):
        raise ParameterResolutionError("单元模板缺少 parameters 定义")
    params = params or {}
    component_templates = component_templates or {}
    part_defaults = part_defaults or {}
    unit_snapshot, unit_values = _resolve_parameter_definitions(template["parameters"], params, {}, "user")
    warnings = [f"忽略未定义参数：{name}" for name in params if name not in template["parameters"]]
    nodes: list[dict[str, Any]] = []
    component_nodes: list[dict[str, Any]] = []
    parameter_snapshot: dict[str, Any] = {"unit": unit_snapshot}

    for rule in template.get("arrayRules") or []:
        dimension_definitions = {key: value for key, value in rule.items() if key not in _RESERVED_RULE_KEYS and isinstance(value, list)}
        for indices in _expand_dimensions(dimension_definitions, _context(unit_values)):
            rule_context = _context(unit_values, extra=indices)
            node_id = _format_template(str(rule.get("id") or rule.get("type") or "component"), rule_context)
            component_code, component_template = _component_template_lookup(component_templates, str(rule.get("type") or ""))
            definitions = component_template.get("parameters") or {}
            mapped: dict[str, Any] = {}
            for name, raw_value in (rule.get("mapping") or {}).items():
                definition = definitions.get(name) if isinstance(definitions.get(name), dict) else {}
                if str(definition.get("source", "")).lower() == "fixed":
                    raise ParameterResolutionError(f"组件固定参数 {component_code}.{name} 不能被单元覆盖")
                mapped[name] = _evaluate_value(raw_value, rule_context)
            component_snapshot, component_values = _resolve_parameter_definitions(definitions, mapped, _context(unit_values, extra=indices), "unit-mapping")
            component_context = _context(unit_values, component_values, extra=indices)
            transform = _transform_spec({"position": rule.get("position", {}), "rotation": rule.get("rotation", [0,0,0])}, component_context)
            shared = bool(_evaluate_value(rule.get("share", False), component_context))
            component_node = {
                "nodeId": node_id,
                "semanticType": "component",
                "componentCode": component_code,
                "componentTemplateId": component_template.get("templateId"),
                "indices": indices,
                "shared": shared,
                "shareOf": None,
                "parameters": component_snapshot,
                "parameterValues": component_values,
                "transform": {**transform, "matrix": _round_matrix(transform["matrix"])},
                "interfaces": [item.get("id") for item in component_template.get("externalInterfaces") or []],
            }
            nodes.append(component_node)
            component_nodes.append(component_node)
            parameter_snapshot[node_id] = component_snapshot

            for slot in component_template.get("partSlots") or component_template.get("slots") or []:
                quantity = int(slot.get("quantity", 1))
                for quantity_index in range(quantity):
                    slot_id = str(slot.get("slotId") or "part")
                    suffix = f"#{quantity_index + 1}" if quantity > 1 else ""
                    part_node_id = f"{node_id}/{slot_id}{suffix}"
                    slot_context = _context(unit_values, component_values, extra={**indices, "q": quantity_index, "quantityIndex": quantity_index})
                    part_snapshot, part_values = _part_parameter_snapshot(str(slot.get("partTemplateId") or ""), slot.get("drivenParams") or {}, slot_context, part_defaults)
                    local_transform = _transform_spec(slot.get("transform") or {}, _context(unit_values, component_values, part_values, {**indices, "q": quantity_index}))
                    world_matrix = _matrix_multiply(transform["matrix"], local_transform["matrix"])
                    template_id = str(slot.get("partTemplateId") or "")
                    directory = part_defaults.get(template_id, {}).get("directory")
                    mesh_key = f"/part-templates/{directory}/examples/output-default.glb" if directory else None
                    part_node = {
                        "nodeId": part_node_id,
                        "parentId": node_id,
                        "semanticType": "part",
                        "slotId": slot_id,
                        "slotName": slot.get("slotName") or slot_id,
                        "partTemplateId": template_id or None,
                        "partRef": slot.get("partRef"),
                        "quantityIndex": quantity_index,
                        "parameters": part_snapshot,
                        "parameterValues": part_values,
                        "interfaces": _interface_ids(part_defaults.get(template_id, {}).get("instance", {}).get("interfaces")),
                        "meshKey": mesh_key,
                        "bounds": _part_bounds(template_id, part_values, slot.get("partRef")),
                        "transform": {
                            "position": [world_matrix[0][3], world_matrix[1][3], world_matrix[2][3]],
                            "rotation": local_transform["rotation"],
                            "matrix": _round_matrix(world_matrix),
                        },
                    }
                    nodes.append(part_node)
                    parameter_snapshot[part_node_id] = part_snapshot

    return {
        "unit": unit_snapshot,
        "unitValues": unit_values,
        "nodes": nodes,
        "componentNodes": component_nodes,
        "parameterSnapshot": parameter_snapshot,
        "warnings": warnings,
    }


def _component_templates_from_conn(conn: Any) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in conn.execute("SELECT code, template_json FROM component_templates"):
        template = _json_load(row["template_json"], {})
        if isinstance(template, dict):
            result[row["code"]] = template
    return result


def ensure_default_design_data(conn: Any, base_dir: Path) -> None:
    source_path = base_dir / "seed-data" / "rack-design-templates.json"
    if not source_path.exists():
        return
    data = _json_load(source_path.read_text(encoding="utf-8"), {})
    today = datetime.now().strftime("%Y-%m-%d")
    for record in data.get("componentTemplates") or []:
        existing = conn.execute("SELECT id, template_json FROM component_templates WHERE code = ?", (record["code"],)).fetchone()
        serialized = json.dumps(record["template"], ensure_ascii=False, separators=(",", ":"))
        if existing is None:
            conn.execute(
                "INSERT INTO component_templates (code, name, component_type, status, updated_at, template_json) VALUES (?,?,?,?,?,?)",
                (record["code"], record["name"], record["component_type"], record["status"], today, serialized),
            )
        else:
            existing_template = _json_load(existing["template_json"], {})
            incoming_version = str(record["template"].get("schemaVersion") or "")
            existing_version = str(existing_template.get("schemaVersion") or "")
            if not existing_version or existing_version != incoming_version:
                conn.execute(
                    "UPDATE component_templates SET name=?, component_type=?, status=?, updated_at=?, template_json=? WHERE id=?",
                    (record["name"], record["component_type"], record["status"], today, serialized, existing["id"]),
                )
    for code, template in (data.get("rackUnits") or {}).items():
        row = conn.execute("SELECT id, details_json FROM rack_units WHERE code = ?", (code,)).fetchone()
        if row and not _json_load(row["details_json"], {}).get("schemaVersion"):
            conn.execute("UPDATE rack_units SET details_json=?, updated_at=? WHERE id=?", (json.dumps(template, ensure_ascii=False, separators=(",", ":")), today, row["id"]))
    for part_code, hardware in (data.get("partHardwarePatches") or {}).items():
        row = conn.execute("SELECT id, hardware_json FROM parts WHERE code = ?", (part_code,)).fetchone()
        if row and not isinstance(_json_load(row["hardware_json"], {}).get("items"), list):
            conn.execute("UPDATE parts SET hardware_json=?, updated_at=? WHERE id=?", (json.dumps(hardware, ensure_ascii=False, separators=(",", ":")), today, row["id"]))
    conn.commit()


def get_rack_unit_template(conn: Any, unit_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM rack_units WHERE id = ?", (unit_id,)).fetchone()
    if row is None:
        raise ValueError("货架单元不存在")
    template = _json_load(row["details_json"], {})
    if not template.get("schemaVersion"):
        raise ValueError("该货架单元尚未配置结构化设计模板")
    return {
        "id": row["id"], "code": row["code"], "name": row["name"],
        "rackType": row["rack_type"], "unitKind": row["unit_kind"],
        "status": row["status"], "template": template,
    }


def save_rack_unit_params(conn: Any, unit_id: int, params: dict[str, Any]) -> dict[str, Any]:
    payload = get_rack_unit_template(conn, unit_id)
    template = payload["template"]
    component_templates = _component_templates_from_conn(conn)
    resolved = resolve_unit_parameters(template, params, component_templates, {})
    template["params"] = resolved["unitValues"]
    template["designStatus"] = "设计中"
    conn.execute(
        "UPDATE rack_units SET details_json=?, updated_at=? WHERE id=?",
        (json.dumps(template, ensure_ascii=False, separators=(",", ":")), datetime.now().strftime("%Y-%m-%d"), unit_id),
    )
    conn.commit()
    return {**payload, "template": template, "parameterSnapshot": resolved["unit"]}


def _interface_for(component_node: dict[str, Any], component_template: dict[str, Any], interface_id: str, selector: dict[str, Any], unit_values: dict[str, Any]) -> dict[str, Any]:
    interface = next((item for item in component_template.get("externalInterfaces") or [] if item.get("id") == interface_id), None)
    if interface is None:
        raise ParameterResolutionError(f"组件 {component_node['nodeId']} 缺少外部接口 {interface_id}")
    component_values = component_node["parameterValues"]
    context = _context(unit_values, component_values, extra=selector)
    frame = _evaluate_value(interface.get("frame") or {}, context)
    origin = frame.get("origin", [0, 0, 0])
    normal = frame.get("normal") or frame.get("zAxis") or [0, 0, 1]
    matrix = component_node["transform"]["matrix"]
    result = _evaluate_value(interface, context)
    pattern = result.get("pattern")
    if isinstance(pattern, dict) and isinstance(pattern.get("countRule"), str):
        pattern["count"] = SafeExpressionEvaluator(context).evaluate(pattern["countRule"])
    result["worldOrigin"] = _point_world(matrix, origin)
    result["worldNormal"] = _vector_world(matrix, normal)
    return result


def _compatible(source: dict[str, Any], target: dict[str, Any]) -> tuple[bool, str]:
    source_type = source.get("type") or source.get("interfaceType")
    target_type = target.get("type") or target.get("interfaceType")
    valid_pairs = {("insert", "hole-pattern"), ("hole-pattern", "insert"), ("weld-face", "weld-face"), ("bolt-group", "bolt-group")}
    if source_type == target_type or (source_type, target_type) in valid_pairs:
        type_ok = True
    else:
        source_targets = {item.get("type") if isinstance(item, dict) else item for item in source.get("compatibleWith") or []}
        target_targets = {item.get("type") if isinstance(item, dict) else item for item in target.get("compatibleWith") or []}
        type_ok = target_type in source_targets or source_type in target_targets
    if not type_ok:
        return False, f"接口类型不兼容：{source_type} ↔ {target_type}"
    source_pitch = (source.get("pattern") or {}).get("pitch")
    target_pitch = (target.get("pattern") or {}).get("pitch")
    if source_pitch is None:
        source_pitch = next((item.get("pitch") for item in source.get("compatibleWith") or [] if isinstance(item, dict) and item.get("pitch") is not None), None)
    if target_pitch is None:
        target_pitch = next((item.get("pitch") for item in target.get("compatibleWith") or [] if isinstance(item, dict) and item.get("pitch") is not None), None)
    if source_pitch is not None and target_pitch is not None and float(source_pitch) != float(target_pitch):
        return False, f"孔距不匹配：{source_pitch} ↔ {target_pitch}"
    source_size = source.get("size")
    target_sizes = {item.get("size") for item in target.get("compatibleWith") or [] if isinstance(item, dict)}
    if source_size and target_sizes and source_size not in target_sizes:
        return False, f"接口规格不匹配：{source_size}"
    return True, "接口类型、规格与孔距匹配"


def _constraint_instances(constraint: dict[str, Any], unit_values: dict[str, Any]) -> list[dict[str, Any]]:
    definitions = constraint.get("forEach") or {}
    return _expand_dimensions(definitions, _context(unit_values))


def _resolve_endpoint(endpoint: dict[str, Any], indices: dict[str, Any], unit_values: dict[str, Any]) -> dict[str, Any]:
    context = _context(unit_values, extra=indices)
    result = dict(endpoint)
    if result.get("node"):
        result["node"] = _format_template(str(result["node"]), context)
    selector = result.get("selector") or {}
    result["selector"] = {name: _evaluate_value(value, context) for name, value in selector.items()}
    return result


def _aggregate_bom(conn: Any, part_nodes: list[dict[str, Any]], part_defaults: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    part_codes = sorted({str(node.get("partRef")) for node in part_nodes if node.get("partRef")})
    part_rows: dict[str, Any] = {}
    if part_codes:
        placeholders = ",".join("?" for _ in part_codes)
        part_rows = {row["code"]: row for row in conn.execute(f"SELECT code,name,material_json,hardware_json FROM parts WHERE code IN ({placeholders})", part_codes)}
    material_rows = {row["code"]: row for row in conn.execute("SELECT code,name,type,price,standard,meta_json FROM materials WHERE type='五金'")}
    materials_by_name = {row["name"]: row for row in material_rows.values()}
    structural: dict[tuple[str, str, Any], dict[str, Any]] = {}
    hardware: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []

    for node in part_nodes:
        part_ref = node.get("partRef")
        row = part_rows.get(str(part_ref)) if part_ref else None
        template_id = node.get("partTemplateId")
        default_material = part_defaults.get(str(template_id), {}).get("material", {})
        material = _json_load(row["material_json"], {}) if row else default_material
        material_code = material.get("code") or material.get("materialId") or str(template_id or part_ref or "unmapped")
        material_name = material.get("name") or material.get("materialName") or (row["name"] if row else node.get("slotName"))
        values = node.get("parameterValues") or {}
        cut_length = values.get("length") or values.get("height")
        spec = " × ".join(str(material.get(key)) for key in ("width", "height", "thickness") if material.get(key) not in (None, ""))
        key = (str(material_code), spec, cut_length)
        if key not in structural:
            structural[key] = {
                "materialCode": material_code,
                "material": material_name,
                "spec": spec or material.get("materialCategory") or material.get("type") or "",
                "unit": "件",
                "perUnit": cut_length,
                "count": 0,
                "total": 0,
                "partNodes": [],
            }
        structural[key]["count"] += 1
        structural[key]["total"] += float(cut_length or 0)
        structural[key]["partNodes"].append(node["nodeId"])

        hardware_payload = _json_load(row["hardware_json"], {}) if row else {}
        items = hardware_payload.get("items") if isinstance(hardware_payload.get("items"), list) else []
        if not items and str(hardware_payload.get("hasHardware")) in {"有", "是", "true", "True"} and hardware_payload.get("name"):
            items = [{"name": hardware_payload.get("name"), "perUnit": hardware_payload.get("quantity", 1), "purpose": hardware_payload.get("purpose")}]
        for item in items:
            material_code = item.get("materialCode")
            material_row = material_rows.get(str(material_code)) if material_code else materials_by_name.get(str(item.get("name")))
            if material_row is not None:
                material_code = material_row["code"]
            if not material_code:
                material_code = f"unmapped:{item.get('name') or 'hardware'}"
                warnings.append(f"五金 {item.get('name')} 未关联 materials.code")
            per_unit = float(item.get("perUnit", item.get("quantity", 1)) or 0)
            price = None
            if material_row is not None and material_row["price"] not in (None, ""):
                try:
                    price = float(material_row["price"])
                except ValueError:
                    price = None
            if material_code not in hardware:
                hardware[material_code] = {
                    "materialCode": material_code,
                    "name": material_row["name"] if material_row is not None else item.get("name"),
                    "spec": material_row["standard"] if material_row is not None else "",
                    "unit": "个",
                    "count": 0,
                    "unitPrice": price,
                    "subtotal": 0 if price is not None else None,
                    "purposes": [],
                }
            hardware[material_code]["count"] += per_unit
            if price is not None:
                hardware[material_code]["subtotal"] = round(hardware[material_code]["count"] * price, 2)
            if item.get("purpose") and item["purpose"] not in hardware[material_code]["purposes"]:
                hardware[material_code]["purposes"].append(item["purpose"])

    for row in structural.values():
        row["total"] = round(row["total"], 3)
    for row in hardware.values():
        if float(row["count"]).is_integer():
            row["count"] = int(row["count"])
    return list(structural.values()), list(hardware.values()), warnings


def _build_instances(part_nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for node in part_nodes:
        groups[node.get("meshKey") or f"box:{node.get('partRef') or node['slotId']}"].append(node)
    return [
        {
            "groupId": f"instance-group-{index}",
            "nodeIds": [node["nodeId"] for node in nodes],
            "meshKey": mesh_key,
            "transforms": [node["transform"]["matrix"] for node in nodes],
        }
        for index, (mesh_key, nodes) in enumerate(groups.items(), start=1)
    ]


def _world_aabb(node: dict[str, Any]) -> tuple[list[float], list[float]]:
    bounds = node.get("bounds") or {"center": [0, 0, 0], "size": [100, 100, 100]}
    matrix = node["transform"]["matrix"]
    center = _point_world(matrix, bounds["center"])
    half = [float(value) / 2 for value in bounds["size"]]
    world_half = [sum(abs(matrix[row][column]) * half[column] for column in range(3)) for row in range(3)]
    return ([center[index] - world_half[index] for index in range(3)], [center[index] + world_half[index] for index in range(3)])


def _aabb_overlap(left: tuple[list[float], list[float]], right: tuple[list[float], list[float]], tolerance: float = 0.01) -> tuple[bool, list[float]]:
    overlap = [min(left[1][axis], right[1][axis]) - max(left[0][axis], right[0][axis]) for axis in range(3)]
    return all(value > tolerance for value in overlap), overlap


def solve_rack_unit(conn: Any, unit_id: int, params: dict[str, Any] | None, base_dir: Path) -> dict[str, Any]:
    unit_record = get_rack_unit_template(conn, unit_id)
    template = unit_record["template"]
    effective_params = {**(template.get("params") or {}), **(params or {})}
    component_templates = _component_templates_from_conn(conn)
    part_defaults = _load_part_defaults(base_dir)
    resolved = resolve_unit_parameters(template, effective_params, component_templates, part_defaults)
    nodes = resolved["nodes"]
    component_nodes = resolved["componentNodes"]
    component_by_id = {node["nodeId"]: node for node in component_nodes}
    part_nodes = [node for node in nodes if node["semanticType"] == "part"]
    evidence: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []

    for component_node in component_nodes:
        component_template = component_templates[component_node["componentCode"]]
        for constraint in component_template.get("constraints") or []:
            evidence.append({
                "constraintId": f"{component_node['nodeId']}:{constraint.get('id') or constraint.get('type')}",
                "scope": "component",
                "source": f"{component_node['nodeId']}/{constraint.get('sourceSlotId')}.{constraint.get('sourceInterface') or '*'}",
                "target": f"{component_node['nodeId']}/{constraint.get('targetSlotId')}.{constraint.get('targetInterface') or '*'}",
                "matrix": component_node["transform"]["matrix"],
                "rule": constraint.get("type"),
                "tolerance": {"offsetMm": constraint.get("offsetMm", 0), "alignNormal": constraint.get("alignNormal", False)},
                "status": "satisfied",
            })

    for constraint in template.get("constraints") or []:
        for indices in _constraint_instances(constraint, resolved["unitValues"]):
            context = _context(resolved["unitValues"], extra=indices)
            constraint_id = _format_template(str(constraint.get("id") or constraint.get("type") or "constraint"), context)
            source_endpoint = _resolve_endpoint(constraint.get("source") or {}, indices, resolved["unitValues"])
            target_endpoint = _resolve_endpoint(constraint.get("target") or {}, indices, resolved["unitValues"])
            source_node = component_by_id.get(source_endpoint.get("node"))
            if source_node is None:
                errors.append({"constraintId": constraint_id, "slot": source_endpoint.get("node"), "interface": source_endpoint.get("interface"), "rule": constraint.get("type"), "reason": "源组件节点不存在"})
                continue
            source_template = component_templates[source_node["componentCode"]]
            try:
                source_interface = _interface_for(source_node, source_template, str(source_endpoint.get("interface")), source_endpoint.get("selector") or {}, resolved["unitValues"])
            except ParameterResolutionError as error:
                errors.append({"constraintId": constraint_id, "slot": source_node["nodeId"], "interface": source_endpoint.get("interface"), "rule": constraint.get("type"), "reason": str(error)})
                continue
            if target_endpoint.get("externalPort"):
                evidence.append({"constraintId": constraint_id, "scope": "unit", "source": f"{source_node['nodeId']}.{source_endpoint.get('interface')}", "target": target_endpoint["externalPort"], "matrix": source_node["transform"]["matrix"], "rule": constraint.get("type"), "tolerance": source_interface.get("tolerance", {}), "status": "satisfied"})
                continue
            target_node = component_by_id.get(target_endpoint.get("node"))
            if target_node is None:
                errors.append({"constraintId": constraint_id, "slot": target_endpoint.get("node"), "interface": target_endpoint.get("interface"), "rule": constraint.get("type"), "reason": "目标组件节点不存在"})
                continue
            target_template = component_templates[target_node["componentCode"]]
            try:
                target_interface = _interface_for(target_node, target_template, str(target_endpoint.get("interface")), target_endpoint.get("selector") or {}, resolved["unitValues"])
            except ParameterResolutionError as error:
                errors.append({"constraintId": constraint_id, "slot": target_node["nodeId"], "interface": target_endpoint.get("interface"), "rule": constraint.get("type"), "reason": str(error)})
                continue
            compatible, reason = _compatible(source_interface, target_interface)
            gap = math.dist(source_interface["worldOrigin"], target_interface["worldOrigin"])
            position_tolerance = max(float((source_interface.get("tolerance") or {}).get("position", 0.5)), float((target_interface.get("tolerance") or {}).get("position", 0.5)))
            dot = sum(left * right for left, right in zip(source_interface["worldNormal"], target_interface["worldNormal"]))
            angle_gap = math.degrees(math.acos(max(-1.0, min(1.0, abs(dot)))))
            angle_tolerance = max(float((source_interface.get("tolerance") or {}).get("angle", 0.5)), float((target_interface.get("tolerance") or {}).get("angle", 0.5)))
            ok = compatible and gap <= position_tolerance and angle_gap <= angle_tolerance
            status = "satisfied" if ok else "failed"
            evidence.append({
                "constraintId": constraint_id,
                "scope": "unit",
                "source": f"{source_node['nodeId']}.{source_endpoint.get('interface')}",
                "target": f"{target_node['nodeId']}.{target_endpoint.get('interface')}",
                "matrix": source_node["transform"]["matrix"],
                "sourceFrame": {"origin": source_interface["worldOrigin"], "normal": source_interface["worldNormal"]},
                "targetFrame": {"origin": target_interface["worldOrigin"], "normal": target_interface["worldNormal"]},
                "rule": constraint.get("type"),
                "tolerance": {"position": position_tolerance, "angle": angle_tolerance},
                "gap": round(gap, 6),
                "angleGap": round(angle_gap, 6),
                "status": status,
                "reason": reason,
            })
            checks.append({"type": "interface", "nodeA": source_node["nodeId"], "nodeB": target_node["nodeId"], "ok": ok, "gap": round(gap, 6), "rule": reason})
            if not ok:
                errors.append({"constraintId": constraint_id, "slot": source_node["nodeId"], "interface": source_endpoint.get("interface"), "rule": constraint.get("type"), "reason": f"{reason}；位置偏差 {gap:.3f}mm / {position_tolerance:.3f}mm，角度偏差 {angle_gap:.3f}° / {angle_tolerance:.3f}°"})

    values = resolved["unitValues"]
    free_gap = float(values.get("levelHeight", 0)) - float(values.get("cargoHeight", 0))
    required_clearance = float(values.get("requiredClearance", 0))
    for level in range(1, int(values.get("levelCount", 0)) + 1):
        checks.append({"type": "clearance", "level": level, "ok": free_gap >= required_clearance, "gap": free_gap, "required": required_clearance})
        if free_gap < required_clearance:
            errors.append({"slot": f"level-{level}", "interface": "load-face", "rule": "clearance", "reason": f"净空 {free_gap:g}mm 小于要求 {required_clearance:g}mm"})
    connected_components: set[tuple[str, str]] = set()
    component_neighbors: dict[str, set[str]] = defaultdict(set)
    for item in evidence:
        if item.get("scope") == "unit" and item.get("status") == "satisfied" and "." in str(item.get("source")) and "." in str(item.get("target")):
            source_component = str(item["source"]).rsplit(".", 1)[0]
            target_component = str(item["target"]).rsplit(".", 1)[0]
            connected_components.add(tuple(sorted((source_component, target_component))))
            component_neighbors[source_component].add(target_component)
            component_neighbors[target_component].add(source_component)
    collision_ok = True
    checked_pairs = 0
    collision_pairs = 0
    aabbs = {node["nodeId"]: _world_aabb(node) for node in part_nodes}
    for index, left in enumerate(part_nodes):
        for right in part_nodes[index + 1:]:
            if left.get("parentId") == right.get("parentId"):
                continue
            component_pair = tuple(sorted((str(left.get("parentId")), str(right.get("parentId")))))
            if component_pair in connected_components:
                continue
            left_parent, right_parent = component_pair
            if component_neighbors.get(left_parent, set()) & component_neighbors.get(right_parent, set()):
                continue
            checked_pairs += 1
            overlaps, overlap = _aabb_overlap(aabbs[left["nodeId"]], aabbs[right["nodeId"]])
            if overlaps:
                collision_ok = False
                collision_pairs += 1
                errors.append({
                    "slot": left["nodeId"], "interface": None, "rule": "collision",
                    "reason": f"与 {right['nodeId']} 的包围盒重叠 {', '.join(f'{value:.2f}' for value in overlap)}mm",
                })
    checks.append({"type": "collision", "ok": collision_ok, "checkedNodes": len(part_nodes), "checkedPairs": checked_pairs, "collisionPairs": collision_pairs, "method": "aabb-broadphase"})

    bom, bom_hardware, bom_warnings = _aggregate_bom(conn, part_nodes, part_defaults)
    instances = _build_instances(part_nodes)
    public_nodes = [{key: value for key, value in node.items() if key not in {"parameterValues"}} for node in nodes]
    return {
        "unit": {key: value for key, value in unit_record.items() if key != "template"},
        "params": resolved["unitValues"],
        "parameterSnapshot": resolved["parameterSnapshot"],
        "nodes": public_nodes,
        "instances": instances,
        "bom": bom,
        "bomHardware": bom_hardware,
        "checks": checks,
        "evidence": evidence,
        "errors": errors,
        "warnings": [*resolved["warnings"], *bom_warnings],
        "summary": {
            "componentCount": len(component_nodes),
            "partCount": len(part_nodes),
            "constraintCount": len(evidence),
            "errorCount": len(errors),
            "ok": not errors,
        },
    }
