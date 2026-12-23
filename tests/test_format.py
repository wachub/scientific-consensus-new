"""Conformance checks that run with only the offline package installed."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import scp

A = Path("examples/routes/lab-a.json")
B = Path("examples/routes/lab-b.json")
C = Path("examples/reports/lab-c.json")
ARTIFACT = C.with_name("record.txt")


class FormatTests(unittest.TestCase):
    def test_vectors_and_round_trip(self):
        for path, expected in (
            (Path("examples/routes/salt-recovery.json"),
             "b78895a8a3c5874b1fed65f18dc6d72446fbe3b0e10554793ec08a0e26570ab3"),
            (A, "de0d6466e84163e234f7956185c548882a3287282982632f6e96d9a367e8ea94"),
            (B, "a9e774426b8966164b991c528db0fc83cc8b16eaae8bcc915e8110ee2f5ad54d"),
            (C, "6aa81ff1cace4bbc6f9aa944434d414d7289cb33f2864eb84d707ff68490aac2"),
        ):
            doc = scp.load(path)
            self.assertEqual(scp.validate(doc), expected)
            self.assertEqual(scp.validate(dict(reversed(doc.items()))), expected)
            self.assertEqual(json.loads(scp.canonical(doc)), doc)
        self.assertEqual(scp.load(C)["route_id"], scp.digest(scp.load(A)))

    def test_strict_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "bad.json")
            for data in (b'{"a":1,"a":2}', b'{"a":{"b":0,"b":1}}', b'{"a":1.5}',
                         b'{"a":NaN}', b'{"a":9223372036854775808}', b'[]', b'\xff',
                         b'{"a":"\\ud800"}', b'{"a":"\\n"}'):
                with self.subTest(data=data), self.assertRaises(ValueError):
                    path.write_bytes(data)
                    scp.load(path)

    def test_graph_and_quantities(self):
        for key, value in (("product", "rest"), ("target", "bad"), ("steps", []),
                           ("steps", scp.load(A)["steps"][::-1]), ("format", "unknown"),
                           ("new_field", 0), ("author", "")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                scp.validate({**scp.load(A), key: value})
        for value in ("1e-3", "01", "NaN", "0.0", "-1", 5, "2."):
            doc = scp.load(A)
            doc["starting_materials"][0]["quantity"]["value"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                scp.validate(doc)
        for field, value in (("inputs", ["feed-1"]), ("id", "separate"), ("inputs", ["missing"]),
                             ("outputs", [{"id": "feed-1", "material": "feed"}])):
            doc = scp.load(A)
            doc["steps"][1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                scp.validate(doc)

    def test_branch_and_unrelated_steps(self):
        doc = scp.load(A)
        doc["steps"].insert(1, {"id": "branch", "inputs": ["rest"], "method": "Example branch",
                                "outputs": [{"id": "part-2", "material": "fraction"}]})
        with self.assertRaisesRegex(ValueError, "does not contribute"):
            scp.validate(doc)
        doc["steps"][-1]["inputs"].append("part-2")
        self.assertNotEqual(scp.validate(doc), scp.digest(scp.load(A)))
        doc["steps"][-1]["inputs"].append("rest")
        with self.assertRaisesRegex(ValueError, "already used"):
            scp.validate(doc)

    def test_report_binding(self):
        for route, artifact, ok in ((A, ARTIFACT, True), (B, ARTIFACT, False), (A, B, False)):
            result = subprocess.run([sys.executable, "-m", "scp", "check", C,
                                     "--route", route, "--artifact", artifact], capture_output=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            if not ok:
                self.assertIn(b"mismatch", result.stderr)
