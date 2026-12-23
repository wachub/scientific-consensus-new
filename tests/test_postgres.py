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

from scp.api import create_app
from scp.core import digest, make_event, VERSION, PROFILE_VERSION
from scp.profiles import ProfileRegistry
from scp.profiles.examples import synthetic_claim, synthetic_observation
from scp.plan_examples import synthetic_plan
from scp.wire import digest as wire_digest
from scp.store import PostgresStore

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

    def register(self, name, roles=(), prior=None, group=None):
        signer = name + "-" + self.suffix
        key = Ed25519PrivateKey.generate()
        payload = {"signer": signer, "public_key": key.public_key().public_bytes_raw().hex(),
                   "control_group": group or signer, "roles": list(roles), "prior_bps": prior or {}}
        r = self.client.post("/v1/agents", json=payload, headers={"Authorization": "Bearer "+TOKEN})
        self.assertEqual(r.status_code, 201, r.text)
        self.keys[signer] = key
        self.seq[signer] = 0
        return signer, payload

    def send(self, signer, kind, payload, *, version=VERSION):
        n = self.seq[signer] + 1
        event = make_event(self.keys[signer], signer, n, kind, payload, version=version)
        response = self.client.post("/v1/events", json=event)
        self.assertEqual(response.status_code, 201, response.text)
        self.seq[signer] = n
        return response.json()["result_id"], event

    def propose(self, signer, label="claim"):
        return self.send(signer, "claim", {"domain": "measurement", "predicate": label,
                                          "context": {"case": self.suffix}})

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
            self.assertAlmostEqual(cli("show", cid)["consensus"]["score"], 7/12)
            self.assertEqual(cli("list", "--target", "unknown")["routes"], [])
            page = call("/v1/routes?limit=1")
            self.assertEqual(page["next_offset"], 1)
            self.assertEqual(cli("list", "--offset", "1")["routes"][0]["claim_id"], second)
            report = Path(folder, "result.txt")
            report.write_text("Synthetic negative result")
            eid = cli("report", reporter, cid, report, "test-run", "missed")["result_id"]
            cli("review", curator, eid, "accept")
            cli("resolve", resolver, cid, eid, "missed")
            self.assertAlmostEqual(cli("weight", "trusted")["reputation"], .56)
            self.assertAlmostEqual(cli("weight", "newcomer")["reputation"], .60)
            saved = cli("list", "--target", "example:product-P", "--specification", "example:product-P/spec-1")
            self.assertEqual(len(saved["routes"]), 2)
            self.assertIs(saved["routes"][0]["outcome"], False)
            self.assertAlmostEqual(saved["routes"][0]["score"], 7/12)
            self.assertIsNone(saved["routes"][1]["score"])
            self.assertEqual(saved, PostgresStore(self.app_dsn).routes())

    def test_signed_events_exact_retry_and_rollback(self):
        a, _ = self.register("rollback")
        cid, signed = self.propose(a)
        r = self.client.post("/v1/events", json=signed)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["created"])
        forged = make_event(self.keys[a], a, 2, "forecast", {"claim_id": cid, "p_bps": 9000, "evidence_ids":[]})
        forged["payload"]["p_bps"] = 8000
        self.assertEqual(self.client.post("/v1/events", json=forged).status_code, 422)
        invalid = make_event(self.keys[a], a, 2, "forecast", {"claim_id": cid, "p_bps": True, "evidence_ids":[]})
        self.assertEqual(self.client.post("/v1/events", json=invalid).status_code, 422)
        self.assertEqual(self.client.get("/v1/agents/"+a).json()["last_sequence"], 1)
        self.send(a, "forecast", {"claim_id":cid,"p_bps":9000,"evidence_ids":[]})
        self.assertEqual(self.client.get("/v1/agents/"+a).json()["last_sequence"], 2)
        self.assertEqual(self.client.get("/v1/claims/"+cid).json()["consensus"]["status"], "PROVISIONAL")

    def test_concurrent_exact_duplicate_and_competing_sequence(self):
        a, _ = self.register("race")
        payload = {"domain":"measurement","predicate":"race", "context":{"case":self.suffix}}
        e = make_event(self.keys[a], a, 1, "claim", payload)
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: self.client.post("/v1/events", json=e), range(6)))
        self.assertEqual(sorted(r.status_code for r in results), [200]*5+[201])
        self.assertEqual(len({r.json()["position"] for r in results}), 1)
        seq2 = [make_event(self.keys[a], a, 2, "claim", {**payload,"predicate":f"race {i}"}) for i in range(2)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda event:self.client.post("/v1/events",json=event), seq2))
        self.assertEqual(sorted(r.status_code for r in outcomes), [201,422])
        self.assertEqual(self.client.get("/v1/agents/"+a).json()["last_sequence"], 2)

    def test_structured_profile_persists_and_changed_identity_fails_closed(self):
        from scp.profiles import default_profiles, V1_PROFILES, V2_PROFILES
        from scp.profiles.contracts import StructuredProfile
        from scripts.profile_contract import fixture_objects
        a,_=self.register("contract-author")
        lab,_=self.register("contract-lab",["evidence"])
        curator,_=self.register("contract-curator",["curator"])
        profile=default_profiles().resolve("generic.quality-gate@1","measurement")
        fixture=json.loads(Path("examples/profile-fixtures/quality-gate.json").read_text())
        claim,obs,outcome=fixture_objects(profile,fixture,suffix=self.suffix)
        cid,_=self.send(a,"claim",claim,version=PROFILE_VERSION)
        eid,_=self.send(lab,"evidence",{"claim_id":cid,"kind":"empirical","outcome":outcome,
                         "artifact_sha256":digest(self.suffix),"roots":[self.suffix],
                         "observation":obs},version=PROFILE_VERSION)
        self.send(curator,"review",{"evidence_id":eid,"accept":True},version=PROFILE_VERSION)
        with TestClient(create_app(PostgresStore(self.app_dsn),TOKEN)) as restarted:
            self.assertEqual(restarted.get("/v1/claims/"+cid).json()["consensus"]["supporting_empirical_groups"],1)
        altered=profile.manifest();altered["description"]="different identity"
        changed=ProfileRegistry((*V1_PROFILES,*V2_PROFILES,StructuredProfile(altered)))
        with TestClient(create_app(PostgresStore(self.app_dsn,profiles=changed),TOKEN)) as restarted:
            self.assertEqual(restarted.get("/v1/claims/"+cid).status_code,503)

    def test_published_measurement_replay_persists(self):
        from benchmarks.empirical import support_study
        from benchmarks.empirical_data import load_data
        _, journals = support_study(load_data(), audit=True, samples=("EVC -",), thresholds=(1,))
        journal = journals["site_range"]
        headers = {"Authorization": "Bearer " + TOKEN}
        for name, a in journal["registry"].items():
            r = self.client.post("/v1/agents", headers=headers,
                                 json={"signer": name, "public_key": a["public_key"],
                                       "control_group": a["group"], "roles": a["roles"],
                                       "prior_bps": a["prior_bps"]})
            self.assertEqual(r.status_code, 201, r.text)
        # First claim + nine observed site ranges and their reviews, then
        # one disclosed copy/review. All 21 are authentic demo envelopes.
        cid = None
        for event in journal["events"][:21]:
            r = self.client.post("/v1/events", json=event)
            self.assertEqual(r.status_code, 201, r.text)
            if event["kind"] == "claim":
                cid = r.json()["result_id"]
        with TestClient(create_app(PostgresStore(self.app_dsn), TOKEN)) as restarted:
            r = restarted.get("/v1/claims/" + cid)
            self.assertEqual(r.status_code, 200, r.text)
            result = r.json()
            self.assertEqual(result["consensus"]["supporting_empirical_groups"], 8)
            self.assertEqual(result["consensus"]["status"], "UNASSESSED")
            self.assertIsNone(result["resolution"])

    def test_replication_reputation_and_restart(self):
        a,_ = self.register("institution",prior={"measurement":7000})
        b,_ = self.register("newcomer")
        l1,_ = self.register("lab1",["evidence"])
        l2,_ = self.register("lab2",["evidence"])
        c,_ = self.register("curator",["curator"])
        z,_ = self.register("resolver",["resolver"])
        cid,_ = self.propose(a, "synthetic measurement >= threshold")
        for who in (a,b):
            self.send(who,"forecast",{"claim_id":cid,"p_bps":9000,"evidence_ids":[]})
        self.assertEqual(self.client.get("/v1/claims/"+cid).json()["consensus"]["status"],"PROVISIONAL")
        for lab in (l1,l2):
            eid,_ = self.send(lab,"evidence",{"claim_id":cid,"kind":"empirical","outcome":"support",
                       "artifact_sha256":digest({"synthetic":lab}),"roots":["synthetic-"+lab]})
            self.send(c,"review",{"evidence_id":eid,"accept":True})
        self.send(z,"resolution",{"claim_id":cid,"outcome":True,"evidence_id":eid})
        # New store and API process state, same authoritative database.
        with TestClient(create_app(PostgresStore(self.app_dsn),TOKEN)) as restarted:
            data=restarted.get("/v1/claims/"+cid).json()
            self.assertEqual(data["consensus"]["status"],"REPLICATED_SUPPORT")
            self.assertTrue(data["resolution"]["outcome"])
            rep=restarted.get("/v1/agents/"+b+"/reputation",params={"domain":"measurement"}).json()
            self.assertAlmostEqual(rep["reputation"],.598)
            self.assertEqual(rep["adjudicated_forecasts"],1)
            self.assertEqual(restarted.get("/v1/agents/"+b+"/reputation",params={"domain":"different"}).json()["reputation"],.5)

    def test_mixed_wire_profiles_and_restart(self):
        a,_=self.register("profileauthor")
        b,_=self.register("profileforecaster")
        lab1,_=self.register("profilelab1",["evidence"])
        lab2,_=self.register("profilelab2",["evidence"])
        curator,_=self.register("profilecurator",["curator"])
        resolver,_=self.register("profileresolver",["resolver"])
        legacy,_=self.propose(a,"legacy")
        for pid in ("chemistry.measurement@1","biology.measurement@1","experimental-physics.measurement@1"):
            p=synthetic_claim(pid,self.suffix)
            cid,_=self.send(a,"claim",p,version=PROFILE_VERSION)
            wrong=make_event(self.keys[b],b,self.seq[b]+1,"forecast",
                             {"claim_id":cid,"p_bps":9000,"evidence_ids":[]},version=VERSION)
            self.assertEqual(self.client.post("/v1/events",json=wrong).status_code,422)
            for who in (a,b):
                self.send(who,"forecast",{"claim_id":cid,"p_bps":9000,"evidence_ids":[]},version=PROFILE_VERSION)
            for lab in (lab1,lab2):
                obs=synthetic_observation(p["context"])
                eid,_=self.send(lab,"evidence",{"claim_id":cid,"kind":"empirical","outcome":"support",
                                "artifact_sha256":digest({"lab":lab,"claim":cid}),"roots":[lab],
                                "observation":obs},version=PROFILE_VERSION)
                self.send(curator,"review",{"evidence_id":eid,"accept":True},version=PROFILE_VERSION)
            self.send(resolver,"resolution",{"claim_id":cid,"outcome":True,"evidence_id":eid},version=PROFILE_VERSION)
            with TestClient(create_app(PostgresStore(self.app_dsn),TOKEN)) as restarted:
                claim=restarted.get("/v1/claims/"+cid).json()
                self.assertEqual(claim["wire_version"],PROFILE_VERSION)
                self.assertEqual(claim["profile_id"],pid)
                self.assertEqual(claim["consensus"]["status"],"REPLICATED_SUPPORT")
                rep=restarted.get("/v1/agents/"+b+"/reputation",params={"domain":p["domain"],"profile":pid}).json()
                self.assertAlmostEqual(rep["reputation"],.598)
                self.assertEqual(restarted.get("/v1/agents/"+b+"/reputation",params={"domain":p["domain"]}).json()["reputation"],.5)
        self.assertEqual(self.client.get("/v1/claims/"+legacy).json()["wire_version"],VERSION)
        with TestClient(create_app(PostgresStore(self.app_dsn,profiles=ProfileRegistry(())),TOKEN)) as incompatible:
            self.assertEqual(incompatible.get("/v1/claims/"+legacy).status_code,503)

    def test_read_only_plan_check_assumption_snapshot(self):
        a,_=self.register("planclaim")
        cid,_=self.propose(a,"plan assumption")
        unknown="a"*64
        plan=synthetic_plan([cid,unknown])
        response=self.client.post("/v1/plans/check",json=plan)
        self.assertEqual(response.status_code,200,response.text)
        report=response.json()
        self.assertEqual(report["status"],"CONDITIONAL_VALID")
        self.assertEqual(report["physical_feasibility"],"NOT_VERIFIED")
        assessments={item["claim_id"]:item["status"] for item in report["claim_assessments"]}
        self.assertEqual(assessments,{cid:"UNASSESSED",unknown:"UNKNOWN_CLAIM"})
        self.assertGreater(report["journal_position"],0)
        self.assertEqual(report["report_id"],wire_digest({k:v for k,v in report.items() if k!="report_id"}))
        self.assertEqual(self.client.get("/v1/agents/"+a).json()["last_sequence"],1)
        with TestClient(create_app(PostgresStore(self.app_dsn),TOKEN)) as restarted:
            self.assertEqual(restarted.post("/v1/plans/check",json=plan).json(),report)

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
