"""HARNESS_FILL: v1's prompt filled up to a budget, alone or merged with retrieval v2."""
import pytest

from agent import config, orchestrator
from agent.localize import fill, v2
from agent.localize.repomap import chunk_file
from agent.orchestrator import Orchestrator
from agent.schemas import ContextBundle, Issue
from scripts.build_extra import SIZE, split
from scripts.eval_retrieval import choose


def func(name, n):
    return f"def {name}():\n" + "".join(f"    {name}_{i} = {i}\n" for i in range(n)) + "\n\n"


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "small.py").write_text("LIMIT = 5\n\n\n" + func("tiny", 3))
    (tmp_path / "big.py").write_text("TOP = 1\n\n\n" + "".join(func(n, 200) for n in ("a", "b", "c", "d")))
    (tmp_path / "far.py").write_text("FAR = 1\n\n\n" + func("remote", 5))
    return tmp_path


@pytest.fixture
def found(repo):
    """What v1 has: candidate files, its own chunks, and the ranking of all chunks of these files."""
    big = chunk_file(repo, "big.py")
    return ["small.py", "big.py"], [big[1]], [big[1], big[0], big[2], big[3]] + chunk_file(repo, "small.py")


def seen(chunks):
    return [(c.file_path, n) for c in chunks for n in range(c.start_line, c.end_line + 1)]


def true_to_the_file(chunks, repo):
    """The code of a chunk is exactly the lines it claims to be, since the coder copies them."""
    return all(c.code.splitlines() == (repo / c.file_path).read_text().splitlines()[c.start_line - 1:c.end_line]
               for c in chunks)


def test_v1_is_filled_with_its_next_best_chunks(found, repo):
    names = lambda tokens: [c.symbol for c in fill.fill_v1(*found, repo, tokens)]  # noqa: E731
    assert names(6000) == ["<file>", "b", "a", "c", "d"]
    assert names(2000) == ["<file>", "b", "a"]
    chunks = fill.fill_v1(*found, repo, 6000)
    assert true_to_the_file(chunks, repo) and len(seen(chunks)) == len(set(seen(chunks)))


def test_merge_adds_v2_and_shows_no_line_twice(found, repo):
    ranked_v2 = [c for f in ("far.py", "big.py", "small.py") for c in v2.chunk_source(f, (repo / f).read_bytes())]
    chunks = fill.merge(*found, ranked_v2, repo, 2000)
    lines = seen(chunks)
    assert len(lines) == len(set(lines)) and true_to_the_file(chunks, repo)
    alone = set(seen(fill.fill_v1(*found, repo, 2000))) | set(seen(v2.pack(ranked_v2, 2000)))
    assert alone <= set(lines) and ("far.py", 1) in lines
    assert sum(v2._size(c) for c in chunks) <= 2 * 2000 * v2.CHARS_PER_TOKEN


def test_a_partly_shown_chunk_gives_only_its_new_lines(repo):
    whole = next(c for c in chunk_file(repo, "big.py") if c.symbol == "a")
    part = whole.model_copy(update={"end_line": whole.start_line + 9, "code": "\n".join(whole.code.splitlines()[:10])})
    out = fill.pack_new([part, whole, whole], 6000)
    assert out[0] == part and set(seen(out)) == set(seen([whole])) and len(seen(out)) == len(seen([whole]))
    assert true_to_the_file(out, repo)


def test_a_long_chunk_is_cut_after_a_whole_line(tmp_path):
    (tmp_path / "x.py").write_text(func("huge", 2000))
    huge = chunk_file(tmp_path, "x.py")
    out = fill.v1_order(["x.py"], huge, huge, tmp_path, 1000)
    assert len(out) == 1 and "only its start" in out[0].symbol and true_to_the_file(out, tmp_path)


@pytest.mark.parametrize("flag, shown, hidden", [("0", ["b_1 ="], ["a_1 =", "remote_1"]), ("v1", ["a_1 ="], ["remote_1"]),
                                                 ("merge", ["a_1 =", "remote_1"], [])])
def test_the_pipeline_prompt(monkeypatch, repo, found, flag, shown, hidden):
    monkeypatch.setattr(config, "HARNESS_FILL", flag)
    monkeypatch.setattr(config, "HARNESS_RETRIEVAL", "v1")
    o = Orchestrator.__new__(Orchestrator)
    o.issue = Issue(instance_id="a__b-1", repo="a/b", base_commit="x", version="1", problem_statement="bug")
    o.repo_dir, o.ev = repo, lambda *a, **k: None
    files, chunks, ranked = found
    o.state = type("S", (), {})()
    o.state.context = ContextBundle(candidate_files=files, chunks=chunks, notes="DOES NOT EXIST: `x`")
    monkeypatch.setattr(orchestrator, "rank_chunks", lambda *a, **k: ranked)
    monkeypatch.setattr(orchestrator.v2, "rank", lambda *a: v2.Ranking(v2.chunk_source(
        "far.py", (repo / "far.py").read_bytes())))
    if flag != "0":
        o._rank_for_fill(type("P", (), {"summary": "", "hypothesis": "", "search_terms": []})())
    text = o._build_context(o.state.context)
    assert "LIMIT = 5" in text and "DOES NOT EXIST" in text
    assert all(s in text for s in shown) and not any(h in text for h in hidden)


@pytest.mark.parametrize("a, b, c, flag", [(28, 31, 34, "v1"), (28, 30, 33, "0"), (28, 31, 35, "merge"),
                                           (28, 30, 34, "merge"), (30, 28, 31, "0")])
def test_the_rule(a, b, c, flag):
    assert choose(a, b, c) == flag


def test_the_extra_issues_are_split_without_overlap():
    repos = {f"django__django-{i}": "django/django" for i in range(120)} | {"x__y-1": "x/y"}
    test, unused = split(repos, {"django__django-3"})
    assert len(test) == SIZE and len(unused) == 69 and not set(test) & set(unused)
    assert "django__django-3" not in test + unused and "x__y-1" not in test + unused
