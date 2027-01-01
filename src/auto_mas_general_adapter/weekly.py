"""账号自己的七份原生配置。换日只决定自动运行，编辑的星期独立选择。"""

import shutil
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, get_args

from auto_mas_core.host.utils_common_config import archive
from auto_mas_core.utils import io

Weekday = Literal[
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
]
WEEKDAYS = get_args(Weekday)


def current_day(hour: int, minute: int) -> Weekday:
    local = datetime.now().astimezone().replace(tzinfo=None)
    return WEEKDAYS[(local - timedelta(hours=hour, minutes=minute)).weekday()]


def day_directory(account: Path, day: Weekday) -> Path:
    return account / "Weekly" / day / "ConfigFile"


def configured(directory: Path, path: Path | None, mode: str) -> bool:
    if mode == "File":
        return path is not None and (directory / path.name).is_file()
    return directory.is_dir() and any(directory.iterdir())


def save_day(source: Path, destination: Path, mode: str) -> None:
    """先复制到同盘临时目录，完整换入前保留原有星期配置。"""
    if (
        mode == "File"
        and not source.is_file()
        or mode == "Folder"
        and not source.is_dir()
    ):
        raise ValueError("脚本配置不存在或类型不符，未保存周轮换配置")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        staging = Path(temporary) / "ConfigFile"
        if mode == "Folder":
            shutil.copytree(source, staging)
        else:
            staging.mkdir()
            shutil.copy2(source, staging / source.name)
        if destination.is_dir():
            archive.archive_dir(destination, destination.parent / "Backups")
        io.swap_in_dir(staging, destination)
