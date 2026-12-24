"""Discipline-neutral canonical encoding, signatures, and content IDs."""
import hashlib
import json
import re
from functools import lru_cache
from nacl.bindings import crypto_core_ed25519_is_valid_point
from cryptography.exceptions import InvalidSignature

VERSION = 'scp-0.1'
PROFILE_VERSION = 'scp-0.2'
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
HEX128 = re.compile(r'[0-9a-f]{128}\Z')
ENROLLMENT_DOMAIN = "scp.enrollment.v1"
MAX_SEQUENCE = 2**63 - 1

class ProtocolError(ValueError):
    pass

def require(condition, message):
    if not condition:
        raise ProtocolError(message)

def _check_json(x, depth=0):
    require(depth <= 32, 'JSON nesting too deep')
    if x is None or type(x) is bool:
        return
    if type(x) is int:
        require(-2**63 <= x <= MAX_SEQUENCE, 'integer outside signed 64-bit range')
        return
    if type(x) is str:
        try:
            x.encode('utf-8', errors='strict')
        except UnicodeError as exc:
            raise ProtocolError('invalid Unicode string') from exc
        return
    if type(x) is list:
        for item in x: _check_json(item, depth+1)
        return
    if type(x) is dict:
        for k, v in x.items():
            require(type(k) is str, 'JSON keys must be strings')
            _check_json(k, depth+1)
            _check_json(v, depth+1)
        return
    raise ProtocolError('only JSON integers, strings, booleans, null, lists and objects allowed')

def canonical(x):
    _check_json(x)
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')

def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()

def event_id(event):
    return digest(event)

def make_event(private_key, signer, seq, kind, payload, *, version=VERSION):
    obj = dict(version=version, signer=signer, seq=seq, kind=kind, payload=payload)
    return {**obj, 'signature': private_key.sign(canonical(obj)).hex()}



@lru_cache(maxsize=4096)
def valid_public_key(raw):
    """Use libsodium's point validator; Ed25519 decoding alone is insufficient."""
    return len(raw) == 32 and crypto_core_ed25519_is_valid_point(raw)


def verify_signature(key, signature, message):
    require(type(signature) is str and HEX128.fullmatch(signature), 'invalid signature encoding')
    require(valid_public_key(key.public_bytes_raw()), 'invalid Ed25519 public key')
    try:
        key.verify(bytes.fromhex(signature), canonical(message))
    except InvalidSignature as exc:
        raise ProtocolError('invalid signature') from exc


def enrollment_message(registration):
    return {"type": ENROLLMENT_DOMAIN, "registration": {
        **registration, "roles": sorted(registration["roles"])}}


def make_enrollment(private_key, signer, control_group, roles=(), prior_bps=None):
    """The agent consents to the complete proposed registry entry. Admin approves it."""
    registration = {"signer": signer, "public_key": private_key.public_key().public_bytes_raw().hex(),
                    "control_group": control_group, "roles": sorted(roles),
                    "prior_bps": dict(prior_bps or {})}
    return {**registration, "proof": private_key.sign(canonical(enrollment_message(registration))).hex()}
