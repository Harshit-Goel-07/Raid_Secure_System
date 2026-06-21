"""Tests for the metadata_store module."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, IntegrityConfig, MetadataConfig, HealingConfig, LoggingConfig
from storage.metadata_store import MetadataStore, FileRecord, generate_file_id, get_timestamp
from storage.exceptions import FileNotFoundError as StorageFileNotFoundError, MetadataCorruptedError


@pytest.fixture
def temp_vault_path():
    """Create a temporary directory for testing."""
    temp_dir = tempfile.mkdtemp()
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def test_config(temp_vault_path):
    """Create a test configuration."""
    return Config(
        vault=VaultConfig(path=temp_vault_path, max_capacity_gb=1),
        nodes=NodesConfig(count=5, prefix="node_"),
        chunking=ChunkingConfig(chunk_size_bytes=1024, replication_factor=2),
        integrity=IntegrityConfig(hash_algorithm="sha256"),
        metadata=MetadataConfig(replica_count=1),
        healing=HealingConfig(auto_heal_enabled=False, dry_run=False),
        logging=LoggingConfig(level="INFO", audit_log_path=f"{temp_vault_path}/audit.log")
    )


@pytest.fixture
def metadata_store(test_config):
    """Create a metadata store."""
    store = MetadataStore(test_config)
    store.initialize()
    return store


def test_file_record_initialization():
    """Test FileRecord initialization."""
    chunks = [{"chunk_id": "chunk_0", "chunk_hash": "abc123"}]
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=chunks,
        created_at="2026-06-15T10:30:00Z",
        recovery_status="healthy"
    )
    
    assert record.file_id == "file_1"
    assert record.original_filename == "test.txt"
    assert record.original_size == 1024
    assert record.recovery_status == "healthy"


def test_file_record_to_dict():
    """Test FileRecord to_dict conversion."""
    chunks = [{"chunk_id": "chunk_0"}]
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=chunks,
        created_at="2026-06-15T10:30:00Z"
    )
    
    data = record.to_dict()
    
    assert data["file_id"] == "file_1"
    assert data["original_filename"] == "test.txt"
    assert data["chunks"] == chunks


def test_file_record_from_dict():
    """Test FileRecord from_dict creation."""
    data = {
        "file_id": "file_1",
        "original_filename": "test.txt",
        "original_size": 1024,
        "original_hash": "hash123",
        "chunk_size": 512,
        "chunks": [{"chunk_id": "chunk_0"}],
        "created_at": "2026-06-15T10:30:00Z",
        "recovery_status": "healthy"
    }
    
    record = FileRecord.from_dict(data)
    
    assert record.file_id == "file_1"
    assert record.original_filename == "test.txt"
    assert record.recovery_status == "healthy"


def test_metadata_store_initialization(metadata_store):
    """Test that metadata store initializes correctly."""
    assert metadata_store.metadata_path.exists()
    assert metadata_store.files_json_path.exists()


def test_add_file(metadata_store):
    """Test adding a file record."""
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=[],
        created_at=get_timestamp()
    )
    
    metadata_store.add_file(record)
    
    assert metadata_store.file_exists("file_1")


def test_get_file(metadata_store):
    """Test retrieving a file record."""
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=[],
        created_at=get_timestamp()
    )
    
    metadata_store.add_file(record)
    retrieved = metadata_store.get_file("file_1")
    
    assert retrieved.file_id == "file_1"
    assert retrieved.original_filename == "test.txt"


def test_get_file_not_found(metadata_store):
    """Test that getting non-existent file raises error."""
    with pytest.raises(StorageFileNotFoundError):
        metadata_store.get_file("nonexistent")


def test_get_all_files(metadata_store):
    """Test retrieving all file records."""
    for i in range(3):
        record = FileRecord(
            file_id=f"file_{i}",
            original_filename=f"test_{i}.txt",
            original_size=1024,
            original_hash=f"hash_{i}",
            chunk_size=512,
            chunks=[],
            created_at=get_timestamp()
        )
        metadata_store.add_file(record)
    
    files = metadata_store.get_all_files()
    
    assert len(files) == 3


def test_update_file(metadata_store):
    """Test updating a file record."""
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=[],
        created_at=get_timestamp(),
        recovery_status="healthy"
    )
    
    metadata_store.add_file(record)
    
    record.recovery_status = "degraded"
    metadata_store.update_file(record)
    
    updated = metadata_store.get_file("file_1")
    assert updated.recovery_status == "degraded"


def test_update_file_not_found(metadata_store):
    """Test that updating non-existent file raises error."""
    record = FileRecord(
        file_id="nonexistent",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=[],
        created_at=get_timestamp()
    )
    
    with pytest.raises(StorageFileNotFoundError):
        metadata_store.update_file(record)


def test_delete_file(metadata_store):
    """Test deleting a file record."""
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=[],
        created_at=get_timestamp()
    )
    
    metadata_store.add_file(record)
    assert metadata_store.file_exists("file_1")
    
    metadata_store.delete_file("file_1")
    assert not metadata_store.file_exists("file_1")


def test_delete_file_not_found(metadata_store):
    """Test that deleting non-existent file raises error."""
    with pytest.raises(StorageFileNotFoundError):
        metadata_store.delete_file("nonexistent")


def test_file_exists(metadata_store):
    """Test checking if file exists."""
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=[],
        created_at=get_timestamp()
    )
    
    assert not metadata_store.file_exists("file_1")
    
    metadata_store.add_file(record)
    
    assert metadata_store.file_exists("file_1")


def test_get_file_count(metadata_store):
    """Test getting file count."""
    assert metadata_store.get_file_count() == 0
    
    for i in range(3):
        record = FileRecord(
            file_id=f"file_{i}",
            original_filename=f"test_{i}.txt",
            original_size=1024,
            original_hash=f"hash_{i}",
            chunk_size=512,
            chunks=[],
            created_at=get_timestamp()
        )
        metadata_store.add_file(record)
    
    assert metadata_store.get_file_count() == 3


def test_generate_file_id():
    """Test file ID generation."""
    id1 = generate_file_id()
    id2 = generate_file_id()
    
    assert isinstance(id1, str)
    assert isinstance(id2, str)
    assert id1 != id2
    assert len(id1) == 36


def test_get_timestamp():
    """Test timestamp generation."""
    ts = get_timestamp()
    
    assert isinstance(ts, str)
    assert "T" in ts
    assert ts.endswith("Z")


def test_metadata_persistence(test_config):
    """Test that metadata persists across store instances."""
    store1 = MetadataStore(test_config)
    store1.initialize()
    
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=[],
        created_at=get_timestamp()
    )
    
    store1.add_file(record)
    
    store2 = MetadataStore(test_config)
    retrieved = store2.get_file("file_1")
    
    assert retrieved.file_id == "file_1"
    assert retrieved.original_filename == "test.txt"


def test_metadata_json_format(metadata_store):
    """Test that metadata is stored in correct JSON format."""
    record = FileRecord(
        file_id="file_1",
        original_filename="test.txt",
        original_size=1024,
        original_hash="hash123",
        chunk_size=512,
        chunks=[{"chunk_id": "chunk_0"}],
        created_at=get_timestamp()
    )
    
    metadata_store.add_file(record)
    
    with open(metadata_store.files_json_path, 'r') as f:
        content = f.read()
    
    assert "file_1" in content
    assert "test.txt" in content
    assert "hash123" in content
