from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, Callable

from .errors import CompilerError, fail


MAX_EXPRESSION_DEPTH = 32
MAX_EXPRESSION_ITEMS = 256


def _require_arity(op: str, args: list[Any], expected: int | tuple[int, int]) -> None:
    valid = len(args) == expected if isinstance(expected, int) else expected[0] <= len(args) <= expected[1]
    if not valid:
        raise fail("EXPRESSION_ARITY", f"表达式 {op} 的参数数量不正确", operator=op, count=len(args))


def _divide(args: list[Any]) -> Any:
    _require_arity("divide", args, 2)
    if args[1] == 0:
        raise fail("EXPRESSION_DIVIDE_BY_ZERO", "表达式发生除零")
    return args[0] / args[1]


def _subtract(args: list[Any]) -> Any:
    _require_arity("subtract", args, 2)
    return args[0] - args[1]


def _power(args: list[Any]) -> Any:
    _require_arity("power", args, 2)
    exponent = args[1]
    if not isinstance(exponent, (int, float)) or abs(exponent) > 8:
        raise fail("EXPRESSION_POWER_LIMIT", "幂指数必须是绝对值不超过 8 的数值")
    return args[0] ** exponent


def _compare(op: str, args: list[Any], fn: Callable[[Any, Any], bool]) -> bool:
    _require_arity(op, args, 2)
    return fn(args[0], args[1])


def _unary(op: str, args: list[Any], fn: Callable[[Any], Any]) -> Any:
    _require_arity(op, args, 1)
    return fn(args[0])


OPERATORS: dict[str, Callable[[list[Any]], Any]] = {
    "add": lambda args: sum(args),
    "subtract": _subtract,
    "multiply": lambda args: math.prod(args),
    "divide": _divide,
    "power": _power,
    "negate": lambda args: _unary("negate", args, lambda value: -value),
    "abs": lambda args: _unary("abs", args, abs),
    "min": lambda args: min(args),
    "max": lambda args: max(args),
    "equal": lambda args: _compare("equal", args, lambda left, right: left == right),
    "notEqual": lambda args: _compare("notEqual", args, lambda left, right: left != right),
    "lessThan": lambda args: _compare("lessThan", args, lambda left, right: left < right),
    "lessOrEqual": lambda args: _compare("lessOrEqual", args, lambda left, right: left <= right),
    "greaterThan": lambda args: _compare("greaterThan", args, lambda left, right: left > right),
    "greaterOrEqual": lambda args: _compare("greaterOrEqual", args, lambda left, right: left >= right),
    "not": lambda args: _unary("not", args, lambda value: not bool(value)),
}

OPERATOR_ARITIES: dict[str, int | tuple[int, int]] = {
    "add": (1, MAX_EXPRESSION_ITEMS),
    "subtract": 2,
    "multiply": (1, MAX_EXPRESSION_ITEMS),
    "divide": 2,
    "power": 2,
    "negate": 1,
    "abs": 1,
    "min": (1, MAX_EXPRESSION_ITEMS),
    "max": (1, MAX_EXPRESSION_ITEMS),
    "equal": 2,
    "notEqual": 2,
    "lessThan": 2,
    "lessOrEqual": 2,
    "greaterThan": 2,
    "greaterOrEqual": 2,
    "not": 1,
    "and": (1, MAX_EXPRESSION_ITEMS),
    "or": (1, MAX_EXPRESSION_ITEMS),
    "if": 3,
}


def evaluate(value: Any, parameters: Mapping[str, Any], *, depth: int = 0) -> Any:
    if depth > MAX_EXPRESSION_DEPTH:
        raise fail("EXPRESSION_TOO_DEEP", "表达式嵌套层级过深")
    if not isinstance(value, dict):
        return value
    if set(value) == {"ref"}:
        name = value["ref"]
        if not isinstance(name, str) or name not in parameters:
            raise fail("UNKNOWN_PARAMETER_REFERENCE", f"表达式引用了未知参数：{name}", parameter=name)
        return parameters[name]
    if set(value) != {"op", "args"}:
        raise fail("INVALID_EXPRESSION", "结构化表达式只能包含 ref，或 op 与 args；常量直接写 JSON 标量")
    op = value["op"]
    raw_args = value["args"]
    if op not in OPERATORS:
        if op not in {"and", "or", "if"}:
            raise fail("UNKNOWN_EXPRESSION_OPERATOR", f"不支持的表达式运算：{op}", operator=op)
    if not isinstance(raw_args, list) or len(raw_args) > MAX_EXPRESSION_ITEMS:
        raise fail("INVALID_EXPRESSION_ARGS", f"表达式 {op} 的 args 必须是有限数组", operator=op)
    _require_arity(op, raw_args, OPERATOR_ARITIES[op])
    if op == "if":
        condition = evaluate(raw_args[0], parameters, depth=depth + 1)
        return evaluate(raw_args[1] if bool(condition) else raw_args[2], parameters, depth=depth + 1)
    if op == "and":
        return all(bool(evaluate(item, parameters, depth=depth + 1)) for item in raw_args)
    if op == "or":
        return any(bool(evaluate(item, parameters, depth=depth + 1)) for item in raw_args)
    args = [evaluate(item, parameters, depth=depth + 1) for item in raw_args]
    try:
        result = OPERATORS[op](args)
    except CompilerError:
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise fail("EXPRESSION_EVALUATION_FAILED", f"表达式 {op} 计算失败：{exc}", operator=op) from exc
    if isinstance(result, float) and not math.isfinite(result):
        raise fail("EXPRESSION_NON_FINITE", f"表达式 {op} 得到非有限数值", operator=op)
    return result


def resolve_structure(value: Any, parameters: Mapping[str, Any], *, depth: int = 0) -> Any:
    if depth > MAX_EXPRESSION_DEPTH:
        raise fail("STRUCTURE_TOO_DEEP", "参数结构嵌套层级过深")
    if isinstance(value, dict):
        if set(value) == {"ref"} or set(value) == {"op", "args"}:
            return evaluate(value, parameters, depth=depth)
        return {
            key: resolve_structure(item, parameters, depth=depth + 1)
            for key, item in value.items()
        }
    if isinstance(value, list):
        if len(value) > MAX_EXPRESSION_ITEMS:
            raise fail("STRUCTURE_TOO_LARGE", "参数数组过大")
        return [resolve_structure(item, parameters, depth=depth + 1) for item in value]
    return value


def expression_references(value: Any) -> set[str]:
    if not isinstance(value, dict):
        return set()
    if set(value) == {"ref"}:
        return {str(value["ref"])}
    if set(value) == {"op", "args"} and isinstance(value["args"], list):
        refs: set[str] = set()
        for item in value["args"]:
            refs.update(expression_references(item))
        return refs
    return set()
