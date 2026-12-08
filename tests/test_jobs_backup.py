"""Tests for persistent JobStore and authenticated backup/restore."""

import zipfile
from pathlib import Path
import pytest

from storage.jobs import JobStore
from storage.backup import BackupError, create_backup, restore_backup


def test_job_store_lifecycle_and_restart_persistence(tmp_path: Path) -> None:
    db = tmp_path / "jobs.db"
    js1 = JobStore(db)
    jid = js1.create_job("scrub")
    js1.update_progress(jid, 50.0)
    js1.complete_job(jid, {"healthy": 3, "repaired": 0})

    js2 = JobStore(db)
    job = js2.get_job(jid)
    assert job is not None
    assert job["status"] == "completed"
    assert job["progress"] == 100.0
    assert job["result"]["healthy"] == 3


def test_backup_excludes_keys_and_verifies_hmac_on_restore(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    (vault / "metadata").mkdir(parents=True)
    (vault / "node_0").mkdir(parents=True)
    (vault / "metadata" / ".vault.key").write_text("SECRET_KEY", encoding="utf-8")
    (vault / "metadata" / "files.json").write_text("{}", encoding="utf-8")
    (vault / "node_0" / "c1.chunk").write_bytes(b"encrypted-bytes")

    archive = tmp_path / "backup.zip"
    key = b"backup-hmac-key-32-bytes-long!!!"
    summary = create_backup(vault, archive, key)
    assert summary["files_backed_up"] == 2

    with zipfile.ZipFile(archive, "r") as zf:
        assert "metadata/.vault.key" not in zf.namelist()

    restored_vault = tmp_path / "restored"
    restored = restore_backup(archive, restored_vault, key)
    assert len(restored) == 2
    assert (restored_vault / "node_0" / "c1.chunk").read_bytes() == b"encrypted-bytes"

    with pytest.raises(BackupError, match="HMAC verification failed"):
        restore_backup(archive, tmp_path / "bad_restore", b"wrong-key")
