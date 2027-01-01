"""通用账号。旧账号的 Base 优先于更早的 Mode。"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, ClassVar, Literal

from auto_mas_core import (
    AccountGameBinding,
    Config,
    ConfigCollection,
    ConfigGroup,
    TagItem,
    UiVisibility,
    UserEntry,
    Virtual,
    collection,
    ui,
    virtual_field,
)
from auto_mas_core.host.config import legacy, tz
from auto_mas_core.host.config_hints import (
    migrate_legacy_collections,
)
from auto_mas_core.host.config_types import FilePath, WindowsNameString
from auto_mas_core.host.models_config_queue import Webhook
from auto_mas_core.host.models_config_shared import none_as
from auto_mas_core.host.utils import is_remote_request
from auto_mas_core.utils import UTC4, constants
from pydantic import Field, model_validator

from ..weekly import Weekday


class GeneralUserConfig(UserEntry):
    related_config: ClassVar = {}

    game: Annotated[
        AccountGameBinding, ui(visibility=lambda entry: entry._game_visibility())
    ] = Field(default_factory=AccountGameBinding, description="游戏与设备")

    def _game_visibility(self) -> UiVisibility:
        script = self.parent.parent if self.parent is not None else None
        return (
            UiVisibility.SHOW
            if script is not None and script.game_options.enabled
            else UiVisibility.HIDE
        )

    class DataFields(ConfigGroup):
        last_proxy_date: Annotated[
            datetime,
            tz(UTC4),
            ui(format="date"),
            legacy(group="Data", name="LastProxyDate"),
        ] = Field(
            default_factory=lambda: datetime(2000, 1, 1, tzinfo=UTC4),
            description="上次代理日期",
        )
        proxy_times: Annotated[int, legacy(group="Data", name="ProxyTimes")] = Field(
            ge=0, le=9999, default=0, description="代理次数"
        )

    data: DataFields = Field(default_factory=DataFields)

    class InfoFields(UserEntry.Info):
        name: Annotated[WindowsNameString, legacy(group="Info", name="Name")] = Field(
            default="新账号", description="账号名称"
        )
        notes: Annotated[
            str, legacy(group="Info", name="Notes"), ui(widget="textarea")
        ] = Field(default="无", description="备注")
        remained_day: Annotated[
            int,
            Field(ge=-1, le=9999),
            none_as(-1),
            legacy(group="Info", name="RemainedDay"),
        ] = Field(default=-1, description="剩余天数")
        enabled: Annotated[bool, legacy(group="Info", name="Status")] = Field(
            default=True, description="是否启用"
        )
        if_script_after_task: Annotated[
            bool, legacy(group="Info", name="IfScriptAfterTask")
        ] = Field(default=False, description="是否在任务后执行脚本")
        if_script_before_task: Annotated[
            bool, legacy(group="Info", name="IfScriptBeforeTask")
        ] = Field(default=False, description="是否在任务前执行脚本")
        script_after_task: Annotated[
            FilePath, legacy(group="Info", name="ScriptAfterTask")
        ] = Field(default=None, description="任务后脚本路径")
        script_before_task: Annotated[
            FilePath, legacy(group="Info", name="ScriptBeforeTask")
        ] = Field(default=None, description="任务前脚本路径")
        # SDK 基类预留的引用字段不参与本专项的编辑和执行。
        plan_id: ClassVar[None] = None
        # General 的三种来源与宿主通用枚举不同。缺省值用于还原旧账号，
        # 新账号的来源由专项声明的 new_user_defaults 指定。
        mode: Annotated[
            Literal["shared", "independent", "native"],
            legacy(group="Info", name="Base"),
            legacy(group="Info", name="Mode", convert=constants.normalize_base_source),
        ] = Field(default="independent", description="配置来源")
        config_path: Virtual[str] = None

    class Weekly(ConfigGroup):
        enabled: bool = Field(default=False, description="周轮换")
        edit_day: Weekday = Field(default="Monday", description="编辑星期")
        reset_hour: int = Field(default=4, ge=0, le=23, description="本地换日小时")
        reset_minute: int = Field(default=0, ge=0, le=59, description="本地换日分钟")

    weekly: Weekly = Field(default_factory=Weekly)
    info: InfoFields = Field(default_factory=InfoFields)

    class NotifyFields(UserEntry.Notify):
        if_send_statistic: Annotated[
            bool,
            legacy(group="Notify", name="IfSendStatistic"),
            ui(visibility=lambda entry: entry._notify_visibility()),
        ] = Field(default=False, description="是否发送统计信息")

    notify: NotifyFields = Field(default_factory=NotifyFields)
    custom_webhooks: Annotated[
        ConfigCollection[Webhook], legacy(group="", name="Notify_CustomWebhooks")
    ] = collection(Webhook)

    @model_validator(mode="before")
    @classmethod
    def _prepare_input(cls, value):
        if isinstance(value, dict):
            for group in ("Info", "Data", "Notify"):
                if group in value and not isinstance(value[group], dict):
                    raise ValueError(f"账号配置 {group} 必须是对象")
            if "Notify_CustomWebhooks" in value and "custom_webhooks" in value:
                raise ValueError(
                    "旧集合 Notify_CustomWebhooks 和 custom_webhooks 不能同时存在"
                )
            value = migrate_legacy_collections(cls, value)
        return super()._prepare_input(value)

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        payload = type(self)._prepare_input(payload)
        if regenerate_uuids:
            # 复制账号不复制外部文件，避免新账号误用原账号的轮换。
            payload = {**payload, "weekly": {}}
        await super()._activate_from_payload(payload, regenerate_uuids=regenerate_uuids)

    @virtual_field("info.config_path")
    def _config_path(self) -> str:
        owner = self.parent.parent if self.parent is not None else None
        if owner is None or is_remote_request():
            return ""
        return str(Config.data_path / str(owner.uid) / str(self.uid))

    @virtual_field("info.tags")
    def compute_tags(self) -> list[TagItem]:
        today = (
            self.data.last_proxy_date.astimezone(UTC4).date()
            == datetime.now(UTC4).date()
        )
        times = self.data.proxy_times if today else 0
        days = self.info.remained_day
        color = next(
            (
                name
                for limit, name in (
                    (-1, "default"),
                    (0, "red"),
                    (3, "orange"),
                    (7, "yellow"),
                    (30, "blue"),
                )
                if days <= limit
            ),
            "green",
        )
        notes = self.info.notes
        return [
            TagItem(
                text=f"任务：已代理{times}次" if times else "任务：未代理",
                color="green" if times else "orange",
            ),
            TagItem(
                text=f"剩余天数：{days}天" if days >= 0 else "剩余天数：无期限",
                color=color,
            ),
            TagItem(
                text=f"备注：{notes}" if len(notes) <= 20 else f"备注：{notes[:20]}...",
                color="default",
            ),
        ]
