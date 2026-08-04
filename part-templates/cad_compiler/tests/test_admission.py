from __future__ import annotations

import unittest
from pathlib import Path

from cad_compiler.admission import MAX_ADMISSION_CASES, build_admission_cases
from cad_compiler.compiler import load_template_bundle


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "basic-plate"


class AdmissionTests(unittest.TestCase):
    def test_nominal_and_parameter_boundaries_are_generated(self) -> None:
        template = load_template_bundle(FIXTURE)["template"]
        cases = build_admission_cases(template)
        names = {case["name"] for case in cases}
        self.assertIn("nominal", names)
        self.assertIn("width:min", names)
        self.assertIn("width:max", names)
        self.assertIn("holeRadius:min", names)
        self.assertIn("thickness:min", names)
        self.assertLessEqual(len(cases), MAX_ADMISSION_CASES)


if __name__ == "__main__":
    unittest.main()
