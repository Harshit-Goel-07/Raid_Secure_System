"""Custom exception classes for the storage system."""


class StorageError(Exception):
    """Base exception for all storage-related errors."""
    pass


class VaultNotInitializedError(StorageError):
    """Raised when vault operations are attempted before initialization."""
    pass


class NodeNotFoundError(StorageError):
    """Raised when a storage node is not found."""
    pass


class ChunkNotFoundError(StorageError):
    """Raised when a chunk cannot be found in any node."""
    pass


class FileCorruptedError(StorageError):
    """Raised when file integrity verification fails."""
    pass


class MetadataCorruptedError(StorageError):
    """Raised when metadata file is corrupted or unreadable."""
    pass


class InsufficientReplicasError(StorageError):
    """Raised when not enough replica copies exist for recovery."""
    pass


class FileAlreadyExistsError(StorageError):
    """Raised when attempting to store a file that already exists."""
    pass


class FileNotFoundError(StorageError):
    """Raised when a requested file_id is not found in metadata."""
    pass
