"""Which lines would the official patch edit, and were they in a prompt? Offline scoring only: reads gold patches.

Each hunk is split into groups of changed lines. A group with removed lines needs those lines, in a row. A pure
insertion needs the nearest non-blank line above it, or the line below if the insertion starts the file.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_FILE_RE = re.compile(r"^diff --git a/(\S+) b/(\S+)")
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@")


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
