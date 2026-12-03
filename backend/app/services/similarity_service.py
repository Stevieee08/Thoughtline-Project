"""Duplicate and related complaint detection (embedding-based), issue groups and human review.

Definitions
- duplicate: the SAME customer submitted the same complaint again (cosine >= DUPLICATE threshold and
  within SIMILARITY_DUPLICATE_WINDOW_DAYS).
- related: the same kind of problem reported by different customers, or a weaker same-customer match
  (cosine >= RELATED threshold and within SIMILARITY_RELATED_WINDOW_DAYS).
Nothing is ever merged or confirmed automatically: detections start as ``pending`` and need an employee.
"""
import logging
import re
from collections import Counter
from datetime import timedelta

from flask import current_app
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from ..ai import embeddings
from ..ai.base import AIProviderError
from ..constants import OPEN_STATUSES
from ..errors import AppError
from ..extensions import db
from ..models import (IssueGroup, Notification, RequestHistory, SupportRequest,
                      TicketEmbedding, TicketRelationship)
from ..models.base import iso, utcnow
from . import sla_risk
from .audit_service import audit
from .request_service import can_modify, get_visible_or_404, is_privileged, scope

log = logging.getLogger("support.similarity")
MAX_GROUP_SIZE = 500


# --------------------------------------------------------------------------- embeddings
def embed_ticket(req: SupportRequest) -> "embeddings.np.ndarray":
    provider = embeddings.get_provider()
    text = embeddings.complaint_text(req.subject, req.description)
    h = embeddings.text_hash(text)
    row = db.session.get(TicketEmbedding, req.id)
    if row and row.text_hash == h and row.model_name == provider.name:
        return embeddings.from_blob(row.vector)
    vec = provider.encode([text])[0]
    if row is None:
        row = TicketEmbedding(request_id=req.id)
        db.session.add(row)
    row.model_name, row.dim, row.vector, row.text_hash, row.created_at = (
        provider.name, int(vec.shape[0]), embeddings.to_blob(vec), h, utcnow())
    return vec


def process_ticket(request_id: int) -> dict:
    """Embed one ticket and detect related/duplicate tickets. Never raises for embedding failures:
    marks ``embedding_status='failed'`` so ticket workflows continue and a rescan can be retried."""
    req = db.session.get(SupportRequest, request_id)
    if req is None:
        return {"status": "missing"}
    try:
        provider = embeddings.get_provider()
        embeddings.index.ensure_loaded(provider.name)
        vec = embed_ticket(req)
    except embeddings.EmbeddingError as e:
        db.session.rollback()
        req = db.session.get(SupportRequest, request_id)
        req.embedding_status = "failed"
        db.session.commit()
        log.warning("Embedding failed for ticket %s: %s", request_id, e)
        return {"status": "failed", "error": str(e)}
    req.embedding_status = "done"
    db.session.commit()
    embeddings.index.add(req.id, vec)
    links = detect(req, vec)
    return {"status": "done", "links": links}


def _candidate_filter(req, now):
    cfg = current_app.config
    lookback = now - timedelta(days=cfg["SIMILARITY_LOOKBACK_DAYS"])
    recent_closed = now - timedelta(days=cfg["SIMILARITY_RECENT_CLOSED_DAYS"])
    return and_(SupportRequest.id != req.id, SupportRequest.merged_into_id.is_(None),
                SupportRequest.created_at >= lookback,
                or_(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.resolved_at >= recent_closed))


def classify(similarity: float, same_customer: bool, days_apart: float) -> str | None:
    cfg = current_app.config
    if (same_customer and similarity >= cfg["SIMILARITY_DUPLICATE_THRESHOLD"]
            and days_apart <= cfg["SIMILARITY_DUPLICATE_WINDOW_DAYS"]):
        return "duplicate"
    if similarity >= cfg["SIMILARITY_RELATED_THRESHOLD"] and days_apart <= cfg["SIMILARITY_RELATED_WINDOW_DAYS"]:
        return "related"
    return None


def detect(req: SupportRequest, vec) -> int:
    """Bounded search: top-K nearest neighbours from FAISS, then relevance filters in SQL (<= K rows)."""
    cfg = current_app.config
    now = utcnow()
    hits = embeddings.index.search(vec, cfg["SIMILARITY_TOP_K"] * 3 + 1)
    sims = {i: s for i, s in hits if i != req.id and s >= cfg["SIMILARITY_RELATED_THRESHOLD"]}
    if not sims:
        _regroup([req.id])
        db.session.commit()
        return 0
    cands = (db.session.query(SupportRequest).filter(SupportRequest.id.in_(list(sims)))
             .filter(_candidate_filter(req, now)).all())
    proposals = []
    for c in cands:
        days = abs((req.created_at - c.created_at).total_seconds()) / 86400
        kind = classify(sims[c.id], c.customer_id == req.customer_id, days)
        if kind:
            proposals.append((sims[c.id], c, kind))
    proposals.sort(key=lambda x: -x[0])
    created = 0
    for sim, c, kind in proposals[: cfg["SIMILARITY_MAX_LINKS"]]:
        created += _upsert(req, c, kind, sim)
    _regroup([req.id] + [c.id for _, c, _ in proposals])
    db.session.commit()
    return created


def _upsert(req, other, kind, sim) -> int:
    a, b = sorted((req.id, other.id))
    rel = db.session.query(TicketRelationship).filter_by(request_a_id=a, request_b_id=b).first()
    model = embeddings.get_provider().name
    if rel:
        if rel.status == "pending":  # refresh a pending proposal; never touch reviewed decisions
            rel.similarity = max(rel.similarity, sim)
            if kind == "duplicate":
                rel.relation_type = "duplicate"
        return 0
    try:
        with db.session.begin_nested():
            db.session.add(TicketRelationship(request_a_id=a, request_b_id=b, relation_type=kind, similarity=sim,
                                              same_customer=req.customer_id == other.customer_id,
                                              status="pending", detected_by=model))
    except IntegrityError:  # concurrent detection already inserted this pair
        return 0
    if kind == "duplicate":
        for eid in {req.assigned_employee_id, other.assigned_employee_id} - {None}:
            db.session.add(Notification(employee_id=eid, request_id=req.id, type="potential_duplicate",
                                        message=f"Ticket #{req.id} may duplicate #{other.id} (similarity {sim:.2f})."))
    return 1


# --------------------------------------------------------------------------- issue groups
def _neighbours(ids: set[int]) -> dict[int, set[int]]:
    rows = (db.session.query(TicketRelationship.request_a_id, TicketRelationship.request_b_id)
            .filter(TicketRelationship.status != "rejected",
                    or_(TicketRelationship.request_a_id.in_(ids), TicketRelationship.request_b_id.in_(ids))).all())
    out: dict[int, set[int]] = {}
    for a, b in rows:
        out.setdefault(a, set()).add(b)
        out.setdefault(b, set()).add(a)
    return out


def _component(seed: int) -> set[int]:
    seen, frontier = {seed}, {seed}
    while frontier and len(seen) < MAX_GROUP_SIZE:
        nb = _neighbours(frontier)
        frontier = {n for s in frontier for n in nb.get(s, ())} - seen
        seen |= frontier
    return seen


def _regroup(seeds: list[int]):
    """Recompute issue groups for the connected components containing ``seeds``.

    Groups = connected components of non-rejected relationships. Existing group ids are reused so links stay
    stable; a component split by a rejection gets a new group; singletons leave their group.
    """
    claimed: set[int] = set()
    done: set[int] = set()
    touched_groups: set[int] = set()
    for seed in seeds:
        if seed in done:
            continue
        comp = _component(seed)
        done |= comp
        members = db.session.query(SupportRequest).filter(SupportRequest.id.in_(comp)).all()
        touched_groups |= {m.issue_group_id for m in members if m.issue_group_id}
        if len(members) < 2:
            for m in members:
                m.issue_group_id = None
            continue
        existing = sorted({m.issue_group_id for m in members if m.issue_group_id} - claimed)
        if existing:
            gid = existing[0]
        else:
            first = min(members, key=lambda m: (m.created_at, m.id))
            cat = Counter(m.category for m in members).most_common(1)[0][0]
            g = IssueGroup(title=f"{cat}: {first.subject}"[:255])
            db.session.add(g)
            db.session.flush()
            gid = g.id
        claimed.add(gid)
        for m in members:
            m.issue_group_id = gid
    db.session.flush()
    for gid in touched_groups - claimed:  # groups left with no members after a split/rejection
        if not db.session.query(SupportRequest.id).filter_by(issue_group_id=gid).first():
            db.session.query(IssueGroup).filter_by(id=gid).delete()


# --------------------------------------------------------------------------- reading
def _brief(t: SupportRequest) -> dict:
    return {"id": t.id, "subject": t.subject, "description": t.description[:300],
            "customer_id": t.customer_id, "customer_name": t.customer.name if t.customer else None,
            "status": t.status, "priority": t.priority, "category": t.category, "created_at": iso(t.created_at),
            "merged_into_id": t.merged_into_id}


def explain(rel: TicketRelationship) -> str:
    who = "the same customer" if rel.same_customer else "different customers"
    if rel.relation_type == "duplicate":
        return f"Very similar wording ({rel.similarity:.2f}) from {who}: likely the same complaint submitted twice."
    return f"Similar complaint ({rel.similarity:.2f}) from {who}: probably the same underlying issue."


def _rel_out(rel: TicketRelationship, other: SupportRequest) -> dict:
    d = rel.to_dict()
    d["other"] = _brief(other)
    d["explanation"] = explain(rel)
    return d


def similar_for(req: SupportRequest, user) -> dict:
    rels = (db.session.query(TicketRelationship)
            .filter(or_(TicketRelationship.request_a_id == req.id, TicketRelationship.request_b_id == req.id))
            .order_by(TicketRelationship.similarity.desc()).all())
    others = {t.id: t for t in scope(db.session.query(SupportRequest), user)
              .filter(SupportRequest.id.in_([r.other(req.id) for r in rels] or [0])).all()}
    items = [_rel_out(r, others[r.other(req.id)]) for r in rels if r.other(req.id) in others]
    group = db.session.get(IssueGroup, req.issue_group_id) if req.issue_group_id else None
    return {"embedding_status": req.embedding_status, "items": items,
            "hidden_matches": len(rels) - len(items),  # matches on tickets the user may not view
            "issue_group": group.to_dict() if group else None}


def list_relationships(user, kind=None, status="pending", page=1, per_page=20) -> dict:
    A, B = aliased(SupportRequest), aliased(SupportRequest)
    q = (db.session.query(TicketRelationship, A, B)
         .join(A, A.id == TicketRelationship.request_a_id).join(B, B.id == TicketRelationship.request_b_id))
    if not is_privileged(user):  # both tickets must be visible to an agent
        for T in (A, B):
            q = q.filter(or_(T.assigned_employee_id == user.id, T.assigned_employee_id.is_(None)))
    if kind:
        q = q.filter(TicketRelationship.relation_type == kind)
    if status:
        q = q.filter(TicketRelationship.status == status)
    total = q.count()
    rows = (q.order_by(TicketRelationship.similarity.desc(), TicketRelationship.id.desc())
            .limit(per_page).offset((page - 1) * per_page).all())
    items = []
    for rel, a, b in rows:
        d = rel.to_dict()
        d["a"], d["b"], d["explanation"] = _brief(a), _brief(b), explain(rel)
        items.append(d)
    return {"items": items, "total": total, "page": page, "per_page": per_page, "pages": max(1, -(-total // per_page))}


def list_groups(user, limit=20, open_only=True) -> list[dict]:
    openc = func.sum(func.if_(SupportRequest.status.in_(OPEN_STATUSES), 1, 0))
    q = (scope(db.session.query(IssueGroup, func.count(SupportRequest.id), openc,
                                func.count(func.distinct(SupportRequest.customer_id)),
                                func.max(SupportRequest.created_at))
               .join(SupportRequest, SupportRequest.issue_group_id == IssueGroup.id), user)
         .group_by(IssueGroup.id))
    if open_only:
        q = q.having(openc > 0)
    rows = q.order_by(openc.desc(), func.max(SupportRequest.created_at).desc()).limit(limit).all()
    return [{**g.to_dict(), "ticket_count": n, "open_count": int(o or 0), "customer_count": c,
             "latest_at": iso(latest)} for g, n, o, c, latest in rows]


def group_detail(user, gid: int) -> dict:
    g = db.session.get(IssueGroup, gid)
    if not g:
        raise AppError("Issue group not found", 404, "not_found")
    members = (scope(db.session.query(SupportRequest), user).filter(SupportRequest.issue_group_id == gid)
               .order_by(SupportRequest.created_at.desc()).limit(200).all())
    if not members:
        raise AppError("Issue group not found", 404, "not_found")
    return {**g.to_dict(), "members": [m.to_dict() for m in members]}


def emerging_issues(user, days=7, limit=5) -> list[dict]:
    now = utcnow()
    recent = func.sum(func.if_(SupportRequest.created_at >= now - timedelta(days=days), 1, 0))
    last24 = func.sum(func.if_(SupportRequest.created_at >= now - timedelta(hours=24), 1, 0))
    openc = func.sum(func.if_(SupportRequest.status.in_(OPEN_STATUSES), 1, 0))
    rows = (scope(db.session.query(IssueGroup, recent, last24, openc, func.count(SupportRequest.id),
                                   func.count(func.distinct(SupportRequest.customer_id)))
                  .join(SupportRequest, SupportRequest.issue_group_id == IssueGroup.id), user)
            .group_by(IssueGroup.id).having(recent >= 2)
            .order_by(last24.desc(), recent.desc()).limit(limit).all())
    return [{**g.to_dict(), "recent_count": int(r or 0), "last_24h": int(d or 0), "open_count": int(o or 0),
             "ticket_count": n, "customer_count": c, "window_days": days} for g, r, d, o, n, c in rows]


# --------------------------------------------------------------------------- summaries
STOP = set("""a an the and or but if to of in on for with at by from is are was were be been it this that my our your
i we you they me us them have has had not no can cannot can't please would could should will just also still
again since there their they're its i'm im do does did as so than then too very any all""".split())


def extractive_summary(members: list[SupportRequest]) -> str:
    words = Counter(w for m in members for w in re.findall(r"[a-z]{4,}", f"{m.subject} {m.description}".lower())
                    if w not in STOP)
    top = ", ".join(w for w, _ in words.most_common(6))
    cats = Counter(m.category for m in members).most_common(1)[0][0]
    open_n = sum(m.status in OPEN_STATUSES for m in members)
    first = min(m.created_at for m in members)
    rep = max(members, key=lambda m: len(m.description))
    return (f"{len(members)} complaints ({open_n} open) from {len({m.customer_id for m in members})} customers "
            f"since {first:%Y-%m-%d}, mostly {cats}. Frequent terms: {top}. "
            f"Example (#{rep.id}): \"{rep.description[:220]}\"")


def summarise_group(gid: int, user) -> dict:
    from ..ai.providers import get_provider as get_llm

    g = db.session.get(IssueGroup, gid)
    if not g:
        raise AppError("Issue group not found", 404, "not_found")
    members = (db.session.query(SupportRequest).filter_by(issue_group_id=gid)
               .order_by(SupportRequest.created_at.desc()).limit(15).all())
    if not members:
        raise AppError("Issue group has no tickets", 404, "not_found")
    source, error = "llm", None
    try:  # only complaint text is sent: no names, emails or phone numbers
        text = get_llm().summarise_issue([f"{m.subject}. {m.description}"[:600] for m in members])
        text = (text or "").strip()[:1200]
        if not text:
            raise AIProviderError("empty summary")
    except AIProviderError as e:
        text, source, error = extractive_summary(members), "extractive", str(e)[:200]
    g.summary, g.summary_source, g.summary_updated_at = text, source, utcnow()
    audit("issue_group.summarise", "issue_group", gid, {"source": source}, employee_id=user.id)
    db.session.commit()
    return {**g.to_dict(), "ai_error": error}


# --------------------------------------------------------------------------- review actions
def _get_rel_for_user(rid: int, user) -> tuple[TicketRelationship, SupportRequest, SupportRequest]:
    rel = db.session.get(TicketRelationship, rid)
    if not rel:
        raise AppError("Relationship not found", 404, "not_found")
    a = get_visible_or_404(rel.request_a_id, user)  # 404 also hides tickets outside the user's scope
    b = get_visible_or_404(rel.request_b_id, user)
    return rel, a, b


def _history_pair(rel, a, b, user, event, comment):
    for t, other in ((a, b), (b, a)):
        t.updated_at = utcnow()
        db.session.add(RequestHistory(request_id=t.id, updated_by=user.id, event_type=event,
                                      comment=f"{comment} (ticket #{other.id}, similarity {rel.similarity:.2f})"))


def review(rid: int, user, decision: str, note: str | None = None, relation_type: str | None = None) -> dict:
    rel, a, b = _get_rel_for_user(rid, user)
    if not (can_modify(user, a) or can_modify(user, b) or (a.assigned_employee_id is None and b.assigned_employee_id is None)):
        raise AppError("Only an assignee of one of these tickets or a manager can review this match", 403, "forbidden")
    if rel.status != "pending" and not is_privileged(user):
        raise AppError("This match has already been reviewed", 409, "conflict")
    prev = rel.status
    if relation_type:
        rel.relation_type = relation_type  # reviewer may reclassify duplicate <-> related
    rel.status = "confirmed" if decision == "confirm" else "rejected"
    rel.reviewed_by, rel.reviewed_at, rel.review_note = user.id, utcnow(), note
    word = "Confirmed" if decision == "confirm" else "Rejected"
    _history_pair(rel, a, b, user, f"relationship_{rel.status}",
                  f"{word} {rel.relation_type} match" + (f": {note}" if note else ""))
    audit(f"relationship.{rel.status}", "ticket_relationship", rel.id,
          {"a": a.id, "b": b.id, "type": rel.relation_type, "similarity": round(rel.similarity, 4), "previous": prev,
           "note": note})
    _regroup([a.id, b.id])
    db.session.commit()
    return rel.to_dict()


def merge(rid: int, user, keep_id: int | None = None, note: str | None = None) -> dict:
    if not is_privileged(user):
        raise AppError("Only managers and admins can merge tickets", 403, "forbidden")
    rel, a, b = _get_rel_for_user(rid, user)
    if rel.relation_type != "duplicate" or rel.status != "confirmed":
        raise AppError("Confirm this match as a duplicate before merging", 409, "conflict")
    if a.merged_into_id or b.merged_into_id:
        raise AppError("One of these tickets has already been merged", 409, "conflict")
    if keep_id not in (None, a.id, b.id):
        raise AppError("keep_id must be one of the two tickets", 422, "validation_error")
    primary = (a if keep_id == a.id else b) if keep_id else min((a, b), key=lambda t: (t.created_at, t.id))
    dup = b if primary is a else a
    prev_status = dup.status
    now = utcnow()
    dup.merged_into_id, dup.status, dup.resolved_at = primary.id, "Closed", dup.resolved_at or now
    dup.updated_at = primary.updated_at = now
    db.session.add(RequestHistory(request_id=dup.id, updated_by=user.id, event_type="merged",
                                  previous_status=prev_status, new_status="Closed",
                                  comment=f"Merged into #{primary.id} as a duplicate" + (f": {note}" if note else "")))
    db.session.add(RequestHistory(request_id=primary.id, updated_by=user.id, event_type="merged",
                                  comment=f"Duplicate #{dup.id} merged into this ticket" + (f": {note}" if note else "")))
    sla_risk.refresh(dup, "merge")
    audit("ticket.merge", "support_request", dup.id, {"into": primary.id, "relationship": rel.id, "note": note})
    db.session.commit()
    return {"primary_id": primary.id, "merged_id": dup.id}


# --------------------------------------------------------------------------- maintenance
def backfill(open_only_sources: bool = True, batch: int = 64) -> dict:
    """Embed every ticket that has no current embedding, then run detection for open tickets."""
    provider = embeddings.get_provider()
    todo = (db.session.query(SupportRequest).outerjoin(TicketEmbedding)
            .filter(or_(TicketEmbedding.request_id.is_(None), TicketEmbedding.model_name != provider.name))
            .order_by(SupportRequest.id).all())
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        vecs = provider.encode([embeddings.complaint_text(t.subject, t.description) for t in chunk])
        for t, v in zip(chunk, vecs, strict=True):
            db.session.merge(TicketEmbedding(request_id=t.id, model_name=provider.name, dim=int(v.shape[0]),
                                             vector=embeddings.to_blob(v),
                                             text_hash=embeddings.text_hash(embeddings.complaint_text(t.subject, t.description))))
            t.embedding_status = "done"
        db.session.commit()
    embeddings.index.reset()
    embeddings.index.ensure_loaded(provider.name)
    sources = db.session.query(SupportRequest)
    if open_only_sources:
        sources = sources.filter(SupportRequest.status.in_(OPEN_STATUSES))
    links = 0
    for t in sources.order_by(SupportRequest.id).all():
        row = db.session.get(TicketEmbedding, t.id)
        links += detect(t, embeddings.from_blob(row.vector))
    return {"embedded": len(todo), "links": links,
            "relationships": db.session.query(TicketRelationship).count(),
            "groups": db.session.query(IssueGroup).count()}


def relationship_stats() -> dict:
    rows = (db.session.query(TicketRelationship.relation_type, TicketRelationship.status, func.count())
            .group_by(TicketRelationship.relation_type, TicketRelationship.status).all())
    return {f"{t}:{s}": n for t, s, n in rows}

