"""插件面板私有动作。配置字段的编辑和保存仍由宿主处理。"""

import asyncio
import os
import sys
from pathlib import Path
from typing import Any, Literal, Optional
from uuid import UUID

from auto_mas_core import Config, config_manager, data_center, plugin_route
from auto_mas_core.data_center import DataCenterError
from auto_mas_core.host.utils import is_remote_request
from auto_mas_core.utils import debug_pattern, get_logger
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from . import template_center
from .config import GeneralConfig, GeneralUserConfig
from .sharing import general_share_service
from .weekly import WEEKDAYS, configured, day_directory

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


@router.get("/user/{script_id}/{user_id}/weekly")
async def user_weekly(request: Request, script_id: UUID, user_id: UUID) -> dict:
    if request.headers.get("x-plugin-ui-script") != str(
        script_id
    ) or request.headers.get("x-plugin-ui-user") != str(user_id):
        raise HTTPException(403, "账号与当前面板不匹配")
    script = Config.ScriptConfig.get(script_id)
    user = script.users.get(user_id) if isinstance(script, GeneralConfig) else None
    if not isinstance(user, GeneralUserConfig):
        raise HTTPException(404, "找不到通用脚本账号")
    _authorize(request, user, "user")
    account = Config.data_path / str(script_id) / str(user_id)

    def status():
        return [
            day
            for day in WEEKDAYS
            if configured(
                day_directory(account, day),
                script.script.config_path,
                script.script.config_path_mode,
            )
        ]

    return {
        "scriptName": script.info.name,
        "configuredDays": await asyncio.to_thread(status),
    }


logger = get_logger("通用脚本面板")


def _script(request: Request, script_id: UUID) -> GeneralConfig:
    if request.headers.get("x-plugin-ui-script") != str(script_id):
        raise HTTPException(403, "托管与当前面板不匹配")
    script = Config.ScriptConfig.get(script_id)
    if not isinstance(script, GeneralConfig):
        raise HTTPException(404, "找不到通用脚本")
    page = request.headers.get("x-plugin-ui-page")
    _authorize(request, script, "setup" if page == "setup" else "script")
    return script


class TemplateQuery(BaseModel):
    page: int = Field(default=1, ge=1)
    keyword: str = Field(default="", max_length=256)


class TemplateSelection(BaseModel):
    configKey: str = Field(min_length=1, max_length=256)
    versionNo: int | None = Field(default=None, ge=1)


class TemplateName(BaseModel):
    # 更新时直接使用数据中心已有资源名，和网页上传的显示名上限一致。
    configName: str = Field(min_length=1, max_length=255)


class TemplateUpload(TemplateName):
    username: str = Field(min_length=1)
    fileId: int | None = Field(default=None, gt=0)
    changeNote: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=500)
    acknowledged: bool = False


class PushLogPattern(BaseModel):
    """推送日志采集模式配置（split/regex/multiline 三种模式按 type 区分，各模式使用对应字段）"""

    model_config = ConfigDict(str_max_length=4096)

    type: Literal["split", "regex", "multiline"] = Field(..., description="匹配类型")
    name: Optional[str] = Field(
        default=None, description="规则标题（供数据中心展示/说明）"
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
    logText: str = Field(default="", max_length=512 * 1024)

    @field_validator("logText")
    @classmethod
    def limit_lines(cls, value: str) -> str:
        if value.count("\n") >= 5000:
            raise ValueError("调试日志不能超过 5000 行")
        return value


@router.get("/script/{script_id}/help/{topic}")
async def log_pattern_help(
    request: Request,
    script_id: UUID,
    topic: Literal["split", "regex", "expression", "multiline"],
) -> FileResponse:
    _script(request, script_id)
    return FileResponse(
        Path(__file__).parent / "ui" / f"help-{topic}.json",
        media_type="application/json",
    )


class PathSelection(BaseModel):
    field: Literal["script_path", "config_path", "log_path", "track_process_exe"]
    path: str = Field(min_length=1, max_length=32767)


def validate_path(script: GeneralConfig, selection: PathSelection) -> str:
    root = script.info.root_path
    if not root or str(root) == ".":
        return "missing-root"
    target = Path(selection.path)
    if (
        not target.is_absolute()
        or ".." in target.parts
        or any(part.lower().endswith(".lnk") for part in target.parts)
    ):
        return "outside"
    roots = [root]
    if roaming := os.environ.get("APPDATA"):
        roots.append(Path(roaming))
    if selection.field == "log_path" and (local := os.environ.get("LOCALAPPDATA")):
        roots.append(Path(local))
    # 脚本本身可能也安装在 AppData。先锁定所选根，再解析链接，
    # 不允许跨出托管目录后从更宽的根目录重新获得授权。
    base = next(
        (path for path in roots if path.is_absolute() and path in target.parents), None
    )
    if base is None:
        return "outside"
    try:
        real = target.resolve(strict=True)
        if (
            real.suffix.lower() == ".lnk"
            or base.resolve(strict=True) not in real.parents
        ):
            return "outside"
        folder = (
            selection.field == "config_path"
            and script.script.config_path_mode == "Folder"
        )
        if folder and real.is_dir() or not folder and real.is_file():
            return "allowed"
    except (OSError, ValueError, RuntimeError):
        return "outside"
    return "outside"


async def _body[T: BaseModel](request: Request, model: type[T]) -> T:
    try:
        return model.model_validate_json(await request.body())
    except ValidationError as exc:
        raise HTTPException(422, "面板请求参数无效") from exc


def _current_script(request: Request) -> GeneralConfig:
    try:
        uid = UUID(request.headers.get("x-plugin-ui-script", ""))
    except ValueError as exc:
        raise HTTPException(403, "未指定当前托管") from exc
    return _script(request, uid)


class PanelRoutes:
    """固定路径由插件网关分发，面板标识由宿主注入。"""

    @plugin_route("/env")
    async def environment(self, request):
        _current_script(request)
        return {"remote": is_remote_request(), "macOS": sys.platform == "darwin"}

    @plugin_route("/paths/validate", methods=["POST"])
    async def validate(self, request):
        if is_remote_request():
            raise HTTPException(403, "仅限本机操作")
        script = _current_script(request)
        body = await _body(request, PathSelection)
        return {"status": await asyncio.to_thread(validate_path, script, body)}

    @plugin_route("/share/mine", methods=["POST"])
    async def my_shared_templates(self, request):
        _current_script(request)
        query = await _body(request, TemplateQuery)
        try:
            return await data_center.list_my_files(
                category_key=template_center.CATEGORY_KEY,
                page=query.page,
                keyword=query.keyword,
                page_size=20,
            )
        except DataCenterError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc

    @staticmethod
    def _setup_script(request: Request) -> GeneralConfig:
        if request.headers.get("x-plugin-ui-page") != "setup":
            raise HTTPException(403, "请在创建向导中操作")
        script = _current_script(request)
        if script.users:
            raise HTTPException(409, "已有账号，不能重新导入初始配置")
        return script

    @plugin_route("/setup/cancel", methods=["POST"])
    async def cancel_setup(self, request):
        """只清理本次运行中新建且无人使用的空白托管。"""
        if request.headers.get("x-plugin-ui-page") != "setup":
            raise HTTPException(403, "请在创建向导中操作")
        async with config_manager.transaction(new_boundary=True):
            script = _current_script(request)
            uid = script.uid
            if (
                script._setup_initial is None
                or script.is_locked
                or script.users
                or script._setup_initial != script._setup_snapshot()
                or str(uid) in Config.setting.DesktopSession.StartOnOpen
                or any(
                    item.Info.ScriptId == uid
                    for queue in Config.QueueConfig.values()
                    for item in queue.QueueItem.values()
                )
            ):
                return {"discarded": False}
            await Config.del_script(str(uid))
        return {"discarded": True}

    @plugin_route("/templates/list", methods=["POST"])
    async def list_templates(self, request):
        self._setup_script(request)
        body = await _body(request, TemplateQuery)
        try:
            items, pagination = await template_center.list_templates(
                body.page, 10, body.keyword.strip() or None
            )
        except DataCenterError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"items": items, **pagination}

    @plugin_route("/templates/import", methods=["POST"])
    async def import_template(self, request):
        body = await _body(request, TemplateSelection)
        script = self._setup_script(request)
        if script.is_locked:
            raise HTTPException(409, "托管已锁定")
        before = script._setup_snapshot()
        try:
            await general_share_service.import_script_from_share(
                str(script.uid), body.configKey, body.versionNo
            )
        except (DataCenterError, ValueError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"ok": True, "changed": before != script._setup_snapshot()}

    @plugin_route("/share/inspect", methods=["POST"])
    async def inspect_template(self, request):
        script = _current_script(request)
        body = await _body(request, TemplateName)
        _, risks = general_share_service.build_share_config(
            str(script.uid), body.configName
        )
        return {"risks": risks}

    @plugin_route("/share/upload", methods=["POST"])
    async def upload_template(self, request):
        body = await _body(request, TemplateUpload)
        if body.fileId is None and not body.description.strip():
            raise HTTPException(422, "请填写配置描述")
        if body.fileId is not None and not body.changeNote.strip():
            raise HTTPException(422, "请填写版本更新说明")
        script = _current_script(request)
        if script.is_locked:
            raise HTTPException(409, "脚本正在运行，无法上传配置")
        try:
            await general_share_service.upload_script_to_share(
                str(script.uid),
                body.configName,
                body.description,
                body.acknowledged,
                username=body.username,
                file_id=body.fileId,
                change_note=body.changeNote,
            )
        except DataCenterError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc
        return {"ok": True}

    @plugin_route("/debug-pattern", methods=["POST"])
    async def debug_log_pattern(self, request):
        _current_script(request)
        body = await _body(request, PatternDebugIn)
        error, multiline, rows = await asyncio.to_thread(
            debug_pattern, body.pattern.model_dump(exclude_none=True), body.logText
        )
        return {"configError": error, "isMultiline": multiline, "results": rows}

    @plugin_route("/project")
    async def project_hint(self, request):
        return {"hint": await _project_hint(_current_script(request), self.services)}

    @plugin_route("/project", methods=["POST"])
    async def convert_project(self, request):
        body = await _body(request, ProjectSelection)
        return await _convert_project(_current_script(request), body, self.services)


async def _project_hint(script: GeneralConfig, services) -> dict | None:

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
    # 探测由专项提供，真正的导入入口属于独立的项目更新插件。
    hint = {
        "projectPath": str(root),
        "canConvert": "MaaFW" in Config.script_classes
        and services.get("maafw.project.v1.reimport") is not None,
    }
    if not hint["canConvert"]:
        return hint
    detect = services.get("maafw.project.v1.detect_path")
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


class ProjectSelection(BaseModel):
    projectPath: str


async def _convert_project(
    script: GeneralConfig, body: ProjectSelection, services
) -> dict:
    hint = await _project_hint(script, services)
    if (
        not hint
        or hint["projectPath"] != body.projectPath
        or str(script.info.root_path) != body.projectPath
        or script.is_locked
    ):
        raise HTTPException(409, "项目已变更或暂时无法导入")
    if "MaaFW" not in Config.script_classes:
        raise HTTPException(503, "请安装并启用 MFW 插件")
    reimport = services.get("maafw.project.v1.reimport")
    if not hint["canConvert"] or reimport is None:
        raise HTTPException(503, "请安装并启用 MFW 项目更新插件")
    project = hint.get("name")
    name = script.info.name
    if not name or name in {"新通用托管", "新建通用脚本"}:
        name = project
    # MaaFW.info 只是只读投影，持久化字段属于 Info。
    info = {
        key: value
        for key, value in (("Name", name), ("ProjectLabel", project))
        if value
    }
    uid, _ = await Config.add_script("MaaFW", payload={"Info": info})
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
            try:
                await Config.del_script(str(uid))
            except Exception as exc:
                logger.opt(exception=True).warning(
                    f"清理未导入成功的 MFW 托管 {uid} 失败（{type(exc).__name__}）"
                )
    return {"scriptId": str(uid)}
