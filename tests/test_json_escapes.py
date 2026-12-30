"""Backslashes that are invalid in JSON, as models write them in regexes and paths. All examples are made up."""
import json

import pytest
from pydantic import BaseModel

from agent import llm


@pytest.mark.parametrize("raw, value", [
    (r'{"a": "file\.txt"}', r"file\.txt"),
    (r'{"a": "\w+\s*\d"}', r"\w+\s*\d"),
    (r'{"a": "\(x\)"}', r"\(x\)"),
    (r'{"a": "bad \u12 unicode"}', r"bad \u12 unicode"),
    (r'{"a": "\' quote"}', r"\' quote"),
])
def test_invalid_escapes_are_repaired(raw, value):
    with pytest.raises(json.JSONDecodeError):
        json.loads(raw)
    assert llm.extract_json(raw) == {"a": value}


def test_valid_escapes_next_to_an_invalid_one_are_unchanged():
    raw = r'{"a": "tab\t nl\n quote\" slash\/ back\\ uni\u00e9 pair\\. bad\."}'
    assert llm.extract_json(raw) == {"a": 'tab\t nl\n quote" slash/ back\\ unié pair\\. bad\\.'}


@pytest.mark.parametrize("raw", [r'{"a": "x\\.y"}', r'{"a": "\\\\d"}', r'{"a": "\bword\b"}', r'{"a": "\\"}'])
def test_valid_json_is_parsed_exactly_as_before(raw):
    assert llm.repair_escapes(raw) == raw
    assert llm.extract_json(raw) == json.loads(raw)


def test_repair_works_inside_a_fence_and_other_errors_still_fail():
    assert llm.extract_json('Here:\n```json\n{"p": "a\\.b"}\n```\n') == {"p": "a\\.b"}
    with pytest.raises(ValueError):
        llm.extract_json(r'{"a": "x\.y", }')


def test_complete_json_needs_no_repair_turn(monkeypatch):
    class Terms(BaseModel):
        terms: list[str]

    replies = [r'{"terms": ["foo\.bar", "\w+"]}']
    monkeypatch.setattr(llm, "complete", lambda *a, **k: replies.pop(0))
    assert llm.complete_json("planner", [{"role": "user", "content": "q"}], Terms).terms == [r"foo\.bar", r"\w+"]
