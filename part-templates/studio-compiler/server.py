"""Standalone declarative Part Template Studio.

Run: python server.py
Open: http://127.0.0.1:4261
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import win32crypt


STUDIO = Path(__file__).resolve().parent
PART_TEMPLATES = STUDIO.parent
TEMPLATES_ROOT = PART_TEMPLATES / "compiler-test-templates"
PREVIEW_ROOT = STUDIO / ".preview-cache"
CONVERSATION_PREVIEW_ROOT = STUDIO / ".conversation-previews"
VENDOR = PART_TEMPLATES.parent / "rack-part-designer-platform" / "vendor" / "three"
COMPONENT_VENDOR = PART_TEMPLATES.parent / "component-template" / "vendor"
CAD_SKILL = Path(r"C:\Users\pc\.agents\skills\cad\scripts")
CONFIG_PATH = STUDIO / ".api-config.json"
ANALYSIS_SCHEMA_PATH = STUDIO / "analysis.schema.json"
HISTORY_DIR = ".studio-history"
PREVIEW_TTL_SECONDS = 60 * 60
CONVERSATION_PREVIEW_TTL_SECONDS = 7 * 24 * 60 * 60
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
SAFE_CONVERSATION_ID = re.compile(r"^[a-z0-9][a-z0-9-]{7,63}$")
BUNDLE_FILES = {
    "templateJson": "template.json",
    "geometryJson": "geometry.json",
    "validationJson": "validation.json",
    "interfacesJson": "interfaces.json",
}
SETTINGS = {
    "url": os.getenv("RUIWARE_CODEX_URL", "https://api.openai.com/v1/responses"),
    "key": os.getenv("OPENAI_API_KEY", ""),
    "model": os.getenv("RUIWARE_CODEX_MODEL", "gpt-5"),
}


def load_json(path: Path, fallback: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return fallback


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_saved_settings() -> None:
    saved = load_json(CONFIG_PATH, {}) or {}
    SETTINGS["url"] = str(saved.get("url") or SETTINGS["url"])
    SETTINGS["model"] = str(saved.get("model") or SETTINGS["model"])
    encrypted = saved.get("keyProtected")
    if isinstance(encrypted, str):
        try:
            SETTINGS["key"] = win32crypt.CryptUnprotectData(
                base64.b64decode(encrypted), None, None, None, 0
            )[1].decode("utf-8")
        except Exception:
            pass


def save_settings() -> None:
    protected = win32crypt.CryptProtectData(
        SETTINGS["key"].encode("utf-8"),
        "RuiWare Declarative Template Studio",
        None,
        None,
        None,
        0,
    )
    write_json(CONFIG_PATH, {
        "url": SETTINGS["url"],
        "model": SETTINGS["model"],
        "keyProtected": base64.b64encode(protected).decode("ascii"),
    })


def template_dir(template_id: str) -> Path:
    if not SAFE_ID.fullmatch(template_id):
        raise ValueError("模板编号仅支持小写字母、数字和连字符")
    target = (TEMPLATES_ROOT / template_id).resolve()
    if target.parent != TEMPLATES_ROOT.resolve():
        raise ValueError("模板路径无效")
    return target


def load_bundle(directory: Path) -> dict[str, Any]:
    bundle = {key: load_json(directory / filename) for key, filename in BUNDLE_FILES.items()}
    missing = [filename for key, filename in BUNDLE_FILES.items() if not isinstance(bundle[key], dict)]
    if missing:
        raise ValueError(f"模板缺少有效文件：{', '.join(missing)}")
    return bundle


def validate_bundle(bundle: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(bundle, dict):
        raise ValueError("模板包必须是对象")
    result: dict[str, dict[str, Any]] = {}
    for key, filename in BUNDLE_FILES.items():
        value = bundle.get(key)
        if not isinstance(value, dict):
            raise ValueError(f"缺少有效的 {filename}")
        result[key] = value
    template_id = str(result["templateJson"].get("templateId") or "")
    template_dir(template_id)
    if str(PART_TEMPLATES) not in sys.path:
        sys.path.insert(0, str(PART_TEMPLATES))
    from cad_compiler.errors import CompilerError
    from cad_compiler.io_utils import validate_schema
    from cad_compiler.semantic import validate_bundle_semantics

    try:
        for key, schema_name in {
            "templateJson": "template",
            "geometryJson": "geometry",
            "validationJson": "validation",
            "interfacesJson": "interfaces",
        }.items():
            validate_schema(result[key], schema_name)
        validate_bundle_semantics({
            "template": result["templateJson"],
            "geometry": result["geometryJson"],
            "validation": result["validationJson"],
            "interfaces": result["interfacesJson"],
        })
    except CompilerError as error:
        raise ValueError(error.message) from error
    return result


def write_bundle(directory: Path, bundle: dict[str, dict[str, Any]]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for key, filename in BUNDLE_FILES.items():
        write_json(directory / filename, bundle[key])


def bundle_hash(bundle: dict[str, dict[str, Any]]) -> str:
    canonical = json.dumps(bundle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compiler_admission_contract_hash() -> str:
    from cad_compiler.contract import compiler_contract

    geometry_contract = json.loads(json.dumps(compiler_contract()))
    geometry_contract.pop("responseShape", None)
    template_schema = geometry_contract.get("documentSchemas", {}).get("template.json", {})
    template_schema.get("properties", {}).pop("instanceDefinition", None)
    template_schema.get("$defs", {}).pop("instanceSection", None)
    template_schema.get("$defs", {}).pop("instanceField", None)
    canonical = json.dumps(geometry_contract, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def admission_report_path(directory: Path) -> Path:
    return directory / "admission-report.json"


def admission_report_payload(bundle: dict[str, dict[str, Any]], admission: dict[str, Any]) -> dict[str, Any]:
    if str(PART_TEMPLATES) not in sys.path:
        sys.path.insert(0, str(PART_TEMPLATES))
    from cad_compiler.compiler import COMPILER_VERSION
    from cad_compiler.admission import ADMISSION_POLICY_VERSION
    from cad_compiler.registry import OPERATOR_SET_VERSION

    return {
        "schemaVersion": "1.0",
        "status": "passed",
        "bundleHash": bundle_hash(bundle),
        "compilerVersion": COMPILER_VERSION,
        "operatorSetVersion": OPERATOR_SET_VERSION,
        "compilerContractHash": compiler_admission_contract_hash(),
        "admissionPolicyVersion": ADMISSION_POLICY_VERSION,
        "checkedAt": datetime.now(timezone.utc).isoformat(),
        "caseCount": admission["caseCount"],
        "compiledCases": admission["compiledCases"],
        "guardedCases": admission["guardedCases"],
    }


def list_templates() -> list[dict[str, Any]]:
    items = []
    TEMPLATES_ROOT.mkdir(parents=True, exist_ok=True)
    for directory in sorted(TEMPLATES_ROOT.iterdir()):
        if not directory.is_dir():
            continue
        template = load_json(directory / "template.json")
        if not isinstance(template, dict) or not all((directory / filename).is_file() for filename in BUNDLE_FILES.values()):
            continue
        compiler_ready = False
        admission_error = ""
        try:
            bundle = load_bundle(directory)
            validate_bundle(bundle)
            report = load_json(admission_report_path(directory), {}) or {}
            from cad_compiler.admission import ADMISSION_POLICY_VERSION
            from cad_compiler.compiler import COMPILER_VERSION
            from cad_compiler.registry import OPERATOR_SET_VERSION

            compiler_ready = (
                report.get("status") == "passed"
                and report.get("bundleHash") == bundle_hash(bundle)
                and report.get("compilerVersion") == COMPILER_VERSION
                and report.get("operatorSetVersion") == OPERATOR_SET_VERSION
                and report.get("compilerContractHash") == compiler_admission_contract_hash()
                and report.get("admissionPolicyVersion") == ADMISSION_POLICY_VERSION
            )
            if not compiler_ready:
                admission_error = "模板尚未通过当前内容的编译准入"
        except ValueError as error:
            admission_error = str(error)
        items.append({
            "id": directory.name,
            "name": template.get("name", directory.name),
            "category": template.get("category", ""),
            "materialCategory": template.get("materialCategory", ""),
            "version": template.get("templateVersion", "1.0.0"),
            "parameterCount": len(template.get("parameters", {})),
            "compilerReady": compiler_ready,
            "admissionError": admission_error,
        })
    return items


def part_categories() -> dict[str, list[str]]:
    if str(PART_TEMPLATES) not in sys.path:
        sys.path.insert(0, str(PART_TEMPLATES))
    from cad_compiler.standards import CATEGORY_TAXONOMY

    return {name: list(items) for name, items in CATEGORY_TAXONOMY.items()}


def request_from_bundle(
    bundle: dict[str, dict[str, Any]],
    parameters: Any,
    material: Any,
    *,
    instance_id: str | None = None,
    instance_information: Any = None,
) -> dict[str, Any]:
    template = bundle["templateJson"]
    supplied_parameters = parameters if isinstance(parameters, dict) else {}
    supplied_material = material if isinstance(material, dict) else {}
    user_values: dict[str, Any] = {}
    material_values: dict[str, Any] = dict(supplied_material)
    for name, definition in template.get("parameters", {}).items():
        source = definition.get("source")
        if source == "user":
            if name in supplied_parameters:
                user_values[name] = supplied_parameters[name]
            elif "default" in definition:
                user_values[name] = definition["default"]
        elif source == "material":
            if name in supplied_material:
                material_values[name] = supplied_material[name]
            elif "default" in definition:
                material_values[name] = definition["default"]
    request = {
        "instanceId": instance_id or f"studio-{template['templateId']}-{uuid.uuid4().hex[:10]}",
        "templateId": template["templateId"],
        "parameters": user_values,
        "material": material_values,
    }
    if isinstance(instance_information, dict):
        request["instanceInformation"] = instance_information
    return request


def cleanup_preview_cache() -> None:
    if not PREVIEW_ROOT.exists():
        return
    cutoff = time.time() - PREVIEW_TTL_SECONDS
    for directory in PREVIEW_ROOT.iterdir():
        if directory.is_dir() and directory.stat().st_mtime < cutoff:
            shutil.rmtree(directory, ignore_errors=True)


def cleanup_conversation_previews() -> None:
    if not CONVERSATION_PREVIEW_ROOT.exists():
        return
    cutoff = time.time() - CONVERSATION_PREVIEW_TTL_SECONDS
    for directory in CONVERSATION_PREVIEW_ROOT.iterdir():
        if directory.is_dir() and directory.stat().st_mtime < cutoff:
            shutil.rmtree(directory, ignore_errors=True)


def clear_preview_cache() -> None:
    if not PREVIEW_ROOT.exists():
        return
    for path in PREVIEW_ROOT.iterdir():
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif path.is_file():
            path.unlink(missing_ok=True)


def create_preview_job(prefix: str) -> tuple[str, Path]:
    clear_preview_cache()
    PREVIEW_ROOT.mkdir(parents=True, exist_ok=True)
    job_id = f"{prefix}-{uuid.uuid4().hex}"
    job_dir = (PREVIEW_ROOT / job_id).resolve()
    if job_dir.parent != PREVIEW_ROOT.resolve():
        raise ValueError("临时任务路径无效")
    job_dir.mkdir()
    return job_id, job_dir


def conversation_directory(conversation_id: str) -> tuple[str, Path]:
    normalized = conversation_id.strip().lower()
    if not SAFE_CONVERSATION_ID.fullmatch(normalized):
        normalized = f"conversation-{uuid.uuid4().hex}"
    CONVERSATION_PREVIEW_ROOT.mkdir(parents=True, exist_ok=True)
    target = (CONVERSATION_PREVIEW_ROOT / normalized).resolve()
    if target.parent != CONVERSATION_PREVIEW_ROOT.resolve():
        raise ValueError("对话预览路径无效")
    target.mkdir(exist_ok=True)
    return normalized, target


def create_conversation_turn(conversation_id: str) -> tuple[str, str, Path]:
    cleanup_conversation_previews()
    normalized, root = conversation_directory(conversation_id)
    indices = []
    for item in root.iterdir():
        match = re.fullmatch(r"turn-([0-9]{4})", item.name) if item.is_dir() else None
        if match:
            indices.append(int(match.group(1)))
    turn_id = f"turn-{max(indices, default=0) + 1:04d}"
    turn_dir = (root / turn_id).resolve()
    if turn_dir.parent != root.resolve():
        raise ValueError("对话轮次路径无效")
    turn_dir.mkdir(exist_ok=False)
    return normalized, turn_id, turn_dir


def compiler_command(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "cad_compiler", *args],
        cwd=PART_TEMPLATES,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
        env={**os.environ, "PYTHONUTF8": "1"},
    )


def compiler_error(result: subprocess.CompletedProcess[str]) -> str:
    error = compiler_error_payload(result)
    node = f"（节点 {error['nodeId']}）" if error.get("nodeId") else ""
    code = f"[{error['code']}] " if error.get("code") else ""
    details = error.get("details")
    detail_text = f"\n详情：{json.dumps(details, ensure_ascii=False)}" if details else ""
    return f"{code}{error.get('message', '编译器没有返回错误信息')}{node}{detail_text}"


def compiler_error_payload(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    raw = (result.stderr or result.stdout or "编译器没有返回错误信息")[-12000:]
    try:
        payload = json.loads(raw)
        error = payload.get("error", {})
        return error if isinstance(error, dict) else {"message": raw}
    except json.JSONDecodeError:
        return {"message": raw}


def run_template_preview(data: dict[str, Any]) -> dict[str, Any]:
    bundle = validate_bundle(data.get("bundle"))
    job_id, job_dir = create_preview_job("preview")
    staged_template = job_dir / "template"
    write_bundle(staged_template, bundle)
    request = request_from_bundle(
        bundle,
        data.get("parameters"),
        data.get("material"),
        instance_id=str(data.get("instanceId") or "") or None,
        instance_information=data.get("instanceInformation"),
    )
    request_path = job_dir / "parameters.json"
    glb_path = job_dir / "preview.glb"
    write_json(request_path, request)
    result = compiler_command(
        "preview", "--template", str(staged_template), "--parameters", str(request_path), "--glb", str(glb_path)
    )
    if result.returncode != 0 or not glb_path.is_file():
        detail = compiler_error(result)
        shutil.rmtree(job_dir, ignore_errors=True)
        raise ValueError(f"声明式预览生成失败：{detail}")
    payload = json.loads(result.stdout)
    return {
        "ok": True,
        "jobId": job_id,
        "glb": f"/preview/{job_id}/preview.glb",
        "expiresIn": PREVIEW_TTL_SECONDS,
        "stdout": json.dumps(payload.get("validation", {}), ensure_ascii=False, indent=2),
        "validation": payload.get("validation", {}),
        "interfaceDocument": payload.get("interfaces", {"schemaVersion": "1.0", "interfaces": []}),
        "parameterStates": payload.get("parameterStates", {}),
    }


def run_conversation_preview(data: dict[str, Any]) -> dict[str, Any]:
    bundle = validate_bundle(data.get("bundle"))
    conversation_id, turn_id, turn_dir = create_conversation_turn(str(data.get("conversationId") or ""))
    staged_template = turn_dir / "template"
    write_bundle(staged_template, bundle)
    request = request_from_bundle(bundle, data.get("parameters"), data.get("material"))
    request_path = turn_dir / "request.json"
    glb_path = turn_dir / "preview.glb"
    write_json(request_path, request)
    result = compiler_command(
        "preview", "--template", str(staged_template), "--parameters", str(request_path), "--glb", str(glb_path)
    )
    if result.returncode != 0 or not glb_path.is_file():
        detail = compiler_error(result)
        shutil.rmtree(turn_dir, ignore_errors=True)
        raise ValueError(f"本轮过程预览生成失败：{detail}")
    payload = json.loads(result.stdout)
    interface_document = payload.get("interfaces", {"schemaVersion": "1.0", "interfaces": []})
    write_json(turn_dir / "interfaces.json", interface_document)
    write_json(turn_dir / "parameter-states.json", payload.get("parameterStates", {}))
    created_at = datetime.now(timezone.utc).isoformat()
    candidate = data.get("candidate") if isinstance(data.get("candidate"), dict) else {}
    if candidate:
        write_json(turn_dir / "candidate.json", candidate)
    metadata = {
        "schemaVersion": "1.0",
        "conversationId": conversation_id,
        "turnId": turn_id,
        "createdAt": created_at,
        "templateId": bundle["templateJson"]["templateId"],
        "bundleHash": bundle_hash(bundle),
        "generationStatus": "candidate",
        "previewStatus": "passed",
        "admissionStatus": "notRun",
        "prompt": str(data.get("prompt") or "")[:20000],
        "summary": str(data.get("summary") or "")[:2000],
        "responseId": str(data.get("responseId") or "")[:256],
        "glb": f"/conversation-preview/{conversation_id}/{turn_id}/preview.glb",
        "interfaces": f"/conversation-preview/{conversation_id}/{turn_id}/interfaces.json",
        "parameterStates": f"/conversation-preview/{conversation_id}/{turn_id}/parameter-states.json",
    }
    write_json(turn_dir / "turn.json", metadata)
    return {
        "ok": True,
        **metadata,
        "validation": payload.get("validation", {}),
    }


def list_conversation_turns(conversation_id: str) -> dict[str, Any]:
    normalized = conversation_id.strip().lower()
    if not SAFE_CONVERSATION_ID.fullmatch(normalized):
        raise ValueError("对话编号无效")
    root = (CONVERSATION_PREVIEW_ROOT / normalized).resolve()
    if root.parent != CONVERSATION_PREVIEW_ROOT.resolve() or not root.is_dir():
        return {"conversationId": normalized, "turns": []}
    turns = []
    for directory in sorted((item for item in root.iterdir() if item.is_dir()), key=lambda item: item.name):
        metadata = load_json(directory / "turn.json", {}) or {}
        if metadata.get("turnId") == directory.name:
            turns.append(metadata)
    return {"conversationId": normalized, "turns": turns}


def run_template_admission(data: dict[str, Any]) -> dict[str, Any]:
    bundle = validate_bundle(data.get("bundle"))
    if str(PART_TEMPLATES) not in sys.path:
        sys.path.insert(0, str(PART_TEMPLATES))
    from cad_compiler.admission import build_admission_cases

    cases = build_admission_cases(
        bundle["templateJson"],
        data.get("parameters") if isinstance(data.get("parameters"), dict) else {},
        data.get("material") if isinstance(data.get("material"), dict) else {},
    )
    job_id, job_dir = create_preview_job("admit")
    staged_template = job_dir / "template"
    write_bundle(staged_template, bundle)
    compiled_cases: list[str] = []
    guarded_cases: list[str] = []
    nominal_payload: dict[str, Any] = {}
    try:
        for index, case in enumerate(cases):
            request = request_from_bundle(bundle, case["parameters"], case["material"])
            request_path = job_dir / f"request-{index:02d}.json"
            glb_path = job_dir / ("preview.glb" if index == 0 else f"case-{index:02d}.glb")
            write_json(request_path, request)
            result = compiler_command(
                "preview", "--template", str(staged_template), "--parameters", str(request_path), "--glb", str(glb_path)
            )
            if result.returncode != 0 or not glb_path.is_file():
                error = compiler_error_payload(result)
                if index > 0 and error.get("code") == "PARAMETER_VALIDATION_FAILED":
                    guarded_cases.append(case["name"])
                    continue
                raise ValueError(f"准入用例 {case['name']} 失败：{compiler_error(result)}")
            compiled_cases.append(case["name"])
            if index == 0:
                nominal_payload = json.loads(result.stdout)
            else:
                glb_path.unlink(missing_ok=True)
    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    return {
        "ok": True,
        "jobId": job_id,
        "glb": f"/preview/{job_id}/preview.glb",
        "caseCount": len(cases),
        "compiledCases": compiled_cases,
        "guardedCases": guarded_cases,
        "validation": nominal_payload.get("validation", {}),
    }


def run_cad_validation(step_path: Path, output_dir: Path, public_base: str) -> dict[str, Any]:
    if not CAD_SKILL.exists():
        return {"ok": False, "note": "未找到 CAD 技能运行器"}
    env = {**os.environ, "PYTHONUTF8": "1"}
    inspect = subprocess.run(
        [sys.executable, str(CAD_SKILL / "inspect"), "refs", str(step_path), "--facts"],
        cwd=output_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
        env=env,
    )
    before = set(output_dir.glob("cad-snapshot*.png"))
    snapshot_path = output_dir / "cad-snapshot.png"
    snapshot = subprocess.run(
        [sys.executable, str(CAD_SKILL / "snapshot"), "--input", str(step_path), "--output", str(snapshot_path), "--appearance", "workbench"],
        cwd=output_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        env=env,
    )
    created = sorted(set(output_dir.glob("cad-snapshot*.png")) - before, key=lambda item: item.stat().st_mtime)
    snapshot_file = created[-1] if created else next(iter(sorted(output_dir.glob("cad-snapshot*.png"))), None)
    return {
        "ok": inspect.returncode == 0 and snapshot.returncode == 0,
        "inspection": (inspect.stdout or inspect.stderr)[-3000:],
        "snapshot": f"{public_base}/{snapshot_file.name}" if snapshot_file else "",
        "note": "已对编译器 STEP 执行几何事实检查与快照验证。",
    }


def run_temporary_verification(data: dict[str, Any]) -> dict[str, Any]:
    bundle = validate_bundle(data.get("bundle"))
    job_id, job_dir = create_preview_job("verify")
    staged_template = job_dir / "template"
    output_dir = job_dir / "output"
    write_bundle(staged_template, bundle)
    request = request_from_bundle(
        bundle,
        data.get("parameters"),
        data.get("material"),
        instance_id=str(data.get("instanceId") or "") or None,
        instance_information=data.get("instanceInformation"),
    )
    request_path = job_dir / "instance-request.json"
    write_json(request_path, request)
    result = compiler_command(
        "instance", "--template", str(staged_template), "--instance", str(request_path), "--output-dir", str(output_dir)
    )
    if result.returncode != 0:
        detail = compiler_error(result)
        shutil.rmtree(job_dir, ignore_errors=True)
        raise ValueError(f"声明式实例生成失败：{detail}")
    step_path = output_dir / "model.step"
    glb_path = output_dir / "model.glb"
    report_path = output_dir / "validation-report.json"
    interfaces_path = output_dir / "interfaces.json"
    if not step_path.is_file() or not glb_path.is_file():
        raise ValueError("编译器未产生完整 STEP 和 GLB")
    public_base = f"/preview/{job_id}/output"
    cad = run_cad_validation(step_path, output_dir, public_base)
    return {
        "ok": True,
        "jobId": job_id,
        "stdout": result.stdout[-12000:],
        "stderr": result.stderr[-12000:],
        "glb": f"{public_base}/model.glb",
        "step": f"{public_base}/model.step",
        "instance": f"{public_base}/instance.json",
        "interfaces": f"{public_base}/interfaces.json",
        "interfaceDocument": load_json(interfaces_path, {"schemaVersion": "1.0", "interfaces": []}),
        "parameterStates": (load_json(output_dir / "instance.json", {}) or {}).get("parameterStates", {}),
        "report": load_json(report_path, {}),
        "reportUrl": f"{public_base}/validation-report.json",
        "cad": cad,
    }


def preflight_generated_draft(
    draft: dict[str, Any],
    *,
    conversation_id: str,
    prompt: str,
    response_id: str,
) -> dict[str, Any]:
    bundle = validate_bundle(draft)
    result = run_conversation_preview({
        "bundle": bundle,
        "parameters": draft.get("testParameters", {}),
        "material": draft.get("testMaterial", {}),
        "conversationId": conversation_id,
        "prompt": prompt,
        "summary": draft.get("summary", ""),
        "responseId": response_id,
        "candidate": draft,
    })
    return {
        "ok": True,
        "generationStatus": "candidate",
        "previewStatus": "passed",
        "admissionStatus": "notRun",
        "turnPreview": {
            key: result[key]
            for key in ("conversationId", "turnId", "createdAt", "glb", "interfaces", "parameterStates", "bundleHash")
        },
    }


def history_root(target: Path) -> Path:
    return target / HISTORY_DIR


def history_state(target: Path) -> dict[str, Any]:
    return load_json(history_root(target) / "state.json", {}) or {}


def write_history_state(target: Path, state: dict[str, Any]) -> None:
    write_json(history_root(target) / "state.json", state)


def create_version_snapshot(target: Path, bundle: dict[str, Any], readme: str, process: dict[str, Any]) -> dict[str, Any]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    content = json.dumps(bundle, sort_keys=True, ensure_ascii=False)
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()[:10]
    version_id = f"v-{stamp}-{content_hash}"
    version_dir = history_root(target) / "versions" / version_id
    version_dir.mkdir(parents=True, exist_ok=False)
    write_bundle(version_dir, bundle)
    (version_dir / "README.md").write_text(readme, encoding="utf-8")
    clean_process = dict(process) if isinstance(process, dict) else {"kind": "manual-save"}
    analysis = clean_process.pop("analysis", None)
    if isinstance(analysis, dict):
        validate_analysis_document(analysis)
        write_json(version_dir / "part-analysis.json", analysis)
        clean_process["analysisFile"] = "part-analysis.json"
    saved_images = []
    for index, item in enumerate(clean_process.pop("images", []) or [], 1):
        if not isinstance(item, dict):
            continue
        data_url = str(item.get("dataUrl") or "")
        if not data_url.startswith("data:image/"):
            continue
        try:
            extension = data_url.split("/", 1)[1].split(";", 1)[0].replace("jpeg", "jpg")
            raw = base64.b64decode(data_url.split(",", 1)[1], validate=True)
            filename = f"reference-{index:02d}.{extension}"
            (version_dir / filename).write_bytes(raw)
            saved_images.append({"name": item.get("name") or filename, "description": item.get("description", ""), "file": filename})
        except (IndexError, ValueError):
            continue
    clean_process["images"] = saved_images
    clean_process.update({
        "versionId": version_id,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "contentHash": content_hash,
    })
    write_json(version_dir / "process.json", clean_process)
    state = history_state(target)
    state["activeVersionId"] = version_id
    if clean_process.get("responseId"):
        state["headResponseId"] = clean_process["responseId"]
    elif clean_process.get("resetConversation"):
        state["headResponseId"] = ""
    write_history_state(target, state)
    return {"id": version_id, "createdAt": clean_process["createdAt"], "kind": clean_process.get("kind", "manual-save")}


def write_template(data: dict[str, Any]) -> dict[str, Any]:
    bundle = validate_bundle(data.get("bundle"))
    admission = run_template_admission({
        "bundle": bundle,
        "parameters": data.get("parameters", {}),
        "material": data.get("material", {}),
    })
    template = bundle["templateJson"]
    target = template_dir(str(template["templateId"]))
    target.mkdir(parents=True, exist_ok=True)
    write_bundle(target, bundle)
    write_json(admission_report_path(target), admission_report_payload(bundle, admission))
    readme = str(data.get("readme") or f"# {template.get('name', template['templateId'])}\n\nGenerated by Declarative Part Template Studio.\n")
    (target / "README.compiler.md").write_text(readme, encoding="utf-8")
    version = create_version_snapshot(target, bundle, readme, data.get("process") or {"kind": "manual-save"})
    return {
        "ok": True,
        "templateId": template["templateId"],
        "path": str(target),
        "version": version,
        "admission": {key: admission[key] for key in ("caseCount", "compiledCases", "guardedCases")},
        "historyState": history_state(target),
    }


def list_history(template_id: str) -> dict[str, Any]:
    target = template_dir(template_id)
    items = []
    versions_root = history_root(target) / "versions"
    if versions_root.exists():
        for folder in sorted((item for item in versions_root.iterdir() if item.is_dir()), reverse=True):
            process = load_json(folder / "process.json", {}) or {}
            template = load_json(folder / "template.json", {}) or {}
            items.append({
                "id": folder.name,
                "createdAt": process.get("createdAt", ""),
                "kind": process.get("kind", "manual-save"),
                "prompt": process.get("prompt", ""),
                "summary": process.get("summary", ""),
                "templateName": template.get("name", template_id),
                "version": template.get("templateVersion", ""),
                "hasAnalysis": (folder / "part-analysis.json").is_file(),
            })
    return {"items": items, "state": history_state(target)}


def restore_version(data: dict[str, Any]) -> dict[str, Any]:
    template_id = str(data.get("templateId") or "")
    version_id = str(data.get("versionId") or "")
    if not re.fullmatch(r"v-[A-Za-z0-9-]+", version_id):
        raise ValueError("版本编号无效")
    target = template_dir(template_id)
    source = history_root(target) / "versions" / version_id
    bundle = validate_bundle(load_bundle(source))
    admission = run_template_admission({"bundle": bundle})
    write_bundle(target, bundle)
    write_json(admission_report_path(target), admission_report_payload(bundle, admission))
    readme = (source / "README.md").read_text(encoding="utf-8") if (source / "README.md").is_file() else ""
    analysis = load_json(source / "part-analysis.json")
    process = {"kind": "restore", "restoredFrom": version_id, "summary": f"已恢复至 {version_id}"}
    if isinstance(analysis, dict):
        validate_analysis_document(analysis)
        process["analysis"] = analysis
    restored = create_version_snapshot(target, bundle, readme, process)
    return {"ok": True, **bundle, "analysis": analysis, "version": restored, "historyState": history_state(target)}


def response_text(response: dict[str, Any]) -> str:
    if isinstance(response.get("output_text"), str):
        return response["output_text"]
    for item in response.get("output", []):
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"}:
                return content.get("text", "")
    return ""


def call_llm_api(body: dict[str, Any], timeout: int) -> dict[str, Any]:
    request = urllib.request.Request(
        SETTINGS["url"],
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {SETTINGS['key']}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace").strip()
        raise ValueError(f"中转服务返回 HTTP {error.code}" + (f"：{detail[:600]}" if detail else "")) from error
    except Exception as error:
        raise ValueError(f"无法连接中转服务：{error}") from error


LLM_INSTRUCTION = """你是工业货架零部件声明式 CAD 模板设计器。只返回严格 JSON，不要 Markdown。不得返回 generator.py、Python 源码或任何可执行内容。

下方“编译器机器契约”是唯一权威协议，不得猜测输入名、参数名或表达式格式。常量直接写 JSON 标量；参数引用使用 {"ref":"参数名"}；运算使用 {"op":"运算名","args":[...]}。geometryJson 必须是无环图且遵守 bodyPolicy。testParameters 只放 source=user 参数，testMaterial 提供全部必需材料字段。

templateJson 的每个参数必须按 source 设置统一编辑策略。source=user 必须同时声明 bindingPolicy 和 lockPolicy。实例创建时填写且上级不可覆盖的参数设置 componentBindable=false、whenBound="notAllowed"；实例可填写或由上级提供的参数设置 componentBindable=true、whenBound="parentControlled"、bindingMode="optional"；装配时必须由直接上级提供的参数设置 componentBindable=true、whenBound="parentControlled"、bindingMode="required"。source=material 只声明 lockPolicy，不得声明 bindingPolicy。source=template 和 source=computed 均不得声明这两种策略。lockPolicy.lockAt 只能是 instancePublished、componentPublished、manufacturingReleased 或 never，changeAction 固定为 newRevision。实例填写完成后即固定的参数使用 instancePublished；长度、跨距适配尺寸等可以由上级组件在生成实例时提供，但不得原地修改已发布实例；截面、工艺和材料参数通常不由组件绑定。参数影响范围由编译器从 geometryJson、interfacesJson、validationJson 的引用自动推导，不得自行返回或伪造 impacts、parameterStates。

templateJson 必须包含 instanceDefinition，并与 RuiWare 零部件实例页一致地定义 material（原料）、forming（成形）、processing（加工）、hardware（五金）、other（其他）、attachments（附件）六个固定分区。六个分区不得省略或使用 enabled 开关；没有加工、五金或附件时，由实例保存空数组或空对象。模板只声明字段结构、来源、默认值、必填性和 editableInInstance；具体原料记录、加工选择、五金型号、备注和附件在创建实例时填写。影响几何或由几何推导的成形字段必须使用 source=parameter 或 source=computed，并通过 parameterRef 引用 templateJson.parameters；原料快照字段使用 source=material；实例录入字段使用 source=user。加工和五金通常使用 collection=true，附件字段使用 type=file，五金库选择使用 type=libraryRef。不得把生产业务字段伪装成 geometryJson 节点。
templateJson 必须声明 materialCategory，且只能从卷材、板材、管材、型钢、五金、粉末中选择一个模板主原料类别。该字段只限定实例可选原料的类别，不得写入具体原料编号、牌号或供应商记录；不同主原料类别应生成不同模板。
templateJson.materialRequirement 用 materialType 指定方矩管、圆管、平钢板、带钢等原料类型，用 requiredProperties 引用 source=material 参数；不得绑定具体原料记录。templateJson.datumDefinitions 只定义加工、检测或装配关键基准，criticalTolerances 只定义关键参数的上下偏差，完整图纸标注仍由生产图表达。
instanceDefinition.processing.routeDefinition 定义模板固定的主制造路线、必需工序和可替代工序；实例只记录本次实际采用的设备与工艺参数。validationJson 的制造条件使用 category=manufacturing，并根据是否阻止发布设置 severity=error 或 warning。interfacesJson 的装配接口可使用 contract 声明稳定接口类型、版本、配合接口、装配角色、安装方向和关键参数；不得把承载力伪装成接口几何。质量、体积、重心等工程属性由编译器从几何和原料自动计算，不得在模板中手工伪造承载力。

先判断需求能否由 capabilities 和 operators 表达。模板开发采用多轮过程预览：只要当前已知设计意图足以形成拓扑一致的完整模型，就应使用明确列入 assumptions 的合理默认值，返回 generationStatus="candidate"、完整四份 JSON、unsupportedCapabilities=[]、clarificationQuestions=[]，使用户能看到本轮模型并继续修改。只有缺失信息会改变零件拓扑、连接关系或使任何假设都具有误导性时，才返回 generationStatus="needsClarification" 和 clarificationQuestions。需求依赖 unsupportedCapabilities 时返回 generationStatus="unsupported"。candidate 是忠实表达当前已知意图的过程版本，不是最终精确认证；最终 validated 状态只能由平台授予。不得用简化拉伸体冒充真实几何，也不得用近似几何代替不支持的能力。优先保留当前模板的参数、拓扑和几何意图。"""

ANALYSIS_INSTRUCTION = """你是工业货架零部件设计分析器。只返回严格 JSON，不要 Markdown，不得返回模板 JSON、generator.py、Python 或任何可执行内容。

本轮只分析用户文字和图片中的设计意图，不生成 CAD 模板。严格按给定 part-analysis Schema 返回完整对象。无法从证据确认的值必须标记 certainty="assumed" 或 "unknown"，不得把猜测写成 confirmed。图片中的每项识别结论必须在 evidence 中记录图片文件名、观察结果和 0 到 1 的置信度，并由参数或接口通过 evidenceRefs 引用。参数 ID 使用 lowerCamelCase；接口 ID 使用稳定英文标识。

分析时同时识别实例阶段需要填写的原料、成形、加工、五金、其他和附件信息：影响几何的内容进入 parameters 或 geometry，具体业务选项写入 assumptions/openQuestions，供后续 instanceDefinition 使用；不得把尚未确认的五金型号或工艺路线写成 confirmed。

source=user 参数可声明 componentBindable；source=material/template/computed 的 componentBindable 必须为 false。user/material 的 lockAt 使用 instancePublished、componentPublished、manufacturingReleased 或 never；template/computed 使用 derived。实例创建时填写后固定的参数使用 instancePublished。computed 参数可在 formula 中描述推导关系，但不要生成编译器表达式。reviewStatus 必须返回 draft。缺少但会改变拓扑或连接关系的信息列入 openQuestions；合理过程假设列入 assumptions；编译器可能不支持的能力列入 unsupportedCapabilities。"""


def validate_analysis_document(payload: Any, *, require_confirmed: bool = False) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("分析文件必须是 JSON 对象")
    from jsonschema import Draft202012Validator

    schema = load_json(ANALYSIS_SCHEMA_PATH)
    errors = sorted(Draft202012Validator(schema).iter_errors(payload), key=lambda item: list(item.absolute_path))
    if errors:
        error = errors[0]
        path = ".".join(str(item) for item in error.absolute_path) or "$"
        raise ValueError(f"part-analysis.json 不符合 Schema：{path}：{error.message}")
    if str(PART_TEMPLATES) not in sys.path:
        sys.path.insert(0, str(PART_TEMPLATES))
    from cad_compiler.standards import CATEGORY_TAXONOMY

    category = payload["part"]["category"]
    sub_category = payload["part"]["subCategory"]
    if category not in CATEGORY_TAXONOMY or sub_category not in CATEGORY_TAXONOMY[category]:
        raise ValueError(f"part-analysis.json 分类无效：{category} / {sub_category}")
    parameter_ids = [item["id"] for item in payload["parameters"]]
    if len(parameter_ids) != len(set(parameter_ids)):
        raise ValueError("part-analysis.json 参数 ID 不能重复")
    interface_ids = [item["id"] for item in payload["interfaces"]]
    if len(interface_ids) != len(set(interface_ids)):
        raise ValueError("part-analysis.json 接口 ID 不能重复")
    evidence_ids = [item["id"] for item in payload["evidence"]]
    if len(evidence_ids) != len(set(evidence_ids)):
        raise ValueError("part-analysis.json 证据 ID 不能重复")
    known_evidence = set(evidence_ids)
    for parameter in payload["parameters"]:
        source = parameter["source"]
        if source != "user" and parameter["componentBindable"]:
            raise ValueError(f"分析参数 {parameter['id']} 只有 source=user 才能组件绑定")
        expected_derived = source in {"template", "computed"}
        if (parameter["lockAt"] == "derived") != expected_derived:
            raise ValueError(f"分析参数 {parameter['id']} 的 lockAt 与 source 不一致")
        minimum, maximum, default = parameter.get("min"), parameter.get("max"), parameter.get("default")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError(f"分析参数 {parameter['id']} 的 min 不能大于 max")
        if isinstance(default, (int, float)) and not isinstance(default, bool):
            if minimum is not None and default < minimum:
                raise ValueError(f"分析参数 {parameter['id']} 的默认值小于 min")
            if maximum is not None and default > maximum:
                raise ValueError(f"分析参数 {parameter['id']} 的默认值大于 max")
        unknown = sorted(set(parameter["evidenceRefs"]) - known_evidence)
        if unknown:
            raise ValueError(f"分析参数 {parameter['id']} 引用了未知证据：{', '.join(unknown)}")
    for interface in payload["interfaces"]:
        unknown = sorted(set(interface["evidenceRefs"]) - known_evidence)
        if unknown:
            raise ValueError(f"分析接口 {interface['id']} 引用了未知证据：{', '.join(unknown)}")
    if require_confirmed and payload["reviewStatus"] != "confirmed":
        raise ValueError("分析文件尚未由用户确认")
    return payload


def analysis_summary(payload: dict[str, Any]) -> str:
    return f"{payload['part']['name']}：{len(payload['parameters'])} 个参数，{len(payload['interfaces'])} 个接口，{len(payload['openQuestions'])} 个待确认问题"


def validate_analysis_request(data: dict[str, Any]) -> dict[str, Any]:
    analysis = validate_analysis_document(data.get("analysis"))
    return {"ok": True, "analysis": analysis, "summary": analysis_summary(analysis)}


def codex_analyze(data: dict[str, Any]) -> dict[str, Any]:
    if not SETTINGS["key"]:
        raise ValueError("未配置 API Key，请在页面右上角打开 API 配置")
    prompt = str(data.get("prompt") or "").strip()
    images = (data.get("images") or [])[:8]
    if not prompt and not images:
        raise ValueError("请填写零部件需求或上传参考图片")
    schema = load_json(ANALYSIS_SCHEMA_PATH)
    if str(PART_TEMPLATES) not in sys.path:
        sys.path.insert(0, str(PART_TEMPLATES))
    from cad_compiler.standards import CATEGORY_TAXONOMY

    content: list[dict[str, Any]] = [{
        "type": "input_text",
        "text": ANALYSIS_INSTRUCTION + "\n允许的零部件分类：\n" + json.dumps({key: list(value) for key, value in CATEGORY_TAXONOMY.items()}, ensure_ascii=False) + "\npart-analysis Schema：\n" + json.dumps(schema, ensure_ascii=False, separators=(",", ":")) + "\n用户需求：\n" + prompt + "\n图片说明：\n" + json.dumps([{"name": item.get("name", ""), "description": item.get("description", "")} for item in images if isinstance(item, dict)], ensure_ascii=False),
    }]
    for image in images:
        data_url = image.get("dataUrl") if isinstance(image, dict) else image
        if isinstance(data_url, str) and data_url.startswith("data:image/"):
            content.append({"type": "input_image", "image_url": data_url})
    body = {
        "model": SETTINGS["model"],
        "input": [{"role": "user", "content": content}],
        "max_output_tokens": max(2000, min(24000, int(data.get("maxOutputTokens") or 8000))),
        "store": True,
    }
    raw = call_llm_api(body, 600)
    text = response_text(raw).strip().removeprefix("```json").removesuffix("```").strip()
    try:
        analysis = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("模型没有返回有效的分析 JSON") from error
    analysis["schemaVersion"] = "1.0"
    analysis["analysisId"] = f"analysis-{uuid.uuid4().hex[:16]}"
    analysis["reviewStatus"] = "draft"
    analysis["generatedAt"] = datetime.now(timezone.utc).isoformat()
    analysis.pop("confirmedAt", None)
    validate_analysis_document(analysis)
    return {"ok": True, "analysis": analysis, "responseId": raw.get("id", ""), "summary": analysis_summary(analysis)}


def codex_refine_analysis(data: dict[str, Any]) -> dict[str, Any]:
    if not SETTINGS["key"]:
        raise ValueError("未配置 API Key，请在页面右上角打开 API 配置")
    current = validate_analysis_document(data.get("analysis"))
    answers = data.get("answers") if isinstance(data.get("answers"), list) else []
    corrections = str(data.get("corrections") or "").strip()
    clean_answers = []
    for item in answers:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "").strip()
        answer = str(item.get("answer") or "").strip()
        if question and answer:
            clean_answers.append({"question": question, "answer": answer})
    if not clean_answers and not corrections:
        raise ValueError("请至少回答一个问题或填写其他校正内容")
    schema = load_json(ANALYSIS_SCHEMA_PATH)
    if str(PART_TEMPLATES) not in sys.path:
        sys.path.insert(0, str(PART_TEMPLATES))
    from cad_compiler.standards import CATEGORY_TAXONOMY

    prompt = ANALYSIS_INSTRUCTION + """

下面是用户对分析结果的校正。用户答案是权威证据：把答案写入 evidence，source 使用 user；同步修正参数、材料、拓扑或接口，并将已解决问题从 openQuestions 删除。未回答的问题继续保留。不得生成模板，只返回修订后的完整分析 JSON，reviewStatus 仍为 draft。"""
    body = {
        "model": SETTINGS["model"],
        "input": [{"role": "user", "content": [{"type": "input_text", "text": prompt + "\n允许的零部件分类：\n" + json.dumps({key: list(value) for key, value in CATEGORY_TAXONOMY.items()}, ensure_ascii=False) + "\npart-analysis Schema：\n" + json.dumps(schema, ensure_ascii=False, separators=(",", ":")) + "\n当前分析：\n" + json.dumps(current, ensure_ascii=False) + "\n问题答案：\n" + json.dumps(clean_answers, ensure_ascii=False) + "\n其他校正：\n" + corrections}]}],
        "max_output_tokens": max(2000, min(24000, int(data.get("maxOutputTokens") or 8000))),
        "store": True,
    }
    raw = call_llm_api(body, 600)
    text = response_text(raw).strip().removeprefix("```json").removesuffix("```").strip()
    try:
        analysis = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("模型没有返回有效的分析 JSON") from error
    analysis["schemaVersion"] = "1.0"
    analysis["analysisId"] = current["analysisId"]
    analysis["reviewStatus"] = "draft"
    analysis["generatedAt"] = current["generatedAt"]
    analysis.pop("confirmedAt", None)
    validate_analysis_document(analysis)
    return {"ok": True, "analysis": analysis, "responseId": raw.get("id", ""), "summary": analysis_summary(analysis)}


def compiler_contract_text() -> str:
    if str(PART_TEMPLATES) not in sys.path:
        sys.path.insert(0, str(PART_TEMPLATES))
    from cad_compiler.contract import compiler_contract

    return json.dumps(compiler_contract(), ensure_ascii=False, separators=(",", ":"))


class UnsupportedCapabilityError(ValueError):
    pass


class NeedsClarificationError(ValueError):
    pass


def validate_generated_envelope(draft: Any) -> dict[str, Any]:
    if not isinstance(draft, dict):
        raise ValueError("模型返回结果必须是 JSON 对象")
    status = draft.get("generationStatus")
    common = {"generationStatus", "summary", "unsupportedCapabilities", "clarificationQuestions", "assumptions"}
    candidate_fields = common | {
        "templateJson", "geometryJson", "validationJson", "interfacesJson",
        "readme", "testParameters", "testMaterial",
    }
    if status not in {"candidate", "needsClarification", "unsupported"}:
        raise ValueError("generationStatus 必须是 candidate、needsClarification 或 unsupported")
    required = candidate_fields if status == "candidate" else common
    missing = sorted(required - set(draft))
    extra = sorted(set(draft) - required)
    if missing or extra:
        raise ValueError(f"模型返回字段不符合契约；缺少={missing}，额外={extra}")
    if not isinstance(draft["summary"], str):
        raise ValueError("summary 必须是字符串")
    if not isinstance(draft["assumptions"], list) or not all(isinstance(item, str) for item in draft["assumptions"]):
        raise ValueError("assumptions 必须是字符串数组")
    if status == "unsupported":
        capabilities = draft.get("unsupportedCapabilities")
        if not isinstance(capabilities, list) or not capabilities or not all(isinstance(item, str) for item in capabilities):
            raise ValueError("unsupported 结果必须列出 unsupportedCapabilities")
        if draft["clarificationQuestions"] != []:
            raise ValueError("unsupported 结果的 clarificationQuestions 必须为空数组")
        summary = str(draft.get("summary") or "当前编译器能力不足")
        raise UnsupportedCapabilityError(f"{summary}；缺少能力：{', '.join(capabilities)}")
    if status == "needsClarification":
        questions = draft.get("clarificationQuestions")
        if not isinstance(questions, list) or not questions or not all(isinstance(item, str) for item in questions):
            raise ValueError("needsClarification 结果必须提供 clarificationQuestions")
        if draft["unsupportedCapabilities"] != []:
            raise ValueError("needsClarification 结果的 unsupportedCapabilities 必须为空数组")
        summary = str(draft.get("summary") or "需要补充设计信息")
        raise NeedsClarificationError(f"{summary}；需要确认：{'；'.join(questions)}")
    if draft["unsupportedCapabilities"] != [] or draft["clarificationQuestions"] != []:
        raise ValueError("candidate 结果的 unsupportedCapabilities 和 clarificationQuestions 必须为空数组")
    if not isinstance(draft["readme"], str):
        raise ValueError("readme 必须是字符串")
    if not isinstance(draft["testParameters"], dict) or not isinstance(draft["testMaterial"], dict):
        raise ValueError("testParameters 和 testMaterial 必须是对象")
    return draft


def codex_generate(data: dict[str, Any]) -> dict[str, Any]:
    if not SETTINGS["key"]:
        raise ValueError("未配置 API Key，请在页面右上角打开 API 配置")
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("请填写零部件需求或修改提示词")
    current = data.get("current") if isinstance(data.get("current"), dict) else {}
    analysis = data.get("analysis")
    analysis_context = ""
    if analysis is not None:
        validated_analysis = validate_analysis_document(analysis, require_confirmed=True)
        analysis_context = "\n用户已确认的设计分析（权威输入，不得擅自改变 confirmed 内容；发生冲突时必须说明）：\n" + json.dumps(validated_analysis, ensure_ascii=False, separators=(",", ":"))
    contract = compiler_contract_text()
    content: list[dict[str, Any]] = [{
        "type": "input_text",
        "text": LLM_INSTRUCTION + analysis_context + "\n编译器机器契约：\n" + contract + "\n用户需求：\n" + prompt + "\n当前模板包：\n" + json.dumps(current, ensure_ascii=False)[:120000],
    }]
    for image in (data.get("images") or [])[:8]:
        data_url = image.get("dataUrl") if isinstance(image, dict) else image
        if isinstance(data_url, str) and data_url.startswith("data:image/"):
            content.append({"type": "input_image", "image_url": data_url})
    max_tokens = max(1000, min(24000, int(data.get("maxOutputTokens") or 10000)))
    body: dict[str, Any] = {
        "model": SETTINGS["model"],
        "input": [{"role": "user", "content": content}],
        "max_output_tokens": max_tokens,
        "store": True,
    }
    previous_response_id = str(data.get("previousResponseId") or "").strip()
    if previous_response_id:
        body["previous_response_id"] = previous_response_id
    try:
        raw = call_llm_api(body, 600)
    except Exception:
        if not previous_response_id:
            raise
        body.pop("previous_response_id", None)
        raw = call_llm_api(body, 600)
    text = response_text(raw).strip().removeprefix("```json").removesuffix("```").strip()
    try:
        draft = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("模型没有返回有效 JSON") from error
    try:
        validate_generated_envelope(draft)
        preflight = preflight_generated_draft(
            draft,
            conversation_id=str(data.get("conversationId") or ""),
            prompt=prompt,
            response_id=str(raw.get("id") or ""),
        )
    except (UnsupportedCapabilityError, NeedsClarificationError):
        raise
    except ValueError as first_error:
        repair = {
            "model": SETTINGS["model"],
            "input": [{"role": "user", "content": [{"type": "input_text", "text": LLM_INSTRUCTION + analysis_context + "\n编译器机器契约：\n" + contract + "\n上一版未通过编译器预检。必须依据契约返回修复后的完整 JSON，不得引入契约外语法。\n用户原始需求：\n" + prompt + "\n结构化错误：\n" + str(first_error) + "\n候选：\n" + json.dumps(draft, ensure_ascii=False)[:140000]}]}],
            "max_output_tokens": max_tokens,
            "store": True,
        }
        raw = call_llm_api(repair, 600)
        try:
            draft = json.loads(response_text(raw).strip().removeprefix("```json").removesuffix("```").strip())
            validate_generated_envelope(draft)
            preflight = preflight_generated_draft(
                draft,
                conversation_id=str(data.get("conversationId") or ""),
                prompt=prompt,
                response_id=str(raw.get("id") or ""),
            )
        except (UnsupportedCapabilityError, NeedsClarificationError):
            raise
        except (json.JSONDecodeError, ValueError) as error:
            raise ValueError(f"自动修复后仍未通过编译器预检：{error}") from error
    return {
        "ok": True,
        "draft": draft,
        "responseId": raw.get("id", ""),
        "generationStatus": preflight["generationStatus"],
        "previewStatus": preflight["previewStatus"],
        "admissionStatus": preflight["admissionStatus"],
        "turnPreview": preflight["turnPreview"],
        "preflight": preflight,
    }


def public_settings() -> dict[str, Any]:
    return {"url": SETTINGS["url"], "model": SETTINGS["model"], "configured": bool(SETTINGS["key"])}


def update_settings(data: dict[str, Any]) -> dict[str, Any]:
    url = str(data.get("url") or "").strip()
    model = str(data.get("model") or "").strip()
    key = str(data.get("key") or "").strip() or SETTINGS["key"]
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("请输入完整 API 地址")
    if not model:
        raise ValueError("模型名称不能为空")
    SETTINGS.update({"url": url, "model": model, "key": key})
    save_settings()
    return public_settings()


def test_settings() -> dict[str, Any]:
    if not SETTINGS["key"]:
        raise ValueError("API Key 不能为空")
    response = call_llm_api({"model": SETTINGS["model"], "input": "Return OK", "max_output_tokens": 16}, 30)
    return {"ok": True, "response": response_text(response)[:100]}


class Handler(BaseHTTPRequestHandler):
    server_version = "RuiWareDeclarativeStudio/1.0"

    def send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path) -> None:
        if not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = path.read_bytes()
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        cleanup_preview_cache()
        cleanup_conversation_previews()
        path = urlparse(self.path).path
        if path in {"/", "/index.html"}:
            return self.send_file(STUDIO / "index.html")
        if path == "/instance-generator.html":
            return self.send_file(STUDIO / "instance-generator.html")
        if path in {"/app.js", "/style.css", "/preview.css", "/instance-generator.js", "/instance-generator.css"}:
            return self.send_file(STUDIO / path.lstrip("/"))
        if path == "/api/templates":
            return self.send_json({"items": list_templates()})
        if path == "/api/categories":
            return self.send_json({"items": part_categories()})
        if path == "/api/settings":
            return self.send_json(public_settings())
        if path.startswith("/api/history/"):
            return self.send_json(list_history(path.removeprefix("/api/history/")))
        if path.startswith("/api/conversation/"):
            return self.send_json(list_conversation_turns(path.removeprefix("/api/conversation/")))
        if path.startswith("/api/template/"):
            target = template_dir(path.removeprefix("/api/template/"))
            return self.send_json({**load_bundle(target), "historyState": history_state(target)})
        if path.startswith("/files/"):
            target = (TEMPLATES_ROOT / path.removeprefix("/files/")).resolve()
            if target != TEMPLATES_ROOT.resolve() and TEMPLATES_ROOT.resolve() in target.parents:
                return self.send_file(target)
        if path.startswith("/preview/"):
            target = (PREVIEW_ROOT / path.removeprefix("/preview/")).resolve()
            if target != PREVIEW_ROOT.resolve() and PREVIEW_ROOT.resolve() in target.parents:
                return self.send_file(target)
        if path.startswith("/conversation-preview/"):
            target = (CONVERSATION_PREVIEW_ROOT / path.removeprefix("/conversation-preview/")).resolve()
            if target != CONVERSATION_PREVIEW_ROOT.resolve() and CONVERSATION_PREVIEW_ROOT.resolve() in target.parents:
                return self.send_file(target)
        vendor_routes = {
            "/vendor/three/": VENDOR,
            "/vendor/controls/": COMPONENT_VENDOR / "controls",
            "/vendor/loaders/": COMPONENT_VENDOR / "loaders",
            "/vendor/": COMPONENT_VENDOR,
        }
        for prefix, root in vendor_routes.items():
            if path.startswith(prefix):
                target = (root / path.removeprefix(prefix)).resolve()
                if root.resolve() in target.parents:
                    return self.send_file(target)
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 4 * 1024 * 1024:
                raise ValueError("请求体过大")
            data = json.loads(self.rfile.read(length) or b"{}")
            path = urlparse(self.path).path
            if path == "/api/save":
                return self.send_json(write_template(data), HTTPStatus.CREATED)
            if path == "/api/preview":
                return self.send_json(run_template_preview(data), HTTPStatus.CREATED)
            if path == "/api/verify":
                return self.send_json(run_temporary_verification(data), HTTPStatus.CREATED)
            if path == "/api/ai/generate":
                return self.send_json(codex_generate(data))
            if path == "/api/ai/analyze":
                return self.send_json(codex_analyze(data))
            if path == "/api/ai/refine-analysis":
                return self.send_json(codex_refine_analysis(data))
            if path == "/api/analysis/validate":
                return self.send_json(validate_analysis_request(data))
            if path == "/api/template/restore":
                return self.send_json(restore_version(data))
            if path == "/api/settings":
                return self.send_json(update_settings(data))
            if path == "/api/settings/test":
                return self.send_json(test_settings())
            self.send_error(HTTPStatus.NOT_FOUND)
        except (ValueError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
            self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except Exception as error:
            self.send_json({"error": f"服务器错误：{error}"}, HTTPStatus.INTERNAL_SERVER_ERROR)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=4261)
    args = parser.parse_args()
    load_saved_settings()
    TEMPLATES_ROOT.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Declarative Part Template Studio: http://127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
