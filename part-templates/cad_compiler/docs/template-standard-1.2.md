# RuiWare part template standard 1.2

## Trusted compiler inputs

Every template directory contains exactly four compiler input documents:

```text
template.json
geometry.json
validation.json
interfaces.json
```

The compiler ignores executable source files. Library admission metadata,
examples, process previews, and generated instances are not template inputs.
All four documents use `schemaVersion: "1.2"`; `geometry.json` also uses
`operatorSetVersion: "1.2"`. Protocol 1.1 documents are rejected rather than
silently upgraded.

## Library quality artifacts

Published library templates provide deterministic requests:

```text
examples/nominal.request.json
examples/minimum.request.json
examples/maximum.request.json
examples/enum-cases.request.json
```

Studio generates `admission-report.json`. The report is valid only while its
bundle hash, compiler version, operator-set version, compiler contract hash,
and admission policy version match the current environment.

## Naming and coordinates

- Template IDs use lowercase letters, digits, and hyphens.
- Parameter IDs use lowerCamelCase and remain stable after publication.
- Units are millimeters and angles are degrees.
- Frames are right-handed. Each template declares its primary axis and origin
  policy in `coordinateSystem`.
- Topological face and edge indices are forbidden in interfaces and selectors.

## Parameter ownership

Every parameter has exactly one `source`:

- `user`: an instance value. It requires both `bindingPolicy` and `lockPolicy`.
- `material`: a material snapshot value. It requires `lockPolicy` and forbids
  `bindingPolicy`.
- `template`: a design constant. It forbids both policies.
- `computed`: a structured expression. It forbids both policies and `default`.

For a `user` parameter, `componentBindable: true` means a parent component may
control the value through an explicit binding. Its `whenBound` value must be
`parentControlled`. Non-bindable parameters use `componentBindable: false` and
`whenBound: "notAllowed"`.

Typical bindable values are member length, span-derived offsets, or other
dimensions intentionally controlled by an assembly. Section dimensions, hole
shape, process options, and material choices should normally remain
non-bindable unless the component contract explicitly requires otherwise.

Every user or material lock policy has:

```json
{
  "lockAt": "manufacturingReleased",
  "changeAction": "newRevision"
}
```

`lockAt` is one of `componentPublished`, `manufacturingReleased`, or `never`.
After the selected stage, a value change requires a new revision. Template and
computed parameters are already read-only at the instance boundary and do not
duplicate this policy.

## Derived parameter state

`parameterStates` is compiler output. Templates and LLM envelopes never author
it. For each parameter it contains:

- effective state and direct editability;
- component binding capability and bound behavior;
- lock stage and change action;
- impacts on `geometry`, `interfaces`, and `validation`.

Impacts are inferred by walking references in the three dependent documents.
When a document references a computed parameter, the impact propagates through
the complete computed-parameter dependency chain to its source parameters.

## Geometry and bodies

`geometry.json` declares `operatorSetVersion`. Operator input names, input
kinds, resolved argument JSON Schemas, and output kinds come only from the
executable registry. Templates default to `singleBody`; disconnected results
require an explicit `multiBody` policy.

Process preview and final instance generation compile the same graph and final
B-Rep. A process preview may use documented assumptions, but it must not replace
unsupported geometry with an approximate shape.

## Admission

A template is compiler-ready only after all of these gates pass:

1. Four document JSON Schemas.
2. Parameter ownership, binding, and lock policy rules.
3. Cross-document references, computed dependencies, and category taxonomy.
4. Geometry graph signatures, types, and operator-set compatibility.
5. Nominal preview compilation.
6. One-at-a-time minimum, maximum, boolean, and enum parameter cases.
7. STEP/GLB consistency and final body policy.

Boundary cases rejected by an explicit validation rule are recorded as
`guarded`; schema, policy, operator, B-Rep, export, and internal failures reject
the template.
