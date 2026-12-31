"""D4 patch in steps (HARNESS_PATCH=steps): what code does between the model calls. The loop is in agent/orchestrator.py.

resolve        the diagnosed file and symbol -> the code to change, or a reason why the diagnosis cannot be used
swap           the new version of a function -> the new text of its file, or a reason why the reply cannot be used
look_up        code for the names the model asked for, the overridden parent method, callers. No model call
readable_trail the value trail of agent/localize/walk.py without values that say nothing
"""
from __future__ import annotations

import ast
import difflib
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from agent.localize.repomap import is_test_path
from agent.localize.retrieve import find_symbol
from agent.localize.v2 import CHARS_PER_TOKEN, pack
from agent.localize.walk import TRAIL
from agent.schemas import CodeChunk, EditBlock

MAX_ROUNDS = 3
MAX_CALLS = 12                       # model calls of DIAGNOSE and WRITE for one issue
FUNCTION_CHARS = 5000 * CHARS_PER_TOKEN      # a longer function is changed with text edits
SHOWN_CHARS = 12_000 * CHARS_PER_TOKEN       # most code of the diagnosed place that WRITE sees
LOOKUP_TOKENS = 3000
PIECE_CHARS = 1500 * CHARS_PER_TOKEN         # one looked-up piece
MAX_NEED = 3
MAX_CALLERS = 3
COMMON_NAME = 20                     # a name called from more functions than this says nothing about who calls it
MAX_BASES = 12                       # base classes looked at for an overridden method
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)
NO_SYMBOL = {"", "module", "<module>", "none", "null", "n/a"}


class Problem(Exception):
    """Why a reply cannot be used, written for the model."""


@dataclass
class Target:
    """The place a diagnosis names. kind: function (swapped whole), or code that is changed with text edits: long_function,
    several (more than one definition with this name), class, module."""
    path: str
    symbol: str
    kind: str
    start: int                       # first line with decorators, 1-based
    end: int
    code: str                        # what WRITE sees

    @property
    def leaf(self) -> str:
        return self.symbol.rpartition(".")[2]


# ------------------------------------------------------------------ the diagnosed place
def first_line(node: ast.AST) -> int:
    return min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])


def definitions(tree: ast.AST, prefix: str = "") -> list[tuple[str, ast.AST]]:
    """(qualified name, node) of every function and class, at any depth."""
    out = []
    for child in ast.iter_child_nodes(tree):
        if isinstance(child, (*DEFS, ast.ClassDef)):
            name = prefix + child.name
            out += [(name, child), *definitions(child, name + ".")]
        else:
            out += definitions(child, prefix)
    return out


def _parse(source: str) -> ast.Module | None:
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return None


def _outline(source: str, tree: ast.AST, start: int, end: int, keep_classes: bool,
             limit: float = FUNCTION_CHARS) -> str:
    """Lines start..end, with the bodies of functions (and of classes) left out if the whole is too long."""
    lines = source.split("\n")
    text = "\n".join(lines[start - 1:end])
    if len(text) > limit:
        skip = DEFS if keep_classes else (*DEFS, ast.ClassDef)
        hidden: set[int] = set()
        for _, node in definitions(tree):
            if isinstance(node, skip) and start <= node.lineno <= end and node.body[0].lineno > node.lineno:
                hidden |= set(range(node.body[0].lineno, node.end_lineno + 1))
        out, gap = [], False
        for no in range(start, end + 1):
            if no not in hidden:
                out.append(lines[no - 1])
            elif not gap:
                out.append("        # [body not shown]")
            gap = no in hidden
        text = "\n".join(out)
    return text if len(text) <= SHOWN_CHARS else text[:SHOWN_CHARS].rsplit("\n", 1)[0] + "\n# [the rest is not shown]"


def _assigned(tree: ast.Module, name: str) -> str | None:
    """Where a constant is set: "" for module level, a class name, or None if nowhere or in several places."""
    places = [("", tree), *((q, n) for q, n in definitions(tree) if isinstance(n, ast.ClassDef))]
    found = [q for q, n in places for s in n.body if isinstance(s, (ast.Assign, ast.AnnAssign))
             and any(getattr(t, "id", "") == name for t in getattr(s, "targets", None) or [s.target])]
    return found[0] if len(set(found)) == 1 else None


def clean_path(path: str) -> str:
    return path.strip().strip("`'\"").replace("\\", "/").removeprefix("/testbed/").removeprefix("./")


def resolve(source: str, path: str, symbol: str) -> Target:
    """`source` is the text of `path` on the current code."""
    n_lines = source.count("\n") + 1
    symbol = re.sub(r"\(.*\)$", "", symbol.strip().strip("`'\"")).split("::")[-1].strip()
    tree = _parse(source) if path.endswith(".py") else None
    if symbol.lower() in NO_SYMBOL or tree is None:
        code = _outline(source, tree, 1, n_lines, False) if tree else source[:int(SHOWN_CHARS)]
        return Target(path, "", "module", 1, n_lines, code)
    defs = definitions(tree)
    parts = symbol.split(".")
    # models write django.db.models.Field.clean as well as Field.clean: leave out what comes before the class
    first = next((i for i, p in enumerate(parts) if p.lstrip("_")[:1].isupper()), len(parts) - 1)
    found: list[tuple[str, ast.AST]] = []
    for want in (symbol, ".".join(parts[first:])):
        found = found or [d for d in defs if d[0] == want] or [d for d in defs if d[0].endswith("." + want)]
    if not found and (place := _assigned(tree, parts[-1])) is not None:      # a constant or class attribute
        return resolve(source, path, place)
    if not found:
        names = [name for name, _ in defs]
        close = [n for n in names if n.rpartition(".")[2] == parts[-1]] + difflib.get_close_matches(symbol, names, 8, 0.5)
        raise Problem(f"`{symbol}` is not defined in {path}."
                      + (f" Similar names there: {', '.join(dict.fromkeys(close))}." if close else "")
                      + " Name a function, method or class that is, or use an empty symbol for module-level code.")
    names = list(dict.fromkeys(name for name, _ in found))
    if len(names) > 1:
        raise Problem(f"`{symbol}` can mean {', '.join(names[:8])} in {path}. Give the full name.")
    lines = source.split("\n")
    nodes = [node for _, node in found]
    start, end = min(map(first_line, nodes)), max(n.end_lineno for n in nodes)
    if isinstance(nodes[0], ast.ClassDef):
        return Target(path, names[0], "class", start, end, _outline(source, tree, start, end, True))
    if len(nodes) > 1:
        code = "\n\n".join("\n".join(lines[first_line(n) - 1:n.end_lineno]) for n in nodes)
        return Target(path, names[0], "several", start, end, code[:int(SHOWN_CHARS)])
    code = "\n".join(lines[start - 1:end])
    if len(code) > FUNCTION_CHARS:
        return Target(path, names[0], "long_function", start, end, code[:int(SHOWN_CHARS)])
    return Target(path, names[0], "function", start, end, code)


# ------------------------------------------------------------------ a whole new function
_BLOCK_RE = re.compile(r"^[ \t]*```[ \t]*(?:python|py|python3)?[ \t]*\n(.*?)^[ \t]*```", re.S | re.M | re.I)
_PLACEHOLDER_RE = re.compile(r"^\s*#.*(\.\.\.|…|\bunchanged\b|\brest of\b|\bexisting code\b|\bsame as (before|above)\b)", re.I)


def _indent(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]


def _dedent(code: str) -> str:
    """By the indentation of the first line. textwrap.dedent stops at text in strings that starts further left."""
    lines = code.strip("\n").split("\n")
    pad = _indent(lines[0])
    return "\n".join(ln[len(pad):] if ln.startswith(pad) else ln for ln in lines)


def _in_strings(node: ast.AST) -> set[int]:
    """Lines that start inside a string over several lines."""
    return {no for n in ast.walk(node) if isinstance(n, (ast.Constant, ast.JoinedStr))
            and (isinstance(n, ast.JoinedStr) or isinstance(n.value, (str, bytes)))
            for no in range(n.lineno + 1, n.end_lineno + 1)}


def _ellipses(node: ast.AST) -> int:
    return sum(isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and n.value.value is ... for n in ast.walk(node))


def new_function(reply: str, target: Target) -> str:
    """The function from a WRITE reply, indented as the current one and with its decorators."""
    again = f"Return the whole new version of `{target.leaf}` in one ```python block."
    has_def = re.compile(rf"^\s*(async\s+)?def\s+{re.escape(target.leaf)}\b", re.M)
    blocks = [b for b in _BLOCK_RE.findall(reply) if has_def.search(b)]
    if not blocks:
        raise Problem(f"There is no complete ```python block with `def {target.leaf}` in your reply. {again}")
    now = re.sub(r"\s", "", target.code)     # models show the current version too, or correct themselves: the last word counts
    code = _dedent(([b for b in blocks if re.sub(r"\s", "", b) != now] or blocks)[-1])
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as e:
        raise Problem(f"Your function does not compile: {e}. {again}") from None
    body = tree.body
    while len(body) == 1 and isinstance(body[0], ast.ClassDef):      # the method inside its class
        body = body[0].body
    nodes = [n for n in body if isinstance(n, DEFS) and n.name == target.leaf]
    if len(nodes) != 1 or len(body) > 1:
        raise Problem(f"The block must hold only `{target.leaf}`: put new imports and helper functions inside it. {again}")
    node, old = nodes[0], target.code.split("\n")
    old_node = ast.parse(_dedent(target.code)).body[0]
    lines = code.split("\n")
    hidden = [ln.strip() for ln in lines if _PLACEHOLDER_RE.match(ln) and ln.strip() not in target.code]
    if hidden or _ellipses(node) > _ellipses(old_node):
        raise Problem(f"Your function leaves code out ({hidden[0] if hidden else '...'}). Write every line of it, also the "
                      f"unchanged ones. {again}")
    was, pad, strings = _indent(lines[first_line(node) - 1]), _indent(old[0]), _in_strings(node)
    out = []
    for no in range(first_line(node), node.end_lineno + 1):
        line = lines[no - 1]
        moved = pad + line[len(was):] if line.startswith(was) else line
        if no in strings:                # text in a string need not be indented with the code: prefer the current line
            out.append(line if line in old and moved not in old else moved)
        else:
            out.append(moved if line.strip() else "")
    if not node.decorator_list:
        out = old[:old_node.lineno - 1] + out
    return "\n".join(out)


def remarks(reply: str) -> str:
    """What a WRITE reply says outside its code blocks."""
    return re.sub(r"\s*\n\s*\n\s*", "\n", re.sub(r"^[ \t]*```.*?(^[ \t]*```|\Z)", "", reply, flags=re.S | re.M)).strip()[:1200]


def swap(source: str, target: Target, reply: str) -> tuple[str, EditBlock]:
    """(new text of the file, the change as an edit block for the record)."""
    new = new_function(reply, target)
    if new == target.code or ast.dump(ast.parse(_dedent(new))) == ast.dump(ast.parse(_dedent(target.code))):
        raise Problem(f"Your version of `{target.leaf}` is the same as the current code. It must hold the "
                      "change that the diagnosis asks for.")
    lines = source.split("\n")
    lines[target.start - 1:target.end] = new.split("\n")
    return "\n".join(lines), EditBlock(file_path=target.path, search=target.code + "\n", replace=new + "\n")


def touches(target: Target, source: str, new_source: str) -> bool:
    """Do text edits change the diagnosed place? For module-level code any change of the file counts."""
    if source == new_source:
        return False
    if target.kind == "module":
        return True
    ops = difflib.SequenceMatcher(None, source.split("\n"), new_source.split("\n"), autojunk=False).get_opcodes()
    # a method added at the end of a class is an insertion just after its last line
    return any(tag != "equal" and i1 < target.end + 2 * (tag == "insert") and max(i2, i1 + 1) >= target.start
               for tag, i1, i2, _, _ in ops)


# ------------------------------------------------------------------ LOOK UP
def _grep(repo_dir: Path, pattern: str) -> list[tuple[str, int]]:
    """(file, line) of every match outside tests."""
    try:
        r = subprocess.run(["git", "grep", "-n", "-I", "-E", "-e", pattern, "--", "*.py"], cwd=repo_dir, capture_output=True,
                           text=True, errors="replace", timeout=30)
    except (subprocess.TimeoutExpired, OSError):
        return []
    hits = [ln.split(":", 2)[:2] for ln in r.stdout.splitlines()]
    return [(f, int(no)) for f, no in hits if not is_test_path(f)]


def _read(repo_dir: Path, path: str) -> str:
    try:
        return (Path(repo_dir) / path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _piece(path: str, symbol: str, kind: str, source: str, start: int, end: int) -> CodeChunk:
    code = "\n".join(source.split("\n")[start - 1:end])
    if len(code) > PIECE_CHARS:
        code = code[:int(PIECE_CHARS)].rsplit("\n", 1)[0]
        symbol, end = f"{symbol} (only its start)", start + code.count("\n")
    return CodeChunk(file_path=path, symbol=symbol, kind=kind, start_line=start, end_line=end, code=code)


def _constant(repo_dir: Path, name: str, files: list[str]) -> CodeChunk | None:
    """A module-level or class-level assignment."""
    hits = _grep(repo_dir, rf"^\s*{re.escape(name)}\s*(:[^=]+)?=[^=]")
    order = {f: i for i, f in enumerate(files)}
    for path, no in sorted(hits, key=lambda h: (order.get(h[0], len(files)), h))[:10]:
        source = _read(repo_dir, path)
        tree = _parse(source)
        bodies = [tree.body, *(n.body for _, n in definitions(tree) if isinstance(n, ast.ClassDef))] if tree else []
        for node in (n for b in bodies for n in b):
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.lineno == no:
                return _piece(path, name, "module", source, node.lineno, node.end_lineno)
    return None


def _needed(repo_dir: Path, repomap: dict, name: str, files: list[str]) -> list[CodeChunk]:
    name = re.sub(r"\(.*\)$", "", name.strip().strip("`'\"")).split("::")[-1].strip()
    if not name or not re.fullmatch(r"[\w.]+", name):
        return []
    parts = name.split(".")
    if len(parts) > 1:                   # a.module.name -> name; Class.method stays
        name = ".".join(parts[next((i for i, p in enumerate(parts) if p.lstrip("_")[:1].isupper()), len(parts) - 1):])
    if "." not in name:                  # a function or class of a module before a method that has the same name
        top = [f for f, _ in _grep(repo_dir, rf"^(async def|def|class) {re.escape(name)}\b")]
        top = [f for f in files if f in top] or list(dict.fromkeys(top))
        source = _read(repo_dir, top[0]) if top else ""
        tree = _parse(source) if top else None
        node = next((n for n in tree.body if getattr(n, "name", "") == name), None) if tree else None
        if node:
            if isinstance(node, ast.ClassDef):
                code = _outline(source, tree, first_line(node), node.end_lineno, True, PIECE_CHARS)
                return [CodeChunk(file_path=top[0], symbol=name, kind="class", start_line=first_line(node),
                                  end_line=node.end_lineno, code=code[:int(PIECE_CHARS)])]
            return [_piece(top[0], name, "function", source, first_line(node), node.end_lineno)]
        constant = _constant(repo_dir, name, files)
        if constant:
            return [constant]
    found = find_symbol(repo_dir, repomap, name, files)
    if found:
        return [_piece(c.file_path, c.symbol, c.kind, _read(repo_dir, c.file_path), c.start_line, c.end_line)
                for c in found[:1]]
    constant = _constant(repo_dir, name.rpartition(".")[2], files) if "." in name else None
    return [constant] if constant else []


def _class(repo_dir: Path, name: str, path: str) -> tuple[str, str, ast.ClassDef] | None:
    """The class `name` as seen from `path`: (file, source, node). None if that is not clear."""
    files = list(dict.fromkeys(f for f, _ in _grep(repo_dir, rf"^\s*class {re.escape(name)}\b")))
    if path in files:
        files = [path]
    elif len(files) > 1:
        tree = _parse(_read(repo_dir, path))
        modules = [n.module.replace(".", "/") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module
                   and any((a.asname or a.name) == name for a in n.names)] if tree else []
        files = ([f for f in files if any(f.removesuffix(".py").endswith(m) for m in modules)]
                 or [f for f in files if any(m + "/" in f for m in modules)])
    if len(files) != 1:
        return None
    source = _read(repo_dir, files[0])
    tree = _parse(source)
    node = next((n for _, n in definitions(tree) if isinstance(n, ast.ClassDef) and n.name == name), None) if tree else None
    return (files[0], source, node) if node else None


def parent_method(repo_dir: Path, target: Target) -> CodeChunk | None:
    """The method that `target` overrides, in the nearest base class that has it."""
    owner = target.symbol.rpartition(".")[0].rpartition(".")[2]
    at = _class(repo_dir, owner, target.path) if owner and target.kind not in ("class", "module") else None
    queue, seen = [at] if at else [], {owner}
    while queue and len(seen) <= MAX_BASES:
        path, _, node = queue.pop(0)
        for base in node.bases:
            name = base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")
            if not name or name in seen:
                continue
            seen.add(name)
            found = _class(repo_dir, name, path)
            if not found:
                continue
            method = next((n for n in found[2].body if isinstance(n, DEFS) and n.name == target.leaf), None)
            if method:
                return _piece(found[0], f"{name}.{target.leaf}", "method", found[1], first_line(method), method.end_lineno)
            queue.append(found)
    return None


def callers(repo_dir: Path, target: Target, files: list[str], ran: set[tuple[str, int]]) -> list[CodeChunk]:
    """Up to 3 functions that call something with the name of `target`. `ran`: (file, first line) of functions in the trace."""
    name = target.leaf
    if target.kind in ("class", "module") or name.startswith("__"):
        return []
    found: dict[tuple[str, str], tuple[tuple, CodeChunk]] = {}
    by_file: dict[str, list[int]] = {}
    for f, no in _grep(repo_dir, rf"\b{re.escape(name)}\("):
        by_file.setdefault(f, []).append(no)
    order = {f: i for i, f in enumerate(files)}
    for path, numbers in by_file.items():
        source = _read(repo_dir, path)
        tree = _parse(source)
        defs = [(q, n) for q, n in definitions(tree) if isinstance(n, DEFS)] if tree else []
        called = {n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call)
                  and getattr(n.func, "attr", getattr(n.func, "id", "")) == name} if tree else set()
        for no in numbers:
            around = [(n.end_lineno - n.lineno, q, n) for q, n in defs if n.lineno <= no <= n.end_lineno]
            if not around or not any(abs(c - no) <= 3 for c in called):
                continue
            _, q, node = min(around, key=lambda x: x[0])
            if q.rpartition(".")[2] == name or (path, q) in found:       # itself, or another class's method of this name
                continue
            if "." in target.symbol and path != target.path and path not in order and (path, first_line(node)) not in ran:
                continue                 # a method is called by many names: elsewhere it is mostly another one
            start = first_line(node)
            has_run = (path, start) in ran or (path, node.lineno) in ran
            rank = (not has_run, path != target.path, order.get(path, len(files)), path, start)
            found[path, q] = (rank, _piece(path, q, "function", source, start, node.end_lineno))
        if len(found) > COMMON_NAME:
            return []
    return [c for _, c in sorted(found.values(), key=lambda x: x[0])[:MAX_CALLERS]]


def look_up(repo_dir: Path, repomap: dict, target: Target, need: list[str], files: list[str],
            ran: set[tuple[str, int]] = frozenset()) -> tuple[list[CodeChunk], list[str]]:
    """(code to show to WRITE, names that were not found)."""
    pieces, missing = [], []
    for name in [n for n in need if n.strip("`() ").rpartition(".")[2] != target.leaf or not target.leaf][:MAX_NEED]:
        got = _needed(repo_dir, repomap, name, files)
        pieces += got
        if not got:
            missing.append(name)
    parent = parent_method(repo_dir, target)
    pieces += [parent] if parent else []
    pieces += callers(repo_dir, target, files, ran)
    shown, out = [(target.path, target.code)], []
    for c in pieces:
        if not any(c.file_path == path and c.code in code for path, code in shown):
            shown.append((c.file_path, c.code))
            out.append(c)
    return pack(out, LOOKUP_TOKENS), missing


# ------------------------------------------------------------------ value trail
def readable_trail(steps: list[tuple[str, str]], name: str, end: str) -> str:
    """`steps`: (value, function), oldest first. "" if they say nothing."""
    good = [(v, f) for v, f in steps if f != "__hash__" and not re.search(r"\b(at )?0x[0-9a-f]{6,}", v)]
    if all(v == "None" for v, _ in good):
        return ""
    shown = [f"{v} ({f})" for v, f in good]
    if len(shown) > TRAIL - 1:
        shown = shown[:3] + ["..."] + shown[-(TRAIL - 5):]
    return f"{name}: " + " -> ".join([*shown, f"fails in {end}"])


# ------------------------------------------------------------------ no plan
_NAME_RE = re.compile(r"[A-Za-z_][\w.]*(?:\.py)?")


def names_in_issue(text: str, limit: int = 15) -> list[str]:
    """Words of the issue that look like code: dotted, with an underscore, or in CamelCase. Title and code first."""
    title, _, rest = text.partition("\n")
    code = " ".join(re.findall(r"`+([^`]+)`+", rest))
    out = []
    for word in _NAME_RE.findall(f"{title}\n{code}\n{rest}"):
        word = word.strip(".")
        if len(word) > 3 and re.search(r"\w\.\w|_|[a-z][A-Z]", word) and word not in out:
            out.append(word)
    return out[:limit]
