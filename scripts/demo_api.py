"""Run a synthetic, signed SCP workflow against a running local API."""
import argparse
import json
import os
import uuid
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scp.core import digest, make_event, VERSION, PROFILE_VERSION
from scp.profiles.examples import EXAMPLES, synthetic_claim, synthetic_observation
from scp.quantities import DEFAULT_UNITS, exact, render


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile",choices=sorted(EXAMPLES),help="use a typed scientific profile rather than legacy v0.1")
    args=parser.parse_args()
    envfile = Path(".env")
    settings = dict(line.split("=",1) for line in envfile.read_text().splitlines()
                    if line and not line.startswith("#") and "=" in line) if envfile.exists() else {}
    token = os.getenv("SCP_ADMIN_TOKEN") or settings.get("SCP_ADMIN_TOKEN")
    if not token:
        raise SystemExit("Set SCP_ADMIN_TOKEN or generate .env using scripts/init_env.py")
    base = os.getenv("SCP_API_URL", "http://127.0.0.1:"+settings.get("SCP_PORT","8000")).rstrip("/")
    if not base.startswith(("http://127.0.0.1:", "http://localhost:", "https://")):
        raise SystemExit("Use a loopback API or verified HTTPS endpoint")
    suffix = uuid.uuid4().hex[:12]
    claim=synthetic_claim(args.profile,suffix) if args.profile else {
        "domain":"measurement","predicate":"Synthetic demo benchmark",
        "context":{"case":suffix,"synthetic":True,"unit":"arbitrary","threshold":5}}
    version=PROFILE_VERSION if args.profile else VERSION

    def call(path, data=None, admin=False):
        headers = {"Content-Type":"application/json"} if data is not None else {}
        if admin:
            headers["Authorization"] = "Bearer " + token
        req = Request(base+path, data=json.dumps(data).encode() if data is not None else None, headers=headers)
        with urlopen(req, timeout=30) as response:
            return json.load(response)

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
        if args.profile:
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
