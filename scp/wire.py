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

