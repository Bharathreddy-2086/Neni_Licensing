"""FastAPI application for the OMES estate review console — pure JSON API, no HTML serving."""
from __future__ import annotations

import csv
import asyncio
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import uuid
from contextlib import asynccontextmanager
from threading import Thread
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel, ConfigDict, Field

APP_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("OMES_DATA_DIR", APP_DIR / "output")).expanduser().resolve()
INVENTORY = DATA_DIR / "inventory.json"
REPORT = DATA_DIR / "report.html"
CATALOG = DATA_DIR / "inventory.db"
UPLOADS_DIR = DATA_DIR / "databases"
FRONTEND_DIST = Path(os.environ.get("OMES_FRONTEND_DIST", APP_DIR / "frontend" / "dist")).resolve()
ALLOWED_DECISIONS = {"Pending", "Retire", "Move data", "Rebuild", "Replace", "Human review", "Manual review"}

_DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
logger = logging.getLogger("omes.api")
_UPLOAD_LOCK = asyncio.Lock()


class LoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=False)

    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1024)


class OIDCSetupRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    discovery_url: str = Field(min_length=1, max_length=2048)
    client_id: str = Field(min_length=1, max_length=512)
    client_secret: str = Field(min_length=8, max_length=2048)
    callback_url: str = Field(min_length=1, max_length=2048)
    group_claim: str = Field(default="groups", min_length=1, max_length=128)
    admin_groups: str = Field(default="", max_length=2048)
    operator_groups: str = Field(default="", max_length=2048)
    viewer_groups: str = Field(default="", max_length=2048)

    def as_settings(self) -> dict[str, str]:
        return {
            "OMES_OIDC_DISCOVERY_URL": self.discovery_url,
            "OMES_OIDC_CLIENT_ID": self.client_id,
            "OMES_OIDC_CLIENT_SECRET": self.client_secret,
            "OMES_OIDC_REDIRECT_URI": self.callback_url,
            "OMES_OIDC_GROUP_CLAIM": self.group_claim,
            "OMES_OIDC_ADMIN_GROUPS": self.admin_groups,
            "OMES_OIDC_OPERATOR_GROUPS": self.operator_groups,
            "OMES_OIDC_VIEWER_GROUPS": self.viewer_groups,
        }


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from auth import get_auth_service
    from discovery.jetdb_setup import ensure_jetdb

    get_auth_service()
    try:
        jetdb_path = ensure_jetdb(DATA_DIR / "tools" / "jetdb")
    except Exception as exc:
        raise RuntimeError(
            "OMES requires the jetdb CLI for VBA extraction. Automatic installation "
            "from the pinned upstream release failed; check outbound HTTPS access and "
            "write permission for OMES_DATA_DIR, or install jetdb-cli 0.4.0 and set JETDB."
        ) from exc
    os.environ["JETDB"] = str(jetdb_path)
    logger.info("Using jetdb CLI at %s", jetdb_path)
    _start_configured_discovery()
    yield


app = FastAPI(title="OMES Access Estate API", version="3.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("OMES_CORS_ORIGINS", _DEFAULT_ORIGINS).split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type"],
)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ.get("OMES_SESSION_SECRET", "local-development-only-session-key"),
    session_cookie="omes_oidc_state",
    max_age=600,
    same_site="lax",
    https_only=os.environ.get("OMES_ENV", "production").lower() not in {"development", "test"},
)


@app.middleware("http")
async def require_authenticated_session(request: Request, call_next):
    from auth import AuthConfigurationError, SESSION_COOKIE, get_auth_service, is_loopback_client

    path = request.url.path
    public = (
        path == "/"
        or path in {
            "/api/health", "/api/auth/config", "/api/auth/login", "/api/auth/session",
            "/api/auth/oidc/login", "/api/auth/oidc/callback",
        }
        or path.startswith("/assets/")
        or path in {
            "/folder-picker.js", "/auth.js", "/app.js", "/app.css", "/mobile.css",
            "/favicon.ico", "/favicon.svg",
        }
    )
    if request.method == "OPTIONS" or public:
        return await call_next(request)
    try:
        service = get_auth_service()
    except AuthConfigurationError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=503)
    if service.development:
        client_address = request.client.host if request.client else None
        if not is_loopback_client(client_address) or request.headers.get("forwarded") or request.headers.get("x-forwarded-for"):
            return JSONResponse({"detail": "Development mode accepts local direct connections only"}, status_code=403)
    user = service.session_user(request.cookies.get(SESSION_COOKIE))
    if user is None:
        return JSONResponse({"detail": "Authentication required"}, status_code=401)
    role = user.get("role", "viewer")
    if path.startswith("/api/auth/oidc/") and role != "admin":
        return JSONResponse({"detail": "Administrator role required"}, status_code=403)
    if path == "/api/license" and role != "admin":
        return JSONResponse({"detail": "Administrator role required"}, status_code=403)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and path != "/api/auth/logout" \
            and role not in {"admin", "operator"}:
        return JSONResponse({"detail": "Operator role required"}, status_code=403)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        host = request.headers.get("host", "")
        if not origin or origin.split("://", 1)[-1].rstrip("/").lower() != host.lower():
            return JSONResponse({"detail": "Invalid request origin"}, status_code=403)
    request.state.authenticated_user = user
    return await call_next(request)


@app.post("/api/auth/login")
def login(credentials: LoginRequest, request: Request):
    from auth import AuthConfigurationError, SESSION_COOKIE, SESSION_SECONDS, get_auth_service, is_loopback_client

    origin = request.headers.get("origin")
    host = request.headers.get("host", "")
    if not origin or origin.split("://", 1)[-1].rstrip("/").lower() != host.lower():
        raise HTTPException(403, "Login must be submitted from this site")
    try:
        service = get_auth_service()
    except AuthConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    client_id = request.client.host if request.client else "unknown"
    if service.development and (
        not is_loopback_client(client_id)
        or request.headers.get("forwarded")
        or request.headers.get("x-forwarded-for")
    ):
        raise HTTPException(403, "Development login is restricted to local loopback clients")
    if not service.verify_login(credentials.username, credentials.password, client_id):
        raise HTTPException(401, "Invalid username or password")
    response = JSONResponse({"user": service.public_user(), "expires_in": SESSION_SECONDS})
    response.set_cookie(
        SESSION_COOKIE, service.create_session(), max_age=SESSION_SECONDS,
        httponly=True, secure=service.cookie_secure, samesite="strict", path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/auth/session")
def auth_session(request: Request):
    from auth import SESSION_COOKIE, SESSION_SECONDS, get_auth_service

    service = get_auth_service()
    user = service.session_user(request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(401, "Authentication required")
    return {"user": service.public_user(), "expires_in": SESSION_SECONDS}


@app.get("/api/auth/config")
def auth_config():
    from auth import get_auth_service

    service = get_auth_service()
    return {"development": service.development, "oidc_enabled": service.oidc_enabled}


@app.get("/api/auth/oidc/setup")
def oidc_setup_status():
    from auth import get_auth_service

    service = get_auth_service()
    environment_configured = bool(os.environ.get("OMES_OIDC_DISCOVERY_URL"))
    return {
        "enabled": service.oidc_enabled,
        "source": "environment" if environment_configured else "encrypted setup file",
        "environment_managed": environment_configured,
        "discovery_url": service.oidc_discovery_url,
        "client_id": service.oidc_client_id,
        "callback_url": service.oidc_redirect_uri,
        "group_claim": service.oidc_group_claim,
        "admin_groups": sorted(service.admin_groups),
        "operator_groups": sorted(service.operator_groups),
        "viewer_groups": sorted(service.viewer_groups),
        "client_secret_configured": bool(service.oidc_client_secret),
    }


@app.post("/api/auth/oidc/test")
async def oidc_test_provider(settings: OIDCSetupRequest):
    from auth import get_auth_service
    from auth_setup import test_provider, validate_settings

    try:
        cleaned = validate_settings(settings.as_settings(), development=get_auth_service().development)
        metadata = await test_provider(cleaned)
    except Exception as exc:
        raise HTTPException(422, f"Could not validate OIDC provider: {exc}") from exc
    return {"ok": True, "provider": metadata}


@app.post("/api/auth/oidc/settings")
async def save_oidc_settings(settings: OIDCSetupRequest):
    from auth import get_auth_service
    from auth_setup import save_settings, test_provider, validate_settings

    if os.environ.get("OMES_OIDC_DISCOVERY_URL"):
        raise HTTPException(409, "OIDC is managed by server environment variables; update those values instead of using this form")
    try:
        cleaned = validate_settings(settings.as_settings(), development=get_auth_service().development)
        metadata = await test_provider(cleaned)
        saved_path = save_settings(DATA_DIR, cleaned)
    except Exception as exc:
        raise HTTPException(422, f"OIDC settings were not saved: {exc}") from exc
    get_auth_service.cache_clear()
    logger.info("Encrypted OIDC settings saved for issuer %s", metadata.get("issuer", "unknown"))
    return {"ok": True, "issuer": metadata.get("issuer"), "settings_file": saved_path.name}


@app.get("/api/auth/oidc/login", name="oidc_login")
async def oidc_login(request: Request):
    from auth import AuthConfigurationError, get_auth_service

    service = get_auth_service()
    if not service.oidc_enabled or service.oauth is None:
        raise HTTPException(404, "Company SSO is not configured")
    try:
        redirect_uri = service.oidc_redirect_uri
        return await service.oauth.omes_oidc.authorize_redirect(request, redirect_uri)
    except AuthConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.get("/api/auth/oidc/callback", name="oidc_callback")
async def oidc_callback(request: Request):
    from auth import SESSION_COOKIE, SESSION_SECONDS, get_auth_service

    service = get_auth_service()
    if not service.oidc_enabled or service.oauth is None:
        raise HTTPException(404, "Company SSO is not configured")
    try:
        token = await service.oauth.omes_oidc.authorize_access_token(request)
        userinfo = token.get("userinfo")
        if not isinstance(userinfo, dict):
            raise ValueError("The identity provider did not return validated user claims")
        if not service.id_token_has_client_audience(userinfo):
            raise ValueError("The ID token audience does not include this OMES client")

        provider_userinfo = await service.oauth.omes_oidc.userinfo(token=token)
        if not isinstance(provider_userinfo, dict) or provider_userinfo.get("sub") != userinfo.get("sub"):
            raise ValueError("Validated ID token and UserInfo subjects do not match")
        userinfo = dict(userinfo)
        for claim in ("email", "preferred_username", service.oidc_group_claim):
            if claim in provider_userinfo:
                userinfo[claim] = provider_userinfo[claim]
        principal = service.oidc_role(userinfo)
        if principal is None:
            request.session.clear()
            raise HTTPException(403, "Your account is not in an OMES access group")
        request.session.clear()
        response = RedirectResponse(url="/", status_code=303)
        response.set_cookie(
            SESSION_COOKIE, service.create_session(principal), max_age=SESSION_SECONDS,
            httponly=True, secure=service.cookie_secure, samesite="strict", path="/",
        )
        response.headers["Cache-Control"] = "no-store"
        return response
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("OIDC sign-in failed: %s", type(exc).__name__)
        request.session.clear()
        raise HTTPException(401, "Company sign-in failed. Check identity-provider configuration and try again.") from exc


@app.post("/api/auth/logout")
def logout():
    from auth import SESSION_COOKIE

    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="strict")
    return response


def outcome(record: dict) -> str:
    return record.get("outcome") or record.get("recommendation") or record.get("final_outcome") or "Manual review"


def inventory() -> list[dict]:
    if not INVENTORY.exists():
        return []
    return json.loads(INVENTORY.read_text(encoding="utf-8"))


class Decision(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    path: str
    file_id: str | None = None
    owner_decision: str
    justification: str = Field(default="", max_length=4000)
    reviewer: str = Field(default="local-reviewer", min_length=1, max_length=200)


class DiscoveryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    estate_roots: list[str] = Field(default_factory=list, max_length=100)
    estate_root: str | None = Field(default=None, max_length=4096)
    workers: int = Field(default=4, ge=1, le=16)


def _catalog_exists() -> bool:
    return CATALOG.exists()


def _legacy_inventory() -> list[dict]:
    if not INVENTORY.exists():
        return []
    try:
        return json.loads(INVENTORY.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def _allowed_estate_roots() -> list[Path]:
    configured = os.environ.get("OMES_ALLOWED_ESTATE_ROOTS")
    values = configured.split(os.pathsep) if configured else [str(APP_DIR / "sample_estate")]
    return [Path(value).expanduser().resolve() for value in values if value.strip()]


def _create_discovery_job(estate_root: str, workers: int) -> str:
    from catalog import catalog

    max_concurrent = int(os.environ.get("OMES_MAX_CONCURRENT_SCANS", "1"))
    if not 1 <= max_concurrent <= 8:
        raise RuntimeError("OMES_MAX_CONCURRENT_SCANS must be between 1 and 8")
    conn = catalog.connect(CATALOG)
    try:
        conn.execute("BEGIN IMMEDIATE")
        running = conn.execute(
            "SELECT COUNT(*) FROM discovery_job WHERE status='running'"
        ).fetchone()[0]
        if running >= max_concurrent:
            conn.rollback()
            raise HTTPException(429, f"This OMES instance allows at most {max_concurrent} active scan(s). Try again when a scan completes.")
        return catalog.create_job(conn, estate_root, worker_count=workers)
    finally:
        conn.close()


def _upload_limits(root: Path) -> tuple[int, int, int, int, int, int]:
    max_file_bytes = int(os.environ.get("OMES_UPLOAD_MAX_FILE_BYTES", str(4 * 1024**3)))
    max_folder_bytes = int(os.environ.get("OMES_UPLOAD_MAX_FOLDER_BYTES", str(10 * 1024**3)))
    max_instance_bytes = int(os.environ.get("OMES_UPLOAD_MAX_TOTAL_BYTES", str(100 * 1024**3)))
    max_folder_files = int(os.environ.get("OMES_UPLOAD_MAX_FILES_PER_FOLDER", "100"))
    max_instance_files = int(os.environ.get("OMES_UPLOAD_MAX_FILES", "1000"))
    if min(max_file_bytes, max_folder_bytes, max_instance_bytes, max_folder_files, max_instance_files) <= 0:
        raise HTTPException(503, "OMES upload limits must be positive values")
    folder_files = [path for path in root.rglob("*") if path.is_file()] if root.exists() else []
    folder_bytes = sum(path.stat().st_size for path in folder_files)
    instance_files = [path for path in UPLOADS_DIR.rglob("*")
                      if path.is_file() and path.suffix.lower() in {".mdb", ".accdb"}]
    instance_bytes = sum(path.stat().st_size for path in instance_files)
    if len(folder_files) >= max_folder_files:
        raise HTTPException(413, f"A folder upload may contain at most {max_folder_files} database files")
    if folder_bytes >= max_folder_bytes:
        raise HTTPException(413, f"A folder upload may contain at most {max_folder_bytes} bytes")
    if len(instance_files) >= max_instance_files or instance_bytes >= max_instance_bytes:
        raise HTTPException(413, "This OMES instance has reached its aggregate uploaded database budget")
    free_bytes = shutil.disk_usage(DATA_DIR).free
    min_free = int(os.environ.get("OMES_MIN_FREE_DISK_BYTES", str(2 * 1024**3)))
    if free_bytes < min_free:
        raise HTTPException(507, "OMES storage is low on free space; ask the administrator before uploading")
    return max_file_bytes, max_folder_bytes, folder_bytes, max_instance_bytes, instance_bytes, min_free


def _run_discovery_job(job_id: str, estate_roots: list[str], workers: int) -> None:
    from catalog import catalog

    command = [
        sys.executable, str(APP_DIR / "cli" / "omes.py"), "discover", *estate_roots,
        "--catalog", str(CATALOG), "--job-id", job_id, "--workers", str(workers),
        "--output-dir", str(DATA_DIR), "--out", str(DATA_DIR / "facts.jsonl"),
        "--vba", str(DATA_DIR / "vba_exports"),
    ]
    try:
        result = subprocess.run(
            command, cwd=APP_DIR, capture_output=True, text=True, check=False,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        failure = (result.stderr or result.stdout)[-2000:] if result.returncode else None
    except OSError as exc:
        failure = str(exc)[:2000]
    if failure:
        conn = catalog.connect(CATALOG)
        try:
            catalog.update_job(
                conn, job_id, status="failed",
                error_message=failure or "Discovery command failed",
            )
        finally:
            conn.close()


def _start_configured_discovery() -> None:
    raw_roots = os.environ.get("OMES_AUTO_DISCOVER_ROOTS", "").strip()
    if not raw_roots:
        return

    from licensing import LicenseDenied, get_license_manager

    try:
        get_license_manager(CATALOG).ensure_can_scan()
    except LicenseDenied as exc:
        logger.warning("Configured startup discovery was not started: %s", exc)
        return

    requested_roots = [value.strip() for value in raw_roots.split(os.pathsep) if value.strip()]
    allowed_roots = _allowed_estate_roots()
    estate_roots = []
    for raw_root in requested_roots:
        requested = Path(raw_root).expanduser()
        if not requested.is_absolute():
            requested = APP_DIR / requested
        root = requested.resolve()
        if not root.is_dir():
            raise RuntimeError(f"Auto-discovery root is not a directory: {raw_root}")
        if not any(root == allowed or allowed in root.parents for allowed in allowed_roots):
            raise RuntimeError(f"Auto-discovery root is outside OMES_ALLOWED_ESTATE_ROOTS: {raw_root}")
        estate_roots.append(root)

    if len(set(estate_roots)) != len(estate_roots) or any(
        left in right.parents or right in left.parents
        for index, left in enumerate(estate_roots) for right in estate_roots[index + 1:]
    ):
        raise RuntimeError("Auto-discovery roots must be distinct and non-overlapping")

    workers = int(os.environ.get("OMES_AUTO_DISCOVERY_WORKERS", "2"))
    if not 1 <= workers <= 16:
        raise RuntimeError("OMES_AUTO_DISCOVERY_WORKERS must be between 1 and 16")

    try:
        job_id = _create_discovery_job("; ".join(str(root) for root in estate_roots), workers)
    except HTTPException as exc:
        logger.warning("Configured startup discovery was not started: %s", exc.detail)
        return

    thread = Thread(
        target=_run_discovery_job,
        args=(job_id, [str(root) for root in estate_roots], workers),
        name=f"omes-startup-discovery-{job_id[:8]}",
        daemon=True,
    )
    thread.start()
    app.state.startup_discovery_thread = thread


@app.get("/api/health")
def health():
    from review import repository

    s = repository.summary(CATALOG) if _catalog_exists() else {"total": len(_legacy_inventory())}
    return {"status": "ok", "catalog_exists": _catalog_exists(), "report_exists": REPORT.exists(), "count": s["total"]}


@app.get("/api/license")
def license_status():
    from licensing import LicenseDenied, get_license_manager

    try:
        return get_license_manager(CATALOG).status()
    except LicenseDenied as exc:
        raise HTTPException(402, str(exc)) from exc


@app.get("/api/license/trial")
def trial_status():
    """Return only onboarding-safe entitlement details to any signed-in role."""
    from licensing import LicenseDenied, get_license_manager

    try:
        status = get_license_manager(CATALOG).status()
    except LicenseDenied as exc:
        raise HTTPException(402, str(exc)) from exc
    if status["mode"] == "trial":
        return {key: status.get(key) for key in (
            "mode", "started", "started_at", "expires_at", "expired",
            "database_limit", "databases_used", "databases_remaining",
        )}
    return {"mode": status["mode"]}


@app.get("/api/version")
def report_version():
    if _catalog_exists():
        stat = CATALOG.stat()
        return {"version": f"{stat.st_mtime_ns}:{stat.st_size}"}
    try:
        stat = INVENTORY.stat()
    except FileNotFoundError:
        return {"version": "missing"}
    return {"version": f"{stat.st_mtime_ns}:{stat.st_size}"}


@app.get("/api/databases")
def databases(
    agency: str | None = None,
    outcome_filter: str | None = Query(default=None, alias="outcome"),
    review_status: str | None = None,
    job_id: str | None = None,
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
):
    from review import repository

    if _catalog_exists():
        return repository.list_databases(
            CATALOG, agency=agency, outcome=outcome_filter, review_status=review_status, job_id=job_id,
            search=search, page=page, page_size=page_size,
        )
    rows = _legacy_inventory()
    if agency:
        rows = [r for r in rows if r.get("agency", "").lower() == agency.lower()]
    if outcome_filter:
        rows = [r for r in rows if outcome(r).lower() == outcome_filter.lower()]
    if review_status:
        rows = [r for r in rows if r.get("review_status", "pending").lower() == review_status.lower()]
    if search:
        needle = search.lower()
        rows = [r for r in rows if needle in str(r).lower()]
    start = (page - 1) * page_size
    return {"total": len(rows), "page": page, "page_size": page_size, "items": rows[start:start + page_size]}


@app.get("/api/summary")
def summary():
    from review import repository

    if _catalog_exists():
        return repository.summary(CATALOG)
    rows = _legacy_inventory()
    return {"total": len(rows), "reviewed": sum(r.get("owner_decision", "Pending") != "Pending" for r in rows),
            "pending": sum(r.get("owner_decision", "Pending") == "Pending" for r in rows),
            "agencies": sorted({r.get("agency", "unknown") for r in rows}), "outcomes": []}


@app.get("/api/databases/detail")
def database_detail(
    path: str | None = Query(default=None, min_length=1, max_length=4096),
    file_id: str | None = Query(default=None, min_length=1, max_length=64),
):
    from review import repository

    if _catalog_exists():
        record = repository.get_database(path, CATALOG, file_id=file_id)
    else:
        if not path:
            raise HTTPException(422, "A file path is required for legacy inventory records")
        record = next((r for r in _legacy_inventory() if r.get("path") == path), None)
    if record is None:
        raise HTTPException(404, "Database not found")
    allowed_vba_roots = [DATA_DIR / "vba_exports", APP_DIR / "vba_exports"]
    for module in record.get("vba_modules", []):
        source = module.get("source_file")
        if not source:
            continue
        source_value = Path(source).expanduser()
        source_candidates = [source_value] if source_value.is_absolute() else []
        if not source_value.is_absolute() and ".." not in source_value.parts:
            relative_folder = Path(record.get("path", "")).with_suffix("")
            legacy_folder = Path(record.get("file_name", "")).stem
            for root in allowed_vba_roots:
                source_candidates.extend((
                    root / source_value,
                    root / relative_folder / source_value,
                    root / legacy_folder / source_value,
                ))
        source_path = next((candidate.resolve() for candidate in source_candidates
                            if candidate.is_file() and any(
                                candidate.resolve() == root.resolve()
                                or root.resolve() in candidate.resolve().parents
                                for root in allowed_vba_roots
                            )), None)
        if source_path is None:
            module["source_unavailable"] = True
            continue
        try:
            lines = source_path.read_text(encoding="utf-8", errors="replace").splitlines()
            module["source_lines"] = lines[:500]
            module["source_truncated"] = len(lines) > 500
        except OSError:
            module["source_unavailable"] = True
    return record


@app.post("/api/decisions")
def decide(decision: Decision, request: Request):
    if decision.owner_decision not in ALLOWED_DECISIONS:
        raise HTTPException(422, "Unknown owner decision")
    from review import repository
    reviewer = request.state.authenticated_user.get("username", "unknown")

    if _catalog_exists():
        updated = repository.save_decision(
            decision.path, decision.owner_decision, decision.justification, reviewer, CATALOG,
            file_id=decision.file_id,
        )
        if updated is None:
            raise HTTPException(404, "Database or current classification not found")
        return updated

    rows = _legacy_inventory()
    found = next((r for r in rows if r.get("path") == decision.path), None)
    if found is None:
        raise HTTPException(404, "Database not found")
    found.update(owner_decision=decision.owner_decision, owner_justification=decision.justification,
                 reviewer=reviewer, review_timestamp=datetime.now(timezone.utc).isoformat(),
                 final_outcome=decision.owner_decision if decision.owner_decision != "Pending"
                 else found.get("recommendation", found.get("outcome")),
                 review_status="pending" if decision.owner_decision == "Pending" else "decided")
    INVENTORY.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    _write_report(rows)
    return found


def _write_report(rows: list[dict]) -> None:
    from discovery.report import write_report
    write_report(rows, REPORT, datetime.now(timezone.utc))


@app.get("/api/decisions/export")
def export_decisions():
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["path", "recommended", "owner_decision", "justification", "reviewer", "review_timestamp"])
    if _catalog_exists():
        from review import repository

        first_page = repository.list_databases(CATALOG, page=1, page_size=500)
        rows = list(first_page["items"])
        for page_number in range(2, (first_page["total"] + 499) // 500 + 1):
            rows.extend(repository.list_databases(CATALOG, page=page_number, page_size=500)["items"])
    else:
        rows = _legacy_inventory()
    for r in rows:
        writer.writerow([r.get("path"), outcome(r), r.get("owner_decision", "Pending"),
                         r.get("owner_justification", ""), r.get("reviewer", ""),
                         r.get("review_timestamp", "")])
    stream.seek(0)
    return StreamingResponse(iter([stream.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=owner_decisions.csv"})


@app.get("/api/jobs")
def jobs(page: int = Query(default=1, ge=1), page_size: int = Query(default=50, ge=1, le=200)):
    if not _catalog_exists():
        return {"total": 0, "items": []}
    from catalog import catalog

    conn = catalog.connect(CATALOG)
    try:
        total = conn.execute("SELECT COUNT(*) FROM discovery_job").fetchone()[0]
        rows = conn.execute(
            "SELECT * FROM discovery_job ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (page_size, (page - 1) * page_size),
        ).fetchall()
        items = []
        for row in rows:
            item = catalog.job_status(conn, row["job_id"])
            item["files"] = [dict(file_row) for file_row in item["files"]]
            items.append(item)
        return {"total": total, "items": items}
    finally:
        conn.close()


@app.get("/api/jobs/{job_id}")
def job_detail(job_id: str):
    if not _catalog_exists():
        raise HTTPException(404, "Job not found")
    from catalog import catalog

    conn = catalog.connect(CATALOG)
    try:
        status = catalog.job_status(conn, job_id)
        if status is None:
            raise HTTPException(404, "Job not found")
        status["files"] = [dict(row) for row in status["files"]]
        return status
    finally:
        conn.close()


@app.post("/api/jobs/discovery", status_code=202)
def start_discovery(request: DiscoveryRequest, background_tasks: BackgroundTasks):
    from catalog import catalog
    from licensing import LicenseDenied, get_license_manager

    try:
        get_license_manager(CATALOG).ensure_can_scan()
    except LicenseDenied as exc:
        raise HTTPException(402, str(exc)) from exc

    requested_roots = request.estate_roots or ([request.estate_root] if request.estate_root else [])
    if not requested_roots:
        raise HTTPException(422, "At least one estate root is required")
    estate_roots = []
    allowed_roots = _allowed_estate_roots()
    for raw_root in requested_roots:
        requested_root = Path(raw_root).expanduser()
        if not requested_root.is_absolute():
            requested_root = APP_DIR / requested_root
        estate_root = requested_root.resolve()
        if not estate_root.is_dir():
            raise HTTPException(422, f"Estate root must be an existing directory: {raw_root}")
        if not any(estate_root == allowed or allowed in estate_root.parents for allowed in allowed_roots):
            raise HTTPException(403, f"Estate root is outside the configured allowlist: {raw_root}")
        estate_roots.append(estate_root)
    if len(set(estate_roots)) != len(estate_roots) or any(
        left in right.parents or right in left.parents
        for index, left in enumerate(estate_roots) for right in estate_roots[index + 1:]
    ):
        raise HTTPException(422, "Estate roots must be distinct and non-overlapping")

    try:
        job_id = _create_discovery_job("; ".join(str(root) for root in estate_roots), request.workers)
    except HTTPException:
        raise
    root_strings = [str(root) for root in estate_roots]
    background_tasks.add_task(_run_discovery_job, job_id, root_strings, request.workers)
    return {"job_id": job_id, "status": "running", "estate_roots": root_strings}


@app.post("/api/folder-uploads", status_code=201)
async def create_folder_upload():
    from licensing import LicenseDenied, get_license_manager

    try:
        get_license_manager(CATALOG).ensure_can_scan()
    except LicenseDenied as exc:
        raise HTTPException(402, str(exc)) from exc
    async with _UPLOAD_LOCK:
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        stale_after = float(os.environ.get("OMES_UPLOAD_SESSION_TTL_SECONDS", str(24 * 60 * 60)))
        now = datetime.now().timestamp()
        for directory in UPLOADS_DIR.iterdir():
            if directory.is_dir() and now - directory.stat().st_mtime > stale_after:
                shutil.rmtree(directory, ignore_errors=True)
        max_open = int(os.environ.get("OMES_MAX_OPEN_UPLOADS", "10"))
        open_uploads = sum(1 for directory in UPLOADS_DIR.iterdir() if directory.is_dir())
        if open_uploads >= max_open:
            raise HTTPException(429, "Too many active folder uploads; finish an upload or ask an administrator to clean stale uploads")
        upload_id = str(uuid.uuid4())
        (UPLOADS_DIR / upload_id).mkdir(parents=True, exist_ok=False)
        return {"upload_id": upload_id}


@app.put("/api/folder-uploads/{upload_id}/file")
async def upload_folder_file(upload_id: str, request: Request):
    from licensing import LicenseDenied, get_license_manager

    try:
        get_license_manager(CATALOG).ensure_can_scan()
    except LicenseDenied as exc:
        raise HTTPException(402, str(exc)) from exc
    try:
        upload_id = str(uuid.UUID(upload_id))
    except ValueError as exc:
        raise HTTPException(400, "Invalid upload id") from exc

    async with _UPLOAD_LOCK:
        root = UPLOADS_DIR / upload_id
        if not root.is_dir():
            raise HTTPException(404, "Folder upload not found")
        relative = unquote(request.headers.get("X-Relative-Path", "")).replace("\\", "/")
        parts = relative.split("/")
        if (not relative or len(relative) > 4096 or any(part in ("", ".", "..") for part in parts)
                or Path(parts[-1]).suffix.lower() not in {".mdb", ".accdb"}):
            raise HTTPException(422, "Only .mdb and .accdb files with safe relative paths are accepted")

        target = root.joinpath(*parts).resolve()
        if root.resolve() not in target.parents:
            raise HTTPException(422, "Invalid relative file path")
        if target.exists():
            raise HTTPException(409, "A file with this relative path was already uploaded")
        (max_file_bytes, max_folder_bytes, folder_bytes,
         max_instance_bytes, instance_bytes, min_free) = _upload_limits(root)
        target.parent.mkdir(parents=True, exist_ok=True)

        total = 0
        try:
            with target.open("xb") as output:
                async for chunk in request.stream():
                    total += len(chunk)
                    if total > max_file_bytes:
                        raise HTTPException(413, f"Each uploaded database must be {max_file_bytes} bytes or smaller")
                    if folder_bytes + total > max_folder_bytes:
                        raise HTTPException(413, f"A folder upload may contain at most {max_folder_bytes} bytes")
                    if instance_bytes + total > max_instance_bytes:
                        raise HTTPException(413, "This OMES instance has reached its aggregate uploaded database budget")
                    if shutil.disk_usage(DATA_DIR).free - len(chunk) < min_free:
                        raise HTTPException(507, "Upload stopped to preserve the configured free-space reserve")
                    output.write(chunk)
        except HTTPException:
            target.unlink(missing_ok=True)
            raise
        except OSError as exc:
            target.unlink(missing_ok=True)
            raise HTTPException(500, "Could not store uploaded database") from exc
        return {"path": relative, "size_bytes": total}


@app.post("/api/folder-uploads/{upload_id}/discover", status_code=202)
def discover_folder_upload(upload_id: str, background_tasks: BackgroundTasks,
                           workers: int = Query(default=4, ge=1, le=16)):
    from licensing import LicenseDenied, get_license_manager

    try:
        get_license_manager(CATALOG).ensure_can_scan()
    except LicenseDenied as exc:
        raise HTTPException(402, str(exc)) from exc
    try:
        upload_id = str(uuid.UUID(upload_id))
    except ValueError as exc:
        raise HTTPException(400, "Invalid upload id") from exc
    root = UPLOADS_DIR / upload_id
    has_access_file = root.is_dir() and any(
        path.is_file() and path.suffix.lower() in {".mdb", ".accdb"}
        for path in root.rglob("*")
    )
    if not has_access_file:
        raise HTTPException(422, "Upload a folder containing .mdb or .accdb files first")

    job_id = _create_discovery_job(str(root), workers)
    background_tasks.add_task(_run_discovery_job, job_id, [str(root)], workers)
    return {"job_id": job_id, "status": "running", "estate_roots": [str(root)]}


@app.get("/")
def root():
    index = FRONTEND_DIST / "index.html"
    if index.is_file():
        return FileResponse(index)
    if REPORT.is_file():
        return FileResponse(REPORT)
    return {"service": "OMES Access Estate API", "version": "3.0.0", "docs": "/docs"}


@app.get("/report.html")
def report_page():
    if not REPORT.is_file():
        raise HTTPException(404, "Report not found")
    return FileResponse(REPORT)


if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
