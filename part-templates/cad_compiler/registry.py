from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from jsonschema import Draft202012Validator

from .errors import fail
from .geometry_types import GeometryValue


Operator = Callable[[dict[str, Any], dict[str, Any], str], GeometryValue]
OPERATOR_SET_VERSION = "1.2"

NUMBER_SCHEMA: dict[str, Any] = {"type": "number"}
POSITIVE_NUMBER_SCHEMA: dict[str, Any] = {"type": "number", "exclusiveMinimum": 0}
NON_NEGATIVE_NUMBER_SCHEMA: dict[str, Any] = {"type": "number", "minimum": 0}
INTEGER_SCHEMA: dict[str, Any] = {"type": "integer"}
VECTOR2_SCHEMA: dict[str, Any] = {
    "type": "array",
    "minItems": 2,
    "maxItems": 2,
    "items": {"type": "number"},
}
VECTOR3_SCHEMA: dict[str, Any] = {
    "type": "array",
    "minItems": 3,
    "maxItems": 3,
    "items": {"type": "number"},
}
PLANE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "origin": VECTOR3_SCHEMA,
        "xDirection": VECTOR3_SCHEMA,
        "normal": VECTOR3_SCHEMA,
    },
}
ROTATION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["degrees"],
    "properties": {
        "axis": VECTOR3_SCHEMA,
        "center": VECTOR3_SCHEMA,
        "degrees": NUMBER_SCHEMA,
    },
}
EDGE_SELECTOR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "minProperties": 1,
    "properties": {
        "near": VECTOR3_SCHEMA,
        "parallelTo": VECTOR3_SCHEMA,
        "tolerance": POSITIVE_NUMBER_SCHEMA,
    },
}


def object_schema(
    properties: Mapping[str, Any],
    *,
    required: tuple[str, ...] = (),
    min_properties: int | None = None,
) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "properties": dict(properties),
    }
    if required:
        schema["required"] = list(required)
    if min_properties is not None:
        schema["minProperties"] = min_properties
    return schema


@dataclass(frozen=True)
class InputContract:
    kinds: tuple[str, ...]
    multiple: bool = False
    required: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "kinds": list(self.kinds),
            "cardinality": "one-or-more" if self.multiple else "one",
            "required": self.required,
        }


@dataclass(frozen=True)
class OperatorContract:
    name: str
    function: Operator = field(repr=False, compare=False)
    inputs: Mapping[str, InputContract]
    argument_schema: Mapping[str, Any]
    output_kinds: tuple[str, ...]
    description: str
    capabilities: tuple[str, ...]
    example: Mapping[str, Any]

    @property
    def required_args(self) -> tuple[str, ...]:
        return tuple(self.argument_schema.get("required", ()))

    @property
    def allowed_args(self) -> tuple[str, ...]:
        return tuple(self.argument_schema.get("properties", {}))

    def signature(self) -> dict[str, Any]:
        required = set(self.required_args)
        return {
            "name": self.name,
            "description": self.description,
            "capabilities": list(self.capabilities),
            "inputs": {name: contract.to_dict() for name, contract in self.inputs.items()},
            "arguments": {
                "required": list(self.required_args),
                "optional": [name for name in self.allowed_args if name not in required],
                "schema": dict(self.argument_schema),
            },
            "outputKinds": list(self.output_kinds),
            "example": dict(self.example),
        }


_OPERATORS: dict[str, OperatorContract] = {}


def input_contract(*kinds: str, multiple: bool = False, required: bool = True) -> InputContract:
    if not kinds or any(kind not in {"profile", "path", "shape", "shape-list"} for kind in kinds):
        raise ValueError("operator input kinds must be profile, path, shape, or shape-list")
    return InputContract(tuple(kinds), multiple=multiple, required=required)


def operator(
    name: str,
    *,
    inputs: Mapping[str, InputContract] | None = None,
    argument_schema: Mapping[str, Any],
    output_kinds: tuple[str, ...],
    description: str,
    capabilities: tuple[str, ...],
    example: Mapping[str, Any],
) -> Callable[[Operator], Operator]:
    def register(function: Operator) -> Operator:
        if name in _OPERATORS:
            raise RuntimeError(f"duplicate CAD operator: {name}")
        schema = dict(argument_schema)
        Draft202012Validator.check_schema(schema)
        if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
            raise RuntimeError(f"operator {name} argument schema must be a closed object schema")
        _OPERATORS[name] = OperatorContract(
            name=name,
            function=function,
            inputs=dict(inputs or {}),
            argument_schema=schema,
            output_kinds=output_kinds,
            description=description,
            capabilities=capabilities,
            example=dict(example),
        )
        return function

    return register


def get_operator_contract(name: str) -> OperatorContract:
    if name not in _OPERATORS:
        raise fail("UNKNOWN_GEOMETRY_OPERATOR", f"不支持的几何算子：{name}", operator=name)
    return _OPERATORS[name]


def get_operator(name: str) -> Operator:
    return get_operator_contract(name).function


def operator_names() -> list[str]:
    return sorted(_OPERATORS)


def operator_contracts() -> list[dict[str, Any]]:
    return [_OPERATORS[name].signature() for name in sorted(_OPERATORS)]


def capability_names() -> list[str]:
    return sorted({capability for contract in _OPERATORS.values() for capability in contract.capabilities})


def _actual_input_kinds(inputs: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, value in inputs.items():
        values = value if isinstance(value, list) else [value]
        result[name] = [item.kind if isinstance(item, GeometryValue) else type(item).__name__ for item in values]
    return result


def validate_call_structure(contract: OperatorContract, node: Mapping[str, Any], node_id: str) -> None:
    provided_inputs = set(node.get("inputs", {}))
    expected_inputs = set(contract.inputs)
    required_inputs = {name for name, spec in contract.inputs.items() if spec.required}
    unknown_inputs = sorted(provided_inputs - expected_inputs)
    missing_inputs = sorted(required_inputs - provided_inputs)

    provided_args = set(node.get("args", {}))
    allowed_args = set(contract.allowed_args)
    unknown_args = sorted(provided_args - allowed_args)
    missing_args = sorted(set(contract.required_args) - provided_args)
    if unknown_inputs or missing_inputs or unknown_args or missing_args:
        raise fail(
            "OPERATOR_SIGNATURE_MISMATCH",
            f"节点 {node_id} 不符合算子 {contract.name} 的调用签名",
            node_id=node_id,
            expectedSignature=contract.signature(),
            providedInputs=sorted(provided_inputs),
            providedArguments=sorted(provided_args),
            unknownInputs=unknown_inputs,
            missingInputs=missing_inputs,
            unknownArguments=unknown_args,
            missingArguments=missing_args,
        )

    for name, value in node.get("inputs", {}).items():
        is_list = isinstance(value, list)
        if is_list and not contract.inputs[name].multiple:
            raise fail(
                "OPERATOR_INPUT_CARDINALITY",
                f"节点 {node_id} 的输入 {name} 只接受一个节点引用",
                node_id=node_id,
                expectedSignature=contract.signature(),
                input=name,
                actualCardinality=len(value),
            )
        if is_list and not value:
            raise fail(
                "OPERATOR_INPUT_CARDINALITY",
                f"节点 {node_id} 的输入 {name} 不能为空",
                node_id=node_id,
                expectedSignature=contract.signature(),
                input=name,
                actualCardinality=0,
            )


def validate_resolved_inputs(
    contract: OperatorContract,
    inputs: Mapping[str, Any],
    node_id: str,
) -> None:
    for name, input_spec in contract.inputs.items():
        if name not in inputs:
            continue
        raw_value = inputs[name]
        values = raw_value if isinstance(raw_value, list) else [raw_value]
        for value in values:
            if not isinstance(value, GeometryValue) or value.kind not in input_spec.kinds:
                actual = value.kind if isinstance(value, GeometryValue) else type(value).__name__
                raise fail(
                    "OPERATOR_INPUT_TYPE_MISMATCH",
                    f"节点 {node_id} 的输入 {name} 类型不符合算子 {contract.name} 的要求",
                    node_id=node_id,
                    expectedSignature=contract.signature(),
                    input=name,
                    expectedKinds=list(input_spec.kinds),
                    actualKind=actual,
                    actualInputs=_actual_input_kinds(inputs),
                )


def _find_non_finite(value: Any, path: str = "$") -> str | None:
    if isinstance(value, float) and not math.isfinite(value):
        return path
    if isinstance(value, dict):
        for key, item in value.items():
            found = _find_non_finite(item, f"{path}.{key}")
            if found:
                return found
    if isinstance(value, list):
        for index, item in enumerate(value):
            found = _find_non_finite(item, f"{path}[{index}]")
            if found:
                return found
    return None


def validate_resolved_arguments(
    contract: OperatorContract,
    arguments: Mapping[str, Any],
    node_id: str,
) -> None:
    errors = sorted(
        Draft202012Validator(contract.argument_schema).iter_errors(dict(arguments)),
        key=lambda error: list(error.absolute_path),
    )
    non_finite_path = _find_non_finite(arguments)
    if not errors and not non_finite_path:
        return
    if errors:
        first = errors[0]
        path = ".".join(str(part) for part in first.absolute_path) or "$"
        message = first.message
    else:
        path = non_finite_path or "$"
        message = "number must be finite"
    raise fail(
        "OPERATOR_ARGUMENT_VALIDATION_FAILED",
        f"节点 {node_id} 的算子参数不符合 {contract.name} 契约：{path}：{message}",
        node_id=node_id,
        operator=contract.name,
        path=path,
        errorCount=len(errors) + (1 if non_finite_path else 0),
        argumentSchema=dict(contract.argument_schema),
    )


def validate_result_kind(contract: OperatorContract, result: GeometryValue, node_id: str) -> None:
    if result.kind not in contract.output_kinds:
        raise fail(
            "OPERATOR_OUTPUT_TYPE_MISMATCH",
            f"算子 {contract.name} 返回了契约之外的几何类型",
            node_id=node_id,
            expectedKinds=list(contract.output_kinds),
            actualKind=result.kind,
        )
