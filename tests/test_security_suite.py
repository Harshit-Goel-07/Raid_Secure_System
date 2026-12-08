"""Comprehensive Track D & Track A security test suite."""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from storage.api import create_app
from storage.audit_log import AuditLogger
from storage.config import Config
from storage.crypto import CryptoError, CryptoManager, MAGIC_HEADER
from storage.exceptions import MetadataCorruptedError
from storage.monitor import BackupManager, VaultMonitor
from storage.node_manager import NodeManager
from storage.os_hardening import audit_vault_permissions, harden_vault_permissions
from storage.security_utils import (
    SecurityValidationError,
    safe_resolve_within,
    sanitize_filename,
    validate_upload,
)
from storage.storage_manager import StorageManager


@pytest.fixture
def sec_config(tmp_path: Path) -> Config:
    vault_dir = tmp_path / "vault"
    cfg = Config()
    cfg.vault.path = str(vault_dir)
    cfg.nodes.count = 5
    cfg.chunking.chunk_size_bytes = 2048
    cfg.chunking.replication_factor = 3
    cfg.logging.audit_log_path = str(vault_dir / "audit.log")
    cfg.security.auth_rate_limit_per_minute = 5
    nm = NodeManager(cfg)
    nm.initialize_vault()
    return cfg


def test_aes_gcm_encryption_at_rest_and_tamper_detection(sec_config: Config, tmp_path: Path):
    sm = StorageManager(sec_config, passphrase="StrongTestPassword!123")
    secret_text = b"TOP_SECRET_FINANCIAL_RECORD_DO_NOT_LEAK" * 20
    src = tmp_path / "secret.txt"
    src.write_bytes(secret_text)

    file_id = sm.store_file(str(src), owner="alice")
    info = sm.get_file_info(file_id)
    chunk_meta = info["chunks"][0]
    chunk_path = sm.node_manager.get_node_path(chunk_meta["nodes"][0]) / f"{chunk_meta['chunk_id']}.chunk"
    raw_on_disk = chunk_path.read_bytes()

    assert raw_on_disk.startswith(MAGIC_HEADER)
    assert b"TOP_SECRET_FINANCIAL_RECORD" not in raw_on_disk

    # Tamper 1 byte in ciphertext and verify CryptoManager rejects it
    tampered = bytearray(raw_on_disk)
    tampered[-1] ^= 0xFF
    with pytest.raises(CryptoError):
        sm.crypto.decrypt_chunk(bytes(tampered), file_id, 0)

    # Wrong passphrase cannot unlock vault
    with pytest.raises(CryptoError):
        CryptoManager(Path(sec_config.vault.path), passphrase="WrongPassword!")


def test_metadata_hmac_detects_offline_tampering(sec_config: Config, tmp_path: Path):
    sm = StorageManager(sec_config, passphrase="StrongTestPassword!123")
    src = tmp_path / "doc.txt"
    src.write_bytes(b"Hello Secure World")
    file_id = sm.store_file(str(src), owner="alice")

    files_json = Path(sec_config.vault.path) / "metadata" / "files.json"
    data = json.loads(files_json.read_text(encoding="utf-8"))
    data["records"][file_id]["original_filename"] = "tampered.txt"
    files_json.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(MetadataCorruptedError):
        sm.metadata_store.get_file(file_id)


def test_audit_log_hash_chain_detects_tampering(sec_config: Config):
    logger = AuditLogger(Path(sec_config.logging.audit_log_path))
    logger.log_event("TEST_1", actor="alice", target="f1")
    logger.log_event("TEST_2", actor="bob", target="f2")
    assert logger.verify_chain().valid is True

    # Tamper with first entry
    lines = Path(sec_config.logging.audit_log_path).read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["actor"] = "mallory"
    lines[0] = json.dumps(first)
    Path(sec_config.logging.audit_log_path).write_text("\n".join(lines) + "\n", encoding="utf-8")

    res = logger.verify_chain()
    assert res.valid is False
    assert res.broken_at_seq == 1


def test_path_traversal_and_malicious_upload_blocked(tmp_path: Path):
    with pytest.raises(SecurityValidationError):
        sanitize_filename("../../etc/passwd")
    with pytest.raises(SecurityValidationError):
        sanitize_filename("evil\x00.txt")
    with pytest.raises(SecurityValidationError):
        safe_resolve_within(tmp_path, "../outside.txt")
    with pytest.raises(SecurityValidationError):
        validate_upload("malware.exe", 100)
    assert sanitize_filename("report_2026.pdf") == "report_2026.pdf"


def test_api_rbac_idor_rate_limit_and_headers(sec_config: Config):
    app = create_app(sec_config, passphrase="ApiVaultPassword!123")
    client = TestClient(app)

    # Security headers present on /health
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.headers["X-Content-Type-Options"] == "nosniff"
    assert health_resp.headers["X-Frame-Options"] == "DENY"
    assert "Content-Security-Policy" in health_resp.headers

    # Unauthenticated access blocked
    assert client.get("/files").status_code == 401

    # Bootstrap admin
    r = client.post(
        "/auth/register",
        json={"username": "admin1", "password": "AdminPassword!1", "role": "admin"},
    )
    assert r.status_code == 201

    admin_login = client.post(
        "/auth/login",
        json={"username": "admin1", "password": "AdminPassword!1"},
    )
    assert admin_login.status_code == 200
    admin_tok = admin_login.json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # Register two operators: alice and bob
    assert (
        client.post(
            "/auth/register",
            headers=admin_hdr,
            json={"username": "alice", "password": "AlicePassword!1", "role": "operator"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/auth/register",
            headers=admin_hdr,
            json={"username": "bob", "password": "BobPassword!1", "role": "operator"},
        ).status_code
        == 201
    )

    alice_tok = client.post(
        "/auth/login", json={"username": "alice", "password": "AlicePassword!1"}
    ).json()["access_token"]
    bob_tok = client.post(
        "/auth/login", json={"username": "bob", "password": "BobPassword!1"}
    ).json()["access_token"]

    # Blocked dangerous extension upload
    bad_up = client.post(
        "/files/upload",
        headers={"Authorization": f"Bearer {alice_tok}"},
        files={"file": ("payload.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_up.status_code == 400

    # Alice uploads a valid file
    up = client.post(
        "/files/upload",
        headers={"Authorization": f"Bearer {alice_tok}"},
        files={"file": ("notes.txt", b"Alice private notes", "text/plain")},
    )
    assert up.status_code == 201
    file_id = up.json()["file_id"]

    # Bob cannot download or delete Alice's file (IDOR prevention)
    assert (
        client.get(
            f"/files/{file_id}/download",
            headers={"Authorization": f"Bearer {bob_tok}"},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/files/{file_id}",
            headers={"Authorization": f"Bearer {bob_tok}"},
        ).status_code
        == 403
    )

    # Operator cannot run admin-only /vault/repair
    assert (
        client.post(
            "/vault/repair",
            headers={"Authorization": f"Bearer {alice_tok}"},
        ).status_code
        == 403
    )

    # Logout revokes token
    assert (
        client.post(
            "/auth/logout",
            headers={"Authorization": f"Bearer {alice_tok}"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/files",
            headers={"Authorization": f"Bearer {alice_tok}"},
        ).status_code
        == 401
    )

    # Rate limit triggers 429 on repeated auth requests
    statuses = [
        client.post(
            "/auth/login", json={"username": "bob", "password": "wrongpassword"}
        ).status_code
        for _ in range(6)
    ]
    assert 429 in statuses


def test_os_hardening_monitor_and_321_backup_restore(sec_config: Config, tmp_path: Path):
    sm = StorageManager(sec_config, passphrase="VaultBackupPassword!1")
    src = tmp_path / "important.txt"
    src.write_bytes(b"Critical data " * 50)
    file_id = sm.store_file(str(src), owner="admin1")

    harden_vault_permissions(Path(sec_config.vault.path))
    audit = audit_vault_permissions(Path(sec_config.vault.path))
    assert audit["score"] == 100.0

    # Corrupt 1 replica and verify monitor auto-heals it
    info = sm.get_file_info(file_id)
    node0 = info["chunks"][0]["nodes"][0]
    cpath = sm.node_manager.get_node_path(node0) / f"{info['chunks'][0]['chunk_id']}.chunk"
    cpath.write_bytes(b"CORRUPTED_BYTES")

    mon = VaultMonitor(sec_config, passphrase="VaultBackupPassword!1")
    scrub = mon.run_scrub_cycle(auto_heal=True)
    assert scrub["audit_chain_valid"] is True
    assert scrub["repair_summary"]["files_repaired"] == 1

    # 3-2-1 Backup and verified restore
    bm = BackupManager(sec_config)
    archive = bm.create_backup(tmp_path / "backups")
    assert archive.exists()
    restore_res = bm.verify_and_restore(archive, tmp_path / "restored_vault")
    assert restore_res["status"] == "restored_and_verified"
    assert restore_res["verified_files"] > 0
