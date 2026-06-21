# API Reference

Complete API documentation for the Self-Healing Distributed Secure Storage System.

## Table of Contents

1. [Storage Manager](#storage-manager)
2. [Verifier](#verifier)
3. [Healer](#healer)
4. [Chunker](#chunker)
5. [Integrity Checker](#integrity-checker)
6. [Metadata Store](#metadata-store)
7. [Node Manager](#node-manager)

---

## Storage Manager

Main orchestrator for file storage, retrieval, and management.

### Class: `StorageManager`

```python
from storage.storage_manager import StorageManager
from storage.config import load_config

config = load_config("config.yaml")
manager = StorageManager(config)
```

### Methods

#### `store_file(file_path: str, file_id: str = None) -> str`

Store a file in the vault with automatic chunking and replication.

**Parameters:**
- `file_path` (str): Path to the file to store
- `file_id` (str, optional): Custom file ID (auto-generated if not provided)

**Returns:**
- `str`: File ID of the stored file

**Raises:**
- `FileNotFoundError`: If source file doesn't exist
- `InsufficientReplicasError`: If not enough nodes available
- `VaultNotInitializedError`: If vault not initialized

**Example:**
```python
file_id = manager.store_file("document.pdf")
print(f"Stored as: {file_id}")
```

#### `get_file(file_id: str, output_path: str) -> None`

Retrieve a file from the vault with automatic hash verification.

**Parameters:**
- `file_id` (str): File ID to retrieve
- `output_path` (str): Path where file will be written

**Raises:**
- `FileNotFoundError`: If file_id not found
- `StorageError`: If retrieval fails

**Example:**
```python
manager.get_file(file_id, "restored.pdf")
```

#### `list_files() -> List[dict]`

List all stored files with metadata.

**Returns:**
- `List[dict]`: List of file information dictionaries

**Example:**
```python
files = manager.list_files()
for f in files:
    print(f"{f['filename']}: {f['size']} bytes")
```

#### `get_file_info(file_id: str) -> dict`

Get detailed information about a stored file.

**Parameters:**
- `file_id` (str): File ID to get info for

**Returns:**
- `dict`: File information including chunks and metadata

**Example:**
```python
info = manager.get_file_info(file_id)
print(f"Chunks: {info['chunk_count']}")
print(f"Status: {info['status']}")
```

#### `delete_file(file_id: str, delete_chunks: bool = False) -> None`

Delete a file from the vault.

**Parameters:**
- `file_id` (str): File ID to delete
- `delete_chunks` (bool): If True, also delete chunk files from nodes

**Example:**
```python
manager.delete_file(file_id, delete_chunks=True)
```

#### `get_vault_stats() -> dict`

Get vault statistics.

**Returns:**
- `dict`: Vault statistics including file counts, sizes, and node status

**Example:**
```python
stats = manager.get_vault_stats()
print(f"Total files: {stats['total_files']}")
print(f"Total size: {stats['total_size_bytes']} bytes")
```

---

## Verifier

Integrity verification and vault health checking.

### Class: `Verifier`

```python
from storage.verifier import Verifier

verifier = Verifier(config)
```

### Methods

#### `verify_file(file_id: str) -> FileVerification`

Verify integrity of a specific file.

**Parameters:**
- `file_id` (str): File ID to verify

**Returns:**
- `FileVerification`: Verification result with status and details

**Example:**
```python
verification = verifier.verify_file(file_id)
print(f"Status: {verification.status}")
print(f"Healthy chunks: {verification.healthy_chunks}")
```

#### `verify_all_files() -> List[FileVerification]`

Verify all files in the vault.

**Returns:**
- `List[FileVerification]`: List of verification results

**Example:**
```python
verifications = verifier.verify_all_files()
for v in verifications:
    if v.status != FileStatus.HEALTHY:
        print(f"Issue with {v.filename}")
```

#### `get_vault_health() -> VaultHealth`

Get overall vault health status.

**Returns:**
- `VaultHealth`: Comprehensive health statistics

**Example:**
```python
health = verifier.get_vault_health()
print(f"Health: {health.get_overall_health_percentage():.1f}%")
print(f"Healthy files: {health.healthy_files}")
```

#### `get_node_health() -> Dict[str, Dict[str, Any]]`

Get health status of each node.

**Returns:**
- `Dict`: Node health information

**Example:**
```python
node_health = verifier.get_node_health()
for node_id, health in node_health.items():
    print(f"{node_id}: {health['status']}")
```

#### `get_detailed_report() -> Dict[str, Any]`

Get comprehensive verification report.

**Returns:**
- `Dict`: Complete report with vault health, file verifications, and node health

---

## Healer

Automatic repair system for corrupted and missing chunks.

### Class: `Healer`

```python
from storage.healer import Healer

healer = Healer(config)
```

### Methods

#### `repair_file(file_id: str, dry_run: bool = False) -> FileRepair`

Repair a specific file.

**Parameters:**
- `file_id` (str): File ID to repair
- `dry_run` (bool): If True, show what would be repaired without making changes

**Returns:**
- `FileRepair`: Repair result with statistics

**Example:**
```python
repair = healer.repair_file(file_id)
print(f"Chunks repaired: {repair.chunks_repaired}")
print(f"Success: {repair.success}")
```

#### `repair_all_files(dry_run: bool = False) -> RepairReport`

Repair all degraded files in the vault.

**Parameters:**
- `dry_run` (bool): If True, preview repairs without making changes

**Returns:**
- `RepairReport`: Overall repair report

**Example:**
```python
report = healer.repair_all_files()
print(f"Files repaired: {report.files_repaired}")
print(f"Total chunks repaired: {report.total_chunks_repaired}")
```

#### `get_repair_summary(report: RepairReport) -> Dict[str, Any]`

Get summary of repair results.

**Parameters:**
- `report` (RepairReport): Repair report to summarize

**Returns:**
- `Dict`: Summary dictionary

---

## Chunker

File splitting and reassembly.

### Class: `Chunker`

```python
from storage.chunker import Chunker

chunker = Chunker(chunk_size=1048576)
```

### Methods

#### `split_file(file_path: str) -> List[Chunk]`

Split a file into chunks.

**Parameters:**
- `file_path` (str): Path to file to split

**Returns:**
- `List[Chunk]`: List of Chunk objects

**Example:**
```python
chunks = chunker.split_file("document.pdf")
print(f"Created {len(chunks)} chunks")
```

#### `reassemble_to_file(chunks: List[Chunk], output_path: str) -> None`

Reassemble chunks into a file.

**Parameters:**
- `chunks` (List[Chunk]): List of chunks to reassemble
- `output_path` (str): Path where reassembled file will be written

**Example:**
```python
chunker.reassemble_to_file(chunks, "restored.pdf")
```

#### `save_chunk(chunk: Chunk, file_path: str) -> None`

Save a chunk to disk.

**Parameters:**
- `chunk` (Chunk): Chunk to save
- `file_path` (str): Path where chunk will be saved

#### `load_chunk(file_path: str, chunk_index: int, total_chunks: int) -> Chunk`

Load a chunk from disk.

**Parameters:**
- `file_path` (str): Path to chunk file
- `chunk_index` (int): Index of the chunk
- `total_chunks` (int): Total number of chunks in file

**Returns:**
- `Chunk`: Loaded chunk object

---

## Integrity Checker

Hash calculation and verification.

### Class: `IntegrityChecker`

```python
from storage.integrity import IntegrityChecker

checker = IntegrityChecker(algorithm="sha256")
```

### Methods

#### `hash_file(file_path: str, buffer_size: int = 65536) -> str`

Calculate hash of a file.

**Parameters:**
- `file_path` (str): Path to file to hash
- `buffer_size` (int): Size of read buffer in bytes

**Returns:**
- `str`: Hexadecimal hash string

**Example:**
```python
file_hash = checker.hash_file("document.pdf")
print(f"SHA-256: {file_hash}")
```

#### `hash_bytes(data: bytes) -> str`

Calculate hash of bytes data.

**Parameters:**
- `data` (bytes): Bytes to hash

**Returns:**
- `str`: Hexadecimal hash string

#### `hash_chunk(chunk: Chunk) -> str`

Calculate hash of a chunk.

**Parameters:**
- `chunk` (Chunk): Chunk to hash

**Returns:**
- `str`: Hexadecimal hash string

#### `verify_file(file_path: str, expected_hash: str) -> bool`

Verify a file's hash.

**Parameters:**
- `file_path` (str): Path to file to verify
- `expected_hash` (str): Expected hash value

**Returns:**
- `bool`: True if hash matches, False otherwise

**Example:**
```python
is_valid = checker.verify_file("document.pdf", expected_hash)
if is_valid:
    print("File is intact")
else:
    print("File has been modified")
```

#### `verify_bytes(data: bytes, expected_hash: str) -> bool`

Verify bytes data hash.

**Parameters:**
- `data` (bytes): Bytes to verify
- `expected_hash` (str): Expected hash value

**Returns:**
- `bool`: True if hash matches, False otherwise

#### `verify_chunk(chunk: Chunk, expected_hash: str) -> bool`

Verify a chunk's hash.

**Parameters:**
- `chunk` (Chunk): Chunk to verify
- `expected_hash` (str): Expected hash value

**Returns:**
- `bool`: True if hash matches, False otherwise

#### `get_algorithm() -> str`

Get current hash algorithm name.

**Returns:**
- `str`: Algorithm name (e.g., 'sha256')

#### `get_hash_length() -> int`

Get hash output length in characters.

**Returns:**
- `int`: Hash length in hexadecimal characters

---

## Metadata Store

File metadata management.

### Class: `MetadataStore`

```python
from storage.metadata_store import MetadataStore

store = MetadataStore(config)
store.initialize()
```

### Methods

#### `add_file(file_record: FileRecord) -> None`

Add a file record to metadata.

**Parameters:**
- `file_record` (FileRecord): File record to add

#### `get_file(file_id: str) -> FileRecord`

Retrieve a file record by ID.

**Parameters:**
- `file_id` (str): File ID to retrieve

**Returns:**
- `FileRecord`: File record object

#### `get_all_files() -> List[FileRecord]`

Retrieve all file records.

**Returns:**
- `List[FileRecord]`: List of file records

#### `update_file(file_record: FileRecord) -> None`

Update an existing file record.

**Parameters:**
- `file_record` (FileRecord): Updated file record

#### `delete_file(file_id: str) -> None`

Delete a file record from metadata.

**Parameters:**
- `file_id` (str): File ID to delete

#### `file_exists(file_id: str) -> bool`

Check if a file record exists.

**Parameters:**
- `file_id` (str): File ID to check

**Returns:**
- `bool`: True if file exists, False otherwise

#### `get_file_count() -> int`

Get total number of stored files.

**Returns:**
- `int`: Number of files

---

## Node Manager

Storage node management.

### Class: `NodeManager`

```python
from storage.node_manager import NodeManager

manager = NodeManager(config)
```

### Methods

#### `initialize_vault() -> None`

Initialize the vault directory structure.

Creates vault directory, all node folders, metadata directory, and other required directories.

#### `is_initialized() -> bool`

Check if the vault has been initialized.

**Returns:**
- `bool`: True if vault is initialized, False otherwise

#### `get_node_path(node_id: str) -> Path`

Get the full path to a specific node.

**Parameters:**
- `node_id` (str): Node identifier (e.g., "node_01")

**Returns:**
- `Path`: Path object for the node directory

#### `get_all_nodes() -> List[str]`

Get a list of all node identifiers.

**Returns:**
- `List[str]`: List of node IDs

#### `get_healthy_nodes() -> List[str]`

Get a list of nodes that exist and are accessible.

**Returns:**
- `List[str]`: List of healthy node IDs

#### `get_node_count() -> int`

Get the total number of configured nodes.

**Returns:**
- `int`: Number of nodes

#### `get_metadata_path() -> Path`

Get the path to the metadata directory.

**Returns:**
- `Path`: Path to metadata directory

---

## Data Classes

### FileRecord

Represents metadata for a stored file.

```python
from storage.metadata_store import FileRecord

record = FileRecord(
    file_id="uuid",
    original_filename="document.pdf",
    original_size=5242880,
    original_hash="sha256_hash",
    chunk_size=1048576,
    chunks=[...],
    created_at="2026-06-15T10:30:00Z",
    recovery_status="healthy"
)
```

**Attributes:**
- `file_id` (str): Unique file identifier
- `original_filename` (str): Original filename
- `original_size` (int): File size in bytes
- `original_hash` (str): SHA-256 hash of original file
- `chunk_size` (int): Size of each chunk
- `chunks` (List[Dict]): Chunk metadata
- `created_at` (str): ISO format timestamp
- `recovery_status` (str): "healthy", "degraded", or "unrecoverable"

### FileVerification

Result of file verification.

```python
from storage.verifier import FileVerification

verification = verifier.verify_file(file_id)
```

**Attributes:**
- `file_id` (str): File ID
- `filename` (str): Original filename
- `file_size` (int): File size
- `status` (FileStatus): Verification status
- `chunk_count` (int): Total chunks
- `healthy_chunks` (int): Healthy chunks
- `degraded_chunks` (int): Degraded chunks
- `missing_chunks` (int): Missing chunks
- `corrupted_chunks` (int): Corrupted chunks
- `chunks` (List[ChunkVerification]): Per-chunk details

### VaultHealth

Overall vault health status.

```python
from storage.verifier import VaultHealth

health = verifier.get_vault_health()
```

**Attributes:**
- `total_files` (int): Total files
- `healthy_files` (int): Healthy files
- `degraded_files` (int): Degraded files
- `unrecoverable_files` (int): Unrecoverable files
- `total_chunks` (int): Total chunks
- `healthy_chunks` (int): Healthy chunks
- `degraded_chunks` (int): Degraded chunks
- `missing_chunks` (int): Missing chunks
- `corrupted_chunks` (int): Corrupted chunks
- `total_nodes` (int): Total nodes
- `healthy_nodes` (int): Healthy nodes
- `degraded_nodes` (int): Degraded nodes
- `total_size_bytes` (int): Total storage used

### Chunk

Represents a file chunk.

```python
from storage.chunker import Chunk

chunk = Chunk(
    data=b"chunk_data",
    index=0,
    total_chunks=5
)
```

**Attributes:**
- `data` (bytes): Chunk data
- `index` (int): Chunk index
- `total_chunks` (int): Total chunks in file

---

## Enums

### FileStatus

```python
from storage.verifier import FileStatus

FileStatus.HEALTHY        # All chunks present and correct
FileStatus.DEGRADED       # Some chunks missing/corrupted but recoverable
FileStatus.UNRECOVERABLE  # Too many chunks lost
```

### ChunkStatus

```python
from storage.verifier import ChunkStatus

ChunkStatus.HEALTHY    # Present and hash matches
ChunkStatus.MISSING    # Not found in any replica
ChunkStatus.CORRUPTED  # Found but hash doesn't match
```

---

## Exceptions

### StorageError

Base exception for all storage-related errors.

```python
from storage.exceptions import StorageError

try:
    manager.store_file("file.txt")
except StorageError as e:
    print(f"Storage error: {e}")
```

### VaultNotInitializedError

Raised when vault operations are attempted before initialization.

### FileNotFoundError

Raised when a requested file_id is not found.

### InsufficientReplicasError

Raised when not enough replica copies exist for recovery.

### MetadataCorruptedError

Raised when metadata file is corrupted or unreadable.

---

## Configuration

### Config Class

```python
from storage.config import Config, load_config

# Load from file
config = load_config("config.yaml")

# Or create programmatically
config = Config(
    vault=VaultConfig(path="C:/SecureVault", max_capacity_gb=10),
    nodes=NodesConfig(count=10, prefix="node_"),
    chunking=ChunkingConfig(chunk_size_bytes=1048576, replication_factor=3),
    integrity=IntegrityConfig(hash_algorithm="sha256"),
    metadata=MetadataConfig(replica_count=2),
    healing=HealingConfig(auto_heal_enabled=False, dry_run=False),
    logging=LoggingConfig(level="INFO", audit_log_path="C:/SecureVault/audit.log")
)
```

---

## Utility Functions

### generate_file_id()

Generate a unique file ID.

```python
from storage.metadata_store import generate_file_id

file_id = generate_file_id()
```

### get_timestamp()

Get current timestamp in ISO format.

```python
from storage.metadata_store import get_timestamp

timestamp = get_timestamp()
```

### quick_hash_file()

Quick utility to hash a file.

```python
from storage.integrity import quick_hash_file

file_hash = quick_hash_file("document.pdf")
```

### quick_hash_bytes()

Quick utility to hash bytes.

```python
from storage.integrity import quick_hash_bytes

data_hash = quick_hash_bytes(b"data")
```

### verify_file_integrity()

Verify file integrity and raise exception on mismatch.

```python
from storage.integrity import verify_file_integrity, HashMismatchError

try:
    verify_file_integrity("document.pdf", expected_hash)
except HashMismatchError as e:
    print(f"Hash mismatch: {e}")
```

---

## Complete Example

```python
from storage.config import load_config
from storage.storage_manager import StorageManager
from storage.verifier import Verifier, FileStatus
from storage.healer import Healer

# Load configuration
config = load_config("config.yaml")

# Initialize managers
storage = StorageManager(config)
verifier = Verifier(config)
healer = Healer(config)

# Store a file
file_id = storage.store_file("document.pdf")
print(f"Stored as: {file_id}")

# List files
files = storage.list_files()
for f in files:
    print(f"- {f['filename']} ({f['size']} bytes)")

# Verify integrity
verification = verifier.verify_file(file_id)
if verification.status == FileStatus.HEALTHY:
    print("✓ File is healthy")
elif verification.status == FileStatus.DEGRADED:
    print("⚠ File is degraded, repairing...")
    healer.repair_file(file_id)

# Check vault health
health = verifier.get_vault_health()
print(f"Vault health: {health.get_overall_health_percentage():.1f}%")

# Retrieve file
storage.get_file(file_id, "restored.pdf")
print("✓ File retrieved successfully")
```
