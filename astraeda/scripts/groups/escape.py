"""Finite local fan-out search on integer coordinates. No editor writes."""
from collections import deque
from dataclasses import dataclass


def _point(p):
    if len(p) != 2 or any(type(x) is not int for x in p):
        raise ValueError("exact integer coordinate required")


@dataclass(frozen=True)
class Copper:
    net: str
    layer: int
    a: tuple
    b: tuple
    width: int
    kind: str = "track"  # a == b for a disk

    def __post_init__(self):
        _point(self.a)
        _point(self.b)
        if type(self.width) is not int or self.width <= 0:
            raise ValueError("positive integer diameter required")
        if self.kind not in {"track", "pad", "hole", "no_track", "no_via", "block"}:
            raise ValueError("unsupported obstacle")


@dataclass(frozen=True)
class Via:
    net: str
    at: tuple
    span: tuple
    drill: int
    diameter: int


def _cross(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def _distance2(p, seg):
    # Squared point-to-segment distance as numerator / denominator.
    a, b = seg.a, seg.b
    dx, dy = b[0]-a[0], b[1]-a[1]
    size = dx*dx + dy*dy
    t = (p[0]-a[0])*dx + (p[1]-a[1])*dy
    if 0 < t < size:
        return _cross(a, b, p)**2, size
    end = a if t <= 0 else b
    return (p[0]-end[0])**2 + (p[1]-end[1])**2, 1


def clear(a, b, gap, *, equality):
    """Separation of two round-ended strokes, counting full diameters."""
    if type(gap) is not int or gap < 0 or type(equality) is not bool:
        raise ValueError("unknown clearance policy")
    if a.layer != b.layer:
        return True
    if all(_cross(s.a, s.b, t.a)*_cross(s.a, s.b, t.b) < 0 for s, t in ((a, b), (b, a))):
        return False
    limit = (a.width + b.width + 2*gap)**2
    for s, t in ((a, b), (b, a)):
        for point in (s.a, s.b):
            n, d = _distance2(point, t)
            if 4*n < limit*d or (not equality and 4*n == limit*d):
                return False
    return True


class Window:
    """Rectangular legal region with a single conservative clearance envelope.

    'via' optionally gives one permitted (first, last, drill, diameter) style.
    Obstacles can include fixed pads, routes, vias and keepouts. Never infer
    legal space where the caller has not resolved all applicable obstacles.
    """
    def __init__(self, order, signal, bounds, obstacles, gap, *, equality, via=None):
        if not order or len(order) != len(set(order)) or not signal or not set(signal) <= set(order):
            raise ValueError("layer map")
        if type(gap) is not int or gap < 0 or type(equality) is not bool:
            raise ValueError("clearance policy")
        if len(bounds) != 4 or not all(type(x) is int for x in bounds):
            raise ValueError("bounds")
        self.order, self.signal, self.bounds = tuple(order), set(signal), bounds
        self.gap, self.equality, self.via = gap, equality, via
        self.fixed = tuple(s for obj in obstacles for s in self._expand(obj))
        if via:
            self._expand(Via("", (0, 0), via[:2], *via[2:]))

    def _expand(self, item):
        if isinstance(item, Copper):
            if item.layer not in self.order:
                raise ValueError("unknown obstacle layer")
            return (item,)
        if not isinstance(item, Via) or type(item.drill) is not int or not 0 < item.drill < item.diameter:
            raise ValueError("invalid via")
        lo, hi = sorted(self.order.index(l) for l in item.span)
        if lo == hi:
            raise ValueError("invalid span")
        return tuple(Copper(item.net, layer, item.at, item.at, item.diameter, "hole")
                     for layer in self.order[lo:hi+1])

    def _fits(self, s, obstacles):
        left, bottom, right, top = self.bounds
        for x, y in (s.a, s.b):
            slack = 2*min(x-left, right-x, y-bottom, top-y)-s.width-2*self.gap
            if slack < 0 or (not slack and not self.equality):
                return False
        hole = s.kind == "hole"
        for other in obstacles:
            if other.layer != s.layer or other.kind == ("no_track" if hole else "no_via"):
                continue
            if s.net and s.net == other.net and other.kind in ("track", "hole", "pad"):
                if not hole or other.kind == "track":
                    continue
            if not clear(s, other, self.gap, equality=self.equality):
                return False
        return True

    def accepts(self, proposal):
        occupied = list(self.fixed)
        for item in proposal:
            if not item.net:
                return False
            if isinstance(item, Via):
                if self.via != (*item.span, item.drill, item.diameter):
                    return False
            elif item.kind != "track" or item.layer not in self.signal:
                return False
            shapes = self._expand(item)
            if not all(self._fits(s, occupied) for s in shapes):
                return False
            occupied.extend(shapes)
        return True

    def _exits(self, request, obstacles, step, radius):
        net, layer, origin, width = request
        if not net or layer not in self.signal:
            raise ValueError("unresolved launch layer or net")
        start = Copper(net, layer, origin, origin, width)
        if not self._fits(start, obstacles):
            return {"edge": 0, "via": 0}
        queue, seen = deque([origin]), {origin}
        edges, holes = 0, 0
        while queue:
            point = queue.popleft()
            x, y = point
            if self.via and layer in self.via[:2] and set(self.via[:2]) <= self.signal:
                v = Via(net, point, self.via[:2], *self.via[2:])
                holes += int(all(self._fits(s, obstacles) for s in self._expand(v)))
            if max(abs(x-origin[0]), abs(y-origin[1])) == radius*step:
                edges += 1
                continue
            for q in ((x+step, y), (x-step, y), (x, y+step), (x, y-step)):
                if q not in seen and self._fits(Copper(net, layer, point, q, width), obstacles):
                    seen.add(q)
                    queue.append(q)
        return {"edge": edges, "via": holes}

    def guard(self, proposal, neighbors, *, step, radius):
        """Compare reachable probe boundaries and via sites under identical budgets."""
        if not all(type(i) is int and i > 0 for i in (step, radius)) or not neighbors:
            raise ValueError("positive search budget and neighbor inventory required")
        proposal = tuple(proposal)
        if not self.accepts(proposal):
            raise ValueError("illegal reservation")
        extended = self.fixed + tuple(s for obj in proposal for s in self._expand(obj))
        before, after = ({k: self._exits(r, occupied, step, radius) for k, r in neighbors.items()}
                         for occupied in (self.fixed, extended))
        # A hole site alone says nothing about onward routing on the next layer.
        lost = [k for k in before if any(before[k].values()) and not any(after[k].values())]
        unknown = [k for k in before if k not in lost and not after[k]["edge"]]
        return dict(before=before, after=after, unknown=unknown, lost=lost,
                    eligible=not (lost or unknown))
