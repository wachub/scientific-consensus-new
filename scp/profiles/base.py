"""Trusted, deterministic discipline adapters. No user-supplied code execution."""
import re
from collections.abc import Iterable
from types import MappingProxyType
from typing import Protocol

from ..wire import require

PROFILE_ID = re.compile(r"[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)+@[1-9][0-9]*\Z")


class ScientificProfile(Protocol):
    profile_id: str
    domain: str
    description: str

    def validate_claim(self, context: dict) -> None:
        """Raise ProtocolError for an invalid formal claim context."""

    def validate_evidence(self, context: dict, kind: str, outcome: str,
                          observation: dict | None) -> None:
        """Raise ProtocolError for an invalid evidence assertion."""


class ProfileRegistry:
    """Immutable selection of trusted adapters for one service deployment.

    Profile implementations must be deterministic, side-effect free, and
    immutable for a given version. Deploy new versions under new IDs; retain
    old implementations for historical replay. A profile cannot alter
    identity, permissions, reputation formula, event ordering, or voting.
    """
    def __init__(self, profiles: Iterable[ScientificProfile]):
        entries = {}
        for profile in profiles:
            pid=profile.profile_id
            require(type(pid) is str and len(pid)<=128 and PROFILE_ID.fullmatch(pid),
                    "invalid profile ID; expected namespace.name@version")
            require(type(profile.domain) is str and 0<len(profile.domain)<=128
                    and bool(profile.domain.strip()), "invalid profile domain")
            require(type(profile.description) is str and bool(profile.description.strip()),
                    "invalid profile description")
            require(callable(profile.validate_claim) and callable(profile.validate_evidence),
                    "missing profile validation hook")
            require(pid not in entries, "duplicate profile ID")
            entries[pid]=profile
        self._entries=MappingProxyType(entries)

    def resolve(self, profile_id, domain):
        require(type(profile_id) is str and profile_id in self._entries, "unknown or missing scientific profile")
        profile=self._entries[profile_id]
        require(profile.domain==domain, "scientific profile does not match claim domain")
        return profile

    def _descriptor(self, profile):
        out = {"profile_id":profile.profile_id,"domain":profile.domain,
               "description":profile.description}
        if hasattr(profile, "manifest_digest"):
            out.update({"format":profile.manifest()["format"],
                        "profile_digest":profile.manifest_digest})
        return out

    def describe(self):
        return [self._descriptor(p) for _,p in sorted(self._entries.items())]

    def describe_profile(self, profile_id):
        require(type(profile_id) is str and profile_id in self._entries,
                "unknown scientific profile")
        profile = self._entries[profile_id]
        out = self._descriptor(profile)
        out["manifest"] = profile.manifest() if hasattr(profile, "manifest_digest") else None
        return out

    def extended(self, *profiles):
        """Return a new registry (never mutate a running verifier's selection)."""
        return ProfileRegistry((*self._entries.values(),*profiles))


def fields(value, required):
    require(type(value) is dict and set(value)==set(required.split()), "invalid profile fields")


def text(value):
    require(type(value) is str and 0<len(value)<=256 and bool(value.strip()), "invalid profile identifier")
