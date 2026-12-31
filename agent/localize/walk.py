"""D3 walker: from the wrong result back through the lines that produced it. Offline test only so far.

Starts where the flip script last sets `got`, or, if the script caught the bug's exception, where that was raised. Takes
the names read there, finds the last line that set each one, and so on. One such step costs 1, going to the condition of
an enclosing `if`, `for` or `while` costs 2. Cheapest first, so a function's distance is its cheapest way to the failure.
Reads the code with `ast`; what ran, and in which order, comes from the trace (agent/localize/record.py).
"""
from __future__ import annotations

import ast
import heapq
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, NamedTuple, Optional

from agent.localize.record import SCRIPT, Trace

MAX_VISITS = 20_000
TRAIL = 8
CALLER = 1               # cost of a step to the line that made the call
OBJECT = 4               # cost of a step to where an object or a function came from, instead of the value itself
SAME_CALLEE = 3          # of many calls of one function from one line, follow the last ones
FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
COMPS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
LOOPS = (ast.For, ast.AsyncFor)
CONTROL = (ast.If, ast.While, *LOOPS)
MUTATORS = {"append", "extend", "insert", "add", "update", "setdefault", "pop", "popitem", "remove", "discard", "clear",
            "sort", "reverse", "appendleft", "popleft", "write"}
COMP_FRAMES = ("<listcomp>", "<setcomp>", "<dictcomp>", "<genexpr>")
CONSTRUCTORS = ("__init__", "__new__", "__call__")


# ------------------------------------------------------------------ the code
class Source:
    """One file: which statement a line belongs to, and what is around it."""

    def __init__(self, text: str):
        self.at: dict[int, ast.AST] = {}
        self.up: dict[ast.AST, tuple[ast.AST, str]] = {}
        self.func: dict[int, ast.AST] = {}          # first line, with decorators -> function
        try:
            self.tree = ast.parse(text)
        except (SyntaxError, ValueError):
            self.tree = ast.Module(body=[], type_ignores=[])
        todo = [self.tree]
        while todo:
            node = todo.pop()
            for name, value in ast.iter_fields(node):
                for child in value if isinstance(value, list) else [value]:
                    if isinstance(child, ast.AST):
                        self.up[child] = (node, name)
                        todo.append(child)
            if isinstance(node, FUNCS):
                first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
                self.func.setdefault(first, node)
        # compound statements own only their header, so inner statements never compete with them
        for node in self.up:
            if isinstance(node, (ast.stmt, ast.excepthandler)):
                first, last = node.lineno, node.end_lineno
                for d in getattr(node, "decorator_list", []):
                    first = min(first, d.lineno)
                if getattr(node, "body", None):
                    last = max(node.lineno, node.body[0].lineno - 1)
                for n in range(first, last + 1):
                    old = self.at.get(n)
                    if old is None or old.lineno <= node.lineno and n >= node.lineno:
                        self.at[n] = node

    def controls(self, node: ast.AST) -> list[ast.AST]:
        """The `if`, `for` and `while` statements around a statement, inside its function."""
        out = []
        while node in self.up:
            parent, where = self.up[node]
            if isinstance(parent, FUNCS + (ast.ClassDef,)):
                break
            if isinstance(parent, CONTROL) and where in ("body", "orelse"):
                out.append(parent)
            node = parent
        return out

    def outer_function(self, node: ast.AST) -> Optional[ast.AST]:
        while node in self.up:
            node = self.up[node][0]
            if isinstance(node, FUNCS):
                return node
        return None


def reads(stmt: ast.AST) -> list[ast.AST]:
    """The expressions that a statement evaluates itself, without the statements inside it."""
    if isinstance(stmt, (ast.If, ast.While)):
        return [stmt.test]
    if isinstance(stmt, LOOPS):
        return [stmt.iter]
    if isinstance(stmt, (ast.With, ast.AsyncWith)):
        return [i.context_expr for i in stmt.items]
    if isinstance(stmt, ast.ExceptHandler):
        return []
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return list(stmt.decorator_list)
    if isinstance(stmt, ast.ClassDef):
        return stmt.decorator_list + stmt.bases + [k.value for k in stmt.keywords]
    if isinstance(stmt, ast.Try):
        return []
    return [stmt]


def _targets(target: ast.AST, path: tuple = ()):
    """(name node or attribute node or subscript node, position inside a tuple) of an assignment target."""
    if isinstance(target, (ast.Tuple, ast.List)):
        star = any(isinstance(e, ast.Starred) for e in target.elts)
        for i, e in enumerate(target.elts):
            yield from _targets(e, path if star else path + (i,))
    elif isinstance(target, ast.Starred):
        yield from _targets(target.value, path)
    else:
        yield target, path


class Binding(NamedTuple):
    exprs: list              # what the new value comes from
    pick: tuple = ()         # which element of it, for a tuple target
    weak: bool = False       # changes the object instead of replacing it: the old value still counts
    caught: bool = False     # `except ... as name`


def _pick(expr: ast.AST, pick: tuple) -> tuple[ast.AST, tuple]:
    """The element itself, as far as a tuple is written out."""
    while pick and isinstance(expr, (ast.Tuple, ast.List)) and pick[0] < len(expr.elts) \
            and not any(isinstance(e, ast.Starred) for e in expr.elts):
        expr, pick = expr.elts[pick[0]], pick[1:]
    return expr, pick


def _load(target: ast.AST) -> ast.AST:
    """The target of `+=` as something that is read."""
    if isinstance(target, ast.Name):
        return ast.Name(id=target.id, ctx=ast.Load())
    if isinstance(target, ast.Attribute):
        return ast.Attribute(value=target.value, attr=target.attr, ctx=ast.Load())
    return target


def bindings(stmt: ast.AST) -> dict[str, Binding]:
    """What a statement sets: `name`, and `.name` for attributes of any object."""
    out: dict[str, Binding] = {}

    def assign(target: ast.AST, value: ast.AST, extra: list) -> None:
        for node, path in _targets(target):
            expr, pick = _pick(value, path)
            if isinstance(node, ast.Name):
                out[node.id] = Binding([expr, *extra], pick)
            elif isinstance(node, ast.Attribute):
                out["." + node.attr] = Binding([expr, *extra], pick)
                base = node.value
                if isinstance(base, ast.Name):
                    out.setdefault(base.id, Binding([expr], pick, weak=True))
            elif isinstance(node, ast.Subscript):
                base = node.value
                if isinstance(base, ast.Name):
                    out[base.id] = Binding([expr, node.slice], pick, weak=True)
                elif isinstance(base, ast.Attribute):
                    out["." + base.attr] = Binding([expr, node.slice], pick, weak=True)

    if isinstance(stmt, ast.Assign):
        for t in stmt.targets:
            assign(t, stmt.value, [])
    elif isinstance(stmt, ast.AnnAssign) and stmt.value:
        assign(stmt.target, stmt.value, [])
    elif isinstance(stmt, ast.AugAssign):
        assign(stmt.target, stmt.value, [_load(stmt.target)])
    elif isinstance(stmt, LOOPS):
        for node, _ in _targets(stmt.target):
            if isinstance(node, ast.Name):
                out[node.id] = Binding([stmt.iter])
    elif isinstance(stmt, (ast.With, ast.AsyncWith)):
        for item in stmt.items:
            if item.optional_vars is not None:
                for node, _ in _targets(item.optional_vars):
                    if isinstance(node, ast.Name):
                        out[node.id] = Binding([item.context_expr])
    elif isinstance(stmt, ast.ExceptHandler) and stmt.name:
        out[stmt.name] = Binding([], caught=True)
    elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        out[stmt.name] = Binding(reads(stmt))
    elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and isinstance(stmt.value.func, ast.Attribute) \
            and stmt.value.func.attr in MUTATORS:
        base = stmt.value.func.value
        if isinstance(base, ast.Name):
            out[base.id] = Binding([stmt.value], weak=True)
        elif isinstance(base, ast.Attribute):
            out["." + base.attr] = Binding([stmt.value], weak=True)
    for expr in reads(stmt):
        for n in ast.walk(expr):
            if isinstance(n, ast.NamedExpr):
                out[n.target.id] = Binding([n.value])
    return out


def _leaf(func: ast.AST) -> str:
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""


def _inside(expr: ast.AST):
    """All nodes of an expression, without the bodies of lambdas: those run later, as calls of their own."""
    todo = [expr]
    while todo:
        node = todo.pop()
        yield node
        if not isinstance(node, ast.Lambda):
            todo += ast.iter_child_nodes(node)


def names_read(expr: ast.AST, traced: frozenset = frozenset()) -> list[ast.AST]:
    """Names and attributes that an expression reads. `a.b` gives the attribute, not also `a`. Variables that belong
    to a comprehension are left out; what they come from is read by the comprehension too. The arguments of a call to a
    function in `traced` are left out: the walk goes through that function and comes back for those it used."""
    own = {n.id for c in _inside(expr) if isinstance(c, COMPS) for g in c.generators for t, _ in _targets(g.target)
           for n in [t] if isinstance(n, ast.Name)}
    out, todo = [], [expr]
    while todo:
        node = todo.pop()
        if isinstance(node, ast.Lambda) or isinstance(node, ast.Call) and _leaf(node.func) in traced:
            continue
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            base = node
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name):
                if base.id not in own:
                    out.append(node)
                continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in own:
            out.append(node)
        todo += ast.iter_child_nodes(node)
    return out


# ------------------------------------------------------------------ the walk
class Occ(NamedTuple):
    """One execution of a statement: its first and last step."""
    first: int
    last: int
    node: ast.AST
    line: int


@dataclass
class Visit:
    call: int
    line: int
    name: str
    cost: int
    came_from: Optional["Visit"]
    value: str = ""              # what the name was set to here, or what the function returned, if it is a plain value
    data: bool = True            # reached through a value, not through a condition


@dataclass
class Walk:
    functions: list[tuple[str, str, int, int]] = field(default_factory=list)   # file, function, first line, distance
    trail: str = ""
    trail_steps: list[tuple[str, str]] = field(default_factory=list)   # (value, function) of the trail, none left out
    trail_name: str = ""
    trail_end: str = ""
    start: str = ""              # got | exception | ""
    visits: int = 0
    stopped: bool = False        # MAX_VISITS was reached


class Walker:
    def __init__(self, trace: Trace, read: Callable[[str], str]):
        """`read(path)` gives the text of a repo file at the traced commit."""
        self.t, self.read = trace, read
        self.sources: dict[str, Source] = {}
        self.calls = {c[0]: c for c in trace.calls}
        self.segs: dict[int, list] = defaultdict(list)            # by call
        self.children: dict[int, list] = defaultdict(list)        # by caller, in order
        for s in trace.segs:
            self.segs[s[0]].append(s)
            self.children[s[1]].append(s)
        self.steps: dict[int, list] = defaultdict(list)
        for step, call, line in trace.lines:
            self.steps[call].append((step, line))
        self.sets: dict[tuple, list] = defaultdict(list)
        for step, call, name, value in trace.sets:
            self.sets[call, name].append((step, value))
        self.attrs: dict[tuple, list] = defaultdict(list)
        for step, call, oid, name, value in trace.attrs:
            self.attrs[oid, name].append((step, call, value))
        self.muts: dict[int, list] = defaultdict(list)
        for step, call, oid, _ in trace.muts:
            self.muts[oid].append((step, call))
        self._occs: dict[int, list[Occ]] = {}
        self._bound: dict[int, dict[str, list[int]]] = {}
        self._binds: dict[ast.AST, dict[str, Binding]] = {}
        self._attr_lines: Optional[dict[str, list]] = None
        self.queue: list = []
        self.seen: set = set()
        self.reached: dict[tuple, int] = {}
        self.visits: list[Visit] = []
        self.n = 0

    # -------------------------------------------------------------- lookups
    def path(self, call: int) -> str:
        return self.t.files[self.calls[call][2]] if call in self.calls else SCRIPT

    def source(self, call: int) -> Source:
        path = self.path(call)
        if path not in self.sources:
            self.sources[path] = Source(self.t.script if path == SCRIPT else self.read(path))
        return self.sources[path]

    def binds(self, node: ast.AST) -> dict[str, Binding]:
        if node not in self._binds:
            self._binds[node] = bindings(node)
        return self._binds[node]

    def occs(self, call: int) -> list[Occ]:
        """The statements a call ran, in order. Lines of one statement that follow each other are one execution."""
        if call not in self._occs:
            out: list[Occ] = []
            at = self.source(call).at
            for step, line in self.steps.get(call, []):
                node = at.get(line)
                if node is None:
                    continue
                if out and out[-1].node is node and (line != out[-1].line or not isinstance(node, CONTROL)):
                    out[-1] = out[-1]._replace(last=step)
                else:
                    out.append(Occ(step, step, node, line))
            if not out and self.segs.get(call):       # not recorded in a partial trace: only its last line is known
                s = self.segs[call][-1]
                if s[5] in at:
                    out = [Occ(s[4], s[4], at[s[5]], s[5])]
            self._occs[call] = out
        return self._occs[call]

    def occ_at(self, call: int, step: int) -> int:
        """Number of the statement that was running at `step`; -1 if none."""
        occs = self.occs(call)
        i = bisect_left(occs, step + 1, key=lambda o: o.first) - 1
        return i

    def bound(self, call: int) -> dict[str, list[int]]:
        """For each name, the statements of the call that set it."""
        if call not in self._bound:
            out: dict[str, list[int]] = defaultdict(list)
            for i, o in enumerate(self.occs(call)):
                for name in self.binds(o.node):
                    out[name].append(i)
            self._bound[call] = out
        return self._bound[call]

    def token(self, call: int, name: str, step: int) -> Optional[list]:
        """The value of a local variable just before `step`."""
        found = self.sets.get((call, name), [])
        i = bisect_left(found, step, key=lambda x: x[0]) - 1
        return found[i][1] if i >= 0 else found[0][1] if found and self.is_param(call, name) else None

    def object_id(self, call: int, expr: ast.AST, step: int) -> Optional[int]:
        """Identity of the object that `a` or `a.b.c` stood for before `step`."""
        value = None
        if isinstance(expr, ast.Name):
            value = self.token(call, expr.id, step)
        elif isinstance(expr, ast.Attribute):
            base = self.object_id(call, expr.value, step)
            found = self.attrs.get((base, expr.attr), []) if base is not None else []
            i = bisect_left(found, step, key=lambda x: x[0]) - 1
            value = found[i][2] if i >= 0 else None
        return value[1] if value and len(value) > 1 else None

    def function(self, call: int) -> Optional[ast.AST]:
        return self.source(call).func.get(self.calls[call][3]) if call in self.calls else None

    def is_param(self, call: int, name: str) -> bool:
        node = self.function(call)
        if node is None or self.calls[call][1] in ("<module>", *COMP_FRAMES):
            return False
        a = node.args
        return name in {x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg] if x}

    # -------------------------------------------------------------- walking
    def push(self, cost: int, came_from: Optional[Visit], action: Callable, *args) -> None:
        self.n += 1
        heapq.heappush(self.queue, (cost, self.n, action, args, came_from))

    def visit(self, call: int, line: int, name: str, cost: int, came_from: Optional[Visit], value: Optional[list] = None,
              data: bool = True) -> Optional[Visit]:
        """Mark (call, line, name). None if that was done before."""
        if (call, line, name) in self.seen or len(self.visits) >= MAX_VISITS:
            return None
        self.seen.add((call, line, name))
        c = self.calls.get(call)
        if c:
            self.reached.setdefault((self.path(call), c[1], c[3]), cost)
        v = Visit(call, line, name, cost, came_from, value[0] if value and len(value) == 1 else "", data)
        self.visits.append(v)
        return v

    def read_at(self, cost: int, frm: Optional[Visit], call: int, i: int, exprs: list, pick: tuple = (),
                name: str = "", value: Optional[list] = None, data: bool = True) -> None:
        """The value comes from `exprs` in statement i of a call: go on with everything they read."""
        occs = self.occs(call)
        if not 0 <= i < len(occs):
            return
        o = occs[i]
        v = self.visit(call, o.line, name, cost, frm, value, data)
        if v is None:
            return
        for ctrl in self.source(call).controls(o.node):
            for j in range(i - 1, -1, -1):
                if occs[j].node is ctrl:
                    self.push(cost + 2, v, self.read_at, call, j, reads(ctrl), (), "?", None, False)
                    break
        self.push(cost + CALLER, v, self.called_by, call)
        called: set[str] = set()
        whole = False
        segs = [(seg, self.calls[seg[0]][1]) for seg in self.started(call, o)]
        traced = frozenset(f for seg, f in segs if f not in CONSTRUCTORS and (seg[6] == "raise" or seg[7] != ["None"]))
        for expr in exprs:
            expr, rest = _pick(expr, pick)
            whole = whole or expr is o.node or len(exprs) > 1
            callees = {n.func for n in _inside(expr) if isinstance(n, ast.Call)}
            for n in names_read(expr, traced):
                self.push(cost + (OBJECT if n in callees else 1), v, self.resolve, call, i, n)
            called |= {_leaf(n.func) for n in _inside(expr) if isinstance(n, ast.Call)}
        everything = whole or not any(b.pick or isinstance(getattr(o.node, "value", None), ast.Tuple)
                                      for b in self.binds(o.node).values())
        direct = rest if len(exprs) == 1 and isinstance(expr, ast.Call) else ()
        for seg, callee in segs:
            fits = callee in called or callee in CONSTRUCTORS and self.class_of(seg[0]) in called
            if callee in CONSTRUCTORS[:2] and seg[6] == "return":       # what it set is found through the attributes
                self.push(cost + OBJECT, v, self.returned, seg, ())
            elif fits:
                self.push(cost + 1, v, self.returned, seg, direct)
            elif everything:            # not written as a call: an operator, a property, a decorator, a callback
                self.push(cost + 2, v, self.returned, seg, ())

    def called_by(self, cost: int, frm: Optional[Visit], call: int) -> None:
        """The line that made this call, and the conditions around it: without them it had not run."""
        seg = self.segs[call][0] if self.segs.get(call) else None
        i = self.occ_at(seg[1], seg[2]) if seg and seg[1] >= 0 else -1
        if i < 0:
            return
        caller, occs = seg[1], self.occs(seg[1])
        v = self.visit(caller, occs[i].line, f"calls {self.calls[call][1]}", cost, frm, None, False)
        if v is None:
            return
        for ctrl in self.source(caller).controls(occs[i].node):
            for j in range(i, -1, -1):
                if occs[j].node is ctrl:
                    self.push(cost + 2, v, self.read_at, caller, j, reads(ctrl), (), "?", None, False)
                    break
        self.push(cost + CALLER, v, self.called_by, caller)

    def class_of(self, call: int) -> str:
        """Name of the class around a method."""
        node = self.function(call)
        parent = self.source(call).up.get(node, (None, ""))[0] if node is not None else None
        return parent.name if isinstance(parent, ast.ClassDef) else ""

    def started(self, call: int, o: Occ) -> list[list]:
        """The calls that a statement started. Those started by its comprehensions count as its own."""
        found = self.children.get(call, [])
        a = bisect_left(found, o.first, key=lambda s: s[2])
        b = bisect_left(found, o.last + 1, key=lambda s: s[2])
        out, per_callee = [], defaultdict(int)
        todo = list(found[a:b])
        while todo:
            seg = todo.pop()
            c = self.calls.get(seg[0])
            if c is None:
                continue
            key = (c[1], c[2], c[3])
            per_callee[key] += 1
            if per_callee[key] > SAME_CALLEE:
                continue
            if c[1] in COMP_FRAMES:
                todo += self.children.get(seg[0], [])[-50:]
            else:
                out.append(seg)
        return out

    def returned(self, cost: int, frm: Optional[Visit], seg: list, pick: tuple) -> None:
        """A call result: go to the line where the callee returned."""
        call, last, line, value = seg[0], seg[4], seg[5], seg[7]
        if last is None:
            return
        i = self.occ_at(call, last)
        occs = self.occs(call)
        node = occs[i].node if 0 <= i < len(occs) else None
        if seg[6] == "raise":
            i = next((self.occ_at(call, e[0]) for e in reversed(self.t.excs) if e[1] == call and e[0] <= last), i)
            node = occs[i].node if 0 <= i < len(occs) else node
        elif node is not None and not isinstance(node, ast.Return):
            i = self.return_before(call, i)
            node = occs[i].node
        if isinstance(node, ast.Return) and node.value is not None:
            self.read_at(cost, frm, call, i, [node.value], pick, "return", value)
        elif node is not None and seg[6] == "return" and any(isinstance(n, (ast.Yield, ast.YieldFrom))
                                                             for e in reads(node) for n in _inside(e)):
            self.read_at(cost, frm, call, i, reads(node), (), "return", value)
        elif node is not None and seg[6] == "raise":
            self.read_at(cost, frm, call, i, reads(node), (), "raise")
        elif isinstance(self.function(call), ast.Lambda):
            self.read_at(cost, frm, call, i, [self.function(call).body], pick, "return", value)
        else:                       # returns nothing: it was reached, but no value came from it
            self.visit(call, line or 0, "return", cost, frm)

    def return_before(self, call: int, i: int) -> int:
        """`return` inside `with` or `try`: the lines that ran after it are only the clean-up."""
        occs, up = self.occs(call), self.source(call).up
        for j in range(i, max(i - 50, -1), -1):
            node = occs[j].node
            if isinstance(node, ast.Return):
                end = occs[i].node
                while end in up and not isinstance(end, FUNCS):
                    end, where = up[end]
                    if isinstance(end, ast.Try) and where == "finalbody":
                        return j
                while node in up and not isinstance(node, FUNCS):
                    node = up[node][0]
                    if node is occs[i].node and isinstance(node, (ast.With, ast.AsyncWith)):
                        return j
                return i
        return i

    def resolve(self, cost: int, frm: Optional[Visit], call: int, i: int, node: ast.AST) -> None:
        """Who set this name or attribute, before statement i?"""
        before = self.occs(call)[i].first
        if isinstance(node, ast.Attribute):
            if not self.attribute(cost, frm, call, i, node, before):
                base = node.value       # never set while recording, or a method: where does the object come from?
                self.push(cost + OBJECT, frm, self.resolve, call, i, base)
            return
        if isinstance(node, ast.Name):
            self.variable(cost, frm, call, i, node.id, before)

    def attribute(self, cost: int, frm: Optional[Visit], call: int, i: int, node: ast.Attribute, before: int) -> bool:
        oid = self.object_id(call, node.value, before)
        found = self.attrs.get((oid, node.attr), []) if oid is not None else []
        k = bisect_left(found, before, key=lambda x: x[0]) - 1
        if k >= 0:
            step, where, value = found[k]
            self.changed(cost, frm, where, step, "." + node.attr, value)
            self.mutated(cost, frm, value, step, before)
            return True
        # set on an object that was not `self` there, for example in __new__: the last line that set such an attribute
        if self._attr_lines is None:
            self._attr_lines = defaultdict(list)
            for c in self.steps:
                for j, o in enumerate(self.occs(c)):
                    for name in self.binds(o.node):
                        if name.startswith("."):
                            self._attr_lines[name].append((o.first, c, j))
            for rows in self._attr_lines.values():
                rows.sort()
        rows = self._attr_lines.get("." + node.attr, [])
        for step, c, j in reversed(rows[:bisect_left(rows, (before,))][-20:]):
            target = next((n for n in ast.walk(self.occs(c)[j].node) if isinstance(n, ast.Attribute)
                           and n.attr == node.attr and isinstance(n.ctx, ast.Store)), None)
            other = self.object_id(c, target.value, step + 1) if target is not None else None
            if oid is not None and other == oid:
                self.set_by(cost, frm, c, j, "." + node.attr, None)
                return True
        return False

    def changed(self, cost: int, frm: Optional[Visit], call: int, step: int, name: str, value: Optional[list]) -> None:
        """A recorded change: the statement that ran at `step` in `call` did it."""
        i = self.occ_at(call, step)
        if i >= 0:
            self.set_by(cost, frm, call, i, name, value)

    def set_by(self, cost: int, frm: Optional[Visit], call: int, i: int, name: str, value: Optional[list]) -> None:
        o = self.occs(call)[i]
        b = self.binds(o.node).get(name)
        self.read_at(cost, frm, call, i, b.exprs if b else reads(o.node), b.pick if b else (), name, value)

    def mutated(self, cost: int, frm: Optional[Visit], value: Optional[list], after: int, before: int) -> None:
        """A container that changed in place after it was assigned: the line of the last change."""
        if not value or len(value) < 3 or value[2] is None:
            return
        found = [m for m in self.muts.get(value[1], []) if after < m[0] < before]
        if found:
            step, call = found[-1]
            i = self.occ_at(call, step)
            if i >= 0:
                self.push(cost, frm, self.read_at, call, i, reads(self.occs(call)[i].node), (), "changed in place")

    def variable(self, cost: int, frm: Optional[Visit], call: int, i: int, name: str, before: int) -> None:
        if call in self.calls and self.calls[call][1] in COMP_FRAMES:
            self.in_comprehension(cost, frm, call, i, name)
            return
        value = self.token(call, name, before)
        places = self.bound(call).get(name, [])
        k = bisect_left(places, i) - 1
        if k >= 0:
            j = places[k]
            o = self.occs(call)[j]
            b = self.binds(o.node)[name]
            if b.caught:
                self.raised(cost, frm, call, o.first)
                return
            new = [x for s, x in self.sets.get((call, name), []) if o.first <= s <= o.last]
            self.read_at(cost, frm, call, j, b.exprs, b.pick, name, new[-1] if new else None)
            self.mutated(cost, frm, value, o.last, before)
            if b.weak:
                self.push(cost + 1, frm, self.resolve, call, j, ast.Name(id=name, ctx=ast.Load()))
            return
        if self.is_param(call, name):
            self.mutated(cost, frm, value, self.segs[call][0][3], before)
            self.argument(cost, frm, call, name)
            return
        self.outer(cost, frm, call, name)

    def in_comprehension(self, cost: int, frm: Optional[Visit], call: int, i: int, name: str) -> None:
        """Its own variable comes from what it iterates over; any other belongs to the code around it."""
        _, caller, step, *_ = self.segs[call][0]
        j = self.occ_at(caller, step) if caller >= 0 else -1
        if j < 0:
            return
        source = next((g.iter for n in ast.walk(self.occs(call)[i].node) if isinstance(n, COMPS) for g in n.generators
                       if any(isinstance(t, ast.Name) and t.id == name for t, _ in _targets(g.target))), None)
        if source is not None:
            self.read_at(cost, frm, caller, j, [source], (), f"for {name}")
        else:
            self.push(cost, frm, self.resolve, caller, j, ast.Name(id=name, ctx=ast.Load()))

    def outer(self, cost: int, frm: Optional[Visit], call: int, name: str) -> None:
        """A variable of an enclosing function, or a global of the script. Other globals are set by imports."""
        node = self.function(call)
        parent = self.source(call).outer_function(node) if node is not None else None
        while parent is not None:
            for other in range(call - 1, -1, -1):
                if other in self.calls and self.path(other) == self.path(call) and self.function(other) is parent:
                    if name in self.bound(other) or self.is_param(other, name):
                        at = self.segs[call][0][3] if self.segs.get(call) else 0
                        i = max(self.occ_at(other, at), 0)
                        self.push(cost, frm, self.resolve, other, i, ast.Name(id=name, ctx=ast.Load()))
                        return
                    break
            parent = self.source(call).outer_function(parent)
        if self.path(call) == SCRIPT and call != 0 and name in self.bound(0):
            i = self.occ_at(0, self.segs[call][0][3])
            if i >= 0:
                self.push(cost, frm, self.resolve, 0, i, ast.Name(id=name, ctx=ast.Load()))

    def argument(self, cost: int, frm: Optional[Visit], call: int, name: str) -> None:
        """A parameter: go to the matching expression in the caller."""
        seg = self.segs[call][0]
        caller, step = seg[1], seg[2]
        if caller < 0:
            return
        i = self.occ_at(caller, step)
        if i < 0:
            return
        occ, func, own = self.occs(caller)[i], self.function(call), self.calls[call][1]
        param, name = name, f"{own}({name})"       # not the same visit as a variable of the caller with that name
        names = {own} | ({self.class_of(call)} if own in CONSTRUCTORS else set())
        sites = [n for e in reads(occ.node) for n in _inside(e) if isinstance(n, ast.Call)]
        site = next((n for n in sites if _leaf(n.func) in names), None)
        if site is None:                # an operator, a property or a callback: anything on that line may be the argument
            self.read_at(cost + 1, frm, caller, i, reads(occ.node), (), name)
            return
        a = func.args
        order = [x.arg for x in [*a.posonlyargs, *a.args]]
        bound_first = bool(order) and order[0] in ("self", "cls", "mcs", "metacls") and not (
            isinstance(site.func, ast.Attribute) and own in CONSTRUCTORS and _leaf(site.func) == "__new__")
        if bound_first and param == order[0]:
            if isinstance(site.func, ast.Attribute):
                base = site.func.value
                if isinstance(base, ast.Call) and _leaf(base.func) == "super":
                    outer = self.function(caller)
                    if outer is not None and getattr(outer, "args", None) and outer.args.args:
                        base = ast.Name(id=outer.args.args[0].arg, ctx=ast.Load())
                self.read_at(cost, frm, caller, i, [base], (), name)
            return
        exprs = [k.value for k in site.keywords if k.arg == param]
        if not exprs:
            place = order.index(param) - bound_first if param in order else None
            plain = [x for x in site.args]
            star = next((n for n, x in enumerate(plain) if isinstance(x, ast.Starred)), None)
            if a.vararg and param == a.vararg.arg:
                exprs = plain[max(len(order) - bound_first, 0):] or [x for x in plain if isinstance(x, ast.Starred)]
            elif a.kwarg and param == a.kwarg.arg:
                exprs = [k.value for k in site.keywords if k.arg is None or k.arg not in order]
            elif place is not None and star is not None and place >= star:
                exprs = [plain[star]]
            elif place is not None and place < len(plain):
                exprs = [plain[place]]
            else:                       # the default, unless it came in through **kwargs
                exprs = [k.value for k in site.keywords if k.arg is None]
        if exprs:
            self.read_at(cost, frm, caller, i, exprs, (), name, self.token(call, param, seg[3] + 1))

    def raised(self, cost: int, frm: Optional[Visit], catcher: int, before: int) -> None:
        """The exception that `catcher` caught at `before`: go to the line that raised it."""
        found = [e for e in self.t.excs if e[1] == catcher and e[0] < before]
        if not found:
            return
        step, call = self.t.excs[found[-1][4]][:2]
        i = self.occ_at(call, step)
        if i >= 0:
            self.read_at(cost, frm, call, i, reads(self.occs(call)[i].node), (), "raise")

    # -------------------------------------------------------------- the whole walk
    def run(self) -> Walk:
        out = Walk()
        occs = self.occs(0)
        places = self.bound(0).get("got", []) if occs else []
        if self.t.error:
            out.start = "exception"
            self.raised(0, None, 0, self.t.n_lines + 1)
        elif places:
            i, node = places[-1], occs[places[-1]].node
            up, setter = self.source(0).up, node
            while node in up and not isinstance(node, ast.ExceptHandler):
                node = up[node][0]
            if isinstance(node, ast.ExceptHandler):
                out.start = "exception"
                caught = next((o.first for o in reversed(occs[:i]) if o.node is node), occs[i].first)
                self.raised(0, None, 0, caught)
            else:
                out.start = "got"
                self.set_by(0, None, 0, i, "got", (self.sets.get((0, "got")) or [(0, None)])[-1][1])
                fixed = lambda n: isinstance(getattr(n, "value", None), ast.Constant)  # noqa: E731
                if fixed(setter) and self.visits:
                    # `got = 'no error'` says nothing itself: it depends on what ran before it without raising
                    j = next((j for j in range(i - 1, -1, -1) if not fixed(occs[j].node)), -1)
                    if j >= 0:
                        self.push(1, self.visits[0], self.read_at, 0, j, reads(occs[j].node), (), "ran before")
        while self.queue and len(self.visits) < MAX_VISITS:
            cost, _, action, args, frm = heapq.heappop(self.queue)
            action(cost, frm, *args)
        out.visits, out.stopped = len(self.visits), len(self.visits) >= MAX_VISITS
        out.functions = [(*k, d) for k, d in sorted(self.reached.items(), key=lambda x: x[1])
                         if k[0] != SCRIPT and not k[1].startswith("<")]
        out.trail = self.trail(out)
        return out

    def label(self, call: int) -> str:
        name = self.calls[call][1] if call in self.calls else ""
        return "the script" if self.path(call) == SCRIPT and name == "<module>" else name

    def trail(self, out: Walk) -> str:
        """The longest chain of plain values that leads to the failure, one value per function, oldest first. A value that
        only passes through a function is left out."""
        def chain(v: Optional[Visit]) -> list[Visit]:
            seen: list[Visit] = []
            while v is not None:
                if not v.data and v.call != self.visits[0].call:     # a condition only counts where it fails
                    return []
                if v.value and seen and seen[-1].call == v.call:
                    seen[-1] = v                # the value a function had last
                elif v.value and self.path(v.call) != SCRIPT and not (seen and seen[-1].value == v.value):
                    seen.append(v)
                v = v.came_from
            return seen
        best: list[Visit] = []
        for v in self.visits:
            if v.value and len(found := chain(v)) >= len(best):
                best = found
        if not self.visits:
            return ""
        end = self.label(self.visits[0].call)
        steps = [f"{v.value} ({self.label(v.call)})" for v in best]
        if len(steps) > TRAIL - 1:
            steps = steps[:3] + ["..."] + steps[-(TRAIL - 5):]
        name = next((v.name for v in best if v.name.isidentifier() and v.name not in ("return", "raise")), "value")
        out.trail_steps, out.trail_name, out.trail_end = [(v.value, self.label(v.call)) for v in best], name, end
        return (f"{name}: " + " -> ".join([*steps, f"fails in {end}"])) if steps else ""


def walk(trace: Trace, repo_dir: Path) -> Walk:
    def read(path: str) -> str:
        try:
            return (Path(repo_dir) / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
    return Walker(trace, read).run() if trace.lines else Walk()
