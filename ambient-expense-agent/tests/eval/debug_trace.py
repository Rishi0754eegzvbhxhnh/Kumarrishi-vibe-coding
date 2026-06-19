import asyncio
import os
import sys

from google.adk.runners import InMemoryRunner
from google.genai import types as genai_types

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
from expense_agent.agent import app

async def test_trace():
    runner = InMemoryRunner(app=app)
    session = await runner.session_service.create_session(app_name=app.name, user_id="tester")
    
    prompt = '{"amount": 500.0, "submitter": "alice@company.com", "category": "travel", "description": "Flight ticket to NYC for conference", "date": "2026-06-15"}'
    content = genai_types.Content(role="user", parts=[genai_types.Part.from_text(text=prompt)])
    
    print("Sending prompt...")
    async for output in runner.run_async(user_id="tester", session_id=session.id, new_message=content):
        print(f"OUTPUT TYPE: {type(output).__name__}")
        print(f"OUTPUT DATA: {output}")

if __name__ == "__main__":
    os.environ["OTEL_TO_CLOUD"] = "False"
    asyncio.run(test_trace())
