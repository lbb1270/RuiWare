from __future__ import annotations

import argparse
import ast
import json
import math
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_Transform,
)
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.Message import Message_ProgressRange
from OCP.RWGltf import RWGltf_CafWriter
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TColStd import TColStd_IndexedDataMapOfStringString
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.TopoDS import TopoDS_Shape
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.gp import gp_Pnt, gp_Trsf, gp_Vec


ROOT = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = ROOT / "template.json"
DEFAULT_MATERIAL = ROOT / "examples" / "material-default.json"
DEFAULT_INSTANCE = ROOT / "examples" / "instance-default.json"
DEFAULT_INTERFACES = ROOT / "examples" / "interfaces-default.json"
DEFAULT_OUTPUT = ROOT / "examples" / "output-default.step"
DEFAULT_GLB = ROOT / "examples" / "output-default.glb"
DEFAULT_VALIDATION_REPORT = ROOT / "examples" / "validation-report.json"
TEMPLATE_ID_ALIASES = {"tpl-002": "rectangular-tube-beam"}


class ParameterValidationError(ValueError):
    def __init__(self, report: dict[str, Any], report_path: Path) -> None:
        self.report = report
        self.report_path = report_path
        failures = [
            check["message"]
            for check in report.get("checks", [])
            if check.get("status") == "failed"
        ]
        super().__init__("参数校验失败：" + "；".join(failures))


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def template_defaults(template: dict[str, Any]) -> dict[str, Any]:
    defaults = dict(template.get("defaultParameters", {}))
    for name, definition in template.get("parameters", {}).items():
        if name not in defaults and "default" in definition:
            defaults[name] = definition["default"]
    return defaults


def canonical_template_id(value: Any) -> str:
    text = str(value or "")
    return TEMPLATE_ID_ALIASES.get(text, text)


def normalize_material_record(material: dict[str, Any]) -> dict[str, Any]:
    """Accept both template example materials and RuiWare material-library rows."""
    if all(
        key in material
        for key in ("materialId", "stockLength", "sectionHeight", "sectionWidth", "wallThickness")
    ):
        return material

    thickness = float(material.get("thickness") or 1.5)
    return {
        **material,
        "materialId": material.get("materialId") or material.get("code") or material.get("id"),
        "materialName": material.get("materialName") or material.get("name") or material.get("code"),
        "materialCategory": "rectangular-hollow-section",
        "stockLength": float(material.get("stockLength") or material.get("length") or 6000),
        "sectionHeight": float(material.get("sectionHeight") or material.get("width") or 40),
        "sectionWidth": float(material.get("sectionWidth") or material.get("height") or 25),
        "wallThickness": thickness,
        "materialGrade": material.get("materialGrade") or material.get("grade") or "",
        "profileStandard": material.get("profileStandard") or material.get("standard") or "GB/T 6725",
        "profileStandardData": material.get("profileStandardData") or {
            "outerRadius": 2.0 * thickness,
            "innerRadius": thickness,
        },
    }


def merge_parameters(
    template: dict[str, Any],
    material: dict[str, Any],
    instance: dict[str, Any],
) -> dict[str, Any]:
    material = normalize_material_record(material)
    if canonical_template_id(instance.get("templateId")) != canonical_template_id(template.get("templateId")):
        raise ValueError("instance templateId does not match template.json")
    if instance.get("materialId") != material.get("materialId"):
        raise ValueError("instance materialId does not match material-default.json")

    parameters = template_defaults(template)
    parameters.update(instance.get("parameters", {}))

    for field in template.get("materialBinding", {}).get("readFields", []):
        if field not in material:
            raise ValueError(f"material record is missing required field: {field}")
        parameters[field] = material[field]

    standard_data = material.get("profileStandardData", {})
    if "outerRadius" not in standard_data:
        raise ValueError("material profileStandardData.outerRadius is required")

    parameters["outerRadius"] = float(standard_data["outerRadius"])
    parameters["innerRadius"] = float(
        standard_data.get(
            "innerRadius",
            max(parameters["outerRadius"] - float(parameters["wallThickness"]), 0.0),
        )
    )
    parameters["innerHeight"] = (
        float(parameters["sectionHeight"]) - 2.0 * float(parameters["wallThickness"])
    )
    parameters["innerWidth"] = (
        float(parameters["sectionWidth"]) - 2.0 * float(parameters["wallThickness"])
    )

    return parameters


def evaluate_validation_expression(
    expression: str,
    parameters: dict[str, Any],
) -> bool | float:
    normalized = expression.replace("&&", " and ").replace("||", " or ")
    allowed_binary = {
        ast.Add: lambda left, right: left + right,
        ast.Sub: lambda left, right: left - right,
        ast.Mult: lambda left, right: left * right,
        ast.Div: lambda left, right: left / right,
    }
    allowed_compare = {
        ast.Lt: lambda left, right: left < right,
        ast.LtE: lambda left, right: left <= right,
        ast.Gt: lambda left, right: left > right,
        ast.GtE: lambda left, right: left >= right,
        ast.Eq: lambda left, right: left == right,
        ast.NotEq: lambda left, right: left != right,
    }

    def evaluate(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(
            node.value, (int, float, bool, str)
        ):
            return node.value
        if isinstance(node, ast.Name) and node.id in parameters:
            return parameters[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in allowed_binary:
            return allowed_binary[type(node.op)](evaluate(node.left), evaluate(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -evaluate(node.operand)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
            return evaluate(node.operand)
        if isinstance(node, ast.BoolOp):
            values = [bool(evaluate(value)) for value in node.values]
            if isinstance(node.op, ast.And):
                return all(values)
            if isinstance(node.op, ast.Or):
                return any(values)
        if isinstance(node, ast.Compare):
            left = evaluate(node.left)
            for operator, comparator in zip(node.ops, node.comparators):
                right = evaluate(comparator)
                operation = allowed_compare.get(type(operator))
                if operation is None or not operation(left, right):
                    return False
                left = right
            return True
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"min", "max"}
        ):
            values = [evaluate(argument) for argument in node.args]
            return min(values) if node.func.id == "min" else max(values)
        raise ValueError(f"不支持的校验表达式：{expression}")

    return evaluate(ast.parse(normalized, mode="eval"))


def run_validation_rules(
    template: dict[str, Any],
    parameters: dict[str, Any],
    instance: dict[str, Any],
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    for rule in template.get("validationRules", []):
        rule_type = rule.get("type")
        passed = False
        actual: Any = None
        try:
            if rule_type == "range":
                parameter = rule["parameter"]
                actual = parameters.get(parameter)
                passed = actual is not None
                if passed and "min" in rule:
                    passed = actual >= rule["min"]
                if passed and "minExclusive" in rule:
                    passed = actual > rule["minExclusive"]
                if passed and "max" in rule:
                    passed = actual <= rule["max"]
                if passed and "maxExclusive" in rule:
                    passed = actual < rule["maxExclusive"]
            elif rule_type == "enum":
                parameter = rule["parameter"]
                actual = parameters.get(parameter)
                passed = actual in rule.get("allowed", [])
            elif rule_type == "computed":
                actual = evaluate_validation_expression(rule["expression"], parameters)
                passed = bool(actual)
            else:
                actual = f"unsupported rule type: {rule_type}"
        except Exception as error:
            actual = f"{type(error).__name__}: {error}"
            passed = False

        check = {
            "id": rule.get("id", "unnamed-rule"),
            "type": rule_type,
            "status": "passed" if passed else "failed",
            "message": rule.get("message", "参数校验失败。"),
            "actual": actual,
        }
        if "parameter" in rule:
            check["parameter"] = rule["parameter"]
        if "expression" in rule:
            check["expression"] = rule["expression"]
        checks.append(check)

    failed_count = sum(check["status"] == "failed" for check in checks)
    return {
        "templateId": template.get("templateId"),
        "instanceId": instance.get("instanceId"),
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "status": "passed" if failed_count == 0 else "failed",
        "summary": {
            "ruleCount": len(checks),
            "passedCount": len(checks) - failed_count,
            "failedCount": failed_count,
        },
        "checks": checks,
        "resolvedParameters": parameters,
    }


def write_json(data: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")


def validate_or_raise(
    template: dict[str, Any],
    parameters: dict[str, Any],
    instance: dict[str, Any],
    report_path: Path,
) -> dict[str, Any]:
    report = run_validation_rules(template, parameters, instance)
    write_json(report, report_path)
    if report["status"] != "passed":
        raise ParameterValidationError(report, report_path)
    return report


def rounded_rectangle_points(
    width: float,
    height: float,
    radius: float,
    arc_segments: int = 12,
) -> list[tuple[float, float]]:
    if width <= 0 or height <= 0:
        raise ValueError("rounded rectangle dimensions must be positive")
    if radius < 0 or radius > min(width, height) / 2:
        raise ValueError("rounded rectangle radius is invalid")

    if radius == 0:
        return [
            (width / 2, height / 2),
            (-width / 2, height / 2),
            (-width / 2, -height / 2),
            (width / 2, -height / 2),
        ]

    centers = [
        (width / 2 - radius, height / 2 - radius, 0.0),
        (-width / 2 + radius, height / 2 - radius, 90.0),
        (-width / 2 + radius, -height / 2 + radius, 180.0),
        (width / 2 - radius, -height / 2 + radius, 270.0),
    ]
    points: list[tuple[float, float]] = []
    for center_y, center_z, start_angle in centers:
        for index in range(arc_segments + 1):
            angle = math.radians(start_angle + index * 90.0 / arc_segments)
            points.append(
                (
                    center_y + radius * math.cos(angle),
                    center_z + radius * math.sin(angle),
                )
            )
    return points


def prism_from_rounded_rectangle(
    width: float,
    height: float,
    radius: float,
    length: float,
) -> TopoDS_Shape:
    polygon = BRepBuilderAPI_MakePolygon()
    for y, z in rounded_rectangle_points(width, height, radius):
        polygon.Add(gp_Pnt(0.0, y, z))
    polygon.Close()
    wire = polygon.Wire()
    face = BRepBuilderAPI_MakeFace(wire).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(length, 0.0, 0.0)).Shape()


def build_rectangular_tube(parameters: dict[str, Any]) -> TopoDS_Shape:
    length = float(parameters["length"])
    outer = prism_from_rounded_rectangle(
        float(parameters["sectionWidth"]),
        float(parameters["sectionHeight"]),
        float(parameters["outerRadius"]),
        length,
    )
    inner = prism_from_rounded_rectangle(
        float(parameters["innerWidth"]),
        float(parameters["innerHeight"]),
        float(parameters["innerRadius"]),
        length,
    )
    cut = BRepAlgoAPI_Cut(outer, inner)
    cut.Build()
    if not cut.IsDone() or cut.Shape().IsNull():
        raise RuntimeError("failed to subtract the inner profile from the outer profile")
    return cut.Shape()


def shape_bounding_box(shape: TopoDS_Shape) -> dict[str, float]:
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    min_x, min_y, min_z, max_x, max_y, max_z = box.Get()
    return {
        "minX": min_x,
        "minY": min_y,
        "minZ": min_z,
        "maxX": max_x,
        "maxY": max_y,
        "maxZ": max_z,
        "sizeX": max_x - min_x,
        "sizeY": max_y - min_y,
        "sizeZ": max_z - min_z,
    }


def export_step(shape: TopoDS_Shape, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    status = writer.Write(str(output_path))
    if int(status) != 1:
        raise RuntimeError(f"failed to write STEP file: {output_path}")


def export_glb(
    shape: TopoDS_Shape,
    output_path: Path,
    linear_deflection_mm: float = 0.2,
    angular_deflection: float = 0.2,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cad_to_glb = gp_Trsf()
    cad_to_glb.SetValues(
        0.001,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.001,
        0.0,
        0.0,
        -0.001,
        0.0,
        0.0,
    )
    glb_shape = BRepBuilderAPI_Transform(shape, cad_to_glb, True).Shape()
    mesh = BRepMesh_IncrementalMesh(
        glb_shape,
        linear_deflection_mm / 1000.0,
        False,
        angular_deflection,
        True,
    )
    mesh.Perform()
    if not mesh.IsDone():
        raise RuntimeError("GLB 网格划分失败。")

    document = TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    shape_tool = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())
    shape_tool.AddShape(glb_shape, False, False)
    writer = RWGltf_CafWriter(TCollection_AsciiString(str(output_path)), True)
    writer.SetParallel(True)
    writer.SetMergeFaces(True)
    succeeded = writer.Perform(
        document,
        TColStd_IndexedDataMapOfStringString(),
        Message_ProgressRange(),
    )
    if not succeeded or not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError(f"GLB 文件写入失败：{output_path}")


def glb_summary(output_path: Path) -> dict[str, Any]:
    payload = output_path.read_bytes()
    if len(payload) < 20 or payload[:4] != b"glTF":
        raise ValueError(f"不是有效的 GLB 文件：{output_path}")
    version, total_length = struct.unpack_from("<II", payload, 4)
    if version != 2 or total_length != len(payload):
        raise ValueError(f"GLB v2 文件头无效：{output_path}")
    json_length, json_type = struct.unpack_from("<I4s", payload, 12)
    if json_type != b"JSON":
        raise ValueError(f"GLB 缺少 JSON 数据块：{output_path}")
    gltf = json.loads(payload[20 : 20 + json_length].decode("utf-8").rstrip(" \t\r\n\0"))
    return {
        "version": version,
        "byteLength": len(payload),
        "meshCount": len(gltf.get("meshes", [])),
        "nodeCount": len(gltf.get("nodes", [])),
        "sceneCount": len(gltf.get("scenes", [])),
    }


def evaluate_expression(expression: str, parameters: dict[str, Any]) -> float:
    allowed_binary = {
        ast.Add: lambda left, right: left + right,
        ast.Sub: lambda left, right: left - right,
        ast.Mult: lambda left, right: left * right,
        ast.Div: lambda left, right: left / right,
    }
    allowed_unary = {
        ast.UAdd: lambda value: value,
        ast.USub: lambda value: -value,
    }

    def evaluate(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in parameters:
            value = parameters[node.id]
            if isinstance(value, (int, float)):
                return float(value)
        if isinstance(node, ast.BinOp) and type(node.op) in allowed_binary:
            return allowed_binary[type(node.op)](evaluate(node.left), evaluate(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in allowed_unary:
            return allowed_unary[type(node.op)](evaluate(node.operand))
        raise ValueError(f"unsupported interface expression: {expression}")

    return evaluate(ast.parse(expression, mode="eval"))


def resolve_position(
    rule: dict[str, Any],
    parameters: dict[str, Any],
) -> list[float]:
    if "origin" in rule:
        return [float(value) for value in rule["origin"]]
    if "originExpression" in rule:
        return [
            evaluate_expression(str(value), parameters)
            if isinstance(value, str)
            else float(value)
            for value in rule["originExpression"]
        ]

    interface_id = rule["interfaceId"]
    length = float(parameters["length"])
    half_width = float(parameters["sectionWidth"]) / 2.0
    half_height = float(parameters["sectionHeight"]) / 2.0
    face_positions = {
        "top_face": [length / 2.0, 0.0, half_height],
        "bottom_face": [length / 2.0, 0.0, -half_height],
        "left_face": [length / 2.0, -half_width, 0.0],
        "right_face": [length / 2.0, half_width, 0.0],
    }
    if interface_id in face_positions:
        return face_positions[interface_id]
    raise ValueError(f"interface rule has no resolvable position: {interface_id}")


def interface_feature_type(interface_id: str, interface_type: str) -> str:
    if interface_type == "end-face":
        return "planar-end-face"
    if interface_type == "axis":
        return "center-axis"
    if interface_type == "longitudinal-face":
        return "planar-mounting-face"
    if interface_type in {"datum-plane", "parameterized-datum-plane"}:
        return "transverse-datum-plane"
    return interface_type


def compatible_interface_types(interface_type: str) -> list[str]:
    if interface_type == "end-face":
        return ["end-face", "planar-mating-face", "datum-plane"]
    if interface_type == "axis":
        return ["axis", "linear-axis"]
    if interface_type == "longitudinal-face":
        return ["planar-mounting-face", "support-face", "datum-plane"]
    return ["datum-plane", "planar-mating-face"]


def interface_drivers(rule: dict[str, Any]) -> list[str]:
    interface_id = rule["interfaceId"]
    if interface_id == "start_end":
        return ["template.interfaceRules.fixedInterfaces.start_end"]
    if interface_id == "end_end":
        return ["length"]
    if interface_id == "beam_axis":
        return ["length", "sectionWidth", "sectionHeight"]
    if interface_id in {"top_face", "bottom_face"}:
        return ["length", "sectionHeight"]
    if interface_id in {"left_face", "right_face"}:
        return ["length", "sectionWidth"]
    if interface_id == "midpoint":
        return ["length"]
    if interface_id in {"quarter_1", "quarter_3"}:
        return ["length"]
    if "ruleParameter" in rule:
        return ["length", rule["ruleParameter"]]
    return ["template.interfaceRules"]


def build_interface(
    rule: dict[str, Any],
    parameters: dict[str, Any],
    group: str,
) -> dict[str, Any]:
    interface_type = rule["interfaceType"]
    normal = rule.get("normal", rule.get("axis"))
    if normal is None:
        raise ValueError(f"interface normal is missing: {rule['interfaceId']}")
    return {
        "id": rule["interfaceId"],
        "type": interface_type,
        "featureType": interface_feature_type(rule["interfaceId"], interface_type),
        "position": resolve_position(rule, parameters),
        "normal": [float(value) for value in normal],
        "compatibleWith": compatible_interface_types(interface_type),
        "drivenBy": interface_drivers(rule),
        "group": group,
    }


def generate_interfaces(
    template: dict[str, Any],
    parameters: dict[str, Any],
    instance_id: str,
) -> dict[str, Any]:
    rules = template.get("interfaceRules", {})
    fixed = [
        build_interface(rule, parameters, "fixed")
        for rule in rules.get("fixedInterfaces", [])
    ]
    generated_rules = []
    skipped_rules = []
    for rule in rules.get("ruleInterfaces", []):
        rule_parameter = rule.get("ruleParameter")
        if rule_parameter and rule_parameter not in parameters:
            skipped_rules.append(
                {
                    "id": rule["interfaceId"],
                    "reason": f"missing optional rule parameter: {rule_parameter}",
                }
            )
            continue
        generated_rules.append(build_interface(rule, parameters, "rule"))

    interfaces = fixed + generated_rules
    return {
        "templateId": template["templateId"],
        "instanceId": instance_id,
        "coordinateSystem": {
            "space": "part-local",
            "origin": "start-end-face-center",
            "lengthAxis": "+X",
            "widthAxis": "Y",
            "heightAxis": "Z",
            "unit": "mm",
        },
        "summary": {
            "fixedInterfaceCount": len(fixed),
            "ruleInterfaceCount": len(generated_rules),
            "totalInterfaceCount": len(interfaces),
            "skippedParameterizedRuleCount": len(skipped_rules),
        },
        "interfaces": interfaces,
        "skippedParameterizedRules": skipped_rules,
    }


def export_interfaces(data: dict[str, Any], output_path: Path) -> None:
    write_json(data, output_path)


def load_and_build(
    template_path: Path = DEFAULT_TEMPLATE,
    material_path: Path = DEFAULT_MATERIAL,
    instance_path: Path = DEFAULT_INSTANCE,
    validation_report_path: Path = DEFAULT_VALIDATION_REPORT,
) -> tuple[TopoDS_Shape, dict[str, Any]]:
    template = read_json(template_path)
    material = read_json(material_path)
    instance = read_json(instance_path)
    parameters = merge_parameters(template, material, instance)
    validate_or_raise(template, parameters, instance, validation_report_path)
    return build_rectangular_tube(parameters), parameters


def gen_step() -> TopoDS_Shape:
    shape, _ = load_and_build()
    return shape


def preview_parameters(template: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    parameters = template_defaults(template)
    for name, value in overrides.items():
        if value not in (None, ""):
            parameters[name] = value

    wall = float(parameters.get("wallThickness") or 1.5)
    parameters.setdefault("length", 3000)
    parameters.setdefault("sectionHeight", 40)
    parameters.setdefault("sectionWidth", 25)
    parameters.setdefault("stockLength", max(float(parameters["length"]), 6000.0))
    parameters.setdefault("materialGrade", "Q235")
    parameters.setdefault("materialCategory", "rectangular-hollow-section")
    parameters.setdefault("profileStandard", "preview-default-profile-standard")
    parameters["wallThickness"] = wall
    parameters["outerRadius"] = float(parameters.get("outerRadius") or wall * 2.0)
    parameters["innerRadius"] = float(
        parameters.get("innerRadius")
        if parameters.get("innerRadius") not in (None, "")
        else max(parameters["outerRadius"] - wall, 0.0)
    )
    parameters["innerHeight"] = float(parameters["sectionHeight"]) - 2.0 * wall
    parameters["innerWidth"] = float(parameters["sectionWidth"]) - 2.0 * wall
    parameters.setdefault("lengthAxis", "X")
    parameters.setdefault("sectionOrientation", "height-along-Z-width-along-Y")
    return parameters


def generate_preview(
    template_path: Path,
    parameters_path: Path,
    glb_path: Path,
) -> dict[str, Any]:
    template = read_json(template_path)
    parameters = preview_parameters(template, read_json(parameters_path))
    shape = build_rectangular_tube(parameters)
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    export_glb(shape, glb_path)
    return {
        "status": "ok",
        "mode": "preview",
        "glb": str(glb_path),
        "templateId": template.get("templateId"),
        "boundingBox": shape_bounding_box(shape),
        "glbSummary": glb_summary(glb_path),
    }


def generate_instance(
    template_path: Path,
    instance_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    return generate(
        template_path,
        DEFAULT_MATERIAL,
        instance_path,
        output_dir / "studio-output.step",
        output_dir / "studio-output.glb",
        output_dir / "studio-interfaces.json",
        output_dir / "studio-validation-report.json",
    )


def generate(
    template_path: Path,
    material_path: Path,
    instance_path: Path,
    output_path: Path,
    glb_path: Path,
    interfaces_path: Path,
    validation_report_path: Path,
) -> dict[str, Any]:
    template = read_json(template_path)
    instance = read_json(instance_path)
    shape, parameters = load_and_build(
        template_path,
        material_path,
        instance_path,
        validation_report_path,
    )
    export_step(shape, output_path)
    export_glb(shape, glb_path)
    interfaces = generate_interfaces(
        template,
        parameters,
        str(instance.get("instanceId", "unnamed-instance")),
    )
    export_interfaces(interfaces, interfaces_path)
    return {
        "status": "ok",
        "output": str(output_path),
        "glbOutput": str(glb_path),
        "interfacesOutput": str(interfaces_path),
        "validationReport": str(validation_report_path),
        "templateId": template["templateId"],
        "materialId": read_json(material_path)["materialId"],
        "resolvedParameters": {
            "length": parameters["length"],
            "stockLength": parameters["stockLength"],
            "sectionHeight": parameters["sectionHeight"],
            "sectionWidth": parameters["sectionWidth"],
            "wallThickness": parameters["wallThickness"],
            "materialGrade": parameters["materialGrade"],
            "outerRadius": parameters["outerRadius"],
            "innerRadius": parameters["innerRadius"],
            "innerHeight": parameters["innerHeight"],
            "innerWidth": parameters["innerWidth"],
        },
        "parameterSources": {
            "length": "instance",
            "stockLength": "material",
            "sectionHeight": "material",
            "sectionWidth": "material",
            "wallThickness": "material",
            "materialGrade": "material",
            "outerRadius": "computed-from-material-standard",
            "innerRadius": "computed-from-material-standard",
            "innerHeight": "computed",
            "innerWidth": "computed",
        },
        "boundingBox": shape_bounding_box(shape),
        "glb": glb_summary(glb_path),
        "interfaceSummary": interfaces["summary"],
        "interfaceValidation": {
            "firstInterface": interfaces["interfaces"][0],
            "endInterface": next(
                interface
                for interface in interfaces["interfaces"]
                if interface["id"] == "end_end"
            ),
        },
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Generate a rectangular tube beam model."
    )
    parser.add_argument("command", choices=["preview", "instance"])
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--parameters", type=Path)
    parser.add_argument("--glb", type=Path)
    parser.add_argument("--instance", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "preview":
            if args.parameters is None or args.glb is None:
                parser.error("preview requires --parameters and --glb")
            result = generate_preview(args.template, args.parameters, args.glb)
        else:
            if args.instance is None or args.output_dir is None:
                parser.error("instance requires --instance and --output-dir")
            result = generate_instance(args.template, args.instance, args.output_dir)
    except ParameterValidationError as error:
        print(
            json.dumps(
                {
                    "status": "validation_failed",
                    "message": str(error),
                    "validationReport": str(error.report_path),
                    "failedChecks": [
                        {
                            "id": check["id"],
                            "message": check["message"],
                            "actual": check["actual"],
                        }
                        for check in error.report["checks"]
                        if check["status"] == "failed"
                    ],
                    "modelGenerated": False,
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        raise SystemExit(2) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
