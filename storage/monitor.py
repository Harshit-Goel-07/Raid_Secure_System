"""Automated scrubbing, alerting, and encrypted backup/restore."""

import hashlib
import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from storage.audit_log import AuditLogger
from storage.config import Config
from storage.healer import Healer
from storage.verifier import Verifier


class VaultMonitor:
    """Runs integrity scrubs, verifies audit logs, and triggers self-healing."""

    def __init__(self, config: Config, passphrase: Optional[str] = None):
        self.config = config
        self.passphrase = passphrase
        self.verifier = Verifier(config, passphrase=passphrase)
        self.healer = Healer(config, passphrase=passphrase)
        self.audit_logger = AuditLogger(Path(config.logging.audit_log_path))

    def run_scrub_cycle(self, auto_heal: bool = False) -> Dict[str, Any]:
        """Execute one full monitoring scrub cycle and return alerts + health summary."""
        alerts: List[Dict[str, str]] = []

        audit_check = self.audit_logger.verify_chain()
        if not audit_check.valid:
            alerts.append(
                {
                    "severity": "CRITICAL",
                    "type": "AUDIT_LOG_TAMPERED",
                    "message": audit_check.error or "Audit log chain verification failed",
                }
            )

        health = self.verifier.get_vault_health()
        if health.degraded_files > 0:
            alerts.append(
                {
                    "severity": "WARNING",
                    "type": "DEGRADED_FILES",
                    "message": f"{health.degraded_files} file(s) have missing or corrupted replicas.",
                }
            )
        if health.unrecoverable_files > 0:
            alerts.append(
                {
                    "severity": "CRITICAL",
                    "type": "UNRECOVERABLE_FILES",
                    "message": f"{health.unrecoverable_files} file(s) are unrecoverable.",
                }
            )

        repair_summary = None
        if auto_heal and health.degraded_files > 0:
            report = self.healer.repair_all_files(dry_run=False, actor="monitor")
            repair_summary = self.healer.get_repair_summary(report)

        self.audit_logger.log_event(
            action="SCRUB_CYCLE",
            actor="monitor",
            target="vault",
            status="alert" if alerts else "success",
            details={
                "health_percentage": health.get_overall_health_percentage(),
                "alerts_count": len(alerts),
                "auto_heal": auto_heal,
            },
        )

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "audit_chain_valid": audit_check.valid,
            "vault_health_percentage": health.get_overall_health_percentage(),
            "total_files": health.total_files,
            "degraded_files": health.degraded_files,
            "unrecoverable_files": health.unrecoverable_files,
            "alerts": alerts,
            "repair_summary": repair_summary,
        }


class BackupManager:
    """Creates and verifies 3-2-1 encrypted vault backup archives."""

    def __init__(self, config: Config):
        self.config = config
        self.vault_path = Path(config.vault.path)

    @staticmethod
    def _sha256_file(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()

    def create_backup(self, destination_dir: Path) -> Path:
        """Package encrypted chunks, metadata, and audit log into a manifest-verified zip."""
        dest_dir = Path(destination_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archive_path = dest_dir / f"raid_vault_backup_{stamp}.zip"

        manifest: Dict[str, str] = {}
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(self.vault_path.rglob("*")):
                if item.is_file():
                    rel = item.relative_to(self.vault_path).as_posix()
                    if rel.startswith("snapshots/"):
                        continue
                    manifest[rel] = self._sha256_file(item)
                    zf.write(item, arcname=rel)
            zf.writestr("backup_manifest.json", json.dumps(manifest, indent=2))

        return archive_path

    def verify_and_restore(self, archive_path: Path, restore_dir: Path) -> Dict[str, Any]:
        """Verify backup archive manifest hashes and restore to restore_dir."""
        archive_path = Path(archive_path)
        restore_dir = Path(restore_dir)
        if not archive_path.exists():
            raise FileNotFoundError(f"Backup archive not found: {archive_path}")

        restore_dir.mkdir(parents=True, exist_ok=True)
        verified_files = 0

        with zipfile.ZipFile(archive_path, "r") as zf:
            manifest = json.loads(zf.read("backup_manifest.json").decode("utf-8"))
            for rel, expected_hash in manifest.items():
                # Prevent zip-slip path traversal
                target = (restore_dir / rel).resolve()
                if not target.is_relative_to(restore_dir.resolve()):
                    raise ValueError(f"Unsafe archive entry path: {rel}")
                data = zf.read(rel)
                actual_hash = hashlib.sha256(data).hexdigest()
                if actual_hash != expected_hash:
                    raise ValueError(f"Backup integrity check failed for {rel}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                verified_files += 1

        return {
            "restored_to": str(restore_dir),
            "verified_files": verified_files,
            "status": "restored_and_verified",
        }
