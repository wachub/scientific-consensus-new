"""Bounded, data-only scientific profile contracts.

This interpreter checks a declared proposition over typed observations. It
does not validate physical provenance, experimental method or scientific truth.
Its format and semantics are versioned; never change them in place.
"""
from dataclasses import dataclass, field
import json
import re
from pathlib import Path

from .base import PROFILE_ID, fields, text
from ..quantities import DEFAULT_UNITS, Interval
from ..wire import canonical, digest, require, ProtocolError

FORMAT = "scp-structured-profile-1"
MAX_MANIFEST_BYTES = 65536
MAX_FIELDS = 64
MAX_NODES = 128
MAX_DEPTH = 12
MAX_PACKS = 128
NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
DOMAIN = re.compile(r"[a-z][a-z0-9_-]{0,127}\Z")
COMPARISONS = ("ge", "gt", "le", "lt", "eq", "ne")
KINDS = ("quantity", "enum", "boolean", "reference")


def _identifier(value):
    require(type(value) is str and NAME.fullmatch(value), "invalid contract field name")


def _schema(schema, units, *, allow_empty):
    require(type(schema) is dict and len(schema) <= MAX_FIELDS
            and (allow_empty or bool(schema)), "invalid contract field schema")
    for name, spec in schema.items():
        _identifier(name)
        require(type(spec) is dict and spec.get("kind") in KINDS, "unknown contract field kind")
        kind = spec["kind"]
        if kind == "quantity":
            fields(spec, "kind unit")
            units.resolve(spec["unit"])
        elif kind == "enum":
            fields(spec, "kind choices")
            choices = spec["choices"]
            require(type(choices) is list and 1 <= len(choices) <= 32, "invalid enum choices")
            for choice in choices:
                text(choice)
            require(len(set(choices)) == len(choices), "duplicate enum choice")
        else:
            fields(spec, "kind")


def _operand(ref, manifest):
    fields(ref, "scope field")
    scope = ref["scope"]
    require(scope in ("parameter", "observation"), "unknown operand scope")
    name = ref["field"]
    _identifier(name)
    schema = manifest["parameters" if scope == "parameter" else "observations"]
    require(name in schema, "unknown operand field")
    return schema[name]


def _validate_rule(rule, manifest, units, depth=1, budget=None):
    if budget is None:
        budget = [MAX_NODES]
    budget[0] -= 1
    require(depth <= MAX_DEPTH and budget[0] >= 0, "contract rule exceeds complexity bounds")
    require(type(rule) is dict, "invalid contract rule")
    op = rule.get("op")
    if op in ("all", "any"):
        fields(rule, "op args")
        args = rule["args"]
        require(type(args) is list and 2 <= len(args) <= 16, "invalid logical operands")
        for arg in args:
            _validate_rule(arg, manifest, units, depth+1, budget)
    elif op == "not":
        fields(rule, "op arg")
        _validate_rule(rule["arg"], manifest, units, depth+1, budget)
    else:
        require(op in COMPARISONS, "unknown comparison operator")
        fields(rule, "op left right")
        a, b = _operand(rule["left"], manifest), _operand(rule["right"], manifest)
        require("observation" in (rule["left"]["scope"], rule["right"]["scope"])
                and rule["left"] != rule["right"], "comparison must involve a distinct observation operand")
        require(a["kind"] == b["kind"], "comparison field kinds do not match")
        if a["kind"] == "quantity":
            units.factor(b["unit"], a["unit"])
        else:
            require(op in ("eq", "ne"), "non-quantity comparisons require eq or ne")
            if a["kind"] == "enum":
                require(set(a["choices"]) == set(b["choices"]), "enum choice domains do not match")


def _parse_values(values, schema, units, *, observation):
    require(type(values) is dict and set(values) == set(schema), "invalid contract values")
    out = {}
    for name, spec in schema.items():
        value = values[name]
        if observation and value is None:
            out[name] = None
            continue
        kind = spec["kind"]
        if kind == "quantity":
            if observation:
                out[name] = units.interval(value, spec["unit"])
            else:
                point = units.quantity(value, spec["unit"])
                out[name] = Interval(point, point)
        elif kind == "boolean":
            require(type(value) is bool, "Boolean field requires true or false")
            out[name] = value
        elif kind == "enum":
            require(type(value) is str and value in spec["choices"], "unknown enum value")
            out[name] = value
        else:
            text(value)
            out[name] = value
    return out


def _negate(value):
    return None if value is None else not value


def _compare(op, left, right):
    if left is None or right is None:
        return None
    if isinstance(left, Interval):
        if op in ("lt", "le"):
            return _compare("gt" if op == "lt" else "ge", right, left)
        if op == "ge":
            if left.lower >= right.upper:
                return True
            if left.upper < right.lower:
                return False
        if op == "gt":
            if left.lower > right.upper:
                return True
            if left.upper <= right.lower:
                return False
        if op == "eq":
            if left.is_exact and right.is_exact and left.lower == right.lower:
                return True
            if left.upper < right.lower or right.upper < left.lower:
                return False
        if op == "ne":
            return _negate(_compare("eq", left, right))
        return None
    return (left == right) if op == "eq" else (left != right)


def _evaluate(rule, manifest, values, units):
    op = rule["op"]
    if op in ("all", "any"):
        results = [_evaluate(x, manifest, values, units) for x in rule["args"]]
        if op == "all":
            return False if False in results else True if all(x is True for x in results) else None
        return True if True in results else False if all(x is False for x in results) else None
    if op == "not":
        return _negate(_evaluate(rule["arg"], manifest, values, units))
    left, right = rule["left"], rule["right"]
    a, b = values[left["scope"]][left["field"]], values[right["scope"]][right["field"]]
    if isinstance(a, Interval) and isinstance(b, Interval):
        sa, sb = _operand(left, manifest), _operand(right, manifest)
        b = units.convert_interval(b, sb["unit"], sa["unit"])
    return _compare(op, a, b)


@dataclass(frozen=True, init=False)
class StructuredProfile:
    """An immutable declarative manifest bound by SHA-256 to signed claims."""
    profile_id: str
    domain: str
    description: str
    manifest_digest: str
    _canonical: bytes = field(repr=False)
    _units: object = field(repr=False, compare=False)

    def __init__(self, manifest, *, units=DEFAULT_UNITS):
        fields(manifest, "format profile_id domain description unit_registry parameters observations rule")
        require(manifest["format"] == FORMAT, "unsupported profile contract format")
        pid, domain, description = (manifest[k] for k in ("profile_id", "domain", "description"))
        require(type(pid) is str and len(pid) <= 128 and PROFILE_ID.fullmatch(pid), "invalid profile ID")
        require(type(domain) is str and DOMAIN.fullmatch(domain), "invalid profile domain")
        require(type(description) is str and 0 < len(description) <= 1024
                and bool(description.strip()), "invalid profile description")
        require(manifest["unit_registry"] == units.registry_id, "profile unit registry mismatch")
        _schema(manifest["parameters"], units, allow_empty=True)
        _schema(manifest["observations"], units, allow_empty=False)
        _validate_rule(manifest["rule"], manifest, units)
        encoded = canonical(manifest)
        require(len(encoded) <= MAX_MANIFEST_BYTES, "profile manifest too large")
        object.__setattr__(self, "profile_id", pid)
        object.__setattr__(self, "domain", domain)
        object.__setattr__(self, "description", description)
        object.__setattr__(self, "manifest_digest", digest(manifest))
        object.__setattr__(self, "_canonical", encoded)
        object.__setattr__(self, "_units", units)

    def manifest(self):
        return json.loads(self._canonical)

    def validate_claim(self, context):
        fields(context, "profile profile_digest subject_ref method_ref parameters")
        require(context["profile"] == self.profile_id and
                context["profile_digest"] == self.manifest_digest, "profile contract identity mismatch")
        text(context["subject_ref"])
        text(context["method_ref"])
        _parse_values(context["parameters"], self.manifest()["parameters"],
                      self._units, observation=False)

    def classify(self, context, observation):
        self.validate_claim(context)
        fields(observation, "context_sha256 subject_ref method_ref values")
        require(observation["context_sha256"] == digest(context), "observation context mismatch")
        require(observation["subject_ref"] == context["subject_ref"], "observation subject mismatch")
        require(observation["method_ref"] == context["method_ref"], "observation method mismatch")
        manifest = self.manifest()
        values = {"parameter": _parse_values(context["parameters"], manifest["parameters"],
                                            self._units, observation=False),
                  "observation": _parse_values(observation["values"], manifest["observations"],
                                              self._units, observation=True)}
        result = _evaluate(manifest["rule"], manifest, values, self._units)
        return "support" if result is True else "oppose" if result is False else "inconclusive"

    def validate_evidence(self, context, kind, outcome, observation):
        if observation is None:
            require(kind != "empirical", "profiled empirical evidence requires a typed observation")
            return
        require(outcome == self.classify(context, observation),
                "evidence outcome disagrees with contract rule")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON object key")
        result[key] = value
    return result


def _reject_number(_):
    raise ProtocolError("profile manifests do not accept floating point or nonfinite values")


def load_contract(path, *, units=DEFAULT_UNITS):
    """Load a bounded local JSON file; duplicate keys and invalid rules fail closed."""
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), "profile must be a regular JSON file")
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_MANIFEST_BYTES+1)
        require(len(raw) <= MAX_MANIFEST_BYTES, "profile manifest too large")
        manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                              parse_float=_reject_number, parse_constant=_reject_number)
        return StructuredProfile(manifest, units=units)
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError) as exc:
        raise ProtocolError(f"invalid profile manifest {path.name}: {exc}") from exc


def load_contract_directory(directory, *, units=DEFAULT_UNITS):
    directory = Path(directory)
    require(directory.is_dir(), "profile directory does not exist")
    paths = sorted(directory.glob("*.json"))
    require(len(paths) <= MAX_PACKS, "too many profile manifests")
    return tuple(load_contract(path, units=units) for path in paths)
