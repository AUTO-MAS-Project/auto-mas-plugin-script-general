"""计划选择和日期状态仅提供只读投影，所有写操作统一经宿主编辑器。"""

from typing import Any
from uuid import UUID

from auto_mas_core import Config
from fastapi import APIRouter, HTTPException, Request

from .config import GeneralConfig, GeneralUserConfig, UniversalPlanConfig
from .universal_plan import configured_days

PLUGIN_ID = "general_adapter"
router = APIRouter(prefix=f"/api/plugin/{PLUGIN_ID}/editor", include_in_schema=False)


def _authorize(request: Request, entry: Any, page: str) -> None:
    from auto_mas_core import Plugin

    headers = request.headers
    if (
        headers.get("x-plugin-ui-provider") != PLUGIN_ID
        or headers.get("x-plugin-ui-page") != page
    ):
        raise HTTPException(403, "面板与配置类型不匹配")
    mount = Plugin.resolve_frontend_surfaces(entry).get(page)
    if mount is None or mount.activationId != headers.get("x-plugin-ui-activation"):
        raise HTTPException(409, "插件界面已失效，请重新打开")


@router.get("/user/{script_id}/{user_id}/plans")
async def user_plans(request: Request, script_id: UUID, user_id: UUID) -> dict:
    if request.headers.get("x-plugin-ui-script") != str(
        script_id
    ) or request.headers.get("x-plugin-ui-user") != str(user_id):
        raise HTTPException(403, "账号与当前面板不匹配")
    script = Config.ScriptConfig.get(script_id)
    user = script.users.get(user_id) if isinstance(script, GeneralConfig) else None
    if not isinstance(user, GeneralUserConfig):
        raise HTTPException(404, "找不到通用脚本账号")
    _authorize(request, user, "user")
    return {
        "scriptName": script.info.name,
        "options": [
            {"label": plan.info.name, "value": str(plan.uid)}
            for plan in Config.PlanConfig.values()
            if isinstance(plan, UniversalPlanConfig)
            and plan.info.script_id == script_id
        ],
    }


@router.get("/plan/{plan_id}")
async def plan_state(request: Request, plan_id: UUID) -> dict:
    plan = Config.PlanConfig.get(plan_id)
    if not isinstance(plan, UniversalPlanConfig):
        raise HTTPException(404, "找不到通用脚本计划表")
    _authorize(request, plan, "plan")
    owner = (
        Config.ScriptConfig.get(plan.info.script_id) if plan.info.script_id else None
    )
    if not isinstance(owner, GeneralConfig):
        raise HTTPException(404, "找不到计划表所属托管")
    return {
        "scriptName": owner.info.name,
        "locked": owner.is_locked,
        "configuredDays": configured_days(str(plan_id)),
    }
