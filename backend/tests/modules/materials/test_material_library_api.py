"""Durable material reuse, parsing and interview snapshot isolation."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _settings(tmp_path):
    return Settings(
        _env_file=None, llm_provider="echo", stt_provider="disabled", tts_provider="browser",
        sqlite_database_path=str(tmp_path / "library.sqlite3"), session_storage="sqlite",
    )


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(_settings(tmp_path), use_config_file=False)) as client:
        yield client


def _save(client, kind="resume", title="后端版", text="负责 Python 订单系统开发"):
    response = client.post("/api/v1/materials/library", json={"kind": kind, "title": title, "text": text})
    assert response.status_code == 201, response.text
    return response.json()


def test_saved_materials_survive_backend_restart_and_interview_ttl(tmp_path):
    settings = _settings(tmp_path)
    with TestClient(create_app(settings, use_config_file=False)) as client:
        resume = _save(client)
        jd = _save(client, "jd", "Python 岗位", "熟悉 Python")
        session = client.post("/api/v1/interviews", json={
            "resume_material_id": resume["id"], "jd_material_id": jd["id"],
            "mode": "by_question_count", "question_limit": 3,
        }).json()
        repo = client.app.state.interview_repository
        with repo._connection:
            repo._connection.execute("UPDATE interview_sessions SET expires_at = '2000-01-01' WHERE id = ?", (session["id"],))
        repo.sweep()
    with TestClient(create_app(settings, use_config_file=False)) as client:
        assert client.get(f"/api/v1/materials/library/{resume['id']}").json()["text"] == resume["text"]
        assert client.get("/api/v1/materials/library", params={"kind": "jd"}).json()["items"][0]["id"] == jd["id"]


def test_library_list_is_filtered_paginated_and_returns_summary(client):
    _save(client)
    newer = _save(client, title="数据分析版", text="使用 SQL 优化数据查询")
    _save(client, "jd", "数据岗位", "熟悉 SQL")
    first = client.get("/api/v1/materials/library", params={"kind": "resume", "limit": 1}).json()
    assert len(first["items"]) == 1
    assert first["items"][0]["id"] == newer["id"]
    assert "text" not in first["items"][0]
    assert first["items"][0]["character_count"] == len(newer["text"])
    assert first["next_offset"] == 1
    second = client.get("/api/v1/materials/library", params={"kind": "resume", "limit": 1, "offset": 1}).json()
    assert not second["has_more"]


def test_selected_materials_are_snapshotted_before_rename_and_delete(client):
    resume = _save(client)
    jd = _save(client, "jd", "Python 岗位", "熟悉 Python 后端开发")
    response = client.post("/api/v1/interviews", json={
        "resume_material_id": resume["id"], "jd_material_id": jd["id"],
        "mode": "by_question_count", "question_limit": 3,
    })
    assert response.status_code == 201, response.text
    session = response.json()
    assert session["resume_text"] == resume["text"]
    assert session["jd_text"] == jd["text"]
    assert session["resume_material_title"] == resume["title"]
    assert client.patch(f"/api/v1/materials/library/{resume['id']}", json={"title": "新版名称"}).status_code == 200
    assert client.delete(f"/api/v1/materials/library/{resume['id']}").status_code == 204
    assert client.delete(f"/api/v1/materials/library/{jd['id']}").status_code == 204
    restored = client.get(f"/api/v1/interviews/{session['id']}").json()
    assert restored["resume_text"] == resume["text"]
    assert restored["resume_material_title"] == resume["title"]
    assert restored["jd_text"] == jd["text"]


def test_upload_parses_and_saves_distinct_resumes(client):
    ids = []
    for filename, text in [("backend.txt", "张三：负责 Python 开发"), ("data.md", "# 数据分析版\n\n熟悉 SQL")]:
        response = client.post("/api/v1/materials/library/upload", data={"kind": "resume"}, files={"file": (filename, text.encode("utf-8"))})
        assert response.status_code == 201, response.text
        material = response.json()["material"]
        assert material["source_filename"] == filename
        assert material["text"]
        ids.append(material["id"])
    assert len(set(ids)) == 2
    assert len(client.get("/api/v1/materials/library", params={"kind": "resume"}).json()["items"]) == 2


def test_failed_upload_and_blank_input_do_not_create_records(client):
    assert client.post("/api/v1/materials/library/upload", data={"kind": "resume"}, files={"file": ("blank.txt", b"   ")}).status_code == 400
    assert client.post("/api/v1/materials/library", json={"kind": "jd", "title": "  ", "text": "Python"}).status_code == 422
    assert client.get("/api/v1/materials/library", params={"kind": "resume"}).json()["items"] == []


def test_upload_removes_nul_from_parsed_pdf_before_saving(client, monkeypatch):
    from unstructured.documents.elements import Text
    from unstructured.partition import pdf
    from tests.infrastructure.test_extract import _pdf_bytes

    monkeypatch.setattr(pdf, "partition_pdf", lambda **kwargs: [Text("张\x00三 Python 开发")])
    response = client.post(
        "/api/v1/materials/library/upload", data={"kind": "resume"},
        files={"file": ("resume.pdf", _pdf_bytes(with_text=True), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    material = response.json()["material"]
    assert material["text"] == "张三 Python 开发"
    assert client.get(f"/api/v1/materials/library/{material['id']}").json()["text"] == material["text"]


def test_original_pdf_bytes_are_previewable_and_deleted_with_material(client):
    from tests.infrastructure.test_extract import _pdf_bytes

    data = _pdf_bytes(with_text=True)
    response = client.post(
        "/api/v1/materials/library/upload", data={"kind": "resume"},
        files={"file": ("中文简历.pdf", data, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    material = response.json()["material"]
    assert material["has_source_file"]
    assert client.get("/api/v1/materials/library", params={"kind": "resume"}).json()["items"][0]["has_source_file"]
    source = client.get(f"/api/v1/materials/library/{material['id']}/source")
    assert source.status_code == 200
    assert source.content == data
    assert source.headers["content-type"] == "application/pdf"
    assert source.headers["content-disposition"].startswith("inline;")
    assert source.headers["cache-control"] == "no-store"
    assert "text" not in client.get("/api/v1/materials/library", params={"kind": "resume"}).json()["items"][0]
    assert client.delete(f"/api/v1/materials/library/{material['id']}").status_code == 204
    assert client.get(f"/api/v1/materials/library/{material['id']}/source").status_code == 404


def test_legacy_material_without_source_can_still_be_read(client):
    material = _save(client)
    assert not material["has_source_file"]
    assert client.get(f"/api/v1/materials/library/{material['id']}").json()["text"]
    assert client.get(f"/api/v1/materials/library/{material['id']}/source").status_code == 404


def test_wrong_kind_missing_id_and_ambiguous_source_are_rejected(client):
    resume = _save(client)
    body = {"jd_material_id": resume["id"], "resume_text": "简历内容", "mode": "by_question_count", "question_limit": 3}
    assert client.post("/api/v1/interviews", json=body).status_code == 400
    assert client.post("/api/v1/interviews", json={**body, "jd_text": "不能同时提供"}).status_code == 422
    client.delete(f"/api/v1/materials/library/{resume['id']}")
    assert client.post("/api/v1/interviews", json=body).status_code == 404


def test_temporary_jd_and_saved_resume_can_be_combined(client):
    resume = _save(client)
    response = client.post("/api/v1/interviews", json={
        "resume_material_id": resume["id"], "jd_text": "本次临时岗位要求：熟悉 Python",
        "mode": "by_question_count", "question_limit": 3,
    })
    assert response.status_code == 201
    assert response.json()["jd_material_id"] is None
    assert response.json()["resume_material_id"] == resume["id"]
