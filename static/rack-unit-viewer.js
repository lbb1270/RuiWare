import * as THREE from "/vendor/three/three.module.js";
import {OrbitControls} from "/component-template/vendor/controls/OrbitControls.js";
import {TransformControls} from "/component-template/vendor/controls/TransformControls.js";
import {GLTFLoader} from "/component-template/vendor/loaders/GLTFLoader.js";

const MODEL_SCALE = 0.001;
const loader = new GLTFLoader();
const modelCache = new Map();

function loadModel(url) {
  if (!modelCache.has(url)) {
    modelCache.set(url, new Promise((resolve, reject) => {
      loader.load(url, (gltf) => resolve(gltf.scene), undefined, reject);
    }));
  }
  return modelCache.get(url).then((scene) => scene.clone(true));
}

function disposeObject(object) {
  object.traverse((child) => {
    child.geometry?.dispose?.();
    const materials = Array.isArray(child.material) ? child.material : [child.material];
    for (const material of materials) material?.dispose?.();
  });
}

function matrixFromRows(rows) {
  const matrix = Array.isArray(rows) && rows.length === 4 ? rows : [
    [1, 0, 0, 0],
    [0, 1, 0, 0],
    [0, 0, 1, 0],
    [0, 0, 0, 1],
  ];
  const result = new THREE.Matrix4();
  result.set(
    Number(matrix[0][0]), Number(matrix[0][1]), Number(matrix[0][2]), Number(matrix[0][3]) * MODEL_SCALE,
    Number(matrix[1][0]), Number(matrix[1][1]), Number(matrix[1][2]), Number(matrix[1][3]) * MODEL_SCALE,
    Number(matrix[2][0]), Number(matrix[2][1]), Number(matrix[2][2]), Number(matrix[2][3]) * MODEL_SCALE,
    Number(matrix[3][0]), Number(matrix[3][1]), Number(matrix[3][2]), Number(matrix[3][3]),
  );
  return result;
}

function modelRotation(templateId) {
  return ["tpl-001", "tpl-002", "tpl-004"].includes(templateId)
    ? new THREE.Euler(Math.PI / 2, 0, 0)
    : new THREE.Euler(0, 0, 0);
}

function createFootPlateMesh(size, color) {
  const [width, depth, thickness] = size;
  const shape = new THREE.Shape();
  shape.moveTo(-width / 2, -depth / 2);
  shape.lineTo(width / 2, -depth / 2);
  shape.lineTo(width / 2, depth / 2);
  shape.lineTo(-width / 2, depth / 2);
  shape.closePath();
  const offsetX = Math.max(width / 2 - 0.025, 0.018);
  const offsetY = Math.max(depth / 2 - 0.025, 0.018);
  for (const [x, y] of [[-offsetX, -offsetY], [offsetX, -offsetY], [offsetX, offsetY], [-offsetX, offsetY]]) {
    const hole = new THREE.Path();
    hole.absellipse(x, y, 0.009, 0.009, 0, Math.PI * 2, false, 0);
    shape.holes.push(hole);
  }
  const geometry = new THREE.ExtrudeGeometry(shape, {
    depth: thickness,
    bevelEnabled: true,
    bevelSegments: 1,
    bevelSize: Math.min(0.002, thickness / 3),
    bevelThickness: Math.min(0.001, thickness / 4),
  });
  geometry.translate(0, 0, -thickness / 2);
  const material = new THREE.MeshStandardMaterial({color, roughness: 0.5, metalness: 0.35});
  const mesh = new THREE.Mesh(geometry, material);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function nodeColor(node) {
  if (node.partTemplateId === "tpl-001") return 0x188c91;
  if (node.partTemplateId === "tpl-002") return 0xf28c28;
  if (node.partTemplateId === "tpl-003") return 0x5c6bc0;
  if (node.partTemplateId === "tpl-004") return 0xd94f70;
  if (node.partRef) return 0x607d8b;
  return 0x8aa5ad;
}

export async function mountRackUnitViewer({host, result, onSelection, onMessage}) {
  const viewer = new RackUnitViewer({host, result, onSelection, onMessage});
  await viewer.init();
  return viewer;
}

class RackUnitViewer {
  constructor({host, result, onSelection, onMessage}) {
    this.host = host;
    this.result = result || {nodes: []};
    this.onSelection = onSelection || (() => {});
    this.onMessage = onMessage || (() => {});
    this.objectById = new Map();
    this.boxById = new Map();
    this.realModelById = new Map();
    this.pointer = new THREE.Vector2();
    this.raycaster = new THREE.Raycaster();
    this.selectedNodeId = "";
    this.interactionMode = "view";
    this.destroyed = false;
  }

  async init() {
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xf3f8fa);
    this.camera = new THREE.PerspectiveCamera(32, 1, 0.001, 10000);
    this.camera.up.set(0, 0, 1);
    this.camera.position.set(6, -7, 5);

    this.renderer = new THREE.WebGLRenderer({antialias: true});
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.host.replaceChildren(this.renderer.domElement);

    this.orbit = new OrbitControls(this.camera, this.renderer.domElement);
    this.orbit.enableDamping = true;
    this.orbit.screenSpacePanning = false;
    this.orbit.minPolarAngle = 0.12;
    this.orbit.maxPolarAngle = Math.PI / 2 - 0.035;
    this.orbit.minDistance = 0.25;

    this.transform = new TransformControls(this.camera, this.renderer.domElement);
    this.transform.setSpace("world");
    this.transform.setTranslationSnap(0.1);
    this.transform.setRotationSnap(THREE.MathUtils.degToRad(15));
    this.transformHelper = this.transform.getHelper();
    this.transformHelper.visible = false;
    this.scene.add(this.transformHelper);

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x66808a, 1.9));
    const key = new THREE.DirectionalLight(0xffffff, 2.4);
    key.position.set(7, -8, 12);
    key.castShadow = true;
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0xb7e8ea, 1.1);
    fill.position.set(-6, 7, 5);
    this.scene.add(fill);

    this.assembly = new THREE.Group();
    this.rackContent = new THREE.Group();
    this.assembly.add(this.rackContent);
    this.scene.add(this.assembly);

    this.ground = new THREE.Group();
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(60, 60),
      new THREE.MeshStandardMaterial({color: 0xe9f1f3, roughness: 0.95, metalness: 0, side: THREE.DoubleSide}),
    );
    floor.position.z = -0.004;
    floor.receiveShadow = true;
    this.ground.add(floor);
    this.grid = new THREE.GridHelper(60, 120, 0x78939b, 0xc7d6da);
    this.grid.rotation.x = Math.PI / 2;
    this.grid.position.z = 0.002;
    this.grid.material.opacity = 0.72;
    this.grid.material.transparent = true;
    this.ground.add(this.grid);
    this.scene.add(this.ground);
    this.axes = new THREE.AxesHelper(1.2);
    this.axes.position.z = 0.008;
    this.scene.add(this.axes);

    this.help = document.createElement("div");
    this.help.className = "rud-viewer-help";
    this.help.textContent = "左键旋转视角 · 右键平移 · 滚轮缩放";
    this.host.append(this.help);

    this.buildBoxes();
    await this.loadAllModels();
    this.placeRackOnGround();
    this.bindEvents();
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(this.host);
    this.resize();
    this.fit();
    this.animate();
  }

  buildBoxes() {
    const parts = (this.result.nodes || []).filter((node) => node.semanticType === "part");
    for (const node of parts) {
      const root = new THREE.Group();
      root.name = node.nodeId;
      root.userData.nodeId = node.nodeId;
      root.matrixAutoUpdate = false;
      root.matrix.copy(matrixFromRows(node.transform?.matrix));

      const bounds = node.bounds || {center: [0, 0, 0], size: [100, 100, 100]};
      const size = bounds.size.map((value) => Math.max(Number(value) * MODEL_SCALE, 0.004));
      const color = nodeColor(node);
      const mesh = node.partRef === "db001"
        ? createFootPlateMesh(size, color)
        : new THREE.Mesh(
          new THREE.BoxGeometry(...size),
          new THREE.MeshStandardMaterial({
            color,
            roughness: 0.62,
            metalness: 0.12,
            transparent: true,
            opacity: 0.62,
          }),
        );
      mesh.position.fromArray((bounds.center || [0, 0, 0]).map((value) => Number(value) * MODEL_SCALE));
      mesh.userData.nodeId = node.nodeId;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      root.add(mesh);
      this.rackContent.add(root);
      this.objectById.set(node.nodeId, root);
      this.boxById.set(node.nodeId, mesh);
    }
  }

  placeRackOnGround() {
    const bounds = new THREE.Box3().setFromObject(this.rackContent);
    if (bounds.isEmpty()) return;
    const center = bounds.getCenter(new THREE.Vector3());
    this.rackContent.position.set(-center.x, -center.y, -bounds.min.z);
    this.assembly.updateMatrixWorld(true);
  }

  bindEvents() {
    this.onPointerDown = (event) => {
      if (this.transform.dragging || this.transform.axis) return;
      const rect = this.renderer.domElement.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      this.pointer.set(
        ((event.clientX - rect.left) / rect.width) * 2 - 1,
        -((event.clientY - rect.top) / rect.height) * 2 + 1,
      );
      this.raycaster.setFromCamera(this.pointer, this.camera);
      const hits = this.raycaster.intersectObjects([...this.objectById.values()], true);
      let object = hits[0]?.object || null;
      while (object && !object.userData.nodeId) object = object.parent;
      if (object?.userData.nodeId) {
        this.selectNode(object.userData.nodeId);
        this.onSelection(object.userData.nodeId);
      }
    };
    this.renderer.domElement.addEventListener("pointerdown", this.onPointerDown);

    this.onTransformDragging = (event) => {
      this.orbit.enabled = !event.value;
    };
    this.onTransformChange = () => {
      if (this.interactionMode === "translate") this.assembly.position.z = 0;
      if (this.interactionMode === "rotate") {
        this.assembly.rotation.x = 0;
        this.assembly.rotation.y = 0;
      }
      this.assembly.updateMatrixWorld(true);
      this.selectionHelper?.update?.();
    };
    this.transform.addEventListener("dragging-changed", this.onTransformDragging);
    this.transform.addEventListener("objectChange", this.onTransformChange);
  }

  async loadAllModels() {
    const nodes = (this.result.nodes || []).filter((node) => node.semanticType === "part" && node.meshKey);
    const loaded = await Promise.allSettled(nodes.map((node) => this.loadSelectedModel(node.nodeId, true)));
    const successCount = loaded.filter((item) => item.status === "fulfilled" && item.value).length;
    if (successCount) this.onMessage(`已加载 ${successCount} 个真实零件模型。`);
  }

  async selectNode(nodeId) {
    if (!this.objectById.has(nodeId)) return;
    this.selectedNodeId = nodeId;
    if (this.selectionHelper) {
      this.scene.remove(this.selectionHelper);
      this.selectionHelper.geometry?.dispose?.();
      this.selectionHelper.material?.dispose?.();
    }
    const root = this.objectById.get(nodeId);
    this.selectionHelper = new THREE.BoxHelper(root, 0x00b7bd);
    this.selectionHelper.material.depthTest = false;
    this.selectionHelper.renderOrder = 10;
    this.scene.add(this.selectionHelper);
    await this.loadSelectedModel(nodeId);
  }

  async loadSelectedModel(nodeId, silent = false) {
    if (this.realModelById.has(nodeId)) return true;
    const node = (this.result.nodes || []).find((item) => item.nodeId === nodeId);
    if (!node?.meshKey) return false;
    try {
      const model = await loadModel(node.meshKey);
      if (this.destroyed || this.realModelById.has(nodeId)) return false;
      model.rotation.copy(modelRotation(node.partTemplateId));
      const oriented = new THREE.Group();
      oriented.add(model);
      oriented.updateMatrixWorld(true);
      const sourceBounds = new THREE.Box3().setFromObject(oriented);
      const sourceSize = sourceBounds.getSize(new THREE.Vector3());
      const sourceCenter = sourceBounds.getCenter(new THREE.Vector3());
      model.position.sub(sourceCenter);
      oriented.updateMatrixWorld(true);
      const bounds = node.bounds || {center: [0, 0, 0], size: [100, 100, 100]};
      const targetSize = new THREE.Vector3(...bounds.size.map((value) => Math.max(Number(value) * MODEL_SCALE, 0.004)));
      oriented.scale.set(
        targetSize.x / (sourceSize.x || 1),
        targetSize.y / (sourceSize.y || 1),
        targetSize.z / (sourceSize.z || 1),
      );
      model.traverse((child) => {
        if (!child.isMesh) return;
        child.castShadow = true;
        child.receiveShadow = true;
      });
      const wrapper = new THREE.Group();
      wrapper.position.fromArray((bounds.center || [0, 0, 0]).map((value) => Number(value) * MODEL_SCALE));
      wrapper.add(oriented);
      const root = this.objectById.get(nodeId);
      root.add(wrapper);
      this.realModelById.set(nodeId, wrapper);
      const box = this.boxById.get(nodeId);
      if (box) box.visible = false;
      if (this.selectionHelper) this.selectionHelper.setFromObject(root);
      if (!silent) this.onMessage("已加载真实模型：" + (node.slotName || node.nodeId));
      return true;
    } catch (error) {
      if (!silent) this.onMessage("真实模型加载失败，继续使用包围盒：" + error.message);
      return false;
    }
  }

  fit() {
    const bounds = new THREE.Box3().setFromObject(this.assembly);
    if (bounds.isEmpty()) return;
    const size = bounds.getSize(new THREE.Vector3());
    const center = bounds.getCenter(new THREE.Vector3());
    const maxSize = Math.max(size.x, size.y, size.z, 1);
    const distance = Math.max(maxSize / (2 * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2))) * 1.35, 2.5);
    const direction = new THREE.Vector3(0.52, -1.8, 0.9).normalize();
    this.camera.position.copy(center).addScaledVector(direction, distance);
    this.camera.near = Math.max(distance / 1000, 0.001);
    this.camera.far = Math.max(distance * 80, 100);
    this.camera.updateProjectionMatrix();
    this.orbit.target.copy(center);
    this.orbit.update();
  }

  setInteractionMode(mode) {
    this.interactionMode = ["translate", "rotate"].includes(mode) ? mode : "view";
    this.transform.detach();
    this.transformHelper.visible = false;
    this.orbit.enabled = true;
    if (this.interactionMode === "view") {
      this.help.textContent = "左键旋转视角 · 右键平移 · 滚轮缩放";
      return this.interactionMode;
    }
    this.transform.setMode(this.interactionMode);
    this.transform.showX = this.interactionMode === "translate";
    this.transform.showY = this.interactionMode === "translate";
    this.transform.showZ = this.interactionMode === "rotate";
    this.transform.attach(this.assembly);
    this.transformHelper.visible = true;
    this.help.textContent = this.interactionMode === "translate"
      ? "拖动红色 / 绿色轴，在固定底面上移动货架"
      : "拖动蓝色圆环，绕底面法线旋转货架";
    return this.interactionMode;
  }

  resetAssemblyTransform() {
    this.assembly.position.set(0, 0, 0);
    this.assembly.rotation.set(0, 0, 0);
    this.assembly.scale.set(1, 1, 1);
    this.assembly.updateMatrixWorld(true);
    this.selectionHelper?.update?.();
    this.fit();
  }

  resize() {
    const width = Math.max(this.host.clientWidth, 1);
    const height = Math.max(this.host.clientHeight, 1);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
  }

  animate() {
    if (this.destroyed) return;
    this.animationFrame = requestAnimationFrame(() => this.animate());
    this.orbit.update();
    this.selectionHelper?.update?.();
    this.renderer.render(this.scene, this.camera);
  }

  dispose() {
    this.destroyed = true;
    cancelAnimationFrame(this.animationFrame);
    this.resizeObserver?.disconnect();
    this.renderer?.domElement?.removeEventListener("pointerdown", this.onPointerDown);
    this.transform?.removeEventListener("dragging-changed", this.onTransformDragging);
    this.transform?.removeEventListener("objectChange", this.onTransformChange);
    this.transform?.detach();
    this.transform?.dispose?.();
    this.orbit?.dispose();
    if (this.selectionHelper) {
      this.selectionHelper.geometry?.dispose?.();
      this.selectionHelper.material?.dispose?.();
    }
    disposeObject(this.assembly);
    disposeObject(this.ground);
    this.axes?.geometry?.dispose?.();
    this.axes?.material?.dispose?.();
    this.renderer?.dispose();
    this.host?.replaceChildren();
  }
}
