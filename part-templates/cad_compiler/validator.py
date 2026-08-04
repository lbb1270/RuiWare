from __future__ import annotations

from typing import Any

from OCP.Bnd import Bnd_Box
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS_Shape

from .errors import fail
from .expressions import evaluate


def evaluate_rules(validation: dict[str, Any], parameters: dict[str, Any]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    failed_errors: list[dict[str, Any]] = []
    for rule in validation.get("rules", []):
        passed = bool(evaluate(rule["assert"], parameters))
        check = {
            "id": rule["id"],
            "severity": rule.get("severity", "error"),
            "status": "passed" if passed else "failed",
            "message": rule["message"],
        }
        checks.append(check)
        if not passed and check["severity"] == "error":
            failed_errors.append(check)
    if failed_errors:
        raise fail(
            "PARAMETER_VALIDATION_FAILED",
            "参数规则校验失败：" + "；".join(item["message"] for item in failed_errors),
            checks=checks,
        )
    return checks


def shape_facts(shape: TopoDS_Shape) -> dict[str, Any]:
    if shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():
        raise fail("INVALID_FINAL_BREP", "最终模型不是有效 B-Rep")
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    min_x, min_y, min_z, max_x, max_y, max_z = box.Get()
    volume_properties = GProp_GProps()
    surface_properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, volume_properties)
    BRepGProp.SurfaceProperties_s(shape, surface_properties)
    solids = 0
    explorer = TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        solids += 1
        explorer.Next()
    volume = volume_properties.Mass()
    if solids < 1 or volume <= 0:
        raise fail("FINAL_SHAPE_NOT_SOLID", "最终模型必须至少包含一个正体积实体", solids=solids, volume=volume)
    center = volume_properties.CentreOfMass()
    return {
        "validBRep": True,
        "solidCount": solids,
        "boundingBox": {
            "minX": min_x,
            "minY": min_y,
            "minZ": min_z,
            "maxX": max_x,
            "maxY": max_y,
            "maxZ": max_z,
            "sizeX": max_x - min_x,
            "sizeY": max_y - min_y,
            "sizeZ": max_z - min_z,
        },
        "volumeMm3": volume,
        "surfaceAreaMm2": surface_properties.Mass(),
        "centerOfMassMm": [center.X(), center.Y(), center.Z()],
    }
