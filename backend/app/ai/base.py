from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field


class AIProviderError(Exception):
    """Raised when the AI provider is unavailable, misconfigured, or returns unusable output."""


Level = Literal["Low", "Medium", "High"]


class AIAnalysisResult(BaseModel):
    category: Literal["Technical Issue", "Payment and Billing", "Account Access", "Security",
                      "Service Outage", "Delivery", "General Complaint", "Other"]
    recommended_priority: Literal["Critical", "High", "Medium", "Low"]
    severity: Level
    business_impact: Level
    time_sensitivity: Level
    reasoning: str = Field(min_length=1, max_length=1500)
    suggested_action: str = Field(min_length=1, max_length=1000)


@dataclass
class ChatResult:
    answer: str
    tool_calls: list[dict] = field(default_factory=list)


class AIProvider(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
    def analyse_ticket(self, subject: str, description: str) -> dict:
        """Return a raw dict matching AIAnalysisResult. Raise AIProviderError on failure."""

    def summarise_issue(self, complaints: list[str]) -> str:
        """Plain-language summary of a group of related complaints. Optional for providers."""
        raise AIProviderError(f"{self.name} does not support issue summaries")

    @abstractmethod
    def chat(self, history: list[dict], message: str, tool_specs: list[dict],
             execute_tool: Callable[[str, dict], dict], system_prompt: str) -> ChatResult:
        """Run a tool-calling conversation. `execute_tool` enforces allowlist/permissions."""
