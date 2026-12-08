# Architecture - RAID Secure Vault

## System Overview
```mermaid
flowchart TD
    UI["React + Vite Console (frontend/)"] -->|REST + Bearer JWT| API["FastAPI API (storage/api.py)"]
    CLI["Typer CLI (storage/cli.py)"] --> SM
    API --> AUTH["AuthManager (PyJWT + SQLite)"]
    API --> SM["StorageManager (storage/storage_manager.py)"]
    SM --> CH["Chunker + IntegrityChecker (SHA-256)"]
    SM --> CR["CryptoManager (AES-256-GCM RSEC2 + HKDF)"]
    SM --> MS["MetadataStore (files.json + HMAC)"]
    SM --> NM["NodeManager (Logical Directories node_0..node_9)"]
    API --> AL["AuditLogger (Hash-Chained audit.log)"]
    JOB["JobStore (SQLite jobs.db)"] --> API
    BK["Backup & Restore (HMAC Manifest Zip)"] --> API
```

## Storage Model Clarification
- **Logical Directory Replicas (What this system implements):** Chunks are replicated across `node_0`–`node_9` subdirectories under a single local vault path.
- **Physical Hardware RAID:** Not used; there is no block-level RAID controller or multi-disk parity.
- **Independent Distributed Storage:** Not used; all nodes share one host filesystem and single-instance SQLite/JSON metadata.
