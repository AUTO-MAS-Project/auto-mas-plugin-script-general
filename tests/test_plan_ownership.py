"""计划表归属、兼容写入、复制和回收走真实宿主配置入口。"""

from types import SimpleNamespace

import pytest
from app.config import config_manager
from app.core import Config, Plugin
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from auto_mas_general_adapter.panel_api import router


async def test_owner_is_required_and_cannot_be_reassigned(scheduler):
    _, _, _, sid = scheduler
    other, _ = await Config.add_script("General")
    with pytest.raises(ValueError, match="所属脚本"):
        await Config.add_plan("UniversalPlan")
    _, plan = await Config.add_plan(
        "UniversalPlanConfig",
        script_id=str(sid),
        payload={
            "info": {"name": "轮换计划", "script_id": str(other), "reset_hour": 0}
        },
    )
    assert plan.info.name == "轮换计划" and plan.info.reset_hour == 0
    assert plan.info.script_id == sid
    with pytest.raises(ValueError, match="不可修改"):
        await Config.update_plan(str(plan.uid), {"info": {"script_id": str(other)}})
    assert plan.info.script_id == sid


@pytest.mark.parametrize("legacy", [False, True])
async def test_plan_selection_and_script_copy(scheduler, legacy):
    _, scripts, _, sid = scheduler
    account = next(scripts[sid].users.values())
    other, _ = await Config.add_script("General")
    own, _ = await Config.add_plan("UniversalPlan", script_id=str(sid))
    foreign, _ = await Config.add_plan("UniversalPlan", script_id=str(other))

    async def assign(key):
        payload = (
            {"Info": {"PlanMode": str(key)}}
            if legacy
            else {"info": {"plan_id": str(key)}}
        )
        await Config.update_user(str(sid), str(account.uid), payload)

    await assign(own)
    assert account.info.plan_id == own
    with pytest.raises(ValueError, match="不属于当前脚本"):
        await assign(foreign)
    assert account.info.plan_id == own
    _, copy = await Config.add_script("General", script_id=str(sid))
    assert all(row.info.plan_id == "-" for row in copy.users.values())
    assert account.info.plan_id == own
    directory = Config.data_path / str(sid) / "Plans" / str(own)
    directory.mkdir(parents=True)
    await Config.del_plan(str(own))
    assert account.info.plan_id == "-"
    assert foreign in Config.PlanConfig
    assert not directory.exists()


async def test_failed_removal_keeps_plan_directory_and_reference(scheduler):
    _, scripts, _, sid = scheduler
    account = next(scripts[sid].users.values())
    pid, _ = await Config.add_plan("UniversalPlan", script_id=str(sid))
    await Config.update_user(
        str(sid), str(account.uid), {"info": {"plan_id": str(pid)}}
    )
    directory = Config.data_path / str(sid) / "Plans" / str(pid)
    directory.mkdir(parents=True)
    with pytest.raises(RuntimeError, match="rollback"):
        async with config_manager.transaction():
            await Config.del_plan(str(pid))
            raise RuntimeError("rollback")
    assert directory.exists()
    assert pid in Config.PlanConfig
    assert account.info.plan_id == pid


async def test_editor_only_lists_current_owner_and_checks_activation(
    scheduler, monkeypatch
):
    _, scripts, _, sid = scheduler
    account = next(scripts[sid].users.values())
    pid, plan = await Config.add_plan("UniversalPlan", script_id=str(sid))
    other, _ = await Config.add_script("General")
    await Config.add_plan("UniversalPlan", script_id=str(other))

    def mounts(entry):
        return {
            "plan" if entry is plan else "user": SimpleNamespace(activationId="active")
        }

    monkeypatch.setattr(Plugin, "resolve_frontend_surfaces", mounts)
    app = FastAPI()
    app.include_router(router)
    base = "/api/plugin/general_adapter/editor"
    path = f"{base}/user/{sid}/{account.uid}/plans"
    headers = {
        "x-plugin-ui-provider": "general_adapter",
        "x-plugin-ui-activation": "active",
        "x-plugin-ui-page": "user",
        "x-plugin-ui-script": str(sid),
        "x-plugin-ui-user": str(account.uid),
    }
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://test"
    ) as client:
        assert (await client.get(path)).status_code == 403
        assert (
            await client.get(
                path, headers={**headers, "x-plugin-ui-activation": "expired"}
            )
        ).status_code == 409
        result = await client.get(path, headers=headers)
        assert result.json() == {
            "scriptName": "script",
            "options": [{"label": plan.info.name, "value": str(pid)}],
        }
        state = await client.get(
            f"{base}/plan/{pid}", headers={**headers, "x-plugin-ui-page": "plan"}
        )
        assert state.json() == {
            "scriptName": "script",
            "locked": False,
            "configuredDays": [],
        }


async def test_copy_legacy_account_resets_plan_before_activation(scheduler):
    from uuid import uuid4

    from auto_mas_general_adapter.config import GeneralUserConfig

    original = {"Info": {"Name": "legacy", "PlanMode": str(uuid4())}}
    copy = GeneralUserConfig.build(payload=original)
    await copy.activate(regenerate_uuids=True)
    assert copy.info.plan_id == "-"
    assert copy.info.mode == "independent"
    assert copy.info.name == "legacy"
