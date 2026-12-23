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
