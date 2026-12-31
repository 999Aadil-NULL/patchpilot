"""A1: write what the agent may see, issue text and image name, to a file. The agent process reads only this file.

    .venv/bin/python -m scripts.a1.export_tasks --set for_d4 --out runs/a1/tasks.json
"""
import argparse
import json
import random
from pathlib import Path

from agent.dataset import get_issue
from agent.sandbox import image_name


SIZES = {"for_d4": 15, "all40": 40, "a3": 20, "a3b": 20}


def issue_ids(name: str) -> list[str]:
    dev40 = json.loads(Path("data/dev40.json").read_text())
    a3 = random.Random(2027).sample(sorted(dev40["ids"]), 20)
    ids = {"for_d4": dev40["for_d4"], "all40": dev40["ids"], "a3": a3,
           "a3b": [i for i in dev40["ids"] if i not in a3]}[name]
    assert len(set(ids)) == SIZES[name]
    return ids


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=list(SIZES), default="for_d4", help="issues of data/dev40.json; a3 = 20 of all 40, a3b = the other 20")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    ids = issue_ids(args.set)
    tasks = [{"instance_id": i, "image": image_name(i), "issue": get_issue(i).problem_statement} for i in ids]
    Path(args.out).write_text(json.dumps(tasks, indent=1), encoding="utf-8")
    print(f"{len(tasks)} tasks in {args.out}")


if __name__ == "__main__":
    main()
