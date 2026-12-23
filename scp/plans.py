"""Conditional checker for domain-neutral, finite resource workflow witnesses.

Validates a declared serial schedule and interval state under the supplied
contracts. Does not discover processes, determine physical feasibility,
authorize experiments or interpret claim reputation as a proof.
"""
from fractions import Fraction

from .graph import identifier, validate_schedule, MAX_NODES
from .quantities import DEFAULT_UNITS, Interval, bounded
from .wire import HEX64, ProtocolError, digest, require

PLAN_VERSION="scp-plan-1"
MAX_RESOURCES=128
MAX_FACTS=128
MAX_GROUPS=64
MAX_REFS=512


class PlanViolation(ProtocolError):
    def __init__(self, code, detail, step=None, resource=None):
        super().__init__(detail)
        self.code=code
        self.step=step
        self.resource=resource

    def as_json(self):
        return {"status":"REJECTED","code":self.code,"detail":str(self),
                "step":self.step,"resource":self.resource}


def fields(value, names):
    require(type(value) is dict and set(value)==set(names.split()), "invalid plan fields")


def nonnegative(value):
    require(value>=0,"resource quantity must be nonnegative")
    return value


def nonnegative_interval(interval):
    nonnegative(interval.lower)
    return interval


def verify_plan(plan, units=DEFAULT_UNITS):
    fields(plan,"version unit_registry resources facts steps order invariants fact_invariants conservation goals fact_goals")
    require(plan["version"]==PLAN_VERSION, "unsupported plan version")
    require(plan["unit_registry"]==units.registry_id, "unit registry mismatch")
    resources=plan["resources"]
    require(type(resources) is dict and len(resources)<=MAX_RESOURCES,"invalid number of resources")
    native,capacities,state={},{},{}
    for rid in resources: identifier(rid)
    for rid,spec in sorted(resources.items()):
        fields(spec,"unit initial capacity")
        unit=spec["unit"]
        units.resolve(unit)
        native[rid]=unit
        state[rid]=None if spec["initial"] is None else nonnegative_interval(units.interval(spec["initial"],unit))
        capacities[rid]=None if spec["capacity"] is None else nonnegative(units.quantity(spec["capacity"],unit))

    def mapped(mapping, parser):
        require(type(mapping) is dict and set(mapping)<=set(native),"unknown resource or invalid resource map")
        return {rid:parser(value,native[rid]) for rid,value in sorted(mapping.items())}

    def minimum(value,unit): return nonnegative(units.quantity(value,unit))
    def interval(value,unit): return nonnegative_interval(units.interval(value,unit))

    facts=plan["facts"]
    require(type(facts) is dict and len(facts)<=MAX_FACTS,"invalid facts")
    for name,value in facts.items():
        identifier(name)
        require(value is None or type(value) is bool,"fact must be true, false, or unknown")
    facts=dict(facts)
    require(bool(resources) or bool(facts),"plan requires a declared state")

    def fact_map(value, allow_unknown=False):
        require(type(value) is dict and set(value)<=set(facts)
                and all(type(v) is bool or (allow_unknown and v is None) for v in value.values()),
                "invalid or unknown fact reference")
        return dict(value)

    invariants=mapped(plan["invariants"],interval)
    goals=mapped(plan["goals"],interval)
    fact_invariants=fact_map(plan["fact_invariants"])
    fact_goals=fact_map(plan["fact_goals"])
    require(bool(goals) or bool(fact_goals),"plan requires an explicit goal")
    raw_steps=plan["steps"]
    require(type(raw_steps) is list and len(raw_steps)<=MAX_NODES,"invalid number of steps")
    steps,deps,all_refs={},{},set()
    for raw in raw_steps:
        fields(raw,"id depends_on requires consumes produces require_facts set_facts claim_refs")
        sid=identifier(raw["id"])
        require(sid not in steps,"duplicate step ID")
        refs=raw["claim_refs"]
        require(type(refs) is list and all(type(r) is str and HEX64.fullmatch(r) for r in refs)
                and len(refs)==len(set(refs)),"invalid or duplicate claim references")
        all_refs.update(refs)
        require(len(all_refs)<=MAX_REFS,"too many unique claim references")
        deps[sid]=raw["depends_on"]
        steps[sid]={"requires":mapped(raw["requires"],minimum),"consumes":mapped(raw["consumes"],interval),
                    "produces":mapped(raw["produces"],interval),"claim_refs":refs,
                    "require_facts":fact_map(raw["require_facts"]), "set_facts":fact_map(raw["set_facts"],True)}
    schedule=validate_schedule(deps,plan["order"])
    groups={}
    raw_groups=plan["conservation"]
    require(type(raw_groups) is list and len(raw_groups)<=MAX_GROUPS,"invalid conservation groups")
    for group in raw_groups:
        fields(group,"id resources")
        gid=identifier(group["id"])
        ids=group["resources"]
        require(gid not in groups and type(ids) is list and bool(ids)
                and all(type(r) is str and r in native for r in ids)
                and len(ids)==len(set(ids)), "invalid conservation group")
        target=native[ids[0]]
        for r in ids: units.factor(native[r],target)
        groups[gid]=(ids,target)

    def known(rid,step):
        value=state[rid]
        if value is None:
            raise PlanViolation("UNKNOWN_RESOURCE","resource state is unknown",step,rid)
        return value

    def check_facts(required,step,code):
        for name,expected in sorted(required.items()):
            if facts[name] is not expected:
                raise PlanViolation(code,f"fact {name} is not guaranteed to have the required value",step)

    def check_state(step):
        check_facts(fact_invariants,step,"FACT_INVARIANT_VIOLATED")
        for r in sorted(native):
            value=state[r]
            cap=capacities[r]
            if cap is not None:
                value=known(r,step)
                if value.upper>cap:
                    raise PlanViolation("CAPACITY_EXCEEDED","declared capacity exceeded",step,r)
            if r in invariants:
                value=known(r,step)
                bound=invariants[r]
                if value.lower<bound.lower or value.upper>bound.upper:
                    raise PlanViolation("INVARIANT_VIOLATED","state interval is outside invariant",step,r)

    check_state(None)
    checks=[]
    for sid in schedule:
        step=steps[sid]
        check_facts(step["require_facts"],sid,"FACT_PRECONDITION_UNPROVED")
        for rid,amount in step["requires"].items():
            if known(rid,sid).lower<amount:
                raise PlanViolation("PRECONDITION_UNPROVED","resource minimum is not guaranteed",sid,rid)

        # Conservation is proved only for exact independently modeled flows.
        # Equal uncertain intervals alone cannot prove correlated conservation.
        for gid,(members,target) in sorted(groups.items()):
            consumed=produced=Fraction(0)
            for rid in members:
                for key in ("consumes","produces"):
                    quantity=step[key].get(rid)
                    if quantity is None: continue
                    if not quantity.is_exact:
                        raise PlanViolation("CONSERVATION_UNPROVED",
                                            f"conservation group {gid} has uncertain flow",sid,rid)
                    value=units.convert_value(quantity.lower,native[rid],target)
                    if key=="consumes": consumed=bounded(consumed+value)
                    else: produced=bounded(produced+value)
            if consumed!=produced:
                raise PlanViolation("CONSERVATION_VIOLATED",f"conservation group {gid} does not balance",sid)

        # Atomic transition: consumption cannot be funded by its own outputs.
        for rid,quantity in step["consumes"].items():
            available=known(rid,sid)
            if available.lower<quantity.upper:
                raise PlanViolation("INSUFFICIENT_RESOURCE","worst-case consumption exceeds guaranteed stock",sid,rid)
            state[rid]=available.subtract(quantity)
        for rid,quantity in step["produces"].items():
            state[rid]=known(rid,sid).add(quantity)
        facts.update(step["set_facts"])
        check_state(sid)
        checks.append({"step":sid,"status":"CHECKED"})

    for rid,goal in goals.items():
        value=known(rid,None)
        if value.lower<goal.lower or value.upper>goal.upper:
            raise PlanViolation("GOAL_UNPROVED","final state is not guaranteed to satisfy goal",None,rid)

    check_facts(fact_goals,None,"FACT_GOAL_UNPROVED")

    return {"plan_id":digest(plan),"plan_version":PLAN_VERSION,"unit_registry":units.registry_id,
            "status":"CONDITIONAL_VALID","physical_feasibility":"NOT_VERIFIED",
            "schedule":schedule,"step_checks":checks,"claim_refs":sorted(all_refs),
            "steps_without_claim_refs":[sid for sid in schedule if not steps[sid]["claim_refs"]],
            "invariants_checked":len(invariants)+len(fact_invariants),"conservation_groups_checked":len(groups),
            "final_facts":dict(sorted(facts.items())),
            "final_state":{r:None if v is None else v.as_json(native[r]) for r,v in sorted(state.items())}}
