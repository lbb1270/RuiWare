from __future__ import annotations

import unittest

from cad_compiler.errors import CompilerError
from cad_compiler.expressions import evaluate, resolve_structure


class ExpressionTests(unittest.TestCase):
    def test_nested_structured_expression(self) -> None:
        expression = {
            "op": "divide",
            "args": [
                {"op": "add", "args": [{"ref": "width"}, 10]},
                2,
            ],
        }
        self.assertEqual(evaluate(expression, {"width": 40}), 25)

    def test_structure_resolves_only_expression_objects(self) -> None:
        value = {"point": [{"ref": "x"}, 2, 3], "label": "fixed"}
        self.assertEqual(resolve_structure(value, {"x": 1}), {"point": [1, 2, 3], "label": "fixed"})

    def test_unknown_operator_is_rejected(self) -> None:
        with self.assertRaisesRegex(CompilerError, "不支持"):
            evaluate({"op": "import", "args": ["os"]}, {})

    def test_division_by_zero_is_rejected(self) -> None:
        with self.assertRaisesRegex(CompilerError, "除零"):
            evaluate({"op": "divide", "args": [1, 0]}, {})

    def test_if_uses_lazy_branch_evaluation(self) -> None:
        expression = {
            "op": "if",
            "args": [True, 5, {"op": "divide", "args": [1, 0]}],
        }
        self.assertEqual(evaluate(expression, {}), 5)


if __name__ == "__main__":
    unittest.main()
