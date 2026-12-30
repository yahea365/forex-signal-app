from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .engine import ROLE_STAGE, create_task, get_task, get_task_by_request_id, init_db, list_tasks, transition_task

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
    show_request = sub.add_parser("show-request")
    show_request.add_argument("--request-id", required=True)

    move = sub.add_parser("transition")
    identity = move.add_mutually_exclusive_group(required=True)
    identity.add_argument("--id")
    identity.add_argument("--request-id")
    move.add_argument("--to", required=True)
    move.add_argument("--evidence", default="{}")
    move.add_argument("--expected-version", type=int)

    rebind = sub.add_parser("rebind-implementation")
    rebind.add_argument("--id", required=True)
    rebind.add_argument("--expected-old-sha", required=True)
    rebind.add_argument("--new-sha", required=True)
    rebind.add_argument("--reason", required=True)
    rebind.add_argument("--approval-ref", required=True)
    rebind.add_argument("--corrected-goal")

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
    elif args.command == "show-request":
        print(json.dumps(get_task_by_request_id(db_path, args.request_id), ensure_ascii=False, sort_keys=True))
    elif args.command == "rebind-implementation":
        from .engine import rebind_implementation_sha
        rebind_implementation_sha(
            db_path, args.id, args.expected_old_sha, args.new_sha,
            args.reason, args.approval_ref, args.corrected_goal,
        )
        print(json.dumps({"task_id": args.id, "implementation_sha": args.new_sha, "status": "REBOUND_WITH_CHIEF_AUDIT"}))
    elif args.command == "transition":
        task = get_task(db_path, args.id) if args.id else get_task_by_request_id(db_path, args.request_id)
        task_id = task["id"]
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
            db_path, task_id, args.to, role, actor, evidence,
            expected_version=args.expected_version,
        )
        print(json.dumps({"task_id": task_id, "stage": args.to, "version": version}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
