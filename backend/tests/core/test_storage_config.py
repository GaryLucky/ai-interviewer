from __future__ import annotations

from app.core.config import Settings
from app.core.storage_config import resolve_postgres_connection


def _settings(**overrides) -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="disabled",
        **overrides,
    )


def test_explicit_database_url_takes_precedence(tmp_path) -> None:
    connection = resolve_postgres_connection(
        _settings(
            database_url="postgresql://explicit:secret@db.example:5433/interviews",
            postgres_env_path=str(tmp_path / "missing.env"),
        )
    )

    assert connection.source == "configured"
    assert connection.host_hint == "db.example:5433"
    assert connection.url.startswith("postgresql://explicit:")


def test_local_infra_env_is_resolved_without_persisting_it(tmp_path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text(
        "POSTGRES_USER=local-user\n"
        "POSTGRES_PASSWORD='password with spaces'\n"
        "POSTGRES_DB=interview-db\n",
        encoding="utf-8",
    )

    connection = resolve_postgres_connection(
        _settings(postgres_env_path=str(env_path))
    )

    assert connection.source == "infra_env"
    assert connection.host_hint == "127.0.0.1:5432"
    assert connection.url == (
        "postgresql://local-user:password%20with%20spaces@127.0.0.1:5432/interview-db"
    )


def test_missing_local_infra_env_leaves_postgres_unconfigured(tmp_path) -> None:
    connection = resolve_postgres_connection(
        _settings(postgres_env_path=str(tmp_path / "missing.env"))
    )

    assert connection.source == "none"
    assert connection.url == ""
    assert connection.host_hint == ""
