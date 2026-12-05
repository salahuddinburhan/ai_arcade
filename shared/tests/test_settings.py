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


if __name__ == "__main__":
    unittest.main()
