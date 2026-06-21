"""Tests for the chunker module."""

import pytest
from pathlib import Path
import tempfile
import shutil
from storage.chunker import Chunker, Chunk


@pytest.fixture
def temp_dir():
    """Create a temporary directory for testing."""
    temp_path = tempfile.mkdtemp()
    yield temp_path
    shutil.rmtree(temp_path, ignore_errors=True)


@pytest.fixture
def chunker():
    """Create a chunker with 1KB chunk size for testing."""
    return Chunker(chunk_size=1024)


def test_chunker_initialization():
    """Test that Chunker initializes with correct chunk size."""
    chunker = Chunker(chunk_size=2048)
    assert chunker.chunk_size == 2048


def test_chunker_minimum_chunk_size():
    """Test that Chunker rejects chunk sizes below 1KB."""
    with pytest.raises(ValueError, match="at least 1024 bytes"):
        Chunker(chunk_size=512)


def test_chunk_initialization():
    """Test Chunk object initialization."""
    data = b"Hello, World!"
    chunk = Chunk(data, 0, 1)
    
    assert chunk.data == data
    assert chunk.index == 0
    assert chunk.total_chunks == 1
    assert chunk.size == len(data)


def test_split_small_file(chunker, temp_dir):
    """Test splitting a file smaller than chunk size."""
    test_file = Path(temp_dir) / "small.txt"
    test_data = b"Small file content"
    test_file.write_bytes(test_data)
    
    chunks = chunker.split_file(str(test_file))
    
    assert len(chunks) == 1
    assert chunks[0].data == test_data
    assert chunks[0].index == 0
    assert chunks[0].total_chunks == 1


def test_split_exact_chunk_size(chunker, temp_dir):
    """Test splitting a file that's exactly one chunk size."""
    test_file = Path(temp_dir) / "exact.bin"
    test_data = b"X" * 1024
    test_file.write_bytes(test_data)
    
    chunks = chunker.split_file(str(test_file))
    
    assert len(chunks) == 1
    assert chunks[0].data == test_data
    assert chunks[0].size == 1024


def test_split_multiple_chunks(chunker, temp_dir):
    """Test splitting a file into multiple chunks."""
    test_file = Path(temp_dir) / "multi.bin"
    test_data = b"A" * 2500
    test_file.write_bytes(test_data)
    
    chunks = chunker.split_file(str(test_file))
    
    assert len(chunks) == 3
    assert chunks[0].size == 1024
    assert chunks[1].size == 1024
    assert chunks[2].size == 452
    
    for i, chunk in enumerate(chunks):
        assert chunk.index == i
        assert chunk.total_chunks == 3


def test_split_empty_file(chunker, temp_dir):
    """Test splitting an empty file."""
    test_file = Path(temp_dir) / "empty.txt"
    test_file.write_bytes(b"")
    
    chunks = chunker.split_file(str(test_file))
    
    assert len(chunks) == 1
    assert chunks[0].data == b""
    assert chunks[0].size == 0


def test_split_file_not_found(chunker):
    """Test that split_file raises error for non-existent file."""
    with pytest.raises(FileNotFoundError):
        chunker.split_file("nonexistent.txt")


def test_split_bytes_small():
    """Test splitting small bytes data."""
    chunker = Chunker(chunk_size=10)
    data = b"Hello"
    
    chunks = chunker.split_bytes(data)
    
    assert len(chunks) == 1
    assert chunks[0].data == data


def test_split_bytes_multiple():
    """Test splitting bytes into multiple chunks."""
    chunker = Chunker(chunk_size=10)
    data = b"A" * 25
    
    chunks = chunker.split_bytes(data)
    
    assert len(chunks) == 3
    assert chunks[0].size == 10
    assert chunks[1].size == 10
    assert chunks[2].size == 5


def test_split_bytes_empty():
    """Test splitting empty bytes."""
    chunker = Chunker(chunk_size=10)
    chunks = chunker.split_bytes(b"")
    
    assert len(chunks) == 1
    assert chunks[0].data == b""


def test_reassemble_to_bytes_single_chunk():
    """Test reassembling a single chunk to bytes."""
    chunker = Chunker(chunk_size=1024)
    data = b"Test data"
    chunks = [Chunk(data, 0, 1)]
    
    result = chunker.reassemble_to_bytes(chunks)
    
    assert result == data


def test_reassemble_to_bytes_multiple_chunks():
    """Test reassembling multiple chunks to bytes."""
    chunker = Chunker(chunk_size=10)
    original_data = b"A" * 25
    
    chunks = chunker.split_bytes(original_data)
    result = chunker.reassemble_to_bytes(chunks)
    
    assert result == original_data


def test_reassemble_to_bytes_unordered():
    """Test reassembling chunks that are out of order."""
    chunker = Chunker(chunk_size=10)
    chunks = [
        Chunk(b"CCC", 2, 3),
        Chunk(b"AAA", 0, 3),
        Chunk(b"BBB", 1, 3),
    ]
    
    result = chunker.reassemble_to_bytes(chunks)
    
    assert result == b"AAABBBCCC"


def test_reassemble_to_bytes_empty_chunks():
    """Test that reassembling with no chunks raises error."""
    chunker = Chunker(chunk_size=1024)
    
    with pytest.raises(ValueError, match="No chunks provided"):
        chunker.reassemble_to_bytes([])


def test_reassemble_to_bytes_missing_chunk():
    """Test that reassembling with missing chunk raises error."""
    chunker = Chunker(chunk_size=10)
    chunks = [
        Chunk(b"AAA", 0, 3),
        Chunk(b"CCC", 2, 3),
    ]
    
    with pytest.raises(ValueError, match="Missing chunk at index 1"):
        chunker.reassemble_to_bytes(chunks)


def test_reassemble_to_bytes_incomplete_set():
    """Test that reassembling incomplete chunk set raises error."""
    chunker = Chunker(chunk_size=10)
    chunks = [
        Chunk(b"AAA", 0, 5),
        Chunk(b"BBB", 1, 5),
    ]
    
    with pytest.raises(ValueError, match="Incomplete chunk set"):
        chunker.reassemble_to_bytes(chunks)


def test_reassemble_to_file(chunker, temp_dir):
    """Test reassembling chunks to a file."""
    original_data = b"Test file content for reassembly"
    chunks = chunker.split_bytes(original_data)
    
    output_file = Path(temp_dir) / "output.txt"
    chunker.reassemble_to_file(chunks, str(output_file))
    
    assert output_file.exists()
    assert output_file.read_bytes() == original_data


def test_reassemble_to_file_creates_parent_dirs(chunker, temp_dir):
    """Test that reassemble_to_file creates parent directories."""
    original_data = b"Test data"
    chunks = chunker.split_bytes(original_data)
    
    output_file = Path(temp_dir) / "subdir" / "nested" / "output.txt"
    chunker.reassemble_to_file(chunks, str(output_file))
    
    assert output_file.exists()
    assert output_file.read_bytes() == original_data


def test_round_trip_split_and_reassemble(chunker, temp_dir):
    """Test complete round trip: split file and reassemble."""
    original_file = Path(temp_dir) / "original.bin"
    original_data = b"X" * 3000
    original_file.write_bytes(original_data)
    
    chunks = chunker.split_file(str(original_file))
    
    output_file = Path(temp_dir) / "reconstructed.bin"
    chunker.reassemble_to_file(chunks, str(output_file))
    
    assert output_file.read_bytes() == original_data


def test_get_chunk_count():
    """Test calculating chunk count for various file sizes."""
    chunker = Chunker(chunk_size=1024)
    
    assert chunker.get_chunk_count(0) == 1
    assert chunker.get_chunk_count(500) == 1
    assert chunker.get_chunk_count(1024) == 1
    assert chunker.get_chunk_count(1025) == 2
    assert chunker.get_chunk_count(2048) == 2
    assert chunker.get_chunk_count(2049) == 3


def test_save_and_load_chunk(chunker, temp_dir):
    """Test saving and loading a single chunk."""
    chunk_data = b"Chunk data content"
    original_chunk = Chunk(chunk_data, 0, 1)
    
    chunk_file = Path(temp_dir) / "chunk_00.dat"
    chunker.save_chunk(original_chunk, str(chunk_file))
    
    assert chunk_file.exists()
    
    loaded_chunk = chunker.load_chunk(str(chunk_file), 0, 1)
    
    assert loaded_chunk.data == chunk_data
    assert loaded_chunk.index == 0
    assert loaded_chunk.total_chunks == 1


def test_load_chunk_not_found(chunker):
    """Test that load_chunk raises error for non-existent file."""
    with pytest.raises(FileNotFoundError):
        chunker.load_chunk("nonexistent_chunk.dat", 0, 1)


def test_large_file_chunking(chunker, temp_dir):
    """Test chunking a larger file (10KB)."""
    test_file = Path(temp_dir) / "large.bin"
    test_data = b"L" * 10240
    test_file.write_bytes(test_data)
    
    chunks = chunker.split_file(str(test_file))
    
    assert len(chunks) == 10
    
    for i in range(9):
        assert chunks[i].size == 1024
    assert chunks[9].size == 1024
    
    reassembled = chunker.reassemble_to_bytes(chunks)
    assert reassembled == test_data
