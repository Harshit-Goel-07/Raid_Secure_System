# PBL Evidence Index

| Unit | Topic | Real Repository Evidence |
| :--- | :--- | :--- |
| **Unit I** | Secure SDLC, Threat Modeling & Audit | `docs/BASELINE_AUDIT.md`, `docs/THREAT_MODEL.md`, `docs/SECURITY_FINDINGS.md`, `docs/REMEDIATION_MATRIX.md` |
| **Unit III** | Cryptography, Key Management & Integrity | `storage/crypto.py` (`RSEC2`, HKDF, fail-closed prod), `storage/metadata_store.py`, `tests/test_crypto_hardening.py` |
| **Unit IV** | Authentication, RBAC & Secure APIs | `storage/auth.py` (PyJWT, SQLite revocation, `token_version`), `storage/api.py`, `tests/test_auth_hardening.py`, `tests/test_streaming_pipeline.py` |
| **Unit V** | Reliability, DevSecOps & Release Verification | `storage/jobs.py`, `storage/backup.py`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/security-ci.yml`, `evidence/baseline/`, `evidence/final/`, `docs/RELEASE_CHECKLIST.md` |
