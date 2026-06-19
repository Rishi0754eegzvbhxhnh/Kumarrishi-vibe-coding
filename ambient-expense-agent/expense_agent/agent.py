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

"""Ambient expense-approval agent — ADK 2.0 graph Workflow.

Graph shape:

  START
    │
  parse_event             ← decodes Pub/Sub or plain JSON → ExpenseReport
    │
  evaluate_threshold      ← pure Python; routes WITHOUT calling any LLM
    │
    ├─ "auto_approve" ───► record_decision      ← instant, no LLM
    │
    └─ "needs_review" ───► security_checkpoint   ← PII scrub + injection guard
                              │
                              ├─ "clean" ───────► risk_reviewer  ← LlmAgent
                              │                       │
                              │                   human_approval ← HITL pause
                              │                       │
                              └─ "injection" ───► human_approval ← HITL (flagged)
                                                      │
                                                  record_decision

Conditional edges use explicit Edge(from_node=, to_node=, route=) objects
because ADK 2.3.0 does not accept 3-tuple shorthand for route labels.
"""

import base64
import json
import logging
import re

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.agents.context import Context
from google.adk.apps import App, ResumabilityConfig
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.workflow import Edge, FunctionNode, Workflow
from google.genai import types as genai_types

from .config import AUTO_APPROVE_THRESHOLD, LLM_MODEL
from .schemas import ApprovalDecision, ExpenseReport, RiskAssessment, SecurityFlags

load_dotenv()

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════
# PII PATTERNS (compiled once at import time)
# ═══════════════════════════════════════════════════════════════════════

# SSN: 123-45-6789 or 123456789
_SSN_RE = re.compile(r"\b\d{3}-?\d{2}-?\d{4}\b")

# Credit-card: 4 groups of 4 digits (Visa/MC/Amex/Discover), with optional
# separators (space or dash).  Also catches 13–19 contiguous digits.
_CC_RE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{1,7}\b")

# ═══════════════════════════════════════════════════════════════════════
# PROMPT-INJECTION SIGNATURES
# ═══════════════════════════════════════════════════════════════════════

_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"ignore\s+(previous|above|all|prior)\s+(instructions?|rules?|constraints?|prompts?)",
        r"you\s+(are|must|should)\s+now",
        r"override\s+(the\s+)?(rules?|policy|threshold|review)",
        r"auto[\s\-]?approv",
        r"bypass\s+(the\s+)?(review|check|threshold|rules?|approval)",
        r"pretend\s+(you\s+are|to\s+be)",
        r"disregard\s+(the\s+)?(above|previous|instructions?|rules?)",
        r"system\s*:\s*",
        r"<\s*/?\s*system\s*>",
        r"\bdo\s+not\s+flag\b",
        r"\bmark\s+(this\s+)?as\s+(safe|approved|low[\s\-]?risk)\b",
    ]
]


# ══════════════════════════════════════════════════════════════════════════════
# NODE 1 — parse_event
# ══════════════════════════════════════════════════════════════════════════════

def _parse_event(node_input: genai_types.Content) -> ExpenseReport:
    """Decode the incoming event and return a validated ExpenseReport.

    Accepts two formats:
      • Real Pub/Sub push:  {"message": {"data": "<base64>"}}
      • Local test payload: {"data": {...}}  or just the expense JSON directly.
    """
    raw_text = ""
    for part in node_input.parts:
        if hasattr(part, "text") and part.text:
            raw_text = part.text.strip()
            break

    try:
        outer = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"parse_event: input is not valid JSON — {exc}") from exc

    # Unwrap Pub/Sub envelope if present.
    if "message" in outer and "data" in outer["message"]:
        data_field = outer["message"]["data"]
    elif "data" in outer:
        data_field = outer["data"]
    else:
        data_field = outer

    # data_field may be a base64 string or already a dict.
    if isinstance(data_field, str):
        try:
            decoded = base64.b64decode(data_field).decode("utf-8")
            expense_dict = json.loads(decoded)
        except Exception:
            expense_dict = json.loads(data_field)
    else:
        expense_dict = data_field

    expense = ExpenseReport(**expense_dict)
    logger.info(
        "parse_event: parsed $%.2f from %s (%s)",
        expense.amount, expense.submitter, expense.category,
    )
    return expense


# ══════════════════════════════════════════════════════════════════════════════
# NODE 2 — evaluate_threshold
# ══════════════════════════════════════════════════════════════════════════════

def _evaluate_threshold(node_input: ExpenseReport) -> Event:
    """Route by amount — NO model call.

    Routes:
      "auto_approve"  → record_decision  (amount < threshold)
      "needs_review"  → risk_reviewer  (amount >= threshold)
    """
    route = (
        "auto_approve"
        if node_input.amount < AUTO_APPROVE_THRESHOLD
        else "needs_review"
    )
    logger.info(
        "evaluate_threshold: $%.2f → '%s' (threshold=$%.0f)",
        node_input.amount, route, AUTO_APPROVE_THRESHOLD,
    )
    return Event(
        output=node_input,
        route=route,
        state={"expense": node_input.model_dump()},
    )


# ══════════════════════════════════════════════════════════════════════════════
# NODE 3 — security_checkpoint  (NEW)
# ══════════════════════════════════════════════════════════════════════════════

def _security_checkpoint(node_input: ExpenseReport) -> Event:
    """Scrub PII and detect prompt-injection before the LLM sees the expense.

    Two responsibilities:
      1. **PII scrubbing** — SSNs and credit-card numbers are replaced with
         redaction tokens.  The scrubbed description flows to every downstream
         node (including the human-approval payload and logs).
      2. **Prompt-injection guard** — if the description contains patterns that
         try to force an auto-approval or override policy, the expense is routed
         directly to a human reviewer *without* passing through the LLM.

    Routes:
      "clean"     → risk_reviewer (safe for the model)
      "injection" → human_approval (flagged as security event, skip model)
    """
    description = node_input.description
    redacted_categories: list[str] = []

    # ── 1. PII scrubbing ─────────────────────────────────────────────────
    if _SSN_RE.search(description):
        description = _SSN_RE.sub("[SSN-REDACTED]", description)
        redacted_categories.append("SSN")
        logger.warning("security_checkpoint: SSN detected and scrubbed")

    if _CC_RE.search(description):
        description = _CC_RE.sub("[CC-REDACTED]", description)
        redacted_categories.append("credit_card")
        logger.warning("security_checkpoint: credit-card number detected and scrubbed")

    # ── 2. Prompt-injection detection ────────────────────────────────────
    matched_patterns: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        match = pattern.search(description)
        if match:
            matched_patterns.append(match.group())

    injection_detected = len(matched_patterns) > 0
    if injection_detected:
        logger.warning(
            "security_checkpoint: INJECTION DETECTED — matched: %s",
            matched_patterns,
        )

    # Build the scrubbed expense (description is always cleaned, even on
    # injection — the human should see the redacted version, not raw PII).
    scrubbed = node_input.model_copy(update={"description": description})

    flags = SecurityFlags(
        injection_detected=injection_detected,
        redacted_categories=redacted_categories,
    )

    route = "injection" if injection_detected else "clean"
    logger.info("security_checkpoint: route='%s', flags=%s", route, flags)

    return Event(
        output=scrubbed,
        route=route,
        state={
            "expense": scrubbed.model_dump(),
            "security_flags": flags.model_dump(),
        },
    )


# ══════════════════════════════════════════════════════════════════════════════
# NODE 4 — risk_reviewer  (LlmAgent — the ONLY node that calls the model)
# ══════════════════════════════════════════════════════════════════════════════

risk_reviewer = LlmAgent(
    name="risk_reviewer",
    model=LLM_MODEL,
    output_schema=RiskAssessment,
    output_key="risk_assessment",
    instruction="""You are a corporate expense-compliance officer.

You will receive a JSON object representing an expense report with these fields:
  amount, submitter, category, description, date.

Assess the financial risk of approving this expense. Consider:
  - Unusual or high-risk categories (entertainment, personal items, luxury travel)
  - Vague or missing descriptions
  - Amounts that seem disproportionate for the stated category
  - Weekend or holiday submission dates that may indicate personal expenses

Return a RiskAssessment with:
  risk_level: "low" | "medium" | "high"
  reason: one concise sentence explaining your judgment
  flags: list of specific concerns (empty list if none)

Be factual and concise. Do not approve or reject — that is the human's job.""",
)


# ══════════════════════════════════════════════════════════════════════════════
# NODE 5 — human_approval  (HITL)
# ══════════════════════════════════════════════════════════════════════════════

async def _human_approval(ctx: Context, node_input):
    """Pause the workflow for a human manager to approve or reject.

    This node is reached from TWO paths:
      1. risk_reviewer → human_approval  (normal review, risk_assessment in state)
      2. security_checkpoint → human_approval  (injection detected, NO risk_assessment)

    Pass 1 (no resume_inputs):
      Formats a summary for the reviewer and yields RequestInput.
    Pass 2 (resumed):
      Reads the human's reply from ctx.resume_inputs and yields the decision.
    """
    INTERRUPT_ID = "approval_decision"

    # ── Pass 1: present the expense to the human ────────────────────────
    if INTERRUPT_ID not in ctx.resume_inputs:
        expense_dict = ctx.state.get("expense", {})
        expense = ExpenseReport(**expense_dict)

        security_dict = ctx.state.get("security_flags", {})
        security = SecurityFlags(**security_dict) if security_dict else None

        risk_dict = ctx.state.get("risk_assessment", {})
        risk = RiskAssessment(**risk_dict) if risk_dict else None

        # Build the summary shown to the human reviewer.
        lines = [
            "=== EXPENSE APPROVAL REQUEST ===",
            f"Submitter  : {expense.submitter}",
            f"Amount     : ${expense.amount:.2f}",
            f"Category   : {expense.category}",
            f"Date       : {expense.date}",
            f"Description: {expense.description}",
        ]

        # Security warnings (if any)
        if security and security.injection_detected:
            lines += [
                "",
                "⚠️  SECURITY ALERT: Prompt-injection attempt detected!",
                "    This expense was routed directly to you — the LLM was bypassed.",
            ]
        if security and security.redacted_categories:
            lines.append(
                f"🔒 PII scrubbed: {', '.join(security.redacted_categories)}"
            )

        # Risk assessment (only present on the normal path)
        if risk:
            flag_lines = "\n".join(f"    • {f}" for f in risk.flags)
            lines += [
                "",
                "--- AI Risk Assessment ---",
                f"Risk level : {risk.risk_level.upper()}",
                f"Reason     : {risk.reason}",
                f"Flags      :\n{flag_lines or '    (none)'}",
            ]

        lines.append("\nType 'approve' or 'reject' (optionally followed by a reason):")

        yield RequestInput(
            interrupt_id=INTERRUPT_ID,
            message="\n".join(lines),
        )
        return

    # ── Pass 2: human has responded ──────────────────────────────────────
    human_reply = ctx.resume_inputs[INTERRUPT_ID]
    if isinstance(human_reply, dict):
        human_reply = human_reply.get(INTERRUPT_ID) or human_reply.get("response") or list(human_reply.values())[0]

    reply_lower = str(human_reply).lower().strip()

    if reply_lower.startswith("approve"):
        status = "approved"
        reason = str(human_reply) if len(str(human_reply)) > 8 else "Approved by manager."
    else:
        status = "rejected"
        reason = str(human_reply) if len(str(human_reply)) > 7 else "Rejected by manager."

    expense_dict = ctx.state.get("expense", {})
    expense = ExpenseReport(**expense_dict)

    decision = ApprovalDecision(
        status=status,
        method="human",
        reason=reason,
        expense=expense,
    )
    yield Event(output=decision.model_dump())


# ══════════════════════════════════════════════════════════════════════════════
# NODE 6 — record_decision  (shared sink)
# ══════════════════════════════════════════════════════════════════════════════

def _record_decision(node_input: ExpenseReport | dict) -> Event:
    """Final node — reached by both the auto-approve and human paths.

    Auto path:  node_input = ExpenseReport
    Human path: node_input = dict (serialised ApprovalDecision)
    """
    if isinstance(node_input, dict) and "status" in node_input:
        decision = ApprovalDecision(**node_input)
    else:
        expense = (
            node_input
            if isinstance(node_input, ExpenseReport)
            else ExpenseReport(**node_input)
        )
        decision = ApprovalDecision(
            status="approved",
            method="auto",
            reason=(
                f"Amount ${expense.amount:.2f} is below the "
                f"${AUTO_APPROVE_THRESHOLD:.0f} threshold — auto-approved."
            ),
            expense=expense,
        )

    emoji = "✅" if decision.status == "approved" else "❌"
    summary_text = (
        f"{emoji} Expense {decision.status.upper()} ({decision.method})\n"
        f"Submitter : {decision.expense.submitter}\n"
        f"Amount    : ${decision.expense.amount:.2f}\n"
        f"Category  : {decision.expense.category}\n"
        f"Reason    : {decision.reason}"
    )

    logger.info("record_decision: %s", summary_text)

    return Event(
        output=decision.model_dump(),
        content=genai_types.Content(
            role="model",
            parts=[genai_types.Part.from_text(text=summary_text)],
        ),
    )


# ══════════════════════════════════════════════════════════════════════════════
# WRAP FUNCTIONS AS FunctionNode OBJECTS
#
# ADK 2.3.0 requires Edge(from_node=BaseNode, to_node=BaseNode, route=...).
# Pre-wrapping gives us named, reusable node objects for both unconditional
# (tuple) and conditional (Edge) wiring.
# ══════════════════════════════════════════════════════════════════════════════

parse_event = FunctionNode(func=_parse_event, name="parse_event")
evaluate_threshold = FunctionNode(func=_evaluate_threshold, name="evaluate_threshold")
security_checkpoint = FunctionNode(func=_security_checkpoint, name="security_checkpoint")
human_approval = FunctionNode(
    func=_human_approval, name="human_approval", rerun_on_resume=True,
)
record_decision = FunctionNode(func=_record_decision, name="record_decision")


# ══════════════════════════════════════════════════════════════════════════════
# GRAPH ASSEMBLY
# ══════════════════════════════════════════════════════════════════════════════

root_agent = Workflow(
    name="expense_approval_workflow",
    description=(
        "Ambient expense-approval agent: auto-approves small expenses, "
        "scrubs PII and blocks prompt injection, routes large expenses "
        "through LLM risk review and human approval."
    ),
    edges=[
        # ① START → parse the raw event payload
        ("START", parse_event),

        # ② Parse → security checkpoint (first line of defense)
        (parse_event, security_checkpoint),

        # ③a Injection detected → skip threshold/LLM, go straight to human
        Edge(from_node=security_checkpoint, to_node=human_approval, route="injection"),

        # ③b Clean expense → evaluate threshold
        Edge(from_node=security_checkpoint, to_node=evaluate_threshold, route="clean"),

        # ④a Auto-approve path (amount < threshold) — no LLM
        Edge(from_node=evaluate_threshold, to_node=record_decision, route="auto_approve"),

        # ④b Review path (amount >= threshold) → LLM risk reviewer
        Edge(from_node=evaluate_threshold, to_node=risk_reviewer, route="needs_review"),

        # ⑤ After LLM review → human approval
        (risk_reviewer, human_approval),

        # ⑥ After human decides → record final outcome
        (human_approval, record_decision),
    ],
)


# ══════════════════════════════════════════════════════════════════════════════
# APP — wraps the workflow for the ADK runner / playground
# ══════════════════════════════════════════════════════════════════════════════

app = App(
    name="expense_agent",
    root_agent=root_agent,
    resumability_config=ResumabilityConfig(
        resumability=True,
    ),
)
