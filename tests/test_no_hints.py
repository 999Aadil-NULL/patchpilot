"""hints_text is later discussion of the issue and can reveal the fix: no prompt may contain it."""
from agent import dataset, prompts
from agent.schemas import Diagnosis, Issue, Plan
from agent.steps import Target

SECRET = "SECRET-HINT-the-fix-is-in-foo"
WHERE = Target("a.py", "f", "function", 1, 2, "def f():\n    pass")
PLAN = Plan(kind="bug", summary="s", hypothesis="h", steps=["a"], acceptance_criteria=["b"], search_terms=["c"])


def all_prompts(issue: Issue) -> dict[str, str]:
    """Every prompt builder that takes the issue."""
    return {
        "plan_user": prompts.plan_user(issue),
        "localize_files_user": prompts.localize_files_user(issue, "s", "h", "map", 5),
        "explore_user": prompts.explore_user(issue, "s", "h", ["a.py"], "code"),
        "repro_user": prompts.repro_user(issue, PLAN, "ctx", "feedback"),
        "flip_user": prompts.flip_user(issue, PLAN, "ctx", "starter", "issue code", "test", "feedback"),
        "judge_user": prompts.judge_user(issue, "body", "happened", True, "feedback"),
        "blind_user": prompts.blind_user(issue, "setup", "body"),
        "focus_user": prompts.focus_user(issue, PLAN, "ctx", "map"),
        "patch_user": prompts.patch_user(issue, PLAN, "ctx", "script", "failure", "history"),
        "diagnose_user": prompts.diagnose_user(issue, PLAN, "ctx", "script", "trail", "history"),
        "write_user": prompts.write_user(issue, Diagnosis(cause="c", file="a.py"), WHERE, "code", "script", "trail"),
        "reflect_user": prompts.reflect_user(issue, PLAN, "diff", "script", "out", "failures"),
        "repro_fix_user": prompts.repro_fix_user(issue, PLAN, "ctx", "script", "out", "analysis"),
    }


def test_the_list_above_covers_every_prompt_builder_that_takes_the_issue():
    builders = {name for name, f in vars(prompts).items()
                if callable(f) and not name.startswith("_") and "issue" in getattr(f, "__annotations__", {})}
    issue = Issue(instance_id="i", repo="r/r", base_commit="c", version="1", problem_statement="p")
    assert builders == set(all_prompts(issue))


def test_no_prompt_contains_hints_even_from_an_old_saved_run():
    issue = Issue(instance_id="i", repo="django/django", base_commit="c", version="1",
                  problem_statement="the bug report", hints_text=SECRET)
    for name, text in all_prompts(issue).items():
        assert "the bug report" in text, name
        assert SECRET not in text and "Hints" not in text, name


def test_get_issue_does_not_fill_hints(monkeypatch):
    row = {"instance_id": "i", "repo": "r/r", "base_commit": "c", "version": "1", "problem_statement": "p",
           "hints_text": SECRET, "patch": "gold"}
    monkeypatch.setattr(dataset, "_load", lambda: {"i": row})
    issue = dataset.get_issue("i")
    assert issue.hints_text == "" and SECRET not in issue.model_dump_json()
