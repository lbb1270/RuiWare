import * as THREE from '/vendor/three/three.module.js';
import { OrbitControls } from '/vendor/controls/OrbitControls.js';
import { GLTFLoader } from '/vendor/loaders/GLTFLoader.js';

let studioRoot = document;
let studioHost = document.body;
let studioOptions = {};
let studioMounted = false;
const $ = (selector) => studioRoot.querySelector(selector);
const $$ = (selector) => studioRoot.querySelectorAll(selector);
const state = { mode: 'new', templates: [], categories: {}, materials: [], materialLibraryLoaded: false, selectedId: '', template: null, geometry: null, validation: null, interfaceRules: null, interfaceDocument: null, selectedInterfaceId: '', selectedParameterKey: '', analysis: null, analysisStatus: 'none', parameterStates: {}, images: [], previousResponseId: '', conversationId: crypto.randomUUID(), conversationTurns: 0, lastSuccessfulTurn: null, previewTimer: 0, previewSequence: 0, thinkingTimer: 0, verifying: false, resetViewOnNextLoad: false, viewer: null, boxZoom: { enabled: false, dragging: false, pointerId: null, start: null, end: null } };
let studioDataPromise = null;
const PROMPT_TEMPLATES = [
  { id: 'new-part', label: '新建模板', text: '新建一个【零部件类型】声明式CAD模板。\n用途：【装配/承载/连接/支撑场景】\n主要截面：【截面形式】\n关键尺寸：【长度、宽度、高度、厚度、孔距等】\n材料来源：【材料快照字段/默认材料假设】\n实例可编辑参数：【source=user 参数】\n固定参数：【source=template 参数】\n派生参数：【结构化表达式】\n接口要求：【连接面、孔轴、基准面、装配点】\n实例信息：【原料、成形、加工、五金、其他、附件字段】\n只返回四份JSON，不生成Python代码。' },
  { id: 'parameter-policy', label: '改参数', text: '请按业务控制方式调整当前模板参数。\n实例创建时填写且上级不可覆盖：componentBindable=false。\n实例填写或上级提供：componentBindable=true、bindingMode=optional。\n必须由上级提供：componentBindable=true、bindingMode=required。\n实例发布后固定使用 lockAt=instancePublished；上级装配发布或制造发布后固定分别使用 componentPublished、manufacturingReleased。\n原料字段由原料库带入；模板固定和自动计算参数不声明绑定或锁定策略。\n同步更新 validation.json、geometry.json 和 interfaces.json 中的引用。' },
  { id: 'hole-system', label: '加孔系', text: '在当前零部件模板中增加孔系规则。\n孔类型：【圆孔/长圆孔/矩形孔/菱形孔/挂钩孔】\n所在面：【面名/方向/基准】\n定位规则：【起始偏移、孔距、数量、边距】\n实例可调项：【孔距/数量/模式等】\n校验要求：【孔边距、不得穿越折弯、不得超出零件范围】\n预览中应显示代表孔，正式实例生成完整孔系。' },
  { id: 'interfaces', label: '加接口', text: '请为当前模板补充interfaces.json。\n需要输出的接口：【端面/轴线/孔轴/贴合面/基准点】\n接口用途：【焊接/挂接/螺栓连接/定位/阵列】\n接口坐标规则：【相对于参数的结构化表达式】\n重复接口使用patterns的count、origin与step，不引用CAD面序号。' },
  { id: 'fix-preview', label: '修预览', text: '当前声明式模板无法通过几何编译器预览。\n请根据错误定位geometry.json节点、参数表达式或validation.json规则，只返回修复后的四份完整JSON。\n不得返回generator.py或其他代码。\n错误信息如下：\n【粘贴错误】' },
  { id: 'light-preview', label: '减复杂度', text: '请降低geometry.json复杂度，同时保持正式模型与预览模型为同一B-Rep。\n减少不必要的布尔节点和阵列数量，保留主体截面、长度、关键孔系和接口。\n不得建立独立的轻量假模型。' },
  { id: 'validation', label: '加校验', text: '请为当前模板增加validation.json规则。\n参数关系：【例如length <= stockLength】\n范围要求：【最小值/最大值】\n几何约束：【孔不得越界、厚度必须小于截面尺寸等】\nassert必须使用结构化表达式，错误提示使用中文。' },
  { id: 'instance-info', label: '实例信息', text: '请依据 RuiWare 零部件实例结构完善 template.json.instanceDefinition。\n必须包含原料、成形、加工、五金、其他、附件六个固定分区，不得使用 enabled 开关。\n模板只定义字段、来源、默认值、必填性和实例可编辑性；具体原料记录、五金型号和附件文件在创建实例时填写。\n没有加工、五金或附件时，实例分别保存空数组或空对象。\n影响几何的成形字段必须通过 parameterRef 引用已定义参数。' },
];

const INSTANCE_SECTION_ORDER = ['material', 'forming', 'processing', 'hardware', 'other', 'attachments'];
const INSTANCE_SECTION_LABELS = { material: '原料', forming: '成形', processing: '加工', hardware: '五金', other: '其他', attachments: '附件' };
const INSTANCE_PROCESS_OPTIONS = ['切割', '冲孔', '钻孔', '折弯', '冷弯', '辊压', '焊接', '打磨', '喷涂', '镀锌'];

function defaultInstanceDefinition(template) {
  const definitions = template?.parameters || {};
  const parameterField = (key) => {
    const rule = definitions[key];
    if (!rule) return null;
    return {
      id: key,
      label: rule.label || key,
      type: ['number', 'integer', 'string', 'boolean', 'enum'].includes(rule.type) ? rule.type : 'string',
      source: rule.source === 'computed' ? 'computed' : 'parameter',
      required: Boolean(rule.required),
      editableInInstance: false,
      ...(rule.unit ? { unit: rule.unit } : {}),
      parameterRef: key,
      ...(rule.enum ? { options: rule.enum } : {}),
    };
  };
  const materialFields = Object.entries(definitions).filter(([, rule]) => rule.source === 'material').map(([key, rule]) => ({
    id: key,
    label: rule.label || key,
    type: key === 'materialId' ? 'libraryRef' : (['number', 'integer', 'string', 'boolean', 'enum'].includes(rule.type) ? rule.type : 'string'),
    source: 'material',
    required: Boolean(rule.required),
    editableInInstance: false,
    ...(key === 'materialId' ? { library: 'materials' } : {}),
    ...(rule.unit ? { unit: rule.unit } : {}),
    ...(rule.default !== undefined ? { default: rule.default } : {}),
    ...(rule.enum ? { options: rule.enum } : {}),
  }));
  const formingKeys = ['length', 'height', 'width', 'sectionWidth', 'sectionHeight', 'faceA_totalWidth', 'faceB_width', 'developedLength', 'developedBlankWidth'];
  const formingFields = formingKeys.map(parameterField).filter(Boolean);
  return {
    material: { label: '原料', description: '绑定 RuiWare 原料库记录并在实例中保存快照。', collection: false, fields: materialFields },
    forming: { label: '成形', description: '由几何参数或派生参数形成的成形尺寸，以及实例工艺选择。', collection: false, fields: [...formingFields, { id: 'color', label: '颜色', type: 'string', source: 'user', required: false, editableInInstance: true, default: '默认喷粉色' }, { id: 'powderFaces', label: '受粉面数', type: 'enum', source: 'user', required: false, editableInInstance: true, default: '2', options: ['1', '2', '4'] }] },
    processing: { label: '加工', description: '实例创建时选择实际加工路线；没有加工项时保存空数组。', collection: true, minItems: 0, maxItems: 20, fields: [{ id: 'process', label: '加工方式', type: 'enum', source: 'user', required: true, editableInInstance: true, options: INSTANCE_PROCESS_OPTIONS }] },
    hardware: { label: '五金', description: '从原料库五金分类选择具体标准件和数量；不含五金时保存空数组。', collection: true, minItems: 0, maxItems: 100, fields: [{ id: 'materialId', label: '五金', type: 'libraryRef', source: 'user', required: true, editableInInstance: true, library: 'hardware', allowedCategories: ['五金'] }, { id: 'quantity', label: '数量', type: 'integer', source: 'user', required: true, editableInInstance: true, default: 1 }] },
    other: { label: '其他', description: '不参与几何编译的版本、状态和生产备注。', collection: false, fields: [{ id: 'welded', label: '是否被合焊', type: 'enum', source: 'user', required: false, editableInInstance: true, default: '否', options: ['否', '是'] }, { id: 'status', label: '状态', type: 'enum', source: 'user', required: true, editableInInstance: true, default: '设计中', options: ['设计中', '审核中', '已发布', '已归档'] }, { id: 'version', label: '版本号', type: 'string', source: 'user', required: true, editableInInstance: true, default: 'V1.0' }, { id: 'remark', label: '备注', type: 'string', source: 'user', required: false, editableInInstance: true, default: '' }] },
    attachments: { label: '附件', description: '实例生产图和模型文件；没有附件时保存空对象。', collection: false, fields: [{ id: 'drawingAttachment', label: '生产图', type: 'file', source: 'user', required: false, editableInInstance: true, accept: '.pdf,.png,.jpg,.jpeg,.dwg,.dxf,.svg' }, { id: 'modelAttachment', label: '模型', type: 'file', source: 'user', required: false, editableInInstance: true, accept: '.glb,.gltf,.step,.stp,.3mf,.stl' }] },
  };
}

function ensureInstanceDefinition(template) {
  if (!template.instanceDefinition) template.instanceDefinition = defaultInstanceDefinition(template);
  INSTANCE_SECTION_ORDER.forEach((key) => {
    if (template.instanceDefinition[key] && Object.hasOwn(template.instanceDefinition[key], 'enabled')) delete template.instanceDefinition[key].enabled;
  });
  return template.instanceDefinition;
}

async function api(path, body) {
  const token = localStorage.getItem('ruiware-token') || '';
  const response = await fetch(path, { method: body ? 'POST' : 'GET', headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { 'X-RuiWare-Token': token } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const data = await response.json();
  if (response.status === 401) throw new Error('平台登录已失效，请刷新 RuiWare 并重新登录。');
  if (!response.ok) throw new Error(data.error || '请求失败');
  return data;
}

async function ensureStudioData() {
  if (state.templates.length && Object.keys(state.categories).length && state.materialLibraryLoaded) return;
  if (!studioDataPromise) {
    studioDataPromise = Promise.all([api('/api/templates'), api('/api/categories'), api('/api/material-options')])
      .then(([templates, categories, materials]) => {
        state.templates = templates.items || [];
        state.categories = categories.items || {};
        state.materials = materials.items || [];
        state.materialLibraryLoaded = true;
      })
      .catch((error) => {
        studioDataPromise = null;
        throw error;
      });
  }
  await studioDataPromise;
}

function bindHeaderActions() {
  const openFlow = async (mode, button) => {
    button.disabled = true;
    try {
      setStatus('正在加载模板数据...');
      await ensureStudioData();
      showFlow(mode);
      setStatus(mode === 'new' ? '请选择新建方式。' : '请选择待修改模板。');
    } catch (error) {
      setStatus(`模板数据加载失败：${error.message}`);
    } finally {
      button.disabled = false;
    }
  };
  $('#newFlow').addEventListener('click', (event) => openFlow('new', event.currentTarget));
  $('#editFlow').addEventListener('click', (event) => openFlow('edit', event.currentTarget));
  $('#history').addEventListener('click', () => showHistory().catch((error) => setStatus(`历史加载失败：${error.message}`)));
  $('#instanceGenerator').addEventListener('click', () => {
    if (typeof studioOptions.onOpenInstanceGenerator === 'function') return studioOptions.onOpenInstanceGenerator();
    window.location.href = window.location.pathname.startsWith('/template-studio/') ? '/template-studio/instance-generator.html' : '/instance-generator.html';
  });
  $('#settings').addEventListener('click', () => openSettings().catch((error) => setStatus(`API 配置加载失败：${error.message}`)));
  $('#generationSettings').addEventListener('click', openGenerationSettings);
  $('#save').addEventListener('click', () => saveDraft().catch((error) => setStatus(`保存失败：${error.message}`)));
  $('#publish').addEventListener('click', () => publishTemplate().catch((error) => setStatus(`最终发布失败：${error.message}`)));
}

function setStatus(text) { $('#status').textContent = text; }
function setSidebarCollapsed(collapsed) {
  studioHost.classList.toggle('sidebar-collapsed', collapsed);
  $('#collapseSidebar').setAttribute('aria-expanded', String(!collapsed));
  $('#expandSidebar').setAttribute('aria-expanded', String(!collapsed));
  localStorage.setItem('ruiware-sidebar-collapsed', JSON.stringify(collapsed));
}
function escapeHtml(value) { return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
function fieldValue(input) { return Number.isFinite(Number(input.value)) && input.value !== '' ? Number(input.value) : input.value; }
function currentParameters() { return Object.fromEntries([...$$('[data-param]')].map((input) => [input.dataset.param, fieldValue(input)])); }
function currentMaterial() { return Object.fromEntries([...$$('[data-material]')].map((input) => [input.dataset.material, fieldValue(input)])); }
function renderPromptTemplates() {
  $('#promptTemplates').innerHTML = '<option value="">选择提示词模板…</option>' + PROMPT_TEMPLATES.map((item) => `<option value="${item.id}">${escapeHtml(item.label)}</option>`).join('');
}
function insertPromptTemplate(id) {
  const template = PROMPT_TEMPLATES.find((item) => item.id === id);
  if (!template) return;
  $('#prompt').value = template.text;
  $('#prompt').focus();
  $('#promptTemplates').value = '';
  setStatus(`已插入提示词模板：${template.label}`);
}
function openPromptGuide() {
  $('#guideText').textContent = PROMPT_TEMPLATES.map((item) => `【${item.label}】\n${item.text}`).join('\n\n');
  $('#guideDialog').showModal();
}
function makeAnalysisWorkflow() {
  if ($('#analysisWorkflow')) return;
  const workflow = document.createElement('section'); workflow.id = 'analysisWorkflow'; workflow.className = 'analysis-workflow hidden';
  workflow.innerHTML = `<div class="analysis-steps" aria-label="新模板分析流程"><span data-analysis-step="extract">1 识别</span><span data-analysis-step="review">2 校正</span><span data-analysis-step="generate">3 生成</span></div><div class="analysis-head"><b id="analysisState">尚未提取设计分析</b><span id="analysisStats">文字和图片将先形成分析文件</span></div><div class="analysis-actions"><button id="extractAnalysis" type="button" class="primary">提取分析</button><button id="reviewAnalysis" type="button" disabled>回答/校正</button><button id="exportAnalysis" type="button" disabled>导出</button><label class="analysis-import">导入<input id="importAnalysis" type="file" accept="application/json,.json"></label><button id="confirmAnalysis" type="button" disabled>确认分析</button></div>`;
  $('.chat-composer').prepend(workflow);
  const dialog = document.createElement('dialog'); dialog.id = 'analysisDialog';
  dialog.innerHTML = `<form method="dialog"><div class="dialog-head"><div><span class="eyebrow">ANALYSIS REVIEW</span><h2>确认设计问题</h2></div><button class="icon-btn" value="cancel" aria-label="关闭问题确认">×</button></div><p class="hint">请直接回答需要确认的问题，也可以在下方补充其他校正。提交后 LLM 会重新整理分析结果。</p><div id="analysisQuestions" class="analysis-questions"></div><label for="analysisCorrections">其他校正<textarea id="analysisCorrections" placeholder="例如：截面实际为 80×40×2.0 mm；端部孔为通孔。"></textarea></label><div id="analysisMessage" class="api-message"></div><div class="dialog-actions"><button value="cancel">取消</button><button id="applyAnalysisAnswers" type="button" class="primary">提交校正</button></div></form>`;
  studioHost.append(dialog);
}
function analysisCounts() {
  if (!state.analysis) return '';
  return `${state.analysis.parameters?.length || 0} 个参数 · ${state.analysis.interfaces?.length || 0} 个接口 · ${state.analysis.openQuestions?.length || 0} 个待确认问题`;
}
function updateAnalysisWorkflow() {
  const workflow = $('#analysisWorkflow'); if (!workflow) return;
  const visible = Boolean(state.template) && state.mode === 'new'; workflow.classList.toggle('hidden', !visible);
  if (!visible) { $('#aiGenerate').disabled = false; $('#aiGenerate').textContent = '发送给 LLM'; return; }
  const status = state.analysisStatus;
  workflow.querySelectorAll('[data-analysis-step]').forEach((step) => step.classList.toggle('active', (status === 'none' && step.dataset.analysisStep === 'extract') || (status === 'draft' && step.dataset.analysisStep === 'review') || (status === 'confirmed' && step.dataset.analysisStep === 'generate')));
  $('#analysisState').textContent = status === 'confirmed' ? '分析已确认，可生成模板' : status === 'draft' ? '分析待校正与确认' : '尚未提取设计分析';
  $('#analysisStats').textContent = state.analysis ? analysisCounts() : '文字和图片将先形成分析文件';
  $('#reviewAnalysis').disabled = !state.analysis; $('#reviewAnalysis').textContent = state.analysis?.openQuestions?.length ? `回答问题 (${state.analysis.openQuestions.length})` : '补充校正'; $('#exportAnalysis').disabled = !state.analysis; $('#confirmAnalysis').disabled = !state.analysis || status === 'confirmed';
  $('#aiGenerate').disabled = status !== 'confirmed'; $('#aiGenerate').textContent = status === 'confirmed' ? '依据分析生成模板' : '生成模板';
}
async function validateAnalysis(analysis) {
  const result = await api('/api/analysis/validate', { analysis });
  return result.analysis;
}
function analysisConversationMessage(title, body) {
  addConversationMessage('assistant', title, body, state.analysis?.openQuestions || []);
}
async function extractAnalysis() {
  if (!state.template || state.mode !== 'new') throw new Error('请先进入新建模板流程。');
  const prompt = $('#prompt').value.trim();
  if (!prompt && !state.images.length) throw new Error('请先填写需求或上传参考图片。');
  addConversationMessage('user', '你', prompt || '请根据参考图片提取零部件设计分析。', state.images.map((image) => image.name).filter(Boolean));
  const thinking = startThinkingMessage(); $('#extractAnalysis').disabled = true; $('#aiGenerate').disabled = true;
  try {
    const result = await api('/api/ai/analyze', { prompt, images: state.images, maxOutputTokens: generationSettings().maxTokens });
    state.analysis = result.analysis; state.analysisStatus = 'draft'; state.previousResponseId = ''; state.conversationTurns = 0;
    finishThinkingMessage(thinking, `${result.summary}\n\n请直接回答下列问题；确认分析后再生成模板。`, state.analysis.openQuestions || []);
    updateAnalysisWorkflow(); setStatus('设计分析已生成，等待用户校正与确认。');
    if (state.analysis.openQuestions?.length) openAnalysisReview();
  } catch (error) {
    finishThinkingMessage(thinking, `分析失败，本轮已工作 ${formatElapsed(Date.now() - thinking.startedAt)}。\n${error.message}`, [], true); throw error;
  } finally { $('#extractAnalysis').disabled = false; updateAnalysisWorkflow(); }
}
function openAnalysisReview() {
  if (!state.analysis) return;
  const questions = state.analysis.openQuestions || [];
  $('#analysisQuestions').innerHTML = questions.length ? questions.map((question, index) => `<label>${index + 1}. ${escapeHtml(question)}<textarea data-analysis-answer="${index}" placeholder="填写确认结果"></textarea></label>`).join('') : '<p class="empty">当前没有待确认问题，可在下方填写其他校正。</p>';
  $('#analysisCorrections').value = ''; $('#analysisMessage').textContent = ''; $('#analysisMessage').className = 'api-message'; $('#analysisDialog').showModal();
}
async function applyAnalysisAnswers() {
  try {
    const answers = [...$$('[data-analysis-answer]')].map((input) => ({ question: state.analysis.openQuestions[Number(input.dataset.analysisAnswer)], answer: input.value.trim() })).filter((item) => item.answer);
    const corrections = $('#analysisCorrections').value.trim();
    if (!answers.length && !corrections) throw new Error('请至少回答一个问题或填写其他校正。');
    $('#applyAnalysisAnswers').disabled = true; $('#analysisMessage').textContent = 'LLM 正在根据确认结果修订分析…';
    const result = await api('/api/ai/refine-analysis', { analysis: state.analysis, answers, corrections, maxOutputTokens: generationSettings().maxTokens });
    state.analysis = result.analysis; state.analysisStatus = 'draft'; $('#analysisDialog').close(); updateAnalysisWorkflow();
    analysisConversationMessage('分析已校正', `${result.summary}。${state.analysis.openQuestions.length ? '仍有问题需要确认。' : '问题已解决，可以确认分析。'}`);
    setStatus(state.analysis.openQuestions.length ? '分析已修订，仍有待确认问题。' : '分析校正完成，可以确认。');
    if (state.analysis.openQuestions.length) openAnalysisReview();
  } catch (error) { $('#analysisMessage').textContent = error.message; $('#analysisMessage').className = 'api-message error'; }
  finally { $('#applyAnalysisAnswers').disabled = false; }
}
function exportAnalysis() {
  if (!state.analysis) return;
  const blob = new Blob([`${JSON.stringify(state.analysis, null, 2)}\n`], { type: 'application/json;charset=utf-8' }); const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a'); anchor.href = url; anchor.download = `${state.analysis.analysisId || 'part-analysis'}.json`; anchor.click(); URL.revokeObjectURL(url);
  setStatus('分析文件已导出。');
}
async function importAnalysisFile(event) {
  const file = event.target.files?.[0]; event.target.value = ''; if (!file) return;
  if (file.size > 1024 * 1024) throw new Error('分析文件不能超过 1 MB。');
  let analysis;
  try { analysis = JSON.parse(await file.text()); } catch (error) { throw new Error(`分析文件不是有效 JSON：${error.message}`); }
  analysis.reviewStatus = 'draft'; delete analysis.confirmedAt;
  state.analysis = await validateAnalysis(analysis); state.analysisStatus = 'draft'; updateAnalysisWorkflow();
  analysisConversationMessage('已导入分析文件', `${file.name} 已通过校验；${analysisCounts()}。`); setStatus('分析文件已导入，等待确认。');
  if (state.analysis.openQuestions?.length) openAnalysisReview();
}
async function confirmAnalysis() {
  if (!state.analysis) return;
  if (state.analysis.openQuestions?.length) { openAnalysisReview(); throw new Error('请先回答全部待确认问题。'); }
  const analysis = structuredClone(state.analysis); analysis.reviewStatus = 'confirmed'; analysis.confirmedAt = new Date().toISOString();
  state.analysis = await validateAnalysis(analysis); state.analysisStatus = 'confirmed'; updateAnalysisWorkflow();
  analysisConversationMessage('分析已确认', `${analysisCounts()}。后续模板生成将以该文件为权威设计输入。`); setStatus('分析已确认，可以生成模板。');
}
function addConversationMessage(role, title, body, items = []) {
  const list = $('#conversation');
  const messageId = `message-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  const details = items.length ? `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>` : '';
  list.insertAdjacentHTML('beforeend', `<article class="message ${role}" data-message-id="${messageId}"><div class="message-meta"><b>${escapeHtml(title)}</b><span>${new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}</span></div><p>${escapeHtml(body || '')}</p>${details}</article>`);
  list.scrollTop = list.scrollHeight;
  return messageId;
}
function updateConversationMessage(messageId, body, items = []) {
  const message = $(`[data-message-id="${messageId}"]`);
  if (!message) return;
  message.querySelector('p').textContent = body || '';
  message.querySelector('ul')?.remove();
  if (items.length) message.insertAdjacentHTML('beforeend', `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`);
  $('#conversation').scrollTop = $('#conversation').scrollHeight;
}
function attachTurnPreview(messageId, turn, statuses) {
  const message = $(`[data-message-id="${messageId}"]`);
  if (!message || !turn?.glb) return;
  message.querySelector('.turn-artifact')?.remove();
  const artifact = document.createElement('div');
  artifact.className = 'turn-artifact';
  artifact.innerHTML = `<div><b>${escapeHtml(turn.turnId || '过程版本')}</b><span>${escapeHtml(statuses.generation)} · ${escapeHtml(statuses.preview)} · ${escapeHtml(statuses.admission)}</span></div><button type="button">查看本轮模型</button>`;
  artifact.querySelector('button').addEventListener('click', () => openTurnPreview(turn).catch((error) => setStatus(`过程模型加载失败：${error.message}`)));
  message.append(artifact);
  $('#conversation').scrollTop = $('#conversation').scrollHeight;
}
async function openTurnPreview(turn) {
  if (!turn?.glb) throw new Error('本轮没有可加载的 GLB。');
  clearTimeout(state.previewTimer);
  state.previewSequence += 1;
  const [interfaceDocument, parameterStates] = await Promise.all([
    turn.interfaces ? api(`${turn.interfaces}?v=${encodeURIComponent(turn.bundleHash || Date.now())}`) : null,
    turn.parameterStates ? api(`${turn.parameterStates}?v=${encodeURIComponent(turn.bundleHash || Date.now())}`) : {},
  ]);
  updateParameterStateDisplay(parameterStates);
  await loadGlb(`${turn.glb}?v=${encodeURIComponent(turn.bundleHash || Date.now())}`, { interfaceDocument, preserveView: true });
  state.lastSuccessfulTurn = turn;
  $('#assets').innerHTML = '';
  $('#previewState').textContent = `${turn.turnId || '过程版本'} · 快速预览`;
  $('#log').textContent = `已加载 ${turn.turnId || '本轮'} 保存的过程 GLB。完整边界准入将在保存或发布时执行。`;
  setStatus(`已打开 ${turn.turnId || '本轮'} 的过程模型。`);
}
function formatElapsed(ms) {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  if (seconds < 60) return `${seconds} 秒`;
  return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`;
}
function startThinkingMessage() {
  const startedAt = Date.now();
  const messageId = addConversationMessage('assistant thinking', 'LLM', '正在思考，已工作 0 秒。');
  state.thinkingTimer = setInterval(() => updateConversationMessage(messageId, `正在思考，已工作 ${formatElapsed(Date.now() - startedAt)}。`), 1000);
  return { messageId, startedAt };
}
function finishThinkingMessage(thinking, body, items = [], failed = false) {
  clearInterval(state.thinkingTimer);
  state.thinkingTimer = 0;
  const message = $(`[data-message-id="${thinking.messageId}"]`);
  message?.classList.remove('thinking');
  message?.classList.toggle('error', failed);
  updateConversationMessage(thinking.messageId, body, items);
}
function resetConversation() {
  $('#conversation').innerHTML = '';
  addConversationMessage('system', 'Studio', '选择或新建模板后，可以用提示词模板发起生成，也可以直接描述修改需求。');
}
function startNewConversation() {
  state.previousResponseId = '';
  state.conversationId = crypto.randomUUID();
  state.conversationTurns = 0;
  state.lastSuccessfulTurn = null;
  clearInterval(state.thinkingTimer);
  state.thinkingTimer = 0;
  $('#prompt').value = '';
  $('#conversationState').textContent = state.template ? '新对话' : '未开始';
  resetConversation();
  if (state.template) addConversationMessage('system', '新对话', '已切断上一轮 LLM 上下文；下一次发送仍会携带当前模板代码和参数作为上下文。');
  setStatus('已开启新对话。');
}

function showFlow(mode) {
  state.mode = mode;
  $('#flowTitle').textContent = mode === 'new' ? '新建零部件模板' : '选择待修改模板';
  $('#flowDesc').textContent = mode === 'new' ? '可从已有模板复制结构，也可从空白草稿开始。' : '选择需要修改的已有模板。';
  const blank = mode === 'new' ? '<button class="choice active" type="button" data-template="">不参考已有模板<small>从空白模板开始</small></button>' : '';
  $('#templateChoices').innerHTML = blank + state.templates.map((item) => `<button class="choice" type="button" data-template="${escapeHtml(item.id)}">${escapeHtml(item.name)}<small>${escapeHtml(item.id)} · ${escapeHtml(item.category || '未分类')}</small></button>`).join('');
  state.selectedId = mode === 'new' ? '' : state.templates[0]?.id || '';
  $$('[data-template]').forEach((button) => button.addEventListener('click', () => { $$('[data-template]').forEach((node) => node.classList.remove('active')); button.classList.add('active'); state.selectedId = button.dataset.template; }));
  $('#flowDialog').showModal();
}

async function continueFlow() {
  const sourceId = state.selectedId;
  let template;
  if (sourceId) {
    const source = await api(`/api/template/${sourceId}`);
    template = structuredClone(source.templateJson);
    state.geometry = structuredClone(source.geometryJson);
    state.validation = structuredClone(source.validationJson);
    state.interfaceRules = structuredClone(source.interfacesJson);
    if (state.mode === 'new') {
      template.templateId = `${sourceId}-draft-${Date.now().toString(36)}`;
      template.name = `${template.name || sourceId}（新建草稿）`;
      template.templateVersion = '1.0.0';
      template.status = 'draft';
    }
  } else {
    const category = Object.keys(state.categories)[0] || '测试件类';
    const subCategory = state.categories[category]?.[0] || '测试件';
    template = {
      schemaVersion: '1.2', templateId: `new-part-${Date.now().toString(36)}`, templateVersion: '1.0.0', name: '新零部件模板',
      category, subCategory, materialCategory: '板材', status: 'draft', description: '待通过多轮对话完善的零部件模板。',
      coordinateSystem: { handedness: 'right', primaryAxis: 'z', originPolicy: 'sectionCenterAtStart' }, bodyPolicy: 'singleBody', units: 'mm',
      parameters: {
        length: { type: 'number', source: 'user', unit: 'mm', label: '长度', required: true, default: 120, min: 1, bindingPolicy: { componentBindable: true, whenBound: 'parentControlled', bindingMode: 'optional' }, lockPolicy: { lockAt: 'instancePublished', changeAction: 'newRevision' } },
        width: { type: 'number', source: 'user', unit: 'mm', label: '宽度', required: true, default: 40, min: 1, bindingPolicy: { componentBindable: false, whenBound: 'notAllowed' }, lockPolicy: { lockAt: 'instancePublished', changeAction: 'newRevision' } },
        thickness: { type: 'number', source: 'material', unit: 'mm', label: '厚度', required: true, default: 3, min: 0.1, lockPolicy: { lockAt: 'instancePublished', changeAction: 'newRevision' } },
      },
    };
    state.geometry = { schemaVersion: '1.2', operatorSetVersion: '1.2', units: 'mm', nodes: [
      { id: 'profile', operator: 'sketch.rectangle', args: { width: { ref: 'width' }, height: { ref: 'thickness' } } },
      { id: 'result', operator: 'solid.extrude', inputs: { profile: { node: 'profile' } }, args: { distance: { ref: 'length' } } },
    ], output: 'result' };
    state.validation = { schemaVersion: '1.2', rules: [
      { id: 'positive-length', assert: { op: 'greaterThan', args: [{ ref: 'length' }, 0] }, message: '长度必须大于0。' },
    ] };
    state.interfaceRules = { schemaVersion: '1.2', interfaces: [
      { id: 'lengthAxis', type: 'axis', origin: [0, 0, 0], axis: [0, 0, 1], usage: ['assembly-reference'] },
    ] };
  }
  state.template = template;
  state.parameterStates = {};
  state.selectedParameterKey = '';
  state.analysis = null;
  state.analysisStatus = 'none';
  resetInterfaceSelection();
  state.previousResponseId = '';
  state.conversationId = crypto.randomUUID();
  state.conversationTurns = 0;
  state.lastSuccessfulTurn = null;
  state.resetViewOnNextLoad = true;
  $('#history').disabled = false;
  $('#modeBadge').textContent = state.mode === 'new' ? `新建${sourceId ? ` · 参考 ${sourceId}` : ' · 空白'}` : `修改 · ${sourceId}`;
  renderTemplate();
  updateAnalysisWorkflow();
  $('#flowDialog').close();
  $('#promptHint').textContent = state.mode === 'new' ? '正在新建模板草稿。' : `正在修改 ${sourceId}。`;
  $('#conversationState').textContent = state.previousResponseId ? '延续对话' : '本地草稿';
  resetConversation();
  addConversationMessage('system', '模板上下文', state.mode === 'new' ? `已创建新模板草稿${sourceId ? `，参考 ${sourceId}` : ''}。` : `已打开模板 ${sourceId}。`);
  setStatus(state.mode === 'new' ? '声明式草稿已创建；将由可信编译器生成 GLB。' : '模板已打开；将由可信编译器生成 GLB。');
}

const MATERIAL_CATEGORIES = ['卷材', '板材', '管材', '型钢', '五金', '粉末'];
function ensureMaterialCategoryControl() {
  let select = $('#materialCategory');
  if (select) return select;
  const label = document.createElement('label');
  label.textContent = '原料类别';
  select = document.createElement('select');
  select.id = 'materialCategory';
  select.setAttribute('aria-label', '原料类别');
  select.addEventListener('change', () => {
    if (state.template) {
      state.template.materialCategory = select.value;
      renderMaterialRequirementPanel();
    }
    schedulePreview(0);
  });
  label.append(select);
  const versionLabel = $('#version').closest('label');
  versionLabel.parentElement.insertBefore(label, versionLabel);
  return select;
}

const MATERIAL_TYPE_DEFAULTS = { 卷材: '带钢', 板材: '平钢板', 管材: '方矩管', 型钢: '成品型钢', 五金: '标准件', 粉末: '喷涂粉末' };
const MATERIAL_LIBRARY_PROPERTY_DEFS = [
  { field: 'length', parameterKey: 'stockLength', label: '定尺长度', type: 'number', unit: 'mm', aliases: ['stockLength', 'length'] },
  { field: 'width', parameterKey: 'materialWidth', label: '原料宽度', type: 'number', unit: 'mm', aliases: ['sectionWidth', 'materialStripWidth', 'rawWidth', 'materialWidth'] },
  { field: 'height', parameterKey: 'materialHeight', label: '原料高度', type: 'number', unit: 'mm', aliases: ['sectionHeight', 'materialHeight'] },
  { field: 'thickness', parameterKey: 'materialThickness', label: '厚度 / 壁厚', type: 'number', unit: 'mm', aliases: ['wallThickness', 'thickness', 'materialThickness'] },
  { field: 'grade', parameterKey: 'materialGrade', label: '材质牌号', type: 'string', aliases: ['materialGrade', 'grade'] },
  { field: 'surface', parameterKey: 'surfaceTreatment', label: '表面状态', type: 'string', aliases: ['surfaceTreatment', 'surface'] },
  { field: 'standard', parameterKey: 'profileStandard', label: '执行标准', type: 'string', aliases: ['profileStandard', 'standard'] },
];
const PURPOSE_LABELS = { manufacturing: '加工', inspection: '检测', assembly: '装配' };
const DATUM_TYPE_LABELS = { plane: '平面', axis: '轴线', centerPlane: '中心面', holeCenter: '孔中心' };
const VALIDATION_CATEGORY_LABELS = { design: '设计', manufacturing: '制造', assembly: '装配' };

function normalizeTemplateEngineering(template) {
  const materialKeys = Object.entries(template.parameters || {}).filter(([, rule]) => rule.source === 'material').map(([key]) => key);
  template.materialRequirement ||= {
    selection: materialKeys.length ? 'required' : 'optional',
    materialType: MATERIAL_TYPE_DEFAULTS[template.materialCategory] || '待指定原料',
    requiredProperties: materialKeys,
  };
  template.datumDefinitions ||= [];
  template.criticalTolerances ||= [];
  const processing = ensureInstanceDefinition(template).processing;
  const routeBase = String(template.templateId || 'part').toLowerCase().replace(/[^a-z0-9-]/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '');
  processing.routeDefinition ||= {
    routeId: `${/^[a-z]/.test(routeBase) ? routeBase : `part-${routeBase || 'default'}`}-main`,
    name: '主制造路线',
    requiredProcesses: [],
    alternativeProcesses: [],
  };
  return template;
}

function syncTemplateJsonEditor() { $('#templateJson').value = JSON.stringify(state.template, null, 2); }
function syncValidationJsonEditor() { $('#validationJson').value = JSON.stringify(state.validation || {}, null, 2); }
function syncInterfacesJsonEditor() { $('#interfacesJson').value = JSON.stringify(state.interfaceRules || {}, null, 2); }
function splitList(value) { return [...new Set(String(value || '').split(/[,，\n]/).map((item) => item.trim()).filter(Boolean))]; }

function convertCorePanelToDetails(selector, { id, title, summaryId, summaryText, open = false, className = '' }) {
  const panel = $(selector);
  if (!panel || panel.tagName === 'DETAILS') return panel;
  const details = document.createElement('details');
  details.id = id;
  details.className = `${panel.className} code-card collapsible-editor-card ${className}`.trim();
  details.open = open;
  details.innerHTML = `<summary>${title}<span id="${summaryId}">${summaryText}</span></summary>`;
  [...panel.children].filter((child) => !child.classList.contains('card-head')).forEach((child) => details.append(child));
  panel.replaceWith(details);
  return details;
}

function ensureCoreCollapsiblePanels() {
  convertCorePanelToDetails('.meta.card', {
    id: 'templateInformationCard', title: '模板信息', summaryId: 'templateState', summaryText: '草稿', className: 'template-information-card',
  });
  convertCorePanelToDetails('.parameters-card', {
    id: 'geometryParametersCard', title: '几何参数', summaryId: 'geometryParameterSummary', summaryText: '默认展开', open: true, className: 'geometry-parameters-card',
  });
}

function materialLibraryCatalog() {
  return MATERIAL_LIBRARY_PROPERTY_DEFS.map((definition) => {
    const values = state.materials.map((item) => item[definition.field]).filter((value) => value !== null && value !== undefined && String(value).trim() !== '');
    return { ...definition, availableCount: values.length, sample: values[0] ?? '' };
  }).filter((item) => item.availableCount > 0);
}

function materialParameterForProperty(definition) {
  const parameters = state.template?.parameters || {};
  const key = definition.aliases.find((alias) => parameters[alias]?.source === 'material');
  if (key) return key;
  if (!parameters[definition.parameterKey] || parameters[definition.parameterKey].source === 'material') return definition.parameterKey;
  const base = `material${definition.field[0].toUpperCase()}${definition.field.slice(1)}`;
  if (!parameters[base] || parameters[base].source === 'material') return base;
  let index = 2;
  while (parameters[`${base}${index}`] && parameters[`${base}${index}`].source !== 'material') index += 1;
  return `${base}${index}`;
}

function ensureMaterialParameter(definition, parameterKey) {
  const parameters = state.template.parameters ||= {};
  if (parameters[parameterKey]?.source === 'material') {
    parameters[parameterKey].required = true;
    return;
  }
  const numeric = definition.type === 'number';
  const sample = numeric ? Number(definition.sample) : String(definition.sample || '');
  parameters[parameterKey] = {
    label: definition.label,
    type: definition.type,
    source: 'material',
    required: true,
    default: numeric && Number.isFinite(sample) ? sample : (numeric ? 0 : sample),
    ...(definition.unit ? { unit: definition.unit } : {}),
    lockPolicy: { lockAt: 'instancePublished', changeAction: 'newRevision', reason: '绑定原料记录后随零部件实例版本冻结' },
  };
}

function makeEngineeringDefinitionPanels() {
  if ($('#materialRequirementCard')) return;
  ensureCoreCollapsiblePanels();
  const materialCard = document.createElement('details'); materialCard.id = 'materialRequirementCard'; materialCard.className = 'card code-card engineering-definition-card collapsible-editor-card';
  materialCard.innerHTML = `<summary>原料要求<span id="materialRequirementState">待模板</span></summary><div class="collapsible-card-body"><div class="material-requirement-grid"><label for="materialType">原料类型<select id="materialType"></select></label><label for="materialSelection">实例选择<select id="materialSelection"><option value="required">必须选择</option><option value="optional">可选</option><option value="none">无需选择</option></select></label></div><fieldset class="compact-fieldset"><legend>必需原料属性 · 来自 RuiWare 原料库</legend><div id="materialRequiredProperties" class="choice-chips material-property-choices"></div><p id="materialPropertySource" class="material-property-source"></p></fieldset></div>`;
  $('.meta.card').after(materialCard);

  const toleranceCard = document.createElement('details'); toleranceCard.id = 'datumToleranceCard'; toleranceCard.className = 'card code-card engineering-definition-card';
  toleranceCard.innerHTML = `<summary>基准与关键公差 <span id="datumToleranceSummary">0 个基准 · 0 项公差</span></summary><div class="definition-block"><div class="definition-block-head"><b>基准</b><button id="addDatum" type="button">添加基准</button></div><div id="datumRows" class="definition-rows"></div></div><div class="definition-block"><div class="definition-block-head"><b>关键公差</b><button id="addTolerance" type="button">添加公差</button></div><div id="toleranceRows" class="definition-rows"></div></div>`;
  $('.parameters-card').after(toleranceCard);

  const validationCard = document.createElement('details'); validationCard.id = 'manufacturingValidationCard'; validationCard.className = 'card code-card engineering-definition-card';
  validationCard.innerHTML = `<summary>设计与制造校验 <span id="manufacturingValidationSummary">0 条规则</span></summary><div id="validationRuleCards" class="validation-rule-cards"></div>`;
  $('.instance-definition-card').after(validationCard);

  const engineeringCard = document.createElement('details'); engineeringCard.id = 'engineeringPropertiesCard'; engineeringCard.className = 'card code-card engineering-properties-card collapsible-editor-card';
  engineeringCard.innerHTML = `<summary>承载相关属性<span id="engineeringPropertiesState">等待预览</span></summary><div id="engineeringProperties" class="engineering-properties collapsible-card-body"><p class="empty">生成预览后显示自动计算结果。</p></div>`;
  $('.interface-card').after(engineeringCard);

  const contractFields = document.createElement('div'); contractFields.id = 'interfaceContractFields'; contractFields.className = 'interface-contract-fields';
  contractFields.innerHTML = `<label for="interfaceContractType">契约类型<input id="interfaceContractType" autocomplete="off" placeholder="beam-hook-to-column-slot"></label><label for="interfaceContractVersion">契约版本<input id="interfaceContractVersion" value="1.0" autocomplete="off"></label><label for="interfaceContractRole">装配角色<select id="interfaceContractRole"><option value="neutral">中性</option><option value="male">插入端</option><option value="female">接收端</option></select></label><label for="interfaceInstallationDirection">安装方向<select id="interfaceInstallationDirection"><option value="notApplicable">不适用</option><option value="positive">沿接口正向</option><option value="negative">沿接口反向</option><option value="bidirectional">双向</option></select></label><label class="span-2" for="interfaceMateTypes">配合接口类型<input id="interfaceMateTypes" placeholder="column-slot-array，逗号分隔"></label><label class="span-2" for="interfaceCriticalDimensions">关键配合参数<input id="interfaceCriticalDimensions" placeholder="hookPitch, engagementDepth"></label><label class="span-2" for="interfaceCompatibleTemplates">兼容模板<input id="interfaceCompatibleTemplates" placeholder="模板编号，逗号分隔"></label><label class="span-2" for="interfaceRequiredHardware">必需五金<input id="interfaceRequiredHardware" placeholder="安全销，逗号分隔"></label><button id="applyInterfaceContract" class="primary span-2" type="button">更新接口契约</button>`;
  $('#interfaceEditHint').before(contractFields);

  $('#materialType').addEventListener('change', updateMaterialRequirementFromPanel);
  $('#materialSelection').addEventListener('change', updateMaterialRequirementFromPanel);
  $('#materialRequiredProperties').addEventListener('change', updateMaterialRequirementFromPanel);
  $('#addDatum').addEventListener('click', addDatumDefinition);
  $('#addTolerance').addEventListener('click', addCriticalTolerance);
  $('#datumRows').addEventListener('change', updateDatumFromPanel);
  $('#datumRows').addEventListener('click', deleteDatumFromPanel);
  $('#toleranceRows').addEventListener('change', updateToleranceFromPanel);
  $('#toleranceRows').addEventListener('click', deleteToleranceFromPanel);
  $('#validationRuleCards').addEventListener('change', updateValidationRuleFromPanel);
}

function renderMaterialRequirementPanel() {
  const requirement = state.template.materialRequirement;
  const catalog = materialLibraryCatalog();
  const availableTypes = [...new Set(state.materials.map((item) => String(item.type || '').trim()).filter(Boolean))].sort((left, right) => left.localeCompare(right, 'zh-CN'));
  const currentType = requirement.materialType || MATERIAL_TYPE_DEFAULTS[state.template.materialCategory] || '';
  if (currentType && !availableTypes.includes(currentType)) availableTypes.unshift(currentType);
  $('#materialRequirementState').textContent = state.template.materialCategory || '未分类';
  $('#materialType').innerHTML = availableTypes.length
    ? availableTypes.map((type) => `<option value="${escapeHtml(type)}" ${type === currentType ? 'selected' : ''}>${escapeHtml(type)}</option>`).join('')
    : `<option value="${escapeHtml(currentType)}">${escapeHtml(currentType || '原料库暂无类型')}</option>`;
  $('#materialSelection').value = requirement.selection || 'required';
  const mappedKeys = new Set();
  const catalogChoices = catalog.map((definition) => {
    const parameterKey = materialParameterForProperty(definition);
    mappedKeys.add(parameterKey);
    const checked = requirement.requiredProperties.includes(parameterKey);
    return `<label><input type="checkbox" value="${escapeHtml(parameterKey)}" data-library-field="${escapeHtml(definition.field)}" ${checked ? 'checked' : ''}><span>${escapeHtml(definition.label)}<small>原料库 ${escapeHtml(definition.field)} → 参数 ${escapeHtml(parameterKey)} · ${definition.availableCount} 条记录</small></span></label>`;
  });
  const unavailableChoices = requirement.requiredProperties.filter((key) => !mappedKeys.has(key)).map((key) => {
    const rule = state.template.parameters?.[key] || {};
    return `<label class="material-property-unavailable"><input type="checkbox" value="${escapeHtml(key)}" checked><span>${escapeHtml(rule.label || key)}<small>${escapeHtml(key)} · 原料库当前未提供对应字段</small></span></label>`;
  });
  $('#materialRequiredProperties').innerHTML = [...catalogChoices, ...unavailableChoices].join('') || '<span class="empty">原料库当前没有可用于模板映射的属性。</span>';
  $('#materialPropertySource').textContent = `已从原料库 ${state.materials.length} 条记录中提取 ${catalog.length} 个可用属性；勾选后作为实例选择原料时必须提供的快照字段。`;
  $('#materialSelection').querySelector('option[value="none"]').disabled = requirement.requiredProperties.length > 0;
}

function updateMaterialRequirementFromPanel() {
  const checkedInputs = [...$$('#materialRequiredProperties input:checked')];
  let addedParameter = false;
  checkedInputs.forEach((input) => {
    const definition = MATERIAL_LIBRARY_PROPERTY_DEFS.find((item) => item.field === input.dataset.libraryField);
    if (!definition) return;
    const existed = Boolean(state.template.parameters?.[input.value]);
    ensureMaterialParameter({ ...definition, sample: materialLibraryCatalog().find((item) => item.field === definition.field)?.sample }, input.value);
    if (!existed) addedParameter = true;
  });
  state.template.materialRequirement = {
    selection: $('#materialSelection').value,
    materialType: $('#materialType').value || MATERIAL_TYPE_DEFAULTS[state.template.materialCategory] || '待指定原料',
    requiredProperties: checkedInputs.map((input) => input.value),
  };
  syncTemplateJsonEditor();
  if (addedParameter) renderTemplate(false); else renderMaterialRequirementPanel();
  schedulePreview(0); setStatus('原料要求已根据 RuiWare 原料库更新。');
}

function nextDatumId() {
  const used = new Set(state.template.datumDefinitions.map((item) => item.id));
  for (const id of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ') if (!used.has(id)) return id;
  return `D${state.template.datumDefinitions.length + 1}`;
}

function addDatumDefinition() {
  const id = nextDatumId();
  state.template.datumDefinitions.push({ id, label: `基准 ${id}`, type: 'plane', reference: 'geometryOrigin', purpose: 'assembly' });
  syncTemplateJsonEditor(); renderDatumTolerancePanel(); schedulePreview(0);
}

function addCriticalTolerance() {
  const entry = Object.entries(state.template.parameters || {}).find(([, rule]) => ['number', 'integer'].includes(rule.type));
  if (!entry) { setStatus('当前模板没有可关联的数值参数。'); return; }
  const [parameterRef, rule] = entry;
  state.template.criticalTolerances.push({ id: `tol-${parameterRef}-${state.template.criticalTolerances.length + 1}`, label: `${rule.label || parameterRef}公差`, parameterRef, lowerDeviation: -0.1, upperDeviation: 0.1, unit: rule.unit || 'mm', purpose: 'assembly' });
  syncTemplateJsonEditor(); renderDatumTolerancePanel(); schedulePreview(0);
}

function renderDatumTolerancePanel() {
  const datums = state.template.datumDefinitions; const tolerances = state.template.criticalTolerances;
  $('#datumToleranceSummary').textContent = `${datums.length} 个基准 · ${tolerances.length} 项公差`;
  $('#datumRows').innerHTML = datums.length ? datums.map((item, index) => `<div class="definition-row datum-row"><label>编号<input data-datum-index="${index}" data-datum-field="id" value="${escapeHtml(item.id)}"></label><label>名称<input data-datum-index="${index}" data-datum-field="label" value="${escapeHtml(item.label)}"></label><label>类型<select data-datum-index="${index}" data-datum-field="type">${Object.entries(DATUM_TYPE_LABELS).map(([value, label]) => `<option value="${value}" ${item.type === value ? 'selected' : ''}>${label}</option>`).join('')}</select></label><label>引用对象<input data-datum-index="${index}" data-datum-field="reference" value="${escapeHtml(item.reference)}"></label><label>用途<select data-datum-index="${index}" data-datum-field="purpose">${Object.entries(PURPOSE_LABELS).map(([value, label]) => `<option value="${value}" ${item.purpose === value ? 'selected' : ''}>${label}</option>`).join('')}</select></label><button type="button" class="danger definition-delete" data-delete-datum="${index}">删除</button></div>`).join('') : '<p class="empty">尚未定义关键基准。</p>';
  const parameters = Object.entries(state.template.parameters || {}).filter(([, rule]) => ['number', 'integer'].includes(rule.type));
  $('#toleranceRows').innerHTML = tolerances.length ? tolerances.map((item, index) => `<div class="definition-row tolerance-row"><label>名称<input data-tolerance-index="${index}" data-tolerance-field="label" value="${escapeHtml(item.label)}"></label><label>关联参数<select data-tolerance-index="${index}" data-tolerance-field="parameterRef">${parameters.map(([key, rule]) => `<option value="${escapeHtml(key)}" ${item.parameterRef === key ? 'selected' : ''}>${escapeHtml(rule.label || key)}</option>`).join('')}</select></label><label>下偏差<input type="number" step="any" data-tolerance-index="${index}" data-tolerance-field="lowerDeviation" value="${escapeHtml(item.lowerDeviation)}"></label><label>上偏差<input type="number" step="any" data-tolerance-index="${index}" data-tolerance-field="upperDeviation" value="${escapeHtml(item.upperDeviation)}"></label><label>用途<select data-tolerance-index="${index}" data-tolerance-field="purpose">${Object.entries(PURPOSE_LABELS).map(([value, label]) => `<option value="${value}" ${item.purpose === value ? 'selected' : ''}>${label}</option>`).join('')}</select></label><button type="button" class="danger definition-delete" data-delete-tolerance="${index}">删除</button></div>`).join('') : '<p class="empty">尚未定义关键公差。</p>';
}

function updateDatumFromPanel(event) {
  const input = event.target.closest('[data-datum-field]'); if (!input) return;
  state.template.datumDefinitions[Number(input.dataset.datumIndex)][input.dataset.datumField] = input.value.trim();
  syncTemplateJsonEditor(); schedulePreview(0);
}
function deleteDatumFromPanel(event) {
  const button = event.target.closest('[data-delete-datum]'); if (!button) return;
  state.template.datumDefinitions.splice(Number(button.dataset.deleteDatum), 1); syncTemplateJsonEditor(); renderDatumTolerancePanel(); schedulePreview(0);
}
function updateToleranceFromPanel(event) {
  const input = event.target.closest('[data-tolerance-field]'); if (!input) return;
  const tolerance = state.template.criticalTolerances[Number(input.dataset.toleranceIndex)];
  tolerance[input.dataset.toleranceField] = input.type === 'number' ? Number(input.value) : input.value.trim();
  const rule = state.template.parameters?.[tolerance.parameterRef]; if (rule?.unit) tolerance.unit = rule.unit;
  syncTemplateJsonEditor(); schedulePreview(0);
}
function deleteToleranceFromPanel(event) {
  const button = event.target.closest('[data-delete-tolerance]'); if (!button) return;
  state.template.criticalTolerances.splice(Number(button.dataset.deleteTolerance), 1); syncTemplateJsonEditor(); renderDatumTolerancePanel(); schedulePreview(0);
}

function renderValidationRulePanel() {
  const rules = state.validation?.rules || [];
  const manufacturing = rules.filter((rule) => (rule.category || 'design') === 'manufacturing').length;
  const warnings = rules.filter((rule) => (rule.severity || 'error') === 'warning').length;
  $('#manufacturingValidationSummary').textContent = `${rules.length} 条规则 · ${manufacturing} 条制造 · ${warnings} 条警告`;
  $('#validationRuleCards').innerHTML = rules.length ? rules.map((rule, index) => `<article class="validation-rule-card"><div class="validation-rule-head"><b>${escapeHtml(rule.id)}</b><span>${escapeHtml((rule.affectedParameters || []).join(' · ') || '自动识别参数引用')}</span></div><div class="validation-rule-grid"><label>类别<select data-validation-index="${index}" data-validation-field="category">${Object.entries(VALIDATION_CATEGORY_LABELS).map(([value, label]) => `<option value="${value}" ${(rule.category || 'design') === value ? 'selected' : ''}>${label}</option>`).join('')}</select></label><label>级别<select data-validation-index="${index}" data-validation-field="severity"><option value="error" ${(rule.severity || 'error') === 'error' ? 'selected' : ''}>错误</option><option value="warning" ${rule.severity === 'warning' ? 'selected' : ''}>警告</option></select></label><label>适用工序<input data-validation-index="${index}" data-validation-field="process" value="${escapeHtml(rule.process || '')}" placeholder="可留空"></label><label class="span-2">提示信息<input data-validation-index="${index}" data-validation-field="message" value="${escapeHtml(rule.message)}"></label></div><code>${escapeHtml(JSON.stringify(rule.assert))}</code></article>`).join('') : '<p class="empty">当前模板没有校验规则。</p>';
}

function updateValidationRuleFromPanel(event) {
  const input = event.target.closest('[data-validation-field]'); if (!input) return;
  const rule = state.validation.rules[Number(input.dataset.validationIndex)]; const field = input.dataset.validationField;
  if (field === 'process' && !input.value.trim()) delete rule.process; else rule[field] = input.value.trim();
  syncValidationJsonEditor(); renderValidationRulePanel(); schedulePreview(0); setStatus('校验规则属性已更新。');
}

function renderEngineeringProperties(validation) {
  const facts = validation?.geometry;
  if (!facts) { $('#engineeringPropertiesState').textContent = '等待预览'; $('#engineeringProperties').innerHTML = '<p class="empty">生成预览后显示自动计算结果。</p>'; return; }
  const box = facts.boundingBox || {}; const center = facts.centerOfMassMm || [];
  const number = (value, digits = 2) => Number.isFinite(Number(value)) ? Number(value).toLocaleString('zh-CN', { maximumFractionDigits: digits }) : '—';
  const rows = [
    ['体积', `${number(facts.volumeMm3)} mm³`, '几何自动计算'],
    ['表面积', `${number(facts.surfaceAreaMm2)} mm²`, '几何自动计算'],
    ['包围尺寸', `${number(box.sizeX)} × ${number(box.sizeY)} × ${number(box.sizeZ)} mm`, '几何自动计算'],
    ['重心', center.length === 3 ? `${center.map((item) => number(item)).join(', ')} mm` : '—', '几何自动计算'],
    ['实体数量', number(facts.solidCount, 0), 'B-Rep 检查'],
    ['截面属性', '未配置截面求解模型', '不以零值代替'],
    ['构件承载力', '待上级组件校核', '需要跨度与约束条件'],
    ['连接承载力', '待计算或试验依据', '不由几何自动认定'],
  ];
  $('#engineeringPropertiesState').textContent = facts.validBRep ? '自动计算完成' : '需要检查';
  $('#engineeringProperties').innerHTML = `<dl>${rows.map(([label, value, source]) => `<div><dt>${label}</dt><dd><b>${value}</b><small>${source}</small></dd></div>`).join('')}</dl>`;
}

const CONTROL_MODE_LABELS = {
  localOnly: '实例创建时填写',
  optionalParent: '实例填写或上级提供',
  requiredParent: '必须由上级提供',
  materialLibrary: '原料库带入',
  templateFixed: '模板固定',
  computed: '自动计算',
};
const LOCK_STAGE_LABELS = {
  instancePublished: '实例发布后固定',
  componentPublished: '上级装配发布后固定',
  manufacturingReleased: '下发制造后固定',
  never: '不自动冻结',
};
function parameterControlMode(rule) {
  const source = rule.source || 'user';
  if (source === 'material') return 'materialLibrary';
  if (source === 'template') return 'templateFixed';
  if (source === 'computed') return 'computed';
  const binding = rule.bindingPolicy || { componentBindable: false, whenBound: 'notAllowed' };
  if (!binding.componentBindable) return 'localOnly';
  return binding.bindingMode === 'required' ? 'requiredParent' : 'optionalParent';
}
function applyParameterControlMode(rule, mode) {
  if (mode === 'localOnly') {
    rule.bindingPolicy = { componentBindable: false, whenBound: 'notAllowed' };
  } else {
    rule.bindingPolicy = {
      componentBindable: true,
      whenBound: 'parentControlled',
      bindingMode: mode === 'requiredParent' ? 'required' : 'optional',
    };
  }
}
function parameterEffectiveText(rule) {
  const mode = parameterControlMode(rule);
  let text;
  if (mode === 'localOnly') text = '当前状态：实例创建时可填写；上级组件不能覆盖。';
  else if (mode === 'optionalParent') text = '当前状态：未绑定时实例可填写；绑定后由直接上级控制。';
  else if (mode === 'requiredParent') text = '当前状态：装配时必须由直接上级提供；下级实例只读。';
  else if (mode === 'materialLibrary') text = '当前状态：由原料选择带入，实例与组件均不可直接修改。';
  else if (mode === 'templateFixed') text = '当前状态：由模板固定；修改需要创建模板新版本。';
  else text = '当前状态：由编译器根据其他参数自动计算，始终只读。';
  const lockAt = rule.lockPolicy?.lockAt;
  return lockAt ? `${text} ${LOCK_STAGE_LABELS[lockAt] || lockAt}，修改将创建新版本。` : text;
}
function parameterPolicyHtml(rule) {
  const mode = parameterControlMode(rule);
  const lockAt = rule.lockPolicy?.lockAt;
  const lockLabel = lockAt ? LOCK_STAGE_LABELS[lockAt] || lockAt : mode === 'templateFixed' ? '模板版本控制' : mode === 'computed' ? '始终只读' : '';
  return `<div class="param-policy"><span>${escapeHtml(CONTROL_MODE_LABELS[mode])}</span>${lockLabel ? `<span>${escapeHtml(lockLabel)}</span>` : ''}</div>`;
}
function updateParameterStateDisplay(states) {
  state.parameterStates = states || {};
}
function isParameterReference(value, parameterKey) {
  if (Array.isArray(value)) return value.some((item) => isParameterReference(item, parameterKey));
  if (!value || typeof value !== 'object') return false;
  if (Object.keys(value).length === 1 && value.ref === parameterKey) return true;
  if (value.parameterRef === parameterKey) return true;
  return Object.values(value).some((item) => isParameterReference(item, parameterKey));
}
function replaceParameterReferences(value, previousKey, nextKey) {
  if (Array.isArray(value)) { value.forEach((item) => replaceParameterReferences(item, previousKey, nextKey)); return; }
  if (!value || typeof value !== 'object') return;
  if (Object.keys(value).length === 1 && value.ref === previousKey) { value.ref = nextKey; return; }
  if (value.parameterRef === previousKey) value.parameterRef = nextKey;
  Object.values(value).forEach((item) => replaceParameterReferences(item, previousKey, nextKey));
}
function parameterReferenceLocations(bundle, parameterKey) {
  const locations = [];
  Object.entries(bundle.templateJson.parameters || {}).forEach(([key, definition]) => {
    if (key !== parameterKey && isParameterReference(definition, parameterKey)) locations.push(`参数 ${key}`);
  });
  if (isParameterReference(bundle.templateJson.instanceDefinition, parameterKey)) locations.push('实例信息定义');
  [['geometry.json', bundle.geometryJson], ['validation.json', bundle.validationJson], ['interfaces.json', bundle.interfacesJson]].forEach(([name, document]) => {
    if (isParameterReference(document, parameterKey)) locations.push(name);
  });
  return locations;
}
function renderParameterEditor() {
  const editor = $('#parameterEditor'); const key = state.selectedParameterKey; const rule = state.template?.parameters?.[key];
  if (!rule) { editor.classList.add('hidden'); return; }
  editor.classList.remove('hidden');
  $('#parameterLabel').value = rule.label || key;
  $('#parameterKey').value = key;
  const mode = parameterControlMode(rule);
  const control = $('#parameterControlMode');
  if (rule.source === 'user') {
    control.innerHTML = ['localOnly', 'optionalParent', 'requiredParent'].map((value) => `<option value="${value}" ${value === mode ? 'selected' : ''}>${CONTROL_MODE_LABELS[value]}</option>`).join('');
    control.disabled = false;
  } else {
    control.innerHTML = `<option value="${mode}">${CONTROL_MODE_LABELS[mode]}</option>`;
    control.disabled = true;
  }
  const lock = $('#parameterLockAt');
  if (rule.source === 'user' || rule.source === 'material') {
    const lockAt = rule.lockPolicy?.lockAt || 'instancePublished';
    lock.innerHTML = Object.entries(LOCK_STAGE_LABELS).map(([value, label]) => `<option value="${value}" ${value === lockAt ? 'selected' : ''}>${label}</option>`).join('');
    lock.disabled = false;
  } else {
    const label = mode === 'templateFixed' ? '随模板版本固定' : '始终只读';
    lock.innerHTML = `<option>${label}</option>`;
    lock.disabled = true;
  }
  $('#parameterEffectiveState').textContent = parameterEffectiveText(rule);
}
function updateParameterEditorSummary() {
  const rule = state.template?.parameters?.[state.selectedParameterKey];
  if (!rule || !['user', 'material'].includes(rule.source)) return;
  const preview = structuredClone(rule);
  if (rule.source === 'user') applyParameterControlMode(preview, $('#parameterControlMode').value);
  preview.lockPolicy = { ...(preview.lockPolicy || {}), lockAt: $('#parameterLockAt').value, changeAction: 'newRevision' };
  $('#parameterEffectiveState').textContent = parameterEffectiveText(preview);
}
function selectParameter(key) {
  if (!state.template?.parameters?.[key]) return;
  state.selectedParameterKey = key; renderTemplate(false);
}
function confirmParameterEdit() {
  state.selectedParameterKey = '';
  renderTemplate(false);
  setStatus('参数编辑已结束。');
}
function refreshAfterParameterEdit(bundle, selectedKey = '') {
  state.template = bundle.templateJson; state.geometry = bundle.geometryJson; state.validation = bundle.validationJson; state.interfaceRules = bundle.interfacesJson;
  state.selectedParameterKey = selectedKey; renderTemplate(false); schedulePreview(0);
}
function applyParameterEdit() {
  const previousKey = state.selectedParameterKey; const nextKey = $('#parameterKey').value.trim(); const label = $('#parameterLabel').value.trim();
  const bundle = collectBundle(); const definitions = bundle.templateJson.parameters || {};
  if (!definitions[previousKey]) throw new Error('当前参数已不存在，请重新选择。');
  if (!/^[a-z][A-Za-z0-9]{0,127}$/.test(nextKey)) throw new Error('参数 ID 必须以小写字母开头，只能使用字母和数字，且最长 128 个字符。');
  if (label.length > 200) throw new Error('参数显示名称不能超过 200 个字符。');
  if (nextKey !== previousKey && definitions[nextKey]) throw new Error(`参数 ID ${nextKey} 已存在。`);
  const rule = definitions[previousKey];
  if (label) rule.label = label; else delete rule.label;
  if (rule.source === 'user' || rule.source === 'material') {
    if (rule.source === 'user') applyParameterControlMode(rule, $('#parameterControlMode').value);
    rule.lockPolicy = { ...(rule.lockPolicy || {}), lockAt: $('#parameterLockAt').value, changeAction: 'newRevision' };
  }
  if (nextKey !== previousKey) {
    bundle.templateJson.parameters = Object.fromEntries(Object.entries(definitions).map(([key, definition]) => [key === previousKey ? nextKey : key, definition]));
    [bundle.templateJson.parameters, bundle.templateJson.instanceDefinition, bundle.geometryJson, bundle.validationJson, bundle.interfacesJson].forEach((document) => replaceParameterReferences(document, previousKey, nextKey));
  }
  refreshAfterParameterEdit(bundle, nextKey); setStatus(`参数 ${previousKey} 已更新为 ${nextKey}，正在重新生成预览。`);
}
function deleteParameter() {
  const parameterKey = state.selectedParameterKey; const bundle = collectBundle();
  if (!bundle.templateJson.parameters?.[parameterKey]) throw new Error('当前参数已不存在，请重新选择。');
  const locations = parameterReferenceLocations(bundle, parameterKey);
  if (locations.length) throw new Error(`参数 ${parameterKey} 仍被 ${locations.join('、')} 引用，不能删除。请先迁移或删除这些引用。`);
  if (!window.confirm(`删除参数 ${parameterKey}？此操作会在保存草稿后写入模板版本。`)) return;
  delete bundle.templateJson.parameters[parameterKey];
  refreshAfterParameterEdit(bundle); setStatus(`参数 ${parameterKey} 已删除，正在重新生成预览。`);
}
function processingRouteHtml(section) {
  const route = section.routeDefinition; if (!route) return '';
  const options = [...new Set([...INSTANCE_PROCESS_OPTIONS, ...route.requiredProcesses, ...route.alternativeProcesses])];
  const checks = (group, selected) => options.map((item) => `<label><input type="checkbox" data-route-process="${group}" value="${escapeHtml(item)}" ${selected.includes(item) ? 'checked' : ''}>${escapeHtml(item)}</label>`).join('');
  return `<div id="processingRouteEditor" class="processing-route-editor"><div class="route-grid"><label>路线编号<input data-route-field="routeId" value="${escapeHtml(route.routeId)}" spellcheck="false"></label><label>路线名称<input data-route-field="name" value="${escapeHtml(route.name)}"></label></div><fieldset class="compact-fieldset"><legend>必需工序</legend><div class="choice-chips">${checks('requiredProcesses', route.requiredProcesses)}</div></fieldset><fieldset class="compact-fieldset"><legend>可替代工序</legend><div class="choice-chips">${checks('alternativeProcesses', route.alternativeProcesses)}</div></fieldset></div>`;
}

function updateProcessingRouteFromPanel(event) {
  const route = ensureInstanceDefinition(state.template).processing.routeDefinition;
  const field = event.target.closest('[data-route-field]');
  if (field) {
    let value = field.value.trim();
    if (field.dataset.routeField === 'routeId') value = value.toLowerCase().replace(/[^a-z0-9-]/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '');
    if (!value) { setStatus('制造路线编号和名称不能为空。'); return; }
    if (field.dataset.routeField === 'routeId' && !/^[a-z][a-z0-9-]{1,63}$/.test(value)) { setStatus('路线编号需以字母开头，至少 2 位，仅使用小写字母、数字和连字符。'); return; }
    route[field.dataset.routeField] = value; field.value = value;
  }
  const process = event.target.closest('[data-route-process]');
  if (process) {
    if (process.checked) {
      const other = process.dataset.routeProcess === 'requiredProcesses' ? 'alternativeProcesses' : 'requiredProcesses';
      const duplicate = $(`[data-route-process="${other}"][value="${CSS.escape(process.value)}"]`); if (duplicate) duplicate.checked = false;
    }
    route.requiredProcesses = [...$$('[data-route-process="requiredProcesses"]:checked')].map((input) => input.value);
    route.alternativeProcesses = [...$$('[data-route-process="alternativeProcesses"]:checked')].map((input) => input.value);
  }
  syncTemplateJsonEditor(); schedulePreview(0); setStatus('加工制造路线已更新。');
}

function renderInstanceDefinition() {
  const definition = ensureInstanceDefinition(state.template);
  $('#instanceSections').innerHTML = INSTANCE_SECTION_ORDER.map((key) => {
    const section = definition[key];
    const fieldCount = section?.fields?.length || 0;
    const summary = key === 'processing' && section.routeDefinition ? `${section.routeDefinition.name} · ${section.routeDefinition.requiredProcesses.length} 个必需工序` : section?.collection ? `最多 ${section.maxItems ?? '多'} 项` : key === 'attachments' ? `${fieldCount} 类附件` : `${fieldCount} 个字段`;
    return `<details class="instance-section">
      <summary><span>${escapeHtml(section?.label || INSTANCE_SECTION_LABELS[key])}</span><span class="instance-section-summary">${escapeHtml(summary)}</span></summary>
      ${key === 'processing' ? processingRouteHtml(section) : ''}
      <textarea data-instance-section="${key}" aria-label="${escapeHtml(INSTANCE_SECTION_LABELS[key])}实例字段定义" spellcheck="false">${escapeHtml(JSON.stringify(section || {}, null, 2))}</textarea>
    </details>`;
  }).join('');
  $('#processingRouteEditor')?.addEventListener('change', updateProcessingRouteFromPanel);
  $$('[data-instance-section]').forEach((editor) => editor.addEventListener('change', () => {
    try {
      const section = JSON.parse(editor.value || '{}');
      ensureInstanceDefinition(state.template)[editor.dataset.instanceSection] = section;
      normalizeTemplateEngineering(state.template);
      $('#templateJson').value = JSON.stringify(state.template, null, 2);
      renderInstanceDefinition();
      schedulePreview(0);
      setStatus(`${INSTANCE_SECTION_LABELS[editor.dataset.instanceSection]}实例信息定义已更新。`);
    } catch (error) {
      setStatus(`${INSTANCE_SECTION_LABELS[editor.dataset.instanceSection]}分区不是有效 JSON：${error.message}`);
      editor.focus();
    }
  }));
}
function parameterCardHtml(key, rule) {
  const source = rule.source || 'user';
  const attribute = source === 'user' ? `data-param="${escapeHtml(key)}"` : source === 'material' ? `data-material="${escapeHtml(key)}" readonly aria-readonly="true"` : source === 'template' ? `data-default="${escapeHtml(key)}"` : 'disabled';
  const value = source === 'computed' ? '由表达式计算' : (rule.default ?? '');
  const sourceLabel = { user: '实例输入', material: '原料库', template: '模板固定', computed: '自动计算' }[source] || source;
  return `<div class="param ${source === 'material' ? 'material-param' : ''} ${key === state.selectedParameterKey ? 'active' : ''}"><label>${escapeHtml(rule.label || key)}<small>${escapeHtml(rule.unit || '')} · ${escapeHtml(key)} · ${escapeHtml(sourceLabel)}</small></label><div class="param-value"><input ${attribute} value="${escapeHtml(value)}" title="source=${escapeHtml(source)}"><button class="param-edit" type="button" data-edit-param="${escapeHtml(key)}">编辑</button></div>${parameterPolicyHtml(rule)}</div>`;
}
function parameterGroupHtml(id, label, entries) {
  if (!entries.length) return '';
  return `<section class="parameter-group" data-parameter-group="${id}"><div class="parameter-group-head"><b>${label}</b><span>${entries.length}</span></div><div class="parameter-grid">${entries.map(([key, rule]) => parameterCardHtml(key, rule)).join('')}</div></section>`;
}
function renderTemplate(schedule = true) {
  const template = state.template;
  normalizeTemplateEngineering(template);
  const materialCategory = ensureMaterialCategoryControl();
  if (!MATERIAL_CATEGORIES.includes(template.materialCategory)) template.materialCategory = '板材';
  $('#templateId').value = template.templateId || '';
  $('#templateName').value = template.name || '';
  $('#version').value = template.templateVersion || '1.0.0';
  $('#category').innerHTML = Object.keys(state.categories).map((key) => `<option ${key === template.category ? 'selected' : ''}>${escapeHtml(key)}</option>`).join('');
  renderSubCategory();
  materialCategory.innerHTML = MATERIAL_CATEGORIES.map((item) => `<option ${item === template.materialCategory ? 'selected' : ''}>${item}</option>`).join('');
  $('#templateJson').value = JSON.stringify(template, null, 2);
  $('#geometryJson').value = JSON.stringify(state.geometry || {}, null, 2);
  $('#validationJson').value = JSON.stringify(state.validation || {}, null, 2);
  $('#interfacesJson').value = JSON.stringify(state.interfaceRules || {}, null, 2);
  const parameterEntries = Object.entries(template.parameters || {});
  const configurable = parameterEntries.filter(([, rule]) => rule.source !== 'material');
  const materialControlled = parameterEntries.filter(([, rule]) => rule.source === 'material');
  $('#geometryParameterSummary').textContent = `${parameterEntries.length} 个参数 · ${materialControlled.length} 个原料映射`;
  $('#parameters').innerHTML = [
    parameterGroupHtml('configurable', '可配置与派生参数', configurable),
    parameterGroupHtml('material', '由原料确定的参数', materialControlled),
  ].join('') || '<p class="empty">暂无几何参数</p>';
  $$('[data-param],[data-material],[data-default]').forEach((input) => input.addEventListener('input', () => schedulePreview()));
  $$('[data-edit-param]').forEach((button) => button.addEventListener('click', () => selectParameter(button.dataset.editParam)));
  renderParameterEditor();
  renderInstanceDefinition();
  renderMaterialRequirementPanel();
  renderDatumTolerancePanel();
  renderValidationRulePanel();
  renderEngineeringProperties();
  if (schedule) schedulePreview(50);
}

function renderSubCategory() {
  const selected = state.template?.subCategory || '';
  const options = state.categories[$('#category').value] || [];
  $('#subCategory').innerHTML = options.map((item) => `<option ${item === selected ? 'selected' : ''}>${escapeHtml(item)}</option>`).join('');
}

function collectTemplate() {
  let template;
  try { template = JSON.parse($('#templateJson').value || '{}'); } catch (error) { throw new Error(`template.json 不是有效 JSON：${error.message}`); }
  Object.assign(template, { templateId: $('#templateId').value.trim(), name: $('#templateName').value.trim(), category: $('#category').value, subCategory: $('#subCategory').value, materialCategory: $('#materialCategory').value, templateVersion: $('#version').value.trim() });
  template.parameters ||= {};
  $$('[data-param]').forEach((input) => { if (template.parameters[input.dataset.param]) template.parameters[input.dataset.param].default = fieldValue(input); });
  $$('[data-material]').forEach((input) => { if (template.parameters[input.dataset.material]) template.parameters[input.dataset.material].default = fieldValue(input); });
  $$('[data-default]').forEach((input) => { if (template.parameters[input.dataset.default]) template.parameters[input.dataset.default].default = fieldValue(input); });
  const instanceDefinition = ensureInstanceDefinition(template);
  $$('[data-instance-section]').forEach((editor) => {
    try { instanceDefinition[editor.dataset.instanceSection] = JSON.parse(editor.value || '{}'); }
    catch (error) { throw new Error(`${INSTANCE_SECTION_LABELS[editor.dataset.instanceSection]}实例信息定义不是有效 JSON：${error.message}`); }
  });
  return template;
}

function parseEditor(id, filename) {
  try { return JSON.parse($(id).value || '{}'); } catch (error) { throw new Error(`${filename} 不是有效 JSON：${error.message}`); }
}
function collectBundle() {
  const templateJson = collectTemplate();
  const bundle = {
    templateJson,
    geometryJson: parseEditor('#geometryJson', 'geometry.json'),
    validationJson: parseEditor('#validationJson', 'validation.json'),
    interfacesJson: parseEditor('#interfacesJson', 'interfaces.json'),
  };
  state.template = templateJson; state.geometry = bundle.geometryJson; state.validation = bundle.validationJson; state.interfaceRules = bundle.interfacesJson;
  return bundle;
}

function schedulePreview(delay = 550) { clearTimeout(state.previewTimer); state.previewTimer = setTimeout(() => { if (!state.verifying) refreshPreview().catch(showPreviewError); }, delay); }
function showPreviewError(error) {
  $('#previewState').textContent = '预览生成失败';
  if (!state.viewer) $('#viewer').innerHTML = `<div class="viewer-error"><b>无法生成临时 GLB</b><span>${escapeHtml(error.message)}</span><small>请检查四份 JSON 的 Schema、参数引用和失败节点。</small></div>`;
  $('#log').textContent = error.message; setStatus(`预览失败：${error.message}`);
}
async function refreshPreview() {
  if (!state.template || state.verifying) return;
  const sequence = ++state.previewSequence; $('#previewState').textContent = '正在生成临时 GLB…';
  $('#assets').innerHTML = '';
  try {
    const bundle = collectBundle();
    const result = await api('/api/preview', { bundle, parameters: currentParameters(), material: currentMaterial() });
    if (sequence !== state.previewSequence) return;
    updateParameterStateDisplay(result.parameterStates);
    renderEngineeringProperties(result.validation);
    $('#log').textContent = result.stdout || '临时 GLB 已生成并完成校验。';
    await loadGlb(`${result.glb}?v=${Date.now()}`, { interfaceDocument: result.interfaceDocument, preserveView: !state.resetViewOnNextLoad });
    if (sequence !== state.previewSequence) return;
    state.resetViewOnNextLoad = false;
    $('#previewState').textContent = `编译器 GLB · ${Math.round(result.expiresIn / 60)} 分钟后清理`; setStatus('可信编译器已从当前几何图生成并加载 GLB。');
  } catch (error) {
    if (sequence === state.previewSequence) throw error;
  }
}
function renderVerificationAssets(result) {
  const assets = [
    ['下载 STEP', result.step], ['校验报告', result.reportUrl], ['接口 JSON', result.interfaces], ['CAD 快照', result.cad?.snapshot],
  ].filter(([, url]) => url);
  $('#assets').innerHTML = assets.map(([label, url]) => `<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(label)}</a>`).join('');
}
async function verifyModel() {
  if (!state.template || state.verifying) return;
  const sequence = ++state.previewSequence;
  const button = $('#verifyModel'); state.verifying = true; button.disabled = true;
  $('#previewState').textContent = '正在生成真实模型并校验…'; $('#assets').innerHTML = '';
  try {
    const bundle = collectBundle();
    const result = await api('/api/verify', { bundle, parameters: currentParameters(), material: currentMaterial() });
    if (sequence !== state.previewSequence) return;
    if (!result.ok || !result.glb) throw new Error(result.stderr || result.stdout || '正式实例命令未产生有效 STEP 和 GLB。');
    updateParameterStateDisplay(result.parameterStates);
    renderEngineeringProperties(result.report);
    const reportState = result.report?.allPassed === false || result.report?.validation?.allPassed === false ? '参数校验未通过' : '正式模型已生成';
    $('#log').textContent = [result.stdout, result.stderr, result.cad?.inspection].filter(Boolean).join('\n\n') || reportState;
    await loadGlb(`${result.glb}?v=${Date.now()}`, { interfaceDocument: result.interfaceDocument, preserveView: true });
    if (sequence !== state.previewSequence) return;
    renderVerificationAssets(result);
    $('#previewState').textContent = `真实模型验证 · ${result.cad?.ok ? 'STEP 已校验' : 'STEP 已生成'}`;
    setStatus(`${reportState}；此临时产物会在下次预览或真实模型验证时自动删除。`);
  } finally {
    state.verifying = false;
    if (sequence === state.previewSequence) button.disabled = false;
  }
}
function disposeViewer() {
  if (!state.viewer) return;
  cancelAnimationFrame(state.viewer.frame); state.viewer.observer?.disconnect(); state.viewer.controls.dispose(); state.viewer.renderer.dispose();
  const geometries = new Set(); const materials = new Set();
  state.viewer.scene.traverse((node) => {
    if (node.geometry) geometries.add(node.geometry);
    (Array.isArray(node.material) ? node.material : [node.material]).filter(Boolean).forEach((material) => materials.add(material));
  });
  geometries.forEach((geometry) => geometry.dispose());
  materials.forEach((material) => { material.map?.dispose(); material.dispose(); });
  state.viewer = null;
}
function clamp(value, min, max) { return Math.min(max, Math.max(min, value)); }
function viewerPoint(event) {
  const rect = $('#viewer').getBoundingClientRect();
  return { x: clamp(event.clientX - rect.left, 0, rect.width), y: clamp(event.clientY - rect.top, 0, rect.height) };
}
function selectionBox() {
  const { start, end } = state.boxZoom;
  if (!start || !end) return null;
  return { x: Math.min(start.x, end.x), y: Math.min(start.y, end.y), width: Math.abs(end.x - start.x), height: Math.abs(end.y - start.y) };
}
function ensureZoomRect() {
  let rect = $('#viewer .box-zoom-rect');
  if (!rect) { rect = document.createElement('div'); rect.className = 'box-zoom-rect hidden'; $('#viewer').append(rect); }
  return rect;
}
function updateZoomRect() {
  const box = selectionBox(); const overlay = ensureZoomRect();
  if (!box || !state.boxZoom.dragging) { overlay.classList.add('hidden'); return; }
  Object.assign(overlay.style, { left: `${box.x}px`, top: `${box.y}px`, width: `${box.width}px`, height: `${box.height}px` });
  overlay.classList.remove('hidden');
}
function setBoxZoom(enabled) {
  state.boxZoom.enabled = enabled; state.boxZoom.dragging = false; state.boxZoom.start = null; state.boxZoom.end = null;
  $('#boxZoom').classList.toggle('active', enabled); $('#viewer').classList.toggle('box-zoom-mode', enabled);
  if (state.viewer) state.viewer.controls.enabled = !enabled;
  updateZoomRect();
  setStatus(enabled ? '框选放大已开启：在三维窗口拖出矩形后松开。' : '框选放大已关闭。');
}
function pickZoomTarget(x, y) {
  const viewer = state.viewer; const host = $('#viewer');
  const pointer = new THREE.Vector2((x / Math.max(host.clientWidth, 1)) * 2 - 1, -(y / Math.max(host.clientHeight, 1)) * 2 + 1);
  const raycaster = new THREE.Raycaster(); raycaster.setFromCamera(pointer, viewer.camera);
  const hits = raycaster.intersectObjects(viewer.model.children, true).filter((hit) => hit.object.isMesh);
  if (hits[0]) return hits[0].point.clone();
  const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(viewer.camera.getWorldDirection(new THREE.Vector3()), viewer.controls.target);
  return raycaster.ray.intersectPlane(plane, new THREE.Vector3()) || viewer.controls.target.clone();
}
function applyBoxZoom(box) {
  const viewer = state.viewer; const host = $('#viewer');
  if (!viewer || !box || box.width < 10 || box.height < 10) return;
  const target = pickZoomTarget(box.x + box.width / 2, box.y + box.height / 2);
  const ratio = Math.max(box.width / Math.max(host.clientWidth, 1), box.height / Math.max(host.clientHeight, 1));
  const factor = clamp(1 / Math.max(ratio, 0.05), 1.2, 8);
  const direction = viewer.camera.position.clone().sub(viewer.controls.target).normalize();
  const distance = Math.max(viewer.camera.position.distanceTo(viewer.controls.target) / factor, viewer.radius * 0.02);
  viewer.controls.target.copy(target);
  viewer.camera.position.copy(target).add(direction.multiplyScalar(distance));
  viewer.camera.near = Math.max(distance / 1000, 0.001); viewer.camera.far = Math.max(viewer.radius * 100, distance * 20); viewer.camera.updateProjectionMatrix();
  viewer.camera.lookAt(target); viewer.controls.update();
  setStatus('已放大到框选区域。');
}
function beginBoxZoom(event) {
  if (!state.boxZoom.enabled || !state.viewer || event.button !== 0) return;
  event.preventDefault(); $('#viewer').setPointerCapture(event.pointerId);
  state.boxZoom.dragging = true; state.boxZoom.pointerId = event.pointerId; state.boxZoom.start = viewerPoint(event); state.boxZoom.end = state.boxZoom.start;
  state.viewer.controls.enabled = false; updateZoomRect();
}
function moveBoxZoom(event) {
  if (!state.boxZoom.dragging || event.pointerId !== state.boxZoom.pointerId) return;
  event.preventDefault(); state.boxZoom.end = viewerPoint(event); updateZoomRect();
}
function finishBoxZoom(event) {
  if (!state.boxZoom.dragging || event.pointerId !== state.boxZoom.pointerId) return;
  event.preventDefault(); const box = selectionBox();
  state.boxZoom.dragging = false; state.boxZoom.pointerId = null; updateZoomRect(); applyBoxZoom(box);
}
function normalizePreviewMaterials(root) {
  const oldMaterials = new Set();
  const material = new THREE.MeshStandardMaterial({ color: 0xaebdcc, metalness: 0.16, roughness: 0.58 });
  root.traverse((node) => {
    if (!node.isMesh) return;
    (Array.isArray(node.material) ? node.material : [node.material]).filter(Boolean).forEach((item) => oldMaterials.add(item));
    node.material = material;
  });
  oldMaterials.forEach((item) => item.dispose());
}
function createTextSprite(text, color, height) {
  const value = String(text || '').length > 30 ? `${String(text).slice(0, 29)}…` : String(text || '');
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(80, Math.min(640, value.length * 25 + 40)); canvas.height = 72;
  const context = canvas.getContext('2d');
  context.fillStyle = 'rgba(7, 18, 32, 0.78)'; context.fillRect(0, 0, canvas.width, canvas.height);
  context.strokeStyle = color; context.lineWidth = 3; context.strokeRect(1.5, 1.5, canvas.width - 3, canvas.height - 3);
  context.fillStyle = color; context.font = 'bold 34px Microsoft YaHei, Arial, sans-serif'; context.textAlign = 'center'; context.textBaseline = 'middle'; context.fillText(value, canvas.width / 2, canvas.height / 2 + 1);
  const texture = new THREE.CanvasTexture(canvas); texture.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false });
  const sprite = new THREE.Sprite(material); sprite.scale.set(height * canvas.width / canvas.height, height, 1); sprite.renderOrder = 20;
  return sprite;
}
function buildAxesOverlay(length, labelHeight) {
  const group = new THREE.Group(); const axes = new THREE.AxesHelper(length); group.add(axes);
  [['X', 0xff6b6b, [length * 1.12, 0, 0]], ['Y', 0x65d48a, [0, length * 1.12, 0]], ['Z', 0x63a8ff, [0, 0, length * 1.12]]].forEach(([name, color, position]) => {
    const label = createTextSprite(name, `#${color.toString(16).padStart(6, '0')}`, labelHeight); label.position.set(...position); group.add(label);
  });
  return group;
}
function interfaceVector(values, position = false) {
  const scale = position ? 0.001 : 1;
  return new THREE.Vector3(Number(values?.[0] || 0) * scale, Number(values?.[1] || 0) * scale, Number(values?.[2] || 0) * scale);
}
function addInterfaceOrigin(group, origin, markerRadius, color) {
  const marker = new THREE.Mesh(new THREE.SphereGeometry(markerRadius, 12, 8), new THREE.MeshBasicMaterial({ color, depthTest: false }));
  marker.position.copy(origin); marker.renderOrder = 12; group.add(marker);
}
function buildInterfaceOverlay(interfaceDocument, size, radius) {
  const group = new THREE.Group(); const items = Array.isArray(interfaceDocument?.interfaces) ? interfaceDocument.interfaces : [];
  const dimensions = [size.x, size.y, size.z].filter((value) => value > radius * 1e-6).sort((left, right) => left - right);
  const detailScale = Math.max(dimensions[Math.min(1, dimensions.length - 1)] || radius * 0.1, radius * 0.02, 0.002);
  const markerRadius = Math.max(detailScale * 0.04, radius * 0.002, 0.0008);
  const directionLength = Math.max(detailScale * 1.8, radius * 0.08);
  const planeSize = Math.max(detailScale * 1.5, radius * 0.04);
  items.forEach((item) => {
    const itemGroup = new THREE.Group(); itemGroup.userData.interfaceId = item.id;
    const origin = interfaceVector(item.origin, true); const type = item.type;
    if (type === 'point') {
      addInterfaceOrigin(itemGroup, origin, markerRadius, 0xffc857);
    } else if (type === 'axis') {
      addInterfaceOrigin(itemGroup, origin, markerRadius, 0xffc857);
      itemGroup.add(new THREE.ArrowHelper(interfaceVector(item.axis).normalize(), origin, directionLength, 0xffc857, directionLength * 0.16, directionLength * 0.08));
    } else if (type === 'plane') {
      addInterfaceOrigin(itemGroup, origin, markerRadius, 0x54d2d2);
      const geometry = new THREE.PlaneGeometry(planeSize, planeSize);
      const plane = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ color: 0x54d2d2, transparent: true, opacity: 0.22, side: THREE.DoubleSide, depthWrite: false }));
      plane.position.copy(origin); plane.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), interfaceVector(item.normal).normalize()); itemGroup.add(plane);
      const outline = new THREE.LineSegments(new THREE.EdgesGeometry(geometry), new THREE.LineBasicMaterial({ color: 0x9ef1ef })); outline.position.copy(origin); outline.quaternion.copy(plane.quaternion); itemGroup.add(outline);
    } else if (type === 'frame') {
      addInterfaceOrigin(itemGroup, origin, markerRadius, 0xffffff);
      const xDirection = interfaceVector(item.xDirection).normalize(); const zDirection = interfaceVector(item.normal).normalize(); const yDirection = zDirection.clone().cross(xDirection).normalize();
      [[xDirection, 0xff6b6b], [yDirection, 0x65d48a], [zDirection, 0x63a8ff]].forEach(([direction, color]) => itemGroup.add(new THREE.ArrowHelper(direction, origin, directionLength, color, directionLength * 0.16, directionLength * 0.08)));
    }
    group.add(itemGroup);
  });
  group.userData.interfaceCount = items.length;
  return group;
}
function resolvedInterfaces() { return Array.isArray(state.interfaceDocument?.interfaces) ? state.interfaceDocument.interfaces : []; }
function resetInterfaceSelection() {
  state.interfaceDocument = null; state.selectedInterfaceId = ''; $('#interfaces').checked = false;
  if (state.viewer?.interfaceGroup) state.viewer.interfaceGroup.visible = false;
  renderInterfaceList();
}
function interfaceRenameTarget(interfaceId) {
  const document = state.interfaceRules;
  if (!document || !interfaceId) return null;
  const staticInterface = (document.interfaces || []).find((item) => item.id === interfaceId);
  if (staticInterface) return { definition: staticInterface, field: 'id', kind: 'static', value: staticInterface.id };
  const pattern = (document.patterns || []).find((item) => interfaceId.startsWith(`${item.idPrefix}.`));
  return pattern ? { definition: pattern, field: 'idPrefix', kind: 'pattern', value: pattern.idPrefix } : null;
}
function ensureInterfaceDetails() {
  let host = $('#interfaceDetails');
  if (!host) {
    host = document.createElement('div'); host.id = 'interfaceDetails'; host.className = 'interface-details hidden';
    $('#interfaceEditor').before(host);
  }
  return host;
}
function interfaceVectorText(values) { return (values || []).map((value) => Number(value).toFixed(2)).join(', '); }
function renderInterfaceDetails() {
  const host = ensureInterfaceDetails(); const item = resolvedInterfaces().find((entry) => entry.id === state.selectedInterfaceId);
  if (!item) { host.classList.add('hidden'); host.innerHTML = ''; return; }
  const contract = item.contract;
  const details = [
    ['接口名称', item.id],
    ['类型', item.type],
    ['坐标 (mm)', interfaceVectorText(item.origin)],
    ...(item.axis ? [['轴向', interfaceVectorText(item.axis)]] : []),
    ...(item.normal ? [['法向', interfaceVectorText(item.normal)]] : []),
    ...(item.xDirection ? [['X 方向', interfaceVectorText(item.xDirection)]] : []),
    ['用途', Array.isArray(item.usage) && item.usage.length ? item.usage.join(' / ') : '未声明用途'],
    ...(item.description ? [['说明', item.description]] : []),
    ...(contract ? [['契约类型', `${contract.interfaceType} · v${contract.version}`], ['装配角色', contract.role], ['配合接口', contract.mateTypes.join(' / ') || '未限定'], ['安装方向', contract.installationDirection], ['关键参数', (contract.criticalDimensions || []).join(' / ') || '未声明']] : []),
  ];
  host.classList.remove('hidden');
  host.innerHTML = `<dl>${details.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join('')}</dl>`;
}
function renderInterfaceEditor() {
  const editor = $('#interfaceEditor'); const item = resolvedInterfaces().find((entry) => entry.id === state.selectedInterfaceId);
  const target = interfaceRenameTarget(state.selectedInterfaceId);
  if (!item || !target) { editor.classList.add('hidden'); return; }
  editor.classList.remove('hidden');
  $('#interfaceName').value = target.value;
  $('#interfaceNameLabel').childNodes[0].nodeValue = target.kind === 'pattern' ? '接口名称前缀' : '接口名称';
  $('#interfaceEditHint').textContent = target.kind === 'pattern' ? `阵列接口 ${item.id} 使用此前缀；更新后会统一修改该阵列的全部接口名称。` : '更新后会写入 interfaces.json，并重新生成预览。';
  const contract = target.definition.contract || {};
  $('#interfaceContractType').value = contract.interfaceType || '';
  $('#interfaceContractVersion').value = contract.version || '1.0';
  $('#interfaceContractRole').value = contract.role || 'neutral';
  $('#interfaceInstallationDirection').value = contract.installationDirection || 'notApplicable';
  $('#interfaceMateTypes').value = (contract.mateTypes || []).join(', ');
  $('#interfaceCriticalDimensions').value = (contract.criticalDimensions || []).join(', ');
  $('#interfaceCompatibleTemplates').value = (contract.compatibleTemplates || []).join(', ');
  $('#interfaceRequiredHardware').value = (contract.requiredHardware || []).join(', ');
}
function renderInterfaceList() {
  const host = $('#interfaceList'); const items = resolvedInterfaces();
  const selectedExists = items.some((item) => item.id === state.selectedInterfaceId);
  if (!selectedExists) state.selectedInterfaceId = '';
  $('#interfaceListState').textContent = items.length ? `${items.length} 个已求值接口` : '当前模型没有接口';
  if (!items.length) { host.innerHTML = '<p class="empty">当前模型没有接口定义。</p>'; renderInterfaceDetails(); renderInterfaceEditor(); return; }
  host.innerHTML = items.map((item) => `<div class="interface-list-item ${item.id === state.selectedInterfaceId ? 'active' : ''}"><button type="button" class="interface-select" data-interface-id="${escapeHtml(item.id)}"><b>${escapeHtml(item.id)}</b></button><div class="interface-list-actions"><button type="button" data-rename-interface="${escapeHtml(item.id)}">重命名</button><button type="button" class="danger" data-delete-interface="${escapeHtml(item.id)}">删除</button></div></div>`).join('');
  host.querySelectorAll('[data-interface-id]').forEach((button) => button.addEventListener('click', () => selectInterface(button.dataset.interfaceId)));
  host.querySelectorAll('[data-rename-interface]').forEach((button) => button.addEventListener('click', () => beginInterfaceRename(button.dataset.renameInterface)));
  host.querySelectorAll('[data-delete-interface]').forEach((button) => button.addEventListener('click', () => deleteInterfaceById(button.dataset.deleteInterface)));
  renderInterfaceDetails(); renderInterfaceEditor();
}
function updateInterfaceSelection() {
  const group = state.viewer?.interfaceGroup;
  if (!group) return;
  group.children.forEach((itemGroup) => { itemGroup.visible = itemGroup.userData.interfaceId === state.selectedInterfaceId; });
}
function selectInterface(interfaceId) {
  if (!resolvedInterfaces().some((item) => item.id === interfaceId)) return;
  state.selectedInterfaceId = interfaceId; $('#interfaces').checked = true;
  updateInterfaceSelection(); setInterfacesVisible(true); renderInterfaceList();
}
function beginInterfaceRename(interfaceId) {
  selectInterface(interfaceId);
  requestAnimationFrame(() => $('#interfaceName').focus());
}
function applyInterfaceName() {
  const target = interfaceRenameTarget(state.selectedInterfaceId); const name = $('#interfaceName').value.trim();
  if (!target) return;
  const remainingCharacters = target.kind === 'pattern' ? 120 : 127;
  if (!new RegExp(`^[A-Za-z][A-Za-z0-9._-]{0,${remainingCharacters}}$`).test(name)) {
    throw new Error(`接口名称必须以字母开头，只能使用字母、数字、句点、下划线或连字符，且最长 ${remainingCharacters + 1} 个字符。`);
  }
  const suffix = target.kind === 'pattern' ? state.selectedInterfaceId.slice(target.value.length) : '';
  target.definition[target.field] = name; state.selectedInterfaceId = `${name}${suffix}`;
  $('#interfacesJson').value = JSON.stringify(state.interfaceRules, null, 2);
  renderInterfaceList(); schedulePreview(0); setStatus('接口名称已更新，正在重新生成预览。');
}
function applyInterfaceContract() {
  const target = interfaceRenameTarget(state.selectedInterfaceId); if (!target) throw new Error('请先选择可编辑接口。');
  const interfaceType = $('#interfaceContractType').value.trim(); const version = $('#interfaceContractVersion').value.trim();
  if (!/^[a-z][a-z0-9.-]{1,127}$/.test(interfaceType)) throw new Error('契约类型必须使用小写字母、数字、点或连字符，并以字母开头。');
  if (!/^[0-9]+\.[0-9]+$/.test(version)) throw new Error('契约版本格式应为 1.0。');
  const criticalDimensions = splitList($('#interfaceCriticalDimensions').value);
  const unknown = criticalDimensions.filter((key) => !state.template.parameters?.[key]);
  if (unknown.length) throw new Error(`关键配合参数未定义：${unknown.join('、')}`);
  const compatibleTemplates = splitList($('#interfaceCompatibleTemplates').value);
  if (compatibleTemplates.some((id) => !/^[a-z0-9][a-z0-9-]{1,63}$/.test(id))) throw new Error('兼容模板编号格式无效。');
  target.definition.contract = {
    interfaceType,
    version,
    role: $('#interfaceContractRole').value,
    mateTypes: splitList($('#interfaceMateTypes').value),
    installationDirection: $('#interfaceInstallationDirection').value,
    ...(criticalDimensions.length ? { criticalDimensions } : {}),
    ...(compatibleTemplates.length ? { compatibleTemplates } : {}),
    ...(splitList($('#interfaceRequiredHardware').value).length ? { requiredHardware: splitList($('#interfaceRequiredHardware').value) } : {}),
  };
  syncInterfacesJsonEditor(); schedulePreview(0); setStatus('接口契约已更新，正在重新生成预览。');
}
function deleteInterface() {
  const interfaceId = state.selectedInterfaceId; const target = interfaceRenameTarget(interfaceId);
  if (!target) throw new Error('当前接口已不存在，请重新选择。');
  const scope = target.kind === 'pattern' ? `接口阵列 ${target.value}` : `接口 ${target.value}`;
  if (!window.confirm(`删除${scope}？此操作会在保存草稿后写入模板版本。`)) return;
  if (target.kind === 'pattern') {
    state.interfaceRules.patterns = (state.interfaceRules.patterns || []).filter((item) => item !== target.definition);
  } else {
    state.interfaceRules.interfaces = (state.interfaceRules.interfaces || []).filter((item) => item !== target.definition);
  }
  $('#interfacesJson').value = JSON.stringify(state.interfaceRules, null, 2);
  resetInterfaceSelection(); schedulePreview(0); setStatus(`${scope} 已删除，正在重新生成预览。`);
}
function deleteInterfaceById(interfaceId) {
  selectInterface(interfaceId);
  deleteInterface();
}
function makeLogDialog() {
  const log = $('#log'); const card = log?.closest('.card');
  if (!log || !card || $('#logDialog')) return;
  const button = document.createElement('button'); button.id = 'openLog'; button.type = 'button'; button.textContent = '校验日志'; button.title = '查看校验与运行日志';
  $('header .actions').append(button);
  const dialog = document.createElement('dialog'); dialog.id = 'logDialog';
  dialog.innerHTML = '<form method="dialog"><div class="dialog-head"><div><span class="eyebrow">VALIDATION LOG</span><h2>校验与运行日志</h2></div><button class="icon-btn" value="cancel" aria-label="关闭日志">×</button></div></form>';
  card.replaceWith(dialog); dialog.querySelector('form').append(log);
  button.addEventListener('click', () => dialog.showModal());
}
function captureViewerState() {
  if (!state.viewer) return null;
  return { position: state.viewer.camera.position.clone(), up: state.viewer.camera.up.clone(), target: state.viewer.controls.target.clone() };
}
function updateInterfaceControl(count) {
  const input = $('#interfaces'); input.disabled = count === 0;
  if (count === 0) input.checked = false;
  input.parentElement.title = count ? '选择接口后显示其三维标记' : '当前模型没有接口定义';
}
function setInterfacesVisible(visible) {
  if (!state.viewer?.interfaceGroup) return;
  state.viewer.interfaceGroup.visible = visible;
  updateInterfaceSelection();
  setStatus(visible ? (state.selectedInterfaceId ? `已显示接口 ${state.selectedInterfaceId}。` : '请在接口列表中选择需要查看的接口。') : '接口标记已隐藏。');
}
async function loadGlb(url, { interfaceDocument = null, preserveView = true } = {}) {
  const gltf = await new GLTFLoader().loadAsync(url);
  const viewState = preserveView ? captureViewerState() : null;
  const host = $('#viewer'); disposeViewer(); host.innerHTML = '';
  const scene = new THREE.Scene(); scene.background = new THREE.Color(0x0d1b2d);
  const camera = new THREE.PerspectiveCamera(42, Math.max(host.clientWidth, 1) / Math.max(host.clientHeight, 1), 0.01, 100000);
  const renderer = new THREE.WebGLRenderer({ antialias: true }); renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.setSize(host.clientWidth, host.clientHeight); renderer.outputColorSpace = THREE.SRGBColorSpace; host.append(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = true;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x1c3552, 2.2)); const light = new THREE.DirectionalLight(0xffffff, 2.5); light.position.set(4, 6, 5); scene.add(light);
  normalizePreviewMaterials(gltf.scene); scene.add(gltf.scene);
  const box = new THREE.Box3().setFromObject(gltf.scene); const center = box.getCenter(new THREE.Vector3()); const size = box.getSize(new THREE.Vector3()); const radius = Math.max(size.x, size.y, size.z, 0.001);
  const dimensions = [size.x, size.y, size.z].filter((value) => value > radius * 1e-6).sort((left, right) => left - right);
  const detailScale = Math.max(dimensions[Math.min(1, dimensions.length - 1)] || radius * 0.1, radius * 0.02, 0.002);
  const grid = new THREE.GridHelper(radius * 3, 20, 0x5d7594, 0x29415f); grid.position.y = box.min.y; grid.visible = $('#axes').checked; scene.add(grid);
  const axesGroup = buildAxesOverlay(Math.max(detailScale * 2.2, radius * 0.12), Math.max(detailScale * 0.48, radius * 0.055)); axesGroup.visible = $('#axes').checked; scene.add(axesGroup);
  const interfaceGroup = buildInterfaceOverlay(interfaceDocument, size, radius); interfaceGroup.visible = $('#interfaces').checked; scene.add(interfaceGroup); updateInterfaceControl(interfaceGroup.userData.interfaceCount);
  controls.target.copy(center); camera.near = radius / 1000; camera.far = radius * 100; camera.updateProjectionMatrix();
  const observer = new ResizeObserver(() => {
    const width = Math.max(host.clientWidth, 1); const height = Math.max(host.clientHeight, 1);
    renderer.setSize(width, height); camera.aspect = width / height; camera.updateProjectionMatrix();
  });
  observer.observe(host);
  state.viewer = { scene, camera, renderer, controls, center, radius, grid, axesGroup, interfaceGroup, model: gltf.scene, observer, frame: 0 }; state.interfaceDocument = interfaceDocument || { interfaces: [] }; updateInterfaceSelection(); renderInterfaceList(); ensureZoomRect(); setBoxZoom(false);
  if (viewState) {
    camera.position.copy(viewState.position); camera.up.copy(viewState.up); controls.target.copy(viewState.target);
    const distance = camera.position.distanceTo(controls.target); camera.near = Math.max(Math.min(radius / 1000, distance / 1000), 0.00001); camera.far = Math.max(radius * 100, distance + radius * 20); camera.updateProjectionMatrix(); camera.lookAt(controls.target); controls.update();
  } else {
    setView('iso');
  }
  const animate = () => { if (!state.viewer) return; controls.update(); renderer.render(scene, camera); state.viewer.frame = requestAnimationFrame(animate); }; animate();
}
function setView(view) {
  const viewer = state.viewer; if (!viewer) return; const distance = viewer.radius * 2.2;
  const direction = view === 'front' ? [0, 0, 1] : view === 'top' ? [0, 1, 0.001] : [1, 0.8, 1];
  viewer.camera.position.set(viewer.center.x + direction[0] * distance, viewer.center.y + direction[1] * distance, viewer.center.z + direction[2] * distance); viewer.camera.lookAt(viewer.center); viewer.controls.target.copy(viewer.center); viewer.controls.update();
}

async function saveDraft() {
  const bundle = collectBundle();
  const result = await api('/api/save', { bundle, parameters: currentParameters(), material: currentMaterial(), process: { kind: 'manual-save', prompt: $('#prompt').value, summary: '四份声明式模板 JSON 已保存。', analysis: state.analysis } });
  state.template = bundle.templateJson; addConversationMessage('system', '版本快照', `已保存 ${bundle.templateJson.templateId || '当前模板'} 的四份 JSON 和过程快照。`); setStatus('声明式草稿及过程快照已保存。');
  if (result.admission) $('#log').textContent = `模板准入通过：${result.admission.compiledCases.length}/${result.admission.caseCount} 个用例完成几何编译，${result.admission.guardedCases.length} 个边界由参数规则拦截。`;
}

async function openSettings() { const config = await api('/api/settings'); $('#apiUrl').value = config.url; $('#apiModel').value = config.model; $('#apiKey').value = ''; $('#settingsDialog').showModal(); }
async function saveSettings(test) { await api('/api/settings', { url: $('#apiUrl').value.trim(), model: $('#apiModel').value.trim(), key: $('#apiKey').value.trim() }); if (test) await api('/api/settings/test', {}); $('#apiMessage').textContent = test ? '连接成功。' : '配置已保存。'; }

async function showHistory() {
  if (!state.template?.templateId) return;
  const history = await api(`/api/history/${state.template.templateId}`);
  $('#historyList').innerHTML = history.items?.length ? history.items.map((item) => `<article class="history-item"><b>${escapeHtml(item.kind)}</b><small>${escapeHtml(item.createdAt)}</small><p>${escapeHtml(item.prompt || item.summary || '')}</p><button type="button" data-version="${escapeHtml(item.id)}">恢复此版本</button></article>`).join('') : '<p class="empty">尚无过程快照。</p>';
  $$('[data-version]').forEach((button) => button.addEventListener('click', () => restoreVersion(button.dataset.version)));
  $('#historyDialog').showModal();
}
async function restoreVersion(versionId) { const data = await api('/api/template/restore', { templateId: state.template.templateId, versionId }); state.template = data.templateJson; state.geometry = data.geometryJson; state.validation = data.validationJson; state.interfaceRules = data.interfacesJson; state.analysis = data.analysis || null; state.analysisStatus = state.analysis?.reviewStatus || 'none'; state.parameterStates = {}; state.selectedParameterKey = ''; resetInterfaceSelection(); state.resetViewOnNextLoad = true; renderTemplate(); updateAnalysisWorkflow(); $('#historyDialog').close(); addConversationMessage('system', '版本恢复', `已恢复版本 ${versionId} 的四份 JSON${state.analysis ? '及设计分析文件' : ''}。`); setStatus(`已恢复版本 ${versionId}。`); }
async function publishTemplate() {
  state.template = collectTemplate();
  state.template.status = 'published';
  $('#templateJson').value = JSON.stringify(state.template, null, 2);
  await saveDraft();
  $('#templateState').textContent = '已发布'; $('#assets').innerHTML = '';
  $('#log').textContent = '模板版本已发布：可信编译器将使用四份 JSON 生成并验证 STEP/GLB/接口。';
  setStatus('声明式几何图、校验和接口规则已发布。');
}

function generationSettings() { return JSON.parse(localStorage.getItem('ruiware-generation-settings') || '{"maxTokens":8000,"maxTurns":4,"imagesFirstOnly":true}'); }
function openGenerationSettings() { const c = generationSettings(); $('#maxTokens').value = c.maxTokens; $('#maxTurns').value = c.maxTurns; $('#imagesFirstOnly').checked = c.imagesFirstOnly; $('#diffOnly').checked = c.diffOnly ?? true; $('#cadSummaryOnly').checked = c.cadSummaryOnly ?? true; $('#generationDialog').showModal(); }
function saveGenerationSettings() { localStorage.setItem('ruiware-generation-settings', JSON.stringify({ maxTokens: Number($('#maxTokens').value) || 8000, maxTurns: Number($('#maxTurns').value) || 4, imagesFirstOnly: $('#imagesFirstOnly').checked, diffOnly: $('#diffOnly').checked, cadSummaryOnly: $('#cadSummaryOnly').checked })); $('#generationDialog').close(); setStatus('生成控制默认设置已保存。'); }
function renderImages() { $('#imagesList').innerHTML = state.images.map((image, index) => `<div class="image-item"><img src="${image.dataUrl}"><input data-image="${index}" value="${escapeHtml(image.description)}" placeholder="图片结构说明"><button type="button" data-remove-image="${index}">×</button></div>`).join(''); $$('[data-image]').forEach((input) => input.addEventListener('input', () => state.images[input.dataset.image].description = input.value)); $$('[data-remove-image]').forEach((button) => button.addEventListener('click', () => { state.images.splice(button.dataset.removeImage, 1); renderImages(); })); }
async function addImages(event) { const files = [...event.target.files].slice(0, 8); const loaded = await Promise.all(files.map((file) => new Promise((resolve) => { const reader = new FileReader(); reader.onload = () => resolve({ name: file.name, dataUrl: reader.result, description: '' }); reader.readAsDataURL(file); }))); state.images.push(...loaded); renderImages(); }
async function generateCandidate() {
  if (!state.template) throw new Error('请先新建或打开模板。');
  const prompt = $('#prompt').value.trim();
  if (state.mode === 'new' && state.analysisStatus !== 'confirmed') throw new Error('请先提取、校正并确认设计分析。');
  const effectivePrompt = prompt || (state.mode === 'new' ? '请严格依据已确认的设计分析生成完整声明式模板。' : '请继续完善当前模板。');
  addConversationMessage('user', '你', effectivePrompt, state.images.map((image) => image.name).filter(Boolean));
  const settings = generationSettings();
  const maxTurns = Math.max(1, Number(settings.maxTurns) || 4);
  if (state.previousResponseId && state.conversationTurns >= maxTurns) {
    state.previousResponseId = '';
    state.conversationTurns = 0;
    addConversationMessage('system', '上下文轮数', `已达到连续对话上限 ${maxTurns} 轮，已自动开启新的 LLM 上下文。`);
  }
  const previousResponseId = state.previousResponseId;
  $('#conversationState').textContent = previousResponseId ? `继续生成中（${state.conversationTurns}/${maxTurns}）` : '首次生成中';
  const thinking = startThinkingMessage();
  $('#aiGenerate').disabled = true;
  $('#newConversation').disabled = true;
  try {
    const current = collectBundle();
    const result = await api('/api/ai/generate', { prompt: effectivePrompt, images: settings.imagesFirstOnly && previousResponseId ? [] : state.images, current, analysis: state.mode === 'new' ? state.analysis : null, previousResponseId, conversationId: state.conversationId, maxOutputTokens: settings.maxTokens });
    const draft = result.draft;
    state.template = draft.templateJson;
    state.geometry = draft.geometryJson;
    state.validation = draft.validationJson;
    state.interfaceRules = draft.interfacesJson;
    state.parameterStates = {};
    state.selectedParameterKey = '';
    state.previousResponseId = result.responseId || '';
    state.conversationTurns = state.previousResponseId ? (previousResponseId ? state.conversationTurns + 1 : 1) : 0;
    $('#conversationState').textContent = state.previousResponseId ? `可继续修改（${state.conversationTurns}/${maxTurns}）` : '本地草稿';
    renderTemplate(false);
    $('#summary').textContent = draft.summary || '已返回声明式模板。';
    $('#assumptions').innerHTML = (draft.assumptions || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('');
    const turn = result.turnPreview;
    const statuses = {
      generation: result.generationStatus === 'candidate' ? '过程候选' : result.generationStatus,
      preview: result.previewStatus === 'passed' ? '快速预览通过' : result.previewStatus,
      admission: result.admissionStatus === 'notRun' ? '完整准入未执行' : result.admissionStatus,
    };
    finishThinkingMessage(thinking, `${draft.summary || '已返回四份模板 JSON。'}\n\n本轮完整模型已生成并保存，可继续提出下一步修改。\n\n本轮耗时：${formatElapsed(Date.now() - thinking.startedAt)}。`, draft.assumptions || []);
    attachTurnPreview(thinking.messageId, turn, statuses);
    await openTurnPreview(turn);
  } catch (error) {
    finishThinkingMessage(thinking, `生成失败，本轮已工作 ${formatElapsed(Date.now() - thinking.startedAt)}。\n${error.message}`, [], true);
    error.conversationHandled = true;
    throw error;
  } finally {
    $('#aiGenerate').disabled = false;
    $('#newConversation').disabled = false;
    updateAnalysisWorkflow();
  }
}

async function init() {
  bindHeaderActions();
  makeLogDialog();
  makeAnalysisWorkflow();
  makeEngineeringDefinitionPanels();
  $('#status').setAttribute('role', 'status');
  $('#status').setAttribute('aria-live', 'polite');
  $('#previewState').setAttribute('role', 'status');
  $('#previewState').setAttribute('aria-live', 'polite');
  $$('dialog .dialog-head .icon-btn').forEach((button) => {
    button.setAttribute('aria-label', '关闭对话框');
    button.setAttribute('title', '关闭');
  });
  await ensureStudioData();
  renderPromptTemplates(); resetConversation(); setSidebarCollapsed(JSON.parse(localStorage.getItem('ruiware-sidebar-collapsed') || 'false'));
  $('#collapseSidebar').addEventListener('click', () => setSidebarCollapsed(true));
  $('#expandSidebar').addEventListener('click', () => setSidebarCollapsed(false));
  $('#continueFlow').addEventListener('click', () => continueFlow().catch((error) => setStatus(`模板打开失败：${error.message}`)));
  $('#newConversation').addEventListener('click', startNewConversation);
  $('#promptGuide').addEventListener('click', openPromptGuide);
  $('#promptTemplates').addEventListener('change', (event) => insertPromptTemplate(event.target.value));
  $('#extractAnalysis').addEventListener('click', () => extractAnalysis().catch((error) => setStatus(error.message)));
  $('#reviewAnalysis').addEventListener('click', openAnalysisReview);
  $('#exportAnalysis').addEventListener('click', exportAnalysis);
  $('#importAnalysis').addEventListener('change', (event) => importAnalysisFile(event).catch((error) => setStatus(error.message)));
  $('#confirmAnalysis').addEventListener('click', () => confirmAnalysis().catch((error) => setStatus(error.message)));
  $('#applyAnalysisAnswers').addEventListener('click', applyAnalysisAnswers);
  $('#refreshPreview').addEventListener('click', () => refreshPreview().catch(showPreviewError));
  $('#verifyModel').addEventListener('click', () => verifyModel().catch(showPreviewError));
  $('#boxZoom').addEventListener('click', () => setBoxZoom(!state.boxZoom.enabled));
  $('#viewer').addEventListener('pointerdown', beginBoxZoom);
  $('#viewer').addEventListener('pointermove', moveBoxZoom);
  $('#viewer').addEventListener('pointerup', finishBoxZoom);
  $('#viewer').addEventListener('pointercancel', finishBoxZoom);
  ['#templateJson', '#geometryJson', '#validationJson', '#interfacesJson'].forEach((id) => $(id).addEventListener('change', () => schedulePreview(0)));
  $('#axes').addEventListener('change', () => { if (state.viewer) state.viewer.axesGroup.visible = state.viewer.grid.visible = $('#axes').checked; });
  updateInterfaceControl(0);
  $('#interfaces').addEventListener('change', () => setInterfacesVisible($('#interfaces').checked));
  $('#applyInterfaceName').addEventListener('click', () => { try { applyInterfaceName(); } catch (error) { setStatus(error.message); } });
  $('#applyInterfaceContract').addEventListener('click', () => { try { applyInterfaceContract(); } catch (error) { setStatus(error.message); } });
  $('#deleteInterface').addEventListener('click', () => { try { deleteInterface(); } catch (error) { setStatus(error.message); } });
  $('#interfaceName').addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); $('#applyInterfaceName').click(); } });
  $('#applyParameterEdit').addEventListener('click', () => { try { applyParameterEdit(); } catch (error) { setStatus(error.message); } });
  $('#deleteParameter').addEventListener('click', () => { try { deleteParameter(); } catch (error) { setStatus(error.message); } });
  $('#confirmParameterEdit').addEventListener('click', confirmParameterEdit);
  $('#parameterControlMode').addEventListener('change', updateParameterEditorSummary);
  $('#parameterLockAt').addEventListener('change', updateParameterEditorSummary);
  ['#parameterLabel', '#parameterKey'].forEach((id) => $(id).addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); $('#applyParameterEdit').click(); } }));
  $$('[data-view]').forEach((button) => button.addEventListener('click', () => setView(button.dataset.view)));
  $('#category').addEventListener('change', renderSubCategory); $('#saveApi').addEventListener('click', () => saveSettings(false)); $('#testApi').addEventListener('click', () => saveSettings(true));
  $('#saveGenerationSettings').addEventListener('click', saveGenerationSettings); $('#images').addEventListener('change', addImages); $('#aiGenerate').addEventListener('click', () => generateCandidate().catch((error) => { $('#summary').textContent = `生成失败：${error.message}`; if (!error.conversationHandled) addConversationMessage('assistant error', '生成失败', error.message); $('#conversationState').textContent = '等待修改'; setStatus(error.message); }));
  if (state.template) {
    $('#history').disabled = false;
    renderTemplate(false);
    updateAnalysisWorkflow();
    $('#modeBadge').textContent = state.mode === 'new' ? '新建 · 本地草稿' : `修改 · ${state.template.templateId || ''}`;
    setStatus('已恢复未完成的模板工作区。');
  } else {
    setStatus('请选择新建或修改流程。');
  }
}

export async function mountTemplateStudio(root = document, options = {}) {
  if (studioMounted) unmountTemplateStudio();
  studioRoot = root;
  studioHost = root.querySelector('.studio-shell') || document.body;
  studioOptions = options;
  studioMounted = true;
  try {
    await init();
  } catch (error) {
    setStatus(`初始化失败：${error.message}`);
    throw error;
  }
}

export function unmountTemplateStudio() {
  if (!studioMounted) return;
  clearTimeout(state.previewTimer);
  clearInterval(state.thinkingTimer);
  disposeViewer();
  studioMounted = false;
  studioOptions = {};
  studioRoot = document;
  studioHost = document.body;
}

if (document.querySelector('#newFlow')) {
  mountTemplateStudio(document).catch(() => {});
}
