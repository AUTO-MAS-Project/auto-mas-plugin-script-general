#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""为模板分享服务装配托管配置读写与插件模板客户端。"""

from uuid import UUID

from auto_mas_core import Config, ConfigEntry, config_manager

from . import template_center
from .config import GeneralConfig
from .share_service import GeneralShareService


class _HostScripts:
    def get_script(self, uid: UUID) -> ConfigEntry | None:
        return Config.ScriptConfig[uid] if uid in Config.ScriptConfig else None

    async def update_script(self, uid: UUID, config: GeneralConfig) -> None:
        # 下载后重新查询 live 节点；同 Task 提交，沿用锁、信号和逐操作事务。
        async with config_manager.transaction(new_boundary=True):
            entry = self.get_script(uid)
            if not isinstance(entry, GeneralConfig):
                raise ValueError("通用托管不存在或已被替换")
            if entry.users:
                raise RuntimeError("已有账号，不能重新导入初始配置")
            if entry.is_locked:
                raise RuntimeError("脚本正在运行，无法导入配置")
            await entry.update(config, check_visibility=False)
            # 即使模板恰好与缺省配置相同，导入成功也应保留。
            config_manager.on_commit(lambda: setattr(entry, "_setup_initial", None))


general_share_service = GeneralShareService(
    scripts=_HostScripts(), config_center=template_center
)
