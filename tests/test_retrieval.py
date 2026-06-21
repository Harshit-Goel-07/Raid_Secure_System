"""Tests for file retrieval functionality."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, IntegrityConfig, MetadataConfig, HealingConfig, LoggingConfig
from storage.storage_manager import StorageManager
from storage.node_manager import NodeManager
from storage.integrity import IntegrityChecker
from storage.exceptions import StorageError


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
def storage_manager(test_config):
    """Create a storage manager with initialized vault."""
    node_manager = NodeManager(test_config)
    node_manager.initialize_vault()
    return StorageManager(test_config)


def test_retrieve_simple_file(storage_manager, temp_vault_path):
    """Test retrieving a simple stored file."""
    original_file = Path(temp_vault_path) / "original.txt"
    original_data = b"Simple test file"
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_file = Path(temp_vault_path) / "retrieved.txt"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.exists()
    assert output_file.read_bytes() == original_data


def test_retrieve_file_not_found(storage_manager, temp_vault_path):
    """Test that retrieving non-existent file raises error."""
    output_file = Path(temp_vault_path) / "output.txt"
    
    with pytest.raises(StorageError):
        storage_manager.get_file("nonexistent_id", str(output_file))


def test_retrieve_file_hash_verification(storage_manager, temp_vault_path):
    """Test that retrieved file hash matches original."""
    original_file = Path(temp_vault_path) / "original.bin"
    original_data = b"Hash verification test" * 100
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    output_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(output_file))
    
    checker = IntegrityChecker()
    retrieved_hash = checker.hash_file(str(output_file))
    
    assert retrieved_hash == file_info["hash"]


def test_retrieve_file_size_matches(storage_manager, temp_vault_path):
    """Test that retrieved file size matches original."""
    original_file = Path(temp_vault_path) / "original.bin"
    original_data = b"X" * 5000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    output_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.stat().st_size == file_info["size"]


def test_retrieve_empty_file(storage_manager, temp_vault_path):
    """Test retrieving an empty file."""
    original_file = Path(temp_vault_path) / "empty.txt"
    original_file.write_bytes(b"")
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_file = Path(temp_vault_path) / "retrieved_empty.txt"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.exists()
    assert output_file.stat().st_size == 0
    assert output_file.read_bytes() == b""


def test_retrieve_large_file(storage_manager, temp_vault_path):
    """Test retrieving a large file with multiple chunks."""
    original_file = Path(temp_vault_path) / "large.bin"
    original_data = b"L" * 10000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_file = Path(temp_vault_path) / "retrieved_large.bin"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.read_bytes() == original_data


def test_retrieve_file_multiple_times(storage_manager, temp_vault_path):
    """Test retrieving the same file multiple times."""
    original_file = Path(temp_vault_path) / "original.txt"
    original_data = b"Multi-retrieve test"
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    for i in range(3):
        output_file = Path(temp_vault_path) / f"retrieved_{i}.txt"
        storage_manager.get_file(file_id, str(output_file))
        assert output_file.read_bytes() == original_data


def test_retrieve_different_files(storage_manager, temp_vault_path):
    """Test retrieving multiple different files."""
    files_data = {}
    file_ids = {}
    
    for i in range(3):
        original_file = Path(temp_vault_path) / f"original_{i}.txt"
        data = f"File {i} content".encode() * 50
        original_file.write_bytes(data)
        files_data[i] = data
        file_ids[i] = storage_manager.store_file(str(original_file))
    
    for i in range(3):
        output_file = Path(temp_vault_path) / f"retrieved_{i}.txt"
        storage_manager.get_file(file_ids[i], str(output_file))
        assert output_file.read_bytes() == files_data[i]


def test_retrieve_with_missing_replica(storage_manager, temp_vault_path):
    """Test that retrieval works even with missing replica."""
    original_file = Path(temp_vault_path) / "original.bin"
    original_data = b"Y" * 2000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_to_delete = chunk_record["nodes"][0]
    
    node_path = storage_manager.node_manager.get_node_path(node_to_delete)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    
    if chunk_file.exists():
        chunk_file.unlink()
    
    output_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.read_bytes() == original_data


def test_retrieve_file_info_consistency(storage_manager, temp_vault_path):
    """Test that file info is consistent after retrieval."""
    original_file = Path(temp_vault_path) / "original.txt"
    original_data = b"Consistency test"
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    info_before = storage_manager.get_file_info(file_id)
    
    output_file = Path(temp_vault_path) / "retrieved.txt"
    storage_manager.get_file(file_id, str(output_file))
    
    info_after = storage_manager.get_file_info(file_id)
    
    assert info_before == info_after


def test_retrieve_preserves_file_content(storage_manager, temp_vault_path):
    """Test that retrieval preserves exact file content."""
    original_file = Path(temp_vault_path) / "original.bin"
    original_data = bytes(range(256)) * 10
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.read_bytes() == original_data


def test_retrieve_binary_file(storage_manager, temp_vault_path):
    """Test retrieving binary files with all byte values."""
    original_file = Path(temp_vault_path) / "binary.bin"
    original_data = bytes(range(256)) * 20
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(output_file))
    
    retrieved_data = output_file.read_bytes()
    assert retrieved_data == original_data
    assert len(retrieved_data) == len(original_data)


def test_retrieve_text_file_utf8(storage_manager, temp_vault_path):
    """Test retrieving UTF-8 text files."""
    original_file = Path(temp_vault_path) / "text_utf8.txt"
    original_text = "Hello, 世界! 🌍 Привет мир!"
    original_file.write_text(original_text, encoding='utf-8')
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_file = Path(temp_vault_path) / "retrieved_utf8.txt"
    storage_manager.get_file(file_id, str(output_file))
    
    retrieved_text = output_file.read_text(encoding='utf-8')
    assert retrieved_text == original_text


def test_retrieve_file_chunks_integrity(storage_manager, temp_vault_path):
    """Test that all chunks are retrieved with correct integrity."""
    original_file = Path(temp_vault_path) / "original.bin"
    original_data = b"C" * 3500
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    checker = IntegrityChecker()
    
    for chunk_record in file_info["chunks"]:
        for node_id in chunk_record["nodes"]:
            node_path = storage_manager.node_manager.get_node_path(node_id)
            chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
            
            if chunk_file.exists():
                chunk_data = chunk_file.read_bytes()
                chunk_hash = checker.hash_bytes(chunk_data)
                assert chunk_hash == chunk_record["chunk_hash"]
    
    output_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.read_bytes() == original_data


def test_retrieve_creates_output_directory(storage_manager, temp_vault_path):
    """Test that retrieval creates output directory if needed."""
    original_file = Path(temp_vault_path) / "original.txt"
    original_file.write_bytes(b"Test")
    
    file_id = storage_manager.store_file(str(original_file))
    
    output_dir = Path(temp_vault_path) / "subdir" / "nested"
    output_file = output_dir / "retrieved.txt"
    
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.exists()
    assert output_file.read_bytes() == b"Test"


def test_retrieve_file_metadata_preserved(storage_manager, temp_vault_path):
    """Test that file metadata is preserved in retrieval."""
    original_file = Path(temp_vault_path) / "original.txt"
    original_data = b"Metadata test"
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    output_file = Path(temp_vault_path) / "retrieved.txt"
    storage_manager.get_file(file_id, str(output_file))
    
    assert file_info["filename"] == "original.txt"
    assert file_info["size"] == len(original_data)
    assert file_info["status"] == "healthy"


def test_retrieve_sequential_files(storage_manager, temp_vault_path):
    """Test retrieving files in sequence."""
    file_ids = []
    original_data_list = []
    
    for i in range(5):
        original_file = Path(temp_vault_path) / f"original_{i}.txt"
        data = f"Sequential file {i}".encode() * 30
        original_file.write_bytes(data)
        file_ids.append(storage_manager.store_file(str(original_file)))
        original_data_list.append(data)
    
    for i, file_id in enumerate(file_ids):
        output_file = Path(temp_vault_path) / f"retrieved_{i}.txt"
        storage_manager.get_file(file_id, str(output_file))
        assert output_file.read_bytes() == original_data_list[i]


def test_retrieve_after_list(storage_manager, temp_vault_path):
    """Test that retrieval works after listing files."""
    original_file = Path(temp_vault_path) / "original.txt"
    original_data = b"List then retrieve"
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    files = storage_manager.list_files()
    assert len(files) == 1
    
    output_file = Path(temp_vault_path) / "retrieved.txt"
    storage_manager.get_file(file_id, str(output_file))
    
    assert output_file.read_bytes() == original_data
