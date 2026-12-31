"""计划表归属、兼容写入、复制和回收走真实宿主配置入口。"""

import sys
from types import SimpleNamespace

import pytest
from app.config import config_manager
from app.core import Config, Plugin
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from auto_mas_general_adapter.panel_api import router

from .support import create_plan


async def test_owner_cannot_be_reassigned(scheduler):
    _, _, _, sid = scheduler
    other, _ = await Config.add_script("General")
    _, plan = await create_plan(sid, name="轮换计划", reset_hour=0)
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
    own, _ = await create_plan(sid)
    foreign, _ = await create_plan(other)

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
    pid, _ = await create_plan(sid)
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


@pytest.mark.parametrize("link_parent", [False, True])
async def test_removing_a_plan_never_follows_a_directory_link(
    scheduler, tmp_path, link_parent
):
    _, _, _, sid = scheduler
    pid, _ = await create_plan(sid)
    plans = Config.data_path / str(sid) / "Plans"
    link = plans if link_parent else plans / str(pid)
    link.parent.mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "other-data"
    directory = outside / str(pid) if link_parent else outside
    directory.mkdir(parents=True)
    original = directory / "settings.ini"
    original.write_bytes(b"keep")
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside, target_is_directory=True)
    await Config.del_plan(str(pid))
    assert pid not in Config.PlanConfig
    assert original.read_bytes() == b"keep"


async def test_editor_only_lists_current_owner_and_checks_activation(
    scheduler, monkeypatch
):
    _, scripts, _, sid = scheduler
    account = next(scripts[sid].users.values())
    pid, plan = await create_plan(sid)
    other, _ = await Config.add_script("General")
    await create_plan(other)

    def mounts(entry):
        return {
            "plan" if entry is plan else "user": SimpleNamespace(activationId="active")
        }

    monkeypatch.setattr(Plugin, "resolve_frontend_surfaces", mounts)
    from app.api.plugin import router as gateway

    app = FastAPI()
    app.include_router(router)
    app.include_router(gateway)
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
        # 声明式兜底页只提供 configUid，不能依赖原生面板的激活请求头。
        hint = next(
            item for item in account.ui.hints["info"] if item["field"] == "plan_id"
        )
        assert hint["depends_on"] == {"configUid": "$uid"}
        url = f"/api/plugin/general_adapter/options/{hint['option_source']}"
        choices = await client.get(
            url, params={"configUid": str(account.uid), "locale": "en-US"}
        )
        assert choices.json()["data"] == [
            {"value": "-", "label": "Fixed configuration"},
            {"value": str(pid), "label": plan.info.name},
        ]
        assert (
            await client.get(url, params={"configUid": str(other)})
        ).status_code == 404
        assert (await client.get(url)).status_code == 400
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
