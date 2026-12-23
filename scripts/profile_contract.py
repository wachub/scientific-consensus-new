"""Validate a local profile manifest and optionally a synthetic example fixture."""
import argparse
import json
from pathlib import Path
import sys

from scp.profiles.contracts import load_contract
from scp.profiles.base import fields
from scp.wire import digest, require, ProtocolError


def fixture_objects(profile, fixture, *, suffix=""):
    fields(fixture, "subject_ref method_ref parameters values")
    # Demo-only subject namespace; never attribute invented data to a real lab.
    require(type(fixture["subject_ref"]) is str, "invalid fixture subject")
    context = {"profile":profile.profile_id,"profile_digest":profile.manifest_digest,
               "subject_ref":"synthetic:"+fixture["subject_ref"]+suffix,
               "method_ref":fixture["method_ref"],"parameters":fixture["parameters"]}
    observation = {"context_sha256":digest(context),"subject_ref":context["subject_ref"],
                   "method_ref":context["method_ref"],"values":fixture["values"]}
    outcome = profile.classify(context, observation)
    claim = {"domain":profile.domain,"predicate":"Synthetic structured observation meets declared rule",
             "context":context}
    return claim, observation, outcome


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("--fixture",type=Path)
    args=parser.parse_args()
    try:
        profile=load_contract(args.manifest)
        result={"profile_id":profile.profile_id,"domain":profile.domain,
                "profile_digest":profile.manifest_digest,"format":profile.manifest()["format"]}
        if args.fixture:
            claim,obs,outcome=fixture_objects(profile,json.loads(args.fixture.read_text()))
            result.update({"synthetic":True,"claim":claim,"observation":obs,"outcome":outcome})
        print(json.dumps(result,indent=2))
    except (OSError,ProtocolError,ValueError,UnicodeError) as exc:
        print(f"Invalid contract or fixture: {exc}",file=sys.stderr)
        raise SystemExit(1)


if __name__=="__main__":
    main()
