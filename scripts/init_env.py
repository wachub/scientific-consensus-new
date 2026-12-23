"""Generate random secrets without printing them or replacing existing credentials."""
import argparse
import os
from pathlib import Path
from secrets import token_hex

path = Path(__file__).resolve().parents[1] / ".env"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--add-access-token", action="store_true",
                    help="Add a client access credential to an existing .env")
args = parser.parse_args()

if args.add_access_token:
    # Existing deployments keep their database/admin credentials and volume.
    # Refuse symlinks on platforms that support O_NOFOLLOW.
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        raise SystemExit("No .env; run python scripts/init_env.py first")
    with os.fdopen(fd, "r+") as f:
        existing = f.read()
        matches = [line for line in existing.splitlines()
                   if line.partition("=")[0].strip() == "SCP_ACCESS_TOKEN"]
        if matches:
            if len(matches) != 1 or not matches[0].partition("=")[2].strip():
                raise SystemExit("Malformed SCP_ACCESS_TOKEN entry; fix it manually")
            print("SCP_ACCESS_TOKEN already present; left .env unchanged.")
        else:
            f.seek(0, os.SEEK_END)
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write(f"SCP_ACCESS_TOKEN={token_hex(32)}\n")
            print("Added a random SCP_ACCESS_TOKEN; existing credentials unchanged.")
else:
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit(".env already exists; refused to overwrite credentials")
    with os.fdopen(fd, "w") as f:
        for name in ("POSTGRES_PASSWORD", "SCP_DB_PASSWORD", "SCP_ADMIN_TOKEN",
                     "SCP_ACCESS_TOKEN"):
            f.write(f"{name}={token_hex(32)}\n")
        f.write("SCP_PORT=8000\n")
    print("Created .env with random credentials (keep it private).")
