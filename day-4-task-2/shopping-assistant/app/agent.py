# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import ToolContext
from google.genai import types
from pydantic import BaseModel, Field
import os
import google.auth

try:
    _, project_id = google.auth.default()
except Exception:
    project_id = "mock-project-id"

os.environ["GOOGLE_CLOUD_PROJECT"] = project_id
os.environ["GOOGLE_CLOUD_LOCATION"] = "global"
os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "False"

# In-memory store for discount codes and redemptions
DISCOUNT_CODES = {
    "WELCOME50": True,
    "SUMMER20": True,
}
REDEMPTIONS = {}

# In-memory store for loyalty points and processed transactions
LOYALTY_POINTS = {}
PROCESSED_TRANSACTIONS = set()


class RedeemDiscountRequest(BaseModel):
    user_id: str = Field(
        ..., description="The registered user ID of the customer. Must not be empty."
    )
    discount_code: str = Field(
        ..., description="The discount code to redeem (e.g., WELCOME50, SUMMER20)."
    )


class AwardLoyaltyPointsRequest(BaseModel):
    user_id: str = Field(
        ..., description="The registered user ID of the customer. Must not be empty."
    )
    points: int = Field(
        ...,
        gt=0,
        le=10000,
        description="The number of points to award. Must be between 1 and 10000.",
    )
    transaction_id: str = Field(
        ...,
        description="The unique transaction ID for the purchase. Must not be empty.",
    )


def redeem_discount(
    user_id: str, discount_code: str, tool_context: ToolContext
) -> dict:
    """Redeems a single-use discount code for a registered user ID.

    Args:
        user_id: The registered user ID of the customer. Must not be empty.
        discount_code: The discount code to redeem.

    Returns:
        A dict with the status of the redemption and a message.
    """
    # Strict input validation using Pydantic schema
    try:
        req = RedeemDiscountRequest(user_id=user_id, discount_code=discount_code)
    except Exception as e:
        return {"status": "error", "message": f"Validation failed: {str(e)}"}

    uid = req.user_id.strip()
    code = req.discount_code.strip().upper()

    if not uid:
        return {
            "status": "error",
            "message": "A registered user ID is required to redeem discount codes.",
        }

    if code not in DISCOUNT_CODES:
        return {"status": "error", "message": f"Discount code {code} is invalid."}

    if not DISCOUNT_CODES[code]:
        return {
            "status": "error",
            "message": f"Discount code {code} has already been redeemed.",
        }

    # Redeem the code
    DISCOUNT_CODES[code] = False
    REDEMPTIONS[code] = uid

    return {
        "status": "success",
        "message": f"Discount code {code} successfully redeemed for user {uid}.",
    }


def award_loyalty_points(
    user_id: str, points: int, transaction_id: str, tool_context: ToolContext
) -> dict:
    """Awards loyalty points to a user's account after a successful purchase.

    Args:
        user_id: The registered user ID of the customer. Must not be empty.
        points: The number of points to award. Must be between 1 and 10000.
        transaction_id: The unique transaction ID for the purchase. Must not be empty.

    Returns:
        A dict with the status of the operation and a message.
    """
    # Strict input validation using Pydantic schema
    try:
        req = AwardLoyaltyPointsRequest(
            user_id=user_id, points=points, transaction_id=transaction_id
        )
    except Exception as e:
        return {"status": "error", "message": f"Validation failed: {str(e)}"}

    uid = req.user_id.strip()
    tx_id = req.transaction_id.strip()

    if not uid:
        return {
            "status": "error",
            "message": "A registered user ID is required to award loyalty points.",
        }

    if not tx_id:
        return {"status": "error", "message": "A valid transaction ID is required."}

    if tx_id in PROCESSED_TRANSACTIONS:
        return {
            "status": "error",
            "message": f"Transaction ID {tx_id} has already been processed.",
        }

    # Process transaction and award points
    PROCESSED_TRANSACTIONS.add(tx_id)
    current_points = LOYALTY_POINTS.get(uid, 0)
    new_points = current_points + req.points
    LOYALTY_POINTS[uid] = new_points

    return {
        "status": "success",
        "message": f"Successfully awarded {req.points} points for transaction {tx_id}. User {uid} now has {new_points} points.",
    }


root_agent = Agent(
    name="shopping_assistant_agent",
    model=Gemini(
        model="gemini-flash-latest",
        retry_options=types.HttpRetryOptions(attempts=3),
        api_key="AIzaSyD-mock-key-value-12345",  # type: ignore
    ),
    instruction="You are a helpful AI shopping assistant for a retail store. Help customers with shopping and redeem discount codes.",
    tools=[redeem_discount, award_loyalty_points],
)

app = App(
    root_agent=root_agent,
    name="app",
)
