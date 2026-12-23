"""Generate a short-lived, self-signed LOCAL TEST certificate (requires OpenSSL)."""
from pathlib import Path
import os
import subprocess

# The generated certificate is intentionally only for loopback testing.
# Never publish this key or use it for a real public service.
directory = Path(__file__).resolve().parents[1] / "tls"
os.umask(0o077)
try:
    directory.mkdir(mode=0o700)
except FileExistsError:
    raise SystemExit("tls/ already exists; refusing to replace any certificate or key")
try:
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:3072",
                    "-sha256", "-days", "7", "-nodes",
                    "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:::1",
                    "-keyout", str(directory/"privkey.pem"),
                    "-out", str(directory/"fullchain.pem")],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
except (OSError, subprocess.CalledProcessError):
    raise SystemExit("OpenSSL certificate generation failed; inspect the local tls/ directory")
print("Created local-only TLS certificate and private key (expires in seven days).")
