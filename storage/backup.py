"""Authenticated vault backup and safe zip-slip-free restore (excludes production key material)."""

import hashlib
import hmac
import json
import zipfile
from pathlib import Path
from typing import Dict, List

from storage.exceptions import StorageError


EXCLUDED_KEY_FILES = {".vault.key", ".jwt.secret", "vault_key.json"}


class BackupError(StorageError):
    """Raised when backup creation or restore validation fails."""


def create_backup(vault_path: Path, output_zip: Path, hmac_key: bytes) -> Dict[str, object]:
    """Create a zip backup of vault data & metadata (excluding key material) with an HMAC manifest."""
    vault_path = Path(vault_path).resolve()
    output_zip = Path(output_zip)
    output_zip.parent.mkdir(parents=True, exist_ok=True)

    file_hashes: Dict[str, str] = {}
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(vault_path.rglob("*")):
            if not item.is_file():
                continue
            if item.name in EXCLUDED_KEY_FILES:
                continue
            rel = item.relative_to(vault_path).as_posix()
            data = item.read_bytes()
            file_hashes[rel] = hashlib.sha256(data).hexdigest()
            zf.writestr(rel, data)

        manifest_bytes = json.dumps(file_hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
        sig = hmac.new(hmac_key, manifest_bytes, hashlib.sha256).hexdigest()
        manifest = {"files": file_hashes, "hmac": sig}
        zf.writestr("BACKUP_MANIFEST.json", json.dumps(manifest, indent=2))

    return {"archive": str(output_zip), "files_backed_up": len(file_hashes), "hmac": sig}


def restore_backup(archive_zip: Path, target_vault: Path, hmac_key: bytes) -> List[str]:
    """Verify HMAC manifest and safely extract backup without zip-slip path traversal."""
    target_vault = Path(target_vault).resolve()
    target_vault.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(archive_zip, "r") as zf:
        if "BACKUP_MANIFEST.json" not in zf.namelist():
            raise BackupError("Backup archive missing BACKUP_MANIFEST.json")

        manifest = json.loads(zf.read("BACKUP_MANIFEST.json").decode("utf-8"))
        files_map: Dict[str, str] = manifest.get("files", {})
        sig = manifest.get("hmac", "")
        manifest_bytes = json.dumps(files_map, sort_keys=True, separators=(",", ":")).encode("utf-8")
        expected_sig = hmac.new(hmac_key, manifest_bytes, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_sig, sig):
            raise BackupError("Backup manifest HMAC verification failed")

        restored: List[str] = []
        for member in zf.namelist():
            if member == "BACKUP_MANIFEST.json" or member.endswith("/"):
                continue
            dest = (target_vault / member).resolve()
            if not str(dest).startswith(str(target_vault)):
                raise BackupError(f"Zip-slip path traversal blocked: {member}")
            data = zf.read(member)
            if member not in files_map or hashlib.sha256(data).hexdigest() != files_map[member]:
                raise BackupError(f"Backup file integrity mismatch: {member}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            restored.append(member)

    return restored
