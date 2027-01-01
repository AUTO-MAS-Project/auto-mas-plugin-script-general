"""通用脚本专项插件入口。"""

from auto_mas_core import Config
from auto_mas_core.adapters.script import (
    ScriptAdapterPlugin,
    ScriptTypeDecl,
)

from .config import GeneralConfig, GeneralUserConfig
from .manager import GeneralExpander
from .panel_api import PanelRoutes, router
from .tools.restore_service import RESTORE_POOLS


def _remember_new_script(sender, event) -> None:
    script = event.entry
    args = event.add_arguments
    if (
        isinstance(script, GeneralConfig)
        and args is not None
        and args.source_uid is None
        and args.payload is None
        and args.uid is None
    ):
        script._setup_initial = script._setup_snapshot()


class Plugin(PanelRoutes, ScriptAdapterPlugin):
    api_router = router
    wants = (
        "obs.save_replay",
        "maafw.project.v1.detect_path",
        "maafw.project.v1.reimport",
    )
    script_type_key = "General"
    decl = ScriptTypeDecl(
        script_type=GeneralConfig,
        first_account_mode="wizard",
        user_type=GeneralUserConfig,
        expander_class=GeneralExpander,
        restore_pools=tuple(RESTORE_POOLS),
        # 新账号直接使用原生配置，旧账号缺少来源字段时仍按独立配置迁移。
        new_user_defaults=lambda: {"info": {"mode": "native"}},
        execution_session_check=None,
    )

    async def pre_enable(self) -> None:
        refs = {"games": Config.GameConfig}
        GeneralConfig.related_config = refs
        GeneralUserConfig.related_config = refs

    async def on_enable(self) -> None:
        Config.ScriptConfig.connect(_remember_new_script, kind="add")

    async def on_disable(self) -> None:
        Config.ScriptConfig.disconnect(_remember_new_script, kind="add")
        GeneralConfig.related_config = {}
        GeneralUserConfig.related_config = {}
