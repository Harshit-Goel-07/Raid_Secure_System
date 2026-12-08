"""OS-level hardening and permission auditing for the vault."""

import os
import stat
from pathlib import Path
from typing import Any, Dict, List


CRITICAL_SUBPATHS = [
    ("metadata", True),
    ("metadata/.vault.key", False),
    ("metadata/files.json", False),
    ("audit.log", False),
    ("quarantine", True),
    ("snapshots", True),
]


def harden_vault_permissions(vault_path: Path) -> Dict[str, Any]:
    """
    Apply least-privilege OS permissions to vault directories and sensitive files.

    On POSIX: 0o700 for directories, 0o600 for sensitive files.
    On Windows: removes read-only anomalies and ensures sensitive files are private where supported.
    """
    vault_path = Path(vault_path)
    applied: List[str] = []
    errors: List[str] = []

    targets: List[tuple[Path, bool]] = [(vault_path, True)]
    for rel, is_dir in CRITICAL_SUBPATHS:
        targets.append((vault_path / rel, is_dir))

    if vault_path.exists():
        for item in vault_path.iterdir():
            if item.is_dir() and item.name.startswith("node_"):
                targets.append((item, True))

    for target, is_dir in targets:
        if not target.exists():
            continue
        try:
            if os.name != "nt":
                mode = 0o700 if is_dir else 0o600
                os.chmod(target, mode)
                applied.append(f"{target} -> {oct(mode)}")
            else:
                os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
                applied.append(f"{target} -> owner-rw")
        except OSError as exc:
            errors.append(f"{target}: {exc}")

    return {"applied": applied, "errors": errors}


def audit_vault_permissions(vault_path: Path) -> Dict[str, Any]:
    """
    Audit OS-level security posture of the vault and return a scored report.
    """
    vault_path = Path(vault_path)
    checks: List[Dict[str, Any]] = []

    def add_check(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": passed, "detail": detail})

    add_check(
        "vault_exists",
        vault_path.exists() and vault_path.is_dir(),
        f"Vault directory present at {vault_path}",
    )

    key_file = vault_path / "metadata" / ".vault.key"
    key_meta = vault_path / "metadata" / "vault_key.json"
    add_check(
        "key_material_present",
        key_file.exists() or key_meta.exists(),
        "Key or KDF salt metadata exists",
    )

    if os.name != "nt":
        for rel, is_dir in CRITICAL_SUBPATHS:
            p = vault_path / rel
            if not p.exists():
                continue
            mode = stat.S_IMODE(p.stat().st_mode)
            expected = 0o700 if is_dir else 0o600
            world_or_group = mode & 0o077
            add_check(
                f"perms_{rel}",
                world_or_group == 0,
                f"Mode is {oct(mode)} (expected <= {oct(expected)}, no group/other access)",
            )
    else:
        for rel, _ in CRITICAL_SUBPATHS:
            p = vault_path / rel
            if p.exists():
                add_check(
                    f"exists_{rel}",
                    True,
                    f"Present at {p}",
                )

    passed_count = sum(1 for c in checks if c["passed"])
    total_count = len(checks)
    score = round((passed_count / total_count) * 100, 1) if total_count else 100.0

    return {
        "score": score,
        "passed_checks": passed_count,
        "total_checks": total_count,
        "checks": checks,
    }
