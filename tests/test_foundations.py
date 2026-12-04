import time
import unittest
from unittest.mock import patch

from shared.arcade import is_fake, llm_settings, setting
from shared.fake_model import fake_reply
from shared.recorder import record


class FoundationTests(unittest.TestCase):
    def test_fake_mode_needs_no_key_and_replies_are_isolated(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertTrue(is_fake())
            self.assertEqual(llm_settings()["LLM_API_KEY"], "")
            recipe = fake_reply("kitchen")
            recipe["ingredients"].clear()
            self.assertTrue(fake_reply("kitchen")["ingredients"])
            self.assertEqual(fake_reply("mystery"), fake_reply("mystery"))

    def test_missing_required_setting_names_it(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "REQUIRED_FOR_TEST"):
                setting("REQUIRED_FOR_TEST")

    def test_model_call_records_outcome_and_usage(self):
        entry = record("quiz", "contestant", time.time(), 11, 3, "fake", run=1)
        self.assertEqual((entry["run"], entry["input_tokens"], entry["outcome"]), (1, 11, "ok"))
        self.assertGreaterEqual(entry["latency_s"], 0)
