"""Tests for the V2L discharge values, see SmartHashtag issue #530."""

import pytest

from pysmarthashtag.models import ValueWithUnit
from pysmarthashtag.vehicle.battery import Battery


def parse_battery(**ev_status: str) -> Battery:
    """Parse a battery from minimal vehicle data with the given EV status fields."""
    battery = Battery.from_vehicle_data(
        {
            "vehicleStatus": {
                "updateTime": "1716485767970",
                "additionalVehicleStatus": {
                    "electricVehicleStatus": {
                        "chargeLevel": "50",
                        "chargerState": "0",
                        "chargeUAct": "0.0",
                        "chargeIAct": "0.0",
                        **ev_status,
                    }
                },
            }
        }
    )
    assert battery is not None
    return battery


def test_smart_1_sample():
    """Values a Smart #1 reported while its display showed 229 V and 6 A, and the app 1.4 kW."""
    battery = parse_battery(
        chargerState="8",
        statusOfChargerConnection="7",
        disChargeUAct="229.2",
        disChargeIAct="6.1",
        disChargeSts="0",
        disChargeConnectStatus="7",
        dcChargeIAct="4.4",
    )

    assert battery.is_discharging is True
    assert battery.charging_status == "DISCHARGING"
    assert battery.charging_status_raw == 8
    assert battery.charger_connection_state == "v2l_connected"
    assert battery.is_charger_connected is False
    assert battery.discharging_power is not None
    assert battery.discharging_power.value == pytest.approx(1398.12)
    assert battery.charging_power == ValueWithUnit(0.0, "W")


@pytest.mark.parametrize("charger_state", ["0", "9", "13", "42"])
def test_discharging(charger_state: str):
    """V2L is reported whatever chargerState says, and the raw code stays readable."""
    battery = parse_battery(chargerState=charger_state, disChargeUAct="230.0", disChargeIAct="8.0")

    assert battery.is_discharging is True
    assert battery.charging_status == "DISCHARGING"
    assert battery.charging_status_raw == int(charger_state)
    assert battery.discharging_voltage == ValueWithUnit(230.0, "V")
    assert battery.discharging_current == ValueWithUnit(8.0, "A")
    assert battery.discharging_power == ValueWithUnit(1840.0, "W")
    assert battery.charging_power == ValueWithUnit(0.0, "W")


def test_negative_current_is_reported_positive():
    """The sign the API uses does not leak into the values."""
    battery = parse_battery(disChargeUAct="230.0", disChargeIAct="-8.0")

    assert battery.is_discharging is True
    assert battery.discharging_current == ValueWithUnit(8.0, "A")
    assert battery.discharging_power == ValueWithUnit(1840.0, "W")


@pytest.mark.parametrize(("voltage", "current"), [("0.0", "0.0"), ("230.0", "0.0"), ("0.0", "8.0")])
def test_not_discharging(voltage: str, current: str):
    """Without both a voltage and a current the charger state is kept."""
    battery = parse_battery(chargerState="2", disChargeUAct=voltage, disChargeIAct=current)

    assert battery.is_discharging is False
    assert battery.charging_status == "CHARGING"
    assert battery.discharging_power == ValueWithUnit(0.0, "W")


def test_missing_fields():
    """A vehicle that does not report the fields reads as unknown, not as idle."""
    battery = parse_battery()

    assert battery.is_discharging is None
    assert battery.discharging_power == ValueWithUnit(None, None)
    assert battery.charging_status == "NOT_CHARGING"
