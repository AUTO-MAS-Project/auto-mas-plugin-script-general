"""通用计划的所属关系与配置副本定位，不解释原生配置内容。"""

import shutil
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import UUID

from auto_mas_core import PlanEntry

from .config.plan import UniversalPlanConfig


def plan_directory(
    *,
    data_path: Path,
    plan: PlanEntry,
    script_id: str,
    user_id: str | None = None,
    runtime: bool = False,
    day: str | None = None,
    now: datetime | None = None,
) -> Path:
    if not isinstance(plan, UniversalPlanConfig):
        raise ValueError("所选配置不是通用脚本计划表")
    if plan.info.script_id != UUID(script_id):
        raise ValueError("通用脚本计划表不属于当前脚本")
    group = day or plan.current_group(now or datetime.now().astimezone())
    if group != "ALL" and plan.day_group_of(group) != group:
        if not (group.startswith("Day") and plan.day_group_of(group[3:]) == group):
            raise ValueError("无效的计划日期")
    root = data_path / script_id / "Plans" / str(plan.uid) / group
    if runtime:
        root = root / "Users" / str(UUID(user_id or ""))
    return root / "ConfigFile"


def save_plan_config(
    *, source: Path, destination: Path, mode: Literal["File", "Folder"]
) -> None:
    """完整复制后再原子换入，失败时保留此前已保存的日期配置。"""
    from auto_mas_core.host.utils import io as config_io
    from auto_mas_core.host.utils_common_config import archive

    if mode == "Folder" and not source.is_dir():
        raise ValueError("脚本配置目录不存在，未保存计划配置")
    if mode == "File" and not source.is_file():
        raise ValueError("脚本配置文件不存在，未保存计划配置")
    if destination.is_dir():
        archive.archive_dir(destination, destination.parent / "Backups")
    with TemporaryDirectory() as temporary:
        staging = Path(temporary) / "ConfigFile"
        if mode == "Folder":
            shutil.copytree(source, staging)
        else:
            staging.mkdir()
            shutil.copy(source, staging / source.name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        config_io.swap_in_dir(staging, destination)
    archive.archive_dir(destination, destination.parent / "Backups")


def configured_days(plan_id: str) -> list[str]:
    from auto_mas_core import Config

    from .config import GeneralConfig
    from .config.plan import WEEKDAYS

    plan = Config.PlanConfig[UUID(plan_id)]
    if not isinstance(plan, UniversalPlanConfig) or plan.info.script_id is None:
        raise ValueError("通用脚本计划表不存在或未绑定脚本")
    script = Config.ScriptConfig[plan.info.script_id]
    if not isinstance(script, GeneralConfig):
        raise ValueError("计划所属脚本不存在")
    result = []
    for day in ["ALL", *WEEKDAYS, *(f"Day{i}" for i in range(1, 32))]:
        directory = plan_directory(
            data_path=Config.data_path,
            plan=plan,
            script_id=str(plan.info.script_id),
            day=day,
        )
        ready = directory.is_dir() and any(directory.iterdir())
        if script.script.config_path_mode == "File":
            ready = (
                script.script.config_path is not None
                and (directory / script.script.config_path.name).is_file()
            )
        if ready:
            result.append(day)
    return result
