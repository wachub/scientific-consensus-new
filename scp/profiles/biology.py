"""Biology profile: sample-scoped results (not experimental procedures)."""
from .measurement import MeasurementProfile

PROFILE = MeasurementProfile(
    profile_id="biology.measurement@1", domain="biology",
    description="Measurement tied to a specimen type and assay reference.",
    subject_kind="specimen", discipline_fields=("sample_type","assay_ref"),
)
