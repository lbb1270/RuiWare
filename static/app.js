const state = {
  token: localStorage.getItem("ruiware-token") || "",
  view: "dashboard",
  bootstrap: null,
  page: {},
  selected: {},
  cache: {},
  partDraft: null,
  componentTemplateDraft: null,
  componentTemplateSelection: "",
  componentTemplatePreview: {showAxes: true, zoom: 1},
  componentTemplateEditor: null,
  componentTemplateDeveloperDraft: null,
  partTemplateStudioModule: null,
  partTemplateStudioShadow: null,
  rackUnitDesigner: null,
};

const baseStatus = ["添加中", "设计中", "审核中", "已发布", "已归档", "审核退回"];

const OMEGA_PARAMETER_DEFS = [
  ["height", "立柱高度", "number"],
  ["topReserve", "顶部预留长度", "number"],
  ["sectionHeight", "截面总高", "number"],
  ["sectionWidth", "截面总宽", "number"],
  ["openingWidth", "开口宽度", "number"],
  ["face3Width", "面3宽度", "number"],
  ["face4Width", "面4宽度", "number"],
  ["face5LipWidth", "面5卷边宽度", "number"],
  ["face12HoleCenterSpacing", "面1/面2腹板孔中心间距", "number"],
  ["face3HoleEdgeOffset", "面3孔中心线到腹板边缘距离", "number"],
  ["face4HoleOpeningOffset", "面4孔中心线到开口边缘距离", "number"],
  ["holePitch", "孔列节距", "number"],
  ["roundHoleDiameter", "圆孔直径", "number"],
  ["diamondHoleHeight", "菱形孔高度", "number"],
  ["diamondHoleMiddleWidth", "菱形孔中部宽度", "number"],
  ["diamondHoleEndWidth", "菱形孔端部宽度", "number"],
  ["trapezoidHoleTopWidth", "梯形孔上口宽", "number"],
  ["trapezoidHoleBottomWidth", "梯形孔下口宽", "number"],
  ["trapezoidHoleHeight", "梯形孔总高", "number"],
  ["trapezoidHoleStraightHeight", "梯形孔直段高度", "number"],
  ["face12FirstHoleOffset", "面1/面2首孔中心线到底部距离", "number"],
  ["face3FirstHoleOffset", "面3首孔中心线到底部距离", "number"],
  ["face4FirstHoleOffset", "面4首孔中心线到底部距离", "number"],
  ["face12HoleMode", "面1/面2开孔模式", "enum", ["all_diamond", "round_diamond_alternating"]],
  ["face3HoleMode", "面3开孔模式", "enum", ["none", "all_round", "trapezoid_round_alternating"]],
  ["face4HoleMode", "面4开孔模式", "enum", ["none", "all_round"]],
  ["face12HoleCount", "面1/面2孔数量", "computed"],
  ["face3HoleCount", "面3孔数量", "computed"],
  ["face4HoleCount", "面4孔数量", "computed"],
  ["developedBlankWidth", "展开料宽", "computed"],
];

const OMEGA_DEFAULT_PARAMETERS = {
  height: 3000,
  topReserve: 0,
  sectionHeight: 100,
  sectionWidth: 70,
  openingWidth: 50,
  face3Width: 35,
  face4Width: 15,
  face5LipWidth: 5,
  face12HoleCenterSpacing: 60,
  face3HoleEdgeOffset: 17.5,
  face4HoleOpeningOffset: 7.5,
  holePitch: 75,
  roundHoleDiameter: 11,
  diamondHoleHeight: 20,
  diamondHoleMiddleWidth: 12,
  diamondHoleEndWidth: 8,
  trapezoidHoleTopWidth: 12,
  trapezoidHoleBottomWidth: 10,
  trapezoidHoleHeight: 14,
  trapezoidHoleStraightHeight: 10,
  face12FirstHoleOffset: 20.5,
  face3FirstHoleOffset: 35,
  face4FirstHoleOffset: 18,
  face12HoleMode: "round_diamond_alternating",
  face3HoleMode: "trapezoid_round_alternating",
  face4HoleMode: "all_round",
  face12HoleCount: "",
  face3HoleCount: "",
  face4HoleCount: "",
  developedBlankWidth: "",
};

const RECTANGULAR_TUBE_PARAMETER_DEFS = [
  ["length", "梁长度", "number"],
  ["stockLength", "原料长度", "readonly"],
  ["sectionHeight", "截面外高", "readonly"],
  ["sectionWidth", "截面外宽", "readonly"],
  ["wallThickness", "壁厚", "readonly"],
  ["materialGrade", "材质牌号", "readonly"],
  ["profileStandard", "型材标准", "readonly"],
  ["outerRadius", "外圆角半径", "readonly"],
  ["innerRadius", "内圆角半径", "readonly"],
  ["innerHeight", "截面内高", "computed"],
  ["innerWidth", "截面内宽", "computed"],
  ["lengthAxis", "长度轴", "readonly"],
  ["sectionOrientation", "截面方向", "readonly"],
];

const C_SHAPED_BRACE_PARAMETER_DEFS = [
  ["length", "斜撑长度", "number"],
  ["sectionHeight", "截面外高", "number"],
  ["flangeWidth", "翼缘外宽", "number"],
  ["lipHeight", "卷边高度", "number"],
  ["holeDiameter", "安装孔直径", "number"],
  ["holeEdgeDistance", "安装孔端距", "number"],
  ["wallThickness", "壁厚", "readonly"],
  ["materialStripWidth", "原料带钢宽度", "readonly"],
  ["materialGrade", "材质牌号", "readonly"],
  ["profileStandard", "型材标准", "readonly"],
  ["outerRadius", "外圆角半径", "readonly"],
  ["innerRadius", "内圆角半径", "readonly"],
  ["neutralBendRadius", "中性层弯曲半径", "computed"],
  ["innerHeight", "腹板内高", "computed"],
  ["flangeClearWidth", "翼缘内宽", "computed"],
  ["lipClearHeight", "卷边有效高度", "computed"],
  ["developedLength", "截面展开长度", "computed"],
  ["holePitch", "孔中心距", "computed"],
];

const BEAM_HOOK_PARAMETER_DEFS = [
  ["length", "柱抓长度", "number"],
  ["faceA_netWidth", "A面净宽", "number"],
  ["faceB_width", "B面宽度", "number"],
  ["endOuterCornerRadius", "端部外轮廓圆角", "number"],
  ["hookHoleCount", "挂钩孔数量", "number"],
  ["hookHoleWidth", "挂钩孔宽度", "number"],
  ["hookHoleHeight", "挂钩孔长度", "number"],
  ["hookHoleFirstOffset", "首个挂钩孔中心位置", "number"],
  ["hookHolePitch", "挂钩孔中心距", "number"],
  ["hookHoleEdgeOffset", "挂钩孔边距", "number"],
  ["roundHoleCount_A", "A面圆孔数量", "number"],
  ["roundHoleDiameter_A", "A面圆孔直径", "number"],
  ["roundHoleBottomDist_A", "A面圆孔中心位置", "number"],
  ["faceB_holeMode", "B面开孔模式", "enum", ["none", "round_only", "round_plus_oblong"]],
  ["roundHoleCount_B", "B面圆孔数量", "number"],
  ["roundHoleDiameter_B", "B面圆孔直径", "number"],
  ["oblongHoleCount_B", "B面长圆孔数量", "number"],
  ["oblongHoleLength_B", "B面长圆孔长度", "number"],
  ["oblongHoleWidth_B", "B面长圆孔宽度", "number"],
  ["firstHoleOffset", "B面首孔中心位置", "number"],
  ["holePitch", "B面孔中心距", "number"],
  ["endOffset", "B面尾端预留", "number"],
  ["faceA_totalWidth", "A面总宽", "computed"],
  ["bendInnerRadius", "折弯内圆角", "computed"],
  ["developedBlankWidth", "展开宽", "computed"],
];

const TEMPLATE_UI_CONFIG = {
  "tpl-001": {
    sectionType: "Ω截面",
    defaultName: "Omega立柱",
    preferredCategory: "立柱类",
    preferredSubCategory: "标准立柱",
    materialGroups: ["卷材", "型钢"],
  },
  "tpl-002": {
    sectionType: "矩形管截面",
    defaultName: "矩管梁",
    preferredCategory: "横梁/吊梁类",
    preferredSubCategory: "矩管梁",
    materialGroups: ["管材"],
    materialTypes: ["方矩管"],
  },
  "tpl-003": {
    sectionType: "C型截面",
    defaultName: "C型斜撑",
    preferredCategory: "支撑/拉杆类",
    preferredSubCategory: "C型斜撑",
    materialGroups: ["卷材"],
    materialTypes: ["带钢"],
  },
  "tpl-004": {
    sectionType: "L形折弯板",
    defaultName: "柱抓",
    preferredCategory: "连接件类",
    preferredSubCategory: "柱抓",
    materialGroups: ["板材"],
    materialTypes: ["平钢板"],
  },
};

const PROCESS_OPTIONS = ["切割", "冷弯", "折弯", "喷涂", "校平", "打磨", "冲孔", "焊接", "压筋"];

const rackIcon = (name) => `<svg class="rack-nav-icon" viewBox="0 0 24 24" aria-hidden="true"><use href="#${name}"></use></svg>`;

const navItems = [
  ["dashboard", "工作台", rackIcon("icon-workbench")],
  ["projects", "项目管理", rackIcon("icon-project")],
  ["materials", "原料库", rackIcon("icon-material")],
  ["parts", "零部件库", rackIcon("icon-part")],
  ["components", "组件库", rackIcon("icon-component")],
  ["rackUnits", "货架单元库", rackIcon("icon-rack-unit")],
  ["devices", "设备库", rackIcon("icon-device")],
  ["settings", "用户设置", rackIcon("icon-settings")],
];

const apiMap = {
  projects: "/api/projects",
  materials: "/api/materials",
  parts: "/api/parts",
  components: "/api/components",
  rackUnits: "/api/rack-units",
};

const pageMeta = {
  dashboard: ["RUIWARE WORKBENCH", "工作台"],
  projects: ["PROJECT MANAGEMENT", "项目管理"],
  materials: ["MATERIAL DATABASE", "原料库"],
  parts: ["PART DATABASE", "零部件库"],
  components: ["COMPONENT DATABASE", "组件库"],
  rackUnits: ["RACK UNIT DATABASE", "货架单元库"],
  devices: ["EQUIPMENT DATABASE", "设备库"],
  settings: ["USER SETTINGS", "用户设置"],
  partDesign: ["PART INSTANCE", "零部件实例生成"],
  partTemplateStudio: ["PART TEMPLATE STUDIO", "零部件模板生成器"],
  componentTemplateDesign: ["COMPONENT TEMPLATE", "组件模板设计"],
  componentTemplateDeveloper: ["TEMPLATE DEVELOPER", "组件模板开发器"],
  rackUnitDesign: ["RACK UNIT DESIGN", "货架单元设计"],
};

const $ = (selector) => document.querySelector(selector);
const content = $("#content");

async function request(path, options = {}) {
  const headers = {"Content-Type": "application/json; charset=utf-8"};
  if (state.token) headers["X-RuiWare-Token"] = state.token;
  const response = await fetch(path, {...options, headers});
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || "请求失败");
  return payload;
}

const text = (value, fallback = "-") => value === undefined || value === null || value === "" ? fallback : String(value);
const statusPill = (status) => `<span class="status-pill status-${text(status)}">${text(status)}</span>`;

function updateChrome() {
  const [kicker, title] = pageMeta[state.view] || pageMeta.dashboard;
  const activeView = ["partDesign", "partTemplateStudio", "componentTemplateDesign", "componentTemplateDeveloper", "rackUnitDesign"].includes(state.view)
    ? (["partDesign", "partTemplateStudio"].includes(state.view) ? "parts" : (state.view === "rackUnitDesign" ? "rackUnits" : "components"))
    : state.view;
  const designSessionActive = Boolean(state.partDraft || state.componentTemplateDraft || state.componentTemplateDeveloperDraft || state.rackUnitDesigner);
  $("#pageKicker").textContent = kicker;
  $("#pageTitle").textContent = title;
  $("#mainNav").innerHTML = navItems.map(([key, label, icon]) => `
    <button class="${activeView === key ? "active" : ""}" data-view="${key}" type="button" ${designSessionActive ? "disabled" : ""}><span class="nav-icon">${icon}</span><span class="nav-label">${label}</span></button>
  `).join("");
  $("#appView")?.classList.toggle("design-session-active", designSessionActive);
}

async function boot() {
  injectIconSprite();
  $("#mainNav").addEventListener("click", (event) => {
    const button = event.target.closest("[data-view]");
    if (!button) return;
    if (state.partDraft || state.componentTemplateDraft || state.componentTemplateDeveloperDraft || state.rackUnitDesigner) return;
    state.view = button.dataset.view;
    render();
  });
  $("#sidebarToggle")?.addEventListener("click", () => {
    $("#appView").classList.toggle("nav-collapsed");
  });
  if (state.token) {
    try {
      state.bootstrap = await request("/api/bootstrap");
      showApp();
      return;
    } catch {
      localStorage.removeItem("ruiware-token");
      state.token = "";
    }
  }
  showLogin();
}

function injectIconSprite() {
  if (document.querySelector("#rackIconSprite")) return;
  document.body.insertAdjacentHTML("afterbegin", `
    <svg id="rackIconSprite" width="0" height="0" style="position:absolute;overflow:hidden">
      <symbol id="icon-workbench" viewBox="0 0 24 24"><path d="M4 18h16M6 18V8h12v10M8 10h8M8 13h8M8 16h8"/></symbol>
      <symbol id="icon-project" viewBox="0 0 24 24"><path d="M5 7h14v12H5zM8 7V5h8v2M8 11h8M8 15h5"/></symbol>
      <symbol id="icon-material" viewBox="0 0 24 24"><path d="M6 7c0-2 12-2 12 0v10c0 2-12 2-12 0zM6 7c0 2 12 2 12 0M9 10v7M15 10v7"/></symbol>
      <symbol id="icon-part" viewBox="0 0 24 24"><path d="M5 15l7-8 7 8M7 15h10M9 18h6M12 7v11"/></symbol>
      <symbol id="icon-component" viewBox="0 0 24 24"><path d="M5 18h14M7 18V6h4v12M13 18V9h4v9M7 10h4M13 13h4"/></symbol>
      <symbol id="icon-rack-unit" viewBox="0 0 24 24"><path d="M4 19h16M6 19V5M18 19V5M6 8h12M6 12h12M6 16h12M9 5l6 14"/></symbol>
      <symbol id="icon-device" viewBox="0 0 24 24"><path d="M6 17h12M8 17V8h8v9M10 8V5h4v3M9 20h6M10 11h4M10 14h4"/></symbol>
      <symbol id="icon-settings" viewBox="0 0 24 24"><path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM4 12h3M17 12h3M12 4v3M12 17v3M6.5 6.5l2 2M15.5 15.5l2 2M17.5 6.5l-2 2M8.5 15.5l-2 2"/></symbol>
    </svg>`);
}

function showLogin() {
  $("#loginView").classList.remove("hidden");
  $("#appView").classList.add("hidden");
}

function showApp() {
  $("#loginView").classList.add("hidden");
  $("#appView").classList.remove("hidden");
  render();
}

$("#loginForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("#loginError").textContent = "";
  try {
    const result = await request("/api/login", {method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(event.currentTarget)))});
    state.token = result.token;
    localStorage.setItem("ruiware-token", state.token);
    state.bootstrap = await request("/api/bootstrap");
    showApp();
  } catch (error) {
    $("#loginError").textContent = error.message;
  }
});

$("#logoutButton").addEventListener("click", () => {
  localStorage.removeItem("ruiware-token");
  state.token = "";
  showLogin();
});

async function render() {
  if (state.view !== "partTemplateStudio") teardownPartTemplateStudio();
  updateChrome();
  if (state.view === "partDesign") return renderPartDesignPage();
  if (state.view === "partTemplateStudio") return renderPartTemplateStudio();
  if (state.view === "dashboard") return renderDashboard();
  if (state.view === "projects") return renderProjects();
  if (state.view === "materials") return renderLibrary(materialConfig);
  if (state.view === "parts") return renderLibrary(partConfig);
  if (state.view === "components") return renderLibrary(componentConfig);
  if (state.view === "componentTemplateDesign") return renderComponentTemplateDesigner();
  if (state.view === "componentTemplateDeveloper") return renderComponentTemplateDeveloper();
  if (state.view === "rackUnitDesign") return;
  if (state.view === "rackUnits") return renderLibrary(rackUnitConfig);
  return renderPlaceholder();
}

function card(label, value, note = "") {
  return `<article class="stat-card"><span>${label}</span><strong>${value}</strong>${note ? `<small>${note}</small>` : ""}</article>`;
}

function teardownPartTemplateStudio() {
  state.partTemplateStudioModule?.unmountTemplateStudio?.();
  state.partTemplateStudioModule = null;
  state.partTemplateStudioShadow = null;
}

async function openPlatformPartInstanceGenerator() {
  teardownPartTemplateStudio();
  state.view = "parts";
  await render();
  openPartBasicsWizard();
}

async function renderPartTemplateStudio() {
  updateChrome();
  content.innerHTML = `
    <section class="platform-template-native">
      <nav class="platform-template-native-context" aria-label="当前位置">
        <button class="ghost" data-template-studio-back type="button">← 零部件库</button>
        <span>/</span>
        <strong>模板管理</strong>
        <small>共享平台原料库、零部件库与版本服务</small>
      </nav>
      <div id="partTemplateStudioMount" class="platform-template-native-mount" aria-live="polite">
        <div class="platform-template-native-loading" data-template-studio-loading>
          <span></span>
          <div><strong>正在装载模板工作区</strong><small>连接平台原料库、模板接口与实例生成流程...</small></div>
        </div>
      </div>
    </section>`;
  content.querySelector("[data-template-studio-back]")?.addEventListener("click", () => {
    state.view = "parts";
    render();
  });
  const mount = content.querySelector("#partTemplateStudioMount");
  try {
    const response = await fetch("/template-studio/?v=20260715-native4", {
      headers: state.token ? {Authorization: `Bearer ${state.token}`} : {},
    });
    if (!response.ok) throw new Error(`模板工作区资源加载失败（HTTP ${response.status}）`);
    const source = await response.text();
    if (state.view !== "partTemplateStudio" || !mount?.isConnected) return;

    const parsed = new DOMParser().parseFromString(source, "text/html");
    parsed.querySelector("header .brand")?.remove();
    const shadow = mount.attachShadow({mode: "open"});
    const styleUrls = [
      "/template-studio/style.css?v=20260715-native4",
      "/template-studio/preview.css?v=20260715-native4",
      "/template-studio/platform-bridge.css?v=20260715-native4",
    ];
    styleUrls.forEach((href) => {
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = href;
      shadow.append(link);
    });
    const shell = document.createElement("div");
    shell.className = "studio-shell";
    [...parsed.body.children].forEach((node) => {
      if (node.tagName !== "SCRIPT") shell.append(document.importNode(node, true));
    });
    shadow.append(shell);
    state.partTemplateStudioShadow = shadow;

    const studioModule = await import("/template-studio/app.js?v=20260715-native4");
    if (state.view !== "partTemplateStudio" || !mount.isConnected) return;
    state.partTemplateStudioModule = studioModule;
    await studioModule.mountTemplateStudio(shadow, {
      onOpenInstanceGenerator: openPlatformPartInstanceGenerator,
    });
  } catch (error) {
    if (!mount?.isConnected) return;
    const errorHost = mount.shadowRoot || mount;
    errorHost.innerHTML = `
      <style>
        .studio-load-error{min-height:680px;display:grid;place-content:center;justify-items:center;gap:10px;padding:24px;color:#874232;background:#fff9f7;font:13px "Microsoft YaHei",Arial,sans-serif;text-align:center}
        .studio-load-error span{max-width:620px;color:#9b6254;font-size:12px;line-height:1.6}
        .studio-load-error button{min-height:34px;padding:6px 12px;border:1px solid #b9cbd2;border-radius:6px;color:#365164;background:#fff;cursor:pointer}
      </style>
      <div class="studio-load-error" role="alert">
        <strong>模板工作区初始化失败</strong>
        <span>${html(error.message || "未知错误")}</span>
        <button data-template-retry type="button">重新加载</button>
      </div>`;
    errorHost.querySelector("[data-template-retry]")?.addEventListener("click", renderPartTemplateStudio);
  }
}

async function renderDashboard() {
  const data = await request("/api/dashboard");
  const stats = [
    ["项目总数", 24, "较上月 +4", "\uE77B", "blue"],
    ["设计中", 11, "较上月 +2", "\uE716", "green"],
    ["协作中", 6, "较上月 +1", "\uE902", "orange"],
    ["待我处理", 8, "较上月 +3", "\uE8A5", "amber"],
    ["本周变更", 18, "较上周 +5", "\uE9D2", "green"],
    ["审核退回", 3, "较上周 +1", "\uE7BA", "red"],
  ];
  const recent = [
    ["华欣冷链自动化立库", "RW-2026-051", "自动化立库", "待审核", "李工", "V3.2", "05-26 09:15", ["查看", "编辑"]],
    ["西南制造中心托盘货架", "RW-2026-044", "横梁式货架", "设计中", "admin", "V1.8", "05-25 16:40", ["查看", "编辑"]],
    ["新能源零部件密集库", "RW-2026-038", "穿梭车货架", "审核退回", "陈工", "V2.4", "05-25 11:22", ["查看", "编辑"]],
    ["华北食品仓储扩建立库", "RW-2026-029", "驶入式货架", "已审核", "王工", "V4.0", "05-24 17:30", ["查看", "编辑"]],
    ["华南电子仓储中心", "RW-2026-025", "重力式货架", "设计中", "张工", "V1.6", "05-24 11:08", ["查看", "编辑"]],
  ];
  const todos = [
    ["待我设计", "西南制造中心托盘货架", "设计中", "高", "2025-05-28 18:00", ["查看", "编辑"]],
    ["待协作确认", "新能源零部件密集库", "协作中", "中", "2025-05-27 12:00", ["查看", "确认"]],
    ["待我审核", "华欣冷链自动化立库", "待审核", "高", "2025-05-26 10:30", ["查看", "审核"]],
    ["审核退回需修改", "华北食品仓储扩建立库", "审核退回", "中", "2025-05-25 17:00", ["查看", "修改"]],
    ["已审核", "华南电子仓储中心", "已审核", "低", "2025-05-24 17:30", ["查看", "编辑"]],
    ["待审核", "西南制造中心托盘货架（二期）", "待审核", "中", "2025-05-29 09:00", ["查看", "编辑"]],
  ];
  const activities = [
    ["09:15", "华欣冷链自动化立库", "提交审核", "待结构校核"],
    ["10:40", "西南制造中心托盘货架", "参数更新", "横梁层高调整"],
    ["11:22", "新能源零部件密集库", "审核退回", "补充支撑校核"],
    ["14:05", "华北食品仓储扩建立库", "版本归档", "V4.0 已确认"],
    ["16:30", "组件库", "数据变更", "横梁组件更新"],
  ];
  content.innerHTML = `
    <section class="dashboard-page">
      <section class="dashboard-stats">
        ${stats.map(([label, value, delta, icon, tone]) => dashboardStat(label, value, delta, icon, tone)).join("")}
      </section>
      <section class="dashboard-body">
        <div class="dashboard-main-list">
          <article class="dashboard-panel">
            <div class="dashboard-panel-head"><h2>最近项目</h2><button>查看更多 ›</button></div>
            ${dashboardRecentTable(recent)}
          </article>
          <article class="dashboard-panel">
            <div class="dashboard-panel-head"><h2>待办事项 <span>（共 21 条）</span></h2></div>
            ${dashboardTodoTable(todos)}
          </article>
        </div>
        <aside class="activity-panel">
          <div class="dashboard-panel-head"><h2>项目动态</h2><button>刷新</button></div>
          <div class="activity-list">
            ${activities.map(([time, title, type, note]) => `
              <div class="activity-item">
                <span class="activity-dot"></span>
                <time>${time}</time>
                <strong>${title}</strong>
                <em>${type}</em>
                <p>${note}</p>
              </div>`).join("")}
          </div>
        </aside>
      </section>
    </section>`;
}

function dashboardStat(label, value, delta, icon, tone) {
  return `
    <article class="dashboard-stat stat-${tone}">
      <div>
        <span>${label}</span>
        <strong>${value}</strong>
        <small>${delta}</small>
      </div>
      <i class="stat-icon tone-${tone}">${icon}</i>
    </article>`;
}

function dashboardRecentTable(rows) {
  return `
    <div class="dashboard-table-wrap">
      <table class="dashboard-table recent-table">
        <thead><tr><th>序号</th><th>项目名称</th><th>项目编号</th><th>货架类型</th><th>状态</th><th>负责人</th><th>版本</th><th>最近修改</th><th>操作</th></tr></thead>
        <tbody>${rows.map((row, index) => `
          <tr>
            <td>${index + 1}</td><td>${row[0]}</td><td>${row[1]}</td><td>${row[2]}</td><td>${dashStatus(row[3])}</td><td>${row[4]}</td><td>${row[5]}</td><td>${row[6]}</td>
            <td>${dashActions(row[7], row[3])}</td>
          </tr>`).join("")}</tbody>
      </table>
    </div>`;
}

function dashboardTodoTable(rows) {
  return `
    <div class="dashboard-table-wrap">
      <table class="dashboard-table todo-table">
        <thead><tr><th>序号</th><th>事项类型</th><th>项目名称</th><th>状态</th><th>优先级</th><th>截止时间</th><th>操作</th></tr></thead>
        <tbody>${rows.map((row, index) => `
          <tr>
            <td>${index + 1}</td><td>${row[0]}</td><td>${row[1]}</td><td>${dashStatus(row[2])}</td><td>${priorityPill(row[3])}</td><td>${row[4]}</td><td>${dashActions(row[5], row[2])}</td>
          </tr>`).join("")}</tbody>
      </table>
    </div>`;
}

function dashStatus(status) {
  return `<span class="dash-status dash-${status}">${status}</span>`;
}

function priorityPill(priority) {
  return `<span class="priority priority-${priority}">${priority}</span>`;
}

function dashActions(actions, status) {
  return actions.map((action) => {
    const disabled = action === "编辑" && ["已审核", "待审核"].includes(status);
    return `<button class="dash-action" ${disabled ? "disabled" : ""}>${action}</button>`;
  }).join("");
}

function projectTable(rows, mode) {
  return `
    <div class="table-wrap">
      <table>
        <thead><tr><th>项目编号</th><th>项目名称</th><th>类型</th><th>状态</th><th>更新时间</th><th>操作</th></tr></thead>
        <tbody>${rows.map((item) => `
          <tr>
            <td>${item.code}</td><td>${item.name}</td><td>${item.project_type}</td><td>${statusPill(item.status)}</td><td>${item.updated_at}</td>
            <td><div class="row-actions">${mode === "todo" ? todoActions(item) : '<button class="table-action">查看</button>'}</div></td>
          </tr>`).join("")}</tbody>
      </table>
    </div>`;
}

function todoActions(item) {
  if (["待审核", "审核中"].includes(item.status)) return `<button class="table-action">查看</button><button class="table-action">审核</button>`;
  if (item.status === "审核退回") return `<button class="table-action">查看</button><button class="table-action">编辑</button>`;
  return `<button class="table-action">查看</button>`;
}

async function renderProjects() {
  const tabs = ["我的设计", "协作项目", "审核项目", "已归档项目"];
  const active = state.projectTab || tabs[0];
  const filters = state.projectFilters || {};
  const data = await fetchResource("projects", {pageSize: 50});
  const allRows = data.items || [];
  const tabCounts = tabs.reduce((acc, tab) => {
    acc[tab] = allRows.filter((item) => item.role_type === tab).length;
    return acc;
  }, {});
  const typeOptions = unique(allRows.map((item) => item.project_type));
  const ownerOptions = unique(allRows.map((item) => item.owner));
  const statusOptions = unique(allRows.map((item) => item.status));
  const rows = allRows
    .filter((item) => item.role_type === active)
    .filter((item) => projectFilterMatch(item, filters));
  content.innerHTML = `
    <article class="project-manage-page">
      <div class="project-tabs-bar">
        <div class="project-tabs">
          ${tabs.map((tab) => `<button class="project-tab ${tab === active ? "active" : ""}" data-tab="${tab}">${tab}<span>${tabCounts[tab] || 0}</span></button>`).join("")}
        </div>
        <div class="project-toolbar-actions">
          <button class="primary project-command" type="button"><span>+</span>新建项目</button>
          <button class="ghost project-command" type="button"><span>⧉</span>复制项目</button>
        </div>
      </div>
      ${projectFilterBar(filters, typeOptions, statusOptions, ownerOptions)}
      ${projectManageTable(rows, active)}
    </article>`;
  content.querySelector(".project-tabs").addEventListener("click", (event) => {
    const button = event.target.closest("[data-tab]");
    if (!button) return;
    state.projectTab = button.dataset.tab;
    renderProjects();
  });
  content.querySelector(".project-filterbar").addEventListener("input", handleProjectFilter);
  content.querySelector(".project-filterbar").addEventListener("change", handleProjectFilter);
  content.querySelector("[data-reset-project-filters]")?.addEventListener("click", () => {
    state.projectFilters = {};
    renderProjects();
  });
}

function projectManageTable(rows, tab) {
  return `
    <div class="project-table-card">
      <table class="project-table">
        <thead><tr><th>序号</th><th>项目名称</th><th>项目编号</th><th>货架类型</th><th>项目角色</th><th>当前状态</th><th>负责人</th><th>协作成员</th><th>版本</th><th>更新时间</th><th>操作</th></tr></thead>
        <tbody>${rows.map((item, index) => `
          <tr>
            <td>${index + 1}</td>
            <td><strong class="project-name">${item.name}</strong></td>
            <td>${item.code}</td>
            <td>${item.project_type}</td>
            <td>${projectRoleLabel(item, tab)}</td>
            <td>${statusPill(item.status)}</td>
            <td>${item.owner}</td>
            <td>${projectMembers(item, index)}</td>
            <td>${projectVersion(item, index)}</td>
            <td>${formatProjectTime(item.updated_at, index)}</td>
            <td><div class="row-actions project-row-actions">${projectManageActions(item, tab)}</div></td>
          </tr>`).join("")}</tbody>
      </table>
      ${projectPagination(rows.length)}
    </div>`;
}

function projectManageActions(item, tab) {
  if (tab === "协作项目") return `<button class="table-action">查看</button><button class="table-action" ${["待审核", "审核中", "已审核", "已归档"].includes(item.status) ? "disabled" : ""}>编辑</button>`;
  if (tab === "审核项目") return `<button class="table-action">审核</button>`;
  if (tab === "已归档项目") return `<button class="table-action">查看</button>`;
  const locked = ["待审核", "审核中", "已审核", "已归档"].includes(item.status);
  const deleteLocked = locked || item.status === "审核退回";
  return `<button class="table-action">查看</button><button class="table-action" ${locked ? "disabled" : ""}>编辑</button><button class="table-action danger" ${deleteLocked ? "disabled" : ""}>删除</button>`;
}

function projectFilterBar(filters, types, statuses, owners) {
  return `
    <div class="project-filterbar">
      <label class="project-search"><span>⌕</span><input data-project-filter="q" value="${filters.q || ""}" placeholder="搜索项目名称或编号" /></label>
      ${projectSelect("货架类型", "type", filters.type, types)}
      ${projectSelect("项目状态", "status", filters.status, statuses)}
      ${projectSelect("负责人", "owner", filters.owner, owners)}
      <label class="project-date"><span>更新时间</span><input data-project-filter="start" value="${filters.start || ""}" type="date" /></label>
      <label class="project-date range-end"><span>至</span><input data-project-filter="end" value="${filters.end || ""}" type="date" /></label>
      <button class="filter-reset" data-reset-project-filters type="button">重置</button>
    </div>`;
}

function projectSelect(label, key, value, options) {
  return `<label class="project-select"><span>${label}</span><select data-project-filter="${key}"><option value="">全部</option>${options.map((item) => `<option value="${item}" ${item === value ? "selected" : ""}>${item}</option>`).join("")}</select></label>`;
}

function handleProjectFilter(event) {
  const field = event.target.closest("[data-project-filter]");
  if (!field) return;
  state.projectFilters = {...(state.projectFilters || {}), [field.dataset.projectFilter]: field.value};
  window.clearTimeout(state.projectFilterTimer);
  state.projectFilterTimer = window.setTimeout(renderProjects, event.type === "input" ? 180 : 0);
}

function projectFilterMatch(item, filters) {
  const keyword = (filters.q || "").trim().toLowerCase();
  if (keyword && !`${item.name} ${item.code}`.toLowerCase().includes(keyword)) return false;
  if (filters.type && item.project_type !== filters.type) return false;
  if (filters.status && item.status !== filters.status) return false;
  if (filters.owner && item.owner !== filters.owner) return false;
  if (filters.start && item.updated_at < filters.start) return false;
  if (filters.end && item.updated_at > filters.end) return false;
  return true;
}

function unique(values) {
  return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, "zh-CN"));
}

function projectRoleLabel(item, tab) {
  if (tab === "我的设计") return item.owner === "admin" ? "设计负责人" : "设计成员";
  if (tab === "协作项目") return "协作成员";
  if (tab === "审核项目") return "审核负责人";
  return "归档项目";
}

function projectMembers(item, index) {
  const pool = ["ZW", "AC", "CS", "ZZ", "WA", "LG"];
  const count = 2 + (index % 3);
  const members = Array.from({length: count}, (_, i) => pool[(index + i) % pool.length]);
  return `<div class="member-stack">${members.slice(0, 2).map((name) => `<span>${name}</span>`).join("")}${members.length > 2 ? `<i>+${members.length - 2}</i>` : ""}</div>`;
}

function projectVersion(item, index) {
  return `V${1 + (index % 4)}.${index % 9}`;
}

function formatProjectTime(date, index) {
  const hours = ["09:15", "13:45", "16:40", "11:22", "17:30"];
  return `${date} ${hours[index % hours.length]}`;
}

function projectPagination(count) {
  return `
    <div class="project-pagination">
      <span>共 ${count} 条</span>
      <div><button type="button">‹</button><strong>1</strong><button type="button">›</button></div>
      <select><option>20 条/页</option><option>30 条/页</option><option>50 条/页</option></select>
    </div>`;
}

async function fetchResource(key, extra = {}) {
  const params = new URLSearchParams();
  Object.entries(extra).forEach(([k, v]) => v && params.set(k, v));
  return request(`${apiMap[key]}?${params.toString()}`);
}

function classifyMaterialType(type) {
  if (/粉末|颜色|喷粉/.test(type)) return "粉末";
  if (/螺|栓|母|垫|件|五金|膨胀/.test(type)) return "五金";
  if (/管/.test(type)) return "管材";
  if (/板|片/.test(type)) return "板材";
  if (/卷|带钢|带/.test(type)) return "卷材";
  if (/钢|C型|槽|角|梁|柱/.test(type)) return "型钢";
  return "型钢";
}

function buildMaterialTree() {
  const groups = {卷材: [], 板材: [], 管材: [], 型钢: [], 五金: [], 粉末: []};
  (state.bootstrap?.materialTypes || []).forEach((type) => groups[classifyMaterialType(type)].push(type));
  Object.keys(groups).forEach((key) => groups[key] = groups[key].sort((a, b) => a.localeCompare(b, "zh-CN")).slice(0, 12));
  return groups;
}

function buildPartTree() {
  const tree = {};
  (state.bootstrap?.partTree || []).forEach((node) => tree[node.name] = node.children || []);
  return tree;
}

const componentTree = {
  "立柱片组件": ["单深立柱片", "双深立柱片", "加强立柱片"],
  "横梁组件": ["箱型横梁", "抱焊横梁", "阶梯横梁"],
  "支撑组件": ["水平支撑", "斜拉支撑", "背拉支撑"],
  "层板组件": ["钢层板", "网层板", "木层板托架"],
  "护栏防护组件": ["后挡护栏", "防撞护脚", "端部护栏"],
  "底座连接组件": ["底脚组件", "连接板组件", "加强板组件"],
};

const materialConfig = {
  key: "materials", title: "原料库", treeTitle: "原料分类", treeBuilder: buildMaterialTree, addLabel: "新增原料", copyLabel: "",
  search: "搜索原料编号 / 名称 / 材质", filters: ["数据类型", "状态", "更新时间"],
  stats: ["原料总数", "添加中", "审核中", "已发布", "已归档", "库存预警"],
  columns: [["code", "原料编号"], ["name", "原料名称"], ["type", "原料类型"], ["data_kind", "数据类型"], ["spec", "规格"], ["grade", "材质"], ["surface", "表面处理"], ["standard", "执行标准"], ["stock", "库存/可用"], ["status", "状态"], ["updated_at", "更新时间"]],
  fields: [["code", "原料编号"], ["name", "原料名称"], ["type", "原料类型"], ["data_kind", "数据类型"], ["length", "长度"], ["width", "宽度"], ["height", "高度"], ["thickness", "厚度"], ["grade", "材质"], ["surface", "表面处理"], ["standard", "执行标准"], ["stock_qty", "库存数量"], ["available_qty", "可用数量"], ["supplier", "供应商"], ["status", "状态"], ["remark", "备注"]],
};

const partConfig = {
  key: "parts", title: "零部件库", treeTitle: "零部件分类", treeBuilder: buildPartTree, addLabel: "新增零部件", copyLabel: "复制新增",
  search: "搜索零部件编号 / 名称 / 截面", filters: ["分类", "状态", "更新时间"],
  stats: ["零部件总数", "设计中", "审核中", "已发布", "已归档", "已匹配原料"],
  columns: [["code", "零部件编号"], ["name", "名称"], ["category", "一级分类"], ["sub_category", "二级分类"], ["section_shape", "截面"], ["materialName", "对应原料"], ["forming", "成形尺寸"], ["process", "加工方式"], ["status", "状态"], ["updated_at", "更新时间"]],
  fields: [["code", "零部件编号"], ["name", "名称"], ["kind", "零部件类型"], ["category", "一级分类"], ["sub_category", "二级分类"], ["section_shape", "截面形式"], ["status", "状态"]],
};

const componentConfig = {
  key: "components", title: "组件库", treeTitle: "组件分类", treeBuilder: () => componentTree, addLabel: "新增组件", copyLabel: "复制新增",
  search: "搜索组件编号 / 名称 / 类型", filters: ["组件类型", "状态", "更新时间"],
  stats: ["组件总数", "设计中", "审核中", "已发布", "已归档", "关联零部件"],
  columns: [["code", "组件编号"], ["name", "组件名称"], ["component_type", "组件类型"], ["sub_category", "二级分类"], ["part_count", "零部件数量"], ["material_type", "原料类型"], ["process_mode", "加工方式"], ["surface", "表面处理"], ["status", "状态"], ["updated_at", "更新时间"]],
  fields: [["code", "组件编号"], ["name", "组件名称"], ["component_type", "组件类型"], ["sub_category", "二级分类"], ["part_count", "零部件数量"], ["material_type", "原料类型"], ["process_mode", "加工方式"], ["surface", "表面处理"], ["status", "状态"]],
};

const rackUnitConfig = {
  key: "rackUnits", title: "货架单元库", treeTitle: "货架单元分类", treeBuilder: () => state.bootstrap.rackUnitTree, addLabel: "新增货架单元", copyLabel: "复制新增",
  search: "搜索单元编号 / 名称 / 类型", filters: ["货架类型", "状态", "更新时间"],
  stats: ["单元总数", "设计中", "审核中", "已发布", "已归档", "关联组件"],
  columns: [["code", "单元编号"], ["name", "单元名称"], ["rack_type", "适用货架类型"], ["unit_kind", "单元种类"], ["component_count", "组件数量"], ["layer_count", "层数"], ["bay_count", "跨数"], ["load_level", "承载等级"], ["status", "状态"], ["updated_at", "更新时间"]],
  fields: [["code", "单元编号"], ["name", "单元名称"], ["rack_type", "适用货架类型"], ["unit_kind", "单元种类"], ["component_count", "组件数量"], ["layer_count", "层数"], ["bay_count", "跨数"], ["load_level", "承载等级"], ["status", "状态"]],
};

async function renderLibrary(config) {
  if (!state.bootstrap) state.bootstrap = await request("/api/bootstrap");
  if (config.key === "materials") return renderMaterialLibrary(config);
  if (config.key === "parts") return renderPartLibrary(config);
  if (config.key === "components") return renderAdvancedLibrary(config);
  if (config.key === "rackUnits") return renderAdvancedLibrary(config);
  state.page[config.key] ||= {page: 1, q: "", status: "", category: ""};
  state.selected[config.key] ||= new Set();
  const params = state.page[config.key];
  const data = await fetchResource(config.key, {...params, pageSize: 20});
  state.cache[config.key] = data;
  const tree = config.treeBuilder();
  content.innerHTML = `
    <section class="library-shell no-detail">
      <aside class="category-panel">
        <div class="category-title">${config.treeTitle}</div>
        <div class="tree">${renderTree(config, tree)}</div>
      </aside>
      <main class="library-main">
        <section class="stats-grid six">${libraryStats(config, data.items, data.total)}</section>
        ${toolbar(config, params)}
        <article class="panel">${resourceTable(config, data)}</article>
      </main>
    </section>`;
  bindLibraryEvents(config);
}

async function renderAdvancedLibrary(config) {
  state.page[config.key] ||= {page: 1, pageSize: 20, q: "", status: "", category: ""};
  state.selected[config.key] ||= new Set();
  const params = state.page[config.key];
  params.pageSize ||= 20;
  const data = await fetchResource(config.key, {...params, pageSize: params.pageSize});
  state.cache[config.key] = data;
  const tree = config.treeBuilder();
  content.innerHTML = `
    <section class="material-page ${config.key}-page">
      <section class="material-stats">${advancedStats(config, data.total)}</section>
      <section class="material-workspace">
        <aside class="material-category">
          <div class="material-category-title">${config.treeTitle}</div>
          <div class="material-tree">${renderAdvancedTree(config, tree)}</div>
        </aside>
        <main class="material-main">
          ${advancedToolbar(config, params, data.items)}
          <article class="material-table-card">
            <div class="material-table-title">
              <h2>${config.title.replace("库", "列表")} <span>（${params.category || `全部${config.title.replace("库", "")}`}）</span></h2>
              <button type="button">⌄</button>
            </div>
            ${advancedTable(config, data)}
          </article>
        </main>
      </section>
    </section>`;
  bindLibraryEvents(config);
}

async function renderPartLibrary(config) {
  state.page.parts ||= {page: 1, pageSize: 20, q: "", status: "", category: ""};
  state.selected.parts ||= new Set();
  const params = state.page.parts;
  params.pageSize ||= 20;
  const data = await fetchResource("parts", {...params, pageSize: params.pageSize});
  state.cache.parts = data;
  const tree = config.treeBuilder();
  content.innerHTML = `
    <section class="material-page part-page">
      <section class="material-stats">${partStats(data.total)}</section>
      <section class="material-workspace">
        <aside class="material-category">
          <div class="material-category-title">零部件分类</div>
          <div class="material-tree">${renderPartTree(tree)}</div>
        </aside>
        <main class="material-main">
          ${partToolbar(config, params, tree)}
          <article class="material-table-card">
            <div class="material-table-title">
              <h2>零部件列表 <span>（${params.category || "全部零部件"}）</span></h2>
              <button type="button">⌄</button>
            </div>
            ${partTable(config, data)}
          </article>
        </main>
      </section>
    </section>`;
  bindLibraryEvents(config);
}

async function renderMaterialLibrary(config) {
  state.page.materials ||= {page: 1, pageSize: 20, q: "", status: "", category: ""};
  state.selected.materials ||= new Set();
  const params = state.page.materials;
  params.pageSize ||= 20;
  const data = await fetchResource("materials", {...params, pageSize: params.pageSize});
  state.cache.materials = data;
  const tree = config.treeBuilder();
  content.innerHTML = `
    <section class="material-page">
      <section class="material-stats">${materialStats(data.total)}</section>
      <section class="material-workspace">
        <aside class="material-category">
          <div class="material-category-title">原料分类</div>
          <div class="material-tree">${renderMaterialTree(tree)}</div>
        </aside>
        <main class="material-main">
          ${materialToolbar(config, params, tree)}
          <article class="material-table-card">
            <div class="material-table-title">
              <h2>原料列表 <span>（${params.category || "全部原料"}）</span></h2>
              <button type="button">⌄</button>
            </div>
            ${materialTable(config, data)}
          </article>
        </main>
      </section>
    </section>`;
  bindLibraryEvents(config);
}

function countFor(config, parent, child = "") {
  const counts = state.bootstrap?.counts || {};
  if (config.key === "materials") {
    const types = child ? [child] : (config.treeBuilder()[parent] || []);
    return types.reduce((sum, type) => sum + Number(counts.materials?.[type] || 0), 0);
  }
  if (config.key === "parts") {
    return Number((child ? counts.partSubCategories?.[child] : counts.partCategories?.[parent]) || 0);
  }
  if (config.key === "components") {
    const children = child ? [child] : (componentTree[parent] || []);
    return children.reduce((sum, c) => sum + Number(counts.components?.[`${parent}::${c}`] || 0), 0);
  }
  const children = child ? [child] : (state.bootstrap.rackUnitTree[parent] || []);
  return children.reduce((sum, c) => sum + Number(counts.rackUnits?.[`${parent}::${c}`] || 0), 0);
}

function renderTree(config, tree) {
  return Object.entries(tree || {}).map(([parent, children]) => `
    <div class="tree-group">
      <button class="tree-parent ${state.page[config.key]?.category === parent ? "active" : ""}" data-category="${parent}">${parent}<span>${countFor(config, parent)}</span></button>
      ${children.map((child) => `<button class="tree-child ${state.page[config.key]?.category === child ? "active" : ""}" data-category="${child}">${child}<span>${countFor(config, parent, child)}</span></button>`).join("")}
    </div>`).join("");
}

function renderMaterialTree(tree) {
  const selected = state.page.materials?.category || "";
  state.materialExpanded ||= {};
  const total = Object.keys(state.bootstrap?.counts?.materials || {}).reduce((sum, key) => sum + Number(state.bootstrap.counts.materials[key] || 0), 0);
  const iconMap = {卷材: "◉", 板材: "▤", 管材: "◎", 型钢: "▥", 五金: "⚙", 粉末: "◌"};
  return `
    <button class="material-tree-all ${selected ? "" : "active"}" data-category=""><span>全部原料</span><i>${total}</i></button>
    ${Object.entries(tree || {}).map(([parent, children]) => `
      <div class="material-tree-group">
        <button class="material-tree-parent ${selected === parent ? "active" : ""}" data-material-parent="${parent}">
          <span><b>${iconMap[parent] || "▦"}</b>${parent}</span><i>${countFor(materialConfig, parent)}</i><em>${state.materialExpanded[parent] === false ? "›" : "⌄"}</em>
        </button>
        <div class="material-tree-children ${state.materialExpanded[parent] === false ? "collapsed" : ""}">
          ${children.map((child) => `<button class="material-tree-child ${selected === child ? "active" : ""}" data-category="${child}"><span>${child}</span><i>${countFor(materialConfig, parent, child)}</i></button>`).join("")}
        </div>
      </div>`).join("")}`;
}

function renderPartTree(tree) {
  const selected = state.page.parts?.category || "";
  state.partExpanded ||= {};
  const total = Number(state.bootstrap?.totals?.parts || 0) || Object.keys(state.bootstrap?.counts?.partCategories || {}).reduce((sum, key) => sum + Number(state.bootstrap.counts.partCategories[key] || 0), 0);
  return `
    <button class="material-tree-all ${selected ? "" : "active"}" data-category=""><span>全部零部件</span><i>${total}</i></button>
    ${Object.entries(tree || {}).map(([parent, children]) => `
      <div class="material-tree-group">
        <button class="material-tree-parent ${selected === parent ? "active" : ""}" data-part-parent="${parent}">
          <span><b>▧</b>${parent}</span><i>${countFor(partConfig, parent)}</i><em>${state.partExpanded[parent] === false ? "›" : "⌄"}</em>
        </button>
        <div class="material-tree-children ${state.partExpanded[parent] === false ? "collapsed" : ""}">
          ${children.map((child) => `<button class="material-tree-child ${selected === child ? "active" : ""}" data-category="${child}"><span>${child}</span><i>${countFor(partConfig, parent, child)}</i></button>`).join("")}
        </div>
      </div>`).join("")}`;
}

function renderAdvancedTree(config, tree) {
  const selected = state.page[config.key]?.category || "";
  state.expanded ||= {};
  state.expanded[config.key] ||= {};
  const expanded = state.expanded[config.key];
  const total = advancedTotal(config);
  const allLabel = config.key === "components" ? "全部组件" : "全部货架单元";
  const icon = config.key === "components" ? "▦" : "▥";
  return `
    <button class="material-tree-all ${selected ? "" : "active"}" data-category=""><span>${allLabel}</span><i>${total}</i></button>
    ${Object.entries(tree || {}).map(([parent, children]) => `
      <div class="material-tree-group">
        <button class="material-tree-parent ${selected === parent ? "active" : ""}" data-advanced-parent="${parent}" data-advanced-key="${config.key}">
          <span><b>${icon}</b>${parent}</span><i>${countFor(config, parent)}</i><em>${expanded[parent] === false ? "›" : "⌄"}</em>
        </button>
        <div class="material-tree-children ${expanded[parent] === false ? "collapsed" : ""}">
          ${children.map((child) => `<button class="material-tree-child ${selected === child ? "active" : ""}" data-category="${child}"><span>${child}</span><i>${countFor(config, parent, child)}</i></button>`).join("")}
        </div>
      </div>`).join("")}`;
}

function libraryStats(config, items, total) {
  const statusMap = {
    materials: state.bootstrap?.counts?.materialStatus || {},
    parts: state.bootstrap?.counts?.partStatus || {},
    components: state.bootstrap?.counts?.componentStatus || {},
    rackUnits: state.bootstrap?.counts?.rackUnitStatus || {},
  }[config.key] || {};
  const count = (status) => Number(statusMap[status] || 0);
  const values = {
    原料总数: total, 零部件总数: total, 组件总数: total, 单元总数: total,
    添加中: count("添加中"), 设计中: count("设计中"), 审核中: count("审核中"), 已发布: count("已发布"), 已归档: count("已归档"),
    库存预警: Number(state.bootstrap?.counts?.materialStockWarning || 0),
    已匹配原料: state.bootstrap?.counts?.partMatched || items.filter((item) => item.material?.matched).length,
    关联零部件: items.reduce((sum, item) => sum + Number(item.part_count || 0), 0),
    关联组件: items.reduce((sum, item) => sum + Number(item.component_count || 0), 0),
  };
  return config.stats.map((label) => card(label, values[label] ?? 0)).join("");
}

function materialStats(total) {
  const counts = state.bootstrap?.counts || {};
  const status = counts.materialStatus || {};
  const globalTotal = Object.keys(counts.materials || {}).reduce((sum, key) => sum + Number(counts.materials[key] || 0), 0) || total;
  const items = [
    ["原料总数", globalTotal, "▤", "blue", "当前库总量"],
    ["添加中", Number(status["添加中"] || 0), "◷", "blue", "待完善"],
    ["审核中", Number(status["审核中"] || 0), "♙", "orange", "流程处理中"],
    ["已发布", Number(status["已发布"] || 0), "✓", "green", "可用于设计"],
    ["已归档", Number(status["已归档"] || 0), "▣", "gray", "历史数据"],
    ["库存预警", Number(counts.materialStockWarning || 0), "△", "amber", "低于阈值"],
  ];
  return items.map(([label, value, icon, tone, note]) => `
    <article class="material-stat stat-${tone}">
      <div><span>${label}</span><strong>${value.toLocaleString("zh-CN")}</strong><small>${note}</small></div>
      <i>${icon}</i>
    </article>`).join("");
}

function partStats(total) {
  const counts = state.bootstrap?.counts || {};
  const status = counts.partStatus || {};
  const globalTotal = Number(state.bootstrap?.totals?.parts || 0) || Object.keys(counts.partCategories || {}).reduce((sum, key) => sum + Number(counts.partCategories[key] || 0), 0) || total;
  const items = [
    ["零部件总数", globalTotal, "▧", "blue", "当前库总量"],
    ["设计中", Number(status["设计中"] || 0), "◷", "blue", "可编辑"],
    ["审核中", Number(status["审核中"] || 0), "♙", "orange", "流程处理中"],
    ["已发布", Number(status["已发布"] || 0), "✓", "green", "可用于装配"],
    ["已归档", Number(status["已归档"] || 0), "▣", "gray", "历史版本"],
    ["已匹配原料", Number(counts.partMatched || 0), "↔", "amber", "数据已关联"],
  ];
  return items.map(([label, value, icon, tone, note]) => `
    <article class="material-stat stat-${tone}">
      <div><span>${label}</span><strong>${Number(value || 0).toLocaleString("zh-CN")}</strong><small>${note}</small></div>
      <i>${icon}</i>
    </article>`).join("");
}

function advancedStats(config, total) {
  const counts = state.bootstrap?.counts || {};
  const status = config.key === "components" ? counts.componentStatus || {} : counts.rackUnitStatus || {};
  const isComponent = config.key === "components";
  const globalTotal = advancedTotal(config) || total;
  const items = isComponent ? [
    ["组件总数", globalTotal, "▦", "blue", "当前库总量"],
    ["设计中", Number(status["设计中"] || 0), "◷", "blue", "可编辑"],
    ["审核中", Number(status["审核中"] || 0), "♙", "orange", "流程处理中"],
    ["已发布", Number(status["已发布"] || 0), "✓", "green", "可用于单元"],
    ["已归档", Number(status["已归档"] || 0), "▣", "gray", "历史版本"],
    ["关联零部件", Number(state.cache.components?.items?.reduce((sum, item) => sum + Number(item.part_count || 0), 0) || 0), "↔", "amber", "当前页合计"],
  ] : [
    ["单元总数", globalTotal, "▥", "blue", "当前库总量"],
    ["设计中", Number(status["设计中"] || 0), "◷", "blue", "可编辑"],
    ["审核中", Number(status["审核中"] || 0), "♙", "orange", "流程处理中"],
    ["已发布", Number(status["已发布"] || 0), "✓", "green", "可用于项目"],
    ["已归档", Number(status["已归档"] || 0), "▣", "gray", "历史版本"],
    ["关联组件", Number(state.cache.rackUnits?.items?.reduce((sum, item) => sum + Number(item.component_count || 0), 0) || 0), "↔", "amber", "当前页合计"],
  ];
  return items.map(([label, value, icon, tone, note]) => `
    <article class="material-stat stat-${tone}">
      <div><span>${label}</span><strong>${Number(value || 0).toLocaleString("zh-CN")}</strong><small>${note}</small></div>
      <i>${icon}</i>
    </article>`).join("");
}

function advancedTotal(config) {
  const counts = state.bootstrap?.counts || {};
  if (config.key === "components") {
    return Object.values(counts.components || {}).reduce((sum, count) => sum + Number(count || 0), 0);
  }
  return Object.values(counts.rackUnits || {}).reduce((sum, count) => sum + Number(count || 0), 0);
}

function materialToolbar(config, params, tree) {
  const types = Object.values(tree).flat();
  return `
    <div class="material-toolbar">
      <label class="material-search"><span>⌕</span><input data-filter="q" placeholder="搜索编号 / 名称 / 材质" value="${params.q || ""}" /></label>
      <label><span>材质</span><select><option>全部</option></select></label>
      <label><span>原料类型</span><select data-filter="category"><option value="">全部</option>${types.map((type) => `<option value="${type}" ${params.category === type ? "selected" : ""}>${type}</option>`).join("")}</select></label>
      <label><span>状态</span><select data-filter="status"><option value="">全部</option>${["添加中", "审核中", "已发布", "已归档"].map((status) => `<option value="${status}" ${params.status === status ? "selected" : ""}>${status}</option>`).join("")}</select></label>
      <button class="primary material-add-button" data-add type="button"><span>+</span>新增原料</button>
      <div class="material-status-filter">
        ${["添加中", "审核中", "已发布", "已归档"].map((status) => `<button class="${params.status === status ? "active" : ""}" data-filter-status="${status}" type="button">${status}</button>`).join("")}
      </div>
    </div>`;
}

function partToolbar(config, params, tree) {
  const allParts = state.cache.parts?.items || [];
  const sectionOptions = unique(allParts.map((item) => item.section_shape));
  const kindOptions = unique(allParts.map((item) => item.kind));
  const processOptions = unique(allParts.map((item) => item.processing?.process || item.processing?.mode));
  return `
    <div class="material-toolbar part-toolbar">
      <label class="material-search"><span>⌕</span><input data-filter="q" placeholder="搜索编号 / 名称 / 截面" value="${params.q || ""}" /></label>
      <label><span>截面形式</span><select><option>全部</option>${sectionOptions.map((item) => `<option>${item}</option>`).join("")}</select></label>
      <label><span>零部件类型</span><select><option>全部</option>${kindOptions.map((item) => `<option>${item}</option>`).join("")}</select></label>
      <label><span>加工方式</span><select><option>全部</option>${processOptions.map((item) => `<option>${item}</option>`).join("")}</select></label>
      <div class="material-status-filter">
        ${["设计中", "审核中", "已发布", "已归档"].map((status) => `<button class="${params.status === status ? "active" : ""}" data-filter-status="${status}" type="button">${status}</button>`).join("")}
        <span class="part-status-actions"><button class="ghost material-copy-button" data-part-template-studio type="button">模板生成器</button><button class="primary material-add-button" data-add type="button"><span>+</span>新增零部件实例</button><button class="ghost material-copy-button" data-copy ${state.selected.parts.size ? "" : "disabled"} type="button">复制新增</button></span>
      </div>
    </div>`;
}

function advancedToolbar(config, params, items) {
  const isComponent = config.key === "components";
  const filters = isComponent
    ? [["原料类型", unique(items.map((item) => item.material_type))], ["加工方式", unique(items.map((item) => item.process_mode))], ["表面处理", unique(items.map((item) => item.surface))]]
    : [["承载等级", unique(items.map((item) => item.load_level))], ["层数", unique(items.map((item) => item.layer_count))], ["跨数", unique(items.map((item) => item.bay_count))]];
  const statusLabels = ["设计中", "审核中", "已发布", "已归档"];
  return `
    <div class="material-toolbar part-toolbar">
      <label class="material-search"><span>⌕</span><input data-filter="q" placeholder="${isComponent ? "搜索组件编号 / 名称 / 类型" : "搜索单元编号 / 名称 / 类型"}" value="${params.q || ""}" /></label>
      ${filters.map(([label, values]) => `<label><span>${label}</span><select><option>全部</option>${values.map((item) => `<option>${item}</option>`).join("")}</select></label>`).join("")}
      <div class="material-status-filter">
        ${statusLabels.map((status) => `<button class="${params.status === status ? "active" : ""}" data-filter-status="${status}" type="button">${status}</button>`).join("")}
        <span class="part-status-actions">
          ${isComponent ? `<button class="ghost material-copy-button" data-component-template-design type="button">组件模板设计</button>` : ""}
          ${isComponent ? `<button class="ghost material-copy-button" data-component-template-developer type="button">模板开发器</button>` : ""}
          <button class="primary material-add-button" data-add type="button"><span>+</span>${isComponent ? "新增组件" : "新增货架单元"}</button>
          <button class="ghost material-copy-button" data-copy ${state.selected[config.key].size ? "" : "disabled"} type="button">复制新增</button>
        </span>
      </div>
    </div>`;
}

function materialTable(config, data) {
  const page = Number(data.page || 1);
  const pageSize = Number(data.pageSize || state.page.materials?.pageSize || 20);
  const pages = Math.max(1, Math.ceil(Number(data.total || 0) / pageSize));
  const pageList = materialPageList(page, pages);
  return `
    <div class="material-table-wrap">
      <table class="material-table">
        <thead><tr><th>序号</th><th>编号</th><th>名称</th><th>规格(长/宽/高/厚)</th><th>材质</th><th>表面处理</th><th>执行标准</th><th>库存数量</th><th>可用数量</th><th>关联数据<br><span>零部件/组件/货架单元</span></th><th>状态</th><th>更新时间</th><th>操作</th></tr></thead>
        <tbody>${data.items.map((item, index) => materialTableRow(config, item, index, data)).join("")}</tbody>
      </table>
    </div>
    <div class="material-pagination">
      <span>共 ${data.total} 条</span>
      <div class="material-page-buttons"><button data-page="${Math.max(1, page - 1)}" type="button" ${page <= 1 ? "disabled" : ""}>‹</button>${pageList.map((item) => item === "..." ? `<em>...</em>` : `<button class="${item === page ? "active" : ""}" data-page="${item}" type="button">${item}</button>`).join("")}<button data-page="${Math.min(pages, page + 1)}" type="button" ${page >= pages ? "disabled" : ""}>›</button></div>
      <label class="material-page-jump">跳至<input data-page-jump type="number" min="1" max="${pages}" value="${page}" />页</label>
      <select data-page-size>${[10, 20, 50].map((size) => `<option value="${size}" ${size === pageSize ? "selected" : ""}>每页 ${size} 条</option>`).join("")}</select>
    </div>`;
}

function materialTableRow(config, item, index, data) {
  const related = [
    Number(item.part_count || 0),
    Number(item.component_count || 0),
    Number(item.rack_unit_count || 0),
  ].join(" / ");
  return `
    <tr>
      <td>${(data.page - 1) * data.pageSize + index + 1}</td>
      <td class="material-code">${text(item.code)}</td>
      <td>${text(item.name)}</td>
      <td>${cellValue(item, "spec")}</td>
      <td>${text(item.grade)}</td>
      <td>${text(item.surface)}</td>
      <td>${text(item.standard)}</td>
      <td class="number-cell">${text(item.stock_qty, "0")}</td>
      <td class="number-cell">${text(item.available_qty, "0")}</td>
      <td>${related}</td>
      <td>${statusPill(item.status)}</td>
      <td>${text(item.updated_at)}</td>
      <td><div class="row-actions material-row-actions">${actionButtons(config, item)}</div></td>
    </tr>`;
}

function partTable(config, data) {
  const page = Number(data.page || 1);
  const pageSize = Number(data.pageSize || state.page.parts?.pageSize || 20);
  const pages = Math.max(1, Math.ceil(Number(data.total || 0) / pageSize));
  const pageList = materialPageList(page, pages);
  return `
    <div class="material-table-wrap">
      <table class="material-table part-table">
        <thead><tr><th></th><th>序号</th><th>零部件编号</th><th>名称</th><th>零部件类型</th><th>截面形式</th><th>对应原料</th><th>材质</th><th>成形尺寸</th><th>展开规格</th><th>五金</th><th>加工方式</th><th>版本</th><th>状态</th><th>更新时间</th><th>操作</th></tr></thead>
        <tbody>${data.items.map((item, index) => partTableRow(config, item, index, data)).join("")}</tbody>
      </table>
    </div>
    <div class="material-pagination">
      <span>共 ${data.total} 条</span>
      <div class="material-page-buttons"><button data-page="${Math.max(1, page - 1)}" type="button" ${page <= 1 ? "disabled" : ""}>‹</button>${pageList.map((item) => item === "..." ? `<em>...</em>` : `<button class="${item === page ? "active" : ""}" data-page="${item}" type="button">${item}</button>`).join("")}<button data-page="${Math.min(pages, page + 1)}" type="button" ${page >= pages ? "disabled" : ""}>›</button></div>
      <label class="material-page-jump">跳至<input data-page-jump type="number" min="1" max="${pages}" value="${page}" />页</label>
      <select data-page-size>${[10, 20, 50].map((size) => `<option value="${size}" ${size === pageSize ? "selected" : ""}>每页 ${size} 条</option>`).join("")}</select>
    </div>`;
}

function partTableRow(config, item, index, data) {
  const selected = state.selected.parts.has(item.id);
  return `
    <tr class="${selected ? "selected" : ""}">
      <td><input class="part-radio" data-select="${item.id}" name="part-copy-source" type="radio" ${selected ? "checked" : ""} /></td>
      <td>${(data.page - 1) * data.pageSize + index + 1}</td>
      <td class="material-code">${text(item.code)}</td>
      <td>${text(item.name)}</td>
      <td>${text(item.kind)}</td>
      <td>${text(item.section_shape)}</td>
      <td>${cellValue(item, "materialName")}</td>
      <td>${text(item.material?.grade)}</td>
      <td>${cellValue(item, "forming")}</td>
      <td>${partExpandedSpec(item)}</td>
      <td>${partHardware(item)}</td>
      <td>${cellValue(item, "process")}</td>
      <td><button class="part-revision-link" data-part-versions="${item.id}" type="button">R${Number(item.currentRevision || 1)}</button></td>
      <td>${statusPill(item.status)}</td>
      <td>${text(item.updated_at)}</td>
      <td><div class="row-actions material-row-actions">${actionButtons(config, item)}</div></td>
    </tr>`;
}

function advancedTable(config, data) {
  const page = Number(data.page || 1);
  const pageSize = Number(data.pageSize || state.page[config.key]?.pageSize || 20);
  const pages = Math.max(1, Math.ceil(Number(data.total || 0) / pageSize));
  const pageList = materialPageList(page, pages);
  const isComponent = config.key === "components";
  const headers = isComponent
    ? ["", "序号", "组件编号", "组件名称", "组件类型", "二级分类", "零部件数量", "原料类型", "加工方式", "表面处理", "状态", "更新时间", "操作"]
    : ["", "序号", "单元编号", "单元名称", "货架类型", "单元种类", "组件数量", "层数", "跨数", "承载等级", "状态", "更新时间", "操作"];
  return `
    <div class="material-table-wrap">
      <table class="material-table advanced-table ${isComponent ? "component-table" : "rack-unit-table"}">
        <thead><tr>${headers.map((label) => `<th>${label}</th>`).join("")}</tr></thead>
        <tbody>${data.items.map((item, index) => advancedTableRow(config, item, index, data)).join("")}</tbody>
      </table>
    </div>
    <div class="material-pagination">
      <span>共 ${data.total} 条</span>
      <div class="material-page-buttons"><button data-page="${Math.max(1, page - 1)}" type="button" ${page <= 1 ? "disabled" : ""}>‹</button>${pageList.map((item) => item === "..." ? `<em>...</em>` : `<button class="${item === page ? "active" : ""}" data-page="${item}" type="button">${item}</button>`).join("")}<button data-page="${Math.min(pages, page + 1)}" type="button" ${page >= pages ? "disabled" : ""}>›</button></div>
      <label class="material-page-jump">跳至<input data-page-jump type="number" min="1" max="${pages}" value="${page}" />页</label>
      <select data-page-size>${[10, 20, 50].map((size) => `<option value="${size}" ${size === pageSize ? "selected" : ""}>每页 ${size} 条</option>`).join("")}</select>
    </div>`;
}

function advancedTableRow(config, item, index, data) {
  const selected = state.selected[config.key].has(item.id);
  const isComponent = config.key === "components";
  const cells = isComponent
    ? [item.code, item.name, item.component_type, item.sub_category, item.part_count, item.material_type, item.process_mode, item.surface]
    : [item.code, item.name, item.rack_type, item.unit_kind, item.component_count, item.layer_count, item.bay_count, item.load_level];
  return `
    <tr class="${selected ? "selected" : ""}">
      <td><input class="part-radio" data-select="${item.id}" name="${config.key}-copy-source" type="radio" ${selected ? "checked" : ""} /></td>
      <td>${(data.page - 1) * data.pageSize + index + 1}</td>
      ${cells.map((value, cellIndex) => `<td class="${cellIndex === 0 ? "material-code" : ""}">${text(value)}</td>`).join("")}
      <td>${statusPill(item.status)}</td>
      <td>${text(item.updated_at)}</td>
      <td><div class="row-actions material-row-actions">${actionButtons(config, item)}</div></td>
    </tr>`;
}

function partExpandedSpec(item) {
  const forming = item.forming || {};
  const width = forming.expandedWidth || item.material?.width;
  const thickness = forming.expandedThickness || item.material?.thickness;
  return [width, thickness].filter(Boolean).join(" × ") || "-";
}

function partHardware(item) {
  const hardware = item.hardware || {};
  if (!hardware.name || hardware.name === "无" || hardware.hasHardware === "无") return "无";
  return `${hardware.name}${hardware.quantity ? ` × ${hardware.quantity}` : ""}`;
}

function materialPageList(page, pages) {
  if (pages <= 7) return Array.from({length: pages}, (_, index) => index + 1);
  const set = new Set([1, pages, page, page - 1, page + 1]);
  const sorted = [...set].filter((item) => item >= 1 && item <= pages).sort((a, b) => a - b);
  const result = [];
  sorted.forEach((item, index) => {
    if (index && item - sorted[index - 1] > 1) result.push("...");
    result.push(item);
  });
  return result;
}

function toolbar(config, params) {
  return `
    <div class="toolbar reference-toolbar">
      <input data-filter="q" placeholder="${config.search}" value="${params.q || ""}" />
      <select><option>${config.filters[0]}</option></select>
      <select data-filter="status"><option value="">全部状态</option>${baseStatus.map((s) => `<option ${params.status === s ? "selected" : ""}>${s}</option>`).join("")}</select>
      <select><option>${config.filters[2]}</option></select>
      <span class="selection-note">已选 ${state.selected[config.key].size} 项</span>
      <button class="primary" data-add>${config.addLabel}</button>
      ${config.copyLabel ? `<button class="ghost" data-copy ${state.selected[config.key].size ? "" : "disabled"}>${config.copyLabel}</button>` : ""}
    </div>`;
}

function resourceTable(config, data) {
  return `
    <div class="table-wrap">
      <table>
        <thead><tr><th><input type="checkbox" /></th><th>序号</th>${config.columns.map(([, label]) => `<th>${label}</th>`).join("")}<th>操作</th></tr></thead>
        <tbody>${data.items.map((item, index) => tableRow(config, item, index, data)).join("")}</tbody>
      </table>
    </div>
    <div class="pagination"><span>共 ${data.total} 条，每页不超过 ${data.pageSize} 条</span><span>第 ${data.page} 页</span></div>`;
}

function tableRow(config, item, index, data) {
  const selected = state.selected[config.key].has(item.id);
  return `
    <tr class="${selected ? "selected" : ""}">
      <td><input data-select="${item.id}" type="checkbox" ${selected ? "checked" : ""} /></td>
      <td>${(data.page - 1) * data.pageSize + index + 1}</td>
      ${config.columns.map(([key]) => `<td>${cellValue(item, key)}</td>`).join("")}
      <td><div class="row-actions">${actionButtons(config, item)}</div></td>
    </tr>`;
}

function cellValue(item, key) {
  if (key === "status") return statusPill(item.status);
  if (key === "spec") return [item.length, item.width, item.height, item.thickness].filter(Boolean).join(" × ") || "-";
  if (key === "stock") return `${text(item.stock_qty, "0")} / ${text(item.available_qty, "0")}`;
  if (key === "materialName") return item.material?.matched ? `${item.material.name}` : text(item.material?.name || item.material?.code);
  if (key === "forming") {
    const forming = item.forming || {};
    return [forming.formedLength, forming.formedWidth, forming.formedHeight].filter(Boolean).join(" × ") || "-";
  }
  if (key === "process") return text(item.processing?.process || item.processing?.mode);
  return text(item[key]);
}

function actionButtons(config, item) {
  const editDisabled = ["审核中", "已发布", "已归档"].includes(item.status);
  const deleteDisabled = config.key === "materials" ? ["审核中", "已归档"].includes(item.status) : editDisabled;
  return `
    <button class="table-action" data-view-row="${item.id}">查看</button>
    ${config.key === "parts" ? `<button class="table-action" data-part-versions="${item.id}">版本</button>` : ""}
    ${config.key === "rackUnits" ? `<button class="table-action primary-action" data-rack-unit-design="${item.id}" ${item.details?.schemaVersion ? "" : `disabled title="该单元尚未配置结构化模板"`}>设计</button>` : ""}
    <button class="table-action" data-edit-row="${item.id}" ${editDisabled ? "disabled" : ""}>编辑</button>
    <button class="table-action danger" data-delete-row="${item.id}" ${deleteDisabled ? "disabled" : ""}>删除</button>`;
}

function bindLibraryEvents(config) {
  content.querySelectorAll("[data-material-parent]").forEach((button) => {
    button.addEventListener("click", () => {
      const parent = button.dataset.materialParent;
      state.materialExpanded ||= {};
      state.materialExpanded[parent] = state.materialExpanded[parent] === false;
      state.page[config.key].category = parent;
      state.page[config.key].page = 1;
      renderLibrary(config);
    });
  });
  content.querySelectorAll("[data-part-parent]").forEach((button) => {
    button.addEventListener("click", () => {
      const parent = button.dataset.partParent;
      state.partExpanded ||= {};
      state.partExpanded[parent] = state.partExpanded[parent] === false;
      state.page[config.key].category = parent;
      state.page[config.key].page = 1;
      renderLibrary(config);
    });
  });
  content.querySelectorAll("[data-advanced-parent]").forEach((button) => {
    button.addEventListener("click", () => {
      const parent = button.dataset.advancedParent;
      const key = button.dataset.advancedKey;
      state.expanded ||= {};
      state.expanded[key] ||= {};
      state.expanded[key][parent] = state.expanded[key][parent] === false;
      state.page[config.key].category = parent;
      state.page[config.key].page = 1;
      renderLibrary(config);
    });
  });
  content.querySelectorAll("[data-category]").forEach((button) => {
    button.addEventListener("click", () => {
      state.page[config.key].category = button.dataset.category;
      state.page[config.key].page = 1;
      renderLibrary(config);
    });
  });
  content.querySelectorAll("[data-filter]").forEach((control) => {
    const update = () => {
      state.page[config.key][control.dataset.filter] = control.value;
      state.page[config.key].page = 1;
      renderLibrary(config);
    };
    control.addEventListener("change", update);
    control.addEventListener("input", () => {
      clearTimeout(control.__timer);
      control.__timer = setTimeout(update, 200);
    });
  });
  content.querySelectorAll("[data-filter-status]").forEach((button) => {
    button.addEventListener("click", () => {
      state.page[config.key].status = state.page[config.key].status === button.dataset.filterStatus ? "" : button.dataset.filterStatus;
      state.page[config.key].page = 1;
      renderLibrary(config);
    });
  });
  content.querySelectorAll("[data-page]").forEach((button) => {
    button.addEventListener("click", () => {
      state.page[config.key].page = Number(button.dataset.page || 1);
      renderLibrary(config);
    });
  });
  content.querySelector("[data-page-size]")?.addEventListener("change", (event) => {
    state.page[config.key].pageSize = Number(event.target.value || 20);
    state.page[config.key].page = 1;
    renderLibrary(config);
  });
  content.querySelector("[data-page-jump]")?.addEventListener("change", (event) => {
    const value = Number(event.target.value || 1);
    const max = Number(event.target.max || value);
    state.page[config.key].page = Math.min(Math.max(value, 1), max);
    renderLibrary(config);
  });
  content.querySelectorAll("[data-select]").forEach((box) => {
    box.addEventListener("change", () => {
      const id = Number(box.dataset.select);
      if (["parts", "components", "rackUnits"].includes(config.key)) {
        state.selected[config.key].clear();
        if (box.checked) state.selected[config.key].add(id);
      } else if (box.checked) state.selected[config.key].add(id);
      else state.selected[config.key].delete(id);
      renderLibrary(config);
    });
  });
  content.querySelector("[data-add]")?.addEventListener("click", () => openEdit(config));
  content.querySelector("[data-part-template-studio]")?.addEventListener("click", () => {
    state.view = "partTemplateStudio";
    render();
  });
  content.querySelector("[data-component-template-design]")?.addEventListener("click", () => {
    openComponentTemplateDesigner();
  });
  content.querySelector("[data-component-template-developer]")?.addEventListener("click", () => {
    openComponentTemplateDeveloper();
  });
  content.querySelector("[data-copy]")?.addEventListener("click", async () => {
    const id = [...state.selected[config.key]][0];
    const source = state.cache[config.key].items.find((item) => item.id === id);
    if (config.key === "parts" && source) return copyPartItem(source);
    if (source) openEdit(config, {...source, id: null, code: `${source.code}-COPY`, name: `${source.name} 副本`});
  });
  content.querySelectorAll("[data-view-row]").forEach((button) => button.addEventListener("click", () => openDetail(config, Number(button.dataset.viewRow))));
  content.querySelectorAll("[data-rack-unit-design]").forEach((button) => button.addEventListener("click", () => openRackUnitDesigner(Number(button.dataset.rackUnitDesign))));
  content.querySelectorAll("[data-part-versions]").forEach((button) => button.addEventListener("click", () => openPartVersionHistory(Number(button.dataset.partVersions))));
  content.querySelectorAll("[data-edit-row]").forEach((button) => button.addEventListener("click", () => openEdit(config, findCached(config, Number(button.dataset.editRow)))));
  content.querySelectorAll("[data-delete-row]").forEach((button) => button.addEventListener("click", () => deleteItem(config, Number(button.dataset.deleteRow))));
}

function findCached(config, id) {
  return state.cache[config.key].items.find((item) => item.id === id);
}

function openDetail(config, id) {
  const item = findCached(config, id);
  $("#detailContent").innerHTML = `
    <div class="dialog-head"><p>${config.title}</p><h2>${text(item?.name)}</h2></div>
    <div class="detail-body dialog-detail">${config.fields.map(([key, label]) => `<div class="kv"><span>${label}</span><strong>${strip(cellValue(item, key))}</strong></div>`).join("")}${detailExtra(config, item)}</div>`;
  $("#detailDialog").showModal();
}

async function openPartVersionHistory(partId, message = "") {
  try {
    const history = await request(`/api/parts/${partId}/versions`);
    const actionLabels = {baseline: "初始快照", saved: "保存", published: "发布", rollback: "回退"};
    $("#detailContent").innerHTML = `
      <div class="dialog-head version-dialog-head">
        <div><p>PART VERSION HISTORY</p><h2>${html(history.name)} <span>${html(history.code)}</span></h2></div>
        <strong class="current-revision">R${history.currentRevision}</strong>
      </div>
      ${message ? `<div class="version-message">${html(message)}</div>` : ""}
      <div class="part-version-list">
        ${history.versions.map((version) => `
          <article class="part-version-item ${version.revision === history.currentRevision ? "current" : ""}">
            <div class="part-version-marker">R${version.revision}</div>
            <div class="part-version-content">
              <div class="part-version-title">
                <strong>${actionLabels[version.action] || version.action}${version.sourceRevision ? ` · 来源 R${version.sourceRevision}` : ""}</strong>
                ${version.revision === history.currentRevision ? `<span>当前版本</span>` : ""}
              </div>
              <p>${html(version.templateName || version.templateId || "未记录模板")} · ${html(version.materialName || "未记录原料")} · ${html(version.status)}</p>
              <small>${html(version.createdAt)} · ${html(version.createdBy)}${version.note ? ` · ${html(version.note)}` : ""}</small>
            </div>
            <button class="ghost" data-rollback-revision="${version.revision}" type="button" ${version.revision === history.currentRevision ? "disabled" : ""}>回退到此版本</button>
          </article>`).join("")}
      </div>`;
    const dialog = $("#detailDialog");
    if (!dialog.open) dialog.showModal();
    $("#detailContent").querySelectorAll("[data-rollback-revision]").forEach((button) => {
      button.addEventListener("click", async () => {
        const revision = Number(button.dataset.rollbackRevision);
        if (!confirm(`确认回退到 R${revision}？系统会创建一个新版本，不会删除任何历史。`)) return;
        button.disabled = true;
        button.textContent = "回退中...";
        try {
          const restored = await request(`/api/parts/${partId}/versions/${revision}/rollback`, {method: "POST", body: "{}"});
          state.bootstrap = await request("/api/bootstrap");
          state.cache.parts = null;
          await openPartVersionHistory(partId, `已回退到 R${revision}，并创建当前版本 R${restored.currentRevision}。`);
        } catch (error) {
          await openPartVersionHistory(partId, `回退失败：${error.message}`);
        }
      });
    });
  } catch (error) {
    showPartValidationDialog(`版本历史加载失败：${error.message}`);
  }
}

function detailExtra(config, item) {
  if (!item) return "";
  if (config.key === "materials") return detailBlock("库存与供应", [`库存 ${text(item.stock_qty)}`, `可用 ${text(item.available_qty)}`, `供应商 ${text(item.supplier)}`]);
  if (config.key === "parts") return detailBlock("原料对应", [`${text(item.material?.code)} ${text(item.material?.name)}`, `匹配状态 ${item.material?.matched ? "已匹配原料库" : "未匹配"}`]);
  if (config.key === "components") return detailBlock("装配零部件", item.details?.parts || []);
  return detailBlock("组件构成", item.details?.components || []);
}

function detailBlock(title, values) {
  return `<section class="detail-section full"><h3>${title}</h3><div class="chips">${values.map((v) => `<span class="chip">${text(v)}</span>`).join("")}</div></section>`;
}

function strip(html) {
  const div = document.createElement("div");
  div.innerHTML = html;
  return div.textContent || div.innerText || "";
}

function html(value) {
  return text(value, "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

async function loadMaterialOptions() {
  if (!state.cache.materialOptions) {
    state.cache.materialOptions = await request("/api/material-options");
  }
  return state.cache.materialOptions.items || [];
}

function optionList(values, selected = "") {
  return values.map((value) => `<option value="${html(value)}" ${value === selected ? "selected" : ""}>${html(value)}</option>`).join("");
}

function materialOptionList(materials, selectedId = "") {
  return materials.map((item) => `<option value="${item.id}" ${String(item.id) === String(selectedId) ? "selected" : ""}>${html(item.code)} · ${html(item.name)}</option>`).join("");
}

function setEditDialogMode({saveLabel = "保存", wide = false} = {}) {
  $("#editDialog").classList.toggle("part-create-dialog", wide);
  $("#editFields").classList.toggle("part-create-fields", wide);
  const cancelButton = $("#editForm").querySelector('.dialog-actions [value="cancel"]');
  const saveButton = $("#editForm").querySelector('[value="save"]');
  if (cancelButton) {
    cancelButton.type = "button";
    cancelButton.onclick = () => closeEditDialog();
  }
  if (saveButton) saveButton.textContent = saveLabel;
  $("#editForm").querySelector(".dialog-close").onclick = () => closeEditDialog();
}

function closeEditDialog() {
  $("#editDialog").close();
  $("#editForm").onsubmit = null;
  setEditDialogMode();
}

function showPartValidationDialog(message) {
  document.querySelector("[data-validation-overlay]")?.remove();
  const overlay = document.createElement("div");
  overlay.className = "validation-overlay";
  overlay.dataset.validationOverlay = "true";
  overlay.innerHTML = `
    <section class="validation-modal" role="alertdialog" aria-modal="true" aria-labelledby="validationTitle">
      <div>
        <p>VALIDATION</p>
        <h2 id="validationTitle">参数校验失败</h2>
      </div>
      <div class="validation-message">${html(message)}</div>
      <div class="validation-actions">
        <button class="primary" type="button" data-validation-close>确定</button>
      </div>
    </section>`;
  document.body.appendChild(overlay);
  const close = () => overlay.remove();
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) close();
  });
  overlay.querySelector("[data-validation-close]")?.addEventListener("click", close);
  overlay.querySelector("[data-validation-close]")?.focus();
}

function showValidationModal(message) {
  showPartValidationDialog(message);
}

async function openPartCreateWizard(source = null) {
  const materials = await loadMaterialOptions();
  const partTree = buildPartTree();
  const categories = Object.keys(partTree);
  const category = state.page.parts?.category && categories.includes(state.page.parts.category) ? state.page.parts.category : categories[0] || "立柱";
  const subCategories = partTree[category] || [];
  const materialGroups = ["卷材", "板材", "管材", "型钢", "五金", "粉末"].filter((group) => materials.some((item) => materialPrimaryCategory(item) === group));
  const selectedGroup = materialGroups[0] || "";
  const groupMaterials = materials.filter((item) => materialPrimaryCategory(item) === selectedGroup);
  const materialTypes = unique(groupMaterials.map((item) => item.type || "未分类"));
  const selectedType = materialTypes[0] || "";
  const typeMaterials = groupMaterials.filter((item) => (item.type || "未分类") === selectedType);
  const selectedMaterial = typeMaterials[0] || materials[0] || {};
  const templates = state.bootstrap?.templateGenerators || [{id: "tpl-001", name: "Ω型立柱模板", sectionType: "Ω截面"}];

  $("#editKicker").textContent = "PART DESIGN";
  $("#editTitle").textContent = "新增零部件";
  setEditDialogMode({saveLabel: "确认", wide: true});
  $("#editFields").innerHTML = `
    <label><span>零部件编号</span><input name="code" value="RW-PART-${String(Date.now()).slice(-4)}" required /></label>
    <label><span>零部件名称</span><input name="name" value="Omega立柱" required /></label>
    <label><span>零部件一级分类</span><select name="category" data-part-category>${optionList(categories, category)}</select></label>
    <label><span>零部件二级分类</span><select name="subCategory" data-part-sub-category>${optionList(subCategories, subCategories[0])}</select></label>
    <label><span>截面类型</span><select name="sectionShape"><option>Ω截面</option></select></label>
    <label><span>模板生成器</span><select name="templateId">${templates.map((item) => `<option value="${item.id}">${html(item.id)} · ${html(item.name)}</option>`).join("")}</select></label>
    <label><span>原料分类</span><select name="materialGroup" data-material-group>${optionList(materialGroups, selectedGroup)}</select></label>
    <label><span>原料子类</span><select name="materialType" data-material-type>${optionList(materialTypes, selectedType)}</select></label>
    <label class="wide"><span>原料名称</span><select name="materialId" data-material-id>${materialOptionList(typeMaterials, selectedMaterial.id)}</select></label>
  `;
  const form = $("#editForm");
  const syncSubCategory = () => {
    const selectedCategory = form.querySelector("[data-part-category]").value;
    const options = partTree[selectedCategory] || [];
    form.querySelector("[data-part-sub-category]").innerHTML = optionList(options, options[0]);
  };
  const syncMaterials = () => {
    const group = form.querySelector("[data-material-group]").value;
    const groupRows = materials.filter((item) => materialPrimaryCategory(item) === group);
    const types = unique(groupRows.map((item) => item.type || "未分类"));
    const typeSelect = form.querySelector("[data-material-type]");
    if (!types.includes(typeSelect.value)) typeSelect.innerHTML = optionList(types, types[0] || "");
    const type = typeSelect.value || types[0] || "";
    const rows = groupRows.filter((item) => (item.type || "未分类") === type);
    form.querySelector("[data-material-id]").innerHTML = materialOptionList(rows, rows[0]?.id);
  };
  form.querySelector("[data-part-category]").onchange = syncSubCategory;
  form.querySelector("[data-material-group]").onchange = syncMaterials;
  form.querySelector("[data-material-type]").onchange = syncMaterials;
  form.onsubmit = async (event) => {
    event.preventDefault();
    if (event.submitter?.value !== "save") return;
    const data = Object.fromEntries(new FormData(form));
    const material = materials.find((item) => String(item.id) === String(data.materialId)) || materials[0] || {};
    const template = templates.find((item) => item.id === data.templateId) || templates[0];
    closeEditDialog();
    state.partDraft = buildPartDraft(data, material, template);
    state.view = "partDesign";
    renderPartDesignPage();
  };
  $("#editDialog").showModal();
}

async function openPartBasicsWizard(source = null) {
  const materials = await loadMaterialOptions();
  const partTree = buildPartTree();
  const categories = Object.keys(partTree);
  const sourceDraft = source?.parameters ? source : null;
  const sourceItem = !sourceDraft && source?.id ? source : null;
  const templates = state.bootstrap?.templateGenerators || [{id: "tpl-001", name: "Omega column template", sectionType: "Omega"}];
  const initialMaterialId = sourceDraft?.material?.id || sourceItem?.material?.id || "";
  const selectedTemplateId = sourceDraft?.templateId || sourceItem?.meta?.templateId || "tpl-001";
  const templateConfig = TEMPLATE_UI_CONFIG[selectedTemplateId] || TEMPLATE_UI_CONFIG["tpl-001"];
  const templateMaterials = materialsForTemplate(materials, selectedTemplateId);
  const initialMaterial = templateMaterials.find((item) => String(item.id) === String(initialMaterialId)) || sourceDraft?.material || sourceItem?.material || templateMaterials[0] || {};
  const initialCategory = sourceDraft?.category || sourceItem?.category || state.page.parts?.category || "";
  const category = initialCategory && categories.includes(initialCategory) ? initialCategory : categories.includes(templateConfig.preferredCategory) ? templateConfig.preferredCategory : categories[0] || "";
  const subCategories = [...(partTree[category] || [])];
  if (templateConfig.preferredSubCategory && category === templateConfig.preferredCategory && !subCategories.includes(templateConfig.preferredSubCategory)) {
    subCategories.unshift(templateConfig.preferredSubCategory);
  }
  const initialSubCategory = sourceDraft?.subCategory || sourceItem?.sub_category || "";
  const subCategory = initialSubCategory && subCategories.includes(initialSubCategory) ? initialSubCategory : subCategories.includes(templateConfig.preferredSubCategory) ? templateConfig.preferredSubCategory : subCategories[0] || "";
  const groups = ["卷材", "板材", "管材", "型钢", "五金", "粉末"].filter((group) => templateMaterials.some((item) => materialPrimaryCategory(item) === group));
  const group = materialPrimaryCategory(initialMaterial) || groups[0] || "";
  const groupMaterials = templateMaterials.filter((item) => materialPrimaryCategory(item) === group);
  const types = unique(groupMaterials.map((item) => item.type || ""));
  const type = initialMaterial?.type && types.includes(initialMaterial.type) ? initialMaterial.type : types[0] || "";
  const typeMaterials = groupMaterials.filter((item) => (item.type || "") === type);
  const selectedMaterial = typeMaterials.find((item) => String(item.id) === String(initialMaterial.id)) || typeMaterials[0] || materials[0] || {};

  $("#editKicker").textContent = "PART INSTANCE";
  $("#editTitle").textContent = sourceItem ? "编辑零部件实例基础信息" : "新增零部件实例";
  setEditDialogMode({saveLabel: "确认", wide: true});
  $("#editFields").innerHTML = `
    <label><span>零部件编号</span><input name="code" value="${html(sourceDraft?.code || sourceItem?.code || `RW-PART-${String(Date.now()).slice(-4)}`)}" required /></label>
    <label><span>零部件名称</span><input name="name" value="${html(sourceDraft?.name || sourceItem?.name || templateConfig.defaultName)}" required /></label>
    <label><span>零部件一级分类</span><select name="category" data-part-category>${optionList(categories, category)}</select></label>
    <label><span>零部件二级分类</span><select name="subCategory" data-part-sub-category>${optionList(subCategories, subCategory)}</select></label>
    <label><span>截面类型</span><select name="sectionShape" data-section-shape>${templates.map((item) => `<option value="${html(item.sectionType)}" ${item.id === selectedTemplateId ? "selected" : ""}>${html(item.sectionType)}</option>`).join("")}</select></label>
    <label><span>模板生成器</span><select name="templateId">${templates.map((item) => `<option value="${html(item.id)}" ${item.id === selectedTemplateId ? "selected" : ""}>${html(item.id)} · ${html(item.name)}</option>`).join("")}</select></label>
    <div class="template-selection-summary wide" data-template-summary></div>
    <label><span>原料分类</span><select name="materialGroup" data-material-group>${optionList(groups, group)}</select></label>
    <label><span>原料子类</span><select name="materialType" data-material-type>${optionList(types, type)}</select></label>
    <label class="wide"><span>原料名称</span><select name="materialId" data-material-id>${materialOptionList(typeMaterials, selectedMaterial.id)}</select></label>
  `;

  const form = $("#editForm");
  const syncSubCategory = () => {
    const selectedCategory = form.querySelector("[data-part-category]").value;
    const templateId = form.querySelector('[name="templateId"]').value;
    const config = TEMPLATE_UI_CONFIG[templateId] || TEMPLATE_UI_CONFIG["tpl-001"];
    const options = [...(partTree[selectedCategory] || [])];
    if (config.preferredSubCategory && selectedCategory === config.preferredCategory && !options.includes(config.preferredSubCategory)) {
      options.unshift(config.preferredSubCategory);
    }
    const subSelect = form.querySelector("[data-part-sub-category]");
    const preferred = config.preferredSubCategory;
    const selected = options.includes(subSelect.value) ? subSelect.value : options.includes(preferred) ? preferred : options[0] || "";
    subSelect.innerHTML = optionList(options, selected);
  };
  const syncMaterials = () => {
    const templateId = form.querySelector('[name="templateId"]').value;
    const allowedMaterials = materialsForTemplate(materials, templateId);
    const selectedGroup = form.querySelector("[data-material-group]").value;
    const availableGroups = ["卷材", "板材", "管材", "型钢", "五金", "粉末"].filter((entry) => allowedMaterials.some((item) => materialPrimaryCategory(item) === entry));
    const groupSelect = form.querySelector("[data-material-group]");
    groupSelect.innerHTML = optionList(availableGroups, availableGroups.includes(selectedGroup) ? selectedGroup : availableGroups[0] || "");
    const rowsInGroup = allowedMaterials.filter((item) => materialPrimaryCategory(item) === groupSelect.value);
    const availableTypes = unique(rowsInGroup.map((item) => item.type || ""));
    const typeSelect = form.querySelector("[data-material-type]");
    typeSelect.innerHTML = optionList(availableTypes, availableTypes.includes(typeSelect.value) ? typeSelect.value : availableTypes[0] || "");
    const rows = rowsInGroup.filter((item) => (item.type || "") === typeSelect.value);
    const materialSelect = form.querySelector("[data-material-id]");
    materialSelect.innerHTML = materialOptionList(rows, rows.some((item) => String(item.id) === String(materialSelect.value)) ? materialSelect.value : rows[0]?.id);
  };
  const syncTemplate = () => {
    const templateId = form.querySelector('[name="templateId"]').value;
    const config = TEMPLATE_UI_CONFIG[templateId] || TEMPLATE_UI_CONFIG["tpl-001"];
    const selectedTemplate = templates.find((item) => item.id === templateId) || {};
    form.querySelector("[data-section-shape]").value = config.sectionType;
    form.querySelector("[data-template-summary]").innerHTML = `<strong>${html(selectedTemplate.name || templateId)} · v${html(selectedTemplate.version || "1.0.0")}</strong><span>原料要求：${html(selectedTemplate.materialRequirement || "按模板类别匹配")}</span>`;
    if (!sourceDraft && !sourceItem) {
      form.querySelector('[name="name"]').value = config.defaultName;
      if (categories.includes(config.preferredCategory)) {
        form.querySelector("[data-part-category]").value = config.preferredCategory;
        syncSubCategory();
      }
    }
    syncMaterials();
  };
  form.querySelector("[data-part-category]").onchange = syncSubCategory;
  form.querySelector("[data-material-group]").onchange = syncMaterials;
  form.querySelector("[data-material-type]").onchange = syncMaterials;
  form.querySelector('[name="templateId"]').onchange = syncTemplate;
  syncTemplate();
  form.onsubmit = async (event) => {
    event.preventDefault();
    if (event.submitter?.value !== "save") return;
    const data = Object.fromEntries(new FormData(form));
    const material = materials.find((item) => String(item.id) === String(data.materialId)) || materials[0] || {};
    const template = templates.find((item) => item.id === data.templateId) || templates[0];
    closeEditDialog();
    let draft = sourceDraft || (sourceItem ? await draftFromExistingPart(sourceItem) : buildPartDraft(data, material, template));
    draft = applyPartBasicInfo(draft, data, material, template);
    state.partDraft = draft;
    state.view = "partDesign";
    renderPartDesignPage();
  };
  $("#editDialog").showModal();
}

function applyPartBasicInfo(draft, data, material, template) {
  const materialChanged = String(draft.material?.id || "") !== String(material?.id || "");
  const templateChanged = String(draft.templateId || "") !== String(data.templateId || "");
  if (templateChanged) {
    const replacement = buildPartDraft(data, material, template);
    replacement.id = draft.id;
    replacement.originalCode = draft.originalCode;
    replacement.other = {...replacement.other, ...draft.other};
    return replacement;
  }
  draft.code = data.code;
  draft.name = data.name;
  draft.category = data.category;
  draft.subCategory = data.subCategory;
  draft.sectionShape = data.sectionShape || TEMPLATE_UI_CONFIG[data.templateId]?.sectionType || "Ω截面";
  draft.templateId = data.templateId || "tpl-001";
  draft.templateName = template?.name || "Ω型立柱模板";
  draft.templateVersion = template?.version || draft.templateVersion || "1.0.0";
  draft.materialRequirement = template?.materialRequirement || draft.materialRequirement || "";
  draft.material = material;
  if (materialChanged) {
    draft.assets = {};
    applyMaterialParameters(draft, material);
  }
  return draft;
}

function buildPartDraft(data, material, template) {
  const rawLength = numericOr(material.length, 3000);
  const templateId = data.templateId || "tpl-001";
  const isRectangularTube = templateId === "tpl-002";
  const isCShapedBrace = templateId === "tpl-003";
  const isBeamHook = templateId === "tpl-004";
  const height = rawLength > 100 ? rawLength : 3000;
  const beamLength = Math.min(height, 3000);
  const parameters = {
    ...(isRectangularTube ? rectangularTubeParameters(material, beamLength) : isCShapedBrace ? cShapedBraceParameters(material, 3000) : isBeamHook ? beamHookParameters(material, 120) : {
      ...OMEGA_DEFAULT_PARAMETERS,
      height: Number.parseFloat(height) || 3000,
    }),
  };
  const computedExpandedWidth = isRectangularTube ? "" : (isCShapedBrace || isBeamHook) ? parameters.developedBlankWidth || parameters.developedLength : Math.round(centerlineLengthMm(parameters) * 10) / 10;
  return {
    code: data.code,
    name: data.name,
    category: data.category,
    subCategory: data.subCategory,
    sectionShape: data.sectionShape || TEMPLATE_UI_CONFIG[templateId]?.sectionType || "Ω截面",
    templateId,
    templateName: template?.name || (isRectangularTube ? "矩管梁模板" : isCShapedBrace ? "C型斜撑" : isBeamHook ? "柱抓" : "Ω型立柱模板"),
    templateVersion: template?.version || "1.0.0",
    materialRequirement: template?.materialRequirement || "",
    material,
    forming: {
      formedLength: isRectangularTube ? beamLength : (isCShapedBrace || isBeamHook) ? parameters.length : height,
      formedWidth: isRectangularTube ? parameters.sectionWidth : isCShapedBrace ? parameters.flangeWidth : isBeamHook ? parameters.faceA_totalWidth : 70,
      formedHeight: isRectangularTube || isCShapedBrace ? parameters.sectionHeight : isBeamHook ? parameters.faceB_width : height,
      expandedWidth: computedExpandedWidth,
      color: "默认喷粉色",
      powderFaces: "2",
    },
    expandedWidthManual: false,
    parameters,
    processing: isRectangularTube ? ["切割"] : isCShapedBrace ? ["切割", "冲孔", "冷弯"] : isBeamHook ? ["切割", "折弯", "冲孔", "打磨"] : ["切割", "冷弯", "冲孔", "喷涂"],
    hardware: {hasHardware: "否", items: []},
    other: {welded: "否", enabled: "是", version: "V1.0", status: "设计中", remark: ""},
    assets: {},
    preview: {viewMode: "overall", showAxes: true, zoom: 1, rotateX: 0, rotateY: 0},
  };
}

function materialsForTemplate(materials, templateId) {
  const config = TEMPLATE_UI_CONFIG[templateId] || TEMPLATE_UI_CONFIG["tpl-001"];
  return materials.filter((item) => {
    const groupMatches = !config.materialGroups?.length || config.materialGroups.includes(materialPrimaryCategory(item));
    const typeMatches = !config.materialTypes?.length || config.materialTypes.includes(item.type);
    return groupMatches && typeMatches;
  });
}

function rectangularTubeParameters(material, length = 3000) {
  const stockLength = numericOr(material.length, 6000);
  const wallThickness = numericOr(material.thickness, 1.5);
  const sectionHeight = numericOr(material.width, 40);
  const sectionWidth = numericOr(material.height, 25);
  const outerRadius = wallThickness * 2;
  const innerRadius = wallThickness;
  return {
    length: Math.min(numericOr(length, 3000), stockLength),
    stockLength,
    sectionHeight,
    sectionWidth,
    wallThickness,
    materialGrade: material.grade || "",
    materialCategory: "rectangular-hollow-section",
    profileStandard: material.standard || "GB/T 6725",
    outerRadius,
    innerRadius,
    innerHeight: sectionHeight - 2 * wallThickness,
    innerWidth: sectionWidth - 2 * wallThickness,
    lengthAxis: "X",
    sectionOrientation: "高度沿Z轴，宽度沿Y轴",
  };
}

function cShapedBraceParameters(material, length = 3000) {
  const wallThickness = numericOr(material.thickness, 1.5);
  const parameters = {
    length: numericOr(length, 3000),
    sectionHeight: 40,
    flangeWidth: 30,
    lipHeight: 5,
    holeDiameter: 12,
    holeEdgeDistance: 20,
    wallThickness,
    materialStripWidth: numericOr(material.width, 140),
    stockLength: Number.POSITIVE_INFINITY,
    materialGrade: material.grade || "",
    materialCategory: "cold-formed-steel",
    profileStandard: material.standard || "GB/T 6725",
    outerRadius: 2 * wallThickness,
    innerRadius: wallThickness,
  };
  return computeCShapedBraceParameters(parameters);
}

function beamHookParameters(material, length = 120) {
  const thickness = numericOr(material.thickness, 3);
  const stockLength = numericOr(material.length, 1200);
  const parameters = {
    length: Math.min(numericOr(length, 120), stockLength || 120),
    stockLength,
    thickness,
    materialGrade: material.grade || "Q235",
    materialCategory: "flat-steel-plate",
    surfaceTreatment: material.surface || "none",
    faceA_netWidth: 27,
    faceB_width: 55,
    bendAngle: 90,
    bendInnerRadiusFactor: 1.5,
    endOuterCornerRadius: thickness,
    hookHoleCount: 2,
    hookHoleWidth: 15,
    hookHoleHeight: 20,
    hookHoleFirstOffset: 35,
    hookHolePitch: 50,
    hookHoleBottomClearance: 45,
    hookHoleEdgeOffset: 12,
    roundHoleCount_A: 1,
    roundHoleDiameter_A: 11,
    roundHoleBottomDist_A: 60,
    faceB_holeMode: "none",
    roundHoleCount_B: 0,
    roundHoleDiameter_B: 11,
    oblongHoleCount_B: 0,
    oblongHoleLength_B: 25,
    oblongHoleWidth_B: 9,
    firstHoleOffset: 50,
    holePitch: 50,
    endOffset: 50,
  };
  return computeBeamHookParameters(parameters);
}

function computeBeamHookParameters(parameters) {
  const p = {...parameters};
  const thickness = paramNumber(p, "thickness", 3);
  p.faceA_totalWidth = paramNumber(p, "faceA_netWidth", 27) + thickness;
  p.bendInnerRadius = paramNumber(p, "bendInnerRadiusFactor", 1.5) * thickness;
  p.developedBlankWidth = Math.round((paramNumber(p, "faceA_netWidth", 27) + paramNumber(p, "faceB_width", 55) + Math.PI / 2 * (p.bendInnerRadius + thickness / 2)) * 10) / 10;
  return p;
}

function computeCShapedBraceParameters(parameters) {
  const p = {...parameters};
  p.neutralBendRadius = p.outerRadius - p.wallThickness / 2;
  p.innerHeight = p.sectionHeight - 2 * p.wallThickness;
  p.flangeClearWidth = p.flangeWidth - p.wallThickness;
  p.lipClearHeight = Math.max(p.lipHeight - p.wallThickness, 0);
  p.holePitch = p.length - 2 * p.holeEdgeDistance;
  const bendCount = p.lipHeight > 0 ? 4 : 2;
  const straight = p.innerHeight + 2 * p.flangeClearWidth + (p.lipHeight > 0 ? 2 * p.lipClearHeight : 0);
  p.developedLength = Math.round((straight + bendCount * Math.PI / 2 * p.neutralBendRadius) * 10) / 10;
  return p;
}

function applyMaterialParameters(draft, material) {
  if (draft.templateId === "tpl-002") {
    const length = draft.parameters?.length || Math.min(numericOr(material.length, 6000), 3000);
    draft.parameters = rectangularTubeParameters(material, length);
    draft.forming.formedLength = draft.parameters.length;
    draft.forming.formedWidth = draft.parameters.sectionWidth;
    draft.forming.formedHeight = draft.parameters.sectionHeight;
  } else if (draft.templateId === "tpl-003") {
    draft.parameters = cShapedBraceParameters(material, draft.parameters?.length || 3000);
    draft.forming.formedLength = draft.parameters.length;
    draft.forming.formedWidth = draft.parameters.flangeWidth;
    draft.forming.formedHeight = draft.parameters.sectionHeight;
    draft.forming.expandedWidth = draft.parameters.developedLength;
  } else if (draft.templateId === "tpl-004") {
    draft.parameters = beamHookParameters(material, draft.parameters?.length || 120);
    draft.forming.formedLength = draft.parameters.length;
    draft.forming.formedWidth = draft.parameters.faceA_totalWidth;
    draft.forming.formedHeight = draft.parameters.faceB_width;
    draft.forming.expandedWidth = draft.parameters.developedBlankWidth;
  } else {
    draft.parameters.thickness = numericOr(material.thickness, draft.parameters.thickness || 2);
  }
}

async function draftFromExistingPart(item) {
  const materials = await loadMaterialOptions();
  const material = materials.find((row) => String(row.id) === String(item.material?.id)) || item.material || {};
  const template = (state.bootstrap?.templateGenerators || []).find((entry) => entry.id === item.meta?.templateId) || {id: "tpl-001", name: "Ω型立柱模板"};
  const draft = buildPartDraft({
    code: item.code,
    name: item.name,
    category: item.category,
    subCategory: item.sub_category,
    sectionShape: item.section_shape,
    templateId: item.meta?.templateId || "tpl-001",
  }, material, template);
  draft.id = item.id;
  draft.originalCode = item.code;
  draft.currentRevision = Number(item.currentRevision || item.meta?.revision || 1);
  draft.versionCount = Number(item.versionCount || draft.currentRevision || 1);
  draft.templateVersion = item.meta?.templateVersion || template.version || "1.0.0";
  draft.materialRequirement = template.materialRequirement || "";
  draft.forming = {...draft.forming, ...(item.forming || {})};
  draft.expandedWidthManual = item.forming?.expandedWidth !== undefined && item.forming?.expandedWidth !== "";
  draft.parameters = {...draft.parameters, ...(item.meta?.parameters || {})};
  draft.forming.formedLength = ["tpl-002", "tpl-003", "tpl-004"].includes(draft.templateId) ? draft.parameters.length : draft.parameters.height;
  draft.forming.formedWidth = draft.templateId === "tpl-003" ? draft.parameters.flangeWidth : draft.templateId === "tpl-004" ? draft.parameters.faceA_totalWidth : draft.parameters.sectionWidth;
  draft.forming.formedHeight = draft.templateId === "tpl-004" ? draft.parameters.faceB_width : draft.parameters.sectionHeight;
  if (Array.isArray(item.processing?.items)) {
    draft.processing = item.processing.items.map((entry) => typeof entry === "string" ? entry : entry.name).filter(Boolean);
  } else if (item.processing?.process) {
    draft.processing = String(item.processing.process).split(/[→,，+]/).map((value) => value.trim()).filter(Boolean);
  }
  if (Array.isArray(item.hardware?.items)) {
    draft.hardware = {hasHardware: item.hardware.items.length ? "是" : "否", items: item.hardware.items};
  } else {
    draft.hardware = {hasHardware: item.hardware?.hasHardware || "否", items: item.hardware?.materialId ? [{materialId: item.hardware.materialId, quantity: item.hardware.quantity || 1}] : []};
  }
  draft.other = {...draft.other, ...(item.other || {}), status: item.status || item.other?.status || "设计中"};
  draft.assets = item.drawings || item.meta?.assets || {};
  return draft;
}

async function openExistingPartDesign(item) {
  const draft = await draftFromExistingPart(item);
  state.partDraft = draft;
  state.view = "partDesign";
  renderPartDesignPage();
}

function numericOr(value, fallback) {
  const number = Number.parseFloat(String(value ?? "").replace("mm", ""));
  return Number.isFinite(number) ? number : fallback;
}

function materialPrimaryCategory(item) {
  const group = String(item?.category_group || "").trim();
  if (["卷材", "板材", "管材", "型钢", "五金", "粉末"].includes(group)) return group;
  return classifyMaterialType(item?.type || item?.name || "");
}

function paramNumber(params, key, fallback) {
  const value = params?.[key];
  if (value === undefined || value === null || value === "") return fallback;
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function renderPartDesignPage(message = "") {
  updateChrome();
  const draft = state.partDraft;
  if (!draft) return renderLibrary(partConfig);
  const material = draft.material || {};
  const powderMaterials = (state.cache.materialOptions?.items || []).filter((item) => `${item.type} ${item.name}`.includes("粉"));
  const hardwareMaterials = (state.cache.materialOptions?.items || []).filter((item) => `${item.type} ${item.name}`.includes("五金"));
  content.innerHTML = `
    <section class="part-design-page">
      <header class="part-design-head">
        <div>
          <p>PART INSTANCE GENERATOR</p>
          <h2>零部件实例生成</h2>
        </div>
        <div class="part-design-actions">
          <button class="ghost" data-part-back type="button">返回</button>
          ${draft.id ? `<button class="ghost" data-part-history type="button">版本历史</button>` : ""}
          <button class="ghost" data-part-save type="button">保存草稿版本</button>
          <button class="primary" data-part-publish type="button">保存新版本</button>
          <button class="ghost" data-part-cancel type="button">取消</button>
        </div>
      </header>
      <section class="part-known-strip">
        ${knownItem("编号", draft.code)}
        ${knownItem("名称", draft.name)}
        ${knownItem("分类", `${draft.category} / ${draft.subCategory}`)}
        ${knownItem("截面", draft.sectionShape)}
        ${knownItem("模板", `${draft.templateId} · ${draft.templateName} · v${draft.templateVersion || "1.0.0"}`)}
        ${knownItem("原料", material.name)}
        ${knownItem("实例版本", draft.id ? `R${draft.currentRevision || 1}` : "尚未保存")}
      </section>
      ${message ? `<div class="part-save-message">${html(message)}</div>` : ""}
      <section class="part-design-body">
        <form class="part-edit-unit" id="partDesignForm">
          ${partAccordion("原料", materialFields(material), true)}
          ${partAccordion("成形", formingFields(draft, powderMaterials), true)}
          ${partAccordion("几何", geometryFields(draft), true)}
          ${partAccordion("加工", processingFields(draft), true)}
          ${partAccordion("五金", hardwareFields(draft, hardwareMaterials), true)}
          ${partAccordion("其他", otherFields(draft))}
          ${partAccordion("附件", attachmentFields(draft), true)}
        </form>
        <aside class="part-model-unit">
          <div class="part-model-toolbar">
            <span>三维模型显示单元</span>
            <div class="model-toolbar-actions">
              <button type="button" data-model-view="overall">整体</button>
              <button type="button" data-model-view="section">截面</button>
              <button type="button" data-model-axes>坐标轴</button>
              <button type="button" data-model-mode="rotate">旋转</button>
              <button type="button" data-model-mode="pan">移动</button>
              <button type="button" data-model-zoom="in">放大</button>
              <button type="button" data-model-zoom="out">缩小</button>
              <button type="button" data-model-fit>适配视图</button>
            </div>
          </div>
          <div class="part-model-canvas" data-model-canvas style="--rx:${draft.preview?.rotateX || 58}deg;--rz:${draft.preview?.rotateZ || -24}deg;--scale:${draft.preview?.scale || 1};">
            <div class="three-model-viewer" data-three-model></div>
            <div class="model-grid"></div>
          </div>
          <div class="part-asset-list">
            ${assetLink("STEP模型", draft.assets?.step)}
            ${assetLink("GLB模型", draft.assets?.glb)}
            ${assetLink("实例JSON", draft.assets?.instance)}
            ${assetLink("接口JSON", draft.assets?.interfaces)}
            ${draft.assets?.generatorError ? `<p class="asset-warning">生成器提示：${html(draft.assets.generatorError)}</p>` : ""}
          </div>
        </aside>
      </section>
    </section>`;
  bindPartDesignEvents();
}

function knownItem(label, value) {
  return `<div><span>${label}</span><strong>${html(value)}</strong></div>`;
}

function partAccordion(title, body, open = false) {
  return `<details class="part-accordion" ${open ? "open" : ""}><summary>${title}</summary><div class="part-accordion-body">${body}</div></details>`;
}

function readonlyField(label, value) {
  return `<label><span>${label}</span><input value="${html(value)}" readonly /></label>`;
}

function readonlyNamedField(label, name, value) {
  return `<label><span>${label}</span><input name="${name}" value="${html(value)}" readonly /></label>`;
}

function inputField(label, name, value, type = "text") {
  return `<label><span>${label}</span><input name="${name}" type="${type}" value="${html(value)}" /></label>`;
}

function selectField(label, name, options, value = "") {
  return `<label><span>${label}</span><select name="${name}">${optionList(options, value)}</select></label>`;
}

function optionListWithLabels(values, labels = {}, selected = "") {
  return values.map((value) => `<option value="${html(value)}" ${value === selected ? "selected" : ""}>${html(labels[value] || value)}</option>`).join("");
}

function materialFields(material) {
  return `
    ${readonlyField("原料类型", material.type)}
    ${readonlyField("原料名称", material.name)}
    ${readonlyField("原料长", material.length)}
    ${readonlyField("原料宽", material.width)}
    ${readonlyField("原料高", material.height)}
    ${readonlyField("厚度", material.thickness)}
    ${readonlyField("材质", material.grade)}`;
}

function formingFields(draft, powders) {
  const colors = unique(["默认喷粉色", ...powders.map((item) => item.name || item.surface).filter(Boolean)]);
  if (draft.templateId === "tpl-002") {
    return `
      ${readonlyNamedField("成形长", "formedLength", draft.parameters.length)}
      ${readonlyNamedField("成形宽", "formedWidth", draft.parameters.sectionWidth)}
      ${readonlyNamedField("成形高", "formedHeight", draft.parameters.sectionHeight)}
      ${selectField("颜色", "color", colors, draft.forming.color)}
      ${selectField("受粉面数", "powderFaces", ["1", "2", "4"], draft.forming.powderFaces)}`;
  }
  if (draft.templateId === "tpl-003") {
    return `
      ${readonlyNamedField("成形长", "formedLength", draft.parameters.length)}
      ${readonlyNamedField("成形宽", "formedWidth", draft.parameters.flangeWidth)}
      ${readonlyNamedField("成形高", "formedHeight", draft.parameters.sectionHeight)}
      ${readonlyNamedField("展开宽", "expandedWidth", draft.parameters.developedLength)}
      ${selectField("颜色", "color", colors, draft.forming.color)}
      ${selectField("受粉面数", "powderFaces", ["1", "2"], draft.forming.powderFaces)}`;
  }
  if (draft.templateId === "tpl-004") {
    return `
      ${readonlyNamedField("成形长", "formedLength", draft.parameters.length)}
      ${readonlyNamedField("成形宽", "formedWidth", draft.parameters.faceA_totalWidth)}
      ${readonlyNamedField("成形高", "formedHeight", draft.parameters.faceB_width)}
      ${readonlyNamedField("展开宽", "expandedWidth", draft.parameters.developedBlankWidth)}
      ${selectField("颜色", "color", colors, draft.forming.color)}
      ${selectField("受粉面数", "powderFaces", ["1", "2"], draft.forming.powderFaces)}`;
  }
  return `
    ${readonlyNamedField("成形长", "formedLength", draft.parameters.height)}
    ${readonlyNamedField("成形宽", "formedWidth", draft.parameters.sectionWidth)}
    ${readonlyNamedField("成形高", "formedHeight", draft.parameters.sectionHeight)}
    ${inputField("展开宽", "expandedWidth", draft.forming.expandedWidth, "number")}
    ${selectField("颜色", "color", colors, draft.forming.color)}
    ${selectField("受粉面数", "powderFaces", ["1", "2"], draft.forming.powderFaces)}`;
}

function geometryFields(draft) {
  const p = draft.parameters;
  const definitions = draft.templateId === "tpl-002"
    ? RECTANGULAR_TUBE_PARAMETER_DEFS
    : draft.templateId === "tpl-003"
      ? C_SHAPED_BRACE_PARAMETER_DEFS
      : draft.templateId === "tpl-004"
        ? BEAM_HOOK_PARAMETER_DEFS
      : OMEGA_PARAMETER_DEFS;
  return definitions.map(([key, label, type, options]) => {
    if (type === "enum") return `<label><span>${label}</span><select name="param_${key}">${optionListWithLabels(options, {
      all_diamond: "全部菱形孔",
      round_diamond_alternating: "圆孔/菱形孔交替",
      none: "不开孔",
      all_round: "全部圆孔",
      trapezoid_round_alternating: "梯形孔/圆孔交替",
      round_only: "仅圆孔",
      round_plus_oblong: "圆孔+长圆孔",
    }, p[key])}</select></label>`;
    if (type === "computed" || type === "readonly") return `<label><span>${label}</span><input data-computed-param="${key}" value="${html(p[key])}" readonly /></label>`;
    return inputField(label, `param_${key}`, p[key], "number");
  }).join("");
}

function processingFields(draft) {
  const items = draft.processing || [];
  return `
    <div class="process-list">${items.map((item, index) => `
      <div class="process-row">
        <select name="process${index}">${optionList(PROCESS_OPTIONS, item)}</select>
        <button type="button" data-remove-process="${index}">删除</button>
      </div>`).join("")}</div>
    <button class="ghost inline-add" data-add-process type="button">添加加工项</button>`;
}

function hardwareFields(draft, hardwareMaterials) {
  const disabled = draft.hardware.hasHardware === "是" ? "" : "disabled";
  const items = draft.hardware.items || [];
  return `
    ${selectField("是否包含五金", "hasHardware", ["否", "是"], draft.hardware.hasHardware)}
    <div class="hardware-list ${disabled ? "is-disabled" : ""}">
      ${items.map((item, index) => `
        <div class="hardware-row">
          <select name="hardwareMaterialId${index}" ${disabled}><option value="">请选择</option>${materialOptionList(hardwareMaterials, item.materialId)}</select>
          <input name="hardwareQuantity${index}" type="number" min="0" value="${html(item.quantity)}" ${disabled} />
          <button type="button" data-remove-hardware="${index}" ${disabled}>删除</button>
        </div>`).join("")}
    </div>
    <button class="ghost inline-add" data-add-hardware type="button" ${disabled}>添加五金</button>`;
}

function otherFields(draft) {
  return `
    ${selectField("是否被合焊", "welded", ["否", "是"], draft.other.welded)}
    ${selectField("状态", "status", baseStatus, draft.other.status || "设计中")}
    ${inputField("版本号", "version", draft.other.version)}
    <label class="wide"><span>备注</span><textarea name="remark">${html(draft.other.remark)}</textarea></label>`;
}

function attachmentFields(draft) {
  return `
    <label><span>生产图</span><input name="drawingAttachment" type="file" accept=".pdf,.png,.jpg,.jpeg,.dwg,.dxf,.svg" /></label>
    <label><span>模型</span><input name="modelAttachment" type="file" accept=".glb,.gltf,.step,.stp,.3mf,.stl" /></label>
    ${draft.assets?.drawingUpload ? `<a class="attachment-link" href="${html(draft.assets.drawingUpload)}" target="_blank" rel="noreferrer">已上传生产图</a>` : ""}
    ${draft.assets?.modelUpload ? `<a class="attachment-link" href="${html(draft.assets.modelUpload)}" target="_blank" rel="noreferrer">已上传模型</a>` : ""}`;
}

function assetLink(label, path) {
  return path ? `<a href="${html(path)}" target="_blank" rel="noreferrer">${label}</a>` : `<span>${label}：未生成</span>`;
}

function bindPartDesignEvents() {
  content.querySelector("[data-part-back]")?.addEventListener("click", () => {
    state.partDraft = null;
    state.view = "parts";
    render();
  });
  content.querySelector("[data-part-cancel]")?.addEventListener("click", () => {
    state.partDraft = null;
    state.view = "parts";
    render();
  });
  content.querySelector("[data-part-history]")?.addEventListener("click", () => {
    if (state.partDraft?.id) openPartVersionHistory(state.partDraft.id);
  });
  content.querySelector("[data-add-process]")?.addEventListener("click", () => {
    collectPartDesignForm();
    state.partDraft.processing.push("切割");
    renderPartDesignPage();
  });
  content.querySelectorAll("[data-remove-process]").forEach((button) => {
    button.addEventListener("click", () => {
      collectPartDesignForm();
      state.partDraft.processing.splice(Number(button.dataset.removeProcess), 1);
      renderPartDesignPage();
    });
  });
  content.querySelector('[name="hasHardware"]')?.addEventListener("change", () => {
    collectPartDesignForm();
    if (state.partDraft.hardware.hasHardware === "是" && !state.partDraft.hardware.items.length) {
      state.partDraft.hardware.items.push({materialId: "", quantity: 1});
    }
    renderPartDesignPage();
  });
  content.querySelector("[data-add-hardware]")?.addEventListener("click", () => {
    collectPartDesignForm();
    state.partDraft.hardware.hasHardware = "是";
    state.partDraft.hardware.items.push({materialId: "", quantity: 1});
    renderPartDesignPage();
  });
  content.querySelectorAll("[data-remove-hardware]").forEach((button) => {
    button.addEventListener("click", () => {
      collectPartDesignForm();
      state.partDraft.hardware.items.splice(Number(button.dataset.removeHardware), 1);
      renderPartDesignPage();
    });
  });
  bindModelToolbarEvents();
  updateComputedParameterFields();
  initOmegaThreePreview();
  let previewTimer = 0;
  const schedulePreview = () => {
    window.clearTimeout(previewTimer);
    previewTimer = window.setTimeout(() => {
      collectPartDesignForm();
      updateComputedParameterFields({syncExpandedWidth: true});
      initOmegaThreePreview();
    }, 90);
  };
  content.querySelectorAll('[name^="param_"]').forEach((control) => {
    control.addEventListener("input", schedulePreview);
    control.addEventListener("change", schedulePreview);
  });
  content.querySelector('[name="expandedWidth"]')?.addEventListener("input", () => {
    state.partDraft.expandedWidthManual = true;
  });
  content.querySelector("[data-part-save]")?.addEventListener("click", () => savePartDesign(false, "保存草稿版本"));
  content.querySelector("[data-part-publish]")?.addEventListener("click", () => savePartDesign(false, "保存新版本"));
}

function bindModelToolbarEvents() {
  const preview = state.partDraft.preview ||= {viewMode: "overall", showAxes: true, zoom: 1, rotateX: 0, rotateY: 0, panX: 0, panY: 0, interactionMode: "rotate"};
  updateModelToolbarState();
  content.querySelectorAll("[data-model-view]").forEach((button) => {
    button.addEventListener("click", () => {
      preview.viewMode = button.dataset.modelView || "overall";
      preview.rotateX = 0;
      preview.rotateY = 0;
      initOmegaThreePreview();
      updateModelToolbarState();
    });
  });
  const axesButton = content.querySelector("[data-model-axes]");
  axesButton?.addEventListener("click", () => {
    preview.showAxes = preview.showAxes === false;
    initOmegaThreePreview();
    updateModelToolbarState();
  });
  content.querySelectorAll("[data-model-mode]").forEach((button) => {
    button.addEventListener("click", () => {
      preview.interactionMode = button.dataset.modelMode || "rotate";
      updateModelToolbarState();
    });
  });
  content.querySelectorAll("[data-model-zoom]").forEach((button) => {
    button.addEventListener("click", () => {
      preview.zoom = Math.max(0.25, Math.min(8, (preview.zoom || 1) + (button.dataset.modelZoom === "in" ? 0.35 : -0.35)));
      initOmegaThreePreview();
    });
  });
  content.querySelector("[data-model-fit]")?.addEventListener("click", () => {
    preview.zoom = 1;
    preview.rotateX = 0;
    preview.rotateY = 0;
    preview.panX = 0;
    preview.panY = 0;
    initOmegaThreePreview();
  });
}

function updateModelToolbarState() {
  const preview = state.partDraft?.preview || {};
  content.querySelectorAll("[data-model-view]").forEach((button) => {
    button.classList.toggle("is-active", (preview.viewMode || "overall") === button.dataset.modelView);
  });
  content.querySelectorAll("[data-model-mode]").forEach((button) => {
    button.classList.toggle("is-active", (preview.interactionMode || "rotate") === button.dataset.modelMode);
  });
  content.querySelector("[data-model-axes]")?.classList.toggle("is-active", preview.showAxes !== false);
}

function updateComputedParameterFields({syncExpandedWidth = false} = {}) {
  const draft = state.partDraft;
  if (!draft) return;
  if (draft.templateId === "tpl-002") {
    const wallThickness = paramNumber(draft.parameters, "wallThickness", numericOr(draft.material?.thickness, 1.5));
    draft.parameters.innerHeight = paramNumber(draft.parameters, "sectionHeight", 40) - 2 * wallThickness;
    draft.parameters.innerWidth = paramNumber(draft.parameters, "sectionWidth", 25) - 2 * wallThickness;
    draft.forming.formedLength = draft.parameters.length;
    draft.forming.formedWidth = draft.parameters.sectionWidth;
    draft.forming.formedHeight = draft.parameters.sectionHeight;
    Object.entries(draft.parameters).forEach(([key, value]) => {
      const field = content.querySelector(`[data-computed-param="${key}"]`);
      if (field) field.value = value;
    });
    const formedLength = content.querySelector('[name="formedLength"]');
    const formedWidth = content.querySelector('[name="formedWidth"]');
    const formedHeight = content.querySelector('[name="formedHeight"]');
    if (formedLength) formedLength.value = draft.parameters.length || "";
    if (formedWidth) formedWidth.value = draft.parameters.sectionWidth || "";
    if (formedHeight) formedHeight.value = draft.parameters.sectionHeight || "";
    return;
  }
  if (draft.templateId === "tpl-003") {
    draft.parameters = computeCShapedBraceParameters(draft.parameters);
    draft.forming.formedLength = draft.parameters.length;
    draft.forming.formedWidth = draft.parameters.flangeWidth;
    draft.forming.formedHeight = draft.parameters.sectionHeight;
    draft.forming.expandedWidth = draft.parameters.developedLength;
    Object.entries(draft.parameters).forEach(([key, value]) => {
      const field = content.querySelector(`[data-computed-param="${key}"]`);
      if (field) field.value = value === Number.POSITIVE_INFINITY ? "卷材" : value ?? "";
    });
    const formedLength = content.querySelector('[name="formedLength"]');
    const formedWidth = content.querySelector('[name="formedWidth"]');
    const formedHeight = content.querySelector('[name="formedHeight"]');
    const expandedWidth = content.querySelector('[name="expandedWidth"]');
    if (formedLength) formedLength.value = draft.parameters.length || "";
    if (formedWidth) formedWidth.value = draft.parameters.flangeWidth || "";
    if (formedHeight) formedHeight.value = draft.parameters.sectionHeight || "";
    if (expandedWidth) expandedWidth.value = draft.parameters.developedLength || "";
    return;
  }
  if (draft.templateId === "tpl-004") {
    draft.parameters = computeBeamHookParameters(draft.parameters);
    draft.forming.formedLength = draft.parameters.length;
    draft.forming.formedWidth = draft.parameters.faceA_totalWidth;
    draft.forming.formedHeight = draft.parameters.faceB_width;
    draft.forming.expandedWidth = draft.parameters.developedBlankWidth;
    Object.entries(draft.parameters).forEach(([key, value]) => {
      const field = content.querySelector(`[data-computed-param="${key}"]`);
      if (field) field.value = value ?? "";
    });
    const formedLength = content.querySelector('[name="formedLength"]');
    const formedWidth = content.querySelector('[name="formedWidth"]');
    const formedHeight = content.querySelector('[name="formedHeight"]');
    const expandedWidth = content.querySelector('[name="expandedWidth"]');
    if (formedLength) formedLength.value = draft.parameters.length || "";
    if (formedWidth) formedWidth.value = draft.parameters.faceA_totalWidth || "";
    if (formedHeight) formedHeight.value = draft.parameters.faceB_width || "";
    if (expandedWidth) expandedWidth.value = draft.parameters.developedBlankWidth || "";
    return;
  }
  const interfaces = buildLiveInterfaces(draft.parameters);
  const computed = {
    face12HoleCount: interfaces.filter((item) => item.type === "rule" && (item.id.startsWith("hole-face1") || item.id.startsWith("hole-face2"))).length,
    face3HoleCount: interfaces.filter((item) => item.type === "rule" && item.id.startsWith("hole-face3")).length,
    face4HoleCount: interfaces.filter((item) => item.type === "rule" && item.id.startsWith("hole-face4")).length,
    developedBlankWidth: Math.round(centerlineLengthMm(draft.parameters) * 10) / 10,
  };
  Object.assign(draft.parameters, computed);
  if (syncExpandedWidth) {
    draft.expandedWidthManual = false;
  }
  if (syncExpandedWidth || !draft.expandedWidthManual && (draft.forming.expandedWidth === undefined || draft.forming.expandedWidth === "" || Number(draft.forming.expandedWidth) !== computed.developedBlankWidth)) {
    draft.forming.expandedWidth = computed.developedBlankWidth;
  }
  Object.entries(computed).forEach(([key, value]) => {
    const field = content.querySelector(`[data-computed-param="${key}"]`);
    if (field) field.value = value;
  });
  const formedLength = content.querySelector('[name="formedLength"]');
  const formedWidth = content.querySelector('[name="formedWidth"]');
  const formedHeight = content.querySelector('[name="formedHeight"]');
  if (formedLength) formedLength.value = draft.parameters.height || "";
  if (formedWidth) formedWidth.value = draft.parameters.sectionWidth || "";
  if (formedHeight) formedHeight.value = draft.parameters.sectionHeight || "";
  const expandedWidth = content.querySelector('[name="expandedWidth"]');
  if (expandedWidth && (syncExpandedWidth || !draft.expandedWidthManual)) expandedWidth.value = draft.forming.expandedWidth || "";
}

function bindModelPreviewEvents() {
  const canvas = content.querySelector("[data-model-canvas]");
  if (!canvas || !state.partDraft) return;
  let dragging = false;
  let lastX = 0;
  let lastY = 0;
  canvas.addEventListener("pointerdown", (event) => {
    dragging = true;
    lastX = event.clientX;
    lastY = event.clientY;
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!dragging) return;
    const preview = state.partDraft.preview ||= {rotateX: 58, rotateZ: -24, scale: 1};
    preview.rotateZ += (event.clientX - lastX) * 0.35;
    preview.rotateX = Math.max(20, Math.min(78, preview.rotateX - (event.clientY - lastY) * 0.25));
    lastX = event.clientX;
    lastY = event.clientY;
    canvas.style.setProperty("--rx", `${preview.rotateX}deg`);
    canvas.style.setProperty("--rz", `${preview.rotateZ}deg`);
  });
  canvas.addEventListener("pointerup", () => {
    dragging = false;
  });
  canvas.addEventListener("wheel", (event) => {
    event.preventDefault();
    const preview = state.partDraft.preview ||= {rotateX: 58, rotateZ: -24, scale: 1};
    preview.scale = Math.max(0.72, Math.min(1.45, preview.scale - event.deltaY * 0.001));
    canvas.style.setProperty("--scale", preview.scale);
  }, {passive: false});
}

function collectPartDesignForm() {
  const draft = state.partDraft;
  const form = $("#partDesignForm");
  if (!draft || !form) return draft;
  const data = Object.fromEntries(new FormData(form));
  const previousExpandedWidth = draft.forming?.expandedWidth;
  if (data.expandedWidth !== undefined && previousExpandedWidth !== undefined && String(data.expandedWidth) !== String(previousExpandedWidth)) {
    draft.expandedWidthManual = true;
  }
  draft.forming = {
    formedLength: ["tpl-002", "tpl-003", "tpl-004"].includes(draft.templateId) ? draft.parameters.length : draft.parameters.height,
    formedWidth: draft.templateId === "tpl-003" ? draft.parameters.flangeWidth : draft.templateId === "tpl-004" ? draft.parameters.faceA_totalWidth : draft.parameters.sectionWidth,
    formedHeight: draft.templateId === "tpl-004" ? draft.parameters.faceB_width : draft.parameters.sectionHeight,
    expandedWidth: data.expandedWidth,
    color: data.color,
    powderFaces: data.powderFaces,
  };
  draft.parameters = {
    ...draft.parameters,
  };
  const parameterDefinitions = draft.templateId === "tpl-002"
    ? RECTANGULAR_TUBE_PARAMETER_DEFS
    : draft.templateId === "tpl-003"
      ? C_SHAPED_BRACE_PARAMETER_DEFS
      : draft.templateId === "tpl-004"
        ? BEAM_HOOK_PARAMETER_DEFS
      : OMEGA_PARAMETER_DEFS;
  parameterDefinitions.forEach(([key, , type]) => {
    const value = data[`param_${key}`];
    if (value === undefined || type === "computed" || type === "readonly") return;
    draft.parameters[key] = type === "enum" ? value : Number(value || 0);
  });
  if (draft.templateId === "tpl-003") draft.parameters = computeCShapedBraceParameters(draft.parameters);
  if (draft.templateId === "tpl-004") draft.parameters = computeBeamHookParameters(draft.parameters);
  draft.forming.formedLength = ["tpl-002", "tpl-003", "tpl-004"].includes(draft.templateId) ? draft.parameters.length : draft.parameters.height;
  draft.forming.formedWidth = draft.templateId === "tpl-003" ? draft.parameters.flangeWidth : draft.templateId === "tpl-004" ? draft.parameters.faceA_totalWidth : draft.parameters.sectionWidth;
  draft.forming.formedHeight = draft.templateId === "tpl-004" ? draft.parameters.faceB_width : draft.parameters.sectionHeight;
  if (draft.templateId === "tpl-003") draft.forming.expandedWidth = draft.parameters.developedLength;
  if (draft.templateId === "tpl-004") draft.forming.expandedWidth = draft.parameters.developedBlankWidth;
  draft.processing = [];
  for (let index = 0; index < 20; index += 1) {
    if (data[`process${index}`]) {
      draft.processing.push(data[`process${index}`]);
    }
  }
  const hardwareItems = [];
  for (let index = 0; index < 20; index += 1) {
    if (data[`hardwareMaterialId${index}`]) {
      hardwareItems.push({materialId: data[`hardwareMaterialId${index}`], quantity: Number(data[`hardwareQuantity${index}`] || 0)});
    }
  }
  draft.hardware = {hasHardware: data.hasHardware, items: data.hasHardware === "是" ? hardwareItems : []};
  draft.other = {welded: data.welded, status: data.status, version: data.version, remark: data.remark};
  draft.attachments = {drawing: data.drawingAttachment, model: data.modelAttachment};
  return draft;
}

function validatePartDesignParameters(params) {
  if (state.partDraft?.templateId === "tpl-002") {
    const length = paramNumber(params, "length", 0);
    const stockLength = paramNumber(params, "stockLength", 0);
    const sectionHeight = paramNumber(params, "sectionHeight", 0);
    const sectionWidth = paramNumber(params, "sectionWidth", 0);
    const wallThickness = paramNumber(params, "wallThickness", 0);
    if (length <= 0) return "参数校验失败：梁长度必须大于 0。";
    if (length > stockLength) return `参数校验失败：梁长度 ${length} mm 不能超过原料长度 ${stockLength} mm。`;
    if (wallThickness <= 0 || sectionHeight <= 2 * wallThickness || sectionWidth <= 2 * wallThickness) {
      return "参数校验失败：矩管壁厚或截面尺寸无效。";
    }
    return "";
  }
  if (state.partDraft?.templateId === "tpl-003") {
    const length = paramNumber(params, "length", 0);
    const sectionHeight = paramNumber(params, "sectionHeight", 0);
    const flangeWidth = paramNumber(params, "flangeWidth", 0);
    const lipHeight = paramNumber(params, "lipHeight", 0);
    const holeDiameter = paramNumber(params, "holeDiameter", 0);
    const holeEdgeDistance = paramNumber(params, "holeEdgeDistance", 0);
    const developedLength = paramNumber(params, "developedLength", 0);
    const materialStripWidth = paramNumber(params, "materialStripWidth", 0);
    if (length < 800) return "参数校验失败：C型斜撑长度不能小于 800 mm。";
    if (sectionHeight < 30 || sectionHeight > 120) return "参数校验失败：截面外高必须在 30~120 mm 范围内。";
    if (flangeWidth < 15 || flangeWidth > 80) return "参数校验失败：翼缘外宽必须在 15~80 mm 范围内。";
    if (lipHeight < 0 || lipHeight > 20) return "参数校验失败：卷边高度必须在 0~20 mm 范围内。";
    if (holeDiameter < 5 || holeDiameter >= params.innerHeight) return "参数校验失败：安装孔直径无效。";
    if (holeEdgeDistance < holeDiameter / 2 || params.holePitch <= holeDiameter) return "参数校验失败：安装孔端距或孔中心距无效。";
    if (developedLength > materialStripWidth) {
      return `参数校验失败：截面展开长度 ${developedLength} mm 超过带钢宽度 ${materialStripWidth} mm。`;
    }
    return "";
  }
  if (state.partDraft?.templateId === "tpl-004") {
    const length = paramNumber(params, "length", 0);
    const stockLength = paramNumber(params, "stockLength", 0);
    const thickness = paramNumber(params, "thickness", 0);
    const faceA = paramNumber(params, "faceA_totalWidth", 0);
    const faceB = paramNumber(params, "faceB_width", 0);
    const radius = paramNumber(params, "endOuterCornerRadius", 0);
    const hookCount = Math.max(0, Math.floor(paramNumber(params, "hookHoleCount", 0)));
    const hookFirst = paramNumber(params, "hookHoleFirstOffset", 0);
    const hookPitch = paramNumber(params, "hookHolePitch", 0);
    const hookHeight = paramNumber(params, "hookHoleHeight", 0);
    const hookWidth = paramNumber(params, "hookHoleWidth", 0);
    const hookEdge = paramNumber(params, "hookHoleEdgeOffset", 0);
    const roundCount = paramNumber(params, "roundHoleCount_B", 0);
    const oblongCount = paramNumber(params, "oblongHoleCount_B", 0);
    const bFirst = paramNumber(params, "firstHoleOffset", 0);
    const bPitch = paramNumber(params, "holePitch", 0);
    const bEnd = paramNumber(params, "endOffset", 0);
    if (length <= 0) return "参数校验失败：柱抓长度必须大于 0。";
    if (stockLength > 0 && length > stockLength) return `参数校验失败：柱抓长度 ${length} mm 不能超过原料长度 ${stockLength} mm。`;
    if (thickness <= 0 || faceA <= thickness || faceB <= thickness) return "参数校验失败：柱抓板厚或折弯面宽度无效。";
    if (radius < 0 || radius > Math.min(length, faceA, faceB) / 2) return "参数校验失败：端部外轮廓圆角半径无效。";
    if (hookCount > 0 && (hookFirst <= 0 || hookPitch <= 0 || hookHeight <= 0 || hookWidth <= 0)) return "参数校验失败：挂钩孔数量、位置、孔距或尺寸无效。";
    if (hookCount > 0 && hookFirst + (hookCount - 1) * hookPitch + hookHeight / 2 > length) return "参数校验失败：挂钩孔排布超出柱抓长度。";
    if (hookCount > 0 && (hookEdge - hookWidth / 2 < 0 || hookEdge + hookWidth / 2 > faceA)) return "参数校验失败：挂钩孔边距使孔超出 A 面宽度。";
    if (params.faceB_holeMode === "none" && (roundCount > 0 || oblongCount > 0)) return "参数校验失败：B面开孔数量大于 0 时，B面开孔模式不能为不开孔。";
    if (params.faceB_holeMode === "round_only" && oblongCount > 0) return "参数校验失败：仅圆孔模式下不能设置 B面长圆孔。";
    if (params.faceB_holeMode !== "none" && (bFirst <= 0 || bPitch <= 0 || bEnd < 0)) return "参数校验失败：B面孔首孔位置、孔距或尾端预留无效。";
    if (params.faceB_holeMode !== "none" && Math.max(roundCount, oblongCount) > 0 && bFirst + (Math.max(roundCount, oblongCount) - 1) * bPitch > length - bEnd) return "参数校验失败：B面孔排布超出柱抓长度。";
    return "";
  }
  const sectionWidth = paramNumber(params, "sectionWidth", 70);
  const face3Width = paramNumber(params, "face3Width", 35);
  const face4Width = paramNumber(params, "face4Width", 15);
  if (face3Width + face4Width >= sectionWidth) {
    return `参数校验失败：面3宽度与面4宽度之和需小于截面总宽。当前 ${face3Width} + ${face4Width} >= ${sectionWidth}。`;
  }
  return "";
}

async function savePartDesign(publish, actionLabel = "") {
  const draft = collectPartDesignForm();
  if (!draft) return;
  const validationMessage = validatePartDesignParameters(draft.parameters);
  if (validationMessage) {
    showPartValidationDialog(validationMessage);
    return;
  }
  const action = actionLabel || (publish ? "发布" : "临时保存");
  renderPartDesignPage(`${action}中，正在生成 GLB 模型和实例 JSON...`);
  try {
    const saved = await request("/api/parts/design-assets", {
      method: "POST",
      body: JSON.stringify(buildPartDesignSavePayload(draft, publish, await readAttachmentPayloads())),
    });
    draft.assets = saved.drawings || saved.meta?.assets || {};
    state.partDraft = draft;
    state.bootstrap = await request("/api/bootstrap");
    draft.id = saved.id;
    draft.originalCode = saved.code;
    draft.currentRevision = Number(saved.currentRevision || saved.meta?.revision || draft.currentRevision || 1);
    draft.versionCount = Number(saved.versionCount || draft.currentRevision);
    state.cache.parts = null;
    renderPartDesignPage(`${action}成功，已创建实例版本 R${draft.currentRevision}，模型与 JSON 资产已按版本保存。`);
  } catch (error) {
    showPartValidationDialog(`${action}失败：${error.message}`);
  }
}

function buildPartDesignSavePayload(draft, publish, attachments = {}) {
  return {
    id: draft.id,
    originalCode: draft.originalCode,
    code: draft.code,
    name: draft.name,
    category: draft.category,
    subCategory: draft.subCategory,
    sectionShape: draft.sectionShape,
    templateId: draft.templateId,
    materialId: draft.material.id,
    forming: draft.forming,
    parameters: {
      ...draft.parameters,
      developedBlankWidth: numericOr(draft.forming.expandedWidth, draft.parameters.developedBlankWidth || 0),
    },
    processing: {items: draft.processing, process: draft.processing.join(" → ")},
    hardware: {
      ...draft.hardware,
      name: draft.hardware.hasHardware === "是" ? `${draft.hardware.items.length}项五金` : "否",
      quantity: draft.hardware.items.reduce((sum, item) => sum + Number(item.quantity || 0), 0),
    },
    other: draft.other,
    attachments,
    publish,
  };
}

async function copyPartItem(source) {
  try {
    const draft = await draftFromExistingPart(source);
    delete draft.id;
    delete draft.originalCode;
    draft.code = nextCopiedPartCode(source.code);
    draft.other = {...draft.other, status: "设计中"};
    draft.assets = {};
    const validationMessage = validatePartDesignParameters(draft.parameters);
    if (validationMessage) {
      showPartValidationDialog(validationMessage);
      return;
    }
    const saved = await request("/api/parts/design-assets", {
      method: "POST",
      body: JSON.stringify(buildPartDesignSavePayload(draft, false, {})),
    });
    state.selected.parts.clear();
    state.selected.parts.add(saved.id);
    state.page.parts.status = "设计中";
    state.page.parts.page = 1;
    state.bootstrap = await request("/api/bootstrap");
    await renderLibrary(partConfig);
  } catch (error) {
    showPartValidationDialog(`复制新增失败：${error.message}`);
  }
}

function nextCopiedPartCode(code) {
  const base = `${code || "PART"}-COPY`;
  return `${base}-${String(Date.now()).slice(-6)}`;
}

function readFileAsDataURL(file) {
  return new Promise((resolve, reject) => {
    if (!file) return resolve(null);
    const reader = new FileReader();
    reader.onload = () => resolve({name: file.name, type: file.type, content: reader.result});
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

async function readAttachmentPayloads() {
  const form = $("#partDesignForm");
  const drawing = await readFileAsDataURL(form?.elements?.drawingAttachment?.files?.[0]);
  const model = await readFileAsDataURL(form?.elements?.modelAttachment?.files?.[0]);
  return {drawing, model};
}

async function initOmegaThreePreview() {
  const host = content.querySelector("[data-three-model]");
  if (!host || !state.partDraft) return;
  if (typeof host.__previewCleanup === "function") host.__previewCleanup();
  host.innerHTML = "";
  try {
    const THREE = await import("/vendor/three/three.module.js");
    if (!host.isConnected) return;
    const preview = state.partDraft.preview ||= {viewMode: "overall", showAxes: true, zoom: 1, rotateX: 0, rotateY: 0, panX: 0, panY: 0, interactionMode: "rotate"};
    if (Math.abs(Number(preview.rotateX || 0)) > Math.PI * 2) preview.rotateX = 0;
    if (Math.abs(Number(preview.rotateY || 0)) > Math.PI * 2) preview.rotateY = 0;
    const width = host.clientWidth || 420;
    const height = host.clientHeight || 470;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf6fafc);
    const camera = new THREE.PerspectiveCamera(40, width / height, 0.01, 100);
    camera.position.set(1.25, 3.4, 1.8);
    camera.lookAt(0, 0, 0);
    const renderer = new THREE.WebGLRenderer({antialias: true});
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    host.appendChild(renderer.domElement);
    scene.add(new THREE.AmbientLight(0xffffff, 1.15));
    scene.add(new THREE.HemisphereLight(0xffffff, 0x8aa1ad, 1.35));
    const light = new THREE.DirectionalLight(0xffffff, 2.8);
    light.position.set(2.5, 4, 2);
    scene.add(light);
    const fillLight = new THREE.DirectionalLight(0xffffff, 0.8);
    fillLight.position.set(-2, 1.5, -2);
    scene.add(fillLight);
    const params = state.partDraft.parameters;
    const model = new THREE.Group();
    scene.add(model);
    const viewMode = preview.viewMode || "overall";
    const isRectangularTube = state.partDraft.templateId === "tpl-002";
    const isCShapedBrace = state.partDraft.templateId === "tpl-003";
    const isBeamHook = state.partDraft.templateId === "tpl-004";
    const isHorizontalMember = isRectangularTube || isCShapedBrace || isBeamHook;
    const modelLength = isRectangularTube
      ? buildRectangularTubeModel(THREE, model, params, viewMode === "section")
      : isCShapedBrace
        ? buildCShapedBraceModel(THREE, model, params, viewMode === "section")
        : isBeamHook
          ? buildBeamHookModel(THREE, model, params, viewMode === "section")
        : buildOmegaWallModel(THREE, model, params, viewMode === "section");
    if (!isRectangularTube && !isCShapedBrace && !isBeamHook) addHolePreviewMarkers(THREE, model, params, modelLength);
    const gridSize = isHorizontalMember ? Math.max(1.8, modelLength * 1.2) : 1.8;
    const grid = new THREE.GridHelper(gridSize, 18, 0xb7c7cf, 0xdbe6eb);
    grid.position.y = isHorizontalMember ? -paramNumber(params, "sectionHeight", 40) / 2000 : -modelLength / 2;
    scene.add(grid);
    if (preview.showAxes !== false) {
      const sectionAxes = isHorizontalMember && viewMode === "section";
      const axesLength = sectionAxes ? 0.055 : 0.28;
      const labelOffset = sectionAxes ? 0.07 : 0.31;
      const labelSize = sectionAxes ? 0.025 : 0.06;
      const axes = new THREE.AxesHelper(axesLength);
      const axesPosition = isHorizontalMember
        ? [-modelLength / 2, grid.position.y + 0.01, 0]
        : [-0.24, -modelLength / 2 + 0.03, -0.16];
      axes.position.set(...axesPosition);
      model.add(axes);
      model.add(makeTextSprite(THREE, "X", "#dc2626", [axesPosition[0] + labelOffset, axesPosition[1], axesPosition[2]], labelSize));
      model.add(makeTextSprite(THREE, "Y", "#2563eb", [axesPosition[0], axesPosition[1], axesPosition[2] - labelOffset], labelSize));
      model.add(makeTextSprite(THREE, "Z", "#16a34a", [axesPosition[0], axesPosition[1] + labelOffset, axesPosition[2]], labelSize));
    }
    let rotX = Number(preview.rotateX || 0);
    let rotY = Number(preview.rotateY || 0);
    let panX = Number(preview.panX || 0);
    let panY = Number(preview.panY || 0);
    model.position.set(panX, panY, 0);
    fitCameraToObject(THREE, camera, model, 1.18 / (preview.zoom || 1));
    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    const renderScene = () => {
      model.rotation.set(rotX, rotY, 0);
      model.position.set(panX, panY, 0);
      renderer.render(scene, camera);
    };
    host.onpointerdown = (event) => {
      dragging = true;
      lastX = event.clientX;
      lastY = event.clientY;
      host.setPointerCapture(event.pointerId);
    };
    host.onpointermove = (event) => {
      if (!dragging) return;
      const dx = event.clientX - lastX;
      const dy = event.clientY - lastY;
      if (preview.interactionMode === "pan" || event.shiftKey || event.button === 1) {
        const panFactor = 0.0016 / Math.max(preview.zoom || 1, 0.25);
        panX += dx * panFactor;
        panY -= dy * panFactor;
        preview.panX = panX;
        preview.panY = panY;
      } else {
        rotY += dx * 0.01;
        rotX += dy * 0.01;
        preview.rotateX = rotX;
        preview.rotateY = rotY;
      }
      lastX = event.clientX;
      lastY = event.clientY;
      renderScene();
    };
    host.onpointerup = () => {
      dragging = false;
    };
    host.onwheel = (event) => {
      event.preventDefault();
      preview.zoom = Math.max(0.25, Math.min(8, (preview.zoom || 1) - event.deltaY * 0.003));
      fitCameraToObject(THREE, camera, model, 1.18 / preview.zoom);
      renderScene();
    };
    host.oncontextmenu = (event) => event.preventDefault();
    const onResize = () => {
      if (!host.isConnected) return;
      const nextWidth = host.clientWidth || width;
      const nextHeight = host.clientHeight || height;
      camera.aspect = nextWidth / nextHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(nextWidth, nextHeight);
      fitCameraToObject(THREE, camera, model, 1.18 / (preview.zoom || 1));
      renderScene();
    };
    window.addEventListener("resize", onResize);
    host.__previewCleanup = () => {
      window.removeEventListener("resize", onResize);
      renderer.dispose();
    };
    renderScene();
  } catch (error) {
    host.innerHTML = `<div class="model-fallback">三维预览加载失败：${html(error.message)}</div>`;
  }
}

function buildRectangularTubeModel(THREE, group, params, sectionView = false) {
  const actualLength = Math.max(0.1, paramNumber(params, "length", 3000) / 1000);
  const length = sectionView ? Math.min(actualLength, 0.16) : actualLength;
  const sectionWidth = Math.max(0.002, paramNumber(params, "sectionWidth", 25) / 1000);
  const sectionHeight = Math.max(0.002, paramNumber(params, "sectionHeight", 40) / 1000);
  const thickness = Math.min(
    Math.max(0.0003, paramNumber(params, "wallThickness", 1.5) / 1000),
    Math.min(sectionWidth, sectionHeight) / 2 - 0.0001,
  );
  const innerWidth = Math.max(sectionWidth - 2 * thickness, 0.0002);
  const innerHeight = Math.max(sectionHeight - 2 * thickness, 0.0002);
  const outerRadius = clampNumber(
    paramNumber(params, "outerRadius", thickness * 2000) / 1000,
    0,
    Math.min(sectionWidth, sectionHeight) / 2,
  );
  const innerRadius = clampNumber(
    paramNumber(params, "innerRadius", Math.max(outerRadius - thickness, 0) * 1000) / 1000,
    0,
    Math.min(innerWidth, innerHeight) / 2,
  );
  const material = new THREE.MeshStandardMaterial({color: 0x1769aa, metalness: 0.46, roughness: 0.3});
  const edgeMaterial = new THREE.LineBasicMaterial({color: 0x15384d});

  const section = roundedRectanglePath(THREE, sectionWidth, sectionHeight, outerRadius, false, true);
  section.holes.push(roundedRectanglePath(THREE, innerWidth, innerHeight, innerRadius, true));
  const geometry = new THREE.ExtrudeGeometry(section, {
    depth: length,
    bevelEnabled: false,
    curveSegments: 16,
    steps: 1,
  });
  geometry.rotateY(Math.PI / 2);
  geometry.translate(-length / 2, 0, 0);
  geometry.computeVertexNormals();

  const mesh = new THREE.Mesh(geometry, material);
  group.add(mesh);
  const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 20), edgeMaterial);
  group.add(edges);
  return length;
}

function buildCShapedBraceModel(THREE, group, params, sectionView = false) {
  const actualLength = Math.max(0.1, paramNumber(params, "length", 3000) / 1000);
  const length = sectionView ? Math.min(actualLength, 0.16) : actualLength;
  const sectionHeight = paramNumber(params, "sectionHeight", 40);
  const flangeWidth = paramNumber(params, "flangeWidth", 30);
  const lipHeight = Math.max(paramNumber(params, "lipHeight", 5), 0);
  const thicknessMm = Math.max(paramNumber(params, "wallThickness", numericOr(state.partDraft?.material?.thickness, 1.5)), 0.3);
  const neutralRadius = Math.max(paramNumber(params, "neutralBendRadius", thicknessMm * 1.5), 0);
  const halfHeight = sectionHeight / 2;
  const halfThickness = thicknessMm / 2;
  const webY = flangeWidth - halfThickness;
  const openY = halfThickness;
  const topZ = halfHeight - halfThickness;
  const bottomZ = -halfHeight + halfThickness;
  const points = lipHeight > 0
    ? [
        [openY, topZ - lipHeight],
        [openY, topZ],
        [webY, topZ],
        [webY, bottomZ],
        [openY, bottomZ],
        [openY, bottomZ + lipHeight],
      ]
    : [[openY, topZ], [webY, topZ], [webY, bottomZ], [openY, bottomZ]];
  const centerline = roundedCenterline(points, neutralRadius, 10).map(([y, z]) => [y / 1000, z / 1000]);
  const material = new THREE.MeshStandardMaterial({color: 0x1769aa, metalness: 0.46, roughness: 0.32});
  const edgeMaterial = new THREE.LineBasicMaterial({color: 0x15384d});
  const thickness = thicknessMm / 1000;
  for (let index = 0; index < centerline.length - 1; index += 1) {
    const start = centerline[index];
    const end = centerline[index + 1];
    const dy = end[0] - start[0];
    const dz = end[1] - start[1];
    const segmentLength = Math.hypot(dy, dz);
    if (segmentLength <= 1e-7) continue;
    const geometry = new THREE.BoxGeometry(length, segmentLength, thickness);
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(0, (start[1] + end[1]) / 2, (start[0] + end[0]) / 2);
    mesh.rotation.x = Math.atan2(dy, dz);
    group.add(mesh);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry), edgeMaterial);
    edges.position.copy(mesh.position);
    edges.rotation.copy(mesh.rotation);
    group.add(edges);
  }
  const holeMaterial = new THREE.MeshBasicMaterial({color: 0xf8fafc, side: THREE.DoubleSide});
  const holeRadius = paramNumber(params, "holeDiameter", 12) / 2000;
  const edgeDistance = paramNumber(params, "holeEdgeDistance", 20) / 1000;
  const webSurface = webY / 1000 + thickness / 2 + 0.0002;
  [edgeDistance - actualLength / 2, actualLength / 2 - edgeDistance].forEach((x) => {
    if (sectionView && Math.abs(x) > length / 2) return;
    const marker = new THREE.Mesh(new THREE.CircleGeometry(holeRadius, 32), holeMaterial);
    marker.position.set(x, 0, webSurface);
    group.add(marker);
  });
  return length;
}

function buildBeamHookModel(THREE, group, params, sectionView = false) {
  const actualLength = Math.max(0.06, paramNumber(params, "length", 120) / 1000);
  const length = sectionView ? Math.min(actualLength, 0.16) : actualLength;
  const thickness = Math.max(paramNumber(params, "thickness", numericOr(state.partDraft?.material?.thickness, 3)) / 1000, 0.0008);
  const faceA = Math.max(paramNumber(params, "faceA_totalWidth", 30) / 1000, thickness * 2);
  const faceB = Math.max(paramNumber(params, "faceB_width", 55) / 1000, thickness * 2);
  const radius = Math.max(paramNumber(params, "endOuterCornerRadius", thickness * 1000) / 1000, 0);
  const material = new THREE.MeshStandardMaterial({color: 0x1769aa, metalness: 0.46, roughness: 0.32});
  const edgeMaterial = new THREE.LineBasicMaterial({color: 0x15384d});
  const addPlate = (geometry, position) => {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(...position);
    group.add(mesh);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 20), edgeMaterial);
    edges.position.copy(mesh.position);
    group.add(edges);
  };
  const faceAGeometry = new THREE.BoxGeometry(length, faceA, thickness);
  const faceBGeometry = new THREE.BoxGeometry(length, thickness, faceB);
  addPlate(faceAGeometry, [0, faceA / 2, thickness / 2]);
  addPlate(faceBGeometry, [0, thickness / 2, faceB / 2]);
  if (radius > 0.0001) {
    const capMaterial = new THREE.MeshBasicMaterial({color: 0xf6fafc, transparent: true, opacity: 0.92, side: THREE.DoubleSide});
    for (const x of [-length / 2, length / 2]) {
      const marker = new THREE.Mesh(new THREE.CircleGeometry(radius, 24), capMaterial);
      marker.position.set(x + (x < 0 ? -0.00035 : 0.00035), faceA - radius, thickness + 0.0005);
      marker.rotation.y = Math.PI / 2;
      group.add(marker);
    }
  }
  const holeMaterial = new THREE.MeshBasicMaterial({color: 0xf8fafc, side: THREE.DoubleSide});
  const hookWidth = paramNumber(params, "hookHoleWidth", 15) / 1000;
  const hookHeight = paramNumber(params, "hookHoleHeight", 20) / 1000;
  const hookY = paramNumber(params, "hookHoleEdgeOffset", 12) / 1000;
  const hookCount = Math.max(0, Math.floor(paramNumber(params, "hookHoleCount", 2)));
  const hookFirst = paramNumber(params, "hookHoleFirstOffset", 35) / 1000;
  const hookPitch = paramNumber(params, "hookHolePitch", 50) / 1000;
  for (let index = 0; index < hookCount; index += 1) {
    const x = hookFirst + index * hookPitch;
    if (x > actualLength || (sectionView && x > length)) continue;
    const shape = new THREE.Shape();
    shape.moveTo(-hookHeight / 2, -hookWidth / 2);
    shape.lineTo(hookHeight / 2, -hookWidth / 2);
    shape.lineTo(hookHeight / 2, hookWidth / 2);
    shape.lineTo(-hookHeight / 2, hookWidth / 2);
    shape.closePath();
    const marker = new THREE.Mesh(new THREE.ShapeGeometry(shape), holeMaterial);
    marker.position.set(x - actualLength / 2, hookY, thickness + 0.0006);
    group.add(marker);
  }
  const aRoundCount = Math.max(0, Math.floor(paramNumber(params, "roundHoleCount_A", 1)));
  const aRoundRadius = paramNumber(params, "roundHoleDiameter_A", 11) / 2000;
  const aRoundFirst = paramNumber(params, "roundHoleBottomDist_A", 60) / 1000;
  for (let index = 0; index < aRoundCount; index += 1) {
    const x = aRoundFirst + index * hookPitch;
    if (x > actualLength || (sectionView && x > length)) continue;
    const marker = new THREE.Mesh(new THREE.CircleGeometry(aRoundRadius, 32), holeMaterial);
    marker.position.set(x - actualLength / 2, paramNumber(params, "faceA_netWidth", 27) / 2000, thickness + 0.0007);
    group.add(marker);
  }
  const bMode = params.faceB_holeMode || "none";
  const roundCount = Math.max(0, Math.floor(paramNumber(params, "roundHoleCount_B", 0)));
  const oblongCount = Math.max(0, Math.floor(paramNumber(params, "oblongHoleCount_B", 0)));
  const pitch = paramNumber(params, "holePitch", 50) / 1000;
  const first = paramNumber(params, "firstHoleOffset", 50) / 1000;
  const bZ = faceB / 2;
  if (bMode !== "none") {
    for (let index = 0; index < roundCount; index += 1) {
      const x = first + index * pitch;
      if (x > actualLength || (sectionView && x > length)) continue;
      const marker = new THREE.Mesh(new THREE.CircleGeometry(paramNumber(params, "roundHoleDiameter_B", 11) / 2000, 32), holeMaterial);
      marker.position.set(x - actualLength / 2, thickness + 0.0006, bZ);
      marker.rotation.x = Math.PI / 2;
      group.add(marker);
    }
  }
  if (bMode === "round_plus_oblong") {
    for (let index = 0; index < oblongCount; index += 1) {
      const x = first + index * pitch;
      if (x > actualLength || (sectionView && x > length)) continue;
      const oblongWidth = paramNumber(params, "oblongHoleWidth_B", 9) / 1000;
      const shape = roundedRectanglePath(THREE, paramNumber(params, "oblongHoleLength_B", 25) / 1000, oblongWidth, oblongWidth / 2, false, true);
      const marker = new THREE.Mesh(new THREE.ShapeGeometry(shape), holeMaterial);
      marker.position.set(x - actualLength / 2, thickness + 0.0007, bZ);
      marker.rotation.x = Math.PI / 2;
      group.add(marker);
    }
  }
  return length;
}

function roundedRectanglePath(THREE, width, height, radius, clockwise = false, asShape = false) {
  const path = asShape ? new THREE.Shape() : new THREE.Path();
  const halfWidth = width / 2;
  const halfHeight = height / 2;
  const r = clampNumber(radius, 0, Math.min(halfWidth, halfHeight));
  if (!clockwise) {
    path.moveTo(-halfWidth + r, -halfHeight);
    path.lineTo(halfWidth - r, -halfHeight);
    path.quadraticCurveTo(halfWidth, -halfHeight, halfWidth, -halfHeight + r);
    path.lineTo(halfWidth, halfHeight - r);
    path.quadraticCurveTo(halfWidth, halfHeight, halfWidth - r, halfHeight);
    path.lineTo(-halfWidth + r, halfHeight);
    path.quadraticCurveTo(-halfWidth, halfHeight, -halfWidth, halfHeight - r);
    path.lineTo(-halfWidth, -halfHeight + r);
    path.quadraticCurveTo(-halfWidth, -halfHeight, -halfWidth + r, -halfHeight);
  } else {
    path.moveTo(-halfWidth + r, -halfHeight);
    path.quadraticCurveTo(-halfWidth, -halfHeight, -halfWidth, -halfHeight + r);
    path.lineTo(-halfWidth, halfHeight - r);
    path.quadraticCurveTo(-halfWidth, halfHeight, -halfWidth + r, halfHeight);
    path.lineTo(halfWidth - r, halfHeight);
    path.quadraticCurveTo(halfWidth, halfHeight, halfWidth, halfHeight - r);
    path.lineTo(halfWidth, -halfHeight + r);
    path.quadraticCurveTo(halfWidth, -halfHeight, halfWidth - r, -halfHeight);
    path.lineTo(-halfWidth + r, -halfHeight);
  }
  path.closePath();
  return path;
}

function buildOmegaWallModel(THREE, group, params, sectionView = false) {
  const actualLength = Math.max(0.1, paramNumber(params, "height", 3000) / 1000);
  const length = sectionView ? Math.min(actualLength, 0.16) : actualLength;
  const thickness = Math.max(paramNumber(params, "thickness", numericOr(state.partDraft?.material?.thickness, 2)) / 1000, 0.0006);
  const material = new THREE.MeshStandardMaterial({color: 0x1769aa, metalness: 0.46, roughness: 0.32});
  const edgeMaterial = new THREE.LineBasicMaterial({color: 0x15384d});
  const points = omegaCenterline(params);
  for (let index = 0; index < points.length - 1; index += 1) {
    const start = points[index];
    const end = points[index + 1];
    const dx = end[0] - start[0];
    const dz = end[1] - start[1];
    const segmentLength = Math.hypot(dx, dz);
    if (segmentLength <= 0.0001) continue;
    const geometry = new THREE.BoxGeometry(segmentLength, length, thickness);
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set((start[0] + end[0]) / 2, 0, (start[1] + end[1]) / 2);
    mesh.rotation.y = -Math.atan2(dz, dx);
    group.add(mesh);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry), edgeMaterial);
    edges.position.copy(mesh.position);
    edges.rotation.copy(mesh.rotation);
    group.add(edges);
  }
  return length;
}

function omegaCenterline(params) {
  const sectionHeight = paramNumber(params, "sectionHeight", 100);
  const sectionWidth = paramNumber(params, "sectionWidth", 70);
  const thickness = Math.max(paramNumber(params, "thickness", numericOr(state.partDraft?.material?.thickness, 2)), 0.8);
  const openingWidth = paramNumber(params, "openingWidth", 50);
  const lip = Math.max(paramNumber(params, "face5LipWidth", 5), 0);
  const face3Width = Math.max(paramNumber(params, "face3Width", 35), 0);
  const face4Width = Math.max(paramNumber(params, "face4Width", 15), 0);
  const halfH = sectionHeight / 2;
  const halfW = sectionWidth / 2;
  const halfOpen = openingWidth / 2;
  const yOpen = -halfW + thickness / 2;
  const yRight = halfW - thickness / 2;
  const xTop = halfH - thickness / 2;
  const xBottom = -halfH + thickness / 2;
  const xLipTop = Math.min(xTop, halfOpen + lip);
  const xLipBottom = Math.max(xBottom, -halfOpen - lip);
  const yReturn = yOpen + face4Width;
  const ySlopeEnd = clampNumber(yRight - face3Width, yReturn, yRight - 1);
  const bendLead = Math.min(8, Math.max(0, yRight - ySlopeEnd - 0.5));
  const base = [];
  if (lip > 0.0001) base.push([xLipTop, yOpen]);
  base.push(
    [halfOpen, yOpen],
    [halfOpen, yReturn],
    [xTop, ySlopeEnd + bendLead],
    [xTop, yRight],
    [xBottom, yRight],
    [xBottom, ySlopeEnd + bendLead],
    [-halfOpen, yReturn],
    [-halfOpen, yOpen],
  );
  if (lip > 0.0001) base.push([xLipBottom, yOpen]);
  const rounded = roundedCenterline(base, paramNumber(params, "neutralBendRadius", 2));
  const upperMain = [10, yRight];
  const upperRecess = [5, yRight - 7];
  const lowerRecess = [-5, yRight - 7];
  const lowerMain = [-10, yRight];
  const webbed = [];
  let inserted = false;
  for (const point of rounded) {
    if (!inserted && point[0] <= upperMain[0] && Math.abs(point[1] - yRight) < 1e-6) {
      const last = webbed[webbed.length - 1];
      if (!last || last[0] !== upperMain[0] || last[1] !== upperMain[1]) webbed.push(upperMain);
      webbed.push(...cubicCurve(upperMain, [6.5, yRight], [8.5, yRight - 7], upperRecess));
      webbed.push(lowerRecess);
      webbed.push(...cubicCurve(lowerRecess, [-8.5, yRight - 7], [-6.5, yRight], lowerMain));
      inserted = true;
      continue;
    }
    if (inserted && upperMain[0] >= point[0] && point[0] >= lowerMain[0] && Math.abs(point[1] - yRight) < 1e-6) continue;
    webbed.push(point);
  }
  return (inserted ? webbed : rounded).map(([x, y]) => [x / 1000, -y / 1000]);
}

function addHolePreviewMarkers(THREE, group, params, modelLength) {
  const interfaces = buildLiveInterfaces(params);
  interfaces.filter((point) => point.type === "rule" && point.position.z <= modelLength * 1000).forEach((point) => {
    const [baseX, baseY, baseZ] = glbPositionFromLocalMm(point.position, modelLength);
    const normal = [point.normal.x, point.normal.z, -point.normal.y];
    const surfaceOffset = paramNumber(params, "thickness", numericOr(state.partDraft?.material?.thickness, 2)) / 2000 + 0.00025;
    const marker = holeMeshForPoint(THREE, point, params);
    marker.position.set(
      baseX + normal[0] * surfaceOffset,
      baseY + normal[1] * surfaceOffset,
      baseZ + normal[2] * surfaceOffset,
    );
    if (Math.abs(normal[0]) > 0.5) {
      marker.rotation.y = normal[0] > 0 ? Math.PI / 2 : -Math.PI / 2;
    } else {
      marker.rotation.y = normal[2] > 0 ? 0 : Math.PI;
    }
    group.add(marker);
  });
}

function holeMeshForPoint(THREE, point, params) {
  const material = new THREE.MeshBasicMaterial({color: 0xf8fafc, side: THREE.DoubleSide});
  if (point.featureType === "diamondHole") {
    const middleWidth = paramNumber(params, "diamondHoleMiddleWidth", 12) / 1000;
    const endWidth = paramNumber(params, "diamondHoleEndWidth", 8) / 1000;
    const height = paramNumber(params, "diamondHoleHeight", 20) / 1000;
    const shape = new THREE.Shape([
      new THREE.Vector2(-endWidth / 2, -height / 2),
      new THREE.Vector2(endWidth / 2, -height / 2),
      new THREE.Vector2(middleWidth / 2, 0),
      new THREE.Vector2(endWidth / 2, height / 2),
      new THREE.Vector2(-endWidth / 2, height / 2),
      new THREE.Vector2(-middleWidth / 2, 0),
    ]);
    return new THREE.Mesh(new THREE.ShapeGeometry(shape), material);
  }
  if (point.featureType === "trapezoidHole") {
    const top = paramNumber(params, "trapezoidHoleTopWidth", 12) / 1000;
    const bottom = paramNumber(params, "trapezoidHoleBottomWidth", 10) / 1000;
    const height = paramNumber(params, "trapezoidHoleHeight", 14) / 1000;
    const straight = clampNumber(paramNumber(params, "trapezoidHoleStraightHeight", 0) / 1000, 0, height / 2);
    const points = straight <= 1e-9
      ? [[-bottom / 2, -height / 2], [bottom / 2, -height / 2], [top / 2, height / 2], [-top / 2, height / 2]]
      : [
          [-bottom / 2, -height / 2 + straight],
          [-bottom / 2, -height / 2],
          [bottom / 2, -height / 2],
          [bottom / 2, -height / 2 + straight],
          [top / 2, height / 2 - straight],
          [top / 2, height / 2],
          [-top / 2, height / 2],
          [-top / 2, height / 2 - straight],
        ];
    const shape = new THREE.Shape(points.map(([x, y]) => new THREE.Vector2(x, y)));
    return new THREE.Mesh(new THREE.ShapeGeometry(shape), material);
  }
  return new THREE.Mesh(new THREE.CircleGeometry(paramNumber(params, "roundHoleDiameter", 11) / 2000, 24), material);
}

function clampNumber(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

function roundedCenterline(points, radius, samples = 8) {
  if (points.length < 3 || radius <= 0) return points;
  const rounded = [points[0]];
  for (let index = 1; index < points.length - 1; index += 1) {
    const previous = points[index - 1];
    const point = points[index];
    const next = points[index + 1];
    const inVector = [point[0] - previous[0], point[1] - previous[1]];
    const outVector = [next[0] - point[0], next[1] - point[1]];
    const inLength = Math.hypot(inVector[0], inVector[1]);
    const outLength = Math.hypot(outVector[0], outVector[1]);
    const trim = Math.min(radius, inLength * 0.4, outLength * 0.4);
    if (trim <= 0) {
      rounded.push(point);
      continue;
    }
    const inUnit = [inVector[0] / inLength, inVector[1] / inLength];
    const outUnit = [outVector[0] / outLength, outVector[1] / outLength];
    const start = [point[0] - inUnit[0] * trim, point[1] - inUnit[1] * trim];
    const end = [point[0] + outUnit[0] * trim, point[1] + outUnit[1] * trim];
    rounded.push(start);
    for (let sample = 1; sample < samples; sample += 1) {
      const t = sample / samples;
      const inverse = 1 - t;
      rounded.push([
        inverse * inverse * start[0] + 2 * inverse * t * point[0] + t * t * end[0],
        inverse * inverse * start[1] + 2 * inverse * t * point[1] + t * t * end[1],
      ]);
    }
    rounded.push(end);
  }
  rounded.push(points[points.length - 1]);
  return rounded;
}

function cubicCurve(start, controlA, controlB, end, samples = 14) {
  const points = [];
  for (let sample = 1; sample <= samples; sample += 1) {
    const t = sample / samples;
    const inverse = 1 - t;
    points.push([
      inverse ** 3 * start[0] + 3 * inverse * inverse * t * controlA[0] + 3 * inverse * t * t * controlB[0] + t ** 3 * end[0],
      inverse ** 3 * start[1] + 3 * inverse * inverse * t * controlA[1] + 3 * inverse * t * t * controlB[1] + t ** 3 * end[1],
    ]);
  }
  return points;
}

function centerlineLengthMm(params) {
  const points = omegaCenterline(params);
  let length = 0;
  for (let index = 0; index < points.length - 1; index += 1) {
    length += Math.hypot(points[index + 1][0] - points[index][0], points[index + 1][1] - points[index][1]) * 1000;
  }
  return length;
}

function glbPositionFromLocalMm(position, modelLength) {
  return [position.x / 1000, position.z / 1000 - modelLength / 2, -position.y / 1000];
}

function holePositions(first, pitch, height, topReserve = 0, holeHeight = 0) {
  if (pitch <= 0) return [];
  const positions = [];
  const limit = height - Math.max(topReserve, holeHeight / 2);
  for (let value = first; value <= limit + 1e-9; value += pitch) positions.push(value);
  return positions;
}

function buildLiveInterfaces(params) {
  const height = paramNumber(params, "height", 3000);
  const sectionHeight = paramNumber(params, "sectionHeight", 100);
  const sectionWidth = paramNumber(params, "sectionWidth", 70);
  const thickness = paramNumber(params, "thickness", numericOr(state.partDraft?.material?.thickness, 1));
  const pitch = paramNumber(params, "holePitch", 75);
  const topReserve = paramNumber(params, "topReserve", 0);
  const yRight = sectionWidth / 2 - thickness / 2;
  const yOpen = -sectionWidth / 2 + thickness / 2;
  const xTop = sectionHeight / 2 - thickness / 2;
  const xBottom = -sectionHeight / 2 + thickness / 2;
  const point = (id, type, featureType, position, normal, compatibleWith, drivenBy) => ({
    id,
    type,
    featureType,
    position: {x: position[0], y: position[1], z: position[2]},
    normal: {x: normal[0], y: normal[1], z: normal[2]},
    compatibleWith,
    drivenBy,
  });
  const interfaces = [
    point("fixed-bottom-end", "fixed", "endFace", [0, 0, 0], [0, 0, -1], ["base-plate", "foot-plate"], "interfaceRules.bottom-connection"),
    point("fixed-top-end", "fixed", "endFace", [0, 0, height], [0, 0, 1], ["extension-piece", "top-brace", "cap"], "interfaceRules.top-connection"),
    point("fixed-right-web-mounting-plane", "fixed", "mountingPlane", [0, yRight, height / 2], [0, 1, 0], ["beam-hook", "front-accessory"], "interfaceRules.face12-main-mounting"),
    point("fixed-upper-face3-datum", "fixed", "datumPlane", [xTop, 0, height / 2], [1, 0, 0], ["side-brace", "depth-member"], "interfaceRules.face3-side-connection"),
    point("fixed-lower-face3-datum", "fixed", "datumPlane", [xBottom, 0, height / 2], [-1, 0, 0], ["side-brace", "depth-member"], "interfaceRules.face3-side-connection"),
    point("fixed-opening-datum", "fixed", "datumPlane", [0, yOpen, height / 2], [0, -1, 0], ["inner-accessory", "auxiliary-connector"], "interfaceRules.face4-opening-side-connection"),
  ];
  const addSequence = (face, holes, compatibleWith) => holes.forEach((hole, index) => {
    interfaces.push(point(
      `hole-${face}-${String(index + 1).padStart(3, "0")}`,
      "rule",
      `${hole.holeType}Hole`,
      hole.position,
      hole.normal,
      compatibleWith,
      hole.drivenBy,
    ));
  });
  const face12Mode = params.face12HoleMode;
  const first12 = paramNumber(params, "face12FirstHoleOffset", 20.5);
  const roundHeight = paramNumber(params, "roundHoleDiameter", 11);
  const diamondHeight = paramNumber(params, "diamondHoleHeight", 20);
  for (const [face, x] of [["face1", paramNumber(params, "face12HoleCenterSpacing", 60) / 2], ["face2", -paramNumber(params, "face12HoleCenterSpacing", 60) / 2]]) {
    const holes = [];
    if (face12Mode === "all_diamond") {
      holePositions(first12, pitch, height, topReserve, diamondHeight).forEach((z) => holes.push({holeType: "diamond", position: [x, yRight, z], normal: [0, 1, 0], drivenBy: "holeRules.face1Face2"}));
    } else {
      holePositions(first12, pitch, height, topReserve, roundHeight).forEach((z) => holes.push({holeType: "round", position: [x, yRight, z], normal: [0, 1, 0], drivenBy: "holeRules.face1Face2.round"}));
      holePositions(first12 + pitch / 2, pitch, height, topReserve, diamondHeight).forEach((z) => holes.push({holeType: "diamond", position: [x, yRight, z], normal: [0, 1, 0], drivenBy: "holeRules.face1Face2.diamond"}));
      holes.sort((a, b) => a.position[2] - b.position[2]);
    }
    addSequence(face, holes, ["beam-hook", "load-bearing-connector", "front-accessory"]);
  }
  if (params.face3HoleMode !== "none") {
    const alternating = params.face3HoleMode !== "all_round";
    const first = paramNumber(params, "face3FirstHoleOffset", 35);
    const trapezoidHeight = paramNumber(params, "trapezoidHoleHeight", 14);
    const y = yRight - paramNumber(params, "face3HoleEdgeOffset", 17.5);
    for (const [face, x, normal] of [["face3_top", xTop, [1, 0, 0]], ["face3_bottom", xBottom, [-1, 0, 0]]]) {
      const holes = alternating
        ? [
            ...holePositions(first, pitch, height, topReserve, trapezoidHeight).map((z) => ({holeType: "trapezoid", position: [x, y, z], normal, drivenBy: "holeRules.face3"})),
            ...holePositions(first + pitch / 2, pitch, height, topReserve, roundHeight).map((z) => ({holeType: "round", position: [x, y, z], normal, drivenBy: "holeRules.face3"})),
          ].sort((a, b) => a.position[2] - b.position[2])
        : holePositions(first, pitch, height, topReserve, roundHeight).map((z) => ({holeType: "round", position: [x, y, z], normal, drivenBy: "holeRules.face3"}));
      addSequence(face, holes, ["side-brace", "cross-brace", "depth-member"]);
    }
  }
  if (params.face4HoleMode !== "none") {
    const centers = holePositions(paramNumber(params, "face4FirstHoleOffset", 18), pitch, height, topReserve, roundHeight);
    const y = yOpen + paramNumber(params, "face4HoleOpeningOffset", 7.5);
    for (const [face, x, normal] of [["face4_top", paramNumber(params, "openingWidth", 50) / 2, [1, 0, 0]], ["face4_bottom", -paramNumber(params, "openingWidth", 50) / 2, [-1, 0, 0]]]) {
      addSequence(face, centers.map((z) => ({holeType: "round", position: [x, y, z], normal, drivenBy: "holeRules.face4"})), ["auxiliary-connector", "inner-accessory"]);
    }
  }
  return interfaces;
}

function fitCameraToObject(THREE, camera, object, margin = 1.18) {
  const box = new THREE.Box3().setFromObject(object);
  if (box.isEmpty()) return;
  const sphere = new THREE.Sphere();
  box.getBoundingSphere(sphere);
  const center = sphere.center;
  const distance = Math.max(0.5, (sphere.radius * margin) / Math.sin((camera.fov * Math.PI) / 360));
  const direction = new THREE.Vector3(1.25, 3.4, 1.8).normalize();
  camera.position.copy(center).add(direction.multiplyScalar(distance));
  camera.near = Math.max(0.01, distance / 100);
  camera.far = Math.max(100, distance * 100);
  camera.lookAt(center);
  camera.updateProjectionMatrix();
}

function makeTextSprite(THREE, label, color, position, size = 0.06) {
  const canvas = document.createElement("canvas");
  canvas.width = 96;
  canvas.height = 96;
  const context = canvas.getContext("2d");
  context.fillStyle = color;
  context.beginPath();
  context.arc(48, 48, 30, 0, Math.PI * 2);
  context.fill();
  context.fillStyle = "#fff";
  context.font = "bold 38px Arial";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillText(label, 48, 50);
  const texture = new THREE.CanvasTexture(canvas);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({map: texture, transparent: true}));
  sprite.position.set(position[0], position[1], position[2]);
  sprite.scale.set(size, size, size);
  return sprite;
}

function newComponentTemplateDeveloperDraft() {
  return {
    code: `CTPL-DEV-${String(Date.now()).slice(-6)}`,
    name: "新组件模板",
    componentType: "开发中组件",
    status: "设计中",
    prompt: "",
    parameters: [
      {key: "height", label: "组件高度", type: "number", unit: "mm", defaultValue: 3000, min: 0, max: "", userVisible: true},
      {key: "width", label: "组件宽度", type: "number", unit: "mm", defaultValue: 900, min: 0, max: "", userVisible: true},
    ],
    partSlots: [],
    rules: [],
    constraints: [],
    outputs: ["componentInstanceJson", "assemblyPreview"],
    developerNotes: "",
  };
}

async function openComponentTemplateDeveloper(template = null) {
  const source = template?.template || {};
  state.componentTemplateDeveloperDraft = template
    ? {
        ...newComponentTemplateDeveloperDraft(),
        id: template.id,
        code: template.code,
        name: template.name,
        componentType: template.component_type,
        status: template.status,
        prompt: source.developerPrompt || source.prompt || "",
        parameters: source.parameters || [],
        partSlots: source.partSlots || source.slots || [],
        rules: source.rules || [],
        constraints: source.constraints || [],
        outputs: source.outputs || ["componentInstanceJson", "assemblyPreview"],
        developerNotes: source.developerNotes || "",
      }
    : newComponentTemplateDeveloperDraft();
  state.view = "componentTemplateDeveloper";
  await renderComponentTemplateDeveloper();
}

async function loadComponentTemplateDeveloperData() {
  const [parts, templates, examples] = await Promise.all([
    request("/api/component-template-parts"),
    request("/api/component-templates?pageSize=50"),
    request("/api/component-template-developer/examples"),
  ]);
  state.cache.componentTemplateParts = parts.items || [];
  state.cache.componentTemplates = templates.items || [];
  state.cache.componentTemplateDeveloperExamples = examples.items || [];
}

function componentTemplateDeveloperSchema(draft = state.componentTemplateDeveloperDraft) {
  return {
    schemaVersion: "0.2.0",
    templateId: draft.code,
    templateName: draft.name,
    componentType: draft.componentType,
    status: draft.status,
    developerPrompt: draft.prompt || "",
    parameters: draft.parameters || [],
    partSlots: draft.partSlots || [],
    rules: draft.rules || [],
    constraints: draft.constraints || [],
    outputs: draft.outputs || [],
    developerNotes: draft.developerNotes || "",
  };
}

async function renderComponentTemplateDeveloper(message = "") {
  if (!state.componentTemplateDeveloperDraft) state.componentTemplateDeveloperDraft = newComponentTemplateDeveloperDraft();
  if (!state.cache.componentTemplateParts || !state.cache.componentTemplates || !state.cache.componentTemplateDeveloperExamples) {
    await loadComponentTemplateDeveloperData();
  }
  updateChrome();
  const draft = state.componentTemplateDeveloperDraft;
  const examples = state.cache.componentTemplateDeveloperExamples || [];
  const templateJson = JSON.stringify(componentTemplateDeveloperSchema(draft), null, 2);
  content.innerHTML = `
    <section class="ct-dev-page">
      <header class="component-template-head">
        <div>
          <p>COMPONENT TEMPLATE DEVELOPER</p>
          <h2>组件模板开发器</h2>
        </div>
        <div class="component-template-actions">
          <button class="ghost" data-ctd-back type="button">返回组件库</button>
          <button class="ghost" data-ctd-new type="button">新建</button>
          <button class="ghost" data-ctd-export type="button">导出开发文件</button>
          <button class="primary" data-ctd-save type="button">保存模板</button>
        </div>
      </header>
      ${message ? `<div class="part-save-message">${html(message)}</div>` : ""}
      <section class="ct-dev-meta">
        ${inputField("模板编号", "ctdCode", draft.code)}
        ${inputField("模板名称", "ctdName", draft.name)}
        ${inputField("组件类型", "ctdType", draft.componentType)}
        ${selectField("状态", "ctdStatus", ["设计中", "审核中", "已发布", "已归档"], draft.status)}
      </section>
      <section class="ct-dev-layout">
        <aside class="ct-dev-pane">
          <div class="ct-panel-head"><strong>自然语言草案</strong></div>
          <textarea data-ctd-prompt placeholder="描述组件组成、参数、阵列和约束">${html(draft.prompt || "")}</textarea>
          <div class="ct-dev-actions-row">
            <button class="primary" data-ctd-parse type="button">生成草案</button>
            <button class="ghost" data-ctd-clear-prompt type="button">清空</button>
          </div>
          <div class="ct-dev-examples">
            <div class="ct-panel-head"><strong>示例</strong><span>${examples.length}</span></div>
            ${examples.map((item) => `<button type="button" data-ctd-example="${html(item.id)}"><strong>${html(item.name)}</strong><span>${html(item.description)}</span></button>`).join("")}
          </div>
          <div class="ct-dev-saved">
            <div class="ct-panel-head"><strong>已保存模板</strong><span>${state.cache.componentTemplates.length}</span></div>
            ${state.cache.componentTemplates.map((item) => `<button type="button" data-ctd-open="${item.id}"><strong>${html(item.name)}</strong><span>${html(item.code)}</span></button>`).join("") || `<p class="ct-empty">暂无模板</p>`}
          </div>
        </aside>
        <main class="ct-dev-main">
          <section class="ct-dev-section">
            <div class="ct-panel-head"><strong>用户参数</strong><button type="button" data-ctd-add-param>添加参数</button></div>
            <div class="ct-dev-table ctd-param-table">
              <div class="ct-dev-row head"><span>键</span><span>名称</span><span>类型</span><span>默认值</span><span>单位</span><span>范围</span><span></span></div>
              ${(draft.parameters || []).map((item, index) => componentTemplateDeveloperParamRow(item, index)).join("") || `<p class="ct-empty">暂无参数</p>`}
            </div>
          </section>
          <section class="ct-dev-section">
            <div class="ct-panel-head"><strong>零部件槽位</strong><button type="button" data-ctd-add-slot>添加槽位</button></div>
            <div class="ct-dev-table ctd-slot-table">
              <div class="ct-dev-row head"><span>槽位</span><span>零部件模板/实例</span><span>数量</span><span>驱动参数</span><span>定位</span><span></span></div>
              ${(draft.partSlots || []).map((item, index) => componentTemplateDeveloperSlotRow(item, index)).join("") || `<p class="ct-empty">暂无槽位</p>`}
            </div>
          </section>
          <section class="ct-dev-section">
            <div class="ct-panel-head"><strong>规则与约束</strong><button type="button" data-ctd-add-rule>添加规则</button></div>
            <div class="ct-dev-table ctd-rule-table">
              <div class="ct-dev-row head"><span>类型</span><span>目标</span><span>表达式/说明</span><span>启用</span><span></span></div>
              ${(draft.rules || []).map((item, index) => componentTemplateDeveloperRuleRow(item, index)).join("") || `<p class="ct-empty">暂无规则</p>`}
            </div>
          </section>
        </main>
        <aside class="ct-dev-pane">
          <div class="ct-panel-head"><strong>模板 JSON</strong><span>${draft.partSlots.length} 槽位</span></div>
          <textarea class="ct-dev-json" data-ctd-json>${html(templateJson)}</textarea>
          <div class="ct-dev-actions-row">
            <button class="ghost" data-ctd-apply-json type="button">应用 JSON</button>
            <button class="ghost" data-ctd-copy-json type="button">复制</button>
          </div>
          <label class="ct-dev-notes"><span>开发备注</span><textarea data-ctd-notes>${html(draft.developerNotes || "")}</textarea></label>
        </aside>
      </section>
    </section>`;
  bindComponentTemplateDeveloperEvents();
}

function componentTemplateDeveloperParamRow(item, index) {
  return `
    <div class="ct-dev-row" data-ctd-param-row="${index}">
      <input name="key" value="${html(item.key)}" />
      <input name="label" value="${html(item.label || item.name)}" />
      <select name="type">${optionList(["number", "integer", "boolean", "enum", "string"], item.type || "number")}</select>
      <input name="defaultValue" value="${html(item.defaultValue ?? "")}" />
      <input name="unit" value="${html(item.unit || "mm")}" />
      <input name="range" value="${html([item.min, item.max].filter((value) => value !== undefined && value !== "").join(".."))}" />
      <button class="danger" type="button" data-ctd-remove-param="${index}">删除</button>
    </div>`;
}

function componentTemplateDeveloperSlotRow(item, index) {
  const partOptions = (state.cache.componentTemplateParts || []).map((part) => {
    const value = `part:${part.code}`;
    const label = `${part.code} · ${part.name}`;
    return `<option value="${html(value)}" ${item.partCode === part.code ? "selected" : ""}>${html(label)}</option>`;
  }).join("");
  const templateOptions = Object.entries(TEMPLATE_UI_CONFIG).map(([id, config]) => {
    const value = `template:${id}`;
    return `<option value="${html(value)}" ${item.partTemplateId === id ? "selected" : ""}>${html(id)} · ${html(config.defaultName)}</option>`;
  }).join("");
  const selectedRef = item.partTemplateId ? `template:${item.partTemplateId}` : item.partCode ? `part:${item.partCode}` : "";
  return `
    <div class="ct-dev-row" data-ctd-slot-row="${index}">
      <input name="slotName" value="${html(item.slotName || "")}" />
      <select name="partRef" data-selected="${html(selectedRef)}"><option value="">选择引用</option>${templateOptions}${partOptions}</select>
      <input name="quantity" value="${html(item.quantity || 1)}" />
      <input name="drivenParams" value="${html(jsonInline(item.drivenParams || {}))}" placeholder="height:height,length:width" />
      <input name="transform" value="${html(jsonInline(item.transform || {position: [0, 0, 0], rotation: [0, 0, 0]}))}" />
      <button class="danger" type="button" data-ctd-remove-slot="${index}">删除</button>
    </div>`;
}

function componentTemplateDeveloperRuleRow(item, index) {
  return `
    <div class="ct-dev-row" data-ctd-rule-row="${index}">
      <select name="type">${optionList(["formula", "array", "mate", "distance", "visibility", "validation"], item.type || "formula")}</select>
      <input name="target" value="${html(item.target || "")}" />
      <input name="expression" value="${html(item.expression || item.description || "")}" />
      <label class="ct-dev-inline-check"><input name="enabled" type="checkbox" ${item.enabled === false ? "" : "checked"}><span>启用</span></label>
      <button class="danger" type="button" data-ctd-remove-rule="${index}">删除</button>
    </div>`;
}

function jsonInline(value) {
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

function parseLooseMap(value) {
  const textValue = String(value || "").trim();
  if (!textValue) return {};
  try {
    return JSON.parse(textValue);
  } catch {
    return Object.fromEntries(textValue.split(",").map((part) => part.trim()).filter(Boolean).map((part) => {
      const [key, ...rest] = part.split(":");
      return [key.trim(), rest.join(":").trim()];
    }).filter(([key]) => key));
  }
}

function collectComponentTemplateDeveloperForm() {
  const draft = state.componentTemplateDeveloperDraft;
  if (!draft) return null;
  draft.code = content.querySelector('[name="ctdCode"]')?.value.trim() || draft.code;
  draft.name = content.querySelector('[name="ctdName"]')?.value.trim() || draft.name;
  draft.componentType = content.querySelector('[name="ctdType"]')?.value.trim() || draft.componentType;
  draft.status = content.querySelector('[name="ctdStatus"]')?.value || draft.status;
  draft.prompt = content.querySelector("[data-ctd-prompt]")?.value || draft.prompt || "";
  draft.developerNotes = content.querySelector("[data-ctd-notes]")?.value || "";
  draft.parameters = [...content.querySelectorAll("[data-ctd-param-row]")].map((row) => {
    const range = row.querySelector('[name="range"]')?.value.split("..") || [];
    return {
      key: row.querySelector('[name="key"]')?.value.trim(),
      label: row.querySelector('[name="label"]')?.value.trim(),
      type: row.querySelector('[name="type"]')?.value || "number",
      defaultValue: coerceTemplateValue(row.querySelector('[name="defaultValue"]')?.value),
      unit: row.querySelector('[name="unit"]')?.value.trim(),
      min: coerceTemplateValue(range[0]),
      max: coerceTemplateValue(range[1]),
      userVisible: true,
    };
  }).filter((item) => item.key);
  draft.partSlots = [...content.querySelectorAll("[data-ctd-slot-row]")].map((row, index) => {
    const ref = row.querySelector('[name="partRef"]')?.value || "";
    const [kind, value] = ref.split(":");
    const part = (state.cache.componentTemplateParts || []).find((entry) => entry.code === value);
    return {
      slotId: `slot-${index + 1}-${slugify(row.querySelector('[name="slotName"]')?.value || value || "part")}`,
      slotName: row.querySelector('[name="slotName"]')?.value.trim() || part?.name || value || `槽位${index + 1}`,
      partTemplateId: kind === "template" ? value : "",
      partCode: kind === "part" ? value : "",
      partName: part?.name || "",
      quantity: row.querySelector('[name="quantity"]')?.value.trim() || "1",
      drivenParams: parseLooseMap(row.querySelector('[name="drivenParams"]')?.value),
      transform: parseLooseMap(row.querySelector('[name="transform"]')?.value),
    };
  });
  draft.rules = [...content.querySelectorAll("[data-ctd-rule-row]")].map((row, index) => ({
    id: `rule-${index + 1}`,
    type: row.querySelector('[name="type"]')?.value || "formula",
    target: row.querySelector('[name="target"]')?.value.trim(),
    expression: row.querySelector('[name="expression"]')?.value.trim(),
    enabled: row.querySelector('[name="enabled"]')?.checked !== false,
  })).filter((item) => item.target || item.expression);
  return draft;
}

function coerceTemplateValue(value) {
  if (value === undefined || value === null || value === "") return "";
  const numeric = Number(value);
  return Number.isFinite(numeric) && String(value).trim() !== "" ? numeric : value;
}

function slugify(value) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9\u4e00-\u9fa5]+/g, "-").replace(/^-|-$/g, "") || "slot";
}

function applyComponentTemplatePromptDraft() {
  const draft = collectComponentTemplateDeveloperForm();
  const prompt = draft.prompt || "";
  if (!prompt.trim()) return;
  const hasBrace = /斜撑|支撑/.test(prompt);
  const beamCountMatch = prompt.match(/(\d+)\s*根[^，。；]*?(矩管梁|横梁|梁)/);
  const heightMatch = prompt.match(/高度\s*(?:为|=|：|:)?\s*(\d+(?:\.\d+)?)/);
  const widthMatch = prompt.match(/宽度|中心距|跨度/);
  if (!draft.parameters.some((item) => item.key === "height")) draft.parameters.push({key: "height", label: "组件高度", type: "number", unit: "mm", defaultValue: heightMatch ? Number(heightMatch[1]) : 3000, min: 0, max: "", userVisible: true});
  if (widthMatch && !draft.parameters.some((item) => item.key === "width")) draft.parameters.push({key: "width", label: "组件宽度", type: "number", unit: "mm", defaultValue: 900, min: 0, max: "", userVisible: true});
  if (beamCountMatch && !draft.parameters.some((item) => item.key === "beamCount")) draft.parameters.push({key: "beamCount", label: "横梁数量", type: "integer", unit: "件", defaultValue: Number(beamCountMatch[1]), min: 0, max: "", userVisible: true});
  draft.partSlots = [];
  if (/Ω|omega|立柱/i.test(prompt)) {
    draft.partSlots.push({slotId: "slot-left-column", slotName: "左立柱", partTemplateId: "tpl-001", quantity: 1, drivenParams: {height: "height"}, transform: {position: [0, 0, 0], rotation: [0, 0, 0]}});
    draft.partSlots.push({slotId: "slot-right-column", slotName: "右立柱", partTemplateId: "tpl-001", quantity: 1, drivenParams: {height: "height"}, transform: {position: ["width", 0, 0], rotation: [0, 0, 0]}});
  }
  if (/矩管梁|横梁|梁/.test(prompt)) {
    draft.partSlots.push({slotId: "slot-beam-array", slotName: "矩管梁阵列", partTemplateId: "tpl-002", quantity: "beamCount or 1", drivenParams: {length: "width"}, transform: {position: [0, 0, "height / (beamCount + 1)"], rotation: [0, 0, 0]}});
  }
  if (hasBrace) {
    draft.partSlots.push({slotId: "slot-brace", slotName: "C型斜撑", partTemplateId: "tpl-003", quantity: 1, drivenParams: {length: "sqrt(width * width + height * height)"}, transform: {position: [0, 0, 0], rotation: [0, 0, "atan(height / width)"]}});
  }
  draft.rules = [
    {id: "rule-width", type: "formula", target: "rightColumn.transform.position.x", expression: "width", enabled: true},
    {id: "rule-beam-spacing", type: "array", target: "beamArray.transform.position.z", expression: "height / (beamCount + 1)", enabled: true},
  ];
  if (hasBrace) draft.rules.push({id: "rule-brace-length", type: "formula", target: "brace.length", expression: "sqrt(width * width + height * height)", enabled: true});
}

function bindComponentTemplateDeveloperEvents() {
  content.querySelector("[data-ctd-back]")?.addEventListener("click", () => {
    state.componentTemplateDeveloperDraft = null;
    state.view = "components";
    render();
  });
  content.querySelector("[data-ctd-new]")?.addEventListener("click", async () => {
    state.componentTemplateDeveloperDraft = newComponentTemplateDeveloperDraft();
    await renderComponentTemplateDeveloper();
  });
  content.querySelector("[data-ctd-clear-prompt]")?.addEventListener("click", async () => {
    state.componentTemplateDeveloperDraft.prompt = "";
    await renderComponentTemplateDeveloper();
  });
  content.querySelector("[data-ctd-parse]")?.addEventListener("click", async () => {
    applyComponentTemplatePromptDraft();
    await renderComponentTemplateDeveloper("已根据自然语言生成模板草案，可继续调整参数、槽位和规则。");
  });
  content.querySelector("[data-ctd-add-param]")?.addEventListener("click", async () => {
    collectComponentTemplateDeveloperForm();
    state.componentTemplateDeveloperDraft.parameters.push({key: `param${state.componentTemplateDeveloperDraft.parameters.length + 1}`, label: "新参数", type: "number", unit: "mm", defaultValue: 0, min: "", max: "", userVisible: true});
    await renderComponentTemplateDeveloper();
  });
  content.querySelector("[data-ctd-add-slot]")?.addEventListener("click", async () => {
    collectComponentTemplateDeveloperForm();
    state.componentTemplateDeveloperDraft.partSlots.push({slotId: `slot-${Date.now()}`, slotName: "新槽位", partTemplateId: "tpl-001", quantity: 1, drivenParams: {}, transform: {position: [0, 0, 0], rotation: [0, 0, 0]}});
    await renderComponentTemplateDeveloper();
  });
  content.querySelector("[data-ctd-add-rule]")?.addEventListener("click", async () => {
    collectComponentTemplateDeveloperForm();
    state.componentTemplateDeveloperDraft.rules.push({id: `rule-${Date.now()}`, type: "formula", target: "", expression: "", enabled: true});
    await renderComponentTemplateDeveloper();
  });
  content.querySelectorAll("[data-ctd-remove-param]").forEach((button) => button.addEventListener("click", async () => {
    collectComponentTemplateDeveloperForm();
    state.componentTemplateDeveloperDraft.parameters.splice(Number(button.dataset.ctdRemoveParam), 1);
    await renderComponentTemplateDeveloper();
  }));
  content.querySelectorAll("[data-ctd-remove-slot]").forEach((button) => button.addEventListener("click", async () => {
    collectComponentTemplateDeveloperForm();
    state.componentTemplateDeveloperDraft.partSlots.splice(Number(button.dataset.ctdRemoveSlot), 1);
    await renderComponentTemplateDeveloper();
  }));
  content.querySelectorAll("[data-ctd-remove-rule]").forEach((button) => button.addEventListener("click", async () => {
    collectComponentTemplateDeveloperForm();
    state.componentTemplateDeveloperDraft.rules.splice(Number(button.dataset.ctdRemoveRule), 1);
    await renderComponentTemplateDeveloper();
  }));
  content.querySelectorAll("[data-ctd-example]").forEach((button) => button.addEventListener("click", async () => {
    const item = (state.cache.componentTemplateDeveloperExamples || []).find((entry) => entry.id === button.dataset.ctdExample);
    if (!item) return;
    collectComponentTemplateDeveloperForm();
    state.componentTemplateDeveloperDraft.name = item.name;
    state.componentTemplateDeveloperDraft.componentType = item.name;
    state.componentTemplateDeveloperDraft.prompt = item.prompt;
    applyComponentTemplatePromptDraft();
    await renderComponentTemplateDeveloper("已载入示例草案。");
  }));
  content.querySelectorAll("[data-ctd-open]").forEach((button) => button.addEventListener("click", async () => {
    const item = state.cache.componentTemplates.find((entry) => String(entry.id) === button.dataset.ctdOpen);
    if (item) await openComponentTemplateDeveloper(item);
  }));
  content.querySelector("[data-ctd-apply-json]")?.addEventListener("click", async () => {
    try {
      const parsed = JSON.parse(content.querySelector("[data-ctd-json]")?.value || "{}");
      state.componentTemplateDeveloperDraft = {
        ...newComponentTemplateDeveloperDraft(),
        code: parsed.templateId || parsed.code || state.componentTemplateDeveloperDraft.code,
        name: parsed.templateName || parsed.name || state.componentTemplateDeveloperDraft.name,
        componentType: parsed.componentType || state.componentTemplateDeveloperDraft.componentType,
        status: parsed.status || "设计中",
        prompt: parsed.developerPrompt || "",
        parameters: parsed.parameters || [],
        partSlots: parsed.partSlots || [],
        rules: parsed.rules || [],
        constraints: parsed.constraints || [],
        outputs: parsed.outputs || [],
        developerNotes: parsed.developerNotes || "",
      };
      await renderComponentTemplateDeveloper("JSON 已应用。");
    } catch (error) {
      showValidationModal(`JSON 格式错误：${error.message}`);
    }
  });
  content.querySelector("[data-ctd-copy-json]")?.addEventListener("click", async () => {
    await navigator.clipboard?.writeText(content.querySelector("[data-ctd-json]")?.value || "");
  });
  content.querySelector("[data-ctd-save]")?.addEventListener("click", saveComponentTemplateDeveloper);
  content.querySelector("[data-ctd-export]")?.addEventListener("click", exportComponentTemplateDeveloper);
  content.querySelectorAll('.ctd-slot-table select[name="partRef"]').forEach((select) => {
    if (select.dataset.selected) select.value = select.dataset.selected;
  });
}

async function saveComponentTemplateDeveloper() {
  const draft = collectComponentTemplateDeveloperForm();
  if (!draft?.code || !draft?.name) return showValidationModal("模板编号和模板名称不能为空。");
  const payload = {
    code: draft.code,
    name: draft.name,
    component_type: draft.componentType,
    status: draft.status,
    template_json: componentTemplateDeveloperSchema(draft),
  };
  try {
    const saved = await request(`/api/component-templates${draft.id ? `/${draft.id}` : ""}`, {
      method: draft.id ? "PUT" : "POST",
      body: JSON.stringify(payload),
    });
    state.componentTemplateDeveloperDraft.id = saved.id;
    state.cache.componentTemplates = (await request("/api/component-templates?pageSize=50")).items || [];
    await renderComponentTemplateDeveloper("组件模板已保存到模板库。");
  } catch (error) {
    showValidationModal(`保存失败：${error.message}`);
  }
}

async function exportComponentTemplateDeveloper() {
  const draft = collectComponentTemplateDeveloperForm();
  if (!draft?.code || !draft?.name) return showValidationModal("模板编号和模板名称不能为空。");
  try {
    const result = await request("/api/component-template-developer/export", {
      method: "POST",
      body: JSON.stringify({code: draft.code, template: componentTemplateDeveloperSchema(draft)}),
    });
    await renderComponentTemplateDeveloper(`开发文件已导出：${result.path}`);
  } catch (error) {
    showValidationModal(`导出失败：${error.message}`);
  }
}

function newComponentTemplateDraft() {
  return {
    code: `CTPL-${String(Date.now()).slice(-6)}`,
    name: "新组件模板",
    componentType: "自定义组件",
    status: "设计中",
    version: "V1.0",
    parameters: [],
    slots: [],
    constraints: [],
    interfaces: [],
  };
}

async function openComponentTemplateDesigner(template = null) {
  const templateData = template?.template || {};
  state.componentTemplateDraft = template
    ? {
        ...templateData,
        id: template.id,
        code: template.code,
        name: template.name,
        componentType: template.component_type,
        status: template.status,
        slots: templateData.partSlots || templateData.slots || [],
        parameters: templateData.parameters || [],
        constraints: templateData.constraints || [],
        interfaces: templateData.interfaces || [],
      }
    : newComponentTemplateDraft();
  state.componentTemplateSelection = state.componentTemplateDraft.slots?.[0]?.slotId || "";
  state.view = "componentTemplateDesign";
  await renderComponentTemplateDesigner();
}

async function loadComponentTemplateDesignerData() {
  const [parts, templates] = await Promise.all([
    request("/api/component-template-parts"),
    request("/api/component-templates?pageSize=50"),
  ]);
  state.cache.componentTemplateParts = parts.items || [];
  state.cache.componentTemplates = templates.items || [];
}

async function renderComponentTemplateDesigner(message = "") {
  state.componentTemplateEditor?.dispose?.();
  state.componentTemplateEditor = null;
  if (!state.componentTemplateDraft) state.componentTemplateDraft = newComponentTemplateDraft();
  if (!state.cache.componentTemplateParts || !state.cache.componentTemplates) {
    await loadComponentTemplateDesignerData();
  }
  updateChrome();
  const draft = state.componentTemplateDraft;
  const selected = draft.slots.find((slot) => slot.slotId === state.componentTemplateSelection);
  const query = state.page.componentTemplatePartQuery || "";
  const parts = (state.cache.componentTemplateParts || []).filter((part) => {
    const haystack = `${part.code} ${part.name} ${part.category} ${part.sub_category}`.toLowerCase();
    return haystack.includes(query.toLowerCase());
  });
  content.innerHTML = `
    <section class="component-template-page">
      <header class="component-template-head">
        <div>
          <p>COMPONENT TEMPLATE DESIGN</p>
          <h2>组件模板设计器</h2>
        </div>
        <div class="component-template-actions">
          <button class="ghost" data-ct-back type="button">返回组件库</button>
          <button class="ghost" data-ct-new type="button">新建</button>
          <button class="primary" data-ct-save type="button">保存模板</button>
        </div>
      </header>
      ${message ? `<div class="part-save-message">${html(message)}</div>` : ""}
      <section class="component-template-meta">
        ${inputField("模板编号", "ctCode", draft.code)}
        ${inputField("模板名称", "ctName", draft.name)}
        ${inputField("组件类型", "ctType", draft.componentType)}
        ${selectField("状态", "ctStatus", ["设计中", "审核中", "已发布", "已归档"], draft.status)}
      </section>
      <section class="component-template-workspace">
        <aside class="component-template-parts">
          <div class="ct-panel-head"><strong>零部件库</strong><span>${parts.length} 项</span></div>
          <label class="ct-search"><input data-ct-part-search value="${html(query)}" placeholder="搜索编号 / 名称 / 分类" /></label>
          <div class="ct-part-list">
            ${parts.map((part) => `
              <article>
                <div><strong>${html(part.name)}</strong><span>${html(part.code)}</span><small>${html(part.category)} / ${html(part.sub_category)}</small></div>
                <button type="button" data-ct-add-part="${part.id}" title="添加零部件">+</button>
              </article>`).join("") || `<p class="ct-empty">没有匹配的零部件</p>`}
          </div>
          <div class="ct-saved-templates">
            <div class="ct-panel-head"><strong>已保存模板</strong><span>${state.cache.componentTemplates.length}</span></div>
            ${state.cache.componentTemplates.map((item) => `<button type="button" data-ct-open="${item.id}"><strong>${html(item.name)}</strong><span>${html(item.code)}</span></button>`).join("") || `<p class="ct-empty">暂无模板</p>`}
          </div>
        </aside>
        <main class="component-template-stage">
          <div class="ct-stage-toolbar">
            <div class="ct-tool-group">
              <button class="active" type="button" data-ct-mode="translate" title="移动">移动</button>
              <button type="button" data-ct-mode="rotate" title="旋转">旋转</button>
              <button type="button" data-ct-space title="切换世界/局部坐标">世界</button>
              <label>位移吸附<input data-ct-grid-snap type="number" min="0" step="1" value="10"><span>mm</span></label>
              <label>角度吸附<input data-ct-angle-snap type="number" min="0" step="1" value="15"><span>°</span></label>
            </div>
            <div class="ct-tool-group">
              <button type="button" data-ct-undo title="撤销">撤销</button>
              <button type="button" data-ct-redo title="重做">重做</button>
              <button type="button" data-ct-fit>适配</button>
              <button type="button" data-ct-fit-selection>聚焦</button>
              <button type="button" data-ct-axes>坐标轴</button>
              <button type="button" data-ct-interfaces>接口</button>
              <button type="button" data-ct-delete ${selected ? "" : "disabled"}>删除</button>
            </div>
          </div>
          <div class="ct-three-host" data-ct-three></div>
          <div class="ct-structure">
            <div class="ct-panel-head"><strong>模板结构</strong><span>${draft.slots.length} 个槽位</span></div>
            <div class="ct-slot-tabs">
              ${draft.slots.map((slot, index) => `
                <button class="${slot.slotId === state.componentTemplateSelection ? "active" : ""}" type="button" data-ct-select="${slot.slotId}">
                  <span>${index + 1}</span><strong>${html(slot.slotName)}</strong><small>×${slot.quantity}</small>
                </button>`).join("") || `<p class="ct-empty">从左侧添加零部件开始设计</p>`}
            </div>
          </div>
        </main>
        <aside class="component-template-properties">
          <div class="ct-panel-head"><strong>属性与变换</strong></div>
          <div data-ct-properties-body>
            ${selected ? componentTemplateSlotFields(selected) : `<p class="ct-empty">选择一个零部件后编辑属性</p>`}
          </div>
          <section class="ct-mate-panel">
            <div class="ct-panel-head"><strong>装配约束</strong><span>${draft.constraints.length}</span></div>
            <label><span>当前零部件接口</span><select data-ct-source-interface></select></label>
            <label><span>目标零部件</span><select data-ct-target-slot>
              ${draft.slots.filter((slot) => slot.slotId !== state.componentTemplateSelection).map((slot) => `<option value="${slot.slotId}">${html(slot.slotName)}</option>`).join("")}
            </select></label>
            <label><span>目标接口</span><select data-ct-target-interface></select></label>
            <label><span>偏移量 (mm)</span><input data-ct-mate-offset type="number" value="0" step="1"></label>
            <label class="ct-check"><input data-ct-align-normal type="checkbox" checked><span>对齐接口法向</span></label>
            <button class="primary" data-ct-mate type="button" ${selected && draft.slots.length > 1 ? "" : "disabled"}>应用装配约束</button>
            <div class="ct-constraint-list">
              ${(draft.constraints || []).map((item) => `<div><strong>${html(item.type)}</strong><span>${html(item.sourceSlotId)} → ${html(item.targetSlotId)}</span></div>`).join("") || `<p class="ct-empty">尚未建立装配约束</p>`}
            </div>
          </section>
          <div class="ct-json-preview">
            <div class="ct-panel-head"><strong>模板摘要</strong></div>
            <dl>
              <div><dt>槽位</dt><dd>${draft.slots.length}</dd></div>
              <div><dt>零部件实例</dt><dd>${draft.slots.reduce((sum, slot) => sum + Number(slot.quantity || 0), 0)}</dd></div>
              <div><dt>约束</dt><dd>${draft.constraints.length}</dd></div>
            </dl>
          </div>
        </aside>
      </section>
    </section>`;
  bindComponentTemplateDesignerEvents();
  initComponentTemplatePreview();
}

function componentTemplateSlotFields(slot) {
  const transform = slot.transform || {};
  const position = transform.position || [0, 0, 0];
  const rotation = transform.rotation || [0, 0, 0];
  return `
    <div class="ct-property-grid">
      ${inputField("槽位名称", "ctSlotName", slot.slotName)}
      ${inputField("数量", "ctQuantity", slot.quantity, "number")}
      ${inputField("位置 X (mm)", "ctPosX", position[0], "number")}
      ${inputField("位置 Y (mm)", "ctPosY", position[1], "number")}
      ${inputField("位置 Z (mm)", "ctPosZ", position[2], "number")}
      ${inputField("旋转 X (°)", "ctRotX", rotation[0], "number")}
      ${inputField("旋转 Y (°)", "ctRotY", rotation[1], "number")}
      ${inputField("旋转 Z (°)", "ctRotZ", rotation[2], "number")}
      ${inputField("阵列间距 (mm)", "ctSpacing", slot.spacing || 0, "number")}
    </div>
    <div class="ct-part-reference">
      <span>零部件引用</span>
      <strong>${html(slot.partCode)} · ${html(slot.partName)}</strong>
      <small>${html(slot.partCategory)} / ${html(slot.partSubCategory)}</small>
    </div>`;
}

function collectComponentTemplateForm() {
  const draft = state.componentTemplateDraft;
  if (!draft) return null;
  draft.code = content.querySelector('[name="ctCode"]')?.value.trim() || draft.code;
  draft.name = content.querySelector('[name="ctName"]')?.value.trim() || draft.name;
  draft.componentType = content.querySelector('[name="ctType"]')?.value.trim() || draft.componentType;
  draft.status = content.querySelector('[name="ctStatus"]')?.value || draft.status;
  const slot = draft.slots.find((entry) => entry.slotId === state.componentTemplateSelection);
  if (slot) {
    slot.slotName = content.querySelector('[name="ctSlotName"]')?.value.trim() || slot.slotName;
    slot.quantity = Math.max(1, Number(content.querySelector('[name="ctQuantity"]')?.value || 1));
    slot.spacing = Number(content.querySelector('[name="ctSpacing"]')?.value || 0);
    slot.transform = {
      position: ["ctPosX", "ctPosY", "ctPosZ"].map((name) => Number(content.querySelector(`[name="${name}"]`)?.value || 0)),
      rotation: ["ctRotX", "ctRotY", "ctRotZ"].map((name) => Number(content.querySelector(`[name="${name}"]`)?.value || 0)),
    };
  }
  return draft;
}

function bindComponentTemplateDesignerEvents() {
  content.querySelector("[data-ct-back]")?.addEventListener("click", () => {
    state.componentTemplateDraft = null;
    state.componentTemplateSelection = "";
    state.view = "components";
    render();
  });
  content.querySelector("[data-ct-new]")?.addEventListener("click", async () => {
    state.componentTemplateDraft = newComponentTemplateDraft();
    state.componentTemplateSelection = "";
    await renderComponentTemplateDesigner();
  });
  content.querySelector("[data-ct-save]")?.addEventListener("click", saveComponentTemplate);
  content.querySelector("[data-ct-fit]")?.addEventListener("click", () => state.componentTemplateEditor?.fit());
  content.querySelector("[data-ct-fit-selection]")?.addEventListener("click", () => state.componentTemplateEditor?.fit(true));
  content.querySelector("[data-ct-axes]")?.addEventListener("click", () => state.componentTemplateEditor?.toggleAxes());
  content.querySelector("[data-ct-interfaces]")?.addEventListener("click", () => state.componentTemplateEditor?.toggleInterfaces());
  content.querySelector("[data-ct-undo]")?.addEventListener("click", () => state.componentTemplateEditor?.undo());
  content.querySelector("[data-ct-redo]")?.addEventListener("click", () => state.componentTemplateEditor?.redo());
  content.querySelectorAll("[data-ct-mode]").forEach((button) => button.addEventListener("click", () => {
    content.querySelectorAll("[data-ct-mode]").forEach((item) => item.classList.toggle("active", item === button));
    state.componentTemplateEditor?.setMode(button.dataset.ctMode);
  }));
  content.querySelector("[data-ct-space]")?.addEventListener("click", (event) => {
    const next = event.currentTarget.textContent === "世界" ? "local" : "world";
    event.currentTarget.textContent = next === "local" ? "局部" : "世界";
    state.componentTemplateEditor?.setSpace(next);
  });
  const updateSnaps = () => state.componentTemplateEditor?.setSnaps(
    content.querySelector("[data-ct-grid-snap]")?.value,
    content.querySelector("[data-ct-angle-snap]")?.value,
  );
  content.querySelector("[data-ct-grid-snap]")?.addEventListener("change", updateSnaps);
  content.querySelector("[data-ct-angle-snap]")?.addEventListener("change", updateSnaps);
  content.querySelector("[data-ct-part-search]")?.addEventListener("input", (event) => {
    state.page.componentTemplatePartQuery = event.target.value;
    renderComponentTemplateDesigner();
  });
  content.querySelectorAll("[data-ct-add-part]").forEach((button) => button.addEventListener("click", async () => {
    collectComponentTemplateForm();
    const part = state.cache.componentTemplateParts.find((item) => String(item.id) === button.dataset.ctAddPart);
    if (!part) return;
    const slotId = `slot-${Date.now()}-${state.componentTemplateDraft.slots.length + 1}`;
    state.componentTemplateDraft.slots.push({
      slotId,
      slotName: part.name,
      partId: part.id,
      partCode: part.code,
      partName: part.name,
      partCategory: part.category,
      partSubCategory: part.sub_category,
      sectionShape: part.section_shape,
      quantity: 1,
      spacing: 0,
      transform: {position: [0, 0, 0], rotation: [0, 0, 0]},
      forming: part.forming || {},
      parameters: part.meta?.parameters || {},
      assets: part.drawings || part.meta?.assets || {},
    });
    state.componentTemplateSelection = slotId;
    await renderComponentTemplateDesigner();
  }));
  content.querySelectorAll("[data-ct-select]").forEach((button) => button.addEventListener("click", async () => {
    collectComponentTemplateForm();
    state.componentTemplateSelection = button.dataset.ctSelect;
    await renderComponentTemplateDesigner();
  }));
  content.querySelector("[data-ct-delete]")?.addEventListener("click", async () => {
    if (state.componentTemplateEditor?.store.selection.length) {
      state.componentTemplateEditor.deleteSelection();
      state.componentTemplateSelection = state.componentTemplateEditor.store.selection[0] || "";
      await renderComponentTemplateDesigner();
      return;
    }
    state.componentTemplateDraft.slots = state.componentTemplateDraft.slots.filter((slot) => slot.slotId !== state.componentTemplateSelection);
    state.componentTemplateSelection = state.componentTemplateDraft.slots[0]?.slotId || "";
    await renderComponentTemplateDesigner();
  });
  content.querySelectorAll(".component-template-properties input, .component-template-meta input, .component-template-meta select").forEach((control) => {
    control.addEventListener("change", async () => {
      collectComponentTemplateForm();
      if (control.closest(".component-template-properties")) {
        await state.componentTemplateEditor?.refresh(state.componentTemplateDraft);
      }
    });
  });
  content.querySelectorAll("[data-ct-open]").forEach((button) => button.addEventListener("click", async () => {
    const item = state.cache.componentTemplates.find((entry) => String(entry.id) === button.dataset.ctOpen);
    if (item) await openComponentTemplateDesigner(item);
  }));
}

async function saveComponentTemplate() {
  const draft = collectComponentTemplateForm();
  if (!draft?.code || !draft?.name) return renderComponentTemplateDesigner("模板编号和名称不能为空。");
  const payload = {
    code: draft.code,
    name: draft.name,
    component_type: draft.componentType,
    status: draft.status,
    template_json: {
      schemaVersion: "0.1.0",
      templateId: draft.code,
      templateName: draft.name,
      componentType: draft.componentType,
      version: draft.version || "V1.0",
      parameters: draft.parameters || [],
      partSlots: draft.slots,
      constraints: draft.constraints || [],
      interfaces: draft.interfaces || [],
    },
  };
  try {
    const saved = await request(`/api/component-templates${draft.id ? `/${draft.id}` : ""}`, {
      method: draft.id ? "PUT" : "POST",
      body: JSON.stringify(payload),
    });
    state.componentTemplateDraft = {
      ...saved.template,
      id: saved.id,
      code: saved.code,
      name: saved.name,
      componentType: saved.component_type,
      status: saved.status,
      slots: saved.template?.partSlots || [],
      parameters: saved.template?.parameters || [],
      constraints: saved.template?.constraints || [],
      interfaces: saved.template?.interfaces || [],
    };
    state.cache.componentTemplates = (await request("/api/component-templates?pageSize=50")).items || [];
    await renderComponentTemplateDesigner("组件模板已保存。");
  } catch (error) {
    await renderComponentTemplateDesigner(`保存失败：${error.message}`);
  }
}

async function initComponentTemplatePreview() {
  const host = content.querySelector("[data-ct-three]");
  const draft = state.componentTemplateDraft;
  if (!host || !draft) return;
  try {
    const {mountAssemblyEditor} = await import("/component-template/assembly-editor.js");
    if (!host.isConnected) return;
    state.componentTemplateEditor = await mountAssemblyEditor({
      host,
      draft,
      onSelection(slotId) {
        state.componentTemplateSelection = slotId;
        content.querySelectorAll("[data-ct-select]").forEach((button) => {
          button.classList.toggle("active", button.dataset.ctSelect === slotId);
        });
        const slot = draft.slots.find((item) => item.slotId === slotId);
        const properties = content.querySelector("[data-ct-properties-body]");
        if (properties) properties.innerHTML = slot ? componentTemplateSlotFields(slot) : `<p class="ct-empty">选择一个零部件后编辑属性</p>`;
        bindComponentTemplatePropertyInputs();
        refreshComponentTemplateMateOptions();
      },
      onMessage(text) {
        const messageHost = content.querySelector(".component-template-head");
        if (messageHost) messageHost.title = text;
      },
    });
    if (state.componentTemplateSelection) state.componentTemplateEditor.store.select(state.componentTemplateSelection);
    refreshComponentTemplateMateOptions();
  } catch (error) {
    host.innerHTML = `<div class="model-fallback">装配预览加载失败：${html(error.message)}</div>`;
  }
}

function bindComponentTemplatePropertyInputs() {
  content.querySelectorAll(".component-template-properties input[name]").forEach((control) => {
    control.addEventListener("change", async () => {
      collectComponentTemplateForm();
      await state.componentTemplateEditor?.refresh(state.componentTemplateDraft);
    });
  });
}

function refreshComponentTemplateMateOptions() {
  const editor = state.componentTemplateEditor;
  if (!editor) return;
  const sourceSelect = content.querySelector("[data-ct-source-interface]");
  const targetSlotSelect = content.querySelector("[data-ct-target-slot]");
  const targetInterfaceSelect = content.querySelector("[data-ct-target-interface]");
  const fill = (select, items) => {
    if (!select) return;
    const previous = select.value;
    select.innerHTML = items.map((item) => `<option value="${html(item.id)}">${html(item.label)}</option>`).join("");
    if (items.some((item) => item.id === previous)) select.value = previous;
  };
  fill(sourceSelect, editor.getInterfaceOptions(state.componentTemplateSelection));
  const refreshTarget = () => fill(targetInterfaceSelect, editor.getInterfaceOptions(targetSlotSelect?.value));
  targetSlotSelect?.addEventListener("change", refreshTarget, {once: true});
  refreshTarget();
  content.querySelector("[data-ct-mate]")?.addEventListener("click", async () => {
    try {
      editor.mate(
        state.componentTemplateSelection,
        sourceSelect?.value,
        targetSlotSelect?.value,
        targetInterfaceSelect?.value,
        content.querySelector("[data-ct-mate-offset]")?.value,
        content.querySelector("[data-ct-align-normal]")?.checked,
      );
      await renderComponentTemplateDesigner("装配约束已应用。");
    } catch (error) {
      showValidationModal(error.message);
    }
  }, {once: true});
}

async function openRackUnitDesigner(unitId) {
  try {
    state.rackUnitDesigner?.dispose?.();
    state.view = "rackUnitDesign";
    updateChrome();
    content.innerHTML = '<div class="rud-opening"><strong>正在打开单元设计器...</strong><span>读取模板与参数快照</span></div>';
    const {mountRackUnitDesigner} = await import("/rack-unit-design.js");
    state.rackUnitDesigner = await mountRackUnitDesigner({
      host: content,
      unitId,
      request,
      async onClose() {
        state.rackUnitDesigner = null;
        state.view = "rackUnits";
        state.bootstrap = await request("/api/bootstrap");
        await render();
      },
    });
    updateChrome();
  } catch (error) {
    state.rackUnitDesigner = null;
    state.view = "rackUnits";
    await render();
    showValidationModal("单元设计器打开失败：" + error.message);
  }
}

function openEdit(config, item = null) {
  if (config.key === "parts") return openPartBasicsWizard(item);
  setEditDialogMode({saveLabel: "保存", wide: false});
  const isNew = !item?.id;
  $("#editKicker").textContent = config.title;
  $("#editTitle").textContent = isNew ? config.addLabel : `编辑${config.title.replace("库", "")}`;
  $("#editFields").innerHTML = config.fields.map(([key, label]) => fieldInput(key, label, item?.[key])).join("");
  const form = $("#editForm");
  form.onsubmit = async (event) => {
    event.preventDefault();
    if (event.submitter?.value !== "save") return;
    const data = Object.fromEntries(new FormData(form));
    if (config.key === "components" || config.key === "rackUnits") data.details_json = item?.details || {};
    const url = isNew ? apiMap[config.key] : `${apiMap[config.key]}/${item.id}`;
    await request(url, {method: isNew ? "POST" : "PUT", body: JSON.stringify(data)});
    $("#editDialog").close();
    state.bootstrap = await request("/api/bootstrap");
    renderLibrary(config);
  };
  $("#editDialog").showModal();
}

function fieldInput(key, label, value = "") {
  if (key === "status") return `<label><span>${label}</span><select name="${key}">${baseStatus.map((s) => `<option ${value === s ? "selected" : ""}>${s}</option>`).join("")}</select></label>`;
  if (key === "remark") return `<label class="wide"><span>${label}</span><textarea name="${key}">${text(value, "")}</textarea></label>`;
  return `<label><span>${label}</span><input name="${key}" value="${text(value, "")}" /></label>`;
}

async function deleteItem(config, id) {
  const item = findCached(config, id);
  if (!confirm(`确认删除：${item?.name || id}？`)) return;
  await request(`${apiMap[config.key]}/${id}`, {method: "DELETE"});
  state.selected[config.key].delete(id);
  state.bootstrap = await request("/api/bootstrap");
  renderLibrary(config);
}

function renderPlaceholder() {
  content.innerHTML = `
    <article class="panel">
      <div class="section-title"><div><p>MODULE READY</p><h2>${pageMeta[state.view][1]}</h2></div></div>
      <div class="empty-module">模块框架已预留，沿用睿维设计统一导航、配色和数据接口规范。</div>
    </article>`;
}

boot();
