from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Priority = Literal["Critical", "High", "Medium", "Low"]
Status = Literal["New", "Assigned", "In Progress", "Waiting for Customer", "Resolved", "Closed"]
Category = Literal["Technical Issue", "Payment and Billing", "Account Access", "Security",
                   "Service Outage", "Delivery", "General Complaint", "Other"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NewCustomer(_Strict):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=190, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str | None = Field(default=None, max_length=40)


class CreateRequestIn(_Strict):
    customer_id: int | None = None
    new_customer: NewCustomer | None = None
    subject: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=10, max_length=8000)
    category: Category | None = None
    priority: Priority | None = None  # manual priority; skips the AI recommendation as the initial value
    override_reason: str | None = Field(default=None, max_length=1000)

    @field_validator("new_customer")
    @classmethod
    def _one_customer(cls, v, info):
        if v is not None and info.data.get("customer_id") is not None:
            raise ValueError("provide customer_id or new_customer, not both")
        return v


class UpdateRequestIn(_Strict):
    subject: str | None = Field(default=None, min_length=3, max_length=255)
    description: str | None = Field(default=None, min_length=10, max_length=8000)
    category: Category | None = None


class StatusIn(_Strict):
    status: Status
    comment: str | None = Field(default=None, max_length=2000)


class PriorityIn(_Strict):
    priority: Priority
    reason: str | None = Field(default=None, max_length=1000)


class AssignIn(_Strict):
    employee_id: int | None = None


class CommentIn(_Strict):
    comment: str = Field(min_length=1, max_length=2000)


class AnalyseIn(_Strict):
    subject: str = Field(default="", max_length=255)
    description: str = Field(min_length=5, max_length=8000)


class EscalateIn(_Strict):
    reason: str | None = Field(default=None, max_length=1000)
