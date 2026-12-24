"""A deliberately small shared model for threshold-measurement claims.

Identifiers and unit labels are opaque, not verified ontologies. No scientific
method, physical measurement, chemical synthesis, or instrument control is
performed here. Decimal strings prevent floating-point boundary ambiguity.
"""
from dataclasses import dataclass
from decimal import Decimal
import re

from .base import fields, text
from ..wire import digest, require

DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]{0,23})(?:\.[0-9]{1,18})?\Z")


def number(value):
    require(type(value) is str and DECIMAL.fullmatch(value) is not None,
            "quantity must be a bounded exact decimal string")
    return Decimal(value)


def classify(operator, threshold, low, high):
    """Whether every value in the closed interval satisfies a threshold."""
    if operator=="ge":
        if low>=threshold: return "support"
        if high<threshold: return "oppose"
    elif operator=="gt":
        if low>threshold: return "support"
        if high<=threshold: return "oppose"
    elif operator=="le":
        if high<=threshold: return "support"
        if low>threshold: return "oppose"
    elif operator=="lt":
        if high<threshold: return "support"
        if low>=threshold: return "oppose"
    else:
        raise ValueError("unsupported threshold comparison")
    return "inconclusive"


@dataclass(frozen=True)
class MeasurementProfile:
    profile_id: str
    domain: str
    description: str
    subject_kind: str | None = None
    discipline_fields: tuple[str,...] = ()

    def parse_number(self, value):
        return number(value)

    def validate_claim(self, context):
        fields(context,"profile subject observable acceptance conditions discipline")
        require(context["profile"]==self.profile_id,"profile ID mismatch")
        subject=context["subject"]
        fields(subject,"id kind")
        text(subject["id"]); text(subject["kind"])
        require(self.subject_kind is None or subject["kind"]==self.subject_kind,
                "wrong subject kind for discipline")
        observable=context["observable"]
        fields(observable,"id unit method_id")
        for value in observable.values(): text(value)
        acceptance=context["acceptance"]
        fields(acceptance,"op target")
        require(acceptance["op"] in ("ge","gt","le","lt"),"unsupported threshold operator")
        self.parse_number(acceptance["target"])
        require(type(context["conditions"]) is dict,"conditions must be a JSON object")
        discipline=context["discipline"]
        require(type(discipline) is dict and set(discipline)==set(self.discipline_fields),
                "invalid discipline metadata")
        for value in discipline.values(): text(value)

    def validate_evidence(self, context, kind, outcome, observation):
        if observation is None:
            require(kind!="empirical","profiled empirical evidence requires a typed observation")
            return
        fields(observation,"context_sha256 subject_id observable_id method_id unit value lower upper")
        require(observation["context_sha256"]==digest(context),"observation context does not match claim")
        require(observation["subject_id"]==context["subject"]["id"],"observation subject mismatch")
        observable=context["observable"]
        for k, actual in (("observable_id",observable["id"]),("method_id",observable["method_id"]),("unit",observable["unit"])):
            require(observation[k]==actual,f"observation {k} mismatch")
        value,low,high=(number(observation[k]) for k in ("value","lower","upper"))
        require(low<=value<=high,"measurement estimate outside its interval")
        acceptance=context["acceptance"]
        derived=classify(acceptance["op"],number(acceptance["target"]),low,high)
        require(outcome==derived,"evidence outcome disagrees with the declared measurement interval")
