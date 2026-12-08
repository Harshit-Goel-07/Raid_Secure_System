"""Input validation, filename sanitization, and path traversal protection."""

import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Optional, Set

from storage.exceptions import StorageError


class SecurityValidationError(StorageError):
    """Raised when input fails security validation (e.g., path traversal, blocked file type)."""


BLOCKED_EXTENSIONS: Set[str] = {
    ".exe",
    ".dll",
    ".bat",
    ".cmd",
    ".ps1",
    ".vbs",
    ".js",
    ".msi",
    ".scr",
    ".sh",
    ".com",
    ".pif",
}

SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

SUSPICIOUS_MAGIC_PREFIXES = (
    (b"MZ", "PE/DOS executable"),
    (b"\x7fELF", "ELF executable"),
    (b"\xca\xfe\xba\xbe", "Mach-O universal binary"),
    (b"#!", "Script shebang"),
)


def inspect_content_magic(prefix: bytes) -> Optional[str]:
    """Return a reason string if content starts with a disallowed executable/script signature."""
    for magic, label in SUSPICIOUS_MAGIC_PREFIXES:
        if prefix.startswith(magic):
            return f"Disallowed executable/script format detected ({label})"
    return None


def sanitize_filename(filename: str) -> str:
    """
    Validate and sanitize a user-supplied filename to prevent path traversal.

    Rejects empty strings, null bytes, directory traversal ('..'), and
    path separators.
    """
    if not filename or not isinstance(filename, str):
        raise SecurityValidationError("Filename must be a non-empty string.")
    if "\x00" in filename:
        raise SecurityValidationError("Filename contains null byte.")
    if ".." in filename or "/" in filename or "\\" in filename or ":" in filename:
        raise SecurityValidationError(f"Unsafe path characters in filename: {filename!r}")

    name = PureWindowsPath(PurePosixPath(filename).name).name.strip()
    if not name or name in {".", ".."}:
        raise SecurityValidationError("Invalid filename.")

    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if not SAFE_FILENAME_RE.match(cleaned):
        raise SecurityValidationError(f"Filename failed validation: {filename!r}")
    return cleaned


def safe_resolve_within(base_dir: Path, target: str) -> Path:
    """
    Resolve a relative path inside base_dir and guarantee it cannot escape base_dir.
    """
    if "\x00" in target:
        raise SecurityValidationError("Path contains null byte.")
    base_resolved = Path(base_dir).resolve()
    candidate = (base_resolved / target).resolve()
    if not candidate.is_relative_to(base_resolved):
        raise SecurityValidationError(
            f"Path traversal detected: {target!r} escapes {base_resolved}"
        )
    return candidate


def validate_upload(
    filename: str,
    size_bytes: int,
    max_size_bytes: int = 100 * 1024 * 1024,
    blocked_extensions: Optional[Set[str]] = None,
) -> str:
    """Validate uploaded file name, extension, and size."""
    safe_name = sanitize_filename(filename)
    if size_bytes < 0 or size_bytes > max_size_bytes:
        raise SecurityValidationError(
            f"File size {size_bytes} bytes exceeds limit of {max_size_bytes} bytes."
        )
    ext = Path(safe_name).suffix.lower()
    blocked = BLOCKED_EXTENSIONS if blocked_extensions is None else blocked_extensions
    if ext in blocked:
        raise SecurityValidationError(f"Blocked potentially dangerous file extension: {ext}")
    return safe_name
