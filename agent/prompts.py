"""All prompt templates. Keep them here so they're easy to tune in one place."""
from __future__ import annotations

from agent.schemas import Issue, NoPlan

ISSUE_CHARS = 12000


def _issue_block(issue: Issue) -> str:
    # hints_text is never shown: it is later discussion and can reveal the fix
    return (f"Repository: {issue.repo} (version {issue.version})\n\n"
            f"## Issue\n{issue.problem_statement[:ISSUE_CHARS]}")


# ------------------------------------------------------------------ PLAN
PLAN_SYSTEM = (
    "You are a senior software engineer triaging a GitHub issue in a large Python codebase. "
    "You do not have the code yet; reason from the issue text and your knowledge of the project. "
    "Be concrete and concise."
)
# HARNESS_RETRIEVAL=v2: PLAN runs after retrieval
PLAN_SYSTEM_WITH_CODE = (
    "You are a senior software engineer triaging a GitHub issue in a large Python codebase. "
    "You see code that a search found for the issue. It may not contain the place that needs the fix. "
    "Be concrete and concise."
)


def plan_user(issue: Issue, context: str = "") -> str:
    """`context` is the retrieved code (v2). v1 plans before it has any."""
    return (
        f"{_issue_block(issue)}\n\n{context}"
        "Produce a fix plan:\n"
        "- kind: 'bug' or 'feature'\n"
        "- summary: one or two sentences on what is wrong / requested\n"
        "- hypothesis: where in the code the problem most likely lives and why (module/class/function)\n"
        "- steps: 3-6 implementation steps\n"
        "- acceptance_criteria: observable behaviours that prove the fix (what a test would assert)\n"
        "- search_terms: 5-15 identifiers, function/class names, module paths (e.g. 'sympy/core/power.py'),"
        " error-message fragments to grep for. Prefer exact identifiers from the issue."
    )


# ------------------------------------------------------------------ LOCALIZE: file pick
LOCALIZE_SYSTEM = (
    "You are localizing the source files that must be edited to resolve an issue. "
    "You see a repository map: file paths with their top-level classes/functions and method signatures."
)


def localize_files_user(issue: Issue, plan_summary: str, hypothesis: str, repo_map: str, max_files: int) -> str:
    return (
        f"{_issue_block(issue)}\n\n## Plan\nSummary: {plan_summary}\nHypothesis: {hypothesis}\n\n"
        f"## Repository map (candidate files)\n{repo_map}\n\n"
        f"Pick at most {max_files} files (from the map, exact paths) most likely to need edits, "
        "most likely first. Exclude tests. Return JSON: "
        '{"files": ["path/a.py", ...], "reason": "short justification"}'
    )


# ------------------------------------------------------------------ LOCALIZE: exploration loop
EXPLORE_SYSTEM = (
    "You are inspecting code to find exactly where an issue must be fixed. Each turn you may take ONE action:\n"
    '  {"action": "read_symbol", "name": "ClassName.method_name or function_name"}  — show a definition\n'
    '  {"action": "grep", "pattern": "regex"}  — search the repo (python files) for a pattern\n'
    '  {"action": "done"}  — when the shown code is enough to write the fix\n'
    "Reply with exactly one JSON object in a ```json fence."
)


def explore_user(issue: Issue, plan_summary: str, hypothesis: str, files: list[str], chunks_text: str) -> str:
    return (
        f"{_issue_block(issue)}\n\n## Plan\nSummary: {plan_summary}\nHypothesis: {hypothesis}\n\n"
        f"## Candidate files\n" + "\n".join(files) + "\n\n"
        f"## Code retrieved so far\n{chunks_text}\n\n"
        "Is the code needed for the fix shown? If something important is missing (a called helper, the "
        "method that actually raises, a definition referenced in the issue), request it. Otherwise say done."
    )


# ------------------------------------------------------------------ shared: code context
def context_block(chunks_text: str, files_text: str) -> str:
    out = ""
    if files_text:
        out += f"## Full source of key files\n{files_text}\n\n"
    if chunks_text:
        out += f"## Relevant code (file:line ranges)\n{chunks_text}\n\n"
    return out


def plan_block(plan) -> str:
    if isinstance(plan, NoPlan):
        return ""
    steps = "\n".join(f"  {i + 1}. {s}" for i, s in enumerate(plan.steps))
    acc = "\n".join(f"  - {a}" for a in plan.acceptance_criteria)
    return (f"## Plan ({plan.kind})\nSummary: {plan.summary}\nHypothesis: {plan.hypothesis}\n"
            f"Steps:\n{steps}\nAcceptance criteria:\n{acc}\n\n")


# ------------------------------------------------------------------ REPRODUCE
REPRO_SYSTEM = (
    "You write minimal standalone Python reproduction scripts for bug reports. The script is saved as "
    "/testbed/repro_issue.py and run with `python repro_issue.py` from the repo root, where the package is "
    "installed in development mode. The Python version may be old (3.6–3.9): avoid walrus, match, "
    "f-string '=' specifiers and other new syntax."
)

_DJANGO_NOTE = (
    "- This is Django: at the top call `from django.conf import settings; settings.configure(...)` inline "
    "(INSTALLED_APPS as needed, DATABASES with sqlite ':memory:', USE_TZ etc. if relevant), then "
    "`import django; django.setup()` before importing models/forms. Do not rely on a settings module.\n"
)


def repro_user(issue: Issue, plan, context: str, feedback: str = "") -> str:
    django = _DJANGO_NOTE if issue.repo == "django/django" else ""
    fb = f"\n## Your previous script was rejected\n{feedback}\nWrite a corrected script.\n" if feedback else ""
    return (
        f"{_issue_block(issue)}\n\n{plan_block(plan)}{context}"
        "Write `repro_issue.py` that checks the EXPECTED (fixed) behaviour described in the issue:\n"
        "- On the current buggy code it must FAIL: via a failing `assert` (with a helpful message) or by the "
        "exception the issue describes propagating uncaught.\n"
        "- After a correct fix it must exit 0 and print 'OK'.\n"
        "- Use only the repo's public API and the standard library. No pytest, no network, no files outside /tmp.\n"
        "- Keep it short and deterministic. Do not try/except the bug away.\n"
        f"{django}{fb}\n"
        "Return ONLY the script in a single ```python fenced block."
    )


# ------------------------------------------------------------------ REPRODUCE, HARNESS_REPRO=flip
FLIP_SYSTEM = (
    "You demonstrate bugs from GitHub issues with short standalone Python programs. The program runs from the root "
    "of the repository, on the current code, where the bug still exists. The Python version may be old (3.6–3.9): "
    "avoid walrus, match, f-string '=' specifiers and other new syntax. Use only the repository's own API and the "
    "standard library. No pytest, no network, no files outside /tmp."
)
_FLIP_FORMAT = '''## Your task
Write a short program that shows the bug from the issue as it is TODAY. Do not write a test, do not fix anything and do \
not guess the result: we run the program and show you what happens.

- Call the repository's code that behaves wrongly, the way the issue does. Start from the code in the issue if it has any.
- End by storing what happened in a variable named `got`. Keep `got` simple: a string, number, bool, None, or a list, \
tuple or dict of these. Convert other objects, for example with str(). Store only the part that shows the bug, not a \
long text.
- If the bug is an exception, do not catch it.
- If the bug depends on one simple input value, write it as `INPUT = <value>  # INPUT`.
- No assert and no `if __name__ == "__main__":`. Import everything you use.
{starter}
Return ONLY the program in a single ```python fenced block. You cannot run code or call tools.'''
_FLIP_STARTER = '''
This code runs before your program, in the same file. Do not repeat it. Settings can still be changed with \
`settings.NAME = value`. The app `demo` has no models yet, so import nothing from it: write the model classes you need \
in your program. They then belong to `demo`. Call `create_tables()` after them if the bug needs a database.
```python
{code}
```
'''


def flip_user(issue: Issue, plan, context: str, starter: str = "", issue_code: str = "", test: str = "",
              feedback: str = "") -> str:
    """WRITE: ask for BODY. `starter` is our own setup code, `feedback` what happened to the previous program."""
    code = f"## Code in the issue\n```\n{issue_code}\n```\n\n" if issue_code else ""
    example = (f"## An existing test that uses related code (it runs inside the test suite; its helpers and models are "
               f"not available to you)\n```python\n{test}\n```\n\n") if test else ""
    task = _FLIP_FORMAT.replace("{starter}", _FLIP_STARTER.replace("{code}", starter) if starter else "")
    fb = f"\n\n## Your previous program did not work\n{feedback}\n\nWrite a corrected program." if feedback else ""
    return f"{_issue_block(issue)}\n\n{plan_block(plan)}{context}{code}{example}{task}{fb}"


JUDGE_SYSTEM = (
    "You read a GitHub issue and the result of a small program that should show its bug on the current, unfixed code. "
    "Be strict: many such programs contain a mistake of their own or never reach the bug."
)


def judge_user(issue: Issue, body: str, happened: str, crashed: bool, feedback: str = "") -> str:
    """JUDGE: is what happened the bug, what should it be, and which sentence says so?"""
    result = ("It stopped with this exception:\n" if crashed else "At the end, `got` was:\n") + f"```\n{happened}\n```\n"
    expected = ("'no error' if this program must run without an exception once the issue is fixed, or else the name of the "
                "exception it must raise instead, in quotes" if crashed else
                "the Python literal that `got` must equal once the issue is fixed, with quotes around text")
    fb = f"\nYour previous answer could not be used: {feedback}\n" if feedback else ""
    return (
        f"{_issue_block(issue)}\n\n## Program\n```python\n{body}\n```\n\n## What happened on the current code\n{result}\n"
        "This is the code before any fix, so a wrong result is what we are looking for. Is this the wrong behaviour that "
        "the issue reports? Say no if the program has a mistake of its own, if it does "
        "not reach the bug, or if the result is already right.\n"
        f"{fb}\n"
        "Think it through in a few sentences. Then finish with these lines:\n"
        "BUG: yes or no\n"
        "REASON: one sentence\n"
        f"EXPECTED: {expected} (only if yes)\n"
        "QUOTE: one sentence or line that supports EXPECTED, copied exactly from the \"## Issue\" text (only if yes)"
    )


BLIND_SYSTEM = (
    "You read a GitHub issue and predict what a small program will do after the issue has been fixed correctly. "
    "Judge only by what the issue asks for."
)


def blind_user(issue: Issue, setup: str, body: str, catches: bool = False) -> str:
    """The second reading. It must not contain BUGGY, EXPECTED or QUOTE, nor what the program did. `catches`: code
    wrapped the program so that `got` is an exception name or 'no error', whatever the program sets itself."""
    note = ("The last lines overwrite `got`: it is the name of the exception that the program raises, or 'no error' if it "
            "raises none.\n" if catches else "")
    return (
        f"{_issue_block(issue)}\n\n## Program\n```python\n{setup}\n\n{body}\n```\n\n"
        "Today this program shows the bug. After a correct fix, what will the variable `got` equal at the end?\n"
        f"{note}"
        "Think it through in a few sentences. Then finish with one line in this form, where the value is a Python "
        "literal:\nANSWER: <value of got after the fix>"
    )


# ------------------------------------------------------------------ FOCUS
FOCUS_SYSTEM = (
    "You locate where a fix belongs. Given an issue, a plan, code context and a map of symbols, choose the "
    "functions, methods or classes that must be EDITED to fix the issue: at most 3, most likely first. "
    "Choose only symbols listed in the map, written exactly as listed (Class.method for methods)."
)


def focus_user(issue: Issue, plan, context: str, symbol_map: str) -> str:
    return (f"{_issue_block(issue)}\n\n{plan_block(plan)}{context}## Symbol map\n{symbol_map}\n\n"
            'Return JSON: {"locations": [{"file_path": "...", "symbol": "..."}]}')


# ------------------------------------------------------------------ PATCH
_PATCH_ROLE = (
    "You are an expert software engineer fixing an issue in a Python repository. You make minimal, correct, "
    "general fixes (not special-cased to the reproduction script). Never edit test files or repro_issue.py.\n\n"
)
PATCH_SYSTEM = _PATCH_ROLE + (
    "Output ONLY edit blocks in this exact format (one or more):\n"
    "FILE: path/relative/to/repo.py\n"
    "<<<<<<< SEARCH\n"
    "exact existing lines (copy verbatim, including indentation; include enough lines to be unique)\n"
    "=======\n"
    "replacement lines\n"
    ">>>>>>> REPLACE\n\n"
    "Rules: SEARCH must match the current file exactly. Keep blocks small (a few to ~30 lines). "
    "An empty SEARCH creates a new file. You may write a brief analysis before the blocks.\n"
    "IMPORTANT: Only edit code that appears VERBATIM in the code context you are given — copy SEARCH lines "
    "from it character for character. The plan was written before reading the code and may name functions "
    "that do not exist; trust the code, not the plan. Never invent functions or lines in SEARCH."
)
# HARNESS_EDIT_FORMAT=tool: one line about the tool instead of the format, and the same warning about invented code
PATCH_SYSTEM_TOOL = _PATCH_ROLE + (
    "Make the fix by calling the edit_file tool, once per edit; it is the only tool, and you cannot read more code.\n"
    "IMPORTANT: Only edit code that appears VERBATIM in the code context you are given — copy old_text "
    "from it character for character. The plan was written before reading the code and may name functions "
    "that do not exist; trust the code, not the plan. Never invent functions or lines in old_text."
)


def patch_system(edit_format: str) -> str:
    return PATCH_SYSTEM_TOOL if edit_format == "tool" else PATCH_SYSTEM


def patch_user(issue: Issue, plan, context: str, repro_script: str, repro_base_summary: str,
               history: str = "", edit_format: str = "text", hint=None, hint_script: str = "",
               hint_failure: str = "") -> str:
    edits = "edit_file calls" if edit_format == "tool" else "edit blocks"
    repro = script_block(repro_script, repro_base_summary, hint, hint_script, hint_failure)
    hist = ""
    if history:
        hist = (f"## Previous attempts (the tree has been reset to the original code)\n{history}\n\n"
                "First, in 2-4 sentences, explain why the previous attempt failed. Then give a corrected "
                f"full set of {edits} against the ORIGINAL code.\n\n")
    return f"{_issue_block(issue)}\n\n{plan_block(plan)}{context}{repro}{hist}Write the fix now."


def script_block(repro_script: str, repro_base_summary: str, hint=None, hint_script: str = "", hint_failure: str = "") -> str:
    """`hint` (a ReproCase of flip) and `hint_script` (v1) are shown, but the patch is not checked against them."""
    repro = ""
    if repro_script:
        repro = (f"## Reproduction script (fails on current code; must pass after your fix)\n```python\n"
                 f"{repro_script}\n```\nCurrent failure:\n```\n{repro_base_summary[-3000:]}\n```\n\n")
    elif hint is not None:
        repro = (f"## Unconfirmed demonstration of the bug (only a hint, it may misread the issue)\n```python\n"
                 f"{hint.setup}\n{hint.body}\n```\nToday `got` is {hint.buggy}. After the fix it should probably be "
                 f"{hint.expected}.\n\n")
    elif hint_script:
        repro = (f"## Unverified script (only a hint: it may be wrong or misread the issue, and your fix does not have to "
                 f"make it succeed)\n```python\n{hint_script}\n```\nOn the current code it ends with:\n```\n"
                 f"{hint_failure[-3000:]}\n```\n\n")
    return repro


def lint_repair_user(errors: str, edit_format: str = "text") -> str:
    if edit_format == "tool":
        return ("Your edits applied, but the result does not compile:\n\n"
                f"{errors}\n\n"
                "The tree has been reset to the original code. Give a corrected full set of edit_file calls against "
                "the ORIGINAL code.")
    return ("Your edits applied, but the result does not compile:\n\n"
            f"{errors}\n\n"
            "The tree has been reset to the original code. Give a corrected full set of edit blocks against the "
            "ORIGINAL code, in the same format.")


# ------------------------------------------------------------------ DIAGNOSE and WRITE (HARNESS_PATCH=steps)
DIAGNOSE_SYSTEM = (
    "You are an expert software engineer who finds the cause of an issue in a Python repository. Another engineer will "
    "write the fix from your diagnosis and sees only the function you name, so be exact. You cannot run code or call "
    "tools. The plan was written before reading the code and may be wrong; trust the code, not the plan."
)
_DIAGNOSE_TASK = '''Find the cause of the issue. Do not write the fix. Return ONLY one JSON object in a ```json block:
{
 "cause": "what the code does wrong, and for which input",
 "file": "path of the file to change",
 "symbol": "the ONE function to change, as function or Class.method",
 "reason": "why the fix belongs there and not in a caller or in something it calls, and what must be different after it",
 "need": ["up to 3 names of other functions, classes or constants of this repository whose code is needed to write the fix"]
}
- Follow the wrong behaviour from the issue through the code above to the line that causes it, before you choose.
- Only the function in "symbol" will be changed. If the fix belongs outside a function (a class attribute, a constant, a new \
method), give the class, or "" for module-level code.
- Never a test file.'''


def trail_block(trail: str) -> str:
    if not trail:
        return ""
    return ("## Recorded values (only a hint)\nThe script above ran on the current code. These are plain values on the way to its "
            f"result, oldest first, each with the function that set it. The list is not complete.\n{trail}\n\n")


def diagnose_user(issue: Issue, plan, context: str, script: str, trail: str, history: str = "") -> str:
    hist = ""
    if history:
        hist = (f"## Earlier rounds, none of them passed (the code above is still the original)\n{history}\n\n"
                "Say in \"cause\" what was wrong in the last round: another cause, another place, or the same place with a "
                "corrected idea. Do not repeat a diagnosis that failed.\n\n")
    return f"{_issue_block(issue)}\n\n{plan_block(plan)}{context}{script}{trail_block(trail)}{hist}{_DIAGNOSE_TASK}"


def redo_json(reason: str) -> str:
    return f"This diagnosis cannot be used: {reason}\n\nReturn the corrected JSON object only, in a ```json block."


WRITE_SYSTEM = _PATCH_ROLE + (
    "You get a diagnosis and the one function to change. Answer in this order:\n"
    "1. CHANGES: only the lines that change, each as the current line and what replaces it, or the new lines and where they "
    "go.\n"
    "2. The whole new version of the function in one ```python block, with these changes in it: every line, also the "
    "unchanged ones, with the same name. Nothing else goes in the block: put new imports and helper functions inside the "
    "function. Do not show the current version.\n"
    "You cannot run code or call tools."
)


def write_user(issue: Issue, diagnosis, target, looked_up: str, script: str, trail: str) -> str:
    """`target` is a steps.Target. WRITE does not see the plan, the retrieved code or earlier rounds."""
    whole = target.kind == "function"
    what = {"function": f"The function to change: `{target.symbol}`", "module": "The code to change (module level)",
            "class": f"The class to change: `{target.symbol}`"}.get(target.kind, f"The code to change: `{target.symbol}`")
    lookup = f"## Related code (for reading, do not change it)\n{looked_up}\n\n" if looked_up else ""
    end = (f"Write CHANGES and then the whole new version of `{target.symbol}` with these changes in it." if whole else
           f"Write the fix now as edit blocks for {target.path}.")
    return (f"{_issue_block(issue)}\n\n## Diagnosis\nCause: {diagnosis.cause}\nWhy here: {diagnosis.reason}\n\n"
            f"## {what}\n{target.path}\n```python\n{target.code}\n```\n\n{lookup}{script}{trail_block(trail)}{end}")


def redo_write(reason: str, whole: bool) -> str:
    return (f"This cannot be used: {reason}\n\nThe code has been reset to the original. "
            + ("Write CHANGES again, and then the whole new function with these changes in it, in one ```python block." if whole else
               "Give a corrected full set of edit blocks against the ORIGINAL code, in the same format."))


# ------------------------------------------------------------------ REFLECT
REFLECT_SYSTEM = (
    "You review a failed verification of a candidate patch. Be skeptical and precise. Decide, based on the "
    "issue text, whether each failure is the PATCH's fault, or whether the verification itself is wrong: "
    "(a) the reproduction script asserts something the issue does not actually require (e.g. wrong expected "
    "value/repr/size), or (b) an existing test asserts the OLD behaviour that the issue explicitly asks to "
    "change. Only call a failure expected when the issue clearly demands the new behaviour."
)


def reflect_user(issue: Issue, plan, diff: str, repro_script: str, repro_out: str, new_failures: str) -> str:
    repro = ""
    if repro_script:
        repro = (f"## Reproduction script\n```python\n{repro_script}\n```\n"
                 f"## Reproduction result after patch\n```\n{repro_out[-3000:] or 'PASSED'}\n```\n\n")
    reg = f"## Existing tests that newly fail after the patch\n```\n{new_failures[-5000:]}\n```\n\n" if new_failures else ""
    return (
        f"{_issue_block(issue)}\n\n{plan_block(plan)}## Candidate patch\n```diff\n{diff[:8000]}\n```\n\n{repro}{reg}"
        "Return JSON with:\n"
        '- "repro_verdict": "patch_wrong" | "repro_wrong" | "passed"  (passed if the repro passed)\n'
        '- "expected_failures": list of the newly failing test ids above that fail ONLY because they assert the '
        "old behaviour the issue asks to change (empty if none or unsure)\n"
        '- "analysis": 2-5 sentences: what is wrong and what the next patch attempt should do differently'
    )


def repro_fix_user(issue: Issue, plan, context: str, script: str, patched_out: str, analysis: str) -> str:
    return (
        f"{repro_user(issue, plan, context)}\n\n"
        f"## Your previous script was judged INCORRECT (it asserts something the issue does not require)\n"
        f"```python\n{script}\n```\nOutput with a candidate fix applied:\n```\n{patched_out[-2500:]}\n```\n"
        f"Reviewer analysis: {analysis}\n"
        "Write a corrected script that checks only what the issue actually requires."
    )
