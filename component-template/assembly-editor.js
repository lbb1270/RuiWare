import * as THREE from "/vendor/three/three.module.js";
import {OrbitControls} from "./vendor/controls/OrbitControls.js";
import {TransformControls} from "./vendor/controls/TransformControls.js";
import {GLTFLoader} from "./vendor/loaders/GLTFLoader.js";
import {
  AssemblyStore,
  interfaceTuple,
  normalizeTransform,
  rotateSelectionAroundPivot,
  translateSelection,
} from "./assembly-core.js";

const MODEL_SCALE = 0.001;
const loader = new GLTFLoader();
const modelCache = new Map();
const interfaceCache = new Map();

function assetUrl(value) {
  if (!value) return "";
  if (/^(https?:|blob:|data:|\/)/.test(value)) return value;
  return `/${String(value).replace(/^\.\//, "")}`;
}

function loadModel(url) {
  const resolved = assetUrl(url);
  if (!modelCache.has(resolved)) {
    modelCache.set(resolved, new Promise((resolve, reject) => {
      loader.load(resolved, (gltf) => resolve(gltf.scene), undefined, reject);
    }));
  }
  return modelCache.get(resolved).then((scene) => scene.clone(true));
}

async function loadInterfaces(url) {
  const resolved = assetUrl(url);
  if (!resolved) return [];
  if (!interfaceCache.has(resolved)) {
    interfaceCache.set(resolved, fetch(resolved)
      .then((response) => response.ok ? response.json() : {interfaces: []})
      .then((data) => Array.isArray(data.interfaces) ? data.interfaces : [])
      .catch(() => []));
  }
  return interfaceCache.get(resolved);
}

function disposeObject(object) {
  object.traverse((child) => {
    child.geometry?.dispose?.();
    const materials = Array.isArray(child.material) ? child.material : [child.material];
    for (const material of materials) material?.dispose?.();
  });
}

function slotAssets(slot) {
  const assets = slot.assets || {};
  return {
    glb: assets.glb || assets.model || slot.glb || "",
    interfaces: assets.interfaces || slot.interfacesUrl || "",
  };
}

export async function mountAssemblyEditor(options) {
  const editor = new AssemblyEditor(options);
  await editor.init();
  return editor;
}

class AssemblyEditor {
  constructor({host, draft, onSelection, onChange, onMessage}) {
    this.host = host;
    this.store = new AssemblyStore(draft);
    this.onSelection = onSelection || (() => {});
    this.onChange = onChange || (() => {});
    this.onMessage = onMessage || (() => {});
    this.objectById = new Map();
    this.helpersById = new Map();
    this.selectionBoxes = new Map();
    this.mode = "translate";
    this.space = "world";
    this.gridSnapMm = 10;
    this.angleSnapDeg = 15;
    this.showAxes = true;
    this.showInterfaces = false;
    this.destroyed = false;
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.multiStart = null;
  }

  async init() {
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xf4f7f8);
    this.camera = new THREE.PerspectiveCamera(42, 1, 0.001, 5000);
    this.camera.position.set(4, 3, 5);
    this.renderer = new THREE.WebGLRenderer({antialias: true, alpha: false});
    this.renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.shadowMap.enabled = true;
    this.host.replaceChildren(this.renderer.domElement);

    this.orbit = new OrbitControls(this.camera, this.renderer.domElement);
    this.orbit.enableDamping = true;
    this.orbit.screenSpacePanning = true;
    this.orbit.target.set(0, 0.8, 0);

    this.transform = new TransformControls(this.camera, this.renderer.domElement);
    this.transform.setMode(this.mode);
    this.transform.setSpace(this.space);
    this.transform.setTranslationSnap(this.gridSnapMm * MODEL_SCALE);
    this.transform.setRotationSnap(THREE.MathUtils.degToRad(this.angleSnapDeg));
    this.transformHelper = this.transform.getHelper();
    this.transformHelper.visible = false;
    this.scene.add(this.transformHelper);

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x71818b, 1.8));
    const key = new THREE.DirectionalLight(0xffffff, 2.6);
    key.position.set(5, 8, 6);
    key.castShadow = true;
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0xbad7e5, 1.1);
    fill.position.set(-5, 3, -4);
    this.scene.add(fill);

    this.grid = new THREE.GridHelper(20, 100, 0x81949d, 0xd6e0e4);
    this.grid.position.y = -0.001;
    this.scene.add(this.grid);
    this.axes = new THREE.AxesHelper(0.5);
    this.scene.add(this.axes);
    this.assembly = new THREE.Group();
    this.scene.add(this.assembly);

    this.unsubscribe = this.store.subscribe((snapshot) => {
      this.syncSelection(snapshot.selection);
      this.onChange(snapshot);
    });
    this.bindEvents();
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(this.host);
    this.resize();
    await this.rebuild();
    this.fit();
    this.animate();
  }

  bindEvents() {
    this.onPointerDown = (event) => {
      if (this.transform.dragging || this.transform.axis) return;
      const rect = this.renderer.domElement.getBoundingClientRect();
      this.pointer.set(
        ((event.clientX - rect.left) / rect.width) * 2 - 1,
        -((event.clientY - rect.top) / rect.height) * 2 + 1,
      );
      this.raycaster.setFromCamera(this.pointer, this.camera);
      const hits = this.raycaster.intersectObjects([...this.objectById.values()], true);
      let object = hits[0]?.object || null;
      while (object && !object.userData.slotId) object = object.parent;
      const slotId = object?.userData.slotId || null;
      this.store.select(slotId, Boolean(event.ctrlKey || event.metaKey || event.shiftKey));
      this.onSelection(this.store.selection[0] || "");
    };
    this.renderer.domElement.addEventListener("pointerdown", this.onPointerDown);

    this.transform.addEventListener("dragging-changed", (event) => {
      this.orbit.enabled = !event.value;
      if (event.value) this.beginTransform();
      else this.finishTransform();
    });
    this.transform.addEventListener("objectChange", () => this.previewTransform());

    this.onKeyDown = (event) => {
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement || event.target instanceof HTMLSelectElement) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
        event.preventDefault();
        event.shiftKey ? this.redo() : this.undo();
      } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "y") {
        event.preventDefault();
        this.redo();
      } else if (event.key === "Delete") {
        this.deleteSelection();
      } else if (event.key.toLowerCase() === "w") {
        this.setMode("translate");
      } else if (event.key.toLowerCase() === "e") {
        this.setMode("rotate");
      } else if (event.key.toLowerCase() === "f") {
        this.fit();
      }
    };
    window.addEventListener("keydown", this.onKeyDown);
  }

  async rebuild() {
    this.transform.detach();
    this.transformHelper.visible = false;
    this.store.clearRegistry();
    for (const object of this.objectById.values()) {
      this.assembly.remove(object);
      disposeObject(object);
    }
    this.objectById.clear();
    for (const helper of this.helpersById.values()) this.assembly.remove(helper);
    this.helpersById.clear();

    await Promise.all(this.store.draft.slots.map((slot) => this.addSlotObject(slot)));
    const bounds = new THREE.Box3().setFromObject(this.assembly);
    const size = bounds.isEmpty() ? new THREE.Vector3() : bounds.getSize(new THREE.Vector3());
    this.host.dataset.assemblyBounds = size.toArray().map((value) => value.toFixed(4)).join(",");
    this.syncSelection(this.store.selection);
  }

  async addSlotObject(slot) {
    const root = new THREE.Group();
    root.name = slot.slotName || slot.partName || slot.slotId;
    root.userData.slotId = slot.slotId;
    root.userData.interfaces = [];
    const transform = normalizeTransform(slot);
    root.position.fromArray(transform.position).multiplyScalar(MODEL_SCALE);
    root.rotation.set(...transform.rotation.map(THREE.MathUtils.degToRad));
    root.scale.fromArray(transform.scale);
    this.assembly.add(root);
    this.objectById.set(slot.slotId, root);
    this.store.register(slot.slotId, root);

    const assets = slotAssets(slot);
    try {
      if (!assets.glb) throw new Error("零部件没有 GLB 资产");
      const quantity = Math.max(1, Number(slot.quantity || 1));
      const spacing = Number(slot.spacing || 0) * MODEL_SCALE;
      const source = await loadModel(assets.glb);
      const sourceBounds = new THREE.Box3().setFromObject(source);
      const sourceSize = sourceBounds.getSize(new THREE.Vector3());
      const sourceUnitScale = Math.max(sourceSize.x, sourceSize.y, sourceSize.z) > 100 ? MODEL_SCALE : 1;
      for (let index = 0; index < quantity; index += 1) {
        const model = index === 0 ? source : source.clone(true);
        model.position.x = index * spacing;
        model.scale.multiplyScalar(sourceUnitScale);
        model.traverse((child) => {
          child.userData.slotId = slot.slotId;
          if (child.isMesh) {
            child.castShadow = true;
            child.receiveShadow = true;
            if (child.material) {
              child.material = child.material.clone();
              const materials = Array.isArray(child.material) ? child.material : [child.material];
              for (const material of materials) {
                if (material.color && material.color.r > 0.82 && material.color.g > 0.82 && material.color.b > 0.82) {
                  material.color.set(0x8fa6b0);
                }
                if ("metalness" in material) material.metalness = Math.max(material.metalness || 0, 0.25);
                if ("roughness" in material) material.roughness = Math.max(material.roughness || 0, 0.42);
              }
            }
          }
        });
        root.add(model);
      }
      root.userData.interfaces = await loadInterfaces(assets.interfaces);
      this.createInterfaceHelpers(root);
    } catch (error) {
      const geometry = new THREE.BoxGeometry(1, 0.08, 0.08);
      const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({color: 0x7d8b92}));
      mesh.userData.slotId = slot.slotId;
      root.add(mesh);
      this.onMessage(`${root.name}：${error.message}`);
    }
  }

  createInterfaceHelpers(root) {
    const group = new THREE.Group();
    group.visible = this.showInterfaces;
    group.userData.interfaceHelper = true;
    const interfaces = root.userData.interfaces || [];
    for (const item of interfaces.slice(0, 500)) {
      const point = interfaceTuple(item.position).map((value) => value * MODEL_SCALE);
      const normal = interfaceTuple(item.normal);
      const color = String(item.featureType || item.type).toLowerCase().includes("hole") ? 0xec6b35 : 0x00a0a6;
      const marker = new THREE.Mesh(
        new THREE.SphereGeometry(0.012, 8, 6),
        new THREE.MeshBasicMaterial({color, depthTest: false}),
      );
      marker.position.fromArray(point);
      marker.renderOrder = 20;
      marker.userData.interfaceId = item.id;
      group.add(marker);
      if (normal.some((value) => Math.abs(value) > 0.001)) {
        const arrow = new THREE.ArrowHelper(
          new THREE.Vector3(...normal).normalize(),
          new THREE.Vector3(...point),
          0.08,
          color,
          0.025,
          0.014,
        );
        group.add(arrow);
      }
    }
    root.add(group);
    this.helpersById.set(root.userData.slotId, group);
  }

  syncSelection(selection) {
    const selected = new Set(selection);
    for (const box of this.selectionBoxes.values()) {
      this.scene.remove(box);
      box.geometry?.dispose?.();
      box.material?.dispose?.();
    }
    this.selectionBoxes.clear();
    for (const [id, root] of this.objectById) {
      root.traverse((child) => {
        if (!child.isMesh || child.userData.interfaceHelper) return;
        const materials = Array.isArray(child.material) ? child.material : [child.material];
        for (const material of materials) {
          if (!material?.emissive) continue;
          material.emissive.set(selected.has(id) ? 0x127a80 : 0x000000);
          material.emissiveIntensity = selected.has(id) ? 0.32 : 0;
        }
      });
      if (selected.has(id)) {
        const box = new THREE.BoxHelper(root, 0x07888d);
        box.material.depthTest = false;
        box.renderOrder = 30;
        this.scene.add(box);
        this.selectionBoxes.set(id, box);
      }
    }
    const primary = this.objectById.get(selection[0]);
    if (primary) {
      this.transform.attach(primary);
      this.transformHelper.visible = true;
    } else {
      this.transform.detach();
      this.transformHelper.visible = false;
    }
  }

  beginTransform() {
    this.store.beginTransform();
    const selection = this.store.selection;
    this.multiStart = {
      primaryId: selection[0],
      primaryPosition: this.objectById.get(selection[0])?.position.clone(),
      primaryRotationY: this.objectById.get(selection[0])?.rotation.y || 0,
      pivot: this.computeSelectionBox()?.getCenter(new THREE.Vector3()) || new THREE.Vector3(),
      slots: selection.map((id) => {
        const slot = this.store.draft.slots.find((item) => item.slotId === id);
        return slot ? {id, transform: normalizeTransform(slot)} : null;
      }).filter(Boolean),
    };
  }

  previewTransform() {
    if (!this.multiStart) return;
    const primary = this.objectById.get(this.multiStart.primaryId);
    if (!primary) return;
    let updates;
    if (this.mode === "rotate") {
      const delta = primary.rotation.y - this.multiStart.primaryRotationY;
      updates = rotateSelectionAroundPivot(THREE, this.multiStart.slots, this.multiStart.pivot, delta);
    } else {
      const delta = primary.position.clone().sub(this.multiStart.primaryPosition);
      updates = translateSelection(this.multiStart.slots, delta);
    }
    for (const [id, transform] of updates) {
      const object = this.objectById.get(id);
      if (!object || id === this.multiStart.primaryId) continue;
      object.position.fromArray(transform.position).multiplyScalar(MODEL_SCALE);
      object.rotation.set(...transform.rotation.map(THREE.MathUtils.degToRad));
    }
    this.pendingTransforms = updates;
  }

  finishTransform() {
    if (this.pendingTransforms) {
      this.store.updateTransforms(this.pendingTransforms, {history: false});
      this.pendingTransforms = null;
    }
    this.store.commitTransform();
    this.multiStart = null;
  }

  setMode(mode) {
    this.mode = mode === "rotate" ? "rotate" : "translate";
    this.transform.setMode(this.mode);
  }

  setSpace(space) {
    this.space = space === "local" ? "local" : "world";
    this.transform.setSpace(this.space);
  }

  setSnaps(gridMm, angleDeg) {
    this.gridSnapMm = Math.max(0, Number(gridMm || 0));
    this.angleSnapDeg = Math.max(0, Number(angleDeg || 0));
    this.transform.setTranslationSnap(this.gridSnapMm ? this.gridSnapMm * MODEL_SCALE : null);
    this.transform.setRotationSnap(this.angleSnapDeg ? THREE.MathUtils.degToRad(this.angleSnapDeg) : null);
  }

  toggleAxes() {
    this.showAxes = !this.showAxes;
    this.axes.visible = this.showAxes;
    return this.showAxes;
  }

  toggleInterfaces() {
    this.showInterfaces = !this.showInterfaces;
    for (const helper of this.helpersById.values()) helper.visible = this.showInterfaces;
    return this.showInterfaces;
  }

  setVisible(slotId, visible) {
    const object = this.objectById.get(slotId);
    if (object) object.visible = visible;
  }

  computeSelectionBox() {
    const box = new THREE.Box3();
    let found = false;
    for (const id of this.store.selection) {
      const object = this.objectById.get(id);
      if (!object) continue;
      box.union(new THREE.Box3().setFromObject(object));
      found = true;
    }
    return found ? box : null;
  }

  fit(selectionOnly = false) {
    const target = selectionOnly ? this.computeSelectionBox() : new THREE.Box3().setFromObject(this.assembly);
    if (!target || target.isEmpty()) {
      this.orbit.target.set(0, 0.5, 0);
      this.camera.position.set(3, 2.2, 3.4);
      return;
    }
    const center = target.getCenter(new THREE.Vector3());
    const size = target.getSize(new THREE.Vector3());
    const distance = Math.max(size.x, size.y, size.z, 0.5) * 1.8;
    this.orbit.target.copy(center);
    this.camera.position.set(center.x + distance, center.y + distance * 0.7, center.z + distance);
    this.camera.lookAt(center);
    this.orbit.update();
  }

  getInterfaceOptions(slotId) {
    const object = this.objectById.get(slotId);
    return (object?.userData.interfaces || []).map((item) => ({
      id: item.id,
      label: `${item.id} · ${item.featureType || item.type || "接口"}`,
    }));
  }

  mate(sourceSlotId, sourceInterfaceId, targetSlotId, targetInterfaceId, offsetMm = 0, alignNormal = true) {
    const source = this.objectById.get(sourceSlotId);
    const target = this.objectById.get(targetSlotId);
    const sourceInterface = source?.userData.interfaces?.find((item) => item.id === sourceInterfaceId);
    const targetInterface = target?.userData.interfaces?.find((item) => item.id === targetInterfaceId);
    if (!source || !target || !sourceInterface || !targetInterface) throw new Error("请选择有效的装配接口");

    this.store.beginTransform();
    if (alignNormal) {
      const sourceNormal = new THREE.Vector3(...interfaceTuple(sourceInterface.normal)).normalize().transformDirection(source.matrixWorld);
      const targetNormal = new THREE.Vector3(...interfaceTuple(targetInterface.normal)).normalize().transformDirection(target.matrixWorld).negate();
      if (sourceNormal.lengthSq() && targetNormal.lengthSq()) {
        source.quaternion.premultiply(new THREE.Quaternion().setFromUnitVectors(sourceNormal, targetNormal));
      }
    }
    source.updateWorldMatrix(true, true);
    target.updateWorldMatrix(true, true);
    const sourcePoint = new THREE.Vector3(...interfaceTuple(sourceInterface.position)).multiplyScalar(MODEL_SCALE).applyMatrix4(source.matrixWorld);
    const targetNormal = new THREE.Vector3(...interfaceTuple(targetInterface.normal)).normalize().transformDirection(target.matrixWorld);
    const targetPoint = new THREE.Vector3(...interfaceTuple(targetInterface.position))
      .multiplyScalar(MODEL_SCALE)
      .applyMatrix4(target.matrixWorld)
      .add(targetNormal.multiplyScalar(Number(offsetMm || 0) * MODEL_SCALE));
    source.position.add(targetPoint.sub(sourcePoint));
    const transform = {
      position: source.position.toArray().map((value) => value / MODEL_SCALE),
      rotation: [source.rotation.x, source.rotation.y, source.rotation.z].map(THREE.MathUtils.radToDeg),
      scale: source.scale.toArray(),
    };
    this.store.updateTransforms(new Map([[sourceSlotId, transform]]), {history: false});
    this.store.draft.constraints ||= [];
    const type = alignNormal ? "plane-mate" : "point-coincident";
    this.store.draft.constraints.push({
      id: `mate-${Date.now()}`,
      type,
      sourceSlotId,
      sourceInterfaceId,
      targetSlotId,
      targetInterfaceId,
      from: `${sourceSlotId}.${sourceInterfaceId}`,
      to: `${targetSlotId}.${targetInterfaceId}`,
      offset: Number(offsetMm || 0),
      offsetMm: Number(offsetMm || 0),
      alignNormal: Boolean(alignNormal),
      drivesTransformOf: sourceSlotId,
      status: "active",
      createdBy: "assembly-editor",
      note: `${sourceSlotId}.${sourceInterfaceId} ${type} ${targetSlotId}.${targetInterfaceId}`,
    });
    this.store.commitTransform();
    this.syncSelection(this.store.selection);
  }

  undo() {
    this.store.undo();
    this.rebuild();
  }

  redo() {
    this.store.redo();
    this.rebuild();
  }

  deleteSelection() {
    this.store.deleteSelection();
    this.rebuild();
  }

  async refresh(draft) {
    this.store.setDraft(draft);
    await this.rebuild();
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
    this.orbit.update();
    for (const box of this.selectionBoxes.values()) box.update();
    this.renderer.render(this.scene, this.camera);
    this.animationFrame = requestAnimationFrame(() => this.animate());
  }

  dispose() {
    this.destroyed = true;
    cancelAnimationFrame(this.animationFrame);
    this.unsubscribe?.();
    this.resizeObserver?.disconnect();
    window.removeEventListener("keydown", this.onKeyDown);
    this.renderer.domElement.removeEventListener("pointerdown", this.onPointerDown);
    this.transform.dispose();
    this.orbit.dispose();
    for (const object of this.objectById.values()) disposeObject(object);
    this.renderer.dispose();
    this.host.replaceChildren();
  }
}
