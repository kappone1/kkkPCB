import unittest

from astraeda.scripts.groups.escape import Copper, Via
from astraeda.scripts.groups.audit import audit_batch, measure, compare_group


class Readback(unittest.TestCase):
    def setUp(self):
        self.order = (1, 22, 37, 2)
        self.line = Copper("S", 1, (0, 0), (100, 0), 5)
        self.via = Via("S", (100, 0), (1, 2), 3, 7)
        self.other = Copper("D", 2, (0, 0), (100, 0), 3)

    def test_identity_and_split(self):
        want = [self.line, self.via]
        split = [Copper("S", 1, (100, 0), (55, 0), 5), Copper("S", 1, (55, 0), (0, 0), 5)]
        def verify(data):
            audit_batch(self.order, [], want, data, {"S"})
        verify([self.via, *split])
        for fault in (self.other, Copper("D", 1, (0, 0), (100, 0), 5),
                      Copper("S", 22, (0, 0), (100, 0), 5),
                      Copper("S", 1, (0, 0), (100, 0), 4)):
            with self.assertRaisesRegex(ValueError, "identity"):
                verify([fault, self.via])
        for v in (Via("S", (100, 0), (1, 37), 3, 7), Via("S", (100, 0), (1, 2), 2, 7)):
            with self.assertRaisesRegex(ValueError, "identity"):
                verify([self.line, v])
        with self.assertRaisesRegex(ValueError, "identity"):
            verify([self.via, *split, self.line])

    def test_frozen_and_missing_branch(self):
        spur = Copper("S", 1, (100, 0), (140, 40), 5)
        with self.assertRaisesRegex(ValueError, "scope"):
            audit_batch(self.order, [], [self.other], [self.other], {"S"})
        with self.assertRaisesRegex(ValueError, "protected"):
            audit_batch(self.order, [self.line], [spur], [spur], {"S"})
        with self.assertRaisesRegex(ValueError, "identity"):
            audit_batch(self.order, [], [self.line, spur], [self.line], {"S"})
        with self.assertRaisesRegex(ValueError, "branch"):
            measure(self.order, [self.line, spur], "S", (1, 0, 0), (1, 100, 0), {})

    def test_backtrack_is_not_extra_length(self):
        back = Copper("S", 1, (100, 0), (60, 0), 5)
        with self.assertRaisesRegex(ValueError, "overlap"):
            measure(self.order, [self.line, back], "S", (1, 0, 0), (1, 60, 0), {})

    def test_barrel_touches_unrelated_run(self):
        # One continuous chain on paper, with a through barrel on the middle segment.
        path = [self.line, self.via, Copper("S", 2, (100, 0), (150, 0), 5),
                Via("S", (150, 0), (1, 2), 3, 7),
                Copper("S", 22, (150, 0), (40, 0), 5)]
        with self.assertRaisesRegex(ValueError, "via"):
            measure(self.order, path, "S", (1, 0, 0), (22, 40, 0), {})

    def test_effective_via_length(self):
        tail = Copper("S", 37, (100, 0), (160, 0), 5)
        args = self.order, [self.line, self.via, tail], "S", (1, 0, 0), (37, 160, 0)
        route = measure(*args, {1: 0, 22: 10, 37: 30, 2: 45})
        self.assertEqual((route["plane"], route["total"], route["layers"]), (160, 190, [1, 37]))
        self.assertIsNone(measure(*args, {})["total"])
        with self.assertRaisesRegex(ValueError, "branch"):
            measure(*args[:1], [self.line, tail], *args[2:], {})

    def test_pair_vs_data(self):
        def path(net, length):
            return measure(self.order, [Copper(net, 1, (0, 0), (length, 0), 1)],
                           net, (1, 0, 0), (1, length, 0), {})
        def result(negative, data, **options):
            return compare_group(path("P", 100), path("N", negative), [path("D", data)],
                                 pair_limit=2, group_limit=5, **options)
        old, new = result(110, 105), result(100, 140)
        self.assertFalse(old["pair_ok"])
        self.assertTrue(old["group_ok"])
        self.assertTrue(new["pair_ok"])
        self.assertFalse(new["group_ok"])
        self.assertIsNone(new["timing_ok"])
        ps = dict(P=100, N=102, D=110)
        self.assertFalse(result(100, 101, delay_ps=ps, budget_ps=5)["timing_ok"])
        self.assertTrue(result(100, 101, delay_ps=ps, budget_ps=10)["timing_ok"])
        with self.assertRaisesRegex(ValueError, "distinct"):
            compare_group(path("P", 10), path("P", 10), [path("D", 12)])

    def test_clock_unknown_cannot_close_timing(self):
        def path(name, length):
            return dict(net=name, total=length, vias=1, layers=[1, 2])
        result = compare_group(path("P", None), path("N", 10), [path("D", 11)],
                               delay_ps={"P": 4, "N": 4, "D": 5}, budget_ps=3)
        self.assertIsNone(result["pair_ok"])
        self.assertIsNone(result["timing_ok"])

    def test_native_scale_no_rounding(self):
        from astraeda.scripts.groups.audit import ticks
        self.assertEqual(ticks("-102.0001", 10000), -1020001)
        for raw in (0.000001, "99.99970000000002", float("inf"), True):
            with self.assertRaises(ValueError):
                ticks(raw, 10000)

    def test_native_objects(self):
        from astraeda.scripts.groups.audit import native_objects
        d = dict(stack=dict(unit="mil", layers=[dict(kind="copper", layerId=i)
                                                for i in self.order]),
                 lines=[dict(Net="S", Layer=1, StartX=0, StartY=0, EndX=1, EndY=0, LineWidth=.05)],
                 vias=[dict(Net="S", X=1, Y=0, Diameter=.07, HoleDiameter=.03, ViaType=0)])
        self.assertEqual(native_objects(d, self.order, "mil", 100), [self.line, self.via])
        for order, unit in [(self.order, "mm"), ((1, 2), "mil")]:
            with self.assertRaisesRegex(ValueError, "stack"):
                native_objects(d, order, unit, 100)
        d["vias"][0]["ViaType"] = 1
        with self.assertRaisesRegex(ValueError, "span"):
            native_objects(d, self.order, "mil", 100)
