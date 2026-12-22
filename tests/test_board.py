import unittest

from tools.board import blockers


class BoardEvidenceTests(unittest.TestCase):
    def test_empty_board_even_if_drc_passed(self):
        self.assertEqual(blockers(expected=4, imported=0, strict_drc=True,
                                  unconnected=0), ["component_count"])

    def test_completed_job_with_open_nets(self):
        self.assertEqual(blockers(expected=4, imported=4, strict_drc=False,
                                  unconnected=2), ["strict_drc", "connectivity"])

    def test_no_implicit_zero(self):
        self.assertEqual(blockers(expected=0, imported=0, strict_drc=None,
                                  unconnected=False),
                         ["missing_reference", "strict_drc", "connectivity"])

    def test_consistent_counts(self):
        self.assertEqual(blockers(expected=9, imported=9, strict_drc=True,
                                  unconnected=0), [])
