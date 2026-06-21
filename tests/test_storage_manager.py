"""Tests for the storage_manager module."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, IntegrityConfig, MetadataConfig, HealingConfig, LoggingConfig
from storage.storage_manager import StorageManager
from storage.node_manager import NodeManager
from storage.exceptions import VaultNotInitializedError, StorageError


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
def initialized_vault(test_config):
    """Create an initialized vault."""
    node_manager = NodeManager(test_config)
    node_manager.initialize_vault()
    return test_config


@pytest.fixture
def storage_manager(initialized_vault):
    """Create a storage manager with initialized vault."""
    return StorageManager(initialized_vault)


def test_storage_manager_initialization(initialized_vault):
    """Test that StorageManager initializes correctly."""
    manager = StorageManager(initialized_vault)
    assert manager.config is not None
    assert manager.node_manager is not None
    assert manager.chunker is not None
    assert manager.integrity_checker is not None
    assert manager.metadata_store is not None


def test_storage_manager_uninitialized_vault(test_config):
    """Test that StorageManager raises error for uninitialized vault."""
    with pytest.raises(VaultNotInitializedError):
        StorageManager(test_config)


def test_store_file_simple(storage_manager, temp_vault_path):
    """Test storing a simple file."""
    test_file = Path(temp_vault_path) / "test.txt"
    test_data = b"Test file content"
    test_file.write_bytes(test_data)
    
    file_id = storage_manager.store_file(str(test_file))
    
    assert file_id is not None
    assert storage_manager.metadata_store.file_exists(file_id)


def test_store_file_with_custom_id(storage_manager, temp_vault_path):
    """Test storing a file with custom ID."""
    test_file = Path(temp_vault_path) / "test.txt"
    test_file.write_bytes(b"Test content")
    
    custom_id = "my_custom_file_id"
    file_id = storage_manager.store_file(str(test_file), file_id=custom_id)
    
    assert file_id == custom_id


def test_store_file_not_found(storage_manager):
    """Test that storing non-existent file raises error."""
    with pytest.raises(FileNotFoundError):
        storage_manager.store_file("nonexistent.txt")


def test_store_file_creates_chunks(storage_manager, temp_vault_path):
    """Test that storing file creates chunks in nodes."""
    test_file = Path(temp_vault_path) / "test.bin"
    test_data = b"X" * 3000
    test_file.write_bytes(test_data)
    
    file_id = storage_manager.store_file(str(test_file))
    file_info = storage_manager.get_file_info(file_id)
    
    assert file_info["chunk_count"] == 3
    
    for chunk_record in file_info["chunks"]:
        assert len(chunk_record["nodes"]) == 2
        
        for node_id in chunk_record["nodes"]:
            node_path = storage_manager.node_manager.get_node_path(node_id)
            chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
            assert chunk_file.exists()


def test_store_file_metadata(storage_manager, temp_vault_path):
    """Test that storing file creates correct metadata."""
    test_file = Path(temp_vault_path) / "test.txt"
    test_data = b"Test metadata"
    test_file.write_bytes(test_data)
    
    file_id = storage_manager.store_file(str(test_file))
    file_info = storage_manager.get_file_info(file_id)
    
    assert file_info["filename"] == "test.txt"
    assert file_info["size"] == len(test_data)
    assert file_info["status"] == "healthy"
    assert file_info["chunk_size"] == 1024


def test_get_file_simple(storage_manager, temp_vault_path):
    """Test retrieving a stored file."""
    original_file = Path(temp_vault_path) / "original.txt"
    original_data = b"Original file content"
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_file = Path(temp_vault_path) / "retrieved.txt"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.exists()
    assert output_file.read_bytes() == original_data


def test_get_file_not_found(storage_manager):
    """Test that retrieving non-existent file raises error."""
    with pytest.raises(StorageError):
        storage_manager.get_file("nonexistent_id", "output.txt")


def test_get_file_verifies_hash(storage_manager, temp_vault_path):
    """Test that retrieved file hash is verified."""
    original_file = Path(temp_vault_path) / "original.bin"
    original_data = b"Y" * 2000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.read_bytes() == original_data


def test_list_files_empty(storage_manager):
    """Test listing files when vault is empty."""
    files = storage_manager.list_files()
    assert files == []


def test_list_files_multiple(storage_manager, temp_vault_path):
    """Test listing multiple stored files."""
    test_files = []
    for i in range(3):
        test_file = Path(temp_vault_path) / f"test_{i}.txt"
        test_file.write_bytes(f"Content {i}".encode())
        test_files.append(test_file)
        storage_manager.store_file(str(test_file))
    
    files = storage_manager.list_files()
    assert len(files) == 3
    
    filenames = [f["filename"] for f in files]
    assert "test_0.txt" in filenames
    assert "test_1.txt" in filenames
    assert "test_2.txt" in filenames


def test_get_file_info(storage_manager, temp_vault_path):
    """Test getting detailed file information."""
    test_file = Path(temp_vault_path) / "test.txt"
    test_data = b"Test file info"
    test_file.write_bytes(test_data)
    
    file_id = storage_manager.store_file(str(test_file))
    file_info = storage_manager.get_file_info(file_id)
    
    assert file_info["file_id"] == file_id
    assert file_info["filename"] == "test.txt"
    assert file_info["size"] == len(test_data)
    assert file_info["status"] == "healthy"
    assert "hash" in file_info
    assert "created_at" in file_info
    assert "chunks" in file_info


def test_delete_file_metadata_only(storage_manager, temp_vault_path):
    """Test deleting file metadata without deleting chunks."""
    test_file = Path(temp_vault_path) / "test.txt"
    test_file.write_bytes(b"Test delete")
    
    file_id = storage_manager.store_file(str(test_file))
    
    storage_manager.delete_file(file_id, delete_chunks=False)
    
    assert not storage_manager.metadata_store.file_exists(file_id)


def test_delete_file_with_chunks(storage_manager, temp_vault_path):
    """Test deleting file and its chunks."""
    test_file = Path(temp_vault_path) / "test.bin"
    test_file.write_bytes(b"X" * 3000)
    
    file_id = storage_manager.store_file(str(test_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_files = []
    for chunk_record in file_info["chunks"]:
        for node_id in chunk_record["nodes"]:
            node_path = storage_manager.node_manager.get_node_path(node_id)
            chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
            if chunk_file.exists():
                chunk_files.append(chunk_file)
    
    assert len(chunk_files) > 0
    
    storage_manager.delete_file(file_id, delete_chunks=True)
    
    for chunk_file in chunk_files:
        assert not chunk_file.exists()


def test_get_vault_stats(storage_manager, temp_vault_path):
    """Test getting vault statistics."""
    test_file1 = Path(temp_vault_path) / "test1.txt"
    test_file1.write_bytes(b"A" * 1000)
    storage_manager.store_file(str(test_file1))
    
    test_file2 = Path(temp_vault_path) / "test2.txt"
    test_file2.write_bytes(b"B" * 2000)
    storage_manager.store_file(str(test_file2))
    
    stats = storage_manager.get_vault_stats()
    
    assert stats["total_files"] == 2
    assert stats["healthy_files"] == 2
    assert stats["degraded_files"] == 0
    assert stats["total_size_bytes"] == 3000
    assert stats["total_chunks"] == 3
    assert stats["healthy_nodes"] == 5
    assert stats["total_nodes"] == 5


def test_round_trip_store_and_retrieve(storage_manager, temp_vault_path):
    """Test complete round trip: store and retrieve."""
    original_file = Path(temp_vault_path) / "original.bin"
    original_data = b"Round trip test data" * 100
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    retrieved_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(retrieved_file))
    
    assert retrieved_file.read_bytes() == original_data


def test_store_large_file(storage_manager, temp_vault_path):
    """Test storing a large file with multiple chunks."""
    test_file = Path(temp_vault_path) / "large.bin"
    large_data = b"L" * 10000
    test_file.write_bytes(large_data)
    
    file_id = storage_manager.store_file(str(test_file))
    file_info = storage_manager.get_file_info(file_id)
    
    assert file_info["chunk_count"] == 10
    
    retrieved_file = Path(temp_vault_path) / "retrieved_large.bin"
    storage_manager.get_file(file_id, str(retrieved_file))
    
    assert retrieved_file.read_bytes() == large_data


def test_store_empty_file(storage_manager, temp_vault_path):
    """Test storing an empty file."""
    test_file = Path(temp_vault_path) / "empty.txt"
    test_file.write_bytes(b"")
    
    file_id = storage_manager.store_file(str(test_file))
    file_info = storage_manager.get_file_info(file_id)
    
    assert file_info["size"] == 0
    assert file_info["chunk_count"] == 1
    
    retrieved_file = Path(temp_vault_path) / "retrieved_empty.txt"
    storage_manager.get_file(file_id, str(retrieved_file))
    
    assert retrieved_file.read_bytes() == b""


def test_replication_factor(storage_manager, temp_vault_path):
    """Test that chunks are replicated correctly."""
    test_file = Path(temp_vault_path) / "test.bin"
    test_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(test_file))
    file_info = storage_manager.get_file_info(file_id)
    
    for chunk_record in file_info["chunks"]:
        assert len(chunk_record["nodes"]) == 2
        assert chunk_record["status"] == "healthy"
