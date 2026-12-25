"""通用脚本专项插件入口。"""

import asyncio
from typing import Literal

from auto_mas_core import Config, ScriptEntry
from auto_mas_core.adapters.script import (
    ExecutionSessionCheckContext,
    ScriptAdapterPlugin,
    ScriptTypeDecl,
)

from .config import GeneralConfig, GeneralUserConfig, UniversalPlanConfig
from .log_preview import preview_log
from .manager import GeneralExpander
from .panel_api import router
from .sharing import general_share_service
from .tools.restore_service import RESTORE_POOLS
from .universal_plan import configured_days


def check_session(config: ScriptEntry, context: ExecutionSessionCheckContext):
    # 脚本和原生配置需要当前登录用户的文件权限。跨用户会话尚未提供文件交接。
    if not isinstance(config, GeneralConfig):
        return "unsupported_config"
    script = config.script
    if context.session.kind != "child_session" or not (
        script.script_path and script.config_path and script.log_path
    ):
        return "unsupported_config"
    # 分身只挂载客户端游戏，不能把缺失的模拟器句柄解释为无需启动游戏。
    if config.game_options.enabled:
        if config.game_options.type != "Client" or config.game.game_id == "-":
            return "unsupported_config"
        # 准入阶段尚无本轮账号清单，显式覆盖也必须能挂载到分身。
        for binding in (config.game, *(user.game for user in config.users.values())):
            if binding.game_id in ("-", "@parent"):
                continue
            target = Config.GameConfig.get(binding.game_id)
            if (
                binding.device_id == "-"
                or target is None
                or target.info.type != "client"
            ):
                return "unsupported_config"
    return None


class Plugin(ScriptAdapterPlugin):
    api_router = router
    wants = ("obs.save_replay",)
    provides_services = {
        "general.plan.v1.configured_days": "plan_days",
        "general.logs.v1.preview": "preview",
        "general.template.v1.inspect": "inspect_template",
        "general.template.v1.import": "import_template",
        "general.template.v1.upload": "upload_template",
    }
    script_type_key = "General"
    decl = ScriptTypeDecl(
        script_type=GeneralConfig,
        user_type=GeneralUserConfig,
        plan_type=UniversalPlanConfig,
        expander_class=GeneralExpander,
        restore_pools=tuple(RESTORE_POOLS),
        new_user_defaults=lambda: {"info": {"mode": "native"}},
        execution_session_check=check_session,
    )

    async def pre_enable(self) -> None:
        builtin = Config.ScriptConfig.entry_types.get("GeneralConfig")
        if builtin is not None and builtin.__module__.startswith("app."):
            raise RuntimeError("当前 AUTO-MAS 仍内置通用脚本，请先更新宿主")
        refs = {"PlanConfig": Config.PlanConfig, "games": Config.GameConfig}
        GeneralConfig.related_config = refs
        GeneralUserConfig.related_config = refs

    async def on_disable(self) -> None:
        GeneralConfig.related_config = {}
        GeneralUserConfig.related_config = {}

    async def plan_days(self, plan_id: str) -> list[str]:
        return configured_days(plan_id)

    async def preview(
        self,
        script_id: str,
        mode: Literal["head", "tail"],
        lines: int,
        *,
        fmt: str | None = None,
    ) -> tuple[str, list[str], bool] | None:
        """日期模板未匹配返回 None，显式路径不存在仍按文件缺失处理。"""
        entry = Config.ScriptConfig.get(script_id)
        if not isinstance(entry, GeneralConfig) or entry.script.log_path is None:
            raise KeyError("missing")
        log_format = entry.script.log_path_format if fmt is None else fmt
        try:
            return await asyncio.to_thread(
                preview_log, entry.script.log_path, log_format, mode, lines
            )
        except FileNotFoundError:
            if log_format:
                return None
            raise

    async def inspect_template(
        self, script_id: str, config_name: str
    ) -> list[dict[str, str]]:
        _, risks = general_share_service.build_share_config(script_id, config_name)
        return risks

    async def import_template(
        self, script_id: str, config_key: str, version_no: int | None
    ) -> None:
        await general_share_service.import_script_from_share(
            script_id, config_key, version_no
        )

    async def upload_template(
        self, script_id: str, config_name: str, description: str, acknowledged: bool
    ) -> None:
        await general_share_service.upload_script_to_share(
            script_id, config_name, description, acknowledged
        )
