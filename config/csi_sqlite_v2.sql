-- Optional DEVREP index. The base diagnostic tables and views retain their layout.
CREATE TABLE presence_assessments (
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    kind TEXT NOT NULL CHECK (kind IN ('original', 'reevaluation')),
    contract_revision TEXT NOT NULL,
    pair_eligible INTEGER NOT NULL CHECK (pair_eligible IN (0, 1)),
    reasons_json TEXT NOT NULL CHECK (json_valid(reasons_json)),
    permitted_uses_json TEXT NOT NULL CHECK (json_valid(permitted_uses_json)),
    PRIMARY KEY (session_id, kind)
);
CREATE TABLE presence_windows (
    session_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    slot_id TEXT NOT NULL,
    condition TEXT NOT NULL CHECK (condition IN ('E','S')),
    t0_ns INTEGER,
    t1_ns INTEGER,
    eligible INTEGER NOT NULL CHECK (eligible IN (0, 1)),
    details_json TEXT NOT NULL CHECK (json_valid(details_json)),
    PRIMARY KEY (session_id, kind, slot_id),
    UNIQUE (session_id, kind, condition),
    FOREIGN KEY (session_id, kind) REFERENCES presence_assessments(session_id, kind),
    CHECK ((t0_ns IS NULL AND t1_ns IS NULL AND eligible=0) OR
           (t0_ns IS NOT NULL AND t1_ns IS NOT NULL AND t1_ns-t0_ns=30000000000))
);
