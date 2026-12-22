"""Classify the native job poll only. No design verdict is inferred."""


def classify(reply):
    if not isinstance(reply, dict) or reply.get("ok") is not True:
        return "call_failed"
    status = reply.get("value")
    if not isinstance(status, dict):
        return "unknown"
    state = status.get("state")
    if state in ("failed", "cancelled", "canceled"):
        return "stopped"
    if state in ("running", "queued"):
        return "pending"
    if state != "completed":
        return "unknown"
    if status.get("partial") is True:
        return "partial"
    if status.get("partial") is False and status.get("progress") == 100:
        return "completed"
    return "unknown"
