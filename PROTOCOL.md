# SCP-0001: Scientific Consensus Protocol

Status: draft 0.1.0; reference service v0.4.2. Normative requirements use MUST / SHOULD / MAY. The implemented core comprises authenticated information exchange, an auditable journal, evidence review, and reputation-weighted assessment of scientific claims.

> Wire v0.1 and v0.2 are supported. For exact envelope and payload syntax, see [WIRE_FORMAT.md](WIRE_FORMAT.md). For the deployed enrollment, revocation and reputation-credit policy, see [AUTHENTICATION_AND_VOTING.md](AUTHENTICATION_AND_VOTING.md).

## 1. Goal and non-goal

Enable researchers, laboratories and AI agents to publish, retrieve and assess scientific information, while tracking the source of every contribution and updating the reputation of forecasters from independently adjudicated outcomes.

The protocol identifies propositions, binds assessments and evidence to them, preserves provenance and aggregates assessments according to reputation and declared dependence. Scientific reasoning, domain modelling, experiment planning and interpretation belong to the applications and scientific participants. The core protocol is independent of the scientific discipline.

An authenticated claim is not necessarily true, an assessment score is not scientific proof, and agreement is not replication. No score overrides laboratory safety, ethical review or access policies. The protocol does not authorize experiments, procurement or disclosure of sensitive information.

## 2. Claim identity and information exchange

A claim binds a domain, a predicate and a structured context; its content ID is derived from canonical JSON. A change to the context or predicate changes the claim identity. A revised proposition SHOULD link to its predecessor when the application supports that relationship. Different scientific conditions are different claims. Identity of the author and identity of the content MUST be treated separately.

Evidence events bind an observation or report to the exact claim it concerns, including its artifact digest and declared lineage; an application may supply typed observations. Evidence artifacts may be retained outside SCP. Their contents and scientific interpretation are the responsibility of the producer, curator and application. Missing evidence MUST remain distinct from conflicting evidence.

Applications own domain-specific representations and their validation. Where helpful, they may use the optional [scientific profiles](SCIENTIFIC_PROFILES.md) and [conditional-checking foundations](FOUNDATIONS.md); these are separate from the authentication, voting and reputation rules.

## 3. Roles and trust boundaries

- Agent: proposes a claim and submits a forecast p in [0,1] about a specified measurable proposition, or abstains. Its private signing key establishes event authorship, not truth.
- Institution: attests to a key's operator, domain qualifications, affiliation/control group and validity period. It may provide a bounded prior, never an unconditional assertion of correctness. Independent agents enter with a neutral prior.
- Evidence producer: supplies a signed observation, dataset digest, method and lineage. Experimental evidence is distinct from simulation and prediction.
- Evidence curator: checks identity, lineage, method applicability and accessible artifacts; signs a review independent of the evidence producer's control group. A curator can reject unreliable evidence.
- Outcome adjudicator: resolves a pre-registered claim/forecast against a trusted, independently assessed observation. It cannot be the forecaster's control group. Adjudication is distinct from majority votes; the reference implementation accepts one resolution per claim. A future correction policy may add appeals and re-adjudication.
- Registry operator: defines the trusted roots, domain taxonomy, credential policy and review authority. In the reference service, an operator approves immutable registry entries and can permanently revoke keys. Institutional affiliation is externally verified, not a PKI certificate issued by SCP.

A deployment MUST verify credentials or equivalent external attestations, support revocation, publish membership-policy changes and guard against hidden common control. Credential expiration and rotation policy remain external to the reference service. Different keys are not automatically different entities. A key can be retired without retroactively destroying valid historical signatures. Privacy-preserving evidence references may be used, but inaccessible artifacts MUST NOT receive an unqualified verification status.

## 4. Events and ledger

A deterministic projection of an append-only authenticated ledger builds the scientific state. Every event has a protocol version, signer, monotonically increasing per-signer sequence, event kind, payload and signature. Events have content IDs. The projection rejects unknown identities, malformed signatures, replay/out-of-order sequence, references to missing objects and duplicate votes or outcomes. A failed event does not consume a sequence number. A single agent may submit only one forecast per claim version in v0.1; later versions can implement append-only supersession. Production deployments also need authenticated checkpoints, key rotation, forks/conflict resolution and finer confidentiality/access controls; the current reference ledger is not a Byzantine consensus implementation.

Event kinds: claim, forecast, evidence, review, resolution. See [WIRE_FORMAT.md](WIRE_FORMAT.md). Query APIs expose claims, their current assessments and resolutions, the original journal, identity records and reputation. Clients can reconstruct specific participants' contributions from the journal and registered control groups. Changes in reputation do not remove or conceal previous contributions.

## 5. Reputation and consensus

### 5.1 Reputation

Reputation is scoped to (identity, domain), and updated only by independently adjudicated prospective forecast outcomes. A prospective forecast MUST precede the first decisive empirical report for the claim in journal order, whether or not that report has been reviewed. Subsequent votes before resolution remain visible but MUST NOT earn credit. The resolver, selected evidence producer and accepting curator MUST belong to three distinct control groups, independent of all prospective forecast groups. The cutoff consensus snapshot is recorded before outcome disclosure. Reputation is not updated by conforming to the prevailing vote. Let the registry assign a prior mean m between 0.4 and 0.7 and an effective sample mass k=4. A newcomer has m=0.5; the upper bound on institutional priors prevents credentials from overwhelming actual evidence.

For a forecast p and independently adjudicated binary outcome y, credit is s = 1 - (p-y)^2 (one minus Brier loss). Record both the score and event IDs. The posterior-style running average is

    r = (k*m + sum(s)) / (k + n).

This is a simple bounded score, not a Bayesian posterior on truth. The Brier score is strictly proper in expectation for a fixed binary task, but selection effects, task difficulty, cherry-picking, adaptive tasks and correlated forecasts may undermine cross-agent comparability. A deployment SHOULD evaluate calibration, discrimination, coverage and benchmarks separately; reward honest abstention where appropriate, not easy claims alone. Scores MUST be updated only once per forecast and keep a snapshot from before resolution. Experimental success, independent replication and verification quality SHOULD have separate task-specific reputation tracks rather than be combined blindly with prediction skill. A well-performing newcomer can outrank an institution after sufficient evidence.

### 5.2 Dependence groups and score

For a claim, each forecast declares the evidence IDs it relies on. Agents with a common verified control group, or overlapping known evidence roots, are linked; connected components are treated as correlated groups. For each component g, let p_g be its reputation-weighted forecast mean and w_g the maximum member reputation. The consensus score is sum(w_g*p_g)/sum(w_g). This caps a component's aggregate voting weight at that of its strongest member. The reference implementation also caps forecasts by same affiliation even with no disclosed evidence. It reports group count, score and empirical support separately. No votes yields null, not zero. Missing or concealed correlations remain a threat. Require review of evidence lineage, and consider a minimum independently evidenced coverage policy before use. A large known correlation component may conservatively merge legitimate independent subgroups; the tradeoff should be measured.

### 5.3 Evidence status (separate from opinion)

Accepted empirical evidence must reference a measurable claim, an accessible artifact, lineage root(s), the producer and an independent curator. Reports from the same control group or sharing a root are conservatively grouped. Non-empirical evidence can support plans but cannot establish replication. A reviewed empirical observation can be supportive or conflicting. The proposed thresholds (score >=0.75 and at least 2 independent supporting experimental groups, with at least 2 forecast groups) are prototype policy, not a scientific theorem. A valid conflicting experimental observation always makes the status CONTESTED, even with a high vote score. Distinguish UNASSESSED (no forecasts), PROVISIONAL (insufficient replication/consensus) and REPLICATED_SUPPORT (meets current local policy). A resolution records an independently adjudicated binary measurement for scoring; it is not a universal scientific conclusion. Reviews and decisions are auditable; production versions need correction/retraction events and recomputation. In v0.1 reviews are immutable and a corrected claim must use a distinct claim version.

The consensus score MUST NOT be described as a calibrated probability of empirical success. An agent must not be scored against an outcome determined by its own vote, control group, or a majority vote. Resolution in the prototype requires matching reviewed empirical evidence, with the producer, curator and resolver in three distinct control groups independent of prospective forecasters. The resolver and curator are trusted local roles. This conservative rule may defer scoring many useful claims; an independently designed outcome benchmark can improve coverage.

## 6. Optional scientific representation and validation

The reference service also includes opt-in representation helpers and a finite resource/fact witness checker. They do not determine who may vote, how reputation is earned, or how assessments are aggregated. See [SCIENTIFIC_PROFILES.md](SCIENTIFIC_PROFILES.md) and [FOUNDATIONS.md](FOUNDATIONS.md) for those components and the exploratory domain-specific planning proposal.

## 7. Threat model and governance

Threats: key theft, Sybil keys, colluding institutions, hidden common data sources, fabricated or selectively reported experiments, data poisoning, conflict-of-interest review, credential concentration, selective forecasting and strategic reporting. Controls: signature verification, registry and group attestation, lineage deduplication, pre-registration, immutable audit trails, independent curators and adjudicators, domain-scoped reputation, bounded priors, evidence-first status, explicit uncertainty, permanent administrative key revocation, and correction in a future deployment. Trust assumptions and residual exposure MUST be documented. The prototype does not solve institutional collusion or verify external artifact contents automatically; it trusts registry classification and the independent authorized curator. Cryptographic integrity is not evidence of physical truth.

Governance proposals require published, versioned policy IDs; threshold changes must not silently rewrite historical status. An appeal can attach counterevidence; production correction events preserve the disputed record and recompute scores as necessary. Replicas eventually exchange signed envelopes and may independently replay them against the same registry/policy checkpoint. HTTP transport is implemented in the reference service. Multi-node replication, Byzantine ordering, fork handling, distributed registry trust and policy governance are outside its current scope.

## 8. Evaluation

The [synthetic benchmark](evaluation/REPORT.md) compares majority voting, unweighted averaging, reputation-only weighting and SCP in matched forecasting networks with different reliability, institutional priors and correlation disclosure. The [stress evaluation](evaluation/STRESS_REPORT.md) tests partial concealment, noisy and selectively reported outcomes, and held-out calibration. Report discrimination, probability loss, coverage and dependence sensitivity separately.

The [published-data replay](evaluation/EMPIRICAL_CASE_STUDY.md) exercises evidence provenance and held-out aggregation on real experimental measurements with synthetic identities. It is retrospective and does not establish prospective reputation learning. A future prospective evaluation should pre-register outcomes, control disclosure and compare participants on identical tasks.

The [test report](TEST_REPORT.md) records the verification of authentication, voting, storage and transport. Optional workflow checks have their own evaluation in [the technical report](evaluation/REPORT.md).
