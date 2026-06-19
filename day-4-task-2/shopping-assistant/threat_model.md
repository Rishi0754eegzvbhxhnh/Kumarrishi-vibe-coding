# STRIDE Threat Modeling Assessment: Shopping Assistant Agent

This document presents a systematic STRIDE threat modeling assessment on the codebase and architecture of the `shopping-assistant` agent.

---

## 1. System Boundaries & Architecture Mapping

### Data Flow Diagram (DFD) Summary
*   **User/Client (External Entity)**: Interacts with the system by posting chat messages or feedback via the REST API or CLI.
*   **FastAPI Application Server (Process)**: Hosts the agent runner, exposes REST endpoints (`/run_sse`, `/feedback`), and orchestrates execution.
*   **LlmAgent / Gemini Model (Process/External Service)**: Analyzes user prompts, generates responses, and triggers tool execution.
*   **redeem_discount (Process/Tool)**: Processes discount code redemptions.
*   **In-Memory State Store (Data Store)**: Holds global structures for discount codes (`DISCOUNT_CODES`) and redemptions (`REDEMPTIONS`).

---

## 2. STRIDE Evaluation

| Pillar | Threat Description | Severity | Mitigation Status / Remediation Plan |
| :--- | :--- | :--- | :--- |
| **Spoofing** | **Unverified User Identity**: The `redeem_discount` tool accepts `user_id` as a plain string parameter. An attacker can spoof another user's identity to redeem codes on their behalf. | **High** | **Remediation**: Implement session-based authentication (JWT/OAuth2) and resolve the caller identity securely via `tool_context` instead of relying on self-reported parameter input. |
| **Tampering** | **State and Input Manipulation**: The coupon state is stored in-memory (`DISCOUNT_CODES`, `REDEMPTIONS`). While isolated to process memory, there is no database locking or concurrency safety. | **Medium** | **Remediation**: Use database-level transaction locks or atomic state operations when transitioning to persistent database session services. |
| **Repudiation** | **Lack of Secure Audit Trail**: Transactions are logged to stdout/stderr using standard Python `logging`. If the process restarts, memory is wiped, and logs may be lost. No cryptographically signed audit logs are kept. | **Medium** | **Remediation**: Persist redemption history to an external database with write-only audit logs. Ensure logs are forwarded to a secure centralized storage (such as Cloud Logging). |
| **Information Disclosure** | **Secrets Leakage & Detailed Errors**: The mock API key `api_key="AIzaSyD-mock-key-value-12345"` is hardcoded in `agent.py`. Raw validation/exceptions could expose internal stack traces. | **High** | **Remediation**: Remove hardcoded API keys. Use Semgrep scans and pre-commit hooks to block keys from being committed. Implement generic error handling in FastAPI to mask traceback details. |
| **Denial of Service** | **Resource Quota Exhaustion**: There are no rate-limiting rules on `/run_sse` or `/feedback`. Attackers can flood the endpoint, exhausting the LLM quota or driving up costs. | **High** | **Remediation**: Implement rate-limiting middleware (such as `slowapi`) on all FastAPI routes to restrict requests per IP or authenticated user. |
| **Elevation of Privilege** | **Unauthorized Tool Invocation**: FastAPI routes are exposed publicly without authentication or authorization checks, allowing anyone to trigger model interactions and tool calls. | **High** | **Remediation**: Add authentication guards to `/run_sse` and `/feedback` endpoints (e.g., API key verification or Bearer token authorization). |

---

## 3. Recommended Remediation Roadmap

1.  **Remove Hardcoded Secrets**: Move the simulated API key out of code files and inject it via environment variables or GCP Secret Manager.
2.  **Add Endpoint Authentication**: Secure the FastAPI server using token-based authentication to restrict access to authenticated clients.
3.  **Implement Identity Verification**: Ensure the `user_id` passed to the `redeem_discount` tool is extracted and verified via secure session attributes rather than being a plain, modifiable parameter.
4.  **Introduce Rate Limiting**: Limit the number of invocations on the `/run_sse` endpoint to prevent API spam and denial of service.
