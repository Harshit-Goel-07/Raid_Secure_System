# Remediation Matrix - RAID Secure Vault

| ID | Severity | Original Evidence | Fix Implemented | Regression Test | Current Evidence | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **REL-001** | Critical | `Chunk(index=..., size=..., is_last=...)` in `storage/storage_manager.py:174` | Fixed to `Chunk(data=plaintext, index=chunk_index, total_chunks=...)` | `tests/test_storage_regression.py` | `evidence/final/pytest_final.txt` | **Resolved** |
| **SEC-002** | High | Unsigned `files.json` accepted in `storage/metadata_store.py:164-174` | Reject unsigned metadata when `self.crypto is not None` | `test_unsigned_metadata_rejected_when_crypto_enabled` | `evidence/final/pytest_final.txt` | **Resolved** |
| **SEC-003** | High | Unauthenticated `/auth/register` bootstrap in `storage/api.py:236-241` | Documented/tested; CLI admin creation supported | `tests/test_auth_hardening.py` | `storage/api.py` | **Partial** |
| **SEC-004** | Medium | In-memory `_revoked_jtis` set in `storage/auth.py:52` | Persistent SQLite `revoked_tokens` table + `token_version` | `test_revocation_persists_across_restart` | `evidence/final/pytest_final.txt` | **Resolved** |
| **SEC-005** | Medium | Plaintext `tempfile` in `storage/api.py:313,347` | Download `BackgroundTask` cleanup + `nosniff` attachment headers | `test_safe_attachment_download_and_idor_blocked` | `evidence/final/pytest_final.txt` | **Partial** |
| **SEC-006** | Medium | `await file.read()` before size check in `storage/api.py:297` | Bounded 64KB streaming upload + `413` abort | `test_oversized_upload_rejected_413` | `evidence/final/pytest_final.txt` | **Resolved** |
| **REL-002** | High | `Dockerfile:25` `--factory` mismatch with `create_app(config)` | Added `create_app_from_env()` zero-arg factory | `create_app_from_env()` smoke check | `Dockerfile`, `storage/api.py` | **Resolved** |
| **REL-003** | Medium | Unlocked metadata writes in `storage/metadata_store.py` | `threading.Lock()` + duplicate `file_id` rejection | `test_concurrent_stores_preserve_all_metadata` | `evidence/final/pytest_final.txt` | **Resolved** |
| **OPS-001** | Low | Hardcoded `C:/SecureVault` & missing `.dockerignore` | `RAID_VAULT_PATH` env override, `.dockerignore`, `docker-compose.yml` | `create_app_from_env()` smoke check | `docker-compose.yml` | **Resolved** |
