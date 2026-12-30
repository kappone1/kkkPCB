"""Conventional routing only. Keep job status separate from board evidence."""
from collections import Counter


def options(all_nets, selected, order, allowed):
    """Build a batch from the complete native inventory and frozen permissions."""
    if any(not seq or len(set(seq)) != len(seq) for seq in (all_nets, selected, order, allowed)):
        raise ValueError("empty or duplicate batch inputs")
    if not all(isinstance(n, str) and n.strip() for n in all_nets):
        raise ValueError("unresolved net")
    if not set(selected) <= set(all_nets) or not set(allowed) <= set(order):
        raise ValueError("unknown net or layer")
    return dict(RoutingNets=list(selected), ignoreNets=sorted(set(all_nets)-set(selected)),
                layers=list(allowed), optimization=1, existingPrimitiveMode="keep")


def resume(saved, current, receipt):
    """Decide the next read, never authorize a new write or a replacement job."""
    fields = ("project", "document", "session", "version", "inputs", "rules", "scope", "board")
    if any(not saved.get(k) or saved[k] != current.get(k) for k in fields):
        return "reconcile"
    if not saved.get("jobId") or not isinstance(receipt, dict) or saved["jobId"] != receipt.get("jobId"):
        return "reconcile"
    state = receipt.get("state")
    if state in ("queued", "running"):
        return "poll"
    if state in ("canceled", "cancelled", "failed") or receipt.get("partial") is True:
        return "quarantine"
    if state != "completed" or receipt.get("progress") != 100:
        return "reconcile"
    if "partial" not in receipt:
        return "inspect_missing_partial"
    return "inspect_saved_board" if receipt["partial"] is False else "reconcile"


def inspect_batch(board, selected):
    """Require a full paginated ratline list and detailed DRC from one revision."""
    detail, air = board.get("detail") or {}, board.get("air")
    violations = detail.get("violations")
    if (not selected or type(board.get("clear")) is not bool or not isinstance(air, list)
            or not isinstance(violations, list) or type(detail.get("totalCount")) is not int
            or detail["totalCount"] != len(violations) or type(detail.get("failedItems")) is not int
            or detail["failedItems"] != 0):
        raise ValueError("incomplete board evidence")
    if any(not isinstance(r, dict) or not r.get("net") for r in air):
        raise ValueError("unidentified ratline")
    inside = sum(r["net"] in selected for r in air)
    kinds = Counter(r["errorType"] for r in violations)
    return dict(inside=inside, outside=len(air)-inside, violations=dict(kinds),
                board_clear=board["clear"] and not air and not violations)
