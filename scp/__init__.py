"""Read and validate SCP chemistry documents without a service."""
import json
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

from jsonschema import Draft202012Validator

from .codec import ProtocolError, canonical, digest, parse_object, require

ROUTE = "scp-route-1"
REPORT = "scp-report-1"
_SCHEMAS = {ROUTE: "route.schema.json", REPORT: "report.schema.json"}
MAX_BYTES = 8 * 1024 * 1024


@lru_cache(maxsize=2)
def _validator(kind):
    schema = json.loads(files(__package__).joinpath(_SCHEMAS[kind]).read_bytes())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _check_graph(route):
    materials = route["materials"]
    instances = {}
    consumed = set()
    steps = set()

    def register(item):
        key = item["id"]
        require(key not in instances, f"duplicate material instance {key}")
        require(item["material"] in materials, f"undefined material for {key}")
        instances[key] = item["material"]

    for item in route["starting_materials"]:
        register(item)
    for step in route["steps"]:
        sid = step["id"]
        require(sid not in steps, f"duplicate step {sid}")
        steps.add(sid)
        for key in step["inputs"]:
            require(key in instances, f"{sid} references unavailable input {key}")
            require(key not in consumed, f"{key} already used, declare separate portions")
            consumed.add(key)
        for item in step["outputs"]:
            register(item)

    product = route["product"]
    require(instances.get(product) == route["target"], "product must match target material")
    require(product not in consumed, "product is consumed by a later step")
    require(set(instances.values()) == set(materials), "unused material definition")
    # Every declared transformation must contribute to the target. Other
    # outputs of a contributing step can be side products.
    needed = {product}
    for step in reversed(route["steps"]):
        outputs = {item["id"] for item in step["outputs"]}
        require(needed & outputs, f"step {step['id']} does not contribute to the product")
        needed.difference_update(outputs)
        needed.update(step["inputs"])
    require(needed == {item["id"] for item in route["starting_materials"]},
            "unused starting material")


def validate(document, *, expected=None):
    """Return the canonical document ID, raising ValueError on invalid input."""
    require(type(document) is dict, "object required")
    kind = document.get("format")
    require(type(kind) is str and kind in _SCHEMAS, "unknown SCP document format")
    require(expected is None or expected == kind, f"expected {expected}")
    error = next(_validator(kind).iter_errors(document), None)
    if error:
        raise ProtocolError(f"{error.json_path}: {error.message[:200]}")
    if kind == ROUTE:
        _check_graph(document)
    return digest(document)


def load(path, *, expected=None):
    """Read one bounded UTF-8 JSON file, preserving all submitted fields."""
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "file exceeds the 8 MiB reader limit")
    document = parse_object(raw)
    validate(document, expected=expected)
    return document


__all__ = ["ROUTE", "REPORT", "ProtocolError", "canonical", "digest", "load", "validate"]
