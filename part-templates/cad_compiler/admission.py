from __future__ import annotations

import json
from typing import Any

from .errors import fail
from .parameters import validate_parameter_definitions


MAX_ADMISSION_CASES = 64
ADMISSION_POLICY_VERSION = "1.0"


def _request_values(
    definitions: dict[str, dict[str, Any]],
    supplied_parameters: dict[str, Any],
    supplied_material: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    parameters: dict[str, Any] = {}
    material = dict(supplied_material)
    for name, definition in definitions.items():
        source = definition["source"]
        if source == "user":
            parameters[name] = supplied_parameters.get(name, definition["default"])
        elif source == "material" and name not in material:
            material[name] = definition["default"]
    return parameters, material


def build_admission_cases(
    template: dict[str, Any],
    supplied_parameters: dict[str, Any] | None = None,
    supplied_material: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    definitions: dict[str, dict[str, Any]] = template["parameters"]
    validate_parameter_definitions(definitions)
    nominal_parameters, nominal_material = _request_values(
        definitions,
        supplied_parameters or {},
        supplied_material or {},
    )
    cases: list[dict[str, Any]] = [{
        "name": "nominal",
        "parameters": nominal_parameters,
        "material": nominal_material,
    }]
    seen = {json.dumps([nominal_parameters, nominal_material], sort_keys=True, ensure_ascii=False)}

    def add_case(name: str, parameter_name: str, value: Any, source: str) -> None:
        parameters = dict(nominal_parameters)
        material = dict(nominal_material)
        target = parameters if source == "user" else material
        target[parameter_name] = value
        key = json.dumps([parameters, material], sort_keys=True, ensure_ascii=False)
        if key in seen:
            return
        if len(cases) >= MAX_ADMISSION_CASES:
            raise fail(
                "ADMISSION_CASE_LIMIT",
                f"自动准入用例超过 {MAX_ADMISSION_CASES} 个，请缩小参数域或提供分层模板",
                parameter=parameter_name,
                limit=MAX_ADMISSION_CASES,
            )
        seen.add(key)
        cases.append({"name": name, "parameters": parameters, "material": material})

    for name, definition in definitions.items():
        source = definition["source"]
        if source not in {"user", "material"}:
            continue
        if "min" in definition:
            add_case(f"{name}:min", name, definition["min"], source)
        if "max" in definition:
            add_case(f"{name}:max", name, definition["max"], source)
        if definition["type"] == "boolean":
            add_case(f"{name}:false", name, False, source)
            add_case(f"{name}:true", name, True, source)
        if definition["type"] == "enum":
            for index, value in enumerate(definition["enum"]):
                add_case(f"{name}:enum:{index + 1}", name, value, source)
    return cases
