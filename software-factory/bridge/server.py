from __future__ import annotations

import hmac
import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

BASE = Path("/home/imi-runner/imi-runtime/software-factory/bridge")
TOKEN_FILE = BASE / ".bridge-token"
DB = "/home/imi-runner/imi-runtime/software-factory/v2/data/factory.db"
MAX_BODY = 16_384

sys.path.insert(0, "/home/imi-runner/imi-runtime/software-factory/v2/current")
from software_factory_v2.engine import connect as engine_connect
from factory_api import (
    FactoryAPIError, approve_task, attach_agent_job, block_task,
    bootstrap_chief, cancel_task, create_factory_task, get_project_logs,
    get_task, list_projects, list_task_events, list_tasks,
    attach_worker_job, is_chief, migrate_multi_project_schema, record_agent_completion, register_chief, retry_task,
)


def initialize():
    engine_connect(DB).close()
    result = migrate_multi_project_schema(DB)
    print("bridge: schema_ready", json.dumps(result, sort_keys=True), flush=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "IMI-Factory-Bridge/2"

    def log_message(self, fmt, *args):
        print("bridge:", fmt % args, flush=True)

    def reply(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def authenticate(self):
        try:
            expected = TOKEN_FILE.read_text(encoding="utf-8").strip()
        except OSError:
            self.reply(503, {"error": "bridge_token_unavailable"})
            return False
        supplied = self.headers.get("Authorization", "")
        if not expected or not hmac.compare_digest(supplied, "Bearer " + expected):
            self.reply(401, {"error": "unauthorized"})
            return False
        return True

    def request_identity(self):
        return {
            "user_id": self.headers.get("X-Popebot-User-Id", ""),
            "channel": self.headers.get("X-Popebot-Channel", ""),
            "chat_id": self.headers.get("X-Popebot-Chat-Id", ""),
        }

    def read_json(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise FactoryAPIError("invalid_content_length", "invalid content length")
        if size < 1 or size > MAX_BODY:
            raise FactoryAPIError("invalid_body_size", "request body size is invalid", 413)
        raw = self.rfile.read(size)
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise FactoryAPIError("invalid_json", "request body must be valid JSON")
        if not isinstance(obj, dict):
            raise FactoryAPIError("invalid_manifest", "request body must be a JSON object")
        return obj

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/health":
            return self.reply(200, {"status": "ok", "service": "imi-factory-bridge", "api_version": 2})
        if not self.authenticate():
            return
        ident = self.request_identity()
        access = {"user_id": ident["user_id"], "channel": ident["channel"], "chat_id": ident["chat_id"]}
        try:
            if path == "/chief/status":
                return self.reply(200, {"is_chief": is_chief(**access)})
            if path == "/projects":
                return self.reply(200, {"projects": list_projects(DB, **access)})
            if path == "/tasks":
                query = parse_qs(parsed.query)
                project_id = query.get("project_id", [None])[0]
                limit = query.get("limit", ["50"])[0]
                return self.reply(200, {"tasks": list_tasks(DB, project_id, int(limit), **access)})
            parts = [unquote(x) for x in path.split("/") if x]
            if len(parts) == 2 and parts[0] == "tasks":
                return self.reply(200, {"task": get_task(DB, parts[1], **access)})
            if len(parts) == 3 and parts[0] == "tasks" and parts[2] == "events":
                return self.reply(200, {"events": list_task_events(DB, parts[1], **access)})
            if len(parts) == 3 and parts[0] == "tasks" and parts[2] == "logs":
                return self.reply(200, get_project_logs(DB, parts[1], **access))
            return self.reply(404, {"error": "not_found"})
        except FactoryAPIError as exc:
            return self.reply(exc.status, {"error": exc.code, "message": str(exc)})
        except (ValueError, TypeError):
            return self.reply(400, {"error": "invalid_query"})
        except Exception:
            traceback.print_exc()
            return self.reply(500, {"error": "factory_query_failed"})

    def do_POST(self):
        if not self.authenticate():
            return
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            obj = self.read_json()
            if path == "/intake":
                old_keys = {"operation", "scope", "request_id", "title", "goal"}
                allowed_keys = (
                    old_keys,
                    old_keys | {"project_id"},
                    old_keys | {"project_id", "repo_full_name"},
                )
                if set(obj) not in allowed_keys:
                    return self.reply(400, {"error": "manifest_schema_mismatch"})
                if obj.get("operation") != "create_task":
                    return self.reply(400, {"error": "operation_not_allowlisted"})
                project_id = obj.get("project_id", "imi")
                expected_scope = "IMI_ONLY" if str(project_id).lower() == "imi" else "FACTORY_PROJECT"
                if obj.get("scope") != expected_scope:
                    return self.reply(400, {"error": "scope_project_mismatch"})
                ident = self.request_identity()
                if not is_chief(**ident):
                    return self.reply(403, {"error": "chief_authorization_required", "message": "Chief authorization is required"})
                task, created = create_factory_task(
                    DB, request_id=obj.get("request_id"), project_id=project_id,
                    title=obj.get("title"), goal=obj.get("goal"),
                    repo_full_name=obj.get("repo_full_name"),
                    user_id=ident["user_id"], channel=ident["channel"], chat_id=ident["chat_id"],
                )
                return self.reply(202 if created else 200, {
                    "status": "accepted" if created else "duplicate",
                    "request_id": obj.get("request_id"),
                    "task": task,
                })
            if path == "/chief/bootstrap":
                if self.client_address[0] not in {"127.0.0.1", "172.18.0.1"}:
                    return self.reply(403, {"error": "local_bootstrap_only"})
                return self.reply(201, bootstrap_chief())
            if path == "/chief/register":
                ident = self.request_identity()
                result = register_chief(
                    obj.get("code", ""), ident["user_id"], ident["channel"], ident["chat_id"]
                )
                return self.reply(201, result)
            parts = [unquote(x) for x in path.split("/") if x]
            if len(parts) == 3 and parts[0] == "tasks":
                task_id, action = parts[1], parts[2]
                ident = self.request_identity()
                if action == "agent-job":
                    task = attach_agent_job(
                        DB, task_id, agent_job_id=obj.get("agent_job_id", ""),
                        branch=obj.get("branch", ""), user_id=ident["user_id"],
                        channel=ident["channel"], chat_id=ident["chat_id"],
                    )
                    return self.reply(200, {"task": task})
                if action == "worker-job":
                    task, duplicate = attach_worker_job(
                        DB, task_id, job_role=obj.get("job_role", ""),
                        agent_job_id=obj.get("agent_job_id", ""),
                        branch=obj.get("branch", ""),
                        repo_full_name=obj.get("repo_full_name", ""),
                        user_id=ident["user_id"], channel=ident["channel"],
                        chat_id=ident["chat_id"],
                    )
                    return self.reply(200 if duplicate else 202, {"task": task, "duplicate": duplicate})
                if action == "agent-completion":
                    task, duplicate = record_agent_completion(
                        DB, task_id,
                        agent_job_id=obj.get("agent_job_id", ""),
                        branch=obj.get("branch", ""),
                        repo_full_name=obj.get("repo_full_name", ""),
                        exit_code=obj.get("exit_code"),
                        job_role=obj.get("job_role", "implementation"),
                        base_branch=obj.get("base_branch", ""),
                        design_evidence=obj.get("design_evidence") is True,
                        head_sha=obj.get("head_sha", ""),
                        has_implementation_changes=obj.get("has_implementation_changes") is True,
                        pr_url=obj.get("pr_url", ""),
                        summary=obj.get("summary", ""),
                        error_message=obj.get("error_message", ""),
                        report=obj.get("report"),
                        test_run_url=obj.get("test_run_url", ""),
                    )
                    return self.reply(200 if duplicate else 202, {"task": task, "duplicate": duplicate})
                if action == "block":
                    task = block_task(
                        DB, task_id, user_id=ident["user_id"], channel=ident["channel"],
                        chat_id=ident["chat_id"], reason=obj.get("reason", ""),
                    )
                    return self.reply(200, {"task": task})
                if action == "cancel":
                    task = cancel_task(
                        DB, task_id, user_id=ident["user_id"], channel=ident["channel"],
                        chat_id=ident["chat_id"], reason=obj.get("reason", ""),
                        expected_version=obj.get("expected_version"),
                    )
                    return self.reply(200, {"task": task})
                if action == "retry":
                    task = retry_task(
                        DB, task_id, user_id=ident["user_id"], channel=ident["channel"],
                        chat_id=ident["chat_id"], reason=obj.get("reason", ""),
                        target_stage=obj.get("target_stage", "INTAKE"),
                        expected_version=obj.get("expected_version"),
                    )
                    return self.reply(200, {"task": task})
                if action == "approve":
                    task = approve_task(
                        DB, task_id, user_id=ident["user_id"], channel=ident["channel"],
                        chat_id=ident["chat_id"], approval_ref=obj.get("approval_ref", ""),
                        expected_version=obj.get("expected_version"),
                    )
                    return self.reply(200, {"task": task})
            return self.reply(404, {"error": "not_found"})
        except FactoryAPIError as exc:
            return self.reply(exc.status, {"error": exc.code, "message": str(exc)})
        except Exception:
            traceback.print_exc()
            return self.reply(500, {"error": "factory_request_failed"})


if __name__ == "__main__":
    initialize()
    ThreadingHTTPServer(("172.18.0.1", 8091), Handler).serve_forever()
