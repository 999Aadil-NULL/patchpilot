"""All prompt templates. Keep them here so they're easy to tune in one place."""
from __future__ import annotations

from agent.schemas import Issue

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


def plan_user(issue: Issue) -> str:
    return (
        f"{_issue_block(issue)}\n\n"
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
_FLIP_FORMAT = '''Show the bug from the issue as it is TODAY. Do not write a test and do not fix anything. You cannot run code or call \
tools. Your whole answer is five labelled parts:

SETUP: a python block with imports, settings, class definitions: everything needed before the bug.
BODY: a python block that shows the bug. It must call the repository's code that behaves wrongly and end by storing \
what happened in a variable named `got`. Keep `got` simple: a string, number, bool, None, or a list, tuple or dict of \
these. Store only the part that shows the bug, not a long text such as a whole query or message. If the bug is an exception, or a missing one, catch it and store \
its type name. If the bug depends on one simple input value, write it as `INPUT = <value>  # INPUT`.
BUGGY: the Python literal that `got` equals today, with the bug.
EXPECTED: the Python literal that `got` must equal once the bug is fixed. It must differ from BUGGY.
QUOTE: one sentence or line that supports EXPECTED, copied exactly from the "## Issue" text, not from the plan.

Do not put any assert in the code. It must run to the end without an error today.

Example, for a made-up library with an issue that says "slugify should drop trailing dashes, but 'a b ' gives 'a-b-'":

SETUP:
```python
from textkit import slugify
```
BODY:
```python
INPUT = 'a b '  # INPUT
got = slugify(INPUT)
```
BUGGY: 'a-b-'
EXPECTED: 'a-b'
QUOTE: slugify should drop trailing dashes

Example of a BODY for a wrong exception:
```python
try:
    slugify(None)
    got = 'no error'
except Exception as e:
    got = type(e).__name__
```
'''


_FLIP_DJANGO = '''
This is Django. Start SETUP with this block. Add other settings only if the bug needs them, and never add an app that \
does not exist to INSTALLED_APPS:
```python
from django.conf import settings
settings.configure(
    INSTALLED_APPS=['django.contrib.contenttypes', 'django.contrib.auth'],
    DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
)
import django
django.setup()
from django.db import connection, models
```
Import everything else from Django after it. Models that you define need `class Meta: app_label = 'demo'`; there is no module \
named demo to import. If the bug needs a database, create the tables with `connection.schema_editor()`.
'''


def flip_user(issue: Issue, plan, context: str, feedback: str = "") -> str:
    django = _FLIP_DJANGO if issue.repo == "django/django" else ""
    fb = f"\n## Your previous answer was rejected\n{feedback}\n\nGive all five parts again, corrected.\n" if feedback else ""
    return f"{_issue_block(issue)}\n\n{plan_block(plan)}{context}{_FLIP_FORMAT}{django}{fb}"


BLIND_SYSTEM = (
    "You read a GitHub issue and predict what a small program will do after the issue has been fixed correctly. "
    "Judge only by what the issue asks for."
)


def blind_user(issue: Issue, setup: str, body: str) -> str:
    """The second reading. It must not contain BUGGY, EXPECTED or QUOTE."""
    return (
        f"{_issue_block(issue)}\n\n## Program\n```python\n{setup}\n\n{body}\n```\n\n"
        "Today this program shows the bug. After a correct fix, what will the variable `got` equal at the end?\n"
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
               history: str = "", edit_format: str = "text", hint=None) -> str:
    """`hint` is a WEAK ReproCase (flip only): shown, but the patch is not checked against it."""
    repro = ""
    edits = "edit_file calls" if edit_format == "tool" else "edit blocks"
    if repro_script:
        repro = (f"## Reproduction script (fails on current code; must pass after your fix)\n```python\n"
                 f"{repro_script}\n```\nCurrent failure:\n```\n{repro_base_summary[-3000:]}\n```\n\n")
    elif hint is not None:
        repro = (f"## Unconfirmed demonstration of the bug (only a hint, it may misread the issue)\n```python\n"
                 f"{hint.setup}\n{hint.body}\n```\nToday `got` is {hint.buggy}. After the fix it should probably be "
                 f"{hint.expected}.\n\n")
    hist = ""
    if history:
        hist = (f"## Previous attempts (the tree has been reset to the original code)\n{history}\n\n"
                "First, in 2-4 sentences, explain why the previous attempt failed. Then give a corrected "
                f"full set of {edits} against the ORIGINAL code.\n\n")
    return f"{_issue_block(issue)}\n\n{plan_block(plan)}{context}{repro}{hist}Write the fix now."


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
