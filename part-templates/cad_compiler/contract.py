from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import operators as _operators  # noqa: F401
from .expressions import OPERATOR_ARITIES, OPERATORS as EXPRESSION_OPERATORS
from .registry import OPERATOR_SET_VERSION, capability_names, operator_contracts
from .standards import CATEGORY_TAXONOMY, UNSUPPORTED_CAPABILITIES


SCHEMA_ROOT = Path(__file__).resolve().parent / "schema"
DOCUMENT_SCHEMAS = ("template", "geometry", "validation", "interfaces")


def compiler_contract() -> dict[str, Any]:
    schemas = {
        f"{name}.json": json.loads((SCHEMA_ROOT / f"{name}.schema.json").read_text(encoding="utf-8"))
        for name in DOCUMENT_SCHEMAS
    }
    expression_operators = sorted(set(EXPRESSION_OPERATORS) | {"and", "or", "if"})
    return {
        "protocol": "RuiWare declarative CAD compiler 1.2",
        "operatorSetVersion": OPERATOR_SET_VERSION,
        "capabilities": capability_names(),
        "unsupportedCapabilities": UNSUPPORTED_CAPABILITIES,
        "categoryTaxonomy": {name: list(items) for name, items in CATEGORY_TAXONOMY.items()},
        "responseShape": {
            "candidateRequired": [
                "generationStatus",
                "summary",
                "templateJson",
                "geometryJson",
                "validationJson",
                "interfacesJson",
                "readme",
                "testParameters",
                "testMaterial",
                "assumptions",
                "unsupportedCapabilities",
                "clarificationQuestions",
            ],
            "unsupportedRequired": ["generationStatus", "summary", "unsupportedCapabilities", "clarificationQuestions", "assumptions"],
            "clarificationRequired": ["generationStatus", "summary", "unsupportedCapabilities", "clarificationQuestions", "assumptions"],
            "note": "Return candidate for every topologically coherent previewable iteration, using explicit assumptions for non-critical missing values. Return needsClarification only when missing intent would change topology or connections, and unsupported when compiler capability is absent. Never claim final validation or substitute approximate geometry for unsupported capability.",
        },
        "expressions": {
            "literal": "Write JSON scalar literals directly, for example 0, 1.5, true, or \"Q235\". Never wrap a literal in an object.",
            "reference": {"ref": "parameterName"},
            "operation": {"op": "operatorName", "args": ["expressionOrLiteral"]},
            "operators": expression_operators,
            "arities": {
                name: ([arity[0], arity[1]] if isinstance(arity, tuple) else arity)
                for name, arity in OPERATOR_ARITIES.items()
            },
        },
        "geometryGraph": {
            "inputReference": {"node": "existingNodeId"},
            "inputReferenceList": [{"node": "firstNodeId"}, {"node": "secondNodeId"}],
            "rules": [
                "Use only exact input and argument names declared by the operator contract.",
                "A one-or-more input accepts either one node reference or a non-empty list of node references.",
                "The output node must resolve to exactly one shape.",
            ],
        },
        "operators": operator_contracts(),
        "documentSchemas": schemas,
    }
