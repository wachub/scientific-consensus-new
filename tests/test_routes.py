import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scp import ROUTE, ProtocolError, digest, load
from server.core import Agent, Ledger, make_event
from scripts.routes import fetch, parse, run


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.keys = {n: Ed25519PrivateKey.generate() for n in
                     ("author", "affiliate", "lab", "lab2", "user", "other", "producer", "curator", "judge")}
        self.registry = {n: Agent(k.public_key(), {"affiliate": "author", "lab2": "lab"}.get(n, n),
                                  frozenset(["evidence", "curator", "resolver"]),
                                  7000 if n == "lab" else 5000) for n, k in self.keys.items()}
        self.ledger = Ledger(self.registry)
        self.a = self.send("author", "route", load("examples/routes/lab-a.json"))
        self.b = self.send("other", "route", load("examples/routes/lab-b.json"))
        self.report = load("examples/reports/lab-c.json")

    def send(self, name, kind, payload):
        seq = self.ledger.seq.get(name, 0) + 1
        return self.ledger.append(make_event(self.keys[name], name, seq, kind, payload))

    def vote(self, name, yes, rid=None, refs=()):
        return self.send(name, "vote", {"route_id": rid or self.a, "yes": yes, "report_ids": list(refs)})

    def review(self, ref, signer="curator", accept=True):
        self.send(signer, "review", {"report_id": ref, "accept": accept})

    def resolve(self, ref, signer="judge"):
        self.send(signer, "resolution", {"route_id": self.a, "report_id": ref, "result": "missed"})

    def test_group_caps_and_eligibility(self):
        for name, yes in (("author", True), ("affiliate", False), ("user", 1)):
            with self.assertRaises(ProtocolError):
                self.vote(name, yes)
        self.vote("lab", True)
        self.vote("lab2", True)
        self.vote("user", False)
        with self.assertRaises(ProtocolError):
            self.vote("user", True)
        tally = self.ledger.consensus(self.a)
        self.assertEqual((tally["yes_votes"], tally["no_votes"], tally["voter_groups"]), (2, 1, 2))
        self.assertAlmostEqual(tally["score"], 7/12)
        self.assertIsNone(self.ledger.consensus(self.b)["score"])

    def test_duplicate_and_related_reports(self):
        first = self.send("producer", "report", self.report)
        with self.assertRaises(ProtocolError):
            self.send("other", "report", self.report)
        second = self.send("other", "report", {**self.report, "source": "another"})
        self.review(first)
        self.review(second)
        self.assertEqual(self.ledger.consensus(self.a)["opposing_groups"], 1)

    def test_indirect_lineage_merges_votes(self):
        r = {**self.report, "kind": "literature"}
        refs = [self.send(n, "report", {**r, "artifact_sha256": digest(n), "roots": roots})
                for n, roots in (("producer", ["a"]), ("other", ["b"]), ("curator", ["a", "b"]))]
        for n, ref in zip(("lab", "user", "judge"), refs):
            self.vote(n, True, refs=[ref])
        self.assertEqual(self.ledger.consensus(self.a)["voter_groups"], 1)
        self.assertTrue(self.ledger.consensus(self.a)["voting_open"])
        with self.assertRaises(ProtocolError):
            self.vote("user", True, self.b, [refs[0]])
        self.review(refs[0])
        with self.assertRaises(ProtocolError):
            self.resolve(refs[0], "other")

    def test_conflicting_results(self):
        ref = self.send("producer", "report", self.report)
        other = self.send("other", "report", {**self.report, "result": "met"})
        self.review(ref)
        self.review(other)
        with self.assertRaisesRegex(ProtocolError, "conflicting"):
            self.resolve(ref)

    def test_external_result_and_restart(self):
        self.vote("lab", True)
        self.vote("user", False)
        for name in ("affiliate", "lab2"):
            with self.assertRaises(ProtocolError):
                self.send(name, "report", self.report)
        self.send("other", "report", {**self.report, "result": "inconclusive"})
        self.assertTrue(self.ledger.consensus(self.a)["voting_open"])
        ref = self.send("producer", "report", self.report)
        with self.assertRaises(ProtocolError):
            self.vote("other", False)
        with self.assertRaises(ProtocolError):
            self.resolve(ref)
        for n in ("lab2", "producer", "affiliate"):
            with self.assertRaises(ProtocolError):
                self.review(ref, n)
        self.review(ref)
        for n in ("author", "lab2", "producer", "curator"):
            with self.assertRaises(ProtocolError):
                self.resolve(ref, n)
        self.assertAlmostEqual(self.ledger.reputation("lab"), .7)
        self.resolve(ref)
        with self.assertRaises(ProtocolError):
            self.resolve(ref)
        self.assertAlmostEqual(self.ledger.reputation("lab"), .56)
        self.assertAlmostEqual(self.ledger.reputation("user"), .60)
        self.vote("lab", True, self.b)
        self.vote("user", False, self.b)
        self.assertAlmostEqual(self.ledger.consensus(self.a)["score"], 7/12)
        self.assertAlmostEqual(self.ledger.consensus(self.b)["score"], 14/29)
        restored = Ledger(self.registry)
        for event in self.ledger.events.values():
            restored.append(event)
        for rid in (self.a, self.b):
            self.assertEqual(restored.consensus(rid), self.ledger.consensus(rid))

    def test_signature_sequence_and_ownership(self):
        doc = load("examples/routes/lab-b.json")
        signed = make_event(self.keys["user"], "user", 1, "route", doc)
        doc["source"] = "changed"
        with self.assertRaisesRegex(ProtocolError, "signature"):
            self.ledger.append(signed)
        eid = self.send("user", "route", doc)
        doc["source"] = "changed again"
        self.assertEqual(self.ledger.routes[eid]["source"], "changed")
        with self.assertRaisesRegex(ProtocolError, "sequence"):
            self.ledger.append(signed)


class ClientTests(unittest.TestCase):
    def test_wrong_document(self):
        with self.assertRaisesRegex(ProtocolError, "ID mismatch"):
            fetch(lambda _: load("examples/routes/lab-a.json"), "0"*64, ROUTE)

    def test_wrong_identity_sequence_or_receipt(self):
        with TemporaryDirectory() as folder:
            key = str(Path(folder, "signer.key"))
            public = run(parse(["keygen", "signer", key]))
            args = parse(["publish", key, "examples/routes/lab-a.json"])
            for change in ({"last_sequence": True}, {"last_sequence": -1}, {"signer": "other"},
                           {"public_key": "0"*64}):
                with self.subTest(change=change), self.assertRaises(ProtocolError):
                    run(args, lambda _: {**public, "last_sequence": 0, **change})

            def call(path, event=None):
                if event is None:
                    return {**public, "last_sequence": 0}
                return {"event_id": digest(event), "result_id": "0"*64}

            with self.assertRaisesRegex(ProtocolError, "unconfirmed submission"):
                run(args, call)
