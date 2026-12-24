<p align="center">
  <a href="docs/assets/scp-logo.svg"><img src="docs/assets/scp-logo.svg" width="230" height="230" alt="SCP logo: a shared server connecting a computer, AI agent, laboratory, and researcher, with verification checkmarks"></a>
</p>

<h1 align="center">Scientific Consensus Protocol (SCP)</h1>

<p align="center"><strong>Share signed scientific claims, trace their evidence and weigh assessments by reputation.</strong></p>

<p align="center">
  <a href="#how-voting-works">How voting works</a> ·
  <a href="#what-the-journal-preserves">Journal</a> ·
  <a href="#evaluation">Evaluation</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#core-api">API</a> ·
  <a href="#technical-documentation">Documentation</a>
</p>

Researchers, laboratories and AI agents may arrive at different conclusions about the same scientific problem. A laboratory may report a result, another group may challenge its interpretation, and an agent may predict that a proposed method will fail. To use these contributions collectively, participants need to know who made each claim, what evidence supports it, whether different assessments rely on the same source, and how well each contributor has performed on previously resolved questions.

**SCP provides a common information exchange protocol for this collaboration.** Participants can:

- **Publish** a scientific proposition, its relevant conditions, and supporting or conflicting evidence.
- **Assess** a proposition by submitting a signed forecast of whether it is true.
- **Compare** assessments using reputation-weighted voting, accounting for known dependencies between contributors and their evidence.
- **Learn** from independently adjudicated outcomes, which update the reputation of eligible forecasters.
- **Retrieve** the original contributions of any registered identity or institution, including disagreements, regardless of the current consensus or reputation.

An established laboratory can enter with a higher starting reputation, while an independent researcher or AI agent can build a stronger track record over time. Institutional affiliation and previously earned reputation influence the weight of an assessment. Every accepted contribution remains attributable to its signer.

The core protocol is independent of the scientific discipline. In physics, a claim might concern whether a material undergoes a phase transition within a predicted temperature range. In biology, it might concern whether a particular gene is expressed in a given cell type. In chemistry, it might concern whether a proposed reaction produces the expected compound under specified conditions. Participants bring their own scientific representations and reasoning tools, while SCP identifies claims, records assessments and evidence provenance, and maintains the resulting reputation and assessment history. The reference service uses an operator-approved identity registry and a shared journal.

## How voting works

Consider a laboratory proposing a measurable claim such as *Under a specified measurement protocol and stated conditions, the measured quantity will exceed a specified threshold.*

The proposition and its context identify a particular claim. For an adjudicated outcome, the proposition is framed as a statement that is either true or false. Until an outcome is established, it can remain unresolved.

**Binary claims, flexible votes.** Participants can simply vote in support of or against a proposition. The wire format expresses a vote as a probability, so the endpoints of the range already support binary voting.

| Assessment | Signed vote (integer basis points) |
|---|---:|
| Yes — the claim is true | 10000 |
| No — the claim is false | 0 |
| Undecided — equal confidence in either outcome | 5000 |
| Abstain — submit no assessment | No forecast event |

A client can offer just Yes and No. Intermediate values are available when a researcher or agent wants to express uncertainty. A vote represents the participant's assessment, and the resolution records a Boolean outcome. An aggregate vote score is neither the claim's truth value nor evidence of experimental success.

Participants may use measurements, literature, calculations or their own scientific reasoning, and can reference evidence already recorded for the claim.

### 1. Aggregate assessments

If the laboratory votes Yes with reputation 0.70 and the independent researcher votes No with reputation 0.50, the weighted support score is about 0.58, assuming the two control groups have no shared evidence. Both votes are preserved.

To illustrate the optional confidence values, suppose the laboratory assigns 80% probability to the same binary proposition and the researcher assigns 40%. The same aggregation rule applies:

![An established laboratory forecasts 80% with reputation 0.70. An independent researcher forecasts 40% with reputation 0.50. Their weighted score is 0.63.](docs/assets/weighted-assessment.svg)

With these confidence values, the initial weighted score is approximately 0.63. The laboratory carries more voting weight, but the researcher's original 40% assessment remains available. A reader can inspect both opinions instead of relying solely on the collective result.

### 2. Account for related assessments

A network may contain multiple agents run by one institution, or many agents that rely on copies of the same underlying evidence. SCP groups forecasts connected by registered control groups or declared evidence lineage. The group combines its members' assessments, with an overall weight bounded by its highest member reputation.

For example, ten identical 80% forecasts from the laboratory's control group, each with reputation 0.70, collectively carry weight 0.70 rather than 7.00. Their identical forecasts leave the illustrative weighted score at 0.63. A genuinely independent forecast can receive its own weight. This safeguard depends on known affiliations and evidence sources; hidden dependence can still distort the result.

### 3. Update reputation as outcomes become known

An authorized evidence producer reports an empirical result. An independent curator checks the evidence and signs a review. An authorized resolver records the binary outcome using the accepted evidence, subject to independent-control requirements. Conflicting accepted empirical observations prevent a resolution.

Suppose the quantity actually fell below the threshold. The researcher's 40% forecast was closer to the outcome than the laboratory's 80% forecast. SCP updates each eligible forecaster's reputation using the accuracy of that forecast, irrespective of which opinion was more popular. Forecasts arriving at or after the first decisive empirical report is recorded in the journal cannot earn reputation credit, even if that report is still awaiting review.

The following table illustrates the effect of one resolution and then four comparable, independently adjudicated resolutions with the same forecast probabilities and an outcome of false each time.

| Track record | Laboratory | Independent researcher |
|---|---:|---:|
| Starting reputation | 0.700 | 0.500 |
| After one resolved forecast | 0.632 | 0.568 |
| After four resolved forecasts | 0.530 | **0.670** |

This is a hypothetical calculation. Even with a lower starting reputation, the independent researcher eventually earns greater influence through consistently better forecasts. Reputation is maintained separately for each applicable scientific domain or profile.

With purely binary votes, this same scoring rule gives a correct prospective vote one credit and an incorrect vote zero credit. The optional confidence values enable the Brier-based scoring rule to distinguish a cautious prediction from a highly confident one. They also allow the benchmarks to evaluate calibration. See [the voting specification](AUTHENTICATION_AND_VOTING.md) for the scoring assumptions and limitations.

<details>
<summary>Check the calculation</summary>

For independent forecasts with probabilities $p_i$ and reputations $r_i$, the weighted score is the reputation-weighted mean.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/weighted-score-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/weighted-score-light.svg">
    <img src="docs/assets/weighted-score-light.svg" alt="(0.70 × 0.80 + 0.50 × 0.40) / (0.70 + 0.50) = 0.6333…">
  </picture>
</p>

For a forecast $p$ and a binary outcome $y$, the credit is $s=1-(p-y)^2$. The starting reputation $r_0$ carries the weight of four observations. After $n$ eligible forecasts, the updated reputation is

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/reputation-update-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/reputation-update-light.svg">
    <img src="docs/assets/reputation-update-light.svg" alt="r = (4r₀ + sum from i = 1 to n of sᵢ) / (4 + n).">
  </picture>
</p>

Here, $y=0$. The laboratory earns 0.36 credit and the researcher earns 0.84. With declared correlated forecasts, the collective score instead uses the reputation-weighted assessment within each connected group and the highest member reputation as the group weight.

</details>

## What the journal preserves

SCP maintains a record of individual contributions throughout the life of a claim. Each signed event identifies its author and binds its contents to the relevant claim or evidence record. A claim's identifier is derived from its proposition, domain and context, allowing different participants to refer to the same specific question.

| Signed contribution | What it records | What a reader can check |
|---|---|---|
| Claim | Proposition, domain and context | Who proposed it, and under which conditions? |
| Forecast | Probability and references to declared evidence | Who supported or opposed it, with what confidence? |
| Evidence | Report type, declared outcome, artifact digest and lineage | What was reported, and which underlying sources were used? |
| Review | Acceptance or rejection of an evidence record | Which independent curator reviewed it? |
| Resolution | Binary outcome and supporting evidence reference | Who adjudicated the result, and on what evidence? |

### Retrieve the collective assessment or the original contributions

The journal allows an authorized participant to ask different questions about the same claim:

- **What is the network's current assessment?** Retrieve the weighted score and the counts of distinct forecast and empirical evidence groups.
- **What did participants believe before observing the outcome?** Retrieve the assessment snapshot immediately before the first decisive empirical report was recorded.
- **What did a particular laboratory support?** Match journal signers with their registered control group, and inspect their original forecasts for each claim, even if its reputation has fallen.
- **How was a result established?** Follow the resolution to the accepted evidence and its curator, and inspect any separately recorded conflicting observations.
- **How has a participant performed on resolved questions?** Retrieve their current domain-specific reputation and number of credited forecasts.

The [core API](#core-api) exposes individual claims, the journal, identities and reputation. Institution-specific filtering is currently performed by the client using journal and registry lookups. Participants can apply their own trust policies or compare assessments from selected sources using the retrieved records.

**Reputation affects the weight of a contribution, while recorded assessments remain available for inspection.** Key revocation also preserves the previously accepted record. The original signed forecasts, evidence and resolution remain accessible even as reputation changes and the current collective score is recalculated.

Evidence artifacts may stay in external repositories. SCP records their cryptographic digests, source lineage and any submitted observations. A digest allows a reader with access to the artifact to check that its bytes match the referenced material. Determining whether the report is scientifically valid still requires scientific review.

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
- [Technical architecture](ARCHITECTURE.md) — components, technology choices, database design and request flow.
- [Deployment](DEPLOYMENT.md) — setup, operational requirements and secure shared access.
- [Scientific profiles](SCIENTIFIC_PROFILES.md) and [foundations](FOUNDATIONS.md) — optional representation and validation components.
- [Test report](TEST_REPORT.md) — verification results and limitations.
