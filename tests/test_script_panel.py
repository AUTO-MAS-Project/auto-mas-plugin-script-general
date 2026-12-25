"""面板动作使用真实挂载校验，网络和 MFW 导入只用替身。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from app.config import ConfigCollection, config_manager
from app.core import Config, Plugin
from app.utils import io as config_io
from app.utils.remote_origin import remote_request
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from auto_mas_general_adapter import panel_api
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
    assert not (await client.get("project")).json()["hint"]["canConvert"]
    body = {"projectPath": str(tmp_path)}
    missing = await client.post("project", json=body)
    assert missing.status_code == 503 and "项目更新" in missing.json()["detail"]
    load = AsyncMock(return_value={"ok": False, "message": "import failed"})
    services["maafw.project.v1.reimport"] = load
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
    assert (
        await client.post("project", json={"projectPath": "other"})
    ).status_code == 409
    add.assert_not_awaited()
    assert (await client.post("project", json=body)).status_code == 400
    load.assert_awaited_once_with(
        {"script_id": str(target), "source_path": str(tmp_path)}
    )
    remove.assert_awaited_once_with(str(target))
    remove.side_effect = RuntimeError("cleanup failed")
    failure = await client.post("project", json=body)
    assert failure.status_code == 400 and failure.json()["detail"] == "import failed"


@pytest.mark.parametrize(
    ("source_name", "expected"), [("我的脚本", "我的脚本"), ("新通用托管", "demo")]
)
async def test_project_name_and_label_survive_maafw_reload(
    panel, monkeypatch, tmp_path, source_name, expected
):
    from maafw_adapter.config import MaaFWConfig

    from auto_mas_general_adapter.config import GeneralConfig

    client, script = panel
    path = tmp_path / "scripts.yaml"
    scripts = Config.ScriptConfig
    config_manager.register_root(scripts, path)
    scripts.add_type(MaaFWConfig)
    await scripts.commit()
    script.info.root_path = tmp_path
    script.info.name = source_name
    await script.commit()
    await config_manager.flush()
    original = config_io.read_dict_file(path)["data"][str(script.uid)]
    (tmp_path / "interface.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(
        Plugin,
        "script_classes",
        lambda: {"MaaFW": MaaFWConfig, "General": GeneralConfig},
    )
    services = {
        "maafw.project.v1.detect_path": AsyncMock(
            return_value={"ok": True, "loadable": True, "name": "demo"}
        ),
        "maafw.project.v1.reimport": AsyncMock(return_value={"ok": True}),
    }
    monkeypatch.setattr(Plugin.services, "get", services.get)
    result = await client.post("project", json={"projectPath": str(tmp_path)})
    assert result.status_code == 200
    uid = result.json()["scriptId"]
    await config_manager.flush()
    data = config_io.read_dict_file(path)["data"]
    assert data[str(script.uid)] == original
    stored = data[uid]["Info"]
    assert (stored["Name"], stored["ProjectLabel"]) == (expected, "demo")
    config_manager.unregister_root(scripts)
    fresh = ConfigCollection.build([GeneralConfig, MaaFWConfig], file=path)
    await fresh.activate()
    assert (fresh[uid].Info.Name, fresh[uid].Info.ProjectLabel) == (expected, "demo")


async def test_debug_bounds_and_timeout(panel, monkeypatch):
    client, _ = panel
    worker = AsyncMock(side_effect=TimeoutError)
    monkeypatch.setattr(panel_api, "debug_pattern_isolated", worker)
    pattern = {"type": "split", "match": "ok"}
    for text in ("a" * (512 * 1024 + 1), "ok\n" * 5000 + "ok"):
        response = await client.post(
            "debug-pattern", json={"pattern": pattern, "logText": text}
        )
        assert response.status_code == 422
    worker.assert_not_awaited()
    response = await client.post(
        "debug-pattern", json={"pattern": pattern, "logText": "ok"}
    )
    assert response.status_code == 408
    worker.assert_awaited_once()
    worker.side_effect = OverflowError
    response = await client.post(
        "debug-pattern", json={"pattern": pattern, "logText": "ok"}
    )
    assert response.status_code == 413 and "结果过大" in response.json()["detail"]


async def test_help_only_serves_known_topics_to_active_panel(panel):
    client, _ = panel
    assert (await client.get("help/manifest")).status_code == 422
    assert (
        await client.get("help/split", headers={"x-plugin-ui-activation": "old"})
    ).status_code == 409
    doc = (await client.get("help/split")).json()
    assert doc["toc"] and "<h2" in doc["html"]
