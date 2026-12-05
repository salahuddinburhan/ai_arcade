"""Every test named in HARNESS.md and PRODUCTION.md exists, and their tables have no empty cell."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


def defined_tests():
    names = set()
    for folder in ("gateway", "mystery", "kitchen", "quiz", "shared"):
        for path in (ROOT / folder).rglob("test*.py"):
            if ".venv" not in path.parts:
                names |= set(re.findall(r"def (test_\w+)", path.read_text(encoding="utf-8")))
    return names


class DocTests(unittest.TestCase):
    def test_every_named_test_exists(self):
        tests = defined_tests()
        for doc in ("HARNESS.md", "PRODUCTION.md"):
            named = set(re.findall(r"`(test_\w+)`", (ROOT / doc).read_text(encoding="utf-8")))
            self.assertTrue(named, doc)
            self.assertEqual(sorted(named - tests), [], doc)

    def test_no_table_cell_is_empty(self):
        for doc in ("HARNESS.md", "PRODUCTION.md"):
            text = (ROOT / doc).read_text(encoding="utf-8")
            text = text.split("**Real-model evidence.**")[0]    # filled in after the real-model run
            for line in text.splitlines():
                if line.startswith("|") and not set(line) <= set("|-: "):
                    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                    self.assertTrue(all(cells), f"{doc}: {line[:80]}")


if __name__ == "__main__":
    unittest.main()
