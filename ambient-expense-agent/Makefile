.PHONY: install playground serve generate-traces grade

install:
	uv sync

playground:
	uv run adk web . --host 127.0.0.1 --port 8081 --reload_agents

serve:
	uv run uvicorn main:app --host 0.0.0.0 --port 8082

generate-traces:
	uv run python tests/eval/generate_traces.py

grade:
	uv run python tests/eval/grade_traces.py
