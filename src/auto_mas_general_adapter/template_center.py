#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""通用脚本在 AUTO-MAS 数据中心的模板。公开模板匿名读取，上传沿用宿主管理的登录会话。"""

import json
import os
from typing import Any

from auto_mas_core import data_center
from auto_mas_core.data_center import DataCenterError

# 数据中心按大小写区分分类。已发布的通用模板均在 GeneralConfig 下。
CATEGORY_KEY = os.environ.get("AUTO_MAS_CONFIG_CENTER_CATEGORY", "GeneralConfig")
MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024


def _template_item(item: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(item, dict) or not item.get("file_key"):
        raise DataCenterError("AUTO-MAS 数据中心返回的模板缺少配置标识")
    # 数据中心 file_key 对应插件面板的 configKey，字段名沿用已发布的模板协议。
    return {
        "projectKey": str(item.get("project_key", "")),
        "categoryKey": str(item.get("category_key", CATEGORY_KEY)),
        "configKey": str(item["file_key"]),
        "displayName": str(item.get("display_name", "")),
        "description": str(item.get("description") or ""),
        "ownerUsername": str(item.get("owner_username") or ""),
        "publishedVersionNo": item.get("published_version_no"),
        "publishedAt": str(item.get("published_at") or ""),
        "updatedAt": str(item.get("updated_at") or ""),
    }


async def list_templates(
    page: int, page_size: int, keyword: str | None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """只浏览已发布的通用脚本模板。"""
    data = await data_center.list_public_files(
        category_key=CATEGORY_KEY,
        page=page,
        page_size=page_size,
        keyword=keyword,
        max_bytes=MAX_DOWNLOAD_BYTES,
    )
    pagination = data.get("pagination") or {}
    if not isinstance(pagination, dict):
        raise DataCenterError("AUTO-MAS 数据中心返回的分页信息格式错误")
    try:
        items = [_template_item(item) for item in data["items"]]
        return items, {
            "page": int(pagination.get("page", page)),
            "pageSize": int(pagination.get("page_size", page_size)),
            "total": int(pagination.get("total", len(items))),
            "hasNext": bool(pagination.get("has_next", False)),
        }
    except (TypeError, ValueError) as exc:
        raise DataCenterError("AUTO-MAS 数据中心返回的模板列表格式错误") from exc


async def download_template(config_key: str, version_no: int | None) -> Any:
    """固定项目和分类，按选中版本下载。未指定版本时读取最新发布版。"""
    return await data_center.download_public_json(
        category_key=CATEGORY_KEY,
        file_key=config_key,
        version_no=version_no,
        max_bytes=MAX_DOWNLOAD_BYTES,
    )


async def upload_config(
    display_name: str,
    description: str,
    config: dict[str, Any],
    *,
    username: str,
    file_id: int | None,
    change_note: str,
) -> dict[str, Any]:
    """分享服务完成脱敏和风险确认后，提交模板供审核。"""
    return await data_center.publish_file(
        username=username,
        file_id=file_id,
        category_key=CATEGORY_KEY,
        display_name=display_name,
        description=description,
        change_note=change_note,
        # 版本归属由 file_id 确定，显示名可达 255 字，不能再拼后缀作为文件名。
        filename=f"{display_name}.json"
        if file_id is None
        else f"config-{file_id}.json",
        content=json.dumps(config, ensure_ascii=False).encode("utf-8"),
        content_type="application/json",
    )
