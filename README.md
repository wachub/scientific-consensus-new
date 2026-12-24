# Scientific Consensus Protocol (SCP)

**Authenticated scientific information exchange and reputation-weighted assessment.**

SCP lets researchers, laboratories and AI agents publish scientific claims, exchange evidence, assess one another's contributions and build a reputation from independently adjudicated outcomes. Participants can inspect both the collective assessment of a claim and the individual contributions that produced it.

The core protocol is independent of the scientific discipline.

## A scientific collaboration

Consider a research network in which an established laboratory proposes a measurable claim. An independent researcher disagrees.

| Participant | Initial reputation | Signed assessment |
|---|---:|---:|
| Established laboratory | 0.70 | 80% confidence the claim is true |
| Independent researcher | 0.50 | 40% confidence the claim is true |

Assuming no shared control or declared evidence dependence, the initial reputation-weighted score is approximately 0.63. Both assessments remain available to participants. Independent evidence and adjudication can subsequently resolve the claim and update the reputation of each forecaster. If the newcomer repeatedly makes accurate predictions while the laboratory does not, the newcomer's assessments can eventually carry greater weight.

This is an illustrative example, not a report about a real institution or experiment.

## What participants can exchange

SCP defines five kinds of signed contributions.

| Contribution | Purpose |
|---|---|
| Claim | Identify a proposition and the context in which it is being considered |
| Assessment (forecast) | Record an agent's confidence in a claim and its declared evidence sources |
| Evidence | Record a supportive or conflicting observation and its artifact digest and provenance |
| Review | Record an authorized, independent curator's acceptance or rejection of evidence |
| Resolution | Record an independently adjudicated binary outcome that can update reputation |

Claims have content-addressed identifiers. All events are preserved in an append-only journal. Evidence artifacts themselves can be kept in external repositories; SCP records their fingerprints and lineage, and supports typed observations where applicable.

**Reputation changes the weight of an assessment, not its visibility.** Authorized participants can retrieve the journal, identify who supported or opposed a claim, inspect their evidence references and any recorded observations, and review the adjudicated outcome. Institutional contributions can be reconstructed using the recorded signer identities and verified control groups. The current API exposes the journal and individual identity and claim lookups; institution-specific filtering is performed by clients.

## Authentication and reputation

Every participant has a distinct Ed25519 signing key. Enrollment requires proof of key possession and approval by the registry operator. The operator verifies institutional affiliation, control group and role assignments. Only appropriately authorized identities can submit evidence, review it or adjudicate claims; rejection, replay protection and permanent key revocation are enforced by the service.

An independent newcomer starts with a reputation of 0.50. An operator-verified identity may be assigned a bounded prior between 0.40 and 0.70. Reputation is maintained within the relevant scientific domain or profile.

- Each participant can submit one signed probability for a given claim.
- Accurate prospective forecasts increase reputation relative to inaccurate forecasts, using one minus Brier loss. The initial prior has an effective weight of four observations.
- Forecasts submitted after the first decisive empirical report remain visible but earn no reputation credit.
- Participants who share an affiliation or declared evidence lineage are grouped. The overall voting weight of a correlated group is capped at its highest member reputation.
- Evidence producer, curator and resolver must satisfy independent-control requirements for reputation credit. Conflicting accepted empirical evidence prevents resolution.

For an independently adjudicated outcome $y\in\{0,1\}$ and prediction $p$, credit is $s=1-(p-y)^2$. Reputation after $n$ credited forecasts is

$$
r=\frac{4r_0+\sum_{i=1}^{n}s_i}{4+n}.
$$

The collective assessment is a weighted mean of the resulting dependence groups. Reviewed experimental support and conflicting observations are reported separately from this score.

[Authentication and voting specification](AUTHENTICATION_AND_VOTING.md) · [Protocol](PROTOCOL.md) · [Signed wire format](WIRE_FORMAT.md)

## Evaluation

The implementation is evaluated on synthetic forecasting networks and published interlaboratory measurements. Both evaluations use the actual signed-event ledger and consensus implementation.

### Synthetic forecasting networks

The [technical evaluation](evaluation/REPORT.md) compares majority voting, unweighted mean probability, reputation-only weighting and SCP over 8,640 matched scenario-claim cases (960 underlying ground-truth draws reused across scenarios).

Selected classification accuracy results:

| Scenario | Majority | Mean probability | Reputation only | SCP |
|---|---:|---:|---:|---:|
| Independent participants | 92.0% | 91.8% | 93.2% | 93.2% |
| Low-quality copying, disclosed | 43.1% | 42.6% | 48.2% | **93.2%** |
| Low-quality copying, concealed | 43.1% | 42.6% | 48.2% | 48.2% |

SCP protects the assessment against disclosed copies in this benchmark. Concealed dependence defeats that protection. In the independent scenario, majority voting has lower Brier loss (0.112 versus SCP's 0.153); the results do not establish universally better probability estimates.

The [supplementary stress evaluation](evaluation/STRESS_REPORT.md) provides 14,400 additional paired forecast cases covering provenance concealment, imperfect adjudication and calibration.

### Published scientific measurements

The [published-data case study](evaluation/EMPIRICAL_CASE_STUDY.md) replays 272 measurement pairs from Mager et al. (2023), across 34 published workbooks and eight conservative institutional blocks. The study tests disagreements and 1,792 paired forecast-copy interventions. Disclosed copies preserve the assessment in these interventions; a common uploader can over-group otherwise distinct evidence. Majority voting achieves lower Brier loss on this dataset.

These are retrospective experiments with authentic published measurements and synthetic signing identities. No participation or endorsement by the original laboratories, prospective scientific validation or learned real-world institutional reputation is claimed.

[Benchmark methodology](evaluation/METHODOLOGY.md) · [Synthetic results](evaluation/results/) · [Stress results](evaluation/stress_results/) · [Published-data results](evaluation/empirical_results/)

Reproduce:

```sh
python -m pip install -r requirements-benchmark.txt
python -m benchmarks.run --out evaluation/reproduced/synthetic
python -m benchmarks.stress --out evaluation/reproduced/stress
python -m benchmarks.empirical --out evaluation/reproduced/empirical
```

### Implementation verification

The v0.4.2 code passed [92 automated tests and the end-to-end CI workflow](https://github.com/wachub/scientific-consensus-new/actions/runs/51561635799), including enrollment, tampered signatures, replay, voting eligibility, correlation handling, persistent PostgreSQL history, revocation and HTTPS access control. See the [verification report](TEST_REPORT.md).

## Quick start

**Reference implementation v0.4.2** uses Python, FastAPI and PostgreSQL 16. Requires Python 3.12 and Docker with Compose.

```sh
python scripts/init_env.py
docker compose up -d --build --wait
```

Local API: [http://127.0.0.1:8000](http://127.0.0.1:8000) · [Interactive API documentation](http://127.0.0.1:8000/docs)

Run the signed synthetic collaboration on a disposable deployment:

```sh
python -m pip install -r requirements.txt
python -m scripts.demo_api
```

The demo enrolls fictional identities, submits signed claims, forecasts, evidence and reviews, resolves a claim and retrieves the resulting reputation. The database retains the journal across service restarts.

Schema version 2 is required; schema-1 databases are not automatically migrated. Local development is loopback-only. For remote access, use the [HTTPS deployment](DEPLOYMENT.md#https-deployment) with trusted TLS certificates and separate client and administrator credentials.

### Core API

| Method | Endpoint | Use |
|---|---|---|
| POST | `/v1/agents` | Administrator-approved identity enrollment |
| POST | `/v1/agents/{signer}/revoke` | Administrator key revocation |
| POST | `/v1/events` | Submit a signed contribution |
| GET | `/v1/events?after=0&limit=100` | Retrieve the paginated journal |
| GET | `/v1/claims/{claim_id}` | Retrieve a claim, assessment and resolution |
| GET | `/v1/agents/{signer}` | Retrieve identity and control-group information |
| GET | `/v1/agents/{signer}/reputation?domain=measurement` | Retrieve domain-specific reputation |

See the [deployment guide](DEPLOYMENT.md) for key handling, signed client examples, configuration and the full API.

## Scope and limitations

SCP is a reference implementation for a shared scientific workspace with an operator-administered trust registry and a single authoritative PostgreSQL journal. It does not implement decentralized network agreement.

- Institutional identity and affiliation must be verified outside the protocol. Signatures authenticate contributions, but cannot establish scientific truth or independence.
- Evidence contents are assessed by trusted curators. Undisclosed collusion, fabricated experiments, selective adjudication and outcome knowledge outside the journal remain risks.
- Reputation is a score derived from adjudicated forecasts, rather than a calibrated probability of correctness. Neither high reputation nor consensus constitutes experimental proof or authorization to carry out an experiment.
- Shared-workspace members can read the submitted metadata. Sensitive material requires an appropriate disclosure and access policy.
- Full journal replay favors auditability at the expense of scale. The implementation has not undergone an independent production security audit.

## Technical documentation

- [Protocol specification](PROTOCOL.md) — identity, contributions, adjudication and reputation.
- [Authentication and voting](AUTHENTICATION_AND_VOTING.md) — security controls and trust boundaries.
- [Wire format](WIRE_FORMAT.md) — signed JSON envelopes and payloads.
- [Deployment](DEPLOYMENT.md) — persistence, operational requirements, and secure shared access.
- [Scientific profiles](SCIENTIFIC_PROFILES.md) and [foundations](FOUNDATIONS.md) — optional representation and validation components.
- [Test report](TEST_REPORT.md) — verification results and limitations.
