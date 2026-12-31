"""Minimal secure Telegram webhook intake for the Software Factory.

Configure TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_WEBHOOK_SECRET,
FACTORY_DB and FACTORY_WORKSPACE via the deployment secret manager.
Only the configured chat may submit structured /factory create commands.
No user-provided shell commands are executed.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from factory_core import FactoryLedger, TaskManifest

MAX_BODY = 64 * 1024
PROJECT_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def telegram_send(token: str, chat_id: str, text: str) -> dict[str, Any]:
    payload = json.dumps({"chat_id": chat_id, "text": text[:4000]}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload, headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        data = json.loads(response.read(32_000))
    if not data.get("ok"):
        raise RuntimeError("Telegram sendMessage rejected request")
    return data


def parse_create(text: str, chat_id: str, message_id: str) -> TaskManifest:
    """Format: /factory create PROJECT_ID | TITLE | GOAL"""
    parts = text.strip().split("|", 2)
    if len(parts) != 3:
        raise ValueError("فرمت: /factory create شناسه | عنوان | شرح پروژه")
    first = parts[0].strip()\n    if not first.startswith("/factory create "):\n        raise ValueError("فرمت: /factory create شناسه | عنوان | شرح پروژه")\n    project_id = first[len("/factory create "):].strip()\n    title, goal = parts[1].strip(), parts[2].strip()
    if not PROJECT_RE.fullmatch(project_id):
        raise ValueError("شناسه پروژه فقط حروف انگلیسی، عدد، _ و - باشد.")
    return TaskManifest(
        project_id=project_id, title=title, goal=goal,
        workspace=f"projects/{project_id}",
        requester="telegram",
        idempotency_key=f"telegram:{chat_id}:{message_id}",
    ).validate()


def handle_update(update: dict[str, Any], *, allowed_chat: str,
                  token: str, ledger: FactoryLedger) -> str:
    message = update.get("message") or update.get("edited_message") or {}
    chat = message.get("chat") or {}
    chat_id = str(chat.get("id", ""))
    if chat_id != allowed_chat:
        return "⛔ این چت مجاز به ثبت پروژه نیست."
    text = str(message.get("text", "")).strip()
    if text == "/factory help":
        reply = ("فرمان‌های کارخانه:\n"
                 "/factory create شناسه | عنوان | شرح پروژه\n"
                 "/factory status شناسه‌وظیفه")
    elif text.startswith("/factory create "):
        manifest = parse_create(text, chat_id,
                                str(message.get("message_id", "")))
        task = ledger.create_task(manifest)
        reply = f"پروژه ثبت شد.\nTask: {task['id']}\nStatus: {task['state']}\nWorkspace: {task['workspace']}"
    elif text.startswith("/factory status "):
        task_id = text[len("/factory status "):].strip()
        try:
            task = ledger.get_task(task_id)
            reply = f"Task: {task['id']}\nProject: {task['project_id']}\nStatus: {task['state']}"
        except KeyError:
            reply = "وظیفه‌ای با این شناسه پیدا نشد."
    else:
        return "برای راهنما /factory help را بفرست."
    telegram_send(token, chat_id, reply)
    return reply


def make_handler(*, secret: str, allowed_chat: str, token: str,
                 ledger: FactoryLedger):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/telegram/webhook":
                self.send_error(404)
                return
            if self.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
                self.send_error(403)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if size < 1 or size > MAX_BODY:
                    self.send_error(413)
                    return
                update = json.loads(self.rfile.read(size))
                if not isinstance(update, dict):
                    raise ValueError("update must be an object")
                handle_update(update, allowed_chat=allowed_chat, token=token, ledger=ledger)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            except (ValueError, KeyError, json.JSONDecodeError):
                self.send_error(400, "Invalid update or command")
            except Exception:
                # Do not leak bot tokens, request bodies or internal paths to HTTP clients.
                self.send_error(502, "Telegram delivery or factory intake failed")

        def log_message(self, fmt, *args):
            # Keep webhook payloads and user messages out of logs.
            return
    return Handler


def main():
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    secret = os.environ["TELEGRAM_WEBHOOK_SECRET"]
    db = os.environ.get("FACTORY_DB", "software-factory/data/factory.sqlite3")
    root = os.environ.get("FACTORY_WORKSPACE", "software-factory")
    ledger = FactoryLedger(db, root)
    host = os.environ.get("FACTORY_GATEWAY_HOST", "127.0.0.1")
    port = int(os.environ.get("FACTORY_GATEWAY_PORT", "8092"))
    server = ThreadingHTTPServer((host, port), make_handler(
        secret=secret, allowed_chat=chat_id, token=token, ledger=ledger))
    server.serve_forever()


if __name__ == "__main__":
    main()
