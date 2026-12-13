"""The model only transcribes the draft's sums; the app does the arithmetic."""
import ast
import operator
import re

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
TOLERANCE = 0.05  # "about 225 crore" is not an error


def evaluate(expression: str) -> float:
    def walk(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        raise ValueError("only numbers and + - * /")
    if len(expression) > 200:
        raise ValueError("too long")
    return walk(ast.parse(expression.replace(",", ""), mode="eval").body)


def readable(value: float) -> str:
    return f"{value / 1e7:,.1f} crore" if abs(value) >= 1e7 else f"{value:,.0f}" if abs(value) >= 100 else f"{value:g}"


_UNITS = {"crore": 1e7, "cr": 1e7, "lakh": 1e5, "million": 1e6, "mn": 1e6, "m": 1e6, "billion": 1e9, "bn": 1e9,
          "thousand": 1e3, "k": 1e3}


def stated(text: str):
    """The number in the student's own words: '187 crore' -> 1870000000.0. None if there is none."""
    found = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(crore|cr|lakh|million|mn|m|billion|bn|thousand|k)?\b", text, re.I)
    return float(found[1].replace(",", "")) * _UNITS.get((found[2] or "").lower(), 1) if found else None


def errors(figures) -> list:
    out = []
    for f in figures:
        try:
            real = evaluate(f.expression)
        except (ValueError, SyntaxError, ZeroDivisionError, RecursionError):
            continue
        value = stated(f.stated_text)
        if value is not None and real and abs(value - real) / abs(real) > TOLERANCE:
            shown = f.expression.replace("*", " × ").replace("/", " ÷ ")
            out.append(f"You state {f.stated_text.strip()}, but {shown} gives {readable(real)}.")
    return out
