"""Real PostgreSQL integration tests: run only with a disposable admin database."""
import json
import os
import unittest
from tempfile import TemporaryDirectory
from scripts.routes import parse, run
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scp import load, digest
from server.api import create_app
from server.core import make_event
from server.store import PostgresStore

ADMIN_DSN = os.getenv("SCP_TEST_DATABASE_URL")
TOKEN = "test-only-" + "A"*40


@unittest.skipUnless(ADMIN_DSN, "set SCP_TEST_DATABASE_URL to a fresh disposable PostgreSQL database")
class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Never drop or reuse an existing SCP schema. Test URL must be an empty
        # throwaway DB for which the caller has schema/role creation permissions.
        cls.role = "scp_test_" + uuid.uuid4().hex
        cls.password = uuid.uuid4().hex
        with psycopg.connect(ADMIN_DSN, autocommit=True) as c:
            exists = c.execute("SELECT to_regnamespace('scp') IS NOT NULL").fetchone()[0]
            if exists:
                raise RuntimeError("Test database already has an scp schema; refusing to use it")
            c.execute(Path("db/001_schema.sql").read_text())
            c.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(cls.role), sql.Literal(cls.password)))
            for command in [
                "GRANT USAGE ON SCHEMA scp TO {}",
                "GRANT SELECT ON scp.schema_version TO {}",
                "GRANT SELECT, INSERT ON scp.agents, scp.events TO {}",
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA scp TO {}",
            ]:
                c.execute(sql.SQL(command).format(sql.Identifier(cls.role)))
        cls.app_dsn = make_conninfo(ADMIN_DSN, user=cls.role, password=cls.password)
        cls.store = PostgresStore(cls.app_dsn)

    @classmethod
    def tearDownClass(cls):
        # Only objects just created by this test class in the disposable DB.
        with psycopg.connect(ADMIN_DSN, autocommit=True) as c:
            c.execute("DROP SCHEMA scp CASCADE")
            c.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(cls.role)))

    def setUp(self):
        self.client = TestClient(create_app(self.store, TOKEN))
        self.suffix = uuid.uuid4().hex[:12]
        self.keys = {}
        self.seq = {}

    def tearDown(self):
        self.client.close()

    def register(self, name, roles=(), prior=5000, group=None):
        signer = name + "-" + self.suffix
        key = Ed25519PrivateKey.generate()
        payload = {"signer": signer, "public_key": key.public_key().public_bytes_raw().hex(),
                   "control_group": group or signer, "roles": list(roles), "prior_bps": prior}
        r = self.client.post("/v1/agents", json=payload, headers={"Authorization": "Bearer "+TOKEN})
        self.assertEqual(r.status_code, 201, r.text)
        self.keys[signer] = key
        self.seq[signer] = 0
        return signer, payload

    def send(self, signer, kind, payload):
        n = self.seq[signer] + 1
        event = make_event(self.keys[signer], signer, n, kind, payload)
        response = self.client.post("/v1/events", json=event)
        self.assertEqual(response.status_code, 201, response.text)
        self.seq[signer] = n
        return response.json()["result_id"], event

    def propose(self, signer):
        return self.send(signer, "route", {**load("examples/routes/lab-a.json"), "target": "feed",
            "product": "out", "source": self.suffix, "materials": {"feed": {"name": "sample"}},
            "steps": [{"id": "s", "inputs": ["feed-1"], "outputs": [{"id": "out", "material": "feed"}],
                       "method": "Example"}]})

    def test_auth_registration_and_immutable_registry(self):
        s, p = self.register("enrollment")
        self.assertEqual(self.client.post("/v1/agents", json=p).status_code, 401)
        headers = {"Authorization": "Bearer "+TOKEN}
        self.assertEqual(self.client.post("/v1/agents", json=p, headers=headers).status_code, 200)
        self.assertEqual(self.client.post("/v1/agents", json={**p,"control_group":"other"}, headers=headers).status_code, 409)
        self.assertEqual(self.client.post("/v1/agents", json={**p,"signer":"different"}, headers=headers).status_code, 409)
        self.assertEqual(self.client.get("/v1/agents/"+s).json()["last_sequence"], 0)
        self.assertEqual(self.client.get("/health/ready").status_code, 200)
        self.assertEqual(self.client.get("/v1/agents/nonexistent").status_code, 404)

    def test_route_cli_through_api_and_restart(self):
        def call(path, data=None, admin=False):
            headers = {"Authorization": "Bearer "+TOKEN} if admin else {}
            response = (self.client.get(path) if data is None
                        else self.client.post(path, json=data, headers=headers))
            self.assertIn(response.status_code, (200, 201), response.text)
            return response.json()

        def cli(*args):
            return run(parse(list(map(str, args))), call)

        with TemporaryDirectory() as folder:
            def member(name, *options):
                key = Path(folder, name + ".key")
                public = key.with_suffix(".pub")
                public.write_text(json.dumps(cli("keygen", name, key)))
                self.assertEqual(key.stat().st_mode & 0o777, 0o600)
                self.assertNotIn("private_key", public.read_text())
                with self.assertRaises(FileExistsError):
                    cli("keygen", name, key)
                cli("enroll", public, "--group", name, *options)
                return key

            a, b = member("route-a"), member("route-b")
            lab = member("trusted", "--prior-bps", "7000")
            voter = member("newcomer")
            reporter = member("producer", "--role", "evidence")
            curator = member("reviewer", "--role", "curator")
            resolver = member("judge", "--role", "resolver")
            cid = cli("publish", a, "examples/routes/lab-a.json")["result_id"]
            second = cli("publish", b, "examples/routes/lab-b.json")["result_id"]
            cli("vote", lab, cid, "yes")
            cli("vote", voter, cid, "no")
            self.assertAlmostEqual(cli("show", cid)["score"], 7/12)
            self.assertEqual(cli("list", "--target", "unknown")["routes"], [])
            spec = load("examples/routes/lab-a.json")["specification"]
            filters = {"target": "example:product-P", "specification": spec}
            page = self.client.get("/v1/routes", params={"limit": 1, **filters}).json()
            self.assertEqual(page["routes"][0]["route_id"], cid)
            self.assertEqual(page["next_offset"], 1)
            next_page = cli("list", "--target", filters["target"], "--specification", spec,
                            "--offset", page["next_offset"])
            self.assertEqual(next_page["routes"][0]["route_id"], second)
            self.assertIsNone(next_page["next_offset"])
            self.assertEqual(cli("export", cid), load("examples/routes/lab-a.json"))
            self.assertEqual(cid, digest(cli("export", cid)))
            eid = cli("report", reporter, "examples/reports/lab-c.json")["result_id"]
            self.assertEqual(cli("export-report", eid), load("examples/reports/lab-c.json"))
            cli("review", curator, eid, "accept")
            cli("resolve", resolver, cid, eid, "missed")
            self.assertAlmostEqual(cli("weight", "trusted")["reputation"], .56)
            self.assertAlmostEqual(cli("weight", "newcomer")["reputation"], .60)
            saved = cli("list", "--target", "example:product-P", "--specification", spec)
            self.assertEqual(len(saved["routes"]), 2)
            self.assertEqual(saved["routes"][0]["resolution"]["result"], "missed")
            self.assertAlmostEqual(saved["routes"][0]["score"], 7/12)
            self.assertIsNone(saved["routes"][1]["score"])
            self.assertEqual(saved, PostgresStore(self.app_dsn).routes("example:product-P", spec))

    def test_signed_events_exact_retry_and_rollback(self):
        a, _ = self.register("rollback")
        cid, signed = self.propose(a)
        r = self.client.post("/v1/events", json=signed)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["created"])
        forged = make_event(self.keys[a], a, 2, "vote", {"route_id": cid, "yes": True, "report_ids":[]})
        forged["payload"]["yes"] = False
        self.assertEqual(self.client.post("/v1/events", json=forged).status_code, 422)
        invalid = make_event(self.keys[a], a, 2, "vote", {"route_id": cid, "yes": 1, "report_ids":[]})
        self.assertEqual(self.client.post("/v1/events", json=invalid).status_code, 422)
        self.assertEqual(self.client.get("/v1/agents/"+a).json()["last_sequence"], 1)
        self.send(a, "route", {**signed["payload"], "source": self.suffix+"-2"})
        self.assertEqual(self.client.get("/v1/agents/"+a).json()["last_sequence"], 2)
        self.assertEqual(self.client.get("/v1/routes/"+cid).json(), signed["payload"])

    def test_concurrent_exact_duplicate_and_competing_sequence(self):
        a, _ = self.register("race")
        payload = {**load("examples/routes/lab-b.json"), "source": self.suffix, "specification": "race"}
        e = make_event(self.keys[a], a, 1, "route", payload)
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: self.client.post("/v1/events", json=e), range(6)))
        self.assertEqual(sorted(r.status_code for r in results), [200]*5+[201])
        self.assertEqual(len({r.json()["position"] for r in results}), 1)
        seq2 = [make_event(self.keys[a], a, 2, "route", {**payload,"source":f"race {i}"}) for i in range(2)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda event:self.client.post("/v1/events",json=event), seq2))
        self.assertEqual(sorted(r.status_code for r in outcomes), [201,422])
        self.assertEqual(self.client.get("/v1/agents/"+a).json()["last_sequence"], 2)

    def test_pagination_malformed_json_and_permissions(self):
        a,_ = self.register("page")
        self.propose(a)
        self.assertEqual(self.client.post("/v1/events",content='{"seq":1,"seq":2}',headers={"Content-Type":"application/json"}).status_code,400)
        self.assertEqual(self.client.post("/v1/events",content='{"p":1.2}',headers={"Content-Type":"application/json"}).status_code,400)
        self.assertEqual(self.client.post("/v1/events",content="x"*65537,headers={"Content-Type":"application/json"}).status_code,413)
        self.assertEqual(self.client.post("/v1/events",content="{}",headers={"Content-Type":"text/plain"}).status_code,415)
        seen=[]
        after=0
        while True:
            page=self.client.get("/v1/events",params={"after":after,"limit":2}).json()
            seen.extend(item["position"] for item in page["events"])
            self.assertTrue(all("event" in item and "envelope" not in item for item in page["events"]))
            after=page["next_after"]
            if not page["has_more"]: break
        self.assertEqual(seen,sorted(set(seen)))
        self.assertTrue(seen)
        for statement in ("DELETE FROM scp.events", "UPDATE scp.agents SET control_group='bad'",
                          "TRUNCATE scp.events"):
            with psycopg.connect(self.app_dsn) as db:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    db.execute(statement)
                db.rollback()


if __name__ == "__main__":
    unittest.main()
