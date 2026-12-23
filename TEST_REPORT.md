# Verification report — service v0.2.0

Executed locally:

- `python -m unittest discover -s tests -v`: 21 tests passed (16 protocol tests, 5 HTTP contract tests); 5 PostgreSQL integration tests skipped because no reachable PostgreSQL database was available.
- Python source compilation, Compose / CI YAML parsing and Bash database bootstrap syntax check passed.
- The four runtime dependency pins resolved as downloadable Python wheels.
- The original in-memory synthetic demo was retained; it illustrates provisional approval, replicated support under test policy, and independent-agent reputation increasing from 0.500 to 0.598.

The new database tests are intended to run on an actual, freshly provisioned PostgreSQL 16 instance. A local PostgreSQL binary package was available but attempting to start it failed because the execution sandbox prohibits creating Unix-domain sockets. Docker is not installed in this workspace, so the Compose image build, service startup, table grants and restart persistence have **not** been executed here. The supplied CI workflow is designed to run those checks on a Docker-capable runner.

Passing the HTTP tests verifies transport/authentication/error contracts using a test stub, not the correctness of real database persistence. This report is not a security audit, scientific validation, throughput benchmark or chemical synthesis result.

## GitHub Actions verification — passed

[Test run 51286147968](https://github.com/wachub/scientific-consensus-new/actions/runs/51286147968) completed successfully for implementation commit `c96e55a44d5eaec67ccff6b678eda354a1f48991`.

- **26/26 tests passed, none skipped**, including all five tests against a real PostgreSQL 16 service.
- Docker Compose configuration validation, API image build and database/API readiness checks passed.
- The signed synthetic HTTP workflow completed successfully and returned the expected consensus and reputation.
- Both containers were stopped and recreated with the persistent named volume retained. The previously accepted claim was retrieved successfully with its replicated-support status intact.
- Actual runtime-role privilege-denial assertions passed against PostgreSQL.

The CI workflow and test data are synthetic; these checks do not constitute a production security audit or a laboratory validation.


## Service v0.3.0 local verification

- 30 tests passed locally (16 original protocol, 6 HTTP transport, 8 new profile tests); 6 PostgreSQL tests skipped locally because `SCP_TEST_DATABASE_URL` was not set.
- New tests cover four built-in profiles, unknown profile and domain mismatch, strict observation context and interval boundaries, inconclusive evidence, downgrade prevention, legacy/typed reputation isolation, deterministic replay and a custom categorical profile implemented without editing the consensus engine.
- One new real PostgreSQL test verifies mixed wire versions and three scientific profiles in the same journal, persistence via fresh verifier instances, profile-specific reputation, and fail-closed replay when a historical profile is unavailable.
- CI is configured to test the real PostgreSQL backend and run signed synthetic workflows for legacy, chemistry, biology and experimental physics, then recreate the Docker containers and read all four claims back.

Results of the new CI run will be recorded separately from the earlier v0.2 verification.

### Service v0.3.0 GitHub Actions verification — passed

[Run 51289578277](https://github.com/wachub/scientific-consensus-new/actions/runs/51289578277) completed successfully for implementation commit `8daaaee1c451fa5b15fddd3b7238f2786354ddd7`.

- **36/36 tests passed, none skipped**, including six real PostgreSQL tests.
- Docker build, health checks, and signed legacy plus chemistry, biology and experimental-physics workflows passed.
- After container recreation with the existing volume, all four synthetic claims were retrieved with their expected profile identity and replicated-support status.
- A custom categorical profile passed the extension tests without changes to the ledger. Missing historical profiles fail closed.
- These are implementation and persistence checks, not validation of any real scientific claim or physical procedure.


## Service v0.4.0 local verification

- 49 tests passed locally; seven PostgreSQL integration tests were skipped because no `SCP_TEST_DATABASE_URL` was configured.
- New tests cover exact quantity conversion and incompatible units, registry extension and content identity, rational bounds, deterministic graph scheduling and cycle rejection, conservative interval resources, Boolean/unknown facts, capacity and conservation checks, goals, invariants, non-mutation of input models, and conditional claim references.
- New profile tests check cross-unit observations and registry binding while preserving `@1` behavior. A new API transport test exercises the unit manifest and structured plan rejection.
- CI is configured to check both profile versions across the three disciplines and validate the linked plan report before and after Docker container recreation, using real PostgreSQL.

### Service v0.4.0 GitHub Actions verification — passed

[Run 51295148961](https://github.com/wachub/scientific-consensus-new/actions/runs/51295148961) completed successfully for implementation commit `603caa8d183cd3f89664a5eb62c5d2895ce53a4c`.

- **56/56 tests passed, none skipped**, including seven real PostgreSQL tests.
- Compose/image build and database/API health checks passed.
- Seven synthetic signed workflows (legacy plus chemistry, biology and experimental physics under both measurement profile versions) passed, including exact source-to-target unit conversions.
- Conditional plan checking against a referenced scientific claim passed.
- All seven claims were retrieved after container recreation with their expected profile identities and statuses; the evidence-linked plan report was reproduced byte-for-byte from the same journal.
- The checks validate declared models and software behavior, not the physical feasibility of a real experimental procedure.

## SCP v0.4.0 reproducible quantitative evaluation

This adds an evaluation suite only; the service's wire, reputation and workflow
semantics are unchanged. See [evaluation/REPORT.md](evaluation/REPORT.md)
and [evaluation/METHODOLOGY.md](evaluation/METHODOLOGY.md).

- Local test suite: 62 tests discovered, 55 passed, seven PostgreSQL integration
  tests skipped (no local fresh disposable database). Six new benchmark unit tests
  passed; the existing non-database tests passed.
- The full seeded benchmark completed twice: 8,640 paired scenario-claim cases,
  432 evidence-independence challenges, 960 conditional workflow checks, and 18
  scaling runs per run. All 17 non-timing raw/summary data files were identical
  byte-for-byte across both runs; workflow decisions and rejection codes also
  matched exactly after excluding timing.
- All 96 valid and 864 single-fault workflow certificates were classified correctly.
  Forecast evaluation includes adverse outcomes (concealed provenance and weak
  calibration), recorded in the report and data rather than treated as test failures.
- The reduced end-to-end CI smoke command completed locally including SVG generation.
  The CI workflow also retains all existing PostgreSQL and Docker checks.
- Fresh GitHub Actions verification for this evaluation change is separate from
  the v0.4.0 CI pass above; the local run did not exercise the PostgreSQL service.

### Evaluation GitHub Actions verification — passed

[Run 51340414212](https://github.com/wachub/scientific-consensus-new/actions/runs/51340414212) completed successfully for evaluation commit `5d27b6c2a7d094b1266545f9adc859b0826edb0b`.

- **62/62 tests passed, none skipped**, including all seven real PostgreSQL tests and the six benchmark regression tests.
- Reduced benchmark smoke run completed (144 forecast cases, 18 evidence trials, 40 workflow checks and vector plot generation).
- Docker build, health checks, signed cross-disciplinary workflows, evidence-linked certificate checking and container-recreation persistence all passed.
- These are implementation checks, not real-world scientific validation.

## Supplementary stress evaluation

See [evaluation/STRESS_REPORT.md](evaluation/STRESS_REPORT.md).

- The full additional 14,400-case stress benchmark ran twice on fresh seeds
  100–111, with all 15 non-timing raw/summary/config files byte-for-byte identical.
- Five new regression tests: partial disclosure, exact-copy expression checked
  against signed events, resolution selection/label integrity, selective
  adjudication, and isolated calibration training. Local suite: 67 discovered,
  60 passed, seven PostgreSQL tests skipped without a local disposable DB.
- Reduced stress smoke run completed locally (72 disclosure and 64 adjudication
  cases and four SVG figures).
- No protocol or database semantics changed; the optional calibration transform
  is an evaluation baseline, not part of production consensus.

### Supplementary GitHub Actions verification — passed

[Run 51348432405](https://github.com/wachub/scientific-consensus-new/actions/runs/51348432405) completed successfully for supplementary commit `f380c68704bf8006991d76150a23ed3f02f20432`.

- **67/67 tests passed, none skipped**, including seven actual PostgreSQL integration tests, six original benchmark tests and five supplementary stress tests.
- Original and supplementary benchmark smoke runs and SVG generation passed.
- Docker build/health, signed cross-disciplinary workflows, evidence-linked plan checking and persistence after container recreation passed.

## Published interlaboratory-data replay

See [evaluation/EMPIRICAL_CASE_STUDY.md](evaluation/EMPIRICAL_CASE_STUDY.md).
The 34 source workbooks were checksum-verified before extraction; the
272-pair numerical extract and all machine-readable results reproduced
byte-for-byte locally. Added three offline regression tests (pinned data
integrity, signed typed-evidence replay and duplication/group sensitivity,
held-out label isolation and all-source forecast copying), one real PostgreSQL
integration test using a published-data subset, and a full offline empirical
benchmark CI step. Local test discovery: **71 tests, 63 passed, eight PostgreSQL
tests skipped** because no disposable database was configured locally. CI
verification is tracked separately. No protocol or storage semantics changed.

## Service v0.4.1: optional private HTTPS deployment

The local unit/contract suite discovered **79 tests: 71 passed and eight
PostgreSQL integration tests were skipped** without a disposable DB. Eight new
checks cover access-required endpoints, member/admin authorization, malformed
and duplicate credentials, health/schema behavior, invalid/equal tokens,
safe client origins/redirect rejection and credential bootstrap/migration.
The OpenSSL local certificate generator created the expected localhost,
IPv4 and IPv6 SANs; private key and .env file modes were 0600.
Python compilation and YAML syntax checks passed. No wire, scientific
consensus or database semantics changed.

Docker and Nginx are not installed in the local development environment.
The extended GitHub Actions workflow runs the previous PostgreSQL and Docker
checks, then launches the real Nginx HTTPS overlay, checks removed backend host
ports, validates TLS trust and TLS versions, authentication and limits, runs
a signed workflow and linked plan over HTTPS, and tests HTTP 429 responses.
See the CI run for the corresponding implementation commit for live results;
the local contract tests do not replace that deployment test or a security audit.

### Service v0.4.1 GitHub Actions verification — passed

[Run 51420381643](https://github.com/wachub/scientific-consensus-new/actions/runs/51420381643) completed successfully for implementation commit `cb72c8e3583b2459ca3aef475a49c5c16cbdf13a`.

- All 79 tests passed, including eight actual PostgreSQL integration tests.
- Existing synthetic, stress and published-data evaluations, Docker build and persistence checks passed.
- The real Nginx HTTPS overlay started successfully; configuration validation passed and API/database host port bindings were absent.
- The HTTPS integration confirmed TLS 1.2 and 1.3, trusted certificate verification, rejected untrusted certificates and plaintext access, member/admin separation, non-public readiness, response headers and the 64 KiB body limit.
- A signed biological workflow and linked conditional plan passed over verified HTTPS. Nginx returned HTTP 429 under the disposable rate-limit load.

This is a functional integration result, not a production security audit or evidence of public-domain certificate provisioning.


## Service v0.5.0: data-only scientific profile contracts

Local suite: **89 tests discovered; 80 passed, nine PostgreSQL integration
tests skipped** without an explicitly configured disposable test database.
New tests cover manifest identity and defensive copying, schema and rule
rejection, exact compatible units, composite/unknown observations,
context and method binding, credential-protected manifest discovery,
categorical external pack evaluation, duplicate-key and bounded local
manifest loading, signed independent review/reputation, and changed or
missing historical profiles failing closed. All six interval comparison
operators are checked against an exhaustive small integer-endpoint model
(1,350 enumerated interval-pair/operator cases).

Both checked-in synthetic fixtures validate offline using the CLI.
The additional PostgreSQL test checks persisted structured observations
and rejection of modified historic manifest identity. CI is configured
to retain all historical synthetic and published-data regressions, install
a separate declarative profile pack through the read-only Compose overlay,
execute both reference contract examples through the signed ledger, replay
after restart and execute the external profile over verified HTTPS.
The local results alone do not constitute
scientific validation of a particular domain representation.

### Service v0.5.0 GitHub Actions verification — passed

[Run 51422826690](https://github.com/wachub/scientific-consensus-new/actions/runs/51422826690) completed successfully for implementation commit `500c9084c4330557a697a4381a1aab002a734285`.

- **89/89 tests passed**, including nine real PostgreSQL integration tests. The modified-manifest historical replay failed closed as expected.
- Synthetic benchmark, stress and published-data evaluations passed with historical profile semantics unchanged.
- Docker started with the separate read-only manifest directory. The two structured reference contracts ran through the signed ledger, including external categorical profile discovery and validation.
- All nine historical/structured synthetic demo claims were recovered after container recreation with expected profile IDs and statuses; the evidence-linked conditional workflow certificate report remained identical.
- The credential-protected Nginx overlay and structured external-profile signed workflow passed over verified HTTPS, along with certificate trust, access control, request-size and rate-limit checks.

These results establish extension and replay behavior for the tested reference contracts; they do not certify scientific validity in any discipline.
