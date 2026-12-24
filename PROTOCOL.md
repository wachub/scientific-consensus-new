# SCP-0001: Scientific Consensus Protocol

Status: draft 0.1.0. Normative requirements use MUST / SHOULD / MAY. The reference implementation exercises the claim/evidence/reputation layer; the proposed synthesis layer and distributed deployment are not implemented.

> The original v0.1 event format remains supported. Service v0.4.2 tightens key enrollment and reputation eligibility as specified in [authentication and voting](AUTHENTICATION_AND_VOTING.md). Service v0.3 introduced opt-in [versioned scientific profiles](SCIENTIFIC_PROFILES.md) through wire v0.2, including typed observations and explicit inconclusive evidence. Service v0.4 adds [shared scientific foundations](FOUNDATIONS.md) with a bounded resource/fact certificate checker and exact unit registry.

## 1. Goal and non-goal

Provide a shared protocol through which heterogeneous agents and laboratories can exchange scientific claims, check dependencies, assess evidence and revise their trust over time. An authenticated claim is not a true claim; a logically valid route is not a chemically feasible route; agreement is not replication. No score overrides laboratory safety, ethical review, or access policies. The protocol does not automatically authorize experiments, procurement, or release of sensitive technical details.

## 2. Scientific state and claim identity

A world model is partial: an unknown value is different from zero, false or absent. Represent quantities with units, uncertainty intervals and measurement provenance, not untyped numbers. Preserve molecular identity, stereochemistry, material/batch ID, composition/purity, physical form, storage state, stock availability, equipment capability, observational scope, and experiment date when relevant. Explicitly distinguish supplier availability from verified in-hand inventory. A claim binds to a versioned predicate, domain, context, target threshold and measurement definition. For the purposes of this prototype, the context is a structured object; production applications MUST validate it against domain-specific ontologies and units. Different contexts are different claims, not votes on a single claim.

A claim is content addressed by SHA-256 of canonical JSON. A context change or revised threshold makes a new claim; it SHOULD link to the superseded claim. Identity and signatures must not be conflated with content identity. An evidence artifact is likewise content addressed, with a lineage graph and provenance references. Missing or redacted evidence must remain marked unresolved, not treated as negative evidence.

## 3. Roles and trust boundaries

- Agent: proposes a claim and submits a forecast p in [0,1] about a specified measurable proposition, or abstains. Its private signing key establishes event authorship, not truth.
- Institution: attests to a key's operator, domain qualifications, affiliation/control group and validity period. It may provide a bounded prior, never an unconditional assertion of correctness. Independent agents enter with a neutral prior.
- Evidence producer: supplies a signed observation, dataset digest, method and lineage. Experimental evidence is distinct from simulation and prediction.
- Evidence curator: checks identity, lineage, method applicability and accessible artifacts; signs a review independent of the evidence producer's control group. A curator can reject unreliable evidence.
- Outcome adjudicator: resolves a pre-registered claim/forecast against a trusted, independently assessed observation. It cannot be the forecaster's control group. Adjudication is versioned, appealable and distinct from majority votes.
- Registry operator: defines the trusted roots, domain taxonomy, credential policy and review authority. In v0.1 this is local configuration; institutional claims are not yet real PKI certificates.

A deployment MUST verify credential chains or equivalent external attestations, impose expiration/revocation, publish membership-policy changes and guard against hidden common control. Different keys are not automatically different entities. A key can be retired without retroactively destroying valid historical signatures. Privacy-preserving evidence references may be used, but inaccessible artifacts MUST NOT receive an unqualified verification status.

## 4. Events and ledger

A deterministic projection of an append-only authenticated ledger builds the scientific state. Every event has a protocol version, signer, monotonically increasing per-signer sequence, event kind, payload and signature. Events have content IDs. The projection rejects unknown identities, malformed signatures, replay/out-of-order sequence, references to missing objects and duplicate votes or outcomes. A failed event does not consume a sequence number. A single agent may submit only one forecast per claim version in v0.1; later versions can implement append-only supersession. Production deployments also need authenticated checkpoints, key rotation, forks/conflict resolution and finer confidentiality/access controls; the current reference ledger is not a Byzantine consensus implementation.

Event kinds: claim, forecast, evidence, review, resolution. See WIRE_FORMAT.md. Query APIs expose current claims, dependency status, evidence graph, forecasts, reputation and unresolved issues.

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

The consensus score MUST NOT be described as a calibrated probability of empirical success. An agent must not be scored from its own vote, evidence group, or a majority outcome. Resolution in the prototype requires a reviewed empirical record from a control group independent of the adjudicator and all forecasters, consistent with the outcome. The resolver and curator are trusted local roles. This conservative rule may defer scoring many useful claims; an independently designed outcome benchmark can improve coverage.

## 6. Proposed synthesis-plan certificate (not implemented)

Natural sciences differ from mathematics because observations are uncertain and actions consume physical resources. A state contains batch-indexed resource intervals, instruments, permissions and observations. A domain-specific reaction contract describes input/output identities, consumed and produced resource bounds, applicability predicates, observation gates, uncertainty and evidence identifiers. Contract facts must be typed, provenance-linked, scoped and versioned. Unverified reactions are hypotheses, not rewrite axioms. A plan is a directed acyclic dependency graph of contracts, resource transfers and measurement/approval gates; mutually exclusive branches and shared intermediate material must not be double-counted. The start is a manifest of observed and externally available material, not a magical list of all known compounds. The goal is a measurable acceptance predicate rather than a name.

Each proposed node carries an evidence context and the checks the independent verifier is asked to perform. A SAT/SMT back-end can discharge logical obligations such as unit compatibility, nonnegative inventory, resource balance (including accounted streams), capacity and time constraints, graph acyclicity, and specified invariants under declared bounds. A solver cannot prove reaction feasibility merely from atom balance or valid graph syntax. A certificate separates verified obligations, counterexamples, assumptions, open uncertainties and policy blocks. A route may be logically valid while empirical feasibility remains unknown. Physical measurements update the state through separate observation events; failed experiments are first-class records. Plans should be recomputed after observations rather than treating prediction as observation. Correlated uncertainties must not be multiplied as if independent.

Independent validation should be fail-closed for missing or incompatible critical data. Human/qualified lab review and relevant safety policies are external prerequisites. Do not include executable or sensitive chemical instructions in an unrestricted public claim graph; access-controlled details require appropriate review.

## 7. Threat model and governance

Threats: key theft, Sybil keys, colluding institutions, hidden common data sources, fabricated or selectively reported experiments, data poisoning, conflict-of-interest review, credential concentration, selective forecasting and strategic reporting. Controls: signature verification, registry and group attestation, lineage deduplication, pre-registration, immutable audit trails, independent curators and adjudicators, domain-scoped reputation, bounded priors, evidence-first status, explicit uncertainty, permanent administrative key revocation, and correction in a future deployment. Trust assumptions and residual exposure MUST be documented. The prototype does not solve institutional collusion or verify external artifact contents automatically; it trusts registry classification and the independent authorized curator. Cryptographic integrity is not evidence of physical truth.

Governance proposals require published, versioned policy IDs; threshold changes must not silently rewrite historical status. An appeal can attach counterevidence; production correction events preserve the disputed record and recompute scores as necessary. Replicas eventually exchange signed envelopes and may independently replay them against the same registry/policy checkpoint. Network transport, Byzantine ordering, fork handling, distributed registry trust and policy governance are explicitly outside the current prototype.

## 8. Evaluation plan

1. Synthetic benchmark with fixed ground truth and varying reliability, institutional priors, common control, copied evidence, false observations, missing evidence and corrupted signatures. Compare naive majority, unweighted mean and grouped reputation-weighted forecasts using Brier loss, calibration, accuracy, abstention/coverage and robustness to duplicate votes.
2. Replay public, non-sensitive experimental records only after checking licensing, provenance, scope and safety. Split by time, institution and evidence lineage to avoid leakage; pre-register future outcomes and compare external agents on identical tasks. Track confirmed and failed experimental results.
3. Evaluate candidate plan certificates against a benign, curated domain with known stock and constraints; inject resource/ordering errors, measure soundness of modeled checks, solver performance and how often evidence or inventory is incomplete. Separate logical pass rates from experimentally confirmed outcomes. No empirical improvement is asserted in this draft.

## 9. Relevant interoperability

Open Reaction Database (https://open-reaction-database.org/) provides reaction records and experimental provenance. RDKit (https://www.rdkit.org/) provides molecular representations; AiZynthFinder (https://github.com/MolecularAI/aizynthfinder) provides retrosynthetic planning with a stock abstraction. XDL/Chemputer work (DOI 10.1126/science.abc2986) provides executable protocol representation. SCP proposes an evidence and trust layer that could interoperate with such tools; it does not claim to replace them or establish novelty over all prior art. A broader literature/standards survey is needed.
