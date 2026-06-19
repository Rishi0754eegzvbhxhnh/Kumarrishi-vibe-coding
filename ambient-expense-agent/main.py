import json
import logging
import uuid
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from google.genai import types as genai_types

import os
# Set up ADK Telemetry first
os.environ["OTEL_TO_CLOUD"] = "False"

from google.adk.runners import InMemoryRunner
from expense_agent.agent import app as adk_app

runner = InMemoryRunner(app=adk_app)

# ── 1. Configure standard Python logging ─────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Ambient Web Service starting up...")
    yield
    logger.info("Ambient Web Service shutting down...")

app = FastAPI(lifespan=lifespan)

# ── 2. Pub/Sub Webhook Endpoint ──────────────────────────────────────────────
@app.post("/")
async def pubsub_push(request: Request):
    """Receives a Pub/Sub push event, parses it, and feeds it to the workflow."""
    body = await request.json()

    # Normalize subscription path down to its short name
    sub_path = body.get("subscription", "unknown-sub")
    short_sub = sub_path.split("/")[-1]

    # Extract or generate a message ID
    msg_id = body.get("message", {}).get("messageId")
    if not msg_id:
        msg_id = str(uuid.uuid4())[:8]

    # Keep session records readable
    session_id = f"{short_sub}-{msg_id}"
    logger.info(f"Received event from '{short_sub}', starting session: {session_id}")

    # Pass the entire JSON payload to the ADK graph; the first node `_parse_event`
    # handles base64 decoding and unboxing the pub/sub envelope.
    content = genai_types.Content(
        role="user",
        parts=[genai_types.Part.from_text(text=json.dumps(body))]
    )

    try:
        # ── 3. Run Graph ────────────────────────────
        session = await runner.session_service.create_session(
            app_name=adk_app.name, user_id="pubsub_trigger"
        )
        
        async for output in runner.run_async(
            user_id="pubsub_trigger",
            session_id=session.id,
            new_message=content
        ):
            # If the graph outputs a RequestInput, it means it hit the human-in-the-loop pause.
            if type(output).__name__ == "RequestInput":
                logger.info(f"[{session_id}] Workflow paused for human approval.")
                break
            
        logger.info(f"[{session_id}] Execution block completed.")

    except Exception as e:
        logger.error(f"[{session_id}] Failed to process event: {e}", exc_info=True)
        # Even on error, it's sometimes best to ack to Pub/Sub to prevent infinite retries
        # if the failure is deterministic (like validation). For this demo, we'll raise.
        raise

    # Return 200 OK immediately so Pub/Sub does not retry
    return {"status": "ok", "session_id": session_id}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8082)
