"""Built-in scientific profiles and the public extension interface."""
from .base import ProfileRegistry, ScientificProfile
from .measurement import MeasurementProfile
from .chemistry import PROFILE as CHEMISTRY
from .biology import PROFILE as BIOLOGY
from .experimental_physics import PROFILE as PHYSICS

GENERIC = MeasurementProfile(
    profile_id="generic.measurement@1", domain="measurement",
    description="Discipline-neutral scalar threshold measurement.",
)


def default_profiles():
    return ProfileRegistry((GENERIC,CHEMISTRY,BIOLOGY,PHYSICS))
