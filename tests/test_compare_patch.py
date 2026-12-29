from scripts.compare_patch import judge

EDIT = "FILE: a.py\n<<<<<<< SEARCH\nx = 1\n=======\n{}\n>>>>>>> REPLACE\n"


def test_judge_tells_usable_edits_from_everything_else(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")

    def problem(text, finish="stop"):
        return judge(text, finish, tmp_path)["problem"]
    assert judge(EDIT.format("x = 2"), "stop", tmp_path)["usable"]
    assert problem(EDIT.format("x = 2"), "length") == "cut off"
    assert problem(EDIT.format("x = (")).startswith("does not compile")
    assert problem(EDIT.replace("x = 1", "y = 9").format("x = 2")).startswith("does not apply")
    tool = "Let me look.\n<tool_call>\n<function=bash>\nls\n</function>\n</tool_call>"
    assert problem(tool) == "tool call" and judge(tool, "stop", tmp_path)["tool_calls"][0].startswith("<tool_call>")
    assert problem("<<<<<<< SEARCH\nx = 1\n") == "malformed edit block"
    assert problem("I would change x.") == "no edit, prose only" and problem(" ") == "empty"
    assert (tmp_path / "a.py").read_text() == "x = 1\n"
