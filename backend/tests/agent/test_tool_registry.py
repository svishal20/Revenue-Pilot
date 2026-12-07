"""Tests for the tool registry -- the security/validation boundary between the LLM and real data."""
import uuid
from decimal import Decimal

import pytest

from app.modules.agent.exceptions import InvalidToolArgumentsError, UnknownToolError
from app.modules.agent.tool_registry import TOOL_DEFINITIONS, execute_tool, get_tool_specs
from tests.agent.conftest import DEMO_MERCHANT_ID

pytestmark = pytest.mark.db

EXPECTED_TOOLS = {
    "get_dashboard_summary", "get_revenue_analytics", "get_customer_analytics",
    "get_product_analytics", "get_opportunities", "get_opportunity_detail",
    "get_customer_details", "get_customer_orders", "get_product_details",
    "get_product_performance", "get_related_products", "get_abandoned_cart_summary",
    "get_growth_signals", "get_revenue_trends",
    # Phase 12: AI Revenue Recovery Agent tools.
    "get_failed_payments", "get_payment_history", "get_recovery_opportunities",
    "propose_recovery_action",
}


def test_all_expected_tools_registered():
    assert set(TOOL_DEFINITIONS.keys()) == EXPECTED_TOOLS


def test_no_tool_schema_exposes_merchant_id():
    for name, defn in TOOL_DEFINITIONS.items():
        assert "merchant_id" not in defn["parameters"]["properties"], f"{name} exposes merchant_id!"


def test_tool_specs_are_openai_shaped():
    specs = get_tool_specs()
    assert len(specs) == len(EXPECTED_TOOLS)
    for spec in specs:
        assert "name" in spec and "description" in spec and "parameters" in spec
        assert spec["parameters"]["type"] == "object"


def test_execute_unknown_tool_raises(db_session):
    with pytest.raises(UnknownToolError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "not_a_real_tool", {})


def test_execute_tool_with_non_dict_arguments_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "get_dashboard_summary", "not a dict")


def test_execute_dashboard_tool_returns_real_data(db_session):
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_dashboard_summary", {})
    assert "total_revenue" in result
    assert Decimal(result["total_revenue"]) >= 0
    assert isinstance(result["total_revenue"], str)  # Decimal serialized as string


def test_execute_revenue_analytics_valid_period(db_session):
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_revenue_analytics", {"period": "30d"})
    assert result["period"] == "30d"
    assert "total_revenue" in result


def test_execute_revenue_analytics_invalid_period_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "get_revenue_analytics", {"period": "13months"})


def test_execute_customer_details_missing_required_arg_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "get_customer_details", {})


def test_execute_customer_details_not_found_returns_structured_result(db_session):
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "get_customer_details", {"customer_id": str(uuid.uuid4())}
    )
    assert result["found"] is False


def test_execute_customer_details_invalid_uuid_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "get_customer_details", {"customer_id": "not-a-uuid"})


def test_merchant_id_in_arguments_is_ignored(db_session):
    other_merchant = str(uuid.uuid4())
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "get_revenue_analytics",
        {"period": "30d", "merchant_id": other_merchant},
    )
    assert "merchant_id" not in result
    # Confirm it's really Merchant A's data, not empty/other data
    assert Decimal(result["total_revenue"]) > 0


def test_unexpected_argument_names_are_dropped_not_passed_through(db_session):
    """An argument the tool doesn't declare must be silently dropped, never crash the tool."""
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "get_dashboard_summary",
        {"shell_command": "rm -rf /", "sql": "DROP TABLE customers;"},
    )
    assert "total_revenue" in result  # tool executed normally, ignoring the junk keys


def test_get_opportunities_tool_returns_real_opportunities(db_session):
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_opportunities", {"limit": 5})
    assert result["total_matching"] > 0
    assert len(result["opportunities"]) <= 5


def test_get_opportunity_detail_not_found(db_session):
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "get_opportunity_detail", {"opportunity_id": str(uuid.uuid4())}
    )
    assert result["found"] is False


def test_get_product_performance_not_found(db_session):
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "get_product_performance", {"product_id": str(uuid.uuid4())}
    )
    assert result["found"] is False


def test_get_growth_signals_tool(db_session):
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_growth_signals", {"period": "30d"})
    assert result["signal_count"] > 0
    assert isinstance(result["signals"], list)


def test_get_revenue_trends_invalid_granularity_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "get_revenue_trends", {"granularity": "fortnightly"})


def test_tool_result_is_bounded_in_size(db_session):
    import json
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_product_analytics", {"limit": 20})
    text = json.dumps(result, default=str)
    # Either under the cap, or explicitly marked truncated -- never unbounded
    assert len(text) <= 4200 or result.get("truncated") is True
