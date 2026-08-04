import { mountAssemblyEditor } from "/component-template/assembly-editor.js";

const state = {
  templates: [],
  parts: [],
  loadedPartTemplateIds: new Set(),
  selectedTemplateDir: "",
  selectedTemplate: null,
  selectedTemplateJson: null,
  editor: null,
  lastInstance: null,
};

const PART_TEMPLATE_ALIASES = {
  "omega-column": "tpl-001",
  "rectangular-tube-beam": "tpl-002",
  "c-shaped-brace": "tpl-003",
  "beam-hook": "tpl-004",
};

function normalizePartTemplateId(value) {
  return PART_TEMPLATE_ALIASES[value] || value || "";
}

const els = {
  templateCount: document.getElementById("templateCount"),
  templateSearch: document.getElementById("templateSearch"),
  templateList: document.getElementById("templateList"),
  templateTitle: document.getElementById("templateTitle"),
  templateMeta: document.getElementById("templateMeta"),
  templateJsonLink: document.getElementById("templateJsonLink"),
  instanceJsonLink: document.getElementById("instanceJsonLink"),
  inputHint: document.getElementById("inputHint"),
  parameterForm: document.getElementById("parameterForm"),
  slotForm: document.getElementById("slotForm"),
  runMessage: document.getElementById("runMessage"),
  preview: document.getElementById("instancePreview"),
  previewHint: document.getElementById("previewHint"),
  validationSummary: document.getElementById("validationSummary"),
  slotResult: document.getElementById("slotResult"),
  constraintResult: document.getElementById("constraintResult"),
  instanceJson: document.getElementById("instanceJson"),
  statusText: document.getElementById("statusText"),
  statusHint: document.getElementById("statusHint"),
  toast: document.getElementById("toast"),
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

function setStatus(text, hint = "") {
  els.statusText.textContent = text;
  els.statusHint.textContent = hint;
}

function toast(message, kind = "") {
  els.toast.textContent = message;
  els.toast.className = `toast ${kind}`;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => els.toast.classList.add("hidden"), 3200);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json().catch(() => ({ error: "响应解析失败" }));
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

async function loadData() {
  setStatus("正在加载组件模板和零部件实例...");
  const queryTemplate = new URLSearchParams(location.search).get("template") || "";
  const [templatesResult, partsResult] = await Promise.allSettled([
    api("/api/component-template-builder/templates"),
    loadPartInstances(),
  ]);
  if (partsResult.status === "fulfilled") {
    mergePartInstances(partsResult.value.items || []);
  }
  if (templatesResult.status === "fulfilled") {
    state.templates = templatesResult.value.items || [];
  } else if (queryTemplate) {
    state.templates = [await loadTemplateFallback(queryTemplate)];
    setStatus("模板列表接口不可用，已使用 URL 指定模板", templatesResult.reason?.message || "");
  } else {
    throw templatesResult.reason;
  }
  els.templateCount.textContent = String(state.templates.length);
  renderTemplateList();

  const initial = findTemplate(queryTemplate) || state.templates.find((item) => item.hasGenerator) || state.templates[0];
  if (initial) await selectTemplate(initial.templateDir);
  setStatus(`已加载 ${state.templates.length} 个组件模板`, `可用零部件实例 ${state.parts.length} 个`);
}

async function loadPartInstances(templateId = "") {
  try {
    const query = templateId ? `?templateId=${encodeURIComponent(templateId)}` : "";
    const data = await api(`/api/component-template-builder/part-instances${query}`);
    return { items: data.items || [] };
  } catch (error) {
    const fallback = await api("/api/component-template-parts");
    return { items: (fallback.items || []).map(normalizeLegacyPartInstance) };
  }
}

function normalizeLegacyPartInstance(item) {
  const meta = item.meta && typeof item.meta === "object" ? item.meta : {};
  const drawings = item.drawings && typeof item.drawings === "object" ? item.drawings : {};
  return {
    id: item.id,
    code: item.code,
    name: item.name,
    category: item.category,
    subCategory: item.sub_category || item.subCategory,
    sectionShape: item.section_shape || item.sectionShape,
    status: item.status,
    updatedAt: item.updated_at || item.updatedAt,
    partTemplateId: meta.templateId || "",
    partTemplateName: meta.templateName || "",
    parameters: meta.parameters || {},
    assets: drawings,
  };
}

function partInstanceKey(part) {
  return String(part.id || part.code || "");
}

function mergePartInstances(items) {
  const map = new Map(state.parts.map((part) => [partInstanceKey(part), part]));
  for (const item of items) {
    const key = partInstanceKey(item);
    if (key) map.set(key, item);
  }
  state.parts = Array.from(map.values());
}

async function ensureSlotPartInstances(slots) {
  const requiredIds = Array.from(new Set(slots
    .map((slot) => normalizePartTemplateId(slot.partTemplateId || slot.partTemplateAlias || ""))
    .filter(Boolean)));
  const missingIds = requiredIds.filter((id) => !state.loadedPartTemplateIds.has(id));
  if (!missingIds.length) return;
  const results = await Promise.allSettled(missingIds.map((id) => loadPartInstances(id)));
  for (let index = 0; index < results.length; index += 1) {
    const id = missingIds[index];
    const result = results[index];
    if (result.status === "fulfilled") {
      mergePartInstances(result.value.items || []);
      state.loadedPartTemplateIds.add(id);
    }
  }
}

async function loadTemplateFallback(templateDir) {
  const safeDir = encodeURIComponent(templateDir).replace(/%2F/gi, "");
  const templatePath = `/component-template/${safeDir}/template.json`;
  const response = await fetch(templatePath);
  if (!response.ok) throw new Error(`模板列表接口不可用，且 ${templatePath} 无法读取`);
  const template = await response.json();
  const parameters = Array.isArray(template.parameters) ? template.parameters : [];
  const slots = Array.isArray(template.partSlots || template.slots) ? (template.partSlots || template.slots) : [];
  return {
    id: template.templateId || safeDir,
    templateDir: safeDir,
    name: template.templateName || template.name || safeDir,
    componentType: template.componentType || "",
    status: template.status || "",
    version: template.version || "",
    description: template.description || "",
    parameterCount: parameters.length,
    slotCount: slots.length,
    constraintCount: Array.isArray(template.constraints) ? template.constraints.length : 0,
    hasGenerator: true,
    templatePath,
    examplePath: `/component-template/${safeDir}/examples/instance-default.json`,
    parameters,
    partSlots: slots,
  };
}

function findTemplate(value) {
  if (!value) return null;
  return state.templates.find((item) => item.templateDir === value || item.id === value);
}

function renderTemplateList() {
  const keyword = els.templateSearch.value.trim().toLowerCase();
  const items = state.templates.filter((item) => {
    if (!keyword) return true;
    return [item.id, item.templateDir, item.name, item.description]
      .some((value) => String(value || "").toLowerCase().includes(keyword));
  });
  els.templateList.innerHTML = items.map((item) => `
    <button class="template-item ${item.templateDir === state.selectedTemplateDir ? "active" : ""} ${item.error ? "invalid" : ""}"
      type="button" data-template-dir="${esc(item.templateDir)}">
      <strong>${esc(item.name || item.id)}</strong>
      <span>${esc(item.id)} / ${esc(item.componentType || "component")}</span>
      <small>${item.error ? esc(item.error) : `${item.slotCount || 0} 槽位 · ${item.parameterCount || 0} 参数 · ${item.constraintCount || 0} 约束`}</small>
    </button>
  `).join("") || `<div class="stage-empty">没有匹配的组件模板</div>`;
}

async function selectTemplate(templateDir) {
  const item = state.templates.find((candidate) => candidate.templateDir === templateDir);
  if (!item) return;
  state.selectedTemplateDir = item.templateDir;
  state.selectedTemplate = item;
  state.lastInstance = null;
  state.editor?.dispose?.();
  state.editor = null;
  renderTemplateList();
  setEmptyResult();

  if (item.error || !item.hasGenerator) {
    state.selectedTemplateJson = null;
    renderTemplateHeader();
    renderForms();
    setStatus("模板不可运行", item.error || "缺少 generator.py");
    return;
  }

  try {
    const response = await fetch(item.templatePath);
    state.selectedTemplateJson = await response.json();
    renderTemplateHeader();
    await ensureSlotPartInstances(templateSlots());
    renderForms();
    setStatus(`已选择模板 ${item.templateDir}`, "确认参数和零部件后生成实例");
  } catch (error) {
    state.selectedTemplateJson = null;
    renderTemplateHeader();
    renderForms();
    setStatus("模板 JSON 加载失败", error.message);
    toast(`模板 JSON 加载失败：${error.message}`, "error");
  }
}

function renderTemplateHeader() {
  const item = state.selectedTemplate;
  if (!item) {
    els.templateTitle.textContent = "请选择组件模板";
    els.templateMeta.textContent = "等待加载模板列表";
    return;
  }
  els.templateTitle.textContent = item.name || item.id || item.templateDir;
  els.templateMeta.textContent = `${item.id || item.templateDir} · ${item.version || "0.1.0"} · ${item.status || "未标记"} · ${item.description || "无描述"}`;
  els.templateJsonLink.href = item.templatePath || "#";
  els.instanceJsonLink.href = item.examplePath || "#";
  els.instanceJsonLink.classList.add("disabled");
}

function templateParameters() {
  const raw = state.selectedTemplateJson?.parameters;
  if (Array.isArray(raw)) return raw;
  if (raw && typeof raw === "object") {
    return Object.entries(raw).map(([key, value]) => ({ key, ...(value || {}) }));
  }
  return [];
}

function templateSlots() {
  const raw = state.selectedTemplateJson?.partSlots || state.selectedTemplateJson?.slots;
  if (Array.isArray(raw)) return raw;
  if (raw && typeof raw === "object") {
    return Object.entries(raw).map(([slotId, value]) => ({ slotId, ...(value || {}) }));
  }
  return [];
}

function renderForms() {
  const parameters = templateParameters();
  const slots = templateSlots();
  els.inputHint.textContent = `${parameters.length} 参数 · ${slots.length} 槽位`;
  renderParameterForm(parameters);
  renderSlotForm(slots);
}

function renderParameterForm(parameters) {
  els.parameterForm.innerHTML = parameters.map((parameter) => {
    const key = parameter.key || parameter.id || "";
    const type = parameter.type === "boolean" ? "checkbox" : parameter.type === "text" ? "text" : "number";
    const editable = parameter.editableInInstance !== false;
    const value = parameter.defaultValue ?? parameter.default ?? "";
    const unit = parameter.unit ? ` (${parameter.unit})` : "";
    const checked = type === "checkbox" && Boolean(value) ? "checked" : "";
    const disabled = editable ? "" : "disabled";
    const input = type === "checkbox"
      ? `<input data-param="${esc(key)}" type="checkbox" ${checked} ${disabled} />`
      : `<input data-param="${esc(key)}" type="${type}" value="${esc(value)}" ${type === "number" ? "step=\"any\"" : ""} ${disabled} />`;
    return `
      <div class="parameter-field ${editable ? "" : "locked"}">
        <label><span>${esc(parameter.label || key)}${esc(unit)}</span><code>${esc(key)}</code></label>
        ${input}
        <span class="field-help">${esc(parameter.description || (editable ? "实例生成参数" : "来自零部件实例默认值"))}</span>
      </div>
    `;
  }).join("") || `<div class="stage-empty">该模板没有声明用户参数</div>`;
}

function renderSlotForm(slots) {
  els.slotForm.innerHTML = slots.map((slot) => {
    const slotId = slot.slotId || slot.id || "";
    const expectedPartId = normalizePartTemplateId(slot.partTemplateId || slot.partTemplateAlias || "");
    const candidates = compatiblePartInstances(slot);
    const options = candidates.map((part) => `
      <option value="${esc(part.id)}">
        ${esc(part.code || part.id)} · ${esc(part.name)} · ${esc(part.status || "")}
      </option>
    `).join("");
    const driven = slot.drivenParams || slot.assemblyVariableParameters || {};
    return `
      <div class="slot-card">
        <label><span>${esc(slot.slotName || slot.role || slotId)}</span><code>${esc(slotId)}</code></label>
        <select data-slot-part="${esc(slotId)}" data-required-template="${esc(expectedPartId)}" ${candidates.length ? "" : "disabled"}>
          ${options || `<option value="">没有可用的同类零部件实例</option>`}
        </select>
        <span class="slot-help">要求类型：${esc(expectedPartId || "-")} · 可选实例：${candidates.length} · 数量：${esc(slot.quantity || 1)} · 驱动参数：${esc(Object.keys(driven).join(", ") || "-")}</span>
      </div>
    `;
  }).join("") || `<div class="stage-empty">该模板没有声明零部件槽位</div>`;
}

function compatiblePartInstances(slot) {
  const required = normalizePartTemplateId(slot.partTemplateId || slot.partTemplateAlias || "");
  if (!required) return state.parts;
  return state.parts
    .filter((part) => normalizePartTemplateId(part.partTemplateId) === required)
    .sort((left, right) => {
      const leftLocal = left.source === "component-template-local" ? 0 : 1;
      const rightLocal = right.source === "component-template-local" ? 0 : 1;
      return leftLocal - rightLocal || String(left.code || left.id).localeCompare(String(right.code || right.id));
    });
}

function collectParameters() {
  const params = {};
  for (const parameter of templateParameters()) {
    const key = parameter.key || parameter.id || "";
    if (!key) continue;
    const input = els.parameterForm.querySelector(`[data-param="${CSS.escape(key)}"]`);
    if (!input) {
      params[key] = parameter.defaultValue ?? parameter.default ?? "";
      continue;
    }
    if (input.type === "checkbox") {
      params[key] = input.checked;
    } else if ((parameter.type || "number") === "number") {
      const numeric = Number(input.value);
      params[key] = Number.isFinite(numeric) ? numeric : input.value;
    } else {
      params[key] = input.value;
    }
  }
  return params;
}

function collectPartSelections() {
  const selections = {};
  for (const select of els.slotForm.querySelectorAll("[data-slot-part]")) {
    if (select.value) {
      selections[select.dataset.slotPart] = {
        partInstanceId: select.value,
        requiredPartTemplateId: select.dataset.requiredTemplate || "",
      };
    }
  }
  return selections;
}

async function generateInstance() {
  if (!state.selectedTemplate?.hasGenerator) {
    toast("请选择带 generator.py 的组件模板", "error");
    return;
  }
  const parameters = collectParameters();
  const partSelections = collectPartSelections();
  els.runMessage.textContent = "正在运行组件模板生成器...";
  setStatus("正在生成组件实例...", state.selectedTemplate.templateDir);
  try {
    const data = await api("/api/component-template-builder/run", {
      method: "POST",
      body: JSON.stringify({
        templateDir: state.selectedTemplate.templateDir,
        parameters,
        partSelections,
      }),
    });
    state.lastInstance = data.instanceData || data.result?.instanceData || null;
    if (!state.lastInstance) throw new Error("生成器未返回 instanceData");
    renderInstanceResult(data);
    await renderPreview(state.lastInstance);
    els.runMessage.textContent = `已生成：${data.instancePath}`;
    setStatus("组件实例已生成", `${slotCount(state.lastInstance)} 槽位 · ${validationPassText(state.lastInstance)}`);
    toast("组件实例生成成功", "success");
  } catch (error) {
    els.runMessage.textContent = error.message;
    setStatus("组件实例生成失败", error.message);
    toast(`生成失败：${error.message}`, "error");
  }
}

function slotCount(instance) {
  return Array.isArray(instance?.slots) ? instance.slots.length : 0;
}

function validationItems(instance) {
  return Array.isArray(instance?.constraintValidation) ? instance.constraintValidation : [];
}

function validationPassText(instance) {
  const items = validationItems(instance);
  if (!items.length) return "无约束校验";
  const passed = items.filter((item) => item.passed !== false).length;
  return `${passed}/${items.length} 校验通过`;
}

function renderInstanceResult(data) {
  const instance = state.lastInstance;
  const json = JSON.stringify(instance, null, 2);
  els.instanceJson.value = json;
  els.instanceJsonLink.href = data.instancePath || state.selectedTemplate.examplePath || "#";
  els.instanceJsonLink.classList.remove("disabled");

  const slots = Array.isArray(instance.slots) ? instance.slots : [];
  els.slotResult.innerHTML = `
    <h2>槽位实例</h2>
    ${slots.map((slot) => `
      <div class="result-row">
        <strong title="${esc(slot.slotId)}">${esc(slot.slotName || slot.slotId)}</strong>
        <span>${esc(slot.partInstanceCode || slot.partTemplateId || "-")} · ${esc(formatVector(slot.transform?.position))}</span>
      </div>
    `).join("") || `<div class="stage-empty">无槽位数据</div>`}
  `;

  const validations = validationItems(instance);
  const passCount = validations.filter((item) => item.passed !== false).length;
  els.validationSummary.textContent = validations.length ? `${passCount}/${validations.length} 通过` : "无校验数据";
  els.constraintResult.innerHTML = `
    <h2>约束校验</h2>
    ${validations.map((item) => `
      <div class="result-row">
        <strong title="${esc(item.from || item.id)}">${esc(item.id || item.type)}</strong>
        <span class="${item.passed === false ? "status-fail" : "status-pass"}">${item.passed === false ? "FAIL" : "PASS"}</span>
        <span class="muted">${esc(item.message || "")}</span>
        <span class="muted">${esc(item.from || "")} -> ${esc(item.to || "")}</span>
      </div>
    `).join("") || `<div class="stage-empty">生成器未返回 constraintValidation</div>`}
  `;
}

function formatVector(value) {
  if (!Array.isArray(value)) return "pos -";
  return `pos ${value.map((item) => Number(item).toFixed(1)).join(", ")}`;
}

async function renderPreview(instance) {
  state.editor?.dispose?.();
  state.editor = null;
  const slots = Array.isArray(instance.slots) ? instance.slots : [];
  if (!slots.length) {
    els.preview.innerHTML = `<div class="stage-empty">实例没有可预览的槽位</div>`;
    return;
  }
  els.previewHint.textContent = "正在加载模型...";
  try {
    state.editor = await mountAssemblyEditor({
      host: els.preview,
      draft: {
        slots,
        constraints: Array.isArray(instance.constraints) ? instance.constraints : [],
      },
      onMessage(message) {
        els.previewHint.textContent = message || "";
      },
    });
    els.previewHint.textContent = `${slots.length} 个槽位`;
  } catch (error) {
    els.preview.innerHTML = `<div class="stage-empty">预览加载失败：${esc(error.message)}</div>`;
    els.previewHint.textContent = "预览失败";
  }
}

function setEmptyResult() {
  els.instanceJson.value = "";
  els.validationSummary.textContent = "未生成";
  els.slotResult.innerHTML = "";
  els.constraintResult.innerHTML = "";
  els.previewHint.textContent = "生成后显示";
  els.preview.innerHTML = `<div class="stage-empty">生成组件实例后，将在这里加载 slots、assets 和 transform。</div>`;
  els.runMessage.textContent = "选择模板、确认零部件和参数后生成实例。";
  els.instanceJsonLink.classList.add("disabled");
}

async function copyJson() {
  if (!els.instanceJson.value) {
    toast("暂无实例 JSON 可复制", "error");
    return;
  }
  await navigator.clipboard?.writeText(els.instanceJson.value);
  toast("实例 JSON 已复制", "success");
}

function bindEvents() {
  document.addEventListener("click", async (event) => {
    const templateButton = event.target.closest("[data-template-dir]");
    if (templateButton) {
      await selectTemplate(templateButton.dataset.templateDir);
      return;
    }
    const actionButton = event.target.closest("[data-action]");
    if (!actionButton) return;
    const action = actionButton.dataset.action;
    if (action === "generate") await generateInstance();
    if (action === "reload") await loadData();
    if (action === "copy-json") await copyJson();
  });

  els.templateSearch.addEventListener("input", renderTemplateList);
}

bindEvents();
loadData().catch((error) => {
  setStatus("实例生成器初始化失败", error.message);
  toast(`初始化失败：${error.message}`, "error");
});
