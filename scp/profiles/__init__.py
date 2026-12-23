"""Built-in scientific profiles and the public extension interface."""
from pathlib import Path
from types import MappingProxyType
from functools import lru_cache

from .base import ProfileRegistry, ScientificProfile
from .contracts import StructuredProfile, load_contract_directory
from .measurement import MeasurementProfile
from .measurement_units import ConvertibleMeasurementProfile
from .chemistry import PROFILE as CHEMISTRY
from .synthesis import PROFILE as SYNTHESIS, QUESTION as SYNTHESIS_QUESTION
from .biology import PROFILE as BIOLOGY
from .experimental_physics import PROFILE as PHYSICS

# Fixed ledger policy. Operator-installed manifests cannot change eligibility.
BINARY_BALLOTS = MappingProxyType({SYNTHESIS.profile_id: SYNTHESIS_QUESTION})

GENERIC = MeasurementProfile(
    profile_id="generic.measurement@1", domain="measurement",
    description="Discipline-neutral scalar threshold measurement.",
)


# Old versions retain exact-label unit semantics. New IDs commit the
# stronger representation and pin the content-addressed unit registry.
V1_PROFILES=(GENERIC,CHEMISTRY,BIOLOGY,PHYSICS)
V2_PROFILES=tuple(ConvertibleMeasurementProfile(
    profile_id=p.profile_id.replace("@1","@2"), domain=p.domain,
    description=p.description+" Exact compatible-unit conversion.",
    subject_kind=p.subject_kind, discipline_fields=p.discipline_fields,
) for p in V1_PROFILES)


@lru_cache(maxsize=1)
def _builtin_contracts():
    return load_contract_directory(Path(__file__).resolve().parent / "manifests")


def default_profiles(directory=None):
    builtins = _builtin_contracts()
    extra = () if directory is None else load_contract_directory(directory)
    return ProfileRegistry((*V1_PROFILES,*V2_PROFILES,SYNTHESIS,*builtins,*extra))
