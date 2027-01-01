"""通用托管配置。旧字段只在读取旧档和共享模板时转换。"""

from __future__ import annotations

import re
from _strptime import TimeRE
from pathlib import Path as NativePath
from typing import Annotated, Any, ClassVar, Literal, Self

from auto_mas_core import (
    ConfigCollection,
    ConfigGroup,
    GameBinding,
    ScriptEntry,
    UiVisibility,
    collection,
    config_manager,
    ui,
)
from auto_mas_core.host.config import legacy
from auto_mas_core.host.config_hints import (
    migrate_legacy_fields,
)
from auto_mas_core.host.config_types import (
    STANDARD_BLOCKED_DIRS,
    CliArgumentListString,
    CliArgumentString,
    FilePath,
    FolderPath,
    path_policy,
)
from auto_mas_core.host.models_config_shared import none_as
from pydantic import Field, PrivateAttr, field_validator

from .user import GeneralUserConfig


def validate_log_format(value: str) -> str:
    """用与运行期一致的 strptime 编译器，保存前拒绝未知指令和重复分组。"""
    try:
        TimeRE().compile(value)
    except (KeyError, re.error, IndexError) as exc:
        raise ValueError(f"日志格式无法编译（{exc}）: {value}") from exc
    return value


class GeneralConfig(ScriptEntry):
    related_config: ClassVar = {}
    # 只在空白创建时记录。重启、热重载、复制和迁移均不继承取消资格。
    _setup_initial: dict[str, Any] | None = PrivateAttr(default=None)

    game: Annotated[
        GameBinding, ui(visibility=lambda entry: entry._game_visibility())
    ] = Field(default_factory=GameBinding, description="游戏与设备")

    def _setup_snapshot(self) -> dict[str, Any]:
        return self.model_dump(mode="json", context={"audience": "persist"})

    def _game_visibility(self) -> UiVisibility:
        return UiVisibility.SHOW if self.game_options.enabled else UiVisibility.HIDE

    async def update(self, other: Self, *, check_visibility: bool = True) -> None:
        # 同一批开关与绑定可以一起修改，先使游戏目标可见，失败一起撤回。
        async with config_manager.transaction():
            if "game_options" in other.model_fields_set:
                settings = type(self).model_validate(
                    {"game_options": other.game_options.model_dump(exclude_unset=True)}
                )
                await super().update(settings, check_visibility=check_visibility)
            await super().update(other, check_visibility=check_visibility)

    class GameFields(ConfigGroup):
        arguments: Annotated[
            CliArgumentString, legacy(group="Game", name="Arguments")
        ] = Field(default_factory=lambda: "", description="游戏启动参数")

        enabled: Annotated[bool, legacy(group="Game", name="Enabled")] = Field(
            default_factory=lambda: False, description="是否启用游戏"
        )

        if_force_close: Annotated[bool, legacy(group="Game", name="IfForceClose")] = (
            Field(default_factory=lambda: False, description="是否强制关闭")
        )

        path: Annotated[FilePath, legacy(group="Game", name="Path")] = Field(
            default_factory=lambda: None, description="游戏路径"
        )

        process_name: Annotated[str, legacy(group="Game", name="ProcessName")] = Field(
            default_factory=lambda: "", description="游戏进程名称"
        )

        type: Annotated[
            Literal["Emulator", "Client", "URL"], legacy(group="Game", name="Type")
        ] = Field(default_factory=lambda: "Emulator", description="游戏类型")

        url: Annotated[str, legacy(group="Game", name="URL")] = Field(
            default_factory=lambda: "", description="自定义协议URL"
        )

        wait_time: Annotated[
            int, Field(ge=0, le=9999), none_as(0), legacy(group="Game", name="WaitTime")
        ] = Field(default_factory=lambda: 0, description="等待时间（秒）")

    game_options: GameFields = Field(default_factory=GameFields)

    class InfoFields(ScriptEntry.Info):
        name: Annotated[str, legacy(group="Info", name="Name")] = Field(
            default_factory=lambda: "新通用托管", description="托管名称"
        )

        root_path: Annotated[FolderPath, legacy(group="Info", name="RootPath")] = Field(
            default_factory=lambda: None, description="根目录路径"
        )

    info: InfoFields = Field(default_factory=InfoFields)

    # 旧宿主在激活后读取 Run.ExecutionSession 进行一次性迁移。
    # 仅保留旧值，通用脚本仍只在主桌面运行。
    class LegacyRun(ConfigGroup):
        ExecutionSession: Annotated[
            Literal["main", "desktop"], ui(visibility=UiVisibility.HIDE)
        ] = "main"

    Run: LegacyRun = Field(default_factory=LegacyRun)

    class RunFields(ConfigGroup):
        hard_time_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Run", name="HardTimeLimit"),
        ] = Field(
            default_factory=lambda: 120,
            description="单账号运行总时限（分钟），包含等待和全部重试",
        )

        proxy_times_limit: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            legacy(group="Run", name="ProxyTimesLimit"),
        ] = Field(default_factory=lambda: 0, description="代理次数限制")

        run_time_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Run", name="RunTimeLimit"),
        ] = Field(
            default_factory=lambda: 10,
            description="运行时间限制（分钟）",
        )

        run_times_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Run", name="RunTimesLimit"),
        ] = Field(default_factory=lambda: 3, description="运行次数限制")

    run: RunFields = Field(default_factory=RunFields)

    class ScriptFields(ConfigGroup):
        arguments: Annotated[
            CliArgumentListString, legacy(group="Script", name="Arguments")
        ] = Field(default_factory=lambda: "", description="脚本参数")

        config_path: Annotated[
            NativePath | None,
            path_policy(kind="any", blocked_dirs=STANDARD_BLOCKED_DIRS),
            legacy(group="Script", name="ConfigPath"),
        ] = Field(description="配置文件路径", default_factory=lambda: None)

        config_path_mode: Annotated[
            Literal["File", "Folder"], legacy(group="Script", name="ConfigPathMode")
        ] = Field(default_factory=lambda: "File", description="配置路径模式")

        error_log: Annotated[str, legacy(group="Script", name="ErrorLog")] = Field(
            default_factory=lambda: "", description="错误日志匹配"
        )

        error_log_mode: Annotated[
            Literal["Split", "Regex"], legacy(group="Script", name="ErrorLogMode")
        ] = Field(
            default_factory=lambda: "Split",
            description="错误日志匹配模式：Split = 「|」分隔关键字子串包含；Regex = 正则表达式",
        )

        if_track_process: Annotated[
            bool, legacy(group="Script", name="IfTrackProcess")
        ] = Field(default_factory=lambda: False, description="是否追踪进程")

        log_hook_enabled: Annotated[
            bool, legacy(group="Script", name="LogHookEnabled")
        ] = Field(
            default_factory=lambda: False,
            description="日志预处理启用开关：关闭时保留规则配置，行为与未配置预处理完全一致",
        )

        log_hook_rules: Annotated[str, legacy(group="Script", name="LogHookRules")] = (
            Field(
                default_factory=lambda: "",
                description='日志预处理规则（JSON 数组，每项形如 {"type":"drop|replace",...}）； 预处理先于任务日志、推送日志采集与成功/失败判定执行，丢弃的行不进入下游',
            )
        )

        log_path: Annotated[
            NativePath | None,
            path_policy(kind="file", blocked_dirs=STANDARD_BLOCKED_DIRS),
            legacy(group="Script", name="LogPath"),
        ] = Field(default_factory=lambda: None, description="日志路径")

        log_path_format: Annotated[
            str, legacy(group="Script", name="LogPathFormat")
        ] = Field(default_factory=lambda: "%Y-%m-%d", description="日志路径格式")

        log_time_end: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Script", name="LogTimeEnd"),
        ] = Field(default_factory=lambda: 1, description="日志时间戳结束位置")

        log_time_format: Annotated[
            str, legacy(group="Script", name="LogTimeFormat")
        ] = Field(
            default_factory=lambda: "%Y-%m-%d %H:%M:%S", description="日志时间格式"
        )

        log_time_start: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Script", name="LogTimeStart"),
        ] = Field(default_factory=lambda: 1, description="日志时间戳开始位置")

        push_log_enabled: Annotated[
            bool, legacy(group="Script", name="PushLogEnabled")
        ] = Field(
            default_factory=lambda: False,
            description="推送日志启用开关：关闭后保留高级正则配置，但不会实际采集推送日志",
        )

        push_log_patterns: Annotated[
            str, legacy(group="Script", name="PushLogPatterns")
        ] = Field(
            default_factory=lambda: "",
            description='推送日志高级模式（JSON 数组，每项形如 {"type":"regex|multiline",...}）',
        )

        script_path: Annotated[
            NativePath | None,
            path_policy(
                kind="any", must_exist=True, blocked_dirs=STANDARD_BLOCKED_DIRS
            ),
            legacy(group="Script", name="ScriptPath"),
        ] = Field(default_factory=lambda: None, description="脚本路径")

        success_log: Annotated[str, legacy(group="Script", name="SuccessLog")] = Field(
            default_factory=lambda: "", description="成功日志匹配"
        )

        success_log_mode: Annotated[
            Literal["Split", "Regex"], legacy(group="Script", name="SuccessLogMode")
        ] = Field(
            default_factory=lambda: "Split",
            description="成功日志匹配模式：Split = 「|」分隔关键字子串包含；Regex = 正则表达式",
        )

        track_process_cmdline: Annotated[
            CliArgumentString, legacy(group="Script", name="TrackProcessCmdline")
        ] = Field(default_factory=lambda: "", description="追踪进程的启动命令行参数")

        track_process_exe: Annotated[
            str, legacy(group="Script", name="TrackProcessExe")
        ] = Field(default_factory=lambda: "", description="追踪进程的文件路径")

        track_process_name: Annotated[
            str, legacy(group="Script", name="TrackProcessName")
        ] = Field(default_factory=lambda: "", description="追踪进程的名称")

        update_config_mode: Annotated[
            Literal["Never", "Success", "Failure", "Always"],
            legacy(group="Script", name="UpdateConfigMode"),
        ] = Field(default_factory=lambda: "Never", description="更新配置模式")

        @field_validator("log_path_format", "log_time_format")
        @classmethod
        def check_format(cls, value: str) -> str:
            return validate_log_format(value)

    script: ScriptFields = Field(default_factory=ScriptFields)
    users: Annotated[
        ConfigCollection[GeneralUserConfig], legacy(group="", name="UserData")
    ] = collection(GeneralUserConfig)

    @classmethod
    def normalize_payload(cls, data: dict[str, Any]) -> dict[str, Any]:
        for group in ("Script", "Game", "Info", "Run"):
            if group in data and not isinstance(data[group], dict):
                raise ValueError(f"托管配置 {group} 必须是对象")
        if "UserData" in data and "users" in data:
            raise ValueError("旧集合 UserData 和 users 不能同时存在")
        data = migrate_legacy_fields(cls, data)
        script = data.get("script")
        if isinstance(script, dict):
            # 保留旧文件选择器的名称兼容，其他值交给字段校验。
            mode = script.get("config_path_mode")
            if isinstance(mode, str) and "所有文件" in mode:
                script["config_path_mode"] = "File"
            elif mode == "文件夹":
                script["config_path_mode"] = "Folder"
        return data

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        await super()._activate_from_payload(
            self.normalize_payload(payload), regenerate_uuids=regenerate_uuids
        )
