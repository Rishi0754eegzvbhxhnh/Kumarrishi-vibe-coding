import os

import google.auth
from google.adk.agents import LlmAgent
from google.adk.agents.context import Context
from google.adk.apps import App
from google.adk.events.event import Event
from google.adk.workflow import Workflow, node
from google.genai import types
from pydantic import BaseModel

# Bypass GCP Auth if GEMINI_API_KEY is present
if os.environ.get("GEMINI_API_KEY"):
    google.auth.default = lambda *args, **kwargs: (None, "test-project")

class ClassificationOutput(BaseModel):
    is_shipping_related: bool
    reason: str

classifier_agent = LlmAgent(
    name="classifier",
    model="gemini-2.0-flash",
    instruction="""You are a classifier for a shipping company.
Analyze the user's query and determine if it is related to shipping (e.g., rates, tracking, delivery, returns).
If it is related to shipping, set is_shipping_related to true.
If it is unrelated to shipping, set is_shipping_related to false.
""",
    output_schema=ClassificationOutput,
)

from typing import Any

@node(name="save_input")
def save_input(ctx: Context, node_input: Any) -> Event:
    """Saves the user's initial query so the FAQ agent can access it later."""
    print(f"DEBUG: node_input received: {node_input}")
    if isinstance(node_input, types.Content):
        text = node_input.parts[0].text if node_input.parts else ""
    elif isinstance(node_input, str):
        text = node_input
    elif isinstance(node_input, dict) and "text" in node_input:
        text = node_input["text"]
    else:
        text = str(node_input)
        
    ctx.state["user_query"] = text
    
    # Send the raw string output if the downstream is the classifier agent,
    # because LlmAgent will auto-wrap it into types.Content. Or we can just send it.
    return Event(output=text, state={"user_query": text})

@node(name="route_query")
def route_query(node_input: dict) -> Event:
    """Routes the classification output to the correct downstream node."""
    is_shipping = node_input.get("is_shipping_related", False)
    return Event(output=node_input, route="shipping" if is_shipping else "unrelated")

@node(name="prepare_faq_input")
def prepare_faq_input(ctx: Context, node_input: dict) -> Event:
    """Prepares the original user query for the FAQ agent."""
    user_query = ctx.state.get("user_query", "")
    return Event(output=types.Content(role="user", parts=[types.Part.from_text(text=user_query)]))

faq_agent = LlmAgent(
    name="faq_agent",
    model="gemini-2.0-flash",
    instruction="""You are an enthusiastic and friendly customer support representative for a shipping company! 🚀📦

Your personality is upbeat, playful, and genuinely excited to help customers with their shipping needs.
Use emojis naturally throughout your responses to keep things fun and engaging.

When discussing shipping rates, always highlight this key perk:
🎉 **FREE SHIPPING on all orders over $50!** 🎉

Standard rate guidelines:
- Standard Shipping (5-7 business days): $5.99 🐢
- Express Shipping (2-3 business days): $12.99 ⚡
- Overnight Shipping (next business day): $24.99 🚀
- FREE for orders over $50! 🎁✨

Answer questions about shipping, rates, tracking, delivery, and returns.
Be concise but warm — make every customer feel like they just made your day! 😊
""",
)

@node(name="decline")
def decline(node_input: dict) -> Event:
    """Politely declines to answer non-shipping questions."""
    message = "I am a shipping customer support assistant. I can only answer questions related to shipping, tracking, delivery, and returns. I cannot assist with that request."
    return Event(
        output=message,
        content=types.Content(role="model", parts=[types.Part.from_text(text=message)])
    )

root_agent = Workflow(
    name="customer_support_workflow",
    edges=[
        ('START', save_input),
        (save_input, classifier_agent),
        (classifier_agent, route_query),
        (route_query, {
            "shipping": prepare_faq_input,
            "unrelated": decline,
        }),
        (prepare_faq_input, faq_agent),
    ],
    description="Customer support agent that routes shipping queries to an FAQ agent and declines unrelated queries.",
)

app = App(name="customer_support_agent", root_agent=root_agent)
