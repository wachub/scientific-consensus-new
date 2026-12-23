"""Integration checks for the disposable loopback HTTPS Docker deployment.

Run only against the test stack, not a running research service.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ssl
import time

import httpx
from scripts.client_auth import read_settings, setting


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rate-limit", action="store_true",
                        help="Exercise limits last, after all normal workflows")
    args=parser.parse_args()
    settings=read_settings()
    base="https://127.0.0.1:"+setting("SCP_HTTPS_PORT",settings,"8443")
    ctx=ssl.create_default_context(cafile=setting("SCP_CA_FILE",settings,"tls/fullchain.pem"))
    member={"Authorization":"Bearer "+setting("SCP_ACCESS_TOKEN",settings)}
    admin={"Authorization":"Bearer "+setting("SCP_ADMIN_TOKEN",settings)}
    with httpx.Client(verify=ctx,trust_env=False,timeout=10) as client:
        for i in range(30):
            try:
                if client.get(base+"/health/live").status_code == 200:
                    break
            except httpx.TransportError:
                pass
            time.sleep(1)
        else:
            raise AssertionError("verified TLS proxy did not become ready")
        if args.rate_limit:
            # The cheap unauthenticated requests must be rate-limited at the
            # proxy, not parsed/processed by the backend.
            with ThreadPoolExecutor(max_workers=12) as pool:
                codes=list(pool.map(lambda _:client.get(base+"/v1/routes").status_code,range(100)))
            assert 429 in codes, codes
            assert set(codes)<={401,429}, codes
            print("Nginx request limit returned HTTP 429.")
            return
        assert client.get(base+"/health/ready").status_code==404
        for path in ("/v1/routes","/v1/routes/example","/v1/events","/v1/reports/example","/openapi.json"):
            r=client.get(base+path)
            assert r.status_code==401
            assert r.headers["WWW-Authenticate"]=="Bearer"
            assert r.headers["Cache-Control"]=="no-store"
            assert r.headers["X-Content-Type-Options"]=="nosniff"
        assert client.get(base+"/v1/routes",headers={"Authorization":"Bearer invalid"}).status_code==401
        assert client.get(base+"/v1/routes",headers=member).status_code==200
        assert client.get(base+"/v1/routes",headers=admin).status_code==200
        assert client.post(base+"/v1/agents",json={"signer":"not-an-admin"},headers=member).status_code==403
        assert client.post(base+"/v1/events",content=b"x"*65537,
                           headers={**member,"Content-Type":"application/json"}).status_code==413
        assert client.post(base+"/v1/events",json={}).status_code==401
    # Untrusted certificates must fail; never use verify=False.
    try:
        httpx.get(base+"/health/live",trust_env=False,timeout=5)
    except httpx.ConnectError:
        pass
    else:
        raise AssertionError("untrusted demo certificate was unexpectedly accepted")
    # The TLS port may send an HTTP error for plaintext but must never serve data.
    try:
        response=httpx.get(base.replace("https://","http://")+"/v1/routes",
                           trust_env=False,timeout=5)
        assert response.status_code in (400,426)
    except httpx.TransportError:
        pass
    for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
        tls_ctx=ssl.create_default_context(cafile=setting("SCP_CA_FILE",settings,"tls/fullchain.pem"))
        tls_ctx.minimum_version=tls_ctx.maximum_version=version
        with httpx.Client(verify=tls_ctx,trust_env=False,timeout=10) as client:
            assert client.get(base+"/health/live").status_code==200
    print("Verified TLS 1.2/1.3, certificate trust, member/admin access, non-public readiness, "
          "security headers, request size and plaintext rejection.")


if __name__=="__main__":
    main()
