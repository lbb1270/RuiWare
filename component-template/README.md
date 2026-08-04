# RuiWare Component Template Editor

Independent component assembly editor mounted by the component library page.

The scene registry, selection model, live transform workflow, grouped bounding-box
transform, and single-commit undo history are adapted from PascalOrg Editor
(`editor-main`, MIT license). The module is intentionally framework-neutral and
does not import RuiWare application state.

Features:

- Real GLB part loading
- Orbit, pan, zoom, fit view, axes
- Single and multi-selection
- Translate/rotate gizmos with grid and angle snapping
- World/local transform spaces
- Undo/redo and delete
- Interface marker display
- Point/plane mating constraints with offset
- Constraint and transform persistence in component template JSON

