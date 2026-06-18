import asyncio
from app.agent import app
from google.adk.runners import InMemoryRunner
from google.genai import types

async def main():
    runner = InMemoryRunner(app=app)
    session = await runner.session_service.create_session(
        app_name="customer_support_agent", user_id="test_user"
    )
    print("Sending message...")
    async for event in runner.run_async(
        user_id="test_user",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part.from_text(text="hi")]),
    ):
        print("EVENT:", type(event), event)

asyncio.run(main())
