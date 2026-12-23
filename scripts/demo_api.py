"""Run a synthetic, signed SCP workflow against a running local API."""
import argparse
import json
import uuid
from pathlib import Path
from urllib.request import Request
from urllib.parse import urlencode, quote

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.client_auth import read_settings, setting, validate_base, client_opener
from scp.core import digest, make_event, VERSION, PROFILE_VERSION
from scp.profiles.examples import EXAMPLES, synthetic_claim, synthetic_observation
from scp.quantities import DEFAULT_UNITS, exact, render
from scp.profiles.contracts import StructuredProfile
from scripts.profile_contract import fixture_objects


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile",help="use a versioned profile rather than legacy v0.1")
    parser.add_argument("--contract-fixture",type=Path,
                        help="synthetic fixture for a discovered structured profile")
    args=parser.parse_args()
    if args.contract_fixture and not args.profile:
        parser.error("--contract-fixture requires --profile")
    if args.profile and not args.contract_fixture and args.profile not in EXAMPLES:
        parser.error("a structured profile requires --contract-fixture")
    settings = read_settings()
    token = setting("SCP_ADMIN_TOKEN", settings)
    access = setting("SCP_ACCESS_TOKEN", settings)
    if not token:
        raise SystemExit("Set SCP_ADMIN_TOKEN or generate .env using scripts/init_env.py")
    try:
        base = validate_base(setting("SCP_API_URL", settings,
                                     "http://127.0.0.1:"+settings.get("SCP_PORT","8000")))
    except ValueError as exc:
        raise SystemExit(str(exc))
    opener = client_opener(settings)
    suffix = uuid.uuid4().hex[:12]
    version=PROFILE_VERSION if args.profile else VERSION

    def call(path, data=None, admin=False):
        headers = {"Content-Type":"application/json"} if data is not None else {}
        credential = token if admin else access
        if credential:
            headers["Authorization"] = "Bearer " + credential
        req = Request(base+path, data=json.dumps(data).encode() if data is not None else None, headers=headers)
        with opener.open(req, timeout=30) as response:
            return json.load(response)

    structured_observation = None
    if args.contract_fixture:
        descriptor = call("/v1/profiles/"+quote(args.profile,safe=""))
        if not descriptor.get("manifest"):
            raise SystemExit("Profile has no declarative manifest")
        contract = StructuredProfile(descriptor["manifest"])
        if (contract.profile_id != args.profile or
                contract.manifest_digest != descriptor.get("profile_digest")):
            raise SystemExit("Discovered profile identity mismatch")
        claim, structured_observation, outcome = fixture_objects(
            contract,json.loads(args.contract_fixture.read_text()),suffix="-"+suffix)
        if outcome != "support":
            raise SystemExit("This end-to-end synthetic demo fixture must support its claim")
    else:
        claim=synthetic_claim(args.profile,suffix) if args.profile else {
            "domain":"measurement","predicate":"Synthetic demo benchmark",
            "context":{"case":suffix,"synthetic":True,"unit":"arbitrary","threshold":5}}

    names = ["institution", "independent", "lab1", "lab2", "curator", "resolver"]
    keys = {name:Ed25519PrivateKey.generate() for name in names}
    signers = {name:"demo-"+name+"-"+suffix for name in names}
    roles = {"lab1":["evidence"],"lab2":["evidence"],"curator":["curator"],"resolver":["resolver"]}
    seq = dict.fromkeys(names, 0)
    for name in names:
        call("/v1/agents",{"signer":signers[name],"public_key":keys[name].public_key().public_bytes_raw().hex(),
             "control_group":signers[name],"roles":roles.get(name,[]),
             "prior_bps":{claim["domain"]:7000} if name=="institution" else {}},admin=True)

    def send(name, kind, payload):
        event = make_event(keys[name],signers[name],seq[name]+1,kind,payload,version=version)
        receipt = call("/v1/events",event)
        seq[name]+=1
        return receipt["result_id"]

    cid=send("institution","claim",claim)
    for name in ["institution","independent"]:
        send(name,"forecast",{"claim_id":cid,"p_bps":9000,"evidence_ids":[]})
    before=call("/v1/claims/"+cid)["consensus"]
    assert before["status"]=="PROVISIONAL"
    for lab in ["lab1","lab2"]:
        evidence={"claim_id":cid,"kind":"empirical","outcome":"support",
                  "artifact_sha256":digest({"simulated":signers[lab]}),"roots":["synthetic-"+signers[lab]]}
        if structured_observation is not None:
            evidence["observation"] = structured_observation
        elif args.profile:
            observation=synthetic_observation(claim["context"])
            if args.profile.endswith("@2") and observation["unit"] in ("g","V"):
                source=observation["unit"]
                target={"g":"mg","V":"mV"}[source]
                for field in ("value","lower","upper"):
                    observation[field]=render(DEFAULT_UNITS.convert_value(exact(observation[field]),source,target))
                observation["unit"]=target
            evidence["observation"]=observation
        eid=send(lab,"evidence",evidence)
        send("curator","review",{"evidence_id":eid,"accept":True})
    send("resolver","resolution",{"claim_id":cid,"outcome":True,"evidence_id":eid})
    after=call("/v1/claims/"+cid)["consensus"]
    assert after["status"]=="REPLICATED_SUPPORT"
    params={"domain":claim["domain"]}
    if args.profile: params["profile"]=args.profile
    rep=call("/v1/agents/"+signers["independent"]+"/reputation?"+urlencode(params))
    assert abs(rep["reputation"]-.598)<1e-9
    print(json.dumps({"claim_id":cid,"profile_id":args.profile,"synthetic":True,"before":before,"after":after,"reputation":rep},indent=2))


if __name__=="__main__":
    main()
