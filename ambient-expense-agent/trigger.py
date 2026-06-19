import subprocess
import json

payload = {
    "amount": 150.0, 
    "submitter": "alice@company.com", 
    "category": "software", 
    "description": "IDE License", 
    "date": "2026-06-06"
}

print("Running agents-cli with payload...")
subprocess.run(["uv", "run", "agents-cli", "run", json.dumps(payload)])
