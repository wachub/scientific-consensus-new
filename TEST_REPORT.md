# Verification report — service v0.2.0

Executed locally:

- `python -m unittest discover -s tests -v`: 21 tests passed (16 protocol tests, 5 HTTP contract tests); 5 PostgreSQL integration tests skipped because no reachable PostgreSQL database was available.
- Python source compilation, Compose / CI YAML parsing and Bash database bootstrap syntax check passed.
- The four runtime dependency pins resolved as downloadable Python wheels.
- The original in-memory synthetic demo was retained; it illustrates provisional approval, replicated support under test policy, and independent-agent reputation increasing from 0.500 to 0.598.

The new database tests are intended to run on an actual, freshly provisioned PostgreSQL 16 instance. A local PostgreSQL binary package was available but attempting to start it failed because the execution sandbox prohibits creating Unix-domain sockets. Docker is not installed in this workspace, so the Compose image build, service startup, table grants and restart persistence have **not** been executed here. The supplied CI workflow is designed to run those checks on a Docker-capable runner.

Passing the HTTP tests verifies transport/authentication/error contracts using a test stub, not the correctness of real database persistence. This report is not a security audit, scientific validation, throughput benchmark or chemical synthesis result.
