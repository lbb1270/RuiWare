import * as THREE from '/vendor/three/three.module.js';
import { OrbitControls } from '/vendor/controls/OrbitControls.js';
import { GLTFLoader } from '/vendor/loaders/GLTFLoader.js';

const $ = (selector) => document.querySelector(selector);
const SECTION_ORDER = ['material', 'forming', 'geometry', 'processing', 'hardware', 'other', 'attachments'];
const SECTION_META = {
  material: ['原料', '填写本次实例使用的原料快照；本页不查询 RuiWare 原料库。'],
  forming: ['成形', '确认由参数派生的成形尺寸，并补充本实例的成形业务信息。'],
  geometry: ['几何', '设置驱动可信 CAD 编译器的实例参数。只读值由模板或计算规则提供。'],
  processing: ['加工', '记录本实例实际采用的加工工序；没有加工项时保存空数组。'],
  hardware: ['五金', '记录五金测试标识与数量；当前不连接 RuiWare 五金库。'],
  other: ['其他', '填写版本、状态和生产备注等不参与几何计算的信息。'],
  attachments: ['附件', '记录本地测试文件名；文件不会上传到 RuiWare。'],
};
const PROCESS_OPTIONS = ['激光切割', '冲孔', '折弯', '辊压', '焊接', '攻丝', '喷粉', '镀锌', '组装'];
const MATERIAL_TYPE_DEFAULTS = {
  卷材: '卷钢带', 板材: '平钢板', 管材: '成品管材', 型钢: '成品型钢', 五金: '标准五金', 粉末: '表面处理粉末',
};

const state = {
  templates: [],
  bundle: null,
  definition: null,
  values: {},
  viewer: null,
};

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[character]));
}

function setPageStatus(message) { $('#pageStatus').textContent = message; }

async function api(path, body) {
  const token = localStorage.getItem('ruiware-token') || '';
  const response = await fetch(path, {
    method: body ? 'POST' : 'GET',
    headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { 'X-RuiWare-Token': token } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || '请求失败');
  return payload;
}

function parameterField(id, definition, source = 'parameter') {
  if (!definition) return null;
  return {
    id,
    label: definition.label || id,
    type: definition.type || (typeof definition.default === 'number' ? 'number' : 'string'),
    source,
    parameterRef: id,
    required: Boolean(definition.required),
    editableInInstance: source === 'parameter' && definition.source === 'user',
    ...(definition.unit ? { unit: definition.unit } : {}),
    ...(definition.default !== undefined ? { default: definition.default } : {}),
    ...(definition.enum ? { options: definition.enum } : {}),
  };
}

function fallbackDefinition(template) {
  const parameters = template.parameters || {};
  const materialFields = Object.entries(parameters)
    .filter(([, definition]) => definition.source === 'material')
    .map(([id, definition]) => ({ ...parameterField(id, definition, 'material'), editableInInstance: true }));
  const formingKeys = ['length', 'height', 'width', 'sectionWidth', 'sectionHeight', 'faceA_totalWidth', 'faceB_width', 'developedLength', 'developedBlankWidth'];
  const formingFields = formingKeys.filter((id) => parameters[id]).map((id) => parameterField(id, parameters[id], parameters[id].source === 'computed' ? 'computed' : 'parameter'));
  return {
    material: { label: '原料', collection: false, fields: materialFields },
    forming: {
      label: '成形', collection: false,
      fields: [...formingFields,
        { id: 'color', label: '表面颜色', type: 'string', source: 'user', default: '', editableInInstance: true },
        { id: 'powderFaces', label: '受粉面数', type: 'enum', source: 'user', default: '2', options: ['1', '2', '4'], editableInInstance: true },
      ],
    },
    processing: { label: '加工', collection: true, routeDefinition: { routeId: `${template.templateId || 'part'}-main`, name: '主制造路线', requiredProcesses: [], alternativeProcesses: [] }, fields: [{ id: 'process', label: '加工方式', type: 'enum', source: 'user', required: true, options: PROCESS_OPTIONS, editableInInstance: true }] },
    hardware: { label: '五金', collection: true, fields: [
      { id: 'materialId', label: '五金测试标识', type: 'libraryRef', source: 'user', required: true, editableInInstance: true },
      { id: 'quantity', label: '数量', type: 'integer', source: 'user', required: true, default: 1, editableInInstance: true },
    ] },
    other: { label: '其他', collection: false, fields: [
      { id: 'welded', label: '是否合焊', type: 'boolean', source: 'user', default: false, editableInInstance: true },
      { id: 'status', label: '状态', type: 'enum', source: 'user', required: true, default: '设计中', options: ['设计中', '审核中', '已发布', '已归档'], editableInInstance: true },
      { id: 'version', label: '版本号', type: 'string', source: 'user', required: true, default: 'V1.0', editableInInstance: true },
      { id: 'remark', label: '备注', type: 'string', source: 'user', default: '', editableInInstance: true },
    ] },
    attachments: { label: '附件', collection: false, fields: [
      { id: 'drawingAttachment', label: '生产图', type: 'file', source: 'user', editableInInstance: true, accept: '.pdf,.png,.jpg,.jpeg,.dwg,.dxf,.svg' },
      { id: 'modelAttachment', label: '模型', type: 'file', source: 'user', editableInInstance: true, accept: '.glb,.gltf,.step,.stp,.3mf,.stl' },
    ] },
  };
}

function normalizeDefinition(template) {
  const fallback = fallbackDefinition(template);
  const materialProperties = Object.entries(template.parameters || {})
    .filter(([, definition]) => definition.source === 'material')
    .map(([id]) => id);
  template.materialRequirement ||= {
    selection: materialProperties.length ? 'required' : 'optional',
    materialType: MATERIAL_TYPE_DEFAULTS[template.materialCategory] || '待指定原料',
    requiredProperties: materialProperties,
  };
  template.instanceDefinition ||= {};
  template.instanceDefinition.processing ||= {};
  template.instanceDefinition.processing.routeDefinition ||= fallback.processing.routeDefinition;
  const declared = template.instanceDefinition || {};
  const result = Object.fromEntries(['material', 'forming', 'processing', 'hardware', 'other', 'attachments'].map((key) => [
    key,
    { ...fallback[key], ...(declared[key] || {}), fields: declared[key]?.fields || fallback[key].fields || [] },
  ]));
  result.material.fields = result.material.fields.map((field) => {
    const parameter = template.parameters?.[field.id];
    return field.source === 'material' && field.default === undefined && parameter?.default !== undefined
      ? { ...field, default: parameter.default }
      : field;
  });
  const route = result.processing.routeDefinition;
  const allowed = [...new Set([...(route?.requiredProcesses || []), ...(route?.alternativeProcesses || [])])];
  if (allowed.length) result.processing.fields = result.processing.fields.map((field) => field.id === 'process' && field.type === 'enum' ? { ...field, options: allowed } : field);
  return result;
}

function defaultValue(field) {
  if (field.default !== undefined) return field.default;
  if (field.type === 'boolean') return false;
  return '';
}

function initializeValues() {
  state.values = {};
  Object.entries(state.definition).forEach(([section, definition]) => {
    state.values[section] = definition.collection
      ? Array.from({ length: definition.minItems || 0 }, () => Object.fromEntries((definition.fields || []).map((field) => [field.id, defaultValue(field)])))
      : Object.fromEntries((definition.fields || []).map((field) => [field.id, defaultValue(field)]));
  });
  state.values.geometry = Object.fromEntries(Object.entries(state.bundle.templateJson.parameters || {}).map(([id, definition]) => [id, definition.default ?? '']));
}

function fieldValue(field, section, rowIndex) {
  if (field.source === 'parameter' || field.source === 'computed') {
    return state.values.geometry[field.parameterRef || field.id] ?? field.default ?? '';
  }
  return rowIndex === undefined ? state.values[section]?.[field.id] ?? defaultValue(field) : state.values[section]?.[rowIndex]?.[field.id] ?? defaultValue(field);
}

function inputMarkup(field, section, rowIndex) {
  const value = fieldValue(field, section, rowIndex);
  const editable = field.editableInInstance !== false && !['parameter', 'computed'].includes(field.source);
  const required = field.required ? ' required' : '';
  const disabled = editable ? '' : ' readonly aria-readonly="true"';
  const row = rowIndex === undefined ? '' : ` data-row="${rowIndex}"`;
  const common = `data-section="${section}" data-field="${escapeHtml(field.id)}"${row}${required}`;
  let control;
  if (field.type === 'enum') {
    const options = field.options || field.enum || [];
    control = `<select ${common}${editable ? '' : ' disabled aria-disabled="true"'}>${options.map((option) => `<option value="${escapeHtml(option)}"${String(option) === String(value) ? ' selected' : ''}>${escapeHtml(option)}</option>`).join('')}</select>`;
  } else if (field.type === 'boolean') {
    control = `<select ${common}${editable ? '' : ' disabled aria-disabled="true"'}><option value="false"${value ? '' : ' selected'}>否</option><option value="true"${value ? ' selected' : ''}>是</option></select>`;
  } else if (field.type === 'file') {
    control = `<input type="file" ${common}${field.accept ? ` accept="${escapeHtml(field.accept)}"` : ''}${editable ? '' : ' disabled aria-disabled="true"'}>`;
  } else {
    const numeric = ['number', 'integer'].includes(field.type);
    control = `<input type="${numeric ? 'number' : 'text'}" value="${escapeHtml(value)}" ${common}${numeric ? ` step="${field.type === 'integer' ? '1' : 'any'}"` : ''}${disabled}>`;
  }
  const source = field.source === 'material' ? '原料快照' : field.source === 'parameter' ? '关联几何参数' : field.source === 'computed' ? '模板计算值' : field.type === 'libraryRef' ? '本地测试标识，未连接 RuiWare' : '实例录入';
  return `<label class="field"><span>${escapeHtml(field.label || field.id)}${field.required ? '<em>*</em>' : ''}</span>${control}<small>${escapeHtml([field.unit, source].filter(Boolean).join(' · '))}</small></label>`;
}

function geometrySection() {
  const fields = Object.entries(state.bundle.templateJson.parameters || {}).map(([id, definition]) => ({
    ...parameterField(id, definition),
    source: definition.source === 'material' ? 'material-linked' : definition.source,
    editableInInstance: definition.source === 'user',
  }));
  const body = fields.length ? fields.map((field) => inputMarkup(field, 'geometry')).join('') : '<p class="empty-state">当前模板没有几何参数。</p>';
  return sectionMarkup('geometry', SECTION_META.geometry[0], SECTION_META.geometry[1], `<div class="field-grid">${body}</div>`, fields.length);
}

function sectionMarkup(key, label, description, body, count) {
  return `<details class="card instance-section" open data-section-card="${key}"><summary><span><b>${escapeHtml(label)}</b><small>${escapeHtml(description)}</small></span><span class="section-count">${count}</span></summary><div class="section-body">${body}</div></details>`;
}

function definitionSection(key) {
  const definition = state.definition[key];
  const [fallbackLabel, fallbackDescription] = SECTION_META[key];
  const label = definition.label || fallbackLabel;
  const description = definition.description || fallbackDescription;
  if (definition.collection) {
    const rows = state.values[key];
    const rowMarkup = rows.map((row, index) => `<div class="collection-row"><div class="field-grid">${(definition.fields || []).map((field) => inputMarkup(field, key, index)).join('')}</div><button type="button" class="remove-row" data-remove="${key}" data-row="${index}" aria-label="删除${escapeHtml(label)}项">删除</button></div>`).join('');
    const empty = rows.length ? '' : `<p class="empty-state">当前没有${escapeHtml(label)}项，生成时保存空数组。</p>`;
    const route = key === 'processing' && definition.routeDefinition ? `<div class="route-summary"><b>${escapeHtml(definition.routeDefinition.name)}</b><span>${escapeHtml(definition.routeDefinition.routeId)}</span><small>必需：${escapeHtml(definition.routeDefinition.requiredProcesses.join('、') || '未指定')} · 可替代：${escapeHtml(definition.routeDefinition.alternativeProcesses.join('、') || '无')}</small></div>` : '';
    const atMaximum = Number.isFinite(definition.maxItems) && rows.length >= definition.maxItems;
    const limit = definition.maxItems !== undefined ? `，最多 ${definition.maxItems} 项` : '';
    return sectionMarkup(key, label, description, `${route}${rowMarkup}${empty}<button type="button" class="add-row" data-add="${key}"${atMaximum ? ' disabled aria-disabled="true"' : ''}>+ 添加${escapeHtml(label)}项</button><small class="collection-limit">至少 ${definition.minItems || 0} 项${limit}</small>`, `${rows.length} 项`);
  }
  const fields = definition.fields || [];
  const body = fields.length ? `<div class="field-grid">${fields.map((field) => inputMarkup(field, key)).join('')}</div>` : '<p class="empty-state">模板未声明额外字段，生成时保存空对象。</p>';
  return sectionMarkup(key, label, description, body, `${fields.length} 字段`);
}

function renderForm() {
  $('#instanceSections').innerHTML = SECTION_ORDER.map((key) => key === 'geometry' ? geometrySection() : definitionSection(key)).join('');
}

function coerceInput(input) {
  if (input.type === 'file') return input.files?.[0]?.name || '';
  if (input.tagName === 'SELECT' && ['true', 'false'].includes(input.value)) return input.value === 'true';
  if (input.type === 'number') return input.value === '' ? '' : Number(input.value);
  return input.value;
}

function syncInputs() {
  document.querySelectorAll('[data-section][data-field]').forEach((input) => {
    if (input.disabled || input.readOnly) return;
    const { section, field, row } = input.dataset;
    const value = coerceInput(input);
    if (row === undefined) state.values[section][field] = value;
    else state.values[section][Number(row)][field] = value;
  });
}

function addCollectionRow(section) {
  syncInputs();
  const definition = state.definition[section];
  if (Number.isFinite(definition.maxItems) && state.values[section].length >= definition.maxItems) {
    setPageStatus(`${definition.label || SECTION_META[section]?.[0] || section}最多允许 ${definition.maxItems} 项。`);
    return;
  }
  state.values[section].push(Object.fromEntries((definition.fields || []).map((field) => [field.id, defaultValue(field)])));
  renderForm();
}

function removeCollectionRow(section, index) {
  syncInputs();
  const minimum = state.definition[section].minItems || 0;
  if (state.values[section].length <= minimum) {
    setPageStatus(`${state.definition[section].label || SECTION_META[section]?.[0] || section}至少需要 ${minimum} 项。`);
    return;
  }
  state.values[section].splice(index, 1);
  renderForm();
}

function uniqueInstanceId(templateId) {
  return `test-${templateId}-${Date.now().toString(36)}`;
}

async function loadTemplate(templateId) {
  if (!templateId) return;
  setPageStatus('正在读取本地模板定义…');
  $('#generateInstance').disabled = true;
  try {
    const payload = await api(`/api/template/${encodeURIComponent(templateId)}`);
    state.bundle = payload.bundle || {
      templateJson: payload.templateJson,
      geometryJson: payload.geometryJson,
      validationJson: payload.validationJson,
      interfacesJson: payload.interfacesJson,
    };
    const template = state.bundle.templateJson;
    state.definition = normalizeDefinition(template);
    initializeValues();
    $('#instanceId').value = uniqueInstanceId(template.templateId);
    const listItem = state.templates.find((item) => item.id === templateId);
    $('#templateReadiness').className = `status ${listItem?.compilerReady ? 'success' : 'warning'}`;
    $('#templateReadiness').textContent = listItem?.compilerReady ? '已通过编译准入' : '可用于临时验证';
    $('#templateSummary').textContent = `${template.name || template.templateId} · ${template.category || '未分类'} · 原料：${template.materialCategory || '未指定'}/${template.materialRequirement?.materialType || '未指定类型'} · v${template.templateVersion || '1.0.0'} · ${Object.keys(template.parameters || {}).length} 个参数`;
    renderForm();
    $('#generateInstance').disabled = false;
    setPageStatus('模板已加载，正在使用默认值生成首个实例…');
    await generateInstance();
  } catch (error) {
    $('#instanceSections').innerHTML = `<div class="card empty-state">${escapeHtml(error.message)}</div>`;
    setPageStatus(`模板加载失败：${error.message}`);
  }
}

function buildRequest() {
  syncInputs();
  (state.definition.forming.fields || []).forEach((field) => {
    if (['parameter', 'computed'].includes(field.source)) {
      state.values.forming[field.id] = state.values.geometry[field.parameterRef || field.id] ?? field.default ?? '';
    }
  });
  const parameters = {};
  const material = {};
  Object.entries(state.bundle.templateJson.parameters || {}).forEach(([id, definition]) => {
    if (definition.source === 'user') parameters[id] = state.values.geometry[id];
    if (definition.source === 'material') material[id] = state.values.material[id] ?? state.values.geometry[id];
  });
  const instanceInformation = Object.fromEntries(['material', 'forming', 'processing', 'hardware', 'other', 'attachments'].map((key) => [key, state.values[key]]));
  return {
    bundle: state.bundle,
    instanceId: $('#instanceId').value.trim(),
    parameters,
    material,
    instanceInformation,
  };
}

function assetLink(url, label, kind) {
  return `<a href="${escapeHtml(url)}" target="_blank" rel="noopener"><b>${escapeHtml(kind)}</b><span>${escapeHtml(label)}</span></a>`;
}

function renderResult(result, request) {
  const report = result.report || {};
  const checks = report.checks || report.results || [];
  const passed = ['passed', 'ok'].includes(report.status) || report.ok === true || (Array.isArray(checks) && checks.length > 0 && checks.every((item) => item.passed !== false));
  $('#previewStatus').className = `status ${passed ? 'success' : 'warning'}`;
  $('#previewStatus').textContent = passed ? '生成并校验通过' : '已生成，需检查校验';
  $('#assets').innerHTML = [
    assetLink(result.step, '可信 CAD 模型', 'STEP'),
    assetLink(result.glb, '三维预览模型', 'GLB'),
    assetLink(result.instance, '完整实例数据', 'JSON'),
    assetLink(result.interfaces, '已求值接口', 'JSON'),
    assetLink(result.reportUrl, '校验报告', 'REPORT'),
    result.cad?.snapshot ? assetLink(result.cad.snapshot, 'CAD 检查快照', 'PNG') : '',
  ].join('');
  const interfaceCount = result.interfaceDocument?.interfaces?.length || 0;
  const solidCount = result.cad?.inspection?.solidCount ?? result.cad?.solidCount ?? '—';
  $('#resultSummary').innerHTML = `<dl><div><dt>实例编号</dt><dd>${escapeHtml(request.instanceId)}</dd></div><div><dt>模板</dt><dd>${escapeHtml(state.bundle.templateJson.templateId)}</dd></div><div><dt>校验</dt><dd>${escapeHtml(report.status || (passed ? 'passed' : 'completed'))}</dd></div><div><dt>实体数</dt><dd>${escapeHtml(solidCount)}</dd></div><div><dt>接口数</dt><dd>${interfaceCount}</dd></div><div><dt>实例信息</dt><dd>六类完整输出</dd></div></dl>`;
  $('#runLog').textContent = [result.stdout, result.stderr, result.cad?.inspection ? JSON.stringify(result.cad.inspection, null, 2) : ''].filter(Boolean).join('\n\n') || '生成完成，无额外日志。';
}

function disposeViewer() {
  if (!state.viewer) return;
  cancelAnimationFrame(state.viewer.frame);
  state.viewer.observer.disconnect();
  state.viewer.scene.traverse((object) => {
    object.geometry?.dispose?.();
    const materials = Array.isArray(object.material) ? object.material : [object.material];
    materials.filter(Boolean).forEach((material) => material.dispose?.());
  });
  state.viewer.renderer.dispose();
  state.viewer = null;
}

function setView(view) {
  if (!state.viewer) return;
  const { camera, controls, center, radius } = state.viewer;
  const direction = view === 'front' ? [0, 0, 1] : view === 'top' ? [0, 1, 0.001] : [1, 0.8, 1];
  camera.position.set(center.x + direction[0] * radius * 2.2, center.y + direction[1] * radius * 2.2, center.z + direction[2] * radius * 2.2);
  camera.up.set(0, 1, 0);
  controls.target.copy(center);
  camera.lookAt(center);
  controls.update();
}

async function loadGlb(url) {
  const gltf = await new GLTFLoader().loadAsync(`${url}?t=${Date.now()}`);
  disposeViewer();
  const host = $('#viewer');
  host.innerHTML = '';
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0d1b2d);
  const camera = new THREE.PerspectiveCamera(42, Math.max(host.clientWidth, 1) / Math.max(host.clientHeight, 1), 0.001, 10000);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(host.clientWidth, host.clientHeight);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  host.append(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x1c3552, 2.2));
  const light = new THREE.DirectionalLight(0xffffff, 2.5); light.position.set(4, 6, 5); scene.add(light);
  scene.add(gltf.scene);
  const box = new THREE.Box3().setFromObject(gltf.scene);
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const radius = Math.max(size.x, size.y, size.z, 0.001);
  const grid = new THREE.GridHelper(radius * 3, 20, 0x5d7594, 0x29415f); grid.position.y = box.min.y; scene.add(grid);
  const axes = new THREE.AxesHelper(radius * 0.8); scene.add(axes);
  camera.near = Math.max(radius / 1000, 0.00001); camera.far = radius * 100; camera.updateProjectionMatrix();
  const observer = new ResizeObserver(() => {
    const width = Math.max(host.clientWidth, 1); const height = Math.max(host.clientHeight, 1);
    renderer.setSize(width, height); camera.aspect = width / height; camera.updateProjectionMatrix();
  });
  observer.observe(host);
  state.viewer = { scene, camera, renderer, controls, center, radius, grid, axes, observer, frame: 0 };
  grid.visible = axes.visible = $('#showAxes').checked;
  setView('iso');
  const animate = () => {
    if (!state.viewer) return;
    controls.update(); renderer.render(scene, camera);
    state.viewer.frame = requestAnimationFrame(animate);
  };
  animate();
}

async function generateInstance() {
  if (!state.bundle) return;
  const form = $('#instanceForm');
  if (!$('#instanceId').value.trim()) {
    $('#instanceId').setCustomValidity('请填写实例编号');
  } else $('#instanceId').setCustomValidity('');
  if (!form.checkValidity() || !$('#instanceId').checkValidity()) {
    const invalid = !$('#instanceId').checkValidity() ? $('#instanceId') : form.querySelector(':invalid');
    form.reportValidity(); $('#instanceId').reportValidity(); invalid?.focus();
    setPageStatus('请先补全标有 * 的必填实例信息。');
    return;
  }
  const request = buildRequest();
  const button = $('#generateInstance');
  button.disabled = true; button.textContent = '正在生成可信模型…';
  $('#previewStatus').className = 'status loading'; $('#previewStatus').textContent = '编译与校验中';
  setPageStatus('正在通过本地可信 CAD 编译器生成实例，请稍候…');
  try {
    const result = await api('/api/verify', request);
    renderResult(result, request);
    await loadGlb(result.glb);
    setPageStatus('实例生成完成。可检查三维模型、校验结果和完整实例 JSON。');
  } catch (error) {
    $('#previewStatus').className = 'status error'; $('#previewStatus').textContent = '生成失败';
    $('#runLog').textContent = error.message;
    setPageStatus(`实例生成失败：${error.message}`);
  } finally {
    button.disabled = false; button.textContent = '生成并验证实例';
  }
}

async function initialize() {
  try {
    const payload = await api('/api/templates');
    state.templates = payload.items || payload.templates || [];
    $('#templateSelect').innerHTML = '<option value="">请选择零部件模板</option>' + state.templates.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.name)} · ${escapeHtml(item.materialCategory || '未指定原料')} · ${escapeHtml(item.id)}</option>`).join('');
    setPageStatus(`已加载 ${state.templates.length} 个本地模板。请选择模板开始测试。`);
  } catch (error) {
    $('#templateSelect').innerHTML = '<option value="">模板列表加载失败</option>';
    setPageStatus(`初始化失败：${error.message}`);
  }
}

$('#templateSelect').addEventListener('change', (event) => loadTemplate(event.target.value));
$('#instanceSections').addEventListener('click', (event) => {
  const add = event.target.closest('[data-add]');
  const remove = event.target.closest('[data-remove]');
  if (add) addCollectionRow(add.dataset.add);
  if (remove) removeCollectionRow(remove.dataset.remove, Number(remove.dataset.row));
});
$('#generateInstance').addEventListener('click', generateInstance);
document.querySelectorAll('[data-view]').forEach((button) => button.addEventListener('click', () => setView(button.dataset.view)));
$('#showAxes').addEventListener('change', (event) => {
  if (!state.viewer) return;
  state.viewer.grid.visible = state.viewer.axes.visible = event.target.checked;
});

initialize();
