# SCP service deployment

Use a new database. Compose provisions a separate `scp_routes_v1_data` volume. Previous journals cannot be loaded by this version. See [client usage](ROUTES.md).

## Components and consistency model

- Python 3.12, FastAPI and Uvicorn provide the HTTP transport.
- PostgreSQL 16 is the sole persistent authority, with schema version 2.
- `scp.agents` holds public keys, control-group IDs, role grants and chemistry priors. Enrollment is authorized by a local administrator token; existing identities cannot be changed.
- `scp.events` holds canonical signed envelopes as UTF-8 text, their SHA-256 IDs and result IDs, the signer/sequence/kind, database-assigned journal position and receipt time.
- A foreign key binds envelopes to enrolled signers; unique constraints bind both the event ID and `(signer, seq)`. Journal positions are monotonic but can have gaps. They are not per-agent sequence numbers.
- Event writes and enrollment take the same transaction-scoped advisory lock under READ COMMITTED. A new write replays a consistent accepted history while no other service writer can mutate it, validates the incoming event using `server.core.Ledger`, and commits the single insertion. Database failure rolls back. The lock is released automatically at transaction completion. Concurrent exact retries return the original receipt; competing events at the same signer sequence cannot both commit.
- Document and reputation reads use REPEATABLE READ READ ONLY transactions. All accepted signatures and recorded event/result IDs are revalidated during a replay. If a stored record does not match expected metadata or fails semantic verification, scientific state reads and new submissions fail closed.
- The service does not maintain derived mutable rows or an in-process cache. It reconstructs forecasts, evidence, review and resolution state from original events. This favors simplicity and auditability; a full replay is slow for a large journal and all write validation is serialized.
- The runtime role `scp_api` is deliberately not the database owner or a superuser; it has SELECT/INSERT only on the journal and registry. This is application-level append-only behavior, not tamper-proof storage against a privileged database administrator, compromised application credentials or untrusted direct DB writers. There is no hash chain, cryptographic checkpoint or external replication.

## Configuration

Run `python scripts/init_env.py` to create `.env` with four independent random secrets (including the optional HTTPS member credential). Keep that file private and restrict access to Docker. Compose requires those secrets, creates the owner and a non-owner runtime user when the database volume is new, and does not publish the database port.

| Setting | Default or purpose |
|---|---|
| `POSTGRES_PASSWORD` | generated owner credential |
| `SCP_DB_PASSWORD` | generated runtime role credential |
| `SCP_ADMIN_TOKEN` | generated bearer token (minimum 32 UTF-8 bytes) |
| `SCP_PORT` | 8000, bound to 127.0.0.1 only in local mode |
| `SCP_ACCESS_TOKEN` | Separate random member credential; required in HTTPS mode |
| `SCP_MAX_EVENTS` | 10,000 accepted events (configurable up to 1,000,000) |
| `SCP_MAX_AGENTS` | 1,000 enrolled identities (configurable up to 100,000) |

Actual capacity depends on event sizes, available memory and replay latency; upper configuration bounds are not supported load claims. Requests have a 64 KiB raw and canonical event limit, JSON nesting at most 32, and signed-64-bit integers only. Uvicorn limits concurrent work; database connection, statement and lock timeouts are set. Quotas reject new writes, not exact retries. A large ledger may hit time/memory limits before the configured cap, so measure deployment capacity.

For a separately managed PostgreSQL instance, apply `db/001_schema.sql` once as its owner and create/grant the least-privilege runtime role as in `db/init.sh`. Configure `SCP_DATABASE_URL` (or individual `SCP_DB_HOST`, `SCP_DB_PORT`, `SCP_DB_NAME`, `SCP_DB_USER`, `SCP_DB_PASSWORD`) and `SCP_ADMIN_TOKEN`. Start with `uvicorn server.api:create_app --factory --host 127.0.0.1 --port 8000 --limit-concurrency 32 --no-proxy-headers`. Readiness fails if the schema/version is missing; no automatic destructive migration runs.

The response to a newly accepted event is HTTP 201:

```json
{"position":1,"event_id":"<sha256-of-signed-envelope>","result_id":"<document-id-or-event-id>","created":true}
```

HTTP 200 with `created:false` is an exact retry. Route and report events return the document ID as `result_id`; other kinds return the event ID. Event pages provide `next_after` and `has_more`; use the cursor, not a page offset. Invalid JSON (duplicate keys, floats, non-finite numbers, invalid Unicode or excessive nesting) returns 400; wrong content type 415; oversized request 413; missing/incorrect admin token 401; unknown read object 404; registry conflict 409; invalid signature, sequence or scientific payload 422; quota exhausted 507; storage unavailable 503. A request whose outcome is unknown can be retried with the exact same signed envelope.

## Testing

```sh
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

Integration tests run only if `SCP_TEST_DATABASE_URL` explicitly points to a fresh disposable database for which the caller can create roles and schemas. The tests refuse to use a database that already contains the `scp` schema; they create and clean up their own schema and runtime role. Example for a locally provisioned throwaway DB (substitute the actual credentials):

```sh
SCP_TEST_DATABASE_URL='postgresql://postgres:TEST_PASSWORD@127.0.0.1:5432/scp_test' \
  python -m unittest discover -s tests -v
```

## Operating boundaries

- Default development bindings are loopback-only; local read endpoints are unauthenticated. Use the opt-in [HTTPS deployment](#https-deployment) for a credential-protected shared workspace. Event signatures authenticate authors, not facts; data-access and disclosure policy remain external.
- Use a separate test database; never run tests or synthetic demos against a live scientific deployment. The default volume retains data on `docker compose down`. Removing the named volume destroys the database.
- The password used to initialize a PostgreSQL role is not changed by editing an environment variable after first start. Coordinate credential rotation with database role changes and API configuration. Admin token rotation is via service configuration; agent key revocation/rotation remains unimplemented.
- Back up the PostgreSQL volume/database and roles, retain protected copies, and test restoration in an isolated database. For example, an authorized owner can create a logical backup using `docker compose exec -T db pg_dump -U scp_owner -d scp -Fc > scp.dump`. The dump contains claim data; protect and never publish it. Separately retain role/grant and deployment configuration for recovery.
- The schema and service are versioned; future migrations must preserve signed envelopes and original ordering. Registry controls rely on the local administrator's verification; there is no public PKI, independent federation, revocation or multi-writer consensus protocol.
- This is a research prototype, not a scientific truth oracle or a production security audit. Independent physical validation, access controls and qualified safety oversight remain necessary.

## HTTPS deployment

The opt-in overlay uses an official Nginx stable release series as a
reverse proxy. It provides a small, private, single-authority service,
not a multi-tenant identity platform. Use Docker Engine and Docker Compose
**2.24.4 or later** (the overlay uses `!reset` to remove the API port mapping).

### Local trial with a verified test certificate

From the repository root:

```sh
python scripts/init_env.py                    # only for a NEW deployment
python scripts/init_env.py --add-access-token # for an existing deployment; idempotent
python scripts/init_tls.py                    # OpenSSL, new tls/ directory only

docker compose -f compose.yaml -f compose.https.yaml up -d --build --wait
curl --cacert tls/fullchain.pem https://127.0.0.1:8443/health/live
```

The generated certificate is self-signed, valid for seven days and scoped to
loopback names/IPs. The key is created with a restrictive umask and neither
the certificate nor key is overwritten by the generator. It is **not** for
public deployment. HTTPS is bound to loopback unless explicitly changed. In
this mode the API and database have no published host ports. Stop the secured
stack with `docker compose -f compose.yaml -f compose.https.yaml down`
(no `-v` if retaining data). Use this same two-file Compose command for
logs, upgrades, restarts and health checks; do not revert to the local profile
on a remotely accessible host.

### Authorization

| Role | Credential | Permissions |
|---|---|---|
| Anonymous | None | Minimal liveness only at the proxy |
| Member | `SCP_ACCESS_TOKEN` | Read scientific state, submit signed events, check workflow certificates |
| Administrator | `SCP_ADMIN_TOKEN` | All member permissions plus identity enrollment |

Use `Authorization: Bearer <credential>`. The two tokens must differ;
initialization generates independent 256-bit random values. The HTTPS
profile refuses to start if the member credential is missing, malformed or
equal to the administrator credential. Unauthorized requests receive 401;
members attempting enrollment receive 403. The internal readiness endpoint
is available to the container health check but not through Nginx. The OpenAPI
JSON schema requires bearer authentication; interactive Swagger/ReDoc pages
are disabled in this profile. Ed25519 event authorship and all scientific
role checks remain independent of transport authentication.

All members can read the same scientific records. The member credential is
a shared workspace secret, **not** individual user identity, per-project
authorization, or proof of event authorship. Do not share the admin token
with ordinary agents. Store both tokens securely, not in a URL, source control,
or command-line history; load them from a protected local environment or
secret manager. Use a separate deployment/database for data with different
visibility requirements. Rotate the member credential by securely replacing
its value in `.env` and recreating the API container using the overlay; all
clients must update their token. Rotate the administrator credential
separately. Agent signing-key revocation is still unimplemented.

Example from a trusted shell using credentials provided via the environment:

```sh
# SCP_ACCESS_TOKEN is the ordinary member secret (not the admin secret).
# curl -K reads the credential via stdin rather than passing it as argv.
printf 'header = "Authorization: Bearer %s"\n' "$SCP_ACCESS_TOKEN" |
  curl --config - --cacert tls/fullchain.pem https://127.0.0.1:8443/v1/routes


SCP_API_URL=https://127.0.0.1:8443 SCP_CA_FILE=tls/fullchain.pem python -m scripts.routes list
```

### Real remote endpoint and certificate lifecycle

1. Provision a DNS name and obtain a certificate and private key from a
   trusted certificate authority (or your institution's private CA). Place
   the full chain in `fullchain.pem` and key in `privkey.pem` in a protected
   directory mounted read-only by Nginx. Set `SCP_TLS_DIR` in `.env` to
   that directory. Use regular files or ensure any links resolve inside the
   mounted directory. Do not make the private key world-readable.
2. Explicitly set `SCP_HTTPS_BIND=0.0.0.0` and `SCP_HTTPS_PORT=443` in
   `.env` (or bind to a specific private interface). Allow only intended
   clients/networks through the host and infrastructure firewalls. Disable
   any old externally accessible API or database port forwarding.
3. Start the two-file deployment and verify the real hostname with a
   certificate-validating client. Only HTTPS is served; port 80 is not
   opened. Cert issuance and renewal are deliberately external, not ACME
   automation inside SCP. For a public DNS name with HTTPS-only operation,
   consider HSTS appropriate to your domain after verifying the deployment.
4. Renew certificates before expiry. Update the files atomically within
   the mounted directory, validate and reload Nginx:

   ```sh
   docker compose -f compose.yaml -f compose.https.yaml exec -T proxy nginx -t -c /etc/nginx/scp.conf
   docker compose -f compose.yaml -f compose.https.yaml exec -T proxy nginx -c /etc/nginx/scp.conf -s reload
   ```

   Verify certificate chain, expiry, hostname and successful authenticated
   requests from a real client after each renewal. Keep images patched
   (`docker compose -f compose.yaml -f compose.https.yaml pull` and rebuild
   the API periodically), back up the database and test recovery.

### Gateway limits and security boundary

- TLS 1.2/1.3 only, no plaintext endpoint, no upstream proxy-header trust.
- 64 KiB maximum request body (also enforced by SCP), per-source-IP request
  rate 10/s with burst 40, and 16 concurrent active connections; 429 when
  limited. Timeouts and Uvicorn concurrency limits bound ordinary load.
  The IP observed by Nginx is used, not client-supplied forwarded headers.
  Shared NATs consume one bucket; tune deliberately for your network. These
  are not distributed denial-of-service protection.
- Read-only proxy filesystem, minimal capabilities, unprivileged workers,
  private key read-only from the host, no public database or API port.
  HTTP responses prevent caching of authenticated API state. Normal gateway
  access logs omit headers and request targets; error logs may contain
  request metadata and must be kept private.
- The proxy accepts trusted-domain requests by DNS/TLS convention; there is
  no application-level domain allowlist. No external identity provider,
  per-agent access tokens, tenant isolation, automated certificate renewal
  or independent security audit are claimed. Docker host administrators
  retain access to the database, credentials and private key.
- The local Compose configuration remains an unauthenticated developer
  mode except for enrollment/signatures. Use the HTTPS overlay consistently
  on a shared service. Always independently verify the host firewall,
  certificate, backups, data policy and operational configuration.

The CI integration test exercises actual Nginx TLS, token authorization,
request-body and request-rate limits, direct port closure, signed workflows
and linked certificate checking on a disposable Compose stack.
