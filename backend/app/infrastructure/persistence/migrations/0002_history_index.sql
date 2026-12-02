ALTER TABLE interview_sessions
    ADD COLUMN IF NOT EXISTS created_at timestamptz,
    ADD COLUMN IF NOT EXISTS ended_at timestamptz,
    ADD COLUMN IF NOT EXISTS status text;

UPDATE interview_sessions
SET created_at = COALESCE(created_at, (payload ->> 'created_at')::timestamptz),
    ended_at = COALESCE(ended_at, NULLIF(payload ->> 'ended_at', '')::timestamptz),
    status = COALESCE(status, payload ->> 'status');

ALTER TABLE interview_sessions
    ALTER COLUMN created_at SET NOT NULL,
    ALTER COLUMN status SET NOT NULL;

CREATE INDEX IF NOT EXISTS interview_sessions_created_at_idx
    ON interview_sessions (created_at DESC);

CREATE INDEX IF NOT EXISTS interview_sessions_status_created_at_idx
    ON interview_sessions (status, created_at DESC);
