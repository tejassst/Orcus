"""Structured audit logging.

Every decision+execution produces one JSON record, matching the OUTLINE's audit
spec. Records go to a JSONL file and/or stdout. Named 'audit' (not 'logging') to
avoid shadowing the stdlib module.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO


# Rotate at this size, keeping one previous file (audit.jsonl.1).
MAX_BYTES = 5 * 1024 * 1024


def default_audit_path() -> Path | None:
    """Where the dashboard keeps its audit trail: $ORCUS_AUDIT_FILE, else
    $XDG_STATE_HOME/orcus/audit.jsonl. ORCUS_AUDIT_FILE="" disables it."""
    override = os.environ.get("ORCUS_AUDIT_FILE")
    if override is not None:
        return Path(override).expanduser() if override else None
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "orcus" / "audit.jsonl"


class AuditLog:
    def __init__(
        self,
        path: str | Path | None = None,
        stream: TextIO | None = sys.stdout,
        max_bytes: int = MAX_BYTES,
    ):
        self.path = Path(path) if path else None
        self.stream = stream
        self.max_bytes = max_bytes
        # Pipelines run in worker threads (asyncio.to_thread); keep lines whole.
        self._lock = threading.Lock()

    def record(
        self,
        *,
        platform: str,
        input_type: str,
        raw_input: Any,
        decision: str | None,
        parameters: dict,
        confidence: float | None,
        policy: str,
        execution: str,
        timings_ms: dict[str, float] | None = None,
    ) -> dict:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "platform": platform,
            "input_type": input_type,
            "raw_input": raw_input,
            "decision": decision,
            "parameters": parameters,
            "confidence": confidence,
            "policy": policy,
            "execution": execution,
        }
        if timings_ms:
            entry["timings_ms"] = timings_ms
        line = json.dumps(entry)
        with self._lock:
            if self.path:
                self._append(line)
            if self.stream:
                self.stream.write(line + "\n")
        return entry

    def _append(self, line: str) -> None:
        # A full disk or bad path must not break command execution.
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size >= self.max_bytes:
                self.path.replace(self.path.with_name(self.path.name + ".1"))
            with self.path.open("a") as f:
                f.write(line + "\n")
        except OSError as error:
            print(f"audit log write failed: {error}", file=sys.stderr)
