"""Independent library adapter integration, enabled with TEST_DATABASE_URL."""

import os

import pytest

pytest.importorskip("psycopg")
pytest.importorskip("psycopg_pool")

from app.infrastructure.persistence.postgres import PostgresStorage
from app.modules.materials.domain.library import SavedMaterial
from app.modules.materials.infrastructure.library import PostgresMaterialLibrary

pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="set TEST_DATABASE_URL")


def test_library_works_without_interview_repository():
    database = PostgresStorage(os.environ["TEST_DATABASE_URL"])
    library = PostgresMaterialLibrary(database)
    material = SavedMaterial(kind="resume", title="library integration test", text="Python backend experience")
    try:
        library.add(material)
        assert library.get(material.id) == material
        assert library.rename(material.id, "renamed")
        assert library.get(material.id).title == "renamed"
        assert any(row.id == material.id for row in library.list_recent("resume", limit=100, offset=0))
    finally:
        library.delete(material.id)
        database.close()


def test_postgres_keeps_original_bytes_across_restart_and_cascades_delete():
    database = PostgresStorage(os.environ["TEST_DATABASE_URL"])
    library = PostgresMaterialLibrary(database)
    material = SavedMaterial(kind="resume", title="source integration", text="Python", source_filename="resume.pdf", has_source_file=True)
    data = b"%PDF-1.7\noriginal bytes\x00\xff"
    try:
        library.add(material, source_file=data)
        database.close()
        database = PostgresStorage(os.environ["TEST_DATABASE_URL"])
        library = PostgresMaterialLibrary(database)
        assert library.get(material.id).has_source_file
        assert library.get_source(material.id) == data
        assert library.delete(material.id)
        assert library.get_source(material.id) is None
    finally:
        library.delete(material.id)
        database.close()


def test_postgres_question_banks_keep_multiple_documents_and_cascade_delete():
    from app.modules.materials.infrastructure.question_banks import SQLQuestionBankRepository
    from app.modules.materials.domain.question_bank import QuestionBank, BankDocument

    database = PostgresStorage(os.environ["TEST_DATABASE_URL"])
    banks = SQLQuestionBankRepository(database, PostgresMaterialLibrary(database))
    bank = QuestionBank(title="Bank integration test")
    try:
        banks.create(bank)
        for name in ['Python.txt', 'Redis.txt']:
            banks.add_document(BankDocument(bank_id=bank.id, filename=name, text=name), b'original\x00\xff')
        assert next(row for row in banks.list() if row.id == bank.id).document_count == 2
        assert len(banks.get(bank.id).documents) == 2
        assert banks.delete(bank.id)
        with database.pool.connection() as connection:
            assert connection.execute('SELECT COUNT(*) FROM question_bank_documents WHERE bank_id = %s',(bank.id,)).fetchone()[0] == 0
    finally:
        banks.delete(bank.id)
        database.close()
