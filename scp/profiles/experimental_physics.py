"""Experimental physics profile: apparatus-scoped measurement records."""
from .measurement import MeasurementProfile

PROFILE = MeasurementProfile(
    profile_id="experimental-physics.measurement@1", domain="experimental_physics",
    description="Measurement tied to an instrument and calibration reference.",
    subject_kind="physical_system", discipline_fields=("instrument_ref","calibration_ref"),
)
