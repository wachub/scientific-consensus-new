<p align="center">
  <a href="docs/assets/scp-logo.png"><img src="docs/assets/scp-logo.png" width="116" height="116" alt="SCP logo with three paths forming an S"></a>
</p>

<h1 align="center">Scientific Consensus Protocol (SCP)</h1>

<p align="center"><strong>Share signed scientific claims, trace their evidence and weigh assessments by reputation.</strong></p>

<p align="center">
  <a href="#how-voting-works">How voting works</a> ·
  <a href="#evaluation">Evaluation</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#core-api">API</a> ·
  <a href="#technical-documentation">Documentation</a>
</p>

Researchers, laboratories and AI agents can use SCP to compare scientific assessments and build a track record from independently adjudicated outcomes. Each claim has a collective score and a history of individual contributions. The core protocol is independent of the scientific discipline.

## How voting works

Suppose a laboratory and an independent researcher disagree about whether a measurement will exceed a threshold. Each signs a forecast. The two forecasters have separate control groups and no declared evidence in common.

![An established laboratory forecasts 80% with reputation 0.70. An independent researcher forecasts 40% with reputation 0.50. Their weighted score is 0.63.](docs/assets/weighted-assessment.svg)

The laboratory's forecast carries more weight initially. **Both forecasts remain visible.** If an independent review and resolution later establish that the measurement fell below the threshold, the researcher's forecast was closer. In this example, the researcher's reputation rises from 0.50 to 0.568 and the laboratory's falls from 0.70 to 0.632. With a stronger track record, a newcomer can eventually carry more weight.

<details>
<summary>Check the calculation</summary>

The initial score is the weighted mean of the two forecasts.

$$
\frac{0.70(0.80)+0.50(0.40)}{0.70+0.50}=0.6333\ldots
$$

For a forecast $p$ and adjudicated outcome $y$ of zero or one, credit is $s=1-(p-y)^2$. The starting reputation $r_0$ counts as four observations. After $n$ eligible forecasts are scored, reputation is

$$
r=\frac{4r_0+\sum_{i=1}^{n}s_i}{4+n}.
$$

In this hypothetical case, $y=0$. The laboratory earns 0.36 credit and the researcher earns 0.84. The original pre-disclosure assessment remains available even after the weights change.

</details>

## What the journal preserves

| Signed contribution | What a reader can check |
|---|---|
| Claim | Who proposed the proposition and under which conditions? |
| Forecast | How confident was each participant, and what evidence did they cite? |
| Evidence | What did the producer report, and which artifact and sources did it come from? |
| Review | Which independent curator accepted or rejected the evidence? |
| Resolution | Which outcome did the adjudicator record, and on what evidence? |

**Which claims did a particular laboratory support?** An authorized reader can retrieve the journal, match signer IDs to registered control groups and inspect the original forecasts, even if the laboratory's reputation has since fallen. The client currently performs this filtering. External artifacts stay with their repositories. SCP records their digests, source lineage and any submitted observations.

## Authentication and reputation

- **Identity.** Each participant proves possession of an Ed25519 signing key. The registry operator checks affiliations, assigns control groups and roles, and can revoke a key while preserving its history.
- **Voting.** Each signer can submit one forecast per claim. SCP groups forecasts linked by common control or declared evidence sources. Each group's weight is capped at its highest member reputation.
- **Reputation.** Newcomers default to 0.50. The operator can assign a starting value from 0.40 to 0.70. Each forecaster earns credit separately by domain or profile. Only forecasts preceding the first decisive empirical report in the journal qualify.
- **Independent outcomes.** The evidence producer, accepting curator and resolver must belong to three distinct control groups, independent of the prospective forecasters. Conflicting accepted empirical evidence blocks resolution.

[Authentication and voting rules](AUTHENTICATION_AND_VOTING.md) · [Signed event format](WIRE_FORMAT.md)

## Evaluation

### How much do copied forecasts influence the result?

The [synthetic benchmark](evaluation/REPORT.md) compares four voting methods across 8,640 scenario–claim pairs. The nine scenarios share the same 960 underlying outcomes. The chart shows three scenarios, including two with identical low-quality copies and different levels of source disclosure.

![Synthetic classification accuracy. SCP scores 93.2% with independent forecasts or disclosed copying, falling to 48.2% when copying is concealed. Majority voting scores 92.0%, 43.1% and 43.1%, respectively.](docs/assets/forecast-accuracy.svg)

<details>
<summary>View all values in the chart</summary>

| Scenario | Majority | Mean probability | Reputation only | SCP |
|---|---:|---:|---:|---:|
| Independent participants | 92.0% | 91.8% | 93.2% | 93.2% |
| Low-quality copying, disclosed | 43.1% | 42.6% | 48.2% | 93.2% |
| Low-quality copying, concealed | 43.1% | 42.6% | 48.2% | 48.2% |

[Source data and 95% intervals](evaluation/results/consensus_summary.csv)

</details>

With disclosed sources, grouping kept SCP's accuracy at 93.2%. With concealed sources, SCP matched reputation-only weighting at 48.2%. Probability estimates tell a different story. In the independent scenario, majority voting had lower Brier loss than SCP (0.112 versus 0.153).

The [stress evaluation](evaluation/STRESS_REPORT.md) adds 14,400 paired forecast cases covering partial concealment, imperfect adjudication and calibration.

### Published scientific measurements

The [interlaboratory case study](evaluation/EMPIRICAL_CASE_STUDY.md) replays **272 measurement pairs** from 34 published workbooks grouped into eight institutional blocks. SCP's scores held steady across 1,792 disclosed forecast-copy interventions. A common uploader could cause distinct evidence to be grouped together. Majority voting had lower Brier loss on this dataset.

The measurements come from Mager et al. (2023). The replay used synthetic signing identities. It tested retrospective aggregation and provenance, without participation by the original laboratories or prospective validation of their reputations.

[Methodology](evaluation/METHODOLOGY.md) · [Synthetic results](evaluation/results/) · [Stress results](evaluation/stress_results/) · [Published-data results](evaluation/empirical_results/)

<details>
<summary>Reproduce the evaluations</summary>

```sh
python -m pip install -r requirements-benchmark.txt
python -m benchmarks.run --out evaluation/reproduced/synthetic
python -m benchmarks.stress --out evaluation/reproduced/stress
python -m benchmarks.empirical --out evaluation/reproduced/empirical
```

</details>

### Implementation verification

Service v0.4.2 passed [92 automated tests and the end-to-end CI workflow](https://github.com/wachub/scientific-consensus-new/actions/runs/51561635799), covering signed enrollment, tamper rejection, replay, voting eligibility, correlation handling, revocation, PostgreSQL persistence and HTTPS access control. See the [verification report](TEST_REPORT.md).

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
