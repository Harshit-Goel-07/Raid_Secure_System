# Frontend / Backend Capability Matrix - RAID Secure Vault

| Panel / Feature | UI Control / Operation | Backend Endpoint | Required Role | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Login** | Sign in form | `POST /auth/login` | Public | Implemented |
| **Session** | Logout button | `POST /auth/logout` | Authenticated | Implemented |
| **Overview** | Stored files, node counts | `GET /vault/status`, `GET /files` | Authenticated | Implemented |
| **System Health** | API health status | `GET /health` | Public / Authenticated | Implemented |
| **File Explorer** | List, search, filter | `GET /files` | Authenticated (owner-filtered for non-admin) | Implemented |
| **File Explorer** | Upload encrypted file | `POST /files/upload` | `admin`, `operator` | Implemented |
| **File Explorer** | Download attachment | `GET /files/{file_id}/download` | Owner or `admin` | Implemented |
| **File Explorer** | Delete file | `DELETE /files/{file_id}` | Owner (`operator`) or `admin` | Implemented |
| **Audit Logs** | Verify hash-chained log | `GET /audit/verify` | `admin` | Implemented |
| **Security Center** | OS hardening audit | `GET /security/os-audit` | `admin` | Implemented |
| **Storage Nodes** | Node-level disk & health | `GET /vault/status` | Authenticated | Partial (summary only) |
| **Integrity Monitor** | Trigger scrub / verify job | `POST /jobs/verify`, `GET /jobs/{id}` | `admin`, `operator` | Pending Backend Wiring (`storage/jobs.py` ready) |
| **Recovery Center** | Dry-run & repair job | `POST /jobs/repair` | `admin` | Pending Backend Wiring (`storage/jobs.py` ready) |
| **Backup & Restore** | Create/restore signed zip | `POST /backup`, `POST /restore` | `admin` | Pending Backend Wiring (`storage/backup.py` ready) |
| **Users & Access** | List/disable/role-change | `GET /users`, `PATCH /users/{u}` | `admin` | Pending Backend Wiring (`storage/auth.py` ready) |
| **Settings** | View/update config | `GET /config` | `admin` | Pending Backend Wiring |
