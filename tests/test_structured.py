import pytest
from pydantic import ValidationError

from schemas.outputs import SupportTicket, WeatherReport


# These test the schemas themselves; no model is called.
def test_valid_ticket():
    ticket = SupportTicket(
        customer_name="Priya",
        email=None,
        order_id="A123",
        issue="Charged twice",
        category="payment",
        priority="high",
        sentiment="negative",
    )
    assert ticket.priority == "high"


def test_wrong_category_is_rejected():
    # The schema is a contract: values outside the allowed list fail.
    with pytest.raises(ValidationError):
        SupportTicket(
            customer_name=None,
            email=None,
            order_id=None,
            issue="x",
            category="banana",
            priority="high",
            sentiment="neutral",
        )


def test_report_from_json():
    data = (
        '{"cities": [{"city": "Delhi", "temperature_c": 32, "condition": "sunny", '
        '"advice": "Drink water"}], "warmest_city": "Delhi", "summary": "Hot."}'
    )
    report = WeatherReport.model_validate_json(data)
    assert report.cities[0].temperature_c == 32.0
