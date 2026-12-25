"""日期模板使用同一条原生配置任务链，禁止通过计划参数改变脚本或文件归属。"""

import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from app.models.task import TaskMode

from auto_mas_general_adapter import auto_proxy
from auto_mas_general_adapter.universal_plan import plan_directory


async def _session(scheduler, paths, tmp_path, monkeypatch, folder=False):
    manager, scripts, _, sid = scheduler
    monkeypatch.chdir(paths.work_path)
    script = scripts[sid]
    exe = tmp_path / "settings.exe"
    exe.touch()
    native = tmp_path / "config" / "settings.ini"
    native.parent.mkdir()
    native.write_bytes(b"original")
    script.script.script_path = exe
    script.script.config_path = native.parent if folder else native
    script.script.config_path_mode = "Folder" if folder else "File"
    script.script.log_path = tmp_path / "run.log"
    await script.commit()
    _, plan = await paths.add_plan("UniversalPlanConfig", script_id=str(sid))
    day = plan_directory(
        data_path=paths.data_path, script_id=str(sid), plan=plan, day="Monday"
    )
    monkeypatch.setattr(auto_proxy.ProcessManager, "kill", AsyncMock())
    monkeypatch.setattr(auto_proxy.process, "kill_process", AsyncMock())
    return manager, script, plan, native, day


def _selection(sid, pid, day="Monday", user="default"):
    return {
        0: {
            "uid": str(sid),
            "children": {
                0: {"uid": str(user), "params": {"plan_id": str(pid), "plan_day": day}}
            },
        }
    }


@pytest.mark.parametrize(
    ("folder", "action", "exists"),
    [
        (False, "save", True),
        (True, "save", True),
        (False, "save", False),
        (True, "close", True),
        (False, "timeout", True),
        (True, "close", False),
    ],
)
async def test_plan_session_restores_original_and_only_saves_selected_day(
    scheduler, isolated_app_paths, tmp_path, monkeypatch, folder, action, exists
):
    manager, script, plan, native, day = await _session(
        scheduler, isolated_app_paths, tmp_path, monkeypatch, folder
    )
    if exists:
        day.mkdir(parents=True)
        (day / native.name).write_bytes(b"previous")
    runtime = day.parent / "Users" / str(uuid4()) / "ConfigFile"
    runtime.mkdir(parents=True)
    (runtime / native.name).write_bytes(b"isolated")
    launched = asyncio.Event()
    seen = []

    async def launch(*args, **kwargs):
        seen.append(native.read_bytes())
        native.write_bytes(b"edited")
        launched.set()

    monkeypatch.setattr(auto_proxy.ProcessManager, "open_process", launch)
    task = await manager.start(TaskMode.SCRIPT_CONFIG, _selection(script.uid, plan.uid))
    await asyncio.wait_for(launched.wait(), 4)
    locked = plan.is_locked
    await asyncio.wait_for(manager.stop(task, native_config_action=action), 4)
    assert seen == [b"previous" if exists else b"original"]
    assert locked and not plan.is_locked
    assert native.read_bytes() == b"original"
    if action == "save":
        assert (day / native.name).read_bytes() == b"edited"
    elif exists:
        assert (day / native.name).read_bytes() == b"previous"
    else:
        assert not day.exists()
    assert (runtime / native.name).read_bytes() == b"isolated"
    assert not (
        isolated_app_paths.data_path / str(script.uid) / "Default" / "ConfigFile"
    ).exists()


@pytest.mark.parametrize(
    "invalid", ["foreign", "missing", "traversal", "mode", "account", "locked", "view"]
)
async def test_invalid_plan_session_never_launches_or_overwrites(
    scheduler, isolated_app_paths, tmp_path, monkeypatch, invalid
):
    manager, script, plan, native, day = await _session(
        scheduler, isolated_app_paths, tmp_path, monkeypatch
    )
    pid, group, user = plan.uid, "Monday", "default"
    mode = TaskMode.SCRIPT_CONFIG
    if invalid == "foreign":
        other, _ = await isolated_app_paths.add_script("General")
        pid, _ = await isolated_app_paths.add_plan(
            "UniversalPlan", script_id=str(other)
        )
    elif invalid == "missing":
        pid = uuid4()
    elif invalid == "traversal":
        group = "../Tuesday"
    elif invalid == "mode":
        group = "Day1"
    elif invalid == "account":
        user = next(iter(script.users.keys()))
    elif invalid == "view":
        mode = TaskMode.SCRIPT_VIEW
    ticket = await plan.lock_s() if invalid == "locked" else None
    launch = AsyncMock()
    monkeypatch.setattr(auto_proxy.ProcessManager, "open_process", launch)
    try:
        task = await manager.start(mode, _selection(script.uid, pid, group, user))
        run = manager.task_handler[task]
        await asyncio.wait_for(run.accomplish.wait(), 4)
        launch.assert_not_awaited()
        assert not day.exists() and native.read_bytes() == b"original"
    finally:
        if ticket is not None:
            await plan.unlock(ticket)
    assert not plan.is_locked


@pytest.mark.parametrize("failure", ["missing-source", "swap"])
async def test_failed_save_preserves_day_and_unlocks_plan(
    scheduler, isolated_app_paths, tmp_path, monkeypatch, failure
):
    from auto_mas_core.host.utils import io

    manager, script, plan, native, day = await _session(
        scheduler, isolated_app_paths, tmp_path, monkeypatch
    )
    day.mkdir(parents=True)
    (day / native.name).write_bytes(b"previous")
    launched = asyncio.Event()

    async def launch(*args, **kwargs):
        if failure == "missing-source":
            native.unlink()
        else:
            native.write_bytes(b"edited")
        launched.set()

    original_swap = io.swap_in_dir

    def swap(staging, destination, *args, **kwargs):
        if destination == day:
            raise PermissionError("template is occupied")
        return original_swap(staging, destination, *args, **kwargs)

    monkeypatch.setattr(io, "swap_in_dir", swap)
    monkeypatch.setattr(auto_proxy.ProcessManager, "open_process", launch)
    task = await manager.start(TaskMode.SCRIPT_CONFIG, _selection(script.uid, plan.uid))
    run = manager.task_handler[task]
    await asyncio.wait_for(launched.wait(), 4)
    await asyncio.wait_for(manager.stop(task, native_config_action="save"), 4)
    assert not plan.is_locked
    assert native.read_bytes() == b"original"
    assert (day / native.name).read_bytes() == b"previous"
    assert run.task_info.script_list[0].user_list[0].status == "异常"
