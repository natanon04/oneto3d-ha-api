import asyncio

import httpx
import pytest

from ha_api.config import Settings
from ha_api.ha_client import read_minutes
from ha_api.telemetry import read_telemetry, tray_from_state

STATES = {
    "sensor.cola_nozzle_temperature": {"state": "219.5"},
    "sensor.cola_nozzle_target_temperature": {"state": "220"},
    "sensor.cola_bed_temperature": {"state": "unavailable"},
    "sensor.cola_current_layer": {"state": "12"},
    "sensor.cola_speed_profile": {"state": "silent"},
    "sensor.cola_ams_1_tray_1": {"state": "PLA", "attributes": {"type": "PLA", "color": "#FF0000FF", "remain": 40, "active": True}},
    "sensor.cola_ams_1_tray_2": {"state": "Empty", "attributes": {"empty": True, "color": "#000000", "remain": 0}},
}


COLA = {"id": "cola", "status_entity": "sensor.cola_print_status"}


def read(printer, status=200, states=STATES):
    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/states"
        return httpx.Response(status, json=[{"entity_id": key, **value} for key, value in states.items()])

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await read_telemetry(client, Settings(ha_base_url="http://ha"), printer)

    return asyncio.run(run())


def test_finds_the_sensors_from_the_status_entity_and_leaves_the_rest_null():
    result = read(COLA)
    assert result["nozzle_temp"] == 219.5
    assert result["layer"] == 12
    assert result["bed_temp"] is None and result["chamber_temp"] is None
    assert result["speed_profile"] == "silent"
    assert result["ams"] == [
        {"slot": 1, "material": "PLA", "color": "#ff0000", "remaining_percent": 40, "active": True},
        {"slot": 2, "material": None, "color": None, "remaining_percent": None, "active": False},
    ]


def test_an_ams_with_another_name_is_used_only_when_it_is_the_only_one():
    spool = {"state": "PLA", "attributes": {"type": "PLA", "remain": 5}}
    one = {"sensor.ams_2_pro_tray_3": spool, "sensor.desk_tray_1": {"state": "on"}}
    assert [tray["slot"] for tray in read(COLA, states=one)["ams"]] == [3]
    two = {**one, "sensor.other_ams_tray_1": spool}
    assert read(COLA, states=two)["ams"] == []
    assert [tray["slot"] for tray in read({**COLA, "ams_prefix": "other_ams"}, states=two)["ams"]] == [1]


def test_the_external_spool_is_slot_zero():
    # As the shop's P2S reports it: an empty AMS and an untagged spool on the holder.
    states = {
        "sensor.p2s_ams_1_tray_1": {"state": "Empty", "attributes": {"type": "Empty", "color": "#00000000", "remain": -1, "remain_enabled": True, "active": False, "empty": True}},
        "sensor.p2s_externalspool_external_spool": {"state": "PETG", "attributes": {"type": "PETG", "color": "#A03CF7FF", "remain": -1, "remain_enabled": False, "active": True, "empty": False}},
    }
    result = read(COLA, states=states)
    assert result["external_spool"] == {"slot": 0, "material": "PETG", "color": "#a03cf7", "remaining_percent": None, "active": True}
    assert result["ams"] == [{"slot": 1, "material": None, "color": None, "remaining_percent": None, "active": False}]
    assert read(COLA)["external_spool"] is None


def test_a_second_ams_continues_the_slot_numbers():
    spool = {"state": "PLA", "attributes": {"type": "PLA", "remain": 5}}
    states = {"sensor.cola_ams_1_tray_4": spool, "sensor.cola_ams_2_tray_1": spool}
    assert [tray["slot"] for tray in read(COLA, states=states)["ams"]] == [4, 5]


def test_never_breaks_the_printer_status():
    assert read({"id": "cola"}) is None
    assert read({"id": "cola", "status_entity": "sensor.something_else"}) is None
    assert read(COLA, status=500) is None


def test_a_spool_without_a_tag_has_no_percentage():
    tray = tray_from_state(1, {"state": "PETG", "attributes": {"type": "PETG", "remain": -1}})
    assert tray["remaining_percent"] is None and tray["color"] is None


@pytest.mark.parametrize(("state", "unit", "minutes"), [
    ("0.233333333333333", "h", 14), ("3", "h", 180), ("90", "min", 90), ("40", None, 40), ("0", "h", 0), ("unknown", "h", None),
])
def test_remaining_time_follows_the_unit(state, unit, minutes):
    reply = httpx.MockTransport(lambda _: httpx.Response(200, json={"state": state, "attributes": {"unit_of_measurement": unit}}))

    async def run():
        async with httpx.AsyncClient(transport=reply) as client:
            return await read_minutes(client, Settings(ha_base_url="http://ha"), "sensor.cola_remaining_time")

    assert asyncio.run(run()) == minutes
