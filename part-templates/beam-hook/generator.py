"""Parametric STEP generator for the beam-hook template.

Coordinate convention:
- +X is the part length axis, 0..length.
- +Y is the faceA wing-width direction, 0..faceA_totalWidth.
- +Z is the faceB wing-width direction, 0..faceB_width.
- faceA holes cut through the plate thickness along Z.
- faceB holes cut through the plate thickness along Y.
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
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_Transform,
)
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

Point2D = tuple[float, float]
Point3D = tuple[float, float, float]


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def canonical_template_id(template_id: Any) -> str:
    text = str(template_id or "")
    return TEMPLATE_ID_ALIASES.get(text, text)


def template_defaults(template: dict[str, Any]) -> dict[str, Any]:
    defaults: dict[str, Any] = dict(template.get("defaultParameters", {}))
    for name, definition in template.get("parameters", {}).items():
        if name not in defaults and "default" in definition:
            defaults[name] = definition["default"]
    return defaults


def merge_parameters(
    template: dict[str, Any],
    material: dict[str, Any],
    instance: dict[str, Any],
) -> dict[str, Any]:
    if canonical_template_id(instance.get("templateId")) != canonical_template_id(template.get("templateId")):
        raise ValueError(
            f"instance templateId '{instance.get('templateId')}' "
            f"!= template templateId '{template.get('templateId')}'"
        )
    if instance.get("materialId") != material.get("materialId"):
        raise ValueError(
            f"instance materialId '{instance.get('materialId')}' "
            f"!= material materialId '{material.get('materialId')}'"
        )

    parameters = template_defaults(template)

    template_param_names = set(template.get("parameters", {}))
    runtime_hole_params = {
        "hookHoleFirstOffset",
        "hookHoleEndOffset",
        "firstHoleOffset",
        "holePitch",
        "endOffset",
    }
    for name, value in instance.get("parameters", {}).items():
        if name in template_param_names or name in runtime_hole_params:
            parameters[name] = value

    read_fields = template.get("materialBinding", {}).get("readFields", [])
    for field in read_fields:
        if field not in material:
            raise ValueError(f"material record is missing required field: {field}")
        parameters[field] = material[field]

    thickness = float(parameters["thickness"])
    parameters["faceA_totalWidth"] = float(parameters["faceA_netWidth"]) + thickness
    parameters["bendInnerRadius"] = float(parameters["bendInnerRadiusFactor"]) * thickness
    parameters["endOuterCornerRadius"] = float(
        parameters.get("endOuterCornerRadius", thickness)
    )
    return parameters


def _section_polygon(params: dict[str, Any]) -> list[Point2D]:
    t = float(params["thickness"])
    face_a_total = float(params["faceA_netWidth"]) + t
    face_b_width = float(params["faceB_width"])
    return [
        (0.0, 0.0),
        (0.0, face_b_width),
        (t, face_b_width),
        (t, t),
        (face_a_total, t),
        (face_a_total, 0.0),
    ]


def _make_prism_from_yz_polygon(yz_points: list[Point2D], length: float) -> TopoDS_Shape:
    polygon = BRepBuilderAPI_MakePolygon()
    if len(yz_points) < 3:
        raise ValueError(f"section polygon has too few points: {len(yz_points)}")
    for y, z in yz_points:
        polygon.Add(gp_Pnt(0.0, y, z))
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(length, 0.0, 0.0)).Shape()


def _make_prism_from_3d_polygon(points: list[Point3D], vector: Point3D) -> TopoDS_Shape:
    polygon = BRepBuilderAPI_MakePolygon()
    if len(points) < 3:
        raise ValueError(f"cutter profile has too few points: {len(points)}")
    for x, y, z in points:
        polygon.Add(gp_Pnt(x, y, z))
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    prism = BRepPrimAPI_MakePrism(face, gp_Vec(*vector)).Shape()
    if prism.IsNull():
        raise RuntimeError("failed to build cutter prism")
    return prism


def _fillet_concave_corner(shape: TopoDS_Shape, radius: float, length: float) -> TopoDS_Shape:
    if radius <= 1e-9:
        return shape

    fillet = BRepFilletAPI_MakeFillet(shape)
    explorer = TopExp_Explorer(shape, TopAbs_EDGE)
    added = 0
    while explorer.More():
        edge = TopoDS.Edge_s(explorer.Current())
        adaptor = BRepAdaptor_Curve(edge)
        umin = adaptor.FirstParameter()
        umax = adaptor.LastParameter()
        mid = adaptor.Value((umin + umax) / 2.0)
        if abs(mid.Y()) < 1e-6 and abs(mid.Z()) < 1e-6 and -1e-6 <= mid.X() <= length + 1e-6:
            fillet.Add(radius, edge)
            added += 1
        explorer.Next()

    return fillet.Shape() if added else shape


def _fillet_end_outer_corners(shape: TopoDS_Shape, params: dict[str, Any]) -> TopoDS_Shape:
    radius = float(params.get("endOuterCornerRadius", 0.0))
    if radius <= 1e-9:
        return shape

    length = float(params["length"])
    thickness = float(params["thickness"])
    face_a_total = float(params["faceA_totalWidth"])
    face_b_width = float(params["faceB_width"])
    radius = min(radius, face_a_total * 0.45, face_b_width * 0.45, length * 0.45)

    fillet = BRepFilletAPI_MakeFillet(shape)
    explorer = TopExp_Explorer(shape, TopAbs_EDGE)
    added = 0
    while explorer.More():
        edge = TopoDS.Edge_s(explorer.Current())
        adaptor = BRepAdaptor_Curve(edge)
        umin = adaptor.FirstParameter()
        umax = adaptor.LastParameter()
        mid = adaptor.Value((umin + umax) / 2.0)

        at_end = abs(mid.X()) < 1e-6 or abs(mid.X() - length) < 1e-6
        on_face_a_free_corner = (
            abs(mid.Y() - face_a_total) < 1e-6
            and -1e-6 <= mid.Z() <= thickness + 1e-6
        )
        on_face_b_free_corner = (
            abs(mid.Z() - face_b_width) < 1e-6
            and -1e-6 <= mid.Y() <= thickness + 1e-6
        )
        if at_end and (on_face_a_free_corner or on_face_b_free_corner):
            fillet.Add(radius, edge)
            added += 1
        explorer.Next()

    return fillet.Shape() if added else shape


def build_l_section(params: dict[str, Any]) -> TopoDS_Shape:
    length = float(params["length"])
    prism = _make_prism_from_yz_polygon(_section_polygon(params), length)
    bent = _fillet_concave_corner(prism, float(params["bendInnerRadius"]), length)
    return _fillet_end_outer_corners(bent, params)


def _auto_linear_centers(
    length: float,
    pitch: float,
    first_center: float,
    end_center_offset: float,
) -> list[float]:
    if pitch <= 0:
        raise ValueError(f"hole pitch must be positive, got {pitch}")
    limit = length - end_center_offset
    centers: list[float] = []
    current = first_center
    while current <= limit + 1e-9:
        centers.append(current)
        current += pitch
    return centers


def _hook_hole_centers(params: dict[str, Any], template: dict[str, Any]) -> list[dict[str, Any]]:
    length = float(params["length"])
    count = int(params.get("hookHoleCount", 0))
    if count <= 0:
        return []
    width = float(params["hookHoleWidth"])
    height = float(params["hookHoleHeight"])
    pitch = float(params["hookHolePitch"])
    first_center = float(params.get("hookHoleFirstOffset", float(params["hookHoleBottomClearance"]) - height / 2.0))
    y_center = float(params["hookHoleEdgeOffset"])

    holes = []
    for index in range(count):
        x_center = first_center + index * pitch
        holes.append(
            {
                "id": f"faceA-hook-{index + 1}",
                "face": "faceA",
                "holeType": "rectangular",
                "center": [x_center, y_center, float(params["thickness"]) / 2.0],
                "size": {"lengthX": height, "widthY": width, "throughZ": float(params["thickness"])},
                "normal": [0, 0, 1],
                "drivenBy": "template.holeSystems.faceA.hookHoles",
            }
        )
    return holes


def _round_hole_a_centers(params: dict[str, Any]) -> list[dict[str, Any]]:
    count = int(params.get("roundHoleCount_A", 0))
    if count <= 0:
        return []
    diameter = float(params["roundHoleDiameter_A"])
    base_x = float(params["roundHoleBottomDist_A"])
    pitch = float(params.get("roundHolePitch_A", params.get("hookHolePitch", 0)))
    if count > 1 and pitch <= 0:
        raise ValueError("roundHolePitch_A or hookHolePitch must be positive for multiple A round holes")
    y_center = float(params["faceA_netWidth"]) / 2.0
    return [
        {
            "id": f"faceA-round-{index + 1}",
            "face": "faceA",
            "holeType": "round",
            "center": [base_x + index * pitch, y_center, float(params["thickness"]) / 2.0],
            "diameter": diameter,
            "normal": [0, 0, 1],
            "drivenBy": "template.holeSystems.faceA.roundHoles",
        }
        for index in range(count)
    ]


def _face_b_centers(params: dict[str, Any], count_param: str) -> list[float]:
    count = int(params.get(count_param, 0))
    if count <= 0:
        return []
    length = float(params["length"])
    pitch = float(params.get("holePitch", params.get("hookHolePitch", 50.0)))
    first_center = float(params.get("firstHoleOffset", params.get("faceBFirstHoleOffset", pitch)))
    end_offset = float(params.get("endOffset", params.get("faceBEndOffset", first_center)))
    centers = _auto_linear_centers(length, pitch, first_center, end_offset)
    if len(centers) < count:
        raise ValueError(f"{count_param}={count} does not fit length {length} with pitch {pitch}")
    return centers[:count]


def _round_hole_b_centers(params: dict[str, Any]) -> list[dict[str, Any]]:
    if params.get("faceB_holeMode", "none") not in ("round_only", "round_plus_oblong"):
        return []
    diameter = float(params["roundHoleDiameter_B"])
    z_center = float(params["faceB_width"]) / 2.0
    y_center = float(params["thickness"]) / 2.0
    return [
        {
            "id": f"faceB-round-{index + 1}",
            "face": "faceB",
            "holeType": "round",
            "center": [x_center, y_center, z_center],
            "diameter": diameter,
            "normal": [0, 1, 0],
            "drivenBy": "template.holeSystems.faceB.roundHoles",
        }
        for index, x_center in enumerate(_face_b_centers(params, "roundHoleCount_B"))
    ]


def _oblong_points(center_a: float, center_b: float, length: float, width: float, segments: int = 16) -> list[Point2D]:
    if length < width:
        raise ValueError(f"oblong length {length} must be >= width {width}")
    radius = width / 2.0
    straight = (length - width) / 2.0
    points: list[Point2D] = []
    for index in range(segments + 1):
        angle = math.pi / 2.0 - math.pi * index / segments
        points.append((center_a + straight + radius * math.cos(angle), center_b + radius * math.sin(angle)))
    for index in range(segments + 1):
        angle = -math.pi / 2.0 - math.pi * index / segments
        points.append((center_a - straight + radius * math.cos(angle), center_b + radius * math.sin(angle)))
    return points


def _oblong_hole_b_centers(params: dict[str, Any]) -> list[dict[str, Any]]:
    if params.get("faceB_holeMode") != "round_plus_oblong":
        return []
    length = float(params["oblongHoleLength_B"])
    width = float(params["oblongHoleWidth_B"])
    z_center = float(params["faceB_width"]) / 2.0
    y_center = float(params["thickness"]) / 2.0
    return [
        {
            "id": f"faceB-oblong-{index + 1}",
            "face": "faceB",
            "holeType": "oblong",
            "center": [x_center, y_center, z_center],
            "size": {"lengthX": length, "widthZ": width, "throughY": float(params["thickness"])},
            "normal": [0, 1, 0],
            "drivenBy": "template.holeSystems.faceB.oblongHoles",
        }
        for index, x_center in enumerate(_face_b_centers(params, "oblongHoleCount_B"))
    ]


def resolve_holes(template: dict[str, Any], params: dict[str, Any]) -> list[dict[str, Any]]:
    hole_systems = template.get("holeSystems", {})
    holes: list[dict[str, Any]] = []
    if "faceA" in hole_systems:
        holes.extend(_hook_hole_centers(params, template))
        holes.extend(_round_hole_a_centers(params))
    if "faceB" in hole_systems:
        holes.extend(_round_hole_b_centers(params))
        holes.extend(_oblong_hole_b_centers(params))
    return holes


def validate_hole_rules(holes: list[dict[str, Any]], params: dict[str, Any]) -> None:
    length = float(params["length"])
    thickness = float(params["thickness"])
    face_a_total = float(params["faceA_totalWidth"])
    face_b_width = float(params["faceB_width"])
    for hole in holes:
        x, y, z = (float(value) for value in hole["center"])
        if not (0.0 < x < length):
            raise ValueError(f"{hole['id']} center X={x} is outside length 0..{length}")
        if hole["face"] == "faceA":
            if hole["holeType"] == "rectangular":
                half_x = float(hole["size"]["lengthX"]) / 2.0
                half_y = float(hole["size"]["widthY"]) / 2.0
            else:
                half_x = half_y = float(hole["diameter"]) / 2.0
            if x - half_x < -1e-9 or x + half_x > length + 1e-9:
                raise ValueError(f"{hole['id']} exceeds part length")
            if y - half_y < -1e-9 or y + half_y > face_a_total + 1e-9:
                raise ValueError(f"{hole['id']} exceeds faceA width")
            if abs(z - thickness / 2.0) > 1e-9:
                raise ValueError(f"{hole['id']} must cut through faceA thickness direction Z")
        if hole["face"] == "faceB":
            if hole["holeType"] == "round":
                half_x = half_z = float(hole["diameter"]) / 2.0
            else:
                half_x = float(hole["size"]["lengthX"]) / 2.0
                half_z = float(hole["size"]["widthZ"]) / 2.0
            if x - half_x < -1e-9 or x + half_x > length + 1e-9:
                raise ValueError(f"{hole['id']} exceeds part length")
            if z - half_z < -1e-9 or z + half_z > face_b_width + 1e-9:
                raise ValueError(f"{hole['id']} exceeds faceB width")
            if abs(y - thickness / 2.0) > 1e-9:
                raise ValueError(f"{hole['id']} must cut through faceB thickness direction Y")


def _rectangular_a_cutter(hole: dict[str, Any], params: dict[str, Any]) -> TopoDS_Shape:
    x, y, _z = (float(value) for value in hole["center"])
    length_x = float(hole["size"]["lengthX"])
    width_y = float(hole["size"]["widthY"])
    thickness = float(params["thickness"])
    margin = max(2.0, thickness)
    points = [
        (x - length_x / 2.0, y - width_y / 2.0, -margin),
        (x + length_x / 2.0, y - width_y / 2.0, -margin),
        (x + length_x / 2.0, y + width_y / 2.0, -margin),
        (x - length_x / 2.0, y + width_y / 2.0, -margin),
    ]
    return _make_prism_from_3d_polygon(points, (0.0, 0.0, thickness + 2.0 * margin))


def _round_a_cutter(hole: dict[str, Any], params: dict[str, Any]) -> TopoDS_Shape:
    x, y, _z = (float(value) for value in hole["center"])
    thickness = float(params["thickness"])
    margin = max(2.0, thickness)
    axis = gp_Ax2(gp_Pnt(x, y, -margin), gp_Dir(0.0, 0.0, 1.0))
    return BRepPrimAPI_MakeCylinder(axis, float(hole["diameter"]) / 2.0, thickness + 2.0 * margin).Shape()


def _round_b_cutter(hole: dict[str, Any], params: dict[str, Any]) -> TopoDS_Shape:
    x, _y, z = (float(value) for value in hole["center"])
    thickness = float(params["thickness"])
    margin = max(2.0, thickness)
    axis = gp_Ax2(gp_Pnt(x, -margin, z), gp_Dir(0.0, 1.0, 0.0))
    return BRepPrimAPI_MakeCylinder(axis, float(hole["diameter"]) / 2.0, thickness + 2.0 * margin).Shape()


def _oblong_b_cutter(hole: dict[str, Any], params: dict[str, Any]) -> TopoDS_Shape:
    x, _y, z = (float(value) for value in hole["center"])
    thickness = float(params["thickness"])
    margin = max(2.0, thickness)
    profile = _oblong_points(x, z, float(hole["size"]["lengthX"]), float(hole["size"]["widthZ"]))
    points = [(px, -margin, pz) for px, pz in profile]
    return _make_prism_from_3d_polygon(points, (0.0, thickness + 2.0 * margin, 0.0))


def _hole_cutter(hole: dict[str, Any], params: dict[str, Any]) -> TopoDS_Shape:
    if hole["face"] == "faceA" and hole["holeType"] == "rectangular":
        return _rectangular_a_cutter(hole, params)
    if hole["face"] == "faceA" and hole["holeType"] == "round":
        return _round_a_cutter(hole, params)
    if hole["face"] == "faceB" and hole["holeType"] == "round":
        return _round_b_cutter(hole, params)
    if hole["face"] == "faceB" and hole["holeType"] == "oblong":
        return _oblong_b_cutter(hole, params)
    raise ValueError(f"unsupported hole: {hole['face']} {hole['holeType']}")


def apply_holes(
    solid: TopoDS_Shape,
    template: dict[str, Any],
    params: dict[str, Any],
) -> tuple[TopoDS_Shape, list[dict[str, Any]]]:
    holes = resolve_holes(template, params)
    validate_hole_rules(holes, params)
    result = solid
    for hole in holes:
        cut = BRepAlgoAPI_Cut(result, _hole_cutter(hole, params))
        cut.Build()
        if not cut.IsDone() or cut.Shape().IsNull():
            raise RuntimeError(f"failed to cut {hole['id']}")
        result = cut.Shape()
    return result, holes


def _hook_prong(hole: dict[str, Any], params: dict[str, Any]) -> TopoDS_Shape:
    x_center, y_center, _z_center = (float(value) for value in hole["center"])
    hole_height = float(hole["size"]["lengthX"])
    hole_width = float(hole["size"]["widthY"])
    thickness = float(params["thickness"])

    hole_bottom = x_center - hole_height / 2.0
    root_length = max(5.0, thickness * 2.0)
    projection = max(14.0, hole_height * 0.8)
    nose_drop = max(6.0, hole_height * 0.35)
    prong_width = max(thickness, hole_width - 2.0)
    y_start = y_center - prong_width / 2.0

    profile = [
        (hole_bottom - root_length, y_start, -thickness * 0.5),
        (hole_bottom - root_length, y_start, thickness),
        (hole_bottom + thickness, y_start, thickness),
        (hole_bottom + projection * 0.45, y_start, -projection * 0.45),
        (hole_bottom + projection, y_start, -projection),
        (hole_bottom + projection * 0.62, y_start, -(projection + nose_drop)),
        (hole_bottom + thickness, y_start, -(projection * 0.72 + nose_drop)),
        (hole_bottom - root_length * 0.35, y_start, -thickness),
    ]
    return _make_prism_from_3d_polygon(profile, (0.0, prong_width, 0.0))


def add_hook_prongs(
    solid: TopoDS_Shape,
    holes: list[dict[str, Any]],
    params: dict[str, Any],
) -> TopoDS_Shape:
    result = solid
    for hole in holes:
        if hole["face"] != "faceA" or hole["holeType"] != "rectangular":
            continue
        fuse = BRepAlgoAPI_Fuse(result, _hook_prong(hole, params))
        fuse.Build()
        if not fuse.IsDone() or fuse.Shape().IsNull():
            raise RuntimeError(f"failed to add hook prong for {hole['id']}")
        result = fuse.Shape()
    return result


def build_beam_hook(template: dict[str, Any], params: dict[str, Any]) -> tuple[TopoDS_Shape, list[dict[str, Any]]]:
    perforated, holes = apply_holes(build_l_section(params), template, params)
    return add_hook_prongs(perforated, holes, params), holes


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


def shape_volume(shape: TopoDS_Shape) -> float:
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass()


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
        raise RuntimeError("failed to mesh shape for GLB export")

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
        raise ValueError(f"not a GLB file: {output_path}")
    version, total_length = struct.unpack_from("<II", payload, 4)
    if version != 2 or total_length != len(payload):
        raise ValueError(f"invalid GLB v2 header: {output_path}")

    json_length, json_type = struct.unpack_from("<I4s", payload, 12)
    if json_type != b"JSON":
        raise ValueError(f"invalid GLB JSON chunk: {output_path}")
    gltf = json.loads(payload[20 : 20 + json_length].decode("utf-8").rstrip(" \t\r\n\0"))

    min_x = min_y = min_z = float("inf")
    max_x = max_y = max_z = float("-inf")
    for accessor in gltf.get("accessors", []):
        amin = accessor.get("min")
        amax = accessor.get("max")
        if amin is not None and amax is not None and len(amin) >= 3 and len(amax) >= 3:
            min_x = min(min_x, amin[0])
            min_y = min(min_y, amin[1])
            min_z = min(min_z, amin[2])
            max_x = max(max_x, amax[0])
            max_y = max(max_y, amax[1])
            max_z = max(max_z, amax[2])

    if not all(math.isfinite(value) for value in (min_x, min_y, min_z, max_x, max_y, max_z)):
        raise ValueError(f"GLB has no finite POSITION accessor bounds: {output_path}")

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
) -> tuple[TopoDS_Shape, dict[str, Any]]:
    template = read_json(template_path)
    material = read_json(material_path)
    instance = read_json(instance_path)
    parameters = merge_parameters(template, material, instance)
    solid, _holes = build_beam_hook(template, parameters)
    return solid, parameters


def preview_parameters(template: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    parameters = template_defaults(template)
    for name, value in overrides.items():
        if value not in (None, ""):
            parameters[name] = value

    thickness = float(parameters.get("thickness") or 3.0)
    parameters.setdefault("length", 120)
    parameters.setdefault("faceA_netWidth", 27)
    parameters.setdefault("faceB_width", 55)
    parameters.setdefault("bendAngle", 90)
    parameters.setdefault("bendInnerRadiusFactor", 1.5)
    parameters.setdefault("endOuterCornerRadius", thickness)
    parameters.setdefault("hookHoleCount", 2)
    parameters.setdefault("hookHoleWidth", 15)
    parameters.setdefault("hookHoleHeight", 20)
    parameters.setdefault("hookHolePitch", 50)
    parameters.setdefault("hookHoleBottomClearance", 45)
    parameters.setdefault("hookHoleEdgeOffset", 12)
    parameters.setdefault("roundHoleDiameter_A", 11)
    parameters.setdefault("roundHoleBottomDist_A", 60)
    parameters.setdefault("roundHoleCount_A", 1)
    parameters.setdefault("faceB_holeMode", "none")
    parameters.setdefault("roundHoleDiameter_B", 11)
    parameters.setdefault("roundHoleCount_B", 0)
    parameters.setdefault("oblongHoleLength_B", 25)
    parameters.setdefault("oblongHoleWidth_B", 9)
    parameters.setdefault("oblongHoleCount_B", 0)
    parameters["thickness"] = thickness
    parameters["faceA_totalWidth"] = float(parameters["faceA_netWidth"]) + thickness
    parameters["bendInnerRadius"] = float(parameters["bendInnerRadiusFactor"]) * thickness
    parameters["endOuterCornerRadius"] = float(parameters.get("endOuterCornerRadius") or thickness)
    return parameters


def generate_preview(
    template_path: Path,
    parameters_path: Path,
    glb_path: Path,
) -> dict[str, Any]:
    template = read_json(template_path)
    parameters = preview_parameters(template, read_json(parameters_path))
    solid, holes = build_beam_hook(template, parameters)
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    export_glb(solid, glb_path)
    return {
        "status": "ok",
        "mode": "preview",
        "glb": str(glb_path),
        "templateId": template.get("templateId"),
        "holeCount": len(holes),
        "boundingBox": shape_bounding_box(solid),
        "glbBoundingBox": glb_bounding_box_mm(glb_path),
    }


def generate(
    template_path: Path = DEFAULT_TEMPLATE,
    material_path: Path = DEFAULT_MATERIAL,
    instance_path: Path = DEFAULT_INSTANCE,
    output_path: Path = DEFAULT_OUTPUT,
    glb_path: Path = DEFAULT_GLB,
) -> dict[str, Any]:
    template = read_json(template_path)
    material = read_json(material_path)
    instance = read_json(instance_path)
    parameters = merge_parameters(template, material, instance)

    base_solid = build_l_section(parameters)
    base_volume = shape_volume(base_solid)
    perforated_solid, holes = apply_holes(base_solid, template, parameters)
    perforated_volume = shape_volume(perforated_solid)
    solid = add_hook_prongs(perforated_solid, holes, parameters)
    export_step(solid, output_path)
    export_glb(solid, glb_path)

    bbox = shape_bounding_box(solid)
    glb_bbox = glb_bounding_box_mm(glb_path)
    volume = shape_volume(solid)
    return {
        "status": "ok",
        "output": str(output_path),
        "glbOutput": str(glb_path),
        "templateId": template["templateId"],
        "templateVersion": template.get("version"),
        "materialId": material["materialId"],
        "resolvedParameters": {
            "length": parameters["length"],
            "thickness": parameters["thickness"],
            "faceA_netWidth": parameters["faceA_netWidth"],
            "faceA_totalWidth": parameters["faceA_totalWidth"],
            "faceB_width": parameters["faceB_width"],
            "bendInnerRadius": parameters["bendInnerRadius"],
            "endOuterCornerRadius": parameters["endOuterCornerRadius"],
            "bendAngle": parameters["bendAngle"],
            "materialGrade": parameters["materialGrade"],
            "materialCategory": parameters["materialCategory"],
        },
        "holeSummary": {
            "total": len(holes),
            "faceA": sum(1 for hole in holes if hole["face"] == "faceA"),
            "faceB": sum(1 for hole in holes if hole["face"] == "faceB"),
            "holes": holes,
        },
        "boundingBox": bbox,
        "glbBoundingBox": glb_bbox,
        "volume": volume,
        "baseVolumeBeforeHoles": base_volume,
        "volumeAfterHoles": perforated_volume,
        "removedVolume": base_volume - perforated_volume,
        "addedHookVolume": volume - perforated_volume,
        "note": "STEP is the primary CAD model; GLB is generated from the same Boolean-cut shape for platform preview.",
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
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Generate a beam-hook L-shaped bent-plate model."
    )
    parser.add_argument("command", choices=["preview", "instance"])
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--parameters", type=Path)
    parser.add_argument("--glb", type=Path)
    parser.add_argument("--instance", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()

    if args.command == "preview":
        if args.parameters is None or args.glb is None:
            parser.error("preview requires --parameters and --glb")
        result = generate_preview(args.template, args.parameters, args.glb)
    else:
        if args.instance is None or args.output_dir is None:
            parser.error("instance requires --instance and --output-dir")
        result = generate_instance(args.template, args.instance, args.output_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
