/*
 * RuiWare assembly core.
 * Adapted from Pascal Editor's scene registry, live-transform, selection,
 * group-transform, and single-commit history patterns.
 * Pascal Editor is MIT licensed: https://github.com/pascalorg/editor
 */

const clone = (value) => structuredClone(value);

export class AssemblyStore {
  constructor(draft) {
    this.listeners = new Set();
    this.registry = new Map();
    this.selection = [];
    this.past = [];
    this.future = [];
    this.dragSnapshot = null;
    this.setDraft(draft);
  }

  setDraft(draft) {
    this.draft = draft;
    this.selection = this.selection.filter((id) => draft.slots.some((slot) => slot.slotId === id));
    this.emit();
  }

  subscribe(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  emit() {
    for (const listener of this.listeners) listener(this.snapshot());
  }

  snapshot() {
    return {
      draft: this.draft,
      selection: [...this.selection],
      canUndo: this.past.length > 0,
      canRedo: this.future.length > 0,
    };
  }

  register(id, object) {
    this.registry.set(id, object);
  }

  unregister(id) {
    this.registry.delete(id);
  }

  clearRegistry() {
    this.registry.clear();
  }

  select(id, additive = false) {
    if (!id) {
      this.selection = [];
    } else if (additive) {
      this.selection = this.selection.includes(id)
        ? this.selection.filter((item) => item !== id)
        : [...this.selection, id];
    } else {
      this.selection = [id];
    }
    this.emit();
  }

  beginTransform() {
    if (this.dragSnapshot) return;
    this.dragSnapshot = clone(this.draft.slots);
  }

  commitTransform() {
    if (!this.dragSnapshot) return;
    const before = this.dragSnapshot;
    this.dragSnapshot = null;
    if (JSON.stringify(before) === JSON.stringify(this.draft.slots)) return;
    this.past.push(before);
    this.future = [];
    this.emit();
  }

  cancelTransform() {
    if (!this.dragSnapshot) return;
    this.draft.slots = this.dragSnapshot;
    this.dragSnapshot = null;
    this.emit();
  }

  mutate(mutator, {history = true} = {}) {
    const before = history ? clone(this.draft.slots) : null;
    mutator(this.draft);
    if (history && JSON.stringify(before) !== JSON.stringify(this.draft.slots)) {
      this.past.push(before);
      this.future = [];
    }
    this.emit();
  }

  updateSlot(id, patch, options) {
    this.mutate((draft) => {
      const slot = draft.slots.find((item) => item.slotId === id);
      if (!slot) return;
      Object.assign(slot, patch);
    }, options);
  }

  updateTransforms(updates, options) {
    this.mutate((draft) => {
      for (const [id, transform] of updates) {
        const slot = draft.slots.find((item) => item.slotId === id);
        if (slot) slot.transform = clone(transform);
      }
    }, options);
  }

  deleteSelection() {
    if (!this.selection.length) return;
    const selected = new Set(this.selection);
    this.mutate((draft) => {
      draft.slots = draft.slots.filter((slot) => !selected.has(slot.slotId));
      draft.constraints = (draft.constraints || []).filter(
        (item) => !selected.has(item.sourceSlotId) && !selected.has(item.targetSlotId),
      );
    });
    this.selection = [];
    this.emit();
  }

  undo() {
    const previous = this.past.pop();
    if (!previous) return;
    this.future.push(clone(this.draft.slots));
    this.draft.slots = previous;
    this.emit();
  }

  redo() {
    const next = this.future.pop();
    if (!next) return;
    this.past.push(clone(this.draft.slots));
    this.draft.slots = next;
    this.emit();
  }
}

export function normalizeTransform(slot) {
  const transform = slot.transform || {};
  return {
    position: [...(transform.position || [0, 0, 0])].map(Number),
    rotation: [...(transform.rotation || [0, 0, 0])].map(Number),
    scale: [...(transform.scale || [1, 1, 1])].map(Number),
  };
}

export function rotateSelectionAroundPivot(THREE, starts, pivot, deltaY) {
  const rotation = new THREE.Matrix4().makeRotationY(deltaY);
  const updates = new Map();
  for (const start of starts) {
    const position = new THREE.Vector3(...start.transform.position).multiplyScalar(0.001);
    position.sub(pivot).applyMatrix4(rotation).add(pivot).multiplyScalar(1000);
    updates.set(start.id, {
      ...start.transform,
      position: position.toArray(),
      rotation: [
        start.transform.rotation[0],
        start.transform.rotation[1] + THREE.MathUtils.radToDeg(deltaY),
        start.transform.rotation[2],
      ],
    });
  }
  return updates;
}

export function translateSelection(starts, deltaMeters) {
  const updates = new Map();
  for (const start of starts) {
    updates.set(start.id, {
      ...start.transform,
      position: [
        start.transform.position[0] + deltaMeters.x * 1000,
        start.transform.position[1] + deltaMeters.y * 1000,
        start.transform.position[2] + deltaMeters.z * 1000,
      ],
    });
  }
  return updates;
}

export function interfaceTuple(value) {
  if (Array.isArray(value)) return value.map(Number);
  if (value && typeof value === "object") return [Number(value.x || 0), Number(value.y || 0), Number(value.z || 0)];
  return [0, 0, 0];
}

