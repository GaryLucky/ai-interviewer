CREATE TABLE IF NOT EXISTS saved_material_sources (
    material_id TEXT PRIMARY KEY REFERENCES saved_materials(id) ON DELETE CASCADE,
    data BYTEA NOT NULL
);
