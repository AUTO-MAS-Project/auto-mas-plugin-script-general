"""队列指定账号的准入结果与完成后电源操作。"""

import asyncio
from typing import cast
from unittest.mock import AsyncMock, Mock, patch

import pytest
from app.core import Publisher
from app.core.ws import protocol
from app.models.config import (
    QueueConfig,
    QueueItem,
)
from app.models.task import TaskMode, TaskTriggerReason
from app.utils.contracts.power import PowerSignal

from auto_mas_general_adapter.manager import GeneralExpander


@pytest.mark.asyncio
@pytest.mark.parametrize("keep_valid_item", [False, True])
async def test_queue_power_after_selected_account_deleted_during_pre_script(
    scheduler, isolated_app_paths, tmp_path, monkeypatch, keep_valid_item
):
    manager, scripts, queues, sid = scheduler
    script = scripts[sid]
    first, second = script.users.keys()
    pre_script = tmp_path / "before.py"
    pre_script.touch()
    executable = tmp_path / "script.exe"
    executable.touch()
    script.script.script_path = executable
    script.script.config_path_mode = "File"
    script.script.config_path = tmp_path / "settings.ini"
    script.script.log_path = tmp_path / "script.log"
    await script.commit()
    qid = queues.add(
        QueueConfig,
        payload={
            "Info": {
                "AfterAccomplish": PowerSignal.SHUTDOWN,
                "IfScriptBeforeTask": True,
                "ScriptBeforeTask": pre_script,
            }
        },
    )
    await queues.commit()
    items = queues[qid].QueueItem
    items.add(QueueItem, payload={"Info": {"ScriptId": sid, "UserIds": [first]}})
    if keep_valid_item:
        items.add(QueueItem, payload={"Info": {"ScriptId": sid, "UserIds": [second]}})
    await items.commit()

    before_started = asyncio.Event()
    before_finished = asyncio.Event()

    async def wait_in_pre_script(path, label):
        assert path == pre_script
        before_started.set()
        await before_finished.wait()

    async def run_script_account(self, task):
        await task.user_info.set_state(status="完成")

    monkeypatch.chdir(isolated_app_paths.work_path)
    monkeypatch.setattr(manager, "plugin_expander", GeneralExpander)
    monkeypatch.setattr(GeneralExpander, "spawn", run_script_account)
    monkeypatch.setattr("auto_mas_general_adapter.manager.Notify", AsyncMock())
    monkeypatch.setattr(
        "app.task.script_expander.execute_script_task", wait_in_pre_script
    )

    with patch("app.core.Power.set_signal", AsyncMock()) as set_signal:
        task_id = await manager.start(
            TaskMode.AUTO_PROXY, {0: {"uid": str(qid)}}, trigger=TaskTriggerReason.TIMED
        )
        run = manager.task_handler[task_id]
        await asyncio.wait_for(before_started.wait(), 4)
        assert [u.user_id for u in run.task_info.script_list[0].user_list] == [
            str(first)
        ]
        script.users.remove(first)
        await script.users.commit()
        before_finished.set()
        await asyncio.wait_for(run.accomplish.wait(), 4)

    assert run.task_info.status == "error"
    (missing,) = run.task_info.script_list[0].user_list
    assert missing.user_id == str(first) and missing.status == "异常"
    if keep_valid_item:
        (user,) = run.task_info.script_list[1].user_list
        assert user.user_id == str(second)
        assert user.status == "完成"
        set_signal.assert_awaited_once_with(
            PowerSignal.SHUTDOWN, overwrite=False, delay=60
        )
    else:
        set_signal.assert_not_awaited()
        assert any(
            call.kwargs["id"] == str(task_id)
            and call.kwargs["type"] == protocol.TASK_NOTICE
            and call.kwargs["data"].level == "warning"
            and "跳过完成后电源操作" in call.kwargs["data"].message
            for call in cast(AsyncMock, Publisher.send).await_args_list
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("expired", [True, False])
@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        ("missing_log", "未填写日志路径"),
        ("device", "模拟器已被占用"),
        ("snapshot", "原生配置文件被占用"),
    ],
)
async def test_general_queue_power_when_preparation_fails(
    scheduler, tmp_path, monkeypatch, expired, failure, reason
):
    manager, scripts, queues, sid = scheduler
    script = scripts[sid]
    first, _ = script.users.keys()
    executable = tmp_path / "script.exe"
    executable.touch()
    script.script.script_path = executable
    script.script.config_path_mode = "File"
    script.script.config_path = tmp_path / "settings.ini"
    if failure != "missing_log":
        script.script.log_path = tmp_path / "script.log"
    await script.commit()
    if expired:
        script.users[first].info.remained_day = 0
        await script.users[first].commit()

    qid = queues.add(
        QueueConfig, payload={"Info": {"AfterAccomplish": PowerSignal.SHUTDOWN}}
    )
    await queues.commit()
    items = queues[qid].QueueItem
    items.add(QueueItem, payload={"Info": {"ScriptId": sid, "UserIds": [first]}})
    await items.commit()

    if failure == "device":
        monkeypatch.setattr(
            "app.task.script_expander.acquire_configured_device",
            AsyncMock(side_effect=RuntimeError(reason)),
        )
    elif failure == "snapshot":
        monkeypatch.setattr(
            "auto_mas_general_adapter.native_config.commit_native_file_snapshot",
            Mock(side_effect=PermissionError(reason)),
        )

    with patch("app.core.Power.set_signal", AsyncMock()) as set_signal:
        task_id = await manager.start(
            TaskMode.AUTO_PROXY, {0: {"uid": str(qid)}}, trigger=TaskTriggerReason.TIMED
        )
        run = manager.task_handler[task_id]
        await asyncio.wait_for(run.accomplish.wait(), 4)

    (row,) = run.task_info.script_list
    assert row.status == "异常"
    assert reason in row.log
    assert [user.user_id for user in row.user_list] == [str(first)]
    if expired:
        set_signal.assert_not_awaited()
    else:
        set_signal.assert_awaited_once_with(
            PowerSignal.SHUTDOWN, overwrite=False, delay=60
        )
