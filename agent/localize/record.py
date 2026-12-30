"""D3 recorder: run a flip script in the container and write down which line ran when, and what each line changed.

Offline test only so far; the live pipeline does not use it. The runner is Python 3.6, standard library only, and never
calls the program's own code: no repr(), no comparison and no attribute access on objects of the program, because that
can change what it does (Django lazy objects). Changes are found by object identity; values are stored only for exact
built-in types.

A first run only counts. Up to LINE_LIMIT line events, the second run records everything. Above that the trace is
`partial`: it records the calls that were open at the failure, the functions in `picked` files, and the last TAIL events.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from agent.localize.trace import OUTPUT_PATH, PARTS_PATH, RUNNER_PATH, SETUP_CALLS

LINE_LIMIT = 300_000
TAIL = 100_000
RUN_SECONDS = 120
SCRIPT = "repro_issue.py"

RUNNER = '''\
import __future__
import json, os, re, sys, time, types

ROOT = "/testbed/"
SCRIPT = ROOT + "repro_issue.py"
with open("%s") as f:
    parts = json.load(f)
MODE, LIMIT, TAIL = parts["mode"], parts["limit"], parts["tail"]      # count | full | partial
KEEP, PICKED, TOTAL = set(parts["keep"]), set(parts["picked"]), parts["total"]
TEST = re.compile(r"(^|/)(tests|testing|test)/|(^|/)test_[^/]*$|_tests?\\.py$|(^|/)conftest\\.py$")
PLAIN = (int, float, bool, type(None), str, bytes)
SIZED = (list, dict, set, frozenset, tuple)
started = time.time()
type_name = type.__dict__["__name__"].__get__
type_mro = type.__dict__["__mro__"].__get__
type_dict = type.__dict__["__dict__"].__get__


class Call(object):
    __slots__ = ("id", "code", "line", "step", "seen", "seg", "raised", "gen", "want", "self_id", "parent", "child")


step = picked_steps = n_calls = skip = 0
known = {}      # id(code) -> (what to do, code, path)
active = {}     # id(frame) -> Call
resting = {}    # generators between two values
files, file_no = [], {}
calls, segs, lines, sets, attrs, muts, excs = [], [], [], [], [], [], []
sizes = {}      # id(container) -> length when last seen
objects = {}    # id(self) -> (type, {attribute: (id, length)})
readers = {}    # type -> how to read its attributes without its own code
origins = {}    # id(traceback entry) -> number in excs of the place that raised it
open_calls = []


def what(code):
    """0 = not ours, 1 = record, 2 = record nothing while it runs (imports and setup)."""
    k = known.get(id(code))
    if k is None:
        path, name = code.co_filename, code.co_name
        if not path.startswith("<"):
            path = os.path.abspath(path)
        rel = path[len(ROOT):] if path.startswith(ROOT) else ""
        if name == "<module>":
            do = 1 if path == SCRIPT else 2
        elif [path, name] in parts["setup_calls"]:
            do = 2
        else:
            do = 1 if path == SCRIPT or (rel and not TEST.search(rel)) else 0
        k = known[id(code)] = (do, code, rel)
    return k


def token(v):
    """[text] for a plain value, otherwise [type name, id, length or None]."""
    t = type(v)
    if t in PLAIN:
        if t is str or t is bytes:
            return [repr(v[:80])]
        if t is int and not -10 ** 60 < v < 10 ** 60:
            return ["int"]
        return [repr(v)]
    return [type_name(t), id(v), len(v) if t in SIZED else None]


def attributes(obj):
    """[(name, value)] of an object, read through the interpreter's own descriptors."""
    t = type(obj)
    how = readers.get(t)
    if how is None:
        slots, get = [], None
        for c in type_mro(t):
            for name, d in type_dict(c).items():
                if type(d) is types.MemberDescriptorType:
                    slots.append((name, d))
                elif name == "__dict__" and type(d) is types.GetSetDescriptorType and get is None:
                    get = d.__get__
        how = readers[t] = (slots, get)
    out = []
    for name, d in how[0]:
        try:
            out.append((name, d.__get__(obj)))
        except AttributeError:
            pass
    if how[1]:
        space = how[1](obj)
        if type(space) is dict:
            out += [(k, v) for k, v in space.items() if type(k) is str]
    return out


def mark(v):
    return (id(v), len(v) if type(v) in SIZED else -1)


def grown(v, call, at):
    """Note a container whose length is not the one last seen."""
    if type(v) in SIZED:
        n, old = len(v), sizes.get(id(v))
        if old is not None and old != n:
            muts.append([at, call, id(v), n])
        sizes[id(v)] = n


def compare(rec, frame, at_call=False):
    """What changed since the last look. The line that ran last in this frame did it, or something it called."""
    seen, at, me = rec.seen, rec.step, rec.id
    space = frame.f_locals
    for name, v in list(space.items()):
        if type(name) is not str or name.startswith("__"):
            continue
        now, old = mark(v), seen.get(name)
        if old == now:
            continue
        seen[name] = now
        if old is None or old[0] != now[0]:
            sets.append([at, me, name, token(v)])
            if now[1] >= 0 and not (at_call and id(v) in sizes):
                sizes[id(v)] = now[1]
        if now[1] >= 0:
            grown(v, me, at)
    obj = space.get("self")
    if obj is None or type(obj) in PLAIN or type(obj) in SIZED:
        return
    rec.self_id = oid = id(obj)
    old = objects.get(oid)
    if old is not None and old[0] is not type(obj):
        old = None
    have = attributes(obj)
    if old is None:
        objects[oid] = (type(obj), dict((n, mark(v)) for n, v in have))
        return
    for name, v in have:
        now, before = mark(v), old[1].get(name)
        if before != now:
            old[1][name] = now
            attrs.append([at, me, oid, name, token(v)])
            if before is not None and before[0] == now[0]:
                grown(v, me, at)
            elif now[1] >= 0:
                sizes[id(v)] = now[1]


def tracer(frame, event, arg):
    global skip, n_calls
    if event != "call":
        return None
    do, code, rel = what(frame.f_code)
    if do == 2:
        skip += 1
        return leave
    if skip or not do:
        return None
    parent, f = None, frame.f_back
    while f is not None:
        parent = active.get(id(f))
        if parent is not None and parent.code is f.f_code:
            break
        parent, f = None, f.f_back
    rec = resting.pop(id(frame), None) if code.co_flags & 0x20 else None
    if rec is not None and (rec.code is not code or frame.f_lasti == -1):
        rec = None
    if rec is None:
        rec = Call()
        rec.id, rec.code, rec.line, rec.step, rec.seen = n_calls, code, frame.f_lineno, step, {}
        rec.gen, rec.self_id = bool(code.co_flags & 0x20), None
        n_calls += 1
        rec.want = MODE == "full" or rec.id in KEEP or rel in PICKED or not rel or rel == "repro_issue.py"
        if MODE != "count":
            if rel not in file_no:
                file_no[rel] = len(files)
                files.append(rel)
            if len(calls) < 2 * LIMIT:
                calls.append([rec.id, code.co_name, file_no[rel], code.co_firstlineno])
    rec.raised, rec.seg, rec.parent, rec.child = False, None, parent, None
    active[id(frame)] = rec
    if MODE != "count" and len(segs) < 2 * LIMIT:
        rec.seg = [rec.id, parent.id if parent else -1, parent.step if parent else 0, step, None, None, None, None]
        segs.append(rec.seg)
        if rec.want or step > TOTAL - TAIL:
            if code.co_name == "__init__":
                obj = frame.f_locals.get("self")
                if obj is not None and (parent is None or parent.self_id != id(obj)):
                    objects.pop(id(obj), None)
            compare(rec, frame, True)
    return local


def leave(frame, event, arg):
    global skip
    if event == "return":
        skip -= 1
    return leave


def local(frame, event, arg):
    global step, picked_steps, open_calls
    rec = active.get(id(frame))
    if rec is None:
        return None
    if event == "line":
        step += 1
        if not step %% 1000 and time.time() - started > parts["seconds"]:
            sys.settrace(None)
            save("", True)
            sys.stdout.flush()
            os._exit(0)
        if MODE == "count":
            if known[id(rec.code)][2] in PICKED:
                picked_steps += 1
            return local
        if rec.want or step > TOTAL - TAIL:
            compare(rec, frame)
            if len(lines) < 2 * LIMIT:
                lines.append([step, rec.id, frame.f_lineno])
        rec.line, rec.step, rec.raised = frame.f_lineno, step, False
    elif event == "exception":
        if arg[0] is StopIteration or arg[0] is GeneratorExit:
            return local
        rec.raised = True
        # Raised here, or passed on by a call? Its traceback then goes on into the frame that raised it. The exception
        # object is no help: up to Python 3.11 it can be replaced on the way.
        first, tb = None, arg[2].tb_next if arg[2] is not None else None
        while tb is not None:
            k = origins.get(id(tb))
            if k is not None and excs[k][2] == tb.tb_lineno:
                first = k
            tb = tb.tb_next
        if first is not None and rec.child is not None and rec.child[7] == ["None"]:
            rec.child[6] = "raise"      # it ran a `with` or `finally` on the way out, which looks like a return
        if first is None:
            first = origins[id(arg[2])] = len(excs)
            if MODE == "count":
                open_calls, f = [], frame
                while f is not None:
                    r = active.get(id(f))
                    if r is not None and r.code is f.f_code:
                        open_calls.append(r.id)
                    f = f.f_back
        excs.append([rec.step, rec.id, frame.f_lineno, type_name(arg[0]), first])
    elif event == "return":
        if MODE != "count":
            if rec.want or step > TOTAL - TAIL:
                compare(rec, frame)
            if rec.seg is not None:
                ended = "raise" if rec.raised and arg is None else "return"
                rec.seg[4:] = [rec.step, rec.line, ended, token(arg)]
                if rec.parent is not None:
                    rec.parent.child = rec.seg
        active.pop(id(frame), None)
        if rec.gen:
            resting[id(frame)] = rec
    return local


def save(error, stopped):
    with open("%s", "w") as f:
        json.dump({"n_lines": step, "n_calls": n_calls, "picked_lines": picked_steps, "open_calls": open_calls,
                   "files": files, "calls": calls, "segs": segs, "lines": lines, "sets": sets, "attrs": attrs,
                   "muts": muts, "excs": excs, "error": error, "stopped": stopped}, f)


sys.path[0] = ROOT.rstrip("/")
sys.argv = ["repro_issue.py"]
runner, main = sys.modules["__main__"], types.ModuleType("__main__")
sys.modules["__main__"] = main   # as in a normal run, where the script is the main module
space = main.__dict__
space["__file__"] = SCRIPT
error = ""
try:
    setup = compile(parts["setup"], SCRIPT, "exec", 0, True)
    flags = 0   # BODY keeps the `from __future__` settings of SETUP
    for name in __future__.all_feature_names:
        flags |= setup.co_flags & getattr(__future__, name).compiler_flag
    body = compile("\\n" * parts["body_line"] + parts["body"], SCRIPT, "exec", flags, True)
    exec(setup, space)
    sys.settrace(tracer)
    exec(body, space)
except BaseException as e:
    sys.settrace(None)
    error = type(e).__name__
finally:
    sys.settrace(None)
save(error, False)
sys.stdout.flush()
os._exit(0)     # threads of the program must not keep it alive
''' % (PARTS_PATH, OUTPUT_PATH)


@dataclass
class Trace:
    """`calls`: [id, function, file number, first line]. `segs`, one per call, or per value of a generator: [call, caller,
    caller's step, first step, last step, last line, return | raise, value]. `lines`: [step, call, line]. The rest is
    what changed, with the step that did it: `sets` [step, call, variable, value], `attrs` [step, call, object id,
    attribute, value], `muts` [step, call, container id, length]. `excs`: [step, call, line, type,
    number of the entry where it was raised], one for each call that an exception passes."""
    n_lines: int = 0
    n_calls: int = 0
    files: list = field(default_factory=list)
    calls: list = field(default_factory=list)
    segs: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    sets: list = field(default_factory=list)
    attrs: list = field(default_factory=list)
    muts: list = field(default_factory=list)
    excs: list = field(default_factory=list)
    error: str = ""              # type of an exception that BODY did not catch
    partial: bool = False        # more than LINE_LIMIT line events: only parts were recorded
    stopped: bool = False        # a run took longer than RUN_SECONDS
    picked_lines: int = 0
    open_calls: list = field(default_factory=list)
    script: str = ""             # SETUP and BODY, with the line numbers of the trace


def _run(sandbox, parts: dict, seconds: int) -> dict:
    sandbox.write_file(PARTS_PATH, json.dumps({**parts, "seconds": seconds}))
    sandbox.write_file(RUNNER_PATH, RUNNER)
    sandbox.exec(f"rm -f {OUTPUT_PATH}; PYTHONHASHSEED=0 python {RUNNER_PATH}", timeout=seconds + 60)
    return json.loads(sandbox.read_file(OUTPUT_PATH))


def count(sandbox, setup: str, body: str, body_line: int, picked: list[str], *, seconds: int = RUN_SECONDS) -> Trace:
    """Only the number of events, and which calls were open when the last exception was raised."""
    out = _run(sandbox, _parts(setup, body, body_line, picked, "count"), seconds)
    return Trace(**{k: out[k] for k in ("n_lines", "n_calls", "picked_lines", "open_calls", "error", "stopped")})


def _parts(setup: str, body: str, body_line: int, picked: list[str], mode: str, **more) -> dict:
    return {"setup": setup, "body": body, "body_line": body_line, "setup_calls": SETUP_CALLS, "mode": mode,
            "picked": picked, "keep": [], "limit": LINE_LIMIT, "tail": TAIL, "total": 0, **more}


def record(sandbox, setup: str, body: str, body_line: int, picked: list[str], *, limit: int = LINE_LIMIT,
           tail: int = TAIL, seconds: int = RUN_SECONDS) -> Trace:
    """Trace BODY. `picked`: files that retrieval chose; `body_line`: number of script lines before BODY."""
    first = count(sandbox, setup, body, body_line, picked, seconds=seconds)
    script = "\n".join([setup, body] if setup else [body]) + "\n"
    if first.stopped:
        first.script = script
        return first
    partial = first.n_lines > limit
    if first.picked_lines > limit:       # the picked files alone are too much: the open calls and the end must do
        picked = []
    out = _run(sandbox, _parts(setup, body, body_line, picked, "partial" if partial else "full", keep=first.open_calls,
                               limit=limit, tail=tail, total=first.n_lines), seconds)
    out.update(open_calls=first.open_calls, picked_lines=first.picked_lines)
    return Trace(**out, partial=partial, script=script)
