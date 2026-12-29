from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .engine import ROLE_STAGE, create_task, get_task, init_db, list_tasks, transition_task

DEFAULT_DB = Path.home() / "imi-runtime" / "software-factory" / "v2" / "data" / "factory.db"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="imi-factory", description="IMI Software Factory v2")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init")
    new = sub.add_parser("new")
    new.add_argument("--title", required=True)
    new.add_argument("--goal", required=True)
    new.add_argument("--request-id")
    sub.add_parser("list")
    show = sub.add_parser("show")
    show.add_argument("--id", required=True)

    move = sub.add_parser("transition")
    move.add_argument("--id", required=True)
    move.add_argument("--to", required=True)
    move.add_argument("--evidence", default="{}")
    move.add_argument("--expected-version", type=int)

    args = parser.parse_args(argv)
    db_path = Path(args.db)
    if args.command == "init":
        init_db(db_path)
        print(json.dumps({"status": "initialized", "db": str(db_path)}))
    elif args.command == "new":
        task_id = create_task(db_path, args.title, args.goal, request_id=args.request_id)
        print(json.dumps(get_task(db_path, task_id), ensure_ascii=False, sort_keys=True))
    elif args.command == "list":
        print(json.dumps(list_tasks(db_path), ensure_ascii=False, sort_keys=True))
    elif args.command == "show":
        print(json.dumps(get_task(db_path, args.id), ensure_ascii=False, sort_keys=True))
    elif args.command == "transition":
        task = get_task(db_path, args.id)
        role = ROLE_STAGE.get((task["stage"], args.to))
        if args.to == "BLOCKED":
            role = os.environ.get("IMI_FACTORY_ROLE_CONTEXT")
        if not role:
            parser.error("no authorized role is defined for this transition")
        actor = os.environ.get("IMI_FACTORY_ACTOR")
        if not actor:
            parser.error("IMI_FACTORY_ACTOR must be set by the trusted Runner step")
        try:
            evidence = json.loads(args.evidence)
        except json.JSONDecodeError as exc:
            parser.error(f"--evidence must be valid JSON: {exc}")
        version = transition_task(
            db_path, args.id, args.to, role, actor, evidence,
            expected_version=args.expected_version,
        )
        print(json.dumps({"task_id": args.id, "stage": args.to, "version": version}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
