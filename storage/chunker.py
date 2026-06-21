"""File chunking and reassembly for the storage system."""

from pathlib import Path
from typing import List, BinaryIO
import io


class Chunk:
    """Represents a single chunk of data."""
    
    def __init__(self, data: bytes, index: int, total_chunks: int):
        """
        Initialize a chunk.
        
        Args:
            data: The chunk data as bytes.
            index: The index of this chunk (0-based).
            total_chunks: Total number of chunks in the file.
        """
        self.data = data
        self.index = index
        self.total_chunks = total_chunks
        self.size = len(data)
    
    def __repr__(self) -> str:
        return f"Chunk(index={self.index}, size={self.size}, total={self.total_chunks})"


class Chunker:
    """Handles splitting files into chunks and reassembling them."""
    
    def __init__(self, chunk_size: int = 1048576):
        """
        Initialize the chunker.
        
        Args:
            chunk_size: Size of each chunk in bytes (default: 1MB).
        """
        if chunk_size < 1024:
            raise ValueError("Chunk size must be at least 1024 bytes (1KB)")
        
        self.chunk_size = chunk_size
    
    def split_file(self, file_path: str) -> List[Chunk]:
        """
        Split a file into chunks.
        
        Args:
            file_path: Path to the file to split.
            
        Returns:
            List of Chunk objects.
            
        Raises:
            FileNotFoundError: If the file doesn't exist.
            IOError: If there's an error reading the file.
        """
        path = Path(file_path)
        
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        if not path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")
        
        file_size = path.stat().st_size
        
        if file_size == 0:
            return [Chunk(b"", 0, 1)]
        
        total_chunks = (file_size + self.chunk_size - 1) // self.chunk_size
        chunks = []
        
        with open(path, 'rb') as f:
            for i in range(total_chunks):
                data = f.read(self.chunk_size)
                chunk = Chunk(data, i, total_chunks)
                chunks.append(chunk)
        
        return chunks
    
    def split_bytes(self, data: bytes) -> List[Chunk]:
        """
        Split bytes data into chunks.
        
        Args:
            data: Bytes data to split.
            
        Returns:
            List of Chunk objects.
        """
        if len(data) == 0:
            return [Chunk(b"", 0, 1)]
        
        total_chunks = (len(data) + self.chunk_size - 1) // self.chunk_size
        chunks = []
        
        for i in range(total_chunks):
            start = i * self.chunk_size
            end = min(start + self.chunk_size, len(data))
            chunk_data = data[start:end]
            chunk = Chunk(chunk_data, i, total_chunks)
            chunks.append(chunk)
        
        return chunks
    
    def reassemble_to_file(self, chunks: List[Chunk], output_path: str) -> None:
        """
        Reassemble chunks into a file.
        
        Args:
            chunks: List of Chunk objects to reassemble.
            output_path: Path where the reassembled file will be written.
            
        Raises:
            ValueError: If chunks are invalid or incomplete.
            IOError: If there's an error writing the file.
        """
        if not chunks:
            raise ValueError("No chunks provided for reassembly")
        
        sorted_chunks = sorted(chunks, key=lambda c: c.index)
        
        expected_total = sorted_chunks[0].total_chunks
        if len(sorted_chunks) != expected_total:
            raise ValueError(
                f"Incomplete chunk set: expected {expected_total}, got {len(sorted_chunks)}"
            )
        
        for i, chunk in enumerate(sorted_chunks):
            if chunk.index != i:
                raise ValueError(f"Missing chunk at index {i}")
            if chunk.total_chunks != expected_total:
                raise ValueError(f"Chunk {i} has inconsistent total_chunks value")
        
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output, 'wb') as f:
            for chunk in sorted_chunks:
                f.write(chunk.data)
    
    def reassemble_to_bytes(self, chunks: List[Chunk]) -> bytes:
        """
        Reassemble chunks into bytes.
        
        Args:
            chunks: List of Chunk objects to reassemble.
            
        Returns:
            Reassembled data as bytes.
            
        Raises:
            ValueError: If chunks are invalid or incomplete.
        """
        if not chunks:
            raise ValueError("No chunks provided for reassembly")
        
        sorted_chunks = sorted(chunks, key=lambda c: c.index)
        
        expected_total = sorted_chunks[0].total_chunks
        if len(sorted_chunks) != expected_total:
            raise ValueError(
                f"Incomplete chunk set: expected {expected_total}, got {len(sorted_chunks)}"
            )
        
        for i, chunk in enumerate(sorted_chunks):
            if chunk.index != i:
                raise ValueError(f"Missing chunk at index {i}")
            if chunk.total_chunks != expected_total:
                raise ValueError(f"Chunk {i} has inconsistent total_chunks value")
        
        buffer = io.BytesIO()
        for chunk in sorted_chunks:
            buffer.write(chunk.data)
        
        return buffer.getvalue()
    
    def get_chunk_count(self, file_size: int) -> int:
        """
        Calculate the number of chunks for a given file size.
        
        Args:
            file_size: Size of the file in bytes.
            
        Returns:
            Number of chunks needed.
        """
        if file_size == 0:
            return 1
        return (file_size + self.chunk_size - 1) // self.chunk_size
    
    def save_chunk(self, chunk: Chunk, output_path: str) -> None:
        """
        Save a single chunk to disk.
        
        Args:
            chunk: Chunk object to save.
            output_path: Path where the chunk will be saved.
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(path, 'wb') as f:
            f.write(chunk.data)
    
    def load_chunk(self, chunk_path: str, index: int, total_chunks: int) -> Chunk:
        """
        Load a single chunk from disk.
        
        Args:
            chunk_path: Path to the chunk file.
            index: Index of this chunk.
            total_chunks: Total number of chunks.
            
        Returns:
            Chunk object.
            
        Raises:
            FileNotFoundError: If the chunk file doesn't exist.
        """
        path = Path(chunk_path)
        
        if not path.exists():
            raise FileNotFoundError(f"Chunk file not found: {chunk_path}")
        
        with open(path, 'rb') as f:
            data = f.read()
        
        return Chunk(data, index, total_chunks)
