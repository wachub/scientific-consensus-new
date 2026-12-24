"""Fictional token-transfer model (no real processes or lab recipes)."""
from .quantities import DEFAULT_UNITS
from .plans import PLAN_VERSION


def interval(lower,upper,unit="count"):
    return {"lower":lower,"upper":upper,"unit":unit}


def quantity(value,unit="count"):
    return {"value":value,"unit":unit}


def synthetic_plan(claim_refs=()):
    return {
        "version":PLAN_VERSION,"unit_registry":DEFAULT_UNITS.registry_id,
        "resources":{
            "stock":{"unit":"count","initial":interval("6","8"),"capacity":quantity("10")},
            "intermediate":{"unit":"count","initial":interval("0","0"),"capacity":quantity("5")},
            "output":{"unit":"count","initial":interval("0","0"),"capacity":quantity("5")},
        },
        "facts":{"checked":None,"finished":False},
        "steps":[
            {"id":"check","depends_on":[],"requires":{},"consumes":{},"produces":{},
             "require_facts":{},"set_facts":{"checked":True},"claim_refs":list(claim_refs)},
            {"id":"allocate","depends_on":["check"],"requires":{"stock":quantity("4")},
             "consumes":{"stock":interval("4","4")},"produces":{"intermediate":interval("4","4")},
             "require_facts":{"checked":True},"set_facts":{},"claim_refs":[]},
            {"id":"transfer","depends_on":["allocate"],"requires":{},
             "consumes":{"intermediate":interval("3","3")},"produces":{"output":interval("3","3")},
             "require_facts":{"checked":True},"set_facts":{"finished":True},"claim_refs":[]},
        ],
        "order":["check","allocate","transfer"],
        "invariants":{"stock":interval("1","10")},
        "fact_invariants":{},
        "conservation":[{"id":"tokens","resources":["stock","intermediate","output"]}],
        "goals":{"output":interval("3","5")},"fact_goals":{"finished":True},
    }
