"""Check a fictional token-transfer workflow locally or through the SCP API."""
import argparse
import json
from urllib.request import Request,urlopen

from scp.plan_examples import synthetic_plan
from scp.plans import verify_plan


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api",help="Optional loopback or HTTPS SCP base URL")
    parser.add_argument("--claim-ref",action="append",default=[],help="Existing scientific claim ID")
    args=parser.parse_args()
    plan=synthetic_plan(args.claim_ref)
    if args.api:
        if not args.api.startswith(("http://127.0.0.1:","http://localhost:","https://")):
            raise SystemExit("Use a loopback or verified HTTPS API")
        request=Request(args.api.rstrip("/")+"/v1/plans/check",data=json.dumps(plan).encode("utf-8"),
                        headers={"Content-Type":"application/json"})
        with urlopen(request,timeout=30) as response:
            report=json.load(response)
    else:
        report=verify_plan(plan)
    assert report["status"]=="CONDITIONAL_VALID"
    assert report["physical_feasibility"]=="NOT_VERIFIED"
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
