import json
import sqlite3
import unittest
from pathlib import Path

from rack_solver import (
    ParameterResolutionError,
    SafeExpressionEvaluator,
    ensure_default_design_data,
    get_rack_unit_template,
    resolve_unit_parameters,
    save_rack_unit_params,
    solve_rack_unit,
)


BASE_DIR = Path(__file__).resolve().parents[1]


class RackSolverTestCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE component_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                component_type TEXT NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                template_json TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE rack_units (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                rack_type TEXT NOT NULL,
                unit_kind TEXT NOT NULL,
                component_count INTEGER NOT NULL DEFAULT 0,
                layer_count TEXT,
                bay_count TEXT,
                load_level TEXT,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE parts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                material_json TEXT NOT NULL DEFAULT '{}',
                hardware_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL
            );
            CREATE TABLE materials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                price TEXT,
                standard TEXT,
                meta_json TEXT NOT NULL DEFAULT '{}'
            );
            """
        )
        self.conn.execute(
            "INSERT INTO rack_units (code,name,rack_type,unit_kind,status,updated_at,details_json) VALUES (?,?,?,?,?,?,?)",
            ("U-BR-0008", "重型单跨标准单元", "横梁式货架", "标准单跨单元", "设计中", "2026-08-05", "{}"),
        )
        self.conn.execute(
            "INSERT INTO parts (code,name,material_json,hardware_json,updated_at) VALUES (?,?,?,?,?)",
            ("zzz001", "柱抓", json.dumps({"code": "pgb013", "name": "Q235柱抓钢板", "thickness": 2}), "{}", "2026-08-05"),
        )
        self.conn.execute(
            "INSERT INTO parts (code,name,material_json,hardware_json,updated_at) VALUES (?,?,?,?,?)",
            ("db001", "立柱底板", json.dumps({"code": "pgb018", "name": "Q235底脚板", "thickness": 8}), "{}", "2026-08-05"),
        )
        hardware = [
            ("wj016-2", "S型安全销", "0.2"),
            ("wj003", "M10*30外六角螺栓", "0.3"),
            ("wj009-4", "M16*40外六角螺栓", "1"),
        ]
        self.conn.executemany(
            "INSERT INTO materials (code,name,type,price,standard,meta_json) VALUES (?,?,?,?,?,?)",
            [(code, name, "五金", price, "", "{}") for code, name, price in hardware],
        )
        self.conn.commit()
        ensure_default_design_data(self.conn, BASE_DIR)
        self.unit_id = self.conn.execute("SELECT id FROM rack_units WHERE code='U-BR-0008'").fetchone()[0]

    def tearDown(self):
        self.conn.close()

    def test_safe_expression_rejects_arbitrary_calls(self):
        with self.assertRaises(ParameterResolutionError):
            SafeExpressionEvaluator({}).evaluate("__import__('os').getcwd()")

    def test_parameter_validation_reports_bounds(self):
        template = get_rack_unit_template(self.conn, self.unit_id)["template"]
        with self.assertRaisesRegex(ParameterResolutionError, "bayCount"):
            resolve_unit_parameters(template, {"bayCount": 0}, {
                row["code"]: json.loads(row["template_json"])
                for row in self.conn.execute("SELECT code,template_json FROM component_templates")
            })

    def test_default_canary_solution(self):
        result = solve_rack_unit(self.conn, self.unit_id, {}, BASE_DIR)
        component_nodes = [node for node in result["nodes"] if node["semanticType"] == "component"]
        self.assertEqual(2, sum(node["componentCode"] == "C-UP-0008" for node in component_nodes))
        self.assertEqual(8, sum(node["componentCode"] == "C-BM-0021" for node in component_nodes))
        self.assertEqual(42, result["summary"]["partCount"])
        self.assertTrue(result["summary"]["ok"])
        self.assertFalse(result["errors"])
        hardware = {row["materialCode"]: row["count"] for row in result["bomHardware"]}
        self.assertEqual(16, hardware["wj016-2"])
        self.assertEqual(32, hardware["wj003"])
        self.assertEqual(16, hardware["wj009-4"])
        self.assertTrue(all(check["ok"] for check in result["checks"] if check["type"] == "clearance"))
        brace_nodes = [node for node in result["nodes"] if node.get("slotId") == "brace-1"]
        tie_nodes = [node for node in result["nodes"] if node.get("slotId") == "tie-1"]
        back_columns = [node for node in result["nodes"] if node.get("slotId") == "col-back"]
        self.assertEqual([750.0, 2250.0, 3750.0] * 2, [node["transform"]["position"][2] for node in brace_nodes])
        self.assertEqual([1500.0, 3000.0] * 2, [node["transform"]["position"][2] for node in tie_nodes])
        self.assertTrue(all(node["transform"]["rotation"] == [0, 0, 180] for node in back_columns))

    def test_two_bays_share_middle_upright(self):
        result = solve_rack_unit(self.conn, self.unit_id, {"bayCount": 2}, BASE_DIR)
        component_nodes = [node for node in result["nodes"] if node["semanticType"] == "component"]
        self.assertEqual(3, sum(node["componentCode"] == "C-UP-0008" for node in component_nodes))
        self.assertEqual(16, sum(node["componentCode"] == "C-BM-0021" for node in component_nodes))
        self.assertTrue(result["summary"]["ok"])

    def test_cycle_reference_is_rejected(self):
        template = {
            "parameters": {
                "a": {"type": "number", "default": {"$expr": "b + 1"}},
                "b": {"type": "number", "default": {"$expr": "a + 1"}},
            },
            "arrayRules": [],
        }
        with self.assertRaisesRegex(ParameterResolutionError, "循环引用"):
            resolve_unit_parameters(template, {})

    def test_clearance_failure_is_located(self):
        result = solve_rack_unit(
            self.conn, self.unit_id,
            {"levelHeight": 1000, "cargoHeight": 980, "requiredClearance": 50},
            BASE_DIR,
        )
        self.assertFalse(result["summary"]["ok"])
        self.assertTrue(any(error["rule"] == "clearance" for error in result["errors"]))

    def test_save_parameter_snapshot(self):
        saved = save_rack_unit_params(self.conn, self.unit_id, {"bayCount": 3, "levelCount": 5})
        self.assertEqual(3, saved["template"]["params"]["bayCount"])
        self.assertEqual(5, saved["template"]["params"]["levelCount"])
        restored = get_rack_unit_template(self.conn, self.unit_id)
        self.assertEqual(3, restored["template"]["params"]["bayCount"])
        self.assertEqual(5, restored["template"]["params"]["levelCount"])


if __name__ == "__main__":
    unittest.main()
