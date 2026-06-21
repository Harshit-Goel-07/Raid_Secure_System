"""Tests for the integrity module."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.integrity import (
    IntegrityChecker, 
    HashMismatchError,
    quick_hash_file,
    quick_hash_bytes,
    verify_file_integrity
)
from storage.chunker import Chunk


@pytest.fixture
def temp_dir():
    """Create a temporary directory for testing."""
    temp_path = tempfile.mkdtemp()
    yield temp_path
    shutil.rmtree(temp_path, ignore_errors=True)


@pytest.fixture
def integrity_checker():
    """Create an integrity checker with SHA-256."""
    return IntegrityChecker(algorithm="sha256")


def test_integrity_checker_initialization():
    """Test that IntegrityChecker initializes correctly."""
    checker = IntegrityChecker(algorithm="sha256")
    assert checker.algorithm == "sha256"


def test_integrity_checker_invalid_algorithm():
    """Test that invalid algorithm raises error."""
    with pytest.raises(ValueError, match="Hash algorithm not available"):
        IntegrityChecker(algorithm="invalid_algo")


def test_hash_bytes_simple():
    """Test hashing simple bytes data."""
    checker = IntegrityChecker()
    data = b"Hello, World!"
    
    hash_result = checker.hash_bytes(data)
    
    assert isinstance(hash_result, str)
    assert len(hash_result) == 64
    assert hash_result == "dffd6021bb2bd5b0af676290809ec3a53191dd81c7f70a4b28688a362182986f"


def test_hash_bytes_empty():
    """Test hashing empty bytes."""
    checker = IntegrityChecker()
    data = b""
    
    hash_result = checker.hash_bytes(data)
    
    assert isinstance(hash_result, str)
    assert len(hash_result) == 64
    assert hash_result == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_hash_bytes_deterministic():
    """Test that hashing same data produces same hash."""
    checker = IntegrityChecker()
    data = b"Test data for hashing"
    
    hash1 = checker.hash_bytes(data)
    hash2 = checker.hash_bytes(data)
    
    assert hash1 == hash2


def test_hash_bytes_different_data():
    """Test that different data produces different hashes."""
    checker = IntegrityChecker()
    data1 = b"Data 1"
    data2 = b"Data 2"
    
    hash1 = checker.hash_bytes(data1)
    hash2 = checker.hash_bytes(data2)
    
    assert hash1 != hash2


def test_hash_bytes_sensitive_to_changes():
    """Test that even small changes produce different hashes."""
    checker = IntegrityChecker()
    data1 = b"Hello, World!"
    data2 = b"Hello, World?"
    
    hash1 = checker.hash_bytes(data1)
    hash2 = checker.hash_bytes(data2)
    
    assert hash1 != hash2


def test_hash_file(integrity_checker, temp_dir):
    """Test hashing a file."""
    test_file = Path(temp_dir) / "test.txt"
    test_data = b"File content for hashing"
    test_file.write_bytes(test_data)
    
    hash_result = integrity_checker.hash_file(str(test_file))
    
    assert isinstance(hash_result, str)
    assert len(hash_result) == 64
    
    expected_hash = integrity_checker.hash_bytes(test_data)
    assert hash_result == expected_hash


def test_hash_file_not_found(integrity_checker):
    """Test that hashing non-existent file raises error."""
    with pytest.raises(FileNotFoundError):
        integrity_checker.hash_file("nonexistent.txt")


def test_hash_file_large(integrity_checker, temp_dir):
    """Test hashing a larger file."""
    test_file = Path(temp_dir) / "large.bin"
    test_data = b"X" * 1000000
    test_file.write_bytes(test_data)
    
    hash_result = integrity_checker.hash_file(str(test_file))
    
    assert isinstance(hash_result, str)
    assert len(hash_result) == 64


def test_hash_chunk(integrity_checker):
    """Test hashing a chunk."""
    chunk_data = b"Chunk data content"
    chunk = Chunk(chunk_data, 0, 1)
    
    hash_result = integrity_checker.hash_chunk(chunk)
    
    expected_hash = integrity_checker.hash_bytes(chunk_data)
    assert hash_result == expected_hash


def test_verify_bytes_success(integrity_checker):
    """Test successful bytes verification."""
    data = b"Test data"
    expected_hash = integrity_checker.hash_bytes(data)
    
    result = integrity_checker.verify_bytes(data, expected_hash)
    
    assert result is True


def test_verify_bytes_failure(integrity_checker):
    """Test failed bytes verification."""
    data = b"Test data"
    wrong_hash = "0" * 64
    
    result = integrity_checker.verify_bytes(data, wrong_hash)
    
    assert result is False


def test_verify_bytes_case_insensitive(integrity_checker):
    """Test that hash verification is case-insensitive."""
    data = b"Test data"
    hash_lower = integrity_checker.hash_bytes(data).lower()
    hash_upper = hash_lower.upper()
    
    result1 = integrity_checker.verify_bytes(data, hash_lower)
    result2 = integrity_checker.verify_bytes(data, hash_upper)
    
    assert result1 is True
    assert result2 is True


def test_verify_file_success(integrity_checker, temp_dir):
    """Test successful file verification."""
    test_file = Path(temp_dir) / "test.txt"
    test_data = b"File content"
    test_file.write_bytes(test_data)
    
    expected_hash = integrity_checker.hash_file(str(test_file))
    result = integrity_checker.verify_file(str(test_file), expected_hash)
    
    assert result is True


def test_verify_file_failure(integrity_checker, temp_dir):
    """Test failed file verification."""
    test_file = Path(temp_dir) / "test.txt"
    test_file.write_bytes(b"Original content")
    
    wrong_hash = "0" * 64
    result = integrity_checker.verify_file(str(test_file), wrong_hash)
    
    assert result is False


def test_verify_file_not_found(integrity_checker):
    """Test that verifying non-existent file returns False."""
    result = integrity_checker.verify_file("nonexistent.txt", "0" * 64)
    assert result is False


def test_verify_file_detects_modification(integrity_checker, temp_dir):
    """Test that verification detects file modifications."""
    test_file = Path(temp_dir) / "test.txt"
    test_file.write_bytes(b"Original content")
    
    original_hash = integrity_checker.hash_file(str(test_file))
    
    test_file.write_bytes(b"Modified content")
    
    result = integrity_checker.verify_file(str(test_file), original_hash)
    assert result is False


def test_verify_chunk_success(integrity_checker):
    """Test successful chunk verification."""
    chunk_data = b"Chunk content"
    chunk = Chunk(chunk_data, 0, 1)
    
    expected_hash = integrity_checker.hash_chunk(chunk)
    result = integrity_checker.verify_chunk(chunk, expected_hash)
    
    assert result is True


def test_verify_chunk_failure(integrity_checker):
    """Test failed chunk verification."""
    chunk = Chunk(b"Chunk content", 0, 1)
    wrong_hash = "0" * 64
    
    result = integrity_checker.verify_chunk(chunk, wrong_hash)
    
    assert result is False


def test_hash_string(integrity_checker):
    """Test hashing a string."""
    text = "Hello, World!"
    
    hash_result = integrity_checker.hash_string(text)
    
    expected_hash = integrity_checker.hash_bytes(text.encode('utf-8'))
    assert hash_result == expected_hash


def test_hash_string_different_encoding(integrity_checker):
    """Test hashing string with different encoding."""
    text = "Hello"
    
    hash_utf8 = integrity_checker.hash_string(text, encoding='utf-8')
    hash_ascii = integrity_checker.hash_string(text, encoding='ascii')
    
    assert hash_utf8 == hash_ascii


def test_get_algorithm(integrity_checker):
    """Test getting algorithm name."""
    assert integrity_checker.get_algorithm() == "sha256"


def test_get_hash_length():
    """Test getting hash length for different algorithms."""
    checker_sha256 = IntegrityChecker("sha256")
    assert checker_sha256.get_hash_length() == 64
    
    checker_sha1 = IntegrityChecker("sha1")
    assert checker_sha1.get_hash_length() == 40


def test_hash_mismatch_error():
    """Test HashMismatchError initialization."""
    expected = "abc123"
    actual = "def456"
    context = "test_file.txt"
    
    error = HashMismatchError(expected, actual, context)
    
    assert error.expected == expected
    assert error.actual == actual
    assert error.context == context
    assert "Hash mismatch" in str(error)
    assert context in str(error)


def test_quick_hash_file(temp_dir):
    """Test quick_hash_file utility function."""
    test_file = Path(temp_dir) / "test.txt"
    test_data = b"Quick hash test"
    test_file.write_bytes(test_data)
    
    hash_result = quick_hash_file(str(test_file))
    
    assert isinstance(hash_result, str)
    assert len(hash_result) == 64


def test_quick_hash_bytes():
    """Test quick_hash_bytes utility function."""
    data = b"Quick hash bytes"
    
    hash_result = quick_hash_bytes(data)
    
    assert isinstance(hash_result, str)
    assert len(hash_result) == 64


def test_verify_file_integrity_success(temp_dir):
    """Test verify_file_integrity with matching hash."""
    test_file = Path(temp_dir) / "test.txt"
    test_data = b"Integrity test"
    test_file.write_bytes(test_data)
    
    expected_hash = quick_hash_file(str(test_file))
    
    verify_file_integrity(str(test_file), expected_hash)


def test_verify_file_integrity_failure(temp_dir):
    """Test verify_file_integrity with mismatched hash."""
    test_file = Path(temp_dir) / "test.txt"
    test_file.write_bytes(b"Original content")
    
    wrong_hash = "0" * 64
    
    with pytest.raises(HashMismatchError):
        verify_file_integrity(str(test_file), wrong_hash)


def test_different_algorithms():
    """Test using different hash algorithms."""
    data = b"Test data"
    
    checker_sha256 = IntegrityChecker("sha256")
    checker_sha1 = IntegrityChecker("sha1")
    checker_md5 = IntegrityChecker("md5")
    
    hash_sha256 = checker_sha256.hash_bytes(data)
    hash_sha1 = checker_sha1.hash_bytes(data)
    hash_md5 = checker_md5.hash_bytes(data)
    
    assert len(hash_sha256) == 64
    assert len(hash_sha1) == 40
    assert len(hash_md5) == 32
    
    assert hash_sha256 != hash_sha1
    assert hash_sha256 != hash_md5
    assert hash_sha1 != hash_md5


def test_hash_consistency_across_instances():
    """Test that different checker instances produce same hash."""
    data = b"Consistency test"
    
    checker1 = IntegrityChecker("sha256")
    checker2 = IntegrityChecker("sha256")
    
    hash1 = checker1.hash_bytes(data)
    hash2 = checker2.hash_bytes(data)
    
    assert hash1 == hash2
