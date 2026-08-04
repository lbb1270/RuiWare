// RuiWare 组件模板代码生成器 — builder.js
// 独立开发者工具页面，不依赖 static/app.js
// 复用 component-template/assembly-editor.js 的 mountAssemblyEditor

import * as THREE from "/vendor/three/three.module.js";

const MODEL_SCALE = 0.001; // mm -> m，与 assembly-editor 一致

// ---------- State ----------
const state = {
  parts: [],          // 零部件模板元信息列表（来自后端）
  draft: newDraft(),  // 组件模板 draft
  selection: "",      // 当前选中 slotId
  editor: null,       // assembly-editor 实例
  showLocalAxes: true,
  localAxesHelpers: new Map(), // slotId -> THREE.Group(axes)
  cadReport: null,
  ifaceHighlight: null, // 当前高亮的接口 marker
  showPartParameters: false,
  partTemplateCache: new Map(), // partTemplateId -> template.json
};

const host = document.getElementById("threeHost");
const partLibraryEl = document.getElementById("partLibrary");
const slotListEl = document.getElementById("slotList");
const paramTableEl = document.getElementById("paramTable");
const slotTableEl = document.getElementById("slotTable");
const partParameterPanelEl = document.getElementById("partParameterPanel");
const ruleTableEl = document.getElementById("ruleTable");
const jsonPreviewEl = document.getElementById("jsonPreview");
const statusTextEl = document.getElementById("statusText");
const statusHintEl = document.getElementById("statusHint");
const toastEl = document.getElementById("toast");
const mateSourceSlotEl = document.getElementById("mateSourceSlot");
const mateSourceIfaceEl = document.getElementById("mateSourceIface");
const mateTargetSlotEl = document.getElementById("mateTargetSlot");
const mateTargetIfaceEl = document.getElementById("mateTargetIface");
const mateOffsetEl = document.getElementById("mateOffset");
const mateAlignNormalEl = document.getElementById("mateAlignNormal");
const mateConstraintsEl = document.getElementById("mateConstraints");
const cadPromptInputEl = document.getElementById("cadPromptInput");
const cadAssistViewEl = document.getElementById("cadAssistView");
const promptGoalInputEl = document.getElementById("promptGoalInput");
const promptConstraintInputEl = document.getElementById("promptConstraintInput");
const promptAcceptanceInputEl = document.getElementById("promptAcceptanceInput");
const promptDialogEl = document.getElementById("promptDialog");
const promptTextOutputEl = document.getElementById("promptTextOutput");

function newDraft() {
  return {
    schemaVersion: "0.3.0",
    templateId: `ctpl-${Date.now().toString(36)}`,
    templateName: "新组件模板",
    componentType: "rack-component",
    status: "设计中",
    version: "0.1.0",
    description: "",
    parameters: [],
    partSlots: [],
    rules: [],
    constraints: [],
    outputs: ["componentInstanceJson", "assemblyPreview", "glbPreview"],
  };
}

// ---------- Utils ----------
function $(sel, root = document) { return root.querySelector(sel); }
function $$(sel, root = document) { return [...root.querySelectorAll(sel)]; }

function keyedItems(value) {
  if (Array.isArray(value)) return value.map((item) => ({ key: item?.key || item?.id || item?.slotId, value: item }));
  if (value && typeof value === "object") return Object.entries(value).map(([key, item]) => ({ key, value: item }));
  return [];
}

function normalizeParameter(key, raw) {
  const item = raw && typeof raw === "object" ? raw : {};
  const defaultValue = item.defaultValue ?? item.default ?? "";
  return {
    ...item,
    key: item.key || key || "",
    label: item.label || item.name || item.key || key || "",
    type: item.type || (typeof defaultValue === "boolean" ? "boolean" : "number"),
    defaultValue,
    unit: item.unit || (item.type === "boolean" ? "" : "mm"),
    description: item.description || item.nlDescription || item.prompt || "",
  };
}

function normalizePartSlot(key, raw) {
  const item = raw && typeof raw === "object" ? raw : {};
  const slotId = item.slotId || key || `slot-${Date.now().toString(36)}`;
  return {
    ...item,
    slotId,
    slotName: item.slotName || item.role || item.name || slotId,
    partTemplateId: item.partTemplateId || item.partTemplateAlias || item.partCode || "",
    quantity: item.quantity ?? item.quantityParameter ?? 1,
    drivenParams: item.drivenParams || item.assemblyVariableParameters || item.parameters || {},
    transform: item.transform || { position: [0, 0, 0], rotation: [0, 0, 0], scale: [1, 1, 1] },
  };
}

function normalizeRules(value) {
  if (Array.isArray(value)) return value;
  if (value && typeof value === "object") {
    return Object.entries(value).map(([id, rule]) => ({ id, ...(rule && typeof rule === "object" ? rule : { expression: rule }) }));
  }
  return [];
}

function normalizeTemplateDraft(raw = {}) {
  const base = newDraft();
  const parameters = keyedItems(raw.parameters).map(({ key, value }) => normalizeParameter(key, value));
  const partSlots = keyedItems(raw.partSlots || raw.slots).map(({ key, value }) => normalizePartSlot(key, value));
  return {
    ...base,
    ...raw,
    templateId: raw.templateId || raw.componentTemplateId || raw.id || base.templateId,
    templateName: raw.templateName || raw.name || base.templateName,
    componentType: raw.componentType || raw.category || base.componentType,
    parameters,
    partSlots,
    rules: normalizeRules(raw.rules || raw.assemblyRules),
    constraints: Array.isArray(raw.constraints) ? raw.constraints : [],
    outputs: raw.outputs || base.outputs,
  };
}

function partForSlot(slot) {
  return state.parts.find((p) => p.id === slot.partTemplateId || p.id === slot.partTemplateAlias || p.name === slot.partTemplateId);
}

function selectedSlot() {
  return state.draft.partSlots.find((slot) => slot.slotId === state.selection) || null;
}

function selectedPart() {
  const slot = selectedSlot();
  return slot ? partForSlot(slot) : null;
}

function normalizePartParameterEntries(parameters) {
  return keyedItems(parameters).map(({ key, value }) => {
    const item = value && typeof value === "object" ? value : {};
    const defaultValue = item.defaultValue ?? item.default ?? item.value ?? "";
    return {
      ...item,
      key: item.key || key || "",
      label: item.label || item.name || item.key || key || "",
      type: item.type || (typeof defaultValue === "boolean" ? "boolean" : "number"),
      defaultValue,
      unit: item.unit || "",
      source: item.source || "",
      description: item.description || "",
      visibleInTemplate: item.visibleInTemplate !== false,
      assemblyVariable: item.assemblyVariable === true,
    };
  });
}

async function loadSelectedPartTemplate() {
  const part = selectedPart();
  if (!part?.id || !part.templateUrl) return null;
  if (state.partTemplateCache.has(part.id)) return state.partTemplateCache.get(part.id);
  const template = await fetch(part.templateUrl).then((response) => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  });
  state.partTemplateCache.set(part.id, template);
  return template;
}

function assetBaseForSlot(slot) {
  return slot.assetBasePath || `/component-template/${state.draft.templateId || ""}/`;
}

function slotAsset(slot, key) {
  const part = partForSlot(slot);
  if (key === "glb" && part?.glb) return part.glb;
  if (key === "interfaces" && part?.interfaces) return part.interfaces;
  const assets = slot.assets || {};
  return resolveAssetUrl(assets[key] || slot[`${key}Url`] || "", assetBaseForSlot(slot));
}

function parseNumericExpression(expression, params) {
  let expressionText = String(expression);
  const expressionParams = { ...params };
  Object.keys(params)
    .filter((key) => !/^[A-Za-z_]\w*$/.test(key))
    .sort((a, b) => b.length - a.length)
    .forEach((key, index) => {
      const alias = `__param_${index}`;
      const escaped = key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      expressionText = expressionText.replace(
        new RegExp(`(^|[^A-Za-z0-9_])${escaped}(?=$|[^A-Za-z0-9_])`, "g"),
        `$1${alias}`,
      );
      expressionParams[alias] = params[key];
    });
  const tokens = expressionText.match(/[A-Za-z_]\w*|\d+(?:\.\d+)?|\.\d+|[()+\-*/]/g);
  if (!tokens) throw new Error("empty expression");
  let index = 0;
  const peek = () => tokens[index];
  const take = () => tokens[index++];

  function factor() {
    const token = take();
    if (token === "+") return factor();
    if (token === "-") return -factor();
    if (token === "(") {
      const value = expressionNode();
      if (take() !== ")") throw new Error("missing closing paren");
      return value;
    }
    if (/^\d|\./.test(token)) return Number(token);
    if (Object.prototype.hasOwnProperty.call(expressionParams, token)) return Number(expressionParams[token]);
    throw new Error(`unknown parameter: ${token}`);
  }

  function term() {
    let value = factor();
    while (peek() === "*" || peek() === "/") {
      const operator = take();
      const right = factor();
      value = operator === "*" ? value * right : value / right;
    }
    return value;
  }

  function expressionNode() {
    let value = term();
    while (peek() === "+" || peek() === "-") {
      const operator = take();
      const right = term();
      value = operator === "+" ? value + right : value - right;
    }
    return value;
  }

  const value = expressionNode();
  if (index !== tokens.length || !Number.isFinite(value)) throw new Error("invalid expression");
  return value;
}

function resolveTemplateValue(value, params = collectRuntimeParameters()) {
  if (typeof value === "string") {
    if (Object.prototype.hasOwnProperty.call(params, value)) return params[value];
    try { return parseNumericExpression(value, params); } catch { return value; }
  }
  if (Array.isArray(value)) return value.map((item) => resolveTemplateValue(item, params));
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, resolveTemplateValue(item, params)]));
  }
  return value;
}

function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function toast(msg, kind = "") {
  toastEl.textContent = msg;
  toastEl.className = `toast ${kind}`;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => toastEl.classList.add("hidden"), 3500);
}

function setStatus(text, hint = "") {
  statusTextEl.textContent = text;
  statusHintEl.textContent = hint;
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({ error: "响应解析失败" }));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

// ---------- Draft <-> Assembly slot 适配 ----------
function buildAssemblyDraft() {
  // 把 state.draft.partSlots 转成 assembly-editor 期望的 {slots, constraints}
  const slots = state.draft.partSlots.map((slot) => {
    const part = partForSlot(slot);
    const transform = normalizeSlotTransform(slot.transform);
    return {
      slotId: slot.slotId,
      slotName: slot.slotName || slot.role || slot.slotId,
      partName: part?.name || slot.partTemplateId,
      transform,
      assets: {
        glb: slotAsset(slot, "glb"),
        interfaces: slotAsset(slot, "interfaces"),
      },
      quantity: Number(slot.quantity) || 1,
      spacing: Number(slot.spacing) || 0,
    };
  });
  return { slots, constraints: state.draft.constraints || [] };
}

function normalizeSlotTransform(t) {
  // 统一转成 assembly-editor 期望的 {position, rotation, scale}（单位 mm）
  const fallback = { position: [0, 0, 0], rotation: [0, 0, 0], scale: [1, 1, 1] };
  t = resolveTemplateValue(t);
  if (!t || typeof t !== "object") return fallback;
  // 情况1：已经是 {position, rotation} 格式
  if (Array.isArray(t.position)) {
    return {
      position: t.position.map(Number),
      rotation: (t.rotation || [0, 0, 0]).map(Number),
      scale: (t.scale || [1, 1, 1]).map(Number),
    };
  }
  // 情况2：{translation, rotationEulerDeg}（generator 产出格式）
  let position = t.translation || t.position || [0, 0, 0];
  let rotation = t.rotationEulerDeg || t.rotation || [0, 0, 0];
  // 情况3：有 basis {localX, localY, localZ}，优先转 euler
  if (t.basis && !t.rotationEulerDeg) {
    rotation = basisToEuler(t.basis);
  }
  // 情况4：有 matrix（4x4 row-major），优先用 matrix 提取
  if (Array.isArray(t.matrix) && t.matrix.length === 16) {
    const extracted = matrixToPosRot(t.matrix);
    if (extracted) {
      position = extracted.position;
      rotation = extracted.rotation;
    }
  }
  return {
    position: position.map(Number),
    rotation: rotation.map(Number),
    scale: (t.scale || [1, 1, 1]).map(Number),
  };
}

function basisToEuler(basis) {
  // basis: {localX:[x,y,z], localY:[x,y,z], localZ:[x,y,z]}
  // 构造旋转矩阵（列为主）并转成欧拉角（XYZ，度）
  const lx = basis.localX || [1, 0, 0];
  const ly = basis.localY || [0, 1, 0];
  const lz = basis.localZ || [0, 0, 1];
  const m = new THREE.Matrix4().makeBasis(
    new THREE.Vector3(...lx),
    new THREE.Vector3(...ly),
    new THREE.Vector3(...lz),
  );
  const euler = new THREE.Euler().setFromRotationMatrix(m, "XYZ");
  return [THREE.MathUtils.radToDeg(euler.x), THREE.MathUtils.radToDeg(euler.y), THREE.MathUtils.radToDeg(euler.z)];
}

function matrixToPosRot(matrix) {
  // matrix: 4x4 row-major
  const m = new THREE.Matrix4().fromArray(matrix);
  m.transpose(); // fromArray 期望列主，这里 matrix 是行主
  const pos = new THREE.Vector3().setFromMatrixPosition(m);
  const euler = new THREE.Euler().setFromRotationMatrix(m, "XYZ");
  return {
    position: [pos.x, pos.y, pos.z],
    rotation: [THREE.MathUtils.radToDeg(euler.x), THREE.MathUtils.radToDeg(euler.y), THREE.MathUtils.radToDeg(euler.z)],
  };
}

function resolveAssetUrl(relPath, basePath) {
  if (!relPath) return "";
  if (/^(https?:|blob:|data:|\/)/.test(relPath)) return relPath;
  const base = (basePath || "").substring(0, (basePath || "").lastIndexOf("/") + 1);
  return new URL(relPath, location.origin + base).pathname;
}

// ---------- 局部坐标轴增强（不改 assembly-editor.js） ----------
function injectLocalAxes() {
  if (!state.editor) return;
  // 清除旧
  for (const group of state.localAxesHelpers.values()) {
    group.parent?.remove(group);
    group.traverse((c) => { c.geometry?.dispose?.(); c.material?.dispose?.(); });
  }
  state.localAxesHelpers.clear();
  if (!state.showLocalAxes) return;

  for (const [slotId, root] of state.editor.objectById) {
    const box = new THREE.Box3().setFromObject(root);
    const size = box.getSize(new THREE.Vector3());
    const axesLen = Math.max(size.x, size.y, size.z) * 0.6 || 0.15;
    const group = new THREE.Group();
    group.userData.localAxes = true;
    group.visible = state.showLocalAxes;

    const axes = new THREE.AxesHelper(axesLen);
    axes.material.depthTest = false;
    axes.renderOrder = 50;
    group.add(axes);

    // 文字标签
    const labels = [
      { t: "X", c: "#dc2626", pos: [axesLen, 0, 0] },
      { t: "Y", c: "#2563eb", pos: [0, axesLen, 0] },
      { t: "Z", c: "#16a34a", pos: [0, 0, axesLen] },
    ];
    for (const l of labels) {
      const sprite = makeTextSprite(l.t, l.c);
      sprite.position.fromArray(l.pos);
      group.add(sprite);
    }
    root.add(group);
    state.localAxesHelpers.set(slotId, group);
  }
}

function makeTextSprite(text, color) {
  const canvas = document.createElement("canvas");
  canvas.width = 64;
  canvas.height = 64;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = color;
  ctx.font = "bold 44px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, 32, 32);
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.setScalar(axesLenForSprite());
  sprite.renderOrder = 51;
  return sprite;
}

function axesLenForSprite() {
  return 0.04;
}

function toggleLocalAxes() {
  state.showLocalAxes = !state.showLocalAxes;
  for (const group of state.localAxesHelpers.values()) {
    group.visible = state.showLocalAxes;
  }
  return state.showLocalAxes;
}

// ---------- 渲染：零部件库 ----------
function renderPartLibrary() {
  $(`[data-count="parts"]`).textContent = state.parts.length;
  partLibraryEl.innerHTML = state.parts.map((p) => `
    <div class="part-item">
      <div class="part-item-head">
        <strong>${esc(p.name)}</strong>
        <code>${esc(p.id)}</code>
      </div>
      <div class="part-item-meta">${esc(p.sectionType || "")} · ${esc(p.lengthAxis || "+X")}</div>
      <button type="button" data-add-part="${esc(p.id)}">+ 加入装配</button>
    </div>
  `).join("") || `<p style="padding:14px;color:#6b7c8c">加载中...</p>`;
}

// ---------- 渲染：槽位列表（左下） ----------
function renderSlotList() {
  $(`[data-count="slots"]`).textContent = state.draft.partSlots.length;
  slotListEl.innerHTML = state.draft.partSlots.map((s) => `
    <div class="slot-item ${state.selection === s.slotId ? "active" : ""}" data-select-slot="${esc(s.slotId)}">
      <span class="slot-name">${esc(s.slotName || s.role || s.slotId)}</span>
      <button class="slot-remove" data-remove-slot="${esc(s.slotId)}" title="删除">×</button>
    </div>
  `).join("") || `<p style="padding:14px;color:#6b7c8c">暂无槽位</p>`;
}

// ---------- 渲染：参数表 ----------
function renderParamTable() {
  paramTableEl.innerHTML = state.draft.parameters.map((p, i) => `
    <div class="struct-row param-main-row" style="grid-template-columns: 1fr 1fr 1fr 1fr 1fr 16px">
      <input data-param="${i}.key" value="${esc(p.key)}" placeholder="key" />
      <input data-param="${i}.label" value="${esc(p.label)}" placeholder="名称" />
      <select data-param="${i}.type">
        ${["number", "integer", "boolean", "enum", "string"].map((t) =>
          `<option ${p.type === t ? "selected" : ""}>${t}</option>`).join("")}
      </select>
      <input data-param="${i}.defaultValue" value="${esc(p.defaultValue)}" placeholder="默认" />
      <input data-param="${i}.unit" value="${esc(p.unit || "mm")}" placeholder="单位" />
      <button class="row-remove" data-remove-param="${i}">×</button>
    </div>
    <div class="struct-row param-description-row" style="grid-template-columns: 1fr; padding-top:0">
      <textarea data-param="${i}.description" rows="2" placeholder="自然语言描述：说明这个组件参数的含义、方向、范围或对装配的影响">${esc(p.description || "")}</textarea>
    </div>
  `).join("") || `<p style="color:#6b7c8c;font-size:12px">暂无参数</p>`;
}

// ---------- 渲染：槽位表 ----------
function renderSlotTable() {
  const partOpts = state.parts.map((p) =>
    `<option value="${esc(p.id)}" ${""}>${esc(p.id)} · ${esc(p.name)}</option>`).join("");
  slotTableEl.innerHTML = state.draft.partSlots.map((s, i) => {
    const t = normalizeSlotTransform(s.transform);
    return `
    <div class="struct-row" style="grid-template-columns: 1fr 1fr 50px 16px">
      <input data-slot="${i}.slotName" value="${esc(s.slotName || "")}" placeholder="槽位名" />
      <select data-slot="${i}.partTemplateId">
        <option value="">选择零件</option>
        ${partOpts.replace(`value="${esc(s.partTemplateId)}"`, `value="${esc(s.partTemplateId)}" selected`)}
      </select>
      <input data-slot="${i}.quantity" value="${esc(s.quantity ?? 1)}" title="数量" />
      <button class="row-remove" data-remove-slot-row="${i}">×</button>
    </div>
    <div class="struct-row" style="grid-template-columns: 1fr 1fr 1fr; gap:4px; padding-top:0">
      <input data-slot="${i}.transform.position" value="[${t.position.join(", ")}]" placeholder="pos x,y,z" title="position" />
      <input data-slot="${i}.transform.rotation" value="[${t.rotation.map((v) => +v.toFixed(2)).join(", ")}]" placeholder="rot rx,ry,rz" title="rotation(deg)" />
      <input data-slot="${i}.drivenParams" value='${esc(JSON.stringify(s.drivenParams || {}))}' placeholder="驱动参数" title="drivenParams JSON" />
    </div>`;
  }).join("") || `<p style="color:#6b7c8c;font-size:12px">暂无槽位</p>`;
}

function renderSelectedPartParameters() {
  if (!partParameterPanelEl) return;
  const slot = selectedSlot();
  const part = selectedPart();
  if (!slot) {
    partParameterPanelEl.innerHTML = `<p class="part-param-empty">请选择一个零件槽位后查看参数。</p>`;
    return;
  }
  if (!part) {
    partParameterPanelEl.innerHTML = `
      <div class="part-param-summary">
        <strong>${esc(slot.slotName || slot.slotId)}</strong>
        <span>未匹配到零部件模板：${esc(slot.partTemplateId || "-")}</span>
      </div>`;
    return;
  }
  const template = state.partTemplateCache.get(part.id);
  const header = `
    <div class="part-param-summary">
      <strong>${esc(slot.slotName || slot.slotId)}</strong>
      <span>${esc(part.id)} · ${esc(part.name || "")}</span>
      <span>${esc(part.sectionType || "")}</span>
    </div>
    <button class="ghost part-param-toggle" data-action="toggle-part-parameters" type="button">
      ${state.showPartParameters ? "隐藏参数" : "显示参数"}
    </button>`;
  if (!state.showPartParameters) {
    partParameterPanelEl.innerHTML = `${header}<p class="part-param-empty">参数默认收起。点击“显示参数”后读取零部件模板参数。</p>`;
    return;
  }
  if (!template) {
    partParameterPanelEl.innerHTML = `${header}<p class="part-param-empty">参数加载中...</p>`;
    return;
  }
  const params = normalizePartParameterEntries(template.parameters)
    .filter((parameter) => parameter.visibleInTemplate !== false);
  const drivenParams = slot.drivenParams || {};
  const rows = params.map((parameter) => {
    const mappedTo = drivenParams[parameter.key] || "";
    const flags = [
      parameter.source ? `source:${parameter.source}` : "",
      parameter.assemblyVariable ? "装配变量" : "",
    ].filter(Boolean).join(" · ");
    return `
      <div class="part-param-row">
        <code>${esc(parameter.key)}</code>
        <span>${esc(parameter.label || "-")}</span>
        <span>${esc(parameter.type || "-")}</span>
        <span>${esc(parameter.defaultValue ?? "-")}${parameter.unit ? ` ${esc(parameter.unit)}` : ""}</span>
        <span>${esc(flags || "-")}</span>
        <span>${mappedTo ? esc(mappedTo) : "<em>未映射</em>"}</span>
        <p>${esc(parameter.description || "")}</p>
      </div>`;
  }).join("");
  partParameterPanelEl.innerHTML = `
    ${header}
    <div class="part-param-table">
      <div class="part-param-head">
        <span>参数</span><span>名称</span><span>类型</span><span>默认</span><span>属性</span><span>组件映射</span>
      </div>
      ${rows || `<p class="part-param-empty">该零部件模板没有可显示参数。</p>`}
    </div>`;
}

// ---------- 渲染：规则表 ----------
function renderRuleTable() {
  ruleTableEl.innerHTML = state.draft.rules.map((r, i) => `
    <div class="struct-row" style="grid-template-columns: 110px 1fr 1fr 16px">
      <select data-rule="${i}.type">
        ${["formula", "array", "mate", "distance", "visibility", "validation"].map((t) =>
          `<option ${r.type === t ? "selected" : ""}>${t}</option>`).join("")}
      </select>
      <input data-rule="${i}.target" value="${esc(r.target)}" placeholder="目标" />
      <input data-rule="${i}.expression" value="${esc(r.expression)}" placeholder="表达式/说明" />
      <button class="row-remove" data-remove-rule="${i}">×</button>
    </div>
  `).join("") || `<p style="color:#6b7c8c;font-size:12px">暂无规则</p>`;
}

// ---------- 渲染：接口贴合面板 ----------
function renderMatePanel() {
  // 填充槽位下拉
  const slotOpts = state.draft.partSlots.map((s) =>
    `<option value="${esc(s.slotId)}">${esc(s.slotName || s.slotId)}</option>`).join("");
  const prevSource = mateSourceSlotEl?.value || "";
  const prevTarget = mateTargetSlotEl?.value || "";
  mateSourceSlotEl.innerHTML = `<option value="">选择零件</option>${slotOpts}`;
  mateTargetSlotEl.innerHTML = `<option value="">选择零件</option>${slotOpts}`;
  if (prevSource && state.draft.partSlots.some((s) => s.slotId === prevSource)) mateSourceSlotEl.value = prevSource;
  if (prevTarget && state.draft.partSlots.some((s) => s.slotId === prevTarget)) mateTargetSlotEl.value = prevTarget;
  // 更新接口下拉
  updateInterfaceOptions();
  // 渲染约束列表
  renderMateConstraints();
}

function updateInterfaceOptions() {
  const srcSlotId = mateSourceSlotEl?.value || "";
  const tgtSlotId = mateTargetSlotEl?.value || "";
  const srcOpts = (state.editor?.getInterfaceOptions(srcSlotId) || []).map((i) =>
    `<option value="${esc(i.id)}">${esc(i.label)}</option>`).join("");
  const tgtOpts = (state.editor?.getInterfaceOptions(tgtSlotId) || []).map((i) =>
    `<option value="${esc(i.id)}">${esc(i.label)}</option>`).join("");
  const prevSrcIface = mateSourceIfaceEl?.value || "";
  const prevTgtIface = mateTargetIfaceEl?.value || "";
  mateSourceIfaceEl.innerHTML = `<option value="">选择接口</option>${srcOpts}`;
  mateTargetIfaceEl.innerHTML = `<option value="">选择接口</option>${tgtOpts}`;
  if (prevSrcIface) mateSourceIfaceEl.value = prevSrcIface;
  if (prevTgtIface) mateTargetIfaceEl.value = prevTgtIface;
}

function renderMateConstraints() {
  const constraints = state.draft.constraints || [];
  mateConstraintsEl.innerHTML = constraints.map((c, i) => {
    const desc = c.type === "weld-mate" || c.type === "plane-mate"
      ? `${c.from || c.sourceSlotId || ""} ↔ ${c.to || c.targetSlotId || ""}`
      : JSON.stringify(c);
    return `
      <div class="mate-item">
        <span class="mate-desc">${esc(desc)}</span>
        <button class="mate-remove" data-remove-constraint="${i}" title="删除">×</button>
      </div>`;
  }).join("") || "";
}

// ---------- 渲染：JSON 预览 ----------
function renderJsonPreview() {
  jsonPreviewEl.value = JSON.stringify(state.draft, null, 2);
}

function renderAll() {
  renderPartLibrary();
  renderSlotList();
  renderParamTable();
  renderSlotTable();
  renderSelectedPartParameters();
  renderRuleTable();
  renderMatePanel();
  renderJsonPreview();
  renderCadReport();
  setStatus(`已加载 ${state.draft.partSlots.length} 槽位${state.selection ? " · 选中 " + state.selection : ""}`,
    "查看提示词后交给 Codex 细化装配规则");
}

// ---------- 3D 预览 ----------
async function initPreview() {
  // 销毁旧
  state.editor?.dispose?.();
  state.localAxesHelpers.clear();
  host.innerHTML = "";

  if (state.draft.partSlots.length === 0) {
    host.innerHTML = `<div class="stage-empty">从左侧零部件库选择零件加入，开始装配预览</div>`;
    return;
  }

  try {
    const { mountAssemblyEditor } = await import("/component-template/assembly-editor.js");
    const assemblyDraft = buildAssemblyDraft();
    state.editor = await mountAssemblyEditor({
      host,
      draft: assemblyDraft,
      onSelection(slotId) {
        if (state.selection !== (slotId || "")) state.showPartParameters = false;
        state.selection = slotId || "";
        renderSlotList();
        renderSelectedPartParameters();
        setStatus(`已加载 ${state.draft.partSlots.length} 槽位 · 选中 ${slotId || "无"}`,
          "拖拽调整位姿，或查看提示词交给 Codex 细化装配规则");
      },
      onChange(snapshot) {
        // 3D 拖拽后回写 draft.partSlots transform
        syncTransformsFromEditor(snapshot.draft.slots);
        renderJsonPreview();
        renderSlotTable();
      },
      onMessage(text) {
        setStatus(text || "装配预览");
      },
    });
    // 注入局部坐标轴
    setTimeout(() => {
      injectLocalAxes();
      renderMatePanel();
    }, 100);
    setStatus(`已加载 ${state.draft.partSlots.length} 槽位 · 拖拽零件调整位姿`,
      "查看提示词后交给 Codex 细化装配规则");
  } catch (err) {
    host.innerHTML = `<div class="stage-empty">装配预览加载失败：${esc(err.message)}</div>`;
    toast(`预览加载失败：${err.message}`, "error");
  }
}

function syncTransformsFromEditor(editorSlots) {
  for (const es of editorSlots) {
    const slot = state.draft.partSlots.find((s) => s.slotId === es.slotId);
    if (!slot) continue;
    const t = es.transform || {};
    slot.transform = {
      position: t.position || [0, 0, 0],
      rotation: t.rotation || [0, 0, 0],
      scale: t.scale || [1, 1, 1],
    };
  }
}

async function refreshPreview() {
  if (!state.editor) return initPreview();
  try {
    await state.editor.refresh(buildAssemblyDraft());
    setTimeout(() => {
      injectLocalAxes();
      renderMatePanel();
    }, 50);
  } catch (err) {
    toast(`刷新失败：${err.message}`, "error");
  }
}

// ---------- 事件绑定 ----------
function bindEvents() {
  // 顶部按钮
  $$('[data-action]').forEach((btn) => {
    btn.addEventListener('click', () => handleAction(btn.dataset.action));
  });

  // 文件打开
  $('#fileOpen').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      state.draft = normalizeTemplateDraft(parsed);
      state.showPartParameters = false;
      renderAll();
      await initPreview();
      toast("JSON 已加载", "success");
    } catch (err) {
      toast(`加载失败：${err.message}`, "error");
    }
    e.target.value = "";
  });

  // 元信息
  $$('[data-meta]').forEach((input) => {
    input.addEventListener('change', () => {
      const key = input.dataset.meta;
      state.draft[key] = input.value;
      renderJsonPreview();
    });
  });

  // 添加按钮
  $$('[data-add]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const kind = btn.dataset.add;
      if (kind === 'parameter') {
        state.draft.parameters.push({
          key: `param${state.draft.parameters.length + 1}`,
          label: "新参数",
          type: "number",
          defaultValue: 0,
          unit: "mm",
          description: "",
        });
        renderParamTable();
        renderJsonPreview();
      } else if (kind === 'slot') {
        const slotId = `slot-${Date.now().toString(36)}`;
        state.draft.partSlots.push({ slotId, slotName: "新槽位", partTemplateId: state.parts[0]?.id || "", quantity: 1, drivenParams: {}, transform: { position: [0, 0, 0], rotation: [0, 0, 0] } });
        state.selection = slotId;
        state.showPartParameters = false;
        renderAll();
        refreshPreview();
      } else if (kind === 'rule') {
        state.draft.rules.push({ id: `rule-${Date.now().toString(36)}`, type: "formula", target: "", expression: "", enabled: true });
        renderRuleTable();
        renderJsonPreview();
      }
    });
  });

  // 删除按钮（委托）
  document.addEventListener('click', (e) => {
    const delegatedAction = e.target.closest('[data-action="toggle-part-parameters"]');
    if (delegatedAction) {
      handleAction('toggle-part-parameters');
      return;
    }
    const addPart = e.target.closest('[data-add-part]');
    if (addPart) {
      const partId = addPart.dataset.addPart;
      const part = state.parts.find((p) => p.id === partId);
      if (!part) return;
      const slotId = `slot-${Date.now().toString(36)}`;
      state.draft.partSlots.push({
        slotId,
        slotName: part.name,
        partTemplateId: partId,
        quantity: 1,
        drivenParams: {},
        transform: { position: [0, 0, 0], rotation: [0, 0, 0] },
      });
      state.selection = slotId;
      state.showPartParameters = false;
      renderAll();
      refreshPreview();
      return;
    }
    const selectSlot = e.target.closest('[data-select-slot]');
    if (selectSlot) {
      if (state.selection !== selectSlot.dataset.selectSlot) state.showPartParameters = false;
      state.selection = selectSlot.dataset.selectSlot;
      renderSlotList();
      renderSelectedPartParameters();
      state.editor?.store?.select(state.selection);
      return;
    }
    const removeSlot = e.target.closest('[data-remove-slot]');
    if (removeSlot) {
      const id = removeSlot.dataset.removeSlot;
      state.draft.partSlots = state.draft.partSlots.filter((s) => s.slotId !== id);
      if (state.selection === id) state.selection = "";
      state.showPartParameters = false;
      renderAll();
      refreshPreview();
      return;
    }
    const removeParam = e.target.closest('[data-remove-param]');
    if (removeParam) {
      const i = Number(removeParam.dataset.removeParam);
      state.draft.parameters.splice(i, 1);
      renderParamTable();
      renderJsonPreview();
      return;
    }
    const removeSlotRow = e.target.closest('[data-remove-slot-row]');
    if (removeSlotRow) {
      const i = Number(removeSlotRow.dataset.removeSlotRow);
      state.draft.partSlots.splice(i, 1);
      state.showPartParameters = false;
      renderAll();
      refreshPreview();
      return;
    }
    const removeRule = e.target.closest('[data-remove-rule]');
    if (removeRule) {
      const i = Number(removeRule.dataset.removeRule);
      state.draft.rules.splice(i, 1);
      renderRuleTable();
      renderJsonPreview();
      return;
    }
  });

  // 参数/槽位/规则输入（委托 change）
  document.addEventListener('change', (e) => {
    const t = e.target;
    const setParam = t.dataset.param;
    const setSlot = t.dataset.slot;
    const setRule = t.dataset.rule;
    if (setParam) {
      const [i, key] = setParam.split('.');
      const val = t.type === 'select-one' ? t.value : (key === 'defaultValue' ? coerce(t.value) : t.value);
      state.draft.parameters[Number(i)][key] = val;
      renderJsonPreview();
    } else if (setSlot) {
      const [i, key, sub] = setSlot.split('.');
      const slot = state.draft.partSlots[Number(i)];
      if (sub === 'position' || sub === 'rotation') {
        slot.transform = slot.transform || {};
        slot.transform[sub] = parseArray(t.value);
      } else if (key === 'transform') {
        // transform.position / rotation 已处理
      } else if (key === 'drivenParams') {
        slot[key] = parseLooseMap(t.value);
      } else {
        slot[key] = key === 'quantity' ? Number(t.value) : t.value;
        if (key === 'partTemplateId') state.showPartParameters = false;
      }
      renderJsonPreview();
      renderSelectedPartParameters();
      if (sub) refreshPreview(); // transform 变化刷新3D
    } else if (setRule) {
      const [i, key] = setRule.split('.');
      state.draft.rules[Number(i)][key] = t.value;
      renderJsonPreview();
    }
  });

  // 工具栏
  $$('[data-mode]').forEach((btn) => btn.addEventListener('click', () => {
    $$('[data-mode]').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    state.editor?.setMode(btn.dataset.mode);
  }));
  $$('[data-space]').forEach((btn) => btn.addEventListener('click', () => {
    $$('[data-space]').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    state.editor?.setSpace(btn.dataset.space);
  }));
  $('[data-grid-snap]')?.addEventListener('change', () => {
    state.editor?.setSnaps($('[data-grid-snap]').value, $('[data-angle-snap]').value);
  });
  $('[data-angle-snap]')?.addEventListener('change', () => {
    state.editor?.setSnaps($('[data-grid-snap]').value, $('[data-angle-snap]').value);
  });
  $$('[data-toggle]').forEach((btn) => btn.addEventListener('click', () => {
    const kind = btn.dataset.toggle;
    if (kind === 'axes') {
      const on = state.editor?.toggleAxes();
      btn.classList.toggle('active', on);
    } else if (kind === 'interfaces') {
      const on = state.editor?.toggleInterfaces();
      btn.classList.toggle('active', on);
    } else if (kind === 'local-axes') {
      const on = toggleLocalAxes();
      btn.classList.toggle('active', on);
    }
  }));
  $$('[data-action]').forEach((btn) => {
    if (['undo', 'redo', 'delete'].includes(btn.dataset.action)) {
      btn.addEventListener('click', () => {
        const a = btn.dataset.action;
        if (a === 'undo') state.editor?.undo();
        else if (a === 'redo') state.editor?.redo();
        else if (a === 'delete') {
          state.editor?.deleteSelection();
          setTimeout(refreshPreview, 50);
        }
      });
    }
  });

  // 接口贴合面板：槽位变化时更新接口下拉
  mateSourceSlotEl?.addEventListener('change', updateInterfaceOptions);
  mateTargetSlotEl?.addEventListener('change', updateInterfaceOptions);

  // 删除约束（委托）
  document.addEventListener('click', (e) => {
    const rmConstraint = e.target.closest('[data-remove-constraint]');
    if (rmConstraint) {
      const i = Number(rmConstraint.dataset.removeConstraint);
      state.draft.constraints.splice(i, 1);
      renderMateConstraints();
      renderJsonPreview();
    }
  });

  // 键盘
  window.addEventListener('keydown', (e) => {
    if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement) return;
    const k = e.key.toLowerCase();
    if (k === 'w') $$('[data-mode="translate"]')[0]?.click();
    else if (k === 'e') $$('[data-mode="rotate"]')[0]?.click();
    else if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); e.shiftKey ? state.editor?.redo() : state.editor?.undo(); }
  });
}

function coerce(v) { const n = Number(v); return Number.isFinite(n) && String(v).trim() !== "" ? n : v; }
function parseArray(s) {
  try { return JSON.parse(s); } catch { return String(s).split(/[,\s]+/).filter(Boolean).map(Number); }
}
function parseLooseMap(s) {
  const t = String(s || "").trim();
  if (!t) return {};
  try { return JSON.parse(t); } catch {
    return Object.fromEntries(t.split(",").map((p) => p.trim()).filter(Boolean).map((p) => {
      const [k, ...r] = p.split(":"); return [k.trim(), r.join(":").trim()];
    }).filter(([k]) => k));
  }
}

function valuesUnique(items, key, label, errors) {
  const seen = new Set();
  for (const item of items) {
    const value = String(item[key] || "").trim();
    if (!value) {
      errors.push(`${label}不能为空`);
      continue;
    }
    if (seen.has(value)) errors.push(`${label}重复：${value}`);
    seen.add(value);
  }
}

function isNumberArray(value, length) {
  return Array.isArray(value) && value.length === length && value.every((item) => Number.isFinite(Number(item)));
}

function validateDraftForGeneration() {
  const errors = [];
  if (!String(state.draft.templateId || "").trim()) errors.push("模板编号不能为空");
  if (!String(state.draft.templateName || "").trim()) errors.push("模板名称不能为空");
  if (!/^[A-Za-z0-9_-]+$/.test(String(state.draft.templateId || ""))) {
    errors.push("模板编号只能包含字母、数字、下划线和短横线");
  }
  valuesUnique(state.draft.parameters || [], "key", "参数 key", errors);
  valuesUnique(state.draft.partSlots || [], "slotId", "槽位 ID", errors);
  for (const slot of state.draft.partSlots || []) {
    if (!slot.partTemplateId && !slot.partTemplateAlias && !slot.partCode) {
      errors.push(`槽位 ${slot.slotId || slot.slotName || ""} 未选择零件模板`);
    }
    const transform = normalizeSlotTransform(slot.transform);
    if (!isNumberArray(transform.position, 3) || !isNumberArray(transform.rotation, 3) || !isNumberArray(transform.scale, 3)) {
      errors.push(`槽位 ${slot.slotId || slot.slotName || ""} 的 transform 无效`);
    }
  }
  const slotIds = new Set((state.draft.partSlots || []).map((slot) => slot.slotId));
  for (const constraint of state.draft.constraints || []) {
    const source = constraint.sourceSlotId || String(constraint.from || "").split(".")[0];
    const target = constraint.targetSlotId || String(constraint.to || "").split(".")[0];
    if (source && !slotIds.has(source)) errors.push(`约束引用了不存在的源槽位：${source}`);
    if (target && !slotIds.has(target)) errors.push(`约束引用了不存在的目标槽位：${target}`);
  }
  if (errors.length) {
    toast(errors[0], "error");
    setStatus("模板校验失败", errors.slice(0, 3).join("；"));
    return false;
  }
  return true;
}

function parameterValue(parameter) {
  const raw = parameter.defaultValue ?? parameter.default;
  if (raw === "" || raw === undefined || raw === null) return undefined;
  if (parameter.type === "boolean") return raw === true || raw === "true" || raw === "1";
  if (parameter.type === "integer") return Number.parseInt(raw, 10);
  if (parameter.type === "number") return Number(raw);
  return raw;
}

function collectRuntimeParameters() {
  const params = {};
  for (const parameter of state.draft.parameters || []) {
    if (!parameter.key) continue;
    const value = parameterValue(parameter);
    if (value !== undefined && !(typeof value === "number" && Number.isNaN(value))) {
      params[parameter.key] = value;
    }
  }
  return params;
}

function constraintEndpoint(constraint, role) {
  const slotKey = role === "source" ? "sourceSlotId" : "targetSlotId";
  const ifaceKey = role === "source" ? "sourceInterfaceId" : "targetInterfaceId";
  const refKey = role === "source" ? "from" : "to";
  const ref = constraint[refKey] || "";
  const [slotId, interfaceId] = String(ref).split(".");
  return {
    slotId: constraint[slotKey] || slotId || "",
    interfaceId: constraint[ifaceKey] || interfaceId || "",
  };
}

function formatVector(value) {
  return Array.isArray(value) ? `[${value.map((item) => Number.isFinite(Number(item)) ? Number(item).toFixed(3).replace(/\.?0+$/, "") : item).join(", ")}]` : "-";
}

function buildAssemblySummary(instance = null) {
  const data = instance || {};
  const params = data.parameters || collectRuntimeParameters();
  const slots = data.slots || state.draft.partSlots || [];
  const constraints = data.constraints || state.draft.constraints || [];
  const validation = data.constraintValidation || [];
  const lines = [
    "RuiWare component assembly context for Codex",
    "",
    `Template: ${state.draft.templateId || data.templateId || ""} / ${state.draft.templateName || data.templateName || ""}`,
    "",
    "Parameters:",
  ];
  for (const [key, value] of Object.entries(params)) {
    const parameter = (state.draft.parameters || []).find((item) => item.key === key) || {};
    const description = parameter.description ? `   ${parameter.description}` : "";
    lines.push(`- ${key}: ${JSON.stringify(value)}${parameter.unit ? ` ${parameter.unit}` : ""}${parameter.label ? `   ${parameter.label}` : ""}${description}`);
  }
  if (!Object.keys(params).length) lines.push("- none");
  lines.push("", "Slots:");
  for (const slot of slots) {
    const transform = normalizeSlotTransform(slot.transform);
    const driven = slot.parameters || slot.drivenParams || {};
    const derived = slot.derivedFromConstraints || [];
    lines.push(`- ${slot.slotId}: ${slot.slotName || slot.role || ""}, part=${slot.partTemplateId || slot.partTemplateAlias || ""}, pos=${formatVector(transform.position)}, rot=${formatVector(transform.rotation)}, driven=${JSON.stringify(driven)}, derivedFrom=${derived.length ? derived.join(",") : "-"}`);
  }
  if (!slots.length) lines.push("- none");
  lines.push("", "Constraints:");
  for (const constraint of constraints) {
    const source = constraintEndpoint(constraint, "source");
    const target = constraintEndpoint(constraint, "target");
    lines.push(`- ${constraint.id || constraint.type}: ${constraint.type || "constraint"} ${source.slotId}.${source.interfaceId} -> ${target.slotId}.${target.interfaceId}; drives=${constraint.drivesTransformOf || source.slotId || "-"}; active=${constraint.status || "active"}; note=${constraint.note || ""}`);
  }
  if (!constraints.length) lines.push("- none");
  lines.push("", "Constraint validation:");
  for (const item of validation) lines.push(`- ${item.passed ? "PASS" : "FAIL"} ${item.id || ""}: ${item.message || ""}`);
  if (!validation.length) lines.push("- not run yet");
  lines.push(
    "",
    "Instruction for Codex:",
    "- Treat constraints as the design intent and transforms as derived results.",
    "- When parameters change, update generator formulas so constrained slots recompute instead of hard-coding one dragged transform.",
    "- Preserve slot/interface/constraint ids unless a requested change requires renaming.",
  );
  return lines.join("\n");
}

function buildParameterPromptBlock() {
  const parameters = state.draft.parameters || [];
  if (!parameters.length) return "- none";
  return parameters.map((parameter) => [
    `- ${parameter.key || ""}: ${parameter.label || ""}`,
    `  type=${parameter.type || "number"}; default=${JSON.stringify(parameter.defaultValue ?? "")}; unit=${parameter.unit || "-"}`,
    `  naturalLanguageDescription=${parameter.description || "未填写，请根据组件需求补充"}`,
  ].join("\n")).join("\n");
}

function buildTemplateModificationPrompt() {
  const goal = (promptGoalInputEl?.value || "").trim() || "请根据当前组件模板 draft 和装配语义，完善组件模板代码生成器输出的模板代码。";
  const extraConstraints = (promptConstraintInputEl?.value || "").trim() || "保留已有 templateId、slotId、interfaceId、constraint id；把约束作为设计意图，把拖拽 transform 作为可由参数和约束重算的派生结果。";
  const acceptance = (promptAcceptanceInputEl?.value || "").trim() || "生成代码后应通过语法检查；参数变化时相关槽位重新计算；不要把实例验证对比逻辑写回组件模板代码生成器。";
  const lines = [
    "请根据以下提示词修改 RuiWare 组件模板。",
    "",
    "开发人员补充目标:",
    goal,
    "",
    "开发人员补充约束:",
    extraConstraints,
    "",
    "验收要求:",
    acceptance,
    "",
    "组件参数语义:",
    buildParameterPromptBlock(),
    "",
    buildAssemblySummary(),
    "",
    "当前完整 template.json draft:",
    JSON.stringify(state.draft, null, 2),
    "",
    "修改指令:",
    "- 优先修改生成器公式、规则和约束表达，使组件实例由参数驱动生成。",
    "- 不要删除有效的零部件槽位、接口引用和 CAD 辅助字段，除非它们与需求冲突。",
    "- 若发现自然语言描述与 JSON 字段冲突，先指出冲突，再按组件模板设计意图修正。",
  ];
  return lines.join("\n");
}

async function showPromptText() {
  const text = buildTemplateModificationPrompt();
  if (promptTextOutputEl) promptTextOutputEl.value = text;
  if (promptDialogEl?.showModal) {
    promptDialogEl.showModal();
  } else {
    await navigator.clipboard?.writeText(text);
    toast("浏览器不支持弹窗，提示词已复制", "success");
  }
}

async function copyPromptText() {
  const text = promptTextOutputEl?.value || buildTemplateModificationPrompt();
  await navigator.clipboard?.writeText(text);
  toast("提示词已复制", "success");
}

function buildCadBrief(instance = null) {
  const data = instance || {};
  const params = data.parameters || collectRuntimeParameters();
  const slots = data.slots || state.draft.partSlots || [];
  const constraints = data.constraints || state.draft.constraints || [];
  const validation = data.constraintValidation || [];
  const lines = [
    "CAD brief for RuiWare component template",
    "",
    `- Model: ${state.draft.templateName || data.templateName || state.draft.templateId || "component-template"} assembly`,
    "- Output: STEP primary; GLB/snapshot are secondary validation artifacts.",
    "- Units: millimeters.",
    "- Coordinate convention: use part-local frames from each slot; assembly transforms are in template/world mm coordinates.",
    "- CAD skill workflow: generate or inspect STEP, run refs --facts --planes --positioning, then measure/align mating datums and capture a snapshot.",
    "",
    "Parameters:",
  ];
  for (const [key, value] of Object.entries(params)) {
    const parameter = (state.draft.parameters || []).find((item) => item.key === key) || {};
    const description = parameter.description ? `   ${parameter.description}` : "";
    lines.push(`- ${key}: ${JSON.stringify(value)}${parameter.unit ? ` ${parameter.unit}` : ""}${parameter.label ? `   ${parameter.label}` : ""}${description}`);
  }
  if (!Object.keys(params).length) lines.push("- none");
  lines.push("", "Slots and assets:");
  for (const slot of slots) {
    const transform = normalizeSlotTransform(slot.transform);
    const partId = slot.partTemplateId || slot.partTemplateAlias || "";
    const glb = slot.assets?.glb || slotAsset(slot, "glb") || "";
    const interfaces = slot.assets?.interfaces || slotAsset(slot, "interfaces") || "";
    lines.push(`- ${slot.slotId}: ${slot.slotName || slot.role || ""}`);
    lines.push(`  partTemplateId: ${partId}`);
    lines.push(`  position: ${formatVector(transform.position)}; rotationDeg: ${formatVector(transform.rotation)}`);
    lines.push(`  drivenParams: ${JSON.stringify(slot.parameters || slot.drivenParams || {})}`);
    lines.push(`  assets: glb=${glb || "-"}, interfaces=${interfaces || "-"}`);
  }
  if (!slots.length) lines.push("- none");
  lines.push("", "Mating and constraints:");
  for (const constraint of constraints) {
    const source = constraintEndpoint(constraint, "source");
    const target = constraintEndpoint(constraint, "target");
    lines.push(`- ${constraint.id || constraint.type || "constraint"}: ${constraint.type || "mate"} ${source.slotId}.${source.interfaceId} -> ${target.slotId}.${target.interfaceId}; offset=${constraint.offsetMm ?? constraint.offset ?? 0}; alignNormal=${constraint.alignNormal !== false}; drives=${constraint.drivesTransformOf || source.slotId || "-"}`);
  }
  if (!constraints.length) lines.push("- none");
  lines.push("", "Existing template validation:");
  for (const item of validation) lines.push(`- ${item.passed ? "PASS" : "FAIL"} ${item.id || ""}: ${item.message || ""}`);
  if (!validation.length) lines.push("- not run yet");
  lines.push(
    "",
    "CAD validation targets:",
    "- Confirm every slot resolves to a visible solid or documented placeholder envelope.",
    "- Confirm all referenced interface IDs exist in the corresponding part interface JSON.",
    "- Check assembly bounding box and child occurrence transforms.",
    "- Validate mate pairs with read-only align/measure checks; fix source formulas or constraints if deltas are not acceptable.",
    "- Do not claim structural safety, tolerance compliance, or manufacturability unless those analyses are separately performed.",
    "",
    "Template JSON:",
    JSON.stringify(state.draft, null, 2),
  );
  return lines.join("\n");
}

function renderCadReport(report = state.cadReport) {
  if (!cadAssistViewEl) return;
  if (!report) {
    cadAssistViewEl.innerHTML = `<p class="cad-empty">可用 CAD/text-to-CAD 技能检查装配关系、接口贴合、包围盒、STEP 输出和几何快照。</p>`;
    return;
  }
  const paths = report.paths || {};
  const checks = report.checks || [];
  const warnings = report.warnings || [];
  const pathRows = Object.entries(paths).map(([key, value]) => `
    <div class="cad-report-row"><strong>${esc(key)}</strong><code>${esc(value)}</code></div>
  `).join("");
  const checkRows = checks.map((check) => {
    const status = check.status || (check.passed === true ? "pass" : check.passed === false ? "fail" : "warn");
    const label = status === "pass" ? "PASS" : status === "fail" ? "FAIL" : "WARN";
    return `
      <div class="cad-check-item">
        <span class="cad-status-${esc(status)}">${label}</span>
        <span>${esc(check.message || check.name || check.id || "")}</span>
      </div>`;
  }).join("");
  const warningRows = warnings.map((item) => `
    <div class="cad-check-item">
      <span class="cad-status-warn">WARN</span>
      <span>${esc(item)}</span>
    </div>`).join("");
  cadAssistViewEl.innerHTML = `
    <p class="cad-report-title">${esc(report.title || "CAD 辅助结果")}</p>
    ${pathRows || `<p class="cad-empty">${esc(report.message || "已生成 CAD 辅助信息。")}</p>`}
    <div class="cad-check-list">
      ${checkRows}
      ${warningRows}
    </div>
  `;
}

async function generateCadDraftFromPrompt() {
  const prompt = (cadPromptInputEl?.value || state.draft.description || "").trim();
  if (!prompt) return toast("请先输入组件需求描述", "error");
  try {
    setStatus("正在根据自然语言需求生成初始组件模板...");
    const result = await api('/api/component-template-builder/cad-draft', {
      method: 'POST',
      body: JSON.stringify({ prompt, currentTemplate: state.draft }),
    });
    state.draft = normalizeTemplateDraft(result.template || {});
    state.selection = state.draft.partSlots[0]?.slotId || "";
    state.showPartParameters = false;
    state.cadReport = {
      title: "初始模板草案已生成",
      message: "请检查槽位、参数和默认约束，再生成代码，并在实例生成器中验证。",
      warnings: result.warnings || [],
      checks: [
        { status: "pass", message: `已生成 ${state.draft.partSlots.length} 个零部件槽位` },
        { status: state.draft.constraints.length ? "pass" : "warn", message: `已生成 ${state.draft.constraints.length} 条装配约束` },
      ],
    };
    renderAll();
    await initPreview();
    renderCadReport();
    toast("初始组件模板草案已生成", "success");
  } catch (err) {
    toast(`CAD 草案生成失败：${err.message}`, "error");
    setStatus("CAD 草案生成失败");
  }
}

async function createCadHandoff() {
  try {
    setStatus("正在生成 CAD 检查包...");
    const result = await api('/api/component-template-builder/cad-handoff', {
      method: 'POST',
      body: JSON.stringify({
        template: state.draft,
        instance: null,
        cadBrief: buildCadBrief(),
      }),
    });
    state.cadReport = result.report || result;
    renderCadReport();
    toast("CAD 检查包已生成", "success");
    setStatus("CAD 检查包已生成", "可复制 CAD Brief 给 Codex，使用 CAD/text-to-CAD 技能继续 STEP 验证");
  } catch (err) {
    toast(`CAD 检查包生成失败：${err.message}`, "error");
    setStatus("CAD 检查包生成失败");
  }
}

async function copyCadBrief() {
  await navigator.clipboard?.writeText(buildCadBrief());
  toast("CAD Brief 已复制，可粘贴给 Codex/CAD 技能继续检查", "success");
}

function applyJsonFromPreview() {
  try {
    const parsed = JSON.parse(jsonPreviewEl.value);
    state.draft = normalizeTemplateDraft(parsed);
    state.showPartParameters = false;
    renderAll();
    initPreview();
    toast("JSON 已应用", "success");
  } catch (err) {
    toast(`JSON 格式错误：${err.message}`, "error");
  }
}

async function toggleSelectedPartParameters() {
  const slot = selectedSlot();
  const part = selectedPart();
  if (!slot) return toast("请先选中一个零件槽位", "error");
  if (!part) return toast("当前槽位未匹配到零部件模板", "error");
  if (state.showPartParameters) {
    state.showPartParameters = false;
    renderSelectedPartParameters();
    return;
  }
  state.showPartParameters = true;
  renderSelectedPartParameters();
  try {
    await loadSelectedPartTemplate();
    renderSelectedPartParameters();
  } catch (err) {
    state.showPartParameters = false;
    renderSelectedPartParameters();
    toast(`零部件参数加载失败：${err.message}`, "error");
  }
}

// ---------- 顶部动作 ----------
async function handleAction(action) {
  if (action === 'new') {
    state.draft = newDraft();
    state.selection = "";
    state.showPartParameters = false;
    renderAll();
    initPreview();
    toast("已新建空模板", "success");
  } else if (action === 'save') {
    const blob = new Blob([JSON.stringify(state.draft, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${state.draft.templateId || "template"}.json`;
    a.click();
  } else if (action === 'view-prompt') {
    await showPromptText();
  } else if (action === 'open-instance-builder') {
    const templateDir = encodeURIComponent(state.draft.templateId || "");
    window.open(`/component-template/instance-builder.html${templateDir ? `?template=${templateDir}` : ""}`, "_blank", "noopener");
  } else if (action === 'copy-prompt') {
    await copyPromptText();
  } else if (action === 'toggle-part-parameters') {
    await toggleSelectedPartParameters();
  } else if (action === 'cad-draft') {
    await generateCadDraftFromPrompt();
  } else if (action === 'cad-handoff') {
    await createCadHandoff();
  } else if (action === 'copy-cad-brief') {
    await copyCadBrief();
  } else if (action === 'copy-json') {
    await navigator.clipboard?.writeText(jsonPreviewEl.value);
    toast("JSON 已复制", "success");
  } else if (action === 'apply-json') {
    applyJsonFromPreview();
  } else if (action === 'generate') {
    await generateCode();
  } else if (action === 'do-mate') {
    await doMate();
  } else if (action === 'highlight-iface') {
    highlightSelectedInterface();
  }
}

async function generateCode() {
  if (!validateDraftForGeneration()) return;
  try {
    setStatus("正在生成代码...");
    const result = await api('/api/component-template-builder/generate', {
      method: 'POST',
      body: JSON.stringify({ template: state.draft }),
    });
    toast(`代码已生成：${result.templateDir}`, "success");
    setStatus(`代码已生成到 component-template/${result.templateDir}/`,
      "可查看提示词让 Codex 继续细化；实例验证请在独立实例生成器中完成");
  } catch (err) {
    toast(`生成失败：${err.message}`, "error");
    setStatus("生成失败");
  }
}

// ---------- 接口贴合 ----------
async function doMate() {
  const srcSlot = mateSourceSlotEl?.value;
  const srcIface = mateSourceIfaceEl?.value;
  const tgtSlot = mateTargetSlotEl?.value;
  const tgtIface = mateTargetIfaceEl?.value;
  if (!srcSlot || !srcIface || !tgtSlot || !tgtIface) {
    return toast("请选择源零件、源接口、目标零件、目标接口", "error");
  }
  if (srcSlot === tgtSlot) {
    return toast("源零件和目标零件不能相同", "error");
  }
  const offset = Number(mateOffsetEl?.value || 0);
  const alignNormal = mateAlignNormalEl?.checked !== false;
  try {
    state.editor?.mate(srcSlot, srcIface, tgtSlot, tgtIface, offset, alignNormal);
    // 贴合后同步 transform 回 draft
    const snapshot = state.editor?.store?.snapshot?.();
    if (snapshot?.draft?.slots) {
      syncTransformsFromEditor(snapshot.draft.slots);
    }
    // 约束已由 mate() 写入 editor.store.draft.constraints
    if (state.editor?.store?.draft?.constraints) {
      state.draft.constraints = JSON.parse(JSON.stringify(state.editor.store.draft.constraints));
    }
    renderSlotTable();
    renderJsonPreview();
    renderMateConstraints();
    toast("接口已贴合", "success");
  } catch (err) {
    toast(`贴合失败：${err.message}`, "error");
  }
}

function highlightSelectedInterface() {
  const slotId = mateSourceSlotEl?.value || mateTargetSlotEl?.value;
  const ifaceId = mateSourceSlotEl?.value ? mateSourceIfaceEl?.value : mateTargetIfaceEl?.value;
  if (!slotId || !ifaceId) return toast("请先选择零件和接口", "error");
  if (!state.editor) return;
  const object = state.editor.objectById.get(slotId);
  const iface = object?.userData?.interfaces?.find((i) => i.id === ifaceId);
  if (!iface) return toast("找不到该接口", "error");
  // 清除旧高亮
  if (state.ifaceHighlight) {
    state.ifaceHighlight.parent?.remove(state.ifaceHighlight);
    state.ifaceHighlight = null;
  }
  // 创建高亮 marker
  const pos = iface.position || [0, 0, 0];
  const normal = iface.normal || [0, 0, 1];
  const group = new THREE.Group();
  group.userData.ifaceHighlight = true;
  const sphere = new THREE.Mesh(
    new THREE.SphereGeometry(8 * 0.001, 12, 10),
    new THREE.MeshBasicMaterial({ color: 0xff00ff, depthTest: false }),
  );
  sphere.position.set(pos[0] * 0.001, pos[1] * 0.001, pos[2] * 0.001);
  group.add(sphere);
  const arrow = new THREE.ArrowHelper(
    new THREE.Vector3(...normal).normalize(),
    new THREE.Vector3(pos[0] * 0.001, pos[1] * 0.001, pos[2] * 0.001),
    0.1,
    0xff00ff,
    0.03,
    0.015,
  );
  group.add(arrow);
  object.add(group);
  state.ifaceHighlight = group;
  toast(`已高亮接口 ${ifaceId}`, "success");
}

// ---------- 启动 ----------
async function init() {
  bindEvents();
  renderAll();
  try {
    const data = await api('/api/component-template-builder/parts');
    state.parts = data.items || [];
    renderPartLibrary();
    setStatus(`就绪 · ${state.parts.length} 个零部件可用`, "从左侧选择零件加入装配");
  } catch (err) {
    setStatus("零部件库加载失败", err.message);
    toast(`零部件库加载失败：${err.message}`, "error");
  }
}

init();
