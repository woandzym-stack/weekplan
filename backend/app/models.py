import enum
from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime, utcnow


class Role(str, enum.Enum):
    PARENT = "parent"
    CHILD = "child"


class WeekStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    REVIEWED = "reviewed"


class GoalResult(str, enum.Enum):
    PENDING = "pending"
    DONE = "done"
    PARTIAL = "partial"
    MISSED = "missed"


class TaskGroup(str, enum.Enum):
    ROUTINE = "routine"
    SUBJECT = "subject"


class Parent(Base):
    __tablename__ = "parents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    apple_sub: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[Optional[str]] = mapped_column(String(320))
    apple_refresh_token_enc: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    children: Mapped[List["Child"]] = relationship(
        back_populates="parent",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Child.id",
    )


class Child(Base):
    __tablename__ = "children"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_id: Mapped[int] = mapped_column(ForeignKey("parents.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    timezone: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    parent: Mapped[Parent] = relationship(back_populates="children")


class PairingCode(Base):
    __tablename__ = "pairing_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AuthToken(Base):
    """Bearer token for a parent session or a paired child device.

    parent_id is always set so deleting a parent cascades to every token of
    the family; child_id is set only for child device tokens.
    """

    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(10))
    parent_id: Mapped[int] = mapped_column(ForeignKey("parents.id", ondelete="CASCADE"), index=True)
    child_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE"), index=True
    )
    device_name: Mapped[Optional[str]] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)


class Week(Base):
    __tablename__ = "weeks"
    __table_args__ = (UniqueConstraint("child_id", "start_date", name="uq_week_child_start"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default=WeekStatus.DRAFT.value)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    goals: Mapped[List["WeeklyGoal"]] = relationship(
        back_populates="week",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WeeklyGoal.sort",
    )
    tasks: Mapped[List["DailyTask"]] = relationship(
        back_populates="week",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(DailyTask.date, DailyTask.sort)",
    )


class WeeklyGoal(Base):
    __tablename__ = "weekly_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    result: Mapped[str] = mapped_column(String(16), default=GoalResult.PENDING.value)
    result_note: Mapped[str] = mapped_column(String(200), default="")
    checked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)

    week: Mapped[Week] = relationship(back_populates="goals")


class DailyTask(Base):
    __tablename__ = "daily_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(100))
    # "group" is an SQL keyword, keep the column name unambiguous.
    group: Mapped[str] = mapped_column("task_group", String(16), default=TaskGroup.ROUTINE.value)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    done_by: Mapped[Optional[str]] = mapped_column(String(10))
    sort: Mapped[int] = mapped_column(Integer, default=0)

    week: Mapped[Week] = relationship(back_populates="tasks")
