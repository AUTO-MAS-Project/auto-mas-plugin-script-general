import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, Mock

import pytest
import pytest_asyncio
from app.config import ConfigCollection, config_manager
from app.core.history import HistoryStore
from app.models.task import TaskMode
from app.plugin.base.emulator import EmulatorControl
from app.plugin.base.game import DeviceHandle
from app.utils import UTC4

from auto_mas_general_adapter import auto_proxy as AutoProxy
from auto_mas_general_adapter import weekly
from auto_mas_general_adapter.localization import statistics_payload
from auto_mas_general_adapter.manager import GeneralExpander

from .support import create_runtime_tree


def test_statistics_follow_saved_language_without_translating_failures(
    isolated_app_paths,
):
    settings = isolated_app_paths.config_path / "frontend_config.json"
    report = {"user_info": "Demo", "start_time": "10:00", "end_time": "10:05"}
    default = statistics_payload(report, True)
    assert "代理任务全部完成" in default.text

    settings.write_text('{"language": "en-US"}', encoding="utf-8")
    message = statistics_payload(report, True)
    assert message.title.endswith("|√|  Auto-run statistics for Demo")
    assert message.text == (
        "Start time: 10:00\nEnd time: 10:05\n"
        "General script result: All auto-run tasks completed\n\n"
    )
    failure = statistics_payload({**report, "user_result": "原始原因"}, False)
    assert "General script result: 原始原因" in failure.text

    settings.write_text('{"language": "ja-JP"}', encoding="utf-8")
    assert "すべての代行タスクが完了しました" in statistics_payload(report, True).text
    for damaged in ('{"language": "../unknown"}', "null", "{"):
        settings.write_text(damaged, encoding="utf-8")
        assert statistics_payload(report, True).text == default.text


@pytest_asyncio.fixture
async def weekly_account(scheduler, isolated_app_paths, monkeypatch):
    _, scripts, _, sid = scheduler
    first = next(iter(scripts[sid].users.values()))
    await isolated_app_paths.update_user(
        str(sid),
        str(first.uid),
        {"weekly": {"enabled": True}, "info": {"mode": "native"}},
    )
    assert first.weekly.enabled and first.info.mode == "native"
    history = HistoryStore()
    await history.initialize(video_limit_bytes=0)
    monkeypatch.setattr("auto_mas_general_adapter.auto_proxy.History", history)
    try:
        yield first
    finally:
        await history.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mode, outcome",
    [
        ("File", "success"),
        ("Folder", "success"),
        ("File", "error"),
        ("File", "stop_during_replay"),
        ("File", "removed_before_launch"),
        ("Folder", "removed_before_launch"),
        ("File", "inject_failed"),
    ],
)
async def test_weekly_retry_and_next_account_read_their_own_config(
    scheduler,
    isolated_app_paths,
    weekly_account,
    tmp_path,
    tmp_path_factory,
    monkeypatch,
    mode,
    outcome,
):
    manager, scripts, _, sid = scheduler
    # 为按账号嵌套的计划运行副本预留 Windows 路径长度。
    monkeypatch.setattr(
        isolated_app_paths, "data_path", tmp_path_factory.mktemp("weekly_account")
    )
    script = scripts[sid]
    native = tmp_path / "external" / "settings.ini"
    native.parent.mkdir()
    native.write_text("native")
    exe = tmp_path / "script.exe"
    exe.touch()
    # 日志可位于独立目录；选中旧日期的文件时仍应监控本轮生成的同目录日志。
    log_dir = tmp_path / "redirected-local" / "logs"
    log_dir.mkdir(parents=True)
    daily = mode == "Folder"
    log = log_dir / (datetime.now().strftime("%Y-%m-%d.log") if daily else "script.log")
    selected_log = log_dir / "2000-01-01.log" if daily else log
    selected_log.touch()
    script.script.script_path = exe
    script.script.config_path_mode = mode
    script.script.config_path = native if mode == "File" else native.parent
    script.script.log_path = selected_log
    script.script.log_path_format = "%Y-%m-%d" if daily else ""
    script.script.log_time_format = "%Y-%m-%d %H:%M:%S.%f"
    script.script.log_time_end = 26
    script.script.success_log = "DONE"
    script.script.error_log = "FAIL"
    script.script.update_config_mode = "Always"
    script.run.run_times_limit = 2
    await script.commit()

    data = isolated_app_paths.data_path / str(sid)
    first, second = script.users.keys()
    if outcome == "stop_during_replay":
        script.users[first].info.if_script_after_task = True
        await script.users[first].commit()
        monkeypatch.setattr(
            AutoProxy,
            "execute_script_task",
            AsyncMock(side_effect=RuntimeError("post hook failed")),
        )
    fixed = data / str(first) / "ConfigFile" / native.name
    fixed.parent.mkdir(parents=True)
    fixed.write_text("first fixed")
    template = weekly.day_directory(data / str(first), "Monday") / native.name
    template.parent.mkdir(parents=True)
    template.write_text("Monday")
    missing = outcome in {"removed_before_launch", "inject_failed"}
    if missing:
        script.users[second].info.enabled = False
        await script.users[second].commit()
    if outcome == "inject_failed":
        # 校验刚通过，实际下发时源文件已不可用。
        monkeypatch.setattr(GeneralExpander, "inject_config", Mock(return_value=False))
    elif outcome == "removed_before_launch":
        # 真实任务前脚本位于账号检查和下发之间。文件夹模式保留空目录。
        weekly_account.info.if_script_before_task = True
        await weekly_account.commit()

        async def remove_template(*args):
            template.unlink()

        monkeypatch.setattr(AutoProxy, "execute_script_task", remove_template)
    clock = Mock()
    clock.now.return_value = datetime(2026, 11, 3, 3, 59)
    monkeypatch.setattr(weekly, "datetime", clock)
    observed = []
    events = []
    replay_started = asyncio.Event()
    pending_save = None

    async def replay():
        events.append("replay")
        if outcome == "stop_during_replay":
            replay_started.set()
            await asyncio.Event().wait()

    async def stop(*args, **kwargs):
        nonlocal pending_save
        pending_save = None
        events.append("stop")

    from app.core import Plugin

    services = {"obs.save_replay": replay}
    monkeypatch.setattr(Plugin.services, "get", services.get)

    async def launch(*args, **kwargs):
        nonlocal pending_save
        observed.append(native.read_text())
        clock.now.return_value = datetime(2026, 11, 3, 4, 1)
        events.append("launch")
        lines = ["FAIL"] if len(observed) == 1 else ["running", "DONE"]
        if len(observed) == 2 and outcome != "success":
            lines = ["retry started", "FAIL"]
        if lines[-1] == "DONE":
            pending_save = f"{observed[-1]} edited"
        else:
            native.write_text(f"{observed[-1]} edited")
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
        log.write_text("".join(f"{stamp} {line}\n" for line in lines))

    # 成功日志出现在脚本退出前；用可控时钟模拟最后一次配置写入，强制停止会丢掉它。
    async def advance(delay):
        nonlocal pending_save
        if pending_save is not None and delay:
            native.write_text(pending_save)
            pending_save = None
        await asyncio.sleep(delay)

    monkeypatch.chdir(isolated_app_paths.work_path)
    monkeypatch.setattr(AutoProxy, "asyncio", Mock(wraps=asyncio, sleep=advance))
    monkeypatch.setattr(
        AutoProxy.ProcessManager,
        "is_running",
        AsyncMock(side_effect=lambda: pending_save is not None),
    )
    monkeypatch.setattr(AutoProxy.ProcessManager, "open_process", launch)
    monkeypatch.setattr(AutoProxy.ProcessManager, "kill", stop)
    monkeypatch.setattr(AutoProxy.process, "kill_process", AsyncMock())
    monkeypatch.setattr(AutoProxy, "Notify", AsyncMock())
    monkeypatch.setattr("auto_mas_general_adapter.manager.Notify", AsyncMock())
    sleep = asyncio.sleep
    monkeypatch.setattr(asyncio, "sleep", lambda delay: sleep(min(delay, 0.01)))
    monkeypatch.setattr(manager, "plugin_expander", Plugin.resolve_script_expander)
    start_day = datetime.now(UTC4).date()
    uid = await manager.start(
        TaskMode.AUTO_PROXY, {0: {"uid": "-", "children": {0: {"uid": str(sid)}}}}
    )
    run = manager.task_handler[uid]
    if outcome == "stop_during_replay":
        await asyncio.wait_for(replay_started.wait(), timeout=10)
        await asyncio.wait_for(manager.stop(uid), timeout=5)
    await asyncio.wait_for(run.accomplish.wait(), timeout=10)

    if missing:
        assert template.exists() == (outcome == "inject_failed")
        assert observed == [] and "replay" not in events
        assert native.read_text() == "native"
        assert not script.is_locked and weekly_account.data.proxy_times == 0
        assert "周轮换" in (await only_error_record(start_day)).log_content
        return

    if outcome != "success":
        assert events.count("replay") == 1
        second_launch = events.index("launch", events.index("launch") + 1)
        assert events[second_launch + 1] == "replay"
    else:
        assert "replay" not in events
    if outcome == "stop_during_replay":
        assert observed == ["Monday", "Monday"]
        days = await AutoProxy.History.search(
            start_date=start_day, end_date=datetime.now(UTC4).date(), mode="DAILY"
        )
        records = [item for day in days.values() for item in day["first"].index]
        assert len(records) == 2
        details = [await AutoProxy.History.get_detail(record_id=r.id) for r in records]
        assert all(r.status == "error" and not r.attachments for r in details)
        assert all("FAIL" in r.log_content for r in details)
        assert sum("post hook failed" in r.log_content for r in details) == 1
        assert sum("retry started" in r.log_content for r in details) == 1
        return
    assert observed == ["Monday", "Monday", "native"]
    assert native.read_text() == "native"
    assert template.read_text() == "Monday"
    assert fixed.read_text() == "first fixed"
    assert (
        data / str(second) / "ConfigFile" / native.name
    ).read_text() == "native edited"


async def only_error_record(start):
    days = await AutoProxy.History.search(
        start_date=start, end_date=datetime.now(UTC4).date(), mode="DAILY"
    )
    (record,) = [
        item
        for day in days.values()
        for bucket in day.values()
        for item in bucket.index
    ]
    detail = await AutoProxy.History.get_detail(record_id=record.id)
    assert detail.status == "error" and not detail.attachments
    return detail


@pytest.mark.parametrize("inherit", [False, True])
async def test_removed_device_only_fails_accounts_that_need_it(
    scheduler, weekly_account, tmp_path, monkeypatch, inherit
):
    from app.core import Config
    from app.models.config.game import GameDeviceEntry, GameEntry

    _, scripts, _, sid = scheduler
    script = scripts[sid]
    first, second = script.users.values()
    games = ConfigCollection.build([GameEntry])
    monkeypatch.setitem(config_manager._collections, "games", games)
    monkeypatch.setattr(Config, "GameConfig", games)
    await games.activate()
    gid = games.add(GameEntry)
    await games.commit()
    devices = games[gid].devices
    removed = devices.add(GameDeviceEntry)
    kept = devices.add(GameDeviceEntry, payload={"info": {"index": "1"}})
    await devices.commit()
    (tmp_path / "script.py").touch()
    script.script.script_path = tmp_path / "script.py"
    script.script.config_path = tmp_path / "settings.ini"
    script.script.log_path = tmp_path / "script.log"
    script.game_options.enabled = True
    script.game_options.type = "Emulator"
    script.game.game_id = gid
    script.game.device_id = removed if inherit else kept
    script.run.proxy_times_limit = 1
    await script.commit()
    first.game.game_id = "@parent" if inherit else gid
    if not inherit:
        first.game.device_id = removed
    await first.commit()
    second.game.game_id = gid
    second.game.device_id = kept
    await second.commit()
    devices.remove(removed)
    await devices.commit()

    async def worker_for(account, *, queued=False, device=None):
        root, info, user = await create_runtime_tree(
            script_id=str(sid), user_id=str(account.uid)
        )
        if queued:
            info._run_days = (root._schedule_day,)
        expander = GeneralExpander(info, script)
        assert await expander.check() is None
        # 设备已移除时，宿主把空句柄交给账号执行器。
        return AutoProxy.AutoProxyTask(expander, user, account, device=device)

    start = datetime.now(UTC4).date()
    missing_day = await worker_for(first)
    await missing_day.run()
    assert missing_day.user_info.status == "跳过"
    assert "周轮换配置尚未保存" in missing_day.user_info.result
    assert first.data.proxy_times == 0

    first.weekly.enabled = False
    first.data.last_proxy_date = datetime.now(UTC4)
    first.data.proxy_times = 1
    await first.commit()
    limited = await worker_for(first, queued=True)
    await limited.run()
    assert limited.user_info.status == "跳过" and "上限" in limited.user_info.result

    manual = await worker_for(first)
    await manual.run()
    assert manual.user_info.status == "异常"
    assert "设备已失效" in manual.user_info.result
    assert len(manual.user_info.logs) == 1

    # 第二个账号绑定的设备仍然可用。
    handle = DeviceHandle(
        control=Mock(spec=EmulatorControl), ticket=Mock(), device_uid=kept
    )
    following = await worker_for(second, device=handle)
    await following.prepare()
    assert await following._check_account() == "Pass"
    assert following.game_manager.device_uid == str(kept)
    detail = await only_error_record(start)
    assert detail.username == manual.user_info.name
    assert "设备已失效" in detail.message and detail.message in detail.log_content

    # 协议启动不依赖托管残留的旧设备，但账号显式选择的设备仍须可用。
    script.game_options.type = "URL"
    script.game_options.url = "example://launch"
    script.game_options.process_name = "example.exe"
    await script.commit()
    worker = await worker_for(first)
    await worker.prepare()
    assert worker.use_url is inherit
    assert await worker._check_account() == ("Pass" if inherit else manual.check_result)


@pytest.mark.parametrize("reason", ["ConfigPath未配置", "脚本启动失败"])
async def test_crash_keeps_reason_and_one_history_record(
    scheduler, weekly_account, reason, tmp_path, monkeypatch
):
    _, scripts, _, sid = scheduler
    script = scripts[sid]
    _, account = script.users.values()
    if reason == "脚本启动失败":
        account.info.mode = "native"
        await account.commit()
        exe = tmp_path / "script.exe"
        exe.touch()
        script.script.script_path = exe
        script.script.config_path = tmp_path / "settings.ini"
        script.script.log_path = tmp_path / "script.log"
        await script.commit()
        monkeypatch.setattr(
            AutoProxy, "launch_script", AsyncMock(side_effect=RuntimeError(reason))
        )
        monkeypatch.setattr(AutoProxy, "stop_previous_script", AsyncMock())
        monkeypatch.setattr(AutoProxy, "Notify", AsyncMock())
    _, info, user = await create_runtime_tree(
        script_id=str(sid), user_id=str(account.uid)
    )
    start = datetime.now(UTC4).date()
    await AutoProxy.AutoProxyTask(GeneralExpander(info, script), user, account).run()
    assert user.status == "异常" and reason in user.result
    assert len(user.logs) == 1
    detail = await only_error_record(start)
    assert reason in detail.message and reason in detail.log_content


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mode, action, expected",
    [
        (TaskMode.SCRIPT_CONFIG, "save", "edited"),
        (TaskMode.SCRIPT_CONFIG, "close", "account"),
        (TaskMode.SCRIPT_CONFIG, "timeout", "account"),
        (TaskMode.SCRIPT_VIEW, "save", "account"),
        (TaskMode.SCRIPT_VIEW, "close", "account"),
        (TaskMode.SCRIPT_VIEW, "timeout", "account"),
    ],
)
@pytest.mark.parametrize("base", ["native", "independent", "weekly"])
async def test_general_native_session_restores_external_config(
    scheduler,
    isolated_app_paths,
    tmp_path_factory,
    monkeypatch,
    mode,
    action,
    expected,
    base,
):
    from app.core import Plugin

    manager, scripts, _, sid = scheduler
    script = scripts[sid]
    uid = next(iter(script.users.keys()))
    if base == "weekly":
        script.users[uid].info.mode = "native"
        script.users[uid].weekly.enabled = True
        script.users[uid].weekly.edit_day = "Friday"
    else:
        script.users[uid].info.mode = base
    await script.users[uid].commit()
    native_source = base == "native" and mode == TaskMode.SCRIPT_CONFIG
    monkeypatch.chdir(isolated_app_paths.work_path)
    external = tmp_path_factory.mktemp("external")
    exe = external / "settings.exe"
    exe.touch()
    native = external / "settings.ini"
    native.write_text("original")
    script.script.script_path = exe
    script.script.config_path = native
    script.script.log_path = external / "run.log"
    await script.commit()
    saved = (
        isolated_app_paths.data_path / str(sid) / str(uid) / "ConfigFile" / native.name
    )
    saved.parent.mkdir(parents=True)
    saved.write_text("account")
    fixed = saved
    if base == "weekly" and mode == TaskMode.SCRIPT_CONFIG:
        saved = fixed.parents[1] / "Weekly" / "Friday" / "ConfigFile" / native.name
        saved.parent.mkdir(parents=True)
        saved.write_text("Friday")
    launched = asyncio.Event()

    async def launch(*args, **kwargs):
        assert native.read_text() == (
            "original" if native_source else "Friday" if saved != fixed else "account"
        )
        native.write_text("edited")
        launched.set()

    monkeypatch.setattr(AutoProxy.ProcessManager, "open_process", launch)
    monkeypatch.setattr(AutoProxy.ProcessManager, "kill", AsyncMock())
    monkeypatch.setattr(AutoProxy.process, "kill_process", AsyncMock())
    monkeypatch.setattr(manager, "plugin_expander", Plugin.resolve_script_expander)
    task = await manager.start(
        mode, {0: {"uid": str(sid), "children": {0: {"uid": str(uid)}}}}
    )
    run = manager.task_handler[task]
    await asyncio.wait_for(launched.wait(), 4)
    await asyncio.wait_for(manager.stop(task, native_config_action=action), 4)
    assert native.read_text() == (
        "edited" if native_source and action == "save" else "original"
    )
    if fixed != saved:
        assert fixed.read_text() == "account"
        assert saved.read_text() == ("edited" if action == "save" else "Friday")
    else:
        assert saved.read_text() == ("account" if native_source else expected)
    assert run.task_info.script_list[0].user_list[0].status == (
        "已取消" if action == "timeout" else "完成"
    )
    assert not script.is_locked and not script.users[uid].is_locked


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [TaskMode.AUTO_PROXY, TaskMode.SCRIPT_CONFIG])
@pytest.mark.parametrize(
    "failure", ["error", "cancel", "restore_failed", "cancel_restore_failed"]
)
async def test_interrupted_native_account_keeps_original_config(
    scheduler, isolated_app_paths, tmp_path_factory, monkeypatch, mode, failure
):
    from auto_mas_general_adapter.config_session import ScriptConfigTask

    _, scripts, _, sid = scheduler
    script = scripts[sid]
    account = next(iter(script.users.values()))
    account.info.mode = "native"
    await account.commit()
    native = tmp_path_factory.mktemp("native") / "original.ini"
    native.write_text("original")
    script.script.config_path = native
    script.script.script_path = native
    await script.commit()
    root, row, user = await create_runtime_tree(
        script_id=str(sid), user_id=str(account.uid)
    )
    root.info.mode = mode
    await root.commit()
    expander = GeneralExpander(row, script)
    await expander.prepare()
    snapshot = expander.temp_path / "config.temp"
    assert snapshot.read_text() == "original"
    worker = expander.build_worker(user, account, device=None)

    cancelled = failure in ("cancel", "cancel_restore_failed")
    restore_failed = failure in ("restore_failed", "cancel_restore_failed")

    async def interrupt():
        native.write_text("partial")
        if cancelled:
            raise asyncio.CancelledError
        raise RuntimeError("interrupted")

    monkeypatch.setattr(
        worker,
        "prepare" if isinstance(worker, ScriptConfigTask) else "main_logic",
        interrupt,
    )
    monkeypatch.setattr("auto_mas_general_adapter.manager.Notify", AsyncMock())
    with monkeypatch.context() as busy:
        if restore_failed:
            busy.setattr(
                "auto_mas_general_adapter.native_config.restore_native_file",
                Mock(side_effect=OSError("busy")),
            )
        if cancelled:
            with pytest.raises(asyncio.CancelledError):
                await expander.spawn(worker)
        elif restore_failed:
            with pytest.raises(RuntimeError, match="interrupted") as caught:
                await expander.spawn(worker)
            assert isinstance(caught.value.__cause__, OSError)
            await expander.on_crash(caught.value)
            assert "interrupted" in row.log
        else:
            await expander.spawn(worker)
    assert snapshot.read_text() == "original"
    if not cancelled:
        assert str(worker.error) == "interrupted"
    await expander.finish()
    if restore_failed:
        assert row.log.count("快照已保留") == 1
        assert expander.restore_pending and snapshot.read_text() == "original"
        retry = GeneralExpander(row, script)
        await retry.prepare()
        assert native.read_text() == snapshot.read_text() == "original"
        await retry.finish()
    else:
        assert native.read_text() == "original"
        assert not snapshot.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("parent", ["Client", "Emulator"])
async def test_general_account_uses_subscribed_emulator(
    scheduler, tmp_path, parent, monkeypatch
):
    from app.core import Config, GameManager
    from app.models.config.game import GameDeviceEntry, GameEntry

    _, scripts, _, sid = scheduler
    script = scripts[sid]
    account = next(iter(script.users.values()))
    games = ConfigCollection.build([GameEntry])
    await games.activate()
    owner = games.add(GameEntry, payload={"info": {"type": parent.lower()}})
    target = games.add(GameEntry)
    await games.commit()
    uid = games[target].devices.add(GameDeviceEntry)
    await games[target].devices.commit()
    monkeypatch.setitem(config_manager._collections, "games", games)
    monkeypatch.setattr(Config, "GameConfig", games)
    owner_device = games[owner].devices.add(GameDeviceEntry)
    await games[owner].devices.commit()
    script.game.game_id = owner
    script.game.device_id = owner_device
    script.script.config_path = tmp_path / "config"
    script.game_options.enabled = True
    script.game_options.type = parent
    await script.commit()
    _, row, user = await create_runtime_tree(
        script_id=str(sid), user_id=str(account.uid)
    )
    unbound = AutoProxy.AutoProxyTask(GeneralExpander(row, script), user, account)
    assert account.game.game_id == "-"
    await unbound.prepare()
    assert unbound.game_manager is None and unbound.game_path is None
    assert await unbound._check_account() == "Pass"

    # 托管已选游戏但尚未指定设备，继承空句柄也不等于设备曾经存在又失效。
    script.game.device_id = "-"
    await script.commit()
    account.game.game_id = "@parent"
    await account.commit()
    pending = AutoProxy.AutoProxyTask(GeneralExpander(row, script), user, account)
    await pending.prepare()
    assert await pending._check_account() == "Pass"
    script.game.device_id = owner_device
    await script.commit()

    account.game.game_id = target
    account.game.device_id = uid
    await account.commit()
    control = Mock(spec=EmulatorControl)
    control.config = games[target]
    control.resolve_device = Mock(return_value=Mock(emulator_type="test"))
    control.device_info = AsyncMock(return_value=Mock(status="stopped"))
    device = DeviceHandle(control=control, ticket=Mock(), device_uid=uid)

    monkeypatch.setattr(
        GameManager, "subscribe", AsyncMock(return_value=(control, device.ticket))
    )
    monkeypatch.setattr(GameManager, "unsubscribe", AsyncMock())
    control.subscribe_device.return_value = device

    async def run_device(worker):
        await worker.game_manager.open(worker.game_manager.device_uid)
        await worker.game_manager.close(worker.game_manager.device_uid)

    monkeypatch.setattr(AutoProxy.AutoProxyTask, "main_logic", run_device)
    await GeneralExpander(row, script).dispatch_users((user,))
    assert GameManager.subscribe.await_args.args[0] == target
    assert control.subscribe_device.await_args.args[1] == uid
    control.open.assert_awaited_once_with(uid, None, ticket=device.ticket)
    control.close.assert_awaited_once_with(uid, ticket=device.ticket)
    GameManager.unsubscribe.assert_awaited_once_with(device.ticket)


@pytest.mark.asyncio
async def test_native_unsuccessful_run_keeps_progress(
    scheduler, isolated_app_paths, tmp_path, monkeypatch
):
    _, scripts, _, sid = scheduler
    script = scripts[sid]
    user = next(iter(script.users.values()))
    user.info.mode = "native"
    await user.commit()
    live = tmp_path / "settings.ini"
    live.write_text("original")
    script.script.config_path = live
    await script.commit()
    _, row, account = await create_runtime_tree(
        script_id=str(sid), user_id=str(user.uid)
    )
    expander = GeneralExpander(row, script)
    await expander.prepare()
    worker = expander.build_worker(account, user, device=None)

    async def failed_attempt():
        live.write_text("progress")
        await account.set_state(status="异常")

    monkeypatch.setattr(worker, "_run_attempts", failed_attempt)
    monkeypatch.setattr("auto_mas_general_adapter.manager.Notify", AsyncMock())
    await expander.spawn(worker)
    await expander.finish()
    assert account.status == "异常" and live.read_text() == "progress"


@pytest.mark.parametrize("interrupt", ["marker", "rename"])
def test_failed_snapshot_refresh_preserves_the_committed_content(
    tmp_path, monkeypatch, interrupt
):
    from auto_mas_general_adapter import native_config

    live = tmp_path / "settings.ini"
    snapshot = tmp_path / "Temp"
    live.write_bytes(b"original")
    native_config.commit_native_file_snapshot(snapshot, live, script_id="s")
    live.write_bytes(b"progress")
    with monkeypatch.context() as failed:
        if interrupt == "marker":
            failed.setattr(
                native_config.io,
                "write_native_config_snapshot",
                Mock(side_effect=OSError("disk full")),
            )
        else:
            replace = native_config.replace

            def fail_copy(source, target):
                if target.name == "config.temp":
                    raise OSError("disk full")
                replace(source, target)

            failed.setattr(native_config, "replace", fail_copy)
        with pytest.raises(OSError, match="disk full"):
            native_config.commit_native_file_snapshot(snapshot, live, script_id="s")
    assert live.read_bytes() == b"progress"
    live.unlink()
    assert (
        native_config.recover_native_config(
            snapshot, live, expected_script_id="s", file_mode=True
        )
        == "restored"
    )
    assert live.read_bytes() == (b"progress" if interrupt == "rename" else b"original")


def test_file_snapshot_survives_failed_refresh_and_manual_edit(tmp_path, monkeypatch):
    from auto_mas_general_adapter import native_config as io

    live = tmp_path / "settings.ini"
    snapshot = tmp_path / "Temp"
    live.write_text("original")
    io.commit_native_file_snapshot(snapshot, live, script_id="s")
    live.write_text("injected")
    io.mark_native_config_injected(snapshot, live, script_id="s")
    with monkeypatch.context() as full:
        full.setattr(io, "replace", Mock(side_effect=OSError("disk full")))
        with pytest.raises(OSError):
            io.commit_native_file_snapshot(snapshot, live, script_id="s")
    assert (snapshot / "config.temp").read_text() == "original"
    live.write_text("manual edit")
    assert (
        io.recover_native_config(snapshot, live, expected_script_id="s", file_mode=True)
        == "skipped"
    )
    assert live.read_text() == "manual edit"
    assert (tmp_path / "Temp.unresolved" / "config.temp").read_text() == "original"


@pytest.mark.asyncio
async def test_missing_account_copy_does_not_claim_external_edit(
    scheduler, isolated_app_paths, tmp_path, monkeypatch
):
    _, scripts, _, sid = scheduler
    script = scripts[sid]
    user = next(iter(script.users.values()))
    live = tmp_path / "config.ini"
    live.write_text("original")
    script.script.config_path = live
    await script.commit()
    _, row, account = await create_runtime_tree(
        script_id=str(sid), user_id=str(user.uid)
    )
    expander = GeneralExpander(row, script)
    await expander.prepare()
    worker = expander.build_worker(account, user, device=None)

    async def external_edit():
        assert not expander.inject_config(tmp_path / "missing")
        live.write_text("manual edit")
        raise RuntimeError("failed before launch")

    monkeypatch.setattr(worker, "main_logic", external_edit)
    monkeypatch.setattr("auto_mas_general_adapter.manager.Notify", AsyncMock())
    await expander.spawn(worker)
    await expander.finish()
    assert live.read_text() == "manual edit"


@pytest.mark.parametrize("mode", ["File", "Folder"])
@pytest.mark.parametrize("interruption", ["before", "after", "external"])
async def test_recover_interrupted_injection(
    scheduler, tmp_path, monkeypatch, mode, interruption
):
    """切换崩溃前后均可恢复，外部编辑不得被认作注入内容。"""
    from auto_mas_general_adapter import native_config

    _, scripts, _, sid = scheduler
    script = scripts[sid]
    user = next(scripts[sid].users.values())
    live_dir = tmp_path / "live"
    account_dir = tmp_path / "account"
    for directory, content in ((live_dir, "original"), (account_dir, "injected")):
        directory.mkdir()
        (directory / "config.ini").write_text(content)
    live_file = live_dir / "config.ini"
    script.script.config_path = live_file if mode == "File" else live_dir
    script.script.config_path_mode = mode
    await script.commit()
    _, row, account = await create_runtime_tree(
        script_id=str(sid), user_id=str(user.uid)
    )
    expander = GeneralExpander(row, script)
    await expander.prepare()
    worker = expander.build_worker(account, user, device=None)
    mark = native_config._mark

    def fail_confirmation(*args, pending):
        if pending:
            mark(*args, pending=True)
            if interruption != "before":
                return
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(native_config, "_mark", fail_confirmation)
        with pytest.raises(OSError, match="interrupted"):
            expander.inject_config(account_dir)
    assert live_file.read_text() == (
        "original" if interruption == "before" else "injected"
    )
    if interruption == "external":
        live_file.write_text("edited")
    with pytest.raises(RuntimeError, match="停止切换账号"):
        expander._settle_native_config(worker)
    await expander.finish()
    assert live_file.read_text() == (
        "edited" if interruption == "external" else "original"
    )
    assert not expander.temp_path.exists()
    if interruption == "external":
        assert any(
            p.read_text() == "original"
            for p in expander.temp_path.parent.glob("Temp.unresolved*/*")
        )
