"""Run a synthetic, signed SCP workflow against a running local API."""
import json
import os
import uuid
from pathlib import Path
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scp.core import digest, make_event


def main():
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
             "prior_bps":{"measurement":7000} if name=="institution" else {}},admin=True)

    def send(name, kind, payload):
        event = make_event(keys[name],signers[name],seq[name]+1,kind,payload)
        receipt = call("/v1/events",event)
        seq[name]+=1
        return receipt["result_id"]

    cid=send("institution","claim",{"domain":"measurement","predicate":"Synthetic demo benchmark",
                                    "context":{"case":suffix,"synthetic":True,"unit":"arbitrary","threshold":5}})
    for name in ["institution","independent"]:
        send(name,"forecast",{"claim_id":cid,"p_bps":9000,"evidence_ids":[]})
    before=call("/v1/claims/"+cid)["consensus"]
    assert before["status"]=="PROVISIONAL"
    for lab in ["lab1","lab2"]:
        eid=send(lab,"evidence",{"claim_id":cid,"kind":"empirical","outcome":"support",
                                "artifact_sha256":digest({"simulated":signers[lab]}),"roots":["synthetic-"+signers[lab]]})
        send("curator","review",{"evidence_id":eid,"accept":True})
    send("resolver","resolution",{"claim_id":cid,"outcome":True,"evidence_id":eid})
    after=call("/v1/claims/"+cid)["consensus"]
    assert after["status"]=="REPLICATED_SUPPORT"
    rep=call("/v1/agents/"+signers["independent"]+"/reputation?domain=measurement")
    assert abs(rep["reputation"]-.598)<1e-9
    print(json.dumps({"claim_id":cid,"synthetic":True,"before":before,"after":after,"reputation":rep},indent=2))


if __name__=="__main__":
    main()
