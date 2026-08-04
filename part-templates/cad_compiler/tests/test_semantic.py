from __future__ import annotations

import copy
import unittest
from pathlib import Path

from cad_compiler.compiler import load_template_bundle
from cad_compiler.errors import CompilerError
from cad_compiler.semantic import validate_bundle_semantics


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "basic-plate"


class SemanticValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.documents = load_template_bundle(FIXTURE)

    def test_unknown_reference_in_lazy_branch_is_rejected_statically(self) -> None:
        documents = copy.deepcopy(self.documents)
        documents["template"]["parameters"]["conditional"] = {
            "type": "number",
            "source": "computed",
            "required": True,
            "expression": {"op": "if", "args": [True, 0, {"ref": "missingParameter"}]},
        }
        with self.assertRaises(CompilerError) as raised:
            validate_bundle_semantics(documents)
        self.assertEqual(raised.exception.code, "UNKNOWN_PARAMETER_REFERENCE")

    def test_category_and_subcategory_must_match_taxonomy(self) -> None:
        documents = copy.deepcopy(self.documents)
        documents["template"]["category"] = "横梁类"
        documents["template"]["subCategory"] = "立柱"
        with self.assertRaises(CompilerError) as raised:
            validate_bundle_semantics(documents)
        self.assertEqual(raised.exception.code, "CATEGORY_TAXONOMY_MISMATCH")

    def test_operator_set_version_must_match(self) -> None:
        documents = copy.deepcopy(self.documents)
        documents["geometry"]["operatorSetVersion"] = "9.9"
        with self.assertRaises(CompilerError) as raised:
            validate_bundle_semantics(documents)
        self.assertEqual(raised.exception.code, "OPERATOR_SET_VERSION_MISMATCH")


if __name__ == "__main__":
    unittest.main()
