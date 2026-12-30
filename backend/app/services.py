from datetime import date, timedelta
from typing import Dict, List, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import DailyTask, GoalResult, Week, WeeklyGoal, WeekStatus
from app.schemas import (
    GoalOut,
    PlanIn,
    TaskOut,
    TaskStat,
    WeekDetail,
    WeekStats,
    WeekSummary,
)

# Starlette renamed the constant (UNPROCESSABLE_ENTITY -> UNPROCESSABLE_CONTENT); use the number.
HTTP_422 = 422


def compute_stats(week: Week) -> WeekStats:
    by_task: Dict[Tuple[str, str], List[int]] = {}
    for t in week.tasks:
        counter = by_task.setdefault((t.group, t.title), [0, 0])
        counter[1] += 1
        if t.done:
            counter[0] += 1

    results = [g.result for g in week.goals]
    return WeekStats(
        tasks_done=sum(1 for t in week.tasks if t.done),
        tasks_total=len(week.tasks),
        goals_total=len(results),
        goals_done=results.count(GoalResult.DONE.value),
        goals_partial=results.count(GoalResult.PARTIAL.value),
        goals_missed=results.count(GoalResult.MISSED.value),
        goals_pending=results.count(GoalResult.PENDING.value),
        by_task=[TaskStat(group=g, title=title, done=d, total=n) for (g, title), (d, n) in by_task.items()],
    )


def to_summary(week: Week) -> WeekSummary:
    return WeekSummary(
        id=week.id,
        child_id=week.child_id,
        start_date=week.start_date,
        status=week.status,
        note=week.note,
        stats=compute_stats(week),
    )


def to_detail(week: Week) -> WeekDetail:
    return WeekDetail(
        **to_summary(week).model_dump(),
        goals=[GoalOut.model_validate(g) for g in week.goals],
        tasks=[TaskOut.model_validate(t) for t in week.tasks],
    )


def find_week(db: Session, child_id: int, start: date) -> Week | None:
    return db.scalar(select(Week).where(Week.child_id == child_id, Week.start_date == start))


def create_week(db: Session, child_id: int, start: date, copy_from_previous: bool) -> Week:
    week = Week(child_id=child_id, start_date=start, status=WeekStatus.DRAFT.value, note="")
    if copy_from_previous:
        prev = db.scalar(
            select(Week)
            .where(Week.child_id == child_id, Week.start_date < start)
            .order_by(Week.start_date.desc())
            .limit(1)
        )
        if prev is not None:
            for g in prev.goals:
                week.goals.append(WeeklyGoal(title=g.title, sort=g.sort))
            for t in prev.tasks:
                # Keep the weekday even if the previous week isn't adjacent.
                offset = (t.date - prev.start_date).days
                week.tasks.append(
                    DailyTask(date=start + timedelta(days=offset), title=t.title, group=t.group, sort=t.sort)
                )
    db.add(week)
    return week


def replace_plan(db: Session, week: Week, plan: PlanIn) -> None:
    if week.status == WeekStatus.REVIEWED.value:
        raise HTTPException(status.HTTP_409_CONFLICT, "week already reviewed; reopen it first")

    week_end = week.start_date + timedelta(days=6)
    for t in plan.tasks:
        if not (week.start_date <= t.date <= week_end):
            raise HTTPException(HTTP_422, f"task date {t.date} is outside the week")

    _check_ids([g.id for g in plan.goals], {g.id for g in week.goals}, "goal")
    _check_ids([t.id for t in plan.tasks], {t.id for t in week.tasks}, "task")

    week.note = plan.note

    goals_by_id = {g.id: g for g in week.goals}
    new_goals: List[WeeklyGoal] = []
    for idx, g in enumerate(plan.goals):
        obj = goals_by_id.get(g.id) if g.id is not None else None
        if obj is None:
            obj = WeeklyGoal(title=g.title)
        obj.title = g.title
        obj.sort = idx
        new_goals.append(obj)
    week.goals = new_goals  # delete-orphan removes the ones not listed

    tasks_by_id = {t.id: t for t in week.tasks}
    per_day_sort: Dict[date, int] = {}
    new_tasks: List[DailyTask] = []
    for t in plan.tasks:
        obj = tasks_by_id.get(t.id) if t.id is not None else None
        if obj is None:
            obj = DailyTask(title=t.title)
        obj.date = t.date
        obj.title = t.title
        obj.group = t.group
        obj.sort = per_day_sort.get(t.date, 0)
        per_day_sort[t.date] = obj.sort + 1
        new_tasks.append(obj)
    week.tasks = new_tasks


def _check_ids(ids: List[int | None], existing: set, kind: str) -> None:
    given = [i for i in ids if i is not None]
    if len(given) != len(set(given)):
        raise HTTPException(HTTP_422, f"duplicate {kind} id")
    unknown = set(given) - existing
    if unknown:
        raise HTTPException(HTTP_422, f"{kind} ids not in this week: {sorted(unknown)}")


def transition(db: Session, week: Week, from_status: WeekStatus, to_status: WeekStatus) -> None:
    """Compare-and-set on status so concurrent requests can't both succeed."""
    res = db.execute(
        update(Week)
        .where(Week.id == week.id, Week.status == from_status.value)
        .values(status=to_status.value)
        .execution_options(synchronize_session=False)
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"week is not {from_status.value}")
    db.commit()
    db.refresh(week)
