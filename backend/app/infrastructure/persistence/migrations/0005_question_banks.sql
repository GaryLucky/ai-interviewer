CREATE TABLE IF NOT EXISTS question_banks (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS question_bank_documents (
 id TEXT PRIMARY KEY, bank_id TEXT NOT NULL REFERENCES question_banks(id) ON DELETE CASCADE,
 filename TEXT NOT NULL, content TEXT NOT NULL, source BYTEA NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS question_bank_documents_bank_idx ON question_bank_documents(bank_id);
