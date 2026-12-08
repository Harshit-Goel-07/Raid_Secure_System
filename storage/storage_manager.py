"""Main storage manager for encrypted, replicated file storage and retrieval."""

import random
from pathlib import Path
from typing import List, Optional

from storage.audit_log import AuditLogger
from storage.chunker import Chunk, Chunker
from storage.config import Config
from storage.crypto import CryptoManager, MAGIC_HEADER
from storage.exceptions import (
    InsufficientReplicasError,
    StorageError,
    VaultNotInitializedError,
)
from storage.integrity import IntegrityChecker
from storage.metadata_store import (
    FileRecord,
    MetadataStore,
    generate_file_id,
    get_timestamp,
)
from storage.node_manager import NodeManager
from storage.security_utils import sanitize_filename


class StorageManager:
    """Manages encrypted file storage, retrieval, replication, and audit logging."""

    def __init__(self, config: Config, passphrase: Optional[str] = None):
        self.config = config
        self.node_manager = NodeManager(config)

        if not self.node_manager.is_initialized():
            raise VaultNotInitializedError("Vault not initialized. Run 'storage init' first.")

        self.chunker = Chunker(chunk_size=config.chunking.chunk_size_bytes)
        self.integrity_checker = IntegrityChecker(algorithm=config.integrity.hash_algorithm)
        self.crypto: Optional[CryptoManager] = None
        if config.security.encryption_enabled:
            self.crypto = CryptoManager(
                vault_path=Path(config.vault.path),
                passphrase=passphrase,
                auto_generate_key=not config.security.require_passphrase,
            )

        self.metadata_store = MetadataStore(config, crypto=self.crypto)
        self.metadata_store.initialize()
        self.audit_logger = AuditLogger(Path(config.logging.audit_log_path))

    def store_file(
        self,
        file_path: str,
        file_id: Optional[str] = None,
        owner: str = "system",
    ) -> str:
        """Store a file in the vault with AES-256-GCM encryption and replication."""
        source_path = Path(file_path)

        if not source_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        if source_path.is_symlink():
            raise ValueError(f"Symlinks are not permitted: {file_path}")

        if not source_path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")

        safe_name = sanitize_filename(source_path.name)

        if file_id is None:
            file_id = generate_file_id()
        else:
            from .exceptions import FileNotFoundError as StorageFileNotFoundError
            try:
                self.metadata_store.get_file(file_id)
                raise StorageError(f"Duplicate file_id: {file_id}")
            except StorageFileNotFoundError:
                pass

        file_size = source_path.stat().st_size
        max_capacity_bytes = int(self.config.vault.max_capacity_gb * 1024 * 1024 * 1024)
        current_used = sum(f.original_size * self.config.chunking.replication_factor for f in self.metadata_store.get_all_files())
        if current_used + (file_size * self.config.chunking.replication_factor) > max_capacity_bytes:
            raise StorageError("Vault capacity exceeded")
        file_hash = self.integrity_checker.hash_file(file_path)

        chunks = self.chunker.split_file(file_path)
        encrypted = self.crypto is not None

        chunk_records = []
        for chunk in chunks:
            chunk_hash = self.integrity_checker.hash_chunk(chunk)

            replica_nodes = self._select_replica_nodes(
                exclude_nodes=set(),
                count=self.config.chunking.replication_factor,
            )

            if len(replica_nodes) < self.config.chunking.replication_factor:
                raise InsufficientReplicasError(
                    f"Not enough healthy nodes for replication. "
                    f"Need {self.config.chunking.replication_factor}, "
                    f"have {len(replica_nodes)}"
                )

            chunk_id = f"{file_id}_chunk_{chunk.index:04d}"
            payload = (
                self.crypto.encrypt_chunk(chunk.data, file_id, chunk.index)
                if self.crypto is not None
                else chunk.data
            )

            for node_id in replica_nodes:
                node_path = self.node_manager.get_node_path(node_id)
                chunk_file = node_path / f"{chunk_id}.chunk"
                chunk_file.write_bytes(payload)

            chunk_records.append(
                {
                    "chunk_id": chunk_id,
                    "chunk_index": chunk.index,
                    "chunk_hash": chunk_hash,
                    "nodes": replica_nodes,
                    "status": "healthy",
                }
            )

        file_record = FileRecord(
            file_id=file_id,
            original_filename=safe_name,
            original_size=file_size,
            original_hash=file_hash,
            chunk_size=self.config.chunking.chunk_size_bytes,
            chunks=chunk_records,
            created_at=get_timestamp(),
            recovery_status="healthy",
            owner=owner,
            encrypted=encrypted,
        )

        self.metadata_store.add_file(file_record)
        self.audit_logger.log_event(
            action="STORE_FILE",
            actor=owner,
            target=file_id,
            status="success",
            details={
                "filename": safe_name,
                "size": file_size,
                "chunks": len(chunk_records),
                "encrypted": encrypted,
            },
        )
        return file_id

    def get_file(self, file_id: str, output_path: str, actor: str = "system") -> None:
        """Retrieve and decrypt a file from the vault."""
        if "\x00" in output_path:
            raise StorageError("Invalid output path.")

        file_record = self.metadata_store.get_file(file_id)

        chunks: List[Chunk] = []
        for chunk_record in file_record.chunks:
            chunk_id = chunk_record["chunk_id"]
            chunk_index = chunk_record["chunk_index"]
            chunk_hash = chunk_record["chunk_hash"]
            nodes = chunk_record["nodes"]

            chunk_data: Optional[Chunk] = None
            for node_id in nodes:
                try:
                    node_path = self.node_manager.get_node_path(node_id)
                    chunk_file = node_path / f"{chunk_id}.chunk"

                    if chunk_file.exists():
                        raw_bytes = chunk_file.read_bytes()
                        if self.crypto is not None and (
                            file_record.encrypted or raw_bytes.startswith(MAGIC_HEADER)
                        ):
                            plaintext = self.crypto.decrypt_chunk(
                                raw_bytes, file_id, chunk_index
                            )
                        else:
                            plaintext = raw_bytes

                        loaded_chunk = Chunk(
                            data=plaintext,
                            index=chunk_index,
                            total_chunks=len(file_record.chunks),
                        )

                        if self.integrity_checker.verify_chunk(loaded_chunk, chunk_hash):
                            chunk_data = loaded_chunk
                            break
                except Exception:
                    continue

            if chunk_data is None:
                self.audit_logger.log_event(
                    action="RETRIEVE_FILE",
                    actor=actor,
                    target=file_id,
                    status="failed",
                    details={"reason": f"Missing/corrupted chunk {chunk_index}"},
                )
                raise StorageError(f"Could not retrieve chunk {chunk_index} from any replica")

            chunks.append(chunk_data)

        self.chunker.reassemble_to_file(chunks, output_path)
        final_hash = self.integrity_checker.hash_file(output_path)

        if final_hash != file_record.original_hash:
            raise StorageError(
                f"Retrieved file hash mismatch. "
                f"Expected {file_record.original_hash}, got {final_hash}"
            )

        self.audit_logger.log_event(
            action="RETRIEVE_FILE",
            actor=actor,
            target=file_id,
            status="success",
            details={"filename": file_record.original_filename},
        )

    def list_files(self, owner: Optional[str] = None) -> List[dict]:
        """List stored files, optionally filtered by owner."""
        files = self.metadata_store.get_all_files()

        file_list = []
        for record in files:
            if owner is not None and record.owner != owner:
                continue
            file_list.append(
                {
                    "file_id": record.file_id,
                    "filename": record.original_filename,
                    "size": record.original_size,
                    "chunks": len(record.chunks),
                    "created_at": record.created_at,
                    "status": record.recovery_status,
                    "owner": record.owner,
                    "encrypted": record.encrypted,
                }
            )

        return file_list

    def get_file_info(self, file_id: str) -> dict:
        """Get detailed information about a stored file."""
        record = self.metadata_store.get_file(file_id)

        return {
            "file_id": record.file_id,
            "filename": record.original_filename,
            "size": record.original_size,
            "hash": record.original_hash,
            "chunk_size": record.chunk_size,
            "chunk_count": len(record.chunks),
            "created_at": record.created_at,
            "status": record.recovery_status,
            "owner": record.owner,
            "encrypted": record.encrypted,
            "chunks": record.chunks,
        }

    def delete_file(
        self, file_id: str, delete_chunks: bool = False, actor: str = "system"
    ) -> None:
        """Delete a file from the vault."""
        record = self.metadata_store.get_file(file_id)

        if delete_chunks:
            for chunk_record in record.chunks:
                chunk_id = chunk_record["chunk_id"]
                nodes = chunk_record["nodes"]

                for node_id in nodes:
                    try:
                        node_path = self.node_manager.get_node_path(node_id)
                        chunk_file = node_path / f"{chunk_id}.chunk"
                        if chunk_file.exists():
                            chunk_file.unlink()
                    except Exception:
                        pass

        self.metadata_store.delete_file(file_id)
        self.audit_logger.log_event(
            action="DELETE_FILE",
            actor=actor,
            target=file_id,
            status="success",
            details={"delete_chunks": delete_chunks},
        )

    def get_vault_stats(self) -> dict:
        """Get vault statistics."""
        files = self.metadata_store.get_all_files()

        total_size = sum(f.original_size for f in files)
        total_chunks = sum(len(f.chunks) for f in files)

        healthy_files = sum(1 for f in files if f.recovery_status == "healthy")
        degraded_files = sum(1 for f in files if f.recovery_status == "degraded")

        healthy_nodes = self.node_manager.get_healthy_nodes()

        return {
            "total_files": len(files),
            "healthy_files": healthy_files,
            "degraded_files": degraded_files,
            "total_size_bytes": total_size,
            "total_chunks": total_chunks,
            "healthy_nodes": len(healthy_nodes),
            "total_nodes": self.config.nodes.count,
            "replication_factor": self.config.chunking.replication_factor,
            "encryption_enabled": self.crypto is not None,
        }

    def _select_replica_nodes(self, exclude_nodes: set = None, count: int = 3) -> List[str]:
        """Select random nodes for chunk replication."""
        if exclude_nodes is None:
            exclude_nodes = set()

        healthy_nodes = self.node_manager.get_healthy_nodes()
        available_nodes = [n for n in healthy_nodes if n not in exclude_nodes]

        if len(available_nodes) < count:
            return available_nodes

        return random.sample(available_nodes, count)
