"""The public SpaceAPI status document at /api/spacedirectory/."""

from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from api_spacedirectory.models import (
    SpaceAPI,
    SpaceAPISensor,
    SpaceAPISensorProperties,
)

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.override_config(ENABLE_SPACE_DIRECTORY=True),
]

URL = "/api/spacedirectory/"


@pytest.fixture
def sensors():
    SpaceAPI.objects.create(space_is_open=True, space_message="Come on in")

    # One sensor reporting through properties, one with a plain value.
    wind = SpaceAPISensor.objects.create(
        sensor_type="wind", name="Roof", location="Roof", description="Mast"
    )
    SpaceAPISensorProperties.objects.create(
        sensor_id=wind, name="speed", value=Decimal("4.2"), unit="m/s"
    )
    SpaceAPISensorProperties.objects.create(
        sensor_id=wind, name="gust", value=Decimal("7.5"), unit="m/s"
    )
    SpaceAPISensor.objects.create(
        sensor_type="temperature",
        name="Workshop",
        location="Workshop",
        value=Decimal("19.5"),
        unit="C",
    )
    SpaceAPISensor.objects.create(
        sensor_type="temperature",
        name="Outside",
        location="Car park",
        value=Decimal("3"),
        unit="C",
    )


@pytest.mark.override_config(ENABLE_SPACE_DIRECTORY=False)
def test_it_is_off_unless_enabled(api_client):
    assert api_client.get(URL).status_code == 404


def test_it_reports_each_sensor_under_its_type(api_client, sensors):
    response = api_client.get(URL)

    assert response.status_code == 200
    assert response.data["state"]["open"] is True
    assert response.data["state"]["message"] == "Come on in"

    sensor_data = response.data["sensors"]
    assert sensor_data["wind"] == [
        {
            "name": "Roof",
            "description": "Mast",
            "location": "Roof",
            "properties": {
                "speed": {"value": Decimal("4.200"), "unit": "m/s"},
                "gust": {"value": Decimal("7.500"), "unit": "m/s"},
            },
        }
    ]
    assert sensor_data["temperature"] == [
        {
            "name": "Workshop",
            "description": "",
            "location": "Workshop",
            "value": Decimal("19.500"),
            "unit": "C",
        },
        {
            "name": "Outside",
            "description": "",
            "location": "Car park",
            "value": Decimal("3.000"),
            "unit": "C",
        },
    ]


def test_it_counts_members_and_who_is_present(api_client, sensors):
    response = api_client.get(URL)

    assert response.data["sensors"]["total_member_count"] == [{"value": 0}]
    assert response.data["sensors"]["people_now_present"] == [{"value": 0}]


def test_it_reads_sensor_properties_in_one_query(api_client, sensors):
    table = SpaceAPISensorProperties._meta.db_table

    with CaptureQueriesContext(connection) as queries:
        api_client.get(URL)

    property_reads = [q for q in queries if table in q["sql"]]
    assert len(property_reads) == 1
