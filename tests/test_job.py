import unittest

from tools.job import classify


class NativePollTests(unittest.TestCase):
    def poll(self, **fields):
        return classify({"ok": True, "value": fields})

    def test_transport(self):
        for item in (None, {}, {"ok": False}, {"ok": 1}):
            self.assertEqual(classify(item), "call_failed")

    def test_incomplete_evidence(self):
        for item in ({}, {"state": "completed", "progress": 100},
                     {"state": "completed", "partial": False, "progress": 99}):
            self.assertEqual(self.poll(**item), "unknown")

    def test_progress_is_not_completion(self):
        self.assertEqual(self.poll(state="running", progress=100), "pending")
        for state in ("failed", "cancelled", "canceled"):
            self.assertEqual(self.poll(state=state, progress=100), "stopped")

    def test_partial(self):
        self.assertEqual(self.poll(state="completed", progress=100, partial=True),
                         "partial")

    def test_completed_job_only(self):
        self.assertEqual(self.poll(state="completed", progress=100, partial=False),
                         "completed")
