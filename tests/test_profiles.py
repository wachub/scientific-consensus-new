import copy
import json
import unittest
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scp.core import Agent, Ledger, ProtocolError, VERSION, PROFILE_VERSION, make_event, digest
from scp.profiles import default_profiles
from scp.profiles.examples import EXAMPLES, synthetic_claim, synthetic_observation
from scp.profiles.measurement import classify, number
from scp.wire import require


@dataclass(frozen=True)
class QualitativeProfile:
    profile_id: str = "geology.category@1"
    domain: str = "geology"
    description: str = "Synthetic categorical test profile"

    def validate_claim(self, context):
        require(set(context)=={"profile","expected_category"}, "invalid category context")
        require(context["expected_category"] in ("A","B"), "unknown category")

    def validate_evidence(self, context, kind, outcome, observation):
        require(type(observation) is dict and set(observation)=={"category"},"expected a category")
        require(observation["category"] in ("A","B","unknown"),"unknown category")
        expected="inconclusive" if observation["category"]=="unknown" else (
            "support" if observation["category"]==context["expected_category"] else "oppose")
        require(outcome==expected,"category outcome mismatch")


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.keys={n:Ed25519PrivateKey.generate() for n in ("A","B","L1","L2","L3","C","R")}
        self.registry={n:Agent(k.public_key(),n,frozenset({"evidence"} if n.startswith("L") else
                       {"curator"} if n=="C" else {"resolver"} if n=="R" else ()))
                       for n,k in self.keys.items()}
        self.ledger=Ledger(self.registry)

    def send(self, signer, kind, payload, version=PROFILE_VERSION):
        return self.ledger.append(make_event(self.keys[signer],signer,self.ledger.seq.get(signer,0)+1,
                                             kind,payload,version=version))

    def claim(self, profile_id="chemistry.measurement@1", case="test"):
        p=synthetic_claim(profile_id,case)
        return self.send("A","claim",p),p

    def vote(self, cid, signer, version=PROFILE_VERSION):
        return self.send(signer,"forecast",{"claim_id":cid,"p_bps":9000,"evidence_ids":[]},version)

    def evidence_payload(self,cid,context,lab="L1",outcome="support",**observation):
        return {"claim_id":cid,"kind":"empirical","outcome":outcome,
                "artifact_sha256":digest({"lab":lab,"claim":cid}),"roots":["root-"+lab],
                "observation":{**synthetic_observation(context),**observation}}

    def evidence(self,cid,context,lab,outcome="support",**observation):
        e=self.send(lab,"evidence",self.evidence_payload(cid,context,lab,outcome,**observation))
        self.send("C","review",{"evidence_id":e,"accept":True})
        return e

    def test_all_builtin_profiles_share_consensus_engine(self):
        for pid in EXAMPLES:
            with self.subTest(profile=pid):
                cid,p=self.claim(pid,pid)
                self.vote(cid,"A");self.vote(cid,"B")
                self.evidence(cid,p["context"],"L1")
                self.evidence(cid,p["context"],"L2")
                self.assertEqual(self.ledger.consensus(cid)["status"],"REPLICATED_SUPPORT")
                self.assertEqual(self.ledger.claim_profiles[cid],pid)
        replay=Ledger(self.registry)
        for event in self.ledger.events.values(): replay.append(event)
        for cid in self.ledger.claims:
            self.assertEqual(replay.consensus(cid),self.ledger.consensus(cid))

    def test_unknown_profile_mismatched_domain_and_required_metadata(self):
        p=synthetic_claim("chemistry.measurement@1","test")
        for edit in ("unknown","missing","domain","subject","metadata"):
            v=copy.deepcopy(p)
            if edit=="unknown": v["context"]["profile"]="chemistry.unknown@1"
            elif edit=="missing": del v["context"]["profile"]
            elif edit=="domain": v["domain"]="biology"
            elif edit=="subject": v["context"]["subject"]["kind"]="specimen"
            else: del v["context"]["discipline"]["batch_ref"]
            with self.subTest(edit=edit),self.assertRaises(ProtocolError): self.send("A","claim",v)
        self.assertEqual(self.ledger.seq.get("A",0),0)
        self.send("A","claim",p)

    def test_context_and_measurement_errors_do_not_consume_sequence(self):
        cid,p=self.claim()
        context=p["context"]
        valid=self.evidence_payload(cid,context)
        for key,value in (("unit","kg"),("method_id","different"),("subject_id","other"),
                          ("observable_id","other"),("context_sha256","0"*64),("value","9"),
                          ("lower","8"),("upper","not-numeric"),("value",True),("value",6)):
            broken=copy.deepcopy(valid);broken["observation"][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ProtocolError):self.send("L1","evidence",broken)
        for outcome in ("oppose","inconclusive"):
            with self.assertRaises(ProtocolError):self.send("L1","evidence",{**valid,"outcome":outcome})
        with self.assertRaises(ProtocolError):self.send("L1","evidence",{**valid,"observation":None})
        self.assertEqual(self.ledger.seq.get("L1",0),0)
        self.send("L1","evidence",valid)

    def test_threshold_boundaries(self):
        x=number("5")
        for op,low,high,expected in (
            ("ge","5","6","support"),("gt","5","6","inconclusive"),("gt","4","5","oppose"),
            ("ge","4","4.999999999999999999","oppose"),("le","4","5","support"),
            ("lt","4","5","inconclusive"),("lt","5","6","oppose"),("ge","4","5","inconclusive")):
            self.assertEqual(classify(op,x,number(low),number(high)),expected)
        for invalid in ("1e3","Infinity","NaN","+1","01","",1,True):
            with self.assertRaises(ProtocolError):number(invalid)

    def test_inconclusive_evidence_is_preserved_but_not_a_vote_or_resolution(self):
        cid,p=self.claim()
        self.vote(cid,"A");self.vote(cid,"B")
        e=self.evidence(cid,p["context"],"L1","inconclusive",value="5",lower="4",upper="6")
        result=self.ledger.consensus(cid)
        self.assertEqual(result["status"],"PROVISIONAL")
        self.assertEqual(result["inconclusive_empirical_groups"],1)
        self.assertEqual(result["opposing_empirical_groups"],0)
        with self.assertRaises(ProtocolError):
            self.send("R","resolution",{"claim_id":cid,"outcome":False,"evidence_id":e})
        positive=self.evidence(cid,p["context"],"L2")
        self.send("R","resolution",{"claim_id":cid,"outcome":True,"evidence_id":positive})
        self.assertAlmostEqual(self.ledger.reputation("B","chemistry","chemistry.measurement@1"),.598)
        self.assertEqual(self.ledger.reputation("B","chemistry"),.5)

    def test_legacy_compatibility_and_no_version_downgrade(self):
        p=synthetic_claim("chemistry.measurement@1","same-payload")
        old=self.send("A","claim",p,VERSION)
        new=self.send("A","claim",p)
        self.assertEqual(old,digest(p))
        self.assertNotEqual(old,new)
        with self.assertRaises(ProtocolError):self.vote(new,"B",VERSION)
        with self.assertRaises(ProtocolError):self.vote(old,"B",PROFILE_VERSION)
        untyped={"claim_id":new,"kind":"empirical","outcome":"support","artifact_sha256":digest("legacy"),"roots":["old"]}
        with self.assertRaises(ProtocolError):self.send("L1","evidence",untyped,VERSION)
        e=self.send("L1","evidence",self.evidence_payload(new,p["context"]))
        with self.assertRaises(ProtocolError):self.send("C","review",{"evidence_id":e,"accept":True},VERSION)
        self.send("C","review",{"evidence_id":e,"accept":True})
        with self.assertRaises(ProtocolError):self.send("R","resolution",{"claim_id":new,"outcome":True,"evidence_id":e},VERSION)

    def test_profile_reputation_does_not_inherit_legacy_credit(self):
        cid=self.send("A","claim",{"domain":"chemistry","predicate":"synthetic","context":{}},VERSION)
        self.vote(cid,"B",VERSION)
        e=self.send("L1","evidence",{"claim_id":cid,"kind":"empirical","outcome":"support","artifact_sha256":digest("x"),"roots":["x"]},VERSION)
        self.send("C","review",{"evidence_id":e,"accept":True},VERSION)
        self.send("R","resolution",{"claim_id":cid,"outcome":True,"evidence_id":e},VERSION)
        self.assertAlmostEqual(self.ledger.reputation("B","chemistry"),.598)
        self.assertEqual(self.ledger.reputation("B","chemistry","chemistry.measurement@1"),.5)

    def test_convertible_unit_profile_bound_and_versioned(self):
        cid,p=self.claim("chemistry.measurement@2")
        context=p["context"]
        good=self.evidence_payload(cid,context,unit="mg",value="6000",lower="5000",upper="7000")
        for patch in ({"unit":"L"},{"lower":"4999"},{"value":"7001"}):
            bad=copy.deepcopy(good);bad["observation"].update(patch)
            with self.assertRaises(ProtocolError):self.send("L1","evidence",bad)
        self.assertEqual(self.ledger.seq.get("L1",0),0)
        self.send("L1","evidence",good)
        malformed=synthetic_claim("chemistry.measurement@2","wrong-registry")
        malformed["context"]["unit_registry"]="0"*64
        with self.assertRaises(ProtocolError):self.send("A","claim",malformed)
        old,oldp=self.claim("chemistry.measurement@1")
        olde=self.evidence_payload(old,oldp["context"],"L2",unit="mg",value="6000",lower="5000",upper="7000")
        with self.assertRaises(ProtocolError):self.send("L2","evidence",olde)

    def test_custom_nonmeasurement_profile_requires_no_ledger_modification(self):
        custom=QualitativeProfile()
        registry=default_profiles().extended(custom)
        self.ledger=Ledger(self.registry,registry)
        cid=self.send("A","claim",{"domain":"geology","predicate":"synthetic category",
                                  "context":{"profile":custom.profile_id,"expected_category":"A"}})
        self.vote(cid,"A");self.vote(cid,"B")
        for lab in ("L1","L2"):
            eid=self.send(lab,"evidence",{"claim_id":cid,"kind":"empirical","outcome":"support",
                         "artifact_sha256":digest(lab),"roots":[lab],"observation":{"category":"A"}})
            self.send("C","review",{"evidence_id":eid,"accept":True})
        self.assertEqual(self.ledger.consensus(cid)["status"],"REPLICATED_SUPPORT")
        with self.assertRaises(ProtocolError):default_profiles().resolve(custom.profile_id,"geology")
        with self.assertRaises(ProtocolError):registry.extended(custom)
        with self.assertRaises(ProtocolError):Ledger(self.registry).append(next(iter(self.ledger.events.values())))
        replay=Ledger(self.registry,registry)
        for event in self.ledger.events.values():replay.append(event)
        self.assertEqual(replay.consensus(cid),self.ledger.consensus(cid))

if __name__=="__main__":
    unittest.main()
