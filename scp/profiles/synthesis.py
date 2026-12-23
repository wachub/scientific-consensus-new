"""Signed descriptions of proposed synthesis routes. References are opaque."""
from dataclasses import dataclass
from types import MappingProxyType

from ..graph import MAX_NODES, identifier
from ..wire import digest, require
from .base import fields, text


OUTCOMES = MappingProxyType({"met": "support", "missed": "oppose", "inconclusive": "inconclusive"})


def _materials(values):
    require(type(values) is list and 1 <= len(values) <= MAX_NODES,
            "expected a nonempty, bounded list of materials")
    names = {identifier(value) for value in values}
    require(len(names) == len(values), "duplicate material reference")
    return names


@dataclass(frozen=True)
class SynthesisRoute:
    profile_id: str = "chemistry.synthesis-route@1"
    domain: str = "chemistry"
    description: str = "Proposed route from named starting materials to a specified target."

    def validate_claim(self, context):
        fields(context, "profile target specification source starting_materials steps")
        require(context["profile"] == self.profile_id, "wrong route profile")
        target = identifier(context["target"])
        for key in ("specification", "source"):
            text(context[key])
            require(context[key] == context[key].strip() and context[key].isprintable(),
                    "invalid route reference")
        available = _materials(context["starting_materials"])
        steps = context["steps"]
        require(type(steps) is list and 1 <= len(steps) <= MAX_NODES,
                "expected a nonempty, bounded list of steps")
        used = set()
        for step in steps:
            fields(step, "inputs method_ref output")
            inputs = _materials(step["inputs"])
            text(step["method_ref"])
            output = identifier(step["output"])
            require(inputs <= available, "unknown or forward material reference")
            require(output not in available, "a material must have a single origin")
            available.add(output)
            used.update(inputs)
        # Each output is fresh, so every path ends at the sole unused material.
        require(available - used == {target}, "route must lead to the declared target only")

    def validate_evidence(self, context, kind, outcome, observation):
        if kind != "empirical":
            require(observation is None, "only empirical reports carry reproduction results")
            return
        fields(observation, "context_sha256 result")
        require(observation["context_sha256"] == digest(context), "report for a different route")
        result = observation["result"]
        require(type(result) is str and result in OUTCOMES and OUTCOMES[result] == outcome,
                "reported result and evidence outcome disagree")


PROFILE = SynthesisRoute()
QUESTION = "Can an independent lab reproduce this route and meet the target specification?"


def route_claim(context):
    PROFILE.validate_claim(context)
    return {"domain": PROFILE.domain, "predicate": QUESTION, "context": context}
