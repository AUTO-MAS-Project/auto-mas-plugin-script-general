"""通用脚本专项插件入口。"""

import asyncio
from typing import Literal

from auto_mas_core import Config, config_manager
from auto_mas_core.adapters.script import (
    ScriptAdapterPlugin,
    ScriptTypeDecl,
)

from .config import GeneralConfig, GeneralUserConfig, UniversalPlanConfig
from .log_preview import preview_log
from .manager import GeneralExpander
from .panel_api import PanelRoutes, router
from .sharing import general_share_service
from .tools.restore_service import RESTORE_POOLS


class Plugin(PanelRoutes, ScriptAdapterPlugin):
    api_router = router
    wants = (
        "obs.save_replay",
        "maafw.project.v1.detect_path",
        "maafw.project.v1.reimport",
    )
    provides_services = {
        "general.logs.v1.preview": "preview",
        "general.template.v1.import": "import_template",
        "general.template.v1.inspect": "inspect_share",
        "general.template.v1.upload": "upload_share",
        "general.plan.v1.days": "plan_days",
    }
    script_type_key = "General"
    decl = ScriptTypeDecl(
        script_type=GeneralConfig,
        user_type=GeneralUserConfig,
        plan_type=UniversalPlanConfig,
        expander_class=GeneralExpander,
        restore_pools=tuple(RESTORE_POOLS),
        # 新账号直接使用原生配置，旧账号缺少来源字段时仍按独立配置迁移。
        new_user_defaults=lambda: {"info": {"mode": "native"}},
        execution_session_check=None,
    )

    async def pre_enable(self) -> None:
        refs = {"PlanConfig": Config.PlanConfig, "games": Config.GameConfig}
        GeneralConfig.related_config = refs
        GeneralUserConfig.related_config = refs

    async def on_enable(self) -> None:
        Config.PlanConfig.register_remove_guard(self._remove_plan)

    async def _remove_plan(self, collection, uid, plan) -> None:
        if not isinstance(plan, UniversalPlanConfig) or plan.info.script_id is None:
            return
        # 事务回滚时保留模板和账号进度。提交后原配置对象已失效。
        directory = Config.data_path / str(plan.info.script_id) / "Plans" / str(uid)

        @config_manager.on_commit
        async def cleanup():
            from auto_mas_core.utils import io

            if uid in collection:
                return
            # 任一层被替换成链接或联接点时，不沿它清理脚本目录外的文件。
            for path in (directory.parent.parent, directory.parent, directory):
                if path.is_symlink() or path.is_junction():
                    return
            await asyncio.to_thread(io.force_rmtree, directory)

    async def on_disable(self) -> None:
        Config.PlanConfig.unregister_remove_guard(self._remove_plan)
        GeneralConfig.related_config = {}
        GeneralUserConfig.related_config = {}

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

    async def import_template(
        self, script_id: str, config_key: str, version_no: int | None
    ) -> None:
        await general_share_service.import_script_from_share(
            script_id, config_key, version_no
        )

    async def inspect_share(
        self, script_id: str, config_name: str
    ) -> list[dict[str, str]]:
        _, risks = general_share_service.build_share_config(script_id, config_name)
        return risks

    async def upload_share(
        self, script_id: str, config_name: str, description: str, acknowledged: bool
    ) -> None:
        await general_share_service.upload_script_to_share(
            script_id, config_name, description, acknowledged
        )

    async def plan_days(self, plan_id: str) -> list[str]:
        from .universal_plan import configured_days

        return configured_days(plan_id)
