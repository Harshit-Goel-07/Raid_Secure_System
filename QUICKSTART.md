# Quick Start Guide

Get up and running with the Self-Healing Distributed Secure Storage System in 5 minutes.

## Installation (2 minutes)

### 1. Navigate to project directory
```bash
cd c:/Personal/Raid_Secure_System
```

### 2. Set up virtual environment
```bash
# Windows PowerShell
.\setup_venv.ps1

# Windows Command Prompt
setup_venv.bat
```

### 3. Verify installation
```bash
storage --help
```

You should see the help menu with available commands.

---

## Basic Workflow (3 minutes)

### 1. Initialize Vault
```bash
storage init
```
Creates the vault at `C:/SecureVault` with 10 storage nodes.

### 2. Store a File
```bash
storage put C:\path\to\document.pdf
```
Output:
```
File ID: a1b2c3d4-1234-5678-90ab-cdef12345678
```

### 3. List Files
```bash
storage list-files
```
Shows all stored files with sizes and status.

### 4. Check Vault Health
```bash
storage status
```
Shows overall health percentage and node status.

### 5. Retrieve File
```bash
storage get a1b2c3d4-1234-5678-90ab-cdef12345678 --out restored.pdf
```
Retrieves the file with automatic hash verification.

### 6. Verify Integrity
```bash
storage verify
```
Scans vault for any corruption or issues.

---

## Common Tasks

### Store Multiple Files
```bash
storage put file1.pdf
storage put file2.txt
storage put file3.bin
storage list-files
```

### Retrieve Specific File
```bash
storage get <file_id> --out output.pdf
```

### Check Specific File Status
```bash
storage verify --id <file_id>
```

### Repair Corrupted Files
```bash
# Preview repairs
storage repair --dry-run

# Apply repairs
storage repair
```

### Delete a File
```python
from storage.storage_manager import StorageManager
from storage.config import load_config

config = load_config("config.yaml")
manager = StorageManager(config)
manager.delete_file("<file_id>", delete_chunks=True)
```

---

## Python API Usage

### Basic Example
```python
from storage.config import load_config
from storage.storage_manager import StorageManager

# Load configuration
config = load_config("config.yaml")

# Create manager
manager = StorageManager(config)

# Store file
file_id = manager.store_file("document.pdf")
print(f"Stored as: {file_id}")

# Retrieve file
manager.get_file(file_id, "restored.pdf")

# List files
files = manager.list_files()
for f in files:
    print(f"- {f['filename']}")
```

### Verify Integrity
```python
from storage.verifier import Verifier, FileStatus

verifier = Verifier(config)

# Verify all files
verifications = verifier.verify_all_files()
for v in verifications:
    print(f"{v.filename}: {v.status.value}")

# Check vault health
health = verifier.get_vault_health()
print(f"Health: {health.get_overall_health_percentage():.1f}%")
```

### Repair Issues
```python
from storage.healer import Healer

healer = Healer(config)

# Repair specific file
repair = healer.repair_file(file_id)
print(f"Repaired: {repair.chunks_repaired} chunks")

# Repair all files
report = healer.repair_all_files()
print(f"Files repaired: {report.files_repaired}")
```

---

## Testing

### Run All Tests
```bash
python run_tests.py
```

### Run Specific Tests
```bash
pytest tests/test_storage_manager.py -v
pytest tests/test_integration.py -v
```

### Run Demo
```bash
python demo.py
```

---

## Configuration

Edit `config.yaml` to customize:

```yaml
vault:
  path: "C:/SecureVault"           # Vault location
  max_capacity_gb: 10              # Max capacity

nodes:
  count: 10                        # Number of nodes
  prefix: "node_"                  # Node name prefix

chunking:
  chunk_size_bytes: 1048576        # 1 MB chunks
  replication_factor: 3            # 3x replication

integrity:
  hash_algorithm: "sha256"         # SHA-256 hashing

metadata:
  replica_count: 2                 # Metadata replicas

healing:
  auto_heal_enabled: false         # Auto repair
  dry_run: false                   # Preview mode
```

---

## Troubleshooting

### "Vault not initialized"
```bash
storage init
```

### "File not found"
```bash
storage list-files  # Find correct file ID
```

### "Corrupted file detected"
```bash
storage repair --id <file_id>
```

### "Low vault health"
```bash
storage verify      # Find issues
storage repair      # Fix issues
```

---

## Next Steps

1. **Read Full Documentation**: See `README.md`
2. **API Reference**: See `API.md`
3. **Run Demo**: `python demo.py`
4. **Run Tests**: `python run_tests.py`
5. **Explore Code**: Check `storage/` directory

---

## Command Reference

| Command | Purpose |
|---------|---------|
| `storage init` | Initialize vault |
| `storage put <file>` | Store file |
| `storage get <id>` | Retrieve file |
| `storage list-files` | List files |
| `storage verify` | Verify integrity |
| `storage status` | Check health |
| `storage repair` | Repair issues |

---

## Tips

- **Regular Verification**: Run `storage verify` periodically
- **Monitor Health**: Check `storage status` regularly
- **Backup Metadata**: Automatically backed up to nodes
- **Test Recovery**: Periodically test repair functionality
- **Use Dry-Run**: Preview repairs with `--dry-run` before applying

---

## Getting Help

- **Command Help**: `storage <command> --help`
- **Full README**: See `README.md`
- **API Docs**: See `API.md`
- **Examples**: See `demo.py`
- **Tests**: See `tests/` directory

---

**You're ready to use the storage system!** 🚀
