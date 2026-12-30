"""D2b: extra material for writing a reproduction, found by code in the host copy of the repo. No model calls.

issue_code     the code blocks of the issue
existing_test  one short existing test that uses something retrieval picked
crash_help     signature, docstring and one real use of the repo function or class called on the line that crashed
"""
from __future__ import annotations

import ast
import builtins
import re
import subprocess
import textwrap
from collections import Counter
from pathlib import Path

from agent.localize.repomap import is_test_path
from agent.schemas import CodeChunk

ISSUE_CODE_CHARS = 3000
TEST_LINES = (3, 30)          # shortest and longest test shown
TEST_FILES = 12               # test files looked at per symbol
SYMBOLS = 10                  # retrieved symbols tried
HELP_CHARS = 1300             # about 400 tokens of code
MIN_NAME = 4
_FRAME_RE = re.compile(r'^\s+File "([^"]+)", line (\d+)(?:, in (.+))?$')
_BUILTINS = set(dir(builtins))


def _grep(repo_dir: Path, *args: str) -> list[str]:
    try:
        r = subprocess.run(["git", "grep", *args, "--", "*.py"], cwd=repo_dir, capture_output=True, text=True,
                           errors="replace", timeout=30)
    except (subprocess.TimeoutExpired, OSError):
        return []
    return r.stdout.splitlines()


def _parse(repo_dir: Path, path: str) -> tuple[ast.Module | None, list[str]]:
    try:
        src = (repo_dir / path).read_text(encoding="utf-8", errors="replace")
        return ast.parse(src), src.splitlines()
    except (OSError, SyntaxError, ValueError, RecursionError):
        return None, []


def _source(lines: list[str], node: ast.stmt) -> str:
    first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
    return textwrap.dedent("\n".join(lines[first - 1:node.end_lineno]))


# ------------------------------------------------------------------ the issue
def issue_code(text: str) -> str:
    """Fenced blocks, or the doctest lines if there are none."""
    text = text.replace("\r\n", "\n")
    blocks = [b.strip("\n") for b in re.findall(r"^[ \t]*```[^\n]*\n(.*?)^[ \t]*```", text, re.S | re.M) if b.strip()]
    if not blocks:
        doctest = [ln.strip() for ln in text.splitlines() if ln.lstrip().startswith((">>> ", "... ", "In ["))]
        blocks = ["\n".join(doctest)] if doctest else []
    return "\n\n".join(blocks)[:ISSUE_CODE_CHARS]


# ------------------------------------------------------------------ an existing test
def _closeness(test_path: str, source_path: str) -> int:
    """How many names of the source path occur in the test path: tests/forms_tests/... for django/forms/..."""
    words = set(re.split(r"[/_.]", test_path))
    return sum(w in words or w.rstrip("s") in words for w in re.split(r"[/_.]", source_path.removesuffix(".py")) if w)


def _names_in(node: ast.AST) -> set[str]:
    return ({n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
            | {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)})


def _imports_for(tree: ast.Module, used: set[str]) -> list[str]:
    """The module's own import lines, cut down to the names in `used`."""
    out = []
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            n.names = [a for a in n.names if (a.asname or a.name).split(".")[0] in used]
            if n.names:
                out.append(ast.unparse(n))
    return out


def _test_using(repo_dir: Path, name: str, source_path: str) -> str:
    files = [f for f in _grep(repo_dir, "-l", "-w", "-F", "-e", name) if is_test_path(f)]
    files.sort(key=lambda f: (-_closeness(f, source_path), len(f), f))
    for path in files[:TEST_FILES]:
        tree, lines = _parse(repo_dir, path)
        if tree is None:
            continue
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                n = node.end_lineno - node.lineno + 1
                if TEST_LINES[0] <= n <= TEST_LINES[1] and name in _names_in(node) and "XFAIL" not in _names_in(node):
                    found.append((n, node.lineno, node))
        if found:
            node = min(found, key=lambda f: f[:2])[2]
            code = _source(lines, node)
            return "\n".join([f"# from {path}", *_imports_for(tree, _names_in(node)), "", code])
    return ""


def existing_test(repo_dir: Path, chunks: list[CodeChunk]) -> str:
    """The first retrieved symbol that a short test uses wins. A method with a very common name counts by its class."""
    seen: set[str] = set()
    for c in [c for c in chunks if c.kind != "module"][:SYMBOLS]:
        owner, _, leaf = c.symbol.rpartition(".")
        names = [leaf] if len(leaf) >= MIN_NAME and not leaf.startswith("_") else []
        for name in names + ([owner.split(".")[-1]] if owner else []):
            if name in seen:
                continue
            seen.add(name)
            if test := _test_using(repo_dir, name, c.file_path):
                return test
    return ""


# ------------------------------------------------------------------ help after a crash
def _definition(repo_dir: Path, path: str, name: str, line: int = 0) -> tuple[str, ast.stmt, list[str]] | None:
    tree, lines = _parse(repo_dir, path)
    if tree is None:
        return None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == name \
                and (not line or node.lineno <= line <= node.end_lineno):
            return path, node, lines
    return None


def _find(repo_dir: Path, name: str, imports: dict[str, str], candidates: list[str]):
    """The one definition of `name`: where BODY imports it from, else in a retrieved file, else the only one."""
    def defined_in(n: str) -> list[str]:
        hits = _grep(repo_dir, "-E", "-e", rf"^\s*(def|class) {re.escape(n)}\b")
        return [f for f in (h.split(":", 1)[0] for h in hits) if not is_test_path(f)]

    files = defined_in(name)
    if not files:   # `pprint = pretty_print` at module level
        alias = {h.rsplit("=", 1)[-1].strip()
                 for h in _grep(repo_dir, "-h", "-E", "-e", rf"^{re.escape(name)} = [A-Za-z_]+$")}
        if len(alias) != 1:
            return None
        name = alias.pop()
        files = defined_in(name)
    module = imports.get(name, "").replace(".", "/")
    for wanted in ([f for f in files if module and f.removesuffix(".py").removesuffix("/__init__").endswith(module)],
                   [f for f in files if module and f.startswith(module + "/")],
                   [f for f in files if f in candidates], files):
        if len(wanted) == 1:
            return _definition(repo_dir, wanted[0], name)
    return None


def _signature(node: ast.stmt, lines: list[str]) -> str:
    end = max(node.lineno, node.body[0].lineno - 1)
    return textwrap.dedent("\n".join(lines[node.lineno - 1:end][:6])).rstrip()


def _describe(repo_dir: Path, path: str, node: ast.stmt, lines: list[str]) -> str:
    out = [f"# {path}:{node.lineno}", _signature(node, lines)]
    doc = ast.get_docstring(node) or ""
    if isinstance(node, ast.ClassDef):
        init = next((n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == "__init__"), None)
        if init:
            out.append(textwrap.indent(_signature(init, lines), "    "))
    if doc:
        out.append(textwrap.indent('"""' + "\n".join([d for d in doc.splitlines() if d.strip()][:3]) + '"""', "    "))
    defining = {h.split(":", 1)[0] for h in _grep(repo_dir, "-E", "-e", rf"^\s*def {re.escape(node.name)}\b")} - {path}
    uses = []
    for hit in _grep(repo_dir, "-n", "-E", "-e", rf"\b{re.escape(node.name)}\("):
        file, no, text = hit.split(":", 2)
        if not re.match(r"\s*(def|class|#|>>>|\.\.\.)", text) and file not in defining and not re.search(r"[\"'`]", text.split(node.name)[0]):
            uses.append((not is_test_path(file), -_closeness(file, path), abs(len(text) - 60), file, int(no)))
    if uses:
        _, _, _, file, no = min(uses)
        src = (repo_dir / file).read_text(encoding="utf-8", errors="replace").splitlines()
        use = [src[no - 1]]
        before = src[no - 2] if no > 1 else ""
        while sum(ln.count("(") - ln.count(")") for ln in use) > 0 and len(use) < 6 and no - 1 + len(use) < len(src):
            use.append(src[no - 1 + len(use)])
        if before.strip().startswith(("with ", "for ", "if ")):
            use.insert(0, before)
        out += [f"# used in {file}:{no}", textwrap.dedent("\n".join(use))]
    return "\n".join(out)[:HELP_CHARS]


def _calls_on(body: ast.Module, line: int) -> list[str]:
    """Names called by the innermost statement that covers `line`, outermost first."""
    stmts = [n for n in ast.walk(body) if isinstance(n, ast.stmt) and n.lineno <= line <= n.end_lineno]
    if not stmts:
        return []
    stmt = min(stmts, key=lambda n: (n.end_lineno - n.lineno, -n.lineno))
    if isinstance(stmt, (ast.FunctionDef, ast.ClassDef)):
        return []
    calls = [n.func for n in ast.walk(stmt) if isinstance(n, ast.Call)
             and not isinstance(getattr(n.func, "value", None), ast.Constant)]
    names = [f.attr if isinstance(f, ast.Attribute) else f.id for f in calls if isinstance(f, (ast.Attribute, ast.Name))]
    return [n for n in dict.fromkeys(names) if n not in _BUILTINS]


def failing_line(stderr: str, script: str) -> tuple[int, str]:
    """(number, text) of the last line of the script in the last traceback; (0, "") if there is none."""
    tail = stderr.rsplit("Traceback (most recent call last):", 1)[-1]
    nos = [int(m.group(2)) for m in map(_FRAME_RE.match, tail.splitlines()) if m and m.group(1).endswith("repro_issue.py")]
    lines = script.splitlines()
    return (nos[-1], lines[nos[-1] - 1].strip()) if nos and nos[-1] <= len(lines) else (0, "")


def _import_line(repo_dir: Path, name: str) -> str:
    """How the repo itself imports `name`: its most common import line, cut down to that name. If it never does, the
    only module that defines it."""
    found: Counter[str] = Counter()
    for hit in _grep(repo_dir, "-h", "-E", "-e", rf"^\s*(from [A-Za-z_][A-Za-z0-9_.]* )?import .*\b{re.escape(name)}\b"):
        m = re.match(r"\s*(?:from (\S+) )?import \(?(.*)", hit.split("#")[0])
        if m and name in [n.strip(" )") for n in m.group(2).split(",")]:
            found[f"from {m.group(1)} import {name}" if m.group(1) else f"import {name}"] += 1
    if found:
        return found.most_common(1)[0][0]
    where = {h.split(":", 1)[0] for h in _grep(repo_dir, "-E", "-e", rf"^(class|def) {re.escape(name)}\b")}
    where = {f for f in where if not is_test_path(f)}
    if len(where) != 1:
        return ""
    return f"from {where.pop().removesuffix('.py').removesuffix('/__init__').replace('/', '.')} import {name}"


def crash_help(repo_dir: Path, script: str, stderr: str, candidates: list[str]) -> str:
    """What the failing line called, or how to import a name that was not found; "" if that is not clear."""
    repo_dir = Path(repo_dir)
    missing = re.search(r"^(?:ImportError: cannot import name|NameError: name) '(\w+)'", stderr, re.M)
    if missing:
        line = _import_line(repo_dir, missing.group(1))
        return "" if not line or line in script else f"# the repository imports it like this\n{line}"
    line, _ = failing_line(stderr, script)
    try:
        tree = ast.parse(script)
    except SyntaxError:
        return ""
    names = _calls_on(tree, line) if line else []
    own = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    imports = {(a.asname or a.name): n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module
               for a in n.names}

    # the traceback knows best: the frame right after the script's own line is what that line called
    tail = stderr.rsplit("Traceback (most recent call last):", 1)[-1]
    frames = [m.groups() for m in map(_FRAME_RE.match, tail.splitlines()) if m]
    last = max((i for i, f in enumerate(frames) if f[0].endswith("repro_issue.py")), default=None)
    if last is not None and last + 1 < len(frames) and frames[last + 1][0].startswith("/testbed/"):
        file, no, func = frames[last + 1]
        file = file.removeprefix("/testbed/")
        if func in names and (d := _definition(repo_dir, file, func, int(no))):
            return _describe(repo_dir, *d)
        if func in ("__init__", "__new__"):
            for name in names:
                if d := _definition(repo_dir, file, name, int(no)):
                    return _describe(repo_dir, *d)
    for name in names:
        if name not in own and (d := _find(repo_dir, name, imports, candidates)):
            return _describe(repo_dir, *d)
    return ""
