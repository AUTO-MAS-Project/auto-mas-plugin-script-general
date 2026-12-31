"""只预览配置所指的本机日志，不接受客户端指定文件。"""

import os
import stat
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from auto_mas_core.host.config_types import STANDARD_BLOCKED_DIRS, FilePath, path_policy
from auto_mas_core.utils import decode_bytes
from pydantic import TypeAdapter

from .config.script import validate_log_format
from .log_locator import LogLocator

_SAMPLE = TypeAdapter(
    Annotated[Path | None, path_policy(kind="file", blocked_dirs=STANDARD_BLOCKED_DIRS)]
)
_FILE = TypeAdapter(FilePath)
_MAX_BYTES = 512 * 1024
_MAX_LINES = 5000


def _read(
    path: Path, mode: Literal["head", "tail"], lines: int
) -> tuple[list[str], bool]:
    # 固定一次快照的长度，避免持续追加时无限追读。
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise PermissionError
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(before, opened):
            raise PermissionError
        size = opened.st_size
        # 额外检查一个换行字节，恰好落在完整行边界时要保留这一行。
        start = max(0, size - _MAX_BYTES - 1) if mode == "tail" else 0
        stream.seek(start)
        remaining = min(size, _MAX_BYTES + 1)
        data = bytearray()
        while remaining:
            chunk = stream.read(min(65536, remaining))
            if not chunk:
                break
            data.extend(chunk)
            remaining -= len(chunk)
    truncated = size > _MAX_BYTES or size > len(data)
    if truncated:
        # 从行中间切入时舍弃不完整行，单行超过上限时避免输出乱码。
        if b"\n" not in data or (mode == "tail" and data.find(b"\n") == len(data) - 1):
            raise OverflowError
        if mode == "head":
            del data[min(_MAX_BYTES, data.rfind(b"\n") + 1) :]
        else:
            del data[: data.find(b"\n") + 1]
    rows = bytes(data).split(b"\n")
    if not rows[-1]:
        rows.pop()
    limit = _MAX_LINES if lines == -1 else min(lines, _MAX_LINES)
    truncated |= len(rows) > limit
    rows = rows[:limit] if mode == "head" or limit == 0 else rows[-limit:]
    return [
        decode_bytes(row.removesuffix(b"\r"), encodings=("utf-8-sig", "gb18030"))
        for row in rows
    ], truncated


def preview_log(
    sample: Path, fmt: str, mode: Literal["head", "tail"], lines: int
) -> tuple[str, list[str], bool]:
    if len(fmt) > 256 or any(c in fmt for c in "/\\\0"):
        raise ValueError
    validate_log_format(fmt)
    if (
        _SAMPLE.validate_python(sample) != sample
        or sample.parent.resolve() != sample.parent
    ):
        raise PermissionError
    locator = LogLocator(sample, fmt)
    reference = datetime.now()
    for attempt in range(2):
        try:
            path = locator.latest(reference) if fmt else sample
            if path is None:
                break
            if path.parent != sample.parent or _FILE.validate_python(path) != path:
                if not path.exists():
                    raise FileNotFoundError
                raise PermissionError
            rows, truncated = _read(path, mode, lines)
            return path.name, rows, truncated
        except FileNotFoundError:
            if attempt:
                raise
            # 扫描和打开之间恰逢轮转，重新定位一次。
    raise FileNotFoundError
