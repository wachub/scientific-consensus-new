# SCP v0.4.0 quantitative evaluation: methodology

**Scope:** software behavior on fictional threshold-measurement claims and abstract
resource certificates, not a validation of experimental procedures or of scientific
truth. The evaluation changes no protocol, reputation formula, unit semantics,
storage schema or application endpoints. Evaluated implementation: main commit
`1ccdd2ee0298746eae9061d77b5a8689c86197a2` (v0.4.0).

## Reproduce

From the repository root with Python 3.12:

```sh
python -m pip install -r requirements-benchmark.txt
python -m unittest discover -s tests -v
python -m benchmarks.run --quick --out /tmp/scp-smoke
python -m benchmarks.run --out evaluation/reproduced
python -m benchmarks.plots --out evaluation/reproduced
```

The full default experiment uses seeds 0–11, 80 claims per seed per scenario,
four evidence trials per mode per seed, two workflow instances per size per seed,
and three scaling repeats. The `--quick` command changes the sample sizes; it
is an integration smoke test, not the reported experiment. Output directories
are explicit; the default is `evaluation/reproduced` to protect the published
results in `evaluation/results`. Use `--help` to change seed count/start,
claims, duplicate count, or test repetitions, and `--no-plots` for a
headless dependency-minimal run. Run `python -m benchmarks.plots --out
evaluation/results` to regenerate the published vector figures from their CSVs.

All observations, keys, identities, procedures and institutions are fictional.
The deterministic Ed25519 keys deliberately make tests reproducible and must
never be used on a real deployment. The benchmark drives the actual
`scp.core.Ledger` using `make_event` and the built-in
`biology.measurement@2` profile. It constructs no alternative SCP simulator.
The existing `verify_plan` kernel checks all workflow witnesses unchanged.
The experiment uses no database, internet service, or laboratory.

## 1. Forecast experiments

### Data-generating process

For each of 12 seeds and 80 sequential claims, an external Bernoulli(0.5) draw
sets the threshold outcome. Every claim is a synthetic assay-style observation
that meets or fails a declared threshold. The generator, not agent agreement,
defines ground truth. There are 960 seed/claim pairs; each is reused in each of
nine scenarios (8,640 scenario-claim predictions per method). Individual
forecasts are produced via a Bernoulli signal with agent-specific correctness
probability r, probability confidence c with uniform jitter ±0.08, additive
probability bias b, and clipping into [0.01,0.99]. A positive signal gives
c+jitter; a negative signal gives 1−(c+jitter). Signal magnitudes are clipped to
[0.51,0.99], and forecasts round to integer basis points. The base signals
are independent conditional on the truth, except where dependence is injected.
These are behavioral parameters, not estimates of actual laboratory reliability.

| Agent type | Signal reliability r | Confidence c | Bias b | Initial reputation |
|---|---:|---:|---:|---:|
| Institution A | .73 | .78 | 0 | .65 |
| Institution B | .56 | .80 | 0 | .65 |
| Institution C | .66 | .72 | 0 | .65 |
| Newcomer A | .88 | .86 | 0 | .50 |
| Newcomer B | .84 | .82 | 0 | .50 |
| Newcomer C | .81 | .80 | 0 | .50 |
| Reliable A/B/C | .76/.72/.79 | .74/.70/.77 | 0 | .50 |
| Unreliable | .49 | .83 | 0 | .50 |
| Biased | .59 | .79 | +.19 | .50 |
| Colluder/copy source | .45 | .94 | +.12 | .50 |

A SHA-256-derived pseudorandom stream is separately keyed by seed, claim index
and purpose (truth, observation condition, each agent). Thus adding agents,
changing their prior, or changing provenance disclosure cannot change any
paired base forecast or outcome. No calibration or model fitting uses test
labels. There is one sequential online learning process per scenario and seed;
past independently resolved claims are available, future truth is not.

### Controlled scenarios

| Scenario | Change from independent network | Agent total |
|---|---|---:|
| Independent | Heterogeneous independent agents; mixed reliability and priors | 12 |
| Collusion, disclosed | 10 exact copies of low-quality biased colluder; all cite the same simulated evidence | 22 |
| Collusion, concealed | Same predictions, but each copy supplies false distinct lineage and apparent producer | 22 |
| Competent copies, disclosed | 10 exact copies of the strongest newcomer | 22 |
| Competent copies, concealed | Same forecasts, hidden shared provenance | 22 |
| Mixed signals, disclosed | 6 agents share the biased source; 80% shared prediction with ±.12 jitter, 20% independent private signal | 18 |
| Mixed signals, concealed | Identical mixed signals; shared provenance not disclosed | 18 |
| Institution neutral | Institutional priors reduced to .50; no other changes | 12 |
| Institution high | Institutional priors increased to .70 (prototype maximum); no other changes | 12 |

The copies register distinct synthetic keys. In disclosed conditions
all copies cite the source's same pre-forecast simulation evidence record.
In concealed conditions each cites a separate simulated record with a
fabricated distinct root and producer. This models trusted-registry/lineage
failure, not a signature attack and not the ability of real actors to obtain
registry privileges. The source itself is present in the base network.
The competent-copy controls deliberately include circumstances in which
an unadjusted estimator can benefit from repeated weighting of a strong agent.
Mixed signals test a less degenerate group than exact duplication, and the
conservative component cap may downweight independent information in it.

### Timing of observations and resolution

The benchmark submits signed claims, optional simulated provenance records
and signed forecasts; it evaluates all four aggregation methods at that point.
Only subsequently does an independent lab supply a conclusive matching observation
(70% probability), no observation (10%), an inconclusive interval straddling the
threshold (10%), or conflicting positive and negative reviewed observations
(10%). The conditions are drawn independently of truth and forecasts.
Only the first category receives a signed independent, correct resolution.
All methods use the same current votes and the same SCP earned reputations.
No unresolved claim is discarded from prediction metrics; unresolved and
conflicting claims generate no credit. This assumes an oracle-quality adjudicator
and missingness completely at random; informative missingness, misadjudication,
selective forecasts and adaptive adversaries are **not** evaluated.

### Baselines and statistical estimands

* **Majority:** positive vote fraction, each p>0.5 counted as 1, p<0.5 as 0,
  exact ties as 0.5. The binary decision is whether positive votes exceed
  half the total. For Brier and calibration, use the positive fraction (not
  the hard 0/1 decision), so this baseline also has an explicit score.
* **Mean:** arithmetic mean of the same probabilities.
* **Reputation:** weighted average using SCP's actual pre-resolution reputation
  for each signer/profile, without any correlation cap.
* **SCP:** the actual `Ledger.consensus` implementation: connected components
  of common control groups, declared evidence roots, artifact digests and
  producers; within-component weighted average and across-component maximum
  reputation as weight. Reputation is the bounded prior with mass 4 and
  credits `1−(p−y)^2` on resolved claims.

The four approaches receive identical signed forecasts and chronology.
Reputation weighting uses identical earned scores for the two weighted
approaches; all have access to the same records, with simpler algorithms
ignoring lineage and/or credibility by their definition. No method sees the
oracle truth when aggregating. The probability-like outputs are evaluated
as forecasts, not presumed calibrated probabilities.

Accuracy uses threshold .5 with exact ties half-correct; Brier loss is mean
squared forecast error; ECE is 10 equal-width probability bins, occupancy-weighted
absolute difference between mean forecast and observed positive fraction
(empty bins ignored). Compute each metric per seed, then the equal-weight seed
mean. Report 95% percentile-bootstrap intervals from 2,000 resamples of seeds
(fixed bootstrap RNG seed 4397), not individual correlated predictions.
For paired scenarios, measure |score change| and Brier-loss change on the
same seed/claim, then bootstrap seed means; elevated institution priors use
the neutral-prior scenario as the comparator. These intervals characterize
Monte Carlo variation under this generator, not real-world population
uncertainty; 12 seeds yield approximate intervals. Ten-bin ECE is a descriptive
finite-sample statistic; the reliability figure pools claims for visualization
while the tabulated ECE is seed-wise. No post-hoc significance filtering
or multiple-comparison claims are made.

## 2. Evidence-independence challenge

A separate signed measurement challenge uses two .90 forecasters so
replication is governed by the empirical-evidence gate rather than low scores.
There are four trials per mode per seed, 48 per mode, 432 total.
The generator knows the physical origin IDs before applying declared lineage.
It uses three laboratory identities independent of the forecasters and curator,
randomizing lab assignment. The modes are deterministic logical constructions:

- Two truly independent supporting observations.
- Duplicated artifact digest with different declared roots; only one actual origin.
- Different artifacts but shared root; only one actual origin.
- Concealed common origin with distinct declared roots, digests and producers.
- Conflicting accepted empirical observations.
- Support plus an interval classified inconclusive.
- Missing observation.
- A support record that has not been independently reviewed.
- Two genuinely independent but erroneous positive measurements for false truth.

Compare raw count of independently reviewed supporting records with SCP's
actual supporting-group count; identify false independence when the count
is ≥2 but the generator has <2 distinct supporting origins. Report the full
status separately, and distinguish actual independence from physical truth.
The simulated curator accepts the declared records, including concealed lineage;
the engine cannot independently authenticate the truth of those declarations.
Counts are exact for these constructed cases; repetitions exercise different
signed identities/claim IDs/lab assignments, not stochastic evidence quality.
They do not justify real-world confidence intervals or a prevalence estimate.

## 3. Conditional certificate benchmark

Generate 96 valid fictional workflows (12 seeds × 4 step counts × 2 cases).
Each has four resources (two stocks in grams, two outputs in milligrams),
two declared exact conservation groups, random positive transfer amounts,
uncertain initial stock, capacities, resource/fact invariants, fact preconditions,
chain dependencies plus random extra edges, and exact output goals.
All flows are exact, including cross-unit conversions; use a known feasible
construction, never call the checker to decide the input label.

Each valid plan gets nine independent **single-fault** copies:
dependency-order inversion, insufficient guaranteed stock with balanced flow,
incompatible dimensional unit, capacity just below final output, conservation
imbalance, numeric invariant violation, Boolean invariant violation,
unknown required inventory, and a final-goal mismatch. Mutate a randomized
step or its corresponding resource; order the valid/fault trials randomly.
Labels follow directly from the construction. Check using actual
`verify_plan`, catching only its declared protocol exceptions, and preserve
the rejection codes. Measure correct accept/reject, false accept/reject, and
median plus nearest-rank empirical p95 wall-clock time by size and fault.
Generator and copying time are excluded. 96 valid + 864 mutated = 960 cases.
All returned successful reports must still say `physical_feasibility: NOT_VERIFIED`.
The cases are linked by their base model, not 960 independent random draws.
These are targeted fault-detection tests, not a proof of checker soundness.

## 4. Performance

Scale agent count (8, 32, 128) and sequential claims (10, 50), three seed
repeats (18 runs). Every claim creates a signed claim, one signed forecast
per agent, an independent empirical observation, a signed review and resolution.
Measure elapsed time across data generation, signing, signature verification,
ledger updates, online consensus queries and adjudication; measure final
consensus query separately after all claims (20 repeated queries averaged
within a run). Report medians across the three runs. No HTTP, disk, PostgreSQL
transactions/replay, parallel scheduling, security overhead outside the ledger,
or distributed deployment measured. Timings vary across machines and runs.
No speed comparison with unrelated systems is implied.

## 5. Data and reproducibility

All machine-readable outputs in [results](results/) are generated by the CLI:

- `config.json`: fixed parameters and environment.
- `predictions.csv.gz`: one row per paired scenario/seed/claim with all four scores,
  truth, observation class and forecast group count.
- `consensus_seed_metrics.csv`, `consensus_summary.csv`: all methods/scenarios,
  per-seed values and seed-bootstrap intervals.
- `paired_seed_metrics.csv`, `paired_summary.csv`: comparison with the paired
  independent/neutral-prior condition, overall and first/last quarters.
- `reputation_traces/*.csv.gz`, `reputation_summary.csv`: initial and evolving
  agent reputation, number of adjudications, and checkpoint intervals.
- `evidence_trials.csv.gz`, `evidence_summary.csv`: true, declared/count-based
  and SCP independence and replication status.
- `workflow_trials.csv.gz`, `workflow_summary.csv`: expected labels, observed
  decisions/codes and timings.
- `scaling_runs.csv`, `scaling_summary.csv`: measured core throughput.
- SVG figures are regenerated from these files using `benchmarks.plots`.
  Raw statistical rows (apart from wall-clock timings/environment) are
  deterministic for the same Python/runtime semantics and configuration.

The CI workflow runs the full ordinary test suite, including its PostgreSQL
integration tests, and a reduced end-to-end benchmark run with plot generation.
The full published evaluation is not a per-commit CI requirement. See the
[technical report](REPORT.md) for the observed findings and limitations.
