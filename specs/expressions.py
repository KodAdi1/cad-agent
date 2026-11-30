"""Safe arithmetic expressions used in part specs.

Allowed: numbers, variable names, the constant pi, + - * / ( ), unary + -, and the functions
sqrt, sin, cos, tan (trigonometric functions take degrees) and asin, acos, atan (11-28: take a ratio, return
degrees; e.g. Kol_Aci = atan(Yukseklik / Uzunluk)). Expressions are parsed with ast and evaluated
by walking a whitelist of node types; eval() is never used.
"""
import ast
import math

CONSTANTS = {"pi": math.pi}  # variable names start with an upper-case letter, so they never clash
TRIG = ("sin", "cos", "tan")
INVERSE_TRIG = ("asin", "acos", "atan")   # argument: a ratio (any consistent units), result: degrees
FUNCTIONS = {
    "sqrt": math.sqrt,
    "sin": lambda deg: math.sin(math.radians(deg)),
    "cos": lambda deg: math.cos(math.radians(deg)),
    "tan": lambda deg: math.tan(math.radians(deg)),
    "asin": lambda x: math.degrees(math.asin(x)),
    "acos": lambda x: math.degrees(math.acos(x)),
    "atan": lambda x: math.degrees(math.atan(x)),
}
_BINOPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
           ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b}
_UNARY = {ast.UAdd: lambda a: a, ast.USub: lambda a: -a}


class ExprError(ValueError):
    """code is one of E_EXPR_SYNTAX, E_EXPR_FORBIDDEN, E_EXPR_UNKNOWN_VAR, E_EXPR_MATH, E_VAR_CYCLE."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def parse(expr):
    if not isinstance(expr, str) or not expr.strip():
        raise ExprError("E_EXPR_SYNTAX", f"ifade boş olmayan bir metin olmalı: {expr!r}")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as e:
        raise ExprError("E_EXPR_SYNTAX", f"{expr!r}: {e.msg}") from None
    _check(tree.body, expr)
    return tree.body


def _check(node, expr):
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        _check(node.left, expr)
        _check(node.right, expr)
    elif isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        _check(node.operand, expr)
    elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
        pass
    elif isinstance(node, ast.Name):
        pass
    elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS
          and len(node.args) == 1 and not node.keywords):
        _check(node.args[0], expr)
    else:
        raise ExprError("E_EXPR_FORBIDDEN", f"{expr!r}: izin verilmeyen yapı ({type(node).__name__})")


def names_by_context(expr):
    """(names used outside trig functions, names used inside sin/cos/tan arguments, names inside asin/acos/atan
    arguments). Constants and function names are excluded. Used for unit checks: trig arguments are angles, inverse
    trig arguments are ratios (their units are not checked; the innermost function decides)."""
    outside, inside_trig, inside_ratio = set(), set(), set()
    target = {"out": outside, "trig": inside_trig, "ratio": inside_ratio}

    def walk(node, ctx):
        if isinstance(node, ast.Name):
            if node.id not in CONSTANTS:
                target[ctx].add(node.id)
        elif isinstance(node, ast.Call):
            inner = "trig" if node.func.id in TRIG else "ratio" if node.func.id in INVERSE_TRIG else ctx
            for a in node.args:
                walk(a, inner)
        else:
            for child in ast.iter_child_nodes(node):
                walk(child, ctx)

    walk(parse(expr), "out")
    return outside, inside_trig, inside_ratio


def negate(expr):
    """Spec text of -(expr), the way a user reads it: '-A / 2' -> 'A / 2', '-A' -> 'A', 'A' -> '-A';
    anything else -> '-(expr)'. Input is a validated spec expression. CAD syntax: fusion/expr.py, sw/expr.py."""
    text = expr.strip()
    node = ast.parse(text, mode="eval").body
    neg = lambda n: isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub)  # noqa: E731
    if neg(node):
        return ast.unparse(node.operand)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Div)) and neg(node.left):
        return ast.unparse(ast.BinOp(node.left.operand, node.op, node.right))  # (-a) * b = -(a * b)
    if isinstance(node, (ast.Name, ast.Constant)):
        return "-" + text
    return f"-({text})"


def names(expr):
    """Variable names used in expr (function names and constants excluded)."""
    outside, inside_trig, inside_ratio = names_by_context(expr)
    return outside | inside_trig | inside_ratio


def is_bare_number(expr):
    """True if expr contains no variable (e.g. '12', '-3', '2*3')."""
    return not names(expr)


def evaluate(expr, values):
    node = parse(expr)

    def ev(n):
        if isinstance(n, ast.Constant):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id in CONSTANTS:
                return CONSTANTS[n.id]
            if n.id not in values:
                raise ExprError("E_EXPR_UNKNOWN_VAR", f"{expr!r}: tanımsız değişken {n.id!r}")
            return float(values[n.id])
        if isinstance(n, ast.UnaryOp):
            return _UNARY[type(n.op)](ev(n.operand))
        if isinstance(n, ast.BinOp):
            return _BINOPS[type(n.op)](ev(n.left), ev(n.right))
        return FUNCTIONS[n.func.id](ev(n.args[0]))  # Call (already whitelisted by parse)

    try:
        return ev(node)
    except (ZeroDivisionError, ValueError, OverflowError) as e:
        if isinstance(e, ExprError):
            raise
        raise ExprError("E_EXPR_MATH", f"{expr!r}: {e}") from None


def resolve_variables(variables):
    """variables: list of {"name", "value"} or {"name", "expr"}.
    Returns (values, errors) where errors is a list of ExprError (with .name set to the variable)."""
    fixed = {v["name"]: float(v["value"]) for v in variables if "value" in v}
    derived = {v["name"]: v["expr"] for v in variables if "expr" in v}
    values, errors = dict(fixed), []
    state = {}  # name -> "visiting" | "done" | "failed"
    failed_code = {}

    def fail(name, err):
        err.name = name
        errors.append(err)
        state[name] = "failed"
        failed_code[name] = err.code

    def visit(name, path):
        if state.get(name) in ("done", "failed"):
            return state[name] == "done"
        if state.get(name) == "visiting":
            cycle = path[path.index(name):] + [name]
            fail(name, ExprError("E_VAR_CYCLE", "döngüsel tanım: " + " -> ".join(cycle)))
            return False
        state[name] = "visiting"
        try:
            deps = names(derived[name])
        except ExprError as e:
            fail(name, e)
            return False
        for d in sorted(deps):
            if d in derived and not visit(d, path + [name]):
                if state.get(name) != "failed":  # inherit the dependency's code (cycle stays a cycle)
                    fail(name, ExprError(failed_code.get(d, "E_EXPR_UNKNOWN_VAR"),
                                         f"{name!r}: bağımlı olduğu {d!r} hesaplanamadı"))
                return False
        try:
            values[name] = evaluate(derived[name], values)
        except ExprError as e:
            fail(name, e)
            return False
        state[name] = "done"
        return True

    for name in derived:
        visit(name, [])
    return values, errors
