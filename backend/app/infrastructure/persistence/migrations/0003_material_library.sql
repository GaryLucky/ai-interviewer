CREATE TABLE IF NOT EXISTS saved_materials (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('resume', 'jd')),
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    source_filename TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS saved_materials_kind_updated_idx
    ON saved_materials (kind, updated_at DESC, id DESC);
