"""Constrained assignment for one exact device and package. No vendor sign-off."""
from collections import Counter, defaultdict


def check_device(expected, actual):
    """Compare exact ordering and package IDs from independently resolved sources."""
    for field in ("order", "package"):
        value = expected.get(field)
        if not isinstance(value, str) or not value.strip() or actual.get(field) != value:
            raise ValueError(f"unconfirmed {field}")


def allocate(part, pins, signals, *, exclusions=(), budget=10000):
    """Return both sides of a feasible assignment, or fail without a partial map.

    Pin keys are physical numbers (including ball names). The board supplies
    authoritative bank voltages, function lists and group/pair constraints.
    Multiplexed uses must be on the same net in documented disjoint modes.
    """
    if not signals or not pins or not all(part.get(k) for k in ("order", "package", "source")):
        raise ValueError("missing device evidence")
    exclusive = {frozenset((x, y)) for x, y, evidence in exclusions
                 if x and y and x != y and evidence and str(evidence).strip()}
    occupied = {k: [] for k in pins}
    choices, supply, assignment = {}, {}, {}
    pairs = defaultdict(list)
    for key, s in signals.items():
        if not all(s.get(k) for k in ("net", "bank", "function", "direction")):
            raise ValueError(f"missing requirement: {key}")
        domain = (s["bank"], s["mv"])
        if supply.setdefault(s["net"], domain) != domain:
            raise ValueError(f"domain alias: {s['net']}")
        if type(s["mv"]) is not int or s["mv"] <= 0 or part["banks"].get(s["bank"]) != s["mv"]:
            raise ValueError(f"no candidate: {key} (bank voltage)")
        if s.get("pair"):
            pairs[s["pair"]].append(key)
        elif s.get("polarity"):
            raise ValueError(f"missing pair: {key}")
        choices[key] = []
        for number, p in pins.items():
            if not all(isinstance(p[k], (tuple, list, set)) for k in ("functions", "directions")):
                raise ValueError(f"unresolved capabilities: {number}")
            if (p.get("reserved", False) or not p.get("unit") or
                    s.get("lock", number) != number or p["bank"] != s["bank"] or
                    s["function"] not in p["functions"] or s["direction"] not in p["directions"]):
                continue
            if s.get("group") and any(p.get(k) is None or not str(p[k]).strip()
                                      for k in ("byte", "clock")):
                continue
            if any(k in s and s[k] != p.get(k) for k in ("byte", "clock", "unit")):
                continue
            if s.get("pair") and (not p.get("pair") or p.get("polarity") != s.get("polarity")):
                continue
            choices[key].append(number)
        if not choices[key]:
            raise ValueError(f"no candidate: {key}")

    for name, keys in pairs.items():
        if (len(keys) != 2 or {signals[k].get("polarity") for k in keys} != {"+", "-"} or
                len({signals[k]["net"] for k in keys}) != 2 or
                len({signals[k]["bank"] for k in keys}) != 1):
            raise ValueError(f"invalid pair: {name}")

    def compatible(key, number):
        s, p = signals[key], pins[number]
        for other in occupied[number]:
            t = signals[other]
            if s["net"] != t["net"] or frozenset((s.get("mode"), t.get("mode"))) not in exclusive:
                return False
        if s.get("group"):
            for mate, chosen in assignment.items():
                if signals[mate].get("group") == s["group"]:
                    if any(p.get(field) != pins[chosen].get(field) for field in ("bank", "byte", "clock")):
                        return False
        if s.get("pair"):
            for mate in pairs[s["pair"]]:
                if mate in assignment and pins[assignment[mate]]["pair"] != p["pair"]:
                    return False
        return True

    def search():
        nonlocal budget
        if len(assignment) == len(signals):
            return True
        available = {k: [n for n in candidates if compatible(k, n)]
                     for k, candidates in choices.items() if k not in assignment}
        # Fail first, then prefer locked and paired signals on ties.
        key = min(available, key=lambda k: (len(available[k]), "lock" not in signals[k],
                                            not signals[k].get("pair"), k))
        for number in sorted(available[key]):
            budget -= 1
            if budget < 0:
                raise ValueError(f"search budget exhausted: {key}")
            assignment[key] = number
            occupied[number].append(key)
            if search():
                return True
            occupied[number].pop()
            del assignment[key]
        return False

    if not search():
        raise ValueError("pin conflict")
    return dict(signals=assignment, pins=occupied, vendor_validated=False)


def check_pads(expected, actual):
    """Compare (ref, unit, number, physical pad identity, net) with multiplicity."""
    def rows(items):
        result = Counter()
        seen = set()
        for item in items:
            ref, unit, number, identity, net = item
            if not all(item) or (ref, identity) in seen:
                raise ValueError(f"missing or duplicate pad: {ref}/{identity}")
            seen.add((ref, identity))
            result[tuple(item)] += 1
        if not result:
            raise ValueError("no pad evidence")
        return result

    a, b = rows(expected), rows(actual)
    if a != b:
        raise ValueError(f"pad mismatch: missing {list(a-b)[:1]}, extra {list(b-a)[:1]}")


def bind(ref, pins, signals, allocation, pad_ids, fixed):
    """Freeze mapped I/O plus independently specified power and other fixed pads."""
    rows = list(fixed)
    forward, reverse = allocation["signals"], allocation["pins"]
    if set(forward) != set(signals) or set(reverse) != set(pins):
        raise ValueError("incomplete pin map")
    if Counter((key, n) for n, keys in reverse.items() for key in keys) != Counter(forward.items()):
        raise ValueError("inconsistent reverse map")
    for number, keys in reverse.items():
        if not keys:
            continue
        nets = {signals[k]["net"] for k in keys}
        ids = pad_ids.get(number)
        if len(nets) != 1 or not ids or not isinstance(ids, (list, tuple)):
            raise ValueError(f"unresolved pad map: {number}")
        net = nets.pop()
        rows.extend((ref, pins[number]["unit"], number, identity, net) for identity in ids)
    check_pads(rows, rows)
    return rows
