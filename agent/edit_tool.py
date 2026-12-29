"""The one tool PatchPilot offers a model: edit_file (HARNESS_EDIT_FORMAT=tool).

The server turns the model's tool calls into JSON. This module turns those into the same EditBlock the
SEARCH/REPLACE parser produces, so the patcher does not know the difference. Nothing here runs anything:
a call to any other tool is dropped and reported.
"""
from __future__ import annotations

import json

from agent.patcher import _clean_path
from agent.schemas import EditBlock

NAME = "edit_file"
ARGS = ("path", "old_text", "new_text")
TOOLS = [{
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Replace one piece of text in a file of the repository.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to the repository root."},
                "old_text": {"type": "string", "description": "Existing lines to replace, copied exactly, including "
                                                              "indentation. Must be unique in the file. Empty to "
                                                              "create a new file."},
                "new_text": {"type": "string", "description": "The lines that replace old_text."},
            },
            "required": list(ARGS),
        },
    },
}]


def _same_ending(old: str, new: str) -> str:
    """Give new_text the final newline old_text has, or not: otherwise lines get joined or a blank one appears."""
    if not old.strip():
        return new if not new or new.endswith("\n") else new + "\n"
    if old.endswith("\n"):
        return new if not new or new.endswith("\n") else new + "\n"
    return new.removesuffix("\n")


def to_edits(calls: list[dict], cut_off: bool = False) -> tuple[list[EditBlock], list[str], list[str]]:
    """(edits, problems with edit_file calls, names of other tools the model asked for).

    `calls`: [{"id", "name", "arguments"}] as saved in Completion.tool_calls. When the reply was cut off, its last
    call is dropped: the server may have closed the unfinished JSON, which would hide a half-written new_text.
    """
    edits, problems, ignored = [], [], []
    for i, c in enumerate(calls):
        if c["name"] != NAME:
            ignored.append(c["name"])
            continue
        where = f"{NAME} call {i + 1}"
        if cut_off and i == len(calls) - 1:
            problems.append(f"{where}: the reply was cut off before the call was complete")
            continue
        try:
            args = json.loads(c["arguments"])
        except json.JSONDecodeError as e:
            problems.append(f"{where}: arguments are not valid JSON ({e})")
            continue
        bad = [a for a in ARGS if not isinstance(args, dict) or not isinstance(args.get(a), str)]
        if bad:
            problems.append(f"{where}: missing or not text: {', '.join(bad)}")
            continue
        old, new = args["old_text"], args["new_text"]
        edits.append(EditBlock(file_path=_clean_path(args["path"]), search=old, replace=_same_ending(old, new)))
    return edits, problems, ignored


def as_messages(text: str, calls: list[dict]) -> list[dict]:
    """The model's own reply as chat messages, for a follow-up turn. Calls to other tools are left out."""
    calls = [c for c in calls if c["name"] == NAME]
    if not calls:
        return [{"role": "assistant", "content": text or "(no edit)"}]
    return [{"role": "assistant", "content": text,
             "tool_calls": [{"id": c["id"], "type": "function",
                             "function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls]},
            *({"role": "tool", "tool_call_id": c["id"], "content": "received"} for c in calls)]
