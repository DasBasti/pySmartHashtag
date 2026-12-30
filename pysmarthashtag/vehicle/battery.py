"""Battery models for pysmarthashtag."""

import logging
import math
from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum
from typing import Any

from pysmarthashtag.const import DC_DC_CONNECTED, SERIES_CODE_PREFIX_SMART_5
from pysmarthashtag.models import ValueWithUnit, VehicleDataBase, get_field_as_type

_LOGGER = logging.getLogger(__name__)

"""The V2 API used by the Smart #5 reports "dcChargeIAct" in deci-ampere, while the V1
API of the #1/#3 reports it in ampere. See SmartHashtag issue #459."""
DC_CHARGE_CURRENT_DIVIDER_SMART_5 = 10

"""Raw values of the Smart #5 DC charge info (qrvs endpoint), as decoded by SMore#:
current [A] = (chargeI - 16380) / 10, voltage [V] = chargeU / 4."""
DC_CHARGE_INFO_CURRENT_OFFSET = 16380
DC_CHARGE_INFO_CURRENT_DIVIDER = 10
DC_CHARGE_INFO_VOLTAGE_DIVIDER = 4


def _measured_dc_charge(vehicle_data: dict, ev_status: dict) -> tuple[float, float] | None:
    """Return (current A, voltage V) from the Smart #5 DC charge info, if usable.

    Only used while a DC charger is connected, so values from an earlier
    DC session are never shown.
    """
    if str(ev_status.get("dcDcConnectStatus")) != DC_DC_CONNECTED:
        return None
    if not str(vehicle_data.get("seriesCodeVs", "")).startswith(SERIES_CODE_PREFIX_SMART_5):
        return None
    info = vehicle_data.get("dcChargeInfo")
    if not isinstance(info, dict):
        return None
    charge_i = get_field_as_type(info, "chargeI", float, log_missing=False)
    charge_u = get_field_as_type(info, "chargeU", float, log_missing=False)
    if charge_i is None or charge_u is None:
        return None
    current = abs((charge_i - DC_CHARGE_INFO_CURRENT_OFFSET) / DC_CHARGE_INFO_CURRENT_DIVIDER)
    voltage = charge_u / DC_CHARGE_INFO_VOLTAGE_DIVIDER
    return current, voltage


"""Charging state of electric vehicle."""
ChargingState = [
    "NOT_CHARGING",
    "DEFAULT",
    "CHARGING",
    "ERROR",
    "COMPLETE",
    "FULLY_CHARGED",
    "FINISHED_FULLY_CHARGED",
    "FINISHED_NOT_FULL",
    "INVALID",
    "PLUGGED_IN",
    "WAITING_FOR_CHARGING",
    "TARGET_REACHED",
    "UNKNOWN",
    "UNKNOWN",
    "UNKNOWN",
    "DC_CHARGING",
]

"""Value of :attr:`Battery.charging_status` while the vehicle powers an external load (V2L).

It is derived from the measured discharge voltage and current instead of ``chargerState``,
because a Smart #1 reports code 8 (``INVALID``) during V2L. See SmartHashtag issue #530."""
DISCHARGING = "DISCHARGING"

"""Every distinct value :attr:`Battery.charging_status` can take, in the order the API
codes are defined, followed by the derived ``DISCHARGING``.

``ChargingState`` is indexed by the raw ``chargerState`` code and therefore repeats
``UNKNOWN`` for the codes with no known meaning. Consumers that need to enumerate the
possible states up front should use this de-duplicated tuple instead of hard coding a
subset: Home Assistant, for example, only offers a sensor's states to the automation
editor when the entity declares all of them in advance. See SmartHashtag issue #439."""
CHARGING_STATES: tuple = tuple(dict.fromkeys(ChargingState)) + (DISCHARGING,)


class ChargerConnectionState(IntEnum):
    """Connection state of the charger, as reported in ``statusOfChargerConnection``."""

    NOT_CONNECTED = 0
    DC_CONNECTED = 1
    PLUGGED_NOT_CHARGING = 2
    CHARGING = 3
    V2L_CONNECTED = 7


"""Every value :attr:`Battery.charger_connection_state` can take, including the
``unknown`` fallback used for codes the API adds later."""
CHARGER_CONNECTION_STATES: tuple = tuple(state.name.lower() for state in ChargerConnectionState) + ("unknown",)


def charger_connection_state_name(status: int | None) -> str | None:
    """Return the stable, lower case name for a raw ``statusOfChargerConnection`` code.

    Returns ``None`` if the vehicle did not report a code and ``"unknown"`` for codes
    that are not part of :class:`ChargerConnectionState`.
    """
    if status is None:
        return None
    try:
        return ChargerConnectionState(status).name.lower()
    except ValueError:
        _LOGGER.debug("Unknown charger connection status %s", status)
        return "unknown"


DcChargingVoltLevels = [
    370,
    374,
    377,
    381,
    385,
    389,
    392,
    396,
    400,
    403,
    407,
    408,
    408,
    409,
    409,
    410,
    410,
    411,
    411,
    412,
    412,
    413,
    413,
    413,
    413,
    414,
    414,
    415,
    416,
    416,
    416,
    416,
    416,
    416,
    417,
    417,
    415,
    416,
    416,
    416,
    417,
    417,
    417,
    416,
    416,
    417,
    417,
    417,
    416,
    417,
    418,
    418,
    417,
    417,
    418,
    419,
    420,
    419,
    419,
    420,
    422,
    423,
    424,
    425,
    426,
    427,
    428,
    429,
    430,
    431,
    433,
    434,
    435,
    436,
    437,
    437,
    439,
    440,
    441,
    440,
    440,
    441,
    443,
    444,
    445,
    446,
    448,
    449,
    450,
    451,
    453,
    454,
    455,
    456,
    458,
    459,
    460,
    461,
    463,
    464,
    465,
]


@dataclass
class Battery(VehicleDataBase):
    """Provides an accessible version of the vehicle's battery data."""

    remaining_range: ValueWithUnit | None = ValueWithUnit(None, None)
    """Remaining range of the vehicle."""

    remaining_range_at_full_charge: ValueWithUnit | None = ValueWithUnit(None, None)
    """Remaining range at full charge of the vehicle."""

    remaining_battery_percent: ValueWithUnit | None = ValueWithUnit(None, None)
    """Remaining battery percent of the vehicle."""

    charging_status: str | None = None
    """Charging status of the vehicle as string."""

    charging_status_raw: int | None = None
    """Charging status of the vehicle."""

    charger_connection_status: int | None = None
    """Charger connection status of the vehicle as raw API code."""

    charger_connection_state: str | None = None
    """Charger connection status of the vehicle as stable, lower case name.

    Always one of :data:`CHARGER_CONNECTION_STATES` once the vehicle reported a code."""

    is_charger_connected: bool = False
    """Is the charger connected to the vehicle."""

    is_charging_lid_open: bool | None = None
    """Is the charging lid open. None when the vehicle does not report it."""

    charging_voltage: ValueWithUnit | None = ValueWithUnit(None, None)
    """Charging voltage of the vehicle."""

    charging_current: ValueWithUnit | None = ValueWithUnit(None, None)
    """Charging current of the vehicle."""

    charging_power: ValueWithUnit | None = ValueWithUnit(None, None)
    """Charging power of the vehicle."""

    is_discharging: bool | None = None
    """Is the vehicle powering an external load (V2L). None when the vehicle does not report it."""

    discharging_voltage: ValueWithUnit | None = ValueWithUnit(None, None)
    """Voltage supplied to an external load (V2L)."""

    discharging_current: ValueWithUnit | None = ValueWithUnit(None, None)
    """Current supplied to an external load (V2L), always positive."""

    discharging_power: ValueWithUnit | None = ValueWithUnit(None, None)
    """Power supplied to an external load (V2L), always positive."""

    charging_time_remaining: ValueWithUnit | None = ValueWithUnit(None, None)
    """Charging time remaining of the vehicle."""

    charging_target_soc: ValueWithUnit | None = ValueWithUnit(None, None)
    """Charging target state of charge."""

    average_power_consumption: ValueWithUnit | None = ValueWithUnit(None, "W")
    """Current average consumption"""

    @classmethod
    def from_vehicle_data(cls, vehicle_data: dict):
        """Create a new instance based on data from API."""
        parsed = cls._parse_vehicle_data(vehicle_data) or {}
        if len(parsed) > 0:
            return cls(**parsed)
        return None

    @classmethod
    def _parse_vehicle_data(cls, vehicle_data: dict) -> dict | None:
        """Parse the battery data based on Ids."""
        _LOGGER.debug("Parsing battery data")
        retval: dict[str, Any] = {}
        try:
            evStatus = vehicle_data["vehicleStatus"]["additionalVehicleStatus"]["electricVehicleStatus"]

            # Parse range values
            range_only = get_field_as_type(evStatus, "distanceToEmptyOnBatteryOnly", int, log_missing=False)
            if range_only is not None:
                retval["remaining_range"] = ValueWithUnit(range_only, "km")

            range_100 = get_field_as_type(evStatus, "distanceToEmptyOnBattery100Soc", int, log_missing=False)
            if range_100 is not None:
                retval["remaining_range_at_full_charge"] = ValueWithUnit(range_100, "km")

            charge_level = get_field_as_type(evStatus, "chargeLevel", int, log_missing=False)
            if charge_level is not None:
                retval["remaining_battery_percent"] = ValueWithUnit(charge_level, "%")

            charger_state = get_field_as_type(evStatus, "chargerState", int, log_missing=False)
            if charger_state is not None:
                retval["charging_status"] = (
                    ChargingState[charger_state] if 0 <= charger_state < len(ChargingState) else "UNKNOWN"
                )
                retval["charging_status_raw"] = charger_state
                retval["is_charger_connected"] = (
                    retval["charging_status"] == "PLUGGED_IN"
                    or retval["charging_status"] == "CHARGING"
                    or retval["charging_status"] == "DC_CHARGING"
                    or retval["charging_status"] == "COMPLETE"
                )

            charger_conn = get_field_as_type(evStatus, "statusOfChargerConnection", int, log_missing=False)
            if charger_conn is not None:
                retval["charger_connection_status"] = charger_conn
                retval["charger_connection_state"] = charger_connection_state_name(charger_conn)
                # chargerState reports NOT_CHARGING for a plugged-in car that is not drawing power,
                # so the connection code is the only reliable plug signal. See SmartHashtag issue #441.
                if charger_conn in (
                    ChargerConnectionState.DC_CONNECTED,
                    ChargerConnectionState.PLUGGED_NOT_CHARGING,
                    ChargerConnectionState.CHARGING,
                ):
                    retval["is_charger_connected"] = True

            # "1" = open, as read by the Hello smart app. A missing value stays None so that a
            # vehicle that does not report the lid never reads as closed.
            charging_lid = get_field_as_type(evStatus, "chargeLidDcAcStatus", int, log_missing=False)
            if charging_lid is not None:
                retval["is_charging_lid_open"] = charging_lid == 1

            charging_status = retval.get("charging_status")
            battery_percent = retval.get("remaining_battery_percent")

            dc_charge_i = get_field_as_type(evStatus, "dcChargeIAct", float, log_missing=False)
            measured_dc = _measured_dc_charge(vehicle_data, evStatus)
            if measured_dc is not None:
                dc_charge_current, dc_charge_voltage = measured_dc
                retval["charging_voltage"] = ValueWithUnit(dc_charge_voltage, "V")
                retval["charging_current"] = ValueWithUnit(dc_charge_current, "A")
                retval["charging_power"] = ValueWithUnit(math.floor(dc_charge_current * dc_charge_voltage), "W")
            elif dc_charge_i is not None and charging_status == "DC_CHARGING" and battery_percent is not None:
                battery_value = battery_percent.value
                # Ensure battery_value is a valid integer index within DcChargingVoltLevels bounds
                if isinstance(battery_value, (int, float)):
                    battery_value = int(battery_value)
                    # Clamp to valid index range: 0 to len(DcChargingVoltLevels) - 1
                    max_index = len(DcChargingVoltLevels) - 1
                    battery_value = max(0, min(battery_value, max_index))
                    dc_charge_current = abs(dc_charge_i)
                    if str(vehicle_data.get("seriesCodeVs", "")).startswith(SERIES_CODE_PREFIX_SMART_5):
                        dc_charge_current /= DC_CHARGE_CURRENT_DIVIDER_SMART_5
                    retval["charging_voltage"] = ValueWithUnit(DcChargingVoltLevels[battery_value], "V")
                    retval["charging_current"] = ValueWithUnit(dc_charge_current, "A")
                    retval["charging_power"] = ValueWithUnit(
                        math.floor(dc_charge_current * DcChargingVoltLevels[battery_value]),
                        "W",
                    )
                else:
                    _LOGGER.error(f"Invalid battery_value type for DC charging lookup: {type(battery_value)}")
            else:
                charge_u = get_field_as_type(evStatus, "chargeUAct", float, log_missing=False)
                charge_i = get_field_as_type(evStatus, "chargeIAct", float, log_missing=False)
                if charge_u is not None and charge_i is not None:
                    retval["charging_voltage"] = ValueWithUnit(charge_u, "V")
                    retval["charging_current"] = ValueWithUnit(charge_i, "A")
                    retval["charging_power"] = ValueWithUnit(
                        charge_u * charge_i if charge_u < 260 else charge_u * charge_i * math.sqrt(3),
                        "W",
                    )

            # Same reading as SMore#: V2L is active while both values are non-zero, single phase.
            discharge_u = get_field_as_type(evStatus, "disChargeUAct", float, log_missing=False)
            discharge_i = get_field_as_type(evStatus, "disChargeIAct", float, log_missing=False)
            if discharge_u is not None and discharge_i is not None:
                discharge_u, discharge_i = abs(discharge_u), abs(discharge_i)
                retval["discharging_voltage"] = ValueWithUnit(discharge_u, "V")
                retval["discharging_current"] = ValueWithUnit(discharge_i, "A")
                retval["discharging_power"] = ValueWithUnit(discharge_u * discharge_i, "W")
                retval["is_discharging"] = discharge_u != 0 and discharge_i != 0
                if retval["is_discharging"]:
                    retval["charging_status"] = DISCHARGING

            time_to_charged = get_field_as_type(evStatus, "timeToFullyCharged", int, log_missing=False)
            if time_to_charged is not None and time_to_charged != 2047:
                retval["charging_time_remaining"] = ValueWithUnit(time_to_charged, "min")

            avg_consumption = get_field_as_type(evStatus, "averPowerConsumption", float, log_missing=False)
            if avg_consumption is not None:
                retval["average_power_consumption"] = ValueWithUnit(avg_consumption, "W")

            if "vehicleStatus" in vehicle_data and "updateTime" in vehicle_data["vehicleStatus"]:
                retval["timestamp"] = datetime.fromtimestamp(int(vehicle_data["vehicleStatus"]["updateTime"]) / 1000)

            soc = get_field_as_type(vehicle_data, "soc", float, log_missing=False)
            if soc is not None:
                retval["charging_target_soc"] = ValueWithUnit(soc / 10, "%")
        except KeyError as e:
            _LOGGER.info(f"Battery info not available: {e}")
        except Exception as e:
            _LOGGER.error(f"Error parsing battery data: {e}")
        return retval
