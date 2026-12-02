"""Civil-date agenda contracts and occurrence calculations."""

from datetime import date as CivilDate, datetime, timedelta
import re
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator

DateText = Annotated[str, Field(pattern=r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}$")]


class AgendaContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Repetition(AgendaContract):
    frequency: Literal["daily", "weekly"]
    count: int = Field(ge=2, le=52)


class AgendaEvent(AgendaContract):
    id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=100)
    date: DateText
    timezone: str = Field(min_length=1, max_length=100)
    projectId: str = Field(default="", max_length=64)
    taskKey: str = Field(default="", max_length=64)
    calendarUid: str = Field(default="", max_length=255)
    reminder: bool = False
    notify: bool = False
    priority: Literal["normal", "high", "low"] = "normal"
    acknowledged: list[DateText] = Field(default_factory=list, max_length=52)
    repeat: Repetition | None = None

    @model_validator(mode="after")
    def validate_event(self):
        if not self.title.strip() or len(self.title.encode("utf-16-le")) > 200 or (self.taskKey and not self.projectId):
            raise ValueError("Invalid event title or task link")
        if self.calendarUid and re.search(r"[\x00-\x1f\x7f]", self.calendarUid):
            raise ValueError("Invalid calendar UID")
        try:
            ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValueError("Unknown time zone") from error
        start = CivilDate.fromisoformat(self.date)
        if self.repeat:
            interval = 7 if self.repeat.frequency == "weekly" else 1
            if (start + timedelta(days=(self.repeat.count - 1) * interval)).year > 2099:
                raise ValueError("Series exceeds upper date bound")
        for text in self.acknowledged:
            CivilDate.fromisoformat(text)
        return self

    def due(self, instant: datetime):
        today = instant.astimezone(ZoneInfo(self.timezone)).date()
        return self.due_on(today)

    def due_on(self, today: CivilDate):
        day = today.isoformat()
        if not self.reminder or not self.notify or day in self.acknowledged:
            return None
        delta = (today - CivilDate.fromisoformat(self.date)).days
        step = 7 if self.repeat and self.repeat.frequency == "weekly" else 1
        count = self.repeat.count if self.repeat else 1
        if 0 <= delta < count * step and delta % step == 0:
            return day
        return None
