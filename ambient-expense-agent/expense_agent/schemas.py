# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Pydantic schemas that flow between graph nodes.

Using typed models (instead of raw dicts) means:
  - FunctionNode auto-converts dict inputs to the expected model.
  - LlmAgent output_schema produces a validated dict downstream nodes can trust.
  - JoinNode keyed outputs remain legible.
"""

from typing import Literal

from pydantic import BaseModel, Field


class ExpenseReport(BaseModel):
    """Parsed, validated representation of a single expense submission."""

    amount: float = Field(..., description="Expense amount in USD.")
    submitter: str = Field(..., description="Name or email of the person who submitted.")
    category: str = Field(..., description="Expense category, e.g. 'travel', 'software'.")
    description: str = Field(..., description="Free-text description of the expense.")
    date: str = Field(..., description="Submission date in ISO-8601 format (YYYY-MM-DD).")


class RiskAssessment(BaseModel):
    """Structured output produced by the LLM risk-review node."""

    risk_level: Literal["low", "medium", "high"] = Field(
        ..., description="Overall risk level assigned by the reviewer."
    )
    reason: str = Field(
        ..., description="One-sentence explanation of why this risk level was assigned."
    )
    flags: list[str] = Field(
        default_factory=list,
        description="Specific red flags identified, e.g. 'duplicate submission', 'unusual category'.",
    )


class ApprovalDecision(BaseModel):
    """Final outcome recorded at the end of the workflow."""

    status: Literal["approved", "rejected"] = Field(
        ..., description="Whether the expense was approved or rejected."
    )
    method: Literal["auto", "human"] = Field(
        ..., description="'auto' for sub-threshold expenses; 'human' for manually reviewed ones."
    )
    reason: str = Field(
        ..., description="Human-readable explanation of the decision."
    )
    expense: ExpenseReport = Field(..., description="The original expense that was evaluated.")


class SecurityFlags(BaseModel):
    """Output of the security checkpoint — travels in session state."""

    injection_detected: bool = Field(
        ..., description="True if prompt-injection patterns were found in the description."
    )
    redacted_categories: list[str] = Field(
        default_factory=list,
        description="PII types that were scrubbed, e.g. 'SSN', 'credit_card'.",
    )
