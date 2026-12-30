from datetime import date
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import Principal, get_clock, get_db, get_principal, load_child, load_week_for_parent, require_parent
from app.models import DailyTask, Role, Week, WeeklyGoal, WeekStatus
from app.schemas import (
    GoalOut,
    GoalResultIn,
    PlanIn,
    TaskDoneIn,
    TaskOut,
    TodayOut,
    WeekCreate,
    WeekDetail,
    WeekSummary,
)
from app.services import create_week, find_week, replace_plan, to_detail, to_summary, transition
from app.timeutil import Clock, today_in, week_start

router = APIRouter(tags=["weeks"])

VISIBLE_TO_CHILD = (WeekStatus.PUBLISHED.value, WeekStatus.REVIEWED.value)


# ---------- shared by parent and child (parent = "preview child view") ----------


@router.get("/children/{child_id}/today", response_model=TodayOut)
def get_today(
    child_id: int,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    child = load_child(db, principal, child_id)
    today = today_in(child.timezone, clock.now())
    week = find_week(db, child.id, week_start(today))
    if week is None or week.status not in VISIBLE_TO_CHILD:
        return TodayOut(date=today, week=None, tasks=[], goals=[])
    return TodayOut(
        date=today,
        week=to_summary(week),
        tasks=[TaskOut.model_validate(t) for t in week.tasks if t.date == today],
        goals=[GoalOut.model_validate(g) for g in week.goals],
    )


@router.get("/children/{child_id}/weeks", response_model=List[WeekSummary])
def list_weeks(
    child_id: int,
    limit: int = Query(default=8, ge=1, le=52),
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    child = load_child(db, principal, child_id)
    stmt = select(Week).where(Week.child_id == child.id)
    if principal.role is Role.CHILD:
        stmt = stmt.where(Week.status.in_(VISIBLE_TO_CHILD))
    weeks = db.scalars(stmt.order_by(Week.start_date.desc()).limit(limit)).all()
    return [to_summary(w) for w in weeks]


@router.get("/children/{child_id}/weeks/{start_date}", response_model=WeekDetail)
def get_week(
    child_id: int,
    start_date: date,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    child = load_child(db, principal, child_id)
    week = find_week(db, child.id, start_date)
    if week is None or (principal.role is Role.CHILD and week.status not in VISIBLE_TO_CHILD):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "week not found")
    return to_detail(week)


@router.put("/tasks/{task_id}/done", response_model=TaskOut)
def set_task_done(
    task_id: int,
    body: TaskDoneIn,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    """Idempotent: sets the state instead of toggling, so client retries are safe."""
    task = db.get(DailyTask, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    week = db.get(Week, task.week_id)
    try:
        child = load_child(db, principal, week.child_id)
    except HTTPException:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")

    if week.status != WeekStatus.PUBLISHED.value:
        raise HTTPException(status.HTTP_409_CONFLICT, f"week is {week.status}")
    now = clock.now()
    if task.date > today_in(child.timezone, now):
        raise HTTPException(status.HTTP_409_CONFLICT, "cannot check a future task")

    if task.done != body.done:
        task.done = body.done
        task.done_at = now if body.done else None
        task.done_by = principal.role.value if body.done else None
        db.commit()
    return TaskOut.model_validate(task)


# ---------- parent only ----------


@router.post("/children/{child_id}/weeks", response_model=WeekDetail, status_code=status.HTTP_201_CREATED)
def create_week_endpoint(
    child_id: int,
    body: WeekCreate,
    principal: Principal = Depends(require_parent),
    db: Session = Depends(get_db),
):
    child = load_child(db, principal, child_id)
    if find_week(db, child.id, body.start_date) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "week already exists")
    week = create_week(db, child.id, body.start_date, body.copy_from_previous)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "week already exists")
    db.refresh(week)
    return to_detail(week)


@router.put("/weeks/{week_id}/plan", response_model=WeekDetail)
def put_plan(
    week_id: int,
    body: PlanIn,
    principal: Principal = Depends(require_parent),
    db: Session = Depends(get_db),
):
    week = load_week_for_parent(db, principal, week_id)
    replace_plan(db, week, body)
    db.commit()
    db.refresh(week)
    return to_detail(week)


@router.delete("/weeks/{week_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_week(week_id: int, principal: Principal = Depends(require_parent), db: Session = Depends(get_db)):
    week = load_week_for_parent(db, principal, week_id)
    if week.status != WeekStatus.DRAFT.value:
        raise HTTPException(status.HTTP_409_CONFLICT, "only draft weeks can be deleted")
    db.delete(week)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/weeks/{week_id}/publish", response_model=WeekDetail)
def publish_week(week_id: int, principal: Principal = Depends(require_parent), db: Session = Depends(get_db)):
    week = load_week_for_parent(db, principal, week_id)
    transition(db, week, WeekStatus.DRAFT, WeekStatus.PUBLISHED)
    return to_detail(week)


@router.post("/weeks/{week_id}/review", response_model=WeekDetail)
def review_week(week_id: int, principal: Principal = Depends(require_parent), db: Session = Depends(get_db)):
    week = load_week_for_parent(db, principal, week_id)
    transition(db, week, WeekStatus.PUBLISHED, WeekStatus.REVIEWED)
    return to_detail(week)


@router.post("/weeks/{week_id}/reopen", response_model=WeekDetail)
def reopen_week(week_id: int, principal: Principal = Depends(require_parent), db: Session = Depends(get_db)):
    week = load_week_for_parent(db, principal, week_id)
    transition(db, week, WeekStatus.REVIEWED, WeekStatus.PUBLISHED)
    return to_detail(week)


@router.put("/goals/{goal_id}/result", response_model=GoalOut)
def set_goal_result(
    goal_id: int,
    body: GoalResultIn,
    principal: Principal = Depends(require_parent),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    goal = db.get(WeeklyGoal, goal_id)
    if goal is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "goal not found")
    try:
        week = load_week_for_parent(db, principal, goal.week_id)
    except HTTPException:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "goal not found")
    if week.status != WeekStatus.PUBLISHED.value:
        raise HTTPException(status.HTTP_409_CONFLICT, f"week is {week.status}")

    goal.result = body.result
    goal.result_note = body.note
    goal.checked_at = None if body.result == "pending" else clock.now()
    db.commit()
    return GoalOut.model_validate(goal)
