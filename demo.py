"""Requirement 3: safe educational payload simulation (inert data only)."""

import json

from lab_config import MARKER


def simulate_payload(payload):
    """Parse an inert in-memory marker, not executable code or an exploit."""
    if not isinstance(payload, bytes) or len(payload) > 256:
        return False, "size/type policy"
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeError, ValueError):
        return False, "invalid JSON"
    if data != MARKER:
        return False, "schema or marker policy"
    return True, "LAB-MARKER observed; no code executed"


def educational_demo(audit):
    cases = (
        ("approved marker", json.dumps(MARKER).encode()),
        ("unexpected marker", b'{"type":"educational-demo","message":"NOT-APPROVED"}'),
        ("malformed message", b"not-json"),
    )
    for name, message in cases:
        accepted, reason = simulate_payload(message)
        status = "accepted" if accepted else "blocked"
        print("%s: %s (%s)" % (name, status.upper(), reason))
        audit.write("DEMO case=%s outcome=%s reason=%s" % (name, status, reason))
    print(
        "Simulation only: no shell, executable payload, vulnerability or persistence."
    )
