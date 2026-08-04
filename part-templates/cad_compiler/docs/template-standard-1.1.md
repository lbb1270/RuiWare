# RuiWare part template standard 1.1

## Trusted compiler inputs

Every template directory contains exactly four compiler input documents:

```text
template.json
geometry.json
validation.json
interfaces.json
```

The compiler ignores all executable source files. Library admission metadata
and test requests are not compiler inputs.

## Library quality artifacts

Published library templates also provide deterministic requests:

```text
examples/nominal.request.json
examples/minimum.request.json
examples/maximum.request.json
examples/enum-cases.request.json
```

Studio generates `admission-report.json`. The report is valid only while its
bundle hash, compiler version, and operator-set version match the current
template and compiler.

## Naming and coordinates

- Template IDs use lowercase letters, digits, and hyphens.
- Parameter IDs use lowerCamelCase and remain stable after publication.
- Units are millimeters and angles are degrees.
- Frames are right-handed. Each template declares its primary axis and origin
  policy in `coordinateSystem`.
- Topological face and edge indices are forbidden in interfaces and selectors.

## Geometry and bodies

`geometry.json` declares `operatorSetVersion`. Operator input names and resolved
argument JSON Schemas come only from the executable registry. Templates default
to `singleBody`; disconnected results require an explicit `multiBody` policy.

## Admission

A template is compiler-ready only after all of these gates pass:

1. Four document JSON Schemas.
2. Cross-document parameter references and category taxonomy.
3. Geometry graph signatures, types, and operator-set compatibility.
4. Nominal preview compilation.
5. One-at-a-time minimum, maximum, boolean, and enum parameter cases.
6. STEP/GLB consistency and final body policy.

Boundary cases rejected by an explicit validation rule are recorded as
`guarded`; schema, operator, B-Rep, export, and internal failures reject the
template.
