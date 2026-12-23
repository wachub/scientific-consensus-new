"""HTTP transport tests with a tiny contract stub; not database tests."""
import unittest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from scp.api import create_app
from scp.core import ProtocolError
from scp.profiles import default_profiles
from scp.plans import verify_plan
from scp.plan_examples import synthetic_plan, quantity
from scp.quantities import DEFAULT_UNITS
from scp.store import Conflict, Capacity, Missing, StorageIntegrityError

TOKEN = "test-only-" + "a"*40


class ContractStub:
    def __init__(self):
        self.payloads = []
        self.error = None
        self.profiles = default_profiles()

    def ready(self):
        if self.error:
            raise self.error

    def enroll(self, payload):
        self.payloads.append(payload)
        if self.error:
            raise self.error
        return True

    def submit(self, event):
        if self.error:
            raise self.error
        self.payloads.append(event)
        return {"created": len(self.payloads) == 1, "event_id": "e", "result_id": "r", "position": 1}

    def check_plan(self, payload):
        return verify_plan(payload)

    def claim(self, _):
        raise Missing("unknown claim")

    def events(self, after, limit):
        return {"events": [{"position": 1, "received_at": datetime(2026,1,1,tzinfo=timezone.utc)}],
                "next_after": after+1, "has_more": False}


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.store = ContractStub()
        self.client = TestClient(create_app(self.store, TOKEN))

    def tearDown(self):
        self.client.close()

    def test_admin_auth_and_json_passthrough(self):
        p = {"signer":"new"}
        self.assertEqual(self.client.post("/v1/agents",json=p).status_code,401)
        self.assertEqual(self.client.post("/v1/agents",json=p,headers={"Authorization":"Bearer wrong"}).status_code,401)
        self.assertEqual(self.store.payloads, [])
        self.assertEqual(self.client.post("/v1/agents",json=p,headers={"Authorization":"Bearer "+TOKEN}).status_code,201)
        self.assertEqual(self.store.payloads, [p])

    def test_submit_and_retry_status(self):
        p = {"seq":1,"payload":{"integer":12,"flag":True,"empty":None}}
        self.assertEqual(self.client.post("/v1/events",json=p).status_code,201)
        self.assertEqual(self.client.post("/v1/events",json=p).status_code,200)
        self.assertEqual(self.store.payloads,[p,p])

    def test_strict_wire_json(self):
        for body in ['{"a":1,"a":2}', '{"a":1.2}', '{"a":NaN}', '{"a":9223372036854775808}',
                     '{"a":"\\ud800"}', '[]', '{', '{"x":'+'['*34+'0'+']'*34+'}']:
            with self.subTest(body=body):
                self.assertEqual(self.client.post("/v1/events",content=body,headers={"Content-Type":"application/json"}).status_code,400)
        self.assertEqual(self.client.post("/v1/events",content=b"x"*65537,headers={"Content-Type":"application/json"}).status_code,413)
        self.assertEqual(self.client.post("/v1/events",content="{}",headers={"Content-Type":"text/plain"}).status_code,415)
        self.assertEqual(self.store.payloads,[])

    def test_failure_mapping(self):
        for error, code in [(ProtocolError("bad"),422),(Conflict("conflict"),409),(Capacity("full"),507),
                            (StorageIntegrityError("private detail"),503)]:
            self.store.error=error
            response=self.client.post("/v1/events",json={})
            self.assertEqual(response.status_code,code)
            if code == 503:
                self.assertNotIn("private detail",response.text)
        self.assertEqual(self.client.get("/v1/claims/unknown").status_code,404)
        self.assertEqual(self.client.get("/health/live").status_code,200)
        self.assertEqual(self.client.get("/health/ready").status_code,503)

    def test_profile_discovery(self):
        response=self.client.get("/v1/profiles")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()["wire_version"],"scp-0.2")
        self.assertEqual({p["domain"] for p in response.json()["profiles"]},
                         {"measurement","chemistry","biology","experimental_physics"})

    def test_profile_manifest_discovery(self):
        from scp.wire import digest
        descriptor=self.client.get("/v1/profiles/generic.quality-gate@1").json()
        self.assertEqual(descriptor["profile_digest"],digest(descriptor["manifest"]))
        self.assertEqual(descriptor["format"],"scp-structured-profile-1")
        self.assertIsNone(self.client.get("/v1/profiles/biology.measurement@2").json()["manifest"])
        self.assertEqual(self.client.get("/v1/profiles/not-found@1").status_code,404)

    def test_foundation_endpoints(self):
        units=self.client.get("/v1/units").json()
        self.assertEqual(units["registry_id"],DEFAULT_UNITS.registry_id)
        self.assertGreater(len(units["units"]),20)
        plan=synthetic_plan()
        valid=self.client.post("/v1/plans/check",json=plan)
        self.assertEqual(valid.status_code,200,valid.text)
        self.assertEqual(valid.json()["status"],"CONDITIONAL_VALID")
        plan["steps"][1]["requires"]["stock"]=quantity("100")
        invalid=self.client.post("/v1/plans/check",json=plan)
        self.assertEqual(invalid.status_code,422,invalid.text)
        self.assertEqual(invalid.json()["code"],"PRECONDITION_UNPROVED")
        self.assertEqual(invalid.json()["step"],"allocate")
        schema=self.client.get("/openapi.json").json()
        self.assertIn("requestBody",schema["paths"]["/v1/plans/check"]["post"])

    def test_health_pagination_docs(self):
        self.assertEqual(self.client.get("/health/ready").json(),{"status":"ready","schema_version":1})
        self.assertEqual(self.client.get("/v1/events",params={"limit":1001}).status_code,422)
        self.assertEqual(self.client.get("/v1/events",params={"after":-1}).status_code,422)
        self.assertEqual(self.client.get("/v1/events",params={"after":5,"limit":3}).json()["next_after"],6)
        schema=self.client.get("/openapi.json").json()
        self.assertIn("requestBody",schema["paths"]["/v1/events"]["post"])
        self.assertIn("security",schema["paths"]["/v1/agents"]["post"])


ACCESS = "member-only-" + "b"*40


class AccessControlTests(unittest.TestCase):
    def setUp(self):
        self.store = ContractStub()
        self.client = TestClient(create_app(self.store, TOKEN, ACCESS))
        self.member = {"Authorization": "Bearer "+ACCESS}
        self.admin = {"Authorization": "Bearer "+TOKEN}

    def tearDown(self):
        self.client.close()

    def test_all_scientific_routes_and_schema_require_credentials(self):
        for method, path in [
            ("GET","/v1/profiles"), ("GET","/v1/profiles/generic.quality-gate@1"), ("GET","/v1/units"), ("GET","/v1/events"),
            ("GET","/v1/routes"), ("GET","/v1/claims/known"), ("GET","/v1/agents/known"),
            ("GET","/v1/agents/known/reputation?domain=measurement"),
            ("POST","/v1/events"), ("POST","/v1/plans/check"),
            ("POST","/v1/agents"), ("GET","/openapi.json"),
        ]:
            with self.subTest(path=path):
                response = self.client.request(method, path)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.store.payloads, [])

    def test_member_and_admin_permissions(self):
        self.assertEqual(self.client.get("/v1/profiles",headers=self.member).status_code,200)
        self.assertEqual(self.client.get("/v1/profiles",headers=self.admin).status_code,200)
        self.assertEqual(self.client.post("/v1/events",json={},headers=self.member).status_code,201)
        self.assertEqual(self.client.post("/v1/plans/check",json=synthetic_plan(),headers=self.member).status_code,200)
        self.assertEqual(self.client.post("/v1/agents",json={"signer":"new"},headers=self.member).status_code,403)
        self.assertEqual(self.client.post("/v1/agents",json={"signer":"new"},headers=self.admin).status_code,201)
        self.assertEqual(self.store.payloads,[{}, {"signer":"new"}])

    def test_malformed_or_duplicate_credentials_and_spoofed_headers(self):
        for headers in [
            {"Authorization":"Basic "+ACCESS},
            {"Authorization":"Bearer wrong"},
            {"X-Forwarded-For":"127.0.0.1","X-Forwarded-Proto":"https"},
            [("Authorization","Bearer "+ACCESS),("Authorization","Bearer "+TOKEN)],
            {"Authorization":"Bearer "+ACCESS+", Bearer "+TOKEN},
        ]:
            with self.subTest(headers=type(headers).__name__):
                self.assertEqual(self.client.post("/v1/events", json={},headers=headers).status_code,401)
        self.assertEqual(self.store.payloads, [])

    def test_health_docs_and_no_plain_http_redirects(self):
        self.assertEqual(self.client.get("/health/live").status_code,200)
        self.assertEqual(self.client.get("/health/ready").status_code,200)
        self.assertEqual(self.client.get("/openapi.json",headers=self.member).status_code,200)
        self.assertEqual(self.client.get("/docs",headers=self.member).status_code,404)
        result=self.client.get("/v1/profiles/",headers=self.member,follow_redirects=False)
        self.assertEqual(result.status_code,404)
        self.assertEqual(result.headers["Cache-Control"],"no-store")

    def test_configuration_fails_closed(self):
        for bad in ("","short",TOKEN,"a"*32+" ","é"*40):
            with self.subTest(case=len(bad)):
                with self.assertRaises(RuntimeError):
                    create_app(self.store,TOKEN,bad)


if __name__ == "__main__":
    unittest.main()
