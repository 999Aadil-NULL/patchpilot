"""D3: the recorder and the walker, on real runs of small programs."""
import subprocess
import sys

import pytest

from agent import flip
from agent.localize import record as rec
from agent.localize import trace as tr
from agent.localize.walk import Walker, walk
from agent.schemas import ExecResult


class HostSandbox:
    """Runs the recorder with the host Python in a temp directory that stands in for /testbed."""

    def __init__(self, root):
        self.root = root

    def _path(self, path):
        return self.root / path.replace("/tmp/", "tmp_")

    def write_file(self, path, content):
        for a, b in (("/testbed/", f"{self.root}/"), (tr.PARTS_PATH, str(self._path(tr.PARTS_PATH))),
                     (tr.OUTPUT_PATH, str(self._path(tr.OUTPUT_PATH)))):
            content = content.replace(a, b)
        self._path(path).write_text(content)

    def read_file(self, path):
        return self._path(path).read_text()

    def exec(self, cmd, timeout=300):
        p = subprocess.run([sys.executable, str(self._path(tr.RUNNER_PATH))], cwd=self.root, capture_output=True,
                           text=True, timeout=60)
        assert p.returncode == 0, p.stderr
        return ExecResult(exit_code=p.returncode, stdout=p.stdout, stderr=p.stderr, duration_s=0.1)


@pytest.fixture
def run(tmp_path):
    def go(lib, body, setup="", picked=(), **kw):
        (tmp_path / "lib.py").write_text(lib)
        trace = rec.record(HostSandbox(tmp_path), setup, body, flip.body_line(setup), list(picked), **kw)
        return trace, walk(trace, tmp_path)
    return go


def names(w):
    return [f[1] for f in w.functions]


SKETCH = """
def f1():
    a = 5
    b = 1
    return a, b


def f2(a):
    return a * 400


def f3(b):
    return b + 1


def f4(b):
    return b + 2


def f5(b):
    return b + 3


def f6(a):
    return a + 1


def f7(b):
    return b * 2


def f8(a, b):
    if a > 1000:
        raise ValueError("too big")
    return b


def top():
    a, b = f1()
    b = f3(b)
    a = f2(a)
    b = f4(b)
    b = f5(b)
    a = f6(a)
    b = f7(b)
    return f8(a, b)
"""


@pytest.mark.parametrize("body", [flip.catching("from lib import top\ngot = top()"), "from lib import top\ntop()"])
def test_the_sketch(run, body):
    trace, w = run(SKETCH, body)
    assert names(w)[0] == "f8" and set(names(w)) == {"f8", "f6", "f2", "f1", "top"}
    assert [n for n in names(w) if n != "top"] == ["f8", "f6", "f2", "f1"]
    assert w.start == "exception" and w.trail == "a: 5 (f1) -> 2000 (f2) -> 2001 (f6) -> fails in f8"
    assert not trace.partial and not w.stopped


def test_the_sketch_without_an_exception(run):
    lib = SKETCH.replace('raise ValueError("too big")', "return -1")
    _, w = run(lib, "from lib import top\ngot = top()")
    assert w.start == "got" and set(names(w)) == {"f8", "f6", "f2", "f1", "top"}


def test_an_attribute_set_in_another_method(run):
    lib = """
class Box:
    def __init__(self):
        self.size = 1
        self.color = "red"

    def grow(self, by):
        self.size = scale(by)

    def paint(self):
        self.color = other()

    def show(self):
        return self.size


def scale(by):
    return by * 3


def other():
    return "blue"
"""
    _, w = run(lib, "from lib import Box\nbox = Box()\nbox.grow(2)\nbox.paint()\ngot = box.show()")
    assert names(w)[:2] == ["show", "grow"] and "scale" in names(w) and not {"paint", "other"} & set(names(w))


def test_attributes_in_slots_and_two_objects_of_one_class(run):
    lib = """
class Slim:
    __slots__ = ("x",)

    def set_x(self, x):
        self.x = x

    def get(self):
        return self.x


def right():
    return 1


def wrong():
    return 2
"""
    body = "from lib import Slim, right, wrong\na, b = Slim(), Slim()\na.set_x(right())\nb.set_x(wrong())\ngot = a.get()"
    _, w = run(lib, body)
    assert "right" in names(w) and "wrong" not in names(w)


def test_a_list_changed_in_place(run):
    lib = """
def fill(items):
    items.append(make())


def make():
    return 7


def unrelated():
    return 0


def last():
    items = []
    fill(items)
    unrelated()
    return items
"""
    trace, w = run(lib, "from lib import last\ngot = last()")
    assert names(w)[0] == "last" and {"fill", "make"} <= set(names(w)) and "unrelated" not in names(w)
    assert trace.muts


def test_recursion_ends(run):
    lib = """
def count(n):
    if n == 0:
        return base()
    return count(n - 1) + 1


def base():
    return 0
"""
    _, w = run(lib, "from lib import count\ngot = count(200)")
    assert {"count", "base"} == set(names(w)) and w.visits < 4 * 201      # linear in the trace


def test_a_condition_costs_two_and_a_value_one(run):
    lib = """
def flag():
    return True


def value():
    return 3


def pick():
    f = flag()
    v = value()
    if f:
        return v
    return 0
"""
    _, w = run(lib, "from lib import pick\ngot = pick()")
    distance = {f[1]: f[3] for f in w.functions}
    assert distance["value"] == distance["pick"] + 2 and distance["flag"] == distance["pick"] + 4


def test_a_trace_that_hits_the_limit(run):
    lib = """
def noise():
    n = 0
    for i in range(3000):
        n += i
    return n


def early():
    return 4


def late(x):
    return x + 1


def main():
    x = early()
    noise()
    noise()
    y = late(x)
    raise KeyError(y)
"""
    body = flip.catching("from lib import main\nmain()")
    trace, w = run(lib, body, limit=1000, tail=50)
    assert trace.partial and trace.n_lines > 10_000 and len(trace.lines) < 1000
    assert names(w)[:3] == ["main", "late", "early"]          # `main` was open at the failure, so all of it is there
    full, w_full = run(lib, body)
    assert not full.partial and names(w_full) == names(w)


def test_a_run_that_takes_too_long_is_stopped(run):
    trace, w = run("def spin():\n    while True:\n        pass\n", "from lib import spin\nspin()", seconds=1)
    assert trace.stopped and w.functions == []


def test_the_walk_stops_at_its_limit(run, monkeypatch):
    monkeypatch.setattr("agent.localize.walk.MAX_VISITS", 4)
    _, w = run(SKETCH, "from lib import top\ntop()")
    assert w.stopped and w.visits == 4


def test_the_program_is_never_called_by_the_recorder(run):
    lib = """
calls = []


class Touchy(object):
    def __init__(self):
        self.x = 1

    def _no(self, *a):
        calls.append(1)
        raise RuntimeError("do not touch")
    __repr__ = __str__ = __eq__ = __hash__ = __len__ = __bool__ = __iter__ = _no

    def __getattribute__(self, name):
        calls.append(name)
        return object.__getattribute__(self, name)

    def work(self):
        y = self.x
        return y


def main():
    t = Touchy()
    others = [t]
    n = t.work()
    return n, list(calls)
"""
    trace, w = run(lib, "from lib import main\ngot = main()")
    assert trace.error == "" and "work" in names(w)
    # exactly what the program does itself: `t.work` and `self.x`
    got = next(v for _, call, name, v in trace.sets if name == "got")
    assert got[0] == "tuple"
    seen = [m[3] for m in trace.muts] or [0]
    assert max(seen) <= 2


def test_imports_and_setup_are_not_recorded(run):
    lib = "def at_import():\n    return 1\n\n\nX = at_import()\n\n\ndef use():\n    return X\n"
    trace, w = run(lib, "from lib import use\ngot = use()", setup="import json\nready = json.dumps({})")
    assert [c[1] for c in trace.calls] == ["<module>", "use"] and names(w) == ["use"]
    assert trace.lines[0][2] == 3            # BODY starts on line 3 of the script


def test_generators_comprehensions_and_wrappers(run):
    lib = """
import functools


def logged(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        return f(*args, **kwargs)
    return wrapper


@logged
def double(x):
    return x * 2


def numbers(start):
    yield start
    yield start + 1


def begin():
    return 10


def total():
    s = begin()
    return sum([double(n) for n in numbers(s)])
"""
    _, w = run(lib, "from lib import total\ngot = total()")
    assert {"total", "double", "wrapper", "numbers", "begin"} <= set(names(w))


def test_the_text_that_code_adds_does_not_hide_the_value(run):
    lib = "class P:\n    pass\n\n\ndef make():\n    p = P()\n    p.x = deep()\n    return p\n\n\ndef deep():\n    return 1\n"
    _, w = run(lib, f"from lib import make\ngot = make()\n{flip.STABLE_TEXT}")
    assert "make" in names(w)


def test_the_recorder_is_valid_python_3_6():
    import ast
    ast.parse(rec.RUNNER, feature_version=(3, 6))


def test_source_finds_the_innermost_statement():
    from agent.localize.walk import Source
    src = Source("@deco\ndef f(\n    a,\n):\n    if (a and\n            b):\n        return [\n            a]\n    x = 1\n")
    kinds = {n: type(src.at[n]).__name__ for n in src.at}
    assert kinds[1] == kinds[2] == "FunctionDef" and kinds[5] == kinds[6] == "If"
    assert kinds[7] == kinds[8] == "Return" and kinds[9] == "Assign"
    assert [type(c).__name__ for c in src.controls(src.at[7])] == ["If"]
    assert Walker  # exported


def test_an_exception_that_passes_through_with_and_finally(run):
    """The walk starts where it was raised, also when clean-up code ran on the way and another exception was caught there."""
    lib = """
class Guard:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            {}["x"]
        except KeyError:
            pass


def limit(n):
    return n * 2


def deep(n):
    top = limit(n)
    return [][top]


def middle(n):
    with Guard():
        try:
            return deep(n)
        finally:
            n = 0


def outer(n):
    try:
        return middle(n)
    except IndexError as e:
        raise e
"""
    trace, w = run(lib, flip.catching("from lib import outer\ngot = outer(3)"))
    assert w.start == "exception" and names(w)[0] == "deep" and "limit" in names(w)
    assert {"middle", "outer"} <= set(names(w)) and "__exit__" not in names(w)
    ended = {trace.calls[s[0]][1]: s[6] for s in trace.segs}
    assert ended["deep"] == ended["middle"] == ended["outer"] == "raise" and ended["limit"] == "return"


def test_a_new_exception_starts_where_it_is_raised(run):
    lib = "def low():\n    return {}[1]\n\n\ndef high():\n    try:\n        low()\n    except KeyError as e:\n        raise ValueError(e) from e\n"
    _, w = run(lib, flip.catching("from lib import high\ngot = high()"))
    assert names(w) == ["high", "low"]


def test_the_old_value_of_plus_equals(run):
    lib = """
def first():
    return 1


def second():
    return 2


def total():
    n = first()
    n += second()
    n += 5
    return n
"""
    _, w = run(lib, "from lib import total\ngot = total()")
    assert set(names(w)) == {"total", "first", "second"}


def test_a_return_inside_finally_and_with(run):
    lib = """
import contextlib


def value():
    return 7


def clean():
    pass


def one():
    try:
        return value()
    finally:
        clean()


def two():
    with contextlib.suppress(KeyError):
        return one()
"""
    _, w = run(lib, "from lib import two\ngot = two()")
    assert set(names(w)) == {"two", "one", "value"}


def test_the_callers_of_the_failing_function(run):
    """Nothing flows from `start` into the failure, but it decided to make the call."""
    lib = """
def low():
    raise ValueError()


def wanted():
    return True


def start():
    if wanted():
        low()
"""
    _, w = run(lib, "from lib import start\nstart()")
    assert names(w) == ["low", "start", "wanted"]


def test_got_set_to_a_fixed_text(run):
    """No exception although one was expected: go on with the code that ran before it."""
    lib = "def check(x):\n    return x > 0\n\n\ndef build(x):\n    ok = check(x)\n    return ok\n"
    _, w = run(lib, flip.catching("from lib import build\nbuild(-1)\ngot = 'no error'"))
    assert w.start == "got" and names(w)[:2] == ["build", "check"]


def test_a_value_counts_more_than_the_object_it_came_through(run):
    lib = """
class Shop:
    def __init__(self):
        self.open = is_open()

    def price(self):
        n = base()
        n = tax(n)
        n = tip(n)
        return n


def is_open():
    return True


def base():
    return 1


def tax(n):
    return n + 1


def tip(n):
    return n + 2
"""
    _, w = run(lib, "from lib import Shop\ngot = Shop().price()")
    assert [n for n in names(w) if n != "__init__"] == ["price", "tip", "tax", "base"]
