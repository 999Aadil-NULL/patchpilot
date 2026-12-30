"""Which lines would the official patch edit, and were they in a prompt? Offline scoring only: reads gold patches.

Each hunk is split into groups of changed lines. A group with removed lines needs those lines, in a row. A pure
insertion needs the nearest non-blank line above it, or the line below if the insertion starts the file.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

_FILE_RE = re.compile(r"^diff --git a/(\S+) b/(\S+)")
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@")


@dataclass(frozen=True)
class Target:
    file_path: str
    lines: tuple[str, ...]     # consecutive lines of the original file; empty = nothing to find (new file)
    kind: str                  # "removed" | "insertion"


def _groups(path: str, body: list[tuple[str, str]]) -> list[Target]:
    out, i = [], 0
    while i < len(body):
        if body[i][0] == " ":
            i += 1
            continue
        j = i
        while j < len(body) and body[j][0] != " ":
            j += 1
        removed = tuple(t for op, t in body[i:j] if op == "-")
        if any(t.strip() for t in removed):
            out.append(Target(path, removed, "removed"))
        else:
            above = [t for op, t in body[:i] if op != "+" and t.strip()]
            below = [t for op, t in body[j:] if op != "+" and t.strip()]
            # git shows 3 lines of context, so `above` is empty only at the start of a file or below blank lines
            anchor = above[-1:] or below[:1]
            out.append(Target(path, tuple(anchor), "insertion"))
        i = j
    return out


def targets(patch: str) -> list[Target]:
    """Every place in the original code the patch edits."""
    out: list[Target] = []
    path: str = ""
    body: list[tuple[str, str]] = []

    def flush():
        if body:
            out.extend(_groups(path, body))
            body.clear()
    in_hunk = False
    for line in patch.splitlines():
        if m := _FILE_RE.match(line):
            flush()
            path, in_hunk = m.group(1), False
        elif _HUNK_RE.match(line):
            flush()
            in_hunk = True
        elif in_hunk and line.startswith("\\"):
            continue                                    # "\ No newline at end of file"
        elif in_hunk:
            body.append((line[:1] or " ", line[1:].rstrip()))
    flush()
    return out


def gold_files(patch: str) -> list[str]:
    return sorted({m.group(1) for ln in patch.splitlines() if (m := _FILE_RE.match(ln))})


def is_shown(t: Target, prompt: str) -> bool:
    """Trailing spaces are ignored; the file path must be in the prompt too."""
    if t.file_path not in prompt:
        return False
    if not t.lines:
        return True
    hay, n = [ln.rstrip() for ln in prompt.splitlines()], len(t.lines)
    want = [ln.rstrip() for ln in t.lines]
    return any(hay[i:i + n] == want for i in range(len(hay) - n + 1))


def missing(patch: str, prompt: str) -> list[Target]:
    return [t for t in targets(patch) if not is_shown(t, prompt)]


def _enclosing(tree: ast.Module, line: int, indent: int | None = None) -> tuple[str, int] | None:
    """(name, first line with decorators) of the innermost function around `line`. With `indent`, only a function
    whose body can hold a line with that indentation."""
    best = None
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno <= line <= n.end_lineno \
                and (indent is None or n.col_offset < indent) and (best is None or n.lineno > best.lineno):
            best = n
    return (best.name, min([best.lineno, *(d.lineno for d in best.decorator_list)])) if best else None


def gold_functions(patch: str, repo_dir: Path) -> set[tuple[str, str, int]]:
    """(file, function, first line) of every existing function the patch changes. `repo_dir` is at the base commit.
    New functions and changes outside of functions give nothing."""
    out: set[tuple[str, str, int]] = set()
    path, tree, src, old = "", None, [], 0
    for line in patch.splitlines():
        if m := _FILE_RE.match(line):
            path, tree, old = m.group(1), None, 0
            file = Path(repo_dir) / path
            if path.endswith(".py") and file.exists():
                text = file.read_text(encoding="utf-8", errors="replace")
                tree, src = ast.parse(text), text.splitlines()
        elif m := _HUNK_RE.match(line):
            old = int(m.group(1))
        elif tree is None or not old or line.startswith("\\"):
            continue
        elif line.startswith("-"):
            if line[1:].strip() and (f := _enclosing(tree, old)):
                out.add((path, *f))
            old += 1
        elif line.startswith("+"):
            if line[1:].strip():
                above = next((n for n in range(old - 1, 0, -1) if src[n - 1].strip()), 0)
                if f := _enclosing(tree, above, len(line[1:]) - len(line[1:].lstrip())):
                    out.add((path, *f))
        else:
            old += 1
    return out


def gold_edit_lines(patch: str, repo_dir: Path) -> dict[str, set[int]]:
    """{file: line numbers at the base commit that must be visible to make the gold edit}. Only existing .py files.

    Removed lines count, except blank ones. A group of added lines without a removed line needs the nearest non-blank line
    above it, or the one below if it starts the file."""
    out: dict[str, set[int]] = {}
    path, src, old = "", None, 0
    removed: list[int] = []
    added = False

    def flush() -> None:
        nonlocal removed, added
        if src is not None and (removed or added):
            need = {n for n in removed if src[n - 1].strip()}
            if not need and added:
                at = removed[0] if removed else old
                above = next((n for n in range(min(at - 1, len(src)), 0, -1) if src[n - 1].strip()), 0)
                need = {above or next((n for n in range(at, len(src) + 1) if src[n - 1].strip()), 1)}
            out.setdefault(path, set()).update(need)
        removed, added = [], False

    for line in patch.splitlines():
        if m := _FILE_RE.match(line):
            flush()
            path, src, old = m.group(1), None, 0
            file = Path(repo_dir) / path
            if path.endswith(".py") and file.exists():
                src = file.read_text(encoding="utf-8", errors="replace").split("\n")
        elif m := _HUNK_RE.match(line):
            flush()
            old = int(m.group(1))
        elif src is None or not old or line.startswith("\\"):
            continue
        elif line.startswith("-"):
            removed.append(old)
            old += 1
        elif line.startswith("+"):
            added = True
        else:
            flush()
            old += 1
    flush()
    return out
