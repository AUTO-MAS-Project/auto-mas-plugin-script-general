"""通用计划只选择生效的日期，原生配置按日完整保存。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Literal, Self
from uuid import UUID

from auto_mas_core.adapters.script import TASK_INPUT, ScriptPlanEntry
from auto_mas_core.host.config import UiVisibility, Virtual, legacy, ui, virtual_field
from auto_mas_core.host.models_task import TaskMode
from pydantic import Field

# 目录名与当前系统语言无关，日期仍按本地时间计算。
WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


class UniversalPlanConfig(ScriptPlanEntry):
    class InfoFields(ScriptPlanEntry.Info):
        name: Annotated[str, legacy(group="Info", name="Name")] = Field(
            default="新通用脚本计划表", description="计划表名称"
        )
        mode: Annotated[
            Literal["ALL", "Weekly", "Rotate"], legacy(group="Info", name="Mode")
        ] = Field(default="Weekly", description="计划表模式")
        rotate_days: Annotated[int, legacy(group="Info", name="RotateDays")] = Field(
            ge=1, le=31, default=7, description="多天轮换天数"
        )
        reset_hour: Annotated[int, legacy(group="Info", name="ResetHour")] = Field(
            ge=0, le=23, default=4, description="本地换日小时"
        )
        reset_minute: Annotated[int, legacy(group="Info", name="ResetMinute")] = Field(
            ge=0, le=59, default=0, description="本地换日分钟"
        )
        script_id: Annotated[
            UUID | None,
            legacy(group="Info", name="ScriptId"),
            ui(visibility=UiVisibility.DISABLE),
        ] = Field(default=None, description="所属托管")

        supported_modes: Virtual[list[str]] = None

    info: Annotated[InfoFields, TASK_INPUT] = Field(default_factory=InfoFields)

    @virtual_field("info.supported_modes")
    def _supported_modes(self):
        return [TaskMode.SCRIPT_CONFIG.value] if self.info.script_id else []

    def active_days(self) -> tuple[str, ...]:
        if self.info.mode == "ALL":
            return ("ALL",)
        if self.info.mode == "Weekly":
            return WEEKDAYS
        return tuple(f"Day{i}" for i in range(1, self.info.rotate_days + 1))

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        if "Info" in payload and not isinstance(payload["Info"], dict):
            raise ValueError("计划配置 Info 必须是对象")
        await super()._activate_from_payload(payload, regenerate_uuids=regenerate_uuids)

    async def update(self, other: Self, *, check_visibility: bool = True) -> None:
        if (
            "script_id" in other.info.model_fields_set
            and other.info.script_id != self.info.script_id
        ):
            raise ValueError("通用脚本计划表所属脚本不可修改")
        await super().update(other, check_visibility=check_visibility)

    @staticmethod
    def day_group_of(day: str) -> str | None:
        if day in WEEKDAYS:
            return day
        if day.isdigit() and 1 <= int(day) <= 31:
            return f"Day{int(day)}"
        return None

    def current_group(self, now: datetime) -> str:
        shifted = now - timedelta(
            hours=self.info.reset_hour, minutes=self.info.reset_minute
        )
        if self.info.mode == "ALL":
            return "ALL"
        if self.info.mode == "Weekly":
            return WEEKDAYS[shifted.weekday()]
        return f"Day{shifted.date().toordinal() % self.info.rotate_days + 1}"
