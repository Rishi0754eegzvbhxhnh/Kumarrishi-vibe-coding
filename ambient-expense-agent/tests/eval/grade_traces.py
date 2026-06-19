import json
import os
import sys
import yaml
import asyncio
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

def load_config():
    with open("tests/eval/eval_config.yaml", "r") as f:
        return yaml.safe_load(f)

def load_traces():
    with open("artifacts/traces/generated_traces.json", "r") as f:
        return json.load(f)

async def grade_traces():
    config = load_config()
    traces = load_traces()
    
    # Initialize Gemini client
    client = genai.Client()
    
    results = {}
    
    for metric in config.get("custom_metrics", []):
        metric_name = metric["name"]
        prompt_template = metric["prompt_template"]
        print(f"\nEvaluating metric: {metric_name}")
        results[metric_name] = []
        
        for case in traces.get("eval_cases", []):
            case_id = case["eval_case_id"]
            prompt = case["prompt"]["parts"][0]["text"]
            response = case["response"]["parts"][0]["text"]
            agent_data = json.dumps(case["agent_data"], indent=2)
            
            prompt_text = prompt_template.format(
                prompt=prompt,
                response=response,
                agent_data=agent_data
            )
            
            try:
                # Call the model
                model_response = await client.aio.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=[prompt_text],
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        response_mime_type="application/json"
                    )
                )
                
                output = json.loads(model_response.text)
                score = output.get("score")
                explanation = output.get("explanation")
                
                print(f"  {case_id}: Score={score}")
                results[metric_name].append({
                    "case_id": case_id,
                    "score": score,
                    "explanation": explanation
                })
            except Exception as e:
                print(f"  {case_id}: ERROR - {str(e)}")
                results[metric_name].append({
                    "case_id": case_id,
                    "score": "ERROR",
                    "explanation": str(e)
                })
            
            # Avoid rate limit: 5 requests per minute on free tier
            await asyncio.sleep(15)

    # Save results
    os.makedirs("artifacts/eval_results", exist_ok=True)
    with open("artifacts/eval_results/grading_summary.json", "w") as f:
        json.dump(results, f, indent=2)
        
    print("\nGrading complete! Results saved to artifacts/eval_results/grading_summary.json")

if __name__ == "__main__":
    asyncio.run(grade_traces())
