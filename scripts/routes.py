"""Publish, inspect and vote on synthesis routes using a local signing key."""
import argparse
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scp import REPORT, ROUTE, digest, load, validate
from scp.codec import HEX64, parse_object, require
from server.core import identifier, make_event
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
    for name in ("show", "export", "export-report"):
        commands.add_parser(name).add_argument("document_id")
    for name in ("publish", "vote", "report", "review", "resolve"):
        cmd = commands.add_parser(name)
        cmd.add_argument("key", type=Path)
        if name in ("publish", "report"):
            cmd.add_argument("file", type=Path)
        if name in ("vote", "resolve"):
            cmd.add_argument("route_id")
        if name in ("review", "resolve"):
            cmd.add_argument("report_id")
        if name == "vote":
            cmd.add_argument("vote", choices=["yes", "no"])
            cmd.add_argument("--cite", action="append", default=[])
        if name == "review":
            cmd.add_argument("decision", choices=["accept", "reject"])
        if name == "resolve":
            cmd.add_argument("result", choices=["met", "missed"])
    return parser.parse_args(argv)


def fetch(call, key, kind):
    require(HEX64.fullmatch(key), "invalid document ID")
    doc = call(("/v1/routes/" if kind == ROUTE else "/v1/reports/") + key)
    require(validate(doc, expected=kind) == key, "document ID mismatch")
    return doc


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
    event = make_event(key, signer, seq + 1, kind, payload)
    receipt = call("/v1/events", event)
    eid = digest(event)
    result = digest(payload) if kind in ("route", "report") else eid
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
                                   "prior_bps": args.prior_bps}, admin=True)
    if op == "list":
        params = {k: v for k, v in vars(args).items() if k != "command" and v is not None}
        return call("/v1/routes?" + urlencode(params))
    if op == "weight":
        return call("/v1/agents/" + identifier(args.signer) + "/reputation")
    if op in ("export", "export-report"):
        return fetch(call, args.document_id, ROUTE if op == "export" else REPORT)
    if op == "show":
        require(HEX64.fullmatch(args.document_id), "invalid route ID")
        return call("/v1/routes/" + args.document_id + "/assessment")
    if op == "publish":
        kind, payload = "route", load(args.file, expected=ROUTE)
    elif op == "report":
        kind, payload = "report", load(args.file, expected=REPORT)
        fetch(call, payload["route_id"], ROUTE)
    elif op == "vote":
        fetch(call, args.route_id, ROUTE)
        kind, payload = "vote", {"route_id": args.route_id, "yes": args.vote == "yes",
                                 "report_ids": args.cite}
    elif op == "review":
        fetch(call, args.report_id, REPORT)
        kind, payload = "review", {"report_id": args.report_id, "accept": args.decision == "accept"}
    elif op == "resolve":
        report = fetch(call, args.report_id, REPORT)
        require(report["route_id"] == args.route_id and report["result"] == args.result,
                "report does not match resolution")
        kind, payload = "resolution", {"route_id": args.route_id, "report_id": args.report_id,
                                       "result": args.result}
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
