# Scientific Consensus Protocol (SCP)

**Service v0.5.0 — PostgreSQL-backed research prototype with content-addressed scientific profile contracts (wire v0.1 and v0.2).**

A machine-readable, evidence-backed protocol for cooperative scientific reasoning between AI agents and laboratories. The objective is to make claims auditable, composable and revisable, not to substitute voting for physical validation.

Unlike a theorem prover, SCP distinguishes logical consistency, predictive agreement and experimental evidence. Agents may propose claims, challenge them, attach evidence and receive domain-specific reputation based on externally adjudicated outcomes. An institution can sponsor an agent's identity and initial reputation, but cannot confer truth on its claims.

## Run it

Requires Docker Engine with the Docker Compose plugin and Python 3 on the host.

```sh
python scripts/init_env.py
docker compose up -d --build --wait
```

The API is available on **http://127.0.0.1:8000**, with interactive OpenAPI documentation at **http://127.0.0.1:8000/docs**. A PostgreSQL 16 container stores registry entries and the original signed events in a persistent named volume. The database is not exposed to the host. The bootstrap script generates local secrets, refuses to overwrite an existing `.env`, and does not print them.

```sh
curl http://127.0.0.1:8000/health/ready
docker compose logs -f api
docker compose down       # keeps database volume
```

For a synthetic end-to-end demonstration, install the dependencies on the host (`python -m pip install -r requirements.txt`) and run:

```sh
python -m scripts.demo_api
```

This enrolls new synthetic identities, submits signed claims, forecasts, observations and reviews, then reads the calculated consensus and reputation back from the API. Use only on a test deployment; these synthetic events persist in the database.

## Optional HTTPS and client access control

Local development stays loopback-only. For a private research team, the
optional [Nginx deployment](DEPLOYMENT.md#https-deployment) terminates verified
TLS 1.2/1.3, requires bearer credentials for all scientific endpoints, limits
requests, and removes the backend's direct host port. The administrator token
remains separate from the ordinary client token; signed events are still
verified exactly as before.

On a **local test deployment** (Docker Compose >= 2.24.4 and OpenSSL):

```sh
python scripts/init_env.py              # first time only
python scripts/init_env.py --add-access-token  # existing .env; safe to repeat
python scripts/init_tls.py              # local self-signed test certificate
docker compose -f compose.yaml -f compose.https.yaml up -d --build --wait
curl --cacert tls/fullchain.pem https://127.0.0.1:8443/health/live
```

For real remote use, supply a trusted certificate for your DNS name and
explicitly configure the bind address/port. See the deployment guide for
client commands, certificate renewal and operational requirements. Never
disable certificate verification.

## Scientific representation and extension boundary

SCP defines a common scientific evidence infrastructure, **not a complete model
of any natural science**. Applications own their domain semantics; the signed
ledger, provenance, adjudication, reputation and durable storage do not depend
on a particular discipline.

| Layer | Responsibility |
|---|---|
| Domain model | Scientific entities, methods, observables and meaning of evidence |
| Versioned profile contract | Machine-readable field types, units and observation rules |
| Conditional verification | Deterministic checks over declared quantities, facts and workflows |
| SCP protocol | Signed claims, evidence, independent review, consensus and reputation |
| Persistence and transport | PostgreSQL journal, HTTP and optional HTTPS gateway |

The **data-only profile contract** supports exact quantities with dimension
checking, Boolean and categorical observations, opaque references, explicit
unknown values and bounded composite propositions. A signed claim pins the
canonical SHA-256 digest of its profile manifest; incompatible changes require a
new version, and missing or changed historical contracts fail closed on replay.

Operator-installed JSON manifests are validated and loaded at startup, without
editing the protocol engine, database schema or server image. Clients can
discover the complete contract at `GET /v1/profiles/{profile_id}`; no arbitrary
code from clients or online schema imports are executed.

- [Scientific profile specification and extension guide](SCIENTIFIC_PROFILES.md)
- [Profile contract and reference manifests](scp/profiles/manifests/)
- [Operator-installed example pack](examples/profile-packs/)

The older chemistry, biology and physics measurement adapters are retained for
wire compatibility and benchmark replay. They are narrow scalar-measurement
examples, **not implementations of disciplinary ontologies, experimental
methods or physical laws**. Genuine discipline-specific extensions should be
developed and evaluated against relevant scientific representations and data.

## Shared lower-level foundations

The common substrate now includes exact decimal/rational quantities and a content-addressed unit registry, dependency graphs, known/unknown resource intervals and Boolean facts, and conditional resource-workflow certificates. A plan checker verifies a submitted serial witness, its resource accounting, preconditions, declared conservation groups, invariants and final goals. It does not generate experiments or certify physical feasibility.

The original measurement profiles `@1` are unchanged. New `@2` versions add dimension-compatible unit conversions.

```sh
python -m scripts.demo_plan
python -m scripts.demo_plan --api http://127.0.0.1:8000
curl http://127.0.0.1:8000/v1/units
```

See [scientific foundations and certificates](FOUNDATIONS.md) for semantics, schema, and scope.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health/live`, `/health/ready` | Process and database checks |
| GET | `/v1/profiles` | Installed profiles and declarative manifest digests |
| GET | `/v1/profiles/{profile_id}` | Full declarative contract, or historical adapter descriptor |
| GET | `/v1/units` | Versioned exact-unit registry and hash |
| POST | `/v1/plans/check` | Stateless conditional workflow/certificate check with optional scientific claim references |
| POST | `/v1/agents` | Admin-only immutable public-key enrollment |
| GET | `/v1/agents/{signer}` | Public key, roles, prior and last sequence |
| POST | `/v1/events` | Submit an Ed25519-signed SCP envelope |
| GET | `/v1/events?after=0&limit=100` | Cursor-paginated append-only event history |
| GET | `/v1/claims/{claim_id}` | Scientific claim, consensus and resolution |
| GET | `/v1/agents/{signer}/reputation?domain=measurement` | Domain-specific reputation (optional profile query) |

## Design

```text
Agent (Ed25519 signing key)
           |
           | signed JSON event
           v
    FastAPI / SCP verifier
           |
           | serialized write transaction
           v
    PostgreSQL: immutable registry + signed event journal
           |
           | replay through the same protocol verifier
           v
    Claims, evidence, forecasts, consensus, reputation
```

- All write transactions share a transaction-scoped PostgreSQL advisory lock. Signature and protocol validation, sequence checking and event insertion are performed atomically. Invalid events roll back.
- An exact retry returns the original receipt without consuming another sequence or duplicating a vote. Unique constraints protect event IDs, signer sequences and registered public keys.
- Reads reconstruct the claim/reputation state from one consistent database snapshot. Restarting the API requires no cached state.
- The runtime database role can read and insert, but does not have UPDATE, DELETE, TRUNCATE or schema ownership privileges. Enrollment requires a generated administrator bearer token; event authorship requires Ed25519 signatures.

## Documentation and tests

- [Foundations](FOUNDATIONS.md): quantities, dependency graphs, resource/fact states and conditional certificates.
- [Scientific profiles](SCIENTIFIC_PROFILES.md): shared representation, versioning and extension API.
- [Protocol specification](PROTOCOL.md): scientific semantics, trust, route certificates and threat model.
- [Wire format](WIRE_FORMAT.md): signed envelope and payloads.
- [Deployment guide](DEPLOYMENT.md): API examples, transactions, configuration, limitations and operations.
- [Verification report](TEST_REPORT.md): tests actually run and checks still pending.

```sh
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
python -m scp.demo
```

The PostgreSQL integration tests require a **fresh disposable** PostgreSQL database and a connection URI in `SCP_TEST_DATABASE_URL`; they never target the Compose production volume by default. See the deployment guide.

## Quantitative evaluation

The reproducible [technical evaluation](evaluation/REPORT.md) exercises the
existing signed ledger, correlation-adjusted forecast/reputation mechanism and
conditional workflow checker. It compares four estimators on nine paired
synthetic network scenarios, tests evidence independence, and checks targeted
invalid certificates. The [methodology](evaluation/METHODOLOGY.md),
[raw and summary data / vector figures](evaluation/results/), and
[conference abstract](evaluation/ABSTRACT.md) document positive and negative
results. These are **synthetic software experiments**, not biological
validation or evidence of physical feasibility.

```sh
python -m pip install -r requirements-benchmark.txt
python -m benchmarks.run --quick --out /tmp/scp-benchmark-smoke
python -m benchmarks.run --out evaluation/reproduced
```

### Additional stress evaluation

A [fresh-seed supplementary evaluation](evaluation/STRESS_REPORT.md)
quantifies partial provenance concealment, noisy and selectively reported
experimental outcomes, and held-out calibration transfer (14,400 additional
paired forecast cases). The exploratory calibration map is not part of SCP's
consensus policy. [Supplementary measurements and figures](evaluation/stress_results/)
and a [revised conference abstract](evaluation/ABSTRACT_REVISED.md) are available.

```sh
python -m benchmarks.stress --out evaluation/reproduced/stress
```

## Scope and limitations

PostgreSQL is production-grade open-source infrastructure, but this application is a small **single-authority research service**, not a production-certified or decentralized scientific consensus network. The trust registry is administered centrally, and the API replays the full journal rather than maintaining scalable indexed projections. No real institutional PKI, distributed consensus, chemical feasibility prediction, regulatory controls, or lab execution are implemented. A bounded typed-observation contract interpreter and a domain-neutral serial resource/fact certificate checker are implemented; actual scientific route synthesis, SMT-backed planning, full domain-specific physical feasibility checks and laboratory execution are not.

Deployment defaults to loopback-only HTTP for development. The opt-in Nginx HTTPS profile supplies basic bearer access control, TLS and request/rate controls; remote operation still needs trusted certificate provisioning/renewal, firewall and data-access policy, backups, secret rotation and operational review. Ordinary members of a secured deployment can read all submitted claim and evidence metadata; this is a shared private workspace, not multi-tenant access control. Do not send private or hazardous scientific procedures to an unrestricted deployment. A high consensus score is not scientific proof or authorization to run an experiment.

### Published scientific data case study

The [published-data evaluation](evaluation/EMPIRICAL_CASE_STUDY.md) replays
272 paired OD730 measurements from Mager et al. (2023), across 34 source
workbooks and eight conservative institutional blocks. The case study uses
the actual signed ledger and biology profile, including observed disagreements,
disclosed evidence copies, and retrospective leave-one-block-out aggregation.
It reports the majority baseline's lower Brier loss and the core's
common-uploader over-grouping limitation alongside SCP's disclosed-copy
invariance; the demonstration does not assert true independence, laboratory
endorsement or real-world reputation learning.

```sh
python -m pip install -r requirements-benchmark.txt
python -m benchmarks.empirical --out evaluation/reproduced/empirical
```

See the [pinned source extract](evaluation/empirical_data/),
[complete results](evaluation/empirical_results/), and the
[conference abstract integrating published data](evaluation/ABSTRACT_EMPIRICAL.md).
