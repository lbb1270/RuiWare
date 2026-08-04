from __future__ import annotations

from typing import Any, Iterator

from .errors import fail
from .expressions import OPERATOR_ARITIES, OPERATORS as EXPRESSION_OPERATORS
from .graph import validate_graph_contract
from .parameters import validate_parameter_definitions
from .registry import OPERATOR_SET_VERSION
from .standards import CATEGORY_TAXONOMY


SPECIAL_EXPRESSION_OPERATORS = {"and", "or", "if"}


def _walk(value: Any, path: str) -> Iterator[tuple[Any, str]]:
    yield value, path
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _walk(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk(item, f"{path}[{index}]")


def _validate_references(value: Any, known: set[str], document: str) -> None:
    unknown: list[dict[str, str]] = []
    for item, path in _walk(value, "$" + document):
        if isinstance(item, dict) and set(item) == {"ref"}:
            reference = item["ref"]
            if reference not in known:
                unknown.append({"parameter": str(reference), "path": path})
    if unknown:
        names = sorted({item["parameter"] for item in unknown})
        raise fail(
            "STATIC_UNKNOWN_PARAMETER_REFERENCE",
            f"{document} 引用了未定义参数：{', '.join(names)}",
            document=document,
            references=unknown,
        )


def _validate_expression_operators(value: Any, document: str) -> None:
    allowed = set(EXPRESSION_OPERATORS) | SPECIAL_EXPRESSION_OPERATORS
    unknown: list[dict[str, Any]] = []
    arity_errors: list[dict[str, Any]] = []
    for item, path in _walk(value, "$" + document):
        if not isinstance(item, dict) or set(item) != {"op", "args"}:
            continue
        operator = item["op"]
        if operator not in allowed:
            unknown.append({"operator": str(operator), "path": path})
            continue
        args = item["args"]
        expected = OPERATOR_ARITIES[operator]
        valid = isinstance(args, list) and (
            len(args) == expected if isinstance(expected, int) else expected[0] <= len(args) <= expected[1]
        )
        if not valid:
            arity_errors.append({"operator": operator, "path": path, "expected": expected, "actual": len(args) if isinstance(args, list) else None})
    if unknown:
        raise fail(
            "STATIC_UNKNOWN_EXPRESSION_OPERATOR",
            f"{document} 使用了不支持的表达式运算符",
            document=document,
            operators=unknown,
        )
    if arity_errors:
        raise fail(
            "STATIC_EXPRESSION_ARITY",
            f"{document} 包含参数数量错误的表达式",
            document=document,
            expressions=arity_errors,
        )


def _validate_instance_definition(template: dict[str, Any], known: set[str]) -> None:
    definition = template.get("instanceDefinition")
    if definition is None:
        return
    for section_name, section in definition.items():
        route = section.get("routeDefinition")
        if route is not None and section_name != "processing":
            raise fail(
                "INSTANCE_ROUTE_SECTION",
                "制造路线只能定义在 processing 分区",
                section=section_name,
            )
        if route is not None:
            overlap = set(route["requiredProcesses"]) & set(route["alternativeProcesses"])
            if overlap:
                raise fail(
                    "INSTANCE_ROUTE_PROCESS_OVERLAP",
                    "必需工序与可替代工序不能重复",
                    processes=sorted(overlap),
                )
        fields = section["fields"]
        field_ids = [field["id"] for field in fields]
        if len(field_ids) != len(set(field_ids)):
            raise fail(
                "INSTANCE_FIELD_DUPLICATE",
                f"实例信息分区 {section_name} 的字段 ID 不能重复",
                section=section_name,
            )
        if section.get("minItems", 0) > section.get("maxItems", 1000):
            raise fail(
                "INSTANCE_COLLECTION_RANGE",
                f"实例信息分区 {section_name} 的 minItems 不能大于 maxItems",
                section=section_name,
            )
        for field in fields:
            source = field["source"]
            reference = field.get("parameterRef")
            if source in {"parameter", "computed"}:
                if not reference:
                    raise fail(
                        "INSTANCE_PARAMETER_REFERENCE_REQUIRED",
                        f"实例字段 {section_name}.{field['id']} 必须声明 parameterRef",
                        section=section_name,
                        field=field["id"],
                    )
                if reference not in known:
                    raise fail(
                        "STATIC_UNKNOWN_PARAMETER_REFERENCE",
                        f"实例字段 {section_name}.{field['id']} 引用了未定义参数：{reference}",
                        section=section_name,
                        field=field["id"],
                        parameter=reference,
                    )
            elif reference is not None:
                raise fail(
                    "INSTANCE_PARAMETER_REFERENCE_FORBIDDEN",
                    f"实例字段 {section_name}.{field['id']} 的来源为 {source}，不得声明 parameterRef",
                    section=section_name,
                    field=field["id"],
                )
            if source in {"material", "parameter", "computed", "system"} and field["editableInInstance"]:
                raise fail(
                    "INSTANCE_FIELD_EDIT_POLICY",
                    f"实例字段 {section_name}.{field['id']} 由 {source} 控制，不能在实例中编辑",
                    section=section_name,
                    field=field["id"],
                )
            if field["type"] == "enum" and not field.get("options"):
                raise fail(
                    "INSTANCE_FIELD_OPTIONS_REQUIRED",
                    f"枚举实例字段 {section_name}.{field['id']} 必须声明 options",
                    section=section_name,
                    field=field["id"],
                )
            if field["type"] == "libraryRef" and not field.get("library"):
                raise fail(
                    "INSTANCE_FIELD_LIBRARY_REQUIRED",
                    f"库引用实例字段 {section_name}.{field['id']} 必须声明 library",
                    section=section_name,
                    field=field["id"],
                )


def _validate_engineering_metadata(template: dict[str, Any], documents: dict[str, dict[str, Any]], known: set[str]) -> None:
    material_parameters = {key for key, value in template["parameters"].items() if value.get("source") == "material"}
    requirement = template.get("materialRequirement")
    if requirement is not None:
        unknown = set(requirement["requiredProperties"]) - material_parameters
        if unknown:
            raise fail(
                "MATERIAL_REQUIREMENT_UNKNOWN_PROPERTY",
                "原料要求引用了非原料来源参数：" + ", ".join(sorted(unknown)),
                parameters=sorted(unknown),
            )
        if requirement["selection"] == "none" and (requirement["requiredProperties"] or material_parameters):
            raise fail("MATERIAL_REQUIREMENT_NONE", "无需选择原料的模板不能包含原料来源参数")

    datum_ids = [item["id"] for item in template.get("datumDefinitions", [])]
    if len(datum_ids) != len(set(datum_ids)):
        raise fail("DATUM_DUPLICATE", "基准 ID 不能重复")

    tolerance_ids: set[str] = set()
    for tolerance in template.get("criticalTolerances", []):
        if tolerance["id"] in tolerance_ids:
            raise fail("TOLERANCE_DUPLICATE", "关键公差 ID 不能重复", toleranceId=tolerance["id"])
        tolerance_ids.add(tolerance["id"])
        if tolerance["parameterRef"] not in known:
            raise fail(
                "STATIC_UNKNOWN_PARAMETER_REFERENCE",
                f"关键公差 {tolerance['id']} 引用了未定义参数 {tolerance['parameterRef']}",
                parameter=tolerance["parameterRef"],
            )
        if tolerance["lowerDeviation"] > tolerance["upperDeviation"]:
            raise fail("TOLERANCE_RANGE", f"关键公差 {tolerance['id']} 的下偏差不能大于上偏差")

    for rule in documents["validation"].get("rules", []):
        unknown = set(rule.get("affectedParameters", [])) - known
        if unknown:
            raise fail(
                "STATIC_UNKNOWN_PARAMETER_REFERENCE",
                f"校验规则 {rule['id']} 的影响参数未定义：" + ", ".join(sorted(unknown)),
                parameters=sorted(unknown),
            )

    for item, _path in _walk(documents["interfaces"], "$.interfaces.json"):
        if not isinstance(item, dict) or "interfaceType" not in item or "criticalDimensions" not in item:
            continue
        unknown = set(item.get("criticalDimensions", [])) - known
        if unknown:
            raise fail(
                "STATIC_UNKNOWN_PARAMETER_REFERENCE",
                "接口契约关键尺寸引用了未定义参数：" + ", ".join(sorted(unknown)),
                parameters=sorted(unknown),
            )


def validate_bundle_semantics(documents: dict[str, dict[str, Any]]) -> None:
    template = documents["template"]
    geometry = documents["geometry"]
    if geometry["operatorSetVersion"] != OPERATOR_SET_VERSION:
        raise fail(
            "OPERATOR_SET_VERSION_MISMATCH",
            f"模板要求算子集 {geometry['operatorSetVersion']}，当前编译器为 {OPERATOR_SET_VERSION}",
            required=geometry["operatorSetVersion"],
            actual=OPERATOR_SET_VERSION,
        )
    if geometry["units"] != template["units"]:
        raise fail("UNIT_MISMATCH", "template.json 与 geometry.json 的单位不一致")
    if template["subCategory"] not in CATEGORY_TAXONOMY[template["category"]]:
        raise fail(
            "CATEGORY_TAXONOMY_MISMATCH",
            f"分类 {template['category']} 不包含子分类 {template['subCategory']}",
            category=template["category"],
            subCategory=template["subCategory"],
            allowed=list(CATEGORY_TAXONOMY[template["category"]]),
        )

    definitions = template["parameters"]
    validate_parameter_definitions(definitions)
    known = set(definitions)
    _validate_instance_definition(template, known)
    _validate_engineering_metadata(template, documents, known)
    for name, document in documents.items():
        _validate_references(document, known, f"{name}.json")
        _validate_expression_operators(document, f"{name}.json")
    validate_graph_contract(geometry)
