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
import asyncio
import shlex
import shutil
from uuid import UUID

from auto_mas_core.adapters.script import ScriptConfigWorker, ScriptViewWorker
from auto_mas_core.host.core import Config, Publisher
from auto_mas_core.host.models_schema import WSTaskNoticeData
from auto_mas_core.host.task_proxy_helpers import (
    CONFIG_BASE_NATIVE,
    CONFIG_BASE_SHARED,
    read_config_base,
)
from auto_mas_core.host.utils import ProcessManager, get_logger

from .config import UniversalPlanConfig
from .launch import launch_script, stop_previous_script
from .tools.backup_archive import data_root, mas_config_dir
from .universal_plan import plan_directory, save_plan_config

logger = get_logger("通用脚本设置")


class ScriptConfigTask(ScriptConfigWorker):
    """脚本设置模式"""

    # 正常保存和关闭同样通过 stop 发起，由本层区分正常结束、超时和中断。
    mark_user_cancelled = False

    @property
    def keep_native_changes(self):
        return (
            self.launched
            and not self.task_info.view_only
            and self.task_info.native_config_action == "save"
        )

    def __init__(self, expander, user, config, *, device=None):
        super().__init__(expander, user, config, device=device)
        self.script_config = expander.script_config
        self.cur_user_item = user
        self.config_base = (
            CONFIG_BASE_SHARED if config is None else read_config_base(config)
        )
        self.use_mas_config = self.config_base != CONFIG_BASE_NATIVE
        self.launched = False
        self._plan: UniversalPlanConfig | None = None
        self._plan_ticket = None

    async def _config_directory(self):
        params = self.user_info.info.params
        if "plan_id" not in params and "plan_day" not in params:
            return mas_config_dir(self.script_info.script_id, self.user_info.user_id)

        # 编辑使用托管级的原生配置会话。账号、查看模式和越权托管都不能指定日期模板。
        key, day = params.get("plan_id"), params.get("plan_day")
        if (
            self.task_info.view_only
            or self.user_info.info.user_id != "default"
            or not isinstance(key, str)
            or not isinstance(day, str)
        ):
            raise ValueError("无效的计划配置会话")
        plan = Config.PlanConfig.get(UUID(key))
        if (
            not isinstance(plan, UniversalPlanConfig)
            or plan.info.script_id != self.script_config.uid
        ):
            raise ValueError("通用脚本计划表不属于当前脚本")
        self._plan = plan
        self._plan_ticket = await plan.lock_x()
        if (
            Config.PlanConfig.get(plan.uid) is not plan
            or plan.deleted
            or day not in plan.active_days()
        ):
            raise ValueError("所选计划或日期已失效")
        return plan_directory(
            data_path=data_root(),
            plan=plan,
            script_id=self.script_info.script_id,
            day=day,
        )

    async def prepare(self):
        self.mas_dir = await self._config_directory()

        self.general_process_manager = ProcessManager()
        self.wait_event = asyncio.Event()

        script_path = self.script_config.script.script_path
        if script_path is None:
            raise ValueError("ScriptPath未配置，请检查路径设置")
        self.script_path = script_path

        arguments_list = []
        path_list = []

        for argument in [
            part.strip()
            for part in str(self.script_config.script.arguments).split("|")
            if part.strip()
        ]:
            arg_parts = [
                part.strip() for part in argument.split("%", 1) if part.strip()
            ]

            path_list.append(
                (
                    self.script_path / arg_parts[0]
                    if len(arg_parts) > 1
                    else self.script_path
                ).resolve()
            )
            arguments_list.append(shlex.split(arg_parts[-1]))

        self.script_arguments = arguments_list[0] if len(arguments_list) > 0 else []
        self.script_set_exe_path = (
            path_list[1] if len(path_list) > 1 else self.script_path
        )
        self.script_set_arguments = arguments_list[1] if len(arguments_list) > 1 else []
        script_config_path = self.script_config.script.config_path
        if script_config_path is None:
            raise ValueError("ConfigPath未配置，请检查路径设置")
        self.script_config_path = script_config_path

    async def main_logic(self):

        await self.set_general()
        # 创建通用脚本任务
        logger.info(
            f"运行脚本任务: {self.script_set_exe_path}, 参数: {self.script_set_arguments}"
        )
        await launch_script(
            self.general_process_manager,
            self.script_set_exe_path,
            self.script_set_arguments,
        )

        # 等待用户完成配置
        self.launched = True
        await self.wait_event.wait()

    async def set_general(self) -> None:
        """配置通用脚本运行参数"""

        logger.info(f"开始配置脚本运行参数: 脚本设置 {self.cur_user_item.user_id}")

        await stop_previous_script(self.script_set_exe_path)

        # 查看会话的托管级入口：原生配置即所选备份，跳过下发（账号级为目录
        # 副本型，强制照常下发——GUI 所见即备份，不受原生来源门控影响）
        if self.task_info.view_only and self.cur_user_item.user_id == "Default":
            logger.info("通用脚本查看会话跳过配置下发: 原生配置即所选备份")
            return

        if not self.use_mas_config and not self.task_info.view_only:
            logger.info("脚本原生配置：跳过写入脚本配置")
            return

        # 下发前归档 MAS 配置到账号池（下发源，会话保存会覆盖它；指纹去重，
        # 失败不阻断会话）。General 的 ConfigFile 恒按账号，无 owner 解耦；
        # 查看会话的 ConfigFile 即刚恢复的备份，无需再归档
        if self._plan is None and not self.task_info.view_only:
            from .tools.backup_archive import archive_mas_runtime_backup

            archive_mas_runtime_backup(
                self.script_info.script_id,
                self.cur_user_item.user_id,
                self.mas_dir,
            )

        if not self.expander.inject_config(self.mas_dir):
            logger.warning("MAS 中尚无该账号的配置，跳过配置下发")
            return

        logger.success(
            f"通用脚本运行参数配置完成: 设置账号 {self.cur_user_item.user_id}"
        )

    async def finish(self):
        try:
            await self._finish_session()
        finally:
            if self._plan is not None and self._plan_ticket is not None:
                await self._plan.unlock(self._plan_ticket)
                self._plan_ticket = None

    async def _finish_session(self):
        if not self.launched:
            if self.error is None:
                await self.cur_user_item.set_state(status="已取消")
            return

        await self.general_process_manager.kill()
        await stop_previous_script(self.script_set_exe_path)
        del self.general_process_manager

        if self.error is not None:
            return
        if self.task_info.native_config_action not in ("save", "close"):
            await self.cur_user_item.set_state(status="已取消")
            return
        if self.keep_native_changes:
            self._save_config()
        await self.cur_user_item.set_state(status="完成")

    def _save_config(self):
        if self._plan is not None:
            # 先完整复制再换入，第三方脚本退出失败或原文件消失时保留上次模板。
            save_plan_config(
                source=self.script_config_path,
                destination=self.mas_dir,
                mode=self.script_config.script.config_path_mode,
            )
            return
        if not self.use_mas_config:
            logger.info("脚本原生来源配置：跳过回写独立配置")
            return

        # 源是用户自己填的脚本配置位置，可能压根不存在（路径填错、脚本还没生成过
        # 配置）。先判再动：不能先把 MAS 侧副本清掉再抛 FileNotFoundError，那会让
        # 用户以为配置丢了。
        if not self.script_config_path.exists():
            logger.warning(
                f"跳过配置回写: 脚本配置路径不存在 {self.script_config_path}"
            )
            return

        shutil.rmtree(
            self.mas_dir,
            ignore_errors=True,
        )
        self.mas_dir.mkdir(parents=True, exist_ok=True)
        if self.script_config.script.config_path_mode == "Folder":
            shutil.copytree(
                self.script_config_path,
                self.mas_dir,
                dirs_exist_ok=True,
            )
            logger.success(f"通用脚本配置已保存到: {self.mas_dir}")
        elif self.script_config.script.config_path_mode == "File":
            shutil.copy(
                self.script_config_path,
                self.mas_dir / self.script_config_path.name,
            )
            logger.success(
                f"通用脚本配置已保存到: {self.mas_dir / self.script_config_path.name}"
            )

    async def on_crash(self, e: Exception):
        await self.cur_user_item.set_state(status="异常")
        logger.opt(exception=True).warning(f"脚本设置任务出现异常: {e}")
        await Publisher.send(
            id=self.task_info.task_id,
            type="task.notice",
            data=WSTaskNoticeData(level="error", message=f"脚本设置任务出现异常: {e}"),
        )


class ScriptViewTask(ScriptConfigTask, ScriptViewWorker):
    mode = ScriptViewWorker.mode
