"""Fill the prompt with code up to a budget (HARNESS_FILL). `0` keeps the old v1 prompt, which is seldom full.

v1:    v1's own order (whole small files, its best chunks, the explored ones), then the next best chunks of its first 5
       candidate files, up to RETRIEVAL_TOKENS.
merge: what `v1` shows, what retrieval v2 would show in RETRIEVAL_TOKENS, then the rest of both rankings in turn, up to
       twice RETRIEVAL_TOKENS. No line is shown twice.
"""
from __future__ import annotations

from itertools import chain, zip_longest
from pathlib import Path

from agent.localize import v2
from agent.localize.retrieve import MAX_FILES
from agent.schemas import CodeChunk

FULL_FILE_MAX_LINES = 500
CHUNK_CHARS = 12_000       # a longer chunk is cut, as in the old v1 prompt


def _read(repo_dir: Path, rel: str) -> str:
    try:
        return (Path(repo_dir) / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _cut(c: CodeChunk) -> CodeChunk:
    if len(c.code) <= CHUNK_CHARS:
        return c
    code = c.code[:CHUNK_CHARS].rsplit("\n", 1)[0]       # whole lines only: the coder copies them
    return c.model_copy(update={"code": code, "end_line": c.start_line + code.count("\n"),
                                "symbol": f"{c.symbol} (only its start)"})


def v1_order(files: list[str], chunks: list[CodeChunk], ranked: list[CodeChunk], repo_dir: Path,
             max_chars: int) -> list[CodeChunk]:
    """`chunks`: what v1 chose, in its order. `ranked`: every chunk of its candidate files, best first."""
    whole: list[CodeChunk] = []
    left = max_chars
    for f in files[:2]:
        src = _read(repo_dir, f)
        lines = src.splitlines()
        if lines and len(lines) <= FULL_FILE_MAX_LINES and len(src) < left // 2:
            whole.append(CodeChunk(file_path=f, symbol="<file>", kind="module", start_line=1, end_line=len(lines),
                                   code=src))
            left -= len(src)
    done = {c.file_path for c in whole}
    out, seen = [], set()
    for c in chunks + [r for r in ranked if r.file_path in files[:MAX_FILES]]:
        key = (c.file_path, c.start_line, c.symbol)
        if c.file_path not in done and key not in seen:
            seen.add(key)
            out.append(_cut(c))
    return whole + out


def _unseen(c: CodeChunk, shown: dict[str, set[int]]) -> list[CodeChunk]:
    """The parts of a chunk that are not in the prompt yet; the chunk itself if none of it is."""
    have = shown.get(c.file_path, set())
    lines = c.code.splitlines()
    numbers = [n for n in range(c.start_line, c.start_line + len(lines)) if n not in have]
    if len(numbers) == len(lines):
        return [c]
    return [c.model_copy(update={"start_line": a, "end_line": b,
                                 "code": "\n".join(lines[a - c.start_line:b - c.start_line + 1])})
            for a, b in v2._pieces([""] * (c.start_line - 1) + lines, numbers)]


def pack_new(chunks: list[CodeChunk], tokens: int) -> list[CodeChunk]:
    """Like `v2.pack`, but a line that is already in the prompt is not shown again."""
    left = tokens * v2.CHARS_PER_TOKEN
    shown: dict[str, set[int]] = {}
    out = []
    for c in chunks:
        for part in _unseen(c, shown):
            size = v2._size(part)
            if size <= left:
                out.append(part)
                left -= size
                shown.setdefault(part.file_path, set()).update(range(part.start_line, part.end_line + 1))
    return out


def fill_v1(files: list[str], chunks: list[CodeChunk], ranked: list[CodeChunk], repo_dir: Path,
            tokens: int) -> list[CodeChunk]:
    return v2.pack(v1_order(files, chunks, ranked, repo_dir, int(tokens * v2.CHARS_PER_TOKEN)), tokens)


def merge(files: list[str], chunks: list[CodeChunk], ranked: list[CodeChunk], ranked_v2: list[CodeChunk],
          repo_dir: Path, tokens: int) -> list[CodeChunk]:
    first = v1_order(files, chunks, ranked, repo_dir, int(tokens * v2.CHARS_PER_TOKEN))
    a, b = v2.pack(first, tokens), v2.pack(ranked_v2, tokens)
    rest = chain.from_iterable(zip_longest([c for c in first if c not in a], [c for c in ranked_v2 if c not in b]))
    return pack_new(a + b + [c for c in rest if c is not None], 2 * tokens)
