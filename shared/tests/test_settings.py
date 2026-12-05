"""Settings come from the environment, else from a file named by <NAME>_FILE (how Docker passes secrets)."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shared.arcade import setting


class SettingTests(unittest.TestCase):
    def test_a_secret_can_come_from_a_file(self):
        with TemporaryDirectory() as folder:
            secret = Path(folder) / "JWT_SECRET"
            secret.write_text("from-the-file\n")
            with patch.dict(os.environ, {"JWT_SECRET": "", "JWT_SECRET_FILE": str(secret)}):
                self.assertEqual(setting("JWT_SECRET"), "from-the-file")
            with patch.dict(os.environ, {"JWT_SECRET": "from-the-env", "JWT_SECRET_FILE": str(secret)}):
                self.assertEqual(setting("JWT_SECRET"), "from-the-env")
            with patch.dict(os.environ, {"JWT_SECRET": "", "JWT_SECRET_FILE": str(Path(folder) / "missing")}):
                self.assertEqual(setting("JWT_SECRET", "default"), "default")
                with self.assertRaises(RuntimeError):
                    setting("JWT_SECRET")

    def test_thinking_is_off_by_default_or_minimal_on_gemini_3(self):
        from shared.arcade import thinking

        with patch.dict(os.environ, {"LLM_THINKING_BUDGET": ""}):
            self.assertEqual(thinking("gemini-2.5-flash"), {"thinking_budget": 0})
            self.assertEqual(thinking("gemini-3.5-flash-lite"), {"thinking_level": "minimal"})
        with patch.dict(os.environ, {"LLM_THINKING_BUDGET": "-1"}):
            self.assertEqual(thinking("gemini-2.5-flash"), {"thinking_budget": -1})
            self.assertEqual(thinking("gemini-3.5-flash-lite"), {})


if __name__ == "__main__":
    unittest.main()
