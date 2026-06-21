"""Metadata storage and management for stored files."""

import json
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
import uuid
from storage.config import Config
from storage.exceptions import FileNotFoundError as StorageFileNotFoundError, MetadataCorruptedError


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
        recovery_status: str = "healthy"
    ):
        """
        Initialize a file record.
        
        Args:
            file_id: Unique identifier for the file.
            original_filename: Original filename.
            original_size: Size of original file in bytes.
            original_hash: SHA-256 hash of original file.
            chunk_size: Size of each chunk in bytes.
            chunks: List of chunk metadata dictionaries.
            created_at: ISO format timestamp of when file was stored.
            recovery_status: Status of file (healthy, degraded, unrecoverable).
        """
        self.file_id = file_id
        self.original_filename = original_filename
        self.original_size = original_size
        self.original_hash = original_hash
        self.chunk_size = chunk_size
        self.chunks = chunks
        self.created_at = created_at
        self.recovery_status = recovery_status
    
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
            "recovery_status": self.recovery_status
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
            recovery_status=data.get("recovery_status", "healthy")
        )


class MetadataStore:
    """Manages file metadata storage and retrieval."""
    
    def __init__(self, config: Config):
        """
        Initialize metadata store.
        
        Args:
            config: Configuration object.
        """
        self.config = config
        self.vault_path = Path(config.vault.path)
        self.metadata_path = self.vault_path / "metadata"
        self.files_json_path = self.metadata_path / "files.json"
        self.metadata_replica_path = self.metadata_path / "metadata_replica"
    
    def initialize(self) -> None:
        """Initialize metadata directories and files."""
        self.metadata_path.mkdir(parents=True, exist_ok=True)
        self.metadata_replica_path.mkdir(parents=True, exist_ok=True)
        
        if not self.files_json_path.exists():
            self._save_metadata({})
    
    def add_file(self, file_record: FileRecord) -> None:
        """
        Add a file record to metadata.
        
        Args:
            file_record: FileRecord object to add.
        """
        metadata = self._load_metadata()
        metadata[file_record.file_id] = file_record.to_dict()
        self._save_metadata(metadata)
    
    def get_file(self, file_id: str) -> FileRecord:
        """
        Retrieve a file record by ID.
        
        Args:
            file_id: File ID to retrieve.
            
        Returns:
            FileRecord object.
            
        Raises:
            StorageFileNotFoundError: If file_id not found.
        """
        metadata = self._load_metadata()
        
        if file_id not in metadata:
            raise StorageFileNotFoundError(f"File not found: {file_id}")
        
        return FileRecord.from_dict(metadata[file_id])
    
    def get_all_files(self) -> List[FileRecord]:
        """
        Retrieve all file records.
        
        Returns:
            List of FileRecord objects.
        """
        metadata = self._load_metadata()
        return [FileRecord.from_dict(data) for data in metadata.values()]
    
    def update_file(self, file_record: FileRecord) -> None:
        """
        Update an existing file record.
        
        Args:
            file_record: FileRecord object with updated data.
        """
        metadata = self._load_metadata()
        
        if file_record.file_id not in metadata:
            raise StorageFileNotFoundError(f"File not found: {file_record.file_id}")
        
        metadata[file_record.file_id] = file_record.to_dict()
        self._save_metadata(metadata)
    
    def delete_file(self, file_id: str) -> None:
        """
        Delete a file record from metadata.
        
        Args:
            file_id: File ID to delete.
            
        Raises:
            StorageFileNotFoundError: If file_id not found.
        """
        metadata = self._load_metadata()
        
        if file_id not in metadata:
            raise StorageFileNotFoundError(f"File not found: {file_id}")
        
        del metadata[file_id]
        self._save_metadata(metadata)
    
    def file_exists(self, file_id: str) -> bool:
        """
        Check if a file record exists.
        
        Args:
            file_id: File ID to check.
            
        Returns:
            True if file exists, False otherwise.
        """
        metadata = self._load_metadata()
        return file_id in metadata
    
    def get_file_count(self) -> int:
        """
        Get the total number of stored files.
        
        Returns:
            Number of files in metadata.
        """
        metadata = self._load_metadata()
        return len(metadata)
    
    def _load_metadata(self) -> Dict[str, Any]:
        """
        Load metadata from JSON file.
        
        Returns:
            Dictionary of file records.
            
        Raises:
            MetadataCorruptedError: If JSON is invalid.
        """
        if not self.files_json_path.exists():
            return {}
        
        try:
            with open(self.files_json_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            raise MetadataCorruptedError(f"Invalid JSON in metadata: {e}")
        except Exception as e:
            raise MetadataCorruptedError(f"Error reading metadata: {e}")
    
    def _save_metadata(self, metadata: Dict[str, Any]) -> None:
        """
        Save metadata to JSON file with atomic write.
        
        Args:
            metadata: Dictionary of file records to save.
        """
        temp_path = self.files_json_path.with_suffix('.tmp')
        
        try:
            with open(temp_path, 'w', encoding='utf-8') as f:
                json.dump(metadata, f, indent=2)
            
            temp_path.replace(self.files_json_path)
            
            self._backup_metadata(metadata)
        except Exception as e:
            if temp_path.exists():
                temp_path.unlink()
            raise MetadataCorruptedError(f"Error writing metadata: {e}")
    
    def _backup_metadata(self, metadata: Dict[str, Any]) -> None:
        """
        Create backup copies of metadata in replica directories.
        
        Args:
            metadata: Dictionary of file records to backup.
        """
        backup_data = json.dumps(metadata, indent=2)
        
        for i in range(1, self.config.metadata.replica_count + 1):
            node_name = f"{self.config.nodes.prefix}{i:02d}"
            node_path = self.vault_path / node_name
            
            if node_path.exists():
                backup_file = node_path / "files_metadata.json"
                try:
                    with open(backup_file, 'w', encoding='utf-8') as f:
                        f.write(backup_data)
                except Exception:
                    pass


def generate_file_id() -> str:
    """
    Generate a unique file ID.
    
    Returns:
        UUID-based file ID.
    """
    return str(uuid.uuid4())


def get_timestamp() -> str:
    """
    Get current timestamp in ISO format.
    
    Returns:
        ISO format timestamp string.
    """
    return datetime.utcnow().isoformat() + "Z"
