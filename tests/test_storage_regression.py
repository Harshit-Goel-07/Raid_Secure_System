"""Regression tests for storage engine reliability, concurrency, and security."""

import concurrent.futures
import json
from pathlib import Path
import pytest

from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, LoggingConfig, SecurityConfig
from storage.node_manager import NodeManager
from storage.metadata_store import MetadataStore
from storage.storage_manager import StorageManager
from storage.exceptions import StorageError, MetadataCorruptedError


def _init_storage(tmp_path: Path, encryption_enabled: bool = False, passphrase: str | None = None) -> tuple[Config, StorageManager]:
    vault_dir = tmp_path / "vault"
    cfg = Config(
        vault=VaultConfig(path=str(vault_dir), max_capacity_gb=1),
        nodes=NodesConfig(count=5, prefix="node_"),
        chunking=ChunkingConfig(chunk_size_bytes=1024, replication_factor=3),
        logging=LoggingConfig(level="INFO", audit_log_path=str(vault_dir / "audit.log")),
        security=SecurityConfig(encryption_enabled=encryption_enabled, enforce_os_permissions=False),
    )
    NodeManager(cfg).initialize_vault()
    MetadataStore(cfg).initialize()
    sm = StorageManager(cfg, passphrase=passphrase)
    return cfg, sm


def test_empty_file_store_and_retrieve(tmp_path: Path) -> None:
    _, sm = _init_storage(tmp_path)

    src = tmp_path / "empty.bin"
    src.write_bytes(b"")
    file_id = sm.store_file(str(src))

    out = tmp_path / "out_empty.bin"
    sm.get_file(file_id, str(out))
    assert out.read_bytes() == b""


def test_duplicate_file_id_rejected(tmp_path: Path) -> None:
    _, sm = _init_storage(tmp_path)

    src = tmp_path / "data.bin"
    src.write_bytes(b"hello world" * 100)
    sm.store_file(str(src), file_id="dup-id-1")

    with pytest.raises(StorageError, match="Duplicate file_id"):
        sm.store_file(str(src), file_id="dup-id-1")


def test_capacity_limit_enforced(tmp_path: Path) -> None:
    cfg, sm = _init_storage(tmp_path)
    cfg.vault.max_capacity_gb = 0

    src = tmp_path / "big.bin"
    src.write_bytes(b"A" * 2000)

    with pytest.raises(StorageError, match="Vault capacity exceeded"):
        sm.store_file(str(src))


def test_concurrent_stores_preserve_all_metadata(tmp_path: Path) -> None:
    _, sm = _init_storage(tmp_path)

    files = []
    for i in range(6):
        p = tmp_path / f"f_{i}.bin"
        p.write_bytes(f"payload-{i}-".encode() * 150)
        files.append(p)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(lambda p: sm.store_file(str(p)), files))

    assert len(set(ids)) == 6
    assert len(sm.list_files()) == 6


def test_unsigned_metadata_rejected_when_crypto_enabled(tmp_path: Path) -> None:
    cfg, sm = _init_storage(tmp_path, encryption_enabled=True, passphrase="test-passphrase-123")

    files_json = Path(cfg.vault.path) / "metadata" / "files.json"
    files_json.write_text(json.dumps({"fake": {"file_id": "fake"}}), encoding="utf-8")

    with pytest.raises(MetadataCorruptedError, match="Unsigned metadata rejected"):
        sm.list_files()
