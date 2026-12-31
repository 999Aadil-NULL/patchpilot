"""A1: write what the agent may see, issue text and image name, to a file. The agent process reads only this file.

    .venv/bin/python -m scripts.a1.export_tasks --set for_d4 --out runs/a1/tasks.json
"""
import argparse
import json
from pathlib import Path

from agent.dataset import get_issue
from agent.sandbox import image_name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["for_d4", "all40"], default="for_d4", help="issues of data/dev40.json")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    dev40 = json.loads(Path("data/dev40.json").read_text())
    ids = dev40["for_d4"] if args.set == "for_d4" else dev40["ids"]
    assert len(ids) == {"for_d4": 15, "all40": 40}[args.set]
    tasks = [{"instance_id": i, "image": image_name(i), "issue": get_issue(i).problem_statement} for i in ids]
    Path(args.out).write_text(json.dumps(tasks, indent=1), encoding="utf-8")
    print(f"{len(tasks)} tasks in {args.out}")


if __name__ == "__main__":
    main()
