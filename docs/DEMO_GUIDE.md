# Local Demo Guide - RAID Secure Vault

## 1. Setup & Initialization
```powershell
.\.venv\Scripts\activate
$env:RAID_VAULT_PASSPHRASE = "demo-passphrase-change-me"
$env:RAID_JWT_SECRET = "demo-jwt-secret-change-me"
uvicorn storage.api:create_app_from_env --factory --host 127.0.0.1 --port 8000
```
In a second terminal:
```powershell
cd frontend
npm run dev
```

## 2. Core Demo Workflows
1. **Encrypted Upload & Authorized Download:** Sign in as `operator`, upload a text file in File Explorer, and download it (verifying `Content-Disposition: attachment`).
2. **Blocked Cross-User Access (IDOR):** Sign in as a second `operator` and request `GET /files/{file_id}/download` - verify `403 Forbidden` and `IDOR_BLOCKED` in `audit.log`.
3. **Corruption Detection & Self-Healing:** Run `pytest tests/test_verifier.py tests/test_healer.py -q` to demonstrate chunk corruption detection and replica-based recovery.
4. **Backup & Restore:** Run `pytest tests/test_jobs_backup.py -q` to demonstrate key-excluded zip backup and HMAC manifest verification.
5. **Audit Chain Verification:** Sign in as `admin` and open **Audit Logs** in the console (`GET /audit/verify`).
