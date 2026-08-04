"""Parametric CAD generator for the beam-hook / pillar-grab template.

This version keeps the four end outer profile corners square. The bend inner radius is still derived from material thickness; only the end outer corner fillet was removed.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any

from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_Transform
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
from OCP.Message import Message_ProgressRange
from OCP.RWGltf import RWGltf_CafWriter
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TColStd import TColStd_IndexedDataMapOfStringString
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape
from OCP.XCAFDoc import XCAFDoc_DocumentTool

ROOT = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = ROOT / "template.json"
DEFAULT_MATERIAL = ROOT / "examples" / "material-default.json"
DEFAULT_INSTANCE = ROOT / "examples" / "instance-default.json"
DEFAULT_OUTPUT = ROOT / "examples" / "output-default.step"
DEFAULT_GLB = ROOT / "examples" / "output-default.glb"
TEMPLATE_ID_ALIASES = {"tpl-004": "beam-hook"}


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def canonical_template_id(value: Any) -> str:
    text = str(value or "")
    return TEMPLATE_ID_ALIASES.get(text, text)


def template_defaults(template: dict[str, Any]) -> dict[str, Any]:
    defaults = dict(template.get("defaultParameters", {}))
    for name, definition in template.get("parameters", {}).items():
        if name not in defaults and isinstance(definition, dict) and "default" in definition:
            defaults[name] = definition["default"]
    return defaults


def merge_parameters(template: dict[str, Any], material: dict[str, Any], instance: dict[str, Any]) -> dict[str, Any]:
    if canonical_template_id(instance.get("templateId")) != canonical_template_id(template.get("templateId")):
        raise ValueError("instance templateId does not match template templateId")
    if instance.get("materialId") != material.get("materialId"):
        raise ValueError("instance materialId does not match material materialId")
    params = template_defaults(template)
    allowed = set(template.get("parameters", {})) | {"firstHoleOffset", "holePitch", "endOffset", "faceBFirstHoleOffset", "faceBEndOffset"}
    for name, value in instance.get("parameters", {}).items():
        if name in allowed:
            params[name] = value
    for field in template.get("materialBinding", {}).get("readFields", []):
        if field not in material:
            raise ValueError(f"material record is missing required field: {field}")
        params[field] = material[field]
    params["faceA_totalWidth"] = float(params["faceA_netWidth"]) + float(params["thickness"])
    params["bendInnerRadius"] = float(params["bendInnerRadiusFactor"]) * float(params["thickness"])
    params["endOuterCornerRadius"] = 0.0
    return params


def validate_parameters(params: dict[str, Any]) -> None:
    if float(params["length"]) <= 0:
        raise ValueError("length must be positive")
    if float(params["thickness"]) <= 0:
        raise ValueError("thickness must be positive")
    if "stockLength" in params and float(params["length"]) > float(params["stockLength"]):
        raise ValueError("length exceeds stockLength")
    if int(params.get("bendAngle", 90)) != 90:
        raise ValueError("bendAngle must be 90")
    if float(params.get("endOuterCornerRadius", 0)) != 0:
        raise ValueError("endOuterCornerRadius must be 0 for square end outer corners")
    if params.get("materialCategory") != "flat-steel-plate":
        raise ValueError("materialCategory must be flat-steel-plate")


def make_prism_from_points(points: list[tuple[float, float, float]], vector: tuple[float, float, float]) -> TopoDS_Shape:
    polygon = BRepBuilderAPI_MakePolygon()
    for x, y, z in points:
        polygon.Add(gp_Pnt(x, y, z))
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    shape = BRepPrimAPI_MakePrism(face, gp_Vec(*vector)).Shape()
    if shape.IsNull():
        raise RuntimeError("failed to create prism")
    return shape


def section_points(params: dict[str, Any]) -> list[tuple[float, float]]:
    t = float(params["thickness"])
    a = float(params["faceA_totalWidth"])
    b = float(params["faceB_width"])
    return [(0, 0), (0, b), (t, b), (t, t), (a, t), (a, 0)]


def build_l_section(params: dict[str, Any]) -> TopoDS_Shape:
    length = float(params["length"])
    yz = section_points(params)
    points = [(0.0, y, z) for y, z in yz]
    solid = make_prism_from_points(points, (length, 0, 0))
    radius = float(params.get("bendInnerRadius", 0))
    if radius <= 0:
        return solid
    fillet = BRepFilletAPI_MakeFillet(solid)
    explorer = TopExp_Explorer(solid, TopAbs_EDGE)
    added = 0
    while explorer.More():
        edge = TopoDS.Edge_s(explorer.Current())
        box = Bnd_Box()
        BRepBndLib.Add_s(edge, box)
        xmin, ymin, zmin, xmax, ymax, zmax = box.Get()
        if abs(ymin) < 1e-6 and abs(ymax) < 1e-6 and abs(zmin) < 1e-6 and abs(zmax) < 1e-6:
            fillet.Add(radius, edge)
            added += 1
        explorer.Next()
    return fillet.Shape() if added else solid


def rect_cutter_face_a(x: float, y: float, sx: float, sy: float, params: dict[str, Any]) -> TopoDS_Shape:
    t = float(params["thickness"])
    m = max(2.0, t)
    pts = [(x - sx / 2, y - sy / 2, -m), (x + sx / 2, y - sy / 2, -m), (x + sx / 2, y + sy / 2, -m), (x - sx / 2, y + sy / 2, -m)]
    return make_prism_from_points(pts, (0, 0, t + 2 * m))


def round_cutter_face_a(x: float, y: float, diameter: float, params: dict[str, Any]) -> TopoDS_Shape:
    t = float(params["thickness"])
    m = max(2.0, t)
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, -m), gp_Dir(0, 0, 1)), diameter / 2, t + 2 * m).Shape()


def round_cutter_face_b(x: float, z: float, diameter: float, params: dict[str, Any]) -> TopoDS_Shape:
    t = float(params["thickness"])
    m = max(2.0, t)
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, -m, z), gp_Dir(0, 1, 0)), diameter / 2, t + 2 * m).Shape()


def oblong_points(cx: float, cz: float, length: float, width: float, segments: int = 16) -> list[tuple[float, float]]:
    if length < width:
        raise ValueError("oblong length must be greater than or equal to width")
    r = width / 2
    straight = (length - width) / 2
    pts = []
    for i in range(segments + 1):
        a = math.pi / 2 - math.pi * i / segments
        pts.append((cx + straight + r * math.cos(a), cz + r * math.sin(a)))
    for i in range(segments + 1):
        a = -math.pi / 2 - math.pi * i / segments
        pts.append((cx - straight + r * math.cos(a), cz + r * math.sin(a)))
    return pts


def oblong_cutter_face_b(x: float, z: float, length: float, width: float, params: dict[str, Any]) -> TopoDS_Shape:
    t = float(params["thickness"])
    m = max(2.0, t)
    pts = [(px, -m, pz) for px, pz in oblong_points(x, z, length, width)]
    return make_prism_from_points(pts, (0, t + 2 * m, 0))


def face_b_centers(params: dict[str, Any], count_name: str) -> list[float]:
    count = int(params.get(count_name, 0))
    if count <= 0:
        return []
    pitch = float(params.get("holePitch", params.get("hookHolePitch", 50)))
    first = float(params.get("firstHoleOffset", params.get("faceBFirstHoleOffset", pitch)))
    end = float(params.get("endOffset", params.get("faceBEndOffset", first)))
    limit = float(params["length"]) - end
    result = []
    x = first
    while x <= limit + 1e-9 and len(result) < count:
        result.append(x)
        x += pitch
    if len(result) < count:
        raise ValueError(f"{count_name} does not fit within length")
    return result


def cut_shape(shape: TopoDS_Shape, cutter: TopoDS_Shape, label: str) -> TopoDS_Shape:
    cut = BRepAlgoAPI_Cut(shape, cutter)
    cut.Build()
    if not cut.IsDone() or cut.Shape().IsNull():
        raise RuntimeError(f"failed to cut {label}")
    return cut.Shape()


def apply_holes(shape: TopoDS_Shape, params: dict[str, Any]) -> tuple[TopoDS_Shape, list[dict[str, Any]]]:
    holes: list[dict[str, Any]] = []
    t = float(params["thickness"])
    count = int(params.get("hookHoleCount", 0))
    h = float(params.get("hookHoleHeight", 0))
    w = float(params.get("hookHoleWidth", 0))
    pitch = float(params.get("hookHolePitch", 0))
    first_x = float(params.get("hookHoleBottomClearance", 0)) - h / 2
    y = float(params.get("hookHoleEdgeOffset", 0))
    result = shape
    for i in range(count):
        x = first_x + i * pitch
        result = cut_shape(result, rect_cutter_face_a(x, y, h, w, params), f"faceA-hook-{i + 1}")
        holes.append({"id": f"faceA-hook-{i + 1}", "face": "faceA", "holeType": "rectangular", "center": [x, y, t / 2], "size": {"lengthX": h, "widthY": w}})
    for i in range(int(params.get("roundHoleCount_A", 0))):
        x = float(params["roundHoleBottomDist_A"]) + i * pitch
        y = float(params["faceA_netWidth"]) / 2
        d = float(params["roundHoleDiameter_A"])
        result = cut_shape(result, round_cutter_face_a(x, y, d, params), f"faceA-round-{i + 1}")
        holes.append({"id": f"faceA-round-{i + 1}", "face": "faceA", "holeType": "round", "center": [x, y, t / 2], "diameter": d})
    mode = params.get("faceB_holeMode", "none")
    if mode in ("round_only", "round_plus_oblong"):
        z = float(params["faceB_width"]) / 2
        d = float(params["roundHoleDiameter_B"])
        for i, x in enumerate(face_b_centers(params, "roundHoleCount_B")):
            result = cut_shape(result, round_cutter_face_b(x, z, d, params), f"faceB-round-{i + 1}")
            holes.append({"id": f"faceB-round-{i + 1}", "face": "faceB", "holeType": "round", "center": [x, t / 2, z], "diameter": d})
    if mode == "round_plus_oblong":
        z = float(params["faceB_width"]) / 2
        length = float(params["oblongHoleLength_B"])
        width = float(params["oblongHoleWidth_B"])
        for i, x in enumerate(face_b_centers(params, "oblongHoleCount_B")):
            result = cut_shape(result, oblong_cutter_face_b(x, z, length, width, params), f"faceB-oblong-{i + 1}")
            holes.append({"id": f"faceB-oblong-{i + 1}", "face": "faceB", "holeType": "oblong", "center": [x, t / 2, z], "size": {"lengthX": length, "widthZ": width}})
    return result, holes


def shape_bounding_box(shape: TopoDS_Shape) -> dict[str, float]:
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    xmin, ymin, zmin, xmax, ymax, zmax = box.Get()
    return {"minX": xmin, "minY": ymin, "minZ": zmin, "maxX": xmax, "maxY": ymax, "maxZ": zmax, "sizeX": xmax - xmin, "sizeY": ymax - ymin, "sizeZ": zmax - zmin}


def shape_volume(shape: TopoDS_Shape) -> float:
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass()


def export_step(shape: TopoDS_Shape, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    status = writer.Write(str(output))
    if int(status) != 1:
        raise RuntimeError(f"failed to write STEP file: {output}")


def export_glb(shape: TopoDS_Shape, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    trsf = gp_Trsf()
    trsf.SetValues(0.001, 0, 0, 0, 0, 0.001, 0, 0, 0, 0, 0.001, 0)
    glb_shape = BRepBuilderAPI_Transform(shape, trsf, True).Shape()
    mesh = BRepMesh_IncrementalMesh(glb_shape, 0.00015, False, 0.4, True)
    mesh.Perform()
    if not mesh.IsDone():
        raise RuntimeError("failed to mesh shape for GLB export")
    doc = TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    tool.AddShape(glb_shape, False, False)
    writer = RWGltf_CafWriter(TCollection_AsciiString(str(output)), True)
    writer.SetParallel(True)
    writer.SetMergeFaces(True)
    ok = writer.Perform(doc, TColStd_IndexedDataMapOfStringString(), Message_ProgressRange())
    if not ok or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"failed to write GLB file: {output}")


def glb_bounding_box_mm(path: Path) -> dict[str, float]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("not a GLB file")
    version, total = struct.unpack_from("<II", data, 4)
    if version != 2 or total != len(data):
        raise ValueError("invalid GLB header")
    json_len, json_type = struct.unpack_from("<I4s", data, 12)
    if json_type != b"JSON":
        raise ValueError("invalid GLB JSON chunk")
    doc = json.loads(data[20:20 + json_len].decode("utf-8").rstrip(" \t\r\n\0"))
    mins = [float("inf"), float("inf"), float("inf")]
    maxs = [float("-inf"), float("-inf"), float("-inf")]
    for accessor in doc.get("accessors", []):
        amin = accessor.get("min")
        amax = accessor.get("max")
        if isinstance(amin, list) and isinstance(amax, list) and len(amin) >= 3 and len(amax) >= 3:
            for i in range(3):
                mins[i] = min(mins[i], amin[i])
                maxs[i] = max(maxs[i], amax[i])
    if not all(math.isfinite(v) for v in mins + maxs):
        raise ValueError("GLB has no finite bounds")
    return {"minX": mins[0] * 1000, "minY": mins[1] * 1000, "minZ": mins[2] * 1000, "maxX": maxs[0] * 1000, "maxY": maxs[1] * 1000, "maxZ": maxs[2] * 1000, "sizeX": (maxs[0] - mins[0]) * 1000, "sizeY": (maxs[1] - mins[1]) * 1000, "sizeZ": (maxs[2] - mins[2]) * 1000}


def generate(template_path: Path = DEFAULT_TEMPLATE, material_path: Path = DEFAULT_MATERIAL, instance_path: Path = DEFAULT_INSTANCE, output_path: Path = DEFAULT_OUTPUT, glb_path: Path = DEFAULT_GLB) -> dict[str, Any]:
    template = read_json(template_path)
    material = read_json(material_path)
    instance = read_json(instance_path)
    params = merge_parameters(template, material, instance)
    validate_parameters(params)
    base = build_l_section(params)
    base_volume = shape_volume(base)
    solid, holes = apply_holes(base, params)
    export_step(solid, output_path)
    export_glb(solid, glb_path)
    volume = shape_volume(solid)
    return {"status": "ok", "output": str(output_path), "glbOutput": str(glb_path), "templateId": template["templateId"], "templateVersion": template.get("version"), "materialId": material["materialId"], "resolvedParameters": {"length": params["length"], "thickness": params["thickness"], "faceA_netWidth": params["faceA_netWidth"], "faceA_totalWidth": params["faceA_totalWidth"], "faceB_width": params["faceB_width"], "bendInnerRadius": params["bendInnerRadius"], "endOuterCornerRadius": 0, "bendAngle": params["bendAngle"], "materialGrade": params["materialGrade"], "materialCategory": params["materialCategory"]}, "holeSummary": {"total": len(holes), "faceA": sum(1 for h in holes if h["face"] == "faceA"), "faceB": sum(1 for h in holes if h["face"] == "faceB"), "holes": holes}, "boundingBox": shape_bounding_box(solid), "glbBoundingBox": glb_bounding_box_mm(glb_path), "volume": volume, "baseVolumeBeforeHoles": base_volume, "removedVolume": base_volume - volume, "cornerRule": "four end outer profile corners are square; no end fillet is generated"}


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Generate beam-hook / pillar-grab STEP and GLB files.")
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--material", type=Path, default=DEFAULT_MATERIAL)
    parser.add_argument("--instance", type=Path, default=DEFAULT_INSTANCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--glb", type=Path, default=DEFAULT_GLB)
    args = parser.parse_args()
    result = generate(args.template, args.material, args.instance, args.output, args.glb)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
