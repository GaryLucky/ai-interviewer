import pytest

from app.core.exceptions import InvalidRequestError, NotFoundError
from app.infrastructure.persistence.sqlite import SQLiteStorage
from app.modules.materials.application.library_service import MaterialService
from app.modules.materials.domain.extraction import ExtractionResult
from app.modules.materials.infrastructure.library import SQLiteMaterialLibrary


class Parser:
    def parse(self, data, filename):
        return ExtractionResult(data.decode("utf-8"))


def test_library_can_parse_save_resolve_and_reopen_without_interview_module(tmp_path):
    path = tmp_path / "materials.db"
    database = SQLiteStorage(path)
    service = MaterialService(SQLiteMaterialLibrary(database), Parser())
    try:
        material, warnings = service.upload(kind="resume", data="Python 项目经验".encode(), filename="backend.txt")
        snapshot = service.resolve(material.id, kind="resume")
        assert snapshot.text == "Python 项目经验"
        assert not warnings
        service.rename(material.id, "新名称")
        assert snapshot.title == "backend"
        with pytest.raises(InvalidRequestError):
            service.resolve(material.id, kind="jd")
        # No interview table is needed for library-only use.
        assert database.connection.execute("SELECT name FROM sqlite_master WHERE name='interview_sessions'").fetchone() is None
    finally:
        database.close()
    database = SQLiteStorage(path)
    try:
        service = MaterialService(SQLiteMaterialLibrary(database), Parser())
        assert service.get(material.id).title == "新名称"
        assert service.get(material.id).has_source_file
        assert service.get_source(material.id)[1] == "Python 项目经验".encode()
        service.delete(material.id)
        assert database.connection.execute("SELECT COUNT(*) FROM saved_material_sources").fetchone()[0] == 0
        with pytest.raises(NotFoundError):
            service.resolve(material.id, kind="resume")
    finally:
        database.close()


def test_source_and_material_are_saved_atomically(tmp_path):
    from app.modules.materials.domain.library import SavedMaterial
    from sqlite3 import IntegrityError

    database = SQLiteStorage(tmp_path / "atomic.db")
    try:
        library = SQLiteMaterialLibrary(database)
        with database.connection:
            database.connection.execute("CREATE TRIGGER reject_source BEFORE INSERT ON saved_material_sources BEGIN SELECT RAISE(ABORT, 'source failed'); END")
        material = SavedMaterial(kind="resume", title="atomic", text="Python")
        with pytest.raises(IntegrityError):
            library.add(material, source_file=b"original")
        assert library.get(material.id) is None
    finally:
        database.close()
