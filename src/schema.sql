-- Tables for phase 1. Safe to run again. All timestamps are UTC (timestamptz).

CREATE TABLE IF NOT EXISTS entities (
    entity_id   uuid PRIMARY KEY,
    park_id     uuid NOT NULL,
    name        text NOT NULL,
    entity_type text NOT NULL,
    seen_at     timestamptz NOT NULL
);

-- One row per recorded change from /history, plus one per non-empty opening.
CREATE TABLE IF NOT EXISTS history_states (
    entity_id             uuid NOT NULL REFERENCES entities,
    valid_from            timestamptz NOT NULL,
    record_type           text NOT NULL CHECK (record_type IN ('event', 'opening')),
    observed_at           timestamptz,
    status                text,
    standby_wait_min      integer,
    single_rider_wait_min integer,
    paid_standby_wait_min integer,
    queue                 jsonb,
    showtimes             jsonb,
    changed               text[],
    PRIMARY KEY (entity_id, valid_from)
);

-- One row per entity per loaded /live poll.
CREATE TABLE IF NOT EXISTS live_states (
    entity_id             uuid NOT NULL REFERENCES entities,
    collected_at          timestamptz NOT NULL,
    last_updated          timestamptz,
    status                text,
    standby_wait_min      integer,
    single_rider_wait_min integer,
    paid_standby_wait_min integer,
    queue                 jsonb,
    showtimes             jsonb,
    operating_hours       jsonb,
    PRIMARY KEY (entity_id, collected_at)
);
