"""Tamper-evident hash-chained audit logging."""

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


GENESIS_HASH = "0" * 64


@dataclass
class AuditVerificationResult:
    """Result of verifying the audit log hash chain."""

    valid: bool
    total_entries: int
    broken_at_seq: Optional[int] = None
    error: Optional[str] = None


class AuditLogger:
    """Append-only hash-chained JSON-lines audit logger."""

    def __init__(self, log_path: Path):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    @staticmethod
    def _compute_entry_hash(entry_without_hash: Dict[str, Any]) -> str:
        canonical = json.dumps(entry_without_hash, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _get_last_state(self) -> tuple[int, str]:
        if not self.log_path.exists():
            return 0, GENESIS_HASH
        lines = [
            line.strip()
            for line in self.log_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not lines:
            return 0, GENESIS_HASH
        last = json.loads(lines[-1])
        return int(last["seq"]), str(last["entry_hash"])

    def log_event(
        self,
        action: str,
        actor: str = "system",
        target: str = "",
        status: str = "success",
        details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Append a hash-chained security/audit event to the log."""
        with self._lock:
            last_seq, prev_hash = self._get_last_state()
            entry_body = {
                "seq": last_seq + 1,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor": actor,
                "action": action,
                "target": target,
                "status": status,
                "details": details or {},
                "prev_hash": prev_hash,
            }
            entry_hash = self._compute_entry_hash(entry_body)
            full_entry = {**entry_body, "entry_hash": entry_hash}
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(full_entry, sort_keys=True) + "\n")
            return full_entry

    def read_events(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Read the most recent audit log events."""
        if not self.log_path.exists():
            return []
        lines = [
            line.strip()
            for line in self.log_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        events = [json.loads(line) for line in lines[-limit:]]
        return events

    def verify_chain(self) -> AuditVerificationResult:
        """Verify the cryptographic hash chain of the entire audit log."""
        if not self.log_path.exists():
            return AuditVerificationResult(valid=True, total_entries=0)

        lines = [
            line.strip()
            for line in self.log_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        expected_prev = GENESIS_HASH
        expected_seq = 1

        for idx, line in enumerate(lines, start=1):
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                return AuditVerificationResult(
                    valid=False,
                    total_entries=len(lines),
                    broken_at_seq=idx,
                    error=f"Malformed JSON at line {idx}",
                )

            seq = entry.get("seq")
            prev_hash = entry.get("prev_hash")
            entry_hash = entry.get("entry_hash")

            if seq != expected_seq:
                return AuditVerificationResult(
                    valid=False,
                    total_entries=len(lines),
                    broken_at_seq=idx,
                    error=f"Sequence mismatch at line {idx}: expected {expected_seq}, got {seq}",
                )

            if prev_hash != expected_prev:
                return AuditVerificationResult(
                    valid=False,
                    total_entries=len(lines),
                    broken_at_seq=seq,
                    error=f"Broken prev_hash link at seq {seq}",
                )

            body = {k: v for k, v in entry.items() if k != "entry_hash"}
            recomputed = self._compute_entry_hash(body)
            if recomputed != entry_hash:
                return AuditVerificationResult(
                    valid=False,
                    total_entries=len(lines),
                    broken_at_seq=seq,
                    error=f"Entry hash mismatch at seq {seq} (log tampered)",
                )

            expected_prev = entry_hash
            expected_seq += 1

        return AuditVerificationResult(valid=True, total_entries=len(lines))
