import {mountRackUnitViewer} from "./rack-unit-viewer.js";

const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
}[char]));

const display = (value, fallback = "-") => value === undefined || value === null || value === "" ? fallback : String(value);

export async function mountRackUnitDesigner(options) {
  const controller = new RackUnitDesigner(options);
  await controller.init();
  return controller;
}

class RackUnitDesigner {
  constructor({host, unitId, request, onClose}) {
    this.host = host;
    this.unitId = Number(unitId);
    this.request = request;
    this.onClose = onClose || (() => {});
    this.params = {};
    this.result = null;
    this.viewer = null;
    this.viewerMode = "view";
    this.selectedNodeId = "";
    this.message = "正在读取单元模板...";
    this.destroyed = false;
  }

  async init() {
    try {
      this.unit = await this.request(`/api/rack-units/${this.unitId}/template`);
      const template = this.unit.template || {};
      for (const [name, definition] of Object.entries(template.parameters || {})) {
        this.params[name] = template.params?.[name] ?? definition.default ?? "";
      }
      this.message = "模板已加载，正在按当前参数求解...";
      this.render();
      await this.solve(true);
    } catch (error) {
      this.message = `单元设计器加载失败：${error.message}`;
      this.renderLoadFailure();
    }
  }

  renderLoadFailure() {
    this.disposeViewer();
    this.host.innerHTML = `
      <section class="rack-unit-design-page">
        <header class="rud-head">
          <button class="ghost" data-rud-back type="button">← 返回单元库</button>
          <div><p>RACK UNIT DESIGN</p><h2>单元设计器</h2></div>
        </header>
        <article class="panel rud-load-error">
          <strong>无法打开单元设计器</strong>
          <p>${escapeHtml(this.message)}</p>
        </article>
      </section>`;
    this.host.querySelector("[data-rud-back]")?.addEventListener("click", () => this.close());
  }

  render() {
    if (this.destroyed || !this.unit) return;
    this.disposeViewer();
    const template = this.unit.template || {};
    const summary = this.result?.summary || {};
    const solvedOk = Boolean(this.result?.summary?.ok);
    this.host.innerHTML = `
      <section class="rack-unit-design-page">
        <header class="rud-head">
          <div class="rud-head-main">
            <button class="ghost" data-rud-back type="button">← 返回单元库</button>
            <div>
              <p>RACK UNIT DESIGN · ${escapeHtml(this.unit.code)}</p>
              <h2>${escapeHtml(this.unit.name)}</h2>
              <span>${escapeHtml(this.unit.rackType)} · ${escapeHtml(this.unit.unitKind)}</span>
            </div>
          </div>
          <div class="rud-head-actions">
            <span class="rud-solve-state ${this.result ? (solvedOk ? "ok" : "bad") : "idle"}">${this.result ? (solvedOk ? "求解通过" : `存在 ${summary.errorCount || 0} 个问题`) : "尚未求解"}</span>
            <button class="ghost" data-rud-export type="button" ${this.result ? "" : "disabled"}>导出 BOM</button>
            <button class="primary" data-rud-save type="button">保存参数</button>
          </div>
        </header>

        <div class="rud-workspace">
          <aside class="rud-parameters">
            <div class="rud-panel-title"><div><small>① PARAMETERS</small><h3>设计参数</h3></div><span>${Object.keys(template.parameters || {}).length} 项</span></div>
            <form data-rud-form>
              <div class="rud-param-list">${this.renderParameterFields()}</div>
              <button class="primary rud-solve-button" data-rud-solve type="submit">求解装配</button>
            </form>
            <div class="rud-message ${this.result?.summary?.ok ? "ok" : ""}" data-rud-message>${escapeHtml(this.message)}</div>
            <section class="rud-param-help">
              <strong>参数传播</strong>
              <p>单元参数 → 组件参数 → 零件参数。固定参数由模板锁定，不能在此覆盖。</p>
            </section>
          </aside>

          <main class="rud-stage">
            <div class="rud-stage-head">
              <div><small>② 3D ASSEMBLY</small><h3>装配预览</h3></div>
              <div class="rud-stage-actions">
                <span data-rud-selection>${this.selectedNodeId ? escapeHtml(this.selectedNodeId) : "点击模型或装配树选择零件"}</span>
                <div class="rud-view-tools" role="group" aria-label="货架单元 3D 操作">
                  <button class="ghost ${this.viewerMode === "view" ? "active" : ""}" data-rud-view-mode="view" type="button" aria-pressed="${this.viewerMode === "view"}" ${this.result ? "" : "disabled"}>浏览</button>
                  <button class="ghost ${this.viewerMode === "translate" ? "active" : ""}" data-rud-view-mode="translate" type="button" aria-pressed="${this.viewerMode === "translate"}" ${this.result ? "" : "disabled"}>移动</button>
                  <button class="ghost ${this.viewerMode === "rotate" ? "active" : ""}" data-rud-view-mode="rotate" type="button" aria-pressed="${this.viewerMode === "rotate"}" ${this.result ? "" : "disabled"}>旋转</button>
                  <button class="ghost" data-rud-reset type="button" ${this.result ? "" : "disabled"}>复位</button>
                  <button class="ghost" data-rud-fit type="button" ${this.result ? "" : "disabled"}>适配</button>
                </div>
              </div>
            </div>
            <div class="rud-three-host" data-rud-three>
              ${this.result ? `<div class="rud-three-loading">正在建立 3D 场景...</div>` : `<div class="rud-empty-stage"><strong>等待求解</strong><span>填写左侧参数后点击“求解装配”</span></div>`}
            </div>
            <div class="rud-summary">${this.renderSummary()}</div>
          </main>

          <aside class="rud-results">
            <div class="rud-panel-title"><div><small>③ RESULTS</small><h3>求解结果</h3></div><span>${this.result ? `${summary.constraintCount || 0} 条证据` : "-"}</span></div>
            ${this.renderErrors()}
            ${this.renderTree()}
            ${this.renderChecks()}
            ${this.renderBom()}
            ${this.renderEvidence()}
          </aside>
        </div>
      </section>`;
    this.bindEvents();
    if (this.result) queueMicrotask(() => this.mountViewer());
  }

  renderParameterFields() {
    return Object.entries(this.unit.template?.parameters || {}).map(([name, definition]) => {
      const type = definition.type || "number";
      const inputType = ["int", "number"].includes(type) ? "number" : "text";
      const step = type === "int" ? "1" : "any";
      const unit = definition.unit ? `<em>${escapeHtml(definition.unit)}</em>` : "";
      const limits = [definition.min !== undefined ? `最小 ${definition.min}` : "", definition.max !== undefined ? `最大 ${definition.max}` : ""].filter(Boolean).join(" · ");
      return `
        <label class="rud-param-field">
          <span>${escapeHtml(definition.label || name)}${unit}</span>
          <input data-rud-param="${escapeHtml(name)}" data-param-type="${escapeHtml(type)}" type="${inputType}" step="${step}" value="${escapeHtml(this.params[name])}" ${definition.min !== undefined ? `min="${definition.min}"` : ""} ${definition.max !== undefined ? `max="${definition.max}"` : ""} />
          <small>${escapeHtml(limits || name)}</small>
        </label>`;
    }).join("");
  }

  renderSummary() {
    const summary = this.result?.summary;
    if (!summary) return ["组件", "零件", "约束", "问题"].map((label) => `<article><span>${label}</span><strong>-</strong></article>`).join("");
    return [
      ["组件", summary.componentCount],
      ["零件", summary.partCount],
      ["约束", summary.constraintCount],
      ["问题", summary.errorCount],
    ].map(([label, value]) => `<article class="${label === "问题" && Number(value) ? "bad" : ""}"><span>${label}</span><strong>${display(value, "0")}</strong></article>`).join("");
  }

  renderErrors() {
    if (!this.result) return `<section class="rud-result-section"><div class="rud-section-head"><strong>错误定位</strong><span>-</span></div><p class="rud-empty">求解后显示错误信息</p></section>`;
    const errors = this.result.errors || [];
    if (!errors.length) return `<section class="rud-result-section rud-success"><div class="rud-section-head"><strong>错误定位</strong><span>0</span></div><p>参数、接口和空间校核均通过。</p></section>`;
    return `<section class="rud-result-section rud-error-section"><div class="rud-section-head"><strong>错误定位</strong><span>${errors.length}</span></div><div class="rud-error-list">${errors.map((item) => `<article><strong>${escapeHtml(item.rule || "rule")}</strong><span>${escapeHtml(item.slot || "unit")}${item.interface ? ` · ${escapeHtml(item.interface)}` : ""}</span><p>${escapeHtml(item.reason)}</p></article>`).join("")}</div></section>`;
  }

  renderTree() {
    if (!this.result) return `<section class="rud-result-section"><div class="rud-section-head"><strong>装配树</strong><span>-</span></div><p class="rud-empty">暂无装配节点</p></section>`;
    const nodes = this.result.nodes || [];
    const components = nodes.filter((node) => node.semanticType === "component");
    const children = new Map();
    nodes.filter((node) => node.semanticType === "part").forEach((node) => {
      if (!children.has(node.parentId)) children.set(node.parentId, []);
      children.get(node.parentId).push(node);
    });
    return `<section class="rud-result-section"><div class="rud-section-head"><strong>装配树</strong><span>${components.length}</span></div><div class="rud-tree">${components.map((component, index) => `
      <details ${index < 2 ? "open" : ""}>
        <summary><span>${escapeHtml(component.nodeId)}</span><small>${escapeHtml(component.componentCode)}</small></summary>
        <div>${(children.get(component.nodeId) || []).map((node) => `<button class="${this.selectedNodeId === node.nodeId ? "active" : ""}" data-rud-node="${escapeHtml(node.nodeId)}" type="button"><span>${escapeHtml(node.slotName || node.slotId)}</span><small>${escapeHtml(node.partRef || node.partTemplateId || "BOX")}</small></button>`).join("")}</div>
      </details>`).join("")}</div></section>`;
  }

  renderChecks() {
    if (!this.result) return `<section class="rud-result-section"><div class="rud-section-head"><strong>校核结果</strong><span>-</span></div><p class="rud-empty">暂无校核结果</p></section>`;
    const checks = this.result.checks || [];
    const labels = {clearance: "净空", collision: "碰撞", interface: "接口"};
    return `<section class="rud-result-section"><div class="rud-section-head"><strong>校核结果</strong><span>${checks.filter((item) => item.ok).length}/${checks.length}</span></div><div class="rud-check-list">${checks.map((item) => `<article class="${item.ok ? "ok" : "bad"}"><strong>${item.ok ? "✓" : "!"} ${labels[item.type] || escapeHtml(item.type)}</strong><span>${item.level ? `第 ${item.level} 层 · ` : ""}${item.gap !== undefined ? `间隙 ${display(item.gap)}mm` : escapeHtml(item.method || item.rule || "已校核")}</span></article>`).join("")}</div></section>`;
  }

  renderBomTable(rows, hardware = false) {
    if (!rows?.length) return `<p class="rud-empty">暂无数据</p>`;
    return `<div class="rud-table-wrap"><table><thead><tr><th>编码</th><th>名称</th><th>规格</th><th>数量</th><th>${hardware ? "小计" : "总用量"}</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${escapeHtml(row.materialCode || "-")}</td><td>${escapeHtml(row.name || row.material || "-")}</td><td>${escapeHtml(row.spec || "-")}</td><td>${display(row.count, "0")} ${escapeHtml(row.unit || "")}</td><td>${hardware ? (row.subtotal === null || row.subtotal === undefined ? "待定价" : `¥${row.subtotal}`) : display(row.total, "-")}</td></tr>`).join("")}</tbody></table></div>`;
  }

  renderBom() {
    if (!this.result) return `<section class="rud-result-section"><div class="rud-section-head"><strong>BOM</strong><span>-</span></div><p class="rud-empty">求解后自动生成</p></section>`;
    return `<section class="rud-result-section"><div class="rud-section-head"><strong>结构件 BOM</strong><span>${this.result.bom?.length || 0}</span></div>${this.renderBomTable(this.result.bom)}</section>
      <section class="rud-result-section"><div class="rud-section-head"><strong>五金 BOM</strong><span>${this.result.bomHardware?.length || 0}</span></div>${this.renderBomTable(this.result.bomHardware, true)}</section>`;
  }

  renderEvidence() {
    if (!this.result) return "";
    const evidence = this.result.evidence || [];
    return `<section class="rud-result-section"><details><summary class="rud-evidence-summary">装配证据 <span>${evidence.length}</span></summary><div class="rud-evidence-list">${evidence.map((item) => `<article class="${item.status === "satisfied" ? "ok" : "bad"}"><strong>${escapeHtml(item.constraintId)}</strong><span>${escapeHtml(item.source)} → ${escapeHtml(item.target)}</span><small>${escapeHtml(item.rule)} · ${escapeHtml(item.status)}</small></article>`).join("")}</div></details></section>`;
  }

  collectParams() {
    const result = {};
    this.host.querySelectorAll("[data-rud-param]").forEach((input) => {
      const name = input.dataset.rudParam;
      const type = input.dataset.paramType;
      result[name] = ["int", "number"].includes(type) ? Number(input.value) : input.value;
    });
    this.params = result;
    return result;
  }

  bindEvents() {
    this.host.querySelector("[data-rud-back]")?.addEventListener("click", () => this.close());
    this.host.querySelector("[data-rud-form]")?.addEventListener("submit", (event) => {
      event.preventDefault();
      this.solve(false);
    });
    this.host.querySelector("[data-rud-save]")?.addEventListener("click", () => this.save());
    this.host.querySelector("[data-rud-export]")?.addEventListener("click", () => this.exportBom());
    this.host.querySelector("[data-rud-fit]")?.addEventListener("click", () => this.viewer?.fit());
    this.host.querySelector("[data-rud-reset]")?.addEventListener("click", () => {
      this.viewer?.resetAssemblyTransform();
      this.setMessage("货架单元已回到底面原点。", true);
    });
    this.host.querySelectorAll("[data-rud-view-mode]").forEach((button) => {
      button.addEventListener("click", () => this.setViewerMode(button.dataset.rudViewMode));
    });
    this.host.querySelectorAll("[data-rud-node]").forEach((button) => {
      button.addEventListener("click", () => this.selectNode(button.dataset.rudNode, false));
    });
  }

  setViewerMode(mode) {
    const normalized = ["translate", "rotate"].includes(mode) ? mode : "view";
    this.viewerMode = this.viewer?.setInteractionMode(normalized) || normalized;
    this.host.querySelectorAll("[data-rud-view-mode]").forEach((button) => {
      const active = button.dataset.rudViewMode === this.viewerMode;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
  }

  setBusy(busy, message) {
    const solveButton = this.host.querySelector("[data-rud-solve]");
    const saveButton = this.host.querySelector("[data-rud-save]");
    if (solveButton) {
      solveButton.disabled = busy;
      solveButton.textContent = busy ? "求解中..." : "求解装配";
    }
    if (saveButton) saveButton.disabled = busy;
    if (message) this.setMessage(message);
  }

  setMessage(message, ok = false) {
    this.message = message;
    const host = this.host.querySelector("[data-rud-message]");
    if (host) {
      host.textContent = message;
      host.classList.toggle("ok", ok);
    }
  }

  async solve(silent) {
    if (this.destroyed) return;
    const params = silent ? this.params : this.collectParams();
    this.setBusy(true, "正在展开组件阵列、匹配接口并计算 BOM...");
    try {
      this.result = await this.request(`/api/rack-units/${this.unitId}/solve`, {
        method: "POST",
        body: JSON.stringify({params}),
      });
      this.message = this.result.summary?.ok
        ? `求解完成：${this.result.summary.componentCount} 个组件、${this.result.summary.partCount} 个零件。`
        : `求解完成，但存在 ${this.result.summary?.errorCount || 0} 个问题。`;
      this.render();
    } catch (error) {
      this.setBusy(false);
      this.setMessage(`求解失败：${error.message}`);
    }
  }

  async save() {
    const params = this.collectParams();
    this.setBusy(true, "正在保存参数快照...");
    try {
      const saved = await this.request(`/api/rack-units/${this.unitId}/save`, {
        method: "POST",
        body: JSON.stringify({params}),
      });
      this.unit.template = saved.template;
      this.params = {...saved.template.params};
      this.setBusy(false);
      this.setMessage("参数快照已保存，重新打开单元时会自动还原。", true);
    } catch (error) {
      this.setBusy(false);
      this.setMessage(`保存失败：${error.message}`);
    }
  }

  async mountViewer() {
    const host = this.host.querySelector("[data-rud-three]");
    if (!host || !host.isConnected || !this.result) return;
    try {
      this.viewer = await mountRackUnitViewer({
        host,
        result: this.result,
        onSelection: (nodeId) => this.selectNode(nodeId, true),
        onMessage: (message) => this.setMessage(message, true),
      });
      this.setViewerMode(this.viewerMode);
      if (this.selectedNodeId) this.viewer.selectNode(this.selectedNodeId);
    } catch (error) {
      host.innerHTML = `<div class="rud-empty-stage"><strong>3D 场景加载失败</strong><span>${escapeHtml(error.message)}</span></div>`;
    }
  }

  selectNode(nodeId, fromViewer) {
    this.selectedNodeId = nodeId;
    this.host.querySelectorAll("[data-rud-node]").forEach((button) => button.classList.toggle("active", button.dataset.rudNode === nodeId));
    const label = this.host.querySelector("[data-rud-selection]");
    if (label) label.textContent = nodeId;
    if (!fromViewer) this.viewer?.selectNode(nodeId);
  }

  exportBom() {
    if (!this.result) return;
    const rows = [
      ["类型", "编码", "名称", "规格", "单位", "数量", "单价", "小计"],
      ...(this.result.bom || []).map((row) => ["结构件", row.materialCode, row.material, row.spec, row.unit, row.count, "", row.total]),
      ...(this.result.bomHardware || []).map((row) => ["五金", row.materialCode, row.name, row.spec, row.unit, row.count, row.unitPrice ?? "", row.subtotal ?? ""]),
    ];
    const csv = "\uFEFF" + rows.map((row) => row.map((value) => `"${String(value ?? "").replace(/"/g, '""')}"`).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob([csv], {type: "text/csv;charset=utf-8"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${this.unit.code}-BOM.csv`;
    link.click();
    URL.revokeObjectURL(url);
    this.setMessage("BOM 已导出为 CSV。", true);
  }

  disposeViewer() {
    this.viewer?.dispose();
    this.viewer = null;
  }

  close() {
    this.dispose();
    this.onClose();
  }

  dispose() {
    this.destroyed = true;
    this.disposeViewer();
  }
}
