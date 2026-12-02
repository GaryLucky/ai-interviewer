import pytest
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.main import create_app


def settings_for(tmp_path):
    return Settings(_env_file=None, llm_provider="echo", stt_provider="disabled", tts_provider="browser",
        session_storage="sqlite", sqlite_database_path=str(tmp_path / "banks.db"))


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(settings_for(tmp_path), use_config_file=False)) as client:
        yield client


def bank_with_documents(client):
    bank = client.post('/api/v1/question-banks', json={"title": "Python / Redis"}).json()
    ids = []
    for filename, text in [('python.txt', 'Python GIL 的作用与限制是什么？'), ('redis.md', '# Redis\n\nRedis 持久化 RDB 和 AOF 有什么区别？')]:
        response = client.post(f"/api/v1/question-banks/{bank['id']}/documents", files={'file': (filename, text.encode())})
        assert response.status_code == 201, response.text
        ids.append(response.json()['id'])
    return bank, ids


def create_payload(**extra):
    return dict(jd_text='熟悉 Python 与 Redis，掌握缓存持久化原理', resume_text='负责 Python 订单接口，使用 Redis 缓存', mode='by_question_count', question_limit=3, **extra)


def test_collections_accept_multiple_documents_and_keep_lists_small(client):
    bank, ids = bank_with_documents(client)
    summary = client.get('/api/v1/question-banks').json()['items'][0]
    assert summary['document_count'] == 2
    assert summary['character_count'] > 0
    assert 'documents' not in summary
    detail = client.get(f"/api/v1/question-banks/{bank['id']}").json()
    assert len(detail['documents']) == 2
    assert 'text' not in detail['documents'][0]
    other = client.post('/api/v1/question-banks', json={'title': 'Other'}).json()
    assert client.delete(f"/api/v1/question-banks/{other['id']}/documents/{ids[0]}").status_code == 404
    assert client.patch(f"/api/v1/question-banks/{bank['id']}", json={'title':'Python 基础'}).json()['title'] == 'Python 基础'
    assert client.delete(f"/api/v1/question-banks/{bank['id']}/documents/{ids[0]}").status_code == 204
    assert client.get(f"/api/v1/question-banks/{bank['id']}").json()['document_count'] == 1


def test_bank_snapshots_survive_collection_deletion_and_session_restart(tmp_path):
    settings = settings_for(tmp_path)
    with TestClient(create_app(settings, use_config_file=False)) as client:
        bank, ids = bank_with_documents(client)
    with TestClient(create_app(settings, use_config_file=False)) as client:
        assert client.get('/api/v1/question-banks').json()['items'][0]['document_count'] == 2
        response = client.post('/api/v1/interviews', json=create_payload(interview_format='technical', question_bank_id=bank['id']))
        assert response.status_code == 201, response.text
        session = response.json()
        assert session['interview_format'] == 'technical'
        assert session['question_bank_title'] == 'Python / Redis'
        assert session['current_question']['category'] == 'technical'
        assert session['current_question']['reference_document_ids']
        assert 'question_bank' not in session  # Do not send all bank answers to the renderer.
        client.delete(f"/api/v1/question-banks/{bank['id']}")
        storage = client.app.state.storage_runtime.database
        assert storage.connection.execute('SELECT COUNT(*) FROM question_bank_documents').fetchone()[0] == 0
    with TestClient(create_app(settings, use_config_file=False)) as client:
        stored = client.app.state.interview_repository.get(session['id'])
        assert len(stored.question_bank.documents) == 2
        assert stored.interview_format == 'technical'
        assert client.get(f"/api/v1/interviews/{session['id']}").json()['question_bank_title'] == 'Python / Redis'


def test_pressure_interview_strictly_alternates_even_after_short_answers(client):
    bank, _ = bank_with_documents(client)
    session = client.post('/api/v1/interviews', json=create_payload(interview_format='pressure', question_bank_id=bank['id'])).json()
    assert session['current_question']['category'] == 'project'
    client.post(f"/api/v1/interviews/{session['id']}/start", json={})
    for expected in ['technical', 'project']:
        response = client.post(f"/api/v1/interviews/{session['id']}/answers", json={'question_id': session['current_question']['id'], 'answer_text': '不知道'})
        assert response.status_code == 200, response.text
        session = response.json()['session']
        assert session['current_question']['category'] == expected
        assert not session['current_question']['is_followup']
    assert [q['category'] for q in session['questions']] == ['project', 'technical', 'project']


def test_missing_empty_and_project_bank_are_rejected_and_default_remains_project(client):
    bank = client.post('/api/v1/question-banks', json={'title': 'Empty'}).json()
    assert client.post('/api/v1/interviews', json=create_payload(interview_format='technical', question_bank_id=bank['id'])).status_code == 400
    assert client.post('/api/v1/interviews', json=create_payload(interview_format='technical', question_bank_id='missing')).status_code == 404
    assert client.post('/api/v1/interviews', json=create_payload(question_bank_id=bank['id'])).status_code == 400
    assert client.post('/api/v1/interviews', json=create_payload(interview_format='invalid')).status_code == 422
    session = client.post('/api/v1/interviews', json=create_payload()).json()
    assert session['interview_format'] == 'project'
    assert session['question_bank_id'] is None
    technical = client.post('/api/v1/interviews', json=create_payload(interview_format='technical')).json()
    assert technical['current_question']['category'] == 'technical'
    assert not technical['current_question']['reference_document_ids']
    assert client.post('/api/v1/question-banks', json={'title':'   '}).status_code == 400


def test_damaged_or_blank_document_is_not_saved(client):
    bank = client.post('/api/v1/question-banks', json={'title':'Uploads'}).json()
    for filename, data in [('blank.txt', b'  '), ('bad.pdf', b'broken')]:
        assert client.post(f"/api/v1/question-banks/{bank['id']}/documents", files={'file':(filename,data)}).status_code == 400
    assert client.get(f"/api/v1/question-banks/{bank['id']}").json()['document_count'] == 0
