"""Signed collaboration around immutable SCP documents."""
from collections import defaultdict
from dataclasses import dataclass
import json
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from scp import REPORT, ROUTE, ProtocolError, canonical, digest, validate
from scp.codec import require

VERSION = "scp-event-1"
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")


def identifier(value):
    require(type(value) is str and IDENTIFIER.fullmatch(value), "invalid identifier")
    return value


def fields(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys.split()), "invalid event fields")


def make_event(key, signer, seq, kind, payload):
    event = dict(version=VERSION, signer=signer, seq=seq, kind=kind, payload=payload)
    return {**event, "signature": key.sign(canonical(event)).hex()}


@dataclass(frozen=True)
class Agent:
    key: Ed25519PublicKey
    group: str
    roles: frozenset = frozenset()
    prior_bps: int = 5000

    def __post_init__(self):
        identifier(self.group)
        require(isinstance(self.key, Ed25519PublicKey), "invalid key")
        object.__setattr__(self, "roles", frozenset(self.roles))
        require(self.roles <= {"evidence", "curator", "resolver"}, "invalid role")
        require(type(self.prior_bps) is int and 4000 <= self.prior_bps <= 7000, "invalid prior")


class Ledger:
    def __init__(self, registry):
        self.registry = {identifier(name): agent for name, agent in registry.items()}
        require(len({a.key.public_bytes_raw() for a in registry.values()}) == len(registry),
                "duplicate public key")
        self.seq = {}
        self.events = {}
        self.routes = {}
        self.reports = {}
        self.authors = {}
        self.votes = defaultdict(dict)
        self.reviews = {}
        self.resolutions = {}
        self.scores = defaultdict(list)
        self.closed = {}
        self.by_route = defaultdict(list)

    def reputation(self, signer):
        scores = self.scores.get(signer, ())
        prior = self.registry[signer].prior_bps / 10000
        return (4 * prior + sum(scores)) / (4 + len(scores))

    def append(self, event):
        fields(event, "version signer seq kind payload signature")
        event = json.loads(canonical(event))
        signer = identifier(event["signer"])
        require(signer in self.registry, "unknown signer")
        seq = event["seq"]
        require(type(seq) is int and seq == self.seq.get(signer, 0) + 1, "out-of-order sequence")
        require(event["version"] == VERSION, "unknown event version")
        signature = event["signature"]
        require(type(signature) is str and re.fullmatch("[0-9a-f]{128}", signature), "invalid signature")
        unsigned = {k: v for k, v in event.items() if k != "signature"}
        try:
            self.registry[signer].key.verify(bytes.fromhex(signature), canonical(unsigned))
        except InvalidSignature as exc:
            raise ProtocolError("invalid signature") from exc

        handlers = {"route": self._publish, "vote": self._vote, "report": self._report,
                    "review": self._review, "resolution": self._resolve}
        kind = event["kind"]
        require(type(kind) is str and kind in handlers, "unknown event kind")
        eid = digest(event)
        result = handlers[kind](signer, event["payload"])
        self.events[eid] = event
        self.seq[signer] = seq
        return result or eid

    def _publish(self, signer, route):
        rid = validate(route, expected=ROUTE)
        require(rid not in self.routes, "route already published")
        self.routes[rid] = route
        self.authors[rid] = signer
        return rid

    def _route(self, rid):
        require(type(rid) is str and rid in self.routes, "unknown route")
        return rid

    def _vote(self, signer, payload):
        fields(payload, "route_id yes report_ids")
        rid = self._route(payload["route_id"])
        require(rid not in self.closed, "voting closed")
        require(signer not in self.votes.get(rid, {}), "duplicate vote")
        require(self.registry[signer].group != self.registry[self.authors[rid]].group,
                "proposing group cannot vote")
        require(type(payload["yes"]) is bool, "expected yes/no vote")
        refs = payload["report_ids"]
        require(type(refs) is list and all(type(r) is str and r in self.reports and
                self.reports[r]["route_id"] == rid for r in refs) and len(set(refs)) == len(refs),
                "duplicate or unrelated report")
        self.votes[rid][signer] = payload

    def _independent(self, signer, rid, *others):
        excluded = {self.registry[s].group for s in self.votes.get(rid, {})}
        excluded.update(self.registry[s].group for s in (self.authors[rid], *others))
        require(self.registry[signer].group not in excluded, "assessment is not independent")

    def _report(self, signer, report):
        require("evidence" in self.registry[signer].roles, "report permission required")
        ref = validate(report, expected=REPORT)
        rid = self._route(report["route_id"])
        require(ref not in self.reports, "duplicate report")
        if report["kind"] == "empirical":
            self._independent(signer, rid)
            if report["result"] != "inconclusive" and rid not in self.closed:
                # Freeze before the first disclosed result, even if later rejected.
                self.closed[rid] = self._tally(rid)
        self.authors[ref] = signer
        self.reports[ref] = report
        self.by_route[rid].append(ref)
        return ref

    def _review(self, signer, payload):
        fields(payload, "report_id accept")
        ref = payload["report_id"]
        require("curator" in self.registry[signer].roles, "review permission required")
        require(type(ref) is str and ref in self.reports, "unknown report")
        require(ref not in self.reviews and type(payload["accept"]) is bool, "duplicate or invalid review")
        self._independent(signer, self.reports[ref]["route_id"], self.authors[ref])
        self.reviews[ref] = {"reviewer": signer, "accept": payload["accept"]}

    def _accepted(self, rid):
        for ref in self.by_route.get(rid, ()):
            if self.reports[ref]["kind"] == "empirical" and self.reviews.get(ref, {}).get("accept"):
                yield ref

    def _resolve(self, signer, payload):
        fields(payload, "route_id report_id result")
        rid = self._route(payload["route_id"])
        ref, result = payload["report_id"], payload["result"]
        require("resolver" in self.registry[signer].roles and rid not in self.resolutions,
                "not authorized or already resolved")
        accepted = list(self._accepted(rid))
        require(ref in accepted and result in ("met", "missed") and self.reports[ref]["result"] == result,
                "matching reviewed empirical result required")
        require(all(self.reports[r]["result"] in (result, "inconclusive") for r in accepted),
                "conflicting empirical reports")
        self._independent(signer, rid, self.authors[ref], self.reviews[ref]["reviewer"])
        for voter, vote in self.votes.get(rid, {}).items():
            self.scores[voter].append(vote["yes"] == (result == "met"))
        self.resolutions[rid] = {**payload, "resolver": signer}

    def _lineage(self, ref):
        report = self.reports[ref]
        return {"group:" + self.registry[self.authors[ref]].group,
                "artifact:" + report["artifact_sha256"]} | {"root:" + x for x in report["roots"]}

    @staticmethod
    def _groups(rows):
        groups = []
        for value, keys in rows:
            members, rest = [value], []
            for previous, values in groups:
                if previous & keys:
                    keys |= previous
                    members.extend(values)
                else:
                    rest.append((previous, values))
            groups = rest + [(keys, members)]
        return [members for _, members in groups]

    def _tally(self, rid):
        rows = []
        votes = self.votes.get(rid, {})
        for name, vote in sorted(votes.items()):
            keys = {"group:" + self.registry[name].group}
            for ref in vote["report_ids"]:
                keys |= self._lineage(ref)
            rows.append(((self.reputation(name), vote["yes"]), keys))
        groups = self._groups(rows)
        total = support = 0.0
        for group in groups:
            weight = max(w for w, _ in group)
            total += weight
            support += weight * sum(w for w, yes in group if yes) / sum(w for w, _ in group)
        yes = sum(v["yes"] for v in votes.values())
        return {"yes_votes": yes, "no_votes": len(votes) - yes, "voter_groups": len(groups),
                "score": support / total if total else None}

    def consensus(self, rid):
        self._route(rid)
        tally = self.closed.get(rid) or self._tally(rid)
        groups = self._groups((self.reports[r]["result"], self._lineage(r)) for r in self._accepted(rid))
        return {"route_id": rid, **tally, "voting_open": rid not in self.closed,
                "supporting_groups": sum("met" in g and "missed" not in g for g in groups),
                "opposing_groups": sum("missed" in g for g in groups),
                "inconclusive_groups": sum(set(g) == {"inconclusive"} for g in groups),
                "resolution": self.resolutions.get(rid)}
