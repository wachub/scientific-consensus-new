# Shared scientific foundations and conditional certificates

**Service v0.4.0.** This layer is independent of discipline-specific validators, the voting algorithm, and PostgreSQL. It is intended to provide checkable building blocks for future scientific systems, including SAT/SMT-based planners. It does not implement a solver that searches for plans or scientific procedures.

## Components

| Component | Implementation | What is checked |
|---|---|---|
| Quantities and linear units | `scp/quantities.py` | Exact decimal/rational arithmetic, compatible dimensions, positive conversion scales, immutable content-addressed unit definitions |
| Uncertainty intervals | `scp/quantities.py` | Ordered bounds, exact positive scaling, interval addition/subtraction |
| Dependencies | `scp/graph.py` | Unique IDs, valid references, noncyclic graph, deterministic topological sort and explicit witness schedule |
| Resource state | `scp/plans.py` | Known interval or unknown, nonnegativity, capacity and declared interval invariants |
| Qualitative state | `scp/plans.py` | True/false/unknown facts, typed preconditions/effects, fact invariants and goals |
| Conditional transition certificates | `scp/plans.py` | Preconditions, consumption before production, resource balance for declared exact-flow conservation groups, all-state invariants and final goals |
| Evidence linkage | `scp/store.py` | Read-only claim IDs and their current consensus statuses at a single ledger snapshot; unknown claims are explicit |
| Convertible measurements | `scp/profiles/measurement_units.py` | Compatible source/target units and exact threshold classification in new versioned scientific profiles |

## 1. Exact quantities

The built-in registry has 31 explicit linear units covering length, mass, time, volume, current, voltage, frequency, energy, force, absolute Kelvin temperature, amount, counts, dimensionless and opaque arbitrary-unit values. Every unit is represented by a symbol, a sorted integer dimension vector, and an exact rational scale to its dimension's reference unit. A scale is a multiplicative factor, not an offset.

```python
from scp.quantities import DEFAULT_UNITS, exact
assert DEFAULT_UNITS.convert_value(exact("1000"), "mg", "g") == exact("1")
assert DEFAULT_UNITS.convert_value(exact("1"), "s", "min") == exact("1/60")
```

Scalars are objects with `value` (exact decimal/rational string) and `unit`. Intervals have `lower`, `upper` and `unit` fields. Rational output is normalized to a string such as `"1/60"`; it can be reused as input. Unknown units, dimension mismatch, malformed numbers, nonpositive scales and invalid interval bounds fail closed. Numerators/denominators are bounded to 512 bits. Celsius/Fahrenheit and other affine units are intentionally not supported. There is no arbitrary compound-unit parser or implicit unit guessing.

`GET /v1/units` exposes the built-in manifest and its canonical SHA-256 ID. Trusted local Python code can create an extended immutable registry by adding explicitly defined units (`DEFAULT_UNITS.extended(Unit(...))`); it receives a different content ID and cannot redefine an existing symbol. The built-in HTTP plan checker uses the default registry. Custom deployments should configure their adapters/checkers explicitly and pin the registry ID. The registry is a deliberately small internal model, not a certified full UCUM implementation.

### Measurement adapters

Legacy profiles ending in `@1` retain the original exact-label unit rules. Four new profiles ending in `@2` (`generic.measurement@2`, `chemistry.measurement@2`, `biology.measurement@2`, `experimental-physics.measurement@2`) use exact decimal/rational conversion. Their signed context adds `unit_registry`, the manifest hash. Observation context, subject, observable and method still must match; the unit may differ only if dimensions are compatible. Exact comparisons are made after conversion. Reputation remains version-scoped; old events are unchanged.

## 2. Generic resource and fact state

A resource ID denotes a model object or inventory slot, not a specific chemical or procedure. Its state is a closed interval in a declared unit, or `null` for unknown. Unknown is not zero. A resource may have a nonnegative finite capacity. Qualitative facts are explicitly `true`, `false` or `null` (unknown). A fact required true or false cannot be proved using unknown. Effects may set a fact to unknown.

Resource IDs and fact IDs are separately declared. Every referenced resource/fact must exist. Existing sample, material, equipment or data IDs can be represented as domain-profile references without adding database tables. The contract checker handles resource quantities and facts only; richer structure stays in a domain adapter.

## 3. Plan witness format

An example fictional token allocation (not a scientific procedure) is provided by `scp.plan_examples.synthetic_plan()`. The exact top-level fields are:

```text
version          = "scp-plan-1"
unit_registry    = SHA-256 of the unit manifest
resources        = {resource_id: {unit, initial: interval|null, capacity: quantity|null}}
facts            = {fact_id: true|false|null}
steps            = [{id, depends_on, requires, consumes, produces,
                     require_facts, set_facts, claim_refs}]
order            = [step_id, ...]
invariants       = {resource_id: interval}
fact_invariants  = {fact_id: true|false}
conservation     = [{id, resources: [resource_id, ...]}]
goals            = {resource_id: interval}
fact_goals       = {fact_id: true|false}
```

- `requires` maps resource IDs to **minimum quantities** required at the start of a step. `consumes` and `produces` map resource IDs to nonnegative intervals of modeled consumption/production. `require_facts` and `set_facts` contain explicit fact preconditions and effects.
- `depends_on` is a list of required predecessor step IDs. `order` is a particular serial execution witness containing every step exactly once. The graph checker rejects unknown or repeated prerequisites, cycles and an order that violates prerequisites.
- `claim_refs` is a list of existing or proposed content-addressed claim IDs (lowercase SHA-256). They are **assumption references**, not proof of the declared transition. Unreferenced steps remain explicit.
- A plan must declare some state and at least one resource or Boolean goal. Unused unknown resources may remain unknown. Capacity, invariants, touched resources, and goals involving unknown state cannot be certified.
- To bound abuse, the checker limits a plan to 128 resources, 128 facts, 256 steps, 4,096 dependency edges, 64 conservation groups, and 512 distinct referenced claim IDs. HTTP uses the existing 64 KiB body limit.

### Checking semantics

Let a declared stock of resource R have interval [l,u]. A proposed consumption interval [c,d] is permitted only if l ≥ d; the next stock is [l−d,u−c]. A production interval [p,q] then adds to both bounds. Output from a step cannot fund its own consumption; each step is checked against the current state. Intervals conservatively approximate unknown dependencies and can overestimate uncertainty; no independent-probability assumption is made.

All resource capacities and invariants and fact invariants are checked initially and at every modeled atomic step boundary. The final state interval must be entirely contained in every goal interval, and all fact goals must match. A declared exact-flow conservation group requires dimension-compatible resources. Each step must have equal total consumed and produced quantities in a common unit; independently uncertain flows in such a group are rejected, not assumed correlated. Conservation is only checked for user-declared groups; no physical law is inferred from identifiers. If a group models a conserved quantity incorrectly, a passing arithmetic check is meaningless physically.

The result is `CONDITIONAL_VALID` or a rejection (structured error code and step/resource when applicable). The valid report contains the plan ID, unit registry ID, verified serial order, per-step check results, final bounded state, final facts and assumption references. It explicitly has `physical_feasibility: NOT_VERIFIED`. It establishes only that **if** initial state and contracts match reality, the stated serial schedule satisfies the modeled checks. It does not establish an actual state, experimental success, conservation outside the declared groups, parallel schedule correctness, all linearizations, scientific law, safety, or authorization.

## 4. API and evidence-linked report

```sh
curl http://127.0.0.1:8000/v1/units
python -m scripts.demo_plan
python -m scripts.demo_plan --api http://127.0.0.1:8000
curl -H "Content-Type: application/json" --data-binary @examples/synthetic_plan.json \
  http://127.0.0.1:8000/v1/plans/check
```

To send a plan to `POST /v1/plans/check`, the example script passes the JSON model, receives the checker result and displays the final abstract state. Add `--claim-ref <claim-id>` to link an existing SCP claim. The service reads a single consistent PostgreSQL snapshot of referenced claims, returning `journal_position`, `claim_assessments` with each current consensus status or `UNKNOWN_CLAIM`, and a content digest `report_id`. If no claim references are present the check does not require a database read. No write, sequence change or scientific vote is performed by the checker.

The report ID is a deterministic integrity/content identifier, not a cryptographic proof of who ran a check. Checks are currently stateless and unsigned; the report can be retained by a caller and recomputed. The status of referenced claims is advisory: even `REPLICATED_SUPPORT` is not a proof of physical transition feasibility, and unknown or contested references remain visible as such. No report asserts physical validity or authorizes laboratory work.

## 5. Extension boundary

Independent numerical/domain modules should validate quantities/observations, and planners can emit these generic witness objects. A future SAT/SMT planner could search for orderings, resource assignments or compatible contracts, then use this checker to validate its finite candidate witness. Future work could add typed relation predicates, authenticated artifact objects, proof certificates from external formal solvers, richer uncertainty representations, and empirical state-update events. These are not implemented by this release. The checker uses pure deterministic Python exact arithmetic and graph algorithms. It does not query a laboratory, generate a chemical synthesis route, or execute any action.


## 6. Exploratory domain-specific integration (non-normative)

The following proposal is retained as application-level design material. Full domain-specific representations and synthesis planning are outside the core information-exchange and reputation protocol; the finite abstract witness checker described above is implemented.

### Proposed domain-specific synthesis-plan certificate (not implemented)

Natural sciences differ from mathematics because observations are uncertain and actions consume physical resources. A state contains batch-indexed resource intervals, instruments, permissions and observations. A domain-specific reaction contract describes input/output identities, consumed and produced resource bounds, applicability predicates, observation gates, uncertainty and evidence identifiers. Contract facts must be typed, provenance-linked, scoped and versioned. Unverified reactions are hypotheses, not rewrite axioms. A plan is a directed acyclic dependency graph of contracts, resource transfers and measurement/approval gates; mutually exclusive branches and shared intermediate material must not be double-counted. The start is a manifest of observed and externally available material, not a magical list of all known compounds. The goal is a measurable acceptance predicate rather than a name.

Each proposed node carries an evidence context and the checks the independent verifier is asked to perform. A SAT/SMT back-end can discharge logical obligations such as unit compatibility, nonnegative inventory, resource balance (including accounted streams), capacity and time constraints, graph acyclicity, and specified invariants under declared bounds. A solver cannot prove reaction feasibility merely from atom balance or valid graph syntax. A certificate separates verified obligations, counterexamples, assumptions, open uncertainties and policy blocks. A route may be logically valid while empirical feasibility remains unknown. Physical measurements update the state through separate observation events; failed experiments are first-class records. Plans should be recomputed after observations rather than treating prediction as observation. Correlated uncertainties must not be multiplied as if independent.

Independent validation should be fail-closed for missing or incompatible critical data. Human/qualified lab review and relevant safety policies are external prerequisites. Do not include executable or sensitive chemical instructions in an unrestricted public claim graph; access-controlled details require appropriate review.

### Relevant interoperability

Open Reaction Database (https://open-reaction-database.org/) provides reaction records and experimental provenance. RDKit (https://www.rdkit.org/) provides molecular representations; AiZynthFinder (https://github.com/MolecularAI/aizynthfinder) provides retrosynthetic planning with a stock abstraction. XDL/Chemputer work (DOI 10.1126/science.abc2986) provides executable protocol representation. SCP proposes an evidence and trust layer that could interoperate with such tools; it does not claim to replace them or establish novelty over all prior art. A broader literature/standards survey is needed.
