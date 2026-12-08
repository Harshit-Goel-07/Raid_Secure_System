"""Self-healing repair system for fixing corrupted and missing encrypted chunks."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional

from storage.config import Config
from storage.crypto import MAGIC_HEADER
from storage.integrity import IntegrityChecker
from storage.node_manager import NodeManager
from storage.storage_manager import StorageManager


class RepairAction(Enum):
    """Type of repair action."""
    RESTORE_FROM_REPLICA = "restore_from_replica"
    SKIP_UNRECOVERABLE = "skip_unrecoverable"


@dataclass
class ChunkRepair:
    """Result of repairing a chunk."""
    chunk_id: str
    chunk_index: int
    status: str
    action: Optional[RepairAction] = None
    source_node: Optional[str] = None
    target_nodes: Optional[List[str]] = None
    success: bool = False
    error: Optional[str] = None


@dataclass
class FileRepair:
    """Result of repairing a file."""
    file_id: str
    filename: str
    status: str
    chunks_repaired: int = 0
    chunks_skipped: int = 0
    chunks_failed: int = 0
    chunk_repairs: Optional[List[ChunkRepair]] = None
    success: bool = False
    error: Optional[str] = None


@dataclass
class RepairReport:
    """Overall repair report."""
    files_repaired: int = 0
    files_skipped: int = 0
    files_failed: int = 0
    total_chunks_repaired: int = 0
    total_chunks_skipped: int = 0
    total_chunks_failed: int = 0
    file_repairs: Optional[List[FileRepair]] = None
    dry_run: bool = False


class Healer:
    """Repairs corrupted and missing chunks in the vault and quarantines tampered replicas."""

    def __init__(self, config: Config, passphrase: Optional[str] = None):
        self.config = config
        self.storage_manager = StorageManager(config, passphrase=passphrase)
        self.verifier = self._create_verifier(config, passphrase=passphrase)
        self.node_manager = NodeManager(config)
        self.integrity_checker = IntegrityChecker(algorithm=config.integrity.hash_algorithm)

    @staticmethod
    def _create_verifier(config: Config, passphrase: Optional[str] = None):
        from storage.verifier import Verifier
        return Verifier(config, passphrase=passphrase)

    def _is_replica_valid(
        self, raw_bytes: bytes, file_id: str, chunk_index: int, expected_hash: str, encrypted: bool
    ) -> bool:
        try:
            if self.storage_manager.crypto is not None and (
                encrypted or raw_bytes.startswith(MAGIC_HEADER)
            ):
                plaintext = self.storage_manager.crypto.decrypt_chunk(
                    raw_bytes, file_id, chunk_index
                )
            else:
                plaintext = raw_bytes
            return self.integrity_checker.hash_bytes(plaintext) == expected_hash
        except Exception:
            return False

    def repair_file(
        self, file_id: str, dry_run: bool = False, actor: str = "system"
    ) -> FileRepair:
        """Repair a specific file from healthy replicas."""
        try:
            file_record = self.storage_manager.metadata_store.get_file(file_id)
            verification = self.verifier.verify_file(file_id)

            from storage.verifier import FileStatus

            if verification.status == FileStatus.HEALTHY:
                return FileRepair(
                    file_id=file_id,
                    filename=file_record.original_filename,
                    status="healthy",
                    success=True,
                )

            if verification.status == FileStatus.UNRECOVERABLE:
                return FileRepair(
                    file_id=file_id,
                    filename=file_record.original_filename,
                    status="unrecoverable",
                    success=False,
                    error="File is unrecoverable - too many chunks lost",
                )

            chunk_repairs: List[ChunkRepair] = []
            chunks_repaired = 0
            chunks_skipped = 0
            chunks_failed = 0

            for chunk_verification in verification.chunks:
                if chunk_verification.is_healthy():
                    chunks_skipped += 1
                    continue

                chunk_repair = self._repair_chunk(
                    file_id,
                    chunk_verification,
                    dry_run=dry_run,
                )
                chunk_repairs.append(chunk_repair)

                if chunk_repair.success:
                    chunks_repaired += 1
                else:
                    chunks_failed += 1

            if chunks_failed == 0:
                file_status = "repaired"
                success = True
                file_record.recovery_status = "healthy"
                if not dry_run:
                    self.storage_manager.metadata_store.update_file(file_record)
            else:
                file_status = "partially_repaired"
                success = False

            if not dry_run:
                self.storage_manager.audit_logger.log_event(
                    action="REPAIR_FILE",
                    actor=actor,
                    target=file_id,
                    status="success" if success else "failed",
                    details={
                        "chunks_repaired": chunks_repaired,
                        "chunks_failed": chunks_failed,
                    },
                )

            return FileRepair(
                file_id=file_id,
                filename=file_record.original_filename,
                status=file_status,
                chunks_repaired=chunks_repaired,
                chunks_skipped=chunks_skipped,
                chunks_failed=chunks_failed,
                chunk_repairs=chunk_repairs,
                success=success,
            )

        except Exception as e:
            return FileRepair(
                file_id=file_id,
                filename="unknown",
                status="error",
                success=False,
                error=str(e),
            )

    def repair_all_files(self, dry_run: bool = False, actor: str = "system") -> RepairReport:
        """Repair all degraded files in the vault."""
        files = self.storage_manager.metadata_store.get_all_files()

        file_repairs = []
        files_repaired = 0
        files_skipped = 0
        files_failed = 0
        total_chunks_repaired = 0
        total_chunks_skipped = 0
        total_chunks_failed = 0

        for file_record in files:
            file_repair = self.repair_file(file_record.file_id, dry_run=dry_run, actor=actor)
            file_repairs.append(file_repair)

            if file_repair.status == "healthy":
                files_skipped += 1
            elif file_repair.success:
                files_repaired += 1
                total_chunks_repaired += file_repair.chunks_repaired
                total_chunks_skipped += file_repair.chunks_skipped
            else:
                files_failed += 1
                total_chunks_failed += file_repair.chunks_failed

        return RepairReport(
            files_repaired=files_repaired,
            files_skipped=files_skipped,
            files_failed=files_failed,
            total_chunks_repaired=total_chunks_repaired,
            total_chunks_skipped=total_chunks_skipped,
            total_chunks_failed=total_chunks_failed,
            file_repairs=file_repairs,
            dry_run=dry_run,
        )

    def _quarantine_chunk(self, node_id: str, chunk_file: Path) -> None:
        if not self.config.monitoring.quarantine_corrupted or not chunk_file.exists():
            return
        quarantine_dir = self.node_manager.get_quarantine_path()
        quarantine_dir.mkdir(parents=True, exist_ok=True)
        dest = quarantine_dir / f"{node_id}__{chunk_file.name}"
        shutil.copy2(chunk_file, dest)

    def _repair_chunk(
        self,
        file_id: str,
        chunk_verification,
        dry_run: bool = False,
    ) -> ChunkRepair:
        """Repair a single chunk from a verified healthy replica."""
        chunk_id = chunk_verification.chunk_id
        chunk_index = chunk_verification.chunk_index
        expected_hash = chunk_verification.expected_hash

        file_record = self.storage_manager.metadata_store.get_file(file_id)
        chunk_record = file_record.chunks[chunk_index]

        source_node = None
        chunk_raw_data: Optional[bytes] = None

        for node_id in chunk_record["nodes"]:
            try:
                node_path = self.node_manager.get_node_path(node_id)
                chunk_file = node_path / f"{chunk_id}.chunk"

                if chunk_file.exists():
                    data = chunk_file.read_bytes()
                    if self._is_replica_valid(
                        data, file_id, chunk_index, expected_hash, file_record.encrypted
                    ):
                        source_node = node_id
                        chunk_raw_data = data
                        break
            except Exception:
                continue

        if chunk_raw_data is None:
            return ChunkRepair(
                chunk_id=chunk_id,
                chunk_index=chunk_index,
                status="unrecoverable",
                success=False,
                error="No valid replica found",
            )

        target_nodes = []
        for node_id in chunk_record["nodes"]:
            if node_id != source_node:
                try:
                    node_path = self.node_manager.get_node_path(node_id)
                    chunk_file = node_path / f"{chunk_id}.chunk"
                    if not chunk_file.exists() or not self._is_replica_valid(
                        chunk_file.read_bytes(),
                        file_id,
                        chunk_index,
                        expected_hash,
                        file_record.encrypted,
                    ):
                        target_nodes.append(node_id)
                except Exception:
                    target_nodes.append(node_id)

        if not dry_run:
            for node_id in target_nodes:
                try:
                    node_path = self.node_manager.get_node_path(node_id)
                    chunk_file = node_path / f"{chunk_id}.chunk"
                    if chunk_file.exists():
                        self._quarantine_chunk(node_id, chunk_file)
                    chunk_file.write_bytes(chunk_raw_data)
                except Exception as e:
                    return ChunkRepair(
                        chunk_id=chunk_id,
                        chunk_index=chunk_index,
                        status="failed",
                        action=RepairAction.RESTORE_FROM_REPLICA,
                        source_node=source_node,
                        target_nodes=target_nodes,
                        success=False,
                        error=str(e),
                    )

        return ChunkRepair(
            chunk_id=chunk_id,
            chunk_index=chunk_index,
            status="repaired",
            action=RepairAction.RESTORE_FROM_REPLICA,
            source_node=source_node,
            target_nodes=target_nodes,
            success=True,
        )

    def get_repair_summary(self, report: RepairReport) -> Dict[str, Any]:
        """Get a summary of repair results."""
        return {
            "dry_run": report.dry_run,
            "files_repaired": report.files_repaired,
            "files_skipped": report.files_skipped,
            "files_failed": report.files_failed,
            "total_chunks_repaired": report.total_chunks_repaired,
            "total_chunks_skipped": report.total_chunks_skipped,
            "total_chunks_failed": report.total_chunks_failed,
            "total_files": report.files_repaired + report.files_skipped + report.files_failed,
            "success": report.files_failed == 0,
        }
