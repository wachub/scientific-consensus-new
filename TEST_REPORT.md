# Local verification — v0.1.0

Executed `python -m unittest discover -s tests -v` and `python -m scp.demo`.

- 16/16 unit tests passed.
- Tampered signatures, replay, duplicate forecasts, unrelated evidence, unauthorized reviews and conflicted/self-referential resolution were rejected.
- Known shared affiliation, evidence lineage, and identical artifact hashes were grouped rather than counted independently.
- Simulation and rejected evidence did not count as empirical confirmation.
- In the synthetic demo, a high consensus score of 0.90 remained PROVISIONAL until two independent reviewed observations were added. The resulting status was REPLICATED_SUPPORT, under the prototype policy only.
- A correct independently adjudicated forecast increased the newcomer score from 0.500 to 0.598; reputation in another domain was unchanged.

These are functional unit tests and a synthetic demonstration, not a security audit, scientific validation, or competitive benchmark.
