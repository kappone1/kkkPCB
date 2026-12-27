import unittest

from astraeda.scripts.groups.jobs import resume, options, inspect_batch


class Recovery(unittest.TestCase):
    def setUp(self):
        self.context = dict(project="p", document="d", session="s", board="base1",
                            inputs="frozen pins", rules="r", scope="batch1", version="editor v")
        self.active = dict(self.context, jobId="1")
        self.done = dict(jobId="1", state="completed", progress=100)

    def test_config_enforces_scope(self):
        self.assertEqual(options(["A", "B", "C"], ["B"], [1, 9, 2], [1, 2]),
                         {"RoutingNets": ["B"], "ignoreNets": ["A", "C"], "optimization": 1,
                          "layers": [1, 2], "existingPrimitiveMode": "keep"})
        for nets, layers in [([], [1]), (["X"], [1]), (["A"], [3]), (["A"], [])]:
            with self.assertRaises(ValueError):
                options(["A"], nets, [1, 2], layers)

    def test_no_implicit_restart(self):
        def decide(reply, **changes):
            return resume(self.active, dict(self.context, **changes), reply)
        self.assertEqual(decide(self.done), "inspect_missing_partial")
        self.assertEqual(decide(dict(self.done, partial=False)), "inspect_saved_board")
        self.assertEqual(decide(dict(self.done, partial=True)), "quarantine")
        self.assertEqual(decide(dict(self.done, state="running")), "poll")
        for status in ["failed", "canceled", "cancelled"]:
            self.assertEqual(decide(dict(self.done, state=status)), "quarantine")
        for field in self.context:
            self.assertEqual(decide(self.done, **{field: "other"}), "reconcile")
        for status in [None, {}, dict(self.done, jobId="other"), dict(self.done, progress=99)]:
            self.assertEqual(decide(status), "reconcile")
        self.assertEqual(resume({}, {}, {}), "reconcile")

    def test_partial_board_is_not_full(self):
        current = dict(air=[dict(net="Y")], clear=False,
                       detail=dict(totalCount=1, failedItems=0, violations=[dict(errorType="No Connection")]))
        report = inspect_batch(current, {"X"})
        self.assertEqual((report["inside"], report["outside"], report["board_clear"]), (0, 1, False))
        self.assertEqual(inspect_batch(current, {"Y"})["inside"], 1)
        for obj in [dict(current, air=[{}]), dict(current, detail={}), dict(current, clear=1),
                    dict(current, detail=dict(current["detail"], totalCount=0))]:
            with self.assertRaises(ValueError):
                inspect_batch(obj, {"X"})
