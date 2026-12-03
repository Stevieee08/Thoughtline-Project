"""Predictive SLA monitoring.

Architecture
- ``build_features`` turns a ticket + shared context into a plain ``RiskFeatures`` record.
- A ``RiskModel`` turns features into a 0-100 score, a level and a list of human-readable factors.
- ``RuleBasedRiskModel`` is the current implementation: explicit, explainable rules. It is NOT
  machine learning and is labelled ``model_name="rules"`` everywhere it is stored or shown.
- Every *change* in assessed risk is stored in ``sla_risk_predictions`` together with the feature snapshot,
  so a trained model can later be fitted on (features -> did the ticket breach?) and swapped in through
  ``get_model()`` without changing callers.
"""
import json
import logging
import statistics
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy import func

from ..constants import OPEN_STATUSES
from ..extensions import db
from ..models import Employee, Notification, SLARiskPrediction, SupportRequest
from ..models.base import iso, utcnow

log = logging.getLogger("support.sla")


# --------------------------------------------------------------------------- features
@dataclass
class RiskFeatures:
    priority: str
    status: str
    category: str
    escalated: bool
    assigned: bool
    age_hours: float
    resolution_window_hours: float
    resolution_remaining_hours: float
    resolution_used_fraction: float
    response_window_hours: float | None
    response_remaining_hours: float | None
    responded: bool
    assignee_open_tickets: int | None
    team_avg_open_tickets: float
    hist_median_resolution_hours: float | None
    hist_sample_size: int


@dataclass
class RiskContext:
    """Aggregates shared by many tickets (computed once per sweep / per request)."""

    now: datetime
    workload: dict[int, int]
    team_avg_open: float
    history: dict[tuple[str, str], tuple[float, int]]  # (category, priority) -> (median hours, n)


def _hours(delta: timedelta) -> float:
    return delta.total_seconds() / 3600.0


_hist_cache: dict = {"at": 0.0, "data": None}
_hist_lock = threading.Lock()
HIST_TTL_SECONDS = 600


def invalidate_cache():
    with _hist_lock:
        _hist_cache["at"], _hist_cache["data"] = 0.0, None


def historical_resolution_stats() -> dict[tuple[str, str], tuple[float, int]]:
    """Median resolution time per (category, priority) over recently resolved tickets. Cached for 10 min."""
    with _hist_lock:
        if _hist_cache["data"] is not None and time.monotonic() - _hist_cache["at"] < HIST_TTL_SECONDS:
            return _hist_cache["data"]
    since = utcnow() - timedelta(days=current_app.config["SLA_HISTORY_DAYS"])
    rows = (db.session.query(SupportRequest.category, SupportRequest.priority,
                             func.timestampdiff(db.text("MINUTE"), SupportRequest.created_at, SupportRequest.resolved_at))
            .filter(SupportRequest.resolved_at.isnot(None), SupportRequest.resolved_at >= since,
                    SupportRequest.merged_into_id.is_(None))
            .all())
    buckets: dict[tuple[str, str], list[float]] = {}
    for cat, pri, minutes in rows:
        if minutes is not None and minutes >= 0:
            buckets.setdefault((cat, pri), []).append(minutes / 60.0)
    data = {k: (statistics.median(v), len(v)) for k, v in buckets.items()}
    with _hist_lock:
        _hist_cache["at"], _hist_cache["data"] = time.monotonic(), data
    return data


def build_context(now: datetime | None = None) -> RiskContext:
    now = now or utcnow()
    workload = dict(db.session.query(SupportRequest.assigned_employee_id, func.count(SupportRequest.id))
                    .filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.assigned_employee_id.isnot(None))
                    .group_by(SupportRequest.assigned_employee_id).all())
    staff = (db.session.query(func.count(Employee.id))
             .filter(Employee.is_active.is_(True), Employee.role.in_(["agent", "manager"])).scalar()) or 1
    avg = sum(workload.values()) / staff
    return RiskContext(now=now, workload=workload, team_avg_open=avg, history=historical_resolution_stats())


def build_features(req: SupportRequest, ctx: RiskContext) -> RiskFeatures:
    now = ctx.now
    window = max(_hours(req.due_at - req.created_at), 1e-6) if req.due_at else 0.0
    remaining = _hours(req.due_at - now) if req.due_at else 0.0
    age = max(_hours(now - req.created_at), 0.0)
    resp_window = _hours(req.response_due_at - req.created_at) if req.response_due_at else None
    resp_remaining = _hours(req.response_due_at - now) if req.response_due_at else None
    median, n = ctx.history.get((req.category, req.priority), (None, 0))
    return RiskFeatures(
        priority=req.priority, status=req.status, category=req.category, escalated=bool(req.escalated),
        assigned=req.assigned_employee_id is not None, age_hours=round(age, 3),
        resolution_window_hours=round(window, 3), resolution_remaining_hours=round(remaining, 3),
        resolution_used_fraction=round(age / window, 4) if window else 1.0,
        response_window_hours=round(resp_window, 3) if resp_window is not None else None,
        response_remaining_hours=round(resp_remaining, 3) if resp_remaining is not None else None,
        responded=req.first_response_at is not None,
        assignee_open_tickets=ctx.workload.get(req.assigned_employee_id, 0) if req.assigned_employee_id else None,
        team_avg_open_tickets=round(ctx.team_avg_open, 2),
        hist_median_resolution_hours=round(median, 2) if median is not None else None, hist_sample_size=n,
    )


# --------------------------------------------------------------------------- models
@dataclass
class Factor:
    code: str
    label: str
    points: int
    detail: str


@dataclass
class RiskResult:
    score: int
    level: str
    factors: list[Factor] = field(default_factory=list)

    def factors_json(self):
        return json.dumps([asdict(f) for f in self.factors])


class RiskModel(ABC):
    name: str
    version: str

    @abstractmethod
    def predict(self, f: RiskFeatures) -> RiskResult: ...


def _fmt_h(h: float) -> str:
    h = abs(h)
    return f"{round(h * 60)}m" if h < 1 else f"{h:.1f}h" if h < 48 else f"{h / 24:.1f}d"


class RuleBasedRiskModel(RiskModel):
    """Transparent additive scoring. Each rule contributes visible points; total is clamped to 0-99,
    with 100 reserved for an already-breached resolution SLA."""

    name, version = "rules", "1.0"

    def __init__(self, high: int = 70, medium: int = 40, min_samples: int = 5):
        self.high, self.medium, self.min_samples = high, medium, min_samples

    def level(self, score: int) -> str:
        return "High" if score >= self.high else "Medium" if score >= self.medium else "Low"

    def predict(self, f: RiskFeatures) -> RiskResult:
        out: list[Factor] = []
        if f.resolution_remaining_hours < 0:  # strictly past the deadline
            out.append(Factor("resolution_breached", "Resolution SLA breached", 100,
                              f"Due {_fmt_h(f.resolution_remaining_hours)} ago and still {f.status}."))
            return RiskResult(100, "High", out)

        u = f.resolution_used_fraction
        remaining = _fmt_h(f.resolution_remaining_hours)
        used = f"{min(u, 1):.0%} of the {_fmt_h(f.resolution_window_hours)} resolution window used; {remaining} remaining."
        if u >= 1.0:
            out.append(Factor("no_time_left", "Resolution deadline reached", 70, f"No time remaining ({used})"))
        elif u >= 0.9:
            out.append(Factor("time_critical", "Resolution deadline imminent", 45, used))
        elif u >= 0.75:
            out.append(Factor("time_pressure_high", "Most of the resolution window used", 35, used))
        elif u >= 0.5:
            out.append(Factor("time_pressure", "Half of the resolution window used", 20, used))
        elif u >= 0.25:
            out.append(Factor("time_elapsed", "Resolution window in progress", 8, used))
        else:
            out.append(Factor("time_ok", "Plenty of time remaining", 0, used))

        if not f.responded and f.response_remaining_hours is not None:
            if f.response_remaining_hours < 0:
                out.append(Factor("response_breached", "First-response SLA breached", 20,
                                  f"No first response; response was due {_fmt_h(f.response_remaining_hours)} ago."))
            elif f.response_window_hours and f.response_remaining_hours <= 0.25 * f.response_window_hours:
                out.append(Factor("response_due_soon", "First response due soon", 10,
                                  f"No first response yet; due in {_fmt_h(f.response_remaining_hours)}."))

        if not f.assigned:
            out.append(Factor("unassigned", "No assignee", 15, "Nobody owns this ticket yet."))
        if f.status in ("New", "Assigned") and u >= 0.5:
            out.append(Factor("not_started", "Work not started", 10,
                              f"Still '{f.status}' after {_fmt_h(f.age_hours)}."))
        if f.status == "Waiting for Customer":
            out.append(Factor("waiting_customer", "Waiting for customer", -10,
                              "Progress depends on the customer (the SLA clock is not paused)."))

        if f.assignee_open_tickets is not None:
            n, avg = f.assignee_open_tickets, f.team_avg_open_tickets
            if n >= max(12, 2 * avg):
                out.append(Factor("assignee_overloaded", "Assignee heavily loaded", 15,
                                  f"Assignee has {n} open tickets (team average {avg:.1f})."))
            elif n >= max(8, 1.5 * avg):
                out.append(Factor("assignee_busy", "Assignee busier than average", 10,
                                  f"Assignee has {n} open tickets (team average {avg:.1f})."))

        if f.hist_sample_size >= self.min_samples and f.hist_median_resolution_hours is not None:
            ratio = f.hist_median_resolution_hours / max(f.resolution_window_hours, 1e-6)
            detail = (f"Similar {f.category}/{f.priority} tickets took a median {_fmt_h(f.hist_median_resolution_hours)} "
                      f"(n={f.hist_sample_size}) vs a {_fmt_h(f.resolution_window_hours)} SLA.")
            if ratio >= 0.9:
                out.append(Factor("history_slow", "Similar tickets usually run late", 15, detail))
            elif ratio >= 0.6:
                out.append(Factor("history_tight", "Similar tickets use most of the SLA", 8, detail))
            else:
                out.append(Factor("history_ok", "Similar tickets usually finish in time", 0, detail))
        else:
            out.append(Factor("history_insufficient", "Not enough history", 0,
                              f"Only {f.hist_sample_size} resolved {f.category}/{f.priority} tickets in the history window."))

        if f.priority == "Critical":
            out.append(Factor("priority_critical", "Critical priority", 10, "Tight window and high business impact."))
        elif f.priority == "High":
            out.append(Factor("priority_high", "High priority", 5, "Shorter SLA window."))
        if f.escalated:
            out.append(Factor("escalated", "Escalated", 5, "A manager escalated this ticket."))

        score = max(0, min(99, sum(x.points for x in out)))
        out.sort(key=lambda x: -x.points)
        return RiskResult(score, self.level(score), out)


def get_model() -> RiskModel:
    """Single switch point for a future trained model (e.g. load a fitted classifier here)."""
    c = current_app.config
    return RuleBasedRiskModel(c["SLA_RISK_HIGH"], c["SLA_RISK_MEDIUM"], c["SLA_HISTORY_MIN_SAMPLES"])


# --------------------------------------------------------------------------- persistence + alerts
def assess(req: SupportRequest, ctx: RiskContext | None = None) -> RiskResult | None:
    if req.status not in OPEN_STATUSES or req.merged_into_id:
        return None
    ctx = ctx or build_context()
    return get_model().predict(build_features(req, ctx))


def _notify_high_risk(req: SupportRequest, result: RiskResult):
    top = next((f for f in result.factors if f.points > 0), None)
    reason = f": {top.label.lower()}" if top else ""
    msg = f"Ticket #{req.id} is at high SLA risk ({result.score}/100){reason}."
    if req.assigned_employee_id:
        recipients = [req.assigned_employee_id]
    else:  # nobody owns it: alert managers
        recipients = [i for (i,) in db.session.query(Employee.id).filter(
            Employee.role == "manager", Employee.is_active.is_(True))]
    for eid in recipients:
        db.session.add(Notification(employee_id=eid, request_id=req.id, type="sla_high_risk", message=msg[:500]))


def refresh(req: SupportRequest, trigger: str, ctx: RiskContext | None = None) -> RiskResult | None:
    """Recompute and stage the ticket's risk. Caller commits. Stores a prediction row only when the score or
    level changes; alerts on transition into High."""
    ctx = ctx or build_context()
    model = get_model()
    result = assess(req, ctx)
    prev_level, prev_score = req.sla_risk_level, req.sla_risk_score
    if result is None:
        req.sla_risk_score = req.sla_risk_level = None
        req.sla_risk_updated_at = ctx.now
        return None
    req.sla_risk_score, req.sla_risk_level, req.sla_risk_updated_at = result.score, result.level, ctx.now
    if (result.score, result.level) != (prev_score, prev_level):
        db.session.add(SLARiskPrediction(
            request_id=req.id, score=result.score, level=result.level, factors=result.factors_json(),
            features=json.dumps(asdict(build_features(req, ctx))), model_name=model.name,
            model_version=model.version, trigger=trigger, created_at=ctx.now))
    if result.level == "High" and prev_level != "High":
        _notify_high_risk(req, result)
    return result


_sweep_state = {"last": 0.0, "running": False}
_sweep_lock = threading.Lock()


def sweep(batch_size: int = 500) -> dict:
    """Re-assess every open ticket (risk changes as time passes). Keyset-batched, one shared context."""
    ctx = build_context()
    last_id, scanned, changed, high = 0, 0, 0, 0
    while True:
        batch = (db.session.query(SupportRequest)
                 .filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.id > last_id)
                 .order_by(SupportRequest.id).limit(batch_size).all())
        if not batch:
            break
        for req in batch:
            before = (req.sla_risk_score, req.sla_risk_level)
            r = refresh(req, "sweep", ctx)
            scanned += 1
            changed += before != ((r.score, r.level) if r else (None, None))
            high += bool(r and r.level == "High")
        last_id = batch[-1].id
        db.session.commit()
    with _sweep_lock:
        _sweep_state["last"] = time.monotonic()
    log.info("SLA sweep: %s open tickets, %s changed, %s high risk", scanned, changed, high)
    return {"scanned": scanned, "changed": changed, "high_risk": high, "at": iso(ctx.now)}


def maybe_sweep_async():
    """Trigger a background sweep if the last one is older than the configured interval."""
    from .jobs import submit

    interval = current_app.config["SLA_SWEEP_INTERVAL_SECONDS"]
    with _sweep_lock:
        if _sweep_state["running"] or time.monotonic() - _sweep_state["last"] < interval:
            return False
        _sweep_state["running"] = True

    def _run():
        try:
            sweep()
        finally:
            with _sweep_lock:
                _sweep_state["running"] = False
                _sweep_state["last"] = time.monotonic()

    submit(_run)
    return True


def reset_sweep_state():
    with _sweep_lock:
        _sweep_state["last"], _sweep_state["running"] = 0.0, False
