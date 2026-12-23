# Scientific profiles: extension architecture and compatibility contract

**Service v0.6.0 · signed wire format `scp-0.2` · declarative format `scp-structured-profile-1`.**

The built-in [synthesis route adapter](ROUTES.md) uses a Python validator for linked material references and a fixed binary ballot in the ledger. It has no declarative manifest.

SCP is domain-neutral scientific evidence infrastructure. It does not claim
to implement the scientific semantics of chemistry, biology or physics. A
discipline supplies reviewed representations, methods, units, observation
schemas and evaluation rules; the protocol provides shared signed records,
independent review, consensus, reputation and replay.

## Architecture

| Boundary | Implementation | Responsibility |
|---|---|---|
| Signed wire | `scp/wire.py` | Canonical representation, hashes and signatures |
| Scientific evidence protocol | `scp/core.py` | Ordering, roles, review, independence, reputation, consensus |
| Profile registry | `scp/profiles/base.py` | Exact version discovery and trusted adapter selection |
| Declarative contract interpreter | `scp/profiles/contracts.py` | Bounded schema, typed observations, exact units, three-valued evaluation |
| Conditional workflow checker | `scp/plans.py` | Declared resource and fact conditions, not physical feasibility |
| Durable service | `scp/store.py`, `scp/api.py` | Shared transactional storage, authorization and HTTP |

The contract runs identically for local ledger use, PostgreSQL replay and API
submission. It cannot alter roles, signatures, provenance grouping,
reputation formulas, ordering or consensus thresholds. Domain code is not
executed from a remote or signed event. Manifest installation is an operator
decision, not a vote or proof of scientific validity.

## 1. Data-only contract format

A profile is a bounded local JSON manifest containing exactly:

| Field | Meaning |
|---|---|
| `format` | `scp-structured-profile-1`; immutable interpreter semantics |
| `profile_id` | Unique `namespace.name@positive-version` |
| `domain` | Reputation prior scope, declared by the operator |
| `description` | Human-readable purpose and limitations |
| `unit_registry` | SHA-256 of the exact unit registry manifest |
| `parameters` | Declared types of required claim parameters |
| `observations` | Declared types of required observed values |
| `rule` | Typed, deterministic Boolean proposition over these fields |

This is a small purpose-built schema language, not unrestricted JSON Schema,
Python, or an expression evaluation engine. Unknown, missing or duplicate
fields, unknown types/operators, incompatible units and invalid reference
scopes fail closed. No dynamic imports, external references, scripts,
network lookups or general-purpose arithmetic are allowed by the interpreter.
A file is limited to 64 KiB, 64 fields per schema, 128 rule nodes, depth 12,
and 16 operands per logical node. At most 128 external manifests can be
installed at once. The existing HTTP body/depth limits also apply.

### Field declarations

| Type | Declaration | Claim parameter | Observation |
|---|---|---|---|
| Exact quantity | `{"kind":"quantity","unit":"g"}` | `{"value":"5","unit":"g"}` | `{"lower":"4900","upper":"5100","unit":"mg"}` |
| Categorical | `{"kind":"enum","choices":["A","B"]}` | `"A"` | `"B"` or null |
| Boolean | `{"kind":"boolean"}` | true/false | true/false or null |
| Opaque reference | `{"kind":"reference"}` | Named reference string | Named reference string or null |

Numerical values are bounded decimal/rational strings, converted exactly
between compatible registered units. An observation quantity is a closed
interval, including point intervals. It is not automatically a statistically
calibrated confidence interval. Every declared parameter and observation
field must be present, but any observed field may be explicitly null
(unknown). Unknown is not false, zero, an empty string or missing evidence.

References are typed opaque identifiers. Validating their lexical type or
equality does not verify an ontology, artifact existence, sample identity,
institutional origin or method applicability. These require trusted
domain/institutional review.

### Proposition language

A comparison has `op` and `left`/`right` operands. Each operand is
`{"scope":"parameter"|"observation","field":"field_name"}`.
At least one operand must be an observation, and the two references must
be distinct. Quantities support `ge,gt,le,lt,eq,ne` with dimensionally
compatible units. Non-quantities support equality/inequality only;
categorical comparisons require identical choice domains.

Logical nodes `{"op":"all"|"any","args":[... ]}` have 2–16 child rules.
Negation is `{"op":"not","arg":...}`. Evaluation is three-valued:

- **support:** the declared rule is guaranteed true under the model.
- **oppose:** the declared rule is guaranteed false under the model.
- **inconclusive:** the given intervals/unknown fields do not establish either.

For intervals `L=[l,u]` and `R=[a,b]`, `L >= R` supports if
`l >= b`, opposes if `u < a`, otherwise is inconclusive. Equality
supports only for equal point intervals and opposes for disjoint intervals.
AND/OR/NOT use strong Kleene three-valued semantics. Treating interval
operands independently is conservative: correlations and shared variables
may make an inconclusive result provable using a richer representation.
No probability distribution or statistical independence is inferred.
The semantics establish logical consistency of a declared model, not that
the observation was physically generated or that the model is scientifically
adequate.

## 2. Signed claim and observation contracts

The reference manifest
[`generic.quality-gate@1`](scp/profiles/manifests/generic.quality-gate@1.json)
checks a conjunction of two different unit-aware quantities and a Boolean
condition. Its concrete numbers are entirely synthetic and not a scientific
domain model.

A claim's signed context has exactly:

```json
{
  "profile": "generic.quality-gate@1",
  "profile_digest": "<SHA-256 of canonical profile manifest>",
  "subject_ref": "synthetic:reference-object",
  "method_ref": "illustrative-check-v1",
  "parameters": {
    "minimum_mass": {"value":"5","unit":"g"},
    "maximum_duration": {"value":"60","unit":"s"},
    "required_check": true
  }
}
```

An empirical observation must include the signed claim's context digest,
matching subject and method references, and all observed values:

```json
{
  "context_sha256": "<SHA-256 of canonical signed context>",
  "subject_ref": "synthetic:reference-object",
  "method_ref": "illustrative-check-v1",
  "values": {
    "measured_mass": {"lower":"5500","upper":"6500","unit":"mg"},
    "elapsed_time": {"lower":"1/4","upper":"1/2","unit":"min"},
    "check_passed": true
  }
}
```

The derived outcome is support. The actual ledger verifies the event
signature, profile manifest binding, claim context, observation scope,
field types, rule and declared outcome. The evidence artifact and lineage
are still independently reviewed by a curator; unknown/inconclusive records
are retained without manufacturing support. Empirical evidence cannot omit
the typed observation. Non-empirical evidence may be untyped, but does not
establish experimental replication under the core policy.

The top-level human-readable `predicate` field is not executable; the
manifest rule and signed parameters are the formal proposition. A human
description does not override them.

## 3. Installing and discovering a profile pack

An institution can implement a new bounded representation entirely as a
local JSON file. For installation, review its scientific meaning and
validate it against the contract interpreter:

```sh
python -m scripts.profile_contract examples/profile-packs/example.classification@1.json --fixture examples/profile-fixtures/classification.json
```

The example is deliberately categorical and includes an opaque reference
comparison. It does not require scalar measurement fields, and no scientific
discipline is claimed. The command verifies the manifest, prints its digest
and (optionally) evaluates a supplied synthetic fixture without writing
to a database.

Copy reviewed manifests to a dedicated read-only directory (retain all
historical versions). The server loads only local `.json` files at startup.
Invalid, missing directory or duplicate IDs fail startup; a directory may be
empty. There is no endpoint for installing manifests and no remote network
access or hot reload. To mount a pack in a **disposable** Compose stack:

```sh
export SCP_PROFILE_PACK_DIR=./examples/profile-packs
docker compose -f compose.yaml -f compose.profiles.yaml up -d --build --wait
curl http://127.0.0.1:8000/v1/profiles
curl http://127.0.0.1:8000/v1/profiles/example.classification@1
python -m scripts.demo_api --profile example.classification@1 --contract-fixture examples/profile-fixtures/classification.json
```

For a private HTTPS workspace include `-f compose.https.yaml` in the
same Compose invocations, and use the HTTPS client settings in
[DEPLOYMENT.md](DEPLOYMENT.md). The example demo invents identities and
observations and persists them; never run it against an actual research
database. For non-Compose deployments configure `SCP_PROFILE_DIR` to the
approved local directory. Trusted Python applications can instantiate
`default_profiles(directory)` and inject the resulting registry into
`Ledger` or `PostgresStore`.

List discovery returns profile IDs, domain and description. Declarative
profiles additionally publish `format` and `profile_digest`. The per-profile
endpoint publishes the entire manifest for independent validation; historical
Python adapters return `manifest: null`. Clients should recompute the digest
and compare it with the selected manifest before signing a new claim.

## 4. Version lifecycle and replay

- A manifest's canonical SHA-256 includes its format, domain, ID, description,
  schema, rule and unit-registry digest. Any alteration, including a description
  change, changes its identity. A profile ID and content must be managed
  immutably; publish a new version for any change.
- The claim pins both the logical ID and exact manifest digest. An operator
  cannot silently reinterpret an already signed claim under an edited manifest.
  Missing profiles, changed content and incompatible domain bindings fail
  closed on historical journal replay.
- Keep every used manifest and corresponding interpreter and unit registry
  version in backed-up deployment configuration. Restore those artifacts
  before replaying the ledger; backing up only PostgreSQL is insufficient.
  Changing a registry definition also requires an explicitly new version.
- New earned reputation histories remain isolated per profile ID. Existing
  bounded domain priors still apply. No unreviewed transfer of reputation
  across representations or versions is performed.
- SHA-256 commits to content, not an author's identity, scientific accuracy
  or a profile's institutional approval. Namespace ownership and approval
  policy are local administrative responsibilities.

## 5. Beyond this initial declarative representation

A genuinely different representation (e.g., a domain-specific causal graph,
structured proof object, relational observation or probabilistic model) may
need a new versioned interpreter or a trusted code adapter. The existing
`ScientificProfile` protocol remains the extension boundary; this first
contract is not a universal scientific ontology or theorem language.

Before promoting any domain integration as supported:

1. Specify its scientific entities/identifiers, methods, units, observation
   semantics and explicit epistemic assumptions with domain experts.
2. Publish a versioned contract and conformance fixtures, including valid,
   malformed, contradictory and incomplete observations.
3. Evaluate on representative, legitimately sourced scientific data;
   distinguish numerical/model checking from empirical validation.
4. Include reproducible deployment and historical replay tests, documented
   profile ownership/version policy, and independent review of scientific
   meaning and data provenance.

Current limitations include the small exact linear unit registry (no
automatic lookup of dimension definitions, affine units or general unit
expression parsing), bounded propositional field comparisons, no inference
over scientific ontologies or correlations, and no solver/lab execution.
A trusted custom unit registry can be passed to `StructuredProfile` in
Python; the default manifest loader uses the pinned built-in registry.
A future format must preserve old interpreters and registries.

## 6. Historical scalar measurement profiles (compatibility only)

The following are narrow reference adapters retained so existing signed
journal data and published evaluations continue to replay unchanged. They
are not independent scientific engines.

### Historical profile identifiers

All four profiles implement a scalar threshold proposition: a specified observable, measured on a specified subject under a declared context, satisfies a comparison with a threshold. The formal context, rather than the display text `predicate`, is the proposition checked by these validators.

| Versioned profile ID | Domain (reputation prior scope) | Subject kind | Required discipline metadata |
|---|---|---|---|
| `generic.measurement@1` | `measurement` | any named kind | empty object |
| `chemistry.measurement@1` | `chemistry` | `material` | `batch_ref`, `identity_ref` |
| `biology.measurement@1` | `biology` | `specimen` | `sample_type`, `assay_ref` |
| `experimental-physics.measurement@1` | `experimental_physics` | `physical_system` | `instrument_ref`, `calibration_ref` |

These narrow examples validate reference fields and numerical consistency, not chemical identity, biological taxonomy, apparatus calibration, or scientific correctness. A profile can be qualitative or use another scientific representation; the consensus core is not tied to scalar measurements.

Service v0.4 adds `@2` versions of these four measurement profiles using a content-addressed linear unit registry. They retain the same subject/observable/acceptance metadata plus `context.unit_registry`, and can compare compatible observation units through exact rational conversion. Legacy `@1` profiles and reputation remain distinct. See [shared scientific foundations](FOUNDATIONS.md).

### Historical claim context

A concrete synthetic chemistry claim payload:

```json
{
  "domain": "chemistry",
  "predicate": "Synthetic material mass meets threshold",
  "context": {
    "profile": "chemistry.measurement@1",
    "subject": {"id": "synthetic:specimen-A", "kind": "material"},
    "observable": {"id": "observable:mass", "unit": "g", "method_id": "synthetic-method"},
    "acceptance": {"op": "ge", "target": "5"},
    "conditions": {"synthetic": true},
    "discipline": {
      "batch_ref": "synthetic-batch",
      "identity_ref": "synthetic-material"
    }
  }
}
```

The same common fields serve a biological observable or a physics instrument reading; the discipline-specific metadata changes. In @1, identifiers and unit labels are opaque strings compared exactly. The @2 extension converts explicitly registered compatible linear units; ontology validation remains out of scope. Exact bounded decimal **strings**, not binary floating-point numbers, describe quantities. `conditions` is canonically hashed as part of the context; publishing a new condition, method, threshold, subject or profile creates a distinct proposition. The data does not prove that conditions were physically maintained.

### Historical observation representation

A profiled evidence event includes an `observation` in addition to the original evidence provenance, artifact digest, lineage and declared outcome. For measurement profiles a non-null observation is:

```json
{
  "context_sha256": "<SHA-256 of the canonical signed claim context>",
  "subject_id": "synthetic:specimen-A",
  "observable_id": "observable:mass",
  "method_id": "synthetic-method",
  "unit": "g",
  "value": "6",
  "lower": "5",
  "upper": "7"
}
```

A signed context digest and exact subject/observable/method/unit matching prevent accidental or syntactic misbinding. An independent curator must still check the actual artifact, experimental scope, provenance and method applicability; the digest is not proof of authenticity or measurement accuracy. The interval is a declared closed uncertainty interval, not automatically a confidence interval or calibrated probability.

For `ge` with threshold 5, the interval [5, 7] supports the proposition; [3, 4] opposes it; [4, 6] is **inconclusive**. The common validator implements `ge`, `gt`, `le`, and `lt`, rejects a reversed interval or an estimate outside it, and rejects outcomes inconsistent with the interval. Inconclusive empirical records can be retained and independently reviewed. They cannot by themselves establish replication, contest a claim, or adjudicate a forecast. Shared-lineage/control-group correlation still applies even when an inconclusive record links other evidence.

Scientific validity is deliberately distinct from logical consistency of declared inputs. Nothing here supplies reaction conditions, experimental procedures, ethical or safety authorization, laboratory execution, or verified physical results.


## 7. Trusted code adapters and legacy compatibility

### Python interface (advanced local extensions)

Use the `ScientificProfile` interface (a structural Python protocol): a unique versioned `profile_id`, `domain`, description, and two deterministic hooks.

```python
from dataclasses import dataclass
from scp.profiles import default_profiles
from scp.wire import require

@dataclass(frozen=True)
class CategoryProfile:
    profile_id: str = "geology.category@1"
    domain: str = "geology"
    description: str = "Synthetic category classification"

    def validate_claim(self, context):
        require(set(context) == {"profile", "expected_category"}, "bad context")
        require(context["expected_category"] in ("A", "B"), "invalid category")

    def validate_evidence(self, context, kind, outcome, observation):
        require(type(observation) is dict and set(observation) == {"category"}, "bad observation")
        category = observation["category"]
        require(category in ("A", "B", "unknown"), "invalid category")
        expected = ("inconclusive" if category == "unknown"
                    else "support" if category == context["expected_category"]
                    else "oppose")
        require(outcome == expected, "outcome disagrees with observation")

profiles = default_profiles().extended(CategoryProfile())
```

A local operator can inject this registry into `Ledger(registry, profiles=profiles)` or `PostgresStore(dsn, profiles=profiles)`. Use `create_app(store=store, admin_token=token)` with that store if building a custom API service. No runtime remote plugin download, arbitrary executable code from events or database schema change is required. A new specialized measurement profile can instead reuse `MeasurementProfile` with a unique ID, domain, subject kind and reference fields. For complex structures (graphs, categorical or relational facts) implement a new adapter rather than modifying the consensus state machine.

Profile validators must be pure and deterministic, with no network I/O, external mutable state, random numbers, time dependence or side effects. The ledger passes detached canonical copies of claim context/observation. Adapters execute as trusted deployment code, not sandboxed untrusted plugins. Adapters should raise `ProtocolError` using `require` for invalid data. Profile version semantics must remain immutable; changing them requires a new ID. Ship the same versions on all verifiers, and retain old adapters for journal replay. Unknown IDs or a domain mismatch are rejected; a persisted ledger that references a missing profile fails closed on replay. This is a versioning contract, not a cryptographic attestation or automatic sandbox of adapter implementations.

### Backward compatibility and trust boundaries

- Legacy `scp-0.1` claims and events retain their original payloads, IDs, and scientific consensus/reputation semantics. Legacy arbitrary context is still accepted for backward compatibility, but is explicitly unprofiled.
- `scp-0.2` requires a known domain profile bound to the claim's signed context. A profiled claim ID hashes the version and payload, so it cannot collide with an unprofiled claim of the same payload. All forecasts, evidence, reviews and resolutions for a claim must use that claim's wire version; an older envelope cannot bypass the profile.
- Domain-specific institutional priors remain bounded by the core policy. Earned reputation for a profiled claim is scoped to its exact profile ID; legacy and other profile histories do **not** transfer automatically. Even newer profile versions start with the appropriate domain prior, not old earned credits. A production system could later define explicitly reviewed cross-profile transfer rules.
- The consensus score remains a reputation-weighted assessment of a specified proposition, not verified scientific truth.
- The existing PostgreSQL schema stores complete signed envelopes in the journal. Both wire versions can coexist; no per-discipline tables, migration, or separate voting code is needed.


Legacy unprofiled and scalar events are still accepted for compatibility; restricting a deployment to reviewed contract IDs is a separate policy control not implemented here. The declarative contract is the preferred extension path for its supported
types. The older structural Python adapter interface is more flexible but
not content-attested automatically; deployment operators must preserve and
review its implementation. Arbitrary untrusted Python is never loaded.

## 8. Verification

The conformance suite tests manifest loading and immutability, hash binding,
unknown fields, type and dimension errors, bounded rule syntax, all six
interval comparisons against an exhaustive small model, categorical and
logical rules, unknown and contradictory observations, context binding,
independent evidence review, and retained-version replay. CI additionally
installs a separate JSON pack into Docker, discovers its manifest and runs
signed workflows through PostgreSQL and the HTTPS gateway. These are
software/model-validation tests, not demonstrations of real chemical,
biological or physical validity.
