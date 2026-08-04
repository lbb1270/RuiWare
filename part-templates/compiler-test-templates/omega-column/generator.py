from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_Transform
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.Message import Message_ProgressRange
from OCP.RWGltf import RWGltf_CafWriter
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TColStd import TColStd_IndexedDataMapOfStringString
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.TopoDS import TopoDS_Compound, TopoDS_Shape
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
DEFAULT_DRAWING_PREVIEW = ROOT / "examples" / "drawing-preview.svg"

THICKNESS_MIN_MM = 0.5
THICKNESS_MAX_MM = 6.0
ALLOWED_MATERIAL_CATEGORIES = {"cold_formed_thin_walled_steel"}
RUIWARE_COLD_FORMED_TYPES = {
    "C型钢",
    "U型钢",
    "Ω型钢",
    "Ω型立柱",
    "型钢",
    "带钢",
    "钢带",
    "冷弯型钢",
    "冷弯薄壁型钢",
}
TEMPLATE_ID_ALIASES = {"tpl-001": "omega-column"}


class ParameterValidationError(ValueError):
    def __init__(self, report: dict[str, Any], report_path: Path) -> None:
        self.report = report
        self.report_path = report_path
        errors = [check["message"] for check in report["checks"] if check["status"] == "failed"]
        super().__init__("参数校验失败：" + "；".join(errors))


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def default_template_parameters(template: dict[str, Any]) -> dict[str, Any]:
    params = dict(template.get("defaultParameters", {}))
    for key, definition in template.get("parameters", {}).items():
        if "default" in definition and key not in params:
            params[key] = definition["default"]
    return params


def compute_hole_count(
    height: float,
    top_reserve: float,
    first_offset: float,
    pitch: float,
    enabled: bool = True,
    hole_height: float = 0.0,
) -> int:
    if not enabled:
        return 0
    if pitch <= 0:
        return -1
    available = height - max(top_reserve, hole_height / 2) - first_offset
    if available < 0:
        return 0
    return int(available // pitch) + 1


def face12_diamond_first_center(params: dict[str, Any]) -> float:
    if params.get("face12HoleMode") == "all_diamond":
        return float(params["face12FirstHoleOffset"])
    return float(params["face12FirstHoleOffset"]) + float(params["holePitch"]) / 2


def face3_round_first_center(params: dict[str, Any]) -> float:
    return float(params["face3FirstHoleOffset"]) + float(params["holePitch"]) / 2


def face4_straight_width(params: dict[str, Any]) -> float:
    return float(params.get("face4Width", 15.0))


def merge_parameters(
    template: dict[str, Any],
    material: dict[str, Any],
    instance: dict[str, Any],
) -> dict[str, Any]:
    material = normalize_material_record(material)
    params = default_template_parameters(template)
    params.update(instance.get("parameters", {}))

    material_fields = {
        "materialId": material.get("materialId"),
        "materialCategory": material.get("category"),
        "rawWidth": material.get("rawWidth"),
        "materialGrade": material.get("materialGrade"),
        "surfaceTreatment": material.get("surfaceTreatment"),
        "thickness": material.get("thickness"),
        "neutralBendRadius": material.get("neutralBendRadius"),
        "yieldStrength": material.get("yieldStrength"),
        "tensileStrength": material.get("tensileStrength"),
        "elasticModulus": material.get("elasticModulus"),
        "poissonRatio": material.get("poissonRatio"),
        "density": material.get("density"),
        "minimumHoleEdgeDistance": material.get("minimumHoleEdgeDistance"),
        "minimumHoleToBendLineDistance": material.get("minimumHoleToBendLineDistance"),
        "cutAllowance": material.get("cutAllowance"),
    }
    params.update({key: value for key, value in material_fields.items() if value is not None})

    return params


def update_computed_parameters(params: dict[str, Any]) -> None:

    height = float(params["height"])
    top_reserve = float(params.get("topReserve", 0))
    pitch = float(params["holePitch"])
    round_height = float(params["roundHoleDiameter"])
    diamond_height = float(params["diamondHoleHeight"])
    trapezoid_height = float(params["trapezoidHoleHeight"])
    face12_round_count = compute_hole_count(
        height,
        top_reserve,
        float(params["face12FirstHoleOffset"]),
        pitch,
        enabled=True,
        hole_height=diamond_height if params.get("face12HoleMode") == "all_diamond" else round_height,
    )
    if params.get("face12HoleMode") == "all_diamond":
        params["face12HoleCount"] = face12_round_count
    else:
        diamond_center_offset = face12_diamond_first_center(params)
        params["face12HoleCount"] = face12_round_count + compute_hole_count(
            height, top_reserve, diamond_center_offset, pitch, enabled=True, hole_height=diamond_height
        )
    if params.get("face3HoleMode") == "none":
        params["face3HoleCount"] = 0
    elif params.get("face3HoleMode") == "all_round":
        params["face3HoleCount"] = compute_hole_count(
            height, top_reserve, float(params["face3FirstHoleOffset"]), pitch, hole_height=round_height
        )
    else:
        params["face3HoleCount"] = compute_hole_count(
            height, top_reserve, float(params["face3FirstHoleOffset"]), pitch, hole_height=trapezoid_height
        ) + compute_hole_count(
            height, top_reserve, face3_round_first_center(params), pitch, hole_height=round_height
        )
    params["face4HoleCount"] = compute_hole_count(
        height,
        top_reserve,
        float(params["face4FirstHoleOffset"]),
        pitch,
        enabled=params.get("face4HoleMode") != "none",
        hole_height=round_height,
    )


Point2D = tuple[float, float]


def _numeric(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def canonical_template_id(value: Any) -> str:
    text = str(value or "")
    return TEMPLATE_ID_ALIASES.get(text, text)


def normalize_material_record(material: dict[str, Any]) -> dict[str, Any]:
    """Accept both template example materials and RuiWare material-library rows."""
    if "materialId" in material and "rawWidth" in material:
        return material

    material_type = str(material.get("type") or material.get("category_group") or "")
    category = (
        "cold_formed_thin_walled_steel"
        if material_type in RUIWARE_COLD_FORMED_TYPES or "型钢" in material_type or "立柱" in material_type
        else material_type
    )
    thickness = material.get("thickness")
    return {
        **material,
        "materialId": material.get("materialId") or material.get("code") or material.get("id"),
        "materialName": material.get("materialName") or material.get("name") or material.get("code"),
        "category": material.get("category") or category,
        "rawWidth": material.get("rawWidth") or material.get("width") or material.get("length"),
        "materialGrade": material.get("materialGrade") or material.get("grade"),
        "surfaceTreatment": material.get("surfaceTreatment") or material.get("surface") or material.get("surfaceTreatmentName"),
        "surfaceTreatmentName": material.get("surfaceTreatmentName") or material.get("surface"),
        "thickness": thickness,
        "neutralBendRadius": material.get("neutralBendRadius") or thickness,
        "yieldStrength": material.get("yieldStrength"),
        "tensileStrength": material.get("tensileStrength"),
        "elasticModulus": material.get("elasticModulus"),
        "poissonRatio": material.get("poissonRatio"),
        "density": material.get("density"),
    }


def validate_parameters(
    template: dict[str, Any],
    material: dict[str, Any],
    instance: dict[str, Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    material = normalize_material_record(material)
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
        "material-required",
        bool(material_id) and instance_material_id == material_id,
        "实例已绑定有效材料库记录。" if bool(material_id) and instance_material_id == material_id else f"实例 materialId '{instance_material_id}' 未匹配材料记录 '{material_id}'。",
        {"materialId": material_id, "instanceMaterialId": instance_material_id},
        "template.materialBinding",
    )

    numeric_parameters = (
        "height", "topReserve", "holePitch", "sectionHeight", "sectionWidth", "openingWidth",
        "face3Width", "face4Width", "face5LipWidth", "thickness", "neutralBendRadius", "roundHoleDiameter",
        "diamondHoleHeight", "diamondHoleMiddleWidth", "diamondHoleEndWidth",
        "trapezoidHoleHeight", "trapezoidHoleStraightHeight", "trapezoidHoleTopWidth", "trapezoidHoleBottomWidth",
        "face12FirstHoleOffset", "face3FirstHoleOffset", "face4FirstHoleOffset",
        "face12HoleCenterSpacing", "face3HoleEdgeOffset", "face4HoleOpeningOffset",
    )
    invalid_numeric = [name for name in numeric_parameters if _numeric(params.get(name)) is None]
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
            add_check(rule_id, passed, f"{message} 当前值：{params.get(parameter)!r}。" if not passed else f"{parameter} 通过模板范围校验。", {"parameter": parameter, "value": params.get(parameter), "rule": rule}, "template.validationRules")
        elif rule_type == "enum":
            parameter = str(rule.get("parameter") or "")
            allowed = list(rule.get("allowed") or [])
            passed = params.get(parameter) in allowed
            add_check(rule_id, passed, f"{message} 当前值：{params.get(parameter)!r}。" if not passed else f"{parameter} 通过模板枚举校验。", {"parameter": parameter, "value": params.get(parameter), "allowed": allowed}, "template.validationRules")
        elif rule_type == "industryDefault":
            names = list(rule.get("parameters") or [])
            resolved = {name: params.get(name, "industry_default") for name in names}
            passed = all(value == "industry_default" or (_numeric(value) is not None and float(value) >= 0) for value in resolved.values())
            add_check(rule_id, passed, message if passed else f"{message} 校核阈值必须为非负数或 industry_default。", {"resolvedValues": resolved}, "template.validationRules")

    face3_width = _numeric(params.get("face3Width"))
    face4_width = _numeric(params.get("face4Width"))
    section_width_value = _numeric(params.get("sectionWidth"))
    width_sum_ok = (
        face3_width is not None
        and face4_width is not None
        and section_width_value is not None
        and face3_width >= 0
        and face4_width >= 0
        and face3_width + face4_width < section_width_value
    )
    add_check(
        "face3-face4-width-sum",
        width_sum_ok,
        "面3宽度与面4宽度之和小于截面总宽。" if width_sum_ok else "面3宽度与面4宽度之和需小于截面总宽。",
        {"face3Width": face3_width, "face4Width": face4_width, "sectionWidth": section_width_value},
        "template.validationRules",
    )

    category = params.get("materialCategory")
    add_check(
        "material-type",
        category in ALLOWED_MATERIAL_CATEGORIES,
        "原料类型为冷弯薄壁钢。" if category in ALLOWED_MATERIAL_CATEGORIES else f"不支持的原料类型：{category!r}，要求 cold_formed_thin_walled_steel。",
        {"actual": category, "allowed": sorted(ALLOWED_MATERIAL_CATEGORIES)},
    )

    thickness = _numeric(params.get("thickness"))
    thickness_ok = thickness is not None and THICKNESS_MIN_MM <= thickness <= THICKNESS_MAX_MM
    add_check(
        "thickness-range",
        thickness_ok,
        f"材料厚度在 {THICKNESS_MIN_MM}-{THICKNESS_MAX_MM} mm 范围内。" if thickness_ok else f"材料厚度必须在 {THICKNESS_MIN_MM}-{THICKNESS_MAX_MM} mm 范围内，当前值为 {params.get('thickness')!r}。",
        {"value": params.get("thickness"), "min": THICKNESS_MIN_MM, "max": THICKNESS_MAX_MM, "unit": "mm"},
    )

    calculated_developed_width: float | None = None
    if not invalid_numeric:
        try:
            calculated_developed_width = developed_blank_width(params)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            calculated_developed_width = None
    user_developed_width = _numeric(params.get("developedBlankWidth"))
    developed_width = user_developed_width if user_developed_width is not None else calculated_developed_width
    raw_width = _numeric(params.get("rawWidth"))
    width_ok = developed_width is not None and raw_width is not None and raw_width + 1e-9 >= developed_width
    add_check(
        "raw-width-vs-developed-width",
        width_ok,
        f"原料宽度 {raw_width:.3f} mm 满足展开宽度 {developed_width:.3f} mm。" if width_ok else f"原料宽度必须不小于展开宽度；当前原料宽度为 {params.get('rawWidth')!r} mm，计算展开宽度为 {developed_width!r} mm。",
        {"rawWidth": raw_width, "developedBlankWidth": developed_width, "calculatedDevelopedBlankWidth": calculated_developed_width, "unit": "mm"},
    )
    if developed_width is not None:
        params["developedBlankWidth"] = developed_width

    pitch = _numeric(params.get("holePitch"))
    round_height = _numeric(params.get("roundHoleDiameter")) or 0.0
    diamond_height = _numeric(params.get("diamondHoleHeight")) or 0.0
    trapezoid_height = _numeric(params.get("trapezoidHoleHeight")) or 0.0
    enabled_hole_heights = [diamond_height]
    if params.get("face12HoleMode") == "round_diamond_alternating":
        enabled_hole_heights.append(round_height)
    if params.get("face3HoleMode") == "all_round":
        enabled_hole_heights.append(round_height)
    elif params.get("face3HoleMode") == "trapezoid_round_alternating":
        enabled_hole_heights.extend((round_height, trapezoid_height))
    if params.get("face4HoleMode") == "all_round":
        enabled_hole_heights.append(round_height)
    maximum_hole_height = max(enabled_hole_heights, default=0.0)
    pitch_ok = pitch is not None and pitch > maximum_hole_height and maximum_hole_height > 0
    add_check(
        "hole-pitch-vs-hole-height",
        pitch_ok,
        f"孔距 {pitch:.3f} mm 大于最大启用孔高 {maximum_hole_height:.3f} mm。" if pitch_ok else f"孔距必须大于最大启用孔高；当前孔距为 {params.get('holePitch')!r} mm，最大孔高为 {maximum_hole_height} mm。",
        {"holePitch": pitch, "maximumEnabledHoleHeight": maximum_hole_height, "unit": "mm"},
    )

    height = _numeric(params.get("height"))
    top_reserve = _numeric(params.get("topReserve"))
    hole_streams: list[tuple[str, float, float]] = []
    if not invalid_numeric:
        if params.get("face12HoleMode") == "all_diamond":
            hole_streams.append(("face1/face2-diamond", float(params["face12FirstHoleOffset"]), diamond_height))
        elif params.get("face12HoleMode") == "round_diamond_alternating":
            hole_streams.append(("face1/face2-round", float(params["face12FirstHoleOffset"]), round_height))
            hole_streams.append(("face1/face2-diamond", face12_diamond_first_center(params), diamond_height))
        if params.get("face3HoleMode") == "all_round":
            hole_streams.append(("face3-round", float(params["face3FirstHoleOffset"]), round_height))
        elif params.get("face3HoleMode") == "trapezoid_round_alternating":
            hole_streams.append(("face3-trapezoid", float(params["face3FirstHoleOffset"]), trapezoid_height))
            hole_streams.append(("face3-round", face3_round_first_center(params), round_height))
        if params.get("face4HoleMode") != "none":
            hole_streams.append(("face4", float(params["face4FirstHoleOffset"]), round_height))

    end_details: list[dict[str, Any]] = []
    end_ok = bool(hole_streams) and height is not None and top_reserve is not None and pitch is not None and pitch > 0
    if end_ok:
        for stream_id, first_center, hole_height in hole_streams:
            count = compute_hole_count(height, top_reserve, first_center, pitch, hole_height=hole_height)
            last_center = first_center + (count - 1) * pitch if count > 0 else None
            stream_ok = (
                count > 0
                and first_center - hole_height / 2 >= -1e-9
                and last_center is not None
                and last_center <= height - top_reserve + 1e-9
                and last_center + hole_height / 2 <= height + 1e-9
            )
            end_ok = end_ok and stream_ok
            end_details.append({"stream": stream_id, "firstCenter": first_center, "lastCenter": last_center, "holeHeight": hole_height, "count": count, "valid": stream_ok})
    add_check(
        "first-hole-and-end-reserve",
        end_ok,
        "各启用孔列的首孔、末孔和顶部预留均位于立柱长度范围内。" if end_ok else "首孔或末孔超出立柱长度，或顶部预留使启用孔列无法放置完整孔型。",
        {"height": height, "topReserve": top_reserve, "streams": end_details},
    )

    face12_half_width = max(round_height, _numeric(params.get("diamondHoleMiddleWidth")) or 0.0, _numeric(params.get("diamondHoleEndWidth")) or 0.0) / 2
    face3_half_width = max(round_height, _numeric(params.get("trapezoidHoleTopWidth")) or 0.0, _numeric(params.get("trapezoidHoleBottomWidth")) or 0.0) / 2
    face4_half_width = round_height / 2
    face_clearances = {
        "face1/face2": float(params.get("sectionHeight", 0)) / 2 - float(params.get("face12HoleCenterSpacing", 0)) / 2 if not invalid_numeric else -1,
        "face3": min(float(params.get("face3HoleEdgeOffset", 0)), float(params.get("face3Width", 0)) - float(params.get("face3HoleEdgeOffset", 0))) if not invalid_numeric else -1,
        "face4": min(float(params.get("face4HoleOpeningOffset", 0)), face4_straight_width(params) - float(params.get("face4HoleOpeningOffset", 0))) if not invalid_numeric else -1,
    }
    required_half_widths = {"face1/face2": face12_half_width, "face3": face3_half_width, "face4": face4_half_width}
    face_ok = all(face_clearances[name] + 1e-9 >= required for name, required in required_half_widths.items())
    add_check(
        "holes-within-effective-faces",
        face_ok,
        "所有孔型横向包络均位于对应有效面边界内。" if face_ok else "至少一个孔型超出对应有效面边界，请检查孔宽、孔中心偏置和面宽参数。",
        {"availableHalfWidths": face_clearances, "requiredHalfWidths": required_half_widths, "unit": "mm"},
    )

    counts_ok = False
    count_details: dict[str, Any] = {}
    if not invalid_numeric and pitch_ok and end_ok:
        update_computed_parameters(params)
        counts = {
            "face12HoleCount": params["face12HoleCount"],
            "face3HoleCount": params["face3HoleCount"],
            "face4HoleCount": params["face4HoleCount"],
        }
        sequences = _hole_sequences(params)
        expected = {
            "face12HoleCount": len(sequences["face1"]),
            "face3HoleCount": len(sequences["face3_top"]),
            "face4HoleCount": len(sequences["face4_top"]),
        }
        maximum_reasonable = max(1, int(height // pitch) + 2) * 2 if height is not None and pitch else 0
        counts_ok = all(isinstance(value, int) and 0 <= value <= maximum_reasonable for value in counts.values()) and counts == expected
        count_details = {"computed": counts, "sequenceCounts": expected, "maximumReasonable": maximum_reasonable}
    add_check(
        "hole-count-non-negative",
        counts_ok,
        "长度变化后的孔数量为非负整数，且与实际孔序列一致。" if counts_ok else "孔数量为负、异常过大，或与实际孔序列不一致。",
        count_details,
        "template.validationRules",
    )

    failed_count = sum(check["status"] == "failed" for check in checks)
    passed_count = len(checks) - failed_count
    return {
        "schemaVersion": "0.1.0",
        "templateId": template_id,
        "instanceId": instance.get("instanceId"),
        "materialId": material_id,
        "checkedAt": datetime.now(timezone.utc).isoformat(),
        "status": "failed" if failed_count else "passed",
        "modelGenerated": False,
        "summary": {"total": len(checks), "passed": passed_count, "failed": failed_count},
        "computed": {
            "developedBlankWidth": developed_width,
            "rawWidth": raw_width,
            "face12HoleCount": params.get("face12HoleCount"),
            "face3HoleCount": params.get("face3HoleCount"),
            "face4HoleCount": params.get("face4HoleCount"),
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


def _unit(vector: Point2D) -> Point2D:
    length = (vector[0] ** 2 + vector[1] ** 2) ** 0.5
    if length == 0:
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
    if abs(cross) < 1e-9:
        return None

    delta = (point_b[0] - point_a[0], point_b[1] - point_a[1])
    t = (delta[0] * direction_b[1] - delta[1] * direction_b[0]) / cross
    return (point_a[0] + t * direction_a[0], point_a[1] + t * direction_a[1])


def _offset_side(points: list[Point2D], distance: float, side: float) -> list[Point2D]:
    directions = [_unit((points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])) for i in range(len(points) - 1)]
    normals = [_left_normal(direction) for direction in directions]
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
    half = thickness / 2
    left = _offset_side(points, half, 1)
    right = _offset_side(points, half, -1)
    return left + list(reversed(right))


def _rounded_centerline(points: list[Point2D], radius: float, samples: int = 6) -> list[Point2D]:
    if len(points) < 3 or radius <= 0:
        return points

    rounded: list[Point2D] = [points[0]]
    for index in range(1, len(points) - 1):
        prev_point = points[index - 1]
        point = points[index]
        next_point = points[index + 1]
        in_vec = (point[0] - prev_point[0], point[1] - prev_point[1])
        out_vec = (next_point[0] - point[0], next_point[1] - point[1])
        in_len = (in_vec[0] ** 2 + in_vec[1] ** 2) ** 0.5
        out_len = (out_vec[0] ** 2 + out_vec[1] ** 2) ** 0.5
        trim = min(radius, in_len * 0.4, out_len * 0.4)
        if trim <= 0:
            rounded.append(point)
            continue

        in_unit = (in_vec[0] / in_len, in_vec[1] / in_len)
        out_unit = (out_vec[0] / out_len, out_vec[1] / out_len)
        start = (point[0] - in_unit[0] * trim, point[1] - in_unit[1] * trim)
        end = (point[0] + out_unit[0] * trim, point[1] + out_unit[1] * trim)

        if rounded[-1] != start:
            rounded.append(start)
        for sample in range(1, samples):
            t = sample / samples
            mt = 1 - t
            rounded.append(
                (
                    mt * mt * start[0] + 2 * mt * t * point[0] + t * t * end[0],
                    mt * mt * start[1] + 2 * mt * t * point[1] + t * t * end[1],
                )
            )
        rounded.append(end)

    rounded.append(points[-1])
    return rounded


def _quadratic_curve(start: Point2D, control: Point2D, end: Point2D, samples: int = 8) -> list[Point2D]:
    points: list[Point2D] = []
    for sample in range(1, samples + 1):
        t = sample / samples
        mt = 1 - t
        points.append(
            (
                mt * mt * start[0] + 2 * mt * t * control[0] + t * t * end[0],
                mt * mt * start[1] + 2 * mt * t * control[1] + t * t * end[1],
            )
        )
    return points


def _cubic_curve(
    start: Point2D,
    control_a: Point2D,
    control_b: Point2D,
    end: Point2D,
    samples: int = 12,
) -> list[Point2D]:
    points: list[Point2D] = []
    for sample in range(1, samples + 1):
        t = sample / samples
        mt = 1 - t
        points.append(
            (
                mt**3 * start[0]
                + 3 * mt * mt * t * control_a[0]
                + 3 * mt * t * t * control_b[0]
                + t**3 * end[0],
                mt**3 * start[1]
                + 3 * mt * mt * t * control_a[1]
                + 3 * mt * t * t * control_b[1]
                + t**3 * end[1],
            )
        )
    return points


def _make_prism_from_polygon(points: list[Point2D], height: float) -> TopoDS_Shape:
    polygon = BRepBuilderAPI_MakePolygon()
    for x, y in points:
        polygon.Add(gp_Pnt(x, y, 0))
    polygon.Close()
    wire = polygon.Wire()
    face = BRepBuilderAPI_MakeFace(wire).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, height)).Shape()


def _make_prism_from_3d_polygon(points: list[tuple[float, float, float]], vector: tuple[float, float, float]) -> TopoDS_Shape:
    polygon = BRepBuilderAPI_MakePolygon()
    for x, y, z in points:
        polygon.Add(gp_Pnt(x, y, z))
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(*vector)).Shape()


def _circle_points(center_a: float, center_b: float, diameter: float, segments: int = 32) -> list[Point2D]:
    import math

    radius = diameter / 2
    return [
        (
            center_a + radius * math.cos(2 * math.pi * index / segments),
            center_b + radius * math.sin(2 * math.pi * index / segments),
        )
        for index in range(segments)
    ]


def _hole_profile_points(hole_type: str, center_a: float, center_b: float, params: dict[str, Any]) -> list[Point2D]:
    if hole_type == "round":
        return _circle_points(center_a, center_b, float(params["roundHoleDiameter"]))
    if hole_type == "diamond":
        mid_width = float(params["diamondHoleMiddleWidth"])
        end_width = float(params["diamondHoleEndWidth"])
        height = float(params["diamondHoleHeight"])
        return [
            (center_a - end_width / 2, center_b + height / 2),
            (center_a + end_width / 2, center_b + height / 2),
            (center_a + mid_width / 2, center_b),
            (center_a + end_width / 2, center_b - height / 2),
            (center_a - end_width / 2, center_b - height / 2),
            (center_a - mid_width / 2, center_b),
        ]
    if hole_type == "trapezoid":
        top_width = float(params["trapezoidHoleTopWidth"])
        bottom_width = float(params["trapezoidHoleBottomWidth"])
        height = float(params["trapezoidHoleHeight"])
        straight_height = min(max(float(params.get("trapezoidHoleStraightHeight", 0)), 0.0), height / 2)
        if straight_height <= 1e-9:
            return [
                (center_a - bottom_width / 2, center_b - height / 2),
                (center_a + bottom_width / 2, center_b - height / 2),
                (center_a + top_width / 2, center_b + height / 2),
                (center_a - top_width / 2, center_b + height / 2),
            ]
        return [
            (center_a - bottom_width / 2, center_b - height / 2 + straight_height),
            (center_a - bottom_width / 2, center_b - height / 2),
            (center_a + bottom_width / 2, center_b - height / 2),
            (center_a + bottom_width / 2, center_b - height / 2 + straight_height),
            (center_a + top_width / 2, center_b + height / 2 - straight_height),
            (center_a + top_width / 2, center_b + height / 2),
            (center_a - top_width / 2, center_b + height / 2),
            (center_a - top_width / 2, center_b + height / 2 - straight_height),
        ]
    raise ValueError(f"Unsupported hole type: {hole_type}")


def _xz_cutter(hole_type: str, x_center: float, z_center: float, y_center: float, cut_depth: float, params: dict[str, Any]) -> TopoDS_Shape:
    profile = _hole_profile_points(hole_type, x_center, z_center, params)
    y_start = y_center - cut_depth / 2
    points = [(x, y_start, z) for x, z in profile]
    return _make_prism_from_3d_polygon(points, (0, cut_depth, 0))


def _yz_cutter(hole_type: str, y_center: float, z_center: float, x_center: float, cut_depth: float, params: dict[str, Any]) -> TopoDS_Shape:
    profile = _hole_profile_points(hole_type, y_center, z_center, params)
    x_start = x_center - cut_depth / 2
    points = [(x_start, y, z) for y, z in profile]
    return _make_prism_from_3d_polygon(points, (cut_depth, 0, 0))


def _z_positions(
    first_offset: float,
    pitch: float,
    height: float,
    top_reserve: float,
    hole_height: float,
) -> list[float]:
    positions: list[float] = []
    current = first_offset
    limit = height - max(top_reserve, hole_height / 2)
    while current <= limit + 1e-9:
        positions.append(current)
        current += pitch
    return positions


def _hole_sequences(params: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    height = float(params["height"])
    top_reserve = float(params.get("topReserve", 0))
    pitch = float(params["holePitch"])
    section_height = float(params["sectionHeight"])
    section_width = float(params["sectionWidth"])
    thickness = float(params["thickness"])
    x_top_center = section_height / 2 - thickness / 2
    x_bottom_center = -section_height / 2 + thickness / 2
    y_right_center = section_width / 2 - thickness / 2
    y_open_center = -section_width / 2 + thickness / 2

    sequences: dict[str, list[dict[str, Any]]] = {
        "face1": [],
        "face2": [],
        "face3_top": [],
        "face3_bottom": [],
        "face4_top": [],
        "face4_bottom": [],
    }

    x_centers = {
        "face1": float(params["face12HoleCenterSpacing"]) / 2,
        "face2": -float(params["face12HoleCenterSpacing"]) / 2,
    }
    if params.get("face12HoleMode") == "all_diamond":
        z_values = _z_positions(float(params["face12FirstHoleOffset"]), pitch, height, top_reserve, float(params["diamondHoleHeight"]))
        for face_key, x_center in x_centers.items():
            sequences[face_key] = [
                {
                    "holeType": "diamond",
                    "position": [x_center, y_right_center, z_center],
                    "normal": [0, 1, 0],
                    "drivenBy": "holeRules.face1Face2",
                }
                for z_center in z_values
            ]
    else:
        round_z_values = _z_positions(float(params["face12FirstHoleOffset"]), pitch, height, top_reserve, float(params["roundHoleDiameter"]))
        diamond_center_offset = face12_diamond_first_center(params)
        diamond_z_values = _z_positions(diamond_center_offset, pitch, height, top_reserve, float(params["diamondHoleHeight"]))
        for face_key, x_center in x_centers.items():
            holes = [
                {
                    "holeType": "round",
                    "position": [x_center, y_right_center, z_center],
                    "normal": [0, 1, 0],
                    "drivenBy": "holeRules.face1Face2.round",
                }
                for z_center in round_z_values
            ]
            holes.extend(
                {
                    "holeType": "diamond",
                    "position": [x_center, y_right_center, z_center],
                    "normal": [0, 1, 0],
                    "drivenBy": "holeRules.face1Face2.diamond",
                }
                for z_center in diamond_z_values
            )
            sequences[face_key] = sorted(holes, key=lambda item: (item["position"][2], item["holeType"]))

    if params.get("face3HoleMode") != "none":
        y_center = y_right_center - float(params["face3HoleEdgeOffset"])
        for face_key, x_center, normal in (
            ("face3_top", x_top_center, [1, 0, 0]),
            ("face3_bottom", x_bottom_center, [-1, 0, 0]),
        ):
            if params.get("face3HoleMode") == "all_round":
                round_values = _z_positions(float(params["face3FirstHoleOffset"]), pitch, height, top_reserve, float(params["roundHoleDiameter"]))
                holes = [("round", z_center) for z_center in round_values]
            else:
                trapezoid_values = _z_positions(float(params["face3FirstHoleOffset"]), pitch, height, top_reserve, float(params["trapezoidHoleHeight"]))
                round_values = _z_positions(face3_round_first_center(params), pitch, height, top_reserve, float(params["roundHoleDiameter"]))
                holes = [("trapezoid", z_center) for z_center in trapezoid_values]
                holes.extend(("round", z_center) for z_center in round_values)
                holes.sort(key=lambda item: (item[1], item[0]))
            sequences[face_key] = [
                {
                    "holeType": hole_type,
                    "position": [x_center, y_center, z_center],
                    "normal": normal,
                    "drivenBy": "holeRules.face3",
                }
                for hole_type, z_center in holes
            ]

    if params.get("face4HoleMode") != "none":
        z_values = _z_positions(float(params["face4FirstHoleOffset"]), pitch, height, top_reserve, float(params["roundHoleDiameter"]))
        y_center = y_open_center + float(params["face4HoleOpeningOffset"])
        for face_key, x_center, normal in (
            ("face4_top", float(params["openingWidth"]) / 2, [1, 0, 0]),
            ("face4_bottom", -float(params["openingWidth"]) / 2, [-1, 0, 0]),
        ):
            sequences[face_key] = [
                {
                    "holeType": "round",
                    "position": [x_center, y_center, z_center],
                    "normal": normal,
                    "drivenBy": "holeRules.face4",
                }
                for z_center in z_values
            ]

    limit = params.get("previewHoleLimitPerFace")
    if limit not in (None, ""):
        max_count = max(0, int(limit))
        if max_count > 0:
            sequences = {
                face_key: holes[:max_count]
                for face_key, holes in sequences.items()
            }

    return sequences


def _interface(
    interface_id: str,
    interface_type: str,
    feature_type: str,
    position: list[float],
    normal: list[float],
    compatible_with: list[str],
    driven_by: str,
) -> dict[str, Any]:
    return {
        "id": interface_id,
        "type": interface_type,
        "featureType": feature_type,
        "position": {"x": position[0], "y": position[1], "z": position[2]},
        "normal": {"x": normal[0], "y": normal[1], "z": normal[2]},
        "compatibleWith": compatible_with,
        "drivenBy": driven_by,
    }


def generate_interfaces(params: dict[str, Any]) -> dict[str, Any]:
    height = float(params["height"])
    section_height = float(params["sectionHeight"])
    section_width = float(params["sectionWidth"])
    thickness = float(params["thickness"])
    y_right_center = section_width / 2 - thickness / 2
    y_open_center = -section_width / 2 + thickness / 2
    x_top_center = section_height / 2 - thickness / 2
    x_bottom_center = -section_height / 2 + thickness / 2

    fixed = [
        _interface("fixed-bottom-end", "fixed", "endFace", [0, 0, 0], [0, 0, -1], ["base-plate", "foot-plate"], "interfaceRules.bottom-connection"),
        _interface("fixed-top-end", "fixed", "endFace", [0, 0, height], [0, 0, 1], ["extension-piece", "top-brace", "cap"], "interfaceRules.top-connection"),
        _interface("fixed-right-web-mounting-plane", "fixed", "mountingPlane", [0, y_right_center, height / 2], [0, 1, 0], ["beam-hook", "front-accessory"], "interfaceRules.face12-main-mounting"),
        _interface("fixed-upper-face3-datum", "fixed", "datumPlane", [x_top_center, 0, height / 2], [1, 0, 0], ["side-brace", "depth-member"], "interfaceRules.face3-side-connection"),
        _interface("fixed-lower-face3-datum", "fixed", "datumPlane", [x_bottom_center, 0, height / 2], [-1, 0, 0], ["side-brace", "depth-member"], "interfaceRules.face3-side-connection"),
        _interface("fixed-opening-datum", "fixed", "datumPlane", [0, y_open_center, height / 2], [0, -1, 0], ["inner-accessory", "auxiliary-connector"], "interfaceRules.face4-opening-side-connection"),
    ]

    compatible = {
        "face1": ["beam-hook", "load-bearing-connector", "front-accessory"],
        "face2": ["beam-hook", "load-bearing-connector", "front-accessory"],
        "face3_top": ["side-brace", "cross-brace", "depth-member"],
        "face3_bottom": ["side-brace", "cross-brace", "depth-member"],
        "face4_top": ["auxiliary-connector", "inner-accessory"],
        "face4_bottom": ["auxiliary-connector", "inner-accessory"],
    }
    sequences = _hole_sequences(params)
    rule_interfaces: list[dict[str, Any]] = []
    for face_key, holes in sequences.items():
        for index, hole in enumerate(holes, start=1):
            rule_interfaces.append(
                _interface(
                    f"hole-{face_key}-{index:03d}",
                    "rule",
                    f"{hole['holeType']}Hole",
                    hole["position"],
                    hole["normal"],
                    compatible[face_key],
                    hole["drivenBy"],
                )
            )

    return {
        "schemaVersion": "0.1.0",
        "templateId": "omega-column",
        "coordinateSystem": {
            "origin": "part-local",
            "unit": "mm",
            "axes": {"x": "section height", "y": "section width", "z": "column length"},
        },
        "summary": {
            "fixedInterfaceCount": len(fixed),
            "ruleInterfaceCount": len(rule_interfaces),
            "totalInterfaceCount": len(fixed) + len(rule_interfaces),
            "drivenBy": ["template.interfaceRules", "template.holeRules", "instance.parameters", "material.parameters"],
        },
        "interfaces": fixed + rule_interfaces,
    }


def _format_dimension(value: Any, decimals: int = 2) -> str:
    number = float(value)
    text = f"{number:.{decimals}f}"
    return text.rstrip("0").rstrip(".")


def generate_drawing_preview(
    template: dict[str, Any],
    material: dict[str, Any],
    instance: dict[str, Any],
    params: dict[str, Any],
    output_path: Path,
) -> dict[str, Any]:
    drawing_rules = template.get("drawingRules", {})
    required_views = {view.get("viewId"): view.get("name") for view in drawing_rules.get("requiredViews", [])}
    sequences = _hole_sequences(params)
    centerline = _section_centerline(params)
    width, height_px = 1800, 1250
    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height_px}" viewBox="0 0 {width} {height_px}">',
        """<defs>
  <style>
    text { font-family: "Microsoft YaHei", "Noto Sans CJK SC", Arial, sans-serif; fill: #111827; }
    .border { fill: #ffffff; stroke: #111827; stroke-width: 1.5; }
    .panel { fill: #ffffff; stroke: #64748b; stroke-width: 1; }
    .panel-title { font-size: 17px; font-weight: 700; }
    .label { font-size: 13px; }
    .small { font-size: 11px; }
    .tiny { font-size: 9px; }
    .outline { fill: none; stroke: #111827; stroke-width: 1.5; }
    .thin { fill: none; stroke: #334155; stroke-width: 0.9; }
    .hidden { fill: none; stroke: #94a3b8; stroke-width: 0.8; stroke-dasharray: 5 4; }
    .centerline { fill: none; stroke: #0891b2; stroke-width: 0.9; stroke-dasharray: 8 3 2 3; }
    .dimension { fill: none; stroke: #475569; stroke-width: 0.8; marker-start: url(#arrow); marker-end: url(#arrow); }
    .hole { fill: #ffffff; stroke: #0f172a; stroke-width: 0.75; }
    .shade { fill: #dbeafe; stroke: #1e3a8a; stroke-width: 1; }
    .table-head { fill: #e2e8f0; stroke: #475569; stroke-width: 0.8; }
    .table-cell { fill: #ffffff; stroke: #94a3b8; stroke-width: 0.6; }
  </style>
  <marker id="arrow" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto-start-reverse">
    <path d="M 0 0 L 8 4 L 0 8 z" fill="#475569"/>
  </marker>
</defs>""",
        '<rect x="15" y="15" width="1770" height="1220" class="border"/>',
        '<text x="35" y="43" font-size="23" font-weight="700">Ω形立柱生产图预览</text>',
        f'<text x="1760" y="42" text-anchor="end" class="label">模板视图规则：{escape(", ".join(str(name) for name in required_views.values()))}</text>',
    ]

    def panel(x: float, y: float, w: float, h: float, title: str) -> None:
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" class="panel"/>')
        svg.append(f'<text x="{x + 12}" y="{y + 24}" class="panel-title">{escape(title)}</text>')
        svg.append(f'<line x1="{x}" y1="{y + 32}" x2="{x + w}" y2="{y + 32}" class="thin"/>')

    def polyline(points: list[tuple[float, float]], css_class: str = "outline") -> None:
        value = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        svg.append(f'<polyline points="{value}" class="{css_class}"/>')

    def hole_symbol(hole: dict[str, Any], cx: float, cy: float, sx: float, sy: float) -> None:
        hole_type = hole["holeType"]
        if hole_type == "round":
            rx = max(1.4, float(params["roundHoleDiameter"]) * sx / 2)
            ry = max(1.4, float(params["roundHoleDiameter"]) * sy / 2)
            svg.append(f'<ellipse cx="{cx:.2f}" cy="{cy:.2f}" rx="{rx:.2f}" ry="{ry:.2f}" class="hole"/>')
        elif hole_type == "diamond":
            rx = max(2.0, float(params["diamondHoleMiddleWidth"]) * sx / 2)
            ry = max(2.2, float(params["diamondHoleHeight"]) * sy / 2)
            svg.append(f'<path d="M {cx:.2f} {cy - ry:.2f} L {cx + rx:.2f} {cy:.2f} L {cx:.2f} {cy + ry:.2f} L {cx - rx:.2f} {cy:.2f} Z" class="hole"/>')
        else:
            top = max(2.0, float(params["trapezoidHoleTopWidth"]) * sx / 2)
            bottom = max(2.0, float(params["trapezoidHoleBottomWidth"]) * sx / 2)
            half_height = max(2.0, float(params["trapezoidHoleHeight"]) * sy / 2)
            svg.append(f'<path d="M {cx - top:.2f} {cy - half_height:.2f} L {cx + top:.2f} {cy - half_height:.2f} L {cx + bottom:.2f} {cy + half_height:.2f} L {cx - bottom:.2f} {cy + half_height:.2f} Z" class="hole"/>')

    # Perspective schematic from the exact section centerline, extruded visually.
    panel(30, 60, 430, 350, required_views.get("perspective", "三维轴测示意"))
    iso_scale = 1.55
    front_origin = (125.0, 285.0)
    depth_shift = (135.0, -125.0)
    front = [(front_origin[0] + y * iso_scale, front_origin[1] - x * iso_scale) for x, y in centerline]
    back = [(x + depth_shift[0], y + depth_shift[1]) for x, y in front]
    polyline(front, "outline")
    polyline(back, "outline")
    for index in (0, len(front) // 4, len(front) // 2, 3 * len(front) // 4, len(front) - 1):
        svg.append(f'<line x1="{front[index][0]:.2f}" y1="{front[index][1]:.2f}" x2="{back[index][0]:.2f}" y2="{back[index][1]:.2f}" class="thin"/>')
    iso_holes = sequences["face1"][:: max(1, len(sequences["face1"]) // 8)]
    for index, hole in enumerate(iso_holes[:8]):
        fraction = hole["position"][2] / float(params["height"])
        cx = front_origin[0] + float(params["sectionWidth"]) / 2 * iso_scale + depth_shift[0] * fraction
        cy = front_origin[1] - hole["position"][0] * iso_scale + depth_shift[1] * fraction
        svg.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="2.5" class="hole"/>')
    svg.append('<text x="48" y="382" class="label">开口方向</text><line x1="125" y1="376" x2="82" y2="376" class="dimension"/>')
    svg.append(f'<text x="445" y="392" text-anchor="end" class="small">L={_format_dimension(params["height"])} mm · 示意不按比例</text>')

    # Section view and centerline-derived flat width.
    panel(480, 60, 580, 350, required_views.get("section", "截面图"))
    section_scale = min(3.6, 250 / float(params["sectionHeight"]), 300 / float(params["sectionWidth"]))
    section_origin = (735.0, 235.0)
    section_points = [(section_origin[0] + y * section_scale, section_origin[1] - x * section_scale) for x, y in centerline]
    value = " ".join(f"{x:.2f},{y:.2f}" for x, y in section_points)
    svg.append(f'<polyline points="{value}" fill="none" stroke="#0f172a" stroke-width="{max(3.0, float(params["thickness"]) * section_scale):.2f}" stroke-linejoin="round"/>')
    svg.append(f'<line x1="{section_origin[0] - 180}" y1="{section_origin[1]}" x2="{section_origin[0] + 180}" y2="{section_origin[1]}" class="centerline"/>')
    svg.append(f'<line x1="{section_origin[0]}" y1="{section_origin[1] - 150}" x2="{section_origin[0]}" y2="{section_origin[1] + 150}" class="centerline"/>')
    face_labels = [
        ("面1", float(params["sectionWidth"]) / 2, float(params["face12HoleCenterSpacing"]) / 2),
        ("面2", float(params["sectionWidth"]) / 2, -float(params["face12HoleCenterSpacing"]) / 2),
        ("面3", float(params["sectionWidth"]) / 2 - float(params["face3HoleEdgeOffset"]), float(params["sectionHeight"]) / 2),
        ("面4", -float(params["sectionWidth"]) / 2 + float(params["face4HoleOpeningOffset"]), float(params["openingWidth"]) / 2),
        ("面5", -float(params["sectionWidth"]) / 2, float(params["openingWidth"]) / 2 + float(params["face5LipWidth"]) / 2),
    ]
    for label, y_value, x_value in face_labels:
        tx = section_origin[0] + y_value * section_scale
        ty = section_origin[1] - x_value * section_scale
        svg.append(f'<circle cx="{tx:.2f}" cy="{ty:.2f}" r="3" fill="#0891b2"/><text x="{tx + 7:.2f}" y="{ty - 5:.2f}" class="small">{label}</text>')
    svg.append(f'<text x="495" y="378" class="small">截面 {_format_dimension(params["sectionHeight"])} × {_format_dimension(params["sectionWidth"])} mm　开口 {_format_dimension(params["openingWidth"])} mm　t={_format_dimension(params["thickness"])} mm　Rₙ={_format_dimension(params["neutralBendRadius"])} mm</text>')
    flat_x, flat_y, flat_w = 835.0, 330.0, 190.0
    svg.append(f'<line x1="{flat_x}" y1="{flat_y}" x2="{flat_x + flat_w}" y2="{flat_y}" stroke="#1d4ed8" stroke-width="7"/>')
    svg.append(f'<text x="{flat_x + flat_w / 2}" y="{flat_y + 24}" text-anchor="middle" class="small">展开宽 {_format_dimension(params["developedBlankWidth"])} mm / 原料宽 {_format_dimension(params["rawWidth"])} mm</text>')

    # Hole detail views.
    panel(1080, 60, 690, 350, required_views.get("hole-details", "孔型局部详图"))
    detail_y = 220.0
    round_x = 1185.0
    round_r = 42.0
    svg.append(f'<circle cx="{round_x}" cy="{detail_y}" r="{round_r}" class="outline"/>')
    svg.append(f'<line x1="{round_x - round_r}" y1="{detail_y}" x2="{round_x + round_r}" y2="{detail_y}" class="dimension"/>')
    svg.append(f'<text x="{round_x}" y="295" text-anchor="middle" class="label">圆孔 ⌀{_format_dimension(params["roundHoleDiameter"])} mm</text>')
    diamond_x, diamond_rx, diamond_ry = 1390.0, 48.0, 70.0
    svg.append(f'<path d="M {diamond_x} {detail_y - diamond_ry} L {diamond_x + diamond_rx} {detail_y} L {diamond_x} {detail_y + diamond_ry} L {diamond_x - diamond_rx} {detail_y} Z" class="outline"/>')
    svg.append(f'<text x="{diamond_x}" y="315" text-anchor="middle" class="small">菱形孔 H={_format_dimension(params["diamondHoleHeight"])}　Wₘ={_format_dimension(params["diamondHoleMiddleWidth"])}　Wₑ={_format_dimension(params["diamondHoleEndWidth"])} mm</text>')
    trap_x, trap_top, trap_bottom, trap_h = 1600.0, 55.0, 42.0, 58.0
    svg.append(f'<path d="M {trap_x - trap_top} {detail_y - trap_h} L {trap_x + trap_top} {detail_y - trap_h} L {trap_x + trap_bottom} {detail_y + trap_h} L {trap_x - trap_bottom} {detail_y + trap_h} Z" class="outline"/>')
    svg.append(f'<text x="{trap_x}" y="315" text-anchor="middle" class="small">梯形孔 H={_format_dimension(params["trapezoidHoleHeight"])}　Wₜ={_format_dimension(params["trapezoidHoleTopWidth"])}　Wᵦ={_format_dimension(params["trapezoidHoleBottomWidth"])} mm</text>')
    svg.append(f'<text x="1098" y="382" class="small">孔距 P={_format_dimension(params["holePitch"])} mm；交替序列首孔规则来自 template.holeRules</text>')

    # XZ main hole view.
    panel(30, 430, 480, 600, required_views.get("xz", "主视孔位图（XZ）"))
    main_left, main_right, main_top, main_bottom = 155.0, 385.0, 485.0, 990.0
    main_sx = (main_right - main_left) / float(params["sectionHeight"])
    main_sz = (main_bottom - main_top) / float(params["height"])
    svg.append(f'<rect x="{main_left}" y="{main_top}" width="{main_right - main_left}" height="{main_bottom - main_top}" class="outline"/>')
    for face_key in ("face1", "face2"):
        for hole in sequences[face_key]:
            cx = (main_left + main_right) / 2 + hole["position"][0] * main_sx
            cy = main_bottom - hole["position"][2] * main_sz
            hole_symbol(hole, cx, cy, main_sx, main_sz)
    svg.append(f'<line x1="{main_left - 32}" y1="{main_top}" x2="{main_left - 32}" y2="{main_bottom}" class="dimension"/>')
    svg.append(f'<text x="{main_left - 42}" y="{(main_top + main_bottom) / 2}" transform="rotate(-90 {main_left - 42} {(main_top + main_bottom) / 2})" text-anchor="middle" class="label">L={_format_dimension(params["height"])} mm</text>')
    svg.append(f'<text x="45" y="1012" class="small">首孔中心 {_format_dimension(params["face12FirstHoleOffset"])}；交替时首菱形孔位于两圆孔中间；P={_format_dimension(params["holePitch"])}；顶部预留 {_format_dimension(params["topReserve"])} mm</text>')

    # YZ side hole view.
    panel(530, 430, 480, 600, required_views.get("yz", "侧视孔位图（YZ）"))
    side_left, side_right, side_top, side_bottom = 650.0, 890.0, 485.0, 990.0
    side_sy = (side_right - side_left) / float(params["sectionWidth"])
    side_sz = (side_bottom - side_top) / float(params["height"])
    svg.append(f'<rect x="{side_left}" y="{side_top}" width="{side_right - side_left}" height="{side_bottom - side_top}" class="outline"/>')
    for face_key in ("face3_top", "face4_top"):
        for hole in sequences[face_key]:
            cx = (side_left + side_right) / 2 + hole["position"][1] * side_sy
            cy = side_bottom - hole["position"][2] * side_sz
            hole_symbol(hole, cx, cy, side_sy, side_sz)
    svg.append(f'<line x1="{side_left - 32}" y1="{side_top}" x2="{side_left - 32}" y2="{side_bottom}" class="dimension"/>')
    svg.append(f'<text x="{side_left - 42}" y="{(side_top + side_bottom) / 2}" transform="rotate(-90 {side_left - 42} {(side_top + side_bottom) / 2})" text-anchor="middle" class="label">L={_format_dimension(params["height"])} mm</text>')
    svg.append(f'<text x="545" y="1012" class="small">面3首孔 {_format_dimension(params["face3FirstHoleOffset"])}；面4首孔 {_format_dimension(params["face4FirstHoleOffset"])}；P={_format_dimension(params["holePitch"])}；顶部预留 {_format_dimension(params["topReserve"])} mm</text>')

    # Hole schedule generated from actual hole sequences.
    panel(1030, 430, 740, 600, "孔表 / 材料与工艺信息")
    type_names = {"round": "圆孔", "diamond": "菱形孔", "trapezoid": "梯形孔"}
    face_names = {"face1": "面1", "face2": "面2", "face3_top": "面3-上", "face3_bottom": "面3-下", "face4_top": "面4-上", "face4_bottom": "面4-下"}
    rows: list[dict[str, Any]] = []
    for face_key, holes in sequences.items():
        for hole_type in ("round", "diamond", "trapezoid"):
            selected = [hole for hole in holes if hole["holeType"] == hole_type]
            if selected:
                rows.append(
                    {
                        "face": face_names[face_key],
                        "type": type_names[hole_type],
                        "count": len(selected),
                        "first": selected[0]["position"][2],
                        "last": selected[-1]["position"][2],
                        "pitch": params["holePitch"],
                    }
                )
    columns = [("面", 80), ("孔型", 90), ("数量", 60), ("首孔Z", 90), ("末孔Z", 90), ("节距", 75)]
    table_x, table_y, row_h = 1045.0, 475.0, 25.0
    current_x = table_x
    for label, col_w in columns:
        svg.append(f'<rect x="{current_x}" y="{table_y}" width="{col_w}" height="{row_h}" class="table-head"/><text x="{current_x + col_w / 2}" y="{table_y + 17}" text-anchor="middle" class="small">{label}</text>')
        current_x += col_w
    for row_index, row in enumerate(rows):
        y = table_y + row_h * (row_index + 1)
        values = [row["face"], row["type"], str(row["count"]), _format_dimension(row["first"]), _format_dimension(row["last"]), _format_dimension(row["pitch"])]
        current_x = table_x
        for value_text, (_, col_w) in zip(values, columns):
            svg.append(f'<rect x="{current_x}" y="{y}" width="{col_w}" height="{row_h}" class="table-cell"/><text x="{current_x + col_w / 2}" y="{y + 17}" text-anchor="middle" class="small">{escape(value_text)}</text>')
            current_x += col_w
    info_y = table_y + row_h * (len(rows) + 1) + 22
    notes = [
        f"材料：{material.get('materialGrade', '')} / {material.get('standard', '')}",
        f"厚度：{_format_dimension(params['thickness'])} mm　中性层半径：{_format_dimension(params['neutralBendRadius'])} mm",
        f"表面处理：{material.get('surfaceTreatmentName') or params.get('surfaceTreatment', '')}",
        f"原料类型：{params.get('materialCategory', '')}　原料宽：{_format_dimension(params['rawWidth'])} mm",
        f"工艺：展开冲孔 → 冷弯成形 → 定尺切断；折弯扣除：{material.get('bendAllowanceRule', 'industry_default')}",
        f"校核：孔边距 / 孔至折弯线 / 切断余量采用 {material.get('minimumHoleEdgeDistance', 'industry_default')}",
    ]
    for index, note in enumerate(notes):
        svg.append(f'<text x="1048" y="{info_y + index * 23}" class="label">{escape(note)}</text>')

    # Title block.
    title_y = 1050.0
    svg.append(f'<rect x="30" y="{title_y}" width="1740" height="165" class="panel"/>')
    svg.append(f'<line x1="1030" y1="{title_y}" x2="1030" y2="{title_y + 165}" class="thin"/>')
    svg.append(f'<text x="50" y="{title_y + 32}" font-size="20" font-weight="700">材料与工艺说明</text>')
    svg.append(f'<text x="50" y="{title_y + 62}" class="label">材料 {escape(str(material.get("materialName", material.get("materialGrade", ""))))}　t={_format_dimension(params["thickness"])} mm　表面处理 {escape(str(material.get("surfaceTreatmentName") or params.get("surfaceTreatment", "")))}</text>')
    svg.append(f'<text x="50" y="{title_y + 88}" class="label">立柱长度 {_format_dimension(params["height"])} mm　展开宽 {_format_dimension(params["developedBlankWidth"])} mm　孔距 {_format_dimension(params["holePitch"])} mm</text>')
    svg.append(f'<text x="50" y="{title_y + 114}" class="label">工艺要求：真实冲孔、冷弯薄壁成形、行业默认折弯扣除与校核阈值；本文件为 SVG 生产图预览，不替代正式审签图。</text>')
    svg.append(f'<text x="50" y="{title_y + 140}" class="small">drawingRules.notes：{escape(" / ".join(str(note) for note in drawing_rules.get("notes", [])))}</text>')
    title_fields = [
        ("图名", "Ω形立柱生产图预览"),
        ("模板", str(template.get("templateId", ""))),
        ("实例", str(instance.get("instanceId", ""))),
        ("版本", str(template.get("version", ""))),
        ("比例", "NTS"),
        ("单位", "mm"),
    ]
    field_x, field_y, field_w, field_h = 1045.0, title_y + 15, 350.0, 42.0
    for index, (label, value_text) in enumerate(title_fields):
        column = index % 2
        row = index // 2
        x = field_x + column * field_w
        y = field_y + row * field_h
        svg.append(f'<rect x="{x}" y="{y}" width="{field_w}" height="{field_h}" class="table-cell"/><text x="{x + 10}" y="{y + 16}" class="tiny">{label}</text><text x="{x + 75}" y="{y + 27}" class="label">{escape(value_text)}</text>')
    svg.append('</svg>')
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(svg) + "\n", encoding="utf-8")
    return {
        "output": str(output_path),
        "viewCount": 6,
        "holeTableRowCount": len(rows),
        "holeCount": sum(len(holes) for holes in sequences.values()),
        "drawingRuleViewIds": list(required_views),
    }


def _add_to_compound(builder: BRep_Builder, compound: TopoDS_Compound, shapes: list[TopoDS_Shape]) -> None:
    for shape in shapes:
        builder.Add(compound, shape)


def build_hole_cutters(params: dict[str, Any]) -> tuple[TopoDS_Compound, dict[str, int]]:
    height = float(params["height"])
    top_reserve = float(params.get("topReserve", 0))
    pitch = float(params["holePitch"])
    thickness = float(params["thickness"])
    section_height = float(params["sectionHeight"])
    section_width = float(params["sectionWidth"])
    cut_depth = max(12.0, thickness * 6)

    x_top_center = section_height / 2 - thickness / 2
    x_bottom_center = -section_height / 2 + thickness / 2
    y_right_center = section_width / 2 - thickness / 2
    y_open_center = -section_width / 2 + thickness / 2

    builder = BRep_Builder()
    compound = TopoDS_Compound()
    builder.MakeCompound(compound)
    cutters: list[TopoDS_Shape] = []
    counts = {
        "face1": 0,
        "face2": 0,
        "face3_top": 0,
        "face3_bottom": 0,
        "face4_top": 0,
        "face4_bottom": 0,
    }

    sequences = _hole_sequences(params)
    for face_key in ("face1", "face2"):
        for hole in sequences[face_key]:
            x_center, _, z_center = hole["position"]
            cutters.append(_xz_cutter(hole["holeType"], x_center, z_center, y_right_center, cut_depth, params))
            counts[face_key] += 1

    for face_key in ("face3_top", "face3_bottom", "face4_top", "face4_bottom"):
        for hole in sequences[face_key]:
            x_center, y_center, z_center = hole["position"]
            cutters.append(_yz_cutter(hole["holeType"], y_center, z_center, x_center, cut_depth, params))
            counts[face_key] += 1

    _add_to_compound(builder, compound, cutters)
    return compound, counts


def apply_holes(shape: TopoDS_Shape, params: dict[str, Any]) -> tuple[TopoDS_Shape, dict[str, int]]:
    cutters, counts = build_hole_cutters(params)
    operation = BRepAlgoAPI_Cut(shape, cutters)
    operation.Build()
    if not operation.IsDone():
        raise RuntimeError("Failed to cut hole systems from omega column.")
    return operation.Shape(), counts


def _section_centerline(params: dict[str, Any]) -> list[Point2D]:
    section_height = float(params["sectionHeight"])
    section_width = float(params["sectionWidth"])
    thickness = float(params["thickness"])
    lip_width = float(params["face5LipWidth"])
    face3_width = max(0.0, float(params.get("face3Width", 35)))

    half_height = section_height / 2
    half_width = section_width / 2
    half_opening = float(params["openingWidth"]) / 2
    y_open_center = -half_width + thickness / 2
    y_right_center = half_width - thickness / 2
    x_top = half_height - thickness / 2
    x_bottom = -half_height + thickness / 2
    x_open_top = half_opening
    x_open_bottom = -half_opening
    x_lip_top = min(half_height - thickness / 2, x_open_top + lip_width)
    x_lip_bottom = max(-half_height + thickness / 2, x_open_bottom - lip_width)
    y_return = y_open_center + face4_straight_width(params)
    y_slope_end = max(y_return, min(y_right_center - 1.0, y_right_center - face3_width))
    bend_lead = min(8.0, max(0.0, y_right_center - y_slope_end - 0.5))
    web_indent_depth = 7.0
    web_indent_half_height = 10.0
    web_indent_face_half_height = 5.0

    # Centerline order follows the cold-formed strip from upper open lip to
    # lower open lip. Face3-to-face4 uses one straight sloped face, rounded
    # only at its two ends. The right web indentation is not a fillet: it is
    # a recessed straight face connected by two S-shaped transition curves.
    base_centerline: list[Point2D] = []
    if lip_width > 1e-9:
        base_centerline.append((x_lip_top, y_open_center))
    base_centerline.extend([
        (x_open_top, y_open_center),
        (x_open_top, y_return),
        (x_top, y_slope_end + bend_lead),
        (x_top, y_right_center),
        (x_bottom, y_right_center),
        (x_bottom, y_slope_end + bend_lead),
        (x_open_bottom, y_return),
        (x_open_bottom, y_open_center),
    ])
    if lip_width > 1e-9:
        base_centerline.append((x_lip_bottom, y_open_center))

    rounded = _rounded_centerline(base_centerline, float(params["neutralBendRadius"]), samples=8)
    y_recess = y_right_center - web_indent_depth
    upper_main = (web_indent_half_height, y_right_center)
    upper_recess = (web_indent_face_half_height, y_recess)
    lower_recess = (-web_indent_face_half_height, y_recess)
    lower_main = (-web_indent_half_height, y_right_center)

    webbed: list[Point2D] = []
    inserted = False
    for point in rounded:
        if not inserted and point[0] <= upper_main[0] and abs(point[1] - y_right_center) < 1e-6:
            if webbed[-1] != upper_main:
                webbed.append(upper_main)
            webbed.extend(
                _cubic_curve(
                    upper_main,
                    (web_indent_half_height - 3.5, y_right_center),
                    (web_indent_face_half_height + 3.5, y_recess),
                    upper_recess,
                    samples=14,
                )
            )
            webbed.append(lower_recess)
            webbed.extend(
                _cubic_curve(
                    lower_recess,
                    (-web_indent_face_half_height - 3.5, y_recess),
                    (-web_indent_half_height + 3.5, y_right_center),
                    lower_main,
                    samples=14,
                )
            )
            inserted = True
            continue
        if inserted and upper_main[0] >= point[0] >= lower_main[0] and abs(point[1] - y_right_center) < 1e-6:
            continue
        webbed.append(point)

    if not inserted:
        webbed = rounded

    return webbed


def developed_blank_width(params: dict[str, Any]) -> float:
    centerline = _section_centerline(params)
    return sum(
        math.hypot(
            centerline[index + 1][0] - centerline[index][0],
            centerline[index + 1][1] - centerline[index][1],
        )
        for index in range(len(centerline) - 1)
    )


def build_minimal_section_solid(params: dict[str, Any]) -> TopoDS_Shape:
    """Build a no-hole thin-wall open omega baseline solid.

    Coordinate convention:
    - X: section height direction.
    - Y: section width direction.
    - Z: column length direction.
    """

    height = float(params["height"])
    section_height = float(params["sectionHeight"])
    section_width = float(params["sectionWidth"])
    thickness = float(params["thickness"])
    lip_width = float(params["face5LipWidth"])

    if height <= 0:
        raise ValueError("height must be greater than 0.")
    if thickness <= 0:
        raise ValueError("material thickness must be greater than 0.")
    if lip_width < 0 or lip_width > 8:
        raise ValueError("face5LipWidth must be in the range 0-8 mm.")
    if thickness >= min(section_height, section_width):
        raise ValueError("material thickness is too large for the section dimensions.")

    polygon = _thick_polyline_polygon(_section_centerline(params), thickness)
    return _make_prism_from_polygon(polygon, height)


def shape_bounding_box(shape: TopoDS_Shape) -> dict[str, float]:
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    x_min, y_min, z_min, x_max, y_max, z_max = box.Get()
    return {
        "minX": x_min,
        "minY": y_min,
        "minZ": z_min,
        "maxX": x_max,
        "maxY": y_max,
        "maxZ": z_max,
        "sizeX": x_max - x_min,
        "sizeY": y_max - y_min,
        "sizeZ": z_max - z_min,
    }


def export_step(shape: TopoDS_Shape, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    status = writer.Write(str(output_path))
    if int(status) != 1:
        raise RuntimeError(f"Failed to write STEP file: {output_path}")


def export_glb(
    shape: TopoDS_Shape,
    output_path: Path,
    linear_deflection_mm: float = 0.2,
    angular_deflection: float = 0.2,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # glTF uses Y-up coordinates and meters. Bake the CAD Z-up/mm conversion
    # into a copy so the STEP source shape remains untouched.
    cad_to_glb = gp_Trsf()
    cad_to_glb.SetValues(
        0.001, 0.0, 0.0, 0.0,
        0.0, 0.0, 0.001, 0.0,
        0.0, -0.001, 0.0, 0.0,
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
        raise RuntimeError("Failed to mesh shape for GLB export.")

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
        raise RuntimeError(f"Failed to write GLB file: {output_path}")


def glb_bounding_box_mm(output_path: Path) -> dict[str, float]:
    payload = output_path.read_bytes()
    if len(payload) < 20 or payload[:4] != b"glTF":
        raise ValueError(f"Not a GLB file: {output_path}")
    version, total_length = struct.unpack_from("<II", payload, 4)
    if version != 2 or total_length != len(payload):
        raise ValueError(f"Invalid GLB v2 header: {output_path}")

    json_length, json_type = struct.unpack_from("<I4s", payload, 12)
    if json_type != b"JSON":
        raise ValueError(f"GLB is missing its JSON chunk: {output_path}")
    gltf = json.loads(payload[20 : 20 + json_length].decode("utf-8").rstrip(" \t\r\n\0"))

    position_accessors = set()
    for mesh in gltf.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            accessor_index = primitive.get("attributes", {}).get("POSITION")
            if isinstance(accessor_index, int):
                position_accessors.add(accessor_index)
    if not position_accessors:
        raise ValueError(f"GLB contains no POSITION accessors: {output_path}")

    minimum = [float("inf")] * 3
    maximum = [-float("inf")] * 3
    accessors = gltf.get("accessors", [])
    for accessor_index in position_accessors:
        accessor = accessors[accessor_index]
        accessor_min = accessor.get("min")
        accessor_max = accessor.get("max")
        if not isinstance(accessor_min, list) or not isinstance(accessor_max, list):
            raise ValueError(f"GLB POSITION accessor has no bounds: {accessor_index}")
        for axis in range(3):
            minimum[axis] = min(minimum[axis], float(accessor_min[axis]))
            maximum[axis] = max(maximum[axis], float(accessor_max[axis]))

    # Convert GLB (X, Y, Z) meters back to CAD (X, Y, Z) millimeters.
    return {
        "minX": minimum[0] * 1000.0,
        "minY": -maximum[2] * 1000.0,
        "minZ": minimum[1] * 1000.0,
        "maxX": maximum[0] * 1000.0,
        "maxY": -minimum[2] * 1000.0,
        "maxZ": maximum[1] * 1000.0,
        "sizeX": (maximum[0] - minimum[0]) * 1000.0,
        "sizeY": (maximum[2] - minimum[2]) * 1000.0,
        "sizeZ": (maximum[1] - minimum[1]) * 1000.0,
    }


def preview_parameters(template: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    params = default_template_parameters(template)
    for name, value in overrides.items():
        if value not in (None, ""):
            params[name] = value

    def fill_blank(name: str, value: Any) -> None:
        if params.get(name) in (None, ""):
            params[name] = value

    fill_blank("height", 3000)
    fill_blank("materialId", "preview-q235-cold-formed")
    fill_blank("materialCategory", "cold_formed_thin_walled_steel")
    fill_blank("rawWidth", 300)
    fill_blank("materialGrade", "Q235")
    fill_blank("surfaceTreatment", "powder_coated")
    fill_blank("yieldStrength", 235)
    fill_blank("tensileStrength", 370)
    fill_blank("elasticModulus", 206000)
    fill_blank("poissonRatio", 0.3)
    fill_blank("density", 7850)
    params["thickness"] = float(params.get("thickness") or 2.0)
    params["neutralBendRadius"] = float(params.get("neutralBendRadius") or params["thickness"])
    fill_blank("minimumHoleEdgeDistance", "industry_default")
    fill_blank("minimumHoleToBendLineDistance", "industry_default")
    fill_blank("cutAllowance", "industry_default")
    params["previewHoleLimitPerFace"] = int(params.get("previewHoleLimitPerFace") or 3)
    update_computed_parameters(params)
    params["developedBlankWidth"] = developed_blank_width(params)
    return params


def generate_preview(
    template_path: Path,
    parameters_path: Path,
    glb_path: Path,
) -> dict[str, Any]:
    template = read_json(template_path)
    params = preview_parameters(template, read_json(parameters_path))
    base_shape = build_minimal_section_solid(params)
    shape, cut_counts = apply_holes(base_shape, params)
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    export_glb(shape, glb_path, linear_deflection_mm=0.8, angular_deflection=0.45)
    return {
        "status": "ok",
        "mode": "preview",
        "glb": str(glb_path),
        "templateId": template.get("templateId"),
        "holeCutCounts": cut_counts,
        "boundingBox": shape_bounding_box(shape),
        "glbBoundingBox": glb_bounding_box_mm(glb_path),
    }


def generate(
    template_path: Path = DEFAULT_TEMPLATE,
    material_path: Path = DEFAULT_MATERIAL,
    instance_path: Path = DEFAULT_INSTANCE,
    output_path: Path = DEFAULT_OUTPUT,
    glb_path: Path = DEFAULT_GLB,
    interfaces_path: Path = DEFAULT_INTERFACES,
    validation_report_path: Path = DEFAULT_VALIDATION_REPORT,
    drawing_preview_path: Path = DEFAULT_DRAWING_PREVIEW,
) -> dict[str, Any]:
    template = read_json(template_path)
    material = read_json(material_path)
    instance = read_json(instance_path)

    params = merge_parameters(template, material, instance)
    validation_report = validate_or_raise(template, material, instance, params, validation_report_path)
    base_shape = build_minimal_section_solid(params)
    shape, cut_counts = apply_holes(base_shape, params)
    export_step(shape, output_path)
    export_glb(shape, glb_path)
    interfaces = generate_interfaces(params)
    interfaces_path.write_text(json.dumps(interfaces, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    drawing_preview = generate_drawing_preview(template, material, instance, params, drawing_preview_path)
    validation_report["modelGenerated"] = True
    validation_report["assets"] = {
        "step": str(output_path),
        "glb": str(glb_path),
        "interfaces": str(interfaces_path),
        "drawingPreview": str(drawing_preview_path),
    }
    write_validation_report(validation_report, validation_report_path)

    return {
        "output": str(output_path),
        "glb": str(glb_path),
        "interfaces": str(interfaces_path),
        "validationReport": str(validation_report_path),
        "drawingPreview": str(drawing_preview_path),
        "parameters": {
            "height": params["height"],
            "sectionHeight": params["sectionHeight"],
            "sectionWidth": params["sectionWidth"],
            "thickness": params["thickness"],
            "materialGrade": params["materialGrade"],
            "surfaceTreatment": params["surfaceTreatment"],
            "neutralBendRadius": params["neutralBendRadius"],
            "face3Width": params["face3Width"],
            "face4Width": params["face4Width"],
            "face5LipWidth": params["face5LipWidth"],
        },
        "computedParameters": {
            "face12HoleCount": params["face12HoleCount"],
            "face3HoleCount": params["face3HoleCount"],
            "face4HoleCount": params["face4HoleCount"],
        },
        "holeCutCounts": cut_counts,
        "interfaceCounts": interfaces["summary"],
        "drawingSummary": drawing_preview,
        "boundingBox": shape_bounding_box(shape),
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
        output_dir / "studio-interfaces.json",
        output_dir / "studio-validation-report.json",
        output_dir / "studio-drawing.svg",
    )


def gen_step() -> TopoDS_Shape:
    template = read_json(DEFAULT_TEMPLATE)
    material = read_json(DEFAULT_MATERIAL)
    instance = read_json(DEFAULT_INSTANCE)
    params = merge_parameters(template, material, instance)
    validate_or_raise(template, material, instance, params, DEFAULT_VALIDATION_REPORT)
    base_shape = build_minimal_section_solid(params)
    shape, _ = apply_holes(base_shape, params)
    return shape


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Generate the default omega-column STEP and preview GLB models.")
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
