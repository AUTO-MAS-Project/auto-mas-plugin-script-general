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
    from app.api.plugin import router as gateway

    app.include_router(router)
    app.include_router(gateway)
    async with AsyncClient(
        transport=ASGITransport(app),
        base_url="http://localhost/api/plugin/general_adapter/",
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
            "share/upload",
            json=payload,
            headers={"x-plugin-ui-script": str(uuid4())},
        )
    ).status_code == 404
    assert (
        await client.post(
            "share/upload",
            json=payload,
            headers={"x-plugin-ui-activation": "expired"},
        )
    ).status_code == 409
    assert (
        await client.post("share/upload", json={**payload, "description": ""})
    ).status_code == 422
    upload.assert_not_awaited()
    assert (
        "risks"
        in (await client.post("share/inspect", json={"configName": "demo"})).json()
    )
    assert (await client.post("share/upload", json=payload)).status_code == 200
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


async def test_debug_input_bounds(panel):
    client, _ = panel
    pattern = {"type": "split", "match": "ok"}
    for text in ("a" * (512 * 1024 + 1), "ok\n" * 5000 + "ok"):
        response = await client.post(
            "debug-pattern", json={"pattern": pattern, "logText": text}
        )
        assert response.status_code == 422


async def test_help_only_serves_known_topics_to_active_panel(panel):
    client, script = panel
    client.base_url = str(client.base_url) + f"editor/script/{script.uid}/"
    assert (await client.get("help/manifest")).status_code == 422
    assert (
        await client.get("help/split", headers={"x-plugin-ui-activation": "old"})
    ).status_code == 409
    doc = (await client.get("help/split")).json()
    assert doc["toc"] and "<h2" in doc["html"]


async def test_share_authorization_uses_current_panel_and_filters_secrets(
    panel, monkeypatch
):
    from auto_mas_general_adapter import panel_api

    client, _ = panel
    center = SimpleNamespace(
        get_status=lambda: {"status": "idle", "token": "private"},
        start_authorization=AsyncMock(
            return_value={
                "verificationUri": "https://example.org/confirm",
                "userCode": "ABCD",
                "interval": 5,
                "deviceCode": "private",
            }
        ),
        poll_authorization=AsyncMock(
            return_value={
                "status": "authorized",
                "username": "user",
                "accessToken": "private",
            }
        ),
        cancel_authorization=AsyncMock(),
    )
    monkeypatch.setattr(panel_api, "ConfigCenter", center)
    rejected = await client.post(
        "share/auth/start", headers={"x-plugin-ui-activation": "old"}
    )
    assert rejected.status_code == 409
    center.start_authorization.assert_not_awaited()
    for action, status in [
        ("status", "idle"),
        ("start", "pending"),
        ("poll", "authorized"),
        ("cancel", "idle"),
    ]:
        response = await client.post(f"share/auth/{action}")
        assert response.status_code == 200 and response.json()["status"] == status
        assert "private" not in response.text
        assert response.headers["cache-control"] == "no-store"
        if action == "start":
            assert response.json()["userCode"] == "ABCD"
    center.cancel_authorization.assert_awaited_once_with()


async def test_local_paths_only_accept_files_within_permitted_roots(
    panel, monkeypatch, tmp_path
):
    client, script = panel
    root, roaming, local, external = (
        tmp_path / name for name in ("root", "roaming", "local", "external")
    )
    for directory in (root, roaming, local, external):
        directory.mkdir()
        (directory / "sample").write_text("test")
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    script.info.root_path = root
    await script.commit()
    (root / "other.LNK").write_text("shortcut")

    async def verify(path, field="script_path", expected="outside"):
        result = await client.post(
            "paths/validate", json={"path": str(path), "field": field}
        )
        assert result.json() == {"status": expected}

    env = (await client.get("env")).json()
    assert set(env) == {"remote", "macOS"} and not env["remote"]
    await verify(root / "sample", expected="allowed")
    await verify(roaming / "sample", "config_path", "allowed")
    await verify(local / "sample", "log_path", "allowed")
    await verify(local / "sample", "config_path")
    await verify(external / "sample")
    await verify(root / ".." / "external" / "sample")
    await verify(root / "other.LNK")
    await verify(root / "missing")
    await verify("sample")
    script.script.config_path_mode = "Folder"
    await script.commit()
    await verify(root, "config_path")
    await verify(root / "sample", "config_path")
    (root / "config").mkdir()
    await verify(root / "config", "config_path", "allowed")
    with remote_request():
        assert (await client.get("env")).json()["remote"]
        assert (
            await client.post(
                "paths/validate",
                json={"path": str(root / "sample"), "field": "script_path"},
            )
        ).status_code == 403
    assert (await client.post("log-preview")).status_code in (404, 405)


async def test_directory_link_cannot_escape_saved_root(panel, tmp_path):
    import sys

    client, script = panel
    root, external = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    external.mkdir()
    (external / "private").write_text("private")
    script.info.root_path = root
    await script.commit()
    link = root / "link"
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(external), str(link))
    else:
        link.symlink_to(external, target_is_directory=True)
    result = await client.post(
        "paths/validate", json={"path": str(link / "private"), "field": "log_path"}
    )
    assert result.json() == {"status": "outside"}
