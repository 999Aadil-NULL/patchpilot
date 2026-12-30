import subprocess

import pytest

from agent import lookup
from agent.schemas import CodeChunk
from agent.starter import starter_for

SRC = '''def slugify(text, sep="-"):
    """Make a slug.

    More text.
    """
    return text.replace(" ", sep)


class Box:
    """Holds one thing."""

    def __init__(self, thing):
        self.thing = thing

    def open_box(self):
        return self.thing


short = slugify
'''
TEST = '''import os
from lib.mod import Box, slugify


def test_long_one():
    a = 1
    b = 2
    assert slugify("a b") == "a-b"


def test_slugify():
    x = "a b"
    assert slugify(x) == "a-b"


def test_text_only():
    x = "slugify"
    assert x
'''


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "lib").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "lib" / "mod.py").write_text(SRC)
    (tmp_path / "tests" / "test_mod.py").write_text(TEST)
    for cmd in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", *cmd], cwd=tmp_path, check=True)
    return tmp_path


def chunk(symbol, kind="function"):
    return CodeChunk(file_path="lib/mod.py", symbol=symbol, kind=kind, start_line=1, end_line=9, code="")


def tb(line, *frames, error="TypeError: x"):
    out = ["Traceback (most recent call last):", f'  File "repro_issue.py", line {line}, in <module>', "    code"]
    for path, no, func in frames:
        out += [f'  File "{path}", line {no}, in {func}', "    code"]
    return "\n".join([*out, error])


def test_issue_code():
    assert lookup.issue_code("text\n```python\na = 1\n```\nmore\n```\nb\n```\n") == "a = 1\n\nb"
    assert lookup.issue_code("try\n>>> f(1)\n2\n") == ">>> f(1)" and lookup.issue_code("only text") == ""


def test_existing_test_is_the_shortest_that_uses_the_symbol_in_code(repo):
    text = lookup.existing_test(repo, [chunk("slugify")])
    assert "def test_slugify" in text and "test_text_only" not in text
    assert "from lib.mod import slugify" in text and "Box" not in text and "import os" not in text
    assert lookup.existing_test(repo, [chunk("missing_name"), chunk("a.py", "module")]) == ""


def test_help_from_the_frame_the_line_called(repo):
    text = lookup.crash_help(repo, "from lib.mod import slugify\ngot = slugify(None)",
                             tb(2, ("/testbed/lib/mod.py", 6, "slugify")), [])
    assert "# lib/mod.py:1" in text and 'def slugify(text, sep="-"):' in text and "Make a slug." in text
    assert "# used in tests/test_mod.py" in text and len(text) <= lookup.HELP_CHARS


def test_help_for_a_class_and_without_a_deeper_frame(repo):
    text = lookup.crash_help(repo, "from lib.mod import Box\ngot = Box()", tb(2), [])
    assert "class Box:" in text and "def __init__(self, thing):" in text
    text = lookup.crash_help(repo, "from lib.mod import short\ngot = short()", tb(2), [])
    assert "def slugify" in text   # a module-level alias


@pytest.mark.parametrize("script", [
    "got = unknown_thing(1)", "got = len(3)", "got = ', '.join(3)", "x = (", "def slugify():\n    pass\nslugify(1)"])
def test_no_help_when_it_is_not_clear(repo, script):
    assert lookup.crash_help(repo, script, tb(script.count("\n") + 1), []) == ""


def test_how_to_import_a_missing_name(repo):
    def ask(name):
        return lookup.crash_help(repo, "x = 1", f"NameError: name '{name}' is not defined", [])

    assert ask("Box").endswith("\nfrom lib.mod import Box") and ask("os").endswith("\nimport os") and ask("nope") == ""
    (repo / "tests" / "test_mod.py").unlink()
    assert ask("Box").endswith("\nfrom lib.mod import Box")      # nobody imports it: where it is defined


def test_two_definitions_need_an_import_or_a_retrieved_file(repo):
    (repo / "lib" / "other.py").write_text("def slugify(x):\n    return x\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    assert lookup.crash_help(repo, "import lib\ngot = lib.slugify()", tb(2), []) == ""
    assert "lib/other.py" in lookup.crash_help(repo, "import lib\ngot = lib.slugify()", tb(2), ["lib/other.py"])
    assert "lib/other.py" in lookup.crash_help(repo, "from lib.other import slugify\ngot = slugify()", tb(2), [])


def test_failing_line():
    assert lookup.failing_line(tb(2), "a\n  b(1)\nc") == (2, "b(1)")
    assert lookup.failing_line('  File "/testbed/repro_issue.py", line 1\n    x = (\nSyntaxError: x', "x = (") == (1, "x = (")
    assert lookup.failing_line("no traceback", "a") == (0, "")


def test_only_django_has_a_starter():
    assert "create_tables" in starter_for("django/django") and starter_for("sympy/sympy") == ""
    compile(starter_for("django/django"), "s", "exec")
