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
| resolution | `claim_id`, `outcome`, `evidence_id` | Boolean outcome; existing reviewed empirical evidence for same claim reflecting outcome; resolver and evidence producer independent from each other and all forecasting groups; one resolution per claim. |

Claim and evidence IDs include no personal data unless explicitly included in supplied canonical payload. Production systems should avoid personal identifiers in public payloads and use privacy-preserving access controls. Hashes do not anonymize low-entropy private data.
