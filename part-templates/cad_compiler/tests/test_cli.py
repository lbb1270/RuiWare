from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PACKAGE_PARENT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "basic-plate"


class CliTests(unittest.TestCase):
    def test_preview_command_uses_unified_protocol(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            glb = Path(directory) / "preview.glb"
            process = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "cad_compiler",
                    "preview",
                    "--template",
                    str(FIXTURE),
                    "--parameters",
                    str(FIXTURE / "request.json"),
                    "--glb",
                    str(glb),
                ],
                cwd=PACKAGE_PARENT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(process.returncode, 0, process.stderr)
            payload = json.loads(process.stdout)
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(payload["mode"], "preview")
            self.assertTrue(glb.is_file())

    def test_cli_returns_structured_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            request = json.loads((FIXTURE / "request.json").read_text(encoding="utf-8"))
            request["parameters"]["unknown"] = 1
            request_path = Path(directory) / "invalid.json"
            request_path.write_text(json.dumps(request), encoding="utf-8")
            process = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "cad_compiler",
                    "preview",
                    "--template",
                    str(FIXTURE),
                    "--parameters",
                    str(request_path),
                    "--glb",
                    str(Path(directory) / "invalid.glb"),
                ],
                cwd=PACKAGE_PARENT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(process.returncode, 1)
            payload = json.loads(process.stderr)
            self.assertEqual(payload["status"], "error")
            self.assertEqual(payload["error"]["code"], "UNKNOWN_PARAMETERS")


if __name__ == "__main__":
    unittest.main()
