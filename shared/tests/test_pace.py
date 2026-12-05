import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shared import pace


class QuotaError(Exception):
    def __init__(self, text):
        super().__init__(text)
        self.code = 429


class PaceTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "pace.json"
        self.enterContext(patch.dict(os.environ, {"LLM_MAX_CALLS_PER_MINUTE": "2", "LLM_PACE_FILE": str(self.state)}))

    def test_off_by_default(self):
        with patch.dict(os.environ, {"LLM_MAX_CALLS_PER_MINUTE": ""}):
            self.assertFalse(pace.enabled())
            self.assertEqual(pace.extra_wait(), 0)

    def test_a_full_minute_waits_for_the_oldest_slot(self):
        clock = [1000.0]
        slept = []

        def sleep(seconds):
            slept.append(seconds)
            clock[0] += seconds

        with patch.object(pace.time, "time", lambda: clock[0]), patch.object(pace.time, "sleep", sleep):
            pace._reserve()
            pace._reserve()          # two calls fit in the window
            self.assertEqual(slept, [])
            pace._reserve()          # the third waits until the first is a minute old
        self.assertAlmostEqual(sum(slept), 60.2, places=1)

    def test_minute_limit_is_retried_after_the_delay_google_asks_for(self):
        answers = [QuotaError("Please retry in 12.5s. PerMinute"), "reply"]

        def call():
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with patch.object(pace, "_reserve", lambda: None), patch.object(pace.time, "sleep") as sleep:
            self.assertEqual(pace._paced(call)(), "reply")
        sleep.assert_called_once_with(13.5)

    def test_daily_limit_stops_at_once_and_leaves_a_marker_for_the_report(self):
        def call():
            raise QuotaError("quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier")

        with patch.object(pace, "_reserve", lambda: None), patch.object(pace.time, "sleep") as sleep:
            with self.assertRaises(pace.DailyQuotaReached):
                pace._paced(call)()
        sleep.assert_not_called()
        self.assertTrue(pace.daily_quota_marker().exists())

    def test_high_demand_is_retried_after_a_short_wait(self):
        busy = QuotaError("503 UNAVAILABLE high demand")
        busy.code = 503
        answers = [busy, "reply"]

        def call():
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with patch.object(pace, "_reserve", lambda: None), patch.object(pace.time, "sleep") as sleep:
            self.assertEqual(pace._paced(call)(), "reply")
        sleep.assert_called_once_with(5.0)

    def test_other_errors_are_not_retried(self):
        def call():
            raise ValueError("bad request")

        with patch.object(pace, "_reserve", lambda: None):
            with self.assertRaises(ValueError):
                pace._paced(call)()


if __name__ == "__main__":
    unittest.main()
