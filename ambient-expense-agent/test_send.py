import asyncio
import json
from google.adk.events.event import Event
from expense_agent.agent import app

async def trigger_test():
    payload = {
        "amount": 150.0, 
        "submitter": "alice@company.com", 
        "category": "software", 
        "description": "IDE License", 
        "date": "2026-06-06"
    }
    
    # Start a new session in ADK
    session = await app.start_session()
    print(f"Started Session ID: {session.session_id}")
    
    # Send the input payload
    print("Sending payload...")
    async for output in app.run(session_id=session.session_id, input=Event(output=payload)):
        # If the output is a RequestInput, it means the graph paused for a human.
        if type(output).__name__ == "RequestInput":
            print(f"Agent paused for Human-in-the-Loop! Interrupt ID: {output.interrupt_id}")
            print(f"Message from agent:\n{output.message}")
            break

if __name__ == "__main__":
    asyncio.run(trigger_test())
