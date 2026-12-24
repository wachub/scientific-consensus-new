# Technical architecture

[Back to SCP](README.md) · [Protocol](PROTOCOL.md) · [Deployment guide](DEPLOYMENT.md)

SCP v0.4.2 comprises a small Python protocol engine, an HTTP service, a PostgreSQL journal and an optional HTTPS gateway. Its central task is to authenticate, record and retrieve signed scientific contributions and calculate reputation-weighted assessments from the accepted history. Scientific applications remain responsible for the substance and interpretation of their claims.

## How the components fit together

```mermaid
flowchart TD
    Client["Researcher, laboratory or AI agent"]
    Client -->|"Local HTTP · loopback"| API
    Client -->|"Optional HTTPS"| Proxy["Nginx · TLS and request controls"]
    Proxy -->|"Internal HTTP"| API["FastAPI + Uvicorn"]
    API --> Store["PostgresStore · transactions"]
    Store <-->|"Validate and replay"| Ledger["Python Ledger · signed events and voting"]
    Store <-->|"Registry and journal"| DB[("PostgreSQL 16 · persistent volume")]
```

The two client entry paths describe alternative deployments. In the default Docker Compose configuration, the API is reachable only on the host's loopback interface. The HTTPS overlay removes that direct port binding and exposes the Nginx gateway instead. PostgreSQL has no published host port in either configuration.

The protocol engine is a Python library with no database or HTTP dependency. The service imports that library so the demo, benchmarks and database-backed API use the same validation and voting logic.

## Technologies and why we use them

| Component | Responsibility | Reason for the choice |
|---|---|---|
| Python 3.12 | Event validation, reputation, aggregation, replay and client examples | A readable reference implementation with a mature scientific and testing ecosystem. |
| FastAPI | HTTP endpoints, JSON request parsing, access checks and responses | A small API that different clients and agent frameworks can call. Local development includes OpenAPI documentation. |
| Uvicorn | HTTP/ASGI server running the application | A dedicated server with configurable concurrency and connection controls. |
| PostgreSQL 16 | Authoritative registry and durable event journal | Relational constraints, transactions, locking, consistent reads and durable storage help preserve accepted history under concurrent requests. |
| Psycopg 3 | Python-to-PostgreSQL driver | Explicit parameterized SQL and transaction handling without a separate ORM. |
| Nginx | Optional TLS termination and reverse proxy | Concentrates network-facing request limits and certificate handling in one gateway. |
| Docker and Docker Compose | Application image, container network, PostgreSQL volume and coordinated startup | Allows operators to run the same service composition locally and in a shared deployment. |
| Cryptography and PyNaCl (libsodium) | Ed25519 signing and verification, plus public-key validation | Uses established cryptographic libraries rather than implementing signatures or curve arithmetic from scratch. |
| Canonical JSON and SHA-256 | Signed wire representation and content identifiers | Participants can sign and hash a precisely defined byte representation, reference existing claims and detect byte-level changes to referenced material. |

Versions for Python dependencies are pinned in [requirements.txt](requirements.txt). The [Dockerfile](Dockerfile), [base Compose file](compose.yaml) and [HTTPS overlay](compose.https.yaml) define the deployed services.

The project also uses Python's unittest, HTTPX and GitHub Actions for verification. Matplotlib generates benchmark plots, and openpyxl is used when re-extracting the original published measurement workbooks. These are testing and evaluation tools outside the runtime dependency set unless explicitly installed for those tasks.

## Where the protocol is implemented

| Source | Responsibility |
|---|---|
| [scp/wire.py](scp/wire.py) | Canonical JSON, content hashes, event signing, public-key checks and signature verification. |
| [scp/core.py](scp/core.py) | The ledger, identity checks, claim and evidence references, forecast eligibility, reviews, resolutions, correlation grouping and reputation. |
| [scp/store.py](scp/store.py) | Enrollment, revocation, transaction boundaries, journal persistence, ordered replay and derived claim/reputation queries. |
| [scp/api.py](scp/api.py) | The public HTTP API, request-size and JSON constraints, member/admin credentials and error responses. |
| [db/001_schema.sql](db/001_schema.sql) and [db/init.sh](db/init.sh) | Schema initialization, constraints and limited privileges for the runtime database role. |
| [deploy/nginx.conf](deploy/nginx.conf) | TLS, reverse proxy, request limits and network-facing timeouts. |
| [scp/profiles/](scp/profiles/) | Optional validation of discipline-specific claim contexts and observations. |
| [scp/quantities.py](scp/quantities.py), [scp/graph.py](scp/graph.py), [scp/plans.py](scp/plans.py) | Optional exact quantities, dependency graphs and conditional resource/fact workflow checking. |

The last two entries are scientific representation and validation helpers. Applications can use them when applicable. They do not define the generic voting algorithm.

## PostgreSQL as the source of truth

The service uses a dedicated `scp` schema (version 2). The principal tables are:

| Table | Contents |
|---|---|
| `scp.agents` | Signer ID, unique public key, control group, role assignments, starting domain reputations and enrollment proof. |
| `scp.events` | Original canonical envelope, event ID, result ID, signer, signer sequence, event kind, journal position and server receipt time. |
| `scp.revocations` | Permanently revoked signer, last accepted sequence and revocation time. |
| `scp.schema_version` | Expected schema version for readiness checks. |

A forecast submission is processed as follows:

1. The client signs the canonical event with its private key and transmits the signed envelope to the API.
2. The API checks access credentials when enabled and validates the request's size and JSON structure.
3. The store starts a database transaction and takes a transaction-scoped advisory lock. Enrollment, revocation and event submissions share this lock.
4. If the exact event has already been accepted, the service returns its existing receipt. Otherwise it reconstructs the ledger by validating registry proofs and replaying stored envelopes in journal order, then checks the new event against that state.
5. The store inserts the accepted event, returning its identifiers and journal position. A rejected write does not commit a new event or consume a signer sequence.

Unique constraints enforce one public key per identity and prevent duplicate event IDs and competing events at the same signer sequence. The application runtime role has SELECT and INSERT permissions on the registry, revocations and journal, with no UPDATE or DELETE permission on those tables.

Claim and reputation reads reconstruct state under a consistent, read-only database snapshot. Live scores are calculated from the accepted history, including the current reputation of voters, while the pre-disclosure assessment and resolution records are reconstructed deterministically. PostgreSQL stores the signed source events rather than mutable reputation totals. The named Docker volume retains the data when the containers are recreated.

This design favors auditability and predictable ordering. Full journal replay and serialized writes limit throughput as data grows. The database administrator remains trusted, and privileged database modification is outside the append-only guarantee of the application role. External artifact bytes stay outside the SCP journal.

## Network access, identity and authority

These controls serve different purposes.

| Control | Purpose |
|---|---|
| HTTPS via Nginx | Protect requests and responses in transit between a client and the gateway, when a trusted certificate is configured. |
| Member/admin bearer credentials | Authorize access to the shared workspace. Administrative actions such as enrollment and revocation require the administrator credential. |
| Ed25519 signatures | Authenticate the author and integrity of a signed event independently of its transport connection. |
| Operator-approved registry and roles | Bind keys to identities and control groups, and restrict evidence submission, review and adjudication to authorized actors. |
| Sequence numbers and event IDs | Reject out-of-order or competing events and make exact retries idempotent. |

Nginx also enforces the configured request body size, per-IP request and connection limits, and timeouts. The API independently enforces its own message-size and strict JSON rules. Access-token checks occur in the application. Private signing keys remain with the clients. For remote deployment, the operator must provide a trusted TLS certificate, protect credentials and configure access appropriately.

A digital signature certifies the signed bytes and their key holder. It does not certify institutional affiliation, independence of the evidence or the scientific truth of a claim. The operator and independent evidence reviewers remain part of the trust model.

## Verification and operation

[GitHub Actions](.github/workflows/ci.yml) builds and runs the test suite, including real PostgreSQL integration tests, benchmark checks, signed workflows, recovery after container recreation, and the HTTPS gateway and access-control tests. The [test report](TEST_REPORT.md) records verified results. The [deployment guide](DEPLOYMENT.md) supplies actual startup commands, API examples and operational guidance.

The reference deployment is a shared service with one authoritative database and an operator-administered registry. There is no distributed replication protocol, Byzantine agreement, independent artifact store, automatic affiliation verification or per-user document visibility policy. The architecture can be extended as deployment needs arise, but those capabilities are outside the current implementation.
