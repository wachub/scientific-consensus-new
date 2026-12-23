"""Benign synthetic examples of the same representation across disciplines."""
from ..wire import digest
from . import GENERIC,CHEMISTRY,BIOLOGY,PHYSICS

EXAMPLES = {
    GENERIC.profile_id: (GENERIC,"sample","observable:benchmark","a.u.",{}),
    CHEMISTRY.profile_id: (CHEMISTRY,"material","observable:mass","g",
                           {"batch_ref":"synthetic-batch","identity_ref":"synthetic-material"}),
    BIOLOGY.profile_id: (BIOLOGY,"specimen","observable:fluorescence","a.u.",
                         {"sample_type":"synthetic-specimen","assay_ref":"synthetic-assay"}),
    PHYSICS.profile_id: (PHYSICS,"physical_system","observable:voltage","V",
                         {"instrument_ref":"synthetic-device","calibration_ref":"synthetic-calibration"}),
}


def synthetic_claim(profile_id, case):
    profile,kind,observable,unit,discipline=EXAMPLES[profile_id]
    return {"domain":profile.domain,"predicate":"Synthetic measurement meets threshold",
            "context":{"profile":profile_id,"subject":{"id":"synthetic:"+case,"kind":kind},
                       "observable":{"id":observable,"unit":unit,"method_id":"synthetic-method"},
                       "acceptance":{"op":"ge","target":"5"},
                       "conditions":{"synthetic":True,"case":case},
                       "discipline":dict(discipline)}}


def synthetic_observation(context, *, value="6",lower="5",upper="7"):
    observable=context["observable"]
    return {"context_sha256":digest(context),"subject_id":context["subject"]["id"],
            "observable_id":observable["id"],"unit":observable["unit"],
            "method_id":observable["method_id"],"value":value,"lower":lower,"upper":upper}
