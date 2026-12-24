"""Built-in scientific profiles and the public extension interface."""
from .base import ProfileRegistry, ScientificProfile
from .measurement import MeasurementProfile
from .measurement_units import ConvertibleMeasurementProfile
from .chemistry import PROFILE as CHEMISTRY
from .biology import PROFILE as BIOLOGY
from .experimental_physics import PROFILE as PHYSICS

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


def default_profiles():
    return ProfileRegistry((*V1_PROFILES,*V2_PROFILES))
