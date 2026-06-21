"""Configuration loader for the storage system."""

import yaml
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field, validator


class VaultConfig(BaseModel):
    """Vault configuration settings."""
    path: str = Field(default="C:/SecureVault")
    max_capacity_gb: int = Field(default=10)


class NodesConfig(BaseModel):
    """Storage nodes configuration."""
    count: int = Field(default=10, ge=1, le=100)
    prefix: str = Field(default="node_")


class ChunkingConfig(BaseModel):
    """File chunking configuration."""
    chunk_size_bytes: int = Field(default=1048576, ge=1024)  # 1 MB default
    replication_factor: int = Field(default=3, ge=1, le=10)


class IntegrityConfig(BaseModel):
    """Data integrity configuration."""
    hash_algorithm: str = Field(default="sha256")


class MetadataConfig(BaseModel):
    """Metadata storage configuration."""
    replica_count: int = Field(default=2, ge=1, le=5)


class HealingConfig(BaseModel):
    """Self-healing configuration."""
    auto_heal_enabled: bool = Field(default=False)
    dry_run: bool = Field(default=False)


class LoggingConfig(BaseModel):
    """Logging configuration."""
    level: str = Field(default="INFO")
    audit_log_path: str = Field(default="C:/SecureVault/audit.log")


class Config(BaseModel):
    """Main configuration model."""
    vault: VaultConfig = Field(default_factory=VaultConfig)
    nodes: NodesConfig = Field(default_factory=NodesConfig)
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    integrity: IntegrityConfig = Field(default_factory=IntegrityConfig)
    metadata: MetadataConfig = Field(default_factory=MetadataConfig)
    healing: HealingConfig = Field(default_factory=HealingConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)

    @validator('logging')
    def validate_audit_log_path(cls, v, values):
        """Ensure audit log path is within vault path."""
        vault_path = values.get('vault')
        if vault_path:
            vault_path_str = vault_path.path if hasattr(vault_path, 'path') else str(vault_path)
            if not v.audit_log_path.startswith(vault_path_str):
                # Update to be within vault
                v.audit_log_path = str(Path(vault_path_str) / "audit.log")
        return v


def load_config(config_path: str = "config.yaml") -> Config:
    """
    Load configuration from YAML file.
    
    Args:
        config_path: Path to the configuration file.
        
    Returns:
        Config object with loaded settings.
        
    Raises:
        FileNotFoundError: If config file doesn't exist.
        yaml.YAMLError: If config file is malformed.
    """
    config_file = Path(config_path)
    
    if not config_file.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    
    with open(config_file, 'r', encoding='utf-8') as f:
        config_data = yaml.safe_load(f) or {}
    
    return Config(**config_data)
