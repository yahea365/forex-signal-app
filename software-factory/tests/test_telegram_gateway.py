import tempfile
import unittest
from unittest.mock import patch

from telegram_gateway import handle_update, parse_create
from factory_core import FactoryLedger


class TelegramGatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = FactoryLedger(
            self.temp.name + "/factory.sqlite3",
            self.temp.name + "/workspace",
        )

    def tearDown(self):
        self.temp.cleanup()

    def update(self, text, chat="123", message="9"):
        return {"message": {"chat": {"id": int(chat)}, "message_id": int(message), "text": text}}

    def test_create_parses_and_enqueues(self):
        manifest = parse_create("/factory create demo | Demo app | Build a demo", "123", "9")
        task = self.ledger.create_task(manifest)
        self.assertEqual(task["state"], "queued")
        self.assertEqual(task["project_id"], "demo")

    def test_wrong_chat_rejected_without_send(self):
        with patch("telegram_gateway.telegram_send") as send:
            reply = handle_update(
                self.update("/factory create x | title | goal", "999"),
                allowed_chat="123", token="secret", ledger=self.ledger,
            )
            self.assertIn("مجاز", reply)
            send.assert_not_called()

    def test_idempotent_update(self):
        with patch("telegram_gateway.telegram_send"):
            first = handle_update(
                self.update("/factory create demo | title | goal"),
                allowed_chat="123", token="secret", ledger=self.ledger,
            )
            second = handle_update(
                self.update("/factory create demo | title | goal"),
                allowed_chat="123", token="secret", ledger=self.ledger,
            )
            self.assertEqual(first, second)

    def test_invalid_project_id_rejected(self):
        with self.assertRaises(ValueError):
            parse_create("/factory create ../bad | title | goal", "123", "1")


if __name__ == "__main__":
    unittest.main()
