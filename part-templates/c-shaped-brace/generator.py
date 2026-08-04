"""c-shaped-brace 几何生成器。

功能范围：
1. 读取 template / material / instance JSON；
2. 按模板默认值 → 实例参数 → 原料字段的顺序合并并解析参数；
3. 基于 template.json validationRules 执行完整参数校验，生成 validation-report.json；
4. 沿中性层构建带卷边+圆角的 C 型冷弯薄壁截面（开放多段线→二次贝塞尔圆角→两侧偏移→闭合多边形）；
5. 沿局部 +X 方向按实例长度拉伸；
6. 按 holeSystems 规则执行布尔差切孔；
7. 导出 STEP 和 GLB（用于三维平台预览）；
8. 校验失败时输出明确错误信息，不生成错误模型。
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import operator as op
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
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism
from OCP.gp import gp_Dir, gp_Pnt, gp_Trsf, gp_Vec, gp_Ax2
from OCP.Message import Message_ProgressRange
from OCP.RWGltf import RWGltf_CafWriter
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TColStd import TColStd_IndexedDataMapOfStringString
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.TopoDS import TopoDS_Shape
from OCP.XCAFDoc import XCAFDoc_DocumentTool


ROOT = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = ROOT / "template.json"
DEFAULT_MATERIAL = ROOT / "examples" / "material-default.json"
DEFAULT_INSTANCE = ROOT / "examples" / "instance-default.json"
DEFAULT_OUTPUT = ROOT / "examples" / "output-default.step"
DEFAULT_GLB = ROOT / "examples" / "output-default.glb"
DEFAULT_VALIDATION_REPORT = ROOT / "examples" / "validation-report.json"
TEMPLATE_ID_ALIASES = {"tpl-003": "c-shaped-brace"}


Point2D = tuple[float, float]


class ParameterValidationError(ValueError):
    def __init__(self, report: dict[str, Any], report_path: Path) -> None:
        self.report = report
        self.report_path = report_path
        errors = [check["message"] for check in report["checks"] if check["status"] == "failed"]
        super().__init__("参数校验失败：" + "；".join(errors))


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


def _numeric(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


_AST_BINOPS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.truediv,
    ast.Mod: op.mod,
    ast.Pow: op.pow,
}
_AST_UNARYOPS = {ast.UAdd: op.pos, ast.USub: op.neg}
_AST_CMPOPS = {
    ast.Eq: op.eq,
    ast.NotEq: op.ne,
    ast.Lt: op.lt,
    ast.LtE: op.le,
    ast.Gt: op.gt,
    ast.GtE: op.ge,
    ast.Is: op.is_,
    ast.IsNot: op.is_not,
}
_AST_BOOLOPS = {
    ast.And: all,
    ast.Or: any,
}


def _eval_expr(node: ast.AST, variables: dict[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_expr(node.body, variables)
    if isinstance(node, ast.Constant):
        if node.value is None:
            return None
        if isinstance(node.value, bool):
            return node.value
        if isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node.value, str):
            return node.value
        raise ValueError(f"unsupported constant: {node.value!r}")
    if isinstance(node, ast.Name):
        name = node.id
        if name == "null" or name == "None":
            return None
        if name == "true":
            return True
        if name == "false":
            return False
        if name == "min":
            return min
        if name == "max":
            return max
        if name not in variables:
            raise ValueError(f"unknown variable in expression: {name}")
        return variables[name]
    if isinstance(node, ast.BinOp):
        handler = _AST_BINOPS.get(type(node.op))
        if handler is None:
            raise ValueError(f"unsupported operator: {type(node.op).__name__}")
        return handler(_eval_expr(node.left, variables), _eval_expr(node.right, variables))
    if isinstance(node, ast.UnaryOp):
        handler = _AST_UNARYOPS.get(type(node.op))
        if handler is None:
            raise ValueError(f"unsupported unary operator: {type(node.op).__name__}")
        return handler(_eval_expr(node.operand, variables))
    if isinstance(node, ast.Compare):
        left = _eval_expr(node.left, variables)
        for op_node, comparator in zip(node.ops, node.comparators):
            handler = _AST_CMPOPS.get(type(op_node))
            if handler is None:
                raise ValueError(f"unsupported comparison operator: {type(op_node).__name__}")
            right = _eval_expr(comparator, variables)
            if not handler(left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.BoolOp):
        handler = _AST_BOOLOPS.get(type(node.op))
        if handler is None:
            raise ValueError(f"unsupported boolean operator: {type(node.op).__name__}")
        return handler(_eval_expr(value, variables) for value in node.values)
    if isinstance(node, ast.Call):
        func = _eval_expr(node.func, variables)
        if func not in (min, max):
            raise ValueError(f"unsupported function call: {node.func.id if hasattr(node.func, 'id') else node.func}")
        args = [_eval_expr(arg, variables) for arg in node.args]
        return func(args)
    raise ValueError(f"unsupported expression node: {type(node).__name__}")


def eval_expression(expression: str, variables: dict[str, Any]) -> Any:
    numeric_vars = {}
    for k, v in variables.items():
        num = _numeric(v)
        if num is not None:
            numeric_vars[k] = num
        else:
            numeric_vars[k] = v
    py_expr = expression.replace("&&", " and ").replace("||", " or ").replace("===", "==").replace("!==", "!=")
    tree = ast.parse(py_expr, mode="eval")
    return _eval_expr(tree, numeric_vars)


def merge_parameters(
    template: dict[str, Any],
    material: dict[str, Any],
    instance: dict[str, Any],
) -> dict[str, Any]:
    if canonical_template_id(instance.get("templateId")) != canonical_template_id(template.get("templateId")):
        raise ValueError("instance templateId does not match template.json")
    if instance.get("materialId") != material.get("materialId"):
        raise ValueError("instance materialId does not match material-default.json")

    parameters = template_defaults(template)
    parameters.update(instance.get("parameters", {}))

    field_mapping = template.get("materialBinding", {}).get("fieldMapping", {})
    for field in template.get("materialBinding", {}).get("readFields", []):
        if field not in material:
            raise ValueError(f"material record is missing required field: {field}")
        target = field_mapping.get(field, field)
        parameters[target] = material[field]

    surface = material.get("surfaceTreatment")
    if surface is not None:
        parameters["surfaceTreatment"] = surface

    standard_data = material.get("profileStandardData", {})
    if "outerRadius" not in standard_data:
        raise ValueError("material profileStandardData.outerRadius is required")
    parameters["outerRadius"] = float(standard_data["outerRadius"])
    thickness = float(parameters["wallThickness"])
    parameters["innerRadius"] = float(
        standard_data.get(
            "innerRadius",
            max(parameters["outerRadius"] - thickness, 0.0),
        )
    )
    parameters["neutralBendRadius"] = parameters["outerRadius"] - thickness / 2.0

    height = float(parameters["sectionHeight"])
    width = float(parameters["flangeWidth"])
    lip = float(parameters["lipHeight"])
    parameters["innerHeight"] = height - 2.0 * thickness
    parameters["flangeClearWidth"] = width - thickness
    parameters["lipClearHeight"] = max(lip - thickness, 0.0)
    parameters["holePitch"] = float(parameters["length"]) - 2.0 * float(parameters["holeEdgeDistance"])
    parameters["developedLength"] = _developed_length(parameters)
    parameters["lengthAxis"] = "X"
    parameters["sectionOrientation"] = "YZ"
    parameters["openSide"] = "-Y"
    parameters["holeCount"] = 2
    parameters["holeAxis"] = "Y"

    return parameters


def _unit(vector: Point2D) -> Point2D:
    length = math.hypot(vector[0], vector[1])
    if length < 1e-12:
        raise ValueError("Polyline contains duplicate adjacent points.")
    return (vector[0] / length, vector[1] / length)


def _left_normal(unit_vector: Point2D) -> Point2D:
    return (-unit_vector[1], unit_vector[0])


def _line_intersection(
    point_a: Point2D,
    direction_a: Point2D,
    point_b: Point2D,
    direction_b: Point2D,
) -> Point2D | None:
    cross = direction_a[0] * direction_b[1] - direction_a[1] * direction_b[0]
    if abs(cross) < 1e-12:
        return None
    delta = (point_b[0] - point_a[0], point_b[1] - point_a[1])
    t = (delta[0] * direction_b[1] - delta[1] * direction_b[0]) / cross
    return (point_a[0] + t * direction_a[0], point_a[1] + t * direction_a[1])


def _deduplicate_points(points: list[Point2D], tolerance: float = 1e-9) -> list[Point2D]:
    if not points:
        return []
    result = [points[0]]
    for point in points[1:]:
        prev = result[-1]
        if math.hypot(point[0] - prev[0], point[1] - prev[1]) > tolerance:
            result.append(point)
    return result


def _offset_side(points: list[Point2D], distance: float, side: float) -> list[Point2D]:
    points = _deduplicate_points(points)
    if len(points) < 2:
        return list(points)
    directions = [_unit((points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])) for i in range(len(points) - 1)]
    normals = [_left_normal(d) for d in directions]
    offsets: list[Point2D] = []

    for index, point in enumerate(points):
        if index == 0:
            normal = normals[0]
            offsets.append((point[0] + side * distance * normal[0], point[1] + side * distance * normal[1]))
            continue
        if index == len(points) - 1:
            normal = normals[-1]
            offsets.append((point[0] + side * distance * normal[0], point[1] + side * distance * normal[1]))
            continue

        prev_direction = directions[index - 1]
        next_direction = directions[index]
        prev_normal = normals[index - 1]
        next_normal = normals[index]
        prev_point = (
            point[0] + side * distance * prev_normal[0],
            point[1] + side * distance * prev_normal[1],
        )
        next_point = (
            point[0] + side * distance * next_normal[0],
            point[1] + side * distance * next_normal[1],
        )
        intersection = _line_intersection(prev_point, prev_direction, next_point, next_direction)
        offsets.append(intersection if intersection is not None else next_point)

    return offsets


def _thick_polyline_polygon(points: list[Point2D], thickness: float) -> list[Point2D]:
    half = thickness / 2.0
    left = _offset_side(points, half, 1)
    right = _offset_side(points, half, -1)
    return left + list(reversed(right))


def _quadratic_bezier(start: Point2D, control: Point2D, end: Point2D, samples: int = 8) -> list[Point2D]:
    result: list[Point2D] = []
    for sample in range(1, samples + 1):
        t = sample / samples
        mt = 1 - t
        result.append(
            (
                mt * mt * start[0] + 2 * mt * t * control[0] + t * t * end[0],
                mt * mt * start[1] + 2 * mt * t * control[1] + t * t * end[1],
            )
        )
    return result


def _rounded_centerline(points: list[Point2D], radius: float, samples: int = 8) -> list[Point2D]:
    if len(points) < 3 or radius <= 1e-9:
        return list(points)

    rounded: list[Point2D] = [points[0]]
    for index in range(1, len(points) - 1):
        prev_point = points[index - 1]
        point = points[index]
        next_point = points[index + 1]
        in_vec = (point[0] - prev_point[0], point[1] - prev_point[1])
        out_vec = (next_point[0] - point[0], next_point[1] - point[1])
        in_len = math.hypot(in_vec[0], in_vec[1])
        out_len = math.hypot(out_vec[0], out_vec[1])
        trim = min(radius, in_len * 0.45, out_len * 0.45)
        if trim <= 1e-9:
            rounded.append(point)
            continue

        in_unit = (in_vec[0] / in_len, in_vec[1] / in_len)
        out_unit = (out_vec[0] / out_len, out_vec[1] / out_len)
        start = (point[0] - in_unit[0] * trim, point[1] - in_unit[1] * trim)
        end = (point[0] + out_unit[0] * trim, point[1] + out_unit[1] * trim)

        if math.hypot(rounded[-1][0] - start[0], rounded[-1][1] - start[1]) > 1e-9:
            rounded.append(start)
        rounded.extend(_quadratic_bezier(start, point, end, samples))
        rounded.append(end)

    rounded.append(points[-1])
    return rounded


def _section_centerline(params: dict[str, Any]) -> list[Point2D]:
    w = float(params["flangeWidth"])
    h = float(params["sectionHeight"])
    t = float(params["wallThickness"])
    lip = float(params["lipHeight"])
    rn = float(params["neutralBendRadius"])

    half_h = h / 2.0
    half_t = t / 2.0
    y_web_mid = w - half_t
    y_open_mid = half_t
    z_flange_mid_top = half_h - half_t
    z_flange_mid_bot = -half_h + half_t

    trim = min(rn, t * 2.0, (w - t) * 0.4, (h - t) * 0.4)
    min_lip_segment = trim + half_t

    if lip > 1e-6:
        effective_lip = max(lip, min_lip_segment + half_t)
        lip_end_top_z = z_flange_mid_top - effective_lip
        lip_end_bot_z = z_flange_mid_bot + effective_lip
        base_points: list[Point2D] = [
            (y_open_mid, lip_end_top_z),
            (y_open_mid, z_flange_mid_top),
            (y_web_mid, z_flange_mid_top),
            (y_web_mid, z_flange_mid_bot),
            (y_open_mid, z_flange_mid_bot),
            (y_open_mid, lip_end_bot_z),
        ]
    else:
        base_points = [
            (y_open_mid, z_flange_mid_top),
            (y_web_mid, z_flange_mid_top),
            (y_web_mid, z_flange_mid_bot),
            (y_open_mid, z_flange_mid_bot),
        ]

    return _rounded_centerline(base_points, rn, samples=10)


def _polyline_length(points: list[Point2D]) -> float:
    return sum(
        math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])
        for i in range(len(points) - 1)
    )


def _developed_length(params: dict[str, Any]) -> float:
    centerline = _section_centerline(params)
    centerline_len = _polyline_length(centerline)
    w = float(params["flangeWidth"])
    h = float(params["sectionHeight"])
    t = float(params["wallThickness"])
    lip = float(params["lipHeight"])
    rn = float(params["neutralBendRadius"])

    if lip > 1e-6:
        straight = (h - 2 * t) + 2 * (w - t) + 2 * max(lip - t, 0.0)
    else:
        straight = (h - 2 * t) + 2 * (w - t)

    bend_count = 4 if lip > 1e-6 else 2
    arc_len = bend_count * (math.pi / 2.0) * rn
    approx = straight + arc_len

    return max(centerline_len, approx * 0.98)


def _make_prism_from_yz_polygon(yz_points: list[Point2D], length: float) -> TopoDS_Shape:
    polygon = BRepBuilderAPI_MakePolygon()
    points = _deduplicate_points(yz_points)
    if len(points) < 3:
        raise ValueError(f"section polygon has too few points: {len(points)}")
    for y, z in points:
        polygon.Add(gp_Pnt(0.0, y, z))
    polygon.Close()
    wire = polygon.Wire()
    face = BRepBuilderAPI_MakeFace(wire).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(length, 0.0, 0.0)).Shape()


def validate_parameters(
    template: dict[str, Any],
    material: dict[str, Any],
    instance: dict[str, Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add_check(
        check_id: str,
        passed: bool,
        message: str,
        details: dict[str, Any] | None = None,
        source: str = "generator",
    ) -> None:
        checks.append(
            {
                "id": check_id,
                "status": "passed" if passed else "failed",
                "message": message,
                "source": source,
                "details": details or {},
            }
        )

    template_id = canonical_template_id(template.get("templateId"))
    instance_template_id = canonical_template_id(instance.get("templateId"))
    add_check(
        "template-id-match",
        instance_template_id == template_id,
        "实例 templateId 与模板一致。" if instance_template_id == template_id else f"实例 templateId '{instance_template_id}' 与模板 '{template_id}' 不一致。",
        {"templateId": template_id, "instanceTemplateId": instance_template_id},
    )

    material_id = material.get("materialId")
    instance_material_id = instance.get("materialId")
    add_check(
        "material-id-match",
        bool(material_id) and instance_material_id == material_id,
        "实例已绑定有效材料库记录。" if bool(material_id) and instance_material_id == material_id else f"实例 materialId '{instance_material_id}' 未匹配材料记录 '{material_id}'。",
        {"materialId": material_id, "instanceMaterialId": instance_material_id},
        "template.materialBinding",
    )

    numeric_parameter_names = [
        "length", "sectionHeight", "flangeWidth", "lipHeight", "wallThickness",
        "materialStripWidth", "stockLength", "outerRadius", "innerRadius", "neutralBendRadius",
        "innerHeight", "flangeClearWidth", "lipClearHeight", "developedLength",
        "holeDiameter", "holeEdgeDistance", "holePitch",
    ]
    invalid_numeric = [name for name in numeric_parameter_names if _numeric(params.get(name)) is None]
    add_check(
        "numeric-parameters",
        not invalid_numeric,
        "所有几何与孔位数值参数均有效。" if not invalid_numeric else f"以下参数缺失或不是有限数值：{', '.join(invalid_numeric)}。",
        {"invalidParameters": invalid_numeric},
    )

    for rule in template.get("validationRules", []):
        rule_id = str(rule.get("id") or "unnamed-template-rule")
        rule_type = rule.get("type")
        message = str(rule.get("message") or f"模板规则 {rule_id} 校验失败。")
        if rule_type == "range":
            parameter = str(rule.get("parameter") or "")
            value = _numeric(params.get(parameter))
            passed = value is not None
            if passed and "min" in rule:
                passed = value >= float(rule["min"])
            if passed and "minExclusive" in rule:
                passed = value > float(rule["minExclusive"])
            if passed and "max" in rule:
                passed = value <= float(rule["max"])
            if passed and "maxExclusive" in rule:
                passed = value < float(rule["maxExclusive"])
            add_check(
                rule_id,
                passed,
                f"{message} 当前值：{params.get(parameter)!r}。" if not passed else f"{parameter} 通过模板范围校验。",
                {"parameter": parameter, "value": params.get(parameter), "rule": rule},
                "template.validationRules",
            )
        elif rule_type == "enum":
            parameter = str(rule.get("parameter") or "")
            allowed = list(rule.get("allowed") or [])
            passed = params.get(parameter) in allowed
            add_check(
                rule_id,
                passed,
                f"{message} 当前值：{params.get(parameter)!r}。" if not passed else f"{parameter} 通过模板枚举校验。",
                {"parameter": parameter, "value": params.get(parameter), "allowed": allowed},
                "template.validationRules",
            )
        elif rule_type == "computed":
            expression = str(rule.get("expression") or "")
            try:
                result = eval_expression(expression, params)
                passed = bool(result)
            except (ValueError, TypeError, ZeroDivisionError, KeyError) as error:
                passed = False
                message = f"{message} 表达式求值错误：{error}"
            add_check(
                rule_id,
                passed,
                message if not passed else f"计算表达式 '{expression}' 通过校验。",
                {"expression": expression, "rule": rule},
                "template.validationRules",
            )
        else:
            add_check(
                rule_id,
                False,
                f"未知的校验规则类型：{rule_type}",
                {"rule": rule},
                "template.validationRules",
            )

    for rule in template.get("materialBinding", {}).get("rules", []):
        rule_id = str(rule.get("id") or "unnamed-material-rule")
        message = str(rule.get("message") or f"原料规则 {rule_id} 校验通过。")
        check_expr = str(rule.get("check") or "true")
        try:
            mat_params = dict(params)
            mat_params["materialType"] = material.get("materialType")
            mat_params["profileStandardData"] = material.get("profileStandardData")
            result = eval_expression(check_expr, mat_params)
            passed = bool(result)
        except (ValueError, TypeError, ZeroDivisionError, KeyError) as error:
            passed = False
            message = f"{message} 表达式求值错误：{error}"
        add_check(rule_id, passed, message, {"rule": rule}, "template.materialBinding.rules")

    failed_count = sum(check["status"] == "failed" for check in checks)
    passed_count = len(checks) - failed_count
    return {
        "schemaVersion": "0.1.0",
        "templateId": template_id,
        "templateVersion": template.get("templateVersion"),
        "instanceId": instance.get("instanceId"),
        "materialId": material_id,
        "checkedAt": datetime.now(timezone.utc).isoformat(),
        "status": "failed" if failed_count else "passed",
        "modelGenerated": False,
        "summary": {"total": len(checks), "passed": passed_count, "failed": failed_count},
        "computed": {
            "innerHeight": params.get("innerHeight"),
            "flangeClearWidth": params.get("flangeClearWidth"),
            "lipClearHeight": params.get("lipClearHeight"),
            "outerRadius": params.get("outerRadius"),
            "innerRadius": params.get("innerRadius"),
            "neutralBendRadius": params.get("neutralBendRadius"),
            "developedLength": params.get("developedLength"),
            "holePitch": params.get("holePitch"),
        },
        "checks": checks,
    }


def write_validation_report(report: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def validate_or_raise(
    template: dict[str, Any],
    material: dict[str, Any],
    instance: dict[str, Any],
    params: dict[str, Any],
    report_path: Path,
) -> dict[str, Any]:
    report = validate_parameters(template, material, instance, params)
    write_validation_report(report, report_path)
    if report["status"] != "passed":
        raise ParameterValidationError(report, report_path)
    return report


def resolve_hole_positions(
    hole_system: dict[str, Any], parameters: dict[str, Any]
) -> list[dict[str, float]]:
    numeric = {k: float(v) for k, v in parameters.items() if isinstance(v, (int, float))}

    diameter_param = hole_system["diameterParameter"]
    diameter = float(parameters[diameter_param])
    axis = str(hole_system.get("axis", "Y"))
    center_z = float(hole_system.get("centerZ", 0.0))
    center_y_expr = hole_system.get("centerYExpression", "flangeWidth - wallThickness / 2")
    center_y = float(eval_expression(center_y_expr, numeric))

    positions: list[float] = []
    for pos in hole_system.get("positions", []):
        x = eval_expression(pos["xExpression"], numeric)
        positions.append(float(x))

    pattern = hole_system.get("pattern", {})
    if pattern.get("type") == "two-end-symmetric":
        expected = [
            float(parameters[pattern["edgeDistanceParameter"]]),
            float(parameters["length"])
            - float(parameters[pattern["edgeDistanceParameter"]]),
        ]
        if sorted(round(p, 6) for p in positions) != sorted(round(e, 6) for e in expected):
            raise ValueError(
                "holeSystem positions do not match two-end-symmetric pattern: "
                f"{positions} vs {expected}"
            )

    count_param = hole_system.get("countParameter")
    if count_param is not None:
        expected_count = int(parameters[count_param])
        if len(positions) != expected_count:
            raise ValueError(
                f"hole count mismatch: positions={len(positions)} "
                f"vs {count_param}={expected_count}"
            )

    return [
        {"x": x, "y": center_y, "z": center_z, "axis": axis, "diameter": diameter}
        for x in positions
    ]


def build_hole_cutter(position: dict[str, float], parameters: dict[str, Any]) -> TopoDS_Shape:
    diameter = float(position["diameter"])
    radius = diameter / 2.0
    thickness = float(parameters["wallThickness"])
    width = float(parameters["flangeWidth"])
    margin = max(diameter, thickness, 5.0)

    base_y = float(position["y"]) - margin
    extent = 2.0 * margin + thickness + diameter

    axis = gp_Ax2(
        gp_Pnt(float(position["x"]), base_y, float(position["z"])),
        gp_Dir(0.0, 1.0, 0.0),
    )
    cylinder = BRepPrimAPI_MakeCylinder(axis, radius, extent).Shape()
    if cylinder.IsNull():
        raise RuntimeError("failed to build hole cutter cylinder")
    return cylinder


def apply_hole_systems(
    solid: TopoDS_Shape,
    template: dict[str, Any],
    parameters: dict[str, Any],
) -> tuple[TopoDS_Shape, list[dict[str, Any]]]:
    hole_systems = template.get("holeSystems", [])
    resolved_holes: list[dict[str, Any]] = []
    result = solid

    for hole_system in hole_systems:
        if hole_system.get("holeType") != "through-hole":
            raise ValueError(
                f"unsupported holeType: {hole_system.get('holeType')}"
            )
        positions = resolve_hole_positions(hole_system, parameters)
        for position in positions:
            cutter = build_hole_cutter(position, parameters)
            cut = BRepAlgoAPI_Cut(result, cutter)
            cut.Build()
            if not cut.IsDone() or cut.Shape().IsNull():
                raise RuntimeError(
                    f"failed to subtract hole at x={position['x']}"
                )
            result = cut.Shape()
            resolved_holes.append(
                {
                    "holeSystemId": hole_system["holeSystemId"],
                    "x": position["x"],
                    "y": position["y"],
                    "z": position["z"],
                    "axis": position["axis"],
                    "diameter": position["diameter"],
                }
            )

    return result, resolved_holes


def build_c_channel(parameters: dict[str, Any]) -> TopoDS_Shape:
    length = float(parameters["length"])
    thickness = float(parameters["wallThickness"])

    centerline = _section_centerline(parameters)
    polygon = _thick_polyline_polygon(centerline, thickness)
    return _make_prism_from_yz_polygon(polygon, length)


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
    linear_deflection_mm: float = 0.15,
    angular_deflection: float = 0.4,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cad_to_glb = gp_Trsf()
    cad_to_glb.SetValues(
        0.001, 0.0, 0.0, 0.0,
        0.0, 0.001, 0.0, 0.0,
        0.0, 0.0, 0.001, 0.0,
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
        raise RuntimeError("failed to mesh shape for GLB export.")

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
        raise RuntimeError(f"failed to write GLB file: {output_path}")


def glb_bounding_box_mm(output_path: Path) -> dict[str, float]:
    payload = output_path.read_bytes()
    if len(payload) < 20 or payload[:4] != b"glTF":
        raise ValueError(f"Not a GLB file: {output_path}")
    version, total_length = struct.unpack_from("<II", payload, 4)
    if version != 2 or total_length != len(payload):
        raise ValueError(f"Invalid GLB v2 header: {output_path}")

    json_length, json_type = struct.unpack_from("<I4s", payload, 12)
    if json_type != b"JSON":
        raise ValueError(f"Invalid GLB JSON chunk: {output_path}")
    gltf = json.loads(payload[20 : 20 + json_length].decode("utf-8").rstrip(" \t\r\n\0"))

    min_x = min_y = min_z = float("inf")
    max_x = max_y = max_z = float("-inf")
    for accessor in gltf.get("accessors", []):
        if "min" in accessor and "max" in accessor:
            amin = accessor["min"]
            amax = accessor["max"]
            if len(amin) >= 3 and len(amax) >= 3:
                min_x = min(min_x, amin[0])
                min_y = min(min_y, amin[1])
                min_z = min(min_z, amin[2])
                max_x = max(max_x, amax[0])
                max_y = max(max_y, amax[1])
                max_z = max(max_z, amax[2])

    return {
        "minX": min_x * 1000.0,
        "minY": min_y * 1000.0,
        "minZ": min_z * 1000.0,
        "maxX": max_x * 1000.0,
        "maxY": max_y * 1000.0,
        "maxZ": max_z * 1000.0,
        "sizeX": (max_x - min_x) * 1000.0,
        "sizeY": (max_y - min_y) * 1000.0,
        "sizeZ": (max_z - min_z) * 1000.0,
    }


def load_and_build(
    template_path: Path = DEFAULT_TEMPLATE,
    material_path: Path = DEFAULT_MATERIAL,
    instance_path: Path = DEFAULT_INSTANCE,
    validation_report_path: Path = DEFAULT_VALIDATION_REPORT,
) -> tuple[TopoDS_Shape, dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    template = read_json(template_path)
    material = read_json(material_path)
    instance = read_json(instance_path)
    parameters = merge_parameters(template, material, instance)
    validation_report = validate_or_raise(template, material, instance, parameters, validation_report_path)
    solid = build_c_channel(parameters)
    solid, resolved_holes = apply_hole_systems(solid, template, parameters)
    return solid, parameters, resolved_holes, validation_report


def gen_step() -> TopoDS_Shape:
    shape, _, _, _ = load_and_build()
    return shape


def preview_parameters(template: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    parameters = template_defaults(template)
    for name, value in overrides.items():
        if value not in (None, ""):
            parameters[name] = value

    wall = float(parameters.get("wallThickness") or parameters.get("thickness") or 1.5)
    parameters.setdefault("length", 3000)
    parameters.setdefault("sectionHeight", 40)
    parameters.setdefault("flangeWidth", 30)
    parameters.setdefault("lipHeight", 5)
    parameters.setdefault("holeDiameter", 12)
    parameters.setdefault("holeEdgeDistance", 20)
    parameters.setdefault("stockLength", max(float(parameters["length"]), 6000.0))
    parameters.setdefault("materialStripWidth", 125)
    parameters.setdefault("materialGrade", "Q235")
    parameters.setdefault("materialCategory", "cold-formed-steel")
    parameters.setdefault("materialType", "strip-steel")
    parameters.setdefault("surfaceTreatment", "none")
    parameters.setdefault("profileStandard", "preview-cold-formed-channel-standard")
    parameters["wallThickness"] = wall
    parameters["outerRadius"] = float(parameters.get("outerRadius") or wall * 2.0)
    parameters["innerRadius"] = float(
        parameters.get("innerRadius")
        if parameters.get("innerRadius") not in (None, "")
        else max(parameters["outerRadius"] - wall, 0.0)
    )
    parameters["neutralBendRadius"] = float(
        parameters.get("neutralBendRadius")
        if parameters.get("neutralBendRadius") not in (None, "")
        else parameters["outerRadius"] - wall / 2.0
    )
    parameters["innerHeight"] = float(parameters["sectionHeight"]) - 2.0 * wall
    parameters["flangeClearWidth"] = float(parameters["flangeWidth"]) - wall
    parameters["lipClearHeight"] = max(float(parameters["lipHeight"]) - wall, 0.0)
    parameters["holePitch"] = float(parameters["length"]) - 2.0 * float(parameters["holeEdgeDistance"])
    parameters["developedLength"] = _developed_length(parameters)
    parameters["lengthAxis"] = "X"
    parameters["sectionOrientation"] = "YZ"
    parameters["openSide"] = "-Y"
    parameters["holeCount"] = 2
    parameters["holeAxis"] = "Y"
    return parameters


def generate_preview(
    template_path: Path,
    parameters_path: Path,
    glb_path: Path,
) -> dict[str, Any]:
    template = read_json(template_path)
    parameters = preview_parameters(template, read_json(parameters_path))
    solid = build_c_channel(parameters)
    solid, resolved_holes = apply_hole_systems(solid, template, parameters)
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    export_glb(solid, glb_path)
    return {
        "status": "ok",
        "mode": "preview",
        "glb": str(glb_path),
        "templateId": template.get("templateId"),
        "resolvedHoleCount": len(resolved_holes),
        "boundingBox": shape_bounding_box(solid),
        "glbBoundingBox": glb_bounding_box_mm(glb_path),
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
        output_dir / "studio-validation-report.json",
    )


def generate(
    template_path: Path = DEFAULT_TEMPLATE,
    material_path: Path = DEFAULT_MATERIAL,
    instance_path: Path = DEFAULT_INSTANCE,
    output_path: Path = DEFAULT_OUTPUT,
    glb_path: Path = DEFAULT_GLB,
    validation_report_path: Path = DEFAULT_VALIDATION_REPORT,
) -> dict[str, Any]:
    template = read_json(template_path)
    material = read_json(material_path)
    instance = read_json(instance_path)
    parameters = merge_parameters(template, material, instance)
    validation_report = validate_or_raise(template, material, instance, parameters, validation_report_path)

    solid = build_c_channel(parameters)
    solid, resolved_holes = apply_hole_systems(solid, template, parameters)

    export_step(solid, output_path)
    export_glb(solid, glb_path)

    validation_report["modelGenerated"] = True
    validation_report["assets"] = {
        "step": str(output_path),
        "glb": str(glb_path),
    }
    write_validation_report(validation_report, validation_report_path)

    return {
        "status": "ok",
        "output": str(output_path),
        "glb": str(glb_path),
        "validationReport": str(validation_report_path),
        "templateId": template["templateId"],
        "templateVersion": template.get("templateVersion"),
        "materialId": material["materialId"],
        "resolvedHoles": resolved_holes,
        "resolvedParameters": {
            "length": parameters["length"],
            "stockLength": parameters["stockLength"],
            "sectionHeight": parameters["sectionHeight"],
            "flangeWidth": parameters["flangeWidth"],
            "lipHeight": parameters["lipHeight"],
            "wallThickness": parameters["wallThickness"],
            "materialStripWidth": parameters["materialStripWidth"],
            "materialGrade": parameters["materialGrade"],
            "materialCategory": parameters["materialCategory"],
            "surfaceTreatment": parameters.get("surfaceTreatment"),
            "profileStandard": parameters["profileStandard"],
            "outerRadius": parameters["outerRadius"],
            "innerRadius": parameters["innerRadius"],
            "neutralBendRadius": parameters["neutralBendRadius"],
            "innerHeight": parameters["innerHeight"],
            "flangeClearWidth": parameters["flangeClearWidth"],
            "lipClearHeight": parameters["lipClearHeight"],
            "developedLength": parameters["developedLength"],
            "holeDiameter": parameters["holeDiameter"],
            "holeEdgeDistance": parameters["holeEdgeDistance"],
            "holePitch": parameters["holePitch"],
        },
        "parameterSources": {
            "length": "instance",
            "sectionHeight": "instance",
            "flangeWidth": "instance",
            "lipHeight": "instance",
            "holeDiameter": "instance",
            "holeEdgeDistance": "instance",
            "stockLength": "material",
            "wallThickness": "material",
            "materialStripWidth": "material",
            "materialGrade": "material",
            "materialCategory": "material",
            "profileStandard": "material",
            "outerRadius": "computed-from-material-standard",
            "innerRadius": "computed-from-material-standard",
            "neutralBendRadius": "computed",
            "innerHeight": "computed",
            "flangeClearWidth": "computed",
            "lipClearHeight": "computed",
            "developedLength": "computed",
            "holePitch": "computed",
        },
        "boundingBox": shape_bounding_box(solid),
        "glbBoundingBox": glb_bounding_box_mm(glb_path),
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Generate a C-shaped brace model."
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
                        {"id": check["id"], "message": check["message"]}
                        for check in error.report["checks"]
                        if check["status"] == "failed"
                    ],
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
