# Quantitative evaluation of Scientific Consensus Protocol (SCP v0.4.0)

**Technical evaluation for INPARMA IMPACT 2027 · Innovation in Research Administration**

**Executive summary.** SCP is working open-source software for auditable,
cross-institutional claims, forecasts, evidence and conditional workflow
verification. We tested its *existing* mechanisms without changing the protocol.
A synthetic network evaluation found strong robustness to *disclosed*
duplicate forecasts and provenance, but not to concealed dependence. Simple
majority fractions were better calibrated and had lower Brier loss on the
independent-agent scenario. Competent newcomers overtook institutional priors
under independent adjudication; a separate targeted mutation benchmark
found no incorrect accept/reject decisions. These are **software and model-level
results**, not evidence of laboratory efficacy, physical feasibility, production
deployment performance, or a universal improvement in scientific accuracy.

## 1. Software and reproducible design

The evaluated code is SCP v0.4.0 (implementation at
[1ccdd2e](https://github.com/wachub/scientific-consensus-new/commit/1ccdd2ee0298746eae9061d77b5a8689c86197a2)).
We exercise actual Ed25519-signed claim, forecast, simulation, observation,
review and resolution events in the biology.measurement@2 profile through
`Ledger.append`, use the actual `Ledger.consensus` and profile reputation for
comparison, and exercise the actual `verify_plan` checker. Existing
FastAPI/PostgreSQL 16/Docker deployment remains unchanged.

- **Forecasts:** 12 seeds × 80 externally labelled claims × 9 matched scenarios
  = 8,640 scenario-claim cases, each with four estimators. The 960 ground-truth
  draws are reused across scenarios, not 8,640 independent ground truths.
- **Evidence:** 12 seeds × 9 modes × 4 challenges = 432 cases.
- **Certificates:** 96 valid resource workflows; each has 9 targeted mutants,
  for 960 checks (4, 16, 64 and 128 steps).
- **Scaling:** 18 core-ledger timing runs (8, 32, 128 agents × 10, 50 claims × 3 seeds).

The generator specifies agent reliability, confidence, bias, institutional
priors, disclosure of shared evidence, and independently defined ground
truth. Every estimator sees the same forecasts before adjudication; only
independently resolved cases (669 of 960 base claims) can update reputation.
The paired conditions hold original predictions and truth fixed.
Predictions on unresolved claims remain in the denominator.
Independent seed bootstrap intervals use 2,000 resamples.
Full assumptions, equations, controls, and runnable commands are provided in
[METHODOLOGY.md](METHODOLOGY.md).

## 2. Forecast accuracy, Brier loss and calibration

The table reports mean **accuracy (%) / Brier loss / 10-bin ECE** across seeds.
Higher accuracy is better; lower Brier and ECE are better.
Majority uses the positive vote fraction as its score for calibration and
Brier evaluation. Full per-seed observations and 95% intervals for every
entry are in [consensus_summary.csv](results/consensus_summary.csv).

| Scenario | Majority | Mean probability | Reputation only | SCP |
|---|---:|---:|---:|---:|
| Independent | 92.0 / 0.112 / 0.235 | 91.8 / 0.161 / 0.304 | 93.2 / 0.153 / 0.312 | 93.2 / 0.153 / 0.312 |
| Collusion — disclosed | 43.1 / 0.250 / 0.381 | 42.6 / 0.264 / 0.382 | 48.2 / 0.232 / 0.300 | 93.2 / 0.153 / 0.312 |
| Collusion — concealed | 43.1 / 0.250 / 0.381 | 42.6 / 0.264 / 0.382 | 48.2 / 0.232 / 0.300 | 48.2 / 0.232 / 0.300 |
| Competent copies — disclosed | 88.1 / 0.081 / 0.163 | 88.1 / 0.117 / 0.208 | 88.1 / 0.112 / 0.196 | 93.2 / 0.153 / 0.312 |
| Competent copies — concealed | 88.1 / 0.081 / 0.163 | 88.1 / 0.117 / 0.208 | 88.1 / 0.112 / 0.196 | 88.1 / 0.112 / 0.196 |
| Mixed signals — disclosed | 75.3 / 0.154 / 0.143 | 74.3 / 0.188 / 0.194 | 78.1 / 0.179 / 0.209 | 93.4 / 0.154 / 0.315 |
| Mixed signals — concealed | 75.3 / 0.154 / 0.143 | 74.3 / 0.188 / 0.194 | 78.1 / 0.179 / 0.209 | 78.1 / 0.179 / 0.209 |
| Neutral institution priors | 92.0 / 0.112 / 0.235 | 91.8 / 0.161 / 0.304 | 93.3 / 0.153 / 0.312 | 93.3 / 0.153 / 0.312 |
| High institution priors | 92.0 / 0.112 / 0.235 | 91.8 / 0.161 / 0.304 | 93.1 / 0.153 / 0.311 | 93.1 / 0.153 / 0.311 |

![All forecast metrics with 95% seed intervals](results/forecast_metrics.svg)

**Disclosed low-quality copying.** SCP's accuracy is 93.23% (95% interval
91.98–94.37%), versus 48.23% (45.52–51.04%) for unadjusted reputation
weighting, 43.07% (39.84–46.77%) for majority, and 42.60% (39.37–46.35%)
for mean probability. SCP's mean Brier is 0.1533 (0.1504–0.1560);
unadjusted reputation weighting's is 0.2320 (0.2242–0.2390).
The disclosed clone group receives one component's weight, and identical
predictions and histories make its contribution unchanged to floating-point
precision. This is a concrete check of the implemented dependence rule,
not an empirical discovery that all collusion can be thwarted.

**Concealed copying.** With the same forecast vectors but fabricated distinct
roots/producers, all 22 agents appear independent. SCP's accuracy drops to
48.23%, exactly matching the unadjusted reputation baseline. Cryptographic
authorship authenticates a message, not an independent evidence origin.

**Competent copies.** Duplicating the strongest predictor is not universally
harmful under this generator. Majority Brier improves from 0.1120 to 0.0807,
whereas its classification accuracy falls from 92.0% to 88.1%.
Unadjusted reputation weighting improves its Brier from 0.1533 to 0.1122,
but also loses accuracy. SCP prevents reweighting via duplicated evidence:
its Brier does not improve and its accuracy does not decline. Therefore,
duplicate invariance is not the same as optimizing Brier loss.
 
**Mixed correlated signals.** The disclosed 6-agent group contains a
shared prediction plus occasional independent private predictions. SCP accuracy
is 93.4% with Brier 0.1538, versus 78.1% and 0.1792 when those same correlations
are concealed. The group cap does not exactly preserve the clean score
because the members' predictions and earned reputations differ.
The mixed group is deliberately constructed around a mediocre source,
so the benefit cannot be extrapolated to arbitrary partially correlated groups.

**Calibration limitation.** In the independent network, SCP and unadjusted
reputation achieve 93.2% accuracy, but Brier 0.1533 and ECE 0.3117 versus
majority's Brier 0.1120 and ECE 0.2347. SCP's score is a linear opinion pool,
not a calibrated posterior. When conditionally independent signals mostly
agree, the pool tends to remain near 0.5 relative to the observed truth rate.
The hard-vote fraction is more extreme and happens to reduce Brier here.
The strong independent-case discrimination and weak probability calibration
are not contradictory. No calibration fitting was performed. Reliability
diagrams use pooled cases for descriptive visualization; empty bins are omitted
and low-occupancy points may be unstable.

![Reliability diagrams](results/calibration.svg)

### Paired perturbation results

Mean absolute change in score and mean change in Brier loss versus the
same independent 12-agent network. Positive Brier change is worse.
For institution sensitivity, the comparator is the same agents with .50
institution priors. All Brier changes have seed-bootstrap intervals in
[paired_summary.csv](results/paired_summary.csv).

| Scenario | Majority Δ Brier | Mean Δ Brier | Reputation Δ Brier | SCP Δ Brier | SCP absolute score shift |
|---|---:|---:|---:|---:|---:|
| Collusion — disclosed | +0.1384 | +0.1023 | +0.0786 | +0.0000 | 0.0000 |
| Collusion — concealed | +0.1384 | +0.1023 | +0.0786 | +0.0786 | 0.1468 |
| Competent copies — disclosed | -0.0313 | -0.0445 | -0.0412 | +0.0000 | 0.0000 |
| Competent copies — concealed | -0.0313 | -0.0445 | -0.0412 | -0.0412 | 0.1258 |
| Mixed signals — disclosed | +0.0417 | +0.0264 | +0.0259 | +0.0004 | 0.0043 |
| Mixed signals — concealed | +0.0417 | +0.0264 | +0.0259 | +0.0259 | 0.0718 |
| High vs neutral priors | +0.0000 | +0.0000 | +0.0006 | +0.0006 | 0.0016 |

![Paired perturbation measurements](results/paired_effects.svg)

The disclosed mixed-signal SCP Brier change was +0.00043 (95% interval
+0.00010 to +0.00075), versus +0.02591 (+0.02133 to +0.03066) without
correlation adjustment. This is scenario-specific. A group cap may
also merge well-informed independent subgroups via shared roots or
a chain of overlapping evidence; the current evaluation does not establish
an optimal correlation model.

## 3. Reputation and institutional priors

After 80 presented claims (mean 55.75 independent adjudications), the strongest
newcomer's reputation rose from 0.50 to 0.869 (95% interval 0.849–0.888).
Institution A rose from 0.65 to 0.783 (0.767–0.798), B to 0.664
(0.646–0.682), and C to 0.758 (0.737–0.778). The strongest newcomer
exceeded all three institutional agents at the end of all 12 independent
runs. The low-quality colluder's mean final reputation was 0.523.
These measurements are earned scores, not probabilities of scientific truth.

![Selected reputation trajectories; bands show seed bootstrap intervals](results/reputation.svg)

Increasing institutional priors from 0.50 to 0.70 while holding forecasts
fixed changed SCP scores by 0.00164 on average, with mean Brier deterioration
+0.00057 (95% interval +0.00043 to +0.00073). The mean absolute score shift
was 0.00394 in the first quarter, declining to 0.00059 in the last quarter.
The fixed prior mass of four makes the direct effect of initial priors on
reputation diminish with scored outcomes. This does not establish robustness
to selection bias, unequal adjudication opportunities, sophisticated strategic
reporting or inaccurate adjudicators; all forecasts were submitted and the
resolution sample is chosen independently of performance.

## 4. False identification of independent experimental support

All 48 constructed cases per mode are counted, not just successful ones.
The table reports the number with ≥2 supporting origins (ground truth) or
records/groups (algorithmic count). The last column is SCP status.

| Evidence mode | True origins ≥2 | Raw records ≥2 | SCP groups ≥2 | SCP status |
|---|---:|---:|---:|---|
| Distinct independent support | 48 | 48 | 48 | 48 replicated |
| Duplicate artifact | 0 | 48 | 0 | 48 provisional |
| Shared root, distinct artifact | 0 | 48 | 0 | 48 provisional |
| Concealed shared origin | 0 | 48 | 48 | 48 replicated |
| Conflicting support/opposition | 0 | 0 | 0 | 48 contested |
| Inconclusive observation | 0 | 0 | 0 | 48 provisional |
| Missing observation | 0 | 0 | 0 | 48 provisional |
| Unreviewed second record | 0 | 0 | 0 | 48 provisional |
| Independent erroneous positives | 48 | 48 | 48 | 48 replicated (truth false) |

![Evidence independence challenge](results/evidence.svg)

In the 336 cases with fewer than two actual reviewed supporting origins,
naive record counts falsely identified 144 (42.9%); SCP falsely identified
48 (14.3%). All 96 disclosed shared-root/digest duplicates are caught.
All 48 concealed cases are missed. These fractions measure the specified mix
of challenge modes, **not** the real frequency of duplication or false
replication. Moreover, the 48 independently erroneous-positive cases pass
the replication policy though their claim truth is false. Independent support,
agreement and physical truth are distinct. Signed provenance and independent
review help make claims auditable; they do not establish empirical truth.
The application cannot authenticate laboratory provenance from cryptographic
digests alone.

## 5. Conditional workflow certificates

| Check category | Number | Correct decision |
|---|---:|---:|
| Valid | 96 | 96 accepted |
| Dependency-order violation | 96 | 96 rejected |
| Resource availability violation | 96 | 96 rejected |
| Incompatible unit | 96 | 96 rejected |
| Capacity violation | 96 | 96 rejected |
| Conservation violation | 96 | 96 rejected |
| Numeric invariant violation | 96 | 96 rejected |
| Boolean invariant violation | 96 | 96 rejected |
| Unknown required inventory | 96 | 96 rejected |
| Final-goal mismatch | 96 | 96 rejected |
| **Total** | **960** | **960 correct** |

No false acceptances or false rejections were observed. All fault families
are represented at each step count, with 24 witnesses per fault/size.
Specific rejection codes are recorded (e.g., insufficient resource,
incompatible dimension, invalid dependency schedule, conservation or invariant
violation). The median valid-check latency increased from 0.573 ms for 4
steps to 8.227 ms for 128 steps. These plan models have random flow quantities
and extra dependency edges, but only four resources, two conserved groups,
serial schedules, and single-fault mutations. They test targeted conditions,
not all possible errors or real physical processes.

## 6. Computational performance

| Agents | Claims | Signed events | Median elapsed (s) | Median events/s | Median final query (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 10 | 120 | 0.029 | 4094 | 0.025 |
| 8 | 50 | 600 | 0.174 | 3452 | 0.050 |
| 32 | 10 | 360 | 0.087 | 4144 | 0.150 |
| 32 | 50 | 1800 | 0.533 | 3380 | 0.248 |
| 128 | 10 | 1320 | 0.336 | 3926 | 1.245 |
| 128 | 50 | 6600 | 1.622 | 4069 | 1.520 |

![Checker and signed-ledger runtime](results/runtime.svg)

Times are measured on a Linux x86-64 host with exposed AMD EPYC 9V74 CPU,
Python 3.12.16 and cryptography 50.0.0. Values are medians, not guaranteed
bounds, and may vary. The largest run processes 6,600 signed ledger events,
including forecast adjudication, in median 1.622 s.
**These are in-memory ledger timings**, not HTTP or PostgreSQL timings.
The real service replays the full journal for reads and validation; its
end-to-end latency and scale may be quite different. No real distributed
institution, database load, network, or multi-writer federation was benchmarked.

## 7. Research-administration relevance and limitations

The software changes how collaborative records can be audited: signed authorship
and immutable claim identity, review and independent outcome history, explicit
unknown values and uncertainty, correlation-aware consensus and conditional
resource-check reports. A laboratory or consortium could adopt a common,
versioned representation to improve provenance capture and reproduce modeled
workflow checks without trusting the numerical aggregate alone. The evaluation
supports these mechanisms on controlled workloads, supplying concrete
positive and negative examples rather than declaring the system a truth oracle.

Principal limitations are:

1. Synthetic, balanced binary threshold claims in one existing biological
   measurement profile; there is no real clinical/biological dataset or
   laboratory trial. Chemistry and physics adapters exist but this numerical
   benchmark has not separately validated them.
2. Parametric synthetic agent signals, fixed copy sizes, no adaptive attacker,
   no strategic abstention or independently measured institutional priors.
   The declared correlations are deliberately exposed or fully concealed;
   partial, uncertain and transitive dependence need broader study.
3. A scripted curator and correct independent adjudicator; selective,
   correlated or erroneous outcomes may distort earned reputation.
4. Linear averaging is not properly calibrated merely because individual
   Brier credits are used. No new calibration model or consensus mechanism
   is introduced here. Comparison with external probabilistic ensemble
   frameworks is outside this controlled four-method ablation.
5. Finite-seed Monte Carlo intervals are not generalization intervals for real
   science. Evidence and certificate trials are designed test cases, not
   independently sampled real-world failures. A 100% observed mutation score
   does not establish formal soundness or experimental safety.
6. Scaling measures the in-memory kernel and not the database, federation or
   experiment execution. Existing PostgreSQL/Docker integrations are separately
   tested by the service's CI. Production governance and trust verification
   remain unresolved.

This work contributes a **reproducible quantitative evaluation and fault-injection
suite of an executable prototype**, not a claimed novel theorem or real-world
scientific breakthrough. The strongest submission framing is an auditable
infrastructure prototype with measurable strengths, explicit limitations and
a realistic path toward cross-institutional scientific collaboration.

## 8. Artifacts

- [Conference abstract](ABSTRACT.md) (under 350 words).
- [Detailed methodology and replay commands](METHODOLOGY.md).
- [All measured summary tables and compressed raw rows](results/).
- [Benchmark code](../benchmarks/) and [regression tests](../tests/test_benchmarks.py).
- [Main deployment guide](../DEPLOYMENT.md).

Local verification: the ordinary suite ran 62 tests (55 passed; 7 PostgreSQL
tests skipped because a disposable database was not available locally).
The full benchmark and its reduced CI smoke configuration ran successfully;
the figures were rendered and inspected. A second full run reproduced all 17
non-timing raw/summary files byte-for-byte, including all 8,640 forecasts, all
432 evidence trials and all per-scenario reputation traces. The 960 workflow
labels, decisions and rejection reasons matched exactly after excluding runtime. The existing v0.4.0 GitHub Actions
integration results remain documented in [TEST_REPORT.md](../TEST_REPORT.md).
The new [GitHub Actions run 51340414212](https://github.com/wachub/scientific-consensus-new/actions/runs/51340414212) passed at evaluation commit `5d27b6c2a7d094b1266545f9adc859b0826edb0b`: all 62 tests passed, including seven actual PostgreSQL integration tests, followed by the benchmark smoke run, Docker build/health, seven signed workflows, linked plan checking and persistence after container recreation. This does not change the scope of the separate in-memory performance benchmark.

## Supplementary evaluation

See [STRESS_REPORT.md](STRESS_REPORT.md) for the additional fresh-seed stress
experiments on partial provenance disclosure, adjudication quality/selection,
and held-out calibration transfer, and [ABSTRACT_REVISED.md](ABSTRACT_REVISED.md)
for an updated conference abstract. The primary evaluation above is unchanged.
