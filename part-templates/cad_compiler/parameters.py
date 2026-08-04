from __future__ import annotations

import math
from typing import Any

from .errors import fail
from .expressions import evaluate, expression_references


PARAMETER_TYPES = {
    "number": (int, float),
    "integer": (int,),
    "string": (str,),
    "boolean": (bool,),
    "enum": (str, int, float, bool),
}
DOCUMENT_IMPACTS = {
    "geometry": "geometry",
    "interfaces": "interfaces",
    "validation": "validation",
}


def _type_matches(value: Any, parameter_type: str) -> bool:
    expected = PARAMETER_TYPES[parameter_type]
    if parameter_type in {"number", "integer"} and isinstance(value, bool):
        return False
    return isinstance(value, expected)


def _validate_value(name: str, value: Any, definition: dict[str, Any]) -> None:
    parameter_type = definition["type"]
    if not _type_matches(value, parameter_type):
        raise fail(
            "PARAMETER_TYPE_MISMATCH",
            f"参数 {name} 类型错误，应为 {parameter_type}",
            parameter=name,
            expected=parameter_type,
        )
    if isinstance(value, float) and not math.isfinite(value):
        raise fail("PARAMETER_NON_FINITE", f"参数 {name} 必须是有限数值", parameter=name)
    if "enum" in definition and value not in definition["enum"]:
        raise fail("PARAMETER_ENUM", f"参数 {name} 不在允许选项中", parameter=name, allowed=definition["enum"])
    if "min" in definition and not isinstance(value, (int, float)):
        raise fail("PARAMETER_BOUND_TYPE", f"非数值参数 {name} 不能声明 min", parameter=name)
    if "max" in definition and not isinstance(value, (int, float)):
        raise fail("PARAMETER_BOUND_TYPE", f"非数值参数 {name} 不能声明 max", parameter=name)
    if "min" in definition and value < definition["min"]:
        raise fail("PARAMETER_BELOW_MIN", f"参数 {name} 小于最小值 {definition['min']}", parameter=name)
    if "max" in definition and value > definition["max"]:
        raise fail("PARAMETER_ABOVE_MAX", f"参数 {name} 大于最大值 {definition['max']}", parameter=name)


def _computed_order(definitions: dict[str, dict[str, Any]]) -> list[str]:
    computed = {
        name: expression_references(definition["expression"])
        for name, definition in definitions.items()
        if definition.get("source") == "computed"
    }
    unknown = sorted({reference for refs in computed.values() for reference in refs if reference not in definitions})
    if unknown:
        raise fail(
            "UNKNOWN_PARAMETER_REFERENCE",
            f"计算参数引用了未定义参数：{', '.join(unknown)}",
            parameters=unknown,
        )
    order: list[str] = []
    pending = dict(computed)
    while pending:
        ready = sorted(name for name, refs in pending.items() if not (refs & pending.keys()))
        if not ready:
            raise fail("PARAMETER_DEPENDENCY_CYCLE", "计算参数存在循环依赖", parameters=sorted(pending))
        for name in ready:
            order.append(name)
            pending.pop(name)
    return order


def validate_parameter_definitions(definitions: dict[str, dict[str, Any]]) -> None:
    for name, definition in definitions.items():
        source = definition.get("source")
        binding_policy = definition.get("bindingPolicy")
        lock_policy = definition.get("lockPolicy")
        if source == "user":
            if not isinstance(binding_policy, dict) or not isinstance(lock_policy, dict):
                raise fail("MISSING_PARAMETER_EDIT_POLICY", f"user 参数 {name} 必须声明 bindingPolicy 和 lockPolicy", parameter=name)
            expected = "parentControlled" if binding_policy.get("componentBindable") else "notAllowed"
            if binding_policy.get("whenBound") != expected:
                raise fail("INVALID_PARAMETER_BINDING_POLICY", f"参数 {name} 的 whenBound 与 componentBindable 不一致", parameter=name)
            binding_mode = binding_policy.get("bindingMode")
            if binding_policy.get("componentBindable"):
                if binding_mode not in {None, "optional", "required"}:
                    raise fail("INVALID_PARAMETER_BINDING_MODE", f"参数 {name} 的上级绑定方式无效", parameter=name)
            elif binding_mode is not None:
                raise fail("INVALID_PARAMETER_BINDING_MODE", f"参数 {name} 禁止上级绑定时不能声明 bindingMode", parameter=name)
        elif source == "material":
            if binding_policy is not None or not isinstance(lock_policy, dict):
                raise fail("INVALID_MATERIAL_EDIT_POLICY", f"material 参数 {name} 只能声明 lockPolicy", parameter=name)
        elif binding_policy is not None or lock_policy is not None:
            raise fail("UNEXPECTED_PARAMETER_EDIT_POLICY", f"{source} 参数 {name} 不允许声明绑定或锁定策略", parameter=name)
        parameter_type = definition["type"]
        if parameter_type not in {"number", "integer"} and ({"min", "max"} & definition.keys()):
            raise fail("PARAMETER_BOUND_TYPE", f"非数值参数 {name} 不能声明 min/max", parameter=name)
        minimum = definition.get("min")
        maximum = definition.get("max")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise fail("PARAMETER_BOUND_ORDER", f"参数 {name} 的 min 不能大于 max", parameter=name)
        if definition.get("source") != "computed" and "default" not in definition:
            raise fail("MISSING_PARAMETER_DEFAULT", f"参数 {name} 必须声明默认值", parameter=name)
        if "default" in definition:
            _validate_value(name, definition["default"], definition)
    _computed_order(definitions)


def structure_references(value: Any) -> set[str]:
    references: set[str] = set()
    if isinstance(value, dict):
        if set(value) == {"ref"} and isinstance(value["ref"], str):
            references.add(value["ref"])
        else:
            for item in value.values():
                references.update(structure_references(item))
    elif isinstance(value, list):
        for item in value:
            references.update(structure_references(item))
    return references


def parameter_impacts(documents: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    definitions = documents["template"]["parameters"]
    impacts: dict[str, set[str]] = {name: set() for name in definitions}
    for document_name, impact in DOCUMENT_IMPACTS.items():
        for reference in structure_references(documents[document_name]):
            if reference in impacts:
                impacts[reference].add(impact)

    dependencies = {
        name: structure_references(definition.get("expression"))
        for name, definition in definitions.items()
        if definition.get("source") == "computed"
    }
    changed = True
    while changed:
        changed = False
        for computed_name, references in dependencies.items():
            for reference in references:
                before = len(impacts.get(reference, set()))
                if reference in impacts:
                    impacts[reference].update(impacts[computed_name])
                    changed = changed or len(impacts[reference]) != before
    return {name: sorted(values) for name, values in impacts.items()}


def parameter_states(template: dict[str, Any], impacts: dict[str, list[str]]) -> dict[str, dict[str, Any]]:
    states: dict[str, dict[str, Any]] = {}
    for name, definition in template["parameters"].items():
        source = definition["source"]
        if source == "user":
            binding = definition["bindingPolicy"]
            lock = definition["lockPolicy"]
            state = {
                "effectiveState": "awaitingParent" if binding.get("bindingMode") == "required" else "editable",
                "directEditable": True,
                "componentBindable": binding["componentBindable"],
                "whenBound": binding["whenBound"],
                "controlMode": (
                    "requiredParent" if binding.get("bindingMode") == "required"
                    else "optionalParent" if binding["componentBindable"]
                    else "localOnly"
                ),
                **lock,
            }
        elif source == "material":
            state = {
                "effectiveState": "materialControlled",
                "directEditable": False,
                "componentBindable": False,
                "controlMode": "materialLibrary",
                **definition["lockPolicy"],
            }
        elif source == "template":
            state = {
                "effectiveState": "templateControlled",
                "directEditable": False,
                "componentBindable": False,
                "controlMode": "templateFixed",
                "lockAt": "templateValidated",
                "changeAction": "editTemplate",
            }
        else:
            state = {
                "effectiveState": "computed",
                "directEditable": False,
                "componentBindable": False,
                "controlMode": "computed",
                "lockAt": "always",
                "changeAction": "recompute",
            }
        state["impacts"] = impacts.get(name, [])
        states[name] = state
    return states


def resolve_parameters(
    template: dict[str, Any],
    request: dict[str, Any],
    *,
    require_material: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    definitions: dict[str, dict[str, Any]] = template["parameters"]
    validate_parameter_definitions(definitions)
    if request.get("templateId") not in (None, template["templateId"]):
        raise fail(
            "TEMPLATE_ID_MISMATCH",
            f"输入模板 ID {request.get('templateId')} 与 {template['templateId']} 不一致",
        )

    allowed_request_fields = {
        "instanceId", "templateId", "parameters", "material", "instanceInformation"
    }
    extra_request_fields = sorted(set(request) - allowed_request_fields)
    if extra_request_fields:
        raise fail(
            "UNKNOWN_REQUEST_FIELDS",
            f"输入包含不允许的顶层字段：{', '.join(extra_request_fields)}",
            fields=extra_request_fields,
        )
    overrides = request.get("parameters", {})
    material = request.get("material", {})
    if not isinstance(overrides, dict) or not isinstance(material, dict):
        raise fail("INVALID_PARAMETER_REQUEST", "parameters 和 material 必须是对象")
    unknown = sorted(set(overrides) - set(definitions))
    if unknown:
        raise fail("UNKNOWN_PARAMETERS", f"包含未定义参数：{', '.join(unknown)}", parameters=unknown)

    values: dict[str, Any] = {}
    for name, definition in definitions.items():
        if "default" in definition:
            values[name] = definition["default"]

    if len(material) > 128:
        raise fail("MATERIAL_SNAPSHOT_TOO_LARGE", "原料快照字段数量不能超过 128")
    material_snapshot: dict[str, Any] = {}
    for name, value in material.items():
        if not isinstance(name, str) or not isinstance(value, (str, int, float, bool, type(None))):
            raise fail("INVALID_MATERIAL_SNAPSHOT", "原料快照只能包含标量字段", field=str(name))
        material_snapshot[name] = value
    for name, definition in definitions.items():
        if definition.get("source") == "material" and name in material:
            values[name] = material[name]
        elif definition.get("source") == "material" and require_material and definition.get("required", False):
            raise fail("MISSING_MATERIAL_PARAMETER", f"原料快照缺少必填字段：{name}", parameter=name)

    for name, value in overrides.items():
        source = definitions[name].get("source")
        if source != "user":
            raise fail(
                "PARAMETER_SOURCE_VIOLATION",
                f"参数 {name} 的来源是 {source}，只有 user 参数允许由实例覆盖",
                parameter=name,
            )
        values[name] = value

    for name in _computed_order(definitions):
        values[name] = evaluate(definitions[name]["expression"], values)

    for name, definition in definitions.items():
        if name not in values:
            if definition.get("required", False):
                raise fail("MISSING_PARAMETER", f"缺少必填参数：{name}", parameter=name)
            continue
        _validate_value(name, values[name], definition)

    return values, material_snapshot
