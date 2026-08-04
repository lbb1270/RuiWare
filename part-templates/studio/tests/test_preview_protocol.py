import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


STUDIO = Path(__file__).resolve().parents[1]
PART_TEMPLATES = STUDIO.parent
SPEC = importlib.util.spec_from_file_location("part_template_studio_server", STUDIO / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(SERVER)

GENERATOR_SOURCE = r'''
import argparse
import json
from pathlib import Path
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Trsf
from OCP.Message import Message_ProgressRange
from OCP.RWGltf import RWGltf_CafWriter
from OCP.TColStd import TColStd_IndexedDataMapOfStringString
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_DocumentTool

def export_glb(shape, output):
    transform = gp_Trsf()
    transform.SetValues(0.001, 0, 0, 0, 0, 0.001, 0, 0, 0, 0, 0.001, 0)
    shape = BRepBuilderAPI_Transform(shape, transform, True).Shape()
    mesh = BRepMesh_IncrementalMesh(shape, 0.00015, False, 0.4, True)
    mesh.Perform()
    document = TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    XCAFDoc_DocumentTool.ShapeTool_s(document.Main()).AddShape(shape, False, False)
    writer = RWGltf_CafWriter(TCollection_AsciiString(str(output)), True)
    if not writer.Perform(document, TColStd_IndexedDataMapOfStringString(), Message_ProgressRange()):
        raise RuntimeError("GLB export failed")

parser = argparse.ArgumentParser()
parser.add_argument("command", choices=["preview"])
parser.add_argument("--template", type=Path, required=True)
parser.add_argument("--parameters", type=Path, required=True)
parser.add_argument("--glb", type=Path, required=True)
args = parser.parse_args()
params = json.loads(args.parameters.read_text(encoding="utf-8"))
shape = BRepPrimAPI_MakeBox(
    float(params.get("length", 120)),
    float(params.get("width", params.get("faceB_width", 40))),
    float(params.get("height", params.get("faceA_netWidth", 25))),
).Shape()
export_glb(shape, args.glb)
print(json.dumps({"parameters": params}))
'''


class PreviewProtocolTest(unittest.TestCase):
    def test_safe_python_lists_the_blocked_imports(self):
        with self.assertRaisesRegex(ValueError, r"os, urllib"):
            SERVER.safe_python("import os\nfrom urllib.request import urlopen\n")
        SERVER.safe_python("from pathlib import Path\nimport json\n")

    def test_generated_draft_preflight_creates_a_preview_glb(self):
        result = SERVER.preflight_generated_draft({
            "templateJson": {"templateId": "preflight-test", "defaultParameters": {}},
            "generatorSource": GENERATOR_SOURCE,
            "testParameters": {"length": 120, "width": 40, "height": 25},
        })
        output = SERVER.PREVIEW_ROOT / result["jobId"] / "preview.glb"
        try:
            self.assertTrue(result["ok"])
            self.assertTrue(output.is_file())
            self.assertEqual(output.read_bytes()[:4], b"glTF")
        finally:
            shutil.rmtree(output.parent, ignore_errors=True)

    def test_unified_preview_creates_valid_glb(self):
        result = SERVER.run_template_preview({
            "templateJson": {"templateId": "preview-protocol-test"},
            "parameters": {"length": 120, "width": 40, "height": 25},
            "generatorSource": GENERATOR_SOURCE,
        })
        output = SERVER.PREVIEW_ROOT / result["jobId"] / "preview.glb"
        try:
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 20)
            self.assertEqual(output.read_bytes()[:4], b"glTF")
        finally:
            shutil.rmtree(output.parent, ignore_errors=True)

    def test_existing_templates_support_unified_preview_cli(self):
        template_ids = [
            "beam-hook",
            "rectangular-tube-beam",
            "c-shaped-brace",
            "omega-column",
        ]
        for template_id in template_ids:
            with self.subTest(template_id=template_id), tempfile.TemporaryDirectory() as tmp:
                template_dir = PART_TEMPLATES / template_id
                template = json.loads((template_dir / "template.json").read_text(encoding="utf-8"))
                parameters = dict(template.get("defaultParameters", {}))
                parameters.setdefault("height", 3000)
                parameters_path = Path(tmp) / "parameters.json"
                glb_path = Path(tmp) / "preview.glb"
                parameters_path.write_text(json.dumps(parameters, ensure_ascii=False), encoding="utf-8")
                result = subprocess.run(
                    [
                        sys.executable,
                        str(template_dir / "generator.py"),
                        "preview",
                        "--template",
                        str(template_dir / "template.json"),
                        "--parameters",
                        str(parameters_path),
                        "--glb",
                        str(glb_path),
                    ],
                    cwd=template_dir,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=90,
                )
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertTrue(glb_path.is_file())
                self.assertGreater(glb_path.stat().st_size, 20)
                self.assertEqual(glb_path.read_bytes()[:4], b"glTF")

    def test_omega_preview_matches_studio_page_payload(self):
        template_dir = PART_TEMPLATES / "omega-column"
        template = json.loads((template_dir / "template.json").read_text(encoding="utf-8-sig"))
        defaults = template.setdefault("defaultParameters", {})
        current_parameters = {
            key: defaults.get(key, rule.get("default", ""))
            for key, rule in template.get("parameters", {}).items()
        }
        defaults.update(current_parameters)
        result = SERVER.run_template_preview({
            "templateJson": template,
            "parameters": {**defaults, **current_parameters},
            "generatorSource": (template_dir / "generator.py").read_text(encoding="utf-8"),
        })
        output = SERVER.PREVIEW_ROOT / result["jobId"] / "preview.glb"
        try:
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 20)
            self.assertEqual(output.read_bytes()[:4], b"glTF")
        finally:
            shutil.rmtree(output.parent, ignore_errors=True)

    def test_temporary_verification_generates_full_instance_assets(self):
        template_dir = PART_TEMPLATES / "rectangular-tube-beam"
        template = json.loads((template_dir / "template.json").read_text(encoding="utf-8-sig"))
        result = SERVER.run_temporary_verification({
            "templateJson": template,
            "parameters": dict(template.get("defaultParameters", {})),
            "generatorSource": (template_dir / "generator.py").read_text(encoding="utf-8"),
        })
        job_dir = SERVER.PREVIEW_ROOT / result["jobId"]
        try:
            self.assertTrue(result["ok"], result["stderr"] or result["stdout"])
            self.assertTrue((job_dir / "studio-output.step").is_file())
            self.assertTrue((job_dir / "studio-output.glb").is_file())
            self.assertTrue((job_dir / "studio-validation-report.json").is_file())
            self.assertTrue(result["cad"]["ok"], result["cad"])
        finally:
            shutil.rmtree(job_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
