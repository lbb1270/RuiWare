from __future__ import annotations

import copy
import unittest
from pathlib import Path

from cad_compiler.compiler import load_template_bundle
from cad_compiler.errors import CompilerError
from cad_compiler.io_utils import read_json, validate_schema
from cad_compiler.parameters import resolve_parameters


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "basic-plate"


class SecurityBoundaryTests(unittest.TestCase):
    def test_template_cannot_declare_generator(self) -> None:
        template = read_json(FIXTURE / "template.json")
        template["generator"] = {"entry": "generator.py"}
        with self.assertRaisesRegex(CompilerError, "Schema"):
            validate_schema(template, "template")

    def test_geometry_cannot_declare_import(self) -> None:
        geometry = read_json(FIXTURE / "geometry.json")
        geometry["nodes"][0]["import"] = "os"
        with self.assertRaisesRegex(CompilerError, "Schema"):
            validate_schema(geometry, "geometry")

    def test_request_rejects_extra_execution_field(self) -> None:
        template = load_template_bundle(FIXTURE)["template"]
        request = read_json(FIXTURE / "request.json")
        request["command"] = "calc.exe"
        with self.assertRaisesRegex(CompilerError, "不允许的顶层字段"):
            resolve_parameters(template, request)

    def test_material_snapshot_rejects_nested_payload(self) -> None:
        template = load_template_bundle(FIXTURE)["template"]
        request = copy.deepcopy(read_json(FIXTURE / "request.json"))
        request["material"]["payload"] = {"path": "../../outside"}
        with self.assertRaisesRegex(CompilerError, "只能包含标量"):
            resolve_parameters(template, request)

    def test_non_numeric_parameter_cannot_declare_numeric_bounds(self) -> None:
        template = read_json(FIXTURE / "template.json")
        template["parameters"]["grade"] = {
            "type": "string",
            "source": "user",
            "required": True,
            "default": "Q235",
            "min": 1,
        }
        with self.assertRaisesRegex(CompilerError, "Schema"):
            validate_schema(template, "template")


if __name__ == "__main__":
    unittest.main()
