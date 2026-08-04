from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from .exporters import export_glb, export_step
from .errors import fail
from .graph import execute_graph
from .interfaces import resolve_interfaces
from .io_utils import (
    payload_hash,
    read_json,
    resolve_template_dir,
    validate_schema,
    write_json,
)
from .parameters import parameter_impacts, parameter_states, resolve_parameters
from .registry import OPERATOR_SET_VERSION, operator_names
from .semantic import validate_bundle_semantics
from .validator import evaluate_rules, shape_facts


COMPILER_VERSION = "0.4.1"


def _package_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "unknown"


def load_template_bundle(template_dir: Path) -> dict[str, dict[str, Any]]:
    root = resolve_template_dir(template_dir)
    documents = {
        "template": read_json(root / "template.json"),
        "geometry": read_json(root / "geometry.json"),
        "validation": read_json(root / "validation.json"),
        "interfaces": read_json(root / "interfaces.json"),
    }
    for name, document in documents.items():
        validate_schema(document, name)
    validate_bundle_semantics(documents)
    return documents


def _provenance(
    documents: dict[str, dict[str, Any]],
    parameters: dict[str, Any],
    material_snapshot: dict[str, Any],
) -> dict[str, Any]:
    template = documents["template"]
    return {
        "schemaVersion": template["schemaVersion"],
        "templateId": template["templateId"],
        "templateVersion": template["templateVersion"],
        "materialCategory": template["materialCategory"],
        "compilerVersion": COMPILER_VERSION,
        "operatorSetVersion": OPERATOR_SET_VERSION,
        "ocpVersion": _package_version("cadquery-ocp"),
        "jsonSchemaVersion": _package_version("jsonschema"),
        "templateHash": payload_hash(template),
        "geometryHash": payload_hash(documents["geometry"]),
        "validationHash": payload_hash(documents["validation"]),
        "interfacesHash": payload_hash(documents["interfaces"]),
        "parameterHash": payload_hash(parameters),
        "materialSnapshotHash": payload_hash(material_snapshot),
        "availableOperators": operator_names(),
    }


def _check_glb_bounds(facts: dict[str, Any], glb: dict[str, Any], tolerance_mm: float = 0.5) -> None:
    cad = facts["boundingBox"]
    meters = glb["boundingBoxMeters"]
    glb_mm = {
        "minX": meters["min"][0] * 1000,
        "minY": meters["min"][1] * 1000,
        "minZ": meters["min"][2] * 1000,
        "maxX": meters["max"][0] * 1000,
        "maxY": meters["max"][1] * 1000,
        "maxZ": meters["max"][2] * 1000,
    }
    differences = {name: abs(cad[name] - glb_mm[name]) for name in glb_mm}
    if max(differences.values(), default=0) > tolerance_mm:
        from .errors import fail

        raise fail(
            "GLB_BOUNDS_MISMATCH",
            "GLB 与 CAD 包围盒偏差超出允许范围",
            toleranceMm=tolerance_mm,
            differencesMm=differences,
        )
    glb["boundingBoxMm"] = glb_mm
    glb["cadBoundsMaxDifferenceMm"] = max(differences.values(), default=0)


def _resolve_instance_information(
    template: dict[str, Any],
    request: dict[str, Any],
    parameters: dict[str, Any],
    material_snapshot: dict[str, Any],
) -> dict[str, Any]:
    definition = template.get("instanceDefinition")
    if not isinstance(definition, dict):
        return {
            "material": dict(material_snapshot),
            "forming": {},
            "processing": [],
            "hardware": [],
            "other": {},
            "attachments": {},
        }
    supplied = request.get("instanceInformation")
    supplied = supplied if isinstance(supplied, dict) else {}
    resolved: dict[str, Any] = {}

    unknown_sections = sorted(set(supplied) - set(definition))
    if unknown_sections:
        raise fail(
            "INSTANCE_SECTION_UNKNOWN",
            "实例信息包含模板未定义的分区",
            sections=unknown_sections,
        )

    def value_present(value: Any) -> bool:
        return value is not None and (not isinstance(value, str) or bool(value.strip()))

    def validate_value(section_name: str, field: dict[str, Any], value: Any) -> None:
        field_id = field["id"]
        if not value_present(value):
            if field["required"]:
                raise fail(
                    "INSTANCE_FIELD_REQUIRED",
                    f"实例字段 {section_name}.{field_id} 为必填项",
                    section=section_name,
                    field=field_id,
                )
            return
        field_type = field["type"]
        type_valid = {
            "number": isinstance(value, (int, float)) and not isinstance(value, bool),
            "integer": isinstance(value, int) and not isinstance(value, bool),
            "boolean": isinstance(value, bool),
            "string": isinstance(value, str),
            "libraryRef": isinstance(value, str),
            "file": isinstance(value, str),
            "enum": value in field.get("options", []),
        }.get(field_type, False)
        if not type_valid:
            raise fail(
                "INSTANCE_FIELD_TYPE",
                f"实例字段 {section_name}.{field_id} 的值不符合 {field_type} 类型",
                section=section_name,
                field=field_id,
                expectedType=field_type,
                value=value,
            )

    def resolve_record(section_name: str, fields: list[dict[str, Any]], values: Any) -> dict[str, Any]:
        values = values if isinstance(values, dict) else {}
        unknown_fields = sorted(set(values) - {field["id"] for field in fields})
        if unknown_fields:
            raise fail(
                "INSTANCE_FIELD_UNKNOWN",
                f"实例信息分区 {section_name} 包含模板未定义的字段",
                section=section_name,
                fields=unknown_fields,
            )
        record: dict[str, Any] = {}
        for field in fields:
            field_id = field["id"]
            source = field["source"]
            if source == "material":
                value = material_snapshot.get(field_id, field.get("default"))
            elif source in {"parameter", "computed"}:
                value = parameters.get(field.get("parameterRef"), field.get("default"))
            elif source == "user":
                value = values.get(field_id, field.get("default"))
            else:
                value = field.get("default")
            validate_value(section_name, field, value)
            if value_present(value):
                record[field_id] = value
        return record

    for section_name, section in definition.items():
        section_values = supplied.get(section_name)
        if section["collection"]:
            if section_values is not None and not isinstance(section_values, list):
                raise fail(
                    "INSTANCE_COLLECTION_TYPE",
                    f"实例信息分区 {section_name} 必须是数组",
                    section=section_name,
                )
            items = section_values or []
            minimum = section.get("minItems", 0)
            maximum = section.get("maxItems", 1000)
            if not minimum <= len(items) <= maximum:
                raise fail(
                    "INSTANCE_COLLECTION_RANGE",
                    f"实例信息分区 {section_name} 的数量必须在 {minimum} 到 {maximum} 之间",
                    section=section_name,
                    itemCount=len(items),
                    minItems=minimum,
                    maxItems=maximum,
                )
            resolved[section_name] = [resolve_record(section_name, section["fields"], item) for item in items]
        else:
            if section_values is not None and not isinstance(section_values, dict):
                raise fail(
                    "INSTANCE_RECORD_TYPE",
                    f"实例信息分区 {section_name} 必须是对象",
                    section=section_name,
                )
            resolved[section_name] = resolve_record(section_name, section["fields"], section_values)
    return resolved


def _compile(
    template_dir: Path,
    request: dict[str, Any],
    *,
    require_material: bool,
) -> tuple[Any, dict[str, Any], dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    documents = load_template_bundle(template_dir)
    parameters, material_snapshot = resolve_parameters(
        documents["template"],
        request,
        require_material=require_material,
    )
    checks = evaluate_rules(documents["validation"], parameters)
    output, trace = execute_graph(documents["geometry"], parameters)
    shape = output.value
    facts = shape_facts(shape)
    body_policy = documents["template"]["bodyPolicy"]
    if body_policy == "singleBody" and facts["solidCount"] != 1:
        from .errors import fail

        raise fail(
            "BODY_POLICY_VIOLATION",
            f"模板要求单实体，但结果包含 {facts['solidCount']} 个实体",
            expected="singleBody",
            solidCount=facts["solidCount"],
        )
    interfaces = resolve_interfaces(documents["interfaces"], parameters)
    impacts = parameter_impacts(documents)
    states = parameter_states(documents["template"], impacts)
    report = {
        "status": "ok",
        "checks": checks,
        "geometry": facts,
        "graph": trace,
        "provenance": _provenance(documents, parameters, material_snapshot),
    }
    resolved_instance = {
        "schemaVersion": "1.0",
        "instanceId": request.get("instanceId"),
        "templateId": documents["template"]["templateId"],
        "templateVersion": documents["template"]["templateVersion"],
        "materialCategory": documents["template"]["materialCategory"],
        "manufacturingRoute": documents["template"].get("instanceDefinition", {}).get("processing", {}).get("routeDefinition"),
        "parameters": parameters,
        "parameterStates": states,
        "material": material_snapshot,
        "instanceInformation": _resolve_instance_information(
            documents["template"], request, parameters, material_snapshot
        ),
    }
    interface_output = {
        "schemaVersion": "1.0",
        "templateId": documents["template"]["templateId"],
        "interfaces": interfaces,
    }
    return shape, resolved_instance, interface_output, checks, report


def compile_preview(
    template_dir: Path,
    request: dict[str, Any],
    glb_path: Path,
) -> dict[str, Any]:
    shape, instance, interfaces, _checks, report = _compile(
        template_dir,
        request,
        require_material=False,
    )
    glb = export_glb(shape, glb_path)
    _check_glb_bounds(report["geometry"], glb)
    report["glb"] = glb
    return {
        "status": "ok",
        "mode": "preview",
        "templateId": instance["templateId"],
        "glb": str(glb_path.resolve()),
        "resolvedParameters": instance["parameters"],
        "parameterStates": instance["parameterStates"],
        "interfaceCount": len(interfaces["interfaces"]),
        "interfaces": interfaces,
        "validation": report,
    }


def compile_instance(
    template_dir: Path,
    request: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    shape, instance, interfaces, _checks, report = _compile(
        template_dir,
        request,
        require_material=True,
    )
    step_path = output_dir / "model.step"
    glb_path = output_dir / "model.glb"
    export_step(shape, step_path)
    glb = export_glb(shape, glb_path)
    _check_glb_bounds(report["geometry"], glb)
    report["glb"] = glb
    write_json(output_dir / "instance.json", instance)
    write_json(output_dir / "interfaces.json", interfaces)
    write_json(output_dir / "validation-report.json", report)
    return {
        "status": "ok",
        "mode": "instance",
        "templateId": instance["templateId"],
        "outputDir": str(output_dir),
        "step": str(step_path),
        "glb": str(glb_path),
        "instance": str(output_dir / "instance.json"),
        "interfaces": str(output_dir / "interfaces.json"),
        "validationReport": str(output_dir / "validation-report.json"),
        "geometry": report["geometry"],
    }
