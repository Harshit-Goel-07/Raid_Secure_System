"""Tests for secure streaming upload/download, magic-byte inspection, and safe headers."""

from pathlib import Path
from fastapi.testclient import TestClient

from storage.api import create_app
from storage.auth import AuthManager
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, LoggingConfig, SecurityConfig
from storage.metadata_store import MetadataStore
from storage.node_manager import NodeManager


def _setup_api(tmp_path: Path, max_upload_mb: int = 1):
    vault_dir = tmp_path / "vault"
    cfg = Config(
        vault=VaultConfig(path=str(vault_dir), max_capacity_gb=1),
        nodes=NodesConfig(count=5, prefix="node_"),
        chunking=ChunkingConfig(chunk_size_bytes=1024, replication_factor=3),
        logging=LoggingConfig(level="INFO", audit_log_path=str(vault_dir / "audit.log")),
        security=SecurityConfig(
            encryption_enabled=False,
            enforce_os_permissions=False,
            max_upload_size_mb=max_upload_mb,
        ),
    )
    NodeManager(cfg).initialize_vault()
    MetadataStore(cfg).initialize()
    am = AuthManager(db_path=vault_dir / "metadata" / "users.db")
    am.create_user("op1", "Password123!", "operator")
    am.create_user("op2", "Password123!", "operator")

    app = create_app(cfg)
    client = TestClient(app)
    tok1 = client.post("/auth/login", json={"username": "op1", "password": "Password123!"}).json()["access_token"]
    tok2 = client.post("/auth/login", json={"username": "op2", "password": "Password123!"}).json()["access_token"]
    return client, tok1, tok2


def test_oversized_upload_rejected_413(tmp_path: Path) -> None:
    client, tok1, _ = _setup_api(tmp_path, max_upload_mb=1)
    big_payload = b"A" * (1024 * 1024 + 100)
    resp = client.post(
        "/files/upload",
        headers={"Authorization": f"Bearer {tok1}"},
        files={"file": ("big.txt", big_payload, "text/plain")},
    )
    assert resp.status_code == 413


def test_windows_reserved_name_and_executable_magic_rejected(tmp_path: Path) -> None:
    client, tok1, _ = _setup_api(tmp_path)

    r1 = client.post(
        "/files/upload",
        headers={"Authorization": f"Bearer {tok1}"},
        files={"file": ("CON.txt", b"hello", "text/plain")},
    )
    assert r1.status_code == 400

    # Harmless PE/MZ header fixture
    r2 = client.post(
        "/files/upload",
        headers={"Authorization": f"Bearer {tok1}"},
        files={"file": ("innocent.txt", b"MZ\x90\x00not-real-malware", "text/plain")},
    )
    assert r2.status_code == 400


def test_safe_attachment_download_and_idor_blocked(tmp_path: Path) -> None:
    client, tok1, tok2 = _setup_api(tmp_path)
    up = client.post(
        "/files/upload",
        headers={"Authorization": f"Bearer {tok1}"},
        files={"file": ("notes.txt", b"safe-content-123", "text/plain")},
    )
    assert up.status_code == 201
    file_id = up.json()["file_id"]

    # Cross-user download must be blocked (403)
    forbidden = client.get(
        f"/files/{file_id}/download",
        headers={"Authorization": f"Bearer {tok2}"},
    )
    assert forbidden.status_code == 403

    # Owner download succeeds with attachment headers
    ok = client.get(
        f"/files/{file_id}/download",
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert ok.status_code == 200
    assert ok.content == b"safe-content-123"
    assert "attachment" in ok.headers.get("content-disposition", "").lower()
    assert ok.headers.get("x-content-type-options") == "nosniff"
