# Optional collaboration server

Work with the [offline files](FORMAT.md) first. The server records who
submitted a document and maintains a separate assessment. It never edits
the document. A publisher's verified signing key identifies the submitter.
Attribution in the file remains a claim by that submitter.

## Local trial

Use a fresh, disposable deployment with Docker Compose and Python 3.12.
The following commands add persistent fictional records.
For remote access follow the [HTTPS instructions](DEPLOYMENT.md#https-deployment).

```sh
python -m pip install -r requirements.txt
python scripts/init_env.py
docker compose up -d --build --wait
keys=$(mktemp -d)
for name in lab-a lab-b institute independent producer reviewer judge; do
  python -m scripts.routes keygen "$name" "$keys/$name.key" > "$keys/$name.pub"
done
```

In practice each participant creates their own key and gives the administrator
only the public enrollment file. Keep unencrypted private keys outside the
checkout. The administrator verifies affiliation and assigns all signers
under common control to the same group. The admin token is required only
for enrollment.

```sh
for name in lab-a lab-b independent; do
  python -m scripts.routes enroll "$keys/$name.pub" --group "$name"
done
python -m scripts.routes enroll "$keys/institute.pub" --group institute --prior-bps 7000
python -m scripts.routes enroll "$keys/producer.pub" --group producer --role evidence
python -m scripts.routes enroll "$keys/reviewer.pub" --group reviewer --role curator
python -m scripts.routes enroll "$keys/judge.pub" --group judge --role resolver
```

## Publish and compare

```sh
rid=$(python -m scp check examples/routes/lab-a.json)
python -m scripts.routes publish "$keys/lab-a.key" examples/routes/lab-a.json
python -m scripts.routes publish "$keys/lab-b.key" examples/routes/lab-b.json
python -m scripts.routes list --target example:product-P
python -m scripts.routes export "$rid" > "$keys/download.json"
python -m scp check "$keys/download.json"
```

The downloaded file has the same ID. Identical documents can be published
only once. To submit a revision include the earlier ID in `revises`.
Votes remain attached to the original ID.

## Vote and assess

The ballot asks whether an independent laboratory can reproduce the route
and meet its stated specification. Each signer may cast one public yes/no
vote per route. The proposing group is excluded. Use repeated `--cite`
options for reports relied upon. Groups linked by common control, cited
report producers, shared roots or identical artifact hashes are combined.
Each group's reputation-weighted mean vote receives the weight of its
strongest member. No votes yields a null score.

```sh
python -m scripts.routes vote "$keys/institute.key" "$rid" yes
python -m scripts.routes vote "$keys/independent.key" "$rid" no
python -m scripts.routes show "$rid"
```

At the default 5000 basis points versus 7000 for the institute, support is
58.33%. This measures opinion, not the probability of success. Initial
weights range from 4000 to 7000 basis points. A name alone carries no weight.

## Record independent evidence

```sh
ref=$(python -m scp check examples/reports/lab-c.json --route "$keys/download.json" --artifact examples/reports/record.txt)
python -m scripts.routes report "$keys/producer.key" examples/reports/lab-c.json
python -m scripts.routes export-report "$ref" > "$keys/report.json"
python -m scp check "$keys/report.json" --route "$keys/download.json" --artifact examples/reports/record.txt
python -m scripts.routes review "$keys/reviewer.key" "$ref" accept
python -m scripts.routes resolve "$keys/judge.key" "$rid" "$ref" missed
python -m scripts.routes weight independent
python -m scripts.routes show "$rid"
```

Reviewers must check the artifact and its provenance externally. The first
decisive empirical report freezes voting and its score even if later rejected,
because the result has been disclosed. Inconclusive reports leave voting open.
A resolution requires a matching accepted empirical report and no conflicting
accepted empirical results. The proposing, voting, producing, reviewing and
resolving groups must be independent for the selected report.

Only a resolution changes voter reputation. The service uses
`(4 × initial weight + correct votes) / (4 + resolved votes)`.
Here the institute drops to 0.56 and the independent rises to 0.60. This
rule is a policy choice. The service preserves subsequent evidence, including
disagreement, without rescoring a resolved ballot.

## HTTP interface

- `GET /v1/routes` returns summaries in publication order. Filter by exact
  `target` or `specification`, and paginate with `offset`, `limit` and
  the returned `next_offset`.
- `GET /v1/routes/{id}` and `GET /v1/reports/{id}` return standalone documents.
  `GET /v1/routes/{id}/assessment` returns the tally, reporter IDs, reviews and resolution.
- `POST /v1/agents` registers a public key. `GET /v1/agents/{signer}` and
  `GET /v1/agents/{signer}/reputation` expose enrollment, sequence and weight.
- `POST /v1/events` accepts a signed envelope. `GET /v1/events` returns a
  journal page using `after` and `limit`.

The signer signs the [canonical encoding](FORMAT.md#encoding-and-identity)
of the object with fields `version` (`scp-event-1`), `signer`, `seq` (positive
integer starting at one), `kind` and `payload`. Use JSON integers and literal
booleans for event metadata. Add the Ed25519 signature as lowercase hex in
`signature`. The signed event ID hashes the entire envelope. A route or
report receipt also returns the independent document ID in `result_id`.

| Kind | Payload |
|---|---|
| route, report | Entire unmodified document |
| vote | `route_id`, boolean `yes`, array of `report_ids` |
| review | `report_id`, boolean `accept` |
| resolution | `route_id`, `report_id`, `result` equal to met or missed |
