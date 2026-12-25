"""面板动作使用真实挂载校验，网络和 MFW 导入只用替身。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from app.core import Config, Plugin
from app.utils.remote_origin import remote_request
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from auto_mas_general_adapter.panel_api import general_share_service, router


@pytest.fixture
async def panel(scheduler, monkeypatch):
    _, scripts, _, sid = scheduler
    monkeypatch.setattr(
        Plugin,
        "resolve_frontend_surfaces",
        lambda _: {"script": SimpleNamespace(activationId="active")},
    )
    app = FastAPI()
    app.include_router(router)
    async with AsyncClient(
        transport=ASGITransport(app),
        base_url=f"http://localhost/api/plugin/general_adapter/editor/script/{sid}/",
        headers={
            "x-plugin-ui-provider": "general_adapter",
            "x-plugin-ui-activation": "active",
            "x-plugin-ui-page": "script",
            "x-plugin-ui-script": str(sid),
        },
    ) as client:
        yield client, scripts[sid]


async def test_template_and_debug_are_bound_to_active_script(panel, monkeypatch):
    client, script = panel
    upload = AsyncMock()
    monkeypatch.setattr(general_share_service, "upload_script_to_share", upload)
    payload = {"configName": "demo", "description": "test"}
    assert (
        await client.post(
            "template/upload",
            json=payload,
            headers={"x-plugin-ui-script": str(uuid4())},
        )
    ).status_code == 403
    assert (
        await client.post(
            "template/upload",
            json=payload,
            headers={"x-plugin-ui-activation": "expired"},
        )
    ).status_code == 409
    assert (
        await client.post("template/upload", json={**payload, "description": ""})
    ).status_code == 422
    upload.assert_not_awaited()
    assert (
        "risks"
        in (await client.post("template/inspect", json={"configName": "demo"})).json()
    )
    assert (await client.post("template/upload", json=payload)).status_code == 200
    upload.assert_awaited_once_with(str(script.uid), "demo", "test", False)
    result = await client.post(
        "debug-pattern",
        json={"pattern": {"type": "split", "match": "done"}, "logText": "done"},
    )
    assert result.json()["results"][0]["hit"] is True


async def test_project_detection_and_conversion_only_use_saved_directory(
    panel, monkeypatch, tmp_path
):
    client, script = panel
    script.info.root_path = tmp_path
    await script.commit()
    with remote_request():
        assert (await client.get("project")).status_code == 403
    assert (await client.get("project")).json()["hint"] is None
    (tmp_path / "interface.jsonc").write_text("{}", encoding="utf-8")
    hint = (await client.get("project")).json()["hint"]
    assert not hint["canConvert"]
    monkeypatch.setattr(Plugin, "script_classes", lambda: {"MaaFW": object})
    services = {}
    monkeypatch.setattr(Plugin.services, "get", services.get)
    assert (await client.get("project")).json()["hint"]["canConvert"]
    detect = AsyncMock(return_value={"ok": True, "loadable": False})
    services["maafw.project.v1.detect_path"] = detect
    assert (await client.get("project")).json()["hint"] is None
    detect.return_value = {"ok": True, "loadable": True, "name": "demo", "version": "1"}
    assert (await client.get("project")).json()["hint"]["name"] == "demo"
    target = uuid4()
    add = AsyncMock(return_value=(target, None))
    remove = AsyncMock()
    monkeypatch.setattr(Config, "add_script", add)
    monkeypatch.setattr(Config, "del_script", remove)
    load = AsyncMock(return_value={"ok": False, "message": "import failed"})
    services["maafw.project.v1.reimport"] = load
    assert (
        await client.post("project", json={"projectPath": "other"})
    ).status_code == 409
    add.assert_not_awaited()
    body = {"projectPath": str(tmp_path)}
    assert (await client.post("project", json=body)).status_code == 400
    load.assert_awaited_once_with(
        {"script_id": str(target), "source_path": str(tmp_path)}
    )
    remove.assert_awaited_once_with(str(target))
    load.return_value = {"ok": True}
    assert (await client.post("project", json=body)).json() == {"scriptId": str(target)}
    assert add.await_args.kwargs["payload"] == {
        "info": {"name": script.info.name, "project_label": "demo"}
    }
    remove.assert_awaited_once()
