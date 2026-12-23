"""Conformance tests for data-only observation profiles; no domain kernel changes."""
import copy
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scp.core import Agent, Ledger, PROFILE_VERSION, make_event
from scp.profiles import default_profiles, ProfileRegistry
from scp.profiles.contracts import StructuredProfile, _compare, load_contract, load_contract_directory
from scp.quantities import Interval
from scp.wire import ProtocolError, digest
from scripts.profile_contract import fixture_objects

PACK = Path("examples/profile-packs/example.classification@1.json")
FIXTURE = Path("examples/profile-fixtures/classification.json")
QUALITY = Path("scp/profiles/manifests/generic.quality-gate@1.json")
QUALITY_FIXTURE = Path("examples/profile-fixtures/quality-gate.json")


def load_fixture(profile, path):
    return fixture_objects(profile, json.loads(path.read_text()))


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_contract(QUALITY)
        self.claim,self.observation,self.outcome = load_fixture(self.profile, QUALITY_FIXTURE)

    def test_manifest_identity_and_defensive_copy(self):
        definition = self.profile.manifest()
        rebuilt = StructuredProfile(dict(reversed(list(definition.items()))))
        self.assertEqual(rebuilt.manifest_digest,self.profile.manifest_digest)
        self.assertEqual(rebuilt.manifest_digest,digest(definition))
        definition["observations"]["measured_mass"]["unit"]="L"
        self.assertNotEqual(definition,self.profile.manifest())
        returned=self.profile.manifest()
        returned["description"]="changed"
        self.assertNotEqual(returned,self.profile.manifest())
        self.assertEqual(self.profile.classify(self.claim["context"],self.observation),"support")

    def test_static_schema_and_rule_rejections(self):
        for case in ("bad-unit","incompatible","unknown-field","wrong-kind","unknown-op",
                     "duplicate-enum","over-depth","missing-parameter","context-only","same-operand",
                     "unknown-format","registry","extra"):
            m=self.profile.manifest()
            if case=="bad-unit":
                m["observations"]["measured_mass"]["unit"]="unknown"
            elif case=="incompatible":
                m["observations"]["measured_mass"]["unit"]="s"
            elif case=="unknown-field":
                m["rule"]["args"][0]["right"]["field"]="no_such"
            elif case=="wrong-kind":
                m["rule"]["args"][0]["left"]["field"]="check_passed"
            elif case=="unknown-op":
                m["rule"]["args"][0]["op"]="execute"
            elif case=="duplicate-enum":
                m["observations"]["enum"]={"kind":"enum","choices":["A","A"]}
            elif case=="over-depth":
                for _ in range(13):
                    m["rule"]={"op":"not","arg":m["rule"]}
            elif case=="missing-parameter":
                del m["parameters"]["minimum_mass"]
            elif case=="context-only":
                m["rule"]={"op":"ge","left":{"scope":"parameter","field":"minimum_mass"},
                           "right":{"scope":"parameter","field":"maximum_duration"}}
            elif case=="same-operand":
                m["rule"]["args"][0]["right"]=copy.deepcopy(m["rule"]["args"][0]["left"])
            elif case=="unknown-format":
                m["format"]="scp-structured-profile-99"
            elif case=="registry":
                m["unit_registry"]="0"*64
            else:
                m["unsupported"]=True
            with self.subTest(case=case),self.assertRaises(ProtocolError):
                StructuredProfile(m)

    def test_exact_conversion_composite_rule_unknown_and_contradiction(self):
        self.assertEqual(self.outcome,"support")
        for patch,expected in [
            ({"measured_mass":{"lower":"4","upper":"6","unit":"g"}},"inconclusive"),
            ({"measured_mass":{"lower":"2","upper":"4","unit":"g"}},"oppose"),
            ({"check_passed":None},"inconclusive"),
            ({"measured_mass":None,"check_passed":False},"oppose"),
            ({"elapsed_time":{"lower":"1","upper":"1","unit":"min"}},"support"),
            ({"elapsed_time":{"lower":"60","upper":"61","unit":"s"}},"inconclusive"),
        ]:
            obs=copy.deepcopy(self.observation);obs["values"].update(patch)
            with self.subTest(patch=patch):
                self.assertEqual(self.profile.classify(self.claim["context"],obs),expected)
                self.profile.validate_evidence(self.claim["context"],"empirical",expected,obs)
                incorrect="oppose" if expected!="oppose" else "support"
                with self.assertRaises(ProtocolError):
                    self.profile.validate_evidence(self.claim["context"],"empirical",incorrect,obs)

    def test_observation_binding_and_strict_types(self):
        for key,value in (("subject_ref","other"),("method_ref","other"),("context_sha256","0"*64)):
            obs={**self.observation,key:value}
            with self.assertRaises(ProtocolError):
                self.profile.classify(self.claim["context"],obs)
        for patch in ({"check_passed":1},{"check_passed":"true"},
                      {"measured_mass":{"lower":"6","upper":"5","unit":"g"}},
                      {"measured_mass":{"lower":"5","upper":"6","unit":"L"}},
                      {"elapsed_time":{"lower":0,"upper":"1","unit":"s"}},
                      {"unrecognized":True}):
            obs=copy.deepcopy(self.observation);obs["values"].update(patch)
            with self.assertRaises(ProtocolError):self.profile.classify(self.claim["context"],obs)
        context=copy.deepcopy(self.claim["context"])
        context["parameters"]["required_check"]=None
        with self.assertRaises(ProtocolError): self.profile.validate_claim(context)
        with self.assertRaises(ProtocolError):
            self.profile.validate_evidence(self.claim["context"],"empirical","support",None)

    def test_categorical_external_pack_and_boolean_logic(self):
        profile=load_contract(PACK)
        claim,obs,outcome=load_fixture(profile,FIXTURE)
        self.assertEqual(outcome,"support")
        obs["values"]["reported"]="C"
        self.assertEqual(profile.classify(claim["context"],obs),"oppose")
        obs["values"]["reported"]=None
        self.assertEqual(profile.classify(claim["context"],obs),"inconclusive")
        obs["values"]["used_method"]="different"
        self.assertEqual(profile.classify(claim["context"],obs),"oppose")
        m=profile.manifest()
        m["profile_id"]="example.classification@2"
        m["rule"]={"op":"any","args":[m["rule"]["args"][0],{"op":"not","arg":m["rule"]["args"][1]}]}
        new=StructuredProfile(m)
        claim,obs,_=load_fixture(new,FIXTURE)
        obs["values"]["reported"]=None
        obs["values"]["used_method"]="different"
        self.assertEqual(new.classify(claim["context"],obs),"support")

    def test_interval_comparisons_exhaustive_small_model(self):
        import operator
        ops={"eq":operator.eq,"ne":operator.ne,"lt":operator.lt,"le":operator.le,
             "gt":operator.gt,"ge":operator.ge}
        intervals=[(a,b) for a in range(-2,3) for b in range(a,3)]
        for op,a,b in product(ops,intervals,intervals):
            values={ops[op](x,y) for x in range(a[0],a[1]+1) for y in range(b[0],b[1]+1)}
            expected=values.pop() if len(values)==1 else None
            left,right=(Interval(Fraction(x[0]),Fraction(x[1])) for x in (a,b))
            self.assertIs(_compare(op,left,right),expected,(op,a,b))

    def test_bounded_local_pack_loader(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"contract.json"
            p.write_text(PACK.read_text())
            registry=default_profiles(tmp)
            descriptor=registry.describe_profile("example.classification@1")
            self.assertEqual(descriptor["profile_digest"],digest(descriptor["manifest"]))
            for contents in ('{"format":"bad","format":"other"}','{"description":0.1}',
                             '{"description":NaN}','['*2000+']'*2000,' '*65537):
                p.write_text(contents)
                with self.assertRaises(ProtocolError):load_contract_directory(tmp)
            p.write_text(PACK.read_text())
            (Path(tmp)/"duplicate.json").write_text(PACK.read_text())
            with self.assertRaises(ProtocolError):default_profiles(tmp)
        with self.assertRaises(ProtocolError):default_profiles("/nonexistent/scp-test")
        self.assertIsNone(default_profiles().describe_profile("biology.measurement@2")["manifest"])

    def test_external_signed_ledger_and_historical_manifest_binding(self):
        profile=load_contract(PACK)
        registry=default_profiles("examples/profile-packs")
        keys={n:Ed25519PrivateKey.generate() for n in ("author","forecaster","lab1","lab2","curator","resolver")}
        actors={n:Agent(k.public_key(),n,frozenset({"evidence"} if n.startswith("lab") else
            {"curator"} if n=="curator" else {"resolver"} if n=="resolver" else ())) for n,k in keys.items()}
        ledger=Ledger(actors,registry)
        def send(signer,kind,payload):
            e=make_event(keys[signer],signer,ledger.seq.get(signer,0)+1,kind,payload,version=PROFILE_VERSION)
            return ledger.append(e)
        claim,obs,outcome=load_fixture(profile,FIXTURE)
        cid=send("author","claim",claim)
        for signer in ("author","forecaster"):
            send(signer,"forecast",{"claim_id":cid,"p_bps":9000,"evidence_ids":[]})
        for signer in ("lab1","lab2"):
            evidence={"claim_id":cid,"kind":"empirical","outcome":outcome,
                      "artifact_sha256":digest(signer),"roots":[signer],"observation":obs}
            with self.assertRaises(ProtocolError):send(signer,"evidence",{**evidence,"outcome":"oppose"})
            self.assertEqual(ledger.seq.get(signer,0),0)
            eid=send(signer,"evidence",evidence)
            send("curator","review",{"evidence_id":eid,"accept":True})
        send("resolver","resolution",{"claim_id":cid,"outcome":True,"evidence_id":eid})
        self.assertEqual(ledger.consensus(cid)["status"],"REPLICATED_SUPPORT")
        history=list(ledger.events.values())
        replay=Ledger(actors,default_profiles("examples/profile-packs"))
        for event in history:replay.append(event)
        self.assertEqual(replay.consensus(cid),ledger.consensus(cid))
        self.assertAlmostEqual(replay.reputation("forecaster","demonstration",profile.profile_id),.598)
        changed=profile.manifest();changed["description"]="Revised contract"
        changed_profile=StructuredProfile(changed)
        for alternate in (default_profiles(),default_profiles().extended(changed_profile)):
            with self.assertRaises(ProtocolError):Ledger(actors,alternate).append(history[0])
        changed["profile_id"]="example.classification@2"
        retained=Ledger(actors,registry.extended(StructuredProfile(changed)))
        for event in history:retained.append(event)
        self.assertEqual(retained.consensus(cid),ledger.consensus(cid))
