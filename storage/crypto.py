"""Cryptographic primitives for chunk encryption (AES-256-GCM), key derivation, and metadata HMAC."""

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Optional, Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from storage.exceptions import StorageError


MAGIC_HEADER = b"RSEC1"
MAGIC_HEADER_V2 = b"RSEC2"
KEY_ID_SIZE = 8
NONCE_SIZE = 12
KEY_SIZE = 32
SALT_SIZE = 16
PBKDF2_ITERATIONS = 390_000


class CryptoError(StorageError):
    """Raised when encryption, decryption, or key verification fails."""


class CryptoManager:
    """Manages AES-256-GCM chunk encryption and HMAC-SHA256 metadata signing."""

    def __init__(
        self,
        vault_path: Path,
        passphrase: Optional[str] = None,
        auto_generate_key: bool = True,
    ):
        self.vault_path = Path(vault_path)
        self.key_meta_path = self.vault_path / "metadata" / "vault_key.json"
        self.local_key_path = self.vault_path / "metadata" / ".vault.key"
        self._master_key = self._load_or_init_master_key(
            passphrase=passphrase or os.environ.get("RAID_VAULT_PASSPHRASE"),
            auto_generate_key=auto_generate_key,
        )
        self.key_id = self._compute_key_id(self._master_key)
        self._enc_key, self._hmac_key, self._audit_key = self._derive_subkeys(self._master_key)
        self._aesgcm = AESGCM(self._enc_key)
        self._keyring: dict[str, bytes] = {self.key_id: self._enc_key}

    @staticmethod
    def _compute_key_id(master_key: bytes) -> str:
        return hashlib.sha256(master_key).hexdigest()[:KEY_ID_SIZE]

    @staticmethod
    def _derive_from_passphrase(passphrase: str, salt: bytes) -> bytes:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=KEY_SIZE,
            salt=salt,
            iterations=PBKDF2_ITERATIONS,
        )
        return kdf.derive(passphrase.encode("utf-8"))

    @staticmethod
    def _derive_subkeys(master_key: bytes) -> Tuple[bytes, bytes, bytes]:
        enc_hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=KEY_SIZE,
            salt=None,
            info=b"raid-secure-chunk-aes256gcm-v1",
        )
        hmac_hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=KEY_SIZE,
            salt=None,
            info=b"raid-secure-metadata-hmac-v1",
        )
        audit_hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=KEY_SIZE,
            salt=None,
            info=b"raid-secure-audit-hmac-v1",
        )
        return enc_hkdf.derive(master_key), hmac_hkdf.derive(master_key), audit_hkdf.derive(master_key)

    def _load_or_init_master_key(
        self,
        passphrase: Optional[str],
        auto_generate_key: bool,
    ) -> bytes:
        self.key_meta_path.parent.mkdir(parents=True, exist_ok=True)

        if passphrase:
            if self.key_meta_path.exists():
                meta = json.loads(self.key_meta_path.read_text(encoding="utf-8"))
                salt = base64.b64decode(meta["salt"])
                master_key = self._derive_from_passphrase(passphrase, salt)
                expected_check = meta.get("key_check")
                actual_check = hmac.new(
                    master_key, b"vault-key-check", hashlib.sha256
                ).hexdigest()
                if expected_check and not hmac.compare_digest(expected_check, actual_check):
                    raise CryptoError("Invalid vault passphrase.")
                return master_key

            salt = os.urandom(SALT_SIZE)
            master_key = self._derive_from_passphrase(passphrase, salt)
            key_check = hmac.new(
                master_key, b"vault-key-check", hashlib.sha256
            ).hexdigest()
            self.key_meta_path.write_text(
                json.dumps(
                    {
                        "kdf": "PBKDF2-HMAC-SHA256",
                        "iterations": PBKDF2_ITERATIONS,
                        "salt": base64.b64encode(salt).decode("ascii"),
                        "key_check": key_check,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            return master_key

        if self.local_key_path.exists():
            raw = base64.b64decode(self.local_key_path.read_text(encoding="utf-8").strip())
            if len(raw) != KEY_SIZE:
                raise CryptoError("Corrupted local vault key.")
            return raw

        if not auto_generate_key or os.environ.get("RAID_ENV", "development").lower() == "production":
            raise CryptoError(
                "Vault key/passphrase required in production (set RAID_VAULT_PASSPHRASE or pass passphrase)."
            )

        master_key = os.urandom(KEY_SIZE)
        self.local_key_path.write_text(
            base64.b64encode(master_key).decode("ascii"),
            encoding="utf-8",
        )
        try:
            os.chmod(self.local_key_path, 0o600)
        except OSError:
            pass
        return master_key

    def rotate_key(self, new_passphrase: str) -> str:
        """Rotate to a new master key while retaining prior key_id in memory for decryption."""
        salt = os.urandom(SALT_SIZE)
        new_master = self._derive_from_passphrase(new_passphrase, salt)
        new_key_id = self._compute_key_id(new_master)
        new_enc, new_hmac, new_audit = self._derive_subkeys(new_master)
        self._master_key = new_master
        self.key_id = new_key_id
        self._enc_key = new_enc
        self._hmac_key = new_hmac
        self._audit_key = new_audit
        self._aesgcm = AESGCM(self._enc_key)
        self._keyring[new_key_id] = new_enc
        return new_key_id

    def encrypt_chunk(self, plaintext: bytes, file_id: str, chunk_index: int) -> bytes:
        """Encrypt chunk bytes with AES-256-GCM (RSEC2) bound to key_id, file_id, and chunk_index."""
        nonce = os.urandom(NONCE_SIZE)
        aad = f"RSEC2|{self.key_id}|{file_id}|{chunk_index}".encode("utf-8")
        ciphertext = self._aesgcm.encrypt(nonce, plaintext, aad)
        return MAGIC_HEADER_V2 + self.key_id.encode("ascii") + nonce + ciphertext

    def decrypt_chunk(self, blob: bytes, file_id: str, chunk_index: int) -> bytes:
        """Decrypt and authenticate AES-256-GCM chunk bytes (RSEC2 or legacy RSEC1)."""
        if blob.startswith(MAGIC_HEADER_V2):
            header_len = len(MAGIC_HEADER_V2) + KEY_ID_SIZE
            min_len = header_len + NONCE_SIZE + 16
            if len(blob) < min_len:
                raise CryptoError("Encrypted chunk is truncated.")
            key_id = blob[len(MAGIC_HEADER_V2) : header_len].decode("ascii", errors="replace")
            nonce = blob[header_len : header_len + NONCE_SIZE]
            ciphertext = blob[header_len + NONCE_SIZE :]
            enc_key = self._keyring.get(key_id)
            if enc_key is None:
                raise CryptoError(f"Unknown key_id {key_id} for {file_id}[{chunk_index}].")
            aad = f"RSEC2|{key_id}|{file_id}|{chunk_index}".encode("utf-8")
            try:
                return AESGCM(enc_key).decrypt(nonce, ciphertext, aad)
            except InvalidTag as exc:
                raise CryptoError(
                    f"Chunk authentication failed for {file_id}[{chunk_index}]: tampered data or wrong key."
                ) from exc

        if not blob.startswith(MAGIC_HEADER):
            raise CryptoError("Chunk missing RSEC1/RSEC2 encryption header (unencrypted or corrupted).")
        min_len = len(MAGIC_HEADER) + NONCE_SIZE + 16
        if len(blob) < min_len:
            raise CryptoError("Encrypted chunk is truncated.")
        nonce = blob[len(MAGIC_HEADER) : len(MAGIC_HEADER) + NONCE_SIZE]
        ciphertext = blob[len(MAGIC_HEADER) + NONCE_SIZE :]
        aad = f"{file_id}|{chunk_index}".encode("utf-8")
        try:
            return self._aesgcm.decrypt(nonce, ciphertext, aad)
        except InvalidTag as exc:
            raise CryptoError(
                f"Chunk authentication failed for {file_id}[{chunk_index}]: tampered data or wrong key."
            ) from exc

    def sign_data(self, data: bytes) -> str:
        """Compute HMAC-SHA256 hex digest for metadata integrity."""
        return hmac.new(self._hmac_key, data, hashlib.sha256).hexdigest()

    def verify_signature(self, data: bytes, signature_hex: str) -> bool:
        """Constant-time verification of HMAC-SHA256 signature."""
        expected = self.sign_data(data)
        return hmac.compare_digest(expected, signature_hex)
