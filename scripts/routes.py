"""Publish, inspect and vote on synthesis routes using a local signing key."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scp.graph import identifier
from scp.profiles.synthesis import OUTCOMES, PROFILE, route_claim
from scp.wire import HEX64, PROFILE_VERSION, digest, event_id, make_event, parse_object, require
from scripts.client_auth import api_client


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("keygen", help="save a private key and print public enrollment data")
    gen.add_argument("signer")
    gen.add_argument("key", type=Path)
    enroll = commands.add_parser("enroll", help="administrator only")
    enroll.add_argument("public", type=Path)
    enroll.add_argument("--group", required=True)
    enroll.add_argument("--prior-bps", type=int, default=5000)
    enroll.add_argument("--role", action="append", choices=["evidence", "curator", "resolver"], default=[])
    listing = commands.add_parser("list")
    listing.add_argument("--target")
    listing.add_argument("--specification")
    listing.add_argument("--offset", type=int, default=0)
    commands.add_parser("weight").add_argument("signer")
    commands.add_parser("show").add_argument("claim_id")
    for name in ("publish", "vote", "report", "review", "resolve"):
        cmd = commands.add_parser(name)
        cmd.add_argument("key", type=Path)
        if name == "publish":
            cmd.add_argument("route", type=Path)
        if name in ("vote", "report", "resolve"):
            cmd.add_argument("claim_id")
        if name in ("review", "resolve"):
            cmd.add_argument("evidence_id")
        if name == "vote":
            cmd.add_argument("vote", choices=["yes", "no"])
        if name == "report":
            cmd.add_argument("artifact", type=Path)
            cmd.add_argument("lineage_root")
            cmd.add_argument("result", choices=tuple(OUTCOMES))
        if name == "review":
            cmd.add_argument("decision", choices=["accept", "reject"])
        if name == "resolve":
            cmd.add_argument("result", choices=["met", "missed"])
    return parser.parse_args(argv)


def read_route(call, cid):
    require(HEX64.fullmatch(cid), "invalid claim ID")
    claim = call("/v1/claims/" + cid)
    require(type(claim) is dict and claim.get("claim_id") == cid and
            claim.get("wire_version") == PROFILE_VERSION and
            claim.get("profile_id") == PROFILE.profile_id, "unexpected route identity")
    expected = route_claim(claim.get("context"))
    require(all(claim.get(k) == v for k, v in expected.items()) and
            digest({"version": PROFILE_VERSION, "claim": expected}) == cid,
            "route does not match the requested claim")
    return claim


def submit(call, path, kind, payload):
    private = parse_object(path.read_bytes())
    require(set(private) == {"signer", "private_key"}, "expected a private signing key")
    signer = identifier(private["signer"])
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private["private_key"]))
    agent = call("/v1/agents/" + signer)
    require(agent["signer"] == signer and agent["public_key"] == key.public_key().public_bytes_raw().hex(),
            "signer or signing key mismatch")
    seq = agent["last_sequence"]
    require(type(seq) is int and 0 <= seq < 2**63 - 1, "invalid signer sequence")
    event = make_event(key, signer, seq + 1, kind, payload, version=PROFILE_VERSION)
    receipt = call("/v1/events", event)
    eid = event_id(event)
    result = digest({"version": PROFILE_VERSION, "claim": payload}) if kind == "claim" else eid
    require(type(receipt) is dict and receipt.get("event_id") == eid and receipt.get("result_id") == result,
            "unconfirmed submission, check the journal before retrying")
    return receipt


def run(args, call=None):
    op = args.command
    if op == "keygen":
        signer = identifier(args.signer)
        require(args.key.suffix == ".key", "use a .key file outside the repository")
        key = Ed25519PrivateKey.generate()
        with os.fdopen(os.open(args.key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump({"signer": signer, "private_key": key.private_bytes_raw().hex()}, f)
        return {"signer": signer, "public_key": key.public_key().public_bytes_raw().hex()}

    call = call or api_client()
    if op == "enroll":
        public = parse_object(args.public.read_bytes())
        require(set(public) == {"signer", "public_key"}, "expected public enrollment file")
        return call("/v1/agents", {**public, "control_group": args.group, "roles": args.role,
                                   "prior_bps": {PROFILE.domain: args.prior_bps}}, admin=True)
    if op == "list":
        params = {k: v for k, v in vars(args).items() if k != "command" and v is not None}
        return call("/v1/routes?" + urlencode(params))
    if op == "weight":
        return call("/v1/agents/" + identifier(args.signer) + "/reputation?" +
                    urlencode({"domain": PROFILE.domain, "profile": PROFILE.profile_id}))
    if hasattr(args, "evidence_id"):
        require(HEX64.fullmatch(args.evidence_id), "invalid evidence ID")
    if hasattr(args, "claim_id"):
        claim = read_route(call, args.claim_id)
        if op == "show":
            return claim

    if op == "publish":
        kind, payload = "claim", route_claim(parse_object(args.route.read_bytes()))
    elif op == "vote":
        kind, payload = "forecast", {"claim_id": args.claim_id, "evidence_ids": [],
                                     "p_bps": 10000 if args.vote == "yes" else 0}
    elif op == "report":
        with args.artifact.open("rb") as f:
            artifact = hashlib.file_digest(f, "sha256").hexdigest()
        outcome = OUTCOMES[args.result]
        kind, payload = "evidence", {"claim_id": args.claim_id, "kind": "empirical",
            "artifact_sha256": artifact, "roots": [args.lineage_root], "outcome": outcome,
            "observation": {"context_sha256": digest(claim["context"]), "result": args.result}}
    elif op == "review":
        kind, payload = "review", {"evidence_id": args.evidence_id, "accept": args.decision == "accept"}
    elif op == "resolve":
        kind, payload = "resolution", {"claim_id": args.claim_id, "evidence_id": args.evidence_id,
                                       "outcome": args.result == "met"}

    else:
        raise ValueError("unsupported route command")
    return submit(call, args.key, kind, payload)


if __name__ == "__main__":
    try:
        print(json.dumps(run(parse(None)), indent=2))
    except HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code} {exc.read(512)!r}") from None
    except (ValueError, KeyError, OSError, TypeError, RecursionError) as exc:
        raise SystemExit(str(exc)) from None
