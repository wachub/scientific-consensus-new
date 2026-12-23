# Additional stress evaluation: provenance disclosure, adjudication and calibration transfer

**SCP v0.4.0 — supplementary research-administration evaluation, 23 December 2026**

The original [technical evaluation](REPORT.md) found exact duplicate invariance
when provenance is disclosed, a failure under concealed common origin, and
underconfidence of the linear opinion pool. This independent-seed extension
quantifies the transition between these regimes and challenges the integrity of
the adjudicator itself. It evaluates the actual signed ledger without changing
any protocol, reputation rule, status threshold, database schema or workflow
checker. The optional fitted calibrator is an exploratory external benchmark
transform; it is **not** a deployed SCP feature or a new replication policy.

## Reproduce

Run from repository root in Python 3.12:

```sh
python -m pip install -r requirements-benchmark.txt
python -m benchmarks.stress --out evaluation/reproduced/stress
python -m benchmarks.stress_plots --out evaluation/reproduced/stress
python -m benchmarks.stress --quick --out /tmp/scp-stress
python -m unittest discover -s tests -v
```

The full experiment uses seeds 100–111, disjoint from the initial experiment
(seeds 0–11). The **14,400 new paired scenario-claim cases** comprise:

- 16 disclosure conditions × 12 seeds × 40 claims = 7,680 cases;
- seven adjudication conditions × 12 seeds × 80 claims = 6,720 cases.

Different conditions deliberately reuse the same truth, base forecasts and
random streams. The shorter disclosure trials reuse the first 40 base draws
of the longer adjudication trial; these are not 14,400 independent real-world
claims. The original threshold-measurement generator and actual biological
measurement profile are unchanged. Prediction metrics and seed-level
2,000-resample percentile bootstrap intervals follow the
[original methodology](METHODOLOGY.md). Data are available in
[stress_results](stress_results/); each table includes all scenarios,
and all raw (non-timing) output is deterministic with the same inputs.
The benchmark refuses overlap between training and stress seeds.

## 1. Dose-response for concealed provenance

### Design

Add 4, 12 or 20 exact copies of the same low-quality biased predictor, plus
the zero-copy independent control. In each affected condition, conceal 0%,
25%, 50%, 75% or 100% of their common origin. All visible copies cite the
same signed simulated evidence event as the source. Concealed copies use
distinct declared roots and apparent producers (a simulated governance failure,
not a signature forgery). The original predictor, common forecast vectors,
institution priors and lab adjudication stream never change. Every clone has the
same historical forecasts, initial reputation and outcomes as its source.
No method receives future truth at aggregation.

| Added identities | 0% concealed | 25% concealed | 50% concealed | 75% concealed | 100% concealed |
|---:|---:|---:|---:|---:|---:|
| 4 | 94.0% | 90.0% | 86.0% | 78.1% | 70.8% |
| 12 | 94.0% | 78.1% | 60.4% | 51.0% | 47.7% |
| 20 | 94.0% | 64.6% | 50.2% | 46.2% | 46.0% |

Table: SCP classification accuracy, equal-weight seed mean. The independent
zero-copy control achieved 94.0% (95% interval 91.5–96.5%).

![Disclosure stress heatmaps](stress_results/disclosure_accuracy.svg)

With 20 added identities and full disclosure, SCP achieves exactly the
same scores as the matched zero-copy network (maximum absolute numerical
difference across all fully disclosed conditions: 2.22×10⁻¹⁶).
At 25% concealment (five hidden copies), accuracy drops to 64.6%
(60.0–68.5%); at 50% concealment, 50.2% (46.9–53.3%);
at 100% concealment, 46.0% (41.9–50.2%). The unadjusted
reputation baseline is 46.0% regardless of the disclosure fraction
at 20 copies. Vote counts and unweighted means also ignore disclosed
lineage, as intended. This experiment shows a degradation under adversarial
copies, not a universal accuracy law for arbitrary correlated predictors.

### Algebraic explanation (restricted exact-copy invariant)

Let the base source forecast $p$ have reputation $w>0$, let $W>0$
be the total weight of other independent components, and $A$ their
weighted sum. Assume all copy forecasts and histories are identical,
declared grouping joins visible copies only with their source, and each
concealed copy forms one new component.

The group containing the source and any number of disclosed clones has
mean $p$ and capped weight $w$. If $h$ copies are concealed, the
actual aggregation rule consequently gives

$$
S_h=\frac{A+(h+1)wp}{W+(h+1)w},\qquad
S_0=\frac{A+wp}{W+w}.
$$

Subtracting,

$$
S_h-S_0=\frac{h w(p-S_0)}{W+(h+1)w},\qquad
|S_h-S_0|\leq\frac{hw}{W+(h+1)w}.
$$

Thus *the number of concealed copies*, not the total number of disclosed
ones, determines the score disturbance in this controlled model. For
$h=0$, invariance holds exactly algebraically; as $h\to\infty$,
the score tends to $p$. The experiment confirms that three concealed
copies produce the same SCP scores whether there are four or twelve total
copies (matched forecasts and histories). The regression suite checks the
formula directly using real signed ledger events with a mixture of visible
and concealed copies.

This result is a straightforward consequence of the existing component
max-weight rule, not a claim of a new consensus theorem or Byzantine
fault tolerance. The assumptions are substantive: a visible copy with
different learned reputation, nonidentical forecast, overlapping evidence
that bridges other groups, or erroneous common-control declarations may
change the result. No amount of signed messaging alone can verify a
concealed physical origin.

## 2. Adjudication integrity and selection

### Design

Use twelve fixed base agents, no copies, and 80 claims for each seed. Compare
the following conditions:

- **Clean 60%:** exactly 48 of 80 cases per seed chosen by a random rank
  independent of truth and forecasts, with correct reviewed outcome.
- **10%, 30%, 50% noise:** identical selected claims and same error RNG
  stream, with independently flipped outcome labels at the stated
  Bernoulli rates. The empirical observation and signed resolution
  agree with the flipped label; external simulator truth stays unchanged.
- **Selective 60%:** same 48-case resolution budget, but deliberately
  prioritize claims where the low-quality colluder's hard forecast is
  correct; break ties by the independent random rank. All recorded
  labels are correct. This models an extreme selection/publication-bias
  regime, not necessarily an actual laboratory process.
- **Sparse 15%:** 12 random correct resolutions per seed.
- **None:** no reputation updates.

All predictions are evaluated **before** the current resolution against
the independently generated true label, including unadjudicated claims.
The adjudication process is outside the aggregator. Accuracy-based
selection uses simulated truth to choose what is reported, not to inform
predictions. The same original forecasts are fed to each estimator, and
weighted estimators use the same current ledger reputation.

| Condition | Resolutions | Erroneous resolutions | SCP accuracy | Newcomer A reputation | Colluder reputation |
|---|---:|---:|---:|---:|---:|
| Clean 60% | 576 | 0 | 93.6% | 0.871 | 0.541 |
| 10% label noise | 576 | 57 | 93.3% | 0.816 | 0.546 |
| 30% label noise | 576 | 169 | 92.3% | 0.706 | 0.549 |
| 50% label noise | 576 | 281 | 91.8% | 0.603 | 0.584 |
| Selective 60% | 576 | 0 | 92.9% | 0.863 | 0.765 |
| Clean 15% | 144 | 0 | 93.2% | 0.813 | 0.553 |
| None | 0 | 0 | 91.1% | 0.500 | 0.500 |

![Adjudication effect on prediction accuracy and Brier loss](stress_results/adjudication_metrics.svg)

![Final reputation under adjudication stress](stress_results/adjudication_reputation.svg)

With clean 60% adjudication, the newcomer–colluder reputation gap is
0.330 (95% interval 0.294–0.367). Under 50% label noise (281 incorrect
observations among 576 resolutions), it is only 0.019 (−0.028 to 0.063),
and the competent newcomer remains ahead in only 7/12 seeds. The
classification accuracy of the aggregate changes more modestly, because
many independent moderately reliable forecasts remain available.

Selective adjudication inflates the low-quality colluder's reputation
from 0.541 to 0.765, even though every selected experimental label is
correct and the resolution budget matches the clean condition. The newcomer
exceeds the colluder in only 9/12 seeds instead of 12/12. This shows that
independence of an adjudicator's signing identity does not ensure an
unbiased, representative adjudication sample.

Analytically, under symmetric independent label flips with probability $q$,
the conditional expected Brier loss calculated using the observed label
is $(1-q)(p-y)^2+q(p-(1-y))^2$ for a fixed true label $y$.
At $q=0.5$, the recorded label conveys no information about the true
label and the expected credit favors less extreme forecasts. The
proper-scoring-rule argument is with respect to the *observed* outcome,
not unverifiable true outcomes. Selective resolution changes the
distribution being scored; it can bias reputation even without false labels.
The actual ledger correctly applies its defined policy, which cannot
correct mislabeled or selectively omitted observations in this prototype.

## 3. Held-out calibration and distribution shift

The raw SCP consensus score is a linear pool, not a calibrated probability.
We fit an **exploratory external** logistic recalibration map, separately for
each forecast estimator (including majority), using only the 669 *resolved*
independent-network claims from the original seeds 0–11. The transform is

$$
\widehat p=\sigma(a+b\operatorname{logit}(p)),
$$

where logits clip probabilities only at $10^{-6}$ and $1-10^{-6}$.
Fit intercept and slope by minimizing mean binary log loss plus
$0.001(a^2+b^2)/2$, using deterministic Newton steps and backtracking.
The regularization coefficient was chosen as a conventional small fixed
stabilizer, not tuned on test data. All four methods receive exactly the
same labeled training cases. There is no test-set fitting or selection;
parameters are stored in [config.json](stress_results/config.json).
We test the frozen mappings on all 16 disclosure conditions (seeds 100–111).
No transformed value feeds back into the ledger or changes its status policy.

**Fresh independent control (480 held-out claims):**

| Estimator | Raw Brier | Calibrated Brier | Raw ECE | Calibrated ECE |
|---|---:|---:|---:|---:|
| Majority fraction | 0.110 | 0.050 | 0.239 | 0.057 |
| Unweighted probability | 0.158 | 0.058 | 0.307 | 0.097 |
| Reputation only | 0.152 | 0.047 | 0.318 | 0.081 |
| SCP | 0.152 | 0.047 | 0.318 | 0.081 |

In the independent fresh-seed control, SCP Brier loss falls from 0.1523 to
0.0470, a paired change of −0.1053 (95% interval −0.1163 to −0.0947).
ECE decreases from 0.3183 to 0.0813. All baselines also improve; the calibrated
majority fraction has lower ECE (0.0569) than calibrated SCP, and the
calibrated Brier intervals overlap. These results do not establish superiority.

The very same fitted SCP transform **worsens** Brier loss from 0.2764 to
0.5231 under 20 fully concealed copies, a paired deterioration of +0.2467
(95% interval +0.2238 to +0.2716). Calibration trained on clean data sharpens
scores, including misleading scores from an adversarial network. At 20 copies
with only 25% concealment, calibration already increases Brier from 0.1930 to
0.2523. On fully disclosed exact copies the transform behaves exactly as it
does in the clean control, because the raw scores do not change.

![Paired calibration transfer effect](stress_results/calibration_transfer.svg)

**Do not use this mapping as a production confidence estimator.** It is
trained on a simplified synthetic generator, under its initial oracle and
balanced prevalence. Its failure under provenance shift is evidence against
blind deployment of calibration without validating dependence and monitoring
distribution shift. No adjustment has been inserted into SCP itself.

## 4. Limitations and research-administration implications

- These stress experiments use one artificial binary biological measurement
  profile, identical copied forecasts, fixed institutional priors and controlled
  synthetic governance failures. They do not estimate the prevalence of fraud,
  detect undisclosed identities, verify a laboratory's quality, or prove
  robustness against adaptive strategy or other types of dependence.
- The exact-copy algebra explains a restricted designed mechanism check. The
  fresh-seed statistics quantify results under this generator, not an external
  sample of scientific institutions. No empirical scientific outcome or
  physical feasibility has been tested.
- ECE from 40 claims per seed is a descriptive, noisy statistic. Bootstrap
  intervals reflect variation across 12 independent simulation seeds, not real
  institutional/population uncertainty. There are no claims of statistical
  significance or exhaustive comparisons.
- Signed and content-addressed records improve traceability; reliable provenance
  attestation, trustworthy evaluation and representative resolution are
  independent governance requirements. Without them, both reputation and
  calibrated confidence can be misleading.
- The supplementary results support the original conference submission's
  emphasis on the **working protocol, auditability and reproducible stress
  evaluation**, not on replacing empirical assessment with AI votes.

## 5. Deliverables and verification

- [Original evaluation](REPORT.md), [methodology](METHODOLOGY.md), and
  [supplementary results](stress_results/) including per-case predictions,
  per-seed and summary numbers, paired intervals and four new vector figures.
- [Stress and calibration implementation](../benchmarks/stress.py), with
  [plot regeneration](../benchmarks/stress_plots.py).
- [Five regression tests](../tests/test_stress.py) cover paired scenarios,
  the exact-copy equation against signed events, matched resolution budgets,
  selection bias, and the calibration training boundary. CI retains all
  existing PostgreSQL/Docker checks and runs an additional reduced stress test.

Both full stress runs completed locally. All 15 raw/summary/config data files
were byte-for-byte identical in the second run. The four SVG figures were
rendered and visually inspected. Local suite: 67 tests discovered, 60 passed,
seven PostgreSQL tests skipped because a disposable database was unavailable
locally. The reduced stress run passed with figure generation. [GitHub Actions run 51348432405](https://github.com/wachub/scientific-consensus-new/actions/runs/51348432405) passed for implementation commit `f380c68704bf8006991d76150a23ed3f02f20432`: 67/67 tests, real PostgreSQL integrations, both benchmark smoke runs, Docker and persistence checks. The full synthetic stress runs were executed locally.
