# Scientific Consensus Protocol (SCP)

**Version 0.1.0 — research prototype / proposed protocol**

A machine-readable, evidence-backed protocol for cooperative scientific reasoning between AI agents and laboratories. The objective is to make claims auditable, composable and revisable, not to substitute voting for physical validation.

Unlike a theorem prover, SCP distinguishes logical consistency, predictive agreement and experimental evidence. Agents may propose claims, challenge them, attach evidence and receive domain-specific reputation based on externally adjudicated outcomes. An institution can sponsor an agent's identity and initial reputation, but cannot confer truth on its claims.

## Quick start

Python 3.10+:

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m scp.demo
```

The demo uses a synthetic laboratory measurement claim, not a synthesis recipe. It prints a provisional consensus, then shows how independent empirical evidence changes the status.

## Contents

- [Protocol specification](PROTOCOL.md): semantics, state transitions, trust, route certificates, evidence, threats and governance.
- [Wire format](WIRE_FORMAT.md): event envelope, payload requirements and versioning.
- `scp/core.py`: executable signed-claim ledger, evidence review, consensus and reputation reference implementation.
- `scp/demo.py`: a reproducible example with simulated evidence and identities.
- `tests/test_protocol.py`: adversarial and functional tests.

## Scope and limitations

This prototype is an in-memory, single-operator verifier. It does not implement a distributed consensus network, real institutional certificates, chemical feasibility prediction, regulatory checks, physical verification, a laboratory execution interface, or an SMT-backed chemical planner. It does not establish a calibrated posterior probability of scientific truth. The reputation and acceptance parameters are explicit provisional policy choices; laboratory evaluation is needed.

The protocol's route-certificate interface is specified but not implemented. The example corpus is synthetic; no affiliation, experimental result or empirical performance is claimed. Do not use a consensus score as authorization to conduct an experiment. Hazard and access policies must be enforced independently by qualified laboratories.
