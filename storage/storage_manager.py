"""Main storage manager for storing and retrieving files."""

import random
from pathlib import Path
from typing import List, Tuple
from storage.config import Config
from storage.node_manager import NodeManager
from storage.chunker import Chunker, Chunk
from storage.integrity import IntegrityChecker
from storage.metadata_store import MetadataStore, FileRecord, generate_file_id, get_timestamp
from storage.exceptions import (
    VaultNotInitializedError,
    InsufficientReplicasError,
    StorageError
)


class StorageManager:
    """Manages file storage, retrieval, and replication."""
    
    def __init__(self, config: Config):
        """
        Initialize the storage manager.
        
        Args:
            config: Configuration object.
        """
        self.config = config
        self.node_manager = NodeManager(config)
        self.chunker = Chunker(chunk_size=config.chunking.chunk_size_bytes)
        self.integrity_checker = IntegrityChecker(algorithm=config.integrity.hash_algorithm)
        self.metadata_store = MetadataStore(config)
        
        if not self.node_manager.is_initialized():
            raise VaultNotInitializedError("Vault not initialized. Run 'storage init' first.")
        
        self.metadata_store.initialize()
    
    def store_file(self, file_path: str, file_id: str = None) -> str:
        """
        Store a file in the vault with replication.
        
        Args:
            file_path: Path to the file to store.
            file_id: Optional custom file ID (auto-generated if not provided).
            
        Returns:
            File ID of the stored file.
            
        Raises:
            FileNotFoundError: If source file doesn't exist.
            InsufficientReplicasError: If not enough nodes available.
        """
        source_path = Path(file_path)
        
        if not source_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        if not source_path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")
        
        if file_id is None:
            file_id = generate_file_id()
        
        file_size = source_path.stat().st_size
        file_hash = self.integrity_checker.hash_file(file_path)
        
        chunks = self.chunker.split_file(file_path)
        
        chunk_records = []
        for chunk in chunks:
            chunk_hash = self.integrity_checker.hash_chunk(chunk)
            
            replica_nodes = self._select_replica_nodes(
                exclude_nodes=set(),
                count=self.config.chunking.replication_factor
            )
            
            if len(replica_nodes) < self.config.chunking.replication_factor:
                raise InsufficientReplicasError(
                    f"Not enough healthy nodes for replication. "
                    f"Need {self.config.chunking.replication_factor}, "
                    f"have {len(replica_nodes)}"
                )
            
            chunk_id = f"{file_id}_chunk_{chunk.index:04d}"
            
            for node_id in replica_nodes:
                node_path = self.node_manager.get_node_path(node_id)
                chunk_file = node_path / f"{chunk_id}.chunk"
                self.chunker.save_chunk(chunk, str(chunk_file))
            
            chunk_record = {
                "chunk_id": chunk_id,
                "chunk_index": chunk.index,
                "chunk_hash": chunk_hash,
                "nodes": replica_nodes,
                "status": "healthy"
            }
            chunk_records.append(chunk_record)
        
        file_record = FileRecord(
            file_id=file_id,
            original_filename=source_path.name,
            original_size=file_size,
            original_hash=file_hash,
            chunk_size=self.config.chunking.chunk_size_bytes,
            chunks=chunk_records,
            created_at=get_timestamp(),
            recovery_status="healthy"
        )
        
        self.metadata_store.add_file(file_record)
        
        return file_id
    
    def get_file(self, file_id: str, output_path: str) -> None:
        """
        Retrieve a file from the vault.
        
        Args:
            file_id: File ID to retrieve.
            output_path: Path where the file will be written.
            
        Raises:
            FileNotFoundError: If file_id not found.
            StorageError: If retrieval fails.
        """
        file_record = self.metadata_store.get_file(file_id)
        
        chunks = []
        for chunk_record in file_record.chunks:
            chunk_id = chunk_record["chunk_id"]
            chunk_index = chunk_record["chunk_index"]
            chunk_hash = chunk_record["chunk_hash"]
            nodes = chunk_record["nodes"]
            
            chunk_data = None
            for node_id in nodes:
                try:
                    node_path = self.node_manager.get_node_path(node_id)
                    chunk_file = node_path / f"{chunk_id}.chunk"
                    
                    if chunk_file.exists():
                        loaded_chunk = self.chunker.load_chunk(
                            str(chunk_file),
                            chunk_index,
                            len(file_record.chunks)
                        )
                        
                        if self.integrity_checker.verify_chunk(loaded_chunk, chunk_hash):
                            chunk_data = loaded_chunk
                            break
                except Exception:
                    continue
            
            if chunk_data is None:
                raise StorageError(f"Could not retrieve chunk {chunk_index} from any replica")
            
            chunks.append(chunk_data)
        
        self.chunker.reassemble_to_file(chunks, output_path)
        
        output_file = Path(output_path)
        final_hash = self.integrity_checker.hash_file(output_path)
        
        if final_hash != file_record.original_hash:
            raise StorageError(
                f"Retrieved file hash mismatch. "
                f"Expected {file_record.original_hash}, got {final_hash}"
            )
    
    def list_files(self) -> List[dict]:
        """
        List all stored files.
        
        Returns:
            List of file information dictionaries.
        """
        files = self.metadata_store.get_all_files()
        
        file_list = []
        for record in files:
            file_info = {
                "file_id": record.file_id,
                "filename": record.original_filename,
                "size": record.original_size,
                "chunks": len(record.chunks),
                "created_at": record.created_at,
                "status": record.recovery_status
            }
            file_list.append(file_info)
        
        return file_list
    
    def get_file_info(self, file_id: str) -> dict:
        """
        Get detailed information about a stored file.
        
        Args:
            file_id: File ID to get info for.
            
        Returns:
            Dictionary with file information.
        """
        record = self.metadata_store.get_file(file_id)
        
        return {
            "file_id": record.file_id,
            "filename": record.original_filename,
            "size": record.original_size,
            "hash": record.original_hash,
            "chunk_size": record.chunk_size,
            "chunk_count": len(record.chunks),
            "created_at": record.created_at,
            "status": record.recovery_status,
            "chunks": record.chunks
        }
    
    def delete_file(self, file_id: str, delete_chunks: bool = False) -> None:
        """
        Delete a file from the vault.
        
        Args:
            file_id: File ID to delete.
            delete_chunks: If True, also delete chunk files from nodes.
        """
        record = self.metadata_store.get_file(file_id)
        
        if delete_chunks:
            for chunk_record in record.chunks:
                chunk_id = chunk_record["chunk_id"]
                nodes = chunk_record["nodes"]
                
                for node_id in nodes:
                    try:
                        node_path = self.node_manager.get_node_path(node_id)
                        chunk_file = node_path / f"{chunk_id}.chunk"
                        if chunk_file.exists():
                            chunk_file.unlink()
                    except Exception:
                        pass
        
        self.metadata_store.delete_file(file_id)
    
    def get_vault_stats(self) -> dict:
        """
        Get vault statistics.
        
        Returns:
            Dictionary with vault statistics.
        """
        files = self.metadata_store.get_all_files()
        
        total_size = sum(f.original_size for f in files)
        total_chunks = sum(len(f.chunks) for f in files)
        
        healthy_files = sum(1 for f in files if f.recovery_status == "healthy")
        degraded_files = sum(1 for f in files if f.recovery_status == "degraded")
        
        healthy_nodes = self.node_manager.get_healthy_nodes()
        
        return {
            "total_files": len(files),
            "healthy_files": healthy_files,
            "degraded_files": degraded_files,
            "total_size_bytes": total_size,
            "total_chunks": total_chunks,
            "healthy_nodes": len(healthy_nodes),
            "total_nodes": self.config.nodes.count,
            "replication_factor": self.config.chunking.replication_factor
        }
    
    def _select_replica_nodes(self, exclude_nodes: set = None, count: int = 3) -> List[str]:
        """
        Select random nodes for chunk replication.
        
        Args:
            exclude_nodes: Set of node IDs to exclude from selection.
            count: Number of nodes to select.
            
        Returns:
            List of selected node IDs.
        """
        if exclude_nodes is None:
            exclude_nodes = set()
        
        healthy_nodes = self.node_manager.get_healthy_nodes()
        available_nodes = [n for n in healthy_nodes if n not in exclude_nodes]
        
        if len(available_nodes) < count:
            return available_nodes
        
        return random.sample(available_nodes, count)
