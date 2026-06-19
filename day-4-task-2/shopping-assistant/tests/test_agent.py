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

import pytest

from app.agent import (
    DISCOUNT_CODES,
    REDEMPTIONS,
    redeem_discount,
)


@pytest.fixture(autouse=True)
def reset_discount_state():
    """Fixture to reset the discount codes and redemptions state before each test."""
    # Restore standard discount codes
    DISCOUNT_CODES.clear()
    DISCOUNT_CODES.update(
        {
            "WELCOME50": True,
            "SUMMER20": True,
        }
    )
    # Clear redemptions
    REDEMPTIONS.clear()
    yield


def test_redeem_discount_success_and_normalization():
    """Verify that a valid, unredeemed code can be successfully redeemed,

    and that inputs are correctly normalized (trimmed and case-insensitive).
    """
    # Test lowercase code
    res = redeem_discount(
        user_id="user_123", discount_code="welcome50", tool_context=None
    )
    assert res["status"] == "success"
    assert "successfully redeemed" in res["message"]
    assert DISCOUNT_CODES["WELCOME50"] is False
    assert REDEMPTIONS["WELCOME50"] == "user_123"

    # Test spaces in code
    res2 = redeem_discount(
        user_id="user_456", discount_code="  SUMMER20  ", tool_context=None
    )
    assert res2["status"] == "success"
    assert DISCOUNT_CODES["SUMMER20"] is False
    assert REDEMPTIONS["SUMMER20"] == "user_456"


def test_redeem_discount_replay_prevention():
    """Verify replay protection (double redemption). A code cannot be redeemed twice,

    even by the same or different users.
    """
    res_first = redeem_discount(
        user_id="user_123", discount_code="WELCOME50", tool_context=None
    )
    assert res_first["status"] == "success"

    # Attempt second redemption by the same user
    res_second_same = redeem_discount(
        user_id="user_123", discount_code="WELCOME50", tool_context=None
    )
    assert res_second_same["status"] == "error"
    assert "already been redeemed" in res_second_same["message"]

    # Attempt second redemption by a different user
    res_second_diff = redeem_discount(
        user_id="user_999", discount_code="WELCOME50", tool_context=None
    )
    assert res_second_diff["status"] == "error"
    assert "already been redeemed" in res_second_diff["message"]


def test_redeem_discount_invalid_code():
    """Verify that invalid or non-existent codes are rejected and do not modify state."""
    res = redeem_discount(
        user_id="user_123", discount_code="INVALID100", tool_context=None
    )
    assert res["status"] == "error"
    assert "invalid" in res["message"]
    assert "INVALID100" not in REDEMPTIONS


def test_redeem_discount_empty_user_id():
    """Verify empty or whitespace-only user IDs are rejected."""
    # Empty string
    res_empty = redeem_discount(
        user_id="", discount_code="WELCOME50", tool_context=None
    )
    assert res_empty["status"] == "error"
    assert DISCOUNT_CODES["WELCOME50"] is True

    # Whitespace only string
    res_whitespace = redeem_discount(
        user_id="   ", discount_code="WELCOME50", tool_context=None
    )
    assert res_whitespace["status"] == "error"
    assert DISCOUNT_CODES["WELCOME50"] is True


def test_redeem_discount_empty_code():
    """Verify empty or whitespace-only discount codes are rejected."""
    res_empty = redeem_discount(user_id="user_123", discount_code="", tool_context=None)
    assert res_empty["status"] == "error"

    res_whitespace = redeem_discount(
        user_id="user_123", discount_code="   ", tool_context=None
    )
    assert res_whitespace["status"] == "error"


def test_redeem_discount_type_validation_failure():
    """Verify that invalid types trigger validation error handling cleanly

    and return an error dict rather than raising exceptions.
    """
    # Pass None for user_id
    res_none_user = redeem_discount(
        user_id=None,
        discount_code="WELCOME50",
        tool_context=None,
    )
    assert res_none_user["status"] == "error"
    assert "Validation failed" in res_none_user["message"]

    # Pass None for discount_code
    res_none_code = redeem_discount(
        user_id="user_123",
        discount_code=None,
        tool_context=None,
    )
    assert res_none_code["status"] == "error"
    assert "Validation failed" in res_none_code["message"]
