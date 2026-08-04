import * as THREE from '/vendor/three/three.module.js';
import { OrbitControls } from '/vendor/controls/OrbitControls.js';
import { GLTFLoader } from '/vendor/loaders/GLTFLoader.js';

const $ = (selector) => document.querySelector(selector);
const state = { mode: 'new', templates: [], categories: {}, selectedId: '', template: null, images: [], previousResponseId: '', conversationTurns: 0, previewTimer: 0, previewSequence: 0, thinkingTimer: 0, verifying: false, viewer: null, boxZoom: { enabled: false, dragging: false, pointerId: null, start: null, end: null } };
const PROMPT_TEMPLATES = [
  { id: 'new-part', label: '新建模板', text: '新建一个【零部件类型】模板。\n用途：【装配/承载/连接/支撑场景】\n主要截面：【截面形式】\n关键尺寸：【长度、宽度、高度、厚度、孔距等】\n材料来源：【材料库字段/默认材料假设】\n实例可编辑参数：【允许装配阶段修改的参数】\n冻结参数：【设计完成后不允许实例修改的参数】\n接口要求：【连接面、孔轴、基准面、装配点】\n预览要求：必须实现统一 preview 子命令，仅输出临时 GLB。' },
  { id: 'parameter-policy', label: '改参数', text: '请调整当前模板的实例参数策略。\n允许实例编辑：【参数名】\n必须冻结：【参数名】\n必须派生计算：【参数名】\n保留现有几何生成逻辑，只修改 template.json 中参数定义、defaultParameters 和相关校验。' },
  { id: 'hole-system', label: '加孔系', text: '在当前零部件模板中增加孔系规则。\n孔类型：【圆孔/长圆孔/矩形孔/菱形孔/挂钩孔】\n所在面：【面名/方向/基准】\n定位规则：【起始偏移、孔距、数量、边距】\n实例可调项：【孔距/数量/模式等】\n校验要求：【孔边距、不得穿越折弯、不得超出零件范围】\n预览中应显示代表孔，正式实例生成完整孔系。' },
  { id: 'interfaces', label: '加接口', text: '请为当前模板补充装配接口定义。\n需要输出的接口：【端面/轴线/孔轴/贴合面/基准点】\n接口用途：【焊接/挂接/螺栓连接/定位/阵列】\n接口坐标规则：【相对于参数的表达式】\n要求生成 interfaces JSON，并保持 preview 不输出接口文件。' },
  { id: 'fix-preview', label: '修预览', text: '当前模板的三维预览失败。\n请只修复 generator.py 的 preview 子命令。\n要求：\n- 命令格式为 generator.py preview --template TEMPLATE_JSON --parameters PARAMETERS_JSON --glb OUTPUT_GLB\n- preview 不写 STEP、接口、报告或实例资产\n- preview 可使用轻量几何，但必须反映主要截面、长度、孔系意图\n- 正式 instance 逻辑不得退化\n错误信息如下：\n【粘贴错误】' },
  { id: 'light-preview', label: '轻量预览', text: '请优化当前模板的 preview 性能。\n要求：\n- 正式 instance 保持完整几何和完整孔系\n- preview 使用轻量模型\n- 保留主体截面、长度、关键面、少量代表孔\n- 输出有效 GLB\n- 页面交互应在数秒内完成。' },
  { id: 'validation', label: '加校验', text: '请为当前模板增加参数校验规则。\n参数关系：【例如 length <= stockLength】\n范围要求：【最小值/最大值】\n几何约束：【孔不得越界、厚度必须小于截面尺寸等】\n错误提示：【中文可读提示】\n要求同步 template.json 与 generator.py 中的校验逻辑。' },
];

async function api(path, body) {
  const response = await fetch(path, { method: body ? 'POST' : 'GET', headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || '请求失败');
  return data;
}

function setStatus(text) { $('#status').textContent = text; }
function escapeHtml(value) { return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
function currentParameters() { return Object.fromEntries([...document.querySelectorAll('[data-param]')].map((input) => [input.dataset.param, Number.isFinite(Number(input.value)) && input.value !== '' ? Number(input.value) : input.value])); }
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
function addConversationMessage(role, title, body, items = []) {
  const list = $('#conversation');
  const messageId = `message-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  const details = items.length ? `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>` : '';
  list.insertAdjacentHTML('beforeend', `<article class="message ${role}" data-message-id="${messageId}"><div class="message-meta"><b>${escapeHtml(title)}</b><span>${new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}</span></div><p>${escapeHtml(body || '')}</p>${details}</article>`);
  list.scrollTop = list.scrollHeight;
  return messageId;
}
function updateConversationMessage(messageId, body, items = []) {
  const message = document.querySelector(`[data-message-id="${messageId}"]`);
  if (!message) return;
  message.querySelector('p').textContent = body || '';
  message.querySelector('ul')?.remove();
  if (items.length) message.insertAdjacentHTML('beforeend', `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`);
  $('#conversation').scrollTop = $('#conversation').scrollHeight;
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
  const message = document.querySelector(`[data-message-id="${thinking.messageId}"]`);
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
  state.conversationTurns = 0;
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
  document.querySelectorAll('[data-template]').forEach((button) => button.addEventListener('click', () => { document.querySelectorAll('[data-template]').forEach((node) => node.classList.remove('active')); button.classList.add('active'); state.selectedId = button.dataset.template; }));
  $('#flowDialog').showModal();
}

async function continueFlow() {
  const sourceId = state.selectedId;
  let template;
  let generator = '';
  if (sourceId) {
    const source = await api(`/api/template/${sourceId}`);
    template = structuredClone(source.templateJson);
    generator = source.generatorSource || '';
    if (state.mode === 'new') {
      template.templateId = `${sourceId}-draft-${Date.now().toString(36)}`;
      template.templateName = `${template.templateName || sourceId}（新建草稿）`;
      template.version = '0.1.0';
      template.status = 'draft';
      template.referenceTemplateId = sourceId;
    }
  } else {
    template = { templateId: `new-part-${Date.now().toString(36)}`, templateName: '新零部件模板', category: Object.keys(state.categories)[0] || '', subCategory: '', version: '0.1.0', status: 'draft', parameters: {}, defaultParameters: {} };
  }
  state.template = template;
  state.previousResponseId = '';
  state.conversationTurns = 0;
  $('#history').disabled = false;
  $('#generator').value = generator;
  $('#modeBadge').textContent = state.mode === 'new' ? `新建${sourceId ? ` · 参考 ${sourceId}` : ' · 空白'}` : `修改 · ${sourceId}`;
  renderTemplate();
  $('#flowDialog').close();
  $('#promptHint').textContent = state.mode === 'new' ? '正在新建模板草稿。' : `正在修改 ${sourceId}。`;
  $('#conversationState').textContent = state.previousResponseId ? '延续对话' : '本地草稿';
  resetConversation();
  addConversationMessage('system', '模板上下文', state.mode === 'new' ? `已创建新模板草稿${sourceId ? `，参考 ${sourceId}` : ''}。` : `已打开模板 ${sourceId}。`);
  setStatus(state.mode === 'new' ? '草稿已创建；将按统一协议生成临时 GLB 预览。' : '模板已打开；将按统一协议生成临时 GLB 预览。');
}

function renderTemplate() {
  const template = state.template;
  $('#templateId').value = template.templateId || '';
  $('#templateName').value = template.templateName || '';
  $('#version').value = template.version || '0.1.0';
  $('#category').innerHTML = Object.keys(state.categories).map((key) => `<option ${key === template.category ? 'selected' : ''}>${escapeHtml(key)}</option>`).join('');
  renderSubCategory();
  $('#templateJson').value = JSON.stringify(template, null, 2);
  const defaults = template.defaultParameters || {};
  $('#parameters').innerHTML = Object.entries(template.parameters || {}).map(([key, rule]) => { const policy = rule.instancePolicy || (rule.editableInInstance ? 'editable' : rule.source === 'computed' ? 'derived' : 'frozen'); return `<div class="param"><label>${escapeHtml(rule.label || key)}<small>${escapeHtml(rule.unit || '')} · ${escapeHtml(key)}</small></label><input data-param="${escapeHtml(key)}" value="${escapeHtml(defaults[key] ?? rule.default ?? '')}"><select data-policy="${escapeHtml(key)}"><option value="editable" ${policy === 'editable' ? 'selected' : ''}>实例可编辑</option><option value="frozen" ${policy === 'frozen' ? 'selected' : ''}>实例冻结</option><option value="derived" ${policy === 'derived' ? 'selected' : ''}>实例派生</option></select></div>`; }).join('') || '<p class="empty">当前模板没有参数。</p>';
  document.querySelectorAll('[data-param]').forEach((input) => input.addEventListener('input', () => schedulePreview()));
  schedulePreview(50);
}

function renderSubCategory() {
  const selected = state.template?.subCategory || '';
  const options = state.categories[$('#category').value] || [];
  $('#subCategory').innerHTML = options.map((item) => `<option ${item === selected ? 'selected' : ''}>${escapeHtml(item)}</option>`).join('');
}

function collectTemplate() {
  let template;
  try { template = JSON.parse($('#templateJson').value || '{}'); } catch (error) { throw new Error(`template.json 不是有效 JSON：${error.message}`); }
  Object.assign(template, { templateId: $('#templateId').value.trim(), templateName: $('#templateName').value.trim(), category: $('#category').value, subCategory: $('#subCategory').value, version: $('#version').value.trim() });
  template.defaultParameters ||= {}; template.parameters ||= {};
  Object.assign(template.defaultParameters, currentParameters());
  document.querySelectorAll('[data-policy]').forEach((select) => { const rule = template.parameters[select.dataset.policy] ||= {}; rule.instancePolicy = select.value; rule.editableInInstance = select.value === 'editable'; });
  return template;
}

function schedulePreview(delay = 550) { clearTimeout(state.previewTimer); state.previewTimer = setTimeout(() => { if (!state.verifying) refreshPreview().catch(showPreviewError); }, delay); }
function showPreviewError(error) {
  $('#previewState').textContent = '预览生成失败';
  $('#viewer').innerHTML = `<div class="viewer-error"><b>无法生成临时 GLB</b><span>${escapeHtml(error.message)}</span><small>生成器必须实现统一 preview 子命令；旧模板需先由 Codex 升级协议。</small></div>`;
  $('#log').textContent = error.message; setStatus(`预览失败：${error.message}`);
}
async function refreshPreview() {
  if (!state.template || state.verifying) return;
  const sequence = ++state.previewSequence; $('#previewState').textContent = '正在生成临时 GLB…';
  $('#assets').innerHTML = '';
  try {
    const template = collectTemplate();
    const result = await api('/api/preview', { templateJson: template, generatorSource: $('#generator').value, parameters: { ...(template.defaultParameters || {}), ...currentParameters() } });
    if (sequence !== state.previewSequence) return;
    $('#log').textContent = result.stdout || '临时 GLB 已生成并完成校验。';
    await loadGlb(`${result.glb}?v=${Date.now()}`);
    if (sequence !== state.previewSequence) return;
    $('#previewState').textContent = `临时 GLB · ${Math.round(result.expiresIn / 60)} 分钟后清理`; setStatus('临时 GLB 已按当前参数生成并加载。');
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
    const template = collectTemplate();
    const result = await api('/api/verify', { templateJson: template, generatorSource: $('#generator').value, parameters: { ...(template.defaultParameters || {}), ...currentParameters() } });
    if (sequence !== state.previewSequence) return;
    if (!result.ok || !result.glb) throw new Error(result.stderr || result.stdout || '正式实例命令未产生有效 STEP 和 GLB。');
    const reportState = result.report?.allPassed === false || result.report?.validation?.allPassed === false ? '参数校验未通过' : '正式模型已生成';
    $('#log').textContent = [result.stdout, result.stderr, result.cad?.inspection].filter(Boolean).join('\n\n') || reportState;
    await loadGlb(`${result.glb}?v=${Date.now()}`);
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
  cancelAnimationFrame(state.viewer.frame); state.viewer.controls.dispose(); state.viewer.renderer.dispose();
  state.viewer.scene.traverse((node) => { node.geometry?.dispose(); if (Array.isArray(node.material)) node.material.forEach((material) => material.dispose()); else node.material?.dispose(); });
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
async function loadGlb(url) {
  const host = $('#viewer'); disposeViewer(); host.innerHTML = '';
  const scene = new THREE.Scene(); scene.background = new THREE.Color(0x0d1b2d);
  const camera = new THREE.PerspectiveCamera(42, Math.max(host.clientWidth, 1) / Math.max(host.clientHeight, 1), 0.01, 100000);
  const renderer = new THREE.WebGLRenderer({ antialias: true }); renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.setSize(host.clientWidth, host.clientHeight); renderer.outputColorSpace = THREE.SRGBColorSpace; host.append(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = true;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x1c3552, 2.2)); const light = new THREE.DirectionalLight(0xffffff, 2.5); light.position.set(4, 6, 5); scene.add(light);
  const gltf = await new GLTFLoader().loadAsync(url); normalizePreviewMaterials(gltf.scene); scene.add(gltf.scene);
  const box = new THREE.Box3().setFromObject(gltf.scene); const center = box.getCenter(new THREE.Vector3()); const size = box.getSize(new THREE.Vector3()); const radius = Math.max(size.x, size.y, size.z, 1);
  const grid = new THREE.GridHelper(radius * 3, 20, 0x5d7594, 0x29415f); grid.position.y = box.min.y; grid.visible = $('#axes').checked; scene.add(grid);
  const axes = new THREE.AxesHelper(radius * 0.7); axes.position.copy(center); axes.visible = $('#axes').checked; scene.add(axes);
  controls.target.copy(center); camera.near = radius / 1000; camera.far = radius * 100; camera.updateProjectionMatrix();
  state.viewer = { scene, camera, renderer, controls, center, radius, grid, axes, model: gltf.scene, frame: 0 }; ensureZoomRect(); setBoxZoom(false); setView('iso');
  const animate = () => { if (!state.viewer) return; controls.update(); renderer.render(scene, camera); state.viewer.frame = requestAnimationFrame(animate); }; animate();
}
function setView(view) {
  const viewer = state.viewer; if (!viewer) return; const distance = viewer.radius * 2.2;
  const direction = view === 'front' ? [0, 0, 1] : view === 'top' ? [0, 1, 0.001] : [1, 0.8, 1];
  viewer.camera.position.set(viewer.center.x + direction[0] * distance, viewer.center.y + direction[1] * distance, viewer.center.z + direction[2] * distance); viewer.camera.lookAt(viewer.center); viewer.controls.target.copy(viewer.center); viewer.controls.update();
}

async function saveDraft() {
  const template = collectTemplate();
  await api('/api/save', { templateJson: template, generatorSource: $('#generator').value, process: { kind: 'manual-save', prompt: $('#prompt').value, summary: '模板代码与参数策略保存。' } });
  state.template = template; addConversationMessage('system', '版本快照', `已保存 ${template.templateId || '当前模板'} 的草稿和过程快照。`); setStatus('草稿及过程快照已保存。');
}

async function openSettings() { const config = await api('/api/settings'); $('#apiUrl').value = config.url; $('#apiModel').value = config.model; $('#apiKey').value = ''; $('#settingsDialog').showModal(); }
async function saveSettings(test) { await api('/api/settings', { url: $('#apiUrl').value.trim(), model: $('#apiModel').value.trim(), key: $('#apiKey').value.trim() }); if (test) await api('/api/settings/test', {}); $('#apiMessage').textContent = test ? '连接成功。' : '配置已保存。'; }

async function showHistory() {
  if (!state.template?.templateId) return;
  const history = await api(`/api/history/${state.template.templateId}`);
  $('#historyList').innerHTML = history.items?.length ? history.items.map((item) => `<article class="history-item"><b>${escapeHtml(item.kind)}</b><small>${escapeHtml(item.createdAt)}</small><p>${escapeHtml(item.prompt || item.summary || '')}</p><button type="button" data-version="${escapeHtml(item.id)}">恢复此版本</button></article>`).join('') : '<p class="empty">尚无过程快照。</p>';
  document.querySelectorAll('[data-version]').forEach((button) => button.addEventListener('click', () => restoreVersion(button.dataset.version)));
  $('#historyDialog').showModal();
}
async function restoreVersion(versionId) { const data = await api('/api/template/restore', { templateId: state.template.templateId, versionId }); state.template = data.templateJson; $('#generator').value = data.generatorSource || ''; renderTemplate(); $('#historyDialog').close(); addConversationMessage('system', '版本恢复', `已恢复版本 ${versionId}。`); setStatus(`已恢复版本 ${versionId}。`); }

async function confirmInterfaces() {
  state.template = collectTemplate();
  state.template.status = 'interfaces-confirmed';
  $('#templateJson').value = JSON.stringify(state.template, null, 2);
  await saveDraft();
  $('#templateState').textContent = 'interfaces-confirmed';
  setStatus('接口定义已确认并冻结到当前草稿版本。');
}
async function publishTemplate() {
  state.template = collectTemplate();
  state.template.status = 'published';
  $('#templateJson').value = JSON.stringify(state.template, null, 2);
  await saveDraft();
  $('#templateState').textContent = '已发布'; $('#assets').innerHTML = '';
  $('#log').textContent = '模板版本已发布：未生成模型文件。实例生成器将使用此版本生成并验证 STEP/GLB/接口。';
  setStatus('模板代码、接口规则与实例参数策略已发布。');
}

function generationSettings() { return JSON.parse(localStorage.getItem('ruiware-generation-settings') || '{"maxTokens":8000,"maxTurns":4,"imagesFirstOnly":true}'); }
function openGenerationSettings() { const c = generationSettings(); $('#maxTokens').value = c.maxTokens; $('#maxTurns').value = c.maxTurns; $('#imagesFirstOnly').checked = c.imagesFirstOnly; $('#diffOnly').checked = c.diffOnly ?? true; $('#cadSummaryOnly').checked = c.cadSummaryOnly ?? true; $('#generationDialog').showModal(); }
function saveGenerationSettings() { localStorage.setItem('ruiware-generation-settings', JSON.stringify({ maxTokens: Number($('#maxTokens').value) || 8000, maxTurns: Number($('#maxTurns').value) || 4, imagesFirstOnly: $('#imagesFirstOnly').checked, diffOnly: $('#diffOnly').checked, cadSummaryOnly: $('#cadSummaryOnly').checked })); $('#generationDialog').close(); setStatus('生成控制默认设置已保存。'); }
function renderImages() { $('#imagesList').innerHTML = state.images.map((image, index) => `<div class="image-item"><img src="${image.dataUrl}"><input data-image="${index}" value="${escapeHtml(image.description)}" placeholder="图片结构说明"><button type="button" data-remove-image="${index}">×</button></div>`).join(''); document.querySelectorAll('[data-image]').forEach((input) => input.addEventListener('input', () => state.images[input.dataset.image].description = input.value)); document.querySelectorAll('[data-remove-image]').forEach((button) => button.addEventListener('click', () => { state.images.splice(button.dataset.removeImage, 1); renderImages(); })); }
async function addImages(event) { const files = [...event.target.files].slice(0, 8); const loaded = await Promise.all(files.map((file) => new Promise((resolve) => { const reader = new FileReader(); reader.onload = () => resolve({ name: file.name, dataUrl: reader.result, description: '' }); reader.readAsDataURL(file); }))); state.images.push(...loaded); renderImages(); }
async function generateCandidate() {
  if (!state.template) throw new Error('请先新建或打开模板。');
  const prompt = $('#prompt').value.trim();
  if (prompt) addConversationMessage('user', '你', prompt, state.images.map((image) => image.name).filter(Boolean));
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
    const result = await api('/api/ai/generate', { prompt, images: settings.imagesFirstOnly && previousResponseId ? [] : state.images, current: { templateJson: state.template, generatorSource: $('#generator').value }, previousResponseId, maxOutputTokens: settings.maxTokens });
    const draft = result.draft;
    state.template = draft.templateJson;
    $('#generator').value = draft.generatorSource || '';
    state.previousResponseId = result.responseId || '';
    state.conversationTurns = state.previousResponseId ? (previousResponseId ? state.conversationTurns + 1 : 1) : 0;
    $('#conversationState').textContent = state.previousResponseId ? `可继续修改（${state.conversationTurns}/${maxTurns}）` : '本地草稿';
    renderTemplate();
    $('#summary').textContent = draft.summary || '已返回候选代码。';
    $('#assumptions').innerHTML = (draft.assumptions || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('');
    const preflightNote = result.preflight?.ok ? '预览预检通过：临时 GLB 已成功生成。' : '';
    finishThinkingMessage(thinking, `${draft.summary || '已返回候选代码。'}${preflightNote ? `\n\n${preflightNote}` : ''}\n\n本轮耗时：${formatElapsed(Date.now() - thinking.startedAt)}。`, draft.assumptions || []);
    setStatus(preflightNote || 'LLM 候选代码已生成；请检查草稿预览后保存。');
  } catch (error) {
    finishThinkingMessage(thinking, `生成失败，本轮已工作 ${formatElapsed(Date.now() - thinking.startedAt)}。\n${error.message}`, [], true);
    error.conversationHandled = true;
    throw error;
  } finally {
    $('#aiGenerate').disabled = false;
    $('#newConversation').disabled = false;
  }
}

async function init() {
  const [templates, categories] = await Promise.all([api('/api/templates'), api('/api/categories')]); state.templates = templates.items; state.categories = categories.items;
  renderPromptTemplates(); resetConversation();
  $('#newFlow').addEventListener('click', () => showFlow('new')); $('#editFlow').addEventListener('click', () => showFlow('edit')); $('#continueFlow').addEventListener('click', continueFlow);
  $('#newConversation').addEventListener('click', startNewConversation);
  $('#promptGuide').addEventListener('click', openPromptGuide);
  $('#promptTemplates').addEventListener('change', (event) => insertPromptTemplate(event.target.value));
  $('#refreshPreview').addEventListener('click', () => refreshPreview().catch(showPreviewError));
  $('#verifyModel').addEventListener('click', () => verifyModel().catch(showPreviewError));
  $('#boxZoom').addEventListener('click', () => setBoxZoom(!state.boxZoom.enabled));
  $('#viewer').addEventListener('pointerdown', beginBoxZoom);
  $('#viewer').addEventListener('pointermove', moveBoxZoom);
  $('#viewer').addEventListener('pointerup', finishBoxZoom);
  $('#viewer').addEventListener('pointercancel', finishBoxZoom);
  $('#generator').addEventListener('change', () => schedulePreview(0));
  $('#axes').addEventListener('change', () => { if (state.viewer) state.viewer.axes.visible = state.viewer.grid.visible = $('#axes').checked; });
  $('#interfaces').disabled = true;
  $('#interfaces').parentElement.title = '接口在模型确认阶段生成';
  document.querySelectorAll('[data-view]').forEach((button) => button.addEventListener('click', () => setView(button.dataset.view)));
  $('#category').addEventListener('change', renderSubCategory); $('#save').addEventListener('click', saveDraft); $('#settings').addEventListener('click', openSettings); $('#saveApi').addEventListener('click', () => saveSettings(false)); $('#testApi').addEventListener('click', () => saveSettings(true));
  $('#generationSettings').addEventListener('click', openGenerationSettings); $('#saveGenerationSettings').addEventListener('click', saveGenerationSettings); $('#images').addEventListener('change', addImages); $('#aiGenerate').addEventListener('click', () => generateCandidate().catch((error) => { $('#summary').textContent = `生成失败：${error.message}`; if (!error.conversationHandled) addConversationMessage('assistant error', '生成失败', error.message); $('#conversationState').textContent = '等待修改'; setStatus(error.message); }));
  $('#history').addEventListener('click', () => showHistory().catch((error) => setStatus(`历史加载失败：${error.message}`)));
  $('#confirmInterfaces').addEventListener('click', () => confirmInterfaces().catch((error) => setStatus(`接口确认失败：${error.message}`)));
  $('#publish').addEventListener('click', () => publishTemplate().catch((error) => setStatus(`最终发布失败：${error.message}`)));
  setStatus('请选择新建或修改流程。');
}
init().catch((error) => setStatus(`初始化失败：${error.message}`));
