from scripts.grade_attempts import key_of, report, summarise


def row(iid, submitted, official, n=3):
    return {"instance_id": iid, "submitted": submitted, "official": official, "total": n,
            "attempts": [{"n": i, "diff": f"{iid}-{i}", "partial": i == 2, "script": None, "tests": None}
                         for i in range(1, n + 1)]}


def grades(*good, rows):
    return {key_of(r["instance_id"], a["diff"]): {"resolved": (r["instance_id"], a["n"]) in good}
            for r in rows for a in r["attempts"]}


def test_a_replaced_correct_attempt_is_told_apart_from_a_later_one():
    rows = [row("a", 3, False), row("b", 1, False), row("c", 2, True), row("d", 1, False)]
    s = summarise(rows, grades(("a", 1), ("b", 3), ("c", 2), rows=rows))
    assert s["official"] == ["c"] and s["any"] == ["a", "b", "c"]
    assert s["replaced"] == [("a", [1], 3)] and s["missed"] == [("a", [1], 3), ("b", [3], 1)]


def test_the_official_grade_is_used_for_the_submitted_attempt():
    rows = [row("a", 1, True, n=1)]
    assert summarise(rows, {})["any"] == ["a"] and summarise(rows, {})["ungraded"] == []


def test_an_exact_copy_of_the_submitted_diff_shares_its_grade():
    r = row("a", 3, True)
    r["attempts"][0]["diff"] = r["attempts"][2]["diff"]
    s = summarise([r], {})
    assert s["ungraded"] == [("a", 2)] and s["missed"] == []


def test_missing_grades_are_reported_not_counted_as_wrong():
    rows = [row("a", 3, False)]
    assert summarise(rows, {})["ungraded"] == [("a", 1), ("a", 2)]
    assert "not graded, not graded (partial), wrong" in report({"t": rows}, {})
