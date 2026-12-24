-- Initial schema. Run only when provisioning an empty database.
BEGIN;
CREATE SCHEMA scp;
CREATE TABLE scp.schema_version (
    version integer PRIMARY KEY CHECK (version = 2)
);
INSERT INTO scp.schema_version VALUES (2);

CREATE TABLE scp.agents (
    signer text PRIMARY KEY CHECK (length(signer) BETWEEN 1 AND 128),
    public_key text NOT NULL UNIQUE CHECK (public_key ~ '^[0-9a-f]{64}$'),
    control_group text NOT NULL CHECK (length(control_group) BETWEEN 1 AND 128),
    roles jsonb NOT NULL CHECK (jsonb_typeof(roles) = 'array'),
    prior_bps jsonb NOT NULL CHECK (jsonb_typeof(prior_bps) = 'object'),
    proof text NOT NULL CHECK (proof ~ '^[0-9a-f]{128}$'),
    enrolled_at timestamptz NOT NULL DEFAULT now()
);
-- Revocation is permanent and append-only. Historical signatures stay valid.
CREATE TABLE scp.revocations (
    signer text PRIMARY KEY REFERENCES scp.agents(signer),
    last_sequence bigint NOT NULL CHECK (last_sequence >= 0),
    revoked_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE scp.events (
    position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id text NOT NULL UNIQUE CHECK (event_id ~ '^[0-9a-f]{64}$'),
    result_id text NOT NULL CHECK (result_id ~ '^[0-9a-f]{64}$'),
    signer text NOT NULL REFERENCES scp.agents(signer),
    seq bigint NOT NULL CHECK (seq > 0),
    kind text NOT NULL CHECK (kind IN ('claim','forecast','evidence','review','resolution')),
    envelope text NOT NULL CHECK (octet_length(envelope) <= 65536),
    received_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (signer, seq)
);
COMMIT;
