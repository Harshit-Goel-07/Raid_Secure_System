# Threat Model (STRIDE) - RAID Secure Vault

## System Boundaries & Trust Assumptions
- **Local Deployment:** FastAPI service + CLI operating on a local filesystem vault directory with logical `node_*` subdirectories.
- **Assets:** Encrypted file chunks (AES-256-GCM), `files.json` metadata + HMAC, `users.db` credentials, JWT signing key, tamper-evident `audit.log`.
- **Trust Boundaries:**
  1. Untrusted HTTP client <-> FastAPI API (`storage/api.py`)
  2. Authenticated user (RBAC: `admin`, `operator`, `viewer`) <-> Vault operations
  3. Application process <-> Local filesystem (`vault/`, `metadata/`, `audit.log`)

## STRIDE Analysis

| Category | Threat | Current Control | Gap / Finding |
| :--- | :--- | :--- | :--- |
| **S - Spoofing** | Attacker registers initial `admin` account before legitimate operator; or reuses logged-out JWT after server restart. | JWT auth + RBAC (`storage/auth.py`, `storage/api.py`). | Unauthenticated admin bootstrap (`SEC-003`); in-memory JWT revocation lost on restart (`SEC-004`). |
| **T - Tampering** | Offline attacker modifies `files.json` metadata or strips HMAC signature; or tampers with chunks. | SHA-256 chunk hashes + HMAC on `files.json` when `"__signed__"` is present. | Stripping `"__signed__"` bypasses HMAC check (`SEC-002`); concurrent writes to `.tmp` can corrupt metadata (`REL-003`). |
| **R - Repudiation** | Actor denies performing upload, delete, or auth action. | Hash-chained `audit.log` (`storage/audit_log.py`). | Unauthenticated bootstrap records `actor="bootstrap"` with no out-of-band identity (`SEC-003`). |
| **I - Information Disclosure** | Plaintext file contents leaked via OS temp files or memory dumps during upload/download. | AES-256-GCM encryption at rest (`storage/crypto.py`). | Plaintext written to `tempfile` during upload/download (`SEC-005`). |
| **D - Denial of Service** | Attacker sends oversized upload to exhaust RAM before `max_upload_size_mb` is checked; or retrieval fails silently. | `SlidingWindowRateLimiter` and `max_upload_size_mb` config. | `await file.read()` buffers entire file in RAM before size check (`SEC-006`); `Chunk` constructor bug breaks retrieval (`REL-001`). |
| **E - Elevation of Privilege** | Non-admin user escalates to `admin` via race/bootstrap; or container runs with misconfigured paths. | Role checks on endpoints; non-root `appuser` in `Dockerfile`. | Bootstrap race (`SEC-003`); Docker `--factory` fails to start (`REL-002`). |
