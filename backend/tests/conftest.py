"""Shared fixtures.

Every test runs against the offline provider and a fake clock, so the suite
needs no API key, no network and no sleeping — including the time-expiry
scenarios, which are driven by advancing the clock rather than waiting.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import Settings
from app.modules.interviews.infrastructure.repositories.sqlite import SQLiteInterviewRepository
from app.modules.interviews.application.interview_service import InterviewService
from app.infrastructure.ai.echo_provider import EchoProvider

JD_TEXT = (
    "å²—ä½ï¼šé«˜çº§åŽç«¯å·¥ç¨‹å¸ˆã€‚"
    "è¦æ±‚ 3 å¹´ä»¥ä¸Š Python åŽç«¯ç»éªŒï¼Œç†Ÿæ‚‰ FastAPIï¼Œæœ‰åˆ†å¸ƒå¼ç³»ç»Ÿä¸Žé«˜å¹¶å‘ç»éªŒï¼Œ"
    "负责核心交易链路的稳定性建设。"
)
RESUME_TEXT = (
    "å¼ ä¸‰ï¼Œ5 å¹´åŽç«¯å¼€å‘ç»éªŒã€‚"
    "åœ¨ä¸Šä¸€å®¶å…¬å¸ä¸»å¯¼è®¢å•ç³»ç»Ÿçš„å¾®æœåŠ¡æ‹†åˆ†ï¼ŒæŠŠæŽ¥å£è¶…æ—¶çŽ‡ä»Ž 3% é™åˆ° 0.2%ã€‚"
    "ç†Ÿæ‚‰ Pythonã€FastAPIã€PostgreSQL å’Œ Kafkaã€‚"
)


class FakeClock:
    """Controllable stand-in for ``datetime.now``.

    Time-based end conditions are the trickiest part of the spec, and testing
    them by sleeping would make the suite slow and flaky.
    """

    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> datetime:
        self.now += timedelta(**kwargs)
        return self.now


@pytest.fixture
def settings() -> Settings:
    # _env_file=None so a developer's local .env cannot change test behaviour.
    return Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="disabled",
        max_followups_per_question=1,
        overrun_grace_seconds=60,
        time_warning_seconds=60,
    )


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc))


@pytest.fixture
def repository(tmp_path) -> SQLiteInterviewRepository:
    return SQLiteInterviewRepository(
        database_path=tmp_path / "interviews.sqlite3",
        ttl_seconds=3600,
    )


@pytest.fixture
def service(
    repository: SQLiteInterviewRepository,
    settings: Settings,
    clock: FakeClock,
) -> InterviewService:
    return InterviewService(
        repository=repository,
        llm=EchoProvider(),
        settings=settings,
        clock=clock,
    )

