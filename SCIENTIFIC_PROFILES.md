# Extending SCP across the natural sciences

**SCP service v0.4.0; optional profiled wire format `scp-0.2`.**

The ledger is a common substrate, not a chemistry engine. Scientific domains are trusted, versioned validation adapters; the same identity, event ordering, signature verification, evidence independence, transaction, reputation and consensus mechanisms serve every discipline.

## Layer boundaries

| Layer | Implementation | Discipline-specific? |
|---|---|---|
| Canonical representation and Ed25519 envelopes | `scp/wire.py` | No |
| Scientific claim/evidence event model, registry, review and reputation | `scp/core.py` | No |
| Profile discovery and validation interface | `scp/profiles/base.py` | Extension boundary |
| Shared scalar measurement representation and exact interval evaluation | `scp/profiles/measurement.py` | Reusable across domains |
| Material, specimen and apparatus profiles | `scp/profiles/{chemistry,biology,experimental_physics}.py` | Yes |
| Durable transactional journal | `scp/store.py`, PostgreSQL | No |
| HTTP transport | `scp/api.py` | No |
| Future domain-specific planners, solvers, ontologies, instrumentation, artifact verifiers | External adapters | Yes; not implemented |

```text
                Scientific applications
    Chemistry         Biology        Experimental physics
         |               |                    |
         +---------- versioned profiles ------+
                         |
              Shared representation/validation
                         |
       Signed claims · evidence · reviews · reputation
                         |
             Append-only transactional ledger
                         |
                     PostgreSQL
```

## Built-in profiles

All four profiles implement a scalar threshold proposition: a specified observable, measured on a specified subject under a declared context, satisfies a comparison with a threshold. The formal context, rather than the display text `predicate`, is the proposition checked by these validators.

| Versioned profile ID | Domain (reputation prior scope) | Subject kind | Required discipline metadata |
|---|---|---|---|
| `generic.measurement@1` | `measurement` | any named kind | empty object |
| `chemistry.measurement@1` | `chemistry` | `material` | `batch_ref`, `identity_ref` |
| `biology.measurement@1` | `biology` | `specimen` | `sample_type`, `assay_ref` |
| `experimental-physics.measurement@1` | `experimental_physics` | `physical_system` | `instrument_ref`, `calibration_ref` |

These narrow examples validate reference fields and numerical consistency, not chemical identity, biological taxonomy, apparatus calibration, or scientific correctness. A profile can be qualitative or use another scientific representation; the consensus core is not tied to scalar measurements.

Service v0.4 adds `@2` versions of these four measurement profiles using a content-addressed linear unit registry. They retain the same subject/observable/acceptance metadata plus `context.unit_registry`, and can compare compatible observation units through exact rational conversion. Legacy `@1` profiles and reputation remain distinct. See [shared scientific foundations](FOUNDATIONS.md).

## Shared claim context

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

## Shared observation and three-way evidence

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

## Adding a different representation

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

## Backward compatibility and trust boundaries

- Legacy `scp-0.1` claims and events retain their original payloads, IDs, and scientific consensus/reputation semantics. Legacy arbitrary context is still accepted for backward compatibility, but is explicitly unprofiled.
- `scp-0.2` requires a known domain profile bound to the claim's signed context. A profiled claim ID hashes the version and payload, so it cannot collide with an unprofiled claim of the same payload. All forecasts, evidence, reviews and resolutions for a claim must use that claim's wire version; an older envelope cannot bypass the profile.
- Domain-specific institutional priors remain bounded by the core policy. Earned reputation for a profiled claim is scoped to its exact profile ID; legacy and other profile histories do **not** transfer automatically. Even newer profile versions start with the appropriate domain prior, not old earned credits. A production system could later define explicitly reviewed cross-profile transfer rules.
- The consensus score remains a reputation-weighted assessment of a specified proposition, not verified scientific truth.
- The existing PostgreSQL schema stores complete signed envelopes in the journal. Both wire versions can coexist; no per-discipline tables, migration, or separate voting code is needed.

## End-to-end demonstrations

Run only on a disposable deployment:

```sh
curl http://127.0.0.1:8000/v1/profiles
python -m scripts.demo_api --profile chemistry.measurement@1
python -m scripts.demo_api --profile biology.measurement@1
python -m scripts.demo_api --profile experimental-physics.measurement@1
```

Query a typed agent reputation with `GET /v1/agents/{signer}/reputation?domain=chemistry&profile=chemistry.measurement%401`. Omit `profile` for the legacy domain score. The claim endpoint includes its wire version and profile ID. Running the demo without a profile uses the original wire format.

## Future extensions

A planner/verifier for a particular field can consume typed claims and attach new profile-specific evidence or certificate objects. The domain-neutral resource/fact certificate checker in [FOUNDATIONS.md](FOUNDATIONS.md) provides a first finite serial witness interface; richer state-transition certificates and planners could support a chemical synthesis planner, biological experimental constraints or experimental apparatus design. Keep solvers and external measurements separate from consensus, and treat proof of modeled constraints as different from empirical feasibility. These are interface directions, not implemented planners or verified physical experiments.
