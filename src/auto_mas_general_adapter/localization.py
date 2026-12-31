"""通用脚本的计划选项和任务统计文案。"""

import json
from dataclasses import replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from auto_mas_core import Config
from auto_mas_core.host.core_notify_task_content import (
    DEFAULT_TEXT,
    build_script_statistics_payload,
)


@lru_cache(maxsize=6)
def messages(locale: str) -> dict[str, str]:
    # 选项接口的 locale 来自请求，只允许读取包内已发布的词表。
    if locale not in ("zh-CN", "zh-TW", "en-US", "ja-JP", "de-DE", "sv-SE"):
        locale = "zh-CN"
    path = Path(__file__).with_name("i18n") / f"{locale}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _statistics_text():
    # 后台任务没有浏览器上下文，跟随桌面端保存的语言。切换语言后下次通知即生效。
    try:
        path = Config.config_path / "frontend_config.json"
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return DEFAULT_TEXT
    locale = document.get("language") if isinstance(document, dict) else None
    if not isinstance(locale, str):
        return DEFAULT_TEXT
    labels = messages(locale)
    fields = ("stats_title", "stats_start", "stats_end", "stats_result", "stats_done")
    return replace(
        DEFAULT_TEXT,
        **{key: labels[f"plugins.general_adapter.notice.{key}"] for key in fields},
    )


def statistics_payload(statistics: dict, completed: bool):
    text = _statistics_text()
    timestamp = datetime.now().strftime("%m-%d")
    title = text.stats_title.format(account=statistics["user_info"])
    symbol = "√" if completed else "X"
    if completed:
        statistics = {**statistics, "user_result": text.stats_done}
    return build_script_statistics_payload(
        title=f"{timestamp} |{symbol}|  {title}",
        message=statistics,
        result_label=text.stats_result,
        text=text,
    )
