# Re-export the root_agent and app from the main app module so
# the ADK dev server can discover them via the customer_support_agent package.
from app.agent import app, root_agent

__all__ = ["root_agent", "app"]
