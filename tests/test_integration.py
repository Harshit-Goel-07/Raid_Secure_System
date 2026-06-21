"""Integration tests for the complete storage system."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, IntegrityConfig, MetadataConfig, HealingConfig, LoggingConfig
from storage.storage_manager import StorageManager
from storage.verifier import Verifier, FileStatus
from storage.healer import Healer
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
def initialized_system(test_config):
    """Create an initialized storage system."""
    node_manager = NodeManager(test_config)
    node_manager.initialize_vault()
    return {
        "config": test_config,
        "storage_manager": StorageManager(test_config),
        "verifier": Verifier(test_config),
        "healer": Healer(test_config)
    }


def test_complete_workflow_single_file(initialized_system, temp_vault_path):
    """Test complete workflow: store, retrieve, verify."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    
    original_file = Path(temp_vault_path) / "document.pdf"
    original_data = b"PDF Content" * 100
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    verification = verifier.verify_file(file_id)
    assert verification.status == FileStatus.HEALTHY
    
    retrieved_file = Path(temp_vault_path) / "retrieved.pdf"
    storage_manager.get_file(file_id, str(retrieved_file))
    
    assert retrieved_file.read_bytes() == original_data


def test_complete_workflow_multiple_files(initialized_system, temp_vault_path):
    """Test workflow with multiple files."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    
    file_ids = []
    original_data = {}
    
    for i in range(3):
        original_file = Path(temp_vault_path) / f"file_{i}.bin"
        data = f"File {i} content".encode() * 50
        original_file.write_bytes(data)
        file_id = storage_manager.store_file(str(original_file))
        file_ids.append(file_id)
        original_data[file_id] = data
    
    files = storage_manager.list_files()
    assert len(files) == 3
    
    for file_id in file_ids:
        verification = verifier.verify_file(file_id)
        assert verification.status == FileStatus.HEALTHY
        
        retrieved_file = Path(temp_vault_path) / f"retrieved_{file_id[:8]}.bin"
        storage_manager.get_file(file_id, str(retrieved_file))
        assert retrieved_file.read_bytes() == original_data[file_id]


def test_corruption_detection_and_repair(initialized_system, temp_vault_path):
    """Test detection and repair of corrupted chunks."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    healer = initialized_system["healer"]
    node_manager = initialized_system["config"]
    
    original_file = Path(temp_vault_path) / "test.bin"
    original_data = b"X" * 2000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    verification_before = verifier.verify_file(file_id)
    assert verification_before.status == FileStatus.HEALTHY
    
    file_info = storage_manager.get_file_info(file_id)
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = NodeManager(initialized_system["config"]).get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.write_bytes(b"CORRUPTED")
    
    verification_after_corruption = verifier.verify_file(file_id)
    assert verification_after_corruption.status == FileStatus.DEGRADED
    
    file_repair = healer.repair_file(file_id)
    assert file_repair.success
    
    verification_after_repair = verifier.verify_file(file_id)
    assert verification_after_repair.status == FileStatus.HEALTHY


def test_missing_chunk_detection_and_repair(initialized_system, temp_vault_path):
    """Test detection and repair of missing chunks."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    healer = initialized_system["healer"]
    
    original_file = Path(temp_vault_path) / "test.bin"
    original_data = b"Y" * 2000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    
    file_info = storage_manager.get_file_info(file_id)
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = NodeManager(initialized_system["config"]).get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    verification_degraded = verifier.verify_file(file_id)
    assert verification_degraded.status == FileStatus.DEGRADED
    
    file_repair = healer.repair_file(file_id)
    assert file_repair.success
    assert chunk_file.exists()
    
    verification_healthy = verifier.verify_file(file_id)
    assert verification_healthy.status == FileStatus.HEALTHY


def test_vault_health_monitoring(initialized_system, temp_vault_path):
    """Test vault health monitoring across operations."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    
    health_empty = verifier.get_vault_health()
    assert health_empty.total_files == 0
    assert health_empty.is_healthy()
    
    for i in range(3):
        original_file = Path(temp_vault_path) / f"file_{i}.txt"
        original_file.write_bytes(f"Content {i}".encode())
        storage_manager.store_file(str(original_file))
    
    health_populated = verifier.get_vault_health()
    assert health_populated.total_files == 3
    assert health_populated.healthy_files == 3
    assert health_populated.is_healthy()


def test_large_file_handling(initialized_system, temp_vault_path):
    """Test handling of large files with many chunks."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    
    original_file = Path(temp_vault_path) / "large.bin"
    original_data = b"L" * 10000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    assert file_info["chunk_count"] == 10
    
    verification = verifier.verify_file(file_id)
    assert verification.status == FileStatus.HEALTHY
    assert verification.chunk_count == 10
    
    retrieved_file = Path(temp_vault_path) / "retrieved_large.bin"
    storage_manager.get_file(file_id, str(retrieved_file))
    
    assert retrieved_file.read_bytes() == original_data


def test_empty_file_handling(initialized_system, temp_vault_path):
    """Test handling of empty files."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    
    original_file = Path(temp_vault_path) / "empty.txt"
    original_file.write_bytes(b"")
    
    file_id = storage_manager.store_file(str(original_file))
    
    verification = verifier.verify_file(file_id)
    assert verification.status == FileStatus.HEALTHY
    
    retrieved_file = Path(temp_vault_path) / "retrieved_empty.txt"
    storage_manager.get_file(file_id, str(retrieved_file))
    
    assert retrieved_file.stat().st_size == 0


def test_batch_repair_workflow(initialized_system, temp_vault_path):
    """Test batch repair of multiple degraded files."""
    storage_manager = initialized_system["storage_manager"]
    healer = initialized_system["healer"]
    
    file_ids = []
    for i in range(3):
        original_file = Path(temp_vault_path) / f"file_{i}.bin"
        original_file.write_bytes(f"Content {i}".encode() * 100)
        file_ids.append(storage_manager.store_file(str(original_file)))
    
    for i in [0, 2]:
        file_info = storage_manager.get_file_info(file_ids[i])
        chunk_record = file_info["chunks"][0]
        node_id = chunk_record["nodes"][0]
        
        node_path = NodeManager(initialized_system["config"]).get_node_path(node_id)
        chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
        chunk_file.unlink()
    
    report = healer.repair_all_files()
    
    assert report.files_repaired == 2
    assert report.files_skipped == 1
    assert report.files_failed == 0


def test_retrieval_with_missing_replica(initialized_system, temp_vault_path):
    """Test that retrieval works even with missing replicas."""
    storage_manager = initialized_system["storage_manager"]
    
    original_file = Path(temp_vault_path) / "test.bin"
    original_data = b"R" * 2000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    chunk_record = file_info["chunks"][0]
    node_id = chunk_record["nodes"][0]
    
    node_path = NodeManager(initialized_system["config"]).get_node_path(node_id)
    chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
    chunk_file.unlink()
    
    retrieved_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(retrieved_file))
    
    assert retrieved_file.read_bytes() == original_data


def test_metadata_consistency(initialized_system, temp_vault_path):
    """Test metadata consistency across operations."""
    storage_manager = initialized_system["storage_manager"]
    
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    file_id = storage_manager.store_file(str(original_file))
    
    info1 = storage_manager.get_file_info(file_id)
    info2 = storage_manager.get_file_info(file_id)
    
    assert info1 == info2
    assert info1["file_id"] == file_id
    assert info1["status"] == "healthy"


def test_file_deletion_workflow(initialized_system, temp_vault_path):
    """Test file deletion and cleanup."""
    storage_manager = initialized_system["storage_manager"]
    
    original_file = Path(temp_vault_path) / "test.txt"
    original_file.write_bytes(b"Test")
    
    file_id = storage_manager.store_file(str(original_file))
    
    assert storage_manager.metadata_store.file_exists(file_id)
    
    storage_manager.delete_file(file_id, delete_chunks=True)
    
    assert not storage_manager.metadata_store.file_exists(file_id)


def test_concurrent_file_operations(initialized_system, temp_vault_path):
    """Test multiple file operations in sequence."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    
    file_ids = []
    
    for i in range(5):
        original_file = Path(temp_vault_path) / f"file_{i}.txt"
        original_file.write_bytes(f"Content {i}".encode())
        file_id = storage_manager.store_file(str(original_file))
        file_ids.append(file_id)
    
    for file_id in file_ids:
        verification = verifier.verify_file(file_id)
        assert verification.status == FileStatus.HEALTHY
    
    for i, file_id in enumerate(file_ids):
        retrieved_file = Path(temp_vault_path) / f"retrieved_{i}.txt"
        storage_manager.get_file(file_id, str(retrieved_file))
        assert retrieved_file.read_bytes() == f"Content {i}".encode()


def test_vault_stats_accuracy(initialized_system, temp_vault_path):
    """Test accuracy of vault statistics."""
    storage_manager = initialized_system["storage_manager"]
    
    for i in range(3):
        original_file = Path(temp_vault_path) / f"file_{i}.txt"
        data = f"File {i}".encode() * 50
        original_file.write_bytes(data)
        storage_manager.store_file(str(original_file))
    
    stats = storage_manager.get_vault_stats()
    
    assert stats["total_files"] == 3
    assert stats["healthy_files"] == 3
    assert stats["degraded_files"] == 0
    assert stats["total_chunks"] == 3
    assert stats["healthy_nodes"] == 5
    assert stats["total_nodes"] == 5


def test_recovery_after_multiple_failures(initialized_system, temp_vault_path):
    """Test system recovery after multiple simultaneous failures."""
    storage_manager = initialized_system["storage_manager"]
    verifier = initialized_system["verifier"]
    healer = initialized_system["healer"]
    
    original_file = Path(temp_vault_path) / "test.bin"
    original_data = b"M" * 3000
    original_file.write_bytes(original_data)
    
    file_id = storage_manager.store_file(str(original_file))
    file_info = storage_manager.get_file_info(file_id)
    
    for i in range(2):
        chunk_record = file_info["chunks"][i]
        node_id = chunk_record["nodes"][0]
        
        node_path = NodeManager(initialized_system["config"]).get_node_path(node_id)
        chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
        chunk_file.unlink()
    
    verification_degraded = verifier.verify_file(file_id)
    assert verification_degraded.status == FileStatus.DEGRADED
    
    healer.repair_file(file_id)
    
    verification_healthy = verifier.verify_file(file_id)
    assert verification_healthy.status == FileStatus.HEALTHY
    
    retrieved_file = Path(temp_vault_path) / "retrieved.bin"
    storage_manager.get_file(file_id, str(retrieved_file))
    assert retrieved_file.read_bytes() == original_data
