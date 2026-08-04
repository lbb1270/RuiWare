# Declarative Part Template Studio

This is an isolated copy of the original Studio. It reads only templates under
`../compiler-test-templates` and invokes `../cad_compiler`; it never executes a
template `generator.py`.

```powershell
cd part-templates\studio-compiler
python server.py --port 4261
```

Open <http://127.0.0.1:4261>.

The workbench header links to a standalone instance generator at
<http://127.0.0.1:4261/instance-generator.html>. It loads Studio's local
templates, collects geometry plus the six fixed instance-information sections,
and generates STEP, GLB, instance JSON, resolved interfaces, and a validation
report for integration testing. It does not connect to the RuiWare database,
material library, part library, or any RuiWare API.

`template.json` may also carry an `instanceDefinition` aligned with the RuiWare
part library. It defines the material, forming, processing, hardware, other,
and attachment fields that are resolved or filled when a part instance is
created; these business fields are never executed as geometry code.

Every compiler template declares one `materialCategory` using the RuiWare
material-library groups (`卷材`, `板材`, `管材`, `型钢`, `五金`, or `粉末`).
The category constrains later material selection; a concrete material record is
still selected and snapshotted when an instance is created.

The generator also supports optional engineering definitions without turning
them into geometry code:

- `materialRequirement` declares the material type, selection policy, and the
  geometry parameters that must be mapped from the selected material record.
- `datumDefinitions` and `criticalTolerances` record drawing/inspection intent;
  production drawings remain the authoritative presentation of full GD&T.
- `instanceDefinition.processing.routeDefinition` declares the primary and
  alternative manufacturing processes used by the instance form.
- interface `contract` objects define mating type, role, installation direction,
  critical dimensions, compatibility, and required hardware.
- validation rules may be classified as design, manufacturing, or assembly
  checks. Compiler reports expose calculated geometry properties, but do not
  claim a standalone part load capacity without an upper-level structural model
  or test basis.
