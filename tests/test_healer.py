"""Tests for the healer module."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, IntegrityConfig, MetadataConfig, HealingConfig, LoggingConfig
from storage.healer import Healer
from storage.storage_manager import StorageManager
from storage.node_manager import NodeManager
from storage.verifier import Verifier, FileStatus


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
def healer(test_config):
    """Create a healer with initialized vault."""
    node_manager = NodeManager(test_config)
    node_manager.initialize_vault()
    return Healer(test_config)


@pytest.fixture
def storage_manager(test_config):
    """Create a storage manager with initialized vault."""
    node_manager = NodeManager(test_config)
    node_manager.initialize_vault()
    return StorageManager(test_config)


def test_healer_initialization(healer):
    """Test that Healer initializes correctly."""
    assert healer.config is not None
    assert healer.storage_manager is not None
    assert healer.verifier is not None
    assert healer.node_manager is not None


def test_repair_healthy_file(healer, storage_manager, temp_vault_path):
    """Test repairing a healthy file (should skip)."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test content")
    
    file_id = storage_manager.store_file(str(original_file))
    
    file_repair = healer.repair_file(file_id)
    
    assert file_repair.status == "healthy"
    assert file_repair.success


def test_repair_missing_chunk(healer, storage_manager, temp_vault_path):
    """Test repairing a file with missing chunk."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_to_delete = chunk_record["nodes"][0]
    
    node_path = healer.node_manager.get_node_path(node_to_delete)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    file_repair = healer.repair_file(file_id)
    
    assert file_repair.chunks_repaired > 0
    assert file_repair.success
    
    assert chunk_file.exists()


def test_repair_corrupted_chunk(healer, storage_manager, temp_vault_path):
    """Test repairing a file with corrupted chunk."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"Y" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = healer.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    
    chunk_file.write_bytes(b"CORRUPTED DATA")
    
    file_repair = healer.repair_file(file_id)
    
    assert file_repair.chunks_repaired > 0
    assert file_repair.success


def test_repair_file_not_found(healer):
    """Test repairing non-existent file."""
    file_repair = healer.repair_file("nonexistent_id")
    
    assert not file_repair.success
    assert file_repair.error is not None


def test_repair_dry_run(healer, storage_manager, temp_vault_path):
    """Test repair in dry-run mode."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_to_delete = chunk_record["nodes"][0]
    
    node_path = healer.node_manager.get_node_path(node_to_delete)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    file_repair = healer.repair_file(file_id, dry_run=True)
    
    assert not chunk_file.exists()


def test_repair_all_files_empty_vault(healer):
    """Test repairing all files in empty vault."""
    report = healer.repair_all_files()
    
    assert report.files_repaired == 0
    assert report.files_skipped == 0
    assert report.files_failed == 0


def test_repair_all_files_healthy(healer, storage_manager, temp_vault_path):
    """Test repairing all healthy files."""
    for i in range(3):
        original_file = Path(temp_vault_path) / f"test_{i}.txt"
        original_file.write_bytes(f"Content {i}".encode())
        storage_manager.store_file(str(original_file))
    
    report = healer.repair_all_files()
    
    assert report.files_skipped == 3
    assert report.files_repaired == 0
    assert report.files_failed == 0


def test_repair_all_files_with_issues(healer, storage_manager, temp_vault_path):
    """Test repairing multiple files with some having issues."""
    file_ids = []
    for i in range(3):
        original_file = Path(temp_vault_path) / f"test_{i}.txt"
        original_file.write_bytes(f"Content {i}".encode() * 100)
        file_ids.append(storage_manager.store_file(str(original_file)))
    
    file_info = storage_manager.get_file_info(file_ids[1])
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = healer.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    report = healer.repair_all_files()
    
    assert report.files_repaired == 1
    assert report.files_skipped == 2
    assert report.files_failed == 0


def test_repair_all_files_dry_run(healer, storage_manager, temp_vault_path):
    """Test repair all in dry-run mode."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_to_delete = chunk_record["nodes"][0]
    
    node_path = healer.node_manager.get_node_path(node_to_delete)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    report = healer.repair_all_files(dry_run=True)
    
    assert report.dry_run
    assert not chunk_file.exists()


def test_repair_summary(healer, storage_manager, temp_vault_path):
    """Test getting repair summary."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    storage_manager.store_file(str(original_file))
    
    report = healer.repair_all_files()
    summary = healer.get_repair_summary(report)
    
    assert "dry_run" in summary
    assert "files_repaired" in summary
    assert "files_skipped" in summary
    assert "total_chunks_repaired" in summary
    assert "success" in summary


def test_repair_updates_metadata(healer, storage_manager, temp_vault_path):
    """Test that repair updates file metadata."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    
    file_info_before = storage_manager.get_file_info(file_id)
    assert file_info_before["status"] == "healthy"
    
    file_info = storage_manager.get_file_info(file_id)
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = healer.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    healer.repair_file(file_id)
    
    file_info_after = storage_manager.get_file_info(file_id)
    assert file_info_after["status"] == "healthy"


def test_repair_multiple_missing_chunks(healer, storage_manager, temp_vault_path):
    """Test repairing file with multiple missing chunks."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"Z" * 3500)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    for i in range(2):
        chunk_record = file_info["chunks"][i]
        node_id = chunk_record["nodes"][0]
        
        node_path = healer.node_manager.get_node_path(node_id)
        chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
        chunk_file.unlink()
    
    file_repair = healer.repair_file(file_id)
    
    assert file_repair.chunks_repaired >= 2
    assert file_repair.success


def test_repair_verifies_after_repair(healer, storage_manager, temp_vault_path):
    """Test that repaired file passes verification."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"W" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = healer.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    healer.repair_file(file_id)
    
    verifier = Verifier(healer.config)
    verification = verifier.verify_file(file_id)
    
    assert verification.status == FileStatus.HEALTHY


def test_repair_preserves_file_content(healer, storage_manager, temp_vault_path):
    """Test that repair preserves original file content."""
    original_file = Path(temp_vault_path) / "original.bin"
    original_data = b"Original content" * 100
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = healer.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    healer.repair_file(file_id)
    
    retrieved_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(retrieved_file))
    
    assert retrieved_file.read_bytes() == original_data


def test_repair_handles_all_replicas_missing(healer, storage_manager, temp_vault_path):
    """Test repair when all replicas of a chunk are missing."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"V" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    
    for node_id in chunk_record["nodes"]:
        node_path = healer.node_manager.get_node_path(node_id)
        chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
        if chunk_file.exists():
            chunk_file.unlink()
    
    file_repair = healer.repair_file(file_id)
    
    assert not file_repair.success
    assert file_repair.chunks_failed > 0
