"""Run against a matching host checkout with isolated persistence and data paths."""

import os
import sys
from pathlib import Path

import pytest

project = Path(__file__).resolve().parents[1]
# 工作流已通过 PYTHONPATH 提供匹配的宿主，直接测试安装后的插件。
if os.environ.get("GITHUB_ACTIONS") != "true":
    source_setting = os.environ.get("AUTO_MAS_HOST_SOURCE")
    source = (
        Path(source_setting).resolve()
        if source_setting
        else next(
            (parent for parent in project.parents if (parent / "app/config").is_dir()),
            None,
        )
    )
    if source is None or not (source / "app/config").is_dir():
        raise pytest.UsageError(
            "Set AUTO_MAS_HOST_SOURCE to the AUTO-MAS host checkout."
        )

    adapter = Path(os.environ.get("AUTO_MAS_ADAPTER_SITE", project / "src")).resolve()
    sys.path[:0] = [
        str(project),
        str(adapter),
        str(source),
        str(source / "plugins/auto_mas_core/src"),
    ]


@pytest.fixture(autouse=True)
def isolated_app_paths(tmp_path_factory, monkeypatch):
    from app.config import config_manager
    from app.core import Config

    roots = dict(config_manager._roots)
    config_manager._roots.clear()
    workspace = tmp_path_factory.mktemp("general-host")
    monkeypatch.chdir(workspace)
    for name, directory in {
        "work_path": ".",
        "install_path": ".",
        "data_path": "data",
        "backup_path": "backup",
        "config_path": "config",
        "debug_path": "debug",
        "history_path": "history",
        "script_path": "script",
        "temp_path": "temp",
        "plugins_path": "plugins",
    }.items():
        target = workspace / directory
        target.mkdir(exist_ok=True)
        monkeypatch.setattr(Config, name, target)
    monkeypatch.setattr(Config, "log_path", Config.debug_path / "app.log")
    monkeypatch.setattr(Config, "database_path", Config.data_path / "data.db")
    yield Config
    handle = config_manager._save_handle
    if handle is not None and not handle.done() and not handle.get_loop().is_closed():
        handle.cancel()
    config_manager._save_handle = None
    config_manager._roots.clear()
    config_manager._roots.update(roots)


@pytest.fixture
async def scheduler(monkeypatch, isolated_app_paths):
    """以真实插件生命周期验证配置、执行、服务与卸载。"""
    import asyncio
    from contextlib import nullcontext
    from unittest.mock import AsyncMock, MagicMock

    from app.config import ConfigCollection, config_manager
    from app.core import Config, Plugin
    from app.core.background_tasks import BackgroundTaskRegistry
    from app.core.task_manager import _TaskManager
    from app.models.config import PluginRecord, PluginRegistryCollection, QueueConfig

    from auto_mas_general_adapter import PLUGIN

    scripts = ConfigCollection.build()
    plans = ConfigCollection.build()
    queues = ConfigCollection.build([QueueConfig])
    registry = PluginRegistryCollection.build()
    for key, col in [
        ("ScriptConfig", scripts),
        ("PlanConfig", plans),
        ("QueueConfig", queues),
        ("plugin_registry", registry),
    ]:
        monkeypatch.setattr(Config, key, col)
        monkeypatch.setitem(config_manager._collections, key, col)
        await col.activate()
    monkeypatch.setattr(Plugin, "script_types", {})
    uid = registry.add(
        PluginRecord,
        payload={"info": {"plugin_name": "general_adapter", "state": "disabled"}},
    )
    await registry.commit()
    record = registry[uid]
    record._plugin_cls = PLUGIN
    await Plugin.enable(record)
    sid, _ = await Config.add_script("General", payload={"info": {"name": "script"}})
    for name in ("first", "second"):
        uid, user = await Config.add_user(str(sid))
        user.info.name = name
        user.info.mode = "independent"
        await user.commit()
    manager = _TaskManager()
    manager.plugin_expander = Plugin.resolve_script_expander
    notify = MagicMock()
    notify.task_notification_batch.side_effect = lambda **kwargs: nullcontext()
    background = BackgroundTaskRegistry()
    import app.core as core_module
    from app.core import task_manager as task_manager_module
    from app.core.power import _PowerManager
    from app.core.ws import Publisher
    from app.task import prefetch as prefetch_module
    from app.task import script_expander as script_expander_module

    power = _PowerManager()
    # 使用 monkeypatch 与用例体内的 monkeypatch.setattr 共享 LIFO 撤销栈，
    # 避免 patch 与 monkeypatch 拆卸顺序交错把 Publisher.send 等全局属性永久留在 Mock 上。
    monkeypatch.setattr(task_manager_module, "TaskManager", manager)
    monkeypatch.setattr(core_module, "Power", power)
    monkeypatch.setattr(core_module, "BackgroundTaskManager", background)
    monkeypatch.setattr(prefetch_module, "BackgroundTaskManager", background)
    monkeypatch.setattr(Config, "ScriptConfig", scripts)
    monkeypatch.setattr(Config, "QueueConfig", queues)
    monkeypatch.setitem(config_manager._collections, "ScriptConfig", scripts)
    monkeypatch.setattr(script_expander_module, "Notify", notify)
    monkeypatch.setattr(Publisher, "send", AsyncMock(return_value=True))
    try:
        yield manager, scripts, queues, sid
    finally:
        for run in list(manager._running.values()):
            await asyncio.wait_for(run.stop(), 3)
        await power.cancel_power_task()
        assert await background.shutdown(timeout=3)
        await Plugin.disable(record)
