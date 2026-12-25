"""通用账号。旧账号的 Base 优先于更早的 Mode，Fixed 对应宿主的无计划选项。"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, ClassVar, Literal, Self
from uuid import UUID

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
    config_manager,
    ui,
    virtual_field,
)
from auto_mas_core.adapters.script import TASK_INPUT
from auto_mas_core.host.config import legacy, ref, tz
from auto_mas_core.host.config_hints import (
    migrate_legacy_collections,
    migrate_legacy_fields,
)
from auto_mas_core.host.config_types import FilePath, WindowsNameString
from auto_mas_core.host.models_config_queue import Webhook
from auto_mas_core.host.models_config_shared import none_as
from auto_mas_core.host.utils import is_remote_request
from auto_mas_core.utils import UTC4, constants
from pydantic import Field, field_validator, model_validator

from .plan import UniversalPlanConfig


class GeneralUserConfig(UserEntry):
    related_config: ClassVar = {}

    game: Annotated[
        AccountGameBinding, ui(visibility=lambda entry: entry._game_visibility())
    ] = Field(default_factory=AccountGameBinding, description="游戏与设备")

    def can_auto_proxy(self) -> bool:
        return super().can_auto_proxy() and self.info.remained_day != 0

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
        name: Annotated[
            WindowsNameString, TASK_INPUT, legacy(group="Info", name="Name")
        ] = Field(default="新账号", description="账号名称")
        notes: Annotated[
            str, TASK_INPUT, legacy(group="Info", name="Notes"), ui(widget="textarea")
        ] = Field(default="无", description="备注")
        remained_day: Annotated[
            int,
            Field(ge=-1, le=9999),
            none_as(-1),
            legacy(group="Info", name="RemainedDay"),
        ] = Field(default=-1, description="剩余天数")
        enabled: Annotated[bool, TASK_INPUT, legacy(group="Info", name="Status")] = (
            Field(default=True, description="是否启用")
        )
        if_script_after_task: Annotated[
            bool, TASK_INPUT, legacy(group="Info", name="IfScriptAfterTask")
        ] = Field(default=False, description="是否在任务后执行脚本")
        if_script_before_task: Annotated[
            bool, TASK_INPUT, legacy(group="Info", name="IfScriptBeforeTask")
        ] = Field(default=False, description="是否在任务前执行脚本")
        script_after_task: Annotated[
            FilePath, TASK_INPUT, legacy(group="Info", name="ScriptAfterTask")
        ] = Field(default=None, description="任务后脚本路径")
        script_before_task: Annotated[
            FilePath, TASK_INPUT, legacy(group="Info", name="ScriptBeforeTask")
        ] = Field(default=None, description="任务前脚本路径")
        plan_id: Annotated[
            UUID | str,
            TASK_INPUT,
            legacy(
                group="Info",
                name="PlanMode",
                convert=lambda value: "-" if value == "Fixed" else value,
            ),
            ref(
                "PlanConfig",
                default="-",
                allow_values=("-",),
                entry_types=(UniversalPlanConfig,),
                display_field="info.name",
            ),
        ] = Field(default="-", description="固定配置或通用脚本计划表")
        # General 的三种来源与宿主通用枚举不同。缺省值用于还原旧账号，
        # 新账号的来源由专项声明的 new_user_defaults 指定。
        mode: Annotated[
            Literal["shared", "independent", "native"],
            TASK_INPUT,
            legacy(group="Info", name="Base"),
            legacy(group="Info", name="Mode", convert=constants.normalize_base_source),
        ] = Field(default="independent", description="配置来源")
        config_path: Virtual[str] = None

        @field_validator("plan_id")
        @classmethod
        def _plan_reference(cls, value: UUID | str) -> UUID | str:
            # 宿主持久化引用时会先转成字符串，运行时只允许有效的 UUID 或固定配置。
            if isinstance(value, UUID) or value == "-":
                return value
            return UUID(value)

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
            value = migrate_legacy_collections(cls, value, strict=True)
        return super()._prepare_input(value)

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        payload = type(self)._prepare_input(payload)
        if regenerate_uuids:
            # 日期副本归属于原托管的原账号，复制时从固定配置开始。
            payload = migrate_legacy_fields(type(self), payload)
            payload["info"] = {**payload.get("info", {}), "plan_id": "-"}
        await super()._activate_from_payload(payload, regenerate_uuids=regenerate_uuids)

    async def update(self, other: Self, *, check_visibility: bool = True) -> None:
        async with config_manager.transaction():
            if "plan_id" in other.info.model_fields_set and other.info.plan_id != "-":
                plan = Config.PlanConfig.get(other.info.plan_id)
                owner = self.parent.parent if self.parent is not None else None
                if (
                    not isinstance(plan, UniversalPlanConfig)
                    or owner is None
                    or plan.info.script_id != owner.uid
                ):
                    raise ValueError("通用脚本计划表不属于当前脚本")
            await super().update(other, check_visibility=check_visibility)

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
