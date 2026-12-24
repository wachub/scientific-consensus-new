"""Paired, synthetic experiments exercising the signed SCP v0.2 ledger.

Only independent simulated ground truth determines resolution. No labels enter
forecast aggregation, and all four estimators see the exact same forecast set.
"""
from dataclasses import dataclass
from hashlib import sha256
from random import Random
from statistics import mean
from time import perf_counter

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scp.core import Agent, Ledger
from scp.wire import PROFILE_VERSION, digest, make_event
from scp.profiles.examples import synthetic_claim, synthetic_observation

PROFILE = "biology.measurement@2"
DOMAIN = "biology"
METHODS = ("majority", "mean", "reputation", "scp")


@dataclass(frozen=True)
class Forecaster:
    name: str
    reliability: float
    confidence: float
    bias: float = 0.
    prior: int = 5000


BASE = (
    Forecaster("institution-a", .73, .78, prior=6500),
    Forecaster("institution-b", .56, .80, prior=6500),
    Forecaster("institution-c", .66, .72, prior=6500),
    Forecaster("newcomer-a", .88, .86),
    Forecaster("newcomer-b", .84, .82),
    Forecaster("newcomer-c", .81, .80),
    Forecaster("reliable-a", .76, .74),
    Forecaster("reliable-b", .72, .70),
    Forecaster("reliable-c", .79, .77),
    Forecaster("unreliable", .49, .83),
    Forecaster("biased", .59, .79, .19),
    Forecaster("colluder", .45, .94, .12),
)

# Clones receive identical readings, with no additional independent information.
# Paired conditions use identical truth, initial agents' predictions and outcomes.
SCENARIOS = {
    "independent": (None, 0, False, None),
    "collusion_declared": ("colluder", 10, False, None),
    "collusion_hidden": ("colluder", 10, True, None),
    "competent_declared": ("newcomer-a", 10, False, None),
    "competent_hidden": ("newcomer-a", 10, True, None),
    "correlated_declared": ("biased", 6, False, None),
    "correlated_hidden": ("biased", 6, True, None),
    "institution_neutral": (None, 0, False, 5000),
    "institution_high": (None, 0, False, 7000),
}


class SignedNetwork:
    """Synthetic deterministic keys are for benchmarks only."""
    def __init__(self, identities):
        self.keys = {}
        registry = {}
        for name, group, roles, prior in identities:
            key = Ed25519PrivateKey.from_private_bytes(
                sha256(("SCP synthetic benchmark key:" + name).encode()).digest())
            self.keys[name] = key
            registry[name] = Agent(key.public_key(), group, frozenset(roles),
                                   {DOMAIN: prior})
        self.ledger = Ledger(registry)

    def event(self, signer, kind, payload):
        return self.ledger.append(make_event(
            self.keys[signer], signer, self.ledger.seq.get(signer, 0) + 1,
            kind, payload, version=PROFILE_VERSION))

    def claim(self, case):
        data = synthetic_claim(PROFILE, case)
        return self.event("registry", "claim", data), data["context"]

    def evidence(self, cid, context, producer, outcome, root, *, kind="empirical",
                 artifact=None, review=True):
        bounds = {"support": ("6", "5", "7"), "oppose": ("3", "2", "4"),
                  "inconclusive": ("5", "4", "6")}
        value, lower, upper = bounds[outcome]
        observation = synthetic_observation(context, value=value, lower=lower,
                                            upper=upper) if kind == "empirical" else None
        eid = self.event(producer, "evidence", {
            "claim_id": cid, "kind": kind, "outcome": outcome,
            "artifact_sha256": artifact or digest({"claim": cid, "root": root}),
            "roots": [root], "observation": observation,
        })
        if review:
            self.event("curator", "review", {"evidence_id": eid, "accept": True})
        return eid

    def forecast(self, name, cid, p, evidence=()):
        self.event(name, "forecast", {"claim_id": cid, "p_bps": p,
                                      "evidence_ids": list(evidence)})

    def reputation(self, name):
        return self.ledger.reputation(name, DOMAIN, PROFILE)


def network(agents):
    identities = [(a.name, a.name, {"evidence"}, a.prior) for a in agents]
    identities += [(name, name, roles, 5000) for name, roles in [
        ("registry", set()), ("curator", {"curator"}), ("resolver", {"resolver"}),
        ("lab-a", {"evidence"}), ("lab-b", {"evidence"}), ("lab-c", {"evidence"}),
    ]]
    return SignedNetwork(identities)


def rng_for(seed, case, stream):
    return Random(int.from_bytes(sha256(f"{seed}:{case}:{stream}".encode()).digest(), "big"))


def forecast_bps(agent, truth, rng):
    correct = rng.random() < agent.reliability
    signal = truth if correct else not truth
    magnitude = min(.99, max(.51, agent.confidence + rng.uniform(-.08, .08)))
    p = (magnitude if signal else 1 - magnitude) + agent.bias
    return round(10000 * min(.99, max(.01, p)))


def aggregate(net, cid):
    """Hard votes expressed as positive vote fraction (threshold 0.5).
    Reputation baseline uses exactly the same current SCP reputation as SCP.
    """
    forecasts = net.ledger.forecasts[cid]
    pairs = [(f["p_bps"] / 10000, net.reputation(a)) for a, f in forecasts.items()]
    if not pairs:
        return dict.fromkeys(METHODS)
    return {
        "majority": mean(1. if p > .5 else .5 if p == .5 else 0. for p, _ in pairs),
        "mean": mean(p for p, _ in pairs),
        "reputation": sum(p*w for p, w in pairs) / sum(w for _, w in pairs),
        "scp": net.ledger.consensus(cid)["score"],
    }


def run_consensus(seed, scenario, claims, clone_count=None):
    source, clones, hidden, prior_override = SCENARIOS[scenario]
    if source and clone_count is not None:
        clones = clone_count
    agents = [Forecaster(a.name, a.reliability, a.confidence, a.bias,
                        prior_override if prior_override is not None and
                        a.name.startswith("institution") else a.prior) for a in BASE]
    by_name = {a.name: a for a in agents}
    clone_names = [f"clone-{i:03}" for i in range(clones)]
    agents += [Forecaster(n, by_name[source].reliability, by_name[source].confidence,
                         by_name[source].bias, by_name[source].prior) for n in clone_names]
    net = network(agents)
    rows, trajectory = [], []
    resolved = 0
    for a in BASE:
        trajectory.append(dict(seed=seed, scenario=scenario, case=0,
                               resolved=0, agent=a.name, reputation=net.reputation(a.name)))
    for case in range(claims):
        # Truth is Bernoulli with externally fixed prevalence; distinct random
        # streams mean scenario changes never change the paired base predictions.
        truth = rng_for(seed, case, "truth").random() < .5
        preds = {a.name: forecast_bps(a, truth, rng_for(seed, case, a.name)) for a in agents
                 if a.name not in clone_names}
        cid, ctx = net.claim(f"network-{seed}-{case}")
        shared = None
        if source:
            shared = net.evidence(cid, ctx, source, "support" if preds[source] >= 5000 else "oppose",
                                  "simulation-"+source, kind="simulation", review=False)
        for name, p in preds.items():
            net.forecast(name, cid, p, [shared] if name == source else [])
        for name in clone_names:
            # Hidden case: false provenance statements model an attacker with
            # distinct apparently credible identities; signatures alone cannot
            # establish independence.
            ref = net.evidence(cid, ctx, name, "support" if preds[source] >= 5000 else "oppose",
                               "concealed-"+name, kind="simulation", review=False) if hidden else shared
            p = preds[source]
            if scenario.startswith("correlated"):
                # A shared source plus a private signal for some agents. The
                # forecasts are not exact duplicates; grouping is conservative.
                r = rng_for(seed, case, name)
                if r.random() < .20:
                    p = forecast_bps(by_name[source], truth, r)
                else:
                    p = min(9900,max(100, p + r.randint(-1200,1200)))
            net.forecast(name, cid, p, [ref])
        scores = aggregate(net, cid)
        groups = net.ledger.consensus(cid)["forecast_groups"]
        # Resolve only when an independent lab supplies matching, conclusive truth.
        # Incomplete, inconclusive and contradictory reviewed evidence never
        # earns reputation. Evidence condition is independent of truth/predictions.
        u = rng_for(seed, case, "observation").random()
        observed = "resolved" if u < .70 else "missing" if u < .80 else "inconclusive" if u < .90 else "conflicting"
        if observed == "resolved":
            eid = net.evidence(cid, ctx, "lab-a", "support" if truth else "oppose", "adjudication")
            net.event("resolver", "resolution", {"claim_id": cid, "outcome": truth, "evidence_id": eid})
            resolved += 1
        elif observed == "inconclusive":
            net.evidence(cid, ctx, "lab-a", "inconclusive", "uncertain")
        elif observed == "conflicting":
            net.evidence(cid, ctx, "lab-a", "support", "lab-a-independent")
            net.evidence(cid, ctx, "lab-b", "oppose", "lab-b-independent")
        rows.append(dict(seed=seed, scenario=scenario, case=case, truth=int(truth),
                         observation=observed, forecast_groups=groups, **scores))
        for a in BASE:
            trajectory.append(dict(seed=seed, scenario=scenario, case=case+1,
                                   resolved=resolved, agent=a.name,
                                   reputation=net.reputation(a.name)))
    return rows, trajectory


EVIDENCE_MODES = ("independent", "duplicate_artifact", "shared_root", "concealed",
                  "conflicting", "inconclusive", "missing", "unreviewed",
                  "independent_erroneous")


def evidence_trial(seed, repeats):
    """Ground truth about independence comes from the generator, not SCP roots.
    All forecasts are strongly positive to exercise replication policy, not
    measure forecast accuracy. Independent erroneous labs test truth vs support.
    """
    agents = BASE[:2]
    net = network(agents)
    rows = []
    for mode in EVIDENCE_MODES:
        for j in range(repeats):
            cid, ctx = net.claim(f"evidence-{seed}-{mode}-{j}")
            for a in agents:
                net.forecast(a.name, cid, 9000)
            truth = mode != "independent_erroneous"
            artifact = digest({"cid": cid, "sample": "shared"})
            # Tuples: observed outcome, declared root, digest, actual root, reviewed.
            definitions = {
                "independent": [("support","a",None,"a",True), ("support","b",None,"b",True)],
                "duplicate_artifact": [("support","a",artifact,"a",True), ("support","b",artifact,"a",True)],
                "shared_root": [("support","a",None,"a",True), ("support","a",digest({"cid":cid,"copy":1}),"a",True)],
                "concealed": [("support","a",None,"a",True), ("support","b",None,"a",True)],
                "conflicting": [("support","a",None,"a",True), ("oppose","b",None,"b",True)],
                "inconclusive": [("support","a",None,"a",True), ("inconclusive","b",None,"b",True)],
                "missing": [("support","a",None,"a",True)],
                "unreviewed": [("support","a",None,"a",True), ("support","b",None,"b",False)],
                "independent_erroneous": [("support","a",None,"a",True), ("support","b",None,"b",True)],
            }[mode]
            # Randomize which lab is first, independently of outcome and mode.
            labs = ["lab-a", "lab-b", "lab-c"]
            rng_for(seed, j, "labs").shuffle(labs)
            for lab, (outcome, root, art, _, reviewed) in zip(labs, definitions):
                net.evidence(cid, ctx, lab, outcome, root, artifact=art, review=reviewed)
            res = net.ledger.consensus(cid)
            actual = len({actual for outcome, _, _, actual, reviewed in definitions
                          if outcome == "support" and reviewed})
            naive = sum(outcome == "support" and reviewed for outcome, _, _, _, reviewed in definitions)
            contrary = any(outcome == "oppose" and reviewed for outcome, _, _, _, reviewed in definitions)
            rows.append(dict(seed=seed, mode=mode, trial=j, truth=int(truth),
                             true_support_groups=actual, conflicting=contrary,
                             naive_support_groups=naive, scp_support_groups=res["supporting_empirical_groups"],
                             scp_status=res["status"], naive_replicated=naive>=2 and not contrary))
    return rows


def scaling(seed, agents, claims):
    """Core path only: signed event creation/validation + lookup; no database replay."""
    fs = [Forecaster(f"scale-{i}", .67, .75) for i in range(agents)]
    net = network(fs)
    start = perf_counter()
    queries = []
    for k in range(claims):
        cid, ctx = net.claim(f"scale-{seed}-{k}")
        truth = rng_for(seed,k,"truth").random()<.5
        for a in fs:
            net.forecast(a.name,cid,forecast_bps(a,truth,rng_for(seed,k,a.name)))
        t = perf_counter()
        net.ledger.consensus(cid)
        queries.append((perf_counter()-t)*1000)
        eid = net.evidence(cid,ctx,"lab-a","support" if truth else "oppose","independent")
        net.event("resolver","resolution",{"claim_id":cid,"outcome":truth,"evidence_id":eid})
    elapsed = perf_counter()-start
    t = perf_counter()
    for _ in range(20):
        net.ledger.consensus(cid)
    final_query_ms=(perf_counter()-t)*1000/20
    return dict(seed=seed, agents=agents, claims=claims, events=len(net.ledger.events),
                elapsed_s=elapsed, events_per_s=len(net.ledger.events)/elapsed,
                last_query_ms=final_query_ms, mean_online_query_ms=mean(queries))
