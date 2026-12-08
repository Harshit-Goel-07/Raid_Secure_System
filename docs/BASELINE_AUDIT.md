# Baseline Technical & Security Audit - RAID Secure Storage System

**Date:** 2026-12-05  
**Scope:** Pre-modification baseline audit of `d:\project\Raid_Secure_System` prior to evolving into RAID Secure Vault.  
**Constraint:** Read-only audit; no functional fixes applied yet.

## 1. Repository & Environment Summary
- **Core Modules (`storage/`):** `api.py`, `audit_log.py`, `auth.py`, `chunker.py`, `cli.py`, `config.py`, `crypto.py`, `exceptions.py`, `healer.py`, `integrity.py`, `metadata_store.py`, `monitor.py`, `node_manager.py`, `os_hardening.py`, `security_utils.py`, `storage_manager.py`, `verifier.py`.
- **Tests (`tests/`):** 10 test modules (`test_chunker.py`, `test_healer.py`, `test_integration.py`, `test_integrity.py`, `test_metadata_store.py`, `test_node_manager.py`, `test_retrieval.py`, `test_security_suite.py`, `test_storage_manager.py`, `test_verifier.py`).
- **Deployment & CI:** `Dockerfile`, `.github/workflows/security-ci.yml`, `config.yaml`, `requirements.txt`.
- **Architecture Reality Check:** The system uses logical directories (`node_0`..`node_9`) under a single local vault path (`C:/SecureVault` in `config.yaml`) to simulate RAID-like chunk distribution and replication. These are **not** independent distributed nodes or hardware RAID.

## 2. Baseline Tooling & Scan Results
- **Test Suite (`pytest`):** Executed in `.venv` (`evidence/baseline/pytest_baseline.txt`). Note: `.pytest_cache/v/cache/lastfailed` already recorded 23 failing tests in `test_chunker.py`, `test_healer.py`, `test_integration.py`, and `test_verifier.py` prior to this audit.
- **SAST (`bandit -r storage`):** Executed in `.venv` (`evidence/baseline/bandit_baseline.txt`). Exit code `1`. Reported **6 Low-severity** issues (0 Medium, 0 High):
  - `B105` (`storage/api.py:281`): `"token_type": "bearer"` (false positive).
  - `B112` (`storage/healer.py:259`, `storage/storage_manager.py:184`): `try/except/continue` swallowing exceptions.
  - `B110` (`storage/metadata_store.py:213`, `storage/storage_manager.py:274`): `try/except/pass` swallowing exceptions.
  - `B311` (`storage/storage_manager.py:321`): `random.sample` used for node selection.
- **Dependency Audit (`pip-audit`):** Not installed in `.venv` (`No module named pip_audit`); configured in `.github/workflows/security-ci.yml` for CI.

## 3. Key Architectural & Operational Gaps Identified
1. **Broken Chunk Retrieval (`storage/storage_manager.py:174-185`):** `Chunk(...)` is called with `size=` and `is_last=` instead of `total_chunks=`, raising `TypeError` that is silently swallowed by `except Exception: continue`.
2. **Docker Entrypoint Mismatch (`Dockerfile:25` vs `storage/api.py:141`):** `Dockerfile` invokes `uvicorn storage.api:create_app --factory` with no arguments, but `create_app(config: Config, passphrase: Optional[str] = None)` requires `config`.
3. **Hardcoded Windows Path (`config.yaml:2,25` & `.gitignore:25`):** `C:/SecureVault` is hardcoded in `config.yaml` and `.gitignore`, breaking Linux/Docker portability and risking accidental vault data commits if configured elsewhere.
4. **In-Memory & Non-Persistent Security State (`storage/auth.py:52`):** JWT revocation (`_revoked_jtis`) is stored in an in-memory `set()`, lost on restart.
5. **Unauthenticated Admin Bootstrap (`storage/api.py:236-241`):** First caller to `/auth/register` when no users exist can register an `admin` account without a bootstrap secret.
6. **Memory-Intensive Uploads & Plaintext Temp Files (`storage/api.py:297,313,347`):** Entire upload is read into memory before size validation, and plaintext files are written to `tempfile` directories during upload/download.
7. **Unsigned Metadata Acceptance (`storage/metadata_store.py:164-174`):** Stripping `"__signed__"` from `files.json` bypasses HMAC verification.
8. **Concurrency & Data-Loss Risks (`storage/metadata_store.py:176-215`):** No file/thread locking around read-modify-write, and fixed `.tmp` filename races under concurrent writes.
