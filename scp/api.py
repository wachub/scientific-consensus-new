"""Minimal HTTP transport for the signed SCP protocol."""
import json
import logging
import os
import secrets

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .core import ProtocolError, PROFILE_VERSION
from .profiles import default_profiles
from .quantities import DEFAULT_UNITS
from .plans import PLAN_VERSION, PlanViolation
from .store import (Capacity, Conflict, MAX_ENVELOPE_BYTES, MAX_SEQUENCE,
                    Missing, PostgresStore, StorageIntegrityError)

log = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


def _unique_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate JSON key")
        out[k] = v
    return out


def _no_float(value):
    raise ValueError("SCP accepts integers, not floating-point numbers")


def _check_shape(obj, depth=0):
    if depth > 32:
        raise ValueError("JSON nesting is too deep")
    if type(obj) is str:
        obj.encode("utf-8", errors="strict")
    elif type(obj) is dict:
        for k, v in obj.items():
            _check_shape(k, depth+1)
            _check_shape(v, depth+1)
    elif type(obj) is list:
        for v in obj:
            _check_shape(v, depth+1)
    elif type(obj) is int and not -(2**63) <= obj <= MAX_SEQUENCE:
        raise ValueError("integer outside signed 64-bit range")


async def json_body(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Content-Type must be application/json")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_ENVELOPE_BYTES:
            raise HTTPException(413, "request body too large")
        body.extend(chunk)
    try:
        value = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_pairs,
                           parse_float=_no_float, parse_constant=_no_float)
        _check_shape(value)
        if type(value) is not dict:
            raise ValueError("object required")
        return value
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise HTTPException(400, "invalid or unsupported JSON") from exc


# Routes accept the exact signed wire objects; no Pydantic coercion of integers,
# booleans or signatures and no float conversion ahead of verification.
def create_app(store=None, admin_token=None, access_token=None):
    if store is None:
        dsn = os.environ.get("SCP_DATABASE_URL", "")
        connection = {} if dsn else {
            "host": os.environ.get("SCP_DB_HOST", "db"),
            "port": os.environ.get("SCP_DB_PORT", "5432"),
            "dbname": os.environ.get("SCP_DB_NAME", "scp"),
            "user": os.environ.get("SCP_DB_USER", "scp_api"),
            "password": os.environ["SCP_DB_PASSWORD"],
        }
        store = PostgresStore(dsn, max_events=int(os.getenv("SCP_MAX_EVENTS", "10000")),
                              max_agents=int(os.getenv("SCP_MAX_AGENTS", "1000")),
                              profiles=default_profiles(os.getenv("SCP_PROFILE_DIR") or None), **connection)
    token = admin_token if admin_token is not None else os.environ["SCP_ADMIN_TOKEN"]
    if len(token.encode("utf-8")) < 32:
        raise RuntimeError("SCP_ADMIN_TOKEN must be at least 32 bytes")
    # In the local profile the access token is absent. The HTTPS profile
    # requires it at Compose interpolation and validates it here on startup.
    access = access_token if access_token is not None else os.getenv("SCP_ACCESS_TOKEN")
    if access is not None:
        for name, value in (("SCP_ACCESS_TOKEN", access), ("SCP_ADMIN_TOKEN", token)):
            if (not value.isascii() or not value.isprintable()
                    or any(c.isspace() for c in value) or len(value) < 32):
                raise RuntimeError(f"{name} must contain at least 32 printable non-space ASCII characters in access-controlled mode")
        if secrets.compare_digest(access.encode("utf-8"), token.encode("utf-8")):
            raise RuntimeError("SCP_ACCESS_TOKEN and SCP_ADMIN_TOKEN must be different")

    app = FastAPI(title="Scientific Consensus Protocol", version="0.6.0",
                  docs_url=None if access is not None else "/docs",
                  redoc_url=None if access is not None else "/redoc",
                  redirect_slashes=access is None)

    def credential_matches(candidate, expected):
        return expected is not None and secrets.compare_digest(
            candidate.encode("utf-8"), expected.encode("utf-8"))

    if access is not None:
        @app.middleware("http")
        async def require_access(request: Request, call_next):
            # Only minimal health probes are anonymous. All scientific
            # endpoints (including the schema) share the same auth boundary.
            is_probe = (request.method in ("GET", "HEAD")
                        and request.url.path in ("/health/live", "/health/ready"))
            if not is_probe:
                values = request.headers.getlist("authorization")
                parts = values[0].split() if len(values) == 1 else []
                if (len(parts) != 2 or parts[0].lower() != "bearer"
                        or not (credential_matches(parts[1], access)
                                or credential_matches(parts[1], token))):
                    return JSONResponse(status_code=401,
                                        content={"detail": "SCP access authentication required"},
                                        headers={"WWW-Authenticate": "Bearer",
                                                 "Cache-Control": "no-store"})
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response

    def admin(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if credentials is None or len(request.headers.getlist("authorization")) != 1:
            raise HTTPException(401, "administrator authentication required",
                                headers={"WWW-Authenticate": "Bearer"})
        if credential_matches(credentials.credentials, token):
            return
        if credential_matches(credentials.credentials, access):
            raise HTTPException(403, "administrator permission required")
        raise HTTPException(401, "administrator authentication required",
                            headers={"WWW-Authenticate": "Bearer"})

    @app.exception_handler(ProtocolError)
    async def invalid(_, exc):
        if isinstance(exc, PlanViolation):
            return JSONResponse(status_code=422,content=exc.as_json())
        code = 409 if isinstance(exc, Conflict) else 507 if isinstance(exc, Capacity) else 422
        return JSONResponse(status_code=code, content={"detail": str(exc)})

    @app.exception_handler(Missing)
    async def not_found(_, exc):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(psycopg.Error)
    @app.exception_handler(StorageIntegrityError)
    async def unavailable(_, exc):
        # Do not send database connection strings, SQL, or stored data to clients.
        log.error("SCP storage operation failed: %s", type(exc).__name__)
        return JSONResponse(status_code=503, content={"detail": "ledger unavailable"})

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        store.ready()
        return {"status": "ready", "schema_version": 1}

    @app.post("/v1/agents", status_code=201, dependencies=[Depends(admin)],
              openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
                  "schema": {"type": "object", "required": ["signer", "public_key", "control_group", "roles", "prior_bps"],
                             "properties": {"signer": {"type": "string"}, "public_key": {"type": "string"},
                                            "control_group": {"type": "string"}, "roles": {"type": "array", "items": {"type": "string"}},
                                            "prior_bps": {"type": "object", "additionalProperties": {"type": "integer"}}}}
              }}}})
    def enroll(response: Response, payload=Depends(json_body)):
        created = store.enroll(payload)
        response.status_code = 201 if created else 200
        return {"signer": payload["signer"], "created": created}

    @app.get("/v1/profiles")
    def profiles():
        return {"wire_version": PROFILE_VERSION, "profiles": store.profiles.describe()}

    @app.get("/v1/profiles/{profile_id}")
    def profile_manifest(profile_id: str):
        try:
            return store.profiles.describe_profile(profile_id)
        except ProtocolError as exc:
            raise Missing("unknown scientific profile") from exc

    @app.get("/v1/units")
    def units():
        return {"registry_id":DEFAULT_UNITS.registry_id,**DEFAULT_UNITS.manifest()}

    @app.post("/v1/plans/check",
              openapi_extra={"requestBody":{"required":True,"content":{"application/json":{"schema":{
                  "type":"object","required":["version","unit_registry","resources","facts","steps","order","invariants","fact_invariants","conservation","goals","fact_goals"],
                  "properties":{"version":{"type":"string","enum":[PLAN_VERSION]},"unit_registry":{"type":"string"},
                               "resources":{"type":"object"},"facts":{"type":"object"},"steps":{"type":"array","items":{"type":"object"}},
                               "order":{"type":"array","items":{"type":"string"}},"invariants":{"type":"object"},"fact_invariants":{"type":"object"},
                               "conservation":{"type":"array","items":{"type":"object"}},"goals":{"type":"object"},"fact_goals":{"type":"object"}}}}}}})
    def check_plan(payload=Depends(json_body)):
        return store.check_plan(payload)

    @app.get("/v1/agents/{signer}")
    def agent(signer: str):
        return store.agent(signer)

    @app.post("/v1/events", status_code=201,
              openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
                  "schema": {"type": "object", "required": ["version", "signer", "seq", "kind", "payload", "signature"],
                             "properties": {"version": {"type": "string"}, "signer": {"type": "string"},
                                            "seq": {"type": "integer"}, "kind": {"type": "string"},
                                            "payload": {"type": "object"}, "signature": {"type": "string"}}}
              }}}})
    def submit(response: Response, payload=Depends(json_body)):
        receipt = store.submit(payload)
        response.status_code = 201 if receipt["created"] else 200
        return receipt

    @app.get("/v1/events")
    def events(after: int = Query(0, ge=0, le=MAX_SEQUENCE),
               limit: int = Query(100, ge=1, le=1000)):
        return store.events(after, limit)

    @app.get("/v1/claims/{claim_id}")
    def claim(claim_id: str):
        return store.claim(claim_id)

    @app.get("/v1/routes")
    def routes(target: str | None = Query(None, min_length=1, max_length=128),
               specification: str | None = Query(None, min_length=1, max_length=256),
               offset: int = Query(0, ge=0, le=1_000_000),
               limit: int = Query(50, ge=1, le=100)):
        return store.routes(target, specification, offset, limit)

    @app.get("/v1/agents/{signer}/reputation")
    def reputation(signer: str, domain: str = Query(..., min_length=1, max_length=128),
                   profile: str | None = Query(None, min_length=1, max_length=128)):
        return store.reputation(signer, domain, profile)

    return app
