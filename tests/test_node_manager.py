"""Tests for the node_manager module."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, IntegrityConfig, MetadataConfig, HealingConfig, LoggingConfig
from storage.node_manager import NodeManager
from storage.exceptions import NodeNotFoundError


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


def test_node_manager_initialization(test_config):
    """Test that NodeManager initializes correctly."""
    manager = NodeManager(test_config)
    
    assert manager.vault_path == Path(test_config.vault.path)
    assert manager.node_count == 5
    assert manager.node_prefix == "node_"


def test_is_initialized_false_before_init(test_config):
    """Test that is_initialized returns False before initialization."""
    manager = NodeManager(test_config)
    assert manager.is_initialized() is False


def test_initialize_vault_creates_structure(test_config):
    """Test that initialize_vault creates all required directories."""
    manager = NodeManager(test_config)
    manager.initialize_vault()
    
    vault_path = Path(test_config.vault.path)
    assert vault_path.exists()
    
    for i in range(1, 6):
        node_path = vault_path / f"node_{i:02d}"
        assert node_path.exists()
        assert node_path.is_dir()
    
    assert (vault_path / "metadata").exists()
    assert (vault_path / "metadata" / "metadata_replica").exists()
    assert (vault_path / "snapshots").exists()
    assert (vault_path / "quarantine").exists()
    assert Path(test_config.logging.audit_log_path).exists()


def test_is_initialized_true_after_init(test_config):
    """Test that is_initialized returns True after initialization."""
    manager = NodeManager(test_config)
    manager.initialize_vault()
    
    assert manager.is_initialized() is True


def test_get_all_nodes(test_config):
    """Test getting all node identifiers."""
    manager = NodeManager(test_config)
    nodes = manager.get_all_nodes()
    
    assert len(nodes) == 5
    assert nodes == ["node_01", "node_02", "node_03", "node_04", "node_05"]


def test_get_node_path_success(test_config):
    """Test getting path to an existing node."""
    manager = NodeManager(test_config)
    manager.initialize_vault()
    
    node_path = manager.get_node_path("node_01")
    assert node_path == Path(test_config.vault.path) / "node_01"
    assert node_path.exists()


def test_get_node_path_not_found(test_config):
    """Test that get_node_path raises error for non-existent node."""
    manager = NodeManager(test_config)
    
    with pytest.raises(NodeNotFoundError):
        manager.get_node_path("node_01")


def test_get_healthy_nodes(test_config):
    """Test getting list of healthy nodes."""
    manager = NodeManager(test_config)
    manager.initialize_vault()
    
    healthy = manager.get_healthy_nodes()
    assert len(healthy) == 5
    
    (Path(test_config.vault.path) / "node_03").rmdir()
    
    healthy = manager.get_healthy_nodes()
    assert len(healthy) == 4
    assert "node_03" not in healthy


def test_get_metadata_path(test_config):
    """Test getting metadata directory path."""
    manager = NodeManager(test_config)
    manager.initialize_vault()
    
    metadata_path = manager.get_metadata_path()
    assert metadata_path == Path(test_config.vault.path) / "metadata"
    assert metadata_path.exists()


def test_get_files_json_path(test_config):
    """Test getting files.json path."""
    manager = NodeManager(test_config)
    
    files_json_path = manager.get_files_json_path()
    assert files_json_path == Path(test_config.vault.path) / "metadata" / "files.json"
