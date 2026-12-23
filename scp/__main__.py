"""Validate and identify chemistry documents locally. No network access."""
import argparse
import hashlib
import sys
from pathlib import Path

from . import REPORT, ROUTE, canonical, digest, load
from .codec import require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    check = commands.add_parser("check", help="validate a route or report and print its ID")
    check.add_argument("file", type=Path)
    check.add_argument("--route", type=Path, help="compare a report with this route")
    check.add_argument("--artifact", type=Path, help="verify the associated report file's hash")
    commands.add_parser("canonical", help="write validated canonical JSON to stdout").add_argument("file")
    args = parser.parse_args()
    try:
        document = load(args.file)
        if args.action == "canonical":
            sys.stdout.buffer.write(canonical(document))
            return
        if args.route or args.artifact:
            require(document["format"] == REPORT, "expected a report")
        if args.route:
            require(document["route_id"] == digest(load(args.route, expected=ROUTE)), "route ID mismatch")
        if args.artifact:
            with args.artifact.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            require(actual == document["artifact_sha256"], "artifact digest mismatch")
        print(digest(document))
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
