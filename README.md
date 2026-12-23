# SCP · Chemical route interchange

Exchange a proposed preparation or purification route as a JSON file. Each
step names its inputs and outputs. A second lab can send back a report that
identifies the exact proposal it evaluated. Both files work offline.

**[Read a route](examples/routes/salt-recovery.json) · [Format specification](FORMAT.md) · [Route schema](scp/route.schema.json) · [Report schema](scp/report.schema.json)**

## Try the files

From the repository root with Python 3.11 or later, install the file tools.
The only direct dependency is `jsonschema`. Validation never fetches references.

```sh
python -m pip install .
python -m scp check examples/routes/salt-recovery.json
```

This example represents a [Royal Society of Chemistry classroom separation](https://edu.rsc.org/experiments/separating-sand-and-salt-by-filtering-and-evaporation/386.article).
The filtration step yields two outputs. Only the filtrate enters the next step.
The acceptance criterion is illustrative. This is a description of a proposed
route, with no claim of a completed experiment.

## Exchange a proposal and an assessment

[Lab A](examples/routes/lab-a.json) and [Lab B](examples/routes/lab-b.json)
describe two fictional ways to meet the same powder specification. Each file
has its own ID. [Lab C's report](examples/reports/lab-c.json) refers to A.

```sh
python -m scp check examples/reports/lab-c.json \
  --route examples/routes/lab-a.json --artifact examples/reports/record.txt
python -m scp canonical examples/routes/lab-a.json > route.canonical.json
```

Substitute `lab-b.json` to see the checker reject the mismatch. Whitespace and
object key order do not affect the ID. Changing a material, step, source or
target specification creates a different ID.

A Python application can work directly with dictionaries.

```python
import scp

route = scp.load("examples/routes/lab-a.json", expected=scp.ROUTE)
report = scp.load("examples/reports/lab-c.json", expected=scp.REPORT)
assert scp.validate(route) == report["route_id"]
print(route["materials"][route["target"]]["name"])
```

The validator checks structure, references and document identity. People and
external software assess chemical identity, feasibility, safety and evidence.

## Optional collaboration service

[Publish, vote and review](ROUTES.md) using the same files. The reference
server adds signed submissions, weighted ballots and reviewed outcomes in
PostgreSQL. Downloaded documents keep their offline IDs. Ratings and reviewer
decisions stay in the service. See [deployment](DEPLOYMENT.md) for Docker
and HTTPS.

## Development

```sh
python -m unittest discover -s tests -p test_format.py -v
node tests/interop.mjs
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

The Node example independently encodes the fixtures and compares IDs.
[CI](.github/workflows/ci.yml) also exercises PostgreSQL, restart and HTTPS.

This version starts a new document and journal format. Use a fresh database.
The [previous prototype, benchmark code and results](https://github.com/wachub/scientific-consensus-new/tree/ec180d8b3c9f9c97d66fafe051063f2078701ad2)
remain available at their original revision. Those results describe the earlier system.
