"""Metadata storage and management for stored files with HMAC tamper detection."""

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from storage.config import Config
from storage.crypto import CryptoManager
from storage.exceptions import (
    FileNotFoundError as StorageFileNotFoundError,
    MetadataCorruptedError,
)


class FileRecord:
    """Represents metadata for a stored file."""

    def __init__(
        self,
        file_id: str,
        original_filename: str,
        original_size: int,
        original_hash: str,
        chunk_size: int,
        chunks: List[Dict[str, Any]],
        created_at: str,
        recovery_status: str = "healthy",
        owner: str = "system",
        encrypted: bool = True,
    ):
        self.file_id = file_id
        self.original_filename = original_filename
        self.original_size = original_size
        self.original_hash = original_hash
        self.chunk_size = chunk_size
        self.chunks = chunks
        self.created_at = created_at
        self.recovery_status = recovery_status
        self.owner = owner
        self.encrypted = encrypted

    def to_dict(self) -> Dict[str, Any]:
        """Convert record to dictionary for JSON serialization."""
        return {
            "file_id": self.file_id,
            "original_filename": self.original_filename,
            "original_size": self.original_size,
            "original_hash": self.original_hash,
            "chunk_size": self.chunk_size,
            "chunks": self.chunks,
            "created_at": self.created_at,
            "recovery_status": self.recovery_status,
            "owner": self.owner,
            "encrypted": self.encrypted,
        }

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "FileRecord":
        """Create FileRecord from dictionary."""
        return FileRecord(
            file_id=data["file_id"],
            original_filename=data["original_filename"],
            original_size=data["original_size"],
            original_hash=data["original_hash"],
            chunk_size=data["chunk_size"],
            chunks=data["chunks"],
            created_at=data["created_at"],
            recovery_status=data.get("recovery_status", "healthy"),
            owner=data.get("owner", "system"),
            encrypted=data.get("encrypted", False),
        )


class MetadataStore:
    """Manages file metadata storage and retrieval with optional HMAC authentication."""

    def __init__(self, config: Config, crypto: Optional[CryptoManager] = None):
        self.config = config
        self.crypto = crypto
        self.vault_path = Path(config.vault.path)
        self.metadata_path = self.vault_path / "metadata"
        self.files_json_path = self.metadata_path / "files.json"
        self.metadata_replica_path = self.metadata_path / "metadata_replica"
        self._lock = threading.Lock()

    def initialize(self) -> None:
        """Initialize metadata directories and files."""
        self.metadata_path.mkdir(parents=True, exist_ok=True)
        self.metadata_replica_path.mkdir(parents=True, exist_ok=True)

        if not self.files_json_path.exists():
            self._save_metadata({})

    def add_file(self, file_record: FileRecord) -> None:
        """Add a file record to metadata."""
        with self._lock:
            metadata = self._load_metadata()
            if file_record.file_id in metadata:
                raise ValueError(f"Duplicate file_id: {file_record.file_id}")
            metadata[file_record.file_id] = file_record.to_dict()
            self._save_metadata(metadata)

    def get_file(self, file_id: str) -> FileRecord:
        """Retrieve a file record by ID."""
        with self._lock:
            metadata = self._load_metadata()
            if file_id not in metadata:
                raise StorageFileNotFoundError(f"File not found: {file_id}")
            return FileRecord.from_dict(metadata[file_id])

    def get_all_files(self) -> List[FileRecord]:
        """Retrieve all file records."""
        with self._lock:
            metadata = self._load_metadata()
            return [FileRecord.from_dict(data) for data in metadata.values()]

    def update_file(self, file_record: FileRecord) -> None:
        """Update an existing file record."""
        with self._lock:
            metadata = self._load_metadata()
            if file_record.file_id not in metadata:
                raise StorageFileNotFoundError(f"File not found: {file_record.file_id}")
            metadata[file_record.file_id] = file_record.to_dict()
            self._save_metadata(metadata)

    def delete_file(self, file_id: str) -> None:
        """Delete a file record from metadata."""
        with self._lock:
            metadata = self._load_metadata()
            if file_id not in metadata:
                raise StorageFileNotFoundError(f"File not found: {file_id}")
            del metadata[file_id]
            self._save_metadata(metadata)

    def file_exists(self, file_id: str) -> bool:
        """Check if a file record exists."""
        with self._lock:
            metadata = self._load_metadata()
            return file_id in metadata

    def get_file_count(self) -> int:
        """Get the total number of stored files."""
        with self._lock:
            metadata = self._load_metadata()
            return len(metadata)

    def _canonical_records_bytes(self, records: Dict[str, Any]) -> bytes:
        return json.dumps(records, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def _load_metadata(self) -> Dict[str, Any]:
        """Load metadata from JSON file and verify HMAC if enabled."""
        if not self.files_json_path.exists():
            return {}

        try:
            with open(self.files_json_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except json.JSONDecodeError as e:
            raise MetadataCorruptedError(f"Invalid JSON in metadata: {e}")
        except Exception as e:
            raise MetadataCorruptedError(f"Error reading metadata: {e}")

        if isinstance(raw, dict) and "__signed__" in raw and "records" in raw:
            records = raw["records"]
            sig = raw.get("hmac", "")
            if self.crypto is not None:
                if not self.crypto.verify_signature(self._canonical_records_bytes(records), sig):
                    raise MetadataCorruptedError(
                        "Metadata HMAC verification failed: possible offline tampering detected."
                    )
            return records

        if self.crypto is not None:
            raise MetadataCorruptedError(
                "Unsigned metadata rejected: HMAC signature required when encryption is enabled."
            )

        return raw

    def _save_metadata(self, metadata: Dict[str, Any]) -> None:
        """Save metadata to JSON file with atomic write and HMAC signature."""
        temp_path = self.files_json_path.with_suffix(".tmp")

        if self.crypto is not None:
            payload: Dict[str, Any] = {
                "__signed__": True,
                "records": metadata,
                "hmac": self.crypto.sign_data(self._canonical_records_bytes(metadata)),
            }
        else:
            payload = metadata

        try:
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)

            temp_path.replace(self.files_json_path)
            self._backup_metadata(payload)
        except Exception as e:
            if temp_path.exists():
                temp_path.unlink()
            raise MetadataCorruptedError(f"Error writing metadata: {e}")

    def _backup_metadata(self, payload: Dict[str, Any]) -> None:
        """Create backup copies of metadata in replica directories."""
        backup_data = json.dumps(payload, indent=2)

        for i in range(1, self.config.metadata.replica_count + 1):
            node_name = f"{self.config.nodes.prefix}{i:02d}"
            node_path = self.vault_path / node_name

            if node_path.exists():
                backup_file = node_path / "files_metadata.json"
                try:
                    with open(backup_file, "w", encoding="utf-8") as f:
                        f.write(backup_data)
                except Exception:
                    pass


def generate_file_id() -> str:
    """Generate a unique file ID."""
    return str(uuid.uuid4())


def get_timestamp() -> str:
    """Get current timestamp in ISO-8601 UTC format."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
