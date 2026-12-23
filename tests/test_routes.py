import json
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scp.core import Agent, Ledger
from scp.profiles.synthesis import PROFILE, route_claim
from scp.wire import PROFILE_VERSION, ProtocolError, digest, make_event


def example(name="a"):
    return json.loads(Path(f"examples/routes/lab-{name}.json").read_text())


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.keys = {name: Ed25519PrivateKey.generate() for name in
                     ("author", "affiliate", "lab", "lab2", "user", "other", "reporter", "reviewer", "resolver")}
        self.registry = {name: Agent(key.public_key(), {"affiliate": "author", "lab2": "lab"}.get(name, name),
                         frozenset(["evidence", "curator", "resolver"]),
                         {"chemistry": 7000} if name == "lab" else {}) for name, key in self.keys.items()}
        self.ledger = Ledger(self.registry)
        self.a = self.send("author", "claim", route_claim(example()))
        self.b = self.send("other", "claim", route_claim(example("b")))

    def send(self, name, kind, payload):
        return self.ledger.append(make_event(self.keys[name], name, self.ledger.seq.get(name, 0)+1,
                                             kind, payload, version=PROFILE_VERSION))

    def vote(self, name, p, cid=None):
        return self.send(name, "forecast", {"claim_id": cid or self.a, "p_bps": p, "evidence_ids": []})

    def report(self, name="reporter", context=None, result="missed", outcome="oppose"):
        return self.send(name, "evidence", {"claim_id": self.a, "kind": "empirical", "outcome": outcome,
            "artifact_sha256": digest("report"), "roots": ["record-1"],
            "observation": {"context_sha256": digest(context or example()), "result": result}})

    def test_invalid_paths_and_misleading_question(self):
        for change in ({"target": "other"}, {"starting_materials": ["example:A", "example:B", "unused"]},
                       {"steps": []}, {"steps": example()["steps"][::-1]}, {"steps": [None]},
                       {"starting_materials": ["example:A", "example:A"]}):
            with self.assertRaises(ProtocolError):
                route_claim({**example(), **change})
        for change in ({"method_ref": ""}, {"inputs": []}, {"inputs": [[]]},
                       {"output": "example:A"}, {"inputs": ["unknown"]}):
            route = example()
            route["steps"][0].update(change)
            with self.assertRaises(ProtocolError):
                route_claim(route)
        with self.assertRaises(ProtocolError):
            self.send("other", "claim", {**route_claim(example()), "predicate": "Is this route cheap?"})

    def test_votes_are_independent_and_group_capped(self):
        self.assertIsNone(self.ledger.consensus(self.a)["score"])
        for name, p in (("author", 10000), ("affiliate", 0), ("user", 5000)):
            with self.assertRaises(ProtocolError):
                self.vote(name, p)
        self.vote("lab", 10000)
        self.vote("lab2", 10000)
        self.vote("user", 0)
        with self.assertRaises(ProtocolError):
            self.vote("user", 10000)
        tally = self.ledger.consensus(self.a)
        self.assertEqual((tally["yes_votes"], tally["no_votes"], tally["forecast_groups"]), (2, 1, 2))
        self.assertAlmostEqual(tally["score"], 7/12)
        self.assertIsNone(self.ledger.consensus(self.b)["score"])

    def test_external_outcome_changes_future_weights_and_preserves_history(self):
        self.vote("lab", 10000)
        self.vote("user", 0)
        for name in ("author", "affiliate", "lab2"):
            with self.assertRaises(ProtocolError):
                self.report(name)
        with self.assertRaises(ProtocolError):
            self.report(context=example("b"))
        with self.assertRaises(ProtocolError):
            self.report(result="met")
        self.report(result="inconclusive", outcome="inconclusive")
        self.assertTrue(self.ledger.consensus(self.a)["voting_open"])
        eid = self.report()
        with self.assertRaises(ProtocolError):
            self.vote("other", 0)
        review = {"evidence_id": eid, "accept": True}
        resolution = {"claim_id": self.a, "evidence_id": eid, "outcome": False}
        with self.assertRaises(ProtocolError):
            self.send("resolver", "resolution", resolution)
        with self.assertRaises(ProtocolError):
            self.send("lab2", "review", review)
        self.send("reviewer", "review", review)
        with self.assertRaises(ProtocolError):
            self.send("author", "resolution", resolution)
        self.assertAlmostEqual(self.ledger.reputation("lab", "chemistry", PROFILE.profile_id), .7)
        self.send("resolver", "resolution", resolution)
        self.assertAlmostEqual(self.ledger.reputation("lab", "chemistry", PROFILE.profile_id), .56)
        self.assertAlmostEqual(self.ledger.reputation("user", "chemistry", PROFILE.profile_id), .60)
        self.assertAlmostEqual(self.ledger.reputation("lab", "chemistry", "chemistry.measurement@1"), .7)
        self.vote("lab", 10000, self.b)
        self.vote("user", 0, self.b)
        self.assertAlmostEqual(self.ledger.consensus(self.a)["score"], 7/12)
        self.assertAlmostEqual(self.ledger.consensus(self.b)["score"], 14/29)
        restored = Ledger(self.registry)
        for event in self.ledger.events.values():
            restored.append(event)
        for cid in (self.a, self.b):
            self.assertEqual(restored.consensus(cid), self.ledger.consensus(cid))
