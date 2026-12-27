import unittest

from astraeda.scripts.groups.pins import allocate, check_pads


class Assignment(unittest.TestCase):
    def setUp(self):
        self.part = dict(order="logic-demo", package="array", source="synthetic pin table",
                         banks={"A": 1800, "B": 3300})
        self.pins = {
            k: dict(bank=bank, unit="IO", functions=["io", "clk"] if k == "A1" else ["io"],
                    directions=["out"], pair=pair, polarity=sign, byte="lane0", clock="sync0")
            for k, bank, pair, sign in [("A1", "A", "L", "+"), ("A2", "A", "L", "-"),
                                        ("B1", "B", "R", "+"), ("B2", "B", "R", "-"),
                                        ("A3", "A", "", "")]}
        self.bus = {
            "s": dict(function="io", bank="A", mv=1800, direction="out", net="select"),
            "p": dict(function="clk", bank="A", mv=1800, direction="out", net="clockP",
                      pair="sync", polarity="+", group="word"),
            "m": dict(function="io", bank="A", mv=1800, direction="out", net="clockN",
                      pair="sync", polarity="-", group="word")}
        self.args = self.part, self.pins, self.bus

    def test_dedicated_pair_and_generic(self):
        assignment = allocate(*self.args)
        self.assertEqual(assignment["signals"], {"s": "A3", "p": "A1", "m": "A2"})
        self.assertEqual(assignment["pins"]["B1"], [])
        self.assertFalse(assignment["vendor_validated"])

    def test_wrong_domain_and_fixed_conflict(self):
        self.bus["s"]["mv"] = 3300
        with self.assertRaisesRegex(ValueError, "no candidate: s"):
            allocate(*self.args)
        self.bus["s"].update(mv=1800, lock="A1")
        with self.assertRaisesRegex(ValueError, "conflict"):
            allocate(*self.args)

    def test_cross_bank_alias(self):
        self.bus["t"] = dict(self.bus["s"], bank="B", mv=3300)
        with self.assertRaisesRegex(ValueError, "domain"):
            allocate(*self.args)

    def test_no_reserved_or_wrong_pair(self):
        self.pins["A1"]["reserved"] = True
        with self.assertRaisesRegex(ValueError, "no candidate: p"):
            allocate(*self.args)
        self.pins["A1"].update(reserved=False, pair="other")
        with self.assertRaisesRegex(ValueError, "conflict"):
            allocate(*self.args)

    def test_unauthorized_and_authorized_multiplex(self):
        self.bus["s"].update(lock="A3", mode="run")
        self.bus["alt"] = dict(self.bus["s"], mode="debug")
        with self.assertRaisesRegex(ValueError, "conflict"):
            allocate(*self.args)
        result = allocate(*self.args, exclusions=[("debug", "run", "mode table 2")])
        self.assertEqual(sorted(result["pins"]["A3"]), ["alt", "s"])
        self.bus["alt"]["net"] = "other"
        with self.assertRaisesRegex(ValueError, "conflict"):
            allocate(*self.args, exclusions=[("debug", "run", "mode table 2")])

    def test_polarity_and_search_limit(self):
        with self.assertRaisesRegex(ValueError, "budget"):
            allocate(*self.args, budget=1)
        self.bus["m"]["polarity"] = "+"
        with self.assertRaisesRegex(ValueError, "pair"):
            allocate(*self.args)

    def test_multisection_multiple_physical_pads(self):
        board = [("U7", "PWR", "5", "a", "V"), ("U7", "PWR", "5", "b", "V"),
                 ("U7", "IO", "3", "c", "D")]
        check_pads(board, board[::-1])
        for change in (board[1:], board[-1:], board+[board[0]],
                       [(*board[0][:-1], "D"), *board[1:]]):
            with self.assertRaisesRegex(ValueError, "pad"):
                check_pads(board, change)

    def test_byte_and_clock_must_follow_group(self):
        for key in ("A1", "A2", "A3"):
            self.pins[key].update(byte="lo", clock="rising")
        self.bus["s"]["group"] = "word"
        self.assertEqual(allocate(*self.args)["signals"]["s"], "A3")
        for field in ("byte", "clock"):
            original = self.pins["A3"][field]
            self.pins["A3"][field] = "other"
            with self.assertRaisesRegex(ValueError, "conflict"):
                allocate(*self.args)
            self.pins["A3"][field] = original

    def test_group_evidence_must_be_present(self):
        for field in ("byte", "clock"):
            with self.subTest(field=field):
                for name in ("A1", "A2"):
                    self.pins[name].update(byte="lane0", clock="sync0")
                    del self.pins[name][field]
                with self.assertRaisesRegex(ValueError, "no candidate"):
                    allocate(*self.args)

    def test_package_identity_precedes_pad_count(self):
        from astraeda.scripts.groups.pins import check_device
        observed = dict(order=self.part["order"], package=self.part["package"])
        check_device(self.part, observed)
        for field in ("order", "package"):
            with self.assertRaisesRegex(ValueError, field):
                check_device(self.part, {**observed, field: "different"})

    def test_endpoint_binding_and_power_unit(self):
        from astraeda.scripts.groups.pins import bind
        solution = allocate(*self.args)
        pads = {"A1": ["a"], "A2": ["b"], "A3": ["c"]}
        supply = [("U4", "PWR", "C7", "s1", "VIO")]
        rows = bind("U4", self.pins, self.bus, solution, pads, supply)
        check_pads(rows, rows)
        with self.assertRaisesRegex(ValueError, "pad"):
            check_pads(rows, [r for r in rows if r[1] != "PWR"])
        with self.assertRaisesRegex(ValueError, "pad"):
            check_pads(rows, [(r, u, n, p, "clockP" if n == "A2" else net)
                              for r, u, n, p, net in rows])
        with self.assertRaisesRegex(ValueError, "map"):
            bind("U4", self.pins, self.bus, solution, {}, supply)
