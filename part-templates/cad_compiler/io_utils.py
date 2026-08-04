from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .errors import CompilerError, fail


PACKAGE_ROOT = Path(__file__).resolve().parent
SCHEMA_ROOT = PACKAGE_ROOT / "schema"
MAX_JSON_FILE_BYTES = 2 * 1024 * 1024


def read_json(path: Path) -> dict[str, Any]:
    try:
        if path.stat().st_size > MAX_JSON_FILE_BYTES:
            raise fail(
                "JSON_FILE_TOO_LARGE",
                f"JSON 文件不能超过 {MAX_JSON_FILE_BYTES} 字节：{path.name}",
                path=str(path),
            )
        with path.open("r", encoding="utf-8") as stream:
            payload = json.load(stream)
    except CompilerError:
        raise
    except FileNotFoundError as exc:
        raise fail("FILE_NOT_FOUND", f"找不到 JSON 文件：{path}", path=str(path)) from exc
    except json.JSONDecodeError as exc:
        raise fail(
            "INVALID_JSON",
            f"JSON 格式错误：{path.name}，第 {exc.lineno} 行第 {exc.colno} 列",
            path=str(path),
        ) from exc
    if not isinstance(payload, dict):
        raise fail("INVALID_JSON_ROOT", f"JSON 根节点必须是对象：{path.name}", path=str(path))
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def canonical_json(payload: Any) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def payload_hash(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def validate_schema(payload: dict[str, Any], schema_name: str) -> None:
    schema_path = SCHEMA_ROOT / f"{schema_name}.schema.json"
    schema = read_json(schema_path)
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(payload), key=lambda item: list(item.absolute_path))
    if not errors:
        return
    first = errors[0]
    location = ".".join(str(part) for part in first.absolute_path) or "$"
    raise CompilerError(
        "SCHEMA_VALIDATION_FAILED",
        f"{schema_name}.json 不符合 Schema：{location}：{first.message}",
        details={
            "document": schema_name,
            "path": location,
            "errorCount": len(errors),
        },
    )


def resolve_template_dir(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_dir():
        raise fail("TEMPLATE_DIR_NOT_FOUND", f"模板目录不存在：{path}", path=str(path))
    return resolved
