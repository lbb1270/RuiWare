# RuiWare Trusted CAD Compiler

This package compiles schema-validated declarative part templates into OCP
B-Rep geometry. Template JSON can reference only registered geometry operators;
it cannot import or execute Python code.

Run from `part-templates`:

```powershell
python -m cad_compiler preview --template <template-dir> --parameters <request.json> --glb <preview.glb>
python -m cad_compiler instance --template <template-dir> --instance <instance.json> --output-dir <output-dir>
```

The compiler currently supports millimeter-based closed sketches, extrusion,
linear patterns, transforms, fillets, and Boolean cut/fuse/common operations.
STEP is the primary exact CAD output; GLB is meshed from the same final B-Rep.

See [docs/protocol.md](docs/protocol.md) for the complete JSON contract,
operator registry, interface expansion rules, outputs, and resource limits.

Process-level time and memory isolation belongs to the Studio job supervisor and
is intentionally outside this standalone first phase.
