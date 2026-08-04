from __future__ import annotations

import copy
import unittest
from pathlib import Path

from cad_compiler.compiler import load_template_bundle
from cad_compiler.errors import CompilerError
from cad_compiler.io_utils import read_json, validate_schema
from cad_compiler.parameters import parameter_impacts, parameter_states, resolve_parameters


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "basic-plate"


class ParameterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = load_template_bundle(FIXTURE)
        self.template = self.bundle["template"]
        self.request = read_json(FIXTURE / "request.json")

    def test_material_and_computed_parameters(self) -> None:
        values, material = resolve_parameters(self.template, self.request)
        self.assertEqual(values["thickness"], 10)
        self.assertEqual(values["holeSpacing"], 20)
        self.assertEqual(values["halfSpacing"], 10)
        self.assertEqual(material, {"thickness": 10, "materialId": "TEST-PLATE-10"})

    def test_instance_information_is_an_allowed_business_payload(self) -> None:
        request = copy.deepcopy(self.request)
        request["instanceInformation"] = {
            "material": {}, "forming": {}, "processing": [],
            "hardware": [], "other": {}, "attachments": {},
        }
        values, _ = resolve_parameters(self.template, request)
        self.assertEqual(values["thickness"], 10)

    def test_material_parameter_cannot_be_overridden(self) -> None:
        request = dict(self.request)
        request["parameters"] = {"thickness": 2}
        with self.assertRaisesRegex(CompilerError, "只有 user 参数"):
            resolve_parameters(self.template, request)

    def test_unknown_parameter_is_rejected(self) -> None:
        request = dict(self.request)
        request["parameters"] = {"unknown": 1}
        with self.assertRaisesRegex(CompilerError, "未定义参数"):
            resolve_parameters(self.template, request)

    def test_template_parameter_cannot_be_overridden(self) -> None:
        request = dict(self.request)
        request["parameters"] = {"height": 30}
        with self.assertRaisesRegex(CompilerError, "只有 user 参数"):
            resolve_parameters(self.template, request)

    def test_instance_requires_material_snapshot(self) -> None:
        request = dict(self.request)
        request["material"] = {}
        with self.assertRaisesRegex(CompilerError, "原料快照缺少"):
            resolve_parameters(self.template, request, require_material=True)

    def test_user_parameter_requires_edit_policies(self) -> None:
        template = copy.deepcopy(self.template)
        template["parameters"]["width"].pop("lockPolicy")
        with self.assertRaises(CompilerError) as raised:
            resolve_parameters(template, self.request)
        self.assertEqual(raised.exception.code, "MISSING_PARAMETER_EDIT_POLICY")

    def test_binding_policy_flags_must_agree(self) -> None:
        template = copy.deepcopy(self.template)
        template["parameters"]["width"]["bindingPolicy"] = {
            "componentBindable": False,
            "whenBound": "parentControlled",
        }
        with self.assertRaises(CompilerError) as raised:
            resolve_parameters(template, self.request)
        self.assertEqual(raised.exception.code, "INVALID_PARAMETER_BINDING_POLICY")

    def test_required_parent_binding_and_instance_publish_lock_are_supported(self) -> None:
        template = copy.deepcopy(self.template)
        template["parameters"]["width"]["bindingPolicy"]["bindingMode"] = "required"
        template["parameters"]["width"]["lockPolicy"]["lockAt"] = "instancePublished"
        validate_schema(template, "template")
        values, _ = resolve_parameters(template, self.request)
        states = parameter_states(template, parameter_impacts({**self.bundle, "template": template}))
        self.assertEqual(values["width"], self.request["parameters"]["width"])
        self.assertEqual(states["width"]["controlMode"], "requiredParent")
        self.assertEqual(states["width"]["effectiveState"], "awaitingParent")
        self.assertEqual(states["width"]["lockAt"], "instancePublished")

    def test_non_bindable_parameter_rejects_binding_mode(self) -> None:
        template = copy.deepcopy(self.template)
        template["parameters"]["width"]["bindingPolicy"] = {
            "componentBindable": False,
            "whenBound": "notAllowed",
            "bindingMode": "optional",
        }
        with self.assertRaises(CompilerError) as raised:
            resolve_parameters(template, self.request)
        self.assertEqual(raised.exception.code, "INVALID_PARAMETER_BINDING_MODE")

    def test_impacts_propagate_through_computed_parameters(self) -> None:
        impacts = parameter_impacts(self.bundle)
        self.assertEqual(impacts["halfSpacing"], ["geometry", "interfaces"])
        self.assertEqual(impacts["holeSpacing"], ["geometry", "interfaces", "validation"])
        self.assertEqual(impacts["width"], ["geometry", "interfaces", "validation"])

    def test_parameter_states_are_derived_from_source_and_policy(self) -> None:
        states = parameter_states(self.template, parameter_impacts(self.bundle))
        self.assertTrue(states["width"]["directEditable"])
        self.assertTrue(states["width"]["componentBindable"])
        self.assertEqual(states["width"]["whenBound"], "parentControlled")
        self.assertEqual(states["thickness"]["effectiveState"], "materialControlled")
        self.assertEqual(states["height"]["effectiveState"], "templateControlled")
        self.assertEqual(states["halfSpacing"]["effectiveState"], "computed")


if __name__ == "__main__":
    unittest.main()
