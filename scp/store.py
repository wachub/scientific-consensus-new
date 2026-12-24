"""PostgreSQL-backed, serializable-by-design SCP ledger.

Accepted envelopes and immutable registry entries are the source of truth.
Replaying the existing reference verifier avoids a second scientific semantics.
"""
import json
import re
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .core import Agent, Ledger, ProtocolError, canonical, event_id, require
from .profiles import default_profiles
from .plans import verify_plan
from .wire import digest, enrollment_message, verify_signature, MAX_SEQUENCE

LOCK_KEY = 7362710924031
MAX_ENVELOPE_BYTES = 65536
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")


class Conflict(ProtocolError):
    """A different immutable object already occupies this identity or sequence."""


class Capacity(ProtocolError):
    """Configured capacity is exhausted; no data was written."""


class Missing(LookupError):
    pass


class StorageIntegrityError(RuntimeError):
    pass


def enrollment(payload):
    require(type(payload) is dict and set(payload) == {
        "signer", "public_key", "control_group", "roles", "prior_bps", "proof"
    }, "invalid enrollment fields")
    for k in ("signer", "control_group"):
        require(type(payload[k]) is str and IDENTIFIER.fullmatch(payload[k]), f"invalid {k}")
    key = payload["public_key"]
    require(type(key) is str and HEX64.fullmatch(key), "invalid public key")
    roles = payload["roles"]
    require(type(roles) is list and all(type(r) is str for r in roles)
            and len(roles) == len(set(roles)), "invalid roles")
    priors = payload["prior_bps"]
    require(type(priors) is dict and len(priors) <= 64, "invalid prior map")
    require(all(type(k) is str and 0 < len(k) <= 128 and "\x00" not in k for k in priors), "invalid prior domain")
    agent = Agent(Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)),
                  payload["control_group"], frozenset(roles), priors)
    registration = {k: v for k, v in payload.items() if k != "proof"}
    verify_signature(agent.key, payload["proof"], enrollment_message(registration))
    return {**payload, "roles": sorted(roles)}


class PostgresStore:
    def __init__(self, dsn="", *, max_events=10000, max_agents=1000, profiles=None, **connection):
        if not 1 <= max_events <= 1_000_000 or not 1 <= max_agents <= 100_000:
            raise ValueError("invalid ledger capacity")
        self.dsn = dsn
        self.connection = connection
        self.max_events = max_events
        self.max_agents = max_agents
        self.profiles = profiles if profiles is not None else default_profiles()

    @contextmanager
    def _tx(self, *, write=False):
        # New transaction per request. All writers acquire a transaction-scoped
        # advisory lock BEFORE reading state, under READ COMMITTED.
        # Readers use one read-only MVCC snapshot across registry and ledger.
        with psycopg.connect(self.dsn, **self.connection, row_factory=dict_row,
                             connect_timeout=5,
                             options="-c statement_timeout=15000 -c lock_timeout=10000") as conn:
            if write:
                conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            else:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            yield conn

    def ready(self):
        with self._tx() as c:
            row = c.execute("SELECT version FROM scp.schema_version").fetchall()
            if row != [{"version": 2}]:
                raise StorageIntegrityError("unsupported database schema version")
            c.execute("SELECT signer FROM scp.agents LIMIT 1")
            c.execute("SELECT position FROM scp.events LIMIT 1")
            c.execute("SELECT signer FROM scp.revocations LIMIT 1")

    def enroll(self, payload):
        payload = enrollment(payload)
        with self._tx(write=True) as c:
            row = c.execute(
                "SELECT signer, public_key, control_group, roles, prior_bps, proof "
                "FROM scp.agents WHERE signer=%s OR public_key=%s",
                (payload["signer"], payload["public_key"])).fetchall()
            if row:
                if row == [payload]:
                    return False
                raise Conflict("signer or public key already registered")
            count = c.execute("SELECT count(*) AS n FROM scp.agents").fetchone()["n"]
            if count >= self.max_agents:
                raise Capacity("agent capacity reached")
            c.execute("INSERT INTO scp.agents (signer,public_key,control_group,roles,prior_bps,proof) "
                      "VALUES (%s,%s,%s,%s,%s,%s)", (payload["signer"],payload["public_key"],
                       payload["control_group"],Jsonb(payload["roles"]),Jsonb(payload["prior_bps"]),payload["proof"]))
            return True

    def revoke(self, signer):
        with self._tx(write=True) as c:
            if not c.execute("SELECT 1 FROM scp.agents WHERE signer=%s", (signer,)).fetchone():
                raise Missing("unknown agent")
            seq = c.execute("SELECT coalesce(max(seq),0) AS n FROM scp.events WHERE signer=%s",
                            (signer,)).fetchone()["n"]
            row = c.execute(
                "INSERT INTO scp.revocations (signer,last_sequence) VALUES (%s,%s) "
                "ON CONFLICT (signer) DO NOTHING RETURNING signer", (signer,seq)).fetchone()
            return row is not None

    def _replay(self, c):
        try:
            registry = {}
            for row in c.execute("SELECT signer,public_key,control_group,roles,prior_bps,proof FROM scp.agents ORDER BY signer"):
                a = enrollment(row)
                registry[a["signer"]] = Agent(
                    Ed25519PublicKey.from_public_bytes(bytes.fromhex(a["public_key"])),
                    a["control_group"], frozenset(a["roles"]), a["prior_bps"])
            ledger = Ledger(registry, self.profiles)
            for row in c.execute("SELECT event_id,result_id,signer,seq,kind,envelope FROM scp.events ORDER BY position"):
                event = json.loads(row["envelope"])
                if (canonical(event).decode() != row["envelope"] or
                    event_id(event) != row["event_id"] or
                    any(event[k] != row[k] for k in ("signer","seq","kind")) or
                    ledger.append(event) != row["result_id"]):
                    raise StorageIntegrityError("stored event does not match its metadata")
            for row in c.execute("SELECT signer,last_sequence FROM scp.revocations"):
                if ledger.seq.get(row["signer"],0) != row["last_sequence"]:
                    raise StorageIntegrityError("revoked identity journal exceeds or differs from cutoff")
            return ledger
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            raise StorageIntegrityError("stored registry or ledger failed verification") from exc

    def submit(self, event):
        require(type(event) is dict, "event must be a JSON object")
        raw = canonical(event)
        require(len(raw) <= MAX_ENVELOPE_BYTES, "canonical envelope too large")
        require(type(event.get("seq")) is int and 1 <= event["seq"] <= MAX_SEQUENCE,
                "sequence outside database range")
        eid = event_id(event)
        with self._tx(write=True) as c:
            existing = c.execute(
                "SELECT position,event_id,result_id,envelope FROM scp.events WHERE event_id=%s",
                (eid,)).fetchone()
            if existing:
                if existing.pop("envelope") != raw.decode():
                    raise StorageIntegrityError("event digest collision or corrupted record")
                return {**existing, "created": False}
            ledger = self._replay(c)
            if len(ledger.events) >= self.max_events:
                raise Capacity("event capacity reached")
            # Do not permit a different event at an already occupied signer/sequence.
            # Core still verifies all signatures, payloads and scientific semantics.
            result = ledger.append(event)
            require(not c.execute("SELECT 1 FROM scp.revocations WHERE signer=%s",
                                  (event["signer"],)).fetchone(), "signer is revoked")
            row = c.execute(
                "INSERT INTO scp.events (event_id,result_id,signer,seq,kind,envelope) "
                "VALUES (%s,%s,%s,%s,%s,%s) RETURNING position,event_id,result_id",
                (eid,result,event["signer"],event["seq"],event["kind"],raw.decode())).fetchone()
            return {**row, "created": True}

    def agent(self, signer):
        with self._tx() as c:
            row = c.execute("SELECT signer,public_key,control_group,roles,prior_bps,proof "
                            "FROM scp.agents WHERE signer=%s", (signer,)).fetchone()
            if not row:
                raise Missing("unknown agent")
            seq = c.execute("SELECT coalesce(max(seq),0) AS n FROM scp.events WHERE signer=%s",
                            (signer,)).fetchone()["n"]
            revoked = c.execute("SELECT last_sequence,revoked_at FROM scp.revocations WHERE signer=%s",
                                (signer,)).fetchone()
            return {**row, "last_sequence": seq, "revocation": revoked}

    def claim(self, cid):
        with self._tx() as c:
            ledger = self._replay(c)
            if cid not in ledger.claims:
                raise Missing("unknown claim")
            return {"claim_id": cid, **ledger.claims[cid],
                    "wire_version": ledger.claim_versions[cid], "profile_id": ledger.claim_profiles[cid],
                    "consensus": ledger.consensus(cid),
                    "forecast_credit": {
                        "open": cid not in ledger.forecast_cutoffs and cid not in ledger.resolutions,
                        "prospective": len(ledger.credit_forecasts.get(cid,set())),
                        "retrospective": len(ledger.forecasts.get(cid,{}))-len(ledger.credit_forecasts.get(cid,set()))},
                    "forecast_cutoff": ledger.forecast_cutoffs.get(cid),
                    "resolution": ledger.resolutions.get(cid)}

    def reputation(self, signer, domain, profile_id=None):
        with self._tx() as c:
            ledger = self._replay(c)
            if signer not in ledger.registry:
                raise Missing("unknown agent")
            return {"signer": signer, "domain": domain,
                    "profile_id": profile_id,
                    "reputation": ledger.reputation(signer, domain, profile_id),
                    "adjudicated_forecasts": len(ledger._score_history(signer, domain, profile_id))}

    def check_plan(self, plan):
        # Pure conditional check first; no journal write. If claim refs exist,
        # assess them using a single consistent ledger snapshot.
        result=verify_plan(plan)
        assessments=[]
        position=None
        if result["claim_refs"]:
            with self._tx() as c:
                ledger=self._replay(c)
                position=c.execute("SELECT coalesce(max(position),0) AS n FROM scp.events").fetchone()["n"]
                for cid in result["claim_refs"]:
                    if cid not in ledger.claims:
                        assessments.append({"claim_id":cid,"profile_id":None,"status":"UNKNOWN_CLAIM"})
                    else:
                        assessments.append({"claim_id":cid,"profile_id":ledger.claim_profiles[cid],
                                            "status":ledger.consensus(cid)["status"]})
        result["journal_position"]=position
        result["claim_assessments"]=assessments
        result["report_id"]=digest(result)
        return result

    def events(self, after, limit):
        with self._tx() as c:
            rows = c.execute("SELECT position,event_id,result_id,envelope,received_at "
                             "FROM scp.events WHERE position>%s ORDER BY position LIMIT %s",
                             (after,limit+1)).fetchall()
            more = len(rows) > limit
            out = []
            for row in rows[:limit]:
                event = json.loads(row.pop("envelope"))
                out.append({**row, "event": event})
            return {"events": out, "next_after": out[-1]["position"] if out else after,
                    "has_more": more}
