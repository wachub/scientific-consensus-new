"""Versioned measurement extension using content-addressed linear units."""
from dataclasses import dataclass

from .base import fields
from .measurement import MeasurementProfile, classify
from ..quantities import DEFAULT_UNITS, UnitRegistry, exact, Interval
from ..wire import digest, require


@dataclass(frozen=True)
class ConvertibleMeasurementProfile(MeasurementProfile):
    units: UnitRegistry = DEFAULT_UNITS

    def parse_number(self,value):
        return exact(value)

    def validate_claim(self, context):
        require(type(context) is dict and context.get("unit_registry")==self.units.registry_id,
                "measurement unit registry mismatch")
        super().validate_claim({k:v for k,v in context.items() if k!="unit_registry"})
        self.units.resolve(context["observable"]["unit"])

    def validate_evidence(self, context, kind, outcome, observation):
        if observation is None:
            require(kind!="empirical","profiled empirical evidence requires a typed observation")
            return
        fields(observation,"context_sha256 subject_id observable_id method_id unit value lower upper")
        require(observation["context_sha256"]==digest(context),"observation context does not match claim")
        require(observation["subject_id"]==context["subject"]["id"],"observation subject mismatch")
        observable=context["observable"]
        require(observation["observable_id"]==observable["id"],"observation observable mismatch")
        require(observation["method_id"]==observable["method_id"],"observation method mismatch")
        source=observation["unit"]
        target=observable["unit"]
        value=self.units.convert_value(exact(observation["value"]),source,target)
        interval=self.units.convert_interval(Interval(exact(observation["lower"]),exact(observation["upper"])),source,target)
        require(interval.lower<=value<=interval.upper,"measurement estimate outside its interval")
        acceptance=context["acceptance"]
        derived=classify(acceptance["op"],exact(acceptance["target"]),interval.lower,interval.upper)
        require(outcome==derived,"evidence outcome disagrees with converted measurement interval")
