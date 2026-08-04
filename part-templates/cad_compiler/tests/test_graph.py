from __future__ import annotations

import unittest

from cad_compiler.errors import CompilerError
from cad_compiler.graph import execute_graph
from cad_compiler.validator import shape_facts


class GraphTests(unittest.TestCase):
    def test_closed_profile_and_extrude(self) -> None:
        geometry = {
            "nodes": [
                {
                    "id": "outline",
                    "operator": "sketch.closedProfile",
                    "args": {
                        "segments": [
                            {"type": "line", "start": [0, 0], "end": [10, 0]},
                            {"type": "line", "start": [10, 0], "end": [10, 5]},
                            {"type": "line", "start": [10, 5], "end": [0, 5]},
                            {"type": "line", "start": [0, 5], "end": [0, 0]}
                        ]
                    }
                },
                {
                    "id": "body",
                    "operator": "solid.extrude",
                    "inputs": {"profile": {"node": "outline"}},
                    "args": {"distance": 2}
                }
            ],
            "output": "body"
        }
        result, trace = execute_graph(geometry, {})
        facts = shape_facts(result.value)
        self.assertAlmostEqual(facts["volumeMm3"], 100, places=5)
        self.assertEqual(trace["executionOrder"], ["outline", "body"])

    def test_unknown_operator_is_rejected(self) -> None:
        geometry = {"nodes": [{"id": "bad", "operator": "python.exec"}], "output": "bad"}
        with self.assertRaisesRegex(CompilerError, "不支持的几何算子"):
            execute_graph(geometry, {})

    def test_cycle_is_rejected(self) -> None:
        geometry = {
            "nodes": [
                {"id": "a", "operator": "boolean.cut", "inputs": {"target": {"node": "b"}}},
                {"id": "b", "operator": "boolean.cut", "inputs": {"target": {"node": "a"}}}
            ],
            "output": "a"
        }
        with self.assertRaisesRegex(CompilerError, "循环依赖"):
            execute_graph(geometry, {})

    def test_unknown_transform_input_is_rejected_by_registry_contract(self) -> None:
        geometry = {
            "nodes": [
                {"id": "profile", "operator": "sketch.circle", "args": {"radius": 5}},
                {
                    "id": "placed",
                    "operator": "transform.place",
                    "inputs": {"shape": {"node": "profile"}},
                    "args": {"translation": [10, 0, 0]},
                },
            ],
            "output": "placed",
        }
        with self.assertRaises(CompilerError) as raised:
            execute_graph(geometry, {})
        error = raised.exception
        self.assertEqual(error.code, "OPERATOR_SIGNATURE_MISMATCH")
        self.assertEqual(error.node_id, "placed")
        self.assertEqual(error.details["unknownInputs"], ["shape"])
        self.assertEqual(error.details["missingInputs"], ["source"])
        self.assertEqual(error.details["expectedSignature"]["inputs"]["source"]["kinds"], ["profile", "shape", "shape-list"])

    def test_unknown_argument_is_rejected_before_geometry_execution(self) -> None:
        geometry = {
            "nodes": [
                {
                    "id": "profile",
                    "operator": "sketch.circle",
                    "args": {"radius": 5, "diameter": 10},
                }
            ],
            "output": "profile",
        }
        with self.assertRaises(CompilerError) as raised:
            execute_graph(geometry, {})
        self.assertEqual(raised.exception.code, "OPERATOR_SIGNATURE_MISMATCH")
        self.assertEqual(raised.exception.details["unknownArguments"], ["diameter"])

    def test_argument_type_error_is_structured_compiler_error(self) -> None:
        geometry = {
            "nodes": [{"id": "bad", "operator": "sketch.circle", "args": {"radius": "abc"}}],
            "output": "bad",
        }
        with self.assertRaises(CompilerError) as raised:
            execute_graph(geometry, {})
        self.assertEqual(raised.exception.code, "OPERATOR_ARGUMENT_VALIDATION_FAILED")
        self.assertEqual(raised.exception.node_id, "bad")
        self.assertEqual(raised.exception.details["path"], "radius")

    def test_impossible_input_type_is_rejected_from_declared_output_kind(self) -> None:
        geometry = {
            "nodes": [
                {"id": "profile", "operator": "sketch.rectangle", "args": {"width": 10, "height": 10}},
                {"id": "body", "operator": "solid.extrude", "inputs": {"profile": {"node": "profile"}}, "args": {"distance": 2}},
                {"id": "invalid", "operator": "solid.extrude", "inputs": {"profile": {"node": "body"}}, "args": {"distance": 2}},
            ],
            "output": "invalid",
        }
        with self.assertRaises(CompilerError) as raised:
            execute_graph(geometry, {})
        self.assertEqual(raised.exception.code, "OPERATOR_INPUT_TYPE_MISMATCH")
        self.assertEqual(raised.exception.details["sourceNode"], "body")


if __name__ == "__main__":
    unittest.main()
