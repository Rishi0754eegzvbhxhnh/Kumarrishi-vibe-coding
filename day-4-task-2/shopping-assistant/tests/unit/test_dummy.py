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

from app.agent import (
    DISCOUNT_CODES,
    LOYALTY_POINTS,
    PROCESSED_TRANSACTIONS,
    REDEMPTIONS,
    award_loyalty_points,
    redeem_discount,
)


def test_redeem_discount_success():
    # Reset in-memory store
    DISCOUNT_CODES["WELCOME50"] = True
    DISCOUNT_CODES["SUMMER20"] = True
    REDEMPTIONS.clear()

    # Success case
    res = redeem_discount(
        user_id="user123", discount_code="WELCOME50", tool_context=None
    )
    assert res["status"] == "success"
    assert "successfully redeemed" in res["message"]
    assert DISCOUNT_CODES["WELCOME50"] is False
    assert REDEMPTIONS["WELCOME50"] == "user123"


def test_redeem_discount_already_redeemed():
    # Reset in-memory store
    DISCOUNT_CODES["WELCOME50"] = False
    REDEMPTIONS["WELCOME50"] = "user123"

    # Already redeemed
    res = redeem_discount(
        user_id="user456", discount_code="WELCOME50", tool_context=None
    )
    assert res["status"] == "error"
    assert "already been redeemed" in res["message"]


def test_redeem_discount_invalid_code():
    res = redeem_discount(
        user_id="user123", discount_code="INVALID100", tool_context=None
    )
    assert res["status"] == "error"
    assert "invalid" in res["message"]


def test_redeem_discount_missing_user():
    res = redeem_discount(user_id="", discount_code="SUMMER20", tool_context=None)
    assert res["status"] == "error"


def test_award_loyalty_points_success():
    # Reset
    LOYALTY_POINTS.clear()
    PROCESSED_TRANSACTIONS.clear()

    res = award_loyalty_points(
        user_id="user123", points=500, transaction_id="TX001", tool_context=None
    )
    assert res["status"] == "success"
    assert "Successfully awarded 500 points" in res["message"]
    assert LOYALTY_POINTS["user123"] == 500
    assert "TX001" in PROCESSED_TRANSACTIONS


def test_award_loyalty_points_duplicate_transaction():
    # Setup
    LOYALTY_POINTS["user123"] = 500
    PROCESSED_TRANSACTIONS.clear()
    PROCESSED_TRANSACTIONS.add("TX001")

    res = award_loyalty_points(
        user_id="user123", points=100, transaction_id="TX001", tool_context=None
    )
    assert res["status"] == "error"
    assert "already been processed" in res["message"]
    assert LOYALTY_POINTS["user123"] == 500


def test_award_loyalty_points_negative_points():
    res = award_loyalty_points(
        user_id="user123", points=-50, transaction_id="TX002", tool_context=None
    )
    assert res["status"] == "error"
    assert "Validation failed" in res["message"]


def test_award_loyalty_points_zero_points():
    res = award_loyalty_points(
        user_id="user123", points=0, transaction_id="TX002", tool_context=None
    )
    assert res["status"] == "error"
    assert "Validation failed" in res["message"]


def test_award_loyalty_points_too_many_points():
    res = award_loyalty_points(
        user_id="user123", points=20000, transaction_id="TX002", tool_context=None
    )
    assert res["status"] == "error"
    assert "Validation failed" in res["message"]
