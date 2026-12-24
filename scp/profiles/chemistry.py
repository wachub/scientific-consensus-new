"""Chemistry profile: batch-scoped property measurements (not recipes)."""
from .measurement import MeasurementProfile

PROFILE = MeasurementProfile(
    profile_id="chemistry.measurement@1", domain="chemistry",
    description="Material property measurement tied to a batch and identity reference.",
    subject_kind="material", discipline_fields=("batch_ref","identity_ref"),
)
