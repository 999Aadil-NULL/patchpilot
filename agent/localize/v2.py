"""D1: retrieval v2 (HARNESS_RETRIEVAL=v2). No model call; the query is the issue text alone.

1. Every non-blank line of every non-test .py file is in a chunk (`chunk_file`).
2. BM25 over whole chunks: path, symbol and body.
3. The best BM25 chunks are embedded in overlapping windows; a chunk scores as its best window.
4. Both rankings are merged with reciprocal rank fusion.
5. Code named in a traceback of the issue goes first.
6. Whole chunks fill a fixed token budget, best first (`pack`). One chunk may take a third of it at most.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from agent import config
from agent.localize import ast_index
from agent.localize.repomap import _read, iter_source_files, parse_symbols
from agent.localize.retrieve import _chunks_text, mentioned_files, tokenize
from agent.schemas import CodeChunk, ContextBundle, Issue

CHARS_PER_TOKEN = 3.5
PIECE_LINES = 60          # leftover lines (constants, class attributes) are cut into pieces of about this size
WINDOW_CHARS = 1000
WINDOW_STEP = 750
BM25_K1, BM25_B = 2.0, 0.9
SYMBOL_WEIGHT = 3         # a word in the path or symbol name counts this many times
TITLE_WEIGHT = 3          # so does a word in the first line of the issue
EMBED_TOP = 200
RRF_K = 60
ISSUE_CHARS = 6000
TRACE_FRAMES = 3          # innermost frames of a traceback that go first
MAX_SHARE = 1 / 3         # a chunk that needs more of the budget than this is left out, unless a traceback names it


# ------------------------------------------------------------------ 1. chunks
def _pieces(lines: list[str], numbers: list[int]) -> list[tuple[int, int]]:
    """Contiguous runs of `numbers` as (first, last), without blank edges, long runs cut at blank lines."""
    runs: list[list[int]] = []
    for n in numbers:
        if runs and n == runs[-1][-1] + 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    out = []
    for run in runs:
        while run:
            part = run[:PIECE_LINES]
            if len(run) > PIECE_LINES:
                blank = [i for i, n in enumerate(part) if not lines[n - 1].strip() and i >= PIECE_LINES // 2]
                part = part[:blank[-1] + 1] if blank else part
            run = run[len(part):]
            filled = [n for n in part if lines[n - 1].strip()]
            if filled:
                out.append((filled[0], filled[-1]))
    return out


def chunk_source(rel: str, src: bytes) -> list[CodeChunk]:
    lines = src.decode("utf-8", errors="replace").splitlines()
    try:
        symbols = parse_symbols(src)
    except Exception:
        symbols = []

    def chunk(symbol: str, kind: str, a: int, b: int) -> CodeChunk:
        return CodeChunk(file_path=rel, symbol=symbol, kind=kind, start_line=a, end_line=b,
                         code="\n".join(lines[a - 1:b]))

    out: list[CodeChunk] = []
    taken: set[int] = set()
    classes = [s for s in symbols if s["kind"] == "class"]
    for s in symbols:
        if s["kind"] != "class":
            name = f"{s['parent']}.{s['name']}" if s["parent"] else s["name"]
            out.append(chunk(name, s["kind"], s["start_line"], s["end_line"]))
            taken.update(range(s["start_line"], s["end_line"] + 1))
    for c in classes:
        rest = [n for n in range(c["start_line"], c["end_line"] + 1) if n not in taken]
        out += [chunk(c["name"], "class", a, b) for a, b in _pieces(lines, rest)]
        taken.update(rest)
    rest = [n for n in range(1, len(lines) + 1) if n not in taken]
    out += [chunk("<module>", "module", a, b) for a, b in _pieces(lines, rest)]
    return sorted(out, key=lambda c: c.start_line)


def chunk_repo(repo_dir: Path) -> list[CodeChunk]:
    out = []
    for rel in iter_source_files(repo_dir):
        src = _read(repo_dir, rel)
        if src:
            out += chunk_source(rel, src)
    return out


# ------------------------------------------------------------------ 2. BM25 over whole chunks
class BM25:
    def __init__(self, docs: list[list[str]]):
        self.n = len(docs)
        self.length = np.array([len(d) or 1 for d in docs], dtype=np.float32)
        posts: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for i, d in enumerate(docs):
            for t, c in Counter(d).items():
                posts[t].append((i, c))
        self.posts = posts

    def scores(self, query: Counter) -> np.ndarray:
        out = np.zeros(self.n, dtype=np.float32)
        norm = BM25_K1 * (1 - BM25_B + BM25_B * self.length / self.length.mean())
        for term, weight in query.items():
            p = self.posts.get(term)
            if not p:
                continue
            idx, tf = np.array(p).T
            idf = math.log(1 + (self.n - len(p) + 0.5) / (len(p) + 0.5))
            out[idx] += weight * idf * tf * (BM25_K1 + 1) / (tf + norm[idx])
        return out


def _doc(c: CodeChunk) -> list[str]:
    head = tokenize(c.file_path.removesuffix(".py").replace("/", " ")) + tokenize(c.symbol)
    return head * SYMBOL_WEIGHT + tokenize(c.code)


def query_terms(issue_text: str) -> Counter:
    """Every word of the issue once, since a log that repeats a word must not drown the rest. Title words weigh more."""
    out = Counter(set(tokenize(issue_text[:ISSUE_CHARS])))
    out.update({t: TITLE_WEIGHT - 1 for t in set(tokenize(issue_text.split("\n", 1)[0]))})
    return out


# ------------------------------------------------------------------ 3. embeddings
def windows(c: CodeChunk) -> list[str]:
    head = f"{c.file_path} :: {c.symbol}\n"
    starts = range(0, max(1, len(c.code) - WINDOW_CHARS + WINDOW_STEP), WINDOW_STEP)
    return [head + c.code[s:s + WINDOW_CHARS] for s in starts]


def _embed(texts: list[str]) -> np.ndarray:
    """Vectors of `texts`, normalised, each cached on disk by its content."""
    model = ast_index._embedder()
    folder = ast_index.EMB_CACHE / "v2" / ast_index._model_name.replace("/", "__")
    paths = [folder / h[:2] / f"{h}.npy" for h in (hashlib.sha256(t.encode()).hexdigest() for t in texts)]
    vecs = {i: np.load(p) for i, p in enumerate(paths) if p.exists()}
    missing = sorted((i for i in range(len(texts)) if i not in vecs), key=lambda i: len(texts[i]))
    for i, v in zip(missing, model.embed([texts[i] for i in missing], batch_size=ast_index.EMBED_BATCH)):
        vecs[i] = np.asarray(v, dtype=np.float32)
        paths[i].parent.mkdir(parents=True, exist_ok=True)
        np.save(paths[i], vecs[i])
    out = np.stack([vecs[i] for i in range(len(texts))])
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def embed_scores(chunks: list[CodeChunk], query: str) -> np.ndarray:
    """Best window per chunk."""
    texts, owner = [], []
    for i, c in enumerate(chunks):
        for w in windows(c):
            texts.append(w)
            owner.append(i)
    sims = _embed(texts) @ _embed([query[:2 * WINDOW_CHARS]])[0]
    out = np.full(len(chunks), -1.0, dtype=np.float32)
    np.maximum.at(out, np.array(owner), sims)
    return out


# ------------------------------------------------------------------ 5. tracebacks
_FRAME = re.compile(r'File "([^"\n]+\.py)", line (\d+)(?:, in ([\w<>]+))?')


def named_in_traceback(issue_text: str, chunks: list[CodeChunk]) -> list[int]:
    """Chunks of the innermost traceback frames that lie in the repo, innermost first. The function name decides, since
    the line numbers come from the reporter's version; the line number is used where there is no function."""
    by_file: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(chunks):
        by_file[c.file_path].append(i)
    files = list(by_file)
    out: list[int] = []
    for path, line, func in reversed(_FRAME.findall(issue_text)):
        for f in mentioned_files(f'File "{path}", line 1', files):
            near = sorted((abs(chunks[i].start_line - int(line)), i) for i in by_file[f]
                          if chunks[i].symbol.split(".")[-1] == func)
            if not near and func in ("", "<module>"):
                near = [(0, i) for i in by_file[f] if chunks[i].start_line <= int(line) <= chunks[i].end_line]
            if near and near[0][1] not in out:
                out.append(near[0][1])
    return out[:TRACE_FRAMES]


# ------------------------------------------------------------------ 4. and 6. merge and pack
@dataclass
class Ranking:
    chunks: list[CodeChunk]      # best first
    n_chunks: int = 0
    traced: int = 0              # how many of the first chunks come from a traceback


def rank(issue_text: str, repo_dir: Path) -> Ranking:
    chunks = chunk_repo(Path(repo_dir))
    if not chunks:
        return Ranking([])
    bm = BM25([_doc(c) for c in chunks]).scores(query_terms(issue_text))
    top = np.argsort(-bm, kind="stable")[:EMBED_TOP]
    emb = embed_scores([chunks[i] for i in top], issue_text)
    fused = {int(i): 1 / (RRF_K + r) for r, i in enumerate(top, 1)}
    for r, j in enumerate(np.argsort(-emb, kind="stable"), 1):
        fused[int(top[j])] += 1 / (RRF_K + r)
    first = named_in_traceback(issue_text, chunks)
    limit = config.RETRIEVAL_TOKENS * CHARS_PER_TOKEN * MAX_SHARE
    order = first + sorted((i for i in fused if i not in first and _size(chunks[i]) <= limit), key=lambda i: -fused[i])
    return Ranking([chunks[i].model_copy(update={"score": round(fused.get(i, 1.0), 5)}) for i in order],
                   len(chunks), len(first))


def _size(c: CodeChunk) -> int:
    """Characters of a chunk in the prompt, with its header."""
    return len(_chunks_text([c], max_chars=10**9)) + 2


def pack(chunks: list[CodeChunk], tokens: int) -> list[CodeChunk]:
    """The chunks that fit into the budget, best first. One that does not fit is skipped, never cut."""
    left = tokens * CHARS_PER_TOKEN
    out = []
    for c in chunks:
        size = _size(c)
        if size <= left:
            out.append(c)
            left -= size
    return out


def localize(issue: Issue, repo_dir: Path) -> ContextBundle:
    chosen = pack(rank(issue.problem_statement, repo_dir).chunks, config.RETRIEVAL_TOKENS)
    return ContextBundle(candidate_files=list(dict.fromkeys(c.file_path for c in chosen)), chunks=chosen)
