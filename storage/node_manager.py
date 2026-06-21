"""Storage node management for creating and checking node folders."""

from pathlib import Path
from typing import List
from storage.config import Config
from storage.exceptions import VaultNotInitializedError, NodeNotFoundError


class NodeManager:
    """Manages storage node folders in the vault."""
    
    def __init__(self, config: Config):
        """
        Initialize the node manager.
        
        Args:
            config: Configuration object containing vault and node settings.
        """
        self.config = config
        self.vault_path = Path(config.vault.path)
        self.node_count = config.nodes.count
        self.node_prefix = config.nodes.prefix
    
    def initialize_vault(self) -> None:
        """
        Initialize the vault directory structure.
        
        Creates the vault directory, all node folders, metadata directory,
        audit log file, snapshots directory, and quarantine directory.
        
        Raises:
            OSError: If directory creation fails.
        """
        self.vault_path.mkdir(parents=True, exist_ok=True)
        
        for i in range(1, self.node_count + 1):
            node_name = f"{self.node_prefix}{i:02d}"
            node_path = self.vault_path / node_name
            node_path.mkdir(exist_ok=True)
        
        metadata_path = self.vault_path / "metadata"
        metadata_path.mkdir(exist_ok=True)
        
        metadata_replica_path = metadata_path / "metadata_replica"
        metadata_replica_path.mkdir(exist_ok=True)
        
        audit_log_path = Path(self.config.logging.audit_log_path)
        audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        if not audit_log_path.exists():
            audit_log_path.touch()
        
        snapshots_path = self.vault_path / "snapshots"
        snapshots_path.mkdir(exist_ok=True)
        
        quarantine_path = self.vault_path / "quarantine"
        quarantine_path.mkdir(exist_ok=True)
    
    def is_initialized(self) -> bool:
        """
        Check if the vault has been initialized.
        
        Returns:
            True if vault and all required directories exist, False otherwise.
        """
        if not self.vault_path.exists():
            return False
        
        for i in range(1, self.node_count + 1):
            node_name = f"{self.node_prefix}{i:02d}"
            node_path = self.vault_path / node_name
            if not node_path.exists():
                return False
        
        metadata_path = self.vault_path / "metadata"
        if not metadata_path.exists():
            return False
        
        return True
    
    def get_node_path(self, node_id: str) -> Path:
        """
        Get the full path to a specific node.
        
        Args:
            node_id: Node identifier (e.g., "node_01").
            
        Returns:
            Path object for the node directory.
            
        Raises:
            NodeNotFoundError: If the node doesn't exist.
        """
        node_path = self.vault_path / node_id
        if not node_path.exists():
            raise NodeNotFoundError(f"Node not found: {node_id}")
        return node_path
    
    def get_all_nodes(self) -> List[str]:
        """
        Get a list of all node identifiers.
        
        Returns:
            List of node IDs (e.g., ["node_01", "node_02", ...]).
        """
        nodes = []
        for i in range(1, self.node_count + 1):
            node_id = f"{self.node_prefix}{i:02d}"
            nodes.append(node_id)
        return nodes
    
    def get_healthy_nodes(self) -> List[str]:
        """
        Get a list of nodes that exist and are accessible.
        
        Returns:
            List of healthy node IDs.
        """
        healthy = []
        for node_id in self.get_all_nodes():
            node_path = self.vault_path / node_id
            if node_path.exists() and node_path.is_dir():
                healthy.append(node_id)
        return healthy
    
    def get_node_count(self) -> int:
        """
        Get the total number of configured nodes.
        
        Returns:
            Number of nodes.
        """
        return self.node_count
    
    def get_metadata_path(self) -> Path:
        """
        Get the path to the metadata directory.
        
        Returns:
            Path to metadata directory.
        """
        return self.vault_path / "metadata"
    
    def get_files_json_path(self) -> Path:
        """
        Get the path to the files.json metadata file.
        
        Returns:
            Path to files.json.
        """
        return self.get_metadata_path() / "files.json"
    
    def get_audit_log_path(self) -> Path:
        """
        Get the path to the audit log file.
        
        Returns:
            Path to audit.log.
        """
        return Path(self.config.logging.audit_log_path)
    
    def get_quarantine_path(self) -> Path:
        """
        Get the path to the quarantine directory.
        
        Returns:
            Path to quarantine directory.
        """
        return self.vault_path / "quarantine"
    
    def get_snapshots_path(self) -> Path:
        """
        Get the path to the snapshots directory.
        
        Returns:
            Path to snapshots directory.
        """
        return self.vault_path / "snapshots"
