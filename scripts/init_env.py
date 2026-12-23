"""Generate local random secrets without printing them or overwriting existing ones."""
import os
from pathlib import Path
from secrets import token_hex

path = Path(__file__).resolve().parents[1] / ".env"
try:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    raise SystemExit(".env already exists; refused to overwrite credentials")
with os.fdopen(fd, "w") as f:
    for name in ("POSTGRES_PASSWORD", "SCP_DB_PASSWORD", "SCP_ADMIN_TOKEN"):
        f.write(f"{name}={token_hex(32)}\n")
    f.write("SCP_PORT=8000\n")
print("Created .env with random credentials (keep it private).")
