# SCP v0.1 wire format

All signed objects are UTF-8 JSON. Canonical bytes: JSON with sorted object keys, compact separators, Unicode characters unescaped and no floats (use integers or exact decimal strings), no NaN, and string keys only. This is a deliberately restricted Python reference encoding, not a claim of interoperability with full RFC 8785. A production wire standard MUST specify strict duplicate-key rejection at parsing, Unicode handling, message size and identifier limits, and canonicalization test vectors across languages.

Envelope: `{version: "scp-0.1", signer: string, seq: positive integer, kind: string, payload: object, signature: hex Ed25519 signature}`. The signature covers canonical bytes of all fields except signature. The event ID is SHA-256 of the full canonical envelope. The preconfigured public-key registry associates signer IDs with affiliation/control group, roles, and per-domain prior in basis points (4000..7000). Default prior: 5000. Example IDs are fictional.

Payloads (all required fields; no extra keys):

| Kind | Fields | Constraints |
|---|---|---|
| claim | `domain`, `predicate`, `context` | Content ID is SHA-256 of canonical payload. Domain and predicate nonempty, context object. Claim state binds to the context (include threshold, units and measurement conditions as appropriate). |
| forecast | `claim_id`, `p_bps`, `evidence_ids` | Existing claim; 0..10000 integer, one per signer per claim; evidence must exist and belong to that claim. Empty evidence is allowed and means a forecast with no declared evidence. |
| evidence | `claim_id`, `kind`, `outcome`, `artifact_sha256`, `roots` | Existing claim; `empirical`, `simulation` or `literature`; outcome `support` or `oppose`; artifact digest lower-case 64 hex; nonempty list of root identifiers (checked by curator externally). Producer must have evidence role. The artifact digest is always treated as an additional root. |
| review | `evidence_id`, `accept` | Existing evidence; one review in v0.1; authorized curator with different control group from producer. Accept attests context applicability, artifact accessibility and provenance review; actual review occurs outside the program. |
| resolution | `claim_id`, `outcome`, `evidence_id` | Boolean outcome; existing reviewed empirical evidence for same claim reflecting outcome; resolver, evidence producer and curator in three distinct control groups, independent of all prospective forecasting groups; one resolution per claim. |

Claim and evidence IDs include no personal data unless explicitly included in supplied canonical payload. Production systems should avoid personal identifiers in public payloads and use privacy-preserving access controls. Hashes do not anonymize low-entropy private data.

## HTTP service v0.2 restrictions

The PostgreSQL service keeps the `scp-0.1` signed format unchanged and rejects duplicate JSON keys, floating point literals, non-finite numbers, unpaired Unicode surrogates, values outside signed 64-bit integer bounds, requests/canonical envelopes over 64 KiB, and nested values deeper than 32. The registry accepts ASCII signer/control-group IDs of 1–128 characters (alphanumeric first, followed by alphanumeric, underscore, dash, period, or colon). The service's admin-only enrollment request is `{signer,public_key,control_group,roles,prior_bps,proof}` with a lowercase 64-hex-character Ed25519 public key. The lowercase 128-hex-character Ed25519 proof signs the canonical object `{"type":"scp.enrollment.v1","registration":{signer,public_key,control_group,roles,prior_bps}}` (sort the roles first). Use `scp.wire.make_enrollment`. Revocation is admin-only and permanently stops new events; accepted envelopes retain their historical meaning. Enrollment is idempotent for the same normalized data, and no existing identity can be replaced. The HTTP transport recognizes an exact identical accepted envelope as an idempotent retry. See [deployment guide](DEPLOYMENT.md) for endpoints and error codes.


## Profiled wire version scp-0.2

The service accepts both `scp-0.1` and `scp-0.2`. Envelope fields, canonical bytes, signature scheme, event IDs, global per-signer ordering and existing role permissions are unchanged. `make_event(..., version=PROFILE_VERSION)` opts into v0.2; the default remains v0.1 for legacy clients.

- Claim payload remains `{domain,predicate,context}`. A v0.2 claim MUST identify a supported immutable profile in `context.profile` and satisfy that profile's validation rules. Its ID is SHA-256 of canonical JSON `{"version":"scp-0.2","claim":<payload>}`, not the legacy hash of the payload alone.
- Every subsequent event for that claim (including evidence reviews) MUST use the same wire version. Version mismatch is rejected even if the signature is valid.
- v0.2 evidence has the original fields plus mandatory `observation` (object or null, with exact schema and admissibility defined by the profile). Its `outcome` is `support`, `oppose`, or `inconclusive`. The adapter validates the declared outcome against its representation. Built-in measurement profiles require a typed observation for empirical evidence.
- Forecast, review and resolution payloads remain unchanged. Inconclusive evidence does not, by itself, support or oppose a claim and is never admissible as a binary resolution basis. Correlated empirical records, including inconclusive ones, still form lineage/control-group components.
- Profile-specific earned credit is separate from legacy domain scores and from other profile IDs. Domain-level bounded institutional priors are reused. Claim responses expose `wire_version` and `profile_id`; the reputation endpoint accepts an optional profile selector.
- Profile registry details and typed context/observation examples are defined in [SCIENTIFIC_PROFILES.md](SCIENTIFIC_PROFILES.md). Unknown profile IDs fail closed. Historical v0.1 records are never reinterpreted as profiled records, even if their arbitrary context happens to contain a profile field.


### Unit-aware profile extension (service v0.4)

The existing wire versions remain unchanged. The new measurement profile IDs ending in `@2` add a mandatory `context.unit_registry` field whose value is the SHA-256 of the explicit unit manifest. The profile interprets thresholds and measurement bounds as bounded exact decimal/rational strings, checks unit dimensions and performs exact linear conversion before deciding an evidence outcome. Old `@1` profiles preserve their exact string unit-equality semantics. See [FOUNDATIONS.md](FOUNDATIONS.md). A conditional resource/fact plan report is not an SCP event and does not change or extend the signed event envelope.

Service v0.4.2 uses schema version 2 and a tightened reputation-credit policy. A decisive empirical report closes prospective credit at its first accepted journal position, before curator review. Later votes before resolution are visible retrospective assessments but receive no reputation credit; see [authentication and voting](AUTHENTICATION_AND_VOTING.md). Event signatures and claim IDs are unchanged. No automatic migration from schema 1 is provided.
