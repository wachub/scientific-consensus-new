"""Random, abstract mass-transfer certificates and single-fault mutants.

The construction and mutant labels are independent of checker results.
No real laboratory procedures or materials are represented.
"""
from copy import deepcopy
from random import Random
from time import perf_counter

from scp.plan_examples import interval, quantity
from scp.plans import PLAN_VERSION, PlanViolation, verify_plan
from scp.quantities import DEFAULT_UNITS
from scp.wire import ProtocolError

FAULTS = ("valid", "dependency", "resource", "unit", "capacity",
          "conservation", "invariant", "fact_invariant", "unknown", "goal")


def fixture(seed, steps):
    if not 2 <= steps <= 256:
        raise ValueError("steps must be in 2..256")
    rng = Random(seed)
    flows = [(i % 2, rng.randint(1, 8)) for i in range(steps)]
    totals = [sum(amount for pair, amount in flows if pair == p) for p in range(2)]
    resources, invariants, goals, conservation = {}, {}, {}, []
    # Native stocks in grams, receivers in milligrams; exact cross-unit
    # conservation with uncertain remaining stock and exact transfers.
    for p, total in enumerate(totals):
        s, d = f"stock-{p}", f"output-{p}"
        resources[s] = dict(unit="g", initial=interval(str(total+2), str(total+4), "g"),
                            capacity=quantity(str(total+5), "g"))
        resources[d] = dict(unit="mg", initial=interval("0", "0", "mg"),
                            capacity=quantity(str((total+1)*1000), "mg"))
        invariants[s] = interval("2", str(total+4), "g")
        goals[d] = interval(str(total*1000), str(total*1000), "mg")
        conservation.append(dict(id=f"mass-{p}", resources=[s,d]))
    sequence=[]
    for i,(p, amount) in enumerate(flows):
        deps=[f"step-{i-1}"] if i else []
        if i>2:
            deps.append(f"step-{rng.randrange(i-1)}")
        s,d=f"stock-{p}",f"output-{p}"
        # Both representations intentionally exercised.
        source_unit, source_amount = ("mg", amount*1000) if i%3==0 else ("g",amount)
        target_unit, target_amount = ("g",amount) if i%3==1 else ("mg",amount*1000)
        sequence.append(dict(id=f"step-{i}",depends_on=deps,
                             requires={s:quantity(str(source_amount),source_unit)},
                             consumes={s:interval(str(source_amount),str(source_amount),source_unit)},
                             produces={d:interval(str(target_amount),str(target_amount),target_unit)},
                             require_facts={"safe":True}, set_facts={"finished":True} if i==steps-1 else {},
                             claim_refs=[]))
    return dict(version=PLAN_VERSION, unit_registry=DEFAULT_UNITS.registry_id,
                resources=resources, facts={"safe":True,"finished":False},
                steps=sequence, order=[x["id"] for x in sequence],
                invariants=invariants, fact_invariants={"safe":True}, conservation=conservation,
                goals=goals, fact_goals={"finished":True})


def mutant(plan, fault, seed):
    p = deepcopy(plan)
    i = Random(seed).randrange(len(p["steps"]))
    step = p["steps"][i]
    stock = next(iter(step["consumes"]))
    out = next(iter(step["produces"]))
    total = int(p["goals"][out]["lower"])
    if fault == "dependency":
        first = min(i,len(p["order"])-2)
        p["order"][first:first+2] = reversed(p["order"][first:first+2])
    elif fault == "resource":
        # Fails consumption guarantee even if production and consumption balance;
        # original precondition remains unchanged.
        amount = total // 1000 + 10
        step["consumes"][stock] = interval(str(amount),str(amount),"g")
        step["produces"][out] = interval(str(amount),str(amount),"g")
    elif fault == "unit":
        step["consumes"][stock]["unit"] = "s"
    elif fault == "capacity":
        p["resources"][out]["capacity"] = quantity(str(total-1),"mg")
    elif fault == "conservation":
        step["produces"][out]["lower"] = "0"
        step["produces"][out]["upper"] = "0"
    elif fault == "invariant":
        p["invariants"][out] = interval("0",str(total-1),"mg")
    elif fault == "fact_invariant":
        step["set_facts"]["safe"] = False
    elif fault == "unknown":
        p["resources"][stock]["initial"] = None
    elif fault == "goal":
        p["goals"][out] = interval(str(total+1),str(total+1),"mg")
    elif fault != "valid":
        raise ValueError(fault)
    return p


def workflow_trials(seeds, sizes, repeats):
    rows=[]
    for seed in seeds:
        for size in sizes:
            for j in range(repeats):
                case_seed = seed*100000 + size*100 + j
                plan=fixture(case_seed,size)
                order=list(FAULTS)
                Random(case_seed).shuffle(order)
                for fault in order:
                    model=mutant(plan,fault,case_seed)
                    t=perf_counter()
                    try:
                        result=verify_plan(model)
                        accepted=result["status"]=="CONDITIONAL_VALID"
                        assert result["physical_feasibility"]=="NOT_VERIFIED"
                        code=result["status"]
                    except PlanViolation as exc:
                        accepted=False;code=exc.code
                    except ProtocolError as exc:
                        accepted=False;code=str(exc)
                    elapsed=(perf_counter()-t)*1000
                    expected=fault=="valid"
                    rows.append(dict(seed=seed,steps=size,trial=j,fault=fault,
                                     expected_accept=expected,accepted=accepted,
                                     correct=accepted==expected,code=code,runtime_ms=elapsed))
    return rows
