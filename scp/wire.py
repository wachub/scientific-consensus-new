"""Discipline-neutral canonical encoding, signatures, and content IDs."""
import hashlib
import json
import re

VERSION = 'scp-0.1'
PROFILE_VERSION = 'scp-0.2'
HEX64 = re.compile(r'[0-9a-f]{64}\Z')

class ProtocolError(ValueError):
    pass

def require(condition, message):
    if not condition:
        raise ProtocolError(message)

def _unique_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate JSON key")
        out[k] = v
    return out


def _no_float(value):
    raise ValueError("SCP accepts integers, not floating-point numbers")


def _check_shape(obj, depth=0):
    if depth > 32:
        raise ValueError("JSON nesting is too deep")
    if type(obj) is str:
        obj.encode("utf-8", errors="strict")
    elif type(obj) is dict:
        for k, v in obj.items():
            _check_shape(k, depth+1)
            _check_shape(v, depth+1)
    elif type(obj) is list:
        for v in obj:
            _check_shape(v, depth+1)
    elif type(obj) is int and not -(2**63) <= obj < 2**63:
        raise ValueError("integer outside signed 64-bit range")


def parse_object(raw):
    """Decode the same strict UTF-8 JSON objects on the client and server."""
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                       parse_float=_no_float, parse_constant=_no_float)
    _check_shape(value)
    require(type(value) is dict, "object required")
    return value


def _check_json(x):
    if x is None or type(x) in (str, bool, int):
        return
    if type(x) is list:
        for item in x: _check_json(item)
        return
    if type(x) is dict:
        for k, v in x.items():
            require(type(k) is str, 'JSON keys must be strings')
            _check_json(v)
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

