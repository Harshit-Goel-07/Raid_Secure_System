"""Self-healing repair system for fixing corrupted and missing chunks."""

from pathlib import Path
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass
from enum import Enum
import shutil

from storage.config import Config
from storage.storage_manager import StorageManager
from storage.verifier import Verifier, FileStatus, ChunkStatus
from storage.node_manager import NodeManager
from storage.integrity import IntegrityChecker
from storage.exceptions import StorageError


class RepairAction(Enum):
    """Type of repair action."""
    RESTORE_FROM_REPLICA = "restore_from_replica"
    SKIP_UNRECOVERABLE = "skip_unrecoverable"


@dataclass
class ChunkRepair:
    """Result of repairing a chunk."""
    chunk_id: str
    chunk_index: int
    status: str
    action: RepairAction = None
    source_node: str = None
    target_nodes: List[str] = None
    success: bool = False
    error: str = None


@dataclass
class FileRepair:
    """Result of repairing a file."""
    file_id: str
    filename: str
    status: str
    chunks_repaired: int = 0
    chunks_skipped: int = 0
    chunks_failed: int = 0
    chunk_repairs: List[ChunkRepair] = None
    success: bool = False
    error: str = None


@dataclass
class RepairReport:
    """Overall repair report."""
    files_repaired: int = 0
    files_skipped: int = 0
    files_failed: int = 0
    total_chunks_repaired: int = 0
    total_chunks_skipped: int = 0
    total_chunks_failed: int = 0
    file_repairs: List[FileRepair] = None
    dry_run: bool = False


class Healer:
    """Repairs corrupted and missing chunks in the vault."""
    
    def __init__(self, config: Config):
        """
        Initialize the healer.
        
        Args:
            config: Configuration object.
        """
        self.config = config
        self.storage_manager = StorageManager(config)
        self.verifier = Verifier(config)
        self.node_manager = NodeManager(config)
        self.integrity_checker = IntegrityChecker(algorithm=config.integrity.hash_algorithm)
    
    def repair_file(self, file_id: str, dry_run: bool = False) -> FileRepair:
        """
        Repair a specific file.
        
        Args:
            file_id: File ID to repair.
            dry_run: If True, show what would be repaired without making changes.
            
        Returns:
            FileRepair object with results.
        """
        try:
            file_record = self.storage_manager.metadata_store.get_file(file_id)
            verification = self.verifier.verify_file(file_id)
            
            if verification.status == FileStatus.HEALTHY:
                return FileRepair(
                    file_id=file_id,
                    filename=file_record.original_filename,
                    status="healthy",
                    success=True
                )
            
            if verification.status == FileStatus.UNRECOVERABLE:
                return FileRepair(
                    file_id=file_id,
                    filename=file_record.original_filename,
                    status="unrecoverable",
                    success=False,
                    error="File is unrecoverable - too many chunks lost"
                )
            
            chunk_repairs = []
            chunks_repaired = 0
            chunks_skipped = 0
            chunks_failed = 0
            
            for chunk_verification in verification.chunks:
                if chunk_verification.is_healthy():
                    chunks_skipped += 1
                    continue
                
                chunk_repair = self._repair_chunk(
                    file_id,
                    chunk_verification,
                    dry_run=dry_run
                )
                chunk_repairs.append(chunk_repair)
                
                if chunk_repair.success:
                    chunks_repaired += 1
                else:
                    chunks_failed += 1
            
            if chunks_failed == 0:
                file_status = "repaired"
                success = True
                file_record.recovery_status = "healthy"
                
                if not dry_run:
                    self.storage_manager.metadata_store.update_file(file_record)
            else:
                file_status = "partially_repaired"
                success = False
            
            return FileRepair(
                file_id=file_id,
                filename=file_record.original_filename,
                status=file_status,
                chunks_repaired=chunks_repaired,
                chunks_skipped=chunks_skipped,
                chunks_failed=chunks_failed,
                chunk_repairs=chunk_repairs,
                success=success
            )
        
        except Exception as e:
            return FileRepair(
                file_id=file_id,
                filename="unknown",
                status="error",
                success=False,
                error=str(e)
            )
    
    def repair_all_files(self, dry_run: bool = False) -> RepairReport:
        """
        Repair all degraded files in the vault.
        
        Args:
            dry_run: If True, show what would be repaired without making changes.
            
        Returns:
            RepairReport with overall results.
        """
        files = self.storage_manager.metadata_store.get_all_files()
        
        file_repairs = []
        files_repaired = 0
        files_skipped = 0
        files_failed = 0
        total_chunks_repaired = 0
        total_chunks_skipped = 0
        total_chunks_failed = 0
        
        for file_record in files:
            file_repair = self.repair_file(file_record.file_id, dry_run=dry_run)
            file_repairs.append(file_repair)
            
            if file_repair.status == "healthy":
                files_skipped += 1
            elif file_repair.success:
                files_repaired += 1
                total_chunks_repaired += file_repair.chunks_repaired
                total_chunks_skipped += file_repair.chunks_skipped
            else:
                files_failed += 1
                total_chunks_failed += file_repair.chunks_failed
        
        return RepairReport(
            files_repaired=files_repaired,
            files_skipped=files_skipped,
            files_failed=files_failed,
            total_chunks_repaired=total_chunks_repaired,
            total_chunks_skipped=total_chunks_skipped,
            total_chunks_failed=total_chunks_failed,
            file_repairs=file_repairs,
            dry_run=dry_run
        )
    
    def _repair_chunk(
        self,
        file_id: str,
        chunk_verification,
        dry_run: bool = False
    ) -> ChunkRepair:
        """
        Repair a single chunk.
        
        Args:
            file_id: File ID containing the chunk.
            chunk_verification: ChunkVerification object.
            dry_run: If True, don't actually make changes.
            
        Returns:
            ChunkRepair object with results.
        """
        chunk_id = chunk_verification.chunk_id
        chunk_index = chunk_verification.chunk_index
        expected_hash = chunk_verification.expected_hash
        nodes = chunk_verification.chunk_id.split("_chunk_")[0]
        
        file_record = self.storage_manager.metadata_store.get_file(file_id)
        chunk_record = file_record.chunks[chunk_index]
        
        source_node = None
        chunk_data = None
        
        for node_id in chunk_record["nodes"]:
            try:
                node_path = self.node_manager.get_node_path(node_id)
                chunk_file = node_path / f"{chunk_id}.chunk"
                
                if chunk_file.exists():
                    data = chunk_file.read_bytes()
                    chunk_hash = self.integrity_checker.hash_bytes(data)
                    
                    if chunk_hash == expected_hash:
                        source_node = node_id
                        chunk_data = data
                        break
            except Exception:
                continue
        
        if chunk_data is None:
            return ChunkRepair(
                chunk_id=chunk_id,
                chunk_index=chunk_index,
                status="unrecoverable",
                success=False,
                error="No valid replica found"
            )
        
        target_nodes = []
        for node_id in chunk_record["nodes"]:
            if node_id != source_node:
                try:
                    node_path = self.node_manager.get_node_path(node_id)
                    chunk_file = node_path / f"{chunk_id}.chunk"
                    
                    if not chunk_file.exists() or self.integrity_checker.hash_bytes(chunk_file.read_bytes()) != expected_hash:
                        target_nodes.append(node_id)
                except Exception:
                    target_nodes.append(node_id)
        
        if not dry_run:
            for node_id in target_nodes:
                try:
                    node_path = self.node_manager.get_node_path(node_id)
                    chunk_file = node_path / f"{chunk_id}.chunk"
                    
                    with open(chunk_file, 'wb') as f:
                        f.write(chunk_data)
                except Exception as e:
                    return ChunkRepair(
                        chunk_id=chunk_id,
                        chunk_index=chunk_index,
                        status="failed",
                        action=RepairAction.RESTORE_FROM_REPLICA,
                        source_node=source_node,
                        target_nodes=target_nodes,
                        success=False,
                        error=str(e)
                    )
        
        return ChunkRepair(
            chunk_id=chunk_id,
            chunk_index=chunk_index,
            status="repaired",
            action=RepairAction.RESTORE_FROM_REPLICA,
            source_node=source_node,
            target_nodes=target_nodes,
            success=True
        )
    
    def get_repair_summary(self, report: RepairReport) -> Dict[str, Any]:
        """
        Get a summary of repair results.
        
        Args:
            report: RepairReport object.
            
        Returns:
            Dictionary with summary information.
        """
        return {
            "dry_run": report.dry_run,
            "files_repaired": report.files_repaired,
            "files_skipped": report.files_skipped,
            "files_failed": report.files_failed,
            "total_chunks_repaired": report.total_chunks_repaired,
            "total_chunks_skipped": report.total_chunks_skipped,
            "total_chunks_failed": report.total_chunks_failed,
            "total_files": report.files_repaired + report.files_skipped + report.files_failed,
            "success": report.files_failed == 0
        }
