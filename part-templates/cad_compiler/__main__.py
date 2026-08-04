from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .compiler import compile_instance, compile_preview
from .errors import CompilerError
from .io_utils import read_json


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RuiWare trusted declarative CAD compiler")
    subparsers = parser.add_subparsers(dest="command", required=True)

    preview = subparsers.add_parser("preview", help="Generate an exact GLB preview")
    preview.add_argument("--template", type=Path, required=True, help="Template directory")
    preview.add_argument("--parameters", type=Path, required=True, help="Preview parameter request JSON")
    preview.add_argument("--glb", type=Path, required=True, help="Output GLB path")

    instance = subparsers.add_parser("instance", help="Generate a complete CAD instance")
    instance.add_argument("--template", type=Path, required=True, help="Template directory")
    instance.add_argument("--instance", type=Path, required=True, help="Instance request JSON")
    instance.add_argument("--output-dir", type=Path, required=True, help="Output directory")
    return parser


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    args = build_parser().parse_args()
    try:
        if args.command == "preview":
            result = compile_preview(args.template, read_json(args.parameters), args.glb)
        else:
            result = compile_instance(args.template, read_json(args.instance), args.output_dir)
    except CompilerError as exc:
        print(json.dumps({"status": "error", "error": exc.to_dict()}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    except Exception as exc:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": {"code": "INTERNAL_COMPILER_ERROR", "message": str(exc)},
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
