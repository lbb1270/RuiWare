"""Standalone Part Template Studio.

Run: python server.py
Open: http://127.0.0.1:4260
"""
from __future__ import annotations

import ast
import base64
import json
import mimetypes
import os
import re
import sqlite3
import subprocess
import sys
import hashlib
import shutil
import time
import uuid
import urllib.request
import urllib.error
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import win32crypt

ROOT = Path(__file__).resolve().parent.parent
STUDIO = Path(__file__).resolve().parent
VENDOR = ROOT.parent / "rack-part-designer-platform" / "vendor" / "three"
COMPONENT_VENDOR = ROOT.parent / "component-template" / "vendor"
CAD_SKILL = Path(r"C:\Users\pc\.agents\skills\cad\scripts")
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
SETTINGS = {
    "url": os.getenv("RUIWARE_CODEX_URL", "https://api.openai.com/v1/responses"),
    "key": os.getenv("OPENAI_API_KEY", ""),
    "model": os.getenv("RUIWARE_CODEX_MODEL", "gpt-5"),
}
CONFIG_PATH = STUDIO / ".api-config.json"
RUIWARE_DB = ROOT.parent / "ruiware.db"
HISTORY_DIR = ".studio-history"
PREVIEW_ROOT = STUDIO / ".preview-cache"
PREVIEW_TTL_SECONDS = 60 * 60


def load_saved_settings():
    saved = load_json(CONFIG_PATH, {}) or {}
    SETTINGS["url"] = str(saved.get("url") or SETTINGS["url"])
    SETTINGS["model"] = str(saved.get("model") or SETTINGS["model"])
    encrypted = saved.get("keyProtected")
    if isinstance(encrypted, str):
        try:
            SETTINGS["key"] = win32crypt.CryptUnprotectData(base64.b64decode(encrypted), None, None, None, 0)[1].decode("utf-8")
        except Exception:
            pass


def save_settings():
    protected = win32crypt.CryptProtectData(SETTINGS["key"].encode("utf-8"), "RuiWare Part Template Studio", None, None, None, 0)
    CONFIG_PATH.write_text(json.dumps({"url": SETTINGS["url"], "model": SETTINGS["model"], "keyProtected": base64.b64encode(protected).decode("ascii")}, indent=2), encoding="utf-8")


def part_categories():
    fallback = {"立柱类": ["立柱"], "横梁类": ["横梁"], "支撑/拉杆类": ["斜撑", "横撑", "拉杆"], "连接件类": ["柱抓", "连接件"], "附件类": ["底脚", "隔撑", "其他附件"]}
    if not RUIWARE_DB.exists():
        return fallback
    try:
        with sqlite3.connect(RUIWARE_DB) as conn:
            rows = conn.execute("SELECT category, sub_category FROM parts WHERE category IS NOT NULL ORDER BY category, sub_category").fetchall()
        tree = {}
        for category, sub_category in rows:
            tree.setdefault(category, [])
            if sub_category and sub_category not in tree[category]:
                tree[category].append(sub_category)
        return tree or fallback
    except sqlite3.Error:
        return fallback


def load_json(path: Path, fallback=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return fallback


def template_dir(template_id: str) -> Path:
    if not SAFE_ID.fullmatch(template_id):
        raise ValueError("模板编号仅支持小写字母、数字和连字符")
    target = (ROOT / template_id).resolve()
    if target.parent != ROOT.resolve():
        raise ValueError("模板路径无效")
    return target


def list_templates():
    items = []
    for directory in sorted(ROOT.iterdir()):
        if not directory.is_dir() or directory.name == "studio":
            continue
        template = load_json(directory / "template.json")
        if not isinstance(template, dict):
            continue
        examples = directory / "examples"
        items.append({
            "id": directory.name,
            "name": template.get("templateName", directory.name),
            "category": template.get("category", ""),
            "version": template.get("version", "0.1.0"),
            "parameterCount": len(template.get("parameters", {})),
            "hasGenerator": (directory / "generator.py").exists(),
            "preview": next((f"/files/{directory.name}/examples/{p.name}" for p in sorted((examples / "snapshots").glob("*.png"))), "") if examples.exists() else "",
        })
    return items


def safe_python(source: str):
    source = source.lstrip("\ufeff")
    if len(source) > 300_000:
        raise ValueError("生成器代码过长")
    tree = ast.parse(source)
    forbidden = {"os", "subprocess", "socket", "shutil", "requests", "urllib", "http"}
    blocked = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [item.name.split(".")[0] for item in node.names]
            if isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module.split(".")[0])
            blocked.update(set(names) & forbidden)
    if blocked:
        raise ValueError(
            f"生成器包含不允许的导入：{', '.join(sorted(blocked))}。"
            "请使用 pathlib.Path 处理文件路径，不要访问网络、读取环境变量或执行系统命令。"
        )


def cleanup_preview_cache() -> None:
    """Delete expired preview jobs without touching templates or instance assets."""
    if not PREVIEW_ROOT.exists():
        return
    cutoff = time.time() - PREVIEW_TTL_SECONDS
    for directory in PREVIEW_ROOT.iterdir():
        if directory.is_dir() and directory.stat().st_mtime < cutoff:
            shutil.rmtree(directory, ignore_errors=True)


def clear_preview_cache() -> None:
    """Keep only the newest temporary preview or verification job."""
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
        raise ValueError("临时模型任务路径无效")
    job_dir.mkdir()
    return job_id, job_dir


def run_template_preview(data: dict) -> dict:
    """Execute the unified temporary-GLB preview protocol.

    generator.py preview --template TEMPLATE --parameters PARAMETERS --glb OUTPUT
    """
    template = data.get("templateJson")
    source = data.get("generatorSource")
    parameters = data.get("parameters") or {}
    if not isinstance(template, dict) or not isinstance(source, str) or not source.strip():
        raise ValueError("预览需要有效的模板 JSON 与 generator.py 源码")
    if not isinstance(parameters, dict):
        raise ValueError("预览参数必须是对象")
    source = source.lstrip("\ufeff")
    safe_python(source)
    job_id, job_dir = create_preview_job("preview")
    template_path = job_dir / "template.json"
    parameters_path = job_dir / "parameters.json"
    generator_path = job_dir / "generator.py"
    glb_path = job_dir / "preview.glb"
    template_path.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    parameters_path.write_text(json.dumps(parameters, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    generator_path.write_text(source, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(generator_path), "preview", "--template", str(template_path), "--parameters", str(parameters_path), "--glb", str(glb_path)],
        cwd=job_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "生成器没有返回错误信息")[-4000:]
        shutil.rmtree(job_dir, ignore_errors=True)
        raise ValueError(f"临时 GLB 预览生成失败：{detail}")
    if not glb_path.is_file() or glb_path.stat().st_size < 20:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise ValueError("生成器 preview 命令未产生有效 preview.glb")
    return {"ok": True, "jobId": job_id, "glb": f"/preview/{job_id}/preview.glb", "expiresIn": PREVIEW_TTL_SECONDS, "stdout": result.stdout[-2000:]}


def run_temporary_verification(data: dict) -> dict:
    """Run the full instance command in a disposable job directory."""
    template = data.get("templateJson")
    source = data.get("generatorSource")
    parameters = data.get("parameters") or {}
    if not isinstance(template, dict) or not isinstance(source, str) or not source.strip():
        raise ValueError("真实模型验证需要有效的模板 JSON 与 generator.py 源码")
    if not isinstance(parameters, dict):
        raise ValueError("真实模型验证参数必须是对象")

    source = source.lstrip("\ufeff")
    safe_python(source)
    job_id, job_dir = create_preview_job("verify")
    template_id = str(template.get("templateId") or "")
    source_template_dir = template_dir(template_id) if SAFE_ID.fullmatch(template_id) else None
    default_instance = load_json(source_template_dir / "examples" / "instance-default.json", {}) if source_template_dir else {}
    instance = dict(default_instance or {})
    instance["instanceId"] = f"temporary-verify-{uuid.uuid4().hex[:12]}"
    instance["templateId"] = template_id or "temporary-template"
    instance["templateVersion"] = template.get("version", "draft")
    instance["parameters"] = {**(instance.get("parameters") or {}), **parameters}

    template_path = job_dir / "template.json"
    instance_path = job_dir / "instance.json"
    generator_path = job_dir / "generator.py"
    template_path.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    instance_path.write_text(json.dumps(instance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    generator_path.write_text(source, encoding="utf-8")

    # Existing templates use a default material beside generator.py. Stage it so the
    # full instance command still reads the current editor source, not the saved file.
    if source_template_dir:
        material = source_template_dir / "examples" / "material-default.json"
        if material.is_file():
            staged_examples = job_dir / "examples"
            staged_examples.mkdir()
            shutil.copy2(material, staged_examples / material.name)

    result = subprocess.run(
        [sys.executable, str(generator_path), "instance", "--template", str(template_path), "--instance", str(instance_path), "--output-dir", str(job_dir)],
        cwd=job_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    step_path = job_dir / "studio-output.step"
    glb_path = job_dir / "studio-output.glb"
    interfaces_path = job_dir / "studio-interfaces.json"
    report_path = job_dir / "studio-validation-report.json"
    cad = run_cad_validation(step_path, job_dir, f"/preview/{job_id}") if result.returncode == 0 and step_path.exists() else {"ok": False, "note": "未生成有效 STEP，跳过 CAD 校验"}
    return {
        "ok": result.returncode == 0 and step_path.is_file() and glb_path.is_file(),
        "jobId": job_id,
        "stdout": result.stdout[-12_000:],
        "stderr": result.stderr[-12_000:],
        "glb": f"/preview/{job_id}/{glb_path.name}" if glb_path.exists() else "",
        "step": f"/preview/{job_id}/{step_path.name}" if step_path.exists() else "",
        "interfaces": f"/preview/{job_id}/{interfaces_path.name}" if interfaces_path.exists() else "",
        "report": load_json(report_path, {}) if report_path.exists() else {},
        "reportUrl": f"/preview/{job_id}/{report_path.name}" if report_path.exists() else "",
        "cad": cad,
    }


def preflight_generated_draft(draft: dict) -> dict:
    """Prove that an LLM candidate can produce the same temporary GLB as Studio."""
    if not isinstance(draft, dict):
        raise ValueError("模型候选不是对象")
    template = draft.get("templateJson")
    source = draft.get("generatorSource")
    if not isinstance(template, dict) or not isinstance(source, str) or not source.strip():
        raise ValueError("模型候选缺少 templateJson 或 generatorSource")
    parameters = dict(template.get("defaultParameters") or {})
    test_parameters = draft.get("testParameters")
    if isinstance(test_parameters, dict):
        parameters.update({name: value for name, value in test_parameters.items() if value not in (None, "")})
    result = run_template_preview({"templateJson": template, "generatorSource": source, "parameters": parameters})
    return {"ok": True, "jobId": result["jobId"], "parameters": parameters}


def write_template(data: dict):
    template = data.get("templateJson")
    source = data.get("generatorSource")
    if not isinstance(template, dict) or not isinstance(source, str):
        raise ValueError("模板 JSON 与生成器代码不能为空")
    template_id = str(template.get("templateId") or data.get("templateId") or "")
    target = template_dir(template_id)
    safe_python(source)
    target.mkdir(parents=True, exist_ok=True)
    (target / "examples").mkdir(exist_ok=True)
    (target / "template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "generator.py").write_text(source, encoding="utf-8")
    readme = str(data.get("readme") or f"# {template.get('templateName', template_id)}\n\nGenerated by Part Template Studio.\n")
    (target / "README.md").write_text(readme, encoding="utf-8")
    version = create_version_snapshot(target, template, source, readme, data.get("process") or {"kind": "manual-save"})
    return {"ok": True, "templateId": template_id, "path": str(target), "version": version, "historyState": history_state(target)}


def history_root(target: Path) -> Path:
    return target / HISTORY_DIR


def history_state(target: Path) -> dict:
    return load_json(history_root(target) / "state.json", {}) or {}


def write_history_state(target: Path, state: dict):
    root = history_root(target)
    root.mkdir(parents=True, exist_ok=True)
    (root / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def image_extension(data_url: str) -> str:
    match = re.match(r"data:image/([a-zA-Z0-9.+-]+);base64,", data_url)
    if not match:
        return "bin"
    return {"jpeg": "jpg", "svg+xml": "svg"}.get(match.group(1).lower(), match.group(1).lower())


def create_version_snapshot(target: Path, template: dict, source: str, readme: str, process: dict) -> dict:
    """Persist an immutable, template-local iteration snapshot and its input images."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    content_hash = hashlib.sha256((json.dumps(template, sort_keys=True, ensure_ascii=False) + source).encode("utf-8")).hexdigest()[:10]
    version_id = f"v-{stamp}-{content_hash}"
    version_dir = history_root(target) / "versions" / version_id
    version_dir.mkdir(parents=True, exist_ok=False)
    (version_dir / "template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (version_dir / "generator.py").write_text(source, encoding="utf-8")
    (version_dir / "README.md").write_text(readme, encoding="utf-8")
    clean_process = dict(process) if isinstance(process, dict) else {"kind": "manual-save"}
    saved_images = []
    for index, item in enumerate(clean_process.pop("images", []) or [], 1):
        if not isinstance(item, dict):
            continue
        data_url = str(item.get("dataUrl") or "")
        if not data_url.startswith("data:image/"):
            continue
        try:
            raw = base64.b64decode(data_url.split(",", 1)[1], validate=True)
            name = f"reference-{index:02d}.{image_extension(data_url)}"
            (version_dir / name).write_bytes(raw)
            saved_images.append({"name": item.get("name") or name, "description": str(item.get("description") or ""), "file": name})
        except (IndexError, ValueError):
            continue
    clean_process["images"] = saved_images
    clean_process.update({"versionId": version_id, "createdAt": datetime.now(timezone.utc).isoformat(), "contentHash": content_hash})
    (version_dir / "process.json").write_text(json.dumps(clean_process, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    state = history_state(target)
    state["activeVersionId"] = version_id
    if clean_process.get("responseId"):
        state["headResponseId"] = clean_process["responseId"]
    elif clean_process.get("resetConversation"):
        state["headResponseId"] = ""
    write_history_state(target, state)
    return {"id": version_id, "createdAt": clean_process["createdAt"], "kind": clean_process.get("kind", "manual-save")}


def list_history(template_id: str) -> dict:
    target = template_dir(template_id)
    versions = []
    versions_root = history_root(target) / "versions"
    if versions_root.exists():
        for folder in sorted((p for p in versions_root.iterdir() if p.is_dir()), reverse=True):
            process = load_json(folder / "process.json", {}) or {}
            template = load_json(folder / "template.json", {}) or {}
            images = [{**item, "url": f"/files/{template_id}/{HISTORY_DIR}/versions/{folder.name}/{item.get('file', '')}"} for item in process.get("images", []) if item.get("file")]
            versions.append({"id": folder.name, "createdAt": process.get("createdAt", ""), "kind": process.get("kind", "manual-save"), "prompt": process.get("prompt", ""), "summary": process.get("summary", ""), "responseId": process.get("responseId", ""), "templateName": template.get("templateName", template_id), "version": template.get("version", ""), "images": images})
    return {"items": versions, "state": history_state(target)}


def restore_version(data: dict) -> dict:
    template_id, version_id = str(data.get("templateId") or ""), str(data.get("versionId") or "")
    target = template_dir(template_id)
    if not re.fullmatch(r"v-[a-zA-Z0-9-]+", version_id):
        raise ValueError("版本编号无效")
    source_dir = history_root(target) / "versions" / version_id
    template = load_json(source_dir / "template.json")
    source = (source_dir / "generator.py").read_text(encoding="utf-8") if (source_dir / "generator.py").exists() else None
    if not isinstance(template, dict) or source is None:
        raise ValueError("找不到可恢复的版本文件")
    safe_python(source)
    readme = (source_dir / "README.md").read_text(encoding="utf-8") if (source_dir / "README.md").exists() else ""
    target.mkdir(parents=True, exist_ok=True)
    (target / "template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "generator.py").write_text(source, encoding="utf-8")
    (target / "README.md").write_text(readme, encoding="utf-8")
    original_process = load_json(source_dir / "process.json", {}) or {}
    restored = create_version_snapshot(target, template, source, readme, {"kind": "restore", "restoredFrom": version_id, "summary": f"已恢复至 {version_id}", "responseId": original_process.get("responseId", ""), "images": []})
    return {"ok": True, "templateJson": template, "generatorSource": source, "version": restored, "historyState": history_state(target)}


def run_instance(data: dict):
    template_id = str(data.get("templateId") or "")
    target = template_dir(template_id)
    if not (target / "generator.py").exists():
        raise ValueError("当前模板没有 generator.py")
    original = load_json(target / "examples" / "instance-default.json", {}) or {}
    original["parameters"] = {**(original.get("parameters") or {}), **(data.get("parameters") or {})}
    original["instanceId"] = f"studio-{template_id}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    examples = target / "examples"
    instance = examples / "studio-instance.json"
    output = examples / "studio-output.step"
    glb = examples / "studio-output.glb"
    interfaces = examples / "studio-interfaces.json"
    report = examples / "studio-validation-report.json"
    instance.write_text(json.dumps(original, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    command = [
        sys.executable,
        str(target / "generator.py"),
        "instance",
        "--template",
        str(target / "template.json"),
        "--instance",
        str(instance),
        "--output-dir",
        str(examples),
    ]
    result = subprocess.run(command, cwd=target, capture_output=True, text=True, encoding="utf-8", timeout=90)
    cad = run_cad_validation(output, examples) if result.returncode == 0 and output.exists() else {"ok": False, "note": "未生成有效 STEP，跳过 CAD 校验"}
    return {
        "ok": result.returncode == 0,
        "stdout": result.stdout[-12_000:], "stderr": result.stderr[-12_000:],
        "instance": f"/files/{template_id}/examples/{instance.name}",
        "glb": f"/files/{template_id}/examples/{glb.name}" if glb.exists() else "",
        "step": f"/files/{template_id}/examples/{output.name}" if output.exists() else "",
        "interfaces": f"/files/{template_id}/examples/{interfaces.name}" if interfaces.exists() else "",
        "report": load_json(report, {}) if report.exists() else {},
        "cad": cad,
    }


def run_cad_validation(step_path: Path, output_dir: Path, public_base: str | None = None) -> dict:
    """Use the installed CAD skill for STEP facts and a verification snapshot."""
    if not CAD_SKILL.exists():
        return {"ok": False, "note": "未找到 CAD 技能运行器"}
    env = {**os.environ, "PYTHONUTF8": "1"}
    inspect = subprocess.run(
        [sys.executable, str(CAD_SKILL / "inspect"), "refs", str(step_path), "--facts"],
        cwd=output_dir, capture_output=True, text=True, encoding="utf-8", timeout=45, env=env,
    )
    before = set(output_dir.glob("studio-cad-preview*.png"))
    snapshot = subprocess.run(
        [sys.executable, str(CAD_SKILL / "snapshot"), "--input", str(step_path), "--output", str(output_dir / "studio-cad-preview.png"), "--appearance", "workbench"],
        cwd=output_dir, capture_output=True, text=True, encoding="utf-8", timeout=60, env=env,
    )
    after = sorted(set(output_dir.glob("studio-cad-preview*.png")) - before, key=lambda p: p.stat().st_mtime)
    snap = after[-1] if after else next(iter(sorted(output_dir.glob("studio-cad-preview*.png"))), None)
    return {
        "ok": inspect.returncode == 0 and snapshot.returncode == 0,
        "inspection": (inspect.stdout or inspect.stderr)[-3000:],
        "snapshot": f"{public_base}/{snap.name}" if snap and public_base else f"/files/{step_path.parent.parent.name}/examples/{snap.name}" if snap else "",
        "note": "CAD 技能已执行 STEP 几何事实检查与快照验证。",
    }


def response_text(response: dict) -> str:
    if isinstance(response.get("output_text"), str):
        return response["output_text"]
    for item in response.get("output", []):
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"}:
                return content.get("text", "")
    return ""


def call_codex_api(body: dict, timeout: int):
    """Call the configured gateway without ever returning its API key."""
    request = urllib.request.Request(
        SETTINGS["url"],
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {SETTINGS['key']}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        try:
            detail = error.read().decode("utf-8", errors="replace").strip()
        except Exception:
            detail = ""
        # Error payloads are useful for diagnosing gateway routing/model errors.
        # They are clipped and never include request headers or API keys.
        raise ValueError(f"中转服务返回 HTTP {error.code}" + (f"：{detail[:600]}" if detail else "")) from error
    except Exception as error:
        raise ValueError(f"无法连接中转服务：{error}") from error


def codex_generate(data: dict):
    key = SETTINGS["key"]
    if not key:
        raise ValueError("未配置 OPENAI_API_KEY；请在启动 Studio 的终端中设置该环境变量")
    current = data.get("current") if isinstance(data.get("current"), dict) else {}
    prompt = str(data.get("prompt") or "")
    if not prompt.strip():
        raise ValueError("请填写零部件需求或修改提示词")
    instruction = """你是工业货架零部件模板代码生成器。返回严格 JSON，不要 Markdown。JSON 必须有：summary(string), templateJson(object), generatorSource(string), readme(string), testParameters(object), assumptions(array)。templateJson 必须包含 templateId、templateName、category、version、parameters、defaultParameters。不要使用网络、subprocess 或系统命令。优先保留当前模板的字段与参数规则。

generator.py 必须实现统一命令行协议：
1. 临时预览：generator.py preview --template TEMPLATE_JSON --parameters PARAMETERS_JSON --glb OUTPUT_GLB
   只生成临时 GLB，不生成 STEP、接口文件、验证报告或实例资产；必须与正式实例复用参数解析、约束和核心几何构造。
2. 正式实例：generator.py instance --template TEMPLATE_JSON --instance INSTANCE_JSON --output-dir OUTPUT_DIR
3. preview 必须适用于任意新零部件类型，不得依赖 Studio 前端按类型猜测几何。
4. templateJson 的每个参数必须包含 instancePolicy，值为 editable、frozen 或 derived。
5. generator.py 的安全约束：禁止导入 os、subprocess、socket、shutil、requests、urllib、http（包含 from ... import ... 形式）。
   文件路径只能使用 pathlib.Path；不得读取环境变量、执行系统命令、访问网络或下载资源。
   生成前自行检查 import 列表，若已有旧代码含上述模块，必须移除或改写后再返回。"""
    content = [{"type": "input_text", "text": instruction + "\n用户需求：\n" + prompt + "\n当前模板：\n" + json.dumps(current, ensure_ascii=False)[:80_000]}]
    image_notes = []
    for index, image in enumerate((data.get("images") or [])[:8], 1):
        data_url = image.get("dataUrl") if isinstance(image, dict) else image
        description = image.get("description", "") if isinstance(image, dict) else ""
        if isinstance(data_url, str) and data_url.startswith("data:image/"):
            content.append({"type": "input_image", "image_url": data_url})
            image_notes.append(f"参考图 {index} 的人工说明：{description or '未提供，请根据图像识别'}")
    if image_notes:
        content[0]["text"] += "\n" + "\n".join(image_notes)
    # Code/template output is substantially longer than the lightweight connection test.
    # Keep the response ID so later edits can continue this exact design conversation.
    max_tokens = max(1000, min(24000, int(data.get("maxOutputTokens") or 8000)))
    body = {"model": SETTINGS["model"], "input": [{"role": "user", "content": content}], "max_output_tokens": max_tokens, "store": True}
    previous_response_id = str(data.get("previousResponseId") or "").strip()
    if previous_response_id:
        body["previous_response_id"] = previous_response_id
    continued = bool(previous_response_id)
    try:
        raw = call_codex_api(body, 600)
    except Exception as error:
        # Gateways can expire or decline a stored response ID. The complete local
        # template is already included in `current`, so retry once as a fresh turn.
        if not previous_response_id:
            raise ValueError(f"Codex 代理调用失败：{error}") from error
        body.pop("previous_response_id", None)
        try:
            raw = call_codex_api(body, 600)
            continued = False
        except Exception as retry_error:
            raise ValueError(f"Codex 代理调用失败：{retry_error}") from retry_error
    text = response_text(raw).strip().removeprefix("```json").removesuffix("```").strip()
    try:
        draft = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("模型没有返回有效 JSON，请缩短提示词后重试") from error
    try:
        preflight = preflight_generated_draft(draft)
    except ValueError as preflight_error:
        repair_text = f"""{instruction}

上一版候选代码未通过 Studio 临时 GLB 预检。请修复后返回完整严格 JSON，不要解释、不要 Markdown。
预检错误：{preflight_error}
上一版候选：
{json.dumps(draft, ensure_ascii=False)[:120_000]}"""
        repair_body = {
            "model": SETTINGS["model"],
            "input": [{"role": "user", "content": [{"type": "input_text", "text": repair_text}]}],
            "max_output_tokens": max_tokens,
            "store": True,
        }
        repair_raw = call_codex_api(repair_body, 600)
        repair_response = response_text(repair_raw).strip().removeprefix("```json").removesuffix("```").strip()
        try:
            draft = json.loads(repair_response)
        except json.JSONDecodeError as error:
            raise ValueError("自动修复未返回有效 JSON，请重新发送需求") from error
        try:
            preflight = preflight_generated_draft(draft)
        except ValueError as repair_error:
            raise ValueError(f"模型候选无法生成临时 GLB，自动修复后仍失败：{repair_error}") from repair_error
        raw = repair_raw
        continued = False
    return {"ok": True, "draft": draft, "responseId": raw.get("id", ""), "previousResponseId": previous_response_id, "continued": continued, "preflight": preflight}


def public_settings():
    return {"url": SETTINGS["url"], "model": SETTINGS["model"], "configured": bool(SETTINGS["key"])}


def update_settings(data: dict):
    url = str(data.get("url") or "").strip()
    key = str(data.get("key") or "").strip() or SETTINGS["key"]
    model = str(data.get("model") or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise ValueError("请输入完整 API 地址，例如 https://api.openai.com/v1/responses")
    if not url.rstrip("/").endswith("/v1/responses"):
        raise ValueError("当前 Studio 使用 Responses API，地址应以 /v1/responses 结尾")
    if not key or not model:
        raise ValueError("API Key 和模型名称不能为空")
    SETTINGS.update({"url": url, "key": key, "model": model})
    save_settings()
    return {"ok": True, **public_settings()}


def test_settings():
    if not SETTINGS["key"]:
        raise ValueError("请先配置 API Key")
    body = {"model": SETTINGS["model"], "input": "Reply with exactly: connected", "max_output_tokens": 16}
    try:
        raw = call_codex_api(body, 45)
    except Exception as error:
        raise ValueError(f"连接失败：{error}") from error
    return {"ok": True, "message": "Codex API 连接成功", "model": SETTINGS["model"], "reply": response_text(raw)}


class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, status=HTTPStatus.OK):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def read_json(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0")) or 0).decode("utf-8") or "{}")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/templates": return self.send_json({"items": list_templates()})
        if path == "/api/categories": return self.send_json({"items": part_categories()})
        if path == "/api/settings": return self.send_json(public_settings())
        if path.startswith("/api/history/"):
            return self.send_json(list_history(path.rsplit("/", 1)[-1]))
        if path.endswith("history") and "/api/template/" in path:
            item = path.rstrip("/").split("/")[-2]
            return self.send_json(list_history(item))
        if path.startswith("/api/template/"):
            item = path.rsplit("/", 1)[-1]; target = template_dir(item)
            return self.send_json({"templateJson": load_json(target / "template.json", {}), "generatorSource": (target / "generator.py").read_text(encoding="utf-8-sig") if (target / "generator.py").exists() else "", "historyState": history_state(target)})
        self.serve_file(path)

    def do_POST(self):
        try:
            data = self.read_json(); path = urlparse(self.path).path
            if path == "/api/save": return self.send_json(write_template(data), HTTPStatus.CREATED)
            if path == "/api/preview": return self.send_json(run_template_preview(data), HTTPStatus.CREATED)
            if path == "/api/verify": return self.send_json(run_temporary_verification(data), HTTPStatus.CREATED)
            if path == "/api/run": return self.send_json(run_instance(data))
            if path == "/api/ai/generate": return self.send_json(codex_generate(data))
            if path == "/api/template/restore": return self.send_json(restore_version(data))
            if path == "/api/settings": return self.send_json(update_settings(data))
            if path == "/api/settings/test": return self.send_json(test_settings())
            self.send_json({"error": "接口不存在"}, HTTPStatus.NOT_FOUND)
        except subprocess.TimeoutExpired:
            self.send_json({"error": "生成器运行超时（90 秒）"}, HTTPStatus.REQUEST_TIMEOUT)
        except (ValueError, json.JSONDecodeError) as error:
            self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except Exception as error:
            self.send_json({"error": f"服务错误：{error}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def serve_file(self, path):
        if path in {"/", ""}: path = "/index.html"
        if path.startswith("/files/"):
            target = (ROOT / path.removeprefix("/files/")).resolve(); allowed = ROOT.resolve()
        elif path.startswith("/preview/"):
            target = (PREVIEW_ROOT / path.removeprefix("/preview/")).resolve(); allowed = PREVIEW_ROOT.resolve()
        elif path.startswith("/vendor/three/"):
            target = (VENDOR / path.removeprefix("/vendor/three/")).resolve(); allowed = VENDOR.resolve()
        elif path.startswith("/vendor/"):
            target = (COMPONENT_VENDOR / path.removeprefix("/vendor/")).resolve(); allowed = COMPONENT_VENDOR.resolve()
        else:
            target = (STUDIO / path.lstrip("/")).resolve(); allowed = STUDIO.resolve()
        if not target.is_file() or allowed not in target.parents and target != allowed:
            return self.send_error(HTTPStatus.NOT_FOUND)
        body = target.read_bytes(); mime, _ = mimetypes.guess_type(target.name)
        self.send_response(HTTPStatus.OK); self.send_header("Content-Type", mime or "application/octet-stream"); self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)


if __name__ == "__main__":
    load_saved_settings()
    print("Part Template Studio: http://127.0.0.1:4260")
    ThreadingHTTPServer(("127.0.0.1", 4260), Handler).serve_forever()
