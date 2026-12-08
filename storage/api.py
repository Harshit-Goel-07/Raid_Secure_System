"""FastAPI server for the storage vault with RBAC, rate limiting, and audit logging."""

from collections import defaultdict, deque
from pathlib import Path
import os
import tempfile
import time
from typing import Callable, Deque, Dict, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.background import BackgroundTask

from storage.audit_log import AuditLogger
from storage.auth import AuthError, AuthManager, UserPrincipal
from storage.config import Config
from storage.exceptions import FileNotFoundError as StorageFileNotFoundError
from storage.healer import Healer
from storage.os_hardening import audit_vault_permissions
from storage.security_utils import SecurityValidationError, validate_upload
from storage.storage_manager import StorageManager
from storage.verifier import Verifier


bearer_scheme = HTTPBearer(auto_error=False)


class RegisterRequest(BaseModel):
    username: str
    password: str
    role: str = "operator"


class LoginRequest(BaseModel):
    username: str
    password: str


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding-window rate limiter."""

    def __init__(self, general_limit: int = 120, auth_limit: int = 10, window_seconds: int = 60):
        self.general_limit = general_limit
        self.auth_limit = auth_limit
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, key: str, is_auth: bool = False) -> bool:
        now = time.time()
        limit = self.auth_limit if is_auth else self.general_limit
        bucket = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def create_app(config: Config, passphrase: Optional[str] = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    is_prod = os.environ.get("RAID_ENV", "development").lower() == "production"
    app = FastAPI(
        title="RAID SecureVault API",
        version="2.0.0",
        description="Encrypted, self-healing distributed vault with RBAC, IDOR protection, and tamper-evident audit logging.",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    vault_path = Path(config.vault.path)
    storage_manager = StorageManager(config, passphrase=passphrase)
    verifier = Verifier(config, passphrase=passphrase)
    healer = Healer(config, passphrase=passphrase)
    audit_logger = AuditLogger(Path(config.logging.audit_log_path))
    auth_manager = AuthManager(
        db_path=vault_path / "metadata" / "users.db",
        token_ttl_minutes=config.security.token_ttl_minutes,
    )
    rate_limiter = SlidingWindowRateLimiter(
        general_limit=config.security.rate_limit_per_minute,
        auth_limit=config.security.auth_rate_limit_per_minute,
    )

    @app.middleware("http")
    async def security_middleware(request: Request, call_next: Callable) -> Response:
        client_ip = request.client.host if request.client else "unknown"
        is_auth_route = request.url.path.startswith("/auth/")
        rate_key = f"{client_ip}:{'auth' if is_auth_route else 'api'}"
        if not rate_limiter.allow(rate_key, is_auth=is_auth_route):
            return Response(
                content='{"detail":"Rate limit exceeded"}',
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                media_type="application/json",
            )

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'"
        )
        return response

    def get_current_user(
        creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    ) -> UserPrincipal:
        if not creds or creds.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )
        try:
            return auth_manager.verify_token(creds.credentials)
        except AuthError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
            ) from exc

    def require_roles(*allowed_roles: str):
        def _checker(user: UserPrincipal = Depends(get_current_user)) -> UserPrincipal:
            if user.role not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role '{user.role}' is not permitted for this operation",
                )
            return user

        return _checker

    frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    assets_dir = frontend_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/", response_class=HTMLResponse)
    def dashboard() -> Response:
        index_file = frontend_dist / "index.html"
        if index_file.is_file():
            return FileResponse(path=str(index_file), media_type="text/html")
        return HTMLResponse(content="<p>Frontend not built. Run: cd frontend && npm run build</p>")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "encryption_enabled": config.security.encryption_enabled}

    @app.post("/auth/register", status_code=status.HTTP_201_CREATED)
    def register(
        req: RegisterRequest,
        creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    ) -> dict:
        # Bootstrap: allow creating the very first admin without auth; require admin thereafter.
        if auth_manager.user_count() > 0:
            if not creds:
                raise HTTPException(status_code=403, detail="Admin authentication required")
            try:
                caller = auth_manager.verify_token(creds.credentials)
            except AuthError as exc:
                raise HTTPException(status_code=401, detail=str(exc)) from exc
            if caller.role != "admin":
                raise HTTPException(status_code=403, detail="Only admins can register users")
            actor = caller.username
        else:
            if req.role != "admin":
                raise HTTPException(
                    status_code=400, detail="First registered user must have role 'admin'"
                )
            actor = "bootstrap"

        try:
            auth_manager.create_user(req.username, req.password, req.role)
        except AuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        audit_logger.log_event(
            action="USER_REGISTER",
            actor=actor,
            target=req.username,
            status="success",
            details={"role": req.role},
        )
        return {"username": req.username, "role": req.role, "status": "created"}

    @app.post("/auth/login")
    def login(req: LoginRequest) -> dict:
        try:
            principal = auth_manager.authenticate(req.username, req.password)
        except AuthError as exc:
            audit_logger.log_event(
                action="AUTH_LOGIN",
                actor=req.username,
                target="api",
                status="failed",
                details={"reason": str(exc)},
            )
            raise HTTPException(status_code=401, detail="Invalid credentials") from exc

        token = auth_manager.issue_token(principal)
        audit_logger.log_event(
            action="AUTH_LOGIN",
            actor=principal.username,
            target="api",
            status="success",
            details={"role": principal.role},
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "username": principal.username,
            "role": principal.role,
        }

    @app.post("/auth/logout")
    def logout(user: UserPrincipal = Depends(get_current_user)) -> dict:
        auth_manager.revoke_token(user.jti)
        audit_logger.log_event(action="AUTH_LOGOUT", actor=user.username, target="api")
        return {"status": "logged_out"}

    @app.post("/files/upload", status_code=status.HTTP_201_CREATED)
    async def upload_file(
        file: UploadFile = File(...),
        user: UserPrincipal = Depends(require_roles("admin", "operator")),
    ) -> dict:
        max_bytes = config.security.max_upload_size_mb * 1024 * 1024
        raw_name = file.filename or ""
        try:
            safe_name = validate_upload(raw_name, 0, max_size_bytes=max_bytes)
        except SecurityValidationError as exc:
            audit_logger.log_event(
                action="UPLOAD_REJECTED",
                actor=user.username,
                target=raw_name or "unknown",
                status="blocked",
                details={"reason": str(exc)},
            )
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        from storage.security_utils import WINDOWS_RESERVED_NAMES, inspect_content_magic
        stem = Path(safe_name).stem.upper()
        if stem in WINDOWS_RESERVED_NAMES:
            raise HTTPException(status_code=400, detail=f"Reserved filename not allowed: {safe_name}")

        chunks_buf = bytearray()
        total_bytes = 0
        while True:
            piece = await file.read(65536)
            if not piece:
                break
            total_bytes += len(piece)
            if total_bytes > max_bytes:
                audit_logger.log_event(
                    action="UPLOAD_REJECTED",
                    actor=user.username,
                    target=safe_name,
                    status="blocked",
                    details={"reason": "Payload exceeds max_upload_size_mb"},
                )
                raise HTTPException(status_code=413, detail="File exceeds maximum allowed upload size")
            chunks_buf.extend(piece)

        magic_issue = inspect_content_magic(bytes(chunks_buf[:16]))
        if magic_issue:
            audit_logger.log_event(
                action="UPLOAD_QUARANTINED",
                actor=user.username,
                target=safe_name,
                status="blocked",
                details={"reason": magic_issue},
            )
            raise HTTPException(status_code=400, detail=magic_issue)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir) / safe_name
            tmp_path.write_bytes(bytes(chunks_buf))
            file_id = storage_manager.store_file(str(tmp_path), owner=user.username)

        return {"file_id": file_id, "filename": safe_name, "owner": user.username}

    @app.get("/files")
    def list_files(user: UserPrincipal = Depends(get_current_user)) -> dict:
        owner_filter = None if user.role == "admin" else user.username
        files = storage_manager.list_files(owner=owner_filter)
        return {"files": files, "count": len(files)}

    @app.get("/files/{file_id}/download")
    def download_file(
        file_id: str,
        user: UserPrincipal = Depends(get_current_user),
    ):
        try:
            info = storage_manager.get_file_info(file_id)
        except StorageFileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="File not found") from exc

        # IDOR protection: only owner or admin may download
        if user.role != "admin" and info["owner"] != user.username:
            audit_logger.log_event(
                action="IDOR_BLOCKED",
                actor=user.username,
                target=file_id,
                status="blocked",
                details={"owner": info["owner"]},
            )
            raise HTTPException(status_code=403, detail="Access denied to this file")

        import shutil
        tmp_dir = Path(tempfile.mkdtemp())
        out_path = tmp_dir / info["filename"]
        try:
            storage_manager.get_file(file_id, str(out_path), actor=user.username)
        except Exception:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise
        return FileResponse(
            path=str(out_path),
            filename=info["filename"],
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{info["filename"]}"',
                "X-Content-Type-Options": "nosniff",
            },
            background=BackgroundTask(shutil.rmtree, tmp_dir, ignore_errors=True),
        )

    @app.delete("/files/{file_id}")
    def delete_file(
        file_id: str,
        user: UserPrincipal = Depends(require_roles("admin", "operator")),
    ) -> dict:
        try:
            info = storage_manager.get_file_info(file_id)
        except StorageFileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="File not found") from exc

        if user.role != "admin" and info["owner"] != user.username:
            raise HTTPException(status_code=403, detail="Access denied to delete this file")

        storage_manager.delete_file(file_id, delete_chunks=True, actor=user.username)
        return {"status": "deleted", "file_id": file_id}

    @app.get("/vault/status")
    def vault_status(user: UserPrincipal = Depends(get_current_user)) -> dict:
        return storage_manager.get_vault_stats()

    @app.post("/vault/verify")
    def verify_vault(
        user: UserPrincipal = Depends(require_roles("admin", "operator")),
    ) -> dict:
        health = verifier.get_vault_health()
        return {
            "total_files": health.total_files,
            "healthy_files": health.healthy_files,
            "degraded_files": health.degraded_files,
            "unrecoverable_files": health.unrecoverable_files,
            "health_percentage": health.get_overall_health_percentage(),
        }

    from storage.jobs import JobStore
    job_store = JobStore(vault_path / "metadata" / "jobs.db")

    @app.post("/vault/repair")
    def repair_vault(
        dry_run: bool = False,
        user: UserPrincipal = Depends(require_roles("admin")),
    ) -> dict:
        jid = job_store.create_job("repair_dry_run" if dry_run else "repair")
        try:
            report = healer.repair_all_files(dry_run=dry_run, actor=user.username)
            summary = healer.get_repair_summary(report)
            job_store.complete_job(jid, summary)
            return {"job_id": jid, **summary}
        except Exception as exc:
            job_store.fail_job(jid, str(exc))
            raise

    @app.get("/vault/nodes")
    def list_nodes(user: UserPrincipal = Depends(get_current_user)) -> dict:
        nodes = []
        for node_id in storage_manager.node_manager.get_all_nodes():
            node_dir = vault_path / node_id
            exists = node_dir.is_dir()
            chunk_files = list(node_dir.glob("*.chunk")) if exists else []
            bytes_used = sum(f.stat().st_size for f in chunk_files)
            nodes.append({
                "node_id": node_id,
                "healthy": exists,
                "chunk_count": len(chunk_files),
                "bytes_used": bytes_used,
            })
        return {"nodes": nodes}

    @app.get("/vault/jobs")
    def list_jobs(user: UserPrincipal = Depends(get_current_user)) -> dict:
        return {"jobs": job_store.list_jobs(limit=30)}

    @app.post("/vault/backup")
    def create_vault_backup(user: UserPrincipal = Depends(require_roles("admin"))) -> dict:
        from storage.backup import create_backup
        if storage_manager.crypto is None:
            raise HTTPException(status_code=400, detail="Encryption must be enabled for HMAC backups")
        jid = job_store.create_job("backup")
        try:
            out_zip = vault_path / "snapshots" / f"backup_{int(time.time())}.zip"
            res = create_backup(vault_path, out_zip, storage_manager.crypto._hmac_key)
            job_store.complete_job(jid, res)
            audit_logger.log_event(action="BACKUP_CREATE", actor=user.username, target=out_zip.name)
            return {"job_id": jid, **res}
        except Exception as exc:
            job_store.fail_job(jid, str(exc))
            raise

    @app.get("/vault/audit/logs")
    def get_audit_logs(limit: int = 50, user: UserPrincipal = Depends(require_roles("admin"))) -> dict:
        return {"events": audit_logger.read_events(limit=limit)}

    @app.get("/auth/users")
    def list_users(user: UserPrincipal = Depends(require_roles("admin"))) -> dict:
        return {"users": auth_manager.list_users()}

    @app.post("/auth/users/{username}/disabled")
    def set_user_disabled(
        username: str,
        disabled: bool,
        user: UserPrincipal = Depends(require_roles("admin")),
    ) -> dict:
        if username == user.username and disabled:
            raise HTTPException(status_code=400, detail="Cannot disable your own active admin account")
        try:
            auth_manager.set_user_disabled(username, disabled)
        except AuthError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        audit_logger.log_event(
            action="USER_STATUS_CHANGE",
            actor=user.username,
            target=username,
            details={"disabled": disabled},
        )
        return {"username": username, "disabled": disabled}

    @app.get("/vault/audit/verify")
    def verify_audit_chain(user: UserPrincipal = Depends(require_roles("admin"))) -> dict:
        res = audit_logger.verify_chain()
        return {
            "valid": res.valid,
            "total_entries": res.total_entries,
            "broken_at_seq": res.broken_at_seq,
            "error": res.error,
        }

    @app.get("/vault/os-audit")
    def os_audit(user: UserPrincipal = Depends(require_roles("admin"))) -> dict:
        return audit_vault_permissions(vault_path)

    return app


def create_app_from_env() -> FastAPI:
    """Zero-argument FastAPI factory for Uvicorn/Docker (--factory)."""
    from storage.config import load_config
    from storage.crypto import CryptoManager
    from storage.node_manager import NodeManager
    from storage.metadata_store import MetadataStore

    cfg_path = os.environ.get("RAID_CONFIG_PATH", "config.yaml")
    if Path(cfg_path).exists():
        cfg = load_config(cfg_path)
    else:
        cfg = Config()

    vault_override = os.environ.get("RAID_VAULT_PATH")
    if vault_override:
        cfg.vault.path = vault_override
        cfg.logging.audit_log_path = str(Path(vault_override) / "audit.log")

    passphrase = os.environ.get("RAID_VAULT_PASSPHRASE")
    NodeManager(cfg).initialize_vault()
    crypto = CryptoManager(Path(cfg.vault.path), passphrase=passphrase) if cfg.security.encryption_enabled else None
    MetadataStore(cfg, crypto=crypto).initialize()
    return create_app(cfg, passphrase=passphrase)
