import unittest

from astraeda.scripts.groups.escape import Copper, Via, Window, clear


class LocalGeometry(unittest.TestCase):
    def test_odd_diameter_boundary_and_frame(self):
        for shift in (0, 10**12, -10**12):
            for turn in (False, True):
                def pt(x, y):
                    return (shift-y, x) if turn else (x+shift, y)
                a = Copper("a", 6, pt(0, 0), pt(120, 0), 5)
                for offset, ok in ((8, False), (9, True), (10, True)):
                    b = Copper("b", 6, pt(80, offset), pt(80, offset+9), 9)
                    self.assertIs(clear(a, b, 2, equality=True), ok)
                    if offset == 9:
                        self.assertFalse(clear(a, b, 2, equality=False))
        with self.assertRaises(ValueError):
            Copper("x", 1, (0.1, 0), (1, 1), 2)

    def test_crossing_and_collinear(self):
        a = Copper("a", 1, (0, 0), (90, 90), 5)
        for b in [Copper("b", 1, (0, 90), (90, 0), 5),
                  Copper("b", 1, (40, 40), (120, 120), 4)]:
            self.assertFalse(clear(a, b, 2, equality=True))

    def test_full_span_no_via_and_duplicate_hole(self):
        layers = (10, 23, 14, 30, 56, 2)
        hole = Via("p", (11, 10), (10, 2), 3, 7)
        def ok(obs):
            w = Window(layers, {10, 2}, (0, 0, 30, 30), obs, 1,
                       equality=True, via=(10, 2, 3, 7))
            return w.accepts([hole])
        self.assertTrue(ok([]))
        self.assertFalse(ok([Copper("x", 56, (6, 10), (19, 10), 3)]))
        self.assertFalse(ok([hole]))
        self.assertFalse(ok([Copper("", 30, (8, 10), (14, 10), 6, "no_via")]))
        self.assertTrue(ok([Copper("", 30, (8, 10), (14, 10), 6, "no_track")]))

    def test_protected_pair_trial(self):
        # A closed U leaves the adjacent pad exactly one exit to the east.
        walls = [Copper("", 7, (-16, y), (3, y), 2) for y in (-4, 4)]
        walls.append(Copper("", 7, (-4, -4), (-4, 4), 2))
        w = Window((7, 5), {7}, (-40, -40, 40, 40), walls, 1, equality=True)
        def pair(y):
            return [Copper(net, 7, (x, y), (x, 23), 2) for net, x in (("P", 6), ("N", 12))]
        requests = {"A9": ("x", 7, (0, 0), 2)}
        alone = w.guard([], requests, step=2, radius=6)
        plain = w.guard(pair(0), requests, step=2, radius=6)
        safe = w.guard(pair(9), requests, step=2, radius=6)
        self.assertEqual([r["lost"] for r in (alone, plain, safe)], [[], ["A9"], []])
        self.assertFalse(plain["eligible"])
        self.assertGreater(safe["after"]["A9"]["edge"], 0)
        self.assertTrue(safe["eligible"])
        self.assertFalse(w.accepts([pair(0)[0], Copper("N", 7, (6, 6), (22, 6), 2)]))

    def test_finite_window_unknown_and_landing(self):
        w = Window((1, 2), {1, 2}, (-17, -17, 17, 17), [], 1,
                   via=(1, 2, 2, 4), equality=True)
        query = {"b": ("B", 1, (0, 0), 2)}
        trial = w.guard([], query, step=4, radius=7)
        self.assertTrue(trial["unknown"])
        self.assertFalse(trial["eligible"])
        self.assertGreater(trial["before"]["b"]["via"], 0)
        with self.assertRaises(ValueError):
            w.guard([], query, step=4, radius=0)
        self.assertFalse(w.accepts([Copper("a", 1, (0, 0), (17, 1), 1)]))
