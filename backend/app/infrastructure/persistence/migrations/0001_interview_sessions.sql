CREATE TABLE IF NOT EXISTS interview_sessions (
    id          text PRIMARY KEY,
    payload     jsonb NOT NULL,
    expires_at  timestamptz NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS interview_sessions_expires_at_idx
    ON interview_sessions (expires_at);
