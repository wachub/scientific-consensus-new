"""Benign synthetic examples of the same representation across disciplines."""
from ..wire import digest
from . import GENERIC,CHEMISTRY,BIOLOGY,PHYSICS,V2_PROFILES
from ..quantities import DEFAULT_UNITS

EXAMPLES = {
    GENERIC.profile_id: (GENERIC,"sample","observable:benchmark","a.u.",{}),
    CHEMISTRY.profile_id: (CHEMISTRY,"material","observable:mass","g",
                           {"batch_ref":"synthetic-batch","identity_ref":"synthetic-material"}),
    BIOLOGY.profile_id: (BIOLOGY,"specimen","observable:fluorescence","a.u.",
                         {"sample_type":"synthetic-specimen","assay_ref":"synthetic-assay"}),
    PHYSICS.profile_id: (PHYSICS,"physical_system","observable:voltage","V",
                         {"instrument_ref":"synthetic-device","calibration_ref":"synthetic-calibration"}),
}

for profile in V2_PROFILES:
    _,kind,observable,unit,discipline=EXAMPLES[profile.profile_id.replace("@2","@1")]
    EXAMPLES[profile.profile_id]=(profile,kind,observable,unit,discipline)

def synthetic_claim(profile_id, case):
    profile,kind,observable,unit,discipline=EXAMPLES[profile_id]
    claim={"domain":profile.domain,"predicate":"Synthetic measurement meets threshold",
            "context":{"profile":profile_id,"subject":{"id":"synthetic:"+case,"kind":kind},
                       "observable":{"id":observable,"unit":unit,"method_id":"synthetic-method"},
                       "acceptance":{"op":"ge","target":"5"},
                       "conditions":{"synthetic":True,"case":case},
                       "discipline":dict(discipline)}}
    if profile_id.endswith("@2"):
        claim["context"]["unit_registry"]=DEFAULT_UNITS.registry_id
    return claim


def synthetic_observation(context, *, value="6",lower="5",upper="7"):
    observable=context["observable"]
    return {"context_sha256":digest(context),"subject_id":context["subject"]["id"],
            "observable_id":observable["id"],"unit":observable["unit"],
            "method_id":observable["method_id"],"value":value,"lower":lower,"upper":upper}
