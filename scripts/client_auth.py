"""Shared client transport: verified HTTPS or explicit loopback HTTP only."""
import json
import os
from pathlib import Path
import ssl
from urllib.parse import urlsplit
from urllib.request import (build_opener, HTTPSHandler, HTTPRedirectHandler,
                            ProxyHandler, Request)


def read_settings():
    path = Path(".env")
    return dict(line.split("=", 1) for line in path.read_text().splitlines()
                if line and not line.startswith("#") and "=" in line) if path.exists() else {}


def setting(name, settings, default=None):
    return os.environ.get(name, settings.get(name, default))


def validate_base(url):
    if not isinstance(url, str) or any(ord(c) <= 32 for c in url):
        raise ValueError("invalid SCP API URL")
    parts = urlsplit(url)
    if (parts.username is not None or parts.password is not None
            or parts.query or parts.fragment or parts.path not in ("", "/")
            or not parts.hostname):
        raise ValueError("SCP API URL must be a server origin without credentials, path or query")
    # Also validates explicit port syntax/range.
    _ = parts.port
    if parts.scheme != "https" and not (
            parts.scheme == "http" and parts.hostname in ("127.0.0.1", "::1", "localhost")):
        raise ValueError("Use a loopback HTTP or verified HTTPS endpoint")
    return url.rstrip("/")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never pass the admin or member bearer token to a redirect target.
        return None


def client_opener(settings):
    context = ssl.create_default_context()
    ca_file = setting("SCP_CA_FILE", settings)
    if ca_file:
        context.load_verify_locations(cafile=ca_file)
    return build_opener(ProxyHandler({}), HTTPSHandler(context=context), NoRedirect())


def api_client():
    settings = read_settings()
    base = validate_base(setting("SCP_API_URL", settings,
                                 "http://127.0.0.1:" + setting("SCP_PORT", settings, "8000")))
    opener = client_opener(settings)

    def call(path, data=None, admin=False):
        headers = {}
        credential = setting("SCP_ADMIN_TOKEN" if admin else "SCP_ACCESS_TOKEN", settings)
        if admin and not credential:
            raise ValueError("Enrollment requires SCP_ADMIN_TOKEN")
        if credential:
            headers["Authorization"] = "Bearer " + credential
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        req = Request(base + path, data=body, headers=headers)
        with opener.open(req, timeout=30) as response:
            return json.load(response)

    return call
