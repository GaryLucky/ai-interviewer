from types import SimpleNamespace

import pytest

from app.application.ports.materials import MaterialSnapshot
from app.core.exceptions import InvalidRequestError
from app.modules.interviews.application.create_interview import CreateInterview
from app.modules.interviews.domain.entities.interview import EndMode


class Materials:
    def resolve(self, material_id, *, kind):
        return MaterialSnapshot(material_id, kind, "已保存的名称", "库中保存的正文")


class Interviews:
    async def create_session(self, **kwargs):
        return SimpleNamespace(**kwargs)


async def test_creation_can_reuse_material_snapshots_without_any_http_dependencies():
    use_case = CreateInterview(Interviews(), Materials())
    result = await use_case.execute(mode=EndMode.BY_QUESTION_COUNT, resume_material_id="r1", jd_text="临时岗位", question_limit=3)
    assert result.resume_text == "库中保存的正文"
    assert result.resume_material_title == "已保存的名称"
    assert result.jd_material_id is None
    assert result.jd_text == "临时岗位"
    with pytest.raises(InvalidRequestError):
        await use_case.execute(mode=EndMode.BY_QUESTION_COUNT, resume_material_id="r1", resume_text="模糊来源", jd_text="岗位")
