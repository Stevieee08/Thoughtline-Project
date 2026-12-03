from typing import Literal

from flask import Blueprint, g, jsonify, request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

from ..errors import AppError
from ..extensions import db
from ..models import Department, Employee
from ..services.audit_service import audit
from ..utils.rbac import login_required, require_roles

bp = Blueprint("employees", __name__)
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class EmployeeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=190, pattern=EMAIL)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["agent", "manager", "admin"] = "agent"
    department_id: int | None = None


class EmployeeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=190, pattern=EMAIL)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: Literal["agent", "manager", "admin"] | None = None
    department_id: int | None = None
    is_active: bool | None = None


@bp.get("/employees")
@login_required
def list_employees():
    q = db.session.query(Employee).order_by(Employee.name)
    if g.user.role != "admin":
        q = q.filter(Employee.is_active.is_(True))
    items = []
    for e in q.all():
        d = e.to_dict()
        if g.user.role != "admin":
            d.pop("email")  # minimal directory for non-admins
        items.append(d)
    return jsonify({"items": items})


def _check_dept(dept_id):
    if dept_id is not None and not db.session.get(Department, dept_id):
        raise AppError("Department not found", 404, "not_found")


@bp.post("/employees")
@require_roles("admin")
def create_employee():
    data = EmployeeCreate.model_validate(request.get_json(silent=True) or {})
    _check_dept(data.department_id)
    e = Employee(name=data.name, email=data.email.lower(), role=data.role, department_id=data.department_id)
    e.set_password(data.password)
    db.session.add(e)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise AppError("An employee with this email already exists", 409, "conflict")
    audit("employee.create", "employee", e.id, {"role": e.role})
    db.session.commit()
    return jsonify(e.to_dict()), 201


@bp.put("/employees/<int:eid>")
@require_roles("admin")
def update_employee(eid):
    e = db.session.get(Employee, eid)
    if not e:
        raise AppError("Employee not found", 404, "not_found")
    data = EmployeeUpdate.model_validate(request.get_json(silent=True) or {})
    if e.id == g.user.id and (data.is_active is False or (data.role and data.role != "admin")):
        raise AppError("You cannot deactivate or demote your own account", 422, "validation_error")
    fields = data.model_dump(exclude_unset=True)
    if "department_id" in fields:
        _check_dept(fields["department_id"])
    changed = []
    for k, v in fields.items():
        if k == "password":
            if v:
                e.set_password(v)
                changed.append("password")
        elif k == "email" and v:
            e.email = v.lower()
            changed.append(k)
        elif v is not None or k == "department_id":
            setattr(e, k, v)
            changed.append(k)
    audit("employee.update", "employee", e.id, {"fields": changed})
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise AppError("An employee with this email already exists", 409, "conflict")
    return jsonify(e.to_dict())


@bp.get("/departments")
@login_required
def departments():
    return jsonify({"items": [d.to_dict() for d in db.session.query(Department).order_by(Department.name)]})
