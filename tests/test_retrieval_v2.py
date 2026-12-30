"""D1: retrieval v2 and its scoring. The embedding model is replaced; everything else is real."""
from pathlib import Path

import numpy as np
import pydantic
import pytest

from agent import config, prompts
from agent.localize import v2
from agent.localize.repomap import iter_source_files
from agent.schemas import CodeChunk, Issue, Plan
from scripts.gold_lines import gold_edit_lines

SRC = '''"""Doc."""
import os

LIMIT = 5


@decorated
def first(a):
    return a + LIMIT


class Box:
    """Holds."""
    size = 1

    def open_box(self):
        return self.size

    colour = "red"
    shape = "round"

    def shutLid(self):
        raise ValueError("lid is stuck")


first.short = True
'''


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "lib" / "tests").mkdir(parents=True)
    (tmp_path / "lib" / "box.py").write_text(SRC)
    (tmp_path / "lib" / "other.py").write_text("def unrelated():\n    return 'nothing'\n")
    (tmp_path / "lib" / "tests" / "test_box.py").write_text("def test_lid():\n    assert 'lid is stuck'\n")
    return tmp_path


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    """Vector = counts of a few words."""
    words = ("lid", "stuck", "red", "return", "limit")
    monkeypatch.setattr(v2, "_embed", lambda texts: np.array(
        [[t.lower().count(w) + 0.01 for w in words] for t in texts], dtype=np.float32))


def uncovered(root: Path) -> list[tuple[str, int]]:
    seen = {}
    for c in v2.chunk_repo(root):
        seen.setdefault(c.file_path, set()).update(range(c.start_line, c.end_line + 1))
    return [(f, n) for f in iter_source_files(root)
            for n, line in enumerate((root / f).read_text(encoding="utf-8").splitlines(), 1)
            if line.strip() and n not in seen.get(f, set())]


def test_every_line_is_in_a_chunk(repo):
    assert uncovered(repo) == []
    kinds = [(c.symbol, c.kind, c.start_line, c.end_line) for c in v2.chunk_source("lib/box.py", SRC.encode())]
    assert kinds == [("<module>", "module", 1, 4), ("first", "function", 7, 9), ("Box", "class", 12, 14),
                     ("Box.open_box", "method", 16, 17), ("Box", "class", 19, 20), ("Box.shutLid", "method", 22, 23),
                     ("<module>", "module", 26, 26)]


def test_every_line_of_a_real_package_is_in_a_chunk():
    package = Path(pydantic.__file__).parent
    assert len(iter_source_files(package)) > 50 and uncovered(package) == []


def test_long_leftovers_are_cut_at_blank_lines_and_broken_files_are_kept():
    src = "\n".join(f"A{i} = {i}" + ("\n" if i % 10 == 9 else "") for i in range(200))
    got = v2.chunk_source("a.py", src.encode())
    assert len(got) > 2 and all(c.end_line - c.start_line < v2.PIECE_LINES for c in got)
    assert all(c.code.splitlines()[-1].endswith("9") for c in got)
    assert v2.chunk_source("a.py", b"def broken(:\n  x = \n")


def test_a_word_in_the_body_finds_the_function(repo):
    r = v2.rank("Closing raises ValueError: lid is stuck", repo)
    assert r.chunks[0].symbol == "Box.shutLid" and r.traced == 0
    assert all("test" not in c.file_path for c in r.chunks)


def test_long_chunks_score_by_their_best_window():
    chunk = CodeChunk(file_path="a.py", symbol="f", kind="function", start_line=1, end_line=9,
                      code="x" * 5000 + "lid stuck" + "x" * 300)
    w = v2.windows(chunk)
    assert all(len(t) <= v2.WINDOW_CHARS + 20 for t in w) and "".join(w).count("lid stuck") >= 1
    assert "".join(t.split("\n", 1)[1][:v2.WINDOW_STEP] for t in w).startswith("x" * 5000)
    plain = chunk.model_copy(update={"code": "x" * 5300})
    a, b = v2.embed_scores([chunk, plain], "lid stuck")
    assert a > b


def test_traceback_functions_go_first_innermost_first(repo):
    text = ('Traceback (most recent call last):\n  File "/usr/lib/python3/site-packages/lib/box.py", line 900, in first\n'
            '  File "/usr/lib/python3/site-packages/lib/box.py", line 950, in open_box\nKeyError: 1')
    r = v2.rank(text + "\nlid is stuck lid is stuck", repo)
    assert [c.symbol for c in r.chunks[:2]] == ["Box.open_box", "first"] and r.traced == 2
    assert len({(c.file_path, c.start_line) for c in r.chunks}) == len(r.chunks)


def test_a_huge_chunk_is_left_out_unless_a_traceback_names_it(tmp_path, monkeypatch):
    monkeypatch.setattr(v2, "embed_scores", lambda chunks, query: np.zeros(len(chunks)))
    (tmp_path / "big.py").write_text("def huge():\n" + "    lid = 'stuck'\n" * 500 + "\n\ndef small():\n    lid = 1\n")
    names = lambda text: [c.symbol for c in v2.rank(text, tmp_path).chunks]  # noqa: E731
    assert names("lid is stuck") == ["small"]
    assert names('lid is stuck\nFile "/x/big.py", line 3, in huge') == ["huge", "small"]


def test_pack_skips_what_does_not_fit_and_never_cuts():
    def c(name, n):
        return CodeChunk(file_path="a.py", symbol=name, kind="function", start_line=1, end_line=1, code="x" * n)
    got = v2.pack([c("a", 100), c("big", 5000), c("b", 100)], 200)
    assert [x.symbol for x in got] == ["a", "b"] and len(got[0].code) == 100
    assert len(v2._chunks_text(got, max_chars=10**9)) <= 200 * v2.CHARS_PER_TOKEN


# ------------------------------------------------------------------ scoring
PATCH = '''diff --git a/lib/box.py b/lib/box.py
--- a/lib/box.py
+++ b/lib/box.py
@@ -7,3 +7,3 @@
 @decorated
 def first(a):
-    return a + LIMIT
+    return a
@@ -14,4 +14,7 @@
     size = 1
 
     def open_box(self):
         return self.size
+
+    def new(self):
+        pass
diff --git a/lib/new.py b/lib/new.py
new file mode 100644
--- /dev/null
+++ b/lib/new.py
@@ -0,0 +1 @@
+x = 1
diff --git a/docs/a.txt b/docs/a.txt
--- a/docs/a.txt
+++ b/docs/a.txt
@@ -1 +1 @@
-a
+b
'''


def test_gold_edit_lines(repo):
    assert gold_edit_lines(PATCH, repo) == {"lib/box.py": {9, 17}}
    top = PATCH.split("@@ -7,3")[0] + "@@ -1,2 +1,3 @@\n+# new\n \"\"\"Doc.\"\"\"\n import os\n"
    assert gold_edit_lines(top, repo) == {"lib/box.py": {1}}


def test_score_needs_every_line(monkeypatch, repo):
    from scripts import eval_retrieval as ev
    monkeypatch.setattr(ev, "repo_of", lambda iid: repo)
    monkeypatch.setattr(ev, "get_raw", lambda iid: {"patch": PATCH})
    assert ev.score("i", [("lib/box.py", 7, 9)]) == {"file": True, "function": False, "lines": False}
    assert ev.score("i", [("lib/box.py", 7, 9), ("lib/box.py", 16, 17)]) == {"file": True, "function": True, "lines": True}
    assert ev.score("i", [("lib/other.py", 1, 99)]) == {"file": False, "function": False, "lines": False}


def test_the_two_halves():
    from scripts.eval_retrieval import ids_of
    tune, check = ids_of("tune"), ids_of("check")
    assert len(set(tune)) == len(set(check)) == 50 and not set(tune) & set(check)


# ------------------------------------------------------------------ in the pipeline
@pytest.mark.parametrize("version, order", [("v2", ["v2", "plan"]), ("v1", ["plan", "v1"])])
def test_plan_sees_the_code_only_with_v2(monkeypatch, repo, version, order):
    from agent import orchestrator
    from agent.schemas import ContextBundle
    monkeypatch.setattr(config, "HARNESS_RETRIEVAL", version)
    monkeypatch.setattr(config, "HARNESS_SBFL", False)
    monkeypatch.setattr(config, "HARNESS_FOCUS", False)
    monkeypatch.setattr(config, "run_config", lambda: {})
    issue = Issue(instance_id="i", repo="r/r", base_commit="c", version="1", problem_statement="lid is stuck")
    plan = Plan(kind="bug", summary="s", hypothesis="h", steps=[], acceptance_criteria=[], search_terms=[])
    calls, seen = [], []
    o = orchestrator.Orchestrator.__new__(orchestrator.Orchestrator)
    o.issue, o.run_id, o.repo_dir, o.context_text = issue, "r", repo, ""
    o.state = orchestrator.RunState(run_id="r", issue=issue)
    o.ev, o._save, o._stage = (lambda *a, **k: None), (lambda: None), (lambda s: None)
    o._reproduce = o._reproduce_flip = lambda p: None

    class Box:
        def __init__(self, *a): ...
        def start(self): ...
        def export_repo(self, d):
            return d
    monkeypatch.setattr(orchestrator, "Sandbox", Box)
    monkeypatch.setattr(orchestrator, "save_step", lambda *a, **k: None)

    def ask(role, messages, model):
        calls.append("plan")
        seen.extend(m["content"] for m in messages)
        return plan
    monkeypatch.setattr(orchestrator.llm, "complete_json", ask)
    real = v2.localize
    monkeypatch.setattr(v2, "localize", lambda *a: calls.append("v2") or real(*a))
    monkeypatch.setattr(orchestrator, "localize", lambda *a, **k: calls.append("v1") or ContextBundle(
        candidate_files=[], chunks=[]))
    o._prepare()
    assert calls == order
    assert ("lid is stuck\")" in seen[1]) is (version == "v2")
    if version == "v2":
        assert "def shutLid" in o.context_text and o.state.context.candidate_files[0] == "lib/box.py"
    else:
        assert seen == [prompts.PLAN_SYSTEM, prompts.plan_user(issue)]


def test_v2_never_uses_the_v1_symbol_map(monkeypatch, repo):
    from agent import orchestrator
    keys = []
    monkeypatch.setattr(orchestrator, "build_repomap", lambda d, cache_key: keys.append(cache_key) or {})
    monkeypatch.setattr(orchestrator.llm, "complete_json", lambda *a: orchestrator.EditLocations(locations=[]))
    issue = Issue(instance_id="i", repo="r/r", base_commit="c", version="1", problem_statement="p")
    plan = Plan(kind="bug", summary="s", hypothesis="h", steps=[], acceptance_criteria=[], search_terms=[])
    o = orchestrator.Orchestrator.__new__(orchestrator.Orchestrator)
    o.issue, o.repo_dir, o.context_text, o.ev = issue, repo, "", lambda *a, **k: None
    o.state = orchestrator.RunState(run_id="r", issue=issue,
                                    context=orchestrator.ContextBundle(candidate_files=[], chunks=[]))
    for version in ("v1", "v2"):
        monkeypatch.setattr(config, "HARNESS_RETRIEVAL", version)
        o._focus(plan)
    assert keys == ["i", "i-v2"]
