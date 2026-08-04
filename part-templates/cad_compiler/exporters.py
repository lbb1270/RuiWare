from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Any

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.Message import Message_ProgressRange
from OCP.RWGltf import RWGltf_CafWriter
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TColStd import TColStd_IndexedDataMapOfStringString
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.TopoDS import TopoDS_Shape
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.gp import gp_Trsf

from .errors import fail


MAX_STEP_BYTES = 128 * 1024 * 1024
MAX_GLB_BYTES = 64 * 1024 * 1024


def export_step(shape: TopoDS_Shape, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    status = writer.Write(str(output_path))
    if int(status) != 1 or not output_path.is_file() or output_path.stat().st_size == 0:
        raise fail("STEP_EXPORT_FAILED", f"STEP 导出失败：{output_path}", path=str(output_path))
    if output_path.stat().st_size > MAX_STEP_BYTES:
        raise fail("STEP_OUTPUT_TOO_LARGE", "STEP 输出超过大小限制", path=str(output_path), limitBytes=MAX_STEP_BYTES)


def export_glb(
    shape: TopoDS_Shape,
    output_path: Path,
    *,
    linear_deflection_mm: float = 0.15,
    angular_deflection: float = 0.4,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    transform = gp_Trsf()
    transform.SetValues(
        0.001, 0.0, 0.0, 0.0,
        0.0, 0.001, 0.0, 0.0,
        0.0, 0.0, 0.001, 0.0,
    )
    glb_shape = BRepBuilderAPI_Transform(shape, transform, True).Shape()
    mesh = BRepMesh_IncrementalMesh(
        glb_shape,
        linear_deflection_mm / 1000.0,
        False,
        angular_deflection,
        True,
    )
    mesh.Perform()
    if not mesh.IsDone():
        raise fail("GLB_MESH_FAILED", "GLB 网格化失败")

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
        raise fail("GLB_EXPORT_FAILED", f"GLB 导出失败：{output_path}", path=str(output_path))
    if output_path.stat().st_size > MAX_GLB_BYTES:
        raise fail("GLB_OUTPUT_TOO_LARGE", "GLB 输出超过大小限制", path=str(output_path), limitBytes=MAX_GLB_BYTES)
    return inspect_glb(output_path)


def inspect_glb(path: Path) -> dict[str, Any]:
    payload = path.read_bytes()
    if len(payload) < 20 or payload[:4] != b"glTF":
        raise fail("INVALID_GLB", "输出文件不是有效 GLB", path=str(path))
    version, total_length = struct.unpack_from("<II", payload, 4)
    if version != 2 or total_length != len(payload):
        raise fail("INVALID_GLB", "GLB 版本或文件长度无效", path=str(path))
    json_length, json_type = struct.unpack_from("<I4s", payload, 12)
    if json_type != b"JSON":
        raise fail("INVALID_GLB", "GLB 缺少 JSON 数据块", path=str(path))
    document = json.loads(payload[20 : 20 + json_length].decode("utf-8").rstrip(" \t\r\n\0"))
    positions = []
    triangles = 0
    for mesh in document.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            position_index = primitive.get("attributes", {}).get("POSITION")
            if position_index is not None:
                positions.append(document["accessors"][position_index])
            index = primitive.get("indices")
            if index is not None:
                triangles += int(document["accessors"][index].get("count", 0)) // 3
    if not positions or triangles <= 0:
        raise fail("EMPTY_GLB_MESH", "GLB 不包含有效三角网格", path=str(path))
    mins = [min(accessor["min"][axis] for accessor in positions) for axis in range(3)]
    maxs = [max(accessor["max"][axis] for accessor in positions) for axis in range(3)]
    if not all(math.isfinite(item) for item in mins + maxs):
        raise fail("INVALID_GLB_BOUNDS", "GLB 包围盒包含非有限数值", path=str(path))
    return {
        "triangleCount": triangles,
        "boundingBoxMeters": {"min": mins, "max": maxs},
        "fileSizeBytes": len(payload),
    }
