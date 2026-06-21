"""Integrity verification using cryptographic hashing."""

import hashlib
from pathlib import Path
from typing import Union, BinaryIO
from storage.chunker import Chunk


class IntegrityChecker:
    """Handles hash calculation and verification for files and chunks."""
    
    def __init__(self, algorithm: str = "sha256"):
        """
        Initialize the integrity checker.
        
        Args:
            algorithm: Hash algorithm to use (default: sha256).
        """
        self.algorithm = algorithm.lower()
        
        if self.algorithm not in hashlib.algorithms_available:
            raise ValueError(f"Hash algorithm not available: {algorithm}")
    
    def hash_file(self, file_path: str, buffer_size: int = 65536) -> str:
        """
        Calculate hash of a file.
        
        Args:
            file_path: Path to the file to hash.
            buffer_size: Size of read buffer in bytes (default: 64KB).
            
        Returns:
            Hexadecimal hash string.
            
        Raises:
            FileNotFoundError: If the file doesn't exist.
        """
        path = Path(file_path)
        
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        if not path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")
        
        hasher = hashlib.new(self.algorithm)
        
        with open(path, 'rb') as f:
            while True:
                data = f.read(buffer_size)
                if not data:
                    break
                hasher.update(data)
        
        return hasher.hexdigest()
    
    def hash_bytes(self, data: bytes) -> str:
        """
        Calculate hash of bytes data.
        
        Args:
            data: Bytes data to hash.
            
        Returns:
            Hexadecimal hash string.
        """
        hasher = hashlib.new(self.algorithm)
        hasher.update(data)
        return hasher.hexdigest()
    
    def hash_chunk(self, chunk: Chunk) -> str:
        """
        Calculate hash of a chunk.
        
        Args:
            chunk: Chunk object to hash.
            
        Returns:
            Hexadecimal hash string.
        """
        return self.hash_bytes(chunk.data)
    
    def verify_file(self, file_path: str, expected_hash: str) -> bool:
        """
        Verify a file's hash matches the expected hash.
        
        Args:
            file_path: Path to the file to verify.
            expected_hash: Expected hash value.
            
        Returns:
            True if hash matches, False otherwise.
        """
        try:
            actual_hash = self.hash_file(file_path)
            return actual_hash.lower() == expected_hash.lower()
        except (FileNotFoundError, ValueError):
            return False
    
    def verify_bytes(self, data: bytes, expected_hash: str) -> bool:
        """
        Verify bytes data hash matches the expected hash.
        
        Args:
            data: Bytes data to verify.
            expected_hash: Expected hash value.
            
        Returns:
            True if hash matches, False otherwise.
        """
        actual_hash = self.hash_bytes(data)
        return actual_hash.lower() == expected_hash.lower()
    
    def verify_chunk(self, chunk: Chunk, expected_hash: str) -> bool:
        """
        Verify a chunk's hash matches the expected hash.
        
        Args:
            chunk: Chunk object to verify.
            expected_hash: Expected hash value.
            
        Returns:
            True if hash matches, False otherwise.
        """
        return self.verify_bytes(chunk.data, expected_hash)
    
    def hash_string(self, text: str, encoding: str = 'utf-8') -> str:
        """
        Calculate hash of a string.
        
        Args:
            text: String to hash.
            encoding: Text encoding (default: utf-8).
            
        Returns:
            Hexadecimal hash string.
        """
        return self.hash_bytes(text.encode(encoding))
    
    def get_algorithm(self) -> str:
        """
        Get the current hash algorithm name.
        
        Returns:
            Algorithm name (e.g., 'sha256').
        """
        return self.algorithm
    
    def get_hash_length(self) -> int:
        """
        Get the length of hash output in characters.
        
        Returns:
            Hash length in hexadecimal characters.
        """
        hasher = hashlib.new(self.algorithm)
        return len(hasher.hexdigest())


class HashMismatchError(Exception):
    """Raised when hash verification fails."""
    
    def __init__(self, expected: str, actual: str, context: str = ""):
        """
        Initialize hash mismatch error.
        
        Args:
            expected: Expected hash value.
            actual: Actual hash value.
            context: Additional context about what was being verified.
        """
        self.expected = expected
        self.actual = actual
        self.context = context
        
        message = f"Hash mismatch"
        if context:
            message += f" for {context}"
        message += f": expected {expected[:16]}..., got {actual[:16]}..."
        
        super().__init__(message)


def quick_hash_file(file_path: str, algorithm: str = "sha256") -> str:
    """
    Quick utility function to hash a file.
    
    Args:
        file_path: Path to the file to hash.
        algorithm: Hash algorithm to use.
        
    Returns:
        Hexadecimal hash string.
    """
    checker = IntegrityChecker(algorithm)
    return checker.hash_file(file_path)


def quick_hash_bytes(data: bytes, algorithm: str = "sha256") -> str:
    """
    Quick utility function to hash bytes.
    
    Args:
        data: Bytes data to hash.
        algorithm: Hash algorithm to use.
        
    Returns:
        Hexadecimal hash string.
    """
    checker = IntegrityChecker(algorithm)
    return checker.hash_bytes(data)


def verify_file_integrity(file_path: str, expected_hash: str, algorithm: str = "sha256") -> None:
    """
    Verify file integrity and raise exception if mismatch.
    
    Args:
        file_path: Path to the file to verify.
        expected_hash: Expected hash value.
        algorithm: Hash algorithm to use.
        
    Raises:
        HashMismatchError: If hash doesn't match.
        FileNotFoundError: If file doesn't exist.
    """
    checker = IntegrityChecker(algorithm)
    actual_hash = checker.hash_file(file_path)
    
    if actual_hash.lower() != expected_hash.lower():
        raise HashMismatchError(expected_hash, actual_hash, file_path)
