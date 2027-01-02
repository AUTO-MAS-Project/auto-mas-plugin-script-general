#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team
#   This file is part of AUTO-MAS.
#   AUTO-MAS is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.
#   AUTO-MAS is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty
#   of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See
#   the GNU Affero General Public License for more details.
#   You should have received a copy of the GNU Affero General Public License
#   along with AUTO-MAS. If not, see <https://www.gnu.org/licenses/>.
#   Contact: DLmaster_361@163.com
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from auto_mas_core import Config, TaskMode, config_manager
from auto_mas_core.adapters.script import UserExpander
from auto_mas_core.host import core_notify_report as _node_report
from auto_mas_core.host.models_notification_report import UserReportText
from auto_mas_core.host.task_client import client_executable_path
from auto_mas_core.host.task_game import game_device_id, game_target_id
from auto_mas_core.notify import Notify, TaskResultReport
from auto_mas_core.utils import LOG_TYPE_ERROR, TASK_MODE_ZH, get_logger, log_box
from auto_mas_core.utils import io as _utils_io

from . import native_config
from .auto_proxy import AutoProxyTask
from .config import GeneralConfig
from .config_session import ScriptConfigTask, ScriptViewTask

logger = get_logger("通用调度器")


class GeneralExpander(UserExpander[GeneralConfig]):
    """托管只管理原生配置现场，账号清单、锁和生命周期由 L1 至 L4 负责。"""

    def __init__(self, script, config, *, device=None):
        super().__init__(script, config, device=device)
        self.restore_pending = False
        self._injected = False
        self.external_config_snapshot_ready = False
        self.push_logs = {}
        self.begin_time = ""

    def can_run_user(self, entry) -> bool:
        return super().can_run_user(entry) and (
            self.task_info.mode != TaskMode.AUTO_PROXY or entry.info.remained_day != 0
        )

    async def check(self) -> str | None:
        # 配置检查或备份可能在派发前失败。先上报无人可运行，有候选时仍由实际派发确认。
        if self.task_info.mode == TaskMode.AUTO_PROXY and not any(
            (account := self.resolve_user(user)) is not None
            and self.can_run_user(account)
            for user in self.script_info.users.values()
        ):
            self.report_account_admission(False)

        config = self.script_config
        script, game = config.script, config.game_options
        if not script.script_path:
            return "未填写脚本路径, 请检查托管配置中的脚本路径设置！"
        if script.if_track_process and not (
            script.track_process_name
            or script.track_process_exe
            or script.track_process_cmdline
        ):
            return "开启追踪子进程后, 需至少填写一项追踪进程信息！"
        # 配置路径为空时 Path("") 等价于 Path(".")，后续的快照与清理会落到
        # 程序自身的工作目录上，必须在任务开始前拦下
        if not script.config_path:
            return "未填写配置路径, 请检查托管配置中的配置路径设置！"
        # 路径类型与模式不符属于确定性配置错误，在这里一次性判掉；运行期只再问
        # 「该路径此刻是否存在」（那是脚本进程的领地，只能就地判断，不能预判）。
        if script.config_path.exists():
            mismatch = (
                script.config_path_mode == "Folder" and not script.config_path.is_dir()
            ) or (
                script.config_path_mode == "File" and not script.config_path.is_file()
            )
            if mismatch:
                return (
                    f"配置路径与模式不符: 当前为{script.config_path_mode}, "
                    f"但 {script.config_path} 不是对应的类型, "
                    "请检查托管配置中的配置路径设置！"
                )
        # 日志路径未填时每轮尝试都会白等 60 秒日志文件再失败, 属于确定性配置错误,
        # 在任务开始前拦下; 目录不存在不在这里拦, 有的脚本首次运行才创建日志目录
        if not script.log_path:
            return "未填写日志路径, 请检查托管配置中的日志路径设置！"
        if game.enabled:
            if game.type == "Emulator" and (
                game_target_id(config) == "-" or game_device_id(config) in ["", "-"]
            ):
                return "未完成模拟器配置, 请检查托管配置中的模拟器设置！"
            elif game.type == "Client":
                game_path = client_executable_path(config)
                target = Config.GameConfig.get(game_target_id(config))
                if (
                    game_path is None
                    and target is not None
                    and target.info.type != "client"
                ):
                    return (
                        "所绑定的游戏目标不是本地游戏客户端，请在托管配置中更换游戏目标"
                    )
                if game_path is None or not game_path.exists():
                    return "未完成游戏配置, 请检查托管配置中的游戏设置！"
            elif game.type == "URL" and not (game.url and game.process_name):
                return "未完成URL配置, 请检查托管配置中的URL和进程名称设置！"

        return None

    @property
    def file_mode(self) -> bool:
        return self.script_config.script.config_path_mode == "File"

    def inject_config(self, directory: Path) -> bool:
        """配置编辑和自动代理共用同一份下发与崩溃恢复协议。"""
        live = self.script_config_path
        source = directory / live.name if self.file_mode else directory
        if not (source.is_file() if self.file_mode else source.is_dir()):
            return False
        # 换入已生效而最终标记写入失败时，必须保留 pending 指纹供结算判定。
        self.restore_pending = True
        native_config.inject(
            self.temp_path,
            live,
            source,
            script_id=self.script_info.script_id,
            file_mode=self.file_mode,
        )
        self.restore_pending = False
        self._injected = True
        return True

    def _recover_previous_run(self) -> None:
        """处置上次崩溃残留的原始配置快照。"""

        result = native_config.recover_native_config(
            self.temp_path,
            self.script_config_path,
            expected_script_id=self.script_info.script_id,
            file_mode=self.file_mode,
        )
        if result == "restored":
            logger.info("已恢复上次中断前的通用脚本原始配置")
        elif result == "legacy":
            logger.warning(
                "无法验证上次原生配置快照的版本或归属，已改名保留以便手动恢复"
            )
        elif result == "skipped":
            logger.warning(
                "检测到通用脚本原生配置在中断后被改动, 已保留当前配置并另存旧快照"
            )

    def _snapshot_external_config(self) -> None:
        """保存脚本原生来源配置，作为账号切换和任务结束时的恢复基线。"""
        if self.file_mode:
            native_config.commit_native_file_snapshot(
                self.temp_path,
                self.script_config_path,
                script_id=self.script_info.script_id,
            )
        elif not _utils_io.commit_native_config_snapshot(
            self.temp_path,
            self.script_config_path,
            script_id=self.script_info.script_id,
        ):
            self.temp_path.mkdir(parents=True, exist_ok=True)
            _utils_io.write_native_config_snapshot(
                self.temp_path,
                script_id=self.script_info.script_id,
                original_exists=False,
                baseline="",
            )
        self.external_config_snapshot_ready = True

    def _restore_external_config(self, *, mark_injected: bool) -> None:
        """记录运行后的现场指纹，恢复被占用时下一轮仍能判定归属。"""
        live = self.script_config_path
        if mark_injected and live.exists():
            native_config.mark_native_config_injected(
                self.temp_path, live, script_id=self.script_info.script_id
            )
        state = _utils_io.read_native_config_snapshot(
            self.temp_path, expected_script_id=self.script_info.script_id
        )
        if state is None:
            raise ValueError("未找到已提交的原生配置快照")
        if self.file_mode:
            native_config.restore_native_file(self.temp_path, live, state)
        elif state.original_exists:
            _utils_io.swap_in_dir(self.temp_path, live)
        elif live.exists():
            _utils_io.force_rmtree(live)
            if live.exists():
                raise OSError("未能清理任务注入的配置，停止切换账号")

    def _cleanup_external_config_snapshot(self) -> None:
        if not self.external_config_snapshot_ready:
            return
        _utils_io.clear_native_config_snapshot(self.temp_path)
        self.external_config_snapshot_ready = False

    async def prepare(self):
        self.begin_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        script_config_path = self.script_config.script.config_path
        if script_config_path is None:
            raise ValueError("ConfigPath未配置，请检查路径设置")
        self.script_config_path = script_config_path
        self.temp_path = Config.data_path / self.script_info.script_id / "Temp"

        logger.info(f"记录脚本原生来源配置: {self.script_config_path}")
        self._recover_previous_run()
        self._snapshot_external_config()

        # 任务级一次性归档脚本原生配置（托管级池，指纹去重，失败不阻断
        # 任务）：此刻 ConfigPath 仍是任务动手前的完整现场，必须在任何
        # 换入/写入前归档
        from .tools.backup_archive import archive_native_backup

        with suppress(Exception):
            archive_native_backup(
                self.script_info.script_id,
                self.script_config_path,
                self.script_config.script.config_path_mode,
            )

    def build_worker(self, user, config, *, device):
        if self.task_info.mode == TaskMode.AUTO_PROXY:
            return AutoProxyTask(self, user, config, device=device)
        worker = (
            ScriptViewTask
            if self.task_info.mode == TaskMode.SCRIPT_VIEW
            else ScriptConfigTask
        )
        return worker(self, user, config, device=device)

    def _settle_native_config(self, child):
        if self.restore_pending:
            # 未确认下发，不能把当前文件认领为账号配置。按崩溃恢复规则处理并停止切号。
            self._recover_previous_run()
            self.external_config_snapshot_ready = False
            self.restore_pending = False
            raise RuntimeError("原生配置下发中断，已停止切换账号")
        # 自动代理正常结束即保留原生进度，即便游戏目标未达成。编辑则须明确保存。
        # 独立账号未下发时，现场可能由用户在外部修改，不能认作本轮注入或覆盖它。
        if child.use_mas_config and not self._injected and not child.launched:
            return
        self.restore_pending = True
        if (
            not child.use_mas_config
            and child.error is None
            and child.keep_native_changes
        ):
            self._snapshot_external_config()
        else:
            # 无副本时脚本也可能写入临时配置，需要隔离账号，但不能认领外部修改。
            self._restore_external_config(
                mark_injected=self._injected or not child.use_mas_config
            )
        self._injected = False
        self.restore_pending = False

    async def spawn(self, child):
        try:
            await super().spawn(child)
        except BaseException:
            # 中断沿调用链传播，恢复失败保留快照，不能覆盖原始中断。
            try:
                self._settle_native_config(child)
            except Exception:
                logger.exception("中断后处理原生配置失败，保留快照")
                # 取消不经过 on_crash，仍须提示用户存在待恢复的快照。
                await self._report_pending_restore()
            raise
        try:
            self._settle_native_config(child)
        except Exception as recovery_error:
            # L4 已记录的业务异常与恢复异常都应可追溯，并阻止下一个账号接手残留现场。
            logger.exception("原生配置恢复失败，快照已保留")
            if child.error is not None:
                raise child.error from recovery_error
            raise

    async def on_crash(self, exc: BaseException) -> None:
        await super().on_crash(exc)
        await self._report_pending_restore()

    async def _report_pending_restore(self) -> None:
        if self.restore_pending:
            with suppress(Exception):
                await self.script_info.append_log("\n原生配置恢复失败，快照已保留")

    async def finish(self):
        if not self.external_config_snapshot_ready:
            return
        # 恢复失败时保留快照，以便下一次启动恢复。
        if not self.restore_pending:
            self._cleanup_external_config_snapshot()
        if self.task_info.mode != TaskMode.AUTO_PROXY:
            return
        await config_manager.flush()
        users = self.script_info.user_list
        uncompleted = sum(u.status in ("异常", "等待") for u in users)
        mode = TASK_MODE_ZH[self.task_info.mode]
        title = f"{datetime.now():%m-%d} | {self.script_info.name or '空白'}的{mode}任务报告"
        result = {
            "title": f"{mode}任务报告",
            "script_name": self.script_info.name or "空白",
            "start_time": self.begin_time,
            "end_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "completed_count": sum(u.status == "完成" for u in users),
            "uncompleted_count": uncompleted,
            "result": self._render_user_results(has_uncompleted=uncompleted > 0),
        }
        try:
            await Notify.push_proxy_result(
                title=title,
                report=TaskResultReport.from_message(result),
                task_info=self.task_info,
            )
        except Exception as e:
            logger.opt(exception=True).warning(f"推送代理结果时出现异常: {e}")
            await self.script_info.append_log(f"\n推送代理结果时出现异常: {e}")

    def _render_user_results(self, *, has_uncompleted: bool) -> str:
        """本专项选择报告条目和展示模式，公共服务只负责排版。"""
        _report_rows = []
        for _report_user in self.script_info.user_list:
            _entries = [
                item
                if isinstance(item, log_box.LogEntry)
                else log_box.LogEntry.from_legacy(item)
                for item in self.push_logs.get(_report_user.uid, ())
                if (item.log_type if isinstance(item, log_box.LogEntry) else item[0])
                != LOG_TYPE_ERROR
                or has_uncompleted
            ]
            # 通用账号未开放 push_log_mode，沿用原来的默认汇总方式。
            _details = _node_report.render_aggregate_push_log(_entries)
            _report_user.set_completion_details(tuple(_details))
            _report_rows.append(
                UserReportText(
                    name=_report_user.name,
                    result=_report_user.result,
                    detail_lines=tuple(_details),
                )
            )
        return _node_report.render_user_result_text(_report_rows)
