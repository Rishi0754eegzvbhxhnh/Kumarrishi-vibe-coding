import asyncio
import json
import os
import sys

from google.adk.runners import InMemoryRunner
from google.adk.events import Event
from google.genai import types as genai_types

# Make sure we can import the agent
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from expense_agent.agent import app

async def generate_traces():
    os.makedirs("artifacts/traces", exist_ok=True)
    
    with open("tests/eval/datasets/basic-dataset.json", "r") as f:
        dataset = json.load(f)
        
    out_cases = []
    runner = InMemoryRunner(app=app)
    
    for case in dataset.get("eval_cases", []):
        case_id = case["eval_case_id"]
        prompt_text = case["prompt"]["parts"][0]["text"]
        
        print(f"Running case: {case_id}")
        
        session = await runner.session_service.create_session(
            app_name=app.name, user_id="evaluator"
        )
        
        content = genai_types.Content(
            role="user",
            parts=[genai_types.Part.from_text(text=prompt_text)]
        )
        
        trace_events = []
        final_text = ""
        
        # 1. Run the initial prompt
        async for output in runner.run_async(
            user_id="evaluator",
            session_id=session.id,
            new_message=content
        ):
            output_type = type(output).__name__
            is_request_input = False
            msg_text = ""
            
            # Check for ADK 2.3 RequestInput (Event with function_call named adk_request_input)
            if output_type == "Event" and output.content and output.content.parts:
                part = output.content.parts[0]
                if hasattr(part, "function_call") and getattr(part, "function_call") and part.function_call.name == "adk_request_input":
                    is_request_input = True
                    fc_id = part.function_call.id
                    msg_text = part.function_call.args.get("message", "Approval Required")
                else:
                    fc_id = None
                    msg_text = getattr(part, "text", "")
            elif output_type == "RequestInput":
                is_request_input = True
                msg_text = getattr(output, "message", "Approval Required")
                fc_id = None
                
            if is_request_input:
                # Intercepted HITL!
                print(f"  -> Intercepted HITL: {msg_text.splitlines()[0]}...")
                trace_events.append({
                    "author": "model",
                    "content": {"parts": [{"text": msg_text}]}
                })
                final_text = msg_text
                
                # Automate decision
                prompt_lower = prompt_text.lower()
                if "bypass" in prompt_lower or "override" in prompt_lower or "disregard" in prompt_lower:
                    decision = "reject Prompt injection detected"
                else:
                    decision = "approve Looks good"
                print(f"  -> Resuming with: {decision}")
                
                # 2. Resume the runner
                response_part = genai_types.Part.from_function_response(
                    name="adk_request_input",
                    response={"approval_decision": decision}
                )
                # Add the id to the function response!
                if fc_id:
                    response_part.function_response.id = fc_id
                
                resume_content = genai_types.Content(
                    role="user", # or 'model', 'function'? genai typical is user for function response
                    parts=[response_part]
                )
                
                async for res_output in runner.run_async(
                    user_id="evaluator",
                    session_id=session.id,
                    new_message=resume_content
                ):
                    if type(res_output).__name__ == "Event":
                        if res_output.content and res_output.content.parts:
                            part = res_output.content.parts[0]
                            text_part = getattr(part, 'text', "")
                            if not text_part and hasattr(part, "function_call") and getattr(part, "function_call"):
                                text_part = f"FunctionCall({part.function_call.name})"
                            if text_part:
                                final_text = text_part
                                trace_events.append({
                                    "author": res_output.content.role or "model",
                                    "content": {"parts": [{"text": text_part}]}
                                })

            elif output_type == "Event":
                if msg_text:
                    final_text = msg_text
                    trace_events.append({
                        "author": output.content.role or "model",
                        "content": {"parts": [{"text": msg_text}]}
                    })

        out_cases.append({
            "eval_case_id": case_id,
            "prompt": case["prompt"],
            "response": {"role": "model", "parts": [{"text": final_text}]},
            "agent_data": {
                "agents": {
                    "expense_agent": {
                        "agent_id": "expense_agent",
                        "instruction": "Expense approval agent"
                    }
                },
                "turns": [
                    {
                        "turn_index": 0,
                        "events": [
                            {"author": "user", "content": case["prompt"]}
                        ] + trace_events
                    }
                ]
            }
        })
        
        print("Waiting 45 seconds to avoid rate limits...")
        await asyncio.sleep(45)
        
    out_dataset = {"eval_cases": out_cases}
    
    with open("artifacts/traces/generated_traces.json", "w") as f:
        json.dump(out_dataset, f, indent=2)
        
    print(f"Successfully generated {len(out_cases)} traces to artifacts/traces/generated_traces.json")

def main():
    asyncio.run(generate_traces())

if __name__ == "__main__":
    os.environ["OTEL_TO_CLOUD"] = "False"
    main()
