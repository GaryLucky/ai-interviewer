"""Question collections use the same database and transaction lifetime."""
from app.modules.materials.domain.question_bank import QuestionBank, BankDocument, QuestionBankSummary

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS question_banks (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS question_bank_documents (
 id TEXT PRIMARY KEY, bank_id TEXT NOT NULL REFERENCES question_banks(id) ON DELETE CASCADE,
 filename TEXT NOT NULL, content TEXT NOT NULL, source BLOB NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS question_bank_documents_bank_idx ON question_bank_documents(bank_id);
"""


class SQLQuestionBankRepository:
    def __init__(self, database, executor):
        self._executor = executor
        if database.storage_name == "sqlite":
            with database.lock, database.connection:
                database.connection.executescript(SQLITE_SCHEMA)

    def create(self, bank):
        self._executor._execute("INSERT INTO question_banks (id, title, created_at) VALUES (?, ?, ?)", (bank.id, bank.title, bank.created_at.isoformat()))

    def list(self):
        rows, _ = self._executor._execute("""SELECT b.id, b.title, b.created_at, COUNT(d.id), COALESCE(SUM(LENGTH(d.content)), 0)
            FROM question_banks b LEFT JOIN question_bank_documents d ON d.bank_id = b.id
            GROUP BY b.id, b.title, b.created_at ORDER BY b.created_at DESC, b.id DESC""", ())
        return [QuestionBankSummary(id=r[0], title=r[1], created_at=r[2], document_count=r[3], character_count=r[4]) for r in rows]

    def get(self, bank_id):
        rows, _ = self._executor._execute("SELECT id, title, created_at FROM question_banks WHERE id = ?", (bank_id,))
        if not rows:
            return None
        documents, _ = self._executor._execute("SELECT id, bank_id, filename, content, created_at FROM question_bank_documents WHERE bank_id = ? ORDER BY created_at, id", (bank_id,))
        return QuestionBank(id=rows[0][0], title=rows[0][1], created_at=rows[0][2], documents=[
            BankDocument(id=r[0], bank_id=r[1], filename=r[2], text=r[3], created_at=r[4]) for r in documents
        ])

    def add_document(self, document, source):
        self._executor._execute("INSERT INTO question_bank_documents (id, bank_id, filename, content, source, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (document.id, document.bank_id, document.filename, document.text, source, document.created_at.isoformat()))

    def rename(self, bank_id, title):
        return self._executor._execute("UPDATE question_banks SET title = ? WHERE id = ?", (title, bank_id))[1] > 0

    def delete(self, bank_id):
        return self._executor._execute("DELETE FROM question_banks WHERE id = ?", (bank_id,))[1] > 0

    def delete_document(self, bank_id, document_id):
        return self._executor._execute("DELETE FROM question_bank_documents WHERE id = ? AND bank_id = ?", (document_id, bank_id))[1] > 0
