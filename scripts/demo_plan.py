"""Check a fictional token-transfer workflow locally or through the SCP API."""
import argparse
import json
from urllib.request import Request

from scripts.client_auth import read_settings, setting, validate_base, client_opener

from scp.plan_examples import synthetic_plan
from scp.plans import verify_plan


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api",help="Optional loopback or HTTPS SCP base URL")
    parser.add_argument("--claim-ref",action="append",default=[],help="Existing scientific claim ID")
    args=parser.parse_args()
    plan=synthetic_plan(args.claim_ref)
    if args.api:
        try:
            base = validate_base(args.api)
        except ValueError as exc:
            raise SystemExit(str(exc))
        settings = read_settings()
        headers = {"Content-Type":"application/json"}
        access = setting("SCP_ACCESS_TOKEN", settings)
        if access:
            headers["Authorization"] = "Bearer " + access
        request=Request(base+"/v1/plans/check",data=json.dumps(plan).encode("utf-8"),
                        headers=headers)
        with client_opener(settings).open(request,timeout=30) as response:
            report=json.load(response)
    else:
        report=verify_plan(plan)
    assert report["status"]=="CONDITIONAL_VALID"
    assert report["physical_feasibility"]=="NOT_VERIFIED"
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
