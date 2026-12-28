"""Formulas of Linked Artifacts. A small allow-list is read from Python's parse tree and worked out with exact decimals; nothing is
ever handed to eval(). A missing input or a division by zero gives no value and says why: nothing is taken to be 0."""
import ast, decimal, re

CHARS, DEPTH, REFS, MOST = 500, 20, 200, decimal.Decimal(10) ** 15
D = decimal.Decimal
CALLS = {'sum': None, 'min': None, 'max': None, 'ceil': (1,), 'floor': (1,), 'round': (1, 2), 'when': (3,), 'breakeven': (3,)}
OPS = (ast.Add, ast.Sub, ast.Mult, ast.Div)
TESTS = {ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b,
         ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b}


# The app's own total of a long sheet is one flat list, which may be far longer than any other formula
TOTALS, LINES = re.compile(r'sum\(f\d+(?:, f\d+)*\)'), 4000


class Refused(ValueError): pass


class Cycle(ValueError):
    def __init__(self, ids, names=None):
        self.ids = ids
        super().__init__('These values depend on each other in a circle: ' + ' -> '.join(names or ids) + '.')


class Result:
    """value is None when there is none; then reason says why, and missing tells a missing input from a sum that cannot be done."""
    def __init__(self, value, reason='', missing=False): self.value, self.reason, self.missing = value, reason, missing
    def __repr__(self): return 'Result(%r, %r, %r)' % (self.value, self.reason, self.missing)


class Expr:
    def __init__(self, text, tree, names): self.text, self.tree, self.names = text, tree, names


def parse(expr):
    """Expr, or Refused for anything that is not on the list."""
    if isinstance(expr, Expr): return expr
    long = isinstance(expr, str) and len(expr) <= LINES * 12 and bool(TOTALS.fullmatch(expr))
    if not isinstance(expr, str) or len(expr) > CHARS and not long: raise Refused('This formula is too long.')
    most = LINES if long else REFS
    try: tree = ast.parse(expr, mode='eval').body
    except (SyntaxError, ValueError, RecursionError, MemoryError): raise Refused('This formula cannot be read.')
    names, count, compares = set(), [0], [0]
    def walk(n, depth):
        if depth > DEPTH: raise Refused('This formula is nested too deeply.')
        if isinstance(n, ast.Name):
            names.add(n.id); count[0] += 1
            if count[0] > most: raise Refused('This formula refers to too many values.')
            return
        if isinstance(n, ast.Constant) and type(n.value) is str: return
        if isinstance(n, ast.Constant) and type(n.value) is int and abs(n.value) <= MOST: return
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub): parts = [n.operand]
        elif isinstance(n, ast.BinOp) and isinstance(n.op, OPS): parts = [n.left, n.right]
        elif isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in TESTS:
            compares[0] += 1
            if compares[0] > 1: raise Refused('A formula may compare only once.')
            parts = [n.left, n.comparators[0]]
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in CALLS and not n.keywords:
            takes = CALLS[n.func.id]
            if (takes and len(n.args) not in takes) or (n.func.id in ('min', 'max') and not n.args): raise Refused('%s() has the wrong number of values.' % n.func.id)
            parts = n.args
        else: raise Refused('This formula uses something that is not allowed.')
        for p in parts: walk(p, depth + 1)
    walk(tree, 1)
    return Expr(expr, tree, frozenset(names))


def refs(expr): return set(parse(expr).names)


def order(fields):
    """Ids of `fields` ({id: {formula?}}), every one after all it refers to. Raises Cycle."""
    needs = {i: sorted(refs(f['formula'])) if f.get('formula') else [] for i, f in fields.items()}
    done, out = set(), []
    for start in needs:
        if start in done: continue
        path, stack = [start], [iter(needs[start])]
        while stack:
            n = next(stack[-1], None)
            if n is None: stack.pop(); i = path.pop(); done.add(i); out.append(i)
            elif n in path:
                ring = path[path.index(n):] + [n]
                raise Cycle(ring, [fields[i].get('label') or i for i in ring])
            elif n in needs and n not in done: path.append(n); stack.append(iter(needs[n]))
    return out


class _No(Exception):
    def __init__(self, reason, missing=False): self.result = Result(None, reason, missing)


def _number(v):
    if isinstance(v, bool) or not isinstance(v, (int, D)): raise _No('Text cannot be used in a sum.')
    v = D(v)
    if not v.is_finite() or abs(v) > MOST: raise _No('This number is too large.')
    return v


def evaluate(expr, values):
    """Result of `expr` with values {id: Decimal, int, str, None or Result}."""
    expr = parse(expr)
    def go(n):
        if isinstance(n, ast.Constant): return n.value if type(n.value) is str else D(n.value)
        if isinstance(n, ast.Name):
            v = values.get(n.id)
            if isinstance(v, Result):
                if v.value is None: raise _No(v.reason, v.missing)
                v = v.value
            if v is None: raise _No('Needs ' + n.id, True)
            return v if isinstance(v, str) else _number(v)
        if isinstance(n, ast.UnaryOp): return -_number(go(n.operand))
        if isinstance(n, ast.BinOp):
            a, b = _number(go(n.left)), _number(go(n.right))
            if isinstance(n.op, ast.Div) and not b: raise _No('This would divide by zero.')
            return _number(a + b if isinstance(n.op, ast.Add) else a - b if isinstance(n.op, ast.Sub) else a * b if isinstance(n.op, ast.Mult) else a / b)
        if isinstance(n, ast.Compare):
            a, b = go(n.left), go(n.comparators[0])
            if isinstance(a, str) != isinstance(b, str): raise _No('Text cannot be compared with a number.')
            return TESTS[type(n.ops[0])](a, b)
        name = n.func.id
        if name == 'when':
            test = go(n.args[0])
            if not isinstance(test, bool): raise _No('when() needs a comparison.')
            return go(n.args[1 if test else 2])
        a = [_number(go(x)) for x in n.args]
        if name == 'sum': return _number(sum(a, D(0)))
        if name == 'min': return min(a)
        if name == 'max': return max(a)
        if name in ('ceil', 'floor'): return a[0].to_integral_value(decimal.ROUND_CEILING if name == 'ceil' else decimal.ROUND_FLOOR)
        if name == 'round':
            places = a[1] if len(a) == 2 else D(0)
            if places != places.to_integral_value() or not 0 <= places <= 9: raise _No('round() takes 0 to 9 places.')
            return a[0].quantize(D(1).scaleb(-int(places)), decimal.ROUND_HALF_UP)
        price, per_head, fixed = a
        margin = price - per_head
        if not fixed and margin >= 0: return D(0)   # below its own cost each ticket adds to the loss, also when nothing is paid once
        if margin <= 0: raise _No('Each ticket at %s does not cover its per-person cost %s, so no number of tickets covers the fixed cost %s.' % (price, per_head, fixed))
        return _number((fixed / margin).to_integral_value(decimal.ROUND_CEILING))
    try:
        with decimal.localcontext(decimal.Context(prec=40)): return Result(go(expr.tree))
    except _No as e: return e.result
    except decimal.DecimalException: return Result(None, 'This sum cannot be worked out.')
