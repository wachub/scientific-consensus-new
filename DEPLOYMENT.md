# SCP service deployment

## Components and consistency model

- Python 3.12, FastAPI and Uvicorn provide the HTTP transport.
- PostgreSQL 16 is the sole persistent authority, with schema version 1.
- `scp.agents` holds public keys, control-group IDs, role grants and domain priors. Enrollment is authorized by a local administrator token; existing identities cannot be changed.
- `scp.events` holds canonical signed envelopes as UTF-8 text, their SHA-256 IDs and result IDs, the signer/sequence/kind, database-assigned journal position and receipt time.
- A foreign key binds envelopes to enrolled signers; unique constraints bind both the event ID and `(signer, seq)`. Journal positions are monotonic but can have gaps. They are not per-agent sequence numbers.
- Event writes and enrollment take the same transaction-scoped advisory lock under READ COMMITTED. A new write replays a consistent accepted history while no other service writer can mutate it, validates the incoming event using `scp.core.Ledger`, and commits the single insertion. Database failure rolls back. The lock is released automatically at transaction completion. Concurrent exact retries return the original receipt; competing events at the same signer sequence cannot both commit.
- Claim and reputation reads use REPEATABLE READ READ ONLY transactions. Legacy and profiled envelopes coexist; the versioned profile registry is injected into the same verifier without changing the schema. All accepted signatures and recorded event/result IDs are revalidated during a replay. If a stored record does not match expected metadata or fails semantic verification, scientific state reads and new submissions fail closed.
- The service does not maintain derived mutable rows or an in-process cache. It reconstructs forecasts, evidence, review and resolution state from original events. This favors simplicity and auditability; a full replay is slow for a large journal and all write validation is serialized.
- The runtime role `scp_api` is deliberately not the database owner or a superuser; it has SELECT/INSERT only on the journal and registry. This is application-level append-only behavior, not tamper-proof storage against a privileged database administrator, compromised application credentials or untrusted direct DB writers. There is no hash chain, cryptographic checkpoint or external replication.

## Configuration

Run `python scripts/init_env.py` to create `.env` with three independent random secrets. Keep that file private and restrict access to Docker. Compose requires those secrets, creates the owner and a non-owner runtime user when the database volume is new, and does not publish the database port.

| Setting | Default or purpose |
|---|---|
| `POSTGRES_PASSWORD` | generated owner credential |
| `SCP_DB_PASSWORD` | generated runtime role credential |
| `SCP_ADMIN_TOKEN` | generated bearer token (minimum 32 UTF-8 bytes) |
| `SCP_PORT` | 8000, bound to 127.0.0.1 only |
| `SCP_MAX_EVENTS` | 10,000 accepted events (configurable up to 1,000,000) |
| `SCP_MAX_AGENTS` | 1,000 enrolled identities (configurable up to 100,000) |

Actual capacity depends on event sizes, available memory and replay latency; upper configuration bounds are not supported load claims. Requests have a 64 KiB raw and canonical event limit, JSON nesting at most 32, and signed-64-bit integers only. Uvicorn limits concurrent work; database connection, statement and lock timeouts are set. Quotas reject new writes, not exact retries. A large ledger may hit time/memory limits before the configured cap, so measure deployment capacity.

For a separately managed PostgreSQL instance, apply `db/001_schema.sql` once as its owner and create/grant the least-privilege runtime role as in `db/init.sh`. Configure `SCP_DATABASE_URL` (or individual `SCP_DB_HOST`, `SCP_DB_PORT`, `SCP_DB_NAME`, `SCP_DB_USER`, `SCP_DB_PASSWORD`) and `SCP_ADMIN_TOKEN`. Start with `uvicorn scp.api:create_app --factory --host 127.0.0.1 --port 8000 --limit-concurrency 32 --no-proxy-headers`. Readiness fails if the schema/version is missing; no automatic destructive migration runs.

## Minimal signed client

Install the requirements and read `scp/core.py` and `WIRE_FORMAT.md` for canonicalization and payload fields. The private signing key stays with its agent; the administrator should verify the source of a proposed public key, control group and any requested elevated roles before enrollment. A bare independent agent can be registered with an empty role list and no institutional prior.

```python
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scp.core import make_event

key = Ed25519PrivateKey.generate()  # persist securely for a real agent
enrollment = {
    "signer": "independent-agent",
    "public_key": key.public_key().public_bytes_raw().hex(),
    "control_group": "independent-agent",
    "roles": [],
    "prior_bps": {},
}
# An authorized administrator POSTs enrollment to /v1/agents
# with Authorization: Bearer <SCP_ADMIN_TOKEN>.
event = make_event(key, enrollment["signer"], 1, "claim", {
    "domain": "measurement",
    "predicate": "Synthetic benchmark exceeds a specified threshold",
    "context": {"synthetic": True, "threshold": 5, "unit": "arbitrary"},
})
# Agent POSTs event as application/json to /v1/events; no private key or admin token.
```

The scripts/demo_api.py example contains the complete HTTP workflow, with a unique synthetic run ID. Pass `--profile chemistry.measurement@1`, `biology.measurement@1`, or `experimental-physics.measurement@1` for profiled v0.2 claims. Discover the available profiles at `GET /v1/profiles`; see [scientific profiles](SCIENTIFIC_PROFILES.md) for custom trusted adapters and profile-scoped reputation. Agents should retain their keys and signed envelope until a receipt is received. An exact repeat of a previously accepted envelope is safe. Query `GET /v1/agents/{signer}` for the latest sequence, and resolve conflicts rather than signing arbitrary competing envelopes.

The response to a newly accepted event is HTTP 201:

```json
{"position":1,"event_id":"<sha256-of-signed-envelope>","result_id":"<claim-id-or-event-id>","created":true}
```

HTTP 200 with `created:false` is an exact retry. Claim events return the claim content ID as `result_id`; other kinds return the event ID. Event pages provide `next_after` and `has_more`; use the cursor, not a page offset. Invalid JSON (duplicate keys, floats, non-finite numbers, invalid Unicode or excessive nesting) returns 400; wrong content type 415; oversized request 413; missing/incorrect admin token 401; unknown read object 404; registry conflict 409; invalid signature, sequence or scientific payload 422; quota exhausted 507; storage unavailable 503. A request whose outcome is unknown can be retried with the exact same signed envelope.

## Testing

```sh
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

Seven integration tests run only if `SCP_TEST_DATABASE_URL` explicitly points to a fresh disposable database for which the caller can create roles and schemas. The tests refuse to use a database that already contains the `scp` schema; they create and clean up their own schema and runtime role. Example for a locally provisioned throwaway DB (substitute the actual credentials):

```sh
SCP_TEST_DATABASE_URL='postgresql://postgres:TEST_PASSWORD@127.0.0.1:5432/scp_test' \
  python -m unittest discover -s tests -v
```

Coverage includes read-only conditional plan checks linked to a consistent claim snapshot, mixed-version and mixed-discipline journals, profile-specific replay and reputation, registry authorization and immutability, key uniqueness, concurrent competing submissions and exact retries, tampering and rejected-event rollback, consensus and domain reputation, API-state reconstruction, strict parsing, pagination and actual DB role privilege checks. The HTTP transport tests use a stub and do not replace PostgreSQL tests.

The Compose demo uses fictional observations and identities and must not be run against a real scientific database. Its observations are labeled synthetic in the claim context. Test persistence by running it on a disposable stack, then stopping/recreating containers without removing the named volume and querying the same claim ID.

## Operating boundaries

- Bindings are loopback-only by default; do not expose the API publicly without TLS termination, rate limits, access control, private networking and explicit policies about evidence disclosure. All read endpoints are unauthenticated in this build. Event signatures authenticate authors, not facts.
- Use a separate test database; never run tests or synthetic demos against a live scientific deployment. The default volume retains data on `docker compose down`. Removing the named volume destroys the database.
- The password used to initialize a PostgreSQL role is not changed by editing an environment variable after first start. Coordinate credential rotation with database role changes and API configuration. Admin token rotation is via service configuration; agent key revocation/rotation remains unimplemented.
- Back up the PostgreSQL volume/database and roles, retain protected copies, and test restoration in an isolated database. For example, an authorized owner can create a logical backup using `docker compose exec -T db pg_dump -U scp_owner -d scp -Fc > scp.dump`. The dump contains claim data; protect and never publish it. Separately retain role/grant and deployment configuration for recovery.
- The schema and service are versioned; future migrations must preserve signed envelopes and original ordering. Registry controls rely on the local administrator's verification; there is no public PKI, independent federation, revocation or multi-writer consensus protocol.
- This is a research prototype, not a scientific truth oracle or a production security audit. Independent physical validation, access controls and qualified safety oversight remain necessary.

## Lower-level certificate API

`GET /v1/units` advertises the exact linear unit manifest; `POST /v1/plans/check` validates a bounded abstract resource/fact witness. Conditional checks do not write events or increment agent sequences. Referenced claim statuses are read in one consistent PostgreSQL snapshot; unknown references are explicit. This endpoint is not an experiment planner or authorization system. See [FOUNDATIONS.md](FOUNDATIONS.md).
