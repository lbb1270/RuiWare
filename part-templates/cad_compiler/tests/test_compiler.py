from __future__ import annotations

import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

from cad_compiler.compiler import _resolve_instance_information, compile_instance, compile_preview
from cad_compiler.errors import CompilerError
from cad_compiler.io_utils import read_json


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "basic-plate"
ROUND_TUBE_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "round-tube-brace"


def instance_definition() -> dict:
    empty = lambda label: {"label": label, "collection": False, "fields": []}
    return {
        "material": {"label": "原料", "collection": False, "fields": [{"id": "thickness", "label": "厚度", "type": "number", "source": "material", "required": True, "editableInInstance": False}]},
        "forming": empty("成形"),
        "processing": {"label": "加工", "collection": True, "minItems": 1, "maxItems": 2, "fields": [{"id": "process", "label": "工序", "type": "enum", "source": "user", "required": True, "editableInInstance": True, "options": ["切割", "冲孔"]}]},
        "hardware": {"label": "五金", "collection": True, "minItems": 0, "maxItems": 1, "fields": [{"id": "materialId", "label": "五金", "type": "libraryRef", "source": "user", "required": True, "editableInInstance": True, "library": "hardware"}]},
        "other": empty("其他"),
        "attachments": empty("附件"),
    }


class CompilerIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.request = read_json(FIXTURE / "request.json")

    def test_preview_exports_nonempty_consistent_glb(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            glb_path = Path(directory) / "preview.glb"
            result = compile_preview(FIXTURE, self.request, glb_path)
            self.assertTrue(glb_path.is_file())
            self.assertGreater(glb_path.stat().st_size, 0)
            self.assertGreater(result["validation"]["glb"]["triangleCount"], 0)
            self.assertLessEqual(result["validation"]["glb"]["cadBoundsMaxDifferenceMm"], 0.5)
            self.assertEqual(result["interfaceCount"], 4)
            self.assertEqual(len(result["interfaces"]["interfaces"]), 4)
            self.assertEqual(result["interfaces"]["interfaces"][2]["origin"], [-10.0, 0.0, 5.0])

    def test_instance_exports_complete_artifact_set(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            result = compile_instance(FIXTURE, self.request, output)
            for name in ("model.step", "model.glb", "instance.json", "interfaces.json", "validation-report.json"):
                self.assertTrue((output / name).is_file(), name)
                self.assertGreater((output / name).stat().st_size, 0, name)
            expected_volume = 40 * 20 * 10 - 2 * math.pi * 3 * 3 * 10
            self.assertAlmostEqual(result["geometry"]["volumeMm3"], expected_volume, delta=0.1)
            report = json.loads((output / "validation-report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["provenance"]["templateId"], "compiler-basic-plate")
            self.assertEqual(report["provenance"]["materialCategory"], "板材")
            self.assertEqual(report["provenance"]["operatorSetVersion"], "1.2")
            self.assertEqual(report["geometry"]["solidCount"], 1)
            self.assertEqual(len(report["geometry"]["centerOfMassMm"]), 3)
            instance = json.loads((output / "instance.json").read_text(encoding="utf-8"))
            self.assertEqual(instance["materialCategory"], "板材")
            self.assertEqual(instance["parameterStates"]["width"]["effectiveState"], "editable")
            self.assertEqual(
                instance["parameterStates"]["width"]["impacts"],
                ["geometry", "interfaces", "validation"],
            )
            interfaces = json.loads((output / "interfaces.json").read_text(encoding="utf-8"))
            self.assertEqual(len(interfaces["interfaces"]), 4)
            self.assertEqual(interfaces["interfaces"][2]["id"], "holeCenter.1")
            self.assertEqual(interfaces["interfaces"][2]["origin"], [-10.0, 0.0, 5.0])
            self.assertEqual(interfaces["interfaces"][3]["origin"], [10.0, 0.0, 5.0])

    def test_round_tube_brace_with_two_transverse_holes_exports_preview(self) -> None:
        request = read_json(ROUND_TUBE_FIXTURE / "request.json")
        with tempfile.TemporaryDirectory() as directory:
            glb_path = Path(directory) / "round-tube-brace.glb"
            result = compile_preview(ROUND_TUBE_FIXTURE, request, glb_path)
            facts = result["validation"]["geometry"]
            self.assertTrue(glb_path.is_file())
            self.assertEqual(facts["solidCount"], 1)
            self.assertTrue(facts["validBRep"])
            self.assertGreater(result["validation"]["glb"]["triangleCount"], 0)
            graph = result["validation"]["graph"]
            order = graph["executionOrder"]
            self.assertLess(order.index("baseHoleProfile"), order.index("nearHoleProfile"))
            self.assertLess(order.index("nearHoleProfile"), order.index("nearHoleTool"))
            self.assertLess(order.index("nearHoleTool"), order.index("farHoleTool"))
            self.assertLess(order.index("farHoleTool"), order.index("result"))
            self.assertLess(order.index("result"), order.index("orientedResult"))
            result_types = {node["nodeId"]: node["resultType"] for node in graph["nodes"]}
            self.assertEqual(result_types["nearHoleProfile"], "profile")
            self.assertEqual(result_types["farHoleTool"], "shape")
            self.assertEqual(result_types["orientedResult"], "shape")

    def test_single_body_policy_rejects_disconnected_result(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            template_dir = Path(directory) / "template"
            shutil.copytree(FIXTURE, template_dir)
            geometry = read_json(template_dir / "geometry.json")
            geometry["nodes"] = [
                {"id": "profile", "operator": "sketch.rectangle", "args": {"width": 10, "height": 10}},
                {"id": "first", "operator": "solid.extrude", "inputs": {"profile": {"node": "profile"}}, "args": {"distance": 10}},
                {"id": "second", "operator": "transform.place", "inputs": {"source": {"node": "first"}}, "args": {"translation": [100, 0, 0]}},
                {"id": "result", "operator": "boolean.fuse", "inputs": {"target": {"node": "first"}, "tools": {"node": "second"}}},
            ]
            geometry["output"] = "result"
            (template_dir / "geometry.json").write_text(json.dumps(geometry), encoding="utf-8")
            with self.assertRaises(CompilerError) as raised:
                compile_preview(template_dir, self.request, Path(directory) / "invalid.glb")
            self.assertEqual(raised.exception.code, "BODY_POLICY_VIOLATION")

    def test_instance_information_enforces_required_fields_and_collection_limits(self) -> None:
        template = {"instanceDefinition": instance_definition()}
        with self.assertRaises(CompilerError) as missing_collection:
            _resolve_instance_information(template, {"instanceInformation": {}}, {}, {"thickness": 2.0})
        self.assertEqual(missing_collection.exception.code, "INSTANCE_COLLECTION_RANGE")
        with self.assertRaises(CompilerError) as missing_field:
            _resolve_instance_information(template, {"instanceInformation": {"processing": [{}]}}, {}, {"thickness": 2.0})
        self.assertEqual(missing_field.exception.code, "INSTANCE_FIELD_REQUIRED")

    def test_instance_information_rejects_invalid_enum_and_unknown_field(self) -> None:
        template = {"instanceDefinition": instance_definition()}
        with self.assertRaises(CompilerError) as invalid_enum:
            _resolve_instance_information(template, {"instanceInformation": {"processing": [{"process": "焊接"}]}}, {}, {"thickness": 2.0})
        self.assertEqual(invalid_enum.exception.code, "INSTANCE_FIELD_TYPE")
        with self.assertRaises(CompilerError) as unknown_field:
            _resolve_instance_information(template, {"instanceInformation": {"processing": [{"process": "切割", "typo": True}]}}, {}, {"thickness": 2.0})
        self.assertEqual(unknown_field.exception.code, "INSTANCE_FIELD_UNKNOWN")


if __name__ == "__main__":
    unittest.main()
