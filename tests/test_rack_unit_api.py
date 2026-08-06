import json
import shutil
import sqlite3
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.request import Request, urlopen

import server


BASE_DIR = Path(__file__).resolve().parents[1]


class RackUnitApiIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_db_path = server.DB_PATH
        cls.original_db_function = server.db
        cls.runtime_dir = Path(tempfile.mkdtemp(prefix=".rack-api-test-", dir=BASE_DIR))
        cls.test_db_path = cls.runtime_dir / "ruiware-api-test.db"
        shutil.copy2(BASE_DIR / "ruiware.db", cls.test_db_path)
        server.DB_PATH = cls.test_db_path

        @contextmanager
        def isolated_db():
            conn = sqlite3.connect(cls.test_db_path)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
            finally:
                conn.close()

        server.db = isolated_db
        server.SESSION_TOKENS.clear()
        server.initialize_database()
        conn = sqlite3.connect(cls.test_db_path)
        try:
            cls.unit_id = conn.execute(
                "SELECT id FROM rack_units WHERE code = 'U-BR-0008'"
            ).fetchone()[0]
        finally:
            conn.close()
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.RuiWareHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.httpd.server_address
        cls.base_url = f"http://{host}:{port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)
        server.SESSION_TOKENS.clear()
        server.db = cls.original_db_function
        server.DB_PATH = cls.original_db_path
        shutil.rmtree(cls.runtime_dir)

    def request_json(self, path, method="GET", body=None, token=None):
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token:
            headers["X-RuiWare-Token"] = token
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def test_rack_unit_design_api_flow(self):
        status, login = self.request_json(
            "/api/login",
            method="POST",
            body={"username": "admin", "password": "1234"},
        )
        self.assertEqual(200, status)
        token = login["token"]

        status, template = self.request_json(
            f"/api/rack-units/{self.unit_id}/template",
            token=token,
        )
        self.assertEqual(200, status)
        self.assertEqual("0.4.0", template["template"]["schemaVersion"])
        self.assertIn("bayCount", template["template"]["parameters"])

        params = {
            "bayCount": 1,
            "levelCount": 4,
            "span": 2700,
            "depth": 1100,
            "levelHeight": 1000,
            "loadLevel": "3.0t",
            "cargoHeight": 800,
            "requiredClearance": 50,
            "topClearance": 500,
        }
        status, solved = self.request_json(
            f"/api/rack-units/{self.unit_id}/solve",
            method="POST",
            body={"params": params},
            token=token,
        )
        self.assertEqual(200, status)
        self.assertTrue(solved["summary"]["ok"])
        self.assertEqual(10, solved["summary"]["componentCount"])
        self.assertEqual(42, solved["summary"]["partCount"])
        hardware = {row["materialCode"]: row["count"] for row in solved["bomHardware"]}
        self.assertEqual(16, hardware["wj016-2"])
        self.assertEqual(32, hardware["wj003"])

        saved_params = {**params, "bayCount": 2}
        status, saved = self.request_json(
            f"/api/rack-units/{self.unit_id}/save",
            method="POST",
            body={"params": saved_params},
            token=token,
        )
        self.assertEqual(200, status)
        self.assertEqual(2, saved["template"]["params"]["bayCount"])

        status, restored = self.request_json(
            f"/api/rack-units/{self.unit_id}/template",
            token=token,
        )
        self.assertEqual(200, status)
        self.assertEqual(2, restored["template"]["params"]["bayCount"])


if __name__ == "__main__":
    unittest.main()
