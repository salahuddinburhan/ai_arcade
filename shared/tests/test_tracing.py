"""Tracing is a developer tool: off by default, and then it never even imports Langfuse."""

import os
import sys
import unittest
from unittest.mock import patch

from shared import tracing


class TracingTests(unittest.TestCase):
    def test_tracing_is_off_by_default_and_never_imports_langfuse(self):
        with patch.dict(os.environ, {"TRACING_ENABLED": ""}):
            self.assertFalse(tracing.enabled())
            self.assertEqual(tracing.langchain_callbacks(), [])
            tracing.instrument("crewai")
            with tracing.trace("kitchen job", session_id="g1") as span:
                self.assertIsNone(span)
        self.assertNotIn("langfuse", sys.modules)
        self.assertFalse(tracing._instrumented)

    def test_it_turns_on_only_when_asked(self):
        for value, expected in (("true", True), ("1", True), ("false", False), ("no", False)):
            with patch.dict(os.environ, {"TRACING_ENABLED": value}):
                self.assertEqual(tracing.enabled(), expected, value)


if __name__ == "__main__":
    unittest.main()
