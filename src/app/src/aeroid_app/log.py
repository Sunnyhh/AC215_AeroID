"""Structured logging shared by the API modules."""

import json
import sys


def log_event(message: str, severity: str = "INFO", **fields) -> None:
    """One structured log line. Cloud Logging reads `severity` and `message` from the
    JSON and stores the other fields as jsonPayload.<field>, so they can be filtered."""
    print(json.dumps({"severity": severity, "message": message, **fields}), file=sys.stdout, flush=True)
