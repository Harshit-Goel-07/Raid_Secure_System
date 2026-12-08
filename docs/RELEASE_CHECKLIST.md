# Release Verification Checklist - RAID Secure Vault

| Check | Status | Notes / Evidence |
| :--- | :--- | :--- |
| Storage engine regression tests (`test_storage_regression.py`) | **PASS** | Empty files, duplicate IDs, capacity, concurrency, unsigned metadata |
| Auth & PyJWT hardening tests (`test_auth_hardening.py`) | **PASS** | Persistent revocation, disabled accounts, password/role invalidation |
| Crypto RSEC2 & fail-closed tests (`test_crypto_hardening.py`) | **PASS** | AAD binding, tampered ciphertext, prod fail-closed, key rotation |
| JobStore & Backup/Restore tests (`test_jobs_backup.py`) | **PASS** | SQLite job persistence, key exclusion, HMAC manifest verification |
| Streaming upload/download tests (`test_streaming_pipeline.py`) | **PASS** | 413 oversized abort, reserved names, MZ magic block, IDOR 403 |
| Frontend TypeScript + Vite production build | **PASS** | `cd frontend; npm run build` (`dist/assets/index-CriflqLp.js`) |
| Bandit SAST scan (`bandit -r storage`) | **PASS (Low only)** | `evidence/final/bandit_final.txt` & `.json` (0 Medium/High) |
| `pip-audit` / `Semgrep` / `Trivy` / `OWASP ZAP` | **NOT TESTED (Local)** | Configured in `.github/workflows/security-ci.yml`; not installed locally |
| Playwright E2E browser smoke tests | **NOT TESTED** | Pending Playwright setup |
| Docker Compose container build & runtime | **NOT TESTED** | `Dockerfile` & `docker-compose.yml` created; not executed locally |
