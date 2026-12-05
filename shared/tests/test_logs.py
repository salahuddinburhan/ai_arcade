"""Structured logs: JSON lines, request IDs, daily rotation, and nothing secret ever written."""

import io
import json
import logging
from logging.handlers import TimedRotatingFileHandler
import unittest

from shared import logs

JWT = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"


class LogTests(unittest.TestCase):
    def setUp(self):
        self.stream = io.StringIO()
        handler = logging.StreamHandler(self.stream)
        handler.setFormatter(logs.JsonLines())
        logger = logging.getLogger("arcade")
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        logger.setLevel(logging.INFO)

    def lines(self):
        return [json.loads(line) for line in self.stream.getvalue().splitlines()]

    def test_secrets_are_removed_from_log_lines(self):
        logs.log_event("auth_failed", logging.WARNING, password="hunter2-long-password", token=JWT, reason=JWT,
                       email="player@example.com", status=401)
        logging.getLogger("arcade").warning("login for player@example.com with password=hunter2-long-password "
                                            "token %s hash $argon2id$v=19$m=65536,t=3,p=4$abc$def key AIzaSyA1234567890abcdefghij", JWT)
        text = self.stream.getvalue()
        for secret in ("hunter2-long-password", JWT, "eyJ", "player@example.com", "$argon2", "AIzaSy"):
            self.assertNotIn(secret, text)
        event, message = self.lines()
        self.assertNotIn("password", event)                 # not an allowed field: dropped
        self.assertNotIn("email", event)
        self.assertEqual(event["reason"], "[jwt]")          # an allowed field, but the JWT is scrubbed
        self.assertEqual(event["status"], 401)
        self.assertEqual(message["event"], "log")

    def test_request_id_is_kept_or_made(self):
        good = logs.new_request_id()
        self.assertEqual(logs.clean_request_id(good), good)
        for bad in (None, "", "req_123", "req_" + "g" * 32, good + "\nforged", "anything"):
            self.assertIsNone(logs.clean_request_id(bad))

    def test_every_line_is_json_with_service_level_event_and_request_id(self):
        logs.log_event("game_finished", game="quiz", game_id="abc", outcome="won", prompt="the whole prompt")
        (line,) = self.lines()
        for key in ("time", "service", "level", "event", "request_id"):
            self.assertIn(key, line)
        self.assertNotIn("prompt", line)

    def test_log_files_rotate_daily_and_keep_seven(self):
        root = logging.getLogger()
        saved = root.handlers[:]
        self.addCleanup(setattr, root, "handlers", saved)
        root.handlers = []
        import os
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"LOG_DIR": folder}):
            logs.setup("testsvc")
            files = [handler for handler in root.handlers if isinstance(handler, TimedRotatingFileHandler)]
            self.assertEqual(len(files), 1)
            self.assertEqual((files[0].when, files[0].backupCount, files[0].utc), ("MIDNIGHT", 7, True))
            self.assertTrue(files[0].baseFilename.endswith("testsvc.log"))
            for handler in root.handlers:
                handler.close()


if __name__ == "__main__":
    unittest.main()
