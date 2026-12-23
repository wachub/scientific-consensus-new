# Published-data case study: provenance-aware interlaboratory measurement replay

**Scientific Consensus Protocol v0.4.0 · 23 December 2026 · research administration**

## Executive summary

We exercised the actual signed SCP ledger using the experimental data accompanying
Mager et al., *ACS Synthetic Biology* (2023), rather than simulated scientific
measurements. We extracted **272 paired OD730 endpoints from 34 published
workbooks, nine measurement settings and eight conservative institutional blocks**.
All workbooks were verified against a pinned upstream Git commit and their
SHA-256 digests. We studied 32 illustrative threshold queries and independently
held out each institutional block in a retrospective prediction exercise.

SCP retained the same supporting/opposing/inconclusive component counts when each
observation was copied by a separate, disclosed setting-specific uploader. It
also retained all forecast scores to numerical tolerance under 1,792 paired
forecast-copy interventions. However, when a common uploader copied records from
all settings, SCP merged the components: an important limitation for scientific
repositories. Majority voting had lower Brier loss in this particular dataset,
both before and after copying. No real-world reputation learning, experimental
adjudication, or prospective validation is claimed.

## 1. Data and attribution

- Maurice Mager, Hugo Pineda Hernandez, Fabian Brandenburg, et al.,
  “Interlaboratory Reproducibility in Growth and Reporter Expression in the
  Cyanobacterium *Synechocystis* sp. PCC 6803,” *ACS Synthetic Biology*
  **12**, 1823–1835 (2023).
  [Article DOI: 10.1021/acssynbio.3c00150](https://doi.org/10.1021/acssynbio.3c00150).
  [PubMed](https://pubmed.ncbi.nlm.nih.gov/37246820/).
- Authors' [public data repository](https://github.com/hugo-pH/cyano_interlab),
  pinned commit
  [64db1c165fd73ed0ca21dcd9e2fc2590e9323ec9](https://github.com/hugo-pH/cyano_interlab/tree/64db1c165fd73ed0ca21dcd9e2fc2590e9323ec9).
  Associated [supporting data DOI](https://doi.org/10.6084/m9.figshare.21525747.v5).

The article investigates experimental reproducibility using spectrophotometry
and fluorescence at multiple laboratories. The authors report instrument-related
differences and differences between incubators; the common strain origin also
means laboratory labels cannot prove independence. We use only two columns of
the spectrophotometer measurement sheet, not plate-reader data, fluorescence,
plasmid data or experimental procedures. We do **not** reproduce the authors'
growth-rate regression, claim that our thresholds appeared in their paper, or
infer biomass or growth rate from the endpoint ratio.

The [source manifest](empirical_data/source_manifest.json) identifies each
workbook, length, Git blob SHA-1, SHA-256 and source commit. The [narrow factual
extract](empirical_data/od_endpoints.csv) retains the source path, sheet row,
original sample label and biological-replicate field, grouped location and
the two reported OD values. The study authors are credited for the underlying
measurements. We do not redistribute their original workbooks or source code;
the upstream repository does not advertise a code license. The extract is a
small numerical subset used for reproducible scientific analysis. The original
article is openly available under CC BY; that does not automatically license
unrelated repository content.

All 34 workbooks under the pinned `data/experiments/` directory were included.
Each supplied one pair for each of the eight source sample labels (272 pairs;
544 scalar endpoints); no missing or nonpositive selected endpoints were found.
The directory name, rather than the spreadsheet's sometimes absent or
inconsistent Location cell, is used as the measurement-setting identifier, as
in the authors' raw-data loading approach. The two Düsseldorf settings have
one conservative institutional block; the other seven directory labels each
have a separate block. Hence nine settings, eight blocks (not an assertion
that every block is biologically or statistically independent). Recorded
replicate numbers can repeat across files; unique run identifiers are pinned
workbook path + sheet row.

## 2. Reproduce

From repository root, Python 3.12:

```sh
python -m pip install -r requirements-benchmark.txt
python -m benchmarks.empirical --out evaluation/reproduced/empirical
# Optional, regenerates independently replayable public demo signatures and bundles
python -m benchmarks.empirical --audit --out evaluation/reproduced/empirical-audit
python -m unittest discover -s tests -v
```

For independent extraction, use the original source workbooks, either from a
local checkout at the pinned commit or downloaded to a new cache:

```sh
python -m pip install -r requirements-empirical-data.txt
python -m benchmarks.empirical_data --source /tmp/cyano-source --download \
  --out /tmp/od_endpoints.csv
cmp /tmp/od_endpoints.csv evaluation/empirical_data/od_endpoints.csv
```

Without `--download`, no network is used. A changed or missing workbook fails
closed. The committed extract is protected by its SHA-256 and validated against
the full workbook/sample cross-product. On the development machine all 34
workbooks were retrieved via GitHub, their Git blob SHAs checked, and the
extract was regenerated byte-identically. The benchmark itself runs offline.
[Machine-readable results](empirical_results/) include all query results, every
held-out forecast and observed label count (`holdout.csv.gz`), metrics, JSON
summary, and publication figures in PDF and PNG. The optional audit journal
contains the public demo registry, signed observation events and content-addressed
artifact bundles; it is intentionally generated rather than checked in.

## 3. Measurement claims and evidence provenance

For each original sample label and run, define the observed ratio

`r = reported OD730(24 h) / reported OD730(0 h)`.

Ratios use exact rational arithmetic on the decimal serialization of the
published spreadsheet values. The four illustrative thresholds 1, 2, 4, 8
form a simple power-of-two grid applied to all eight sample labels; none are
clinical or biological acceptance criteria and the retrospective analysis was
not preregistered. The claim asks whether the recorded ratio is at least the
threshold; it is not a universal claim about future experiments. The study DOI,
pinned revision, sample label, ratio method, dimensionless unit, threshold and
scope are part of the signed `biology.measurement@2` context.

The primary representation is one observation per measurement setting and
sample. The arithmetic mean of its recorded run ratios is the nominal value,
and the minimum/maximum form a closed descriptive empirical range. This is
**not a confidence interval, physical measurement error bar, or proof of a
population parameter**. The actual existing SCP profile verifies the numerical
classification: support if minimum >= threshold, oppose if maximum < threshold,
otherwise inconclusive. Other views are run-level degenerate point intervals,
nine separate setting control groups, and a conservative shared-strain-root
sensitivity. The latter two are sensitivity assumptions, not measured
true-independence labels.

The signed empirical event points to an artifact bundle whose digest commits
to the exact endpoint rows, upstream hashes, sheet and transformation;
individual workbook SHA-256 values are lineage roots. Imported signer and
curator names and deterministic Ed25519 keys are explicitly **demo replay
identities**: neither the data authors nor labs participated in SCP or signed
anything. The curator's review certifies import/schema conformance in this
replay, not peer assessment, experimental independence or accuracy of each
measurement. Original electronic records do not contain validated forecast
histories, so no actual institutional reputation is assigned or updated.
There are no resolution events. Without forecasts the core reports
`UNASSESSED`, unless opposing evidence triggers `CONTESTED`; even unanimous
observations do not manufacture a `REPLICATED_SUPPORT` status.

### Results: primary empirical range view

| Ratio threshold | Queries | Raw support / oppose / inconclusive records | Supporting / opposing / inconclusive components | Status |
|---:|---:|---:|---:|---|
| 1 | 8 | 72 / 0 / 0 | 64 / 0 / 0 | 8 unassessed |
| 2 | 8 | 68 / 0 / 4 | 63 / 0 / 1 | 8 unassessed |
| 4 | 8 | 1 / 47 / 24 | 1 / 39 / 24 | 8 contested |
| 8 | 8 | 0 / 72 / 0 | 0 / 64 / 0 | 8 contested |
| **Total** | **32** | **141 / 119 / 28** | **128 / 103 / 25** | **16 contested / 16 unassessed** |

A mixed component is classified by the existing SCP rules: any opposing
member makes it opposing; otherwise any supportive member makes it supporting;
only wholly inconclusive groups are inconclusive. This explains differences
between raw counts and grouped counts (including the shared Düsseldorf block).
A `CONTESTED` status includes unanimous opposing evidence (e.g. threshold 8);
the prototype does not have a distinct rejected-without-resolution status.

### Results: replication accounting and repository-ingest limitation

| Observation view | Original records | Original supporting components (sum over queries) | Duplicated records | Supporting components after duplication |
|---|---:|---:|---:|---:|
| Setting ranges, eight institutional blocks | 288 | 128 | 576 | 128 |
| Setting ranges, nine control groups | 288 | 141 | 576 | 141 |
| Setting ranges, common origin root | 288 | 16 | 576 | 16 |
| Run-level points, eight blocks | 1,088 | 126 | 2,176 | 126 |

Each original observation is re-uploaded once by a separate demo identity for
its setting, preserving the actual artifact digest and roots. Across all 128
mode-query comparisons the existing ledger preserved all component counts and
statuses. In the run-point view, eight queries have at least two supportive
records but fewer than two supporting components, so counting observations as
independent support overstates replication under the declared grouping policy.
With a shared study-origin root the total supporting components fall to 16;
this demonstrates dependence on the independence model, not an estimate of
true independent evidence. The score is absent in these observation-only
experiments.

**Important failure/limitation:** if one additional common uploader reposts
every record, its control-group edges connect all the origins. In the primary
view the cumulative record count rises from 288 to 864 (each original, its
setting-specific copy, plus its central copy); *supporting* records increase
from 141 to 423, yet supporting components collapse from 128 to 16. There is
one component per query. This is conservative against false independence
but can erase actual inter-site diversity under repository-mediated ingestion.
The current protocol conflates submitting identity with experimental producer
for grouping; central portals need explicit producer/submitter separation with
authenticated source lineage in a future version. We did not change the kernel
or hide this result.

![Supporting records versus components](empirical_results/evidence_groups.png)

## 4. Retrospective held-out institution concordance

We separately asked whether the consensus machinery can aggregate probabilities
derived from real measurements, **without** labeling a held-out observation
as scientific truth. For every institutional block, sample and threshold,
hold out the entire block. Each of the other seven blocks contributes one
forecast computed exclusively from its measured runs:
`p = (count(r >= threshold) + 1)/(n + 2)` (Laplace smoothing; rounded to basis
points). It references its own reviewed empirical range bundle and uses equal
default prior 0.5. The held-out endpoint labels never enter the claim's ledger,
nor do they update reputation. The labels are retrospective recorded outcomes
only. The regression tests perturb held-out data and check that all predictions
remain unchanged.

Compare the actual SCP aggregation and the same three baselines as the synthetic
benchmark (majority vote fraction, mean probability and reputation-weighted
mean). Identical equal priors make the latter two equivalent; in the clean
case SCP also equals these because each training block has its own lineage.
For each of 256 base query-fold cases (8 folds x 8 labels x 4 thresholds), we
repeat the consensus calculation with ten additional equal-prior replay
forecasters submitting the exact same prediction and citing the **same signed
evidence** from one training block. We exhaust all seven possible source
blocks, giving 1,792 paired copy cases, not 1,792 independent trials. Every
source is tested, including well- and poorly aligned ones. No source is
selected for favorable performance. All four estimators see the same forecasts.

Brier loss and threshold-0.5 classification accuracy are averaged across the
held-out runs within each case, then cases within each held-out block, then
the eight blocks equally. The duplicated stage also averages all seven
possible copy sources. The four thresholds are nested and samples within a
workbook share conditions; therefore we report descriptive between-fold
min/max Brier values in the machine-readable metrics, not inferential CIs
or independent-trial p-values. In particular, thresholds 1 and 8 are trivial
in this dataset, so the intermediate thresholds 2 and 4 are reported separately.

| Algorithm | Brier original | Brier +10 copies | Accuracy original | Accuracy +10 copies | Maximum absolute probability change |
|---|---:|---:|---:|---:|---:|
| Majority vote fraction | **0.0461** | **0.0543** | 95.09% | 93.44% | 0.5042 |
| Mean probability | 0.0657 | 0.0686 | 95.09% | 93.44% | 0.2960 |
| Reputation weighted | 0.0657 | 0.0686 | 95.09% | 93.44% | 0.2960 |
| SCP | 0.0657 | 0.0657 | 95.09% | 95.09% | <= 2.3e-16 |

| Intermediate thresholds only (2 and 4) | Original Brier | +10 copies Brier | Original accuracy | +10 copies accuracy |
|---|---:|---:|---:|---:|
| Majority vote fraction | **0.0922** | **0.1085** | 90.18% | 86.89% |
| Mean probability | 0.1046 | 0.1102 | 90.18% | 86.89% |
| Reputation weighted | 0.1046 | 0.1102 | 90.18% | 86.89% |
| SCP | 0.1046 | **0.1046** | 90.18% | 90.18% |

The majority method has lower Brier loss than SCP in the full grid both with
and without copies. On the less trivial two-threshold subset, copied majority
is slightly worse than SCP, but this is a descriptive comparison, not a
significant improvement claim. Majority's more decisive scores suit the easy
thresholds; Laplace smoothing and a linear probability pool remain more
conservative. SCP's distinctive property is **invariance to disclosed exact
copies** under equal prior and identical source assumptions; the worst observed
absolute change is floating-point rounding (2.22e-16). No result establishes
robustness to hidden provenance or actual adversarial labs. The full fold-wise
table makes heterogeneous performance visible; for example original SCP
fold Brier ranges 0.0427–0.1064, versus majority 0.0118–0.1132.

![Published measurements and held-out Brier comparison](empirical_results/empirical.png)

*Panel A pools all sample labels/run endpoints for each block for descriptive
visualization; boxes show medians and quartiles with 1.5-IQR whiskers, not
independent-sample confidence intervals. Dashed lines indicate thresholds 2
and 4. Panel B uses all four thresholds and all source-block copy choices.*

## 5. Significance for research administration and limitations

This is an actual published-data demonstration of working open-source
scientific infrastructure: immutable source IDs, exact referential
measurement contexts, signed import records, automated comparison and
quantitative accounting of correlated evidence, conflicting observations and
inconclusive measurements. The signed records replay deterministically through
the existing kernel, and a PostgreSQL integration test stores a real-data
subset and reopens it from a fresh application instance. No domain adapter,
database schema, consensus or reputation semantics changed.

The benchmark is a secondary, retrospective analysis of a single experimental
publication, not a deployed collaborative network, clinical or pharmaceutical
outcome study, or validation that SCP identifies true physical independence.
The institution blocks and strain-root sensitivity are declared modeling
choices. Shared instruments, protocols, samples and upstream decisions can
create further dependencies. We imported only the two selected timepoints;
we neither measure laboratory instrument uncertainty nor reproduce the
paper's growth-rate/fluorescence analysis. The only synthetic interventions
are disclosed copying and the algorithmically derived forecasts; the measured
OD endpoints are actual published observations. No primary lab signatures,
reputation trajectories or ground-truth labels are available. The earlier
synthetic experiments are separate evidence about independently simulated
truth, reputation, calibration and workflow rejection; their accuracy
statistics cannot be treated as findings from this dataset. Future evaluation
should use prospectively timestamped independent outcomes and multiple external
studies, and distinguish provenance attestations by the experimental producer
from submission by repository intermediaries.
