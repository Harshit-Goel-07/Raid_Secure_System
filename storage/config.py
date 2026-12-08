"""Configuration loader for the storage system."""

from pathlib import Path
import yaml
from pydantic import BaseModel, Field, field_validator, ValidationInfo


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


class SecurityConfig(BaseModel):
    """Application and cryptographic security configuration."""
    encryption_enabled: bool = Field(default=True)
    require_passphrase: bool = Field(default=False)
    max_upload_size_mb: int = Field(default=100, ge=1, le=4096)
    rate_limit_per_minute: int = Field(default=120, ge=1)
    auth_rate_limit_per_minute: int = Field(default=10, ge=1)
    token_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    enforce_os_permissions: bool = Field(default=True)


class MonitoringConfig(BaseModel):
    """Automated monitoring and scrubbing configuration."""
    scrub_interval_seconds: int = Field(default=60, ge=5)
    quarantine_corrupted: bool = Field(default=True)


class Config(BaseModel):
    """Main configuration model."""
    vault: VaultConfig = Field(default_factory=VaultConfig)
    nodes: NodesConfig = Field(default_factory=NodesConfig)
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    integrity: IntegrityConfig = Field(default_factory=IntegrityConfig)
    metadata: MetadataConfig = Field(default_factory=MetadataConfig)
    healing: HealingConfig = Field(default_factory=HealingConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    monitoring: MonitoringConfig = Field(default_factory=MonitoringConfig)

    @field_validator("logging")
    @classmethod
    def validate_audit_log_path(cls, v: LoggingConfig, info: ValidationInfo) -> LoggingConfig:
        """Ensure audit log path is within vault path."""
        vault_cfg = info.data.get("vault")
        if vault_cfg:
            vault_path_str = vault_cfg.path if hasattr(vault_cfg, "path") else str(vault_cfg)
            if not v.audit_log_path.startswith(vault_path_str):
                v.audit_log_path = str(Path(vault_path_str) / "audit.log")
        return v


def load_config(config_path: str = "config.yaml") -> Config:
    """
    Load configuration from YAML file.

    Args:
        config_path: Path to the configuration file.

    Returns:
        Config object with loaded settings.
    """
    config_file = Path(config_path)

    if not config_file.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(config_file, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f) or {}

    return Config(**config_data)
