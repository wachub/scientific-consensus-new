# SCP chemistry interchange v1

The unit of exchange is one UTF-8 JSON object. Documents have no server
address, account, signature or database requirement. The two self-contained
JSON Schema 2020-12 files define field names, types, bounds and allowed values.
The graph and identity rules below complete the specification.

## Route · `scp-route-1`

See the [schema](scp/route.schema.json) and [worked example](examples/routes/salt-recovery.json).

| Field | Meaning |
|---|---|
| `author`, `source` | Declared creator and source of this proposal. Prefer a stable, versioned reference. |
| `revises` | Optional ID of an earlier route. Offline validation does not require the earlier file. |
| `target` | Key of the desired material in `materials`. Agree on a common identifier across proposals. |
| `specification` | Acceptance criterion for the target, including a measurement reference where applicable. |
| `product` | ID of the specific output instance to assess. |
| `materials` | Dictionary of material specifications. Each requires a name. Optional identifiers, form, grade, composition and purity describe the intended material. |
| `starting_materials` | Instances present at the beginning. Each has an ID and a material key. |
| `steps` | Ordered transformations, each with a unique step ID, input instance IDs, output instances and a method description. |

An instance can add a batch label, origin and quantity. Two batches may share
a material key. Quantities use a positive decimal string and a unit, for
example `{"value":"12.50","unit":"g"}`. Precision as written is preserved.
Identifiers are labels such as `formula:NaCl`. A formula alone may be
insufficient to identify a substance. Use additional references where needed.

Methods may include equipment, conditions and literature references as lists
of strings. A method reference may carry the SHA-256 of an external document.
Without a content digest a mutable reference can change independently of the
route. No reference is dereferenced by the validator. Omit unknown optional
fields. No balance, unit conversion, chemical equivalence or experimental
validity is inferred.

### Graph rules

1. Register starting instances. Every instance must reference a defined material.
   Instance IDs are unique across the entire route, including outputs.
2. Visit steps in array order. Each input must be available from the start or
   an earlier step. Each instance can be consumed once. Model portions as
   distinct instances or include a split step with several outputs.
3. The product must be an unconsumed output of the target material.
4. Trace backwards from that output. Every step and starting instance must
   contribute. A contributing step may also produce unused side products.
   Every material definition must occur in at least one instance.

Ordering establishes dependencies. It does not specify timing. The same
chemical substance can appear repeatedly under distinct instance IDs.

## Report · `scp-report-1`

See the [schema](scp/report.schema.json) and [synthetic report](examples/reports/lab-c.json).
A report identifies one immutable proposal through `route_id`. The file records
the reporting author, source, the SHA-256 of the original artifact bytes,
one or more shared provenance identifiers in `roots` and optional observations.
Use the same root for reports derived from the same underlying study.

`kind` distinguishes empirical results, literature and simulations. `result`
records whether the author judges the specification `met`, `missed` or
`inconclusive` in that context. Only independent, reviewed empirical results
are eligible for server adjudication. The file alone makes no authenticity
or reliability guarantee. Supply the original artifact separately.

## Encoding and identity

Reject duplicate keys, control characters U+0000 through U+001F within strings,
unpaired surrogates, unknown fields and unrecognized format versions. All
leaves in v1 documents are strings. Validate the schema and graph before
accepting a document. The reference reader limits input to 8 MiB and nesting
to 32 levels. The optional service has a smaller signed request limit.

To compute a document ID, recursively sort object keys by ascending Unicode
code point (v1 keys are ASCII), preserve array order, and write compact JSON
with no spaces between tokens or trailing newline. Escape quotation marks
and backslashes. Write all other characters directly as UTF-8 with no BOM,
normalization or optional escapes. The ID is the lowercase hexadecimal
SHA-256 of those bytes. This identifies the exact document, not equivalent
chemistry. Formatting changes preserve identity. Changing `12.50` to `12.5`
changes identity.

`check` prints the document ID. On a report, `--route` checks the linked
document and `--artifact` checks the original file bytes. Without those flags
only the report itself is checked. `canonical` writes the bytes used for the
ID. Both commands return a nonzero exit code on errors. The installed
`scp-chem` command and `python -m scp` are equivalent.

[Python test vectors](tests/test_format.py) and an [independent JavaScript reader](tests/interop.mjs)
allow implementers to check encoding. The JavaScript reader assumes valid,
already parsed fixtures. It is not a general input validator.
