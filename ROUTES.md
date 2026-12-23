# Publish and vote on synthesis routes

Every proposal asks one question.

> Can an independent lab reproduce this route and meet the target specification?

Users may support both routes, oppose both or abstain. The score is the
weighted share of support. It cannot establish chemical feasibility, safety
or a probability of success.

## Try it locally

Start the [local service](README.md#run-it) and install the host dependencies
with `python -m pip install -r requirements.txt`. Use a disposable instance for
this example. The journal retains the signed events.

The commands below simulate four users on one machine. In practice each user
runs `keygen` privately, keeps the unencrypted .key file outside the repository
and gives only the .pub file to the administrator. The administrator checks
affiliation, assigns all accounts under common control to the same group and
chooses the initial chemistry weight. A lab name alone grants no privileges.

```sh
keys=$(mktemp -d)
for name in lab-a lab-b institute independent; do
  python -m scripts.routes keygen "$name" "$keys/$name.key" > "$keys/$name.pub"
done

# Administrator only
python -m scripts.routes enroll "$keys/lab-a.pub" --group lab-a
python -m scripts.routes enroll "$keys/lab-b.pub" --group lab-b
python -m scripts.routes enroll "$keys/institute.pub" --group institute --prior-bps 7000
python -m scripts.routes enroll "$keys/independent.pub" --group independent

# Each lab publishes its own proposal
python -m scripts.routes publish "$keys/lab-a.key" examples/routes/lab-a.json
python -m scripts.routes publish "$keys/lab-b.key" examples/routes/lab-b.json
python -m scripts.routes list --target example:product-P --specification example:product-P/spec-1

# Use the first proposal's claim_id from the list
read -r id
python -m scripts.routes show "$id"
python -m scripts.routes vote "$keys/institute.key" "$id" yes
python -m scripts.routes vote "$keys/independent.key" "$id" no
python -m scripts.routes show "$id"
python -m scripts.routes weight institute
```

For remote use set `SCP_API_URL` and `SCP_ACCESS_TOKEN` as described in
[deployment](DEPLOYMENT.md). Only enrollment requires `SCP_ADMIN_TOKEN`.
Votes are signed and visible to readers of the journal.

## What the record means

[Lab A](examples/routes/lab-a.json) identifies two inputs and one intermediate.
[Lab B](examples/routes/lab-b.json) proposes a different path to the same
product. Both examples use fictional references.

- The JSON file is the claim context for `chemistry.synthesis-route@1`.
  Use the same target ID and specification reference for alternatives.
  Supply versioned source, specification and method references that reviewers
  can retrieve independently. SCP never fetches or interprets these references.
- Each ordered step links one or more named inputs to a fresh output.
  Inputs come from starting materials or earlier steps. Every branch must
  contribute to the target. The format tracks one principal output per step
  and omits quantities, byproducts and inventory accounting.
- The signer identifies the proposer. Identical claims share an ID. A revised
  route or changed source gets a new ID and begins without votes.
- `GET /v1/routes` accepts exact `target` and `specification` filters and
  returns publication order. Pass `next_offset` as `offset` for the next page.
  `GET /v1/claims/{claim_id}` returns the full route and tally. All writes use
  the [existing signed events](WIRE_FORMAT.md).

## How votes affect reliability

A yes or no is a signed forecast of 10000 or 0 basis points. Each signer can
vote once per route. The proposing group cannot vote. The raw counts are
separate from weighted support. Accounts under common control share a weight
capped at the strongest member's reputation. No votes gives a null score.

The administrator can assign 4000 to 7000 basis points. The default is 5000.
With independent weights of 0.70 for yes and 0.50 for no, support is 58.33%.
Only resolved predictions count toward earned reputation for this profile.

    weight = (4 × initial weight + correct votes) / (4 + resolved votes)

If the route misses its specification, the two weights become 0.56 and 0.60
after adjudication. Unresolved proposals use current weights. Resolved routes
retain their pre-resolution score. The result appears separately as `outcome`.

## Recording an external result

The administrator can enroll separate signers with `--role evidence`,
`--role curator` and `--role resolver`. Keep these roles outside the groups
that proposed and voted on the route. The producer must be independent of
the curator and resolver. Use the following commands with actual reviewed
records, replacing the filenames and variables with the relevant values.

```sh
python -m scripts.routes report producer.key "$id" report.pdf study-42 missed
# eid is the report receipt's result_id. Inspect the report before reviewing.
python -m scripts.routes review curator.key "$eid" accept
python -m scripts.routes resolve resolver.key "$id" "$eid" missed
```

The producer supplies a shared lineage identifier for related reports.
The command records a file digest and the declared result. The report stays
with its custodian. The first empirical `met` or `missed` submission closes
voting immediately, even if rejected later, because the result is visible.
An `inconclusive` report leaves voting open. Only an accepted, matching
result can be resolved. Conflicting accepted results block resolution.
Reviewers remain responsible for the evidence and the registry operator
remains responsible for identity and affiliation checks.
