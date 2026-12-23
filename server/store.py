"""PostgreSQL-backed, serializable-by-design SCP ledger.

Accepted envelopes and immutable registry entries are the source of truth.
Replaying the existing reference verifier avoids a second scientific semantics.
"""
import json
from itertools import islice
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from scp import ProtocolError, canonical, digest
from scp.codec import HEX64, require
from .core import Agent, Ledger, IDENTIFIER

LOCK_KEY = 7362710924031
MAX_ENVELOPE_BYTES = 65536
MAX_SEQUENCE = 2**63 - 1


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
        "signer", "public_key", "control_group", "roles", "prior_bps"
    }, "invalid enrollment fields")
    for k in ("signer", "control_group"):
        require(type(payload[k]) is str and IDENTIFIER.fullmatch(payload[k]), f"invalid {k}")
    key = payload["public_key"]
    require(type(key) is str and HEX64.fullmatch(key), "invalid public key")
    roles = payload["roles"]
    require(type(roles) is list and all(type(r) is str for r in roles)
            and len(roles) == len(set(roles)), "invalid roles")
    Agent(Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)),
          payload["control_group"], frozenset(roles), payload["prior_bps"])
    return {**payload, "roles": sorted(roles)}


class PostgresStore:
    def __init__(self, dsn="", *, max_events=10000, max_agents=1000, **connection):
        if not 1 <= max_events <= 1_000_000 or not 1 <= max_agents <= 100_000:
            raise ValueError("invalid ledger capacity")
        self.dsn = dsn
        self.connection = connection
        self.max_events = max_events
        self.max_agents = max_agents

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

    def enroll(self, payload):
        payload = enrollment(payload)
        with self._tx(write=True) as c:
            row = c.execute(
                "SELECT signer, public_key, control_group, roles, prior_bps "
                "FROM scp.agents WHERE signer=%s OR public_key=%s",
                (payload["signer"], payload["public_key"])).fetchall()
            if row:
                if row == [payload]:
                    return False
                raise Conflict("signer or public key already registered")
            count = c.execute("SELECT count(*) AS n FROM scp.agents").fetchone()["n"]
            if count >= self.max_agents:
                raise Capacity("agent capacity reached")
            c.execute("INSERT INTO scp.agents (signer,public_key,control_group,roles,prior_bps) "
                      "VALUES (%s,%s,%s,%s,%s)", (payload["signer"],payload["public_key"],
                       payload["control_group"],Jsonb(payload["roles"]),payload["prior_bps"]))
            return True

    def _replay(self, c):
        try:
            registry = {}
            for row in c.execute("SELECT signer,public_key,control_group,roles,prior_bps FROM scp.agents ORDER BY signer"):
                a = enrollment(row)
                registry[a["signer"]] = Agent(
                    Ed25519PublicKey.from_public_bytes(bytes.fromhex(a["public_key"])),
                    a["control_group"], frozenset(a["roles"]), a["prior_bps"])
            ledger = Ledger(registry)
            for row in c.execute("SELECT event_id,result_id,signer,seq,kind,envelope FROM scp.events ORDER BY position"):
                event = json.loads(row["envelope"])
                if (canonical(event).decode() != row["envelope"] or
                    digest(event) != row["event_id"] or
                    any(event[k] != row[k] for k in ("signer","seq","kind")) or
                    ledger.append(event) != row["result_id"]):
                    raise StorageIntegrityError("stored event does not match its metadata")
            return ledger
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            raise StorageIntegrityError("stored registry or ledger failed verification") from exc

    def submit(self, event):
        require(type(event) is dict, "event must be a JSON object")
        raw = canonical(event)
        require(len(raw) <= MAX_ENVELOPE_BYTES, "canonical envelope too large")
        require(type(event.get("seq")) is int and 1 <= event["seq"] <= MAX_SEQUENCE,
                "sequence outside database range")
        eid = digest(event)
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
            row = c.execute(
                "INSERT INTO scp.events (event_id,result_id,signer,seq,kind,envelope) "
                "VALUES (%s,%s,%s,%s,%s,%s) RETURNING position,event_id,result_id",
                (eid,result,event["signer"],event["seq"],event["kind"],raw.decode())).fetchone()
            return {**row, "created": True}

    def agent(self, signer):
        with self._tx() as c:
            row = c.execute("SELECT signer,public_key,control_group,roles,prior_bps "
                            "FROM scp.agents WHERE signer=%s", (signer,)).fetchone()
            if not row:
                raise Missing("unknown agent")
            seq = c.execute("SELECT coalesce(max(seq),0) AS n FROM scp.events WHERE signer=%s",
                            (signer,)).fetchone()["n"]
            return {**row, "last_sequence": seq}

    def document(self, key, *, report=False):
        with self._tx() as c:
            ledger = self._replay(c)
            records = ledger.reports if report else ledger.routes
            if key not in records:
                raise Missing("unknown document")
            return records[key]

    def assessment(self, rid):
        with self._tx() as c:
            ledger = self._replay(c)
            if rid not in ledger.routes:
                raise Missing("unknown route")
            reports = [{"report_id": ref, "signer": ledger.authors[ref],
                        "kind": ledger.reports[ref]["kind"], "result": ledger.reports[ref]["result"],
                        "review": ledger.reviews.get(ref)} for ref in ledger.by_route.get(rid, ())]
            return {**ledger.consensus(rid), "signer": ledger.authors[rid], "reports": reports}

    def routes(self, target=None, specification=None, offset=0, limit=50):
        with self._tx() as c:
            ledger = self._replay(c)
            matches = ((rid, r) for rid, r in ledger.routes.items()
                       if (target is None or r["target"] == target)
                       and (specification is None or r["specification"] == specification))
            page = list(islice(matches, offset, offset + limit + 1))
            routes = [{"signer": ledger.authors[rid], "source": route["source"],
                       "target": route["target"], "specification": route["specification"],
                       **ledger.consensus(rid)} for rid, route in page[:limit]]
            return {"routes": routes, "next_offset": offset + limit if len(page) > limit else None}

    def reputation(self, signer):
        with self._tx() as c:
            ledger = self._replay(c)
            if signer not in ledger.registry:
                raise Missing("unknown agent")
            return {"signer": signer, "reputation": ledger.reputation(signer),
                    "resolved_votes": len(ledger.scores.get(signer, ()))}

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
