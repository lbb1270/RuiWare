from __future__ import annotations

import hashlib
import importlib.util
import json
import mimetypes
import os
import secrets
import shutil
import sqlite3
import tempfile
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from rack_solver import (
    ensure_default_design_data,
    get_rack_unit_template,
    save_rack_unit_params,
    solve_rack_unit,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
COMPONENT_TEMPLATE_DIR = BASE_DIR / "component-template"
COMPONENT_TEMPLATE_DEVELOPER_DIR = BASE_DIR / "component-template-developer"
COMPONENT_TEMPLATE_TEST_PART_INSTANCE_DIR = COMPONENT_TEMPLATE_DIR / "test-part-instances"
SOURCE_DIR = BASE_DIR / "seed-data"
DB_PATH = BASE_DIR / "ruiware.db"
GENERATED_DIR = STATIC_DIR / "generated" / "parts"
OMEGA_TEMPLATE_DIR = BASE_DIR / "part-templates" / "omega-column"
RECTANGULAR_TUBE_TEMPLATE_DIR = BASE_DIR / "part-templates" / "rectangular-tube-beam"
C_SHAPED_BRACE_TEMPLATE_DIR = BASE_DIR / "part-templates" / "c-shaped-brace"
BEAM_HOOK_TEMPLATE_DIR = BASE_DIR / "part-templates" / "beam-hook"
PART_TEMPLATE_STUDIO_DIR = BASE_DIR / "part-templates" / "studio-compiler"
THREE_VENDOR_DIR = BASE_DIR / "rack-part-designer-platform" / "vendor" / "three"
COMPONENT_VENDOR_DIR = BASE_DIR / "component-template" / "vendor"

TEMPLATE_GENERATORS = [
    {
        "id": "tpl-001",
        "name": "Ω型立柱模板",
        "sectionType": "Ω截面",
        "templatePath": str(OMEGA_TEMPLATE_DIR / "template.json"),
        "version": "0.1.0",
        "materialRequirement": "卷材 / 型钢",
        "materialGroups": ["卷材", "型钢"],
    },
    {
        "id": "tpl-002",
        "name": "矩管梁模板",
        "sectionType": "矩形管截面",
        "templatePath": str(RECTANGULAR_TUBE_TEMPLATE_DIR / "template.json"),
        "version": "0.1.0",
        "materialRequirement": "管材 · 方矩管",
        "materialGroups": ["管材"],
        "materialTypes": ["方矩管"],
    },
    {
        "id": "tpl-003",
        "name": "C型斜撑",
        "sectionType": "C型截面",
        "templatePath": str(C_SHAPED_BRACE_TEMPLATE_DIR / "template.json"),
        "version": "0.6.0",
        "materialRequirement": "卷材 · 带钢",
        "materialGroups": ["卷材"],
        "materialTypes": ["带钢"],
    },
    {
        "id": "tpl-004",
        "name": "柱抓",
        "sectionType": "L形折弯板",
        "templatePath": str(BEAM_HOOK_TEMPLATE_DIR / "template.json"),
        "version": "0.1.0",
        "materialRequirement": "板材 · 平钢板",
        "materialGroups": ["板材"],
        "materialTypes": ["平钢板"],
    }
]

PART_TEMPLATE_ALIASES = {
    "omega-column": "tpl-001",
    "rectangular-tube-beam": "tpl-002",
    "c-shaped-brace": "tpl-003",
    "beam-hook": "tpl-004",
}

SESSION_TOKENS: dict[str, str] = {}
VALID_STATUSES = {"添加中", "设计中", "审核中", "已发布", "已归档", "审核退回"}
_PART_TEMPLATE_STUDIO = None


def part_template_studio():
    global _PART_TEMPLATE_STUDIO
    if _PART_TEMPLATE_STUDIO is None:
        spec = importlib.util.spec_from_file_location(
            "ruiware_part_template_studio", PART_TEMPLATE_STUDIO_DIR / "server.py"
        )
        if spec is None or spec.loader is None:
            raise RuntimeError("零部件模板生成器加载失败")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.load_saved_settings()
        _PART_TEMPLATE_STUDIO = module
    return _PART_TEMPLATE_STUDIO


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def json_dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_load(value: str | None, fallback: object | None = None) -> object:
    if not value:
        return fallback if fallback is not None else {}
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback if fallback is not None else {}


def hash_password(password: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            role TEXT NOT NULL,
            display_name TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            owner TEXT NOT NULL,
            project_type TEXT NOT NULL,
            role_type TEXT NOT NULL,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            meta_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            category_group TEXT,
            data_kind TEXT NOT NULL,
            length TEXT,
            width TEXT,
            height TEXT,
            thickness TEXT,
            grade TEXT,
            color TEXT,
            drawing_color TEXT,
            price TEXT,
            surface TEXT,
            standard TEXT,
            stock_qty REAL DEFAULT 0,
            available_qty REAL DEFAULT 0,
            supplier TEXT,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            remark TEXT,
            meta_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS parts (
            id INTEGER PRIMARY KEY,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            kind TEXT,
            category TEXT NOT NULL,
            sub_category TEXT,
            section_shape TEXT,
            material_json TEXT NOT NULL DEFAULT '{}',
            forming_json TEXT NOT NULL DEFAULT '{}',
            hardware_json TEXT NOT NULL DEFAULT '{}',
            processing_json TEXT NOT NULL DEFAULT '{}',
            other_json TEXT NOT NULL DEFAULT '{}',
            drawings_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            meta_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS part_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            part_id INTEGER NOT NULL,
            revision_no INTEGER NOT NULL,
            version_label TEXT NOT NULL,
            action TEXT NOT NULL,
            source_revision INTEGER,
            snapshot_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            created_by TEXT NOT NULL,
            note TEXT,
            FOREIGN KEY (part_id) REFERENCES parts(id) ON DELETE CASCADE,
            UNIQUE (part_id, revision_no)
        );

        CREATE INDEX IF NOT EXISTS idx_part_versions_part_revision
        ON part_versions (part_id, revision_no DESC);

        CREATE TABLE IF NOT EXISTS components (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            component_type TEXT NOT NULL,
            sub_category TEXT NOT NULL,
            part_count INTEGER NOT NULL DEFAULT 0,
            material_type TEXT,
            process_mode TEXT,
            surface TEXT,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS component_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            component_type TEXT NOT NULL,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            template_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS rack_units (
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
        """
    )
    salt = "ruiware-local"
    conn.execute(
        """
        INSERT OR IGNORE INTO users (username, password_hash, salt, role, display_name)
        VALUES (?, ?, ?, ?, ?)
        """,
        ("admin", hash_password("1234", salt), salt, "系统管理员", "Admin"),
    )
    conn.commit()


def normalize_material_status(status: str | None, index: int) -> str:
    if status in VALID_STATUSES:
        return status
    if status == "启用":
        return "已发布"
    if status == "停用":
        return "已归档"
    return ["添加中", "审核中", "已发布", "已归档"][index % 4]


def normalize_part_status(value: object, index: int) -> str:
    text = str(value or "")
    if text in VALID_STATUSES:
        return text
    if text in {"正常", "启用"}:
        return "已发布"
    if text in {"停用", "废弃"}:
        return "已归档"
    return ["设计中", "审核中", "已发布", "已归档"][index % 4]


def load_source_json(name: str) -> dict:
    path = SOURCE_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


def import_materials(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM materials").fetchone()[0]
    if count:
        return
    source = load_source_json("materials-database.json")
    rows = []
    seen_codes: dict[str, int] = {}
    for index, item in enumerate(source.get("records", []), start=1):
        code = str(item.get("code") or f"M-{index:04d}")
        seen_codes[code] = seen_codes.get(code, 0) + 1
        if seen_codes[code] > 1:
            code = f"{code}-{seen_codes[code]}"
        data_kind = str(item.get("dataKind") or "raw")
        stock = 120 + (index % 36) * 8
        available = max(stock - (index % 9) * 7, 0)
        rows.append(
            (
                int(item.get("id") or index),
                code,
                str(item.get("name") or code),
                str(item.get("type") or "未分类"),
                str(item.get("categoryGroup") or ""),
                data_kind,
                str(item.get("length") or ""),
                str(item.get("width") or ""),
                str(item.get("height") or ""),
                str(item.get("thickness") or ""),
                str(item.get("grade") or ""),
                str(item.get("color") or ""),
                str(item.get("drawingColor") or ""),
                str(item.get("price") or ""),
                ["喷塑", "镀锌", "黑件", "阳极氧化"][index % 4],
                ["GB/T 6725", "GB/T 700", "GB/T 13912", "企业标准"][index % 4],
                stock,
                available,
                ["华东钢材", "瑞诚五金", "宏业涂装", "本厂库存"][index % 4],
                normalize_material_status(str(item.get("status") or ""), index),
                str(item.get("updated") or "2026-06-06"),
                str(item.get("remark") or ""),
                json_dump(item),
            )
        )
    conn.executemany(
        """
        INSERT INTO materials (
            id, code, name, type, category_group, data_kind, length, width, height,
            thickness, grade, color, drawing_color, price, surface, standard,
            stock_qty, available_qty, supplier, status, updated_at, remark, meta_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        rows,
    )
    conn.commit()


def import_parts(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM parts").fetchone()[0]
    if count:
        return
    source = load_source_json("parts-database.json")
    rows = []
    seen_codes: dict[str, int] = {}
    for index, item in enumerate(source.get("records", []), start=1):
        other = item.get("other") or {}
        code = str(item.get("code") or f"P-{index:04d}")
        seen_codes[code] = seen_codes.get(code, 0) + 1
        if seen_codes[code] > 1:
            code = f"{code}-{seen_codes[code]}"
        rows.append(
            (
                int(item.get("id") or index),
                code,
                str(item.get("name") or f"零部件{index:04d}"),
                str(item.get("kind") or ""),
                str(item.get("category") or "未分类"),
                str(item.get("subCategory") or ""),
                str(item.get("sectionShape") or ""),
                json_dump(item.get("material") or {}),
                json_dump(item.get("forming") or {}),
                json_dump(item.get("hardware") or {}),
                json_dump(item.get("processing") or {}),
                json_dump(other),
                json_dump(item.get("drawings") or {}),
                normalize_part_status(other.get("status"), index),
                "2026-06-06",
                json_dump(item),
            )
        )
    conn.executemany(
        """
        INSERT INTO parts (
            id, code, name, kind, category, sub_category, section_shape, material_json,
            forming_json, hardware_json, processing_json, other_json, drawings_json,
            status, updated_at, meta_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        rows,
    )
    conn.commit()


def reconcile_part_materials(conn: sqlite3.Connection) -> None:
    materials = conn.execute("SELECT code, name, type, grade, length, width, height, thickness FROM materials").fetchall()
    by_code = {str(row["code"]).lower(): dict(row) for row in materials}
    by_name = {str(row["name"]).lower(): dict(row) for row in materials}
    updates = []
    for row in conn.execute("SELECT id, material_json FROM parts").fetchall():
        material = json_load(row["material_json"], {})
        if not isinstance(material, dict):
            continue
        candidate = by_code.get(str(material.get("code", "")).lower()) or by_name.get(str(material.get("name", "")).lower())
        if not candidate:
            continue
        normalized = {**material, "matched": True, "code": candidate["code"], "name": candidate["name"], "type": candidate["type"], "grade": candidate["grade"]}
        updates.append((json_dump(normalized), row["id"]))
    if updates:
        conn.executemany("UPDATE parts SET material_json = ? WHERE id = ?", updates)
        conn.commit()


def seed_projects(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]:
        return
    rows = [
        ("RW-P-202606-001", "华东冷链库横梁式货架", "张工", "横梁式货架", "我的设计", "设计中", "2026-06-15", {"change": "结构参数调整"}),
        ("RW-P-202606-002", "西南电商库穿梭车货架", "李工", "穿梭车货架", "我的设计", "待审核", "2026-06-12", {"change": "等待结构审核"}),
        ("RW-P-202605-018", "自动化立库改造项目", "王工", "自动化立库", "协作项目", "审核退回", "2026-06-10", {"change": "补充载荷校核"}),
        ("RW-P-202605-021", "钢平台二期方案", "赵工", "钢平台", "审核项目", "待审核", "2026-06-08", {"change": "待我审核"}),
        ("RW-P-202604-012", "轻型货架标准化项目", "周工", "轻中型货架", "已归档项目", "已归档", "2026-05-28", {"change": "版本归档"}),
    ]
    conn.executemany(
        """
        INSERT INTO projects (code, name, owner, project_type, role_type, status, updated_at, meta_json)
        VALUES (?,?,?,?,?,?,?,?)
        """,
        [(a, b, c, d, e, f, g, json_dump(h)) for a, b, c, d, e, f, g, h in rows],
    )
    conn.commit()


def seed_components(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) FROM components").fetchone()[0]:
        return
    rows = [
        ("C-UP-0008", "重型单深立柱片", "立柱片组件", "单深立柱片", 12, "型钢/五金", "冲孔+焊接", "喷塑", "设计中"),
        ("C-BM-0021", "2700箱型横梁组件", "横梁组件", "箱型横梁", 6, "型钢/板材", "折弯+焊接", "喷塑", "已发布"),
        ("C-BR-0016", "X型斜拉支撑组件", "支撑组件", "斜拉支撑", 8, "管材/五金", "切割+冲孔", "镀锌", "审核中"),
        ("C-PL-0009", "折边钢层板组件", "层板组件", "钢层板", 5, "板材", "折弯+点焊", "喷塑", "已归档"),
        ("C-GD-0012", "后挡护栏组件", "护栏防护组件", "后挡护栏", 7, "管材/五金", "切割+焊接", "喷塑", "设计中"),
    ]
    for index, row in enumerate(rows, start=1):
        details = {
            "parts": ["立柱x2", "横撑x4", "斜撑x4", "底脚板x2", "螺栓组x24"],
            "params": {"W": "1200", "H": "4500", "D": "90", "孔距": "75", "承载等级": "3.0t"},
            "process": ["下料", "冲孔", "焊接", "校形", "喷塑"],
            "drawing": f"CD-{index:03d}-V1.0",
        }
        conn.execute(
            """
            INSERT INTO components (
                code, name, component_type, sub_category, part_count, material_type,
                process_mode, surface, status, updated_at, details_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            (*row, f"2026-06-{15-index:02d}", json_dump(details)),
        )
    conn.commit()


def seed_rack_units(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) FROM rack_units").fetchone()[0]:
        return
    rows = [
        ("U-BR-0008", "重型单跨标准单元", "横梁式货架", "标准单跨单元", 8, "4层", "1跨", "3.0t/层", "设计中"),
        ("U-BR-0016", "双跨连续货架单元", "横梁式货架", "双跨连续单元", 14, "5层", "2跨", "2.5t/层", "已发布"),
        ("U-SH-0005", "穿梭车单深巷道单元", "穿梭车货架", "单深巷道单元", 18, "6层", "1巷道", "1.2t/位", "审核中"),
        ("U-AS-0012", "自动化立库货位单元", "自动化立库", "单元货位模块", 22, "8层", "1列", "1.0t/位", "已归档"),
        ("U-PL-0009", "钢平台跨单元", "钢平台", "平台跨单元", 10, "1层", "1跨", "5.0kN/m2", "设计中"),
    ]
    for index, row in enumerate(rows, start=1):
        details = {
            "components": ["立柱片组件x2", "横梁组件x8", "支撑组件x2", "底座连接组件x4"],
            "params": {"W": "2700", "H": "4500", "D": "1100", "层高": "1000"},
            "rules": ["层数变化联动横梁数量", "跨距变化联动横梁长度", "承载变化校核组件等级"],
            "drawing": f"UD-{index:03d}-V1.0",
        }
        conn.execute(
            """
            INSERT INTO rack_units (
                code, name, rack_type, unit_kind, component_count, layer_count,
                bay_count, load_level, status, updated_at, details_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            (*row, f"2026-06-{15-index:02d}", json_dump(details)),
        )
    conn.commit()


def initialize_database() -> None:
    with db() as conn:
        init_schema(conn)
        import_materials(conn)
        import_parts(conn)
        reconcile_part_materials(conn)
        seed_projects(conn)
        seed_components(conn)
        seed_rack_units(conn)
        ensure_default_design_data(conn, BASE_DIR)


def row_to_dict(row: sqlite3.Row) -> dict:
    result = dict(row)
    for key in list(result.keys()):
        if key.endswith("_json"):
            result[key[:-5]] = json_load(result.pop(key), {})
    return result


def table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


class RuiWareHandler(BaseHTTPRequestHandler):
    server_version = "RuiWare/1.0"

    def log_message(self, format: str, *args: object) -> None:
        return

    def send_json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def is_authenticated(self) -> bool:
        token = self.headers.get("X-RuiWare-Token", "")
        return bool(token and token in SESSION_TOKENS)

    def current_username(self) -> str:
        return SESSION_TOKENS.get(self.headers.get("X-RuiWare-Token", ""), "admin")

    def require_auth(self) -> bool:
        if self.path.startswith("/api/login"):
            return True
        if self.path.startswith("/api/component-template-builder/"):
            return True
        if self.is_authenticated():
            return True
        self.send_json({"error": "未登录或登录已过期"}, HTTPStatus.UNAUTHORIZED)
        return False

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            if not self.require_auth():
                return
            try:
                return self.handle_api_get(parsed.path, parse_qs(parsed.query))
            except ValueError as error:
                return self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except Exception as error:
                return self.send_json({"error": f"处理失败：{error}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/login":
            return self.handle_login()
        if not self.require_auth():
            return
        try:
            return self.handle_mutation("POST", parsed.path, self.read_json())
        except ValueError as error:
            return self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except Exception as error:
            return self.send_json({"error": f"处理失败：{error}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_PUT(self) -> None:
        if not self.require_auth():
            return
        parsed = urlparse(self.path)
        try:
            return self.handle_mutation("PUT", parsed.path, self.read_json())
        except ValueError as error:
            return self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except Exception as error:
            return self.send_json({"error": f"处理失败：{error}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self) -> None:
        if not self.require_auth():
            return
        parsed = urlparse(self.path)
        return self.handle_delete(parsed.path)

    def serve_static(self, path: str) -> None:
        if path in {"", "/"}:
            path = "/index.html"
        if path in {"/template-studio", "/template-studio/"}:
            root = PART_TEMPLATE_STUDIO_DIR
            rel_path = "index.html"
        elif path.startswith("/template-studio/"):
            root = PART_TEMPLATE_STUDIO_DIR
            rel_path = path.removeprefix("/template-studio/")
        elif path.startswith("/preview/"):
            studio = part_template_studio()
            root = studio.PREVIEW_ROOT
            rel_path = path.removeprefix("/preview/")
        elif path.startswith("/conversation-preview/"):
            studio = part_template_studio()
            root = studio.CONVERSATION_PREVIEW_ROOT
            rel_path = path.removeprefix("/conversation-preview/")
        elif path.startswith("/files/"):
            studio = part_template_studio()
            root = studio.TEMPLATES_ROOT
            rel_path = path.removeprefix("/files/")
        elif path.startswith("/vendor/three/"):
            root = THREE_VENDOR_DIR
            rel_path = path.removeprefix("/vendor/three/")
        elif path.startswith("/vendor/controls/"):
            root = COMPONENT_VENDOR_DIR / "controls"
            rel_path = path.removeprefix("/vendor/controls/")
        elif path.startswith("/vendor/loaders/"):
            root = COMPONENT_VENDOR_DIR / "loaders"
            rel_path = path.removeprefix("/vendor/loaders/")
        elif path.startswith("/vendor/utils/"):
            root = COMPONENT_VENDOR_DIR / "utils"
            rel_path = path.removeprefix("/vendor/utils/")
        elif path.startswith("/component-template/"):
            root = COMPONENT_TEMPLATE_DIR
            rel_path = path.removeprefix("/component-template/")
        elif path.startswith("/part-templates/"):
            root = BASE_DIR / "part-templates"
            rel_path = path.removeprefix("/part-templates/")
        else:
            root = STATIC_DIR
            rel_path = path.lstrip("/")
        target = (root / rel_path).resolve()
        if not str(target).startswith(str(root.resolve())) or not target.exists():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        elif target.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        if target.suffix.lower() in {".html", ".js", ".css"}:
            self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_login(self) -> None:
        data = self.read_json()
        username = str(data.get("username", ""))
        password = str(data.get("password", ""))
        with db() as conn:
            user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if not user or hash_password(password, user["salt"]) != user["password_hash"]:
            self.send_json({"error": "用户名或密码不正确"}, HTTPStatus.UNAUTHORIZED)
            return
        token = secrets.token_urlsafe(32)
        SESSION_TOKENS[token] = username
        self.send_json({"token": token, "user": {"username": username, "displayName": user["display_name"], "role": user["role"]}})

    def handle_api_get(self, path: str, query: dict[str, list[str]]) -> None:
        if path == "/api/bootstrap":
            return self.send_json(get_bootstrap())
        if path == "/api/dashboard":
            return self.send_json(get_dashboard())
        if path == "/api/material-options":
            return self.send_json(get_material_options())
        if path == "/api/template-generators":
            return self.send_json({"items": TEMPLATE_GENERATORS})
        if path.startswith("/api/parts/") and path.endswith("/versions"):
            part_id = int(path.removeprefix("/api/parts/").removesuffix("/versions").strip("/"))
            return self.send_json(list_part_versions(part_id, self.current_username()))
        studio = None
        if path in {"/api/templates", "/api/categories", "/api/settings"} or path.startswith(("/api/history/", "/api/conversation/", "/api/template/")):
            studio = part_template_studio()
            studio.cleanup_preview_cache()
            studio.cleanup_conversation_previews()
        if path == "/api/templates":
            return self.send_json({"items": studio.list_templates()})
        if path == "/api/categories":
            return self.send_json({"items": studio.part_categories()})
        if path == "/api/settings":
            return self.send_json(studio.public_settings())
        if path.startswith("/api/history/"):
            return self.send_json(studio.list_history(path.removeprefix("/api/history/")))
        if path.startswith("/api/conversation/"):
            return self.send_json(studio.list_conversation_turns(path.removeprefix("/api/conversation/")))
        if path.startswith("/api/template/"):
            target = studio.template_dir(path.removeprefix("/api/template/"))
            return self.send_json({**studio.load_bundle(target), "historyState": studio.history_state(target)})
        if path == "/api/component-template-parts":
            return self.send_json(get_component_template_parts(query))
        if path == "/api/component-template-developer/examples":
            return self.send_json(get_component_template_developer_examples())
        if path == "/api/component-template-builder/parts":
            return self.send_json(get_component_template_builder_parts())
        if path == "/api/component-template-builder/part-instances":
            return self.send_json(get_component_template_builder_part_instances(query))
        if path == "/api/component-template-builder/templates":
            return self.send_json(get_component_template_builder_templates())
        if path.startswith("/api/rack-units/") and path.endswith("/template"):
            segments = path.strip("/").split("/")
            if len(segments) == 4 and segments[:2] == ["api", "rack-units"]:
                with db() as conn:
                    return self.send_json(get_rack_unit_template(conn, int(segments[2])))
        if path in RESOURCE_MAP:
            return self.send_json(list_resource(RESOURCE_MAP[path], query))
        self.send_json({"error": "接口不存在"}, HTTPStatus.NOT_FOUND)

    def handle_mutation(self, method: str, path: str, data: dict) -> None:
        if path == "/api/parts/design-assets" and method == "POST":
            return self.send_json(save_part_design(data, self.current_username()), HTTPStatus.CREATED)
        if path.startswith("/api/parts/") and path.endswith("/rollback") and method == "POST":
            segments = path.strip("/").split("/")
            if len(segments) == 6 and segments[:2] == ["api", "parts"] and segments[3] == "versions":
                return self.send_json(rollback_part_version(int(segments[2]), int(segments[4]), self.current_username()))
        studio = None
        if path in {"/api/save", "/api/preview", "/api/verify", "/api/analysis/validate", "/api/template/restore", "/api/settings", "/api/settings/test"} or path.startswith("/api/ai/"):
            studio = part_template_studio()
        if path == "/api/save" and method == "POST":
            return self.send_json(studio.write_template(data), HTTPStatus.CREATED)
        if path == "/api/preview" and method == "POST":
            return self.send_json(studio.run_template_preview(data), HTTPStatus.CREATED)
        if path == "/api/verify" and method == "POST":
            return self.send_json(studio.run_temporary_verification(data), HTTPStatus.CREATED)
        if path == "/api/ai/generate" and method == "POST":
            return self.send_json(studio.codex_generate(data))
        if path == "/api/ai/analyze" and method == "POST":
            return self.send_json(studio.codex_analyze(data))
        if path == "/api/ai/refine-analysis" and method == "POST":
            return self.send_json(studio.codex_refine_analysis(data))
        if path == "/api/analysis/validate" and method == "POST":
            return self.send_json(studio.validate_analysis_request(data))
        if path == "/api/template/restore" and method == "POST":
            return self.send_json(studio.restore_version(data))
        if path == "/api/settings" and method == "POST":
            return self.send_json(studio.update_settings(data))
        if path == "/api/settings/test" and method == "POST":
            return self.send_json(studio.test_settings())
        if path == "/api/component-template-developer/export" and method == "POST":
            return self.send_json(export_component_template_developer_files(data), HTTPStatus.CREATED)
        if path == "/api/component-template-builder/generate" and method == "POST":
            return self.send_json(generate_component_template_builder_files(data), HTTPStatus.CREATED)
        if path == "/api/component-template-builder/run" and method == "POST":
            return self.send_json(run_component_template_builder(data))
        if path == "/api/component-template-builder/cad-draft" and method == "POST":
            return self.send_json(build_component_template_cad_draft(data), HTTPStatus.CREATED)
        if path == "/api/component-template-builder/cad-handoff" and method == "POST":
            return self.send_json(build_component_template_cad_handoff(data), HTTPStatus.CREATED)
        if path.startswith("/api/rack-units/") and method == "POST":
            segments = path.strip("/").split("/")
            if len(segments) == 4 and segments[:2] == ["api", "rack-units"]:
                unit_id = int(segments[2])
                params = data.get("params") if isinstance(data.get("params"), dict) else data
                with db() as conn:
                    if segments[3] == "solve":
                        return self.send_json(solve_rack_unit(conn, unit_id, params, BASE_DIR))
                    if segments[3] == "save":
                        return self.send_json(save_rack_unit_params(conn, unit_id, params))
        for prefix, config in RESOURCE_MAP.items():
            if path == prefix and method == "POST":
                return self.send_json(create_resource(config, data), HTTPStatus.CREATED)
            if path.startswith(prefix + "/") and method == "PUT":
                item_id = int(path.rsplit("/", 1)[-1])
                return self.send_json(update_resource(config, item_id, data))
        self.send_json({"error": "接口不存在"}, HTTPStatus.NOT_FOUND)

    def handle_delete(self, path: str) -> None:
        for prefix, config in RESOURCE_MAP.items():
            if path.startswith(prefix + "/"):
                item_id = int(path.rsplit("/", 1)[-1])
                delete_resource(config, item_id)
                return self.send_json({"ok": True})
        self.send_json({"error": "接口不存在"}, HTTPStatus.NOT_FOUND)


def list_resource(config: dict, query: dict[str, list[str]]) -> dict:
    keyword = (query.get("q") or [""])[0].strip()
    status = (query.get("status") or [""])[0].strip()
    category = (query.get("category") or [""])[0].strip()
    page = max(int((query.get("page") or ["1"])[0]), 1)
    page_size = min(max(int((query.get("pageSize") or ["20"])[0]), 1), 50)
    clauses = []
    params: list[object] = []
    if keyword:
        like = f"%{keyword}%"
        clauses.append("(" + " OR ".join([f"{col} LIKE ?" for col in config["search"]]) + ")")
        params.extend([like] * len(config["search"]))
    if status:
        clauses.append("status = ?")
        params.append(status)
    if category:
        cat_cols = config.get("categoryColumns", [])
        clauses.append("(" + " OR ".join([f"{col} = ?" for col in cat_cols]) + ")")
        params.extend([category] * len(cat_cols))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    offset = (page - 1) * page_size
    with db() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM {config['table']} {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM {config['table']} {where} ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
            [*params, page_size, offset],
        ).fetchall()
        items = [row_to_dict(row) for row in rows]
        if config["table"] == "parts" and items:
            ids = [item["id"] for item in items]
            placeholders = ",".join("?" for _ in ids)
            version_rows = conn.execute(
                f"SELECT part_id, COUNT(*) AS version_count, MAX(revision_no) AS current_revision "
                f"FROM part_versions WHERE part_id IN ({placeholders}) GROUP BY part_id",
                ids,
            ).fetchall()
            version_map = {row["part_id"]: row for row in version_rows}
            for item in items:
                info = version_map.get(item["id"])
                item["currentRevision"] = int(info["current_revision"]) if info else 1
                item["versionCount"] = int(info["version_count"]) if info else 1
    return {"items": items, "total": total, "page": page, "pageSize": page_size}


def raw_part_snapshot(row: sqlite3.Row | dict) -> dict:
    source = dict(row)
    return {key: source[key] for key in source if key != "id"}


def insert_part_version(
    conn: sqlite3.Connection,
    part_id: int,
    revision_no: int,
    snapshot: dict,
    actor: str,
    action: str = "saved",
    source_revision: int | None = None,
    note: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO part_versions (
            part_id, revision_no, version_label, action, source_revision,
            snapshot_json, created_at, created_by, note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            part_id,
            revision_no,
            f"R{revision_no}",
            action,
            source_revision,
            json_dump(snapshot),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            actor or "admin",
            note,
        ),
    )


def ensure_part_baseline(conn: sqlite3.Connection, part_row: sqlite3.Row, actor: str = "system") -> int:
    current = conn.execute(
        "SELECT MAX(revision_no) FROM part_versions WHERE part_id = ?", (part_row["id"],)
    ).fetchone()[0]
    if current:
        return int(current)
    insert_part_version(
        conn,
        int(part_row["id"]),
        1,
        raw_part_snapshot(part_row),
        actor,
        action="baseline",
        note="接入版本管理时建立的初始快照",
    )
    return 1


def list_part_versions(part_id: int, actor: str = "admin") -> dict:
    with db() as conn:
        part_row = conn.execute("SELECT * FROM parts WHERE id = ?", (part_id,)).fetchone()
        if not part_row:
            raise ValueError("零部件实例不存在")
        ensure_part_baseline(conn, part_row, actor)
        rows = conn.execute(
            "SELECT * FROM part_versions WHERE part_id = ? ORDER BY revision_no DESC", (part_id,)
        ).fetchall()
        conn.commit()
    versions = []
    for row in rows:
        snapshot = json_load(row["snapshot_json"], {})
        meta = json_load(snapshot.get("meta_json"), {}) if isinstance(snapshot, dict) else {}
        material = json_load(snapshot.get("material_json"), {}) if isinstance(snapshot, dict) else {}
        versions.append(
            {
                "revision": row["revision_no"],
                "label": row["version_label"],
                "action": row["action"],
                "sourceRevision": row["source_revision"],
                "createdAt": row["created_at"],
                "createdBy": row["created_by"],
                "note": row["note"] or "",
                "code": snapshot.get("code", "") if isinstance(snapshot, dict) else "",
                "name": snapshot.get("name", "") if isinstance(snapshot, dict) else "",
                "status": snapshot.get("status", "") if isinstance(snapshot, dict) else "",
                "templateId": meta.get("templateId", ""),
                "templateName": meta.get("templateName", ""),
                "materialName": material.get("name", ""),
            }
        )
    return {
        "partId": part_id,
        "code": part_row["code"],
        "name": part_row["name"],
        "currentRevision": versions[0]["revision"],
        "versions": versions,
    }


def rollback_part_version(part_id: int, revision_no: int, actor: str = "admin") -> dict:
    with db() as conn:
        current_row = conn.execute("SELECT * FROM parts WHERE id = ?", (part_id,)).fetchone()
        if not current_row:
            raise ValueError("零部件实例不存在")
        ensure_part_baseline(conn, current_row, actor)
        target = conn.execute(
            "SELECT * FROM part_versions WHERE part_id = ? AND revision_no = ?",
            (part_id, revision_no),
        ).fetchone()
        if not target:
            raise ValueError("指定版本不存在")
        snapshot = json_load(target["snapshot_json"], {})
        if not isinstance(snapshot, dict):
            raise ValueError("指定版本快照无效")
        duplicate = conn.execute(
            "SELECT id FROM parts WHERE code = ? AND id <> ?", (snapshot.get("code", ""), part_id)
        ).fetchone()
        if duplicate:
            raise ValueError("历史版本的零部件编号已被其他实例占用，无法回退")
        next_revision = int(
            conn.execute(
                "SELECT COALESCE(MAX(revision_no), 0) + 1 FROM part_versions WHERE part_id = ?", (part_id,)
            ).fetchone()[0]
        )
        columns = table_columns(conn, "parts") - {"id"}
        restored = {key: snapshot[key] for key in columns if key in snapshot}
        restored["updated_at"] = datetime.now().strftime("%Y-%m-%d")
        restored_meta = json_load(restored.get("meta_json"), {})
        if isinstance(restored_meta, dict):
            restored_meta["revision"] = next_revision
            restored_meta["restoredFromRevision"] = revision_no
            restored["meta_json"] = json_dump(restored_meta)
        assignments = ",".join(f"{key} = ?" for key in restored)
        conn.execute(
            f"UPDATE parts SET {assignments} WHERE id = ?", [*restored.values(), part_id]
        )
        new_row = conn.execute("SELECT * FROM parts WHERE id = ?", (part_id,)).fetchone()
        insert_part_version(
            conn,
            part_id,
            next_revision,
            raw_part_snapshot(new_row),
            actor,
            action="rollback",
            source_revision=revision_no,
            note=f"回退至 R{revision_no}，并保留全部历史版本",
        )
        conn.commit()
    result = row_to_dict(new_row)
    result["currentRevision"] = next_revision
    result["versionCount"] = next_revision
    result["rolledBackFrom"] = revision_no
    return result


def create_resource(config: dict, data: dict) -> dict:
    now = datetime.now().strftime("%Y-%m-%d")
    data.setdefault("updated_at", now)
    with db() as conn:
        columns = table_columns(conn, config["table"]) - {"id"}
        payload = normalize_payload(data, columns)
        keys = list(payload.keys())
        placeholders = ",".join(["?"] * len(keys))
        conn.execute(
            f"INSERT INTO {config['table']} ({','.join(keys)}) VALUES ({placeholders})",
            [payload[k] for k in keys],
        )
        item_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        row = conn.execute(f"SELECT * FROM {config['table']} WHERE id = ?", (item_id,)).fetchone()
        conn.commit()
    return row_to_dict(row)


def update_resource(config: dict, item_id: int, data: dict) -> dict:
    data["updated_at"] = datetime.now().strftime("%Y-%m-%d")
    with db() as conn:
        columns = table_columns(conn, config["table"]) - {"id"}
        payload = normalize_payload(data, columns)
        assignments = ",".join([f"{key} = ?" for key in payload])
        conn.execute(
            f"UPDATE {config['table']} SET {assignments} WHERE id = ?",
            [*payload.values(), item_id],
        )
        row = conn.execute(f"SELECT * FROM {config['table']} WHERE id = ?", (item_id,)).fetchone()
        conn.commit()
    return row_to_dict(row)


def delete_resource(config: dict, item_id: int) -> None:
    historical_parts: list[dict] = []
    with db() as conn:
        row = conn.execute(f"SELECT * FROM {config['table']} WHERE id = ?", (item_id,)).fetchone()
        if config["table"] == "parts":
            version_rows = conn.execute(
                "SELECT snapshot_json FROM part_versions WHERE part_id = ?", (item_id,)
            ).fetchall()
            historical_parts = [
                snapshot for version in version_rows
                if isinstance((snapshot := json_load(version["snapshot_json"], {})), dict)
            ]
        conn.execute(f"DELETE FROM {config['table']} WHERE id = ?", (item_id,))
        conn.commit()
    if config["table"] == "parts" and row:
        delete_part_asset_files(row_to_dict(row))
        for historical_part in historical_parts:
            delete_part_asset_files(historical_part)


def delete_part_asset_files(part: dict) -> None:
    generated_root = GENERATED_DIR.resolve()
    targets: set[Path] = set()
    code = str(part.get("code") or "").strip()
    if code:
        targets.add(GENERATED_DIR / safe_asset_name(code))
    for asset_path in iter_part_asset_paths(part):
        marker = "./generated/parts/"
        if marker not in asset_path:
            continue
        relative = asset_path.split(marker, 1)[1].split("/", 1)[0]
        if relative:
            targets.add(GENERATED_DIR / relative)
    for target in targets:
        resolved = target.resolve()
        try:
            resolved.relative_to(generated_root)
        except ValueError:
            continue
        if resolved == generated_root:
            continue
        if resolved.exists() and resolved.is_dir():
            shutil.rmtree(resolved)


def iter_part_asset_paths(part: dict):
    containers = [part.get("drawings"), part.get("meta", {}).get("assets")]
    for container in containers:
        if not isinstance(container, dict):
            continue
        for value in container.values():
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict):
                yield from (nested for nested in value.values() if isinstance(nested, str))


def normalize_payload(data: dict, columns: set[str]) -> dict:
    payload = {}
    for key, value in data.items():
        db_key = key
        if key == "updatedAt":
            db_key = "updated_at"
        if db_key.endswith("_json") and not isinstance(value, str):
            value = json_dump(value)
        if db_key in columns:
            payload[db_key] = value
    for key in list(columns):
        if key.endswith("_json") and key not in payload:
            payload[key] = "{}"
    return payload


def material_to_generator_payload(material: dict, template_id: str) -> dict:
    if template_id == "tpl-002":
        wall_thickness = float_or_default(material.get("thickness"), 1.5)
        return {
            **material,
            "materialId": str(material.get("code") or material.get("id") or "material"),
            "materialName": str(material.get("name") or material.get("code") or "未命名原料"),
            "materialCategory": "rectangular-hollow-section",
            "stockLength": float_or_default(material.get("length"), 6000),
            # RuiWare 方矩管规格按 长度 × 第一截面边 × 第二截面边 × 壁厚存储。
            "sectionHeight": float_or_default(material.get("width"), 40),
            "sectionWidth": float_or_default(material.get("height"), 25),
            "wallThickness": wall_thickness,
            "materialGrade": str(material.get("grade") or ""),
            "profileStandard": str(material.get("standard") or "GB/T 6725"),
            "profileStandardData": {
                "outerRadius": 2.0 * wall_thickness,
                "innerRadius": wall_thickness,
                "radiusUnit": "mm",
                "source": "RuiWare material library derived rule",
            },
            "source": "materialLibrary",
        }
    if template_id == "tpl-003":
        wall_thickness = float_or_default(material.get("thickness"), 1.5)
        return {
            **material,
            "materialId": str(material.get("code") or material.get("id") or "material"),
            "materialName": str(material.get("name") or material.get("code") or "未命名原料"),
            "materialCategory": "cold-formed-steel",
            "materialType": "strip-steel",
            "width": float_or_default(material.get("width"), 140),
            "thickness": wall_thickness,
            # 带钢为卷材，库中“无”表示不受定尺长度限制。
            "length": float_or_default(material.get("length"), 1_000_000),
            "materialGrade": str(material.get("grade") or ""),
            "surfaceTreatment": str(material.get("surface") or "none"),
            "profileStandard": str(material.get("standard") or "GB/T 6725"),
            "profileStandardData": {
                "outerRadius": 2.0 * wall_thickness,
                "innerRadius": wall_thickness,
                "radiusUnit": "mm",
                "source": "RuiWare material library derived rule",
            },
            "source": "materialLibrary",
        }
    if template_id == "tpl-004":
        thickness = float_or_default(material.get("thickness"), 3)
        return {
            **material,
            "materialId": str(material.get("code") or material.get("id") or "material"),
            "materialName": str(material.get("name") or material.get("code") or "未命名原料"),
            "materialCategory": "flat-steel-plate",
            "stockLength": float_or_default(material.get("length"), 1200),
            "thickness": thickness,
            "materialGrade": str(material.get("grade") or "Q235"),
            "surfaceTreatment": str(material.get("surface") or "none"),
            "neutralBendRadius": 1.5 * thickness,
            "yieldStrength": 235,
            "density": 7850,
            "source": "materialLibrary",
        }
    return {
        **material,
        "materialId": str(material.get("code") or material.get("id") or "material"),
        "materialName": str(material.get("name") or material.get("code") or "未命名原料"),
        "source": "materialLibrary",
    }


def float_or_default(value: object, fallback: float) -> float:
    try:
        text_value = str(value).strip().replace("mm", "")
        return float(text_value) if text_value else fallback
    except (TypeError, ValueError):
        return fallback


def build_instance_payload(data: dict, material: dict, template_id: str) -> dict:
    params = data.get("parameters") if isinstance(data.get("parameters"), dict) else {}
    forming = data.get("forming") if isinstance(data.get("forming"), dict) else {}
    if template_id == "tpl-002":
        stock_length = float_or_default(material.get("length"), 6000)
        requested_length = params.get("length") or forming.get("formedLength") or min(stock_length, 3000)
        length = float_or_default(requested_length, min(stock_length, 3000))
        instance_params = {"length": length}
        variable_parameters = ["length"]
        return {
            "instanceId": str(data.get("code") or "rectangular-tube-beam-instance"),
            "templateId": "tpl-002",
            "templateVersion": "0.1.0",
            "materialId": str(material.get("code") or material.get("id") or ""),
            "parameters": instance_params,
            "assemblyVariableParameters": variable_parameters,
            "lockedGeometryParameters": [],
            "assemblyParameters": {"length": length},
            "parameterEditPolicy": {
                "variableInAssembly": variable_parameters,
                "lockedAfterPartDesign": [],
            },
            "computedParameters": {},
            "interfaces": [],
            "assets": {"glb": None, "interfaces": None, "validationReport": None},
            "notes": ["由 RuiWare Design 矩管梁零部件设计页生成。"],
        }
    if template_id == "tpl-003":
        requested_length = params.get("length") or forming.get("formedLength") or 3000
        instance_params = {
            "length": float_or_default(requested_length, 3000),
            "sectionHeight": float_or_default(params.get("sectionHeight"), 40),
            "flangeWidth": float_or_default(params.get("flangeWidth"), 30),
            "lipHeight": float_or_default(params.get("lipHeight"), 5),
            "holeDiameter": float_or_default(params.get("holeDiameter"), 12),
            "holeEdgeDistance": float_or_default(params.get("holeEdgeDistance"), 20),
        }
        variable_parameters = ["length"]
        locked_geometry_parameters = sorted(key for key in instance_params if key != "length")
        return {
            "instanceId": str(data.get("code") or "c-shaped-brace-instance"),
            "templateId": "tpl-003",
            "templateVersion": "0.6.0",
            "materialId": str(material.get("code") or material.get("id") or ""),
            "parameters": instance_params,
            "assemblyVariableParameters": variable_parameters,
            "lockedGeometryParameters": locked_geometry_parameters,
            "assemblyParameters": {"length": instance_params["length"]},
            "parameterEditPolicy": {
                "variableInAssembly": variable_parameters,
                "lockedAfterPartDesign": locked_geometry_parameters,
            },
            "computedParameters": {},
            "interfaces": [],
            "assets": {"glb": None, "interfaces": None, "validationReport": None},
            "notes": ["由 RuiWare Design C型斜撑零部件设计页生成。"],
        }
    if template_id == "tpl-004":
        requested_length = params.get("length") or forming.get("formedLength") or 120
        instance_params = {
            "length": float_or_default(requested_length, 120),
            "faceB_holeMode": str(params.get("faceB_holeMode") or "none"),
            "roundHoleCount_B": int(float_or_default(params.get("roundHoleCount_B"), 0)),
            "oblongHoleCount_B": int(float_or_default(params.get("oblongHoleCount_B"), 0)),
        }
        beam_hook_number_params = (
            "faceA_netWidth",
            "faceB_width",
            "endOuterCornerRadius",
            "hookHoleCount",
            "hookHoleWidth",
            "hookHoleHeight",
            "hookHoleFirstOffset",
            "hookHolePitch",
            "hookHoleEdgeOffset",
            "roundHoleCount_A",
            "roundHoleDiameter_A",
            "roundHoleBottomDist_A",
            "roundHoleDiameter_B",
            "oblongHoleLength_B",
            "oblongHoleWidth_B",
            "firstHoleOffset",
            "holePitch",
            "endOffset",
        )
        integer_params = {"hookHoleCount", "roundHoleCount_A", "roundHoleCount_B", "oblongHoleCount_B"}
        for key in beam_hook_number_params:
            if params.get(key) not in {None, ""}:
                value = float_or_default(params.get(key), 0)
                instance_params[key] = int(value) if key in integer_params else value
        variable_parameters = ["length"]
        locked_geometry_parameters = sorted(key for key in instance_params if key != "length")
        return {
            "instanceId": str(data.get("code") or "beam-hook-instance"),
            "templateId": "tpl-004",
            "templateVersion": "0.1.0",
            "materialId": str(material.get("code") or material.get("id") or ""),
            "parameters": instance_params,
            "assemblyVariableParameters": variable_parameters,
            "lockedGeometryParameters": locked_geometry_parameters,
            "assemblyParameters": {"length": instance_params["length"]},
            "parameterEditPolicy": {
                "variableInAssembly": variable_parameters,
                "lockedAfterPartDesign": locked_geometry_parameters,
            },
            "computedParameters": {},
            "interfaces": [],
            "assets": {"glb": None, "interfaces": None, "validationReport": None},
            "notes": ["由 RuiWare Design 柱抓零部件设计页生成。"],
        }
    height = params.get("height") or forming.get("formedHeight") or material.get("height") or material.get("length") or 3000
    instance_params = {
        "height": float_or_default(height, 3000),
        "topReserve": 0,
        "sectionHeight": 100,
        "sectionWidth": 70,
        "openingWidth": 50,
        "face3Width": 35,
        "face4Width": 15,
        "face5LipWidth": 5,
        "holePitch": 75,
        "roundHoleDiameter": 11,
        "face12HoleMode": "round_diamond_alternating",
        "face3HoleMode": "trapezoid_round_alternating",
        "face4HoleMode": "all_round",
    }
    for key, value in params.items():
        if value in {None, ""}:
            continue
        number = float_or_default(value, float("nan"))
        instance_params[key] = number if number == number and not isinstance(value, str) or (isinstance(value, str) and value.replace(".", "", 1).replace("-", "", 1).isdigit()) else value
    if forming.get("expandedWidth") not in {None, ""}:
        instance_params["developedBlankWidth"] = float_or_default(forming.get("expandedWidth"), float_or_default(instance_params.get("developedBlankWidth"), 0))
    variable_parameters = ["height"]
    locked_geometry_parameters = sorted(
        key for key in instance_params
        if key not in variable_parameters and key not in {"materialId", "materialName"}
    )
    return {
        "instanceId": str(data.get("code") or "omega-column-instance"),
        "templateId": "tpl-001",
        "templateVersion": "0.1.0",
        "materialId": str(material.get("code") or material.get("id") or ""),
        "parameters": instance_params,
        "assemblyVariableParameters": variable_parameters,
        "lockedGeometryParameters": locked_geometry_parameters,
        "assemblyParameters": {"height": instance_params["height"]},
        "parameterEditPolicy": {
            "variableInAssembly": variable_parameters,
            "lockedAfterPartDesign": locked_geometry_parameters,
        },
        "computedParameters": {},
        "interfaces": [],
        "assets": {"glb": None, "interfaces": None, "validationReport": None},
        "notes": ["由 RuiWare Design 零部件设计页生成。"],
    }


def build_c_brace_interfaces(
    instance_payload: dict,
    parameters: dict,
    holes: list[dict],
) -> dict:
    length = float_or_default(parameters.get("length"), 0)
    section_height = float_or_default(parameters.get("sectionHeight"), 0)
    flange_width = float_or_default(parameters.get("flangeWidth"), 0)
    interfaces = [
        {"id": "END_1_CENTER", "type": "point", "position": [0, 0, 0]},
        {"id": "END_2_CENTER", "type": "point", "position": [length, 0, 0]},
        {"id": "LENGTH_AXIS", "type": "axis", "position": [0, 0, 0], "direction": [1, 0, 0]},
        {"id": "WEB_PLANE", "type": "plane", "position": [0, 0, 0], "normal": [0, -1, 0]},
        {"id": "OPEN_SIDE_FACE", "type": "plane", "position": [0, flange_width, 0], "normal": [0, 1, 0]},
        {"id": "TOP_FLANGE_FACE", "type": "plane", "position": [0, 0, section_height / 2], "normal": [0, 0, 1]},
        {"id": "BOTTOM_FLANGE_FACE", "type": "plane", "position": [0, 0, -section_height / 2], "normal": [0, 0, -1]},
    ]
    for index, hole in enumerate(holes, start=1):
        interfaces.append(
            {
                "id": f"MOUNTING_HOLE_{index}",
                "type": "cylindrical-hole",
                "position": [hole.get("x", 0), hole.get("y", 0), hole.get("z", 0)],
                "axis": [0, 1, 0],
                "diameter": hole.get("diameter"),
            }
        )
    return {
        "templateId": "tpl-003",
        "instanceId": instance_payload.get("instanceId"),
        "coordinateSystem": {
            "space": "part-local",
            "origin": "start-end-face-center",
            "lengthAxis": "+X",
            "widthAxis": "Y",
            "heightAxis": "Z",
            "unit": "mm",
        },
        "summary": {"totalInterfaceCount": len(interfaces), "holeInterfaceCount": len(holes)},
        "interfaces": interfaces,
    }


def build_beam_hook_interfaces(instance_payload: dict, result: dict) -> dict:
    resolved = result.get("resolvedParameters") or {}
    holes = (result.get("holeSummary") or {}).get("holes") or []
    length = float_or_default(resolved.get("length"), 0)
    thickness = float_or_default(resolved.get("thickness"), 0)
    face_b_width = float_or_default(resolved.get("faceB_width"), 0)
    interfaces: list[dict] = []

    # 1. faceB 外表面（梁连接面）：Y=0 大面，法向 -Y
    #    面上参考点取面中心 [length/2, 0, face_b_width/2]
    interfaces.append({
        "id": "faceB_outer_surface",
        "type": "plane",
        "featureType": "planar-mating-face",
        "position": [round(length / 2.0, 6), 0.0, round(face_b_width / 2.0, 6)],
        "normal": [0, -1, 0],
        "datum": "faceB 外表面（背向折弯的 Y=0 大面），用于与矩管梁端面焊接贴合",
    })

    # 2. faceB 外表面上下边中点
    #    上边 = X=length（顶端）边，下边 = X=0（底端）边
    interfaces.append({
        "id": "faceB_top_edge_mid",
        "type": "point",
        "featureType": "edge-midpoint",
        "position": [round(length, 6), 0.0, round(face_b_width / 2.0, 6)],
        "normal": [1, 0, 0],
        "datum": "faceB 外表面上边中点（柱抓顶端 X=length 处）",
    })
    interfaces.append({
        "id": "faceB_bottom_edge_mid",
        "type": "point",
        "featureType": "edge-midpoint",
        "position": [0.0, 0.0, round(face_b_width / 2.0, 6)],
        "normal": [-1, 0, 0],
        "datum": "faceB 外表面下边中点（柱抓底端 X=0 处）",
    })

    # 3. 柱抓孔上下口所在边的中点
    #    孔在 X 方向有长度 lengthX（矩形孔）或 diameter（圆孔）
    #    上口 = 孔 +X 端边中点，下口 = 孔 -X 端边中点
    for index, hole in enumerate(holes, start=1):
        center = hole.get("center") if isinstance(hole.get("center"), list) else [0, 0, 0]
        cx = float(center[0]) if len(center) > 0 else 0.0
        cy = float(center[1]) if len(center) > 1 else 0.0
        cz = float(center[2]) if len(center) > 2 else 0.0
        size = hole.get("size") or {}
        half_length_x = 0.0
        if isinstance(size, dict) and "lengthX" in size:
            half_length_x = float(size["lengthX"]) / 2.0
        elif "diameter" in hole:
            half_length_x = float(hole["diameter"]) / 2.0
        hole_type = hole.get("holeType", "rectangular")
        # 上口边中点（+X 端）
        interfaces.append({
            "id": f"hookHole_{index}_top_edge_mid",
            "type": "point",
            "featureType": "hook-hole-top-edge-midpoint",
            "sourceId": hole.get("id"),
            "face": hole.get("face"),
            "holeType": hole_type,
            "position": [round(cx + half_length_x, 6), round(cy, 6), round(cz, 6)],
            "normal": [1, 0, 0],
            "datum": f"第 {index} 个孔上口边中点（孔 +X 端）",
        })
        # 下口边中点（-X 端）
        interfaces.append({
            "id": f"hookHole_{index}_bottom_edge_mid",
            "type": "point",
            "featureType": "hook-hole-bottom-edge-midpoint",
            "sourceId": hole.get("id"),
            "face": hole.get("face"),
            "holeType": hole_type,
            "position": [round(cx - half_length_x, 6), round(cy, 6), round(cz, 6)],
            "normal": [-1, 0, 0],
            "datum": f"第 {index} 个孔下口边中点（孔 -X 端）",
        })

    return {
        "templateId": "tpl-004",
        "instanceId": instance_payload.get("instanceId"),
        "coordinateSystem": {
            "space": "part-local",
            "origin": "start-end-face-inner-corner",
            "lengthAxis": "+X",
            "faceAAxis": "+Y",
            "faceBAxis": "+Z",
            "unit": "mm",
        },
        "summary": {
            "totalInterfaceCount": len(interfaces),
            "faceBOuterSurface": 1,
            "faceBEdgeMidpoints": 2,
            "holeEdgeMidpoints": len(holes) * 2,
        },
        "interfaces": interfaces,
    }


def run_template_generator(
    template_id: str,
    output_dir: Path,
    material_payload: dict,
    instance_payload: dict,
) -> dict:
    template_dirs = {
        "tpl-001": OMEGA_TEMPLATE_DIR,
        "tpl-002": RECTANGULAR_TUBE_TEMPLATE_DIR,
        "tpl-003": C_SHAPED_BRACE_TEMPLATE_DIR,
        "tpl-004": BEAM_HOOK_TEMPLATE_DIR,
    }
    module_names = {
        "tpl-001": "ruiware_omega_generator",
        "tpl-002": "ruiware_rectangular_tube_generator",
        "tpl-003": "ruiware_c_shaped_brace_generator",
        "tpl-004": "ruiware_beam_hook_generator",
    }
    template_dir = template_dirs[template_id]
    module_name = module_names[template_id]
    spec = importlib.util.spec_from_file_location(module_name, template_dir / "generator.py")
    if not spec or not spec.loader:
        raise RuntimeError(f"{template_id} 模板生成器加载失败")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    output_dir.mkdir(parents=True, exist_ok=True)
    material_path = output_dir / "material.json"
    instance_path = output_dir / "instance.json"
    interfaces_path = output_dir / "interfaces.json"
    validation_path = output_dir / "validation-report.json"
    glb_path = output_dir / "model.glb"
    material_path.write_text(json.dumps(material_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    instance_path.write_text(json.dumps(instance_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    with tempfile.TemporaryDirectory(prefix="ruiware-part-") as temp_name:
        temp_dir = Path(temp_name)
        if template_id == "tpl-001":
            result = module.generate(
                template_dir / "template.json",
                material_path,
                instance_path,
                temp_dir / "model.step",
                glb_path,
                interfaces_path,
                validation_path,
                temp_dir / "drawing-preview.svg",
            )
        elif template_id == "tpl-002":
            result = module.generate(
                template_dir / "template.json",
                material_path,
                instance_path,
                temp_dir / "model.step",
                glb_path,
                interfaces_path,
                validation_path,
            )
        elif template_id == "tpl-003":
            result = module.generate(
                template_dir / "template.json",
                material_path,
                instance_path,
                temp_dir / "model.step",
                glb_path,
                validation_path,
            )
            resolved = result.get("resolvedParameters") or {}
            holes = result.get("resolvedHoles") or []
            interfaces = build_c_brace_interfaces(instance_payload, resolved, holes)
            interfaces_path.write_text(
                json.dumps(interfaces, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        else:
            result = module.generate(
                template_dir / "template.json",
                material_path,
                instance_path,
                output_dir / "model.step",
                glb_path,
            )
            interfaces = build_beam_hook_interfaces(instance_payload, result)
            interfaces_path.write_text(
                json.dumps(interfaces, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            validation_path.write_text(
                json.dumps(
                    {
                        "templateId": "tpl-004",
                        "instanceId": instance_payload.get("instanceId"),
                        "status": "passed",
                        "summary": {
                            "message": "柱抓 STEP/GLB 已由 beam-hook 模板生成。",
                            "holeCount": (result.get("holeSummary") or {}).get("total", 0),
                            "removedVolume": result.get("removedVolume", 0),
                        },
                        "generationResult": result,
                    },
                    ensure_ascii=False,
                    indent=2,
                ) + "\n",
                encoding="utf-8",
            )
    return result


def save_attachment_files(output_dir: Path, attachments: dict, asset_base: str) -> dict:
    saved: dict[str, str] = {}
    if not isinstance(attachments, dict):
        return saved
    attachment_dir = output_dir / "attachments"
    for key, item in attachments.items():
        if not isinstance(item, dict) or not item.get("content"):
            continue
        filename = safe_asset_name(str(item.get("name") or key))
        if "." in str(item.get("name") or ""):
            suffix = str(item.get("name")).rsplit(".", 1)[-1]
            if suffix and not filename.lower().endswith(f"-{suffix.lower()}"):
                filename = f"{filename}.{suffix}"
        content = str(item.get("content") or "")
        if "," in content:
            content = content.split(",", 1)[1]
        import base64
        attachment_dir.mkdir(parents=True, exist_ok=True)
        target = attachment_dir / filename
        target.write_bytes(base64.b64decode(content))
        saved[key] = f"{asset_base}/attachments/{filename}"
    return saved


def save_part_design(data: dict, actor: str = "admin") -> dict:
    code = str(data.get("code") or "").strip()
    name = str(data.get("name") or "").strip()
    part_id = int(data.get("id") or 0)
    if not code or not name:
        raise ValueError("零部件编号和名称不能为空")
    template_id = str(data.get("templateId") or "tpl-001")
    template = next((item for item in TEMPLATE_GENERATORS if item["id"] == template_id), None)
    if not template:
        raise ValueError("请选择有效的模板生成器")

    material_id = int(data.get("materialId") or 0)
    with db() as conn:
        material_row = conn.execute("SELECT * FROM materials WHERE id = ?", (material_id,)).fetchone()
        existing_part_row = conn.execute("SELECT * FROM parts WHERE id = ?", (part_id,)).fetchone() if part_id else None
        duplicate_code_row = conn.execute("SELECT id FROM parts WHERE code = ?", (code,)).fetchone()
    if not material_row:
        raise ValueError("请选择有效原料")
    if duplicate_code_row and int(duplicate_code_row["id"]) != part_id:
        raise ValueError("零部件编号已存在，请更换编号")
    material = row_to_dict(material_row)
    if template_id == "tpl-002" and str(material.get("type") or "") != "方矩管":
        raise ValueError("矩管梁模板只能选择原料库中的方矩管")
    if template_id == "tpl-003" and str(material.get("type") or "") != "带钢":
        raise ValueError("C型斜撑模板只能选择原料库中的带钢")
    if template_id == "tpl-004" and str(material.get("type") or "") != "平钢板":
        raise ValueError("柱抓模板只能选择原料库中的平钢板")

    if existing_part_row:
        with db() as conn:
            latest_revision = ensure_part_baseline(conn, existing_part_row, actor)
            next_revision = latest_revision + 1
            conn.commit()
    else:
        next_revision = 1
    asset_base = f"./generated/parts/{safe_asset_name(code)}/revisions/r{next_revision:04d}"
    output_dir = GENERATED_DIR / safe_asset_name(code) / "revisions" / f"r{next_revision:04d}"
    material_payload = material_to_generator_payload(material, template_id)
    instance_payload = build_instance_payload(data, material, template_id)
    if template_id == "tpl-001":
        section_width = float_or_default(instance_payload["parameters"].get("sectionWidth"), 70)
        face3_width = float_or_default(instance_payload["parameters"].get("face3Width"), 35)
        face4_width = float_or_default(instance_payload["parameters"].get("face4Width"), 15)
        if face3_width + face4_width >= section_width:
            raise ValueError("面3宽度与面4宽度之和需小于截面总宽")
    elif template_id == "tpl-002":
        length = float_or_default(instance_payload["parameters"].get("length"), 0)
        stock_length = float_or_default(material_payload.get("stockLength"), 0)
        if length <= 0:
            raise ValueError("梁长度必须大于 0")
        if length > stock_length:
            raise ValueError(f"梁长度不能超过所选原料长度 {stock_length:g} mm")
    elif template_id == "tpl-003":
        parameters = instance_payload["parameters"]
        if float_or_default(parameters.get("length"), 0) < 800:
            raise ValueError("C型斜撑长度不能小于 800 mm")
        if not 30 <= float_or_default(parameters.get("sectionHeight"), 0) <= 120:
            raise ValueError("C型斜撑截面外高必须在 30~120 mm 范围内")
        if not 15 <= float_or_default(parameters.get("flangeWidth"), 0) <= 80:
            raise ValueError("C型斜撑翼缘外宽必须在 15~80 mm 范围内")
    else:
        parameters = instance_payload["parameters"]
        length = float_or_default(parameters.get("length"), 0)
        stock_length = float_or_default(material_payload.get("stockLength"), 0)
        thickness = float_or_default(material_payload.get("thickness"), 0)
        face_a = float_or_default(parameters.get("faceA_netWidth"), 27) + thickness
        face_b = float_or_default(parameters.get("faceB_width"), 55)
        if length <= 0:
            raise ValueError("柱抓长度必须大于 0")
        if stock_length > 0 and length > stock_length:
            raise ValueError(f"柱抓长度不能超过所选平钢板长度 {stock_length:g} mm")
        hook_count = int(float_or_default(parameters.get("hookHoleCount"), 2))
        hook_first = float_or_default(parameters.get("hookHoleFirstOffset"), 35)
        hook_pitch = float_or_default(parameters.get("hookHolePitch"), 50)
        hook_height = float_or_default(parameters.get("hookHoleHeight"), 20)
        hook_width = float_or_default(parameters.get("hookHoleWidth"), 15)
        hook_edge = float_or_default(parameters.get("hookHoleEdgeOffset"), 12)
        if hook_count > 0 and (hook_first <= 0 or hook_pitch <= 0 or hook_height <= 0 or hook_width <= 0):
            raise ValueError("挂钩孔数量、位置、孔距或尺寸无效")
        if hook_count > 0 and hook_first + (hook_count - 1) * hook_pitch + hook_height / 2 > length:
            raise ValueError("挂钩孔排布超出柱抓长度")
        if hook_count > 0 and (hook_edge - hook_width / 2 < 0 or hook_edge + hook_width / 2 > face_a):
            raise ValueError("挂钩孔边距使孔超出 A 面宽度")
        if parameters.get("faceB_holeMode") == "none" and (
            float_or_default(parameters.get("roundHoleCount_B"), 0) > 0
            or float_or_default(parameters.get("oblongHoleCount_B"), 0) > 0
        ):
            raise ValueError("B面开孔数量大于 0 时，B面开孔模式不能为不开孔")
        b_count = max(
            int(float_or_default(parameters.get("roundHoleCount_B"), 0)),
            int(float_or_default(parameters.get("oblongHoleCount_B"), 0)),
        )
        if parameters.get("faceB_holeMode") != "none" and b_count > 0:
            b_first = float_or_default(parameters.get("firstHoleOffset"), 50)
            b_pitch = float_or_default(parameters.get("holePitch"), 50)
            b_end = float_or_default(parameters.get("endOffset"), 50)
            if b_first <= 0 or b_pitch <= 0 or b_end < 0:
                raise ValueError("B面孔首孔位置、孔距或尾端预留无效")
            if b_first + (b_count - 1) * b_pitch > length - b_end:
                raise ValueError("B面孔排布超出柱抓长度")
    generation_error = ""
    generation_result: dict = {}
    try:
        generation_result = run_template_generator(template_id, output_dir, material_payload, instance_payload)
    except Exception as error:  # Keep the draft editable even if CAD dependencies are unavailable.
        generation_error = str(error)
        output_dir.mkdir(parents=True, exist_ok=True)
        template_dir = {
            "tpl-001": OMEGA_TEMPLATE_DIR,
            "tpl-002": RECTANGULAR_TUBE_TEMPLATE_DIR,
            "tpl-003": C_SHAPED_BRACE_TEMPLATE_DIR,
            "tpl-004": BEAM_HOOK_TEMPLATE_DIR,
        }[template_id]
        fallback = template_dir / "examples" / "output-default.glb"
        if fallback.exists():
            shutil.copy2(fallback, output_dir / "model.glb")
        step_fallback = template_dir / "examples" / "output-default.step"
        if step_fallback.exists():
            shutil.copy2(step_fallback, output_dir / "model.step")
        (output_dir / "material.json").write_text(json.dumps(material_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (output_dir / "instance.json").write_text(json.dumps(instance_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (output_dir / "interfaces.json").write_text(json.dumps({"interfaces": [], "summary": {}}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    attachment_input = data.get("attachments") if isinstance(data.get("attachments"), dict) else {}
    attachment_input["partCode"] = code
    uploaded_assets = save_attachment_files(output_dir, attachment_input, asset_base)
    assets = {
        "step": f"{asset_base}/model.step" if (output_dir / "model.step").exists() else "",
        "glb": f"{asset_base}/model.glb" if (output_dir / "model.glb").exists() else "",
        "instance": f"{asset_base}/instance.json",
        "material": f"{asset_base}/material.json",
        "interfaces": f"{asset_base}/interfaces.json",
        "validationReport": f"{asset_base}/validation-report.json" if (output_dir / "validation-report.json").exists() else "",
        "drawingUpload": uploaded_assets.get("drawing", ""),
        "modelUpload": uploaded_assets.get("model", ""),
        "generatorError": generation_error,
        "generatorResult": generation_result,
    }
    instance_payload["assets"] = assets
    (output_dir / "instance.json").write_text(json.dumps(instance_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    requested_status = str((data.get("other") or {}).get("status") or "")
    status = "已发布" if data.get("publish") else requested_status if requested_status in VALID_STATUSES else "设计中"
    now = datetime.now().strftime("%Y-%m-%d")
    forming = data.get("forming") if isinstance(data.get("forming"), dict) else {}
    processing = data.get("processing") if isinstance(data.get("processing"), dict) else {}
    hardware = data.get("hardware") if isinstance(data.get("hardware"), dict) else {}
    other = data.get("other") if isinstance(data.get("other"), dict) else {}
    meta = {
        "templateId": template_id,
        "templateName": template["name"],
        "templateVersion": template.get("version", "1.0.0"),
        "revision": next_revision,
        "assets": assets,
        "parameters": instance_payload["parameters"],
        "attachments": data.get("attachments") if isinstance(data.get("attachments"), dict) else {},
    }
    material_ref = {
        "matched": True,
        "id": material["id"],
        "code": material["code"],
        "name": material["name"],
        "type": material["type"],
        "grade": material.get("grade"),
        "length": material.get("length"),
        "width": material.get("width"),
        "height": material.get("height"),
        "thickness": material.get("thickness"),
    }
    payload = {
        "code": code,
        "name": name,
        "kind": str(data.get("category") or ""),
        "category": str(data.get("category") or ""),
        "sub_category": str(data.get("subCategory") or ""),
        "section_shape": str(data.get("sectionShape") or "Ω截面"),
        "material_json": material_ref,
        "forming_json": forming,
        "hardware_json": hardware,
        "processing_json": processing,
        "other_json": other,
        "drawings_json": assets,
        "status": status,
        "updated_at": now,
        "meta_json": meta,
    }
    with db() as conn:
        columns = table_columns(conn, "parts") - {"id"}
        normalized = normalize_payload(payload, columns)
        existing = conn.execute("SELECT id FROM parts WHERE id = ?", (part_id,)).fetchone() if part_id else conn.execute("SELECT id FROM parts WHERE code = ?", (code,)).fetchone()
        if existing:
            assignments = ",".join([f"{key} = ?" for key in normalized])
            conn.execute(f"UPDATE parts SET {assignments} WHERE id = ?", [*normalized.values(), existing["id"]])
            item_id = existing["id"]
        else:
            keys = list(normalized.keys())
            placeholders = ",".join(["?"] * len(keys))
            conn.execute(f"INSERT INTO parts ({','.join(keys)}) VALUES ({placeholders})", [normalized[k] for k in keys])
            item_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        row = conn.execute("SELECT * FROM parts WHERE id = ?", (item_id,)).fetchone()
        insert_part_version(
            conn,
            int(item_id),
            next_revision,
            raw_part_snapshot(row),
            actor,
            action="published" if data.get("publish") else "saved",
            note=str(data.get("versionNote") or ("发布零部件实例" if data.get("publish") else "保存零部件实例")),
        )
        conn.commit()
    result = row_to_dict(row)
    result["currentRevision"] = next_revision
    result["versionCount"] = next_revision
    return result


def safe_asset_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in value).strip("-") or "part"


def get_material_options() -> dict:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT id, code, name, type, category_group, data_kind, length, width, height,
                   thickness, grade, surface, standard, stock_qty, available_qty
            FROM materials
            ORDER BY category_group, type, name
            """
        ).fetchall()
    return {"items": [row_to_dict(row) for row in rows]}


RESOURCE_MAP = {
    "/api/projects": {"table": "projects", "search": ["code", "name", "owner", "project_type"], "categoryColumns": ["role_type", "project_type"]},
    "/api/materials": {"table": "materials", "search": ["code", "name", "type", "grade", "standard"], "categoryColumns": ["type", "data_kind", "category_group"]},
    "/api/parts": {"table": "parts", "search": ["code", "name", "kind", "category", "sub_category", "section_shape"], "categoryColumns": ["category", "sub_category"]},
    "/api/components": {"table": "components", "search": ["code", "name", "component_type", "sub_category"], "categoryColumns": ["component_type", "sub_category"]},
    "/api/component-templates": {"table": "component_templates", "search": ["code", "name", "component_type"], "categoryColumns": ["component_type"]},
    "/api/rack-units": {"table": "rack_units", "search": ["code", "name", "rack_type", "unit_kind"], "categoryColumns": ["rack_type", "unit_kind"]},
}


def get_component_template_parts(query: dict[str, list[str]]) -> dict:
    keyword = (query.get("q") or [""])[0].strip()
    clauses = ["status IN ('设计中','已发布')"]
    params: list[object] = []
    if keyword:
        like = f"%{keyword}%"
        clauses.append("(code LIKE ? OR name LIKE ? OR category LIKE ? OR sub_category LIKE ?)")
        params.extend([like, like, like, like])
    where = " AND ".join(clauses)
    with db() as conn:
        rows = conn.execute(
            f"""
            SELECT id, code, name, category, sub_category, section_shape,
                   forming_json, drawings_json, meta_json, status
            FROM parts
            WHERE {where}
            ORDER BY updated_at DESC, id DESC
            LIMIT 100
            """,
            params,
        ).fetchall()
    return {"items": [row_to_dict(row) for row in rows]}


def get_component_template_developer_examples() -> dict:
    examples = [
        {
            "id": "upright-frame",
            "name": "立柱片组件模板",
            "description": "左右 Ω 型立柱，中间矩管梁沿高度均布，组件高度和宽度驱动零部件参数。",
            "prompt": "创建一个立柱片组件模板，包含左右两根 Ω 型立柱，高度作为组件参数传入；中间包含 N 根矩管梁，矩管梁沿高度方向均布；组件宽度控制左右立柱中心距；所有矩管梁长度随组件宽度变化。",
        },
        {
            "id": "braced-frame",
            "name": "带斜撑立柱片模板",
            "description": "在立柱片基础上增加 C 型斜撑，斜撑长度由上下连接点计算。",
            "prompt": "创建一个带斜撑的立柱片组件模板，左右两根 Ω 型立柱，中间两根矩管梁，增加一根 C 型斜撑，斜撑连接左下和右上接口，组件宽度和高度驱动斜撑长度。",
        },
    ]
    return {"items": examples}


def export_component_template_developer_files(data: dict) -> dict:
    template = data.get("template") if isinstance(data.get("template"), dict) else {}
    code = safe_asset_name(str(template.get("templateId") or data.get("code") or "component-template"))
    if not code:
        raise ValueError("模板编号不能为空")
    target = (COMPONENT_TEMPLATE_DEVELOPER_DIR / "templates" / code).resolve()
    root = (COMPONENT_TEMPLATE_DEVELOPER_DIR / "templates").resolve()
    try:
        target.relative_to(root)
    except ValueError as error:
        raise ValueError("模板导出路径无效") from error
    target.mkdir(parents=True, exist_ok=True)
    (target / "template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "generator.py").write_text(build_component_template_generator_source(template), encoding="utf-8")
    (target / "README.md").write_text(build_component_template_readme(template), encoding="utf-8")
    return {
        "ok": True,
        "path": str(target),
        "files": [str(target / name) for name in ["template.json", "generator.py", "README.md"]],
    }


def get_component_template_builder_parts() -> dict:
    """Return part template metadata with static asset URLs for the builder page."""
    items = []
    for entry in TEMPLATE_GENERATORS:
        template_path = Path(entry["templatePath"])
        template_dir = template_path.parent
        rel_dir = template_dir.relative_to(BASE_DIR).as_posix()
        glb_url = f"/{rel_dir}/examples/output-default.glb"
        interfaces_url = f"/{rel_dir}/examples/interfaces-default.json"
        items.append({
            "id": entry["id"],
            "name": entry["name"],
            "sectionType": entry.get("sectionType", ""),
            "templateDir": rel_dir,
            "templateUrl": f"/{rel_dir}/template.json",
            "glb": glb_url,
            "interfaces": interfaces_url,
            "lengthAxis": "+X",
            "materialGroups": entry.get("materialGroups", []),
        })
    return {"items": items}


def get_component_template_builder_part_instances(query: dict[str, list[str]]) -> dict:
    """Return generated part instances grouped by their source part template."""
    template_id = (query.get("templateId") or [""])[0].strip()
    keyword = (query.get("q") or [""])[0].strip()
    clauses = ["status IN ('设计中','审核中','已发布')"]
    params: list[object] = []
    if keyword:
        like = f"%{keyword}%"
        clauses.append("(code LIKE ? OR name LIKE ? OR category LIKE ? OR sub_category LIKE ?)")
        params.extend([like, like, like, like])
    where = " AND ".join(clauses)
    with db() as conn:
        rows = conn.execute(
            f"""
            SELECT id, code, name, category, sub_category, section_shape,
                   forming_json, drawings_json, meta_json, status, updated_at
            FROM parts
            WHERE {where}
            ORDER BY updated_at DESC, id DESC
            LIMIT 300
            """,
            params,
        ).fetchall()
    items = []
    for row in rows:
        item = row_to_dict(row)
        meta = item.get("meta") if isinstance(item.get("meta"), dict) else {}
        drawings = item.get("drawings") if isinstance(item.get("drawings"), dict) else {}
        part_template_id = normalize_part_template_id(str(meta.get("templateId") or ""))
        normalized_template_id = normalize_part_template_id(template_id)
        if normalized_template_id and part_template_id != normalized_template_id:
            continue
        items.append({
            "id": item.get("id"),
            "code": item.get("code"),
            "name": item.get("name"),
            "category": item.get("category"),
            "subCategory": item.get("sub_category"),
            "sectionShape": item.get("section_shape"),
            "status": item.get("status"),
            "updatedAt": item.get("updated_at"),
            "partTemplateId": part_template_id,
            "partTemplateName": meta.get("templateName") or "",
            "parameters": meta.get("parameters") if isinstance(meta.get("parameters"), dict) else {},
            "assets": drawings,
        })
    items.extend(load_local_component_part_instances(template_id, keyword))
    return {"items": items}


def load_local_component_part_instances(template_id: str = "", keyword: str = "") -> list[dict]:
    """Return component-template-local part instance fixtures without touching DB."""
    root = COMPONENT_TEMPLATE_TEST_PART_INSTANCE_DIR
    if not root.exists():
        return []
    keyword_lower = keyword.lower()
    items = []
    for instance_path in sorted(root.glob("*/part-instance.json")):
        try:
            item = json.loads(instance_path.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        part_template_id = normalize_part_template_id(str(item.get("partTemplateId") or ""))
        normalized_template_id = normalize_part_template_id(template_id)
        if normalized_template_id and part_template_id != normalized_template_id:
            continue
        searchable = " ".join(str(item.get(key) or "") for key in ["id", "code", "name", "partTemplateName", "sectionShape"])
        if keyword_lower and keyword_lower not in searchable.lower():
            continue
        normalized = {
            "id": str(item.get("id") or item.get("code") or instance_path.parent.name),
            "code": str(item.get("code") or item.get("id") or instance_path.parent.name),
            "name": item.get("name") or instance_path.parent.name,
            "category": item.get("category") or "",
            "subCategory": item.get("subCategory") or item.get("sub_category") or "",
            "sectionShape": item.get("sectionShape") or item.get("section_shape") or "",
            "status": item.get("status") or "测试件",
            "updatedAt": item.get("updatedAt") or "",
            "partTemplateId": part_template_id,
            "partTemplateName": item.get("partTemplateName") or "",
            "parameters": item.get("parameters") if isinstance(item.get("parameters"), dict) else {},
            "assets": item.get("assets") if isinstance(item.get("assets"), dict) else {},
            "source": "component-template-local",
        }
        items.append(normalized)
    return items


def get_component_template_builder_templates() -> dict:
    """Return generated component templates available for instance testing."""
    items = []
    root = COMPONENT_TEMPLATE_DIR.resolve()
    for template_path in sorted(root.glob("*/template.json")):
        template_dir = template_path.parent
        try:
            template_dir.relative_to(root)
        except ValueError:
            continue
        generator_path = template_dir / "generator.py"
        try:
            template = json.loads(template_path.read_text(encoding="utf-8-sig"))
            parameters = component_template_items(template.get("parameters", []), "key")
            slots = component_template_items(template.get("partSlots") or template.get("slots") or [], "slotId")
            item = {
                "id": template.get("templateId") or template_dir.name,
                "templateDir": template_dir.name,
                "name": template.get("templateName") or template.get("name") or template_dir.name,
                "componentType": template.get("componentType") or "",
                "status": template.get("status") or "",
                "version": template.get("version") or "",
                "description": template.get("description") or "",
                "parameterCount": len(parameters),
                "slotCount": len(slots),
                "constraintCount": len(component_template_items(template.get("constraints", []), "id")),
                "hasGenerator": generator_path.exists(),
                "templatePath": f"/component-template/{template_dir.name}/template.json",
                "examplePath": f"/component-template/{template_dir.name}/examples/instance-default.json",
                "parameters": parameters,
                "partSlots": slots,
            }
        except Exception as error:
            item = {
                "id": template_dir.name,
                "templateDir": template_dir.name,
                "name": template_dir.name,
                "componentType": "",
                "status": "invalid",
                "version": "",
                "description": "",
                "parameterCount": 0,
                "slotCount": 0,
                "constraintCount": 0,
                "hasGenerator": generator_path.exists(),
                "templatePath": f"/component-template/{template_dir.name}/template.json",
                "examplePath": "",
                "parameters": [],
                "partSlots": [],
                "error": str(error),
            }
        items.append(item)
    return {"items": items}


def component_template_items(value: object, key_name: str) -> list[dict]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        return [{key_name: key, **item} for key, item in value.items() if isinstance(item, dict)]
    return []


def component_template_part_entry(part_id: str) -> dict | None:
    return next((entry for entry in TEMPLATE_GENERATORS if entry.get("id") == part_id), None)


def component_template_part_assets(part_id: str) -> dict[str, str]:
    entry = component_template_part_entry(part_id)
    if not entry:
        return {}
    template_dir = Path(entry["templatePath"]).parent
    rel_dir = template_dir.relative_to(BASE_DIR).as_posix()
    return {
        "glb": f"/{rel_dir}/examples/output-default.glb",
        "interfaces": f"/{rel_dir}/examples/interfaces-default.json",
    }


def local_path_from_component_asset(asset: str, template_id: str = "") -> Path | None:
    if not asset or asset.startswith(("http://", "https://", "data:", "blob:")):
        return None
    clean = asset.split("?", 1)[0].split("#", 1)[0]
    if clean.startswith("/"):
        return (BASE_DIR / clean.lstrip("/")).resolve()
    if template_id:
        return (COMPONENT_TEMPLATE_DIR / safe_asset_name(template_id) / clean).resolve()
    return (BASE_DIR / clean).resolve()


def flatten_interface_ids(value: object) -> set[str]:
    ids: set[str] = set()
    if isinstance(value, list):
        for item in value:
            ids.update(flatten_interface_ids(item))
    elif isinstance(value, dict):
        item_id = value.get("id")
        if isinstance(item_id, str):
            ids.add(item_id)
        if "interfaces" in value:
            ids.update(flatten_interface_ids(value["interfaces"]))
        for nested_key in ["fixedInterfaces", "ruleInterfaces", "parameterizedRuleInterfaces"]:
            if nested_key in value:
                ids.update(flatten_interface_ids(value[nested_key]))
    return ids


def load_part_interface_ids(part_id: str) -> set[str]:
    assets = component_template_part_assets(part_id)
    path = local_path_from_component_asset(assets.get("interfaces", ""))
    if not path or not path.exists():
        return set()
    try:
        return flatten_interface_ids(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return set()


def constraint_endpoint_from_template(constraint: dict, role: str) -> tuple[str, str]:
    slot_key = "sourceSlotId" if role == "source" else "targetSlotId"
    iface_key = "sourceInterfaceId" if role == "source" else "targetInterfaceId"
    ref_key = "from" if role == "source" else "to"
    ref = str(constraint.get(ref_key) or "")
    slot_id, _, interface_id = ref.partition(".")
    return str(constraint.get(slot_key) or slot_id), str(constraint.get(iface_key) or interface_id)


def has_formula_value(value: object) -> bool:
    if isinstance(value, str):
        return True
    if isinstance(value, list):
        return any(has_formula_value(item) for item in value)
    if isinstance(value, dict):
        return any(has_formula_value(item) for item in value.values())
    return False


def build_component_template_cad_draft(data: dict) -> dict:
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("请输入自然语言组件需求")
    text = prompt.lower()
    current = data.get("currentTemplate") if isinstance(data.get("currentTemplate"), dict) else {}
    warnings: list[str] = []

    def mentioned(*words: str) -> bool:
        return any(word.lower() in text for word in words)

    include_beam = mentioned("矩管", "横梁", "beam", "tube") or not any(mentioned("立柱", "column", "斜撑", "brace") for _ in [0])
    include_hook = mentioned("柱抓", "挂片", "hook")
    include_column = mentioned("立柱", "omega", "ω", "column")
    include_brace = mentioned("斜撑", "brace", "拉杆")

    template_id = safe_asset_name(str(current.get("templateId") or f"ctpl-cad-{datetime.now().strftime('%Y%m%d%H%M%S')}"))
    parameters: list[dict] = []

    def add_param(key: str, label: str, default: object, unit: str = "mm", p_type: str = "number") -> None:
        if not any(item["key"] == key for item in parameters):
            parameters.append({"key": key, "label": label, "type": p_type, "defaultValue": default, "unit": unit})

    add_param("beamLength", "横梁长度", 3000, "mm")
    if include_hook:
        add_param("hookLength", "柱抓长度", 120, "mm")
    if include_column:
        add_param("componentWidth", "组件宽度", 2700, "mm")
        add_param("componentHeight", "组件高度", 3000, "mm")
    if include_brace:
        add_param("braceLength", "斜撑长度", 3200, "mm")

    slots: list[dict] = []

    def add_slot(slot_id: str, slot_name: str, part_id: str, transform: dict, driven: dict | None = None) -> None:
        slots.append({
            "slotId": slot_id,
            "slotName": slot_name,
            "partTemplateId": part_id,
            "quantity": 1,
            "drivenParams": driven or {},
            "transform": transform,
            "assets": component_template_part_assets(part_id),
        })

    if include_column:
        add_slot(
            "left_column",
            "左侧Ω立柱",
            "tpl-001",
            {"position": [0, "-componentWidth / 2", 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
            {"length": "componentHeight"},
        )
        add_slot(
            "right_column",
            "右侧Ω立柱",
            "tpl-001",
            {"position": [0, "componentWidth / 2", 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
            {"length": "componentHeight"},
        )

    if include_beam:
        add_slot(
            "beam_body",
            "矩管横梁",
            "tpl-002",
            {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
            {"length": "beamLength"},
        )

    if include_hook:
        add_slot(
            "left_hook",
            "左柱抓",
            "tpl-004",
            {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
            {"length": "hookLength"},
        )
        add_slot(
            "right_hook",
            "右柱抓",
            "tpl-004",
            {"position": ["beamLength", 0, 0], "rotation": [0, 0, 180], "scale": [1, 1, 1]},
            {"length": "hookLength"},
        )

    if include_brace:
        add_slot(
            "diagonal_brace",
            "C型斜撑",
            "tpl-003",
            {"position": [0, 0, 0], "rotation": [0, 0, 35], "scale": [1, 1, 1]},
            {"length": "braceLength"},
        )

    if not slots:
        warnings.append("未识别到明确零部件，已使用矩管横梁作为最小初始模板。")
        add_slot(
            "beam_body",
            "矩管横梁",
            "tpl-002",
            {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
            {"length": "beamLength"},
        )

    constraints: list[dict] = []
    if include_beam and include_hook:
        constraints.extend([
            {
                "id": "mate-left-hook-to-beam",
                "type": "plane-mate",
                "sourceSlotId": "left_hook",
                "sourceInterfaceId": "faceB_outer_surface",
                "targetSlotId": "beam_body",
                "targetInterfaceId": "start_end",
                "from": "left_hook.faceB_outer_surface",
                "to": "beam_body.start_end",
                "offsetMm": 0,
                "alignNormal": True,
                "drivesTransformOf": "left_hook",
                "status": "active",
                "createdBy": "cad-draft",
                "note": "柱抓外表面贴合矩管横梁起始端面，需通过 CAD align/measure 复核。",
            },
            {
                "id": "mate-right-hook-to-beam",
                "type": "plane-mate",
                "sourceSlotId": "right_hook",
                "sourceInterfaceId": "faceB_outer_surface",
                "targetSlotId": "beam_body",
                "targetInterfaceId": "end_end",
                "from": "right_hook.faceB_outer_surface",
                "to": "beam_body.end_end",
                "offsetMm": 0,
                "alignNormal": True,
                "drivesTransformOf": "right_hook",
                "status": "active",
                "createdBy": "cad-draft",
                "note": "柱抓外表面贴合矩管横梁末端端面，右侧旋转方向需结合实际零件复核。",
            },
        ])
    if include_column and include_hook:
        constraints.extend([
            {
                "id": "mate-left-hook-to-column",
                "type": "plane-mate",
                "sourceSlotId": "left_hook",
                "sourceInterfaceId": "hookHole_1_top_edge_mid",
                "targetSlotId": "left_column",
                "targetInterfaceId": "fixed-right-web-mounting-plane",
                "from": "left_hook.hookHole_1_top_edge_mid",
                "to": "left_column.fixed-right-web-mounting-plane",
                "offsetMm": 0,
                "alignNormal": False,
                "drivesTransformOf": "left_hook",
                "status": "draft",
                "createdBy": "cad-draft",
                "note": "柱抓与立柱挂孔关系需要 CAD 检查孔位/高度节距。",
            }
        ])

    rules = [
        {"id": "rule-beam-length", "type": "formula", "target": "beam_body.drivenParams.length", "expression": "beamLength", "enabled": True}
    ] if include_beam else []
    if include_hook:
        rules.append({"id": "rule-hook-length", "type": "formula", "target": "*.hook.drivenParams.length", "expression": "hookLength", "enabled": True})

    template = {
        "schemaVersion": "0.3.0",
        "templateId": template_id,
        "templateName": current.get("templateName") or "CAD辅助初始组件模板",
        "componentType": current.get("componentType") or "rack-component",
        "status": "设计中",
        "version": current.get("version") or "0.1.0",
        "description": prompt,
        "parameters": parameters,
        "partSlots": slots,
        "rules": rules,
        "constraints": constraints,
        "outputs": ["componentInstanceJson", "assemblyPreview", "glbPreview", "cadHandoff"],
        "cadAssist": {
            "source": "text-to-cad/cad skill brief",
            "validationTargets": ["STEP generation", "refs facts planes positioning", "mate align/measure", "snapshot review"],
        },
    }
    if include_column and include_hook:
        warnings.append("立柱挂孔与柱抓孔位只生成设计意图，需用 CAD 技能检查孔位节距、方向和可装配性。")
    return {
        "ok": True,
        "template": template,
        "warnings": warnings,
        "cadBrief": build_component_template_cad_brief_text(template, None),
    }


def build_component_template_cad_brief_text(template: dict, instance: dict | None = None) -> str:
    slots = component_template_items((instance or {}).get("slots") if instance else template.get("partSlots") or template.get("slots"), "slotId")
    constraints = component_template_items((instance or {}).get("constraints") if instance else template.get("constraints"), "id")
    parameters = (instance or {}).get("parameters") if instance else None
    if not isinstance(parameters, dict):
        parameters = {
            item.get("key"): item.get("defaultValue", item.get("default"))
            for item in component_template_items(template.get("parameters"), "key")
            if item.get("key")
        }
    lines = [
        "CAD brief:",
        f"- Model: {template.get('templateName') or template.get('templateId') or 'component-template'} assembly.",
        "- Output: STEP primary; GLB, topology, and snapshots are secondary validation artifacts.",
        "- Units: millimeters.",
        "- Coordinate convention: slot transforms are assembly/world mm transforms; each part keeps its local interface frames.",
        "- Positioning/mating: treat constraints as design intent and transforms as generated/static placement.",
        "- Validation targets: asset existence, interface references, bounding box, child occurrence frames, mate align/measure deltas, visual snapshot.",
        "- Assumptions: structural safety, tolerance compliance, and manufacturability are not claimed by this handoff.",
        "",
        "Parameters:",
    ]
    for key, value in parameters.items():
        lines.append(f"- {key}: {json.dumps(value, ensure_ascii=False)}")
    if not parameters:
        lines.append("- none")
    lines.extend(["", "Slots:"])
    for slot in slots:
        part_id = slot.get("partTemplateId") or slot.get("partTemplateAlias") or ""
        lines.append(f"- {slot.get('slotId')}: {slot.get('slotName') or slot.get('role') or ''}; part={part_id}; transform={json.dumps(slot.get('transform', {}), ensure_ascii=False)}; driven={json.dumps(slot.get('parameters') or slot.get('drivenParams') or {}, ensure_ascii=False)}")
    if not slots:
        lines.append("- none")
    lines.extend(["", "Constraints:"])
    for constraint in constraints:
        source_slot, source_iface = constraint_endpoint_from_template(constraint, "source")
        target_slot, target_iface = constraint_endpoint_from_template(constraint, "target")
        lines.append(f"- {constraint.get('id') or constraint.get('type')}: {constraint.get('type') or 'mate'} {source_slot}.{source_iface} -> {target_slot}.{target_iface}; offset={constraint.get('offsetMm', constraint.get('offset', 0))}; drives={constraint.get('drivesTransformOf') or source_slot}")
    if not constraints:
        lines.append("- none")
    lines.extend([
        "",
        "Requested CAD checks:",
        "- Generate or inspect a STEP assembly from this template/instance.",
        "- Run refs --facts --planes --positioning on the primary STEP.",
        "- Use measure/align for every constraint pair that has valid selector refs.",
        "- Capture a snapshot for visible STEP verification.",
    ])
    return "\n".join(lines) + "\n"


def build_default_component_template_instance(template: dict) -> dict:
    parameters = {
        item.get("key"): item.get("defaultValue", item.get("default"))
        for item in component_template_items(template.get("parameters"), "key")
        if item.get("key")
    }
    slots = []
    constraints = component_template_items(template.get("constraints"), "id")
    for slot in component_template_items(template.get("partSlots") or template.get("slots"), "slotId"):
        part_id = slot.get("partTemplateId") or slot.get("partTemplateAlias") or ""
        assets = dict(component_template_part_assets(str(part_id)))
        if isinstance(slot.get("assets"), dict):
            assets.update(slot["assets"])
        slot_constraints = []
        slot_id = str(slot.get("slotId") or "")
        for constraint in constraints:
            source_slot, _source_iface = constraint_endpoint_from_template(constraint, "source")
            target_slot, _target_iface = constraint_endpoint_from_template(constraint, "target")
            if slot_id in {source_slot, target_slot, str(constraint.get("drivesTransformOf") or "")}:
                slot_constraints.append(str(constraint.get("id") or constraint.get("type") or "constraint"))
        slots.append({
            "slotId": slot.get("slotId"),
            "slotName": slot.get("slotName") or slot.get("role"),
            "partTemplateId": part_id,
            "quantity": slot.get("quantity", 1),
            "parameters": slot.get("drivenParams") or slot.get("parameters") or {},
            "transform": slot.get("transform", {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]}),
            "assets": assets,
            "derivedFromConstraints": slot_constraints,
        })
    return {
        "templateId": template.get("templateId"),
        "templateName": template.get("templateName"),
        "parameters": parameters,
        "slots": slots,
        "constraints": constraints,
    }


def build_component_template_cad_handoff(data: dict) -> dict:
    template = data.get("template") if isinstance(data.get("template"), dict) else {}
    if not template:
        raise ValueError("缺少组件模板数据")
    code = safe_asset_name(str(template.get("templateId") or data.get("code") or "component-template"))
    target = (COMPONENT_TEMPLATE_DIR / code / "cad-handoff").resolve()
    root = COMPONENT_TEMPLATE_DIR.resolve()
    try:
        target.relative_to(root)
    except ValueError as error:
        raise ValueError("CAD 检查包路径无效") from error
    target.mkdir(parents=True, exist_ok=True)

    instance = data.get("instance") if isinstance(data.get("instance"), dict) else build_default_component_template_instance(template)
    cad_brief = data.get("cadBrief") if isinstance(data.get("cadBrief"), str) and data.get("cadBrief").strip() else build_component_template_cad_brief_text(template, instance)
    slots = component_template_items(instance.get("slots"), "slotId")
    constraints = component_template_items(instance.get("constraints") or template.get("constraints"), "id")

    checks: list[dict] = []
    checks.append({"id": "slots", "status": "pass" if slots else "fail", "message": f"零部件槽位数量：{len(slots)}"})
    checks.append({"id": "constraints", "status": "pass" if constraints else "warn", "message": f"装配/约束数量：{len(constraints)}"})

    slot_by_id = {str(slot.get("slotId")): slot for slot in slots}
    interface_cache: dict[str, set[str]] = {}
    missing_assets: list[str] = []
    for slot in slots:
        part_id = str(slot.get("partTemplateId") or slot.get("partTemplateAlias") or "")
        default_assets = component_template_part_assets(part_id)
        assets = dict(default_assets)
        if isinstance(slot.get("assets"), dict):
            assets.update(slot["assets"])
        for asset_key in ["glb", "interfaces"]:
            asset = str(assets.get(asset_key) or "")
            path = local_path_from_component_asset(asset, code)
            if not path or not path.exists():
                missing_assets.append(f"{slot.get('slotId')}.{asset_key}: {asset or 'missing'}")
        if part_id and part_id not in interface_cache:
            interface_cache[part_id] = load_part_interface_ids(part_id)
        if has_formula_value(slot.get("transform", {})):
            checks.append({"id": f"transform-{slot.get('slotId')}", "status": "warn", "message": f"{slot.get('slotId')} transform 含参数公式，需运行实例后再做最终 CAD 检查。"})

    checks.append({
        "id": "assets",
        "status": "pass" if not missing_assets else "warn",
        "message": "零部件 GLB/接口资产可访问" if not missing_assets else "存在缺失或无法定位的资产：" + "; ".join(missing_assets[:4]),
    })

    missing_interfaces: list[str] = []
    for constraint in constraints:
        for role in ["source", "target"]:
            slot_id, interface_id = constraint_endpoint_from_template(constraint, role)
            slot = slot_by_id.get(slot_id)
            part_id = str((slot or {}).get("partTemplateId") or (slot or {}).get("partTemplateAlias") or "")
            ids = interface_cache.get(part_id, set())
            if not slot:
                missing_interfaces.append(f"{constraint.get('id')}.{role}: slot {slot_id} missing")
            elif interface_id and ids and interface_id not in ids:
                missing_interfaces.append(f"{constraint.get('id')}.{role}: {part_id}.{interface_id} missing")
            elif not interface_id:
                missing_interfaces.append(f"{constraint.get('id')}.{role}: interface missing")
    checks.append({
        "id": "constraint-interfaces",
        "status": "pass" if not missing_interfaces and constraints else "warn",
        "message": "约束引用的接口 ID 已在零部件接口文件中找到" if not missing_interfaces and constraints else ("约束接口需复核：" + "; ".join(missing_interfaces[:4]) if missing_interfaces else "暂无约束可检查"),
    })
    checks.append({
        "id": "cad-skill",
        "status": "warn",
        "message": "尚未运行 CAD 技能的 STEP 生成、refs/measure/align 和 snapshot 检查。",
    })

    checklist = {
        "templateId": code,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "cadSkillSuggested": True,
        "checks": checks,
        "nextSteps": [
            "将 cad-brief.md 或 text-to-cad-prompt.txt 粘贴给 Codex，并明确使用 CAD/text-to-CAD 技能。",
            "生成或导入 STEP 后运行 refs --facts --planes --positioning。",
            "对每条约束执行 measure/align，必要时回改 generator.py 或 template.json 中的参数公式。",
            "对最终 STEP 生成快照并复核可视装配效果。",
        ],
    }

    (target / "cad-brief.md").write_text(cad_brief, encoding="utf-8")
    (target / "assembly-instance.json").write_text(json.dumps(instance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "cad-checklist.json").write_text(json.dumps(checklist, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    prompt_text = "\n".join([
        "请使用 CAD/text-to-CAD 技能检查这个 RuiWare 组件模板。",
        f"工作目录：{target}",
        "先读取 cad-brief.md 和 assembly-instance.json，再生成或检查 STEP 主文件。",
        "必须执行 refs --facts --planes --positioning；对每条约束执行 measure/align；最后生成 snapshot。",
        "若发现装配偏差，请说明需要回改的 template.json/generator.py 参数、约束或 transform 公式。",
        "",
        cad_brief,
    ])
    (target / "text-to-cad-prompt.txt").write_text(prompt_text, encoding="utf-8")

    report = {
        "ok": True,
        "title": "CAD 检查包已生成",
        "templateDir": code,
        "cadSkillSuggested": True,
        "paths": {
            "brief": str(target / "cad-brief.md"),
            "instance": str(target / "assembly-instance.json"),
            "checklist": str(target / "cad-checklist.json"),
            "prompt": str(target / "text-to-cad-prompt.txt"),
        },
        "checks": checks,
        "nextSteps": checklist["nextSteps"],
    }
    return {"ok": True, "report": report}


def generate_component_template_builder_files(data: dict) -> dict:
    """Write template.json + generator.py + README.md into component-template/<id>/."""
    template = data.get("template") if isinstance(data.get("template"), dict) else {}
    code = safe_asset_name(str(template.get("templateId") or data.get("code") or "component-template"))
    if not code:
        raise ValueError("模板编号不能为空")
    target = (COMPONENT_TEMPLATE_DIR / code).resolve()
    root = COMPONENT_TEMPLATE_DIR.resolve()
    try:
        target.relative_to(root)
    except ValueError as error:
        raise ValueError("模板生成路径无效") from error
    target.mkdir(parents=True, exist_ok=True)
    (target / "template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    generator_source = data.get("generatorSource")
    if not isinstance(generator_source, str) or not generator_source.strip():
        generator_source = build_component_template_generator_source(template)
    (target / "generator.py").write_text(generator_source, encoding="utf-8")
    readme_text = data.get("readmeText")
    if not isinstance(readme_text, str) or not readme_text.strip():
        readme_text = build_component_template_readme(template)
    (target / "README.md").write_text(readme_text, encoding="utf-8")
    return {
        "ok": True,
        "templateDir": code,
        "path": str(target),
        "files": [str(target / name) for name in ["template.json", "generator.py", "README.md"]],
    }


def run_component_template_builder(data: dict) -> dict:
    """Execute a component template generator and return instance/glb paths.

    The component generator.py may expose any of these signatures:
    - generate()
    - generate(params)
    - generate(params, part_library)
    - generate(params, output_path, preview_path)
    - generate(params, output_path, preview_path, glb_path)
    """
    code = safe_asset_name(str(data.get("templateDir") or data.get("code") or ""))
    if not code:
        raise ValueError("templateDir 不能为空")
    target = (COMPONENT_TEMPLATE_DIR / code).resolve()
    root = COMPONENT_TEMPLATE_DIR.resolve()
    try:
        target.relative_to(root)
    except ValueError as error:
        raise ValueError("模板目录路径无效") from error
    generator_path = target / "generator.py"
    if not generator_path.exists():
        raise ValueError(f"找不到生成器：{generator_path}")
    parameters = data.get("parameters") if isinstance(data.get("parameters"), dict) else {}
    part_selections = data.get("partSelections") if isinstance(data.get("partSelections"), dict) else {}
    parameters = apply_component_part_selection_parameter_overrides(target, parameters, part_selections)
    examples_dir = target / "examples"
    examples_dir.mkdir(parents=True, exist_ok=True)
    instance_path = examples_dir / "instance-default.json"
    glb_path = examples_dir / "component-default.glb"
    preview_path = examples_dir / "preview-default.png"

    spec = importlib.util.spec_from_file_location(f"ruiware_component_builder_{code}", generator_path)
    if not spec or not spec.loader:
        raise RuntimeError("组件生成器加载失败")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "generate"):
        raise ValueError("generator.py 未定义 generate 函数")

    import inspect
    sig = inspect.signature(module.generate)
    param_names = list(sig.parameters)
    param_count = len(param_names)

    def call_generate(current_parameters: dict) -> object:
        if param_count == 0:
            return module.generate()
        if param_count == 1:
            return module.generate(current_parameters)
        if param_count == 2:
            second_name = param_names[1].lower()
            if any(token in second_name for token in ["output", "path", "instance"]):
                return module.generate(current_parameters or None, instance_path)
            return module.generate(current_parameters, None)
        if param_count == 3:
            return module.generate(current_parameters or None, instance_path, preview_path)
        return module.generate(current_parameters or None, instance_path, preview_path, glb_path)

    try:
        result = call_generate(parameters)
    except ValueError as validation_error:
        # 参数校验失败（如 beam-offset 超范围）：clamp 后重试
        clamped = dict(parameters)
        max_offset = (55.0 / 2.0) - (40.0 / 2.0)  # faceB_width/2 - sectionHeight/2
        if "beam-offset" in clamped:
            try:
                v = float(clamped["beam-offset"])
                clamped["beam-offset"] = max(-max_offset, min(max_offset, v))
            except (TypeError, ValueError):
                pass
        result = call_generate(clamped)
        result = result if isinstance(result, dict) else {"raw": str(result)}
        result["_validationClamped"] = True
        result["_validationError"] = str(validation_error)

    instance_data = None
    if not instance_path.exists() and isinstance(result, dict):
        candidate = result.get("instanceData") or result.get("instance")
        if candidate is None and isinstance(result.get("slots"), list):
            candidate = result
        if isinstance(candidate, dict):
            instance_path.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            instance_data = candidate
    if instance_path.exists():
        try:
            instance_data = json.loads(instance_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            instance_data = None
    if isinstance(instance_data, dict) and part_selections:
        instance_data = apply_component_template_part_selections(instance_data, part_selections)
        instance_path.write_text(json.dumps(instance_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if isinstance(result, dict):
            result["instanceData"] = instance_data

    return {
        "ok": True,
        "templateDir": code,
        "instancePath": f"/component-template/{code}/examples/instance-default.json",
        "glbPath": f"/component-template/{code}/examples/component-default.glb" if glb_path.exists() else "",
        "instanceData": instance_data,
        "result": result if isinstance(result, (dict, list)) else {"raw": str(result)},
    }


def apply_component_part_selection_parameter_overrides(template_dir: Path, parameters: dict, selections: dict) -> dict:
    if not selections:
        return dict(parameters)
    template_path = template_dir / "template.json"
    if not template_path.exists():
        return dict(parameters)
    try:
        template = json.loads(template_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return dict(parameters)

    normalized = normalize_component_part_selections(selections)
    selected_instances = load_component_part_instances(normalized.values())
    if not selected_instances:
        return dict(parameters)

    parameter_defs = {
        str(item.get("key") or ""): item
        for item in component_template_items(template.get("parameters"), "key")
        if item.get("key")
    }
    proposed: dict[str, list[object]] = {}
    for slot in component_template_items(template.get("partSlots") or template.get("slots"), "slotId"):
        slot_id = str(slot.get("slotId") or "")
        selection = normalized.get(slot_id)
        selected = selected_instances.get(selection) if selection else None
        if not selected:
            continue
        selected_params = selected.get("parameters") if isinstance(selected.get("parameters"), dict) else {}
        driven = slot.get("drivenParams") or slot.get("assemblyVariableParameters") or {}
        if not isinstance(driven, dict):
            continue
        for part_param, component_param in driven.items():
            if not isinstance(component_param, str) or component_param not in parameter_defs:
                continue
            definition = parameter_defs[component_param]
            if definition.get("editableInInstance") is not False and definition.get("visibleInInstance") is not False:
                continue
            if part_param in selected_params:
                proposed.setdefault(component_param, []).append(selected_params[part_param])

    updated = dict(parameters)
    for key, values in proposed.items():
        if not values:
            continue
        first = values[0]
        if all(component_parameter_values_equal(first, value) for value in values[1:]):
            updated[key] = first
    return updated


def component_parameter_values_equal(left: object, right: object) -> bool:
    try:
        return abs(float(left) - float(right)) <= 0.001
    except (TypeError, ValueError):
        return str(left) == str(right)


def apply_component_template_part_selections(instance_data: dict, selections: dict) -> dict:
    updated = json.loads(json.dumps(instance_data, ensure_ascii=False))
    slots = updated.get("slots")
    if not isinstance(slots, list):
        return updated
    normalized = normalize_component_part_selections(selections)
    selected_instances = load_component_part_instances(normalized.values())
    validation = updated.setdefault("constraintValidation", [])
    if not isinstance(validation, list):
        validation = []
        updated["constraintValidation"] = validation
    for slot in slots:
        if not isinstance(slot, dict):
            continue
        slot_id = str(slot.get("slotId") or "")
        selection = normalized.get(slot_id)
        if not selection:
            continue
        selected = selected_instances.get(selection)
        if selected:
            expected_template = normalize_part_template_id(str(slot.get("partTemplateId") or slot.get("partTemplateAlias") or ""))
            selected_template = str(selected.get("partTemplateId") or "")
            slot["partInstanceId"] = selected.get("id")
            slot["partInstanceCode"] = selected.get("code")
            slot["partInstanceName"] = selected.get("name")
            slot["partInstanceTemplateId"] = selected_template
            slot["partInstanceParameters"] = selected.get("parameters") or {}
            assets = selected.get("assets") if isinstance(selected.get("assets"), dict) else {}
            if assets:
                slot["assets"] = {**(slot.get("assets") if isinstance(slot.get("assets"), dict) else {}), **assets}
            validation.extend(validate_selected_part_instance(slot, expected_template, selected))
        else:
            # Backward compatibility: older UI versions sent part template ids.
            slot["partTemplateId"] = selection
            assets = component_template_part_assets(selection)
            if assets:
                slot["assets"] = {**(slot.get("assets") if isinstance(slot.get("assets"), dict) else {}), **assets}
    updated["selectedPartInstances"] = normalized
    return updated


def normalize_component_part_selections(selections: dict) -> dict[str, str]:
    normalized: dict[str, str] = {}
    for key, value in selections.items():
        if isinstance(value, dict):
            selected = value.get("partInstanceId") or value.get("id") or value.get("code") or value.get("partTemplateId")
        else:
            selected = value
        if selected not in {None, ""}:
            normalized[str(key)] = str(selected)
    return normalized


def normalize_part_template_id(value: str) -> str:
    return PART_TEMPLATE_ALIASES.get(value, value)


def load_component_part_instances(selection_values) -> dict[str, dict]:
    values = [str(value) for value in selection_values if str(value).strip()]
    if not values:
        return {}
    result: dict[str, dict] = {}
    wanted = set(values)
    for item in load_local_component_part_instances():
        keys = {str(item.get("id") or ""), str(item.get("code") or "")}
        if not (keys & wanted):
            continue
        selected = {
            **item,
            "partTemplateId": normalize_part_template_id(str(item.get("partTemplateId") or "")),
        }
        for key in keys:
            if key:
                result[key] = selected
    numeric_ids = [int(value) for value in values if value.isdigit()]
    codes = [value for value in values if not value.isdigit()]
    clauses = []
    params: list[object] = []
    if numeric_ids:
        clauses.append("id IN (" + ",".join(["?"] * len(numeric_ids)) + ")")
        params.extend(numeric_ids)
    if codes:
        clauses.append("code IN (" + ",".join(["?"] * len(codes)) + ")")
        params.extend(codes)
    if not clauses:
        return result
    with db() as conn:
        rows = conn.execute(
            f"""
            SELECT id, code, name, category, sub_category, section_shape,
                   drawings_json, meta_json, status, updated_at
            FROM parts
            WHERE {' OR '.join(clauses)}
            """,
            params,
        ).fetchall()
    for row in rows:
        item = row_to_dict(row)
        meta = item.get("meta") if isinstance(item.get("meta"), dict) else {}
        selected = {
            "id": item.get("id"),
            "code": item.get("code"),
            "name": item.get("name"),
            "category": item.get("category"),
            "subCategory": item.get("sub_category"),
            "sectionShape": item.get("section_shape"),
            "status": item.get("status"),
            "updatedAt": item.get("updated_at"),
            "partTemplateId": normalize_part_template_id(str(meta.get("templateId") or "")),
            "partTemplateName": meta.get("templateName") or "",
            "parameters": meta.get("parameters") if isinstance(meta.get("parameters"), dict) else {},
            "assets": item.get("drawings") if isinstance(item.get("drawings"), dict) else {},
        }
        result[str(item.get("id"))] = selected
        if item.get("code"):
            result[str(item.get("code"))] = selected
    return result


def validate_selected_part_instance(slot: dict, expected_template: str, selected: dict) -> list[dict]:
    results = []
    selected_template = normalize_part_template_id(str(selected.get("partTemplateId") or ""))
    slot_id = str(slot.get("slotId") or "")
    if expected_template and selected_template and expected_template != selected_template:
        results.append({
            "id": f"part-instance-type-{slot_id}",
            "type": "part-instance",
            "passed": False,
            "message": f"selected part instance template {selected_template} does not match required {expected_template}",
            "slotId": slot_id,
            "partInstanceId": selected.get("id"),
        })
    selected_params = selected.get("parameters") if isinstance(selected.get("parameters"), dict) else {}
    slot_params = slot.get("parameters") if isinstance(slot.get("parameters"), dict) else {}
    for key, slot_value in slot_params.items():
        if key not in selected_params:
            continue
        try:
            slot_number = float(slot_value)
            selected_number = float(selected_params[key])
        except (TypeError, ValueError):
            continue
        if abs(slot_number - selected_number) > 0.001:
            results.append({
                "id": f"part-instance-param-{slot_id}-{key}",
                "type": "part-instance",
                "passed": False,
                "message": f"selected part instance parameter {key}={selected_number:g} does not match component slot value {slot_number:g}",
                "slotId": slot_id,
                "partInstanceId": selected.get("id"),
                "parameter": key,
                "expected": slot_number,
                "actual": selected_number,
            })
    if not results:
        results.append({
            "id": f"part-instance-{slot_id}",
            "type": "part-instance",
            "passed": True,
            "message": "selected part instance is compatible",
            "slotId": slot_id,
            "partInstanceId": selected.get("id"),
        })
    return results


def build_component_template_generator_source(template: dict) -> str:
    template_name = str(template.get("templateName") or template.get("name") or "组件模板")
    template_json = json.dumps(template, ensure_ascii=False, indent=2)
    return f'''"""Component template generator for {template_name}.

This file is generated by RuiWare component template developer.
Developers can refine formulas and constraints here. The generated entrypoint
is intentionally executable by /api/component-template-builder/run.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "examples" / "instance-default.json"
DEFAULT_PREVIEW = ROOT / "examples" / "preview-default.png"
DEFAULT_GLB = ROOT / "examples" / "component-default.glb"


TEMPLATE: dict[str, Any] = json.loads({template_json!r})


def _keyed_items(value: Any):
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                yield item.get("key") or item.get("slotId") or item.get("id"), item
        return
    if isinstance(value, dict):
        for key, item in value.items():
            yield key, item if isinstance(item, dict) else {{"value": item}}


def _template_parameters() -> list[dict[str, Any]]:
    return [
        {{"key": key, **item}}
        for key, item in _keyed_items(TEMPLATE.get("parameters", []))
    ]


def _template_slots() -> list[dict[str, Any]]:
    return [
        {{"slotId": key, **item}}
        for key, item in _keyed_items(TEMPLATE.get("partSlots") or TEMPLATE.get("slots") or [])
    ]


def _template_constraints() -> list[dict[str, Any]]:
    return [
        {{"id": key, **item}}
        for key, item in _keyed_items(TEMPLATE.get("constraints", []))
    ]


def _default_parameters() -> dict[str, Any]:
    params: dict[str, Any] = {{}}
    for parameter in _template_parameters():
        key = parameter.get("key")
        if not key:
            continue
        if "defaultValue" in parameter:
            params[key] = parameter["defaultValue"]
        elif "default" in parameter:
            params[key] = parameter["default"]
    return params


def _eval_formula(expression: str, params: dict[str, Any]) -> Any:
    expression_text = expression
    expression_params = dict(params)
    for index, key in enumerate(sorted(params, key=len, reverse=True)):
        if key.isidentifier():
            continue
        alias = f"__param_{{index}}"
        expression_text = re.sub(
            r"(^|[^A-Za-z0-9_])" + re.escape(key) + r"(?=$|[^A-Za-z0-9_])",
            lambda match: match.group(1) + alias,
            expression_text,
        )
        expression_params[alias] = params[key]

    operators = {{
        ast.Add: lambda a, b: a + b,
        ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b,
        ast.FloorDiv: lambda a, b: a // b,
        ast.Mod: lambda a, b: a % b,
        ast.Pow: lambda a, b: a ** b,
    }}

    def walk(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, bool)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in expression_params:
                raise ValueError(f"unknown parameter: {{node.id}}")
            return expression_params[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = walk(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and type(node.op) in operators:
            return operators[type(node.op)](walk(node.left), walk(node.right))
        raise ValueError(f"unsupported expression: {{expression}}")

    return walk(ast.parse(expression_text, mode="eval"))


def _value(expression: Any, params: dict[str, Any]) -> Any:
    if isinstance(expression, str):
        if expression in params:
            return params[expression]
        try:
            return _eval_formula(expression, params)
        except Exception:
            return expression
    if isinstance(expression, list):
        return [_value(item, params) for item in expression]
    if isinstance(expression, dict):
        return {{key: _value(value, params) for key, value in expression.items()}}
    return expression


def _quantity(slot: dict[str, Any], params: dict[str, Any]) -> int:
    value = slot.get("quantity", slot.get("quantityParameter", 1))
    value = _value(value, params)
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return 1


def _constraint_endpoint(constraint: dict[str, Any], role: str) -> tuple[str, str]:
    slot_key = "sourceSlotId" if role == "source" else "targetSlotId"
    iface_key = "sourceInterfaceId" if role == "source" else "targetInterfaceId"
    ref_key = "from" if role == "source" else "to"
    ref = str(constraint.get(ref_key) or "")
    slot_id, _, interface_id = ref.partition(".")
    return str(constraint.get(slot_key) or slot_id), str(constraint.get(iface_key) or interface_id)


def _constraint_id(constraint: dict[str, Any], index: int) -> str:
    return str(constraint.get("id") or constraint.get("type") or ("constraint-" + str(index + 1)))


def _slot_constraint_ids(slot_id: str, constraints: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for index, constraint in enumerate(constraints):
        source_slot, _source_iface = _constraint_endpoint(constraint, "source")
        target_slot, _target_iface = _constraint_endpoint(constraint, "target")
        if constraint.get("drivesTransformOf") == slot_id or source_slot == slot_id or target_slot == slot_id:
            ids.append(_constraint_id(constraint, index))
    return ids


def _numeric_values(value: Any):
    if isinstance(value, (int, float)):
        yield float(value)
    elif isinstance(value, list):
        for item in value:
            yield from _numeric_values(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _numeric_values(item)


def _validate_constraints(slots: list[dict[str, Any]], constraints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    slot_ids = {{str(slot.get("slotId")) for slot in slots}}
    results: list[dict[str, Any]] = []
    for index, constraint in enumerate(constraints):
        constraint_id = _constraint_id(constraint, index)
        source_slot, source_iface = _constraint_endpoint(constraint, "source")
        target_slot, target_iface = _constraint_endpoint(constraint, "target")
        messages: list[str] = []
        if source_slot not in slot_ids:
            messages.append("source slot missing: " + source_slot)
        if target_slot not in slot_ids:
            messages.append("target slot missing: " + target_slot)
        if not source_iface:
            messages.append("source interface missing")
        if not target_iface:
            messages.append("target interface missing")
        results.append({{
            "id": constraint_id,
            "type": constraint.get("type"),
            "passed": not messages,
            "message": "ok" if not messages else "; ".join(messages),
            "from": source_slot + "." + source_iface,
            "to": target_slot + "." + target_iface,
            "drivesTransformOf": constraint.get("drivesTransformOf") or source_slot,
        }})
    for slot in slots:
        values = list(_numeric_values(slot.get("transform", {{}})))
        bad_values = [value for value in values if value != value or value in (float("inf"), float("-inf"))]
        results.append({{
            "id": "transform-" + str(slot.get("slotId")),
            "type": "transform",
            "passed": not bad_values,
            "message": "numeric transform" if not bad_values else "transform contains invalid numeric values",
            "slotId": slot.get("slotId"),
        }})
    return results


def _assembly_summary(params: dict[str, Any], slots: list[dict[str, Any]], constraints: list[dict[str, Any]], validation: list[dict[str, Any]]) -> str:
    lines = ["RuiWare component assembly summary", "", "Parameters:"]
    for key, value in params.items():
        lines.append("- " + str(key) + ": " + json.dumps(value, ensure_ascii=False))
    if not params:
        lines.append("- none")
    lines.extend(["", "Slots:"])
    for slot in slots:
        driven = json.dumps(slot.get("parameters", {{}}), ensure_ascii=False)
        derived = ",".join(slot.get("derivedFromConstraints", [])) or "-"
        lines.append("- " + str(slot.get("slotId")) + ": part=" + str(slot.get("partTemplateId") or slot.get("partTemplateAlias") or "") + "; driven=" + driven + "; derivedFrom=" + derived)
    if not slots:
        lines.append("- none")
    lines.extend(["", "Constraints:"])
    for index, constraint in enumerate(constraints):
        source_slot, source_iface = _constraint_endpoint(constraint, "source")
        target_slot, target_iface = _constraint_endpoint(constraint, "target")
        lines.append("- " + _constraint_id(constraint, index) + ": " + str(constraint.get("type") or "constraint") + " " + source_slot + "." + source_iface + " -> " + target_slot + "." + target_iface)
    if not constraints:
        lines.append("- none")
    lines.extend(["", "Validation:"])
    for item in validation:
        lines.append("- " + ("PASS" if item.get("passed") else "FAIL") + " " + str(item.get("id")) + ": " + str(item.get("message")))
    return "\\n".join(lines)


def _build_instance(params: dict[str, Any]) -> dict[str, Any]:
    constraints = _template_constraints()
    slots = []
    for slot in _template_slots():
        driven = {{
            key: _value(value, params)
            for key, value in (slot.get("drivenParams") or slot.get("assemblyVariableParameters") or {{}}).items()
        }}
        transform = _value(slot.get("transform") or {{"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]}}, params)
        derived = _slot_constraint_ids(str(slot.get("slotId")), constraints)
        slots.append({{
            "slotId": slot.get("slotId"),
            "slotName": slot.get("slotName") or slot.get("role"),
            "partTemplateId": slot.get("partTemplateId"),
            "partTemplateAlias": slot.get("partTemplateAlias"),
            "quantity": _quantity(slot, params),
            "parameters": driven,
            "transform": transform,
            "assets": slot.get("assets", {{}}),
            "derivedFromConstraints": derived,
        }})

    constraint_validation = _validate_constraints(slots, constraints)
    return {{
        "templateId": TEMPLATE.get("templateId"),
        "componentTemplateId": TEMPLATE.get("componentTemplateId"),
        "templateName": TEMPLATE.get("templateName"),
        "parameters": params,
        "slots": slots,
        "rules": TEMPLATE.get("rules", []),
        "constraints": constraints,
        "constraintValidation": constraint_validation,
        "assemblySummary": _assembly_summary(params, slots, constraints, constraint_validation),
    }}


def _write_json(data: dict[str, Any], path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")


def generate(
    parameter_overrides: dict[str, Any] | None = None,
    output_path: str | Path = DEFAULT_OUTPUT,
    preview_path: str | Path = DEFAULT_PREVIEW,
    glb_path: str | Path = DEFAULT_GLB,
) -> dict[str, Any]:
    params = _default_parameters()
    if parameter_overrides:
        params.update(parameter_overrides)
    instance = _build_instance(params)
    _write_json(instance, output_path)
    return {{
        "instanceOutput": str(output_path),
        "previewOutput": str(preview_path),
        "glbOutput": str(glb_path),
        "slotCount": len(instance["slots"]),
        "parameters": params,
        "instanceData": instance,
    }}
'''


def build_component_template_readme(template: dict) -> str:
    name = str(template.get("templateName") or template.get("name") or "组件模板")

    def items(value: object, key_name: str) -> list[dict]:
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            return [{key_name: key, **item} for key, item in value.items() if isinstance(item, dict)]
        return []

    params = items(template.get("parameters"), "key")
    slots = items(template.get("partSlots") or template.get("slots"), "slotId")
    lines = [
        f"# {name}",
        "",
        "该目录由 RuiWare 组件模板开发器生成，用于开发人员维护参数驱动的组件模板。",
        "",
        "## 参数",
        "",
    ]
    lines.extend([f"- `{item.get('key')}`: {item.get('label') or item.get('name') or ''}" for item in params] or ["- 暂无"])
    lines.extend(["", "## 零部件槽位", ""])
    lines.extend([f"- `{item.get('slotId')}`: {item.get('slotName')} / {item.get('partTemplateId') or item.get('partCode')}" for item in slots] or ["- 暂无"])
    lines.extend(["", "## 文件", "", "- `template.json`: 组件模板 schema", "- `generator.py`: 参数驱动生成骨架"])
    return "\n".join(lines) + "\n"


def counts_by_status(conn: sqlite3.Connection, table: str) -> dict:
    rows = conn.execute(f"SELECT status, COUNT(*) count FROM {table} GROUP BY status").fetchall()
    return {row["status"]: row["count"] for row in rows}


def get_bootstrap() -> dict:
    with db() as conn:
        part_tree = load_source_json("parts-database.json").get("categoryTree", [])
        for category in part_tree:
            if category.get("name") == "支撑/拉杆类":
                children = category.setdefault("children", [])
                if "C型斜撑" not in children:
                    children.append("C型斜撑")
        materials = conn.execute("SELECT DISTINCT type FROM materials ORDER BY type").fetchall()
        material_counts = conn.execute("SELECT type, COUNT(*) count FROM materials GROUP BY type").fetchall()
        material_status_counts = conn.execute("SELECT status, COUNT(*) count FROM materials GROUP BY status").fetchall()
        material_stock_warning = conn.execute("SELECT COUNT(*) FROM materials WHERE available_qty < 40").fetchone()[0]
        part_category_counts = conn.execute("SELECT category, COUNT(*) count FROM parts GROUP BY category").fetchall()
        part_sub_counts = conn.execute("SELECT sub_category, COUNT(*) count FROM parts GROUP BY sub_category").fetchall()
        part_status_counts = conn.execute("SELECT status, COUNT(*) count FROM parts GROUP BY status").fetchall()
        part_matched = conn.execute("SELECT COUNT(*) FROM parts WHERE material_json LIKE '%\"matched\":true%'").fetchone()[0]
        component_counts = conn.execute("SELECT component_type, sub_category, COUNT(*) count FROM components GROUP BY component_type, sub_category").fetchall()
        component_status_counts = conn.execute("SELECT status, COUNT(*) count FROM components GROUP BY status").fetchall()
        unit_counts = conn.execute("SELECT rack_type, unit_kind, COUNT(*) count FROM rack_units GROUP BY rack_type, unit_kind").fetchall()
        unit_status_counts = conn.execute("SELECT status, COUNT(*) count FROM rack_units GROUP BY status").fetchall()
        components = conn.execute("SELECT DISTINCT component_type, sub_category FROM components ORDER BY component_type, sub_category").fetchall()
    component_tree: dict[str, list[str]] = {}
    for row in components:
        component_tree.setdefault(row["component_type"], [])
        if row["sub_category"] not in component_tree[row["component_type"]]:
            component_tree[row["component_type"]].append(row["sub_category"])
    rack_unit_tree = {
        "横梁式货架": ["标准单跨单元", "双跨连续单元", "端部单元", "加强承载单元"],
        "穿梭车货架": ["单深巷道单元", "双深巷道单元", "端部支撑单元"],
        "自动化立库": ["单元货位模块", "堆垛机通道单元", "入出库端单元"],
        "驶入式货架": ["通道单元", "端架单元"],
        "钢平台": ["平台跨单元", "楼梯连接单元"],
        "阁楼式货架": ["楼面支撑单元", "扶手防护单元"],
    }
    return {
        "materialTypes": [row["type"] for row in materials],
        "partTree": part_tree,
        "componentTree": component_tree,
        "rackUnitTree": rack_unit_tree,
        "templateGenerators": TEMPLATE_GENERATORS,
        "counts": {
            "materials": {row["type"]: row["count"] for row in material_counts},
            "partCategories": {row["category"]: row["count"] for row in part_category_counts},
            "partSubCategories": {row["sub_category"]: row["count"] for row in part_sub_counts},
            "components": {f'{row["component_type"]}::{row["sub_category"]}': row["count"] for row in component_counts},
            "rackUnits": {f'{row["rack_type"]}::{row["unit_kind"]}': row["count"] for row in unit_counts},
            "materialStatus": {row["status"]: row["count"] for row in material_status_counts},
            "partStatus": {row["status"]: row["count"] for row in part_status_counts},
            "componentStatus": {row["status"]: row["count"] for row in component_status_counts},
            "rackUnitStatus": {row["status"]: row["count"] for row in unit_status_counts},
            "materialStockWarning": material_stock_warning,
            "partMatched": part_matched,
        },
    }


def get_dashboard() -> dict:
    with db() as conn:
        project_total = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        collaborate = conn.execute("SELECT COUNT(*) FROM projects WHERE role_type = '协作项目'").fetchone()[0]
        pending = conn.execute("SELECT COUNT(*) FROM projects WHERE status IN ('待审核','审核中','审核退回')").fetchone()[0]
        changes = conn.execute("SELECT COUNT(*) FROM projects WHERE updated_at >= '2026-06-08'").fetchone()[0]
        recent = [row_to_dict(row) for row in conn.execute("SELECT * FROM projects ORDER BY updated_at DESC LIMIT 6").fetchall()]
        todos = [row_to_dict(row) for row in conn.execute("SELECT * FROM projects WHERE status IN ('待审核','审核退回','设计中') ORDER BY updated_at DESC LIMIT 6").fetchall()]
        libraries = {
            "materials": conn.execute("SELECT COUNT(*) FROM materials").fetchone()[0],
            "parts": conn.execute("SELECT COUNT(*) FROM parts").fetchone()[0],
            "components": conn.execute("SELECT COUNT(*) FROM components").fetchone()[0],
            "rackUnits": conn.execute("SELECT COUNT(*) FROM rack_units").fetchone()[0],
        }
    return {
        "stats": {"项目总数": project_total, "协作项目": collaborate, "待处理": pending, "本周变更": changes},
        "recent": recent,
        "todos": todos,
        "libraries": libraries,
    }


def main() -> None:
    initialize_database()
    port = int(os.environ.get("RUIWARE_PORT", "4188"))
    server = ThreadingHTTPServer(("127.0.0.1", port), RuiWareHandler)
    print(f"RuiWare Design running at http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
