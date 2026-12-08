"""Tests for AES-256-GCM RSEC2 versioning, AAD binding, fail-closed production, and key rotation."""

from pathlib import Path
import pytest

from storage.crypto import CryptoError, CryptoManager, MAGIC_HEADER_V2


def test_rsec2_encrypt_decrypt_and_aad_binding(tmp_path: Path) -> None:
    cm = CryptoManager(tmp_path, passphrase="strong-passphrase-1")
    blob = cm.encrypt_chunk(b"secret chunk data", file_id="file-1", chunk_index=0)
    assert blob.startswith(MAGIC_HEADER_V2)
    assert cm.decrypt_chunk(blob, file_id="file-1", chunk_index=0) == b"secret chunk data"

    # Chunk substitution (wrong file_id or wrong chunk_index) must fail
    with pytest.raises(CryptoError, match="authentication failed"):
        cm.decrypt_chunk(blob, file_id="file-2", chunk_index=0)
    with pytest.raises(CryptoError, match="authentication failed"):
        cm.decrypt_chunk(blob, file_id="file-1", chunk_index=1)


def test_altered_ciphertext_and_wrong_key_rejected(tmp_path: Path) -> None:
    cm = CryptoManager(tmp_path, passphrase="strong-passphrase-1")
    blob = bytearray(cm.encrypt_chunk(b"hello vault", file_id="f1", chunk_index=0))
    blob[-1] ^= 0xFF
    with pytest.raises(CryptoError, match="authentication failed"):
        cm.decrypt_chunk(bytes(blob), file_id="f1", chunk_index=0)

    with pytest.raises(CryptoError, match="Invalid vault passphrase"):
        CryptoManager(tmp_path, passphrase="wrong-passphrase")


def test_production_fails_closed_without_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAID_ENV", "production")
    monkeypatch.delenv("RAID_VAULT_PASSPHRASE", raising=False)
    with pytest.raises(CryptoError, match="production"):
        CryptoManager(tmp_path, passphrase=None, auto_generate_key=True)


def test_key_rotation_retains_decryption_of_old_chunks(tmp_path: Path) -> None:
    cm = CryptoManager(tmp_path, passphrase="initial-passphrase")
    old_blob = cm.encrypt_chunk(b"old-data", file_id="f1", chunk_index=0)

    new_key_id = cm.rotate_key("rotated-passphrase")
    assert new_key_id != ""
    new_blob = cm.encrypt_chunk(b"new-data", file_id="f1", chunk_index=1)

    assert cm.decrypt_chunk(old_blob, file_id="f1", chunk_index=0) == b"old-data"
    assert cm.decrypt_chunk(new_blob, file_id="f1", chunk_index=1) == b"new-data"
