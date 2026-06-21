"""Tests for the verifier module."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, IntegrityConfig, MetadataConfig, HealingConfig, LoggingConfig
from storage.verifier import Verifier, FileStatus, ChunkStatus
from storage.storage_manager import StorageManager
from storage.node_manager import NodeManager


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
def verifier(test_config):
    """Create a verifier with initialized vault."""
    node_manager = NodeManager(test_config)
    node_manager.initialize_vault()
    return Verifier(test_config)


@pytest.fixture
def storage_manager(test_config):
    """Create a storage manager with initialized vault."""
    node_manager = NodeManager(test_config)
    node_manager.initialize_vault()
    return StorageManager(test_config)


def test_verifier_initialization(verifier):
    """Test that Verifier initializes correctly."""
    assert verifier.config is not None
    assert verifier.storage_manager is not None
    assert verifier.integrity_checker is not None
    assert verifier.node_manager is not None


def test_verify_healthy_file(verifier, storage_manager, temp_vault_path):
    """Test verifying a healthy file."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test content")
    
    file_id = storage_manager.store_file(str(original_file))
    
    verification = verifier.verify_file(file_id)
    
    assert verification.file_id == file_id
    assert verification.status == FileStatus.HEALTHY
    assert verification.healthy_chunks == verification.chunk_count
    assert verification.missing_chunks == 0
    assert verification.corrupted_chunks == 0


def test_verify_file_not_found(verifier):
    """Test verifying non-existent file."""
    with pytest.raises(Exception):
        verifier.verify_file("nonexistent_id")


def test_verify_file_with_missing_chunk(verifier, storage_manager, temp_vault_path):
    """Test verifying file with missing chunk."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_to_delete = chunk_record["nodes"][0]
    
    node_path = verifier.node_manager.get_node_path(node_to_delete)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    verification = verifier.verify_file(file_id)
    
    assert verification.status == FileStatus.DEGRADED
    assert verification.missing_chunks > 0
    assert verification.get_recovery_percentage() < 100


def test_verify_file_with_corrupted_chunk(verifier, storage_manager, temp_vault_path):
    """Test verifying file with corrupted chunk."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"Y" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = verifier.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    
    chunk_file.write_bytes(b"CORRUPTED DATA")
    
    verification = verifier.verify_file(file_id)
    
    assert verification.corrupted_chunks > 0


def test_verify_all_files_empty_vault(verifier):
    """Test verifying all files in empty vault."""
    verifications = verifier.verify_all_files()
    
    assert verifications == []


def test_verify_all_files_multiple(verifier, storage_manager, temp_vault_path):
    """Test verifying multiple files."""
    file_ids = []
    for i in range(3):
        original_file = Path(temp_vault_path) / f"test_{i}.txt"
        original_file.write_bytes(f"Content {i}".encode())
        file_ids.append(storage_manager.store_file(str(original_file)))
    
    verifications = verifier.verify_all_files()
    
    assert len(verifications) == 3
    assert all(v.status == FileStatus.HEALTHY for v in verifications)


def test_get_vault_health_empty(verifier):
    """Test getting vault health for empty vault."""
    health = verifier.get_vault_health()
    
    assert health.total_files == 0
    assert health.healthy_files == 0
    assert health.total_chunks == 0
    assert health.is_healthy()


def test_get_vault_health_healthy(verifier, storage_manager, temp_vault_path):
    """Test getting vault health for healthy vault."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test" * 100)
    
    storage_manager.store_file(str(original_file))
    
    health = verifier.get_vault_health()
    
    assert health.total_files == 1
    assert health.healthy_files == 1
    assert health.degraded_files == 0
    assert health.unrecoverable_files == 0
    assert health.is_healthy()


def test_get_vault_health_degraded(verifier, storage_manager, temp_vault_path):
    """Test getting vault health for degraded vault."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = verifier.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    health = verifier.get_vault_health()
    
    assert health.degraded_files > 0
    assert not health.is_healthy()


def test_get_node_health(verifier, storage_manager, temp_vault_path):
    """Test getting node health status."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    storage_manager.store_file(str(original_file))
    
    node_health = verifier.get_node_health()
    
    assert len(node_health) == 5
    
    for node_id, health in node_health.items():
        assert "status" in health
        assert "chunk_count" in health
        assert "healthy_chunks" in health
        assert "corrupted_chunks" in health
        assert "accessible" in health


def test_get_node_health_all_healthy(verifier, storage_manager, temp_vault_path):
    """Test that all nodes are healthy initially."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    storage_manager.store_file(str(original_file))
    
    node_health = verifier.get_node_health()
    
    healthy_nodes = sum(1 for h in node_health.values() if h["status"] == "healthy")
    assert healthy_nodes > 0


def test_get_detailed_report(verifier, storage_manager, temp_vault_path):
    """Test getting detailed verification report."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    storage_manager.store_file(str(original_file))
    
    report = verifier.get_detailed_report()
    
    assert "vault_health" in report
    assert "file_verifications" in report
    assert "node_health" in report
    assert "summary" in report
    
    assert "overall_health_percentage" in report["summary"]
    assert "is_vault_healthy" in report["summary"]
    assert "action_required" in report["summary"]


def test_vault_health_percentage_healthy(verifier, storage_manager, temp_vault_path):
    """Test vault health percentage for healthy vault."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    storage_manager.store_file(str(original_file))
    
    health = verifier.get_vault_health()
    
    assert health.get_overall_health_percentage() == 100.0


def test_vault_health_percentage_degraded(verifier, storage_manager, temp_vault_path):
    """Test vault health percentage for degraded vault."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = verifier.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    health = verifier.get_vault_health()
    
    percentage = health.get_overall_health_percentage()
    assert percentage < 100.0
    assert percentage > 0.0


def test_file_recovery_percentage_healthy(verifier, storage_manager, temp_vault_path):
    """Test file recovery percentage for healthy file."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    file_id = storage_manager.store_file(str(original_file))
    
    verification = verifier.verify_file(file_id)
    
    assert verification.get_recovery_percentage() == 100.0


def test_file_recovery_percentage_degraded(verifier, storage_manager, temp_vault_path):
    """Test file recovery percentage for degraded file."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = verifier.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    verification = verifier.verify_file(file_id)
    
    percentage = verification.get_recovery_percentage()
    assert percentage < 100.0
    assert percentage > 0.0


def test_chunk_verification_healthy(verifier, storage_manager, temp_vault_path):
    """Test chunk verification for healthy chunk."""
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    file_id = storage_manager.store_file(str(original_file))
    
    verification = verifier.verify_file(file_id)
    
    assert all(c.is_healthy() for c in verification.chunks)


def test_chunk_verification_recoverable(verifier, storage_manager, temp_vault_path):
    """Test chunk verification for recoverable chunk."""
    original_file = Path(temp_vault_path) / "test.bin"
    original_file.write_bytes(b"X" * 2000)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = verifier.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    verification = verifier.verify_file(file_id)
    
    missing_chunk = verification.chunks[0]
    assert not missing_chunk.is_healthy()
    assert missing_chunk.is_recoverable()


def test_verify_multiple_files_with_issues(verifier, storage_manager, temp_vault_path):
    """Test verifying multiple files with some having issues."""
    file_ids = []
    for i in range(3):
        original_file = Path(temp_vault_path) / f"test_{i}.txt"
        original_file.write_bytes(f"Content {i}".encode() * 100)
        file_ids.append(storage_manager.store_file(str(original_file)))
    
    file_info = storage_manager.get_file_info(file_ids[1])
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = verifier.node_manager.get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    verifications = verifier.verify_all_files()
    
    assert len(verifications) == 3
    assert verifications[0].status == FileStatus.HEALTHY
    assert verifications[1].status == FileStatus.DEGRADED
    assert verifications[2].status == FileStatus.HEALTHY
