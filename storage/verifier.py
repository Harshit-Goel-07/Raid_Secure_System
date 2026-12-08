"""File integrity verification and vault health checking (with AES-GCM decryption support)."""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional

from storage.config import Config
from storage.crypto import MAGIC_HEADER
from storage.integrity import IntegrityChecker
from storage.node_manager import NodeManager
from storage.storage_manager import StorageManager


class FileStatus(Enum):
    """Status of a file in the vault."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNRECOVERABLE = "unrecoverable"


class ChunkStatus(Enum):
    """Status of a chunk."""
    HEALTHY = "healthy"
    MISSING = "missing"
    CORRUPTED = "corrupted"


@dataclass
class ChunkVerification:
    """Result of chunk verification."""
    chunk_id: str
    chunk_index: int
    status: ChunkStatus
    expected_hash: str
    actual_hash: Optional[str] = None
    available_replicas: int = 0
    total_replicas: int = 0

    def is_healthy(self) -> bool:
        """Check if chunk has all expected replicas intact."""
        return self.status == ChunkStatus.HEALTHY

    def is_recoverable(self) -> bool:
        """Check if chunk has at least one healthy replica."""
        return self.available_replicas > 0


@dataclass
class FileVerification:
    """Result of file verification."""
    file_id: str
    filename: str
    file_size: int
    status: FileStatus
    chunk_count: int
    healthy_chunks: int
    degraded_chunks: int
    missing_chunks: int
    corrupted_chunks: int
    chunks: List[ChunkVerification]

    def get_recovery_percentage(self) -> float:
        """Get percentage of chunks with full replica health (or recoverable)."""
        if self.chunk_count == 0:
            return 100.0
        total_replicas = sum(c.total_replicas for c in self.chunks)
        if total_replicas == 0:
            return 100.0
        available = sum(c.available_replicas for c in self.chunks)
        return (available / total_replicas) * 100


@dataclass
class VaultHealth:
    """Overall vault health status."""
    total_files: int
    healthy_files: int
    degraded_files: int
    unrecoverable_files: int
    total_chunks: int
    healthy_chunks: int
    degraded_chunks: int
    missing_chunks: int
    corrupted_chunks: int
    total_nodes: int
    healthy_nodes: int
    degraded_nodes: int
    total_size_bytes: int

    def get_overall_health_percentage(self) -> float:
        """Get overall vault health percentage."""
        if self.total_chunks == 0:
            return 100.0
        return (self.healthy_chunks / self.total_chunks) * 100

    def is_healthy(self) -> bool:
        """Check if vault is fully healthy."""
        return (
            self.degraded_files == 0
            and self.unrecoverable_files == 0
            and self.degraded_chunks == 0
            and self.missing_chunks == 0
            and self.corrupted_chunks == 0
        )


class Verifier:
    """Verifies file integrity, decryption authenticity, and vault health."""

    def __init__(self, config: Config, passphrase: Optional[str] = None):
        self.config = config
        self.storage_manager = StorageManager(config, passphrase=passphrase)
        self.integrity_checker = IntegrityChecker(algorithm=config.integrity.hash_algorithm)
        self.node_manager = NodeManager(config)

    def verify_file(self, file_id: str) -> FileVerification:
        """Verify integrity of all replicas of a specific file."""
        file_record = self.storage_manager.metadata_store.get_file(file_id)

        chunk_verifications: List[ChunkVerification] = []
        healthy_count = 0
        degraded_count = 0
        missing_count = 0
        corrupted_count = 0
        unrecoverable_chunk = False

        for chunk_record in file_record.chunks:
            chunk_id = chunk_record["chunk_id"]
            chunk_index = chunk_record["chunk_index"]
            expected_hash = chunk_record["chunk_hash"]
            nodes = chunk_record["nodes"]

            available_replicas = 0
            corrupted_replicas = 0
            missing_replicas = 0
            actual_hash: Optional[str] = None

            for node_id in nodes:
                try:
                    node_path = self.node_manager.get_node_path(node_id)
                    chunk_file = node_path / f"{chunk_id}.chunk"

                    if not chunk_file.exists():
                        missing_replicas += 1
                        continue

                    raw_bytes = chunk_file.read_bytes()
                    if self.storage_manager.crypto is not None and (
                        file_record.encrypted or raw_bytes.startswith(MAGIC_HEADER)
                    ):
                        plaintext = self.storage_manager.crypto.decrypt_chunk(
                            raw_bytes, file_id, chunk_index
                        )
                    else:
                        plaintext = raw_bytes

                    chunk_hash = self.integrity_checker.hash_bytes(plaintext)
                    if chunk_hash == expected_hash:
                        available_replicas += 1
                        actual_hash = chunk_hash
                    else:
                        corrupted_replicas += 1
                except Exception:
                    corrupted_replicas += 1

            total_replicas = len(nodes)
            if available_replicas == total_replicas and total_replicas > 0:
                status = ChunkStatus.HEALTHY
                healthy_count += 1
            elif corrupted_replicas > 0:
                status = ChunkStatus.CORRUPTED
                corrupted_count += 1
                if available_replicas > 0:
                    degraded_count += 1
                else:
                    unrecoverable_chunk = True
            else:
                status = ChunkStatus.MISSING
                missing_count += 1
                if available_replicas > 0:
                    degraded_count += 1
                else:
                    unrecoverable_chunk = True

            chunk_verifications.append(
                ChunkVerification(
                    chunk_id=chunk_id,
                    chunk_index=chunk_index,
                    status=status,
                    expected_hash=expected_hash,
                    actual_hash=actual_hash,
                    available_replicas=available_replicas,
                    total_replicas=total_replicas,
                )
            )

        if unrecoverable_chunk:
            file_status = FileStatus.UNRECOVERABLE
        elif missing_count > 0 or corrupted_count > 0 or degraded_count > 0:
            file_status = FileStatus.DEGRADED
        else:
            file_status = FileStatus.HEALTHY

        return FileVerification(
            file_id=file_id,
            filename=file_record.original_filename,
            file_size=file_record.original_size,
            status=file_status,
            chunk_count=len(file_record.chunks),
            healthy_chunks=healthy_count,
            degraded_chunks=degraded_count,
            missing_chunks=missing_count,
            corrupted_chunks=corrupted_count,
            chunks=chunk_verifications,
        )

    def verify_all_files(self) -> List[FileVerification]:
        """Verify all files in the vault."""
        files = self.storage_manager.metadata_store.get_all_files()
        return [self.verify_file(file_record.file_id) for file_record in files]

    def get_vault_health(self) -> VaultHealth:
        """Get overall vault health status."""
        verifications = self.verify_all_files()

        total_files = len(verifications)
        healthy_files = sum(1 for v in verifications if v.status == FileStatus.HEALTHY)
        degraded_files = sum(1 for v in verifications if v.status == FileStatus.DEGRADED)
        unrecoverable_files = sum(
            1 for v in verifications if v.status == FileStatus.UNRECOVERABLE
        )

        total_chunks = sum(v.chunk_count for v in verifications)
        healthy_chunks = sum(v.healthy_chunks for v in verifications)
        degraded_chunks = sum(v.degraded_chunks for v in verifications)
        missing_chunks = sum(v.missing_chunks for v in verifications)
        corrupted_chunks = sum(v.corrupted_chunks for v in verifications)

        healthy_nodes = len(self.node_manager.get_healthy_nodes())
        total_nodes = self.config.nodes.count
        degraded_nodes = total_nodes - healthy_nodes

        total_size = sum(v.file_size for v in verifications)

        return VaultHealth(
            total_files=total_files,
            healthy_files=healthy_files,
            degraded_files=degraded_files,
            unrecoverable_files=unrecoverable_files,
            total_chunks=total_chunks,
            healthy_chunks=healthy_chunks,
            degraded_chunks=degraded_chunks,
            missing_chunks=missing_chunks,
            corrupted_chunks=corrupted_chunks,
            total_nodes=total_nodes,
            healthy_nodes=healthy_nodes,
            degraded_nodes=degraded_nodes,
            total_size_bytes=total_size,
        )

    def get_node_health(self) -> Dict[str, Dict[str, Any]]:
        """Get health status of each node."""
        node_health: Dict[str, Dict[str, Any]] = {}
        for node_id in self.node_manager.get_all_nodes():
            try:
                node_path = self.node_manager.get_node_path(node_id)
                chunk_files = list(node_path.glob("*.chunk"))
                chunk_count = len(chunk_files)

                healthy_chunks = 0
                corrupted_chunks = 0
                for chunk_file in chunk_files:
                    try:
                        _ = chunk_file.read_bytes()
                        healthy_chunks += 1
                    except Exception:
                        corrupted_chunks += 1

                node_health[node_id] = {
                    "status": "healthy" if corrupted_chunks == 0 else "degraded",
                    "chunk_count": chunk_count,
                    "healthy_chunks": healthy_chunks,
                    "corrupted_chunks": corrupted_chunks,
                    "accessible": True,
                }
            except Exception:
                node_health[node_id] = {
                    "status": "offline",
                    "chunk_count": 0,
                    "healthy_chunks": 0,
                    "corrupted_chunks": 0,
                    "accessible": False,
                }

        return node_health

    def get_detailed_report(self) -> Dict[str, Any]:
        """Get a detailed verification report."""
        vault_health = self.get_vault_health()
        file_verifications = self.verify_all_files()
        node_health = self.get_node_health()

        return {
            "vault_health": vault_health,
            "file_verifications": file_verifications,
            "node_health": node_health,
            "summary": {
                "overall_health_percentage": vault_health.get_overall_health_percentage(),
                "is_vault_healthy": vault_health.is_healthy(),
                "action_required": (
                    vault_health.degraded_files > 0
                    or vault_health.unrecoverable_files > 0
                ),
            },
        }
