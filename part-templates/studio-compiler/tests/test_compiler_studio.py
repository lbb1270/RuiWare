from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


STUDIO = Path(__file__).resolve().parents[1]
PART_TEMPLATES = STUDIO.parent
SPEC = importlib.util.spec_from_file_location("declarative_studio_server", STUDIO / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(SERVER)


def valid_analysis(review_status: str = "draft") -> dict:
    result = {
        "schemaVersion": "1.0",
        "analysisId": "analysis-test-0001",
        "reviewStatus": review_status,
        "generatedAt": "2026-07-14T00:00:00Z",
        "part": {"name": "测试梁", "category": "横梁类", "subCategory": "横梁", "purpose": "测试", "certainty": "confirmed"},
        "geometry": {"topology": "矩管", "section": "矩形闭口", "features": ["两端连接"], "primaryAxis": "x", "originPolicy": "端部中心", "bodyPolicy": "singleBody", "certainty": "confirmed"},
        "parameters": [{"id": "length", "label": "长度", "type": "number", "source": "user", "unit": "mm", "required": True, "default": 1000, "min": 100, "max": 3000, "componentBindable": True, "lockAt": "manufacturingReleased", "certainty": "confirmed", "evidenceRefs": ["text.1"]}],
        "materials": [{"field": "grade", "value": "Q235", "certainty": "assumed"}],
        "interfaces": [{"id": "startFace", "type": "plane", "purpose": "端部连接", "location": "X=0", "direction": "-X", "certainty": "confirmed", "evidenceRefs": ["text.1"]}],
        "evidence": [{"id": "text.1", "source": "text", "reference": "用户需求", "observation": "长度可调", "confidence": 1.0}],
        "assumptions": ["材料暂定 Q235"],
        "openQuestions": [],
        "unsupportedCapabilities": [],
    }
    if review_status == "confirmed":
        result["confirmedAt"] = "2026-07-14T01:00:00Z"
    return result


def valid_instance_definition() -> dict:
    empty = lambda label: {"label": label, "collection": False, "fields": []}
    return {
        "material": {
            "label": "原料", "collection": False,
            "fields": [{
                "id": "thickness", "label": "厚度", "type": "number", "source": "material",
                "required": True, "editableInInstance": False, "unit": "mm",
            }],
        },
        "forming": {
            "label": "成形", "collection": False,
            "fields": [{
                "id": "formedLength", "label": "成形长", "type": "number", "source": "parameter",
                "required": True, "editableInInstance": False, "unit": "mm", "parameterRef": "length",
            }],
        },
        "processing": {
            "label": "加工", "collection": True, "minItems": 0, "maxItems": 20,
            "fields": [{
                "id": "process", "label": "加工方式", "type": "enum", "source": "user",
                "required": True, "editableInInstance": True, "options": ["切割", "冲孔"],
            }],
        },
        "hardware": {
            "label": "五金", "collection": True, "minItems": 0, "maxItems": 100,
            "fields": [{
                "id": "materialId", "label": "五金", "type": "libraryRef", "source": "user",
                "required": True, "editableInInstance": True, "library": "hardware",
            }],
        },
        "other": empty("其他"),
        "attachments": {
            "label": "附件", "collection": False,
            "fields": [{
                "id": "drawingAttachment", "label": "生产图", "type": "file", "source": "user",
                "required": False, "editableInInstance": True, "accept": ".pdf,.dxf",
            }],
        },
    }


class CompilerStudioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.preview_temp = tempfile.TemporaryDirectory()
        self.conversation_temp = tempfile.TemporaryDirectory()
        self.preview_patch = patch.object(SERVER, "PREVIEW_ROOT", Path(self.preview_temp.name))
        self.conversation_patch = patch.object(
            SERVER, "CONVERSATION_PREVIEW_ROOT", Path(self.conversation_temp.name)
        )
        self.preview_patch.start()
        self.conversation_patch.start()

    def tearDown(self) -> None:
        self.conversation_patch.stop()
        self.preview_patch.stop()
        self.conversation_temp.cleanup()
        self.preview_temp.cleanup()

    def test_test_templates_are_isolated_copies(self) -> None:
        self.assertEqual(SERVER.TEMPLATES_ROOT.name, "compiler-test-templates")
        self.assertNotEqual(SERVER.TEMPLATES_ROOT.resolve(), PART_TEMPLATES.resolve())
        for template_id in ("beam-hook", "rectangular-tube-beam", "c-shaped-brace", "omega-column"):
            original = json.loads((PART_TEMPLATES / template_id / "template.json").read_text(encoding="utf-8-sig"))
            legacy_copy = json.loads((SERVER.TEMPLATES_ROOT / template_id / "legacy-template.json").read_text(encoding="utf-8-sig"))
            self.assertEqual(original, legacy_copy)

    def test_lists_required_compiler_ready_templates(self) -> None:
        items = SERVER.list_templates()
        required = {"beam-hook", "rectangular-tube-beam", "c-shaped-brace", "omega-column"}
        by_id = {item["id"]: item for item in items}
        self.assertLessEqual(required, set(by_id))
        self.assertTrue(all(by_id[template_id]["compilerReady"] for template_id in required))
        self.assertEqual(by_id["beam-hook"]["materialCategory"], "板材")
        self.assertEqual(by_id["rectangular-tube-beam"]["materialCategory"], "管材")

    def test_all_copied_templates_generate_preview_glb(self) -> None:
        for template_id in ("beam-hook", "rectangular-tube-beam", "c-shaped-brace", "omega-column"):
            template = SERVER.TEMPLATES_ROOT / template_id
            for case in ("compiler-request", "nominal.request", "minimum.request", "maximum.request"):
                with self.subTest(template_id=template_id, case=case):
                    filename = f"{case}.json"
                    request = SERVER.load_json(template / "examples" / filename)
                    result = SERVER.run_template_preview({
                        "bundle": SERVER.load_bundle(template),
                        "parameters": request["parameters"],
                        "material": request["material"],
                    })
                    glb = SERVER.PREVIEW_ROOT / result["jobId"] / "preview.glb"
                    self.assertTrue(result["ok"])
                    self.assertEqual(glb.read_bytes()[:4], b"glTF")
                    self.assertGreater(len(result["interfaceDocument"]["interfaces"]), 0)

    def test_all_templates_generate_complete_instance_artifacts(self) -> None:
        for template_id in ("beam-hook", "rectangular-tube-beam", "c-shaped-brace", "omega-column"):
            with self.subTest(template_id=template_id):
                template = SERVER.TEMPLATES_ROOT / template_id
                request = SERVER.load_json(template / "examples" / "compiler-request.json")
                with patch.object(SERVER, "run_cad_validation", return_value={"ok": True, "inspection": "test"}):
                    result = SERVER.run_temporary_verification({
                        "bundle": SERVER.load_bundle(template),
                        "parameters": request["parameters"],
                        "material": request["material"],
                    })
                job = SERVER.PREVIEW_ROOT / result["jobId"] / "output"
                for filename in ("model.step", "model.glb", "instance.json", "interfaces.json", "validation-report.json"):
                    self.assertTrue((job / filename).is_file(), f"{template_id}: {filename}")
                self.assertTrue(result["instance"].endswith("/instance.json"))

    def test_instance_generator_is_standalone_and_uses_local_compiler_api(self) -> None:
        page = (STUDIO / "instance-generator.html").read_text(encoding="utf-8")
        script = (STUDIO / "instance-generator.js").read_text(encoding="utf-8")
        styles = (STUDIO / "instance-generator.css").read_text(encoding="utf-8")
        workbench = (STUDIO / "index.html").read_text(encoding="utf-8")
        app = (STUDIO / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="instanceGenerator"', workbench)
        self.assertIn("/instance-generator.html", app)
        for endpoint in ("/api/templates", "/api/template/", "/api/verify"):
            self.assertIn(endpoint, script)
        for forbidden in ("/api/materials", "/api/parts", "ruiware.db"):
            self.assertNotIn(forbidden, script.lower())
        for label in ("原料", "成形", "几何", "加工", "五金", "其他", "附件"):
            self.assertIn(label, page + script)
        self.assertIn("instanceInformation", script)
        self.assertIn("materialRequirement", script)
        self.assertIn("routeDefinition", script)
        self.assertIn("route-summary", page + script + styles)
        self.assertIn("definition.minItems || 0", script)
        self.assertIn("definition.maxItems", script)
        self.assertIn("checks.length > 0", script)
        self.assertIn('role="status" aria-live="polite"', page)
        self.assertIn("instance-generator.css", page)
        self.assertIn("instance-section", styles)

    def test_instance_generator_request_preserves_id_and_six_sections(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        information = {
            "material": {"grade": "Q235"},
            "forming": {},
            "processing": [],
            "hardware": [],
            "other": {"status": "design"},
            "attachments": {},
        }
        request = SERVER.request_from_bundle(
            bundle,
            {},
            {},
            instance_id="test-beam-hook-001",
            instance_information=information,
        )
        self.assertEqual(request["instanceId"], "test-beam-hook-001")
        self.assertEqual(request["instanceInformation"], information)

    def test_frontend_uses_four_json_documents_without_generator_source(self) -> None:
        app = (STUDIO / "app.js").read_text(encoding="utf-8")
        page = (STUDIO / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("generatorSource", app)
        self.assertNotIn('id="generator"', page)
        for identifier in ("templateJson", "geometryJson", "validationJson", "interfacesJson"):
            self.assertIn(identifier, app)
            self.assertIn(f'id="{identifier}"', page)
        self.assertNotIn('id="confirmInterfaces"', page)
        self.assertIn("buildInterfaceOverlay", app)
        self.assertIn("captureViewerState", app)
        self.assertIn("camera.position.copy(viewState.position)", app)
        self.assertIn("controls.target.copy(viewState.target)", app)
        self.assertIn('id="collapseSidebar"', page)
        self.assertIn('id="expandSidebar"', page)
        self.assertIn('id="interfaceList"', page)
        self.assertIn('id="interfaceName"', page)
        self.assertIn('id="deleteInterface"', page)
        self.assertIn('id="parameterEditor"', page)
        self.assertIn('id="parameterKey"', page)
        self.assertIn('id="deleteParameter"', page)
        self.assertIn('id="confirmParameterEdit"', page)
        self.assertIn("confirmParameterEdit", app)
        self.assertIn("<h2>几何参数</h2>", page)
        self.assertNotIn("参数与原料快照", page)
        self.assertIn("由原料确定的参数", app)
        self.assertIn("parameterGroupHtml('material'", app)
        self.assertIn("data-material=", app)
        self.assertIn('readonly aria-readonly="true"', app)
        self.assertIn('<details class="card code-card instance-definition-card">', page)
        self.assertNotIn("instance-definition-help", page)
        self.assertNotIn("parameterEditHint", page + app)
        self.assertIn('for="prompt">零部件需求描述', page)
        self.assertIn("aria-live", app)
        self.assertIn("sidebar-collapsed", app)
        self.assertNotIn("data-bindable", app)
        self.assertNotIn("data-lock-at", app)
        self.assertIn('id="parameterControlMode"', page)
        self.assertIn('id="parameterLockAt"', page)
        self.assertIn('id="parameterEffectiveState"', page)

    def test_header_actions_bind_before_remote_initialization(self) -> None:
        app = (STUDIO / "app.js").read_text(encoding="utf-8")
        page = (STUDIO / "index.html").read_text(encoding="utf-8")
        init_start = app.index("async function init()")
        bind_call = app.index("bindHeaderActions();", init_start)
        data_load = app.index("await ensureStudioData();", init_start)
        self.assertLess(bind_call, data_load)
        for identifier in (
            "newFlow", "editFlow", "history", "instanceGenerator",
            "settings", "generationSettings", "save", "publish",
        ):
            self.assertIn(f"$('#{identifier}').addEventListener('click'", app)
        self.assertIn("response.status === 401", app)
        self.assertIn("app.js?v=20260715-native4", page)
        platform_app = (STUDIO.parents[1] / "static" / "app.js").read_text(encoding="utf-8")
        platform_styles = (STUDIO.parents[1] / "static" / "styles.css").read_text(encoding="utf-8")
        self.assertNotIn('<iframe title="零部件模板生成器"', platform_app)
        self.assertIn('attachShadow({mode: "open"})', platform_app)
        self.assertIn("mountTemplateStudio(shadow", platform_app)
        self.assertIn("onOpenInstanceGenerator: openPlatformPartInstanceGenerator", platform_app)
        self.assertIn("export async function mountTemplateStudio", app)
        self.assertIn("export function unmountTemplateStudio", app)
        self.assertIn("platform-template-native-mount", platform_styles)
        self.assertIn("grid-template-rows: auto auto", platform_styles)
        self.assertTrue((STUDIO / "platform-bridge.css").is_file())
        platform_bridge = (STUDIO / "platform-bridge.css").read_text(encoding="utf-8")
        self.assertIn("height: auto", platform_bridge)
        self.assertIn(".studio-shell .conversation", platform_bridge)
        self.assertIn("overflow-y: auto", platform_bridge)
        self.assertIn(".studio-shell dialog > form", platform_bridge)
        platform_server = (STUDIO.parents[1] / "server.py").read_text(encoding="utf-8")
        self.assertIn('path.startswith("/vendor/utils/")', platform_server)
        self.assertTrue((STUDIO.parents[1] / "component-template" / "vendor" / "utils" / "BufferGeometryUtils.js").is_file())
        self.assertTrue((STUDIO.parents[1] / "component-template" / "vendor" / "utils" / "SkeletonUtils.js").is_file())
        self.assertIn("MATERIAL_CATEGORIES", app)
        self.assertIn("ensureMaterialCategoryControl", app)
        self.assertIn("materialCategory: $('#materialCategory').value", app)
        self.assertIn("api('/api/material-options')", app)
        self.assertIn("MATERIAL_LIBRARY_PROPERTY_DEFS", app)
        self.assertIn("materialLibraryCatalog", app)
        self.assertIn("ensureMaterialParameter", app)
        self.assertIn("ensureCoreCollapsiblePanels", app)
        self.assertIn("id: 'geometryParametersCard'", app)
        self.assertIn("open: true", app)
        self.assertIn("$('.interface-card').after(engineeringCard)", app)
        for identifier in ("materialRequirementCard", "datumToleranceCard", "manufacturingValidationCard", "engineeringPropertiesCard", "interfaceContractFields"):
            self.assertIn(identifier, app)
        for function_name in ("normalizeTemplateEngineering", "renderMaterialRequirementPanel", "renderDatumTolerancePanel", "renderValidationRulePanel", "renderEngineeringProperties", "applyInterfaceContract"):
            self.assertIn(function_name, app)
        self.assertIn("routeDefinition", app)
        self.assertIn("processingRouteEditor", app)
        for category in ("卷材", "板材", "管材", "型钢", "五金", "粉末"):
            self.assertIn(category, app)
        for label in ("实例创建时填写", "实例填写或上级提供", "必须由上级提供", "实例发布后固定"):
            self.assertIn(label, app)
        self.assertNotIn("data-policy-impact", app)
        self.assertIn("renderInterfaceList", app)
        self.assertIn("renderInterfaceDetails", app)
        self.assertIn("ensureInterfaceDetails", app)
        self.assertIn("makeLogDialog", app)
        self.assertIn("openLog", app)
        self.assertIn("selectInterface", app)
        self.assertIn("applyInterfaceName", app)
        self.assertIn("deleteInterface", app)
        self.assertIn("beginInterfaceRename", app)
        self.assertIn("deleteInterfaceById", app)
        self.assertIn("applyParameterEdit", app)
        self.assertIn("deleteParameter", app)
        self.assertIn("replaceParameterReferences", app)
        self.assertIn("parameterReferenceLocations", app)
        self.assertIn("makeAnalysisWorkflow", app)
        self.assertIn("extractAnalysis", app)
        self.assertIn("importAnalysisFile", app)
        self.assertIn("openAnalysisReview", app)
        self.assertIn("applyAnalysisAnswers", app)
        self.assertIn("confirmAnalysis", app)
        self.assertIn("/api/ai/analyze", app)
        self.assertIn("/api/ai/refine-analysis", app)
        self.assertIn("/api/analysis/validate", app)
        self.assertNotIn("analysisJson", app)
        self.assertNotIn("addInterfaceLabel", app)
        self.assertIn("instanceDefinition", app)
        self.assertIn("renderInstanceDefinition", app)
        self.assertIn('id="instanceSections"', page)
        self.assertNotIn("instance-section-state", app)
        self.assertIn("instance-section-summary", app)
        for label in ("原料", "成形", "加工", "五金", "其他", "附件"):
            self.assertIn(label, page + app)

    def test_instance_definition_matches_ruiware_part_sections(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        bundle["templateJson"] = dict(bundle["templateJson"])
        bundle["templateJson"]["instanceDefinition"] = valid_instance_definition()
        validated = SERVER.validate_bundle(bundle)
        self.assertEqual(
            set(validated["templateJson"]["instanceDefinition"]),
            {"material", "forming", "processing", "hardware", "other", "attachments"},
        )

    def test_instance_definition_rejects_unknown_parameter_reference(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        bundle["templateJson"] = dict(bundle["templateJson"])
        bundle["templateJson"]["instanceDefinition"] = valid_instance_definition()
        bundle["templateJson"]["instanceDefinition"]["forming"]["fields"][0]["parameterRef"] = "missingLength"
        with self.assertRaisesRegex(ValueError, "missingLength"):
            SERVER.validate_bundle(bundle)

    def test_template_requires_supported_material_category(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        missing = json.loads(json.dumps(bundle))
        missing["templateJson"].pop("materialCategory", None)
        with self.assertRaises(ValueError):
            SERVER.validate_bundle(missing)
        unsupported = json.loads(json.dumps(bundle))
        unsupported["templateJson"]["materialCategory"] = "木材"
        with self.assertRaises(ValueError):
            SERVER.validate_bundle(unsupported)

    def test_template_accepts_engineering_definition_extensions(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        template = bundle["templateJson"]
        template["instanceDefinition"] = valid_instance_definition()
        template["materialRequirement"] = {"selection": "required", "materialType": "平钢板", "requiredProperties": ["thickness"]}
        template["datumDefinitions"] = [{"id": "A", "label": "安装基准", "type": "plane", "reference": "startPlane", "purpose": "assembly"}]
        template["criticalTolerances"] = [{"id": "tol-length", "label": "长度公差", "parameterRef": "length", "lowerDeviation": -0.5, "upperDeviation": 0.5, "unit": "mm", "purpose": "manufacturing"}]
        template["instanceDefinition"]["processing"]["routeDefinition"] = {"routeId": "plate-cut-bend", "name": "板材切割折弯", "requiredProcesses": ["切割", "折弯"], "alternativeProcesses": ["冲孔"]}
        bundle["validationJson"]["rules"][0].update({"category": "manufacturing", "process": "切割", "affectedParameters": ["length"]})
        bundle["interfacesJson"]["interfaces"][0]["contract"] = {"interfaceType": "beam-hook.mount", "version": "1.0", "role": "male", "mateTypes": ["column-slot.array"], "installationDirection": "negative", "criticalDimensions": ["length"]}
        validated = SERVER.validate_bundle(bundle)
        self.assertEqual(validated["templateJson"]["materialRequirement"]["materialType"], "平钢板")
        self.assertEqual(validated["templateJson"]["instanceDefinition"]["processing"]["routeDefinition"]["routeId"], "plate-cut-bend")

    def test_material_requirement_rejects_non_material_parameter(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        bundle["templateJson"]["materialRequirement"] = {"selection": "required", "materialType": "平钢板", "requiredProperties": ["length"]}
        with self.assertRaisesRegex(ValueError, "非原料来源参数"):
            SERVER.validate_bundle(bundle)

    def test_compiler_resolves_instance_information(self) -> None:
        from cad_compiler.compiler import _resolve_instance_information

        template = {"instanceDefinition": valid_instance_definition()}
        result = _resolve_instance_information(
            template,
            {"instanceInformation": {"processing": [{"process": "冲孔"}], "hardware": [{"materialId": "HW-M10"}]}},
            {"length": 120},
            {"thickness": 3},
        )
        self.assertEqual(result["material"]["thickness"], 3)
        self.assertEqual(result["forming"]["formedLength"], 120)
        self.assertEqual(result["processing"], [{"process": "冲孔"}])
        self.assertEqual(result["hardware"], [{"materialId": "HW-M10"}])

    def test_legacy_template_instance_output_has_all_fixed_sections(self) -> None:
        from cad_compiler.compiler import _resolve_instance_information

        result = _resolve_instance_information({}, {}, {}, {"materialId": "MAT-001"})
        self.assertEqual(
            set(result),
            {"material", "forming", "processing", "hardware", "other", "attachments"},
        )
        self.assertEqual(result["material"], {"materialId": "MAT-001"})
        self.assertEqual(result["processing"], [])
        self.assertEqual(result["hardware"], [])
        self.assertEqual(result["attachments"], {})

    def test_analysis_document_requires_consistent_parameter_policy(self) -> None:
        analysis = valid_analysis()
        self.assertIs(SERVER.validate_analysis_document(analysis), analysis)
        invalid = json.loads(json.dumps(analysis))
        invalid["parameters"][0]["source"] = "material"
        with self.assertRaisesRegex(ValueError, "只有 source=user"):
            SERVER.validate_analysis_document(invalid)

    def test_generation_requires_confirmed_analysis(self) -> None:
        with self.assertRaisesRegex(ValueError, "尚未由用户确认"):
            SERVER.validate_analysis_document(valid_analysis(), require_confirmed=True)
        confirmed = valid_analysis("confirmed")
        self.assertIs(SERVER.validate_analysis_document(confirmed, require_confirmed=True), confirmed)

    def test_save_writes_only_declarative_bundle(self) -> None:
        source = SERVER.TEMPLATES_ROOT / "rectangular-tube-beam"
        bundle = SERVER.load_bundle(source)
        bundle["templateJson"] = dict(bundle["templateJson"])
        bundle["templateJson"]["templateId"] = "save-test-template"
        with tempfile.TemporaryDirectory() as directory, patch.object(SERVER, "TEMPLATES_ROOT", Path(directory)):
            result = SERVER.write_template({"bundle": bundle, "process": {"kind": "manual-save", "analysis": valid_analysis("confirmed")}})
            target = Path(directory) / "save-test-template"
            self.assertTrue(result["ok"])
            for filename in SERVER.BUNDLE_FILES.values():
                self.assertTrue((target / filename).is_file(), filename)
            self.assertFalse((target / "generator.py").exists())
            report = SERVER.load_json(target / "admission-report.json")
            self.assertEqual(report["status"], "passed")
            self.assertEqual(report["bundleHash"], SERVER.bundle_hash(bundle))
            analysis_path = target / SERVER.HISTORY_DIR / "versions" / result["version"]["id"] / "part-analysis.json"
            self.assertTrue(analysis_path.is_file())

    def test_changed_bundle_invalidates_admission_readiness(self) -> None:
        source = SERVER.TEMPLATES_ROOT / "beam-hook"
        with tempfile.TemporaryDirectory() as directory, patch.object(SERVER, "TEMPLATES_ROOT", Path(directory)):
            target = Path(directory) / "beam-hook"
            shutil.copytree(source, target)
            template = SERVER.load_json(target / "template.json")
            template["description"] += " changed"
            SERVER.write_json(target / "template.json", template)
            item = SERVER.list_templates()[0]
            self.assertFalse(item["compilerReady"])
            self.assertIn("准入", item["admissionError"])

    def test_generated_envelope_uses_process_generation_statuses(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        candidate = {
            "generationStatus": "candidate",
            "summary": "test",
            **bundle,
            "readme": "test",
            "testParameters": {},
            "testMaterial": {},
            "assumptions": [],
            "unsupportedCapabilities": [],
            "clarificationQuestions": [],
        }
        self.assertIs(SERVER.validate_generated_envelope(candidate), candidate)
        with self.assertRaises(SERVER.UnsupportedCapabilityError):
            SERVER.validate_generated_envelope({
                "generationStatus": "unsupported",
                "summary": "requires a bent tube",
                "unsupportedCapabilities": ["path-sweep"],
                "clarificationQuestions": [],
                "assumptions": [],
            })
        with self.assertRaises(SERVER.NeedsClarificationError):
            SERVER.validate_generated_envelope({
                "generationStatus": "needsClarification",
                "summary": "missing a critical section dimension",
                "unsupportedCapabilities": [],
                "clarificationQuestions": ["圆管外径是多少？"],
                "assumptions": [],
            })
        candidate["unexpected"] = True
        with self.assertRaisesRegex(ValueError, "额外"):
            SERVER.validate_generated_envelope(candidate)

    def test_two_conversation_turns_preserve_complete_preview_artifacts(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        conversation_id = "conversation-test-0001"
        with tempfile.TemporaryDirectory() as directory, patch.object(
            SERVER, "CONVERSATION_PREVIEW_ROOT", Path(directory)
        ):
            turns = [
                SERVER.run_conversation_preview({
                    "bundle": bundle,
                    "conversationId": conversation_id,
                    "prompt": f"turn {index}",
                    "summary": f"candidate {index}",
                    "candidate": {"generationStatus": "candidate", "sequence": index},
                })
                for index in (1, 2)
            ]
            self.assertEqual([turn["turnId"] for turn in turns], ["turn-0001", "turn-0002"])
            self.assertEqual(len(SERVER.list_conversation_turns(conversation_id)["turns"]), 2)
            for turn in turns:
                root = Path(directory) / conversation_id / turn["turnId"]
                for filename in (*SERVER.BUNDLE_FILES.values(),):
                    self.assertTrue((root / "template" / filename).is_file(), filename)
                for filename in ("request.json", "candidate.json", "preview.glb", "interfaces.json", "parameter-states.json", "turn.json"):
                    self.assertTrue((root / filename).is_file(), filename)
                self.assertEqual((root / "preview.glb").read_bytes()[:4], b"glTF")
                self.assertIn("interfaces", turn)
                self.assertIn("parameterStates", turn)

    def test_llm_instruction_requires_parameter_edit_policies(self) -> None:
        instruction = SERVER.LLM_INSTRUCTION
        self.assertIn("source=user 必须同时声明 bindingPolicy 和 lockPolicy", instruction)
        self.assertIn("source=material 只声明 lockPolicy", instruction)
        self.assertIn('bindingMode="optional"', instruction)
        self.assertIn('bindingMode="required"', instruction)
        self.assertIn("instancePublished", instruction)
        self.assertIn("changeAction 固定为 newRevision", instruction)
        self.assertIn("不得自行返回或伪造 impacts、parameterStates", instruction)
        self.assertIn("必须声明 materialCategory", instruction)
        self.assertIn("不同主原料类别应生成不同模板", instruction)
        self.assertIn("materialRequirement", instruction)
        self.assertIn("routeDefinition", instruction)
        self.assertIn("criticalTolerances", instruction)
        self.assertIn("不得在模板中手工伪造承载力", instruction)

    def test_quick_conversation_preflight_does_not_run_boundary_admission(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "rectangular-tube-beam")
        draft = {"summary": "process candidate", "testParameters": {}, "testMaterial": {}, **bundle}
        with tempfile.TemporaryDirectory() as directory, patch.object(
            SERVER, "CONVERSATION_PREVIEW_ROOT", Path(directory)
        ), patch.object(SERVER, "run_template_admission", side_effect=AssertionError("must not run")):
            result = SERVER.preflight_generated_draft(
                draft,
                conversation_id="conversation-test-0002",
                prompt="change one parameter",
                response_id="response-test",
            )
        self.assertEqual(result["generationStatus"], "candidate")
        self.assertEqual(result["previewStatus"], "passed")
        self.assertEqual(result["admissionStatus"], "notRun")

    def test_conversation_ids_use_isolated_preview_storage(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "c-shaped-brace")
        with tempfile.TemporaryDirectory() as directory, patch.object(
            SERVER, "CONVERSATION_PREVIEW_ROOT", Path(directory)
        ):
            first = SERVER.run_conversation_preview({"bundle": bundle, "conversationId": "conversation-alpha"})
            second = SERVER.run_conversation_preview({"bundle": bundle, "conversationId": "conversation-beta"})
            self.assertEqual(first["turnId"], "turn-0001")
            self.assertEqual(second["turnId"], "turn-0001")
            self.assertNotEqual(first["conversationId"], second["conversationId"])
            self.assertTrue((Path(directory) / first["conversationId"] / first["turnId"] / "preview.glb").is_file())
            self.assertTrue((Path(directory) / second["conversationId"] / second["turnId"] / "preview.glb").is_file())

    def test_compiler_contract_is_generated_from_registry_and_schemas(self) -> None:
        contract = json.loads(SERVER.compiler_contract_text())
        operators = {item["name"]: item for item in contract["operators"]}
        transform = operators["transform.place"]
        self.assertEqual(set(contract["documentSchemas"]), {"template.json", "geometry.json", "validation.json", "interfaces.json"})
        self.assertEqual(set(transform["inputs"]), {"source"})
        self.assertEqual(transform["inputs"]["source"]["kinds"], ["profile", "shape", "shape-list"])
        self.assertIn("translation", transform["arguments"]["optional"])
        self.assertIn("literal", contract["expressions"])

    def test_llm_response_shape_does_not_invalidate_geometry_admission(self) -> None:
        from cad_compiler.contract import compiler_contract

        contract = compiler_contract()
        original = SERVER.compiler_admission_contract_hash()
        contract["responseShape"] = {"changed": True}
        with patch("cad_compiler.contract.compiler_contract", return_value=contract):
            self.assertEqual(SERVER.compiler_admission_contract_hash(), original)

    def test_schema_error_is_a_client_validation_error(self) -> None:
        bundle = SERVER.load_bundle(SERVER.TEMPLATES_ROOT / "beam-hook")
        bundle["templateJson"] = dict(bundle["templateJson"])
        bundle["templateJson"]["parameters"] = {
            "axisX": {
                "type": "number",
                "source": "computed",
                "expression": {"op": "literal", "value": 0},
            }
        }
        with self.assertRaisesRegex(ValueError, "template.json 不符合 Schema"):
            SERVER.validate_bundle(bundle)

    def test_compiler_error_keeps_signature_details_for_llm_repair(self) -> None:
        result = subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="",
            stderr=json.dumps({
                "status": "error",
                "error": {
                    "code": "OPERATOR_SIGNATURE_MISMATCH",
                    "message": "调用签名无效",
                    "nodeId": "farHoleCutter",
                    "details": {
                        "missingInputs": ["source"],
                        "unknownInputs": ["shape"],
                        "expectedSignature": {"inputs": {"source": {"kinds": ["shape"]}}},
                    },
                },
            }, ensure_ascii=False),
        )
        message = SERVER.compiler_error(result)
        self.assertIn("OPERATOR_SIGNATURE_MISMATCH", message)
        self.assertIn("farHoleCutter", message)
        self.assertIn("expectedSignature", message)
        self.assertIn("source", message)


if __name__ == "__main__":
    unittest.main()
