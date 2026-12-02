import asyncio
import sqlite3

import httpx
import pytest
from fastapi import Depends

from app.bootstrap.storage import create_storage_runtime
from app.core.config import Settings
from app.interfaces.http.dependencies import get_material_service
from app.main import create_app
from app.modules.materials.application.library_service import MaterialService


def _settings(tmp_path):
    return Settings(
        _env_file=None, llm_provider="echo", stt_provider="disabled", tts_provider="browser",
        session_storage="sqlite", sqlite_database_path=str(tmp_path / "old.db"),
        storage_config_path=str(tmp_path / "storage.json"),
    )


def test_storage_runtime_exposes_sibling_adapters_and_owns_connection(tmp_path):
    runtime = create_storage_runtime(_settings(tmp_path))
    assert not hasattr(runtime.interviews, "materials")
    runtime.interviews.close()  # A borrowed adapter cannot close the shared database.
    assert runtime.materials.list_recent("resume", limit=10, offset=0) == []
    runtime.acquire()
    runtime.retire()
    assert runtime.database.connection.execute("SELECT 1").fetchone()[0] == 1
    runtime.release()
    with pytest.raises(sqlite3.ProgrammingError):
        runtime.database.connection.execute("SELECT 1")
    runtime.retire()  # idempotent


async def test_storage_switch_preserves_inflight_request_and_closes_old_connection_afterwards(tmp_path):
    settings = _settings(tmp_path)
    app = create_app(settings, use_config_file=False)
    entered, resume = asyncio.Event(), asyncio.Event()

    @app.post("/_test/paused")
    async def paused(service: MaterialService = Depends(get_material_service)):
        entered.set()
        await resume.wait()
        return service.save(kind="resume", title="在途请求", text="旧数据库中的内容")

    async with app.router.lifespan_context(app):
        old = app.state.storage_runtime
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            task = asyncio.create_task(client.post("/_test/paused"))
            try:
                await asyncio.wait_for(entered.wait(), timeout=2)
                switched = await client.put("/api/v1/settings/storage", json={
                    "provider": "sqlite", "sqlite_database_path": str(tmp_path / "new.db"),
                })
                assert switched.status_code == 200
                assert app.state.storage_runtime is not old
                assert old.database.connection.execute("SELECT 1").fetchone()[0] == 1
                assert (await client.get("/api/v1/materials/library?kind=resume")).json()["items"] == []
            finally:
                resume.set()
            response = await task
            assert response.status_code == 200
            with pytest.raises(sqlite3.ProgrammingError):
                old.database.connection.execute("SELECT 1")
        reopened = create_storage_runtime(settings)
        try:
            assert reopened.materials.get(response.json()["id"]).text == "旧数据库中的内容"
        finally:
            reopened.retire()
