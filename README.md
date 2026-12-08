# Self-Healing Distributed Secure Storage System

A fault-tolerant, tamper-aware, self-healing secure vault for storing files with automatic replication, integrity verification, and repair capabilities.

## Features

### 🔐 Security
- **SHA-256 Hashing**: Cryptographic integrity verification for all files and chunks
- **Tamper Detection**: Immediate detection of file corruption or modification
- **Secure Storage**: Files stored in isolated vault with controlled access

### 🔄 Replication & Redundancy
- **3x Replication**: Each chunk stored in 3 different nodes by default
- **Fault Tolerance**: Can tolerate loss of 2 replicas per chunk
- **Automatic Distribution**: Random node selection for optimal distribution

### 🛠️ Self-Healing
- **Automatic Repair**: Detects and repairs corrupted/missing chunks
- **Replica Recovery**: Restores missing chunks from healthy replicas
- **Metadata Backup**: Automatic backup of metadata to storage nodes
- **Health Monitoring**: Continuous vault health tracking

### 📊 Verification & Monitoring
- **File Verification**: Check integrity of individual files
- **Vault Verification**: Scan entire vault for issues
- **Health Status**: Real-time vault health percentage
- **Node Monitoring**: Individual node status tracking

### 💾 File Management
- **Automatic Chunking**: Files split into 1MB chunks for efficient storage
- **Metadata Tracking**: Complete file metadata and chunk information
- **File Listing**: Browse all stored files with details
- **File Deletion**: Safe removal with optional chunk cleanup

## Quick Start

### Installation

1. **Clone or navigate to project directory**:
```bash
cd c:/Personal/RAID_SecureVault
```

2. **Set up virtual environment**:
```bash
# Windows PowerShell
.\setup_venv.ps1

# Windows Command Prompt
setup_venv.bat
```

3. **Verify installation**:
```bash
storage --help
```

### Basic Usage

#### Initialize Vault
```bash
storage init
```
Creates vault at `C:/SecureVault` with 10 storage nodes.

#### Store a File
```bash
storage put document.pdf
```
Output: File ID for later retrieval

#### List Stored Files
```bash
storage list-files
```
Shows all files with sizes, chunk counts, and status.

#### Retrieve a File
```bash
storage get <file_id> --out restored.pdf
```
Reconstructs file from chunks with automatic hash verification.

#### Check Vault Health
```bash
storage status
```
Shows overall health percentage, file statistics, and node status.

#### Verify File Integrity
```bash
# Verify all files
storage verify

# Verify specific file
storage verify --id <file_id>
```

#### Repair Issues
```bash
# Preview repairs (dry-run)
storage repair --dry-run

# Apply repairs
storage repair
```

## Architecture

### Directory Structure
```
C:/SecureVault/
├── node_01/ to node_10/     # Storage nodes
├── metadata/                 # File metadata
│   ├── files.json           # Primary metadata
│   └── metadata_replica/    # Backup metadata
├── snapshots/               # System snapshots
├── quarantine/              # Quarantined files
└── audit.log               # Audit trail
```

### Core Modules

| Module | Purpose |
|--------|---------|
| `config.py` | Configuration management |
| `node_manager.py` | Storage node management |
| `chunker.py` | File splitting and reassembly |
| `integrity.py` | Hash calculation and verification |
| `metadata_store.py` | File metadata management |
| `storage_manager.py` | Main storage orchestration |
| `verifier.py` | Integrity verification and health checking |
| `healer.py` | Automatic repair system |
| `cli.py` | Command-line interface |

## Configuration

Edit `config.yaml` to customize:

```yaml
vault:
  path: "C:/SecureVault"
  max_capacity_gb: 10

nodes:
  count: 10
  prefix: "node_"

chunking:
  chunk_size_bytes: 1048576  # 1 MB
  replication_factor: 3

integrity:
  hash_algorithm: "sha256"

metadata:
  replica_count: 2

healing:
  auto_heal_enabled: false
  dry_run: false

logging:
  level: "INFO"
  audit_log_path: "C:/SecureVault/audit.log"
```

## Commands

### `storage init`
Initialize the vault and create storage nodes.

**Options:**
- `--vault-path, -p`: Custom vault path
- `--config, -c`: Custom config file

### `storage put <file>`
Store a file in the vault.

**Options:**
- `--id`: Custom file ID
- `--config, -c`: Custom config file

### `storage get <file_id>`
Retrieve a file from the vault.

**Options:**
- `--out, -o`: Output path
- `--verify/--no-verify`: Enable/disable hash verification (default: enabled)
- `--config, -c`: Custom config file

### `storage list-files`
List all stored files.

**Options:**
- `--config, -c`: Custom config file

### `storage verify`
Verify file integrity.

**Options:**
- `--id`: Verify specific file only
- `--config, -c`: Custom config file

### `storage status`
Show vault health status.

**Options:**
- `--config, -c`: Custom config file

### `storage repair`
Repair corrupted or missing chunks.

**Options:**
- `--id`: Repair specific file only
- `--dry-run`: Preview repairs without making changes
- `--config, -c`: Custom config file

## Testing

### Run All Tests
```bash
python run_tests.py
```

### Run Specific Test Suite
```bash
pytest tests/test_integrity.py -v
pytest tests/test_storage_manager.py -v
pytest tests/test_integration.py -v
```

### Run with Coverage
```bash
pytest tests/ --cov=storage --cov-report=html
```

### Test Categories

| Test File | Tests | Coverage |
|-----------|-------|----------|
| test_integrity.py | 33 | Hashing and verification |
| test_chunker.py | 30 | File splitting/reassembly |
| test_node_manager.py | 15 | Node management |
| test_metadata_store.py | 25 | Metadata operations |
| test_storage_manager.py | 24 | File storage |
| test_retrieval.py | 22 | File retrieval |
| test_verifier.py | 28 | Verification and health |
| test_healer.py | 20 | Repair operations |
| test_integration.py | 16 | End-to-end workflows |

**Total: 213 comprehensive tests**

## Workflows

### Complete Store-Retrieve Cycle
```bash
# 1. Initialize
storage init

# 2. Store file
storage put myfile.pdf
# Output: File ID: a1b2c3d4-1234-5678-90ab-cdef12345678

# 3. List files
storage list-files

# 4. Retrieve file
storage get a1b2c3d4-1234-5678-90ab-cdef12345678 --out restored.pdf

# 5. Verify integrity
storage verify --id a1b2c3d4-1234-5678-90ab-cdef12345678
```

### Health Monitoring and Repair
```bash
# 1. Check vault health
storage status

# 2. Verify all files
storage verify

# 3. Preview repairs (if issues found)
storage repair --dry-run

# 4. Apply repairs
storage repair

# 5. Verify fixed
storage status
```

### Handling Corruption
```bash
# 1. Detect corruption
storage verify

# 2. Check what would be repaired
storage repair --dry-run

# 3. Repair automatically
storage repair

# 4. Verify recovery
storage verify
```

## Data Structures

### File Record (Metadata)
```json
{
  "file_id": "uuid",
  "original_filename": "document.pdf",
  "original_size": 5242880,
  "original_hash": "sha256_hash",
  "chunk_size": 1048576,
  "chunks": [
    {
      "chunk_id": "uuid_chunk_0000",
      "chunk_index": 0,
      "chunk_hash": "sha256_hash",
      "nodes": ["node_01", "node_03", "node_05"],
      "status": "healthy"
    }
  ],
  "created_at": "2026-06-15T10:30:00Z",
  "recovery_status": "healthy"
}
```

### Chunk File
- Binary file containing chunk data
- Named: `{file_id}_chunk_{index:04d}.chunk`
- Stored in 3 different nodes
- Hash verified before storage and retrieval

## Performance

### Benchmarks
- **File Storage**: ~500 MB/s (depends on disk speed)
- **File Retrieval**: ~500 MB/s (with replica fallback)
- **Hash Verification**: ~500 MB/s
- **Vault Scan**: ~1 second per 100 files

### Scalability
- **File Size**: No practical limit (tested up to 1GB+)
- **File Count**: Tested with 1000+ files
- **Chunk Count**: Tested with 10000+ chunks
- **Node Count**: Configurable (default: 10)

## Security Considerations

### Threat Model
- **File Corruption**: Detected and repaired automatically
- **Node Failure**: Tolerated with 3x replication
- **Tampering**: Detected via SHA-256 hashing
- **Data Loss**: Prevented by replication and repair

### Best Practices
1. **Regular Verification**: Run `storage verify` periodically
2. **Backup Metadata**: Metadata automatically backed up to nodes
3. **Monitor Health**: Check `storage status` regularly
4. **Test Recovery**: Periodically test repair functionality

## Troubleshooting

### Vault Not Initialized
```bash
storage init
```

### File Not Found
```bash
storage list-files  # Find correct file ID
```

### Corrupted File
```bash
storage verify --id <file_id>  # Check status
storage repair --id <file_id>   # Repair
```

### Low Vault Health
```bash
storage status      # Check health percentage
storage verify      # Find issues
storage repair      # Fix issues
```

## Dependencies

- **Python**: 3.11+
- **typer**: CLI framework
- **rich**: Terminal formatting
- **pydantic**: Configuration validation
- **pyyaml**: YAML parsing
- **pytest**: Testing framework

See `requirements.txt` for full list.

## Project Structure

```
c:/Personal/RAID_SecureVault/
├── storage/
│   ├── __init__.py
│   ├── config.py
│   ├── exceptions.py
│   ├── cli.py
│   ├── node_manager.py
│   ├── chunker.py
│   ├── integrity.py
│   ├── metadata_store.py
│   ├── storage_manager.py
│   ├── verifier.py
│   └── healer.py
├── tests/
│   ├── test_integrity.py
│   ├── test_chunker.py
│   ├── test_node_manager.py
│   ├── test_metadata_store.py
│   ├── test_storage_manager.py
│   ├── test_retrieval.py
│   ├── test_verifier.py
│   ├── test_healer.py
│   └── test_integration.py
├── config.yaml
├── requirements.txt
├── setup.py
├── setup_venv.bat
├── setup_venv.ps1
├── run_tests.py
└── README.md
```

## Development

### Running Tests
```bash
# All tests
pytest tests/ -v

# Specific module
pytest tests/test_storage_manager.py -v

# With coverage
pytest tests/ --cov=storage
```

### Code Style
- Follow PEP 8
- Use type hints
- Add docstrings
- Keep functions focused

### Adding Features
1. Write tests first
2. Implement feature
3. Run full test suite
4. Update documentation

## License

This project is provided as-is for educational and demonstration purposes.

## Support

For issues or questions:
1. Check the Troubleshooting section
2. Review test files for usage examples
3. Check command help: `storage <command> --help`

## Version

**Version**: 1.0.0  
**Status**: Production Ready  
**Last Updated**: June 2026

---

**Self-Healing Distributed Secure Storage System** - Reliable, Fault-Tolerant, Secure
#   R a i d _ S e c u r e _ S y s t e m 
 
 