"""插件面板私有动作。配置字段的编辑和保存仍由宿主处理。"""

from pathlib import Path
from typing import Any, Literal, Optional
from uuid import UUID

from auto_mas_core import Config
from auto_mas_core.host.services import ConfigCenterError
from auto_mas_core.host.utils import is_remote_request
from auto_mas_core.utils import debug_pattern, get_logger
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .config import GeneralConfig, GeneralUserConfig, UniversalPlanConfig
from .sharing import general_share_service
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


logger = get_logger("通用脚本面板")


def _script(request: Request, script_id: UUID) -> GeneralConfig:
    if request.headers.get("x-plugin-ui-script") != str(script_id):
        raise HTTPException(403, "托管与当前面板不匹配")
    script = Config.ScriptConfig.get(script_id)
    if not isinstance(script, GeneralConfig):
        raise HTTPException(404, "找不到通用脚本")
    _authorize(request, script, "script")
    return script


class TemplateName(BaseModel):
    configName: str = Field(min_length=1, max_length=64)


class TemplateUpload(TemplateName):
    description: str = Field(min_length=1, max_length=500)
    acknowledged: bool = False


@router.post("/script/{script_id}/template/inspect")
async def inspect_template(
    request: Request, script_id: UUID, body: TemplateName
) -> dict:
    _script(request, script_id)
    _, risks = general_share_service.build_share_config(str(script_id), body.configName)
    return {"risks": risks}


@router.post("/script/{script_id}/template/upload")
async def upload_template(
    request: Request, script_id: UUID, body: TemplateUpload
) -> dict:
    if _script(request, script_id).is_locked:
        raise HTTPException(409, "脚本正在运行，无法上传配置")
    try:
        await general_share_service.upload_script_to_share(
            str(script_id), body.configName, body.description, body.acknowledged
        )
    except ConfigCenterError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


class PushLogPattern(BaseModel):
    """推送日志采集模式配置（split/regex/multiline 三种模式按 type 区分，各模式使用对应字段）"""

    type: Literal["split", "regex", "multiline"] = Field(..., description="匹配类型")
    name: Optional[str] = Field(
        default=None, description="规则标题（供分享站展示/说明）"
    )
    enabled: Optional[bool] = Field(
        default=None, description="单条规则启用/停用开关：停用时保留配置但不参与采集"
    )
    logType: Optional[str] = Field(default=None, description="日志类型：普通/失败")
    match: Optional[str] = Field(default=None, description="split 模式的匹配关键字")
    head: Optional[str] = Field(default=None, description="split 模式的首部关键字")
    headInclude: Optional[bool] = Field(
        default=None, description="split 模式是否包含首部关键字"
    )
    tail: Optional[str] = Field(default=None, description="split 模式的尾部关键字")
    tailInclude: Optional[bool] = Field(
        default=None, description="split 模式是否包含尾部关键字"
    )
    extract: Optional[str] = Field(
        default=None, description="regex 模式的提取正则（split/regex 通用）"
    )
    start: Optional[str] = Field(default=None, description="multiline 模式的起始行正则")
    end: Optional[str] = Field(default=None, description="multiline 模式的结束行正则")
    maxLines: Optional[int] = Field(
        default=None, description="multiline 模式的最大跨行数"
    )


class PatternDebugIn(BaseModel):
    pattern: PushLogPattern
    logText: str = ""


@router.post("/script/{script_id}/debug-pattern")
async def debug_log_pattern(
    request: Request, script_id: UUID, body: PatternDebugIn
) -> dict:
    _script(request, script_id)
    error, multiline, rows = debug_pattern(
        body.pattern.model_dump(exclude_none=True), body.logText
    )
    return {"configError": error, "isMultiline": multiline, "results": rows}


async def _project_hint(script: GeneralConfig) -> dict | None:
    from auto_mas_core import Plugin

    # 只探测已保存的根目录。面板不能指定其他本机路径或导入目标。
    if is_remote_request():
        raise HTTPException(403, "仅限本机操作")
    root = script.info.root_path
    if (
        not root
        or str(root) == "."
        or not any(
            (Path(root) / file).is_file()
            for file in ("interface.json", "interface.jsonc")
        )
    ):
        return None
    hint = {"projectPath": str(root), "canConvert": "MaaFW" in Config.script_classes}
    if not hint["canConvert"]:
        return hint
    detect = Plugin.services.get("maafw.project.v1.detect_path")
    if detect is None:
        return hint
    try:
        result = await detect({"path": str(root)})
        if result.get("ok") is True:
            if not result["loadable"]:
                return None
            hint.update(name=result.get("name"), version=result.get("version"))
    except Exception as exc:
        # 旧版 MFW 未提供探测能力时仍允许用户尝试正式导入。
        logger.warning(f"MFW 项目探测不可用（{type(exc).__name__}）")
    return hint


@router.get("/script/{script_id}/project")
async def project_hint(request: Request, script_id: UUID) -> dict:
    return {"hint": await _project_hint(_script(request, script_id))}


class ProjectSelection(BaseModel):
    projectPath: str


@router.post("/script/{script_id}/project")
async def convert_project(
    request: Request, script_id: UUID, body: ProjectSelection
) -> dict:
    from auto_mas_core import Plugin

    script = _script(request, script_id)
    hint = await _project_hint(script)
    if (
        not hint
        or not hint["canConvert"]
        or hint["projectPath"] != body.projectPath
        or str(script.info.root_path) != body.projectPath
        or script.is_locked
    ):
        raise HTTPException(409, "项目已变更或暂时无法导入")
    reimport = Plugin.services.get("maafw.project.v1.reimport")
    if reimport is None:
        raise HTTPException(503, "请安装并启用 MFW 插件")
    project = hint.get("name")
    name = script.info.name
    if not name or name in {"新通用托管", "新建通用脚本"}:
        name = project
    info = {
        key: value
        for key, value in (("name", name), ("project_label", project))
        if value
    }
    uid, _ = await Config.add_script("MaaFW", payload={"info": info})
    imported = False
    try:
        result = await reimport(
            {"script_id": str(uid), "source_path": body.projectPath}
        )
        if result["ok"] is not True:
            raise HTTPException(400, result.get("message") or "导入失败")
        imported = True
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning(f"MFW 项目导入失败（{type(exc).__name__}）")
        raise HTTPException(500, "导入失败") from exc
    finally:
        # 新建的空托管只属于本次转换，失败或中断时清理，不触碰原通用托管。
        if not imported:
            await Config.del_script(str(uid))
    return {"scriptId": str(uid)}
