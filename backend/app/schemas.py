from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.timeutil import validate_timezone

GroupLiteral = Literal["routine", "subject"]
ResultLiteral = Literal["pending", "done", "partial", "missed"]
StatusLiteral = Literal["draft", "published", "reviewed"]
RoleLiteral = Literal["parent", "child"]


class InModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class OutModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------


class AppleSignInRequest(InModel):
    identity_token: str = Field(min_length=1, max_length=8192)
    authorization_code: Optional[str] = Field(default=None, max_length=1024)
    nonce: str = Field(min_length=16, max_length=128, description="Raw nonce; Apple receives its SHA-256")
    device_name: Optional[str] = Field(default=None, max_length=100)


class PairRequest(InModel):
    code: str = Field(pattern=r"^\d{6}$")
    device_name: Optional[str] = Field(default=None, max_length=100)


class ChildOut(OutModel):
    id: int
    name: str
    timezone: str


class ParentAuthResponse(BaseModel):
    token: str
    role: Literal["parent"] = "parent"
    parent_id: int
    children: List[ChildOut]


class ChildAuthResponse(BaseModel):
    token: str
    role: Literal["child"] = "child"
    child: ChildOut


class MeOut(BaseModel):
    role: RoleLiteral
    parent_id: int
    child: Optional[ChildOut] = None
    children: List[ChildOut] = []


# ---------- children & devices ----------


class ChildCreate(InModel):
    name: str = Field(min_length=1, max_length=50)
    timezone: Optional[str] = Field(default=None, max_length=64)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: Optional[str]) -> Optional[str]:
        return validate_timezone(v) if v else v


class ChildUpdate(InModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    timezone: Optional[str] = Field(default=None, max_length=64)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: Optional[str]) -> Optional[str]:
        return validate_timezone(v) if v else v


class PairingCodeOut(BaseModel):
    code: str
    expires_at: datetime


class DeviceOut(OutModel):
    id: int
    device_name: Optional[str]
    created_at: datetime
    last_seen_at: Optional[datetime]


# ---------- weeks ----------


class GoalOut(OutModel):
    id: int
    title: str
    sort: int
    result: ResultLiteral
    result_note: str
    checked_at: Optional[datetime]


class TaskOut(OutModel):
    id: int
    date: date
    title: str
    group: GroupLiteral
    done: bool
    done_at: Optional[datetime]
    done_by: Optional[RoleLiteral]
    sort: int


class TaskStat(BaseModel):
    title: str
    group: GroupLiteral
    done: int
    total: int


class WeekStats(BaseModel):
    tasks_done: int
    tasks_total: int
    goals_total: int
    goals_done: int
    goals_partial: int
    goals_missed: int
    goals_pending: int
    by_task: List[TaskStat]


class WeekSummary(BaseModel):
    id: int
    child_id: int
    start_date: date
    status: StatusLiteral
    note: str
    stats: WeekStats


class WeekDetail(WeekSummary):
    goals: List[GoalOut]
    tasks: List[TaskOut]


class WeekCreate(InModel):
    start_date: date
    copy_from_previous: bool = True

    @field_validator("start_date")
    @classmethod
    def _monday(cls, v: date) -> date:
        if v.weekday() != 0:
            raise ValueError("start_date must be a Monday")
        return v


class GoalIn(InModel):
    id: Optional[int] = None
    title: str = Field(min_length=1, max_length=200)


class TaskIn(InModel):
    id: Optional[int] = None
    date: date
    title: str = Field(min_length=1, max_length=100)
    group: GroupLiteral = "routine"


class PlanIn(InModel):
    """Full replacement of a week's plan. Items with an id are updated in place
    (keeping their done/result state); items without an id are created; existing
    items not listed are deleted."""

    note: str = Field(default="", max_length=1000)
    goals: List[GoalIn] = Field(default_factory=list, max_length=50)
    tasks: List[TaskIn] = Field(default_factory=list, max_length=300)


class GoalResultIn(InModel):
    result: ResultLiteral
    note: str = Field(default="", max_length=200)


class TaskDoneIn(InModel):
    done: bool


class TodayOut(BaseModel):
    date: date
    week: Optional[WeekSummary]
    tasks: List[TaskOut]
    goals: List[GoalOut]
