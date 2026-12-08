"""Auth, RBAC, persistent revocation, and API hardening tests (dummy local accounts only)."""

import time
from pathlib import Path
import jwt
import pytest
from fastapi.testclient import TestClient

from storage.auth import AuthError, AuthManager, UserPrincipal
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, LoggingConfig, SecurityConfig
from storage.node_manager import NodeManager
from storage.metadata_store import MetadataStore
from storage.api import create_app


def _make_auth(tmp_path: Path, ttl_minutes: int = 60) -> AuthManager:
    return AuthManager(db_path=tmp_path / "users.db", token_ttl_minutes=ttl_minutes)


def test_revocation_persists_across_restart(tmp_path: Path) -> None:
    am1 = _make_auth(tmp_path)
    am1.create_user("alice", "Password123!", "operator")
    principal = am1.authenticate("alice", "Password123!")
    token = am1.issue_token(principal)
    verified = am1.verify_token(token)
    am1.revoke_token(verified.jti)

    # Simulate process restart with a new AuthManager instance
    am2 = _make_auth(tmp_path)
    with pytest.raises(AuthError, match="revoked"):
        am2.verify_token(token)


def test_disabled_account_rejected_for_login_and_existing_tokens(tmp_path: Path) -> None:
    am = _make_auth(tmp_path)
    am.create_user("bob", "Password123!", "viewer")
    token = am.issue_token(am.authenticate("bob", "Password123!"))

    am.set_user_disabled("bob", True)
    with pytest.raises(AuthError, match="disabled"):
        am.authenticate("bob", "Password123!")
    with pytest.raises(AuthError, match="disabled"):
        am.verify_token(token)


def test_password_and_role_change_invalidate_prior_tokens(tmp_path: Path) -> None:
    am = _make_auth(tmp_path)
    am.create_user("carol", "Password123!", "viewer")
    t1 = am.issue_token(am.authenticate("carol", "Password123!"))

    am.change_role("carol", "operator")
    with pytest.raises(AuthError, match="invalidated"):
        am.verify_token(t1)

    t2 = am.issue_token(am.authenticate("carol", "Password123!"))
    am.change_password("carol", "NewPassword456!")
    with pytest.raises(AuthError, match="invalidated"):
        am.verify_token(t2)


def test_malformed_and_wrong_claim_tokens_rejected(tmp_path: Path) -> None:
    am = _make_auth(tmp_path)
    am.create_user("dave", "Password123!", "viewer")

    with pytest.raises(AuthError):
        am.verify_token("not.a.jwt")

    bad_iss = jwt.encode(
        {
            "iss": "evil-issuer",
            "aud": "raid-secure-vault-api",
            "typ": "access",
            "sub": "dave",
            "role": "viewer",
            "ver": 1,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "jti": "jti-1",
        },
        am._secret,
        algorithm="HS256",
    )
    with pytest.raises(AuthError):
        am.verify_token(bad_iss)


def test_production_hides_openapi_docs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAID_ENV", "production")
    vault_dir = tmp_path / "vault"
    cfg = Config(
        vault=VaultConfig(path=str(vault_dir), max_capacity_gb=1),
        nodes=NodesConfig(count=5, prefix="node_"),
        chunking=ChunkingConfig(chunk_size_bytes=1024, replication_factor=3),
        logging=LoggingConfig(level="INFO", audit_log_path=str(vault_dir / "audit.log")),
        security=SecurityConfig(encryption_enabled=False, enforce_os_permissions=False),
    )
    NodeManager(cfg).initialize_vault()
    MetadataStore(cfg).initialize()
    app = create_app(cfg)
    client = TestClient(app)
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
