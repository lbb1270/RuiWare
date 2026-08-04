# Declarative CAD protocol 1.2

## Template bundle

Every compiler template is a directory containing exactly four required input
documents:

```text
template.json
geometry.json
validation.json
interfaces.json
```

The compiler reads only these fixed filenames. It never imports Python from a
template directory.

## Parameter request

Preview and instance requests share the same JSON shape:

```json
{
  "instanceId": "optional-instance-id",
  "templateId": "template-id",
  "parameters": {"length": 120},
  "material": {
    "materialId": "FSP-Q235-3",
    "materialRevision": "2026-07",
    "thickness": 3
  }
}
```

Only parameters declared with `source: "user"` may appear in `parameters`.
Required `source: "material"` fields must be present for `instance`; preview may
use template defaults. `source: "template"` is fixed and `source: "computed"`
is evaluated by the compiler.

## Parameter edit policy

Parameter editability is part of `template.json`, not an assembly-specific UI
convention. The allowed policy fields depend on `source`:

| Source | `bindingPolicy` | `lockPolicy` | Instance behavior |
| --- | --- | --- | --- |
| `user` | required | required | directly editable until locked or parent-controlled |
| `material` | forbidden | required | supplied by the material snapshot |
| `template` | forbidden | forbidden | editable only in template development |
| `computed` | forbidden | forbidden | always recalculated by the compiler |

A user parameter that may be driven by a parent component declares:

```json
{
  "bindingPolicy": {
    "componentBindable": true,
    "whenBound": "parentControlled"
  },
  "lockPolicy": {
    "lockAt": "manufacturingReleased",
    "changeAction": "newRevision"
  }
}
```

When `componentBindable` is false, `whenBound` must be `notAllowed`. Lock stages
are `componentPublished`, `manufacturingReleased`, and `never`. A locked value
is changed by creating a new revision; in-place mutation is not permitted.

The compiler derives each parameter's `impacts` from references in
`geometry.json`, `interfaces.json`, and `validation.json`. Impacts propagate
transitively through `source: "computed"` dependencies. Templates and LLM
responses must not declare `impacts` or runtime `parameterStates`.

## Structured expressions

String expressions are not supported. A reference or operation is represented
as data:

```json
{"ref": "thickness"}
```

```json
{
  "op": "multiply",
  "args": [{"ref": "thickness"}, 1.5]
}
```

Literal values must be written directly as JSON scalars. Supported operations
are `add`, `subtract`, `multiply`, `divide`, `power`,
`negate`, `abs`, `min`, `max`, comparisons, `and`, `or`, `not`, and `if`.
Expressions cannot access attributes, modules, files, commands, or the network.

## Geometry graph

Nodes form a directed acyclic graph. Inputs may reference only another node ID.
Arguments may contain literals and structured expressions.

```json
{
  "id": "body",
  "operator": "solid.extrude",
  "inputs": {"profile": {"node": "outline"}},
  "args": {"distance": {"ref": "length"}}
}
```

The executable operator registry is the only source of truth for input names,
input geometry kinds, argument names, and output kinds. Studio obtains the
machine-readable contract from `cad_compiler.contract.compiler_contract()`;
operator signatures must not be duplicated in a handwritten LLM prompt.

The current operator list, argument JSON Schemas, examples, capabilities, and
unsupported capabilities are returned by that contract. The final graph output
must be a positive-volume B-Rep shape and obey `template.json.bodyPolicy`.
Every node is checked for null or invalid topology immediately after execution.

## Semantic interfaces

Interfaces are coordinate expressions, never transient OCP face or edge
indices. Static interfaces use `interfaces`; linearly repeated interfaces use
`patterns` with `idPrefix`, `count`, `origin`, and `step`. Pattern IDs are
stable and one-based, for example `hookHoleCenter.1`.

## Outputs

Preview writes the requested GLB and returns a JSON result on stdout. Instance
writes:

```text
model.step
model.glb
instance.json
interfaces.json
validation-report.json
```

STEP and GLB originate from the same final B-Rep. The report includes schema,
compiler, operator-set, OCP and document hashes. Errors are JSON on stderr and
use exit code 1; unexpected compiler faults use exit code 2.

Preview JSON includes `parameterStates`. Instance compilation stores the same
compiler-derived state map in `instance.json`. Each entry reports the effective
source state, direct editability, component binding policy, lock policy, and
derived document impacts. These values describe the template contract; an
assembly service applies the current component lifecycle stage and bindings.

## Resource boundaries

The standalone compiler limits JSON size, graph nodes, Boolean nodes, profile
segments, pattern count, expanded interfaces, and output file size. Wall-clock
and memory isolation must be applied by the future Studio job supervisor when
it launches this CLI in a child process.
