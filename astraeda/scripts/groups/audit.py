"""Exact copper identity plus limited point-to-point geometry. No SI verdict."""
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from math import dist, gcd, isfinite

from .escape import Copper, Via, clear


def ticks(raw, scale):
    """Convert an exact decimal to integer ticks. Never round to pass a check."""
    if type(scale) is not int or scale <= 0 or not isinstance(raw, (str, int, float, Decimal)):
        raise ValueError("unknown scale or coordinate")
    try:
        value = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValueError("invalid coordinate") from exc
    if not value.is_finite():
        raise ValueError("nonfinite coordinate")
    num, den = value.as_integer_ratio()
    result, remainder = divmod(num * scale, den)
    if remainder:
        raise ValueError("insufficient coordinate precision")
    return result


def _key(order, objects):
    """Signed interval events on each supporting line. Multiplicity matters."""
    if not order or len(set(order)) != len(order):
        raise ValueError("layer map")
    events = Counter()
    for obj in objects:
        if not obj.net:
            raise ValueError("missing copper net")
        if isinstance(obj, Via):
            first, last = sorted(order.index(layer) for layer in obj.span)
            if (first == last or not all(type(t) is int for t in (*obj.at, obj.drill, obj.diameter))
                    or not (0 < obj.drill < obj.diameter)):
                raise ValueError("via span or size")
            events[("via", obj.net, tuple(obj.at), obj.drill, obj.diameter, first, last)] += 1
        elif isinstance(obj, Copper) and obj.kind == "track" and obj.layer in order:
            a, b = sorted((tuple(obj.a), tuple(obj.b)))
            dx, dy = b[0]-a[0], b[1]-a[1]
            scale = gcd(dx, dy)
            if not scale:
                raise ValueError("degenerate copper")
            key = ("line", obj.net, obj.layer, obj.width, dx//scale, dy//scale,
                   (dx*a[1]-dy*a[0])//scale)
            events[key, a] += 1
            events[key, b] -= 1
        else:
            raise ValueError("unsupported copper")
    return {k: v for k, v in events.items() if v}


def audit_batch(order, previous, intended, observed, scope):
    """Intended is the complete frozen target including retained copper."""
    previous, intended, observed = map(list, (previous, intended, observed))
    if not scope or not set(scope) <= {o.net for o in intended}:
        raise ValueError("empty or missing target scope")
    frozen = lambda rows: _key(order, (o for o in rows if o.net not in scope))
    if frozen(previous) != frozen(intended):
        raise ValueError("scope changed outside target")
    wanted, actual = _key(order, intended), _key(order, observed)
    if wanted != actual:
        changed = next(k for k in wanted.keys() | actual.keys() if wanted.get(k) != actual.get(k))
        raise ValueError(f"identity mismatch: {changed}")
    # Compare coverage on every elementary interval, including old target copper.
    old = _key(order, previous)
    running = Counter()
    for k in sorted(set(old) | set(actual), key=lambda key: key[1] if len(key) == 2 else (0, 0)):
        delta = actual.get(k, 0) - old.get(k, 0)
        if k[0] == "via":
            if delta < 0:
                raise ValueError(f"protected via: {k[1]}")
        else:
            running[k[0]] += delta
            if running[k[0]] < 0:
                raise ValueError(f"protected trace: {k[0][1]}")


def measure(order, copper, net, start, end, z):
    """Follow one unbranched path. Contact nodes are (layer, x, y)."""
    items = [obj for obj in copper if obj.net == net]
    _key(order, items)
    graph = defaultdict(list)
    traces = [o for o in items if isinstance(o, Copper)]
    holes = [o for o in items if isinstance(o, Via)]

    def connect(a, b, length):
        graph[a].append((b, length))
        graph[b].append((a, length))

    for i, line in enumerate(traces):
        for other in traces[:i]:
            if line.layer != other.layer:
                continue
            shared = {line.a, line.b} & {other.a, other.b}
            if not shared:
                if not clear(line, other, 0, equality=False):
                    raise ValueError("ambiguous branch or overlap")
                continue
            x, y = next(iter(shared))
            (a, b), (c, d) = [(t.b if t.a == (x, y) else t.a) for t in (line, other)]
            if ((a-x)*(d-y) == (b-y)*(c-x) and (a-x)*(c-x)+(b-y)*(d-y) > 0):
                raise ValueError("overlap at trace junction")
        connect((line.layer, *line.a), (line.layer, *line.b), dist(line.a, line.b))

    barrels = []
    for via in holes:
        lo, hi = sorted(order.index(l) for l in via.span)
        for layer in order[lo:hi+1]:
            disk = Copper(net, layer, via.at, via.at, via.diameter, "hole")
            if any(not clear(disk, b, 0, equality=False) for b in barrels):
                raise ValueError("overlapping via barrels")
            barrels.append(disk)
            if any(via.at not in (t.a, t.b) and not clear(disk, t, 0, equality=False)
                   for t in traces):
                raise ValueError("ambiguous via contact")
        contacts = [node for node in graph if node[1:] == via.at and lo <= order.index(node[0]) <= hi]
        if len(contacts) != 2 or contacts[0][0] == contacts[1][0]:
            raise ValueError("ambiguous via branch")
        connect(*contacts, None)

    if start == end or {n for n, v in graph.items() if len(v) == 1} != {start, end}:
        raise ValueError(f"branch or missing endpoint: {net}")
    layers, plane, vertical = [start[0]], 0.0, 0
    seen = set()
    node = start
    while node != end:
        seen.add(node)
        choices = [(n, length) for n, length in graph[node] if n not in seen]
        if len(choices) != 1:
            raise ValueError("ambiguous branch")
        node, length = choices[0]
        if length is None:
            layers.append(node[0])
            vertical += 1
        else:
            plane += length
    if len(seen)+1 != len(graph) or len(graph) != len(items)+1:
        raise ValueError("detached branch or loop")
    total = plane
    if vertical:
        depths = [z.get(k) for k in order]
        if not all(type(x) in (int, float) and isfinite(x) for x in depths):
            total = None
        elif any(x >= y for x, y in zip(depths, depths[1:])):
            raise ValueError("invalid layer depths")
        else:
            total += sum(abs(z[a]-z[b]) for a, b in zip(layers, layers[1:]))
    return dict(net=net, plane=plane, total=total, layers=layers, vias=vertical)


def compare_group(positive, negative, data, *, pair_limit=None, group_limit=None,
                  delay_ps=None, budget_ps=None):
    """Relative to the mean of a differential strobe. Inputs use one distance unit.

    Optional delay_ps values must already include board, vias and package delay.
    The result assesses the supplied budget only. Never infer delays from length.
    """
    paths = [positive, negative, *data]
    names = [r["net"] for r in paths]
    if len(set(names)) != len(names):
        raise ValueError("distinct paths required")
    for limit in (pair_limit, group_limit, budget_ps):
        if limit is not None and (type(limit) not in (int, float) or not isfinite(limit) or limit < 0):
            raise ValueError("invalid budget")
    def valid(x):
        return type(x) in (int, float) and isfinite(x) and x >= 0

    def offsets(values):
        midpoint = (values[0]+values[1])/2
        return {k: v-midpoint for k, v in zip(names[2:], values[2:])}

    def verdict(values, limit):
        if limit is not None and values and all(valid(abs(v)) for v in values):
            return max(abs(x) for x in values) <= limit

    lengths = [p["total"] for p in paths]
    pair_delta = abs(lengths[0]-lengths[1]) if all(map(valid, lengths[:2])) else None
    relative = offsets(lengths) if all(map(valid, lengths)) else {}
    delays = [(delay_ps or {}).get(n) for n in names]
    timing = offsets(delays) if relative and all(map(valid, delays)) else {}
    return dict(pair_delta=pair_delta, pair_ok=verdict([pair_delta] if pair_delta is not None else [], pair_limit),
                same_transitions=positive["layers"] == negative["layers"] and positive["vias"] == negative["vias"],
                relative=relative, group_ok=verdict(list(relative.values()), group_limit),
                relative_ps=timing, timing_ok=verdict(list(timing.values()), budget_ps),
                impedance=None, return_path=None, coupling=None)


def native_objects(snapshot, order, unit, scale):
    """Decode the supported line/through-via subset of read_batch.js without rounding."""
    stack = snapshot["stack"]
    ids = [r["layerId"] for r in stack["layers"] if r["kind"] == "copper"]
    if not unit or stack["unit"] != unit or ids != list(order) or not ids:
        raise ValueError("unexpected stack or unit")

    def point(row, prefix):
        return tuple(ticks(row[prefix+axis], scale) for axis in ("X", "Y"))

    objects = [Copper(r["Net"], r["Layer"], point(r, "Start"), point(r, "End"),
                      ticks(r["LineWidth"], scale)) for r in snapshot["lines"]]
    for row in snapshot["vias"]:
        if type(row["ViaType"]) is not int or row["ViaType"] != 0:
            raise ValueError("unverified via span")
        objects.append(Via(row["Net"], point(row, ""), (ids[0], ids[-1]),
                           ticks(row["HoleDiameter"], scale), ticks(row["Diameter"], scale)))
    _key(order, objects)
    return objects
