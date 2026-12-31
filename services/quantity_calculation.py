"""Exact arithmetic for a proposed order quantity. Model text is never executed."""
import math
import re
from fractions import Fraction


def calculated_quantity(expression: str) -> int:
    """Evaluate a bounded arithmetic expression and round up once, at the end."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("calculation is required for a quantity change")
    if len(expression) > 256:
        raise ValueError("calculation must fit in 256 characters")

    # Capture every non-space character, including unexpected ones, so none can be skipped.
    tokens = re.findall(r"[0-9]+(?:\.[0-9]+)?|[^ ]", expression)
    tokens.append("")
    pos = 0

    def atom() -> Fraction:
        nonlocal pos
        token = tokens[pos]
        if token == "(":
            pos += 1
            value = total()
            if tokens[pos] != ")":
                raise ValueError("unbalanced parentheses in calculation")
            pos += 1
            return value
        if not token or not ("0" <= token[0] <= "9"):
            raise ValueError("calculation expects a number or parenthesized expression")
        pos += 1
        return Fraction(token)

    def product() -> Fraction:
        nonlocal pos
        value = atom()
        while tokens[pos] in ("*", "/"):
            op = tokens[pos]
            pos += 1
            other = atom()
            if op == "/" and not other:
                raise ValueError("division by zero in calculation")
            value = value * other if op == "*" else value / other
        return value

    def total() -> Fraction:
        nonlocal pos
        value = product()
        while tokens[pos] in ("+", "-"):
            op = tokens[pos]
            pos += 1
            other = product()
            value = value + other if op == "+" else value - other
        return value

    result = total()
    if tokens[pos]:
        raise ValueError("unexpected token in calculation")
    if not any(t in ("+", "-", "*", "/") for t in tokens):
        raise ValueError("calculation must show the arithmetic, not just the result")
    if result <= 0:
        raise ValueError("calculation must give a positive quantity")
    return math.ceil(result)
